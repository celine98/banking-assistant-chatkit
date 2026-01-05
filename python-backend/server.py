from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime
import asyncio
import json
from typing import Any, AsyncIterator, Dict, List, Optional
from uuid import uuid4

from pydantic import BaseModel

from agents import (
    Handoff,
    HandoffOutputItem,
    InputGuardrailTripwireTriggered,
    ItemHelpers,
    MessageOutputItem,
    Runner,
    ToolCallItem,
    ToolCallOutputItem,
    OpenAIConversationsSession,
)

# Try to import get_conversation_id, fallback if it doesn't exist
try:
    from agents import get_conversation_id
except ImportError:
    get_conversation_id = None

# Helper function matching the example pattern for getting conversation_id
async def get_conversation_id_helper(session: OpenAIConversationsSession) -> str:
    """
    OpenAIConversationsSession supports resuming via conversation_id (see Sessions docs).
    SDK versions differ slightly; this tries a few ways.
    """
    # Common patterns across SDK versions:
    if hasattr(session, "_session_id") and getattr(session, "_session_id"):
        return getattr(session, "_session_id")
    
    # Otherwise, call _get_session_id() which will get/create the session ID
    return await session._get_session_id()  # type: ignore

from agents.exceptions import MaxTurnsExceeded
from chatkit.agents import stream_agent_response
from chatkit.server import ChatKitServer
from chatkit.types import (
    Action,
    AssistantMessageContent,
    AssistantMessageItem,
    ClientEffectEvent,
    ThreadItemDoneEvent,
    ThreadMetadata,
    ThreadStreamEvent,
    UserMessageItem,
    WidgetItem,
    ProgressUpdateEvent,
)
from chatkit.store import NotFoundError

from banking.context import BankingAgentChatContext, BankingAgentContext, create_initial_context, public_context
from banking.agents import (
    advisory_agent,
    informational_agent,
    insurance_agent,
    investments_agent,
    loans_agent,
    operational_servicing_agent,
    triage_agent,
)
from memory_store import MemoryStore
from session_store import SessionStore


class AgentEvent(BaseModel):
    id: str
    type: str
    agent: str
    content: str
    metadata: Optional[Dict[str, Any]] = None
    timestamp: Optional[float] = None


class GuardrailCheck(BaseModel):
    id: str
    name: str
    input: str
    reasoning: str
    passed: bool
    timestamp: float


def _get_agent_by_name(name: str):
    """Return the agent object by name."""
    agents = {
        triage_agent.name: triage_agent,
        operational_servicing_agent.name: operational_servicing_agent,
        loans_agent.name: loans_agent,
        investments_agent.name: investments_agent,
        insurance_agent.name: insurance_agent,
        informational_agent.name: informational_agent,
        advisory_agent.name: advisory_agent,
    }
    return agents.get(name, triage_agent)


def _get_guardrail_name(g) -> str:
    """Extract a friendly guardrail name."""
    name_attr = getattr(g, "name", None)
    if isinstance(name_attr, str) and name_attr:
        return name_attr
    guard_fn = getattr(g, "guardrail_function", None)
    if guard_fn is not None and hasattr(guard_fn, "__name__"):
        return guard_fn.__name__.replace("_", " ").title()
    fn_name = getattr(g, "__name__", None)
    if isinstance(fn_name, str) and fn_name:
        return fn_name.replace("_", " ").title()
    return str(g)


def _build_agents_list() -> List[Dict[str, Any]]:
    """Build a list of all available agents and their metadata."""

    def make_agent_dict(agent):
        return {
            "name": agent.name,
            "description": getattr(agent, "handoff_description", ""),
            "handoffs": [getattr(h, "agent_name", getattr(h, "name", "")) for h in getattr(agent, "handoffs", [])],
            "tools": [getattr(t, "name", getattr(t, "__name__", "")) for t in getattr(agent, "tools", [])],
            "input_guardrails": [_get_guardrail_name(g) for g in getattr(agent, "input_guardrails", [])],
        }

    return [
        make_agent_dict(triage_agent),
        make_agent_dict(operational_servicing_agent),
        make_agent_dict(loans_agent),
        make_agent_dict(investments_agent),
        make_agent_dict(insurance_agent),
        make_agent_dict(informational_agent),
        make_agent_dict(advisory_agent),
    ]


def _user_message_to_text(message: UserMessageItem) -> str:
    parts: List[str] = []
    for part in message.content:
        text = getattr(part, "text", "")
        if isinstance(text, str):
            parts.append(text)
    return "".join(parts)


def _parse_tool_args(raw_args: Any) -> Any:
    if isinstance(raw_args, str):
        try:
            import json

            return json.loads(raw_args)
        except Exception:
            return raw_args
    return raw_args


@dataclass
class ConversationState:
    conversation_id: Optional[str] = None  # Store OpenAI conversation ID for resuming
    context: BankingAgentContext = field(default_factory=create_initial_context)
    current_agent_name: str = triage_agent.name
    events: List[AgentEvent] = field(default_factory=list)
    guardrails: List[GuardrailCheck] = field(default_factory=list)


class BankingServer(ChatKitServer[dict[str, Any]]):
    def __init__(self) -> None:
        self.store = MemoryStore()
        super().__init__(self.store)
        self.session_store = SessionStore()
        self._state: Dict[str, ConversationState] = {}
        self._sessions: Dict[str, OpenAIConversationsSession] = {}
        self._listeners: Dict[str, list[asyncio.Queue]] = {}
        self._last_event_index: Dict[str, int] = {}
        self._last_snapshot: Dict[str, str] = {}

    def _state_for_thread(self, thread_id: str) -> ConversationState:
        if thread_id not in self._state:
            self._state[thread_id] = ConversationState()
        return self._state[thread_id]

    def _session_for_thread(self, thread_id: str) -> OpenAIConversationsSession:
        """Get or create an OpenAIConversationsSession for a thread."""
        if thread_id not in self._sessions:
            state = self._state_for_thread(thread_id)
            
            # Resume existing conversation if we have a conversation_id stored
            if state.conversation_id:
                session = OpenAIConversationsSession(conversation_id=state.conversation_id)
            else:
                # Create a new conversation
                session = OpenAIConversationsSession()
            
            self._sessions[thread_id] = session
        
        return self._sessions[thread_id]
    
    async def _load_conversation_id_from_store(self, thread_id: str) -> None:
        """Load conversation_id from persistent store into state."""
        state = self._state_for_thread(thread_id)
        if not state.conversation_id:
            conv_id = await self.session_store.load_conversation_id(thread_id)
            if conv_id:
                state.conversation_id = conv_id
    
    async def _save_conversation_id(self, thread_id: str, session: OpenAIConversationsSession, result: Any = None) -> None:
        """Extract and persist the conversation_id for a session.
        
        Uses the same pattern as the example: check _session_id first, then call _get_session_id().
        This ensures we get the correct conversation_id format that can be used to reload sessions.
        """
        state = self._state_for_thread(thread_id)
        
        # Only save if we don't already have it
        if not state.conversation_id:
            conv_id = None
            
            # Try to get conversation_id using get_conversation_id function if available
            if get_conversation_id is not None:
                try:
                    conv_id = await get_conversation_id(session)
                except Exception as e:
                    import traceback
                    print(f"Warning: get_conversation_id failed: {e}")
                    print(traceback.format_exc())
            
            # Use the exact pattern from the example: check _session_id first, then _get_session_id()
            # This is the correct way to get conversation_id that can be used to reload sessions
            if not conv_id:
                try:
                    conv_id = await get_conversation_id_helper(session)
                except Exception as e:
                    import traceback
                    print(f"Warning: Failed to get conversation_id via helper: {e}")
                    print(traceback.format_exc())
            
            # Save if we found a conversation_id
            if conv_id:
                state.conversation_id = conv_id
                # Save to persistent store with current timestamp
                await self.session_store.save_conversation_id(thread_id, conv_id)
                print(f"✓ Saved conversation_id {conv_id} for thread {thread_id}")
            else:
                print(f"⚠ Could not extract conversation_id for thread {thread_id}. Session may not have conversation_id yet.")
                # Don't save a placeholder - wait until we have the real conversation_id

    async def _ensure_thread(
        self, thread_id: Optional[str], context: dict[str, Any]
    ) -> ThreadMetadata:
        if thread_id:
            try:
                return await self.store.load_thread(thread_id, context)
            except NotFoundError:
                pass
        new_thread = ThreadMetadata(id=self.store.generate_thread_id(context), created_at=datetime.now())
        await self.store.save_thread(new_thread, context)
        self._state_for_thread(new_thread.id)
        return new_thread

    async def ensure_thread(self, thread_id: Optional[str], context: dict[str, Any]) -> ThreadMetadata:
        """Public wrapper to ensure a thread exists."""
        return await self._ensure_thread(thread_id, context)

    def _record_guardrails(
        self,
        agent_name: str,
        input_text: str,
        guardrail_results: List[Any],
    ) -> List[GuardrailCheck]:
        checks: List[GuardrailCheck] = []
        timestamp = time.time() * 1000
        agent = _get_agent_by_name(agent_name)
        for guardrail in getattr(agent, "input_guardrails", []):
            result = next((r for r in guardrail_results if r.guardrail == guardrail), None)
            reasoning = ""
            passed = True
            if result:
                info = getattr(result.output, "output_info", None)
                reasoning = getattr(info, "reasoning", "") or reasoning
                passed = not result.output.tripwire_triggered
            checks.append(
                GuardrailCheck(
                    id=uuid4().hex,
                    name=_get_guardrail_name(guardrail),
                    input=input_text,
                    reasoning=reasoning,
                    passed=passed,
                    timestamp=timestamp,
                )
            )
        return checks

    @staticmethod
    def _truncate(val: Any, limit: int = 200) -> Any:
        if isinstance(val, str) and len(val) > limit:
            return val[:limit] + "…"
        return val

    async def _broadcast_delta(self, thread: ThreadMetadata, delta_events: list[AgentEvent]) -> None:
        """Send a delta-only payload (used for transient progress updates)."""
        listeners = self._listeners.get(thread.id, [])
        if not listeners:
            return
        payload = json.dumps({"events_delta": [e.model_dump() for e in delta_events]}, default=str)
        for q in list(listeners):
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                pass

    def _record_events(
        self,
        run_items: List[Any],
        current_agent_name: str,
        thread_id: str,
    ) -> (List[AgentEvent], str):
        events: List[AgentEvent] = []
        active_agent = current_agent_name
        for item in run_items:
            now_ms = time.time() * 1000
            if isinstance(item, MessageOutputItem):
                text = self._truncate(ItemHelpers.text_message_output(item))
                events.append(
                    AgentEvent(
                        id=uuid4().hex,
                        type="message",
                        agent=item.agent.name,
                        content=text,
                        timestamp=now_ms,
                    )
                )
            elif isinstance(item, HandoffOutputItem):
                events.append(
                    AgentEvent(
                        id=uuid4().hex,
                        type="handoff",
                        agent=item.source_agent.name,
                        content=f"{item.source_agent.name} -> {item.target_agent.name}",
                        metadata={"source_agent": item.source_agent.name, "target_agent": item.target_agent.name},
                        timestamp=now_ms,
                    )
                )

                from_agent = item.source_agent
                to_agent = item.target_agent
                ho = next(
                    (
                        h
                        for h in getattr(from_agent, "handoffs", [])
                        if isinstance(h, Handoff) and getattr(h, "agent_name", None) == to_agent.name
                    ),
                    None,
                )
                if ho:
                    fn = ho.on_invoke_handoff
                    fv = fn.__code__.co_freevars
                    cl = fn.__closure__ or []
                    if "on_handoff" in fv:
                        idx = fv.index("on_handoff")
                        if idx < len(cl) and cl[idx].cell_contents:
                            cb = cl[idx].cell_contents
                            cb_name = getattr(cb, "__name__", repr(cb))
                            events.append(
                                AgentEvent(
                                    id=uuid4().hex,
                                    type="tool_call",
                                    agent=to_agent.name,
                                    content=cb_name,
                                    timestamp=now_ms,
                                )
                            )

                active_agent = to_agent.name
            elif isinstance(item, ToolCallItem):
                tool_name = getattr(item.raw_item, "name", None)
                raw_args = getattr(item.raw_item, "arguments", None)
                ev = AgentEvent(
                    id=uuid4().hex,
                    type="tool_call",
                    agent=item.agent.name,
                    content=self._truncate(tool_name or ""),
                    metadata={"tool_args": self._truncate(_parse_tool_args(raw_args))},
                    timestamp=now_ms,
                )
                events.append(ev)
            elif isinstance(item, ToolCallOutputItem):
                ev = AgentEvent(
                    id=uuid4().hex,
                    type="tool_output",
                    agent=item.agent.name,
                    content=self._truncate(str(item.output)),
                    metadata={"tool_result": self._truncate(item.output)},
                    timestamp=now_ms,
                )
                events.append(ev)

        return events, active_agent

    async def respond(
        self,
        thread: ThreadMetadata,
        input_user_message: UserMessageItem | None,
        context: dict[str, Any],
    ) -> AsyncIterator[ThreadStreamEvent]:
        # Load conversation_id from store before getting session
        await self._load_conversation_id_from_store(thread.id)
        
        state = self._state_for_thread(thread.id)
        session = self._session_for_thread(thread.id)
        
        user_text = ""
        if input_user_message is not None:
            user_text = _user_message_to_text(input_user_message)

        previous_context = public_context(state.context)
        chat_context = BankingAgentChatContext(
            thread=thread,
            store=self.store,
            request_context=context,
            state=state.context,
        )
        streamed_items_seen = 0

        # Tell the client which thread to bind runner updates to before streaming starts.
        yield ClientEffectEvent(name="runner_bind_thread", data={"thread_id": thread.id, "ts": time.time()})

        try:
            # Pass session instead of state.input_items - Sessions automatically handles conversation history
            # The session manages conversation history internally, including conversation_id
            result = Runner.run_streamed(
                _get_agent_by_name(state.current_agent_name),
                user_text,  # Just pass the new user message, not the full history
                context=chat_context,
                session=session,
            )
            async for event in stream_agent_response(chat_context, result):
                if isinstance(event, ProgressUpdateEvent) or getattr(event, "type", "") == "progress_update_event":
                    # Ignore progress updates for the Runner panel; ChatKit will handle them separately.
                    continue
                # If this is a run-item event, convert and broadcast immediately.
                if hasattr(event, "item"):
                    try:
                        run_item = getattr(event, "item")
                        new_events, active_agent = self._record_events(
                            [run_item], state.current_agent_name, thread.id
                        )
                        if new_events:
                            state.events.extend(new_events)
                            state.current_agent_name = active_agent
                            await self._broadcast_state(thread, context)
                            yield ClientEffectEvent(
                                name="runner_state_update",
                                data={"thread_id": thread.id, "ts": time.time()},
                            )
                            yield ClientEffectEvent(
                                name="runner_event_delta",
                                data={
                                    "thread_id": thread.id,
                                    "ts": time.time(),
                                    "events": [e.model_dump() for e in new_events],
                                },
                            )
                    except Exception as err:
                        pass
                yield event
                new_items = result.new_items[streamed_items_seen:]
                if new_items:
                    new_events, active_agent = self._record_events(
                        new_items, state.current_agent_name, thread.id
                    )
                    state.events.extend(new_events)
                    state.current_agent_name = active_agent
                    streamed_items_seen += len(new_items)
                    await self._broadcast_state(thread, context)
                    yield ClientEffectEvent(
                        name="runner_state_update",
                        data={"thread_id": thread.id, "ts": time.time()},
                    )
                    yield ClientEffectEvent(
                        name="runner_event_delta",
                        data={
                            "thread_id": thread.id,
                            "ts": time.time(),
                            "events": [e.model_dump() for e in new_events],
                        },
                    )
        except MaxTurnsExceeded:
            # Save conversation_id even on MaxTurnsExceeded
            await self._save_conversation_id(thread.id, session, None)
            await self._broadcast_state(thread, context)
        except InputGuardrailTripwireTriggered as exc:
            failed_guardrail = exc.guardrail_result.guardrail
            gr_output = exc.guardrail_result.output.output_info
            reasoning = getattr(gr_output, "reasoning", "")
            timestamp = time.time() * 1000
            checks: List[GuardrailCheck] = []
            for guardrail in _get_agent_by_name(state.current_agent_name).input_guardrails:
                checks.append(
                    GuardrailCheck(
                        id=uuid4().hex,
                        name=_get_guardrail_name(guardrail),
                        input=user_text,
                        reasoning=reasoning if guardrail == failed_guardrail else "",
                        passed=guardrail != failed_guardrail,
                        timestamp=timestamp,
                    )
                )
            state.guardrails = checks
            refusal = "Sorry, I can only help with banking-related questions in this demo."
            
            # Manually add items to session for guardrail refusal case
            await session.add_items([
                {"role": "user", "content": user_text},
                {"role": "assistant", "content": refusal}
            ])
            
            yield ThreadItemDoneEvent(
                item=AssistantMessageItem(
                    id=self.store.generate_item_id("message", thread, context),
                    thread_id=thread.id,
                    created_at=datetime.now(),
                    content=[AssistantMessageContent(text=refusal)],
                )
            )
            # Save conversation_id after guardrail refusal
            await self._save_conversation_id(thread.id, session, None)
            return
        # Sessions automatically handle state - no need for result.to_input_list()
        remaining_items = result.new_items[streamed_items_seen:]
        new_events, active_agent = self._record_events(remaining_items, state.current_agent_name, thread.id)
        state.events.extend(new_events)
        final_agent_name = active_agent
        try:
            final_agent_name = result.last_agent.name
        except Exception:
            pass
        state.current_agent_name = final_agent_name
        state.guardrails = self._record_guardrails(
            agent_name=state.current_agent_name,
            input_text=user_text,
            guardrail_results=result.input_guardrail_results,
        )

        new_context = public_context(state.context)
        changes = {k: new_context[k] for k in new_context if previous_context.get(k) != new_context[k]}
        if changes:
            state.events.append(
                AgentEvent(
                    id=uuid4().hex,
                    type="context_update",
                    agent=state.current_agent_name,
                    content="",
                    metadata={"changes": changes},
                    timestamp=time.time() * 1000,
                )
            )
        # Save conversation_id after interaction if we don't have it yet
        # Also pass the result in case it has conversation_id info
        await self._save_conversation_id(thread.id, session, result)
        
        await self._broadcast_state(thread, context)
        yield ClientEffectEvent(
            name="runner_state_update",
            data={"thread_id": thread.id, "ts": time.time()},
        )
        if new_events:
            yield ClientEffectEvent(
                name="runner_event_delta",
                data={
                    "thread_id": thread.id,
                    "ts": time.time(),
                    "events": [e.model_dump() for e in new_events],
                },
            )

    async def action(
        self,
        thread: ThreadMetadata,
        action: Action[str, Any],
        sender: WidgetItem | None,
        context: dict[str, Any],
    ) -> AsyncIterator[ThreadStreamEvent]:
        # No client-handled actions in this demo.
        if False:
            yield

    async def snapshot(self, thread_id: Optional[str], context: dict[str, Any]) -> Dict[str, Any]:
        thread = await self._ensure_thread(thread_id, context)
        state = self._state_for_thread(thread.id)
        return {
            "thread_id": thread.id,
            "current_agent": state.current_agent_name,
            "context": public_context(state.context),
            "agents": _build_agents_list(),
            "events": [e.model_dump() for e in state.events],
            "guardrails": [g.model_dump() for g in state.guardrails],
        }
    
    async def get_all_sessions(self, context: dict[str, Any]) -> Dict[str, Any]:
        """Get all stored sessions with their conversation_ids and timestamps."""
        all_sessions = await self.session_store.get_all_sessions()
        
        # Convert to list format expected by frontend
        sessions_list = []
        for thread_id, session_data in all_sessions.items():
            conv_id = session_data.get("conversation_id")
            # Only include sessions with valid conversation_ids (not placeholders)
            if conv_id and not conv_id.startswith("thread_"):
                sessions_list.append({
                    "thread_id": thread_id,
                    "conversation_id": conv_id,
                    "timestamp": session_data.get("timestamp"),
                })
        
        # Sort by timestamp descending (most recent first)
        sessions_list.sort(key=lambda x: x.get("timestamp") or "", reverse=True)
        
        return {
            "sessions": sessions_list,
        }
    
    async def get_thread_id_from_conversation_id(self, conversation_id: str, context: dict[str, Any]) -> Optional[str]:
        """Find the thread_id that corresponds to a given conversation_id."""
        all_sessions = await self.session_store.get_all_sessions()
        for thread_id, session_data in all_sessions.items():
            if session_data.get("conversation_id") == conversation_id:
                return thread_id
        return None
    
    async def get_session_details(self, conversation_id: str, context: dict[str, Any]) -> Dict[str, Any]:
        """Get formatted session details by conversation_id."""
        try:
            # Load the session by conversation_id
            session = OpenAIConversationsSession(conversation_id=conversation_id)
            
            # Get all items from the session
            items = await session.get_items()
            
            # Format items into a readable structure
            formatted_items = []
            
            def extract_content(content):
                """Extract text content from various formats."""
                if isinstance(content, str):
                    return content
                elif isinstance(content, list):
                    # Handle list of content parts (e.g., [{"type": "text", "text": "..."}])
                    texts = []
                    for part in content:
                        if isinstance(part, dict):
                            if part.get("type") == "text" and "text" in part:
                                texts.append(part["text"])
                            elif "text" in part:
                                texts.append(part["text"])
                            elif "content" in part:
                                texts.append(extract_content(part["content"]))
                        elif isinstance(part, str):
                            texts.append(part)
                    return "\n".join(texts)
                else:
                    return str(content) if content else ""
            
            for item in items:
                # Handle different item types
                if isinstance(item, dict):
                    role = item.get("role", "unknown")
                    content = item.get("content", "")
                    content_text = extract_content(content)
                    
                    if role == "user":
                        formatted_items.append({
                            "type": "user",
                            "content": content_text,
                        })
                    elif role == "assistant":
                        # Check if it's a tool call or regular message
                        if "tool_calls" in item and item["tool_calls"]:
                            # It's a tool call
                            for tool_call in item["tool_calls"]:
                                tool_name = tool_call.get("function", {}).get("name", "unknown_tool")
                                tool_args = tool_call.get("function", {}).get("arguments", "{}")
                                formatted_items.append({
                                    "type": "tool_call",
                                    "tool_name": tool_name,
                                    "tool_args": tool_args if isinstance(tool_args, str) else json.dumps(tool_args),
                                })
                        # Also add the assistant message if there's text content
                        if content_text:
                            formatted_items.append({
                                "type": "assistant",
                                "content": content_text,
                            })
                    elif role == "tool":
                        # Tool output
                        tool_call_id = item.get("tool_call_id", "")
                        tool_name = item.get("name", "unknown_tool")
                        tool_output = item.get("content", "")
                        formatted_items.append({
                            "type": "tool_output",
                            "tool_name": tool_name,
                            "tool_call_id": tool_call_id,
                            "content": extract_content(tool_output),
                        })
                    # Check for handoff indicators in metadata or special fields
                    elif role == "system" or "handoff" in str(item).lower():
                        # Check if this might be a handoff indicator
                        if "handoff" in str(item).lower() or "target_agent" in item:
                            formatted_items.append({
                                "type": "handoff",
                                "content": item.get("content", str(item)),
                            })
                else:
                    # Handle non-dict items (fallback)
                    item_str = str(item)
                    if "handoff" in item_str.lower():
                        formatted_items.append({
                            "type": "handoff",
                            "content": item_str,
                        })
                    else:
                        formatted_items.append({
                            "type": "unknown",
                            "content": item_str,
                        })
            
            return {
                "conversation_id": conversation_id,
                "items": formatted_items,
            }
        except Exception as e:
            import traceback
            print(f"Error loading session details for {conversation_id}: {e}")
            print(traceback.format_exc())
            return {
                "conversation_id": conversation_id,
                "error": str(e),
                "items": [],
            }

    # -- Streaming state updates to UI listeners ---------------------------------
    def _register_listener(self, thread_id: str) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue()
        self._listeners.setdefault(thread_id, []).append(q)
        # Push last snapshot if available so late listeners get current state immediately.
        last = self._last_snapshot.get(thread_id)
        if last:
            try:
                q.put_nowait(last)
            except asyncio.QueueFull:
                pass
        return q

    def register_listener(self, thread_id: str) -> asyncio.Queue:
        """Public wrapper for listener registration."""
        return self._register_listener(thread_id)

    def _unregister_listener(self, thread_id: str, queue: asyncio.Queue) -> None:
        listeners = self._listeners.get(thread_id, [])
        if queue in listeners:
            listeners.remove(queue)
        if not listeners and thread_id in self._listeners:
            self._listeners.pop(thread_id, None)

    def unregister_listener(self, thread_id: str, queue: asyncio.Queue) -> None:
        """Public wrapper for listener cleanup."""
        self._unregister_listener(thread_id, queue)

    async def _broadcast_state(self, thread: ThreadMetadata, context: dict[str, Any]) -> None:
        listeners = self._listeners.get(thread.id, [])
        if not listeners:
            return
        snap = await self.snapshot(thread.id, context)
        # Compute delta of new events since last broadcast to reduce payloads
        last_idx = self._last_event_index.get(thread.id, 0)
        total_events = len(snap.get("events", []))
        delta = snap.get("events", [])[last_idx:] if total_events >= last_idx else snap.get("events", [])
        self._last_event_index[thread.id] = total_events
        payload_obj = {
            **snap,
            "events_delta": delta,
        }
        payload = json.dumps(payload_obj, default=str)
        self._last_snapshot[thread.id] = payload
        for q in list(listeners):
            try:
                q.put_nowait(payload)
            except asyncio.QueueFull:
                pass

from __future__ import annotations as _annotations

import json
import os
from typing import Any, Dict

from chatkit.server import StreamingResult
from fastapi import Depends, FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response, StreamingResponse

from banking.agents import (
    advisory_agent,
    informational_agent,
    insurance_agent,
    investments_agent,
    loans_agent,
    operational_servicing_agent,
    triage_agent,
)
from banking.context import (
    BankingAgentChatContext,
    BankingAgentContext,
    create_initial_context,
    public_context,
)
from server import BankingServer

app = FastAPI()

# Disable tracing for zero data retention orgs
os.environ.setdefault("OPENAI_TRACING_DISABLED", "1")

# CORS configuration (adjust as needed for deployment)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

chat_server = BankingServer()


def get_server() -> BankingServer:
    return chat_server


@app.post("/chatkit")
async def chatkit_endpoint(
    request: Request, server: BankingServer = Depends(get_server)
) -> Response:
    payload = await request.body()
    result = await server.process(payload, {"request": request})
    if isinstance(result, StreamingResult):
        return StreamingResponse(result, media_type="text/event-stream")
    if hasattr(result, "json"):
        return Response(content=result.json, media_type="application/json")
    return Response(content=result)


@app.get("/chatkit/state")
async def chatkit_state(
    thread_id: str = Query(...),
    server: BankingServer = Depends(get_server),
) -> Dict[str, Any]:
    return await server.snapshot(thread_id, {"request": None})


@app.get("/chatkit/bootstrap")
async def chatkit_bootstrap(
    server: BankingServer = Depends(get_server),
) -> Dict[str, Any]:
    return await server.snapshot(None, {"request": None})


@app.get("/chatkit/state/stream")
async def chatkit_state_stream(
    thread_id: str = Query(...),
    server: BankingServer = Depends(get_server),
):
    thread = await server.ensure_thread(thread_id, {"request": None})
    queue = server.register_listener(thread.id)

    async def event_generator():
        try:
            initial = await server.snapshot(thread.id, {"request": None})
            yield f"data: {json.dumps(initial, default=str)}\n\n"
            while True:
                data = await queue.get()
                yield f"data: {data}\n\n"
        finally:
            server.unregister_listener(thread.id, queue)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


@app.get("/chatkit/sessions")
async def get_all_sessions(
    server: BankingServer = Depends(get_server),
) -> Dict[str, Any]:
    """Get all stored sessions with conversation_ids and timestamps."""
    return await server.get_all_sessions({"request": None})


@app.get("/chatkit/sessions/{conversation_id}")
async def get_session_details(
    conversation_id: str,
    server: BankingServer = Depends(get_server),
) -> Dict[str, Any]:
    """Get formatted session details by conversation_id."""
    return await server.get_session_details(conversation_id, {"request": None})


@app.get("/health")
async def health_check() -> Dict[str, str]:
    return {"status": "healthy"}


__all__ = [
    "BankingAgentChatContext",
    "BankingAgentContext",
    "app",
    "chat_server",
    "create_initial_context",
    "public_context",
    "triage_agent",
    "operational_servicing_agent",
    "loans_agent",
    "investments_agent",
    "insurance_agent",
    "informational_agent",
    "advisory_agent",
]

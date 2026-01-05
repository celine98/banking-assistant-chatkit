"use client";

import { useState } from "react";
import { Bot, History, ArrowLeft } from "lucide-react";
import type { Agent, AgentEvent, GuardrailCheck } from "@/lib/types";
import { AgentsList } from "./agents-list";
import { Guardrails } from "./guardrails";
import { ConversationContext } from "./conversation-context";
import { RunnerOutput } from "./runner-output";
import { SessionHistory } from "./session-history";
import { SessionDetails } from "./session-details";

interface AgentPanelProps {
  agents: Agent[];
  currentAgent: string;
  events: AgentEvent[];
  guardrails: GuardrailCheck[];
  context: Record<string, any>;
}

export function AgentPanel({
  agents,
  currentAgent,
  events,
  guardrails,
  context,
}: AgentPanelProps) {
  const [showSessionHistory, setShowSessionHistory] = useState(false);
  const [selectedConversationId, setSelectedConversationId] = useState<string | null>(null);
  const activeAgent = agents.find((a) => a.name === currentAgent);
  const runnerEvents = events.filter(
    (e) => e.type !== "message" && e.type !== "progress_update"
  );
  
  const handleSessionClick = (conversationId: string) => {
    setSelectedConversationId(conversationId);
  };
  
  const handleBackToHistory = () => {
    setSelectedConversationId(null);
  };

  return (
    <div className="w-3/5 h-full flex flex-col border-r border-gray-200 bg-white rounded-xl shadow-sm">
      <div className="bg-blue-600 text-white h-12 px-4 flex items-center gap-3 shadow-sm rounded-t-xl">
        {showSessionHistory ? (
          <ArrowLeft 
            className="h-5 w-5 cursor-pointer hover:opacity-80" 
            onClick={() => {
              setShowSessionHistory(false);
              setSelectedConversationId(null);
            }}
          />
        ) : (
          <Bot className="h-5 w-5" />
        )}
        <h1 className="font-semibold text-sm sm:text-base lg:text-lg">
          {selectedConversationId
            ? "Session Details"
            : showSessionHistory
            ? "Session History"
            : "Agent View"}
        </h1>
        <span className="ml-auto flex items-center gap-3">
          {!showSessionHistory && (
            <button
              onClick={() => setShowSessionHistory(true)}
              className="text-xs font-light tracking-wide opacity-80 hover:opacity-100 flex items-center gap-1 px-2 py-1 rounded hover:bg-blue-700 transition-colors"
              title="View Session History"
            >
              <History className="h-3 w-3" />
              View Session History
            </button>
          )}
          <span className="text-xs font-light tracking-wide opacity-80">
            Bank&nbsp;Co.
          </span>
        </span>
      </div>

      <div className="flex-1 overflow-y-auto p-6 bg-gray-50/50">
        {showSessionHistory ? (
          selectedConversationId ? (
            <SessionDetails
              conversationId={selectedConversationId}
              onBack={handleBackToHistory}
            />
          ) : (
            <SessionHistory onSessionClick={handleSessionClick} />
          )
        ) : (
          <>
            <AgentsList agents={agents} currentAgent={currentAgent} />
            <ConversationContext context={context} />
            <Guardrails
              guardrails={guardrails}
              inputGuardrails={activeAgent?.input_guardrails ?? []}
            />
            <RunnerOutput runnerEvents={runnerEvents} />
          </>
        )}
      </div>
    </div>
  );
}

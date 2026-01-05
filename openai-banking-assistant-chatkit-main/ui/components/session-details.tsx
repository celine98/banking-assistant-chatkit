"use client";

import { useEffect, useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { fetchSessionDetails } from "@/lib/api";

interface SessionItem {
  type: "user" | "assistant" | "tool_call" | "tool_output" | "handoff" | "unknown";
  content?: string;
  tool_name?: string;
  tool_args?: string;
  tool_call_id?: string;
}

interface SessionDetailsProps {
  conversationId: string;
  onBack: () => void;
}

export function SessionDetails({ conversationId, onBack }: SessionDetailsProps) {
  const [items, setItems] = useState<SessionItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const loadSessionDetails = async () => {
      try {
        setLoading(true);
        const data = await fetchSessionDetails(conversationId);
        if (data && data.items) {
          setItems(data.items);
        } else if (data && data.error) {
          setError(data.error);
        } else {
          setError("Failed to load session details");
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Unknown error");
      } finally {
        setLoading(false);
      }
    };

    void loadSessionDetails();
  }, [conversationId]);

  const formatToolArgs = (args: string | undefined) => {
    if (!args) return "";
    try {
      const parsed = JSON.parse(args);
      return JSON.stringify(parsed, null, 2);
    } catch {
      return args;
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center p-8">
        <div className="text-gray-500">Loading session details...</div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="space-y-4">
        <button
          onClick={onBack}
          className="text-blue-600 hover:text-blue-800 text-sm font-medium"
        >
          ← Back to Session History
        </button>
        <div className="flex items-center justify-center p-8">
          <div className="text-red-500">Error: {error}</div>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <button
        onClick={onBack}
        className="text-blue-600 hover:text-blue-800 text-sm font-medium"
      >
        ← Back to Session History
      </button>
      <Card>
        <CardHeader>
          <CardTitle>Session Details</CardTitle>
          <div className="text-xs text-gray-500 font-mono mt-2">
            Conversation ID: {conversationId}
          </div>
        </CardHeader>
        <CardContent>
          <div className="space-y-4">
            {items.length === 0 ? (
              <div className="text-gray-500 text-center py-8">
                No items found in this session
              </div>
            ) : (
              <div className="space-y-3">
                {items.map((item, index) => (
                  <div
                    key={index}
                    className="border rounded-lg p-4 bg-white"
                  >
                    {item.type === "user" && (
                      <div className="space-y-1">
                        <div className="text-xs font-semibold text-blue-600 uppercase tracking-wide">
                          User
                        </div>
                        <div className="text-sm text-gray-900 whitespace-pre-wrap">
                          {item.content}
                        </div>
                      </div>
                    )}
                    {item.type === "assistant" && (
                      <div className="space-y-1">
                        <div className="text-xs font-semibold text-green-600 uppercase tracking-wide">
                          Assistant
                        </div>
                        <div className="text-sm text-gray-900 whitespace-pre-wrap">
                          {item.content}
                        </div>
                      </div>
                    )}
                    {item.type === "tool_call" && (
                      <div className="space-y-1">
                        <div className="text-xs font-semibold text-purple-600 uppercase tracking-wide">
                          Tool Call
                        </div>
                        <div className="text-sm font-medium text-gray-900">
                          {item.tool_name}
                        </div>
                        {item.tool_args && (
                          <div className="text-xs text-gray-600 font-mono bg-gray-50 p-2 rounded mt-1 overflow-x-auto">
                            <pre className="whitespace-pre-wrap break-words">
                              {formatToolArgs(item.tool_args)}
                            </pre>
                          </div>
                        )}
                      </div>
                    )}
                    {item.type === "tool_output" && (
                      <div className="space-y-1">
                        <div className="text-xs font-semibold text-orange-600 uppercase tracking-wide">
                          Tool Output
                        </div>
                        <div className="text-sm font-medium text-gray-900">
                          {item.tool_name}
                        </div>
                        {item.content && (
                          <div className="text-xs text-gray-600 font-mono bg-gray-50 p-2 rounded mt-1 overflow-x-auto">
                            <pre className="whitespace-pre-wrap break-words">
                              {item.content}
                            </pre>
                          </div>
                        )}
                      </div>
                    )}
                    {item.type === "handoff" && (
                      <div className="space-y-1">
                        <div className="text-xs font-semibold text-indigo-600 uppercase tracking-wide">
                          Handoff
                        </div>
                        <div className="text-sm text-gray-900">
                          {item.content}
                        </div>
                      </div>
                    )}
                    {item.type === "unknown" && (
                      <div className="space-y-1">
                        <div className="text-xs font-semibold text-gray-600 uppercase tracking-wide">
                          Unknown
                        </div>
                        <div className="text-sm text-gray-900">
                          {item.content}
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}


"use client";

import { useEffect, useState } from "react";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { fetchAllSessions } from "@/lib/api";

interface Session {
  thread_id: string;
  conversation_id: string | null;
  timestamp: string | null;
}

interface SessionHistoryProps {
  onSessionClick?: (conversationId: string) => void;
}

export function SessionHistory({ onSessionClick }: SessionHistoryProps) {
  const [sessions, setSessions] = useState<Session[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const loadSessions = async () => {
      try {
        setLoading(true);
        const data = await fetchAllSessions();
        if (data && data.sessions) {
          setSessions(data.sessions);
        } else {
          setError("Failed to load sessions");
        }
      } catch (err) {
        setError(err instanceof Error ? err.message : "Unknown error");
      } finally {
        setLoading(false);
      }
    };

    void loadSessions();
  }, []);

  const formatTimestamp = (timestamp: string | null) => {
    if (!timestamp) return "N/A";
    try {
      const date = new Date(timestamp);
      return date.toLocaleString();
    } catch {
      return timestamp;
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center p-8">
        <div className="text-gray-500">Loading sessions...</div>
      </div>
    );
  }

  if (error) {
    return (
      <div className="flex items-center justify-center p-8">
        <div className="text-red-500">Error: {error}</div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Session History</CardTitle>
        </CardHeader>
        <CardContent>
          <div className="space-y-2">
            {sessions.length === 0 ? (
              <div className="text-gray-500 text-center py-8">
                No sessions found
              </div>
            ) : (
              <div className="space-y-2">
                {sessions.map((session) => (
                  <div
                    key={session.thread_id}
                    className="border rounded-lg p-4 hover:bg-gray-50 transition-colors"
                  >
                    <div className="flex flex-col space-y-2">
                      <div className="flex items-center justify-between">
                        <div className="font-medium text-sm text-gray-900">
                          Thread ID:{" "}
                          <span className="font-mono text-xs">
                            {session.thread_id}
                          </span>
                        </div>
                        <div className="text-xs text-gray-500">
                          {formatTimestamp(session.timestamp)}
                        </div>
                      </div>
                      {session.conversation_id && (
                        <div className="text-xs text-gray-600">
                          Conversation ID:{" "}
                          <span
                            className={`font-mono ${
                              onSessionClick
                                ? "text-blue-600 hover:text-blue-800 cursor-pointer underline"
                                : ""
                            }`}
                            onClick={() => {
                              if (onSessionClick && session.conversation_id) {
                                onSessionClick(session.conversation_id);
                              }
                            }}
                          >
                            {session.conversation_id}
                          </span>
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
          <div className="mt-4 text-xs text-gray-500 text-center">
            Total: {sessions.length} session{sessions.length !== 1 ? "s" : ""}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}


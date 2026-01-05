// Fetch ChatKit thread state for the Agent panel
export async function fetchThreadState(threadId: string) {
  try {
    const res = await fetch(`/chatkit/state?thread_id=${encodeURIComponent(threadId)}`);
    if (!res.ok) throw new Error(`State API error: ${res.status}`);
    return res.json();
  } catch (err) {
    console.error("Error fetching thread state:", err);
    return null;
  }
}

export async function fetchBootstrapState() {
  try {
    const res = await fetch(`/chatkit/bootstrap`);
    if (!res.ok) throw new Error(`Bootstrap API error: ${res.status}`);
    return res.json();
  } catch (err) {
    console.error("Error bootstrapping state:", err);
    return null;
  }
}

export async function fetchAllSessions() {
  try {
    const res = await fetch(`/chatkit/sessions`);
    if (!res.ok) throw new Error(`Sessions API error: ${res.status}`);
    return res.json();
  } catch (err) {
    console.error("Error fetching sessions:", err);
    return null;
  }
}

export async function fetchSessionDetails(conversationId: string) {
  try {
    const res = await fetch(`/chatkit/sessions/${encodeURIComponent(conversationId)}`);
    if (!res.ok) throw new Error(`Session details API error: ${res.status}`);
    return res.json();
  } catch (err) {
    console.error("Error fetching session details:", err);
    return null;
  }
}

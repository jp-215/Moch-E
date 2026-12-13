import { useMemo, useRef, useState, type FormEvent } from "react";
import { useLocation, useMatch } from "react-router-dom";
import { useAuth } from "../auth/AuthProvider";
import { btnPrimary, inputCls } from "../components/Form";
import { getMeshClient } from "./MeshClient";

interface ChatMessage {
  id: string;
  from: "me" | "mesh";
  text: string;
  error?: boolean;
}

/** Floating chat button + right-side drawer on every authenticated page (§11). */
export default function ChatDrawer() {
  const { activeRole } = useAuth();
  const location = useLocation();
  const projectMatch = useMatch("/p/:projectId/*");
  const projectId = projectMatch?.params.projectId;

  const [open, setOpen] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const conversationId = useMemo(() => crypto.randomUUID(), []);
  const client = useMemo(() => getMeshClient(), []);
  const nextId = useRef(0);

  function id(): string {
    nextId.current += 1;
    return String(nextId.current);
  }

  async function send(e: FormEvent) {
    e.preventDefault();
    const text = input.trim();
    if (!text || busy || !activeRole) return;
    setInput("");
    setMessages((m) => [...m, { id: id(), from: "me", text }]);
    const replyId = id();
    setMessages((m) => [...m, { id: replyId, from: "mesh", text: "" }]);
    setBusy(true);
    try {
      const stream = client.send({
        conversationId,
        text,
        context: {
          role: activeRole,
          ...(projectId ? { projectId } : {}),
          route: location.pathname,
        },
      });
      for await (const event of stream) {
        if (event.type === "token") {
          setMessages((m) =>
            m.map((msg) => (msg.id === replyId ? { ...msg, text: msg.text + event.text } : msg)),
          );
        } else if (event.type === "message") {
          setMessages((m) =>
            m.map((msg) => (msg.id === replyId ? { ...msg, text: event.text } : msg)),
          );
        } else if (event.type === "error") {
          setMessages((m) =>
            m.map((msg) =>
              msg.id === replyId ? { ...msg, text: event.message, error: true } : msg,
            ),
          );
        } else if (event.type === "done") {
          break;
        }
      }
    } catch (err) {
      setMessages((m) =>
        m.map((msg) => (msg.id === replyId ? { ...msg, text: String(err), error: true } : msg)),
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <button
        aria-label="Open chat"
        onClick={() => setOpen((o) => !o)}
        className="fixed bottom-5 right-5 z-40 rounded-full bg-slate-900 px-4 py-3 text-sm font-medium text-white shadow-lg hover:bg-slate-700"
      >
        {open ? "Close chat" : "Chat"}
      </button>
      {open && (
        <aside className="fixed bottom-0 right-0 top-0 z-30 flex w-full max-w-sm flex-col border-l border-slate-200 bg-white shadow-xl">
          <header className="border-b border-slate-200 px-4 py-3">
            <h2 className="text-sm font-semibold text-slate-900">Moch-E assistant</h2>
            <p className="text-xs text-slate-500">Talks to the agentic mesh.</p>
          </header>
          <div className="flex-1 space-y-3 overflow-y-auto p-4">
            {messages.length === 0 && (
              <p className="text-sm text-slate-500">Ask anything about this project.</p>
            )}
            {messages.map((m) => (
              <div key={m.id} className={m.from === "me" ? "text-right" : "text-left"}>
                <span
                  className={`inline-block max-w-[85%] whitespace-pre-wrap rounded-lg px-3 py-2 text-sm ${
                    m.from === "me"
                      ? "bg-slate-900 text-white"
                      : m.error
                        ? "bg-red-50 text-red-700"
                        : "bg-slate-100 text-slate-800"
                  }`}
                >
                  {m.text || "…"}
                </span>
              </div>
            ))}
          </div>
          <form onSubmit={(e) => void send(e)} className="flex gap-2 border-t border-slate-200 p-3">
            <input
              className={inputCls}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Type a message…"
            />
            <button type="submit" className={btnPrimary} disabled={busy || !input.trim()}>
              Send
            </button>
          </form>
        </aside>
      )}
    </>
  );
}

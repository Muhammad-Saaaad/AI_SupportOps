import { useEffect, useRef, useState } from "react";
import { PackageSearch, RotateCcw, PackageX, ShieldCheck, Send } from "lucide-react";
import { Link, useLocation } from "react-router-dom";
import { api } from "../../lib/api.js";
import { humanize } from "../../lib/format.js";
import { useAsync } from "../../lib/useAsync.js";
import { Badge, Field } from "../../components/ui.jsx";

/** Shows one agent result: the drafted reply plus what happened to the ticket. */
export function AgentReply({ result, ticketHref }) {
  const reply =
    result.draft_response ||
    "Thanks, we've received your message. A member of our team will follow up.";
  return (
    <div className="agent-reply">
      <p className="reply-text">{reply}</p>
      {(result.ticket_id || result.human_approval_required) && (
        <div className="reply-meta">
          {result.ticket_id && (
            <span>
              Request{" "}
              {ticketHref ? <Link to={ticketHref(result.ticket_id)}>{result.ticket_id}</Link> : result.ticket_id}
            </span>
          )}
          {result.category && <Badge value="plain">{humanize(result.category)}</Badge>}
          {result.human_approval_required && (
            <Badge value="pending">A person will review this</Badge>
          )}
        </div>
      )}
    </div>
  );
}

export default function Assistant() {
  const { data: orders } = useAsync(() => api.orders(), []);
  const [messages, setMessages] = useState([]);
  const location = useLocation();
  const [text, setText] = useState(location.state?.message || "");
  const [orderId, setOrderId] = useState(location.state?.orderId || "");
  const [busy, setBusy] = useState(false);
  const endRef = useRef(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages, busy]);

  async function send(e) {
    e.preventDefault();
    const message = text.trim();
    if (!message || busy) return;
    setMessages((m) => [...m, { from: "me", text: message, orderId }]);
    setText("");
    setBusy(true);
    try {
      const result = await api.ask({ message, order_id: orderId || null });
      setMessages((m) => [...m, { from: "agent", result }]);
    } catch (err) {
      setMessages((m) => [...m, { from: "error", text: err.message }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="chat">
      <header className="chat-head">
        {messages.length === 0 && <img src="/cartnest-assistant.png" alt="" />}
        <h1>Ask for help</h1>
        <p className="lede">
          Ask about orders, returns or products. A person reviews any changes to your order.
        </p>
      </header>

      <div className="chat-log" aria-live="polite">
        {messages.length === 0 && (
          <div className="chat-hints">
            {[
              [PackageSearch, "Where is my order?"],
              [RotateCcw, "How do I start a return?"],
              [PackageX, "My item arrived damaged."],
              [ShieldCheck, "How do I check my warranty?"],
            ].map(([Icon, hint]) => (
              <button key={hint} type="button" className="hint" onClick={() => setText(hint)}>
                <Icon size={18} /> {hint}
              </button>
            ))}
          </div>
        )}
        {messages.map((m, i) =>
          m.from === "me" ? (
            <div key={i} className="bubble bubble-me">
              {m.text}
              {m.orderId && <span className="bubble-tag">about {m.orderId}</span>}
            </div>
          ) : m.from === "agent" ? (
            <div key={i} className="bubble bubble-agent">
              <AgentReply result={m.result} ticketHref={(id) => `/portal/tickets/${id}`} />
            </div>
          ) : (
            <div key={i} className="bubble bubble-error" role="alert">
              {m.text}
            </div>
          )
        )}
        {busy && (
          <div className="bubble bubble-agent typing" aria-label="Assistant is replying">
            <span />
            <span />
            <span />
          </div>
        )}
        <div ref={endRef} />
      </div>

      <form className="chat-compose" onSubmit={send}>
        <Field label="About an order (optional)">
          <select value={orderId} onChange={(e) => setOrderId(e.target.value)}>
            <option value="">No specific order</option>
            {(orders || []).map((o) => (
              <option key={o.order_id} value={o.order_id}>
                {o.order_id} · {humanize(o.order_status)}
              </option>
            ))}
          </select>
        </Field>
        <div className="compose-row">
          <textarea
            rows={2}
            placeholder="Describe what you need"
            value={text}
            maxLength={5000}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) send(e);
            }}
            aria-label="Your message"
          />
          <button className="btn btn-primary" disabled={busy || !text.trim()}>
            <Send size={17} /> Send
          </button>
        </div>
      </form>
    </div>
  );
}

import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../../lib/api.js";
import { TICKET_STATUSES, formatDate, humanize, timeAgo } from "../../lib/format.js";
import { useAsync } from "../../lib/useAsync.js";
import { Badge, Empty, ErrorNote, Field, Loading, PageHead, useToast } from "../../components/ui.jsx";
import { TicketContext } from "./TicketContext.jsx";

const FILTERS = [
  ["pending", "Waiting"],
  ["approved", "Approved"],
  ["rejected", "Rejected"],
  ["", "All"],
];

const PRIORITY_RANK = { high: 0, medium: 1, low: 2 };

function DecisionBar({ approval, onDone }) {
  const toast = useToast();
  const [note, setNote] = useState("");
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    setNote("");
    setStatus("");
    setError(null);
  }, [approval.id]);

  async function decide(decision) {
    setBusy(decision);
    setError(null);
    try {
      await api.reviewApproval(approval.id, {
        decision,
        note: note.trim() || null,
        ticket_status: status || null,
      });
      toast(decision === "approved" ? "Approved" : "Rejected", decision === "approved" ? "good" : "danger");
      window.dispatchEvent(new Event("approvals:changed"));
      onDone();
    } catch (err) {
      setError(err);
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="decision" aria-label="Your decision">
      <h3>Your decision</h3>
      <Field label="Note for the record (optional)">
        <textarea
          rows={2}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="Why you approved or rejected this"
        />
      </Field>
      <Field label="Move ticket to" hint="Leave as default to use Approved or Rejected">
        <select value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">Default</option>
          {TICKET_STATUSES.map((s) => (
            <option key={s} value={s}>
              {humanize(s)}
            </option>
          ))}
        </select>
      </Field>
      <ErrorNote error={error} />
      <div className="decision-actions">
        <button className="btn btn-danger-outline" disabled={Boolean(busy)} onClick={() => decide("rejected")}>
          {busy === "rejected" ? "Rejecting…" : "Reject"}
        </button>
        <button className="btn btn-primary" disabled={Boolean(busy)} onClick={() => decide("approved")}>
          {busy === "approved" ? "Approving…" : "Approve"}
        </button>
      </div>
    </section>
  );
}

export default function Approvals() {
  const { approvalId } = useParams();
  const navigate = useNavigate();
  const [filter, setFilter] = useState("pending");
  const [refreshKey, setRefreshKey] = useState(0);
  const { data, error, loading, reload } = useAsync(
    () => api.approvals({ decision: filter || undefined }),
    [filter]
  );

  const list = [...(data || [])].sort((a, b) => {
    if (filter !== "pending") return 0;
    const pa = PRIORITY_RANK[a.ticket?.priority?.toLowerCase()] ?? 3;
    const pb = PRIORITY_RANK[b.ticket?.priority?.toLowerCase()] ?? 3;
    return pa - pb || new Date(a.created_at) - new Date(b.created_at);
  });
  const selected = list.find((a) => String(a.id) === approvalId) || (approvalId ? null : list[0]);

  async function afterDecision() {
    const fresh = await reload();
    setRefreshKey((k) => k + 1);
    const next = (fresh || []).find((a) => a.decision === "pending" && a.id !== selected?.id);
    navigate(next && filter === "pending" ? `/admin/approvals/${next.id}` : "/admin/approvals", {
      replace: true,
    });
  }

  return (
    <div className="stack-lg">
      <PageHead
        title="Approvals"
        lede="Refunds, cancellations, replacements and replies the assistant can't finish without a person."
      >
        <div className="segmented" role="tablist" aria-label="Filter approvals">
          {FILTERS.map(([value, label]) => (
            <button
              key={label}
              role="tab"
              aria-selected={filter === value}
              className={filter === value ? "is-on" : ""}
              onClick={() => {
                setFilter(value);
                navigate("/admin/approvals");
              }}
            >
              {label}
            </button>
          ))}
        </div>
      </PageHead>

      <ErrorNote error={error} onRetry={reload} />
      {loading && !data && <Loading />}

      {data && list.length === 0 && (
        <Empty title={filter === "pending" ? "Nothing waiting for you" : "No approvals here"}>
          {filter === "pending"
            ? "When the assistant proposes something that needs sign-off, it appears here."
            : "Try another filter."}
        </Empty>
      )}

      {list.length > 0 && (
        <div className="split split-wide">
          <ul className="list-pane" aria-label="Approval requests">
            {list.map((a) => (
              <li key={a.id}>
                <Link
                  to={`/admin/approvals/${a.id}`}
                  className={`list-item ${selected?.id === a.id ? "is-active" : ""}`}
                >
                  <span className="list-title">{a.ticket?.subject || a.ticket_id}</span>
                  <span className="list-sub">
                    {a.ticket?.priority && <Badge value={a.ticket.priority} />}
                    <span className="muted small">
                      {humanize(a.ticket?.recommended_action)}
                    </span>
                  </span>
                  <span className="muted small">
                    {a.ticket_id} · {timeAgo(a.created_at)}
                  </span>
                </Link>
              </li>
            ))}
          </ul>

          <section className="detail-pane">
            {!selected ? (
              <Empty title="Choose a request">Select an approval request from the list.</Empty>
            ) : (
              <div className="approval-detail">
                <div className="stack">
                  <header className="detail-head">
                    <div>
                      <p className="muted small">
                        Approval #{selected.id} for{" "}
                        <Link to={`/admin/tickets/${selected.ticket_id}`}>{selected.ticket_id}</Link>
                      </p>
                      <h2>{selected.ticket?.subject}</h2>
                    </div>
                    <Badge value={selected.decision} />
                  </header>

                  {selected.ticket?.recommended_action && (
                    <div className="proposal">
                      <span className="proposal-label">Proposed action</span>
                      <strong>{humanize(selected.ticket.recommended_action)}</strong>
                    </div>
                  )}

                  <div>
                    <h3>Customer wrote</h3>
                    <p className="message-body">{selected.ticket?.message}</p>
                  </div>

                  {selected.reason && (
                    <div>
                      <h3>Why it needs review</h3>
                      <p className="message-body reason">{selected.reason}</p>
                    </div>
                  )}

                  {selected.decision === "pending" ? (
                    <DecisionBar approval={selected} onDone={afterDecision} />
                  ) : (
                    <div className={`note ${selected.decision === "approved" ? "note-good" : "note-error"}`}>
                      {humanize(selected.decision)} by {selected.reviewed_by || "unknown"} on{" "}
                      {formatDate(selected.reviewed_at)}.
                    </div>
                  )}
                </div>

                {selected.ticket && (
                  <aside className="context-col">
                    <TicketContext ticket={selected.ticket} refreshKey={refreshKey} />
                  </aside>
                )}
              </div>
            )}
          </section>
        </div>
      )}
    </div>
  );
}

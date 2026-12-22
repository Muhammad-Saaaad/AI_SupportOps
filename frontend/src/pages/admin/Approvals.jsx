import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, loadAllRows } from "../../lib/api.js";
import { CATEGORIES, PRIORITIES, formatDate, humanize, timeAgo } from "../../lib/format.js";
import { matchesSearch, useListControls } from "../../lib/listControls.js";
import { useAsync } from "../../lib/useAsync.js";
import { FilterSelect, Pagination } from "../../components/ListControls.jsx";
import { Badge, Empty, ErrorNote, Field, Loading, PageHead, useToast } from "../../components/ui.jsx";
import { TicketContext } from "./TicketContext.jsx";

const FILTERS = [
  ["pending", "Waiting"],
  ["approved", "Approved"],
  ["rejected", "Rejected"],
  ["all", "All"],
];

const PRIORITY_RANK = { high: 0, medium: 1, low: 2 };
const FILTER_KEYS = ["q", "priority", "category", "type"];
const REQUEST_TYPES = [
  { value: "draft", label: "Reply draft" },
  { value: "action", label: "Action approval" },
];

function DecisionBar({ approval, onDone }) {
  const toast = useToast();
  const [note, setNote] = useState("");
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(null);
  const [error, setError] = useState(null);
  const hasDraft = Boolean(approval.draft);
  const approveLabel = hasDraft ? "Send reply" : "Approve";
  const rejectLabel = hasDraft ? "Revise" : "Reject";

  async function decide(decision) {
    setBusy(decision);
    setError(null);
    try {
      const reviewed = await api.reviewApproval(approval.id, {
        decision,
        note: decision === "rejected" || !hasDraft ? note.trim() || null : null,
      });
      if (hasDraft) {
        toast(decision === "approved" ? "Reply sent" : "Revised draft ready for review", "good");
      } else {
        toast(decision === "approved" ? "Approved" : "Rejected", decision === "approved" ? "good" : "danger");
      }
      window.dispatchEvent(new Event("approvals:changed"));
      await onDone(reviewed.next_approval_id);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(null);
    }
  }

  return (
    <form
      className="decision"
      aria-label="Your decision"
      onSubmit={(event) => {
        event.preventDefault();
        if (editing && note.trim() && !busy) decide("rejected");
      }}
    >
      <h3>Your decision</h3>
      {(editing || !hasDraft) && (
        <Field label={editing ? (hasDraft ? "What should change?" : "Why are you rejecting this?") : "Note for the record (optional)"}>
          <textarea
            rows={3}
            value={note}
            onChange={(event) => setNote(event.target.value)}
            required={editing}
            maxLength={5000}
            disabled={Boolean(busy)}
          />
        </Field>
      )}
      <ErrorNote error={error} />
      <div className="decision-actions">
        {editing ? (
          <>
            <button type="button" className="btn btn-quiet" disabled={Boolean(busy)} onClick={() => setEditing(false)}>
              Cancel
            </button>
            <button type="submit" className="btn btn-primary" disabled={Boolean(busy) || !note.trim()}>
              {busy === "rejected" ? (hasDraft ? "Revising…" : "Rejecting…") : rejectLabel}
            </button>
          </>
        ) : (
          <>
            <button type="button" className="btn btn-danger-outline" disabled={Boolean(busy)} onClick={() => setEditing(true)}>
              {rejectLabel}
            </button>
            <button type="button" className="btn btn-primary" disabled={Boolean(busy)} onClick={() => decide("approved")}>
              {busy === "approved" ? (hasDraft ? "Sending…" : "Approving…") : approveLabel}
            </button>
          </>
        )}
      </div>
    </form>
  );
}

export default function Approvals() {
  const { approvalId } = useParams();
  const navigate = useNavigate();
  const { params, setFilter, clearFilters, paginate } = useListControls();
  const [refreshKey, setRefreshKey] = useState(0);
  const { data, error, loading, reload } = useAsync(() => loadAllRows(api.approvals), []);
  const opened = approvalId ? data?.find((approval) => String(approval.id) === approvalId) : null;
  const decision = params.get("decision") || opened?.decision || "pending";
  const filter = FILTERS.some(([value]) => value === decision) ? decision : "pending";
  const search = params.get("q") || "";
  const query = search.trim().toLowerCase();
  const priority = params.get("priority") || "";
  const category = params.get("category") || "";
  const type = params.get("type") || "";
  const hasFilters = FILTER_KEYS.some((key) => params.get(key));

  function filterList(approvals) {
    return approvals.filter((approval) =>
      (filter === "all" || approval.decision === filter) &&
      (!priority || approval.ticket?.priority?.toLowerCase() === priority) &&
      (!category || approval.ticket?.category === category) &&
      (!type || Boolean(approval.draft) === (type === "draft")) &&
      matchesSearch(query, approval.id, approval.ticket_id, approval.ticket?.subject,
        approval.ticket?.customer_id, approval.reason, approval.requested_by)
    ).sort((a, b) => {
      if (filter !== "pending") return 0;
      const pa = PRIORITY_RANK[a.ticket?.priority?.toLowerCase()] ?? 3;
      const pb = PRIORITY_RANK[b.ticket?.priority?.toLowerCase()] ?? 3;
      return pa - pb || Date.parse(a.created_at) - Date.parse(b.created_at) || a.id - b.id;
    });
  }

  const list = filterList(data || []);
  const pagination = paginate(list, list.findIndex((approval) => approval.id === opened?.id));
  const selected = approvalId ? opened : pagination.rows[0];

  async function afterDecision(nextApprovalId) {
    const fresh = await reload();
    setRefreshKey((k) => k + 1);
    const next = new URLSearchParams(params);
    next.set("decision", filter);
    if (nextApprovalId) {
      next.delete("page");
      next.set("decision", "pending");
      navigate({ pathname: `/admin/approvals/${nextApprovalId}`, search: next.toString() }, { replace: true });
      return;
    }
    const following = filter === "pending"
      ? filterList(fresh || []).find((approval) => approval.id !== selected?.id)
      : null;
    if (following) next.delete("page");
    navigate({
      pathname: following ? `/admin/approvals/${following.id}` : "/admin/approvals",
      search: next.toString(),
    }, { replace: true });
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
                const next = new URLSearchParams(params);
                next.set("decision", value);
                next.delete("page");
                navigate({ pathname: "/admin/approvals", search: next.toString() });
              }}
            >
              {label}
            </button>
          ))}
        </div>
      </PageHead>

      <div className="filters ticket-filters">
        <Field label="Search approvals">
          <input type="search" value={search} placeholder="Approval number, ticket, or customer"
            onChange={(event) => setFilter("q", event.target.value)} />
        </Field>
        <FilterSelect label="Priority" value={priority} onChange={(value) => setFilter("priority", value)}
          all="All priorities" options={PRIORITIES.map((label) => ({ value: label.toLowerCase(), label }))} />
        <FilterSelect label="Category" value={category} onChange={(value) => setFilter("category", value)}
          all="All categories" options={CATEGORIES} />
        <FilterSelect label="Request type" value={type} onChange={(value) => setFilter("type", value)}
          all="All request types" options={REQUEST_TYPES} />
        {hasFilters && (
          <button type="button" className="btn btn-quiet" onClick={() => clearFilters(FILTER_KEYS)}>Clear filters</button>
        )}
      </div>
      <ErrorNote error={error} onRetry={reload} />
      {loading && !data && <Loading />}

      {data && list.length === 0 && !selected && (
        <Empty title={hasFilters ? "No matching approvals"
          : filter === "pending" ? "Nothing waiting for you" : "No approvals here"}>
          {filter === "pending" && !hasFilters
            ? "When the assistant proposes something that needs sign-off, it appears here."
            : "Try another filter."}
        </Empty>
      )}

      {(list.length > 0 || selected) && (
        <div className="split split-wide">
          {pagination.total === 0 ? <Empty title="No matching approvals" /> : (
            <div className="stack-sm">
              <ul className="list-pane" aria-label="Approval requests" key={pagination.page}>
                {pagination.rows.map((a) => (
                  <li key={a.id}>
                    <Link
                      to={{ pathname: `/admin/approvals/${a.id}`, search: params.toString() }}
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
              <Pagination label="Approvals" pagination={pagination} />
            </div>
          )}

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

                  {selected.draft && (
                    <div>
                      <h3>Reply draft</h3>
                      <p className="message-body">{selected.draft.content}</p>
                    </div>
                  )}

                  {selected.decision === "pending" ? (
                    <DecisionBar key={selected.id} approval={selected} onDone={afterDecision} />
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

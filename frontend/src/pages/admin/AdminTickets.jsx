import { useMemo, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, loadAllRows } from "../../lib/api.js";
import {
  CATEGORIES,
  CHANNELS,
  PRIORITIES,
  SUBJECT_FIELD,
  TICKET_STATUSES,
  formatDate,
  humanize,
} from "../../lib/format.js";
import { matchesSearch, useListControls } from "../../lib/listControls.js";
import { useAsync } from "../../lib/useAsync.js";
import { FilterSelect, Pagination } from "../../components/ListControls.jsx";
import {
  Badge,
  ConfirmButton,
  Empty,
  ErrorNote,
  Field,
  Loading,
  Modal,
  PageHead,
  ResourceForm,
  useToast,
} from "../../components/ui.jsx";
import { TicketContext } from "./TicketContext.jsx";

const priorityRanks = new Map(PRIORITIES.map((priority, index) => [priority.toLowerCase(), index]));
const FILTER_KEYS = ["q", "status", "priority", "category", "channel", "review", "date", "customer_id"];
const PRIORITY_OPTIONS = [
  ...PRIORITIES.map((label) => ({ value: label.toLowerCase(), label })),
  { value: "unset", label: "No priority" },
];
const REVIEW_OPTIONS = [
  { value: "required", label: "Needs review" },
  { value: "not_required", label: "No review needed" },
];

function priorityRank(ticket) {
  return priorityRanks.get(ticket.priority?.trim().toLowerCase()) ?? PRIORITIES.length;
}

const EDIT_FIELDS = [
  { name: "status", label: "Status", type: "select", required: true, options: TICKET_STATUSES },
  { name: "priority", label: "Priority", type: "select", nullable: true, options: PRIORITIES },
  { name: "category", label: "Category", type: "select", nullable: true, options: CATEGORIES },
  {
    name: "recommended_action",
    label: "Recommended action",
    type: "select",
    nullable: true,
    options: [
      "read_tracking_and_explain",
      "read_tracking_and_escalate_if_needed",
      "check_return_eligibility_and_propose_case",
      "request_evidence_and_propose_replacement_case",
      "check_warranty_and_propose_service_case",
      "propose_cancellation_for_approval",
      "check_payment_status_and_escalate",
      "retrieve_catalog_and_policy_answer",
    ],
  },
  { name: "requires_review", label: "Needs human review", type: "checkbox", checkLabel: "Yes, a person must review" },
  SUBJECT_FIELD,
  { name: "message", label: "Message", type: "textarea", required: true, rows: 5 },
];

function RequestApproval({ ticket, onDone }) {
  const toast = useToast();
  const [open, setOpen] = useState(false);
  if (!open)
    return (
      <button className="btn btn-quiet" onClick={() => setOpen(true)}>
        Send for approval
      </button>
    );
  return (
    <div className="panel stack-sm">
      <ResourceForm
        submitLabel="Send for approval"
        onCancel={() => setOpen(false)}
        fields={[{ name: "reason", label: "What needs approving, and why", type: "textarea", required: true, rows: 3 }]}
        onSubmit={async ({ reason }) => {
          await api.requestApproval({ ticket_id: ticket.ticket_id, reason });
          window.dispatchEvent(new Event("approvals:changed"));
          toast("Sent for approval");
          setOpen(false);
          onDone();
        }}
      />
    </div>
  );
}

function TicketModal({ ticketId, onClose, onChanged }) {
  const toast = useToast();
  const [refreshKey, setRefreshKey] = useState(0);
  const { data: ticket, error, loading, reload } = useAsync(() => api.ticket(ticketId), [ticketId]);
  const {
    data: approvals,
    error: approvalsError,
    loading: approvalsLoading,
    reload: reloadApprovals,
  } = useAsync(
    () => api.approvals({ ticket_id: ticketId }),
    [ticketId]
  );
  const pendingApproval = approvals?.find((approval) => approval.decision === "pending");

  const refresh = async () => {
    await Promise.all([reload(), reloadApprovals()]);
    setRefreshKey((k) => k + 1);
    onChanged();
  };

  return (
    <Modal title={ticket ? `${ticket.ticket_id} · ${ticket.subject}` : ticketId} onClose={onClose} wide>
      <ErrorNote error={error} onRetry={reload} />
      {loading && !ticket && <Loading />}
      {ticket && (
        <div className="ticket-modal">
          <div className="stack">
            <ResourceForm
              key={ticket.updated_at}
              fields={EDIT_FIELDS}
              initial={ticket}
              submitLabel="Save changes"
              onSubmit={async (payload) => {
                await api.updateTicket(ticket.ticket_id, payload);
                toast("Changes saved");
                await refresh();
              }}
            />
            <section className="stack-sm">
              <h3>Approvals</h3>
              <ErrorNote error={approvalsError} onRetry={reloadApprovals} />
              {approvalsLoading && !approvals && <Loading label="Loading approvals" />}
              {approvals?.length === 0 && !approvalsLoading && !approvalsError && (
                <p className="muted small">No approval requests for this ticket.</p>
              )}
              {approvals?.length > 0 && (
                <ul className="rows">
                  {approvals.map((a) => (
                    <li key={a.id} className="row-item">
                      <div>
                        <strong>#{a.id}</strong>{" "}
                        <span className="muted small">
                          {formatDate(a.created_at)}
                          {a.reviewed_by && ` · reviewed by ${a.reviewed_by}`}
                        </span>
                      </div>
                      <Badge value={a.decision} />
                    </li>
                  ))}
                </ul>
              )}
              <div className="row-actions">
                {pendingApproval && (
                  <Link className="btn btn-quiet" to={`/admin/approvals/${pendingApproval.id}`}>
                    Review approval #{pendingApproval.id}
                  </Link>
                )}
                {approvals && !pendingApproval && !approvalsLoading && !approvalsError && (
                  <RequestApproval ticket={ticket} onDone={refresh} />
                )}
                <ConfirmButton
                  prompt={`Delete ${ticket.ticket_id}? Its history and approvals are deleted too.`}
                  onConfirm={async () => {
                    await api.deleteTicket(ticket.ticket_id);
                    toast("Ticket deleted", "danger");
                    onChanged();
                    onClose();
                  }}
                >
                  Delete ticket
                </ConfirmButton>
              </div>
            </section>
          </div>
          <aside className="context-col">
            <TicketContext ticket={ticket} refreshKey={refreshKey} />
          </aside>
        </div>
      )}
    </Modal>
  );
}

export default function AdminTickets() {
  const { ticketId } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const { params, setFilter, clearFilters, paginate } = useListControls();
  const [creating, setCreating] = useState(false);
  const status = params.get("status") || "";
  const customerId = params.get("customer_id") || "";
  const search = params.get("q") || "";
  const priority = params.get("priority") || "";
  const category = params.get("category") || "";
  const channel = params.get("channel") || "";
  const review = params.get("review") || "";
  const oldestFirst = params.get("date") === "oldest";

  const { data, error, loading, reload } = useAsync(() => loadAllRows(api.tickets), []);

  const tickets = useMemo(() => {
    const q = search.trim().toLowerCase();
    const customer = customerId.trim().toLowerCase();
    const matches = (data || []).filter(
      (t) =>
        (!status || t.status === status) &&
        (!customer || t.customer_id?.toLowerCase() === customer) &&
        (!priority || (t.priority?.trim().toLowerCase() || "unset") === priority) &&
        (!category || t.category === category) &&
        (!channel || t.channel === channel) &&
        (!review || Boolean(t.requires_review) === (review === "required")) &&
        matchesSearch(q, t.ticket_id, t.subject, t.message, t.customer_id, t.order_id)
    );
    return matches.sort((a, b) => {
      const rank = priorityRank(a) - priorityRank(b);
      if (rank) return rank;
      const opened = Date.parse(a.created_at) - Date.parse(b.created_at);
      return oldestFirst ? opened : -opened;
    });
  }, [data, search, status, customerId, priority, category, channel, review, oldestFirst]);
  const pagination = paginate(tickets, tickets.findIndex((ticket) => ticket.ticket_id === ticketId));
  const listLocation = { pathname: "/admin/tickets", search: params.toString() };

  function openTicket(id) {
    navigate({ ...listLocation, pathname: `/admin/tickets/${id}` });
  }

  return (
    <div className="stack-lg">
      <PageHead title="Tickets">
        <button className="btn btn-primary" onClick={() => setCreating(true)}>
          New ticket
        </button>
      </PageHead>

      <div className="filters ticket-filters">
        <Field label="Search">
          <input
            type="search"
            placeholder="ID, subject, customer, order"
            value={search}
            onChange={(e) => setFilter("q", e.target.value)}
          />
        </Field>
        <FilterSelect label="Status" value={status} onChange={(value) => setFilter("status", value)}
          all="All statuses" options={TICKET_STATUSES} />
        <FilterSelect label="Priority" value={priority} onChange={(value) => setFilter("priority", value)}
          all="All priorities" options={PRIORITY_OPTIONS} />
        <FilterSelect label="Category" value={category} onChange={(value) => setFilter("category", value)}
          all="All categories" options={CATEGORIES} />
        <FilterSelect label="Channel" value={channel} onChange={(value) => setFilter("channel", value)}
          all="All channels" options={CHANNELS} />
        <FilterSelect label="Human review" value={review} onChange={(value) => setFilter("review", value)}
          all="Any review status" options={REVIEW_OPTIONS} />
        <FilterSelect label="Date opened" value={oldestFirst ? "oldest" : ""} onChange={(value) => setFilter("date", value)}
          all="Newest first" options={[{ value: "oldest", label: "Oldest first" }]} />
        <Field label="Customer ID">
          <input
            value={customerId}
            placeholder="C0001"
            onChange={(e) => setFilter("customer_id", e.target.value)}
          />
        </Field>
        {FILTER_KEYS.some((key) => params.get(key)) && (
          <button type="button" className="btn btn-quiet" onClick={() => clearFilters(FILTER_KEYS)}>Clear filters</button>
        )}
      </div>

      <ErrorNote error={error} onRetry={reload} />
      {loading && !data && <Loading />}
      {data && tickets.length === 0 && <Empty title="No tickets match these filters" />}

      {tickets.length > 0 && (
        <div className="table-wrap">
          <table className="table table-click">
            <thead>
              <tr>
                <th>Ticket</th>
                <th>Subject</th>
                <th>Customer</th>
                <th>Category</th>
                <th aria-sort="descending">Priority ↓</th>
                <th>Status</th>
                <th className="nowrap">Opened {oldestFirst ? "↑" : "↓"}</th>
              </tr>
            </thead>
            <tbody>
              {pagination.rows.map((t) => (
                <tr
                  key={t.ticket_id}
                  tabIndex={0}
                  onClick={() => openTicket(t.ticket_id)}
                  onKeyDown={(e) => e.key === "Enter" && openTicket(t.ticket_id)}
                >
                  <td className="nowrap">{t.ticket_id}</td>
                  <td className="clip">{t.subject}</td>
                  <td className="nowrap">{t.customer_id}</td>
                  <td>{humanize(t.category)}</td>
                  <td>{t.priority ? <Badge value={t.priority} /> : "—"}</td>
                  <td>
                    <Badge value={t.status} />
                  </td>
                  <td className="nowrap">{formatDate(t.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {pagination.total > 0 && <Pagination label="Tickets" pagination={pagination} />}

      {ticketId && (
        <TicketModal
          key={ticketId}
          ticketId={ticketId}
          onClose={() => navigate(listLocation)}
          onChanged={reload}
        />
      )}

      {creating && (
        <Modal title="New ticket" onClose={() => setCreating(false)}>
          <ResourceForm
            submitLabel="Create ticket"
            onCancel={() => setCreating(false)}
            initial={{ channel: "web_form", status: "new" }}
            fields={[
              { name: "customer_id", label: "Customer ID", required: true },
              { name: "order_id", label: "Order ID", nullable: true, hint: "Must belong to the customer" },
              { name: "channel", label: "Channel", type: "select", required: true, options: CHANNELS },
              { name: "status", label: "Status", type: "select", required: true, options: TICKET_STATUSES },
              { name: "category", label: "Category", type: "select", nullable: true, options: CATEGORIES },
              { name: "priority", label: "Priority", type: "select", nullable: true, options: PRIORITIES },
              SUBJECT_FIELD,
              { name: "message", label: "Message", type: "textarea", required: true },
            ]}
            onSubmit={async (payload) => {
              const ticket = await api.createTicket(payload);
              toast(`Created ${ticket.ticket_id}`);
              setCreating(false);
              reload();
            }}
          />
        </Modal>
      )}
    </div>
  );
}

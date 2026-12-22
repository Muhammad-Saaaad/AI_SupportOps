import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, loadAllRows } from "../../lib/api.js";
import { CATEGORIES, SUBJECT_FIELD, TICKET_STATUSES, formatDate, humanize, timeAgo } from "../../lib/format.js";
import { matchesSearch, useListControls } from "../../lib/listControls.js";
import { useAsync } from "../../lib/useAsync.js";
import { FilterSelect, Pagination } from "../../components/ListControls.jsx";
import {
  Badge,
  Empty,
  ErrorNote,
  Field,
  KeyValues,
  Loading,
  Modal,
  PageHead,
  ResourceForm,
  useToast,
} from "../../components/ui.jsx";

const FILTER_KEYS = ["q", "status", "category"];

const STATUS_COPY = {
  new: "We've received it and will look at it soon.",
  waiting_for_approval: "A team member is reviewing the proposed next step.",
  approved: "Approved. We're carrying out the next step.",
  rejected: "We couldn't approve this request. We'll explain why in our reply.",
  responded: "We've replied.",
  escalated: "Passed to a specialist.",
  closed: "This request is closed.",
};

function TicketReplies({ ticketId }) {
  const { data: replies, error, loading, reload } = useAsync(
    () => api.ticketReplies(ticketId),
    [ticketId]
  );

  if (error) return <ErrorNote error={error} onRetry={reload} />;
  if (loading && !replies) return <Loading />;
  if (!replies?.length) return null;

  return (
    <section className="stack" aria-label="Support replies">
      <h3>Support replies</h3>
      {replies.map((reply) => (
        <p className="message-body" key={reply.id}>{reply.content}</p>
      ))}
    </section>
  );
}

export default function MyTickets() {
  const { ticketId } = useParams();
  const navigate = useNavigate();
  const toast = useToast();
  const [creating, setCreating] = useState(false);
  const { params, setFilter, clearFilters, paginate } = useListControls();
  const { data, error, loading, reload } = useAsync(
    () => Promise.all([loadAllRows(api.tickets), loadAllRows(api.orders)]),
    []
  );
  const [tickets, orders] = data || [[], []];
  const selected = tickets.find((t) => t.ticket_id === ticketId);
  const search = params.get("q") || "";
  const status = params.get("status") || "";
  const category = params.get("category") || "";
  const query = search.trim().toLowerCase();
  const visible = tickets.filter((ticket) =>
    (!status || ticket.status === status) &&
    (!category || ticket.category === category) &&
    matchesSearch(query, ticket.ticket_id, ticket.subject, ticket.message, ticket.order_id)
  );
  const pagination = paginate(visible, visible.findIndex((ticket) => ticket.ticket_id === ticketId));

  return (
    <div className="stack-lg">
      <PageHead title="My requests" lede="Everything you've asked support about.">
        <button className="btn btn-primary" onClick={() => setCreating(true)}>
          New request
        </button>
      </PageHead>
      <ErrorNote error={error} onRetry={reload} />
      {loading && !data && <Loading />}

      {data && tickets.length === 0 && (
        <Empty
          title="No requests yet"
          action={
            <Link className="btn btn-primary" to="/portal/assistant">
              Ask for help
            </Link>
          }
        >
          Ask the assistant, or open a request yourself.
        </Empty>
      )}

      {tickets.length > 0 && (
        <div className="filters ticket-filters">
          <Field label="Search requests">
            <input type="search" value={search} placeholder="Request ID, subject, or order number"
              onChange={(event) => setFilter("q", event.target.value)} />
          </Field>
          <FilterSelect label="Status" value={status} onChange={(value) => setFilter("status", value)}
            all="All statuses" options={TICKET_STATUSES} />
          <FilterSelect label="Topic" value={category} onChange={(value) => setFilter("category", value)}
            all="All topics" options={CATEGORIES} />
          {FILTER_KEYS.some((key) => params.get(key)) && (
            <button type="button" className="btn btn-quiet" onClick={() => clearFilters(FILTER_KEYS)}>Clear filters</button>
          )}
        </div>
      )}

      {tickets.length > 0 && (
        <div className="split">
          {pagination.total === 0 ? <Empty title="No matching requests" /> : (
            <div className="stack-sm">
              <ul className="list-pane" aria-label="Requests" key={pagination.page}>
                {pagination.rows.map((t) => (
                  <li key={t.ticket_id}>
                    <Link
                      to={{ pathname: `/portal/tickets/${t.ticket_id}`, search: params.toString() }}
                      className={`list-item ${t.ticket_id === ticketId ? "is-active" : ""}`}
                    >
                      <span className="list-title">{t.subject}</span>
                      <span className="list-sub">
                        <Badge value={t.status} />
                        <span className="muted small">{timeAgo(t.created_at)}</span>
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
              <Pagination label="Requests" pagination={pagination} />
            </div>
          )}
          <section className="detail-pane">
            {selected ? (
              <article className="stack">
                <header>
                  <p className="muted small">{selected.ticket_id}</p>
                  <h2>{selected.subject}</h2>
                  <p>{STATUS_COPY[selected.status] || humanize(selected.status)}</p>
                </header>
                <KeyValues
                  items={[
                    ["Status", <Badge value={selected.status} />],
                    ["Order", selected.order_id],
                    ["Topic", humanize(selected.category)],
                    ["Opened", formatDate(selected.created_at)],
                    ["Last update", formatDate(selected.updated_at)],
                  ]}
                />
                <div>
                  <h3>Your message</h3>
                  <p className="message-body">{selected.message}</p>
                </div>
                <TicketReplies key={selected.ticket_id} ticketId={selected.ticket_id} />
              </article>
            ) : (
              <Empty title="Choose a request">Pick one from the list to see its details.</Empty>
            )}
          </section>
        </div>
      )}

      {creating && (
        <Modal title="New request" onClose={() => setCreating(false)}>
          <ResourceForm
            submitLabel="Send request"
            onCancel={() => setCreating(false)}
            fields={[
              SUBJECT_FIELD,
              {
                name: "order_id",
                label: "Order (optional)",
                placeholder: "No specific order",
                full: true,
                type: "select",
                nullable: true,
                options: orders.map((o) => ({
                  value: o.order_id,
                  label: `${o.order_id} · ${humanize(o.order_status)}`,
                })),
              },
              { name: "message", label: "What happened?", type: "textarea", required: true, rows: 5, maxLength: 5000 },
            ]}
            onSubmit={async (payload) => {
              const ticket = await api.createTicket({ ...payload, channel: "web_form" });
              setCreating(false);
              toast(`Request ${ticket.ticket_id} sent`);
              await reload();
              navigate({ pathname: `/portal/tickets/${ticket.ticket_id}`, search: `size=${pagination.pageSize}` });
            }}
          />
        </Modal>
      )}
    </div>
  );
}

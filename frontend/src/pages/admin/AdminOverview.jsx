import { Ticket, Users, Package, Boxes, Contact, Inbox } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api.js";
import { humanize, timeAgo } from "../../lib/format.js";
import { useAsync } from "../../lib/useAsync.js";
import { Badge, ErrorNote, Loading, PageHead } from "../../components/ui.jsx";

function Breakdown({ title, counts, linkFor, labels }) {
  const entries = Object.entries(counts || {}).sort((a, b) => b[1] - a[1]);
  const max = Math.max(1, ...entries.map(([, n]) => n));
  return (
    <section className="panel">
      <h2 className="panel-title">{title}</h2>
      {entries.length === 0 ? (
        <p className="muted small">No tickets yet.</p>
      ) : (
        <ul className="bars">
          {entries.map(([key, n]) => {
            const label = labels?.[key] ?? humanize(key === "unset" ? "not set" : key);
            return (
              <li key={key}>
                {linkFor ? <Link to={linkFor(key)}>{label}</Link> : <span>{label}</span>}
                <span className="bar" aria-hidden="true">
                  <span style={{ width: `${(n / max) * 100}%` }} />
                </span>
                <span className="num">{n}</span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

export default function AdminOverview() {
  const { data, error, loading, reload } = useAsync(
    () => Promise.all([api.stats(), api.approvals({ decision: "pending", limit: 5 })]),
    []
  );
  const [stats, pending] = data || [];

  return (
    <div className="stack-lg">
      <PageHead title="Overview" />
      <ErrorNote error={error} onRetry={reload} />
      {loading && !data && <Loading />}

      {stats && (
        <>
          <section className={`queue-banner ${stats.pending_approvals ? "has-work" : ""}`}>
            <Inbox className="queue-icon" size={28} />
            <div>
              <p className="queue-count">
                {stats.pending_approvals === 0
                  ? "No approvals waiting"
                  : `${stats.pending_approvals} ${stats.pending_approvals === 1 ? "approval" : "approvals"} waiting for you`}
              </p>
              {pending?.length > 0 && (
                <ul className="queue-peek">
                  {pending.map((a) => (
                    <li key={a.id}>
                      <Link to={`/admin/approvals/${a.id}`}>{a.ticket?.subject || a.ticket_id}</Link>
                      {a.ticket?.priority && <Badge value={a.ticket.priority} />}
                      <span className="muted small">{timeAgo(a.created_at)}</span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
            {stats.pending_approvals > 0 && (
              <Link className="btn btn-primary" to="/admin/approvals">
                Review approvals
              </Link>
            )}
          </section>

          <dl className="totals">
            {[
              ["Tickets", stats.totals.tickets, "/admin/tickets", Ticket],
              ["Customers", stats.totals.customers, "/admin/customers", Contact],
              ["Orders", stats.totals.orders, "/admin/orders", Package],
              ["Products", stats.totals.products, "/admin/products", Boxes],
              ["Users", stats.totals.users, "/admin/users", Users],
            ].map(([label, value, to, Icon]) => (
              <Link key={label} to={to} className="total">
                <dt><Icon size={18} /> {label}</dt>
                <dd>{value}</dd>
              </Link>
            ))}
          </dl>

          <Breakdown
            title="First ticket reply"
            counts={stats.tickets_by_first_reply}
            labels={{ instant: "Replied instantly", held: "Held for staff review" }}
          />

          <div className="three-col">
            <Breakdown
              title="Tickets by status"
              counts={stats.tickets_by_status}
              linkFor={(key) => (key === "unset" ? "/admin/tickets" : `/admin/tickets?status=${key}`)}
            />
            <Breakdown title="By priority" counts={stats.tickets_by_priority} />
            <Breakdown title="By category" counts={stats.tickets_by_category} />
          </div>
        </>
      )}
    </div>
  );
}

import { api } from "../../lib/api.js";
import { formatDate, formatPKR, humanize } from "../../lib/format.js";
import { useAsync } from "../../lib/useAsync.js";
import { Badge, KeyValues, Loading } from "../../components/ui.jsx";

/** Customer, order and audit trail for one ticket, shown to staff. */
export function TicketContext({ ticket, refreshKey }) {
  const { data, loading } = useAsync(async () => {
    const [customer, order, events] = await Promise.all([
      api.customer(ticket.customer_id).catch(() => null),
      ticket.order_id ? api.order(ticket.order_id).catch(() => null) : null,
      api.ticketEvents(ticket.ticket_id).catch(() => []),
    ]);
    return { customer, order, events };
  }, [ticket.ticket_id, ticket.customer_id, ticket.order_id, refreshKey]);

  if (loading && !data) return <Loading label="Loading ticket context" />;
  if (!data) return null;
  const { customer, order, events } = data;
  const refs = ticket.policy_refs;
  const refList = Array.isArray(refs) ? refs.map((r) => [r, ""]) : Object.entries(refs || {});

  return (
    <div className="stack">
      <section>
        <h3>Customer</h3>
        <KeyValues
          items={[
            ["Name", customer?.name],
            ["ID", ticket.customer_id],
            ["Email", customer?.email],
            ["City", customer?.city],
            ["Tier", humanize(customer?.tier)],
          ]}
        />
      </section>

      {order && (
        <section>
          <h3>Order {order.order_id}</h3>
          <KeyValues
            items={[
              ["Status", <Badge value={order.order_status} />],
              ["Payment", `${humanize(order.payment_status)} · ${humanize(order.payment_method)}`],
              ["Total", formatPKR(order.total_pkr)],
              ["Placed", formatDate(order.placed_at)],
              ["Delivered", formatDate(order.delivered_at)],
              ["Tracking", order.tracking_number],
            ]}
          />
        </section>
      )}

      {refList.length > 0 && (
        <section>
          <h3>Policies cited</h3>
          <ul className="refs">
            {refList.map(([id, text]) => (
              <li key={id}>
                <strong>{id}</strong>
                {text && <span> {text}</span>}
              </li>
            ))}
          </ul>
        </section>
      )}

      <section>
        <h3>History</h3>
        {events.length === 0 ? (
          <p className="muted small">No recorded events. Tickets created by the agent start without one.</p>
        ) : (
          <ol className="timeline">
            {events.map((e) => (
              <li key={e.id}>
                <span className="tl-when">{formatDate(e.created_at)}</span>
                <span className="tl-what">
                  {humanize(e.event_type)}
                  {e.outcome && <> · {humanize(e.outcome)}</>}
                </span>
                <span className="muted small">{e.actor_id || "system"}</span>
                {e.details?.note && <p className="tl-note">“{e.details.note}”</p>}
              </li>
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}

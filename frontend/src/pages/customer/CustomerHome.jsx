import { ArrowRight, Package, Ticket, MessagesSquare } from "lucide-react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api.js";
import { useAuth } from "../../lib/auth.jsx";
import { formatDate, formatPKR, timeAgo } from "../../lib/format.js";
import { useAsync } from "../../lib/useAsync.js";
import { Badge, Empty, ErrorNote, Loading } from "../../components/ui.jsx";

const OPEN_ORDER = ["placed", "processing", "shipped", "in_transit", "delayed"];

export default function CustomerHome() {
  const { customer } = useAuth();
  const { data, error, loading, reload } = useAsync(async () => {
    const [orders, tickets, products] = await Promise.all([
      api.orders(),
      api.tickets(),
      api.products(),
    ]);
    return { orders, tickets, products: Object.fromEntries(products.map((p) => [p.product_id, p])) };
  }, []);

  const firstName = customer?.name?.split(" ")[0];
  const activeOrders = data?.orders.filter((o) => OPEN_ORDER.includes(o.order_status)) ?? [];
  const recentTickets = data?.tickets.slice(0, 4) ?? [];

  return (
    <div className="stack-lg">
      <section className="hello">
        <div>
          <h1>{firstName ? `Salaam, ${firstName}!` : "Welcome!"}</h1>
          <p>What can we help you with today?</p>
          <Link to="/portal/assistant" className="btn btn-primary">
            <MessagesSquare size={18} /> Ask for help <ArrowRight size={17} />
          </Link>
        </div>
        <img src="/cartnest-assistant.png" alt="" />
      </section>

      <ErrorNote error={error} onRetry={reload} />
      {loading && <Loading />}

      {data && (
        <div className="two-col">
          <section className="panel">
            <header className="panel-head">
              <h2><Package size={20} /> On the way</h2>
              <Link to="/portal/orders">All orders</Link>
            </header>
            {activeOrders.length === 0 ? (
              <Empty title="Nothing in transit">Orders you place will show here until they arrive.</Empty>
            ) : (
              <ul className="rows">
                {activeOrders.map((o) => (
                  <li key={o.order_id} className="row-item">
                    <div>
                      <strong>{data.products[o.product_id]?.name || o.product_id}</strong>
                      <span className="muted small">
                        {o.order_id}{o.estimated_delivery_at && ` · expected ${formatDate(o.estimated_delivery_at, false)}`}
                      </span>
                    </div>
                    <Badge value={o.order_status} />
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="panel">
            <header className="panel-head">
              <h2><Ticket size={20} /> Your requests</h2>
              <Link to="/portal/tickets">All requests</Link>
            </header>
            {recentTickets.length === 0 ? (
              <Empty title="No requests yet">When you contact support, you can follow it here.</Empty>
            ) : (
              <ul className="rows">
                {recentTickets.map((t) => (
                  <li key={t.ticket_id}>
                    <Link to={`/portal/tickets/${t.ticket_id}`} className="row-item row-link">
                      <div>
                        <strong>{t.subject}</strong>
                        <span className="muted small">
                          {t.ticket_id} · {timeAgo(t.created_at)}
                        </span>
                      </div>
                      <Badge value={t.status} />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </div>
      )}

      {data && data.orders.length > 0 && (
        <p className="muted small">
          {data.orders.length} {data.orders.length === 1 ? "order" : "orders"} on your account, totalling{" "}
          {formatPKR(data.orders.reduce((sum, o) => sum + o.total_pkr, 0))}.
        </p>
      )}
    </div>
  );
}

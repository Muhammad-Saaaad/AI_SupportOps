import { ArrowRight, MessagesSquare, Package, Ticket } from "lucide-react";
import { Link } from "react-router-dom";
import { Badge, Empty, ErrorNote, Loading } from "../../components/ui.jsx";
import { api } from "../../lib/api.js";
import { useAuth } from "../../lib/auth.jsx";
import { formatDate, timeAgo } from "../../lib/format.js";
import { useAsync } from "../../lib/useAsync.js";
import ProductCard, { ProductIcon } from "./ProductCard.jsx";

export default function CustomerHome() {
  const { customer } = useAuth();
  const products = useAsync(api.products, []);
  const orders = useAsync(api.orders, []);
  const tickets = useAsync(api.tickets, []);
  const catalog = new Map((products.data || []).map((product) => [product.product_id, product]));
  const recentOrders = [...(orders.data || [])]
    .sort((a, b) => Date.parse(b.placed_at) - Date.parse(a.placed_at)).slice(0, 3);
  const firstName = customer?.name?.trim().split(/\s+/)[0];

  return (
    <div className="store-stack customer-home">
      <section className="store-hero">
        <div className="store-hero-copy">
          {firstName && <p className="store-greeting">Welcome back, {firstName}</p>}
          <h1>Everyday tech, <br />all in one place.</h1>
          <p>Discover CartNest products, track your orders, and get help when you need it.</p>
          <div className="store-hero-actions">
            <Link to="/portal/products" className="btn btn-primary">
              Browse products <ArrowRight size={18} />
            </Link>
            <Link to="/portal/orders" className="btn btn-quiet">View my orders</Link>
          </div>
        </div>
        <div className="store-hero-art">
          <img src="/cartnest-store-hero.jpg" alt="" width="1536" height="1024" />
        </div>
      </section>

      <section className="store-section">
        <header className="store-section-head">
          <h2>From the catalog</h2>
          <Link to="/portal/products">All products <ArrowRight size={17} /></Link>
        </header>
        <ErrorNote error={products.error} onRetry={products.reload} />
        {products.loading && !products.data && <Loading label="Loading products" />}
        {products.data?.length === 0 && <Empty title="No products available" />}
        {products.data?.length > 0 && (
          <div className="product-grid">
            {products.data.slice(0, 4).map((product) => <ProductCard key={product.product_id} product={product} />)}
          </div>
        )}
      </section>

      <div className="two-col">
        <section className="panel store-section">
          <header className="store-section-head">
            <h2><Package size={20} /> Recent orders</h2>
            <Link to="/portal/orders">All orders <ArrowRight size={16} /></Link>
          </header>
          <ErrorNote error={orders.error} onRetry={orders.reload} />
          {orders.loading && !orders.data && <Loading label="Loading orders" />}
          {orders.data?.length === 0 && <Empty title="No orders yet" />}
          {recentOrders.length > 0 && (
            <ul className="rows">
              {recentOrders.map((order) => {
                const product = catalog.get(order.product_id);
                return (
                  <li key={order.order_id}>
                    <Link to={`/portal/orders?order=${encodeURIComponent(order.order_id)}`} className="store-row">
                      <span className="store-row-icon"><ProductIcon category={product?.category} size={21} /></span>
                      <span className="store-row-text">
                        <strong>{product?.name || order.product_id}</strong>
                        <span>{order.order_id} · {formatDate(order.placed_at, false)}</span>
                      </span>
                      <Badge value={order.order_status} />
                    </Link>
                  </li>
                );
              })}
            </ul>
          )}
        </section>

        <section className="panel store-section">
          <header className="store-section-head">
            <h2><Ticket size={20} /> Recent requests</h2>
            <Link to="/portal/tickets">All requests <ArrowRight size={16} /></Link>
          </header>
          <ErrorNote error={tickets.error} onRetry={tickets.reload} />
          {tickets.loading && !tickets.data && <Loading label="Loading requests" />}
          {tickets.data?.length === 0 && (
            <Empty title="No support requests yet" action={
              <Link className="btn btn-quiet" to="/portal/assistant"><MessagesSquare size={17} /> Ask for help</Link>
            } />
          )}
          {tickets.data?.length > 0 && (
            <ul className="rows">
              {tickets.data.slice(0, 3).map((ticket) => (
                <li key={ticket.ticket_id}>
                  <Link to={`/portal/tickets/${ticket.ticket_id}`} className="store-row">
                    <span className="store-row-icon"><Ticket size={21} /></span>
                    <span className="store-row-text">
                      <strong>{ticket.subject}</strong>
                      <span>{ticket.ticket_id} · {timeAgo(ticket.created_at)}</span>
                    </span>
                    <Badge value={ticket.status} />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
      </div>
    </div>
  );
}

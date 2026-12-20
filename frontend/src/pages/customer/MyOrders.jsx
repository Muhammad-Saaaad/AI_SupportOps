import { useState } from "react";
import { ChevronDown, MessagesSquare, Search } from "lucide-react";
import { Link, useSearchParams } from "react-router-dom";
import { api } from "../../lib/api.js";
import { formatDate, formatPKR, humanize, ORDER_STATUSES } from "../../lib/format.js";
import { useAsync } from "../../lib/useAsync.js";
import { Badge, Empty, ErrorNote, Field, KeyValues, Loading, PageHead } from "../../components/ui.jsx";
import { ProductIcon } from "./ProductCard.jsx";

function OrderCard({ order, product, expanded, onToggle }) {
  return (
    <article className="customer-order">
      <header className="customer-order-header">
        <div className="customer-order-heading">
          <span className="store-row-icon"><ProductIcon category={product?.category} size={24} /></span>
          <div>
            <h2>{product?.name || order.product_id}</h2>
            <p>{order.order_id} · Placed {formatDate(order.placed_at, false)}</p>
          </div>
        </div>
        <Badge value={order.order_status} />
      </header>
      <div className="customer-order-body">
        <KeyValues items={[
          ["Total", formatPKR(order.total_pkr)],
          ["Quantity", order.quantity],
          ["Payment status", humanize(order.payment_status)],
          order.delivered_at
            ? ["Delivered", formatDate(order.delivered_at, false)]
            : ["Estimated delivery", formatDate(order.estimated_delivery_at, false)],
        ]} />
        <div className="customer-order-actions">
          <button type="button" className="btn btn-quiet" aria-expanded={expanded}
            aria-controls={`order-details-${order.order_id}`} onClick={onToggle}>
            {expanded ? "Hide details" : "Order details"} <ChevronDown size={16} aria-hidden="true" />
          </button>
          <Link className="btn btn-quiet order-help" to="/portal/assistant" state={{ orderId: order.order_id }}>
            <MessagesSquare size={17} /> Get help with this order
          </Link>
        </div>
      </div>
      <div className="customer-order-details" id={`order-details-${order.order_id}`} hidden={!expanded}>
        <KeyValues items={[
          ["Tracking number", order.tracking_number || "Unavailable"],
          ["Payment method", humanize(order.payment_method)],
          ["Shipped", formatDate(order.shipped_at)],
          ["Delivered", formatDate(order.delivered_at)],
          product && ["Warranty", product.warranty_months === 0 ? "No warranty" : `${product.warranty_months} months`],
        ]} />
      </div>
    </article>
  );
}

export default function MyOrders() {
  const [params, setParams] = useSearchParams();
  const selectedOrder = params.get("order");
  const [search, setSearch] = useState("");
  const [status, setStatus] = useState("");
  const orders = useAsync(api.orders, []);
  const products = useAsync(api.products, []);
  const catalog = new Map((products.data || []).map((product) => [product.product_id, product]));
  const query = search.trim().toLowerCase();
  const visible = (orders.data || []).filter((order) =>
    (!status || order.order_status === status) &&
    [order.order_id, order.tracking_number, catalog.get(order.product_id)?.name, order.product_id]
      .some((value) => value?.toLowerCase().includes(query))
  ).sort((a, b) => Date.parse(b.placed_at) - Date.parse(a.placed_at));

  function toggleOrder(orderId) {
    const next = new URLSearchParams(params);
    if (orderId === selectedOrder) next.delete("order");
    else next.set("order", orderId);
    setParams(next, { replace: true });
  }

  return (
    <div className="store-stack">
      <PageHead title="My orders" lede="Track deliveries, review payment details, and get help with your orders." />
      <ErrorNote error={orders.error} onRetry={orders.reload} />
      <ErrorNote error={products.error} onRetry={products.reload} />
      {orders.loading && !orders.data && <Loading label="Loading your orders" />}
      {orders.data?.length === 0 && (
        <div className="panel"><Empty title="No orders yet" action={
          <Link className="btn btn-primary" to="/portal/products">Browse products</Link>
        } /></div>
      )}
      {orders.data?.length > 0 && (
        <>
          <div className="store-filters order-filters">
            <Field label="Search orders">
              <span className="store-search">
                <Search size={18} aria-hidden="true" />
                <input type="search" placeholder="Order number, product, or tracking number" value={search}
                  onChange={(event) => setSearch(event.target.value)} />
              </span>
            </Field>
            <Field label="Order status">
              <select value={status} onChange={(event) => setStatus(event.target.value)}>
                <option value="">All statuses</option>
                {ORDER_STATUSES.map((value) => <option value={value} key={value}>{humanize(value)}</option>)}
              </select>
            </Field>
          </div>
          {visible.length === 0 && <div className="panel"><Empty title="No matching orders" /></div>}
          <div className="customer-order-list">
            {visible.map((order) => (
              <OrderCard
                key={order.order_id}
                order={order}
                product={catalog.get(order.product_id)}
                expanded={selectedOrder === order.order_id}
                onToggle={() => toggleOrder(order.order_id)}
              />
            ))}
          </div>
        </>
      )}
    </div>
  );
}

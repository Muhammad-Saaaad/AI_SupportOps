import { ChevronDown, MessagesSquare, Search } from "lucide-react";
import { Link } from "react-router-dom";
import { api, loadAllRows } from "../../lib/api.js";
import { formatDate, formatPKR, humanize, ORDER_STATUSES, PAYMENT_METHODS, PAYMENT_STATUSES } from "../../lib/format.js";
import { matchesSearch, useListControls } from "../../lib/listControls.js";
import { useAsync } from "../../lib/useAsync.js";
import { FilterSelect, Pagination } from "../../components/ListControls.jsx";
import { Badge, Empty, ErrorNote, Field, KeyValues, Loading, PageHead } from "../../components/ui.jsx";
import { ProductIcon } from "./ProductCard.jsx";

const FILTER_KEYS = ["q", "status", "payment", "method", "sort"];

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
  const { params, setParams, setFilter, clearFilters, paginate } = useListControls();
  const selectedOrder = params.get("order");
  const search = params.get("q") || "";
  const status = params.get("status") || "";
  const payment = params.get("payment") || "";
  const method = params.get("method") || "";
  const oldest = params.get("sort") === "oldest";
  const orders = useAsync(() => loadAllRows(api.orders), []);
  const products = useAsync(() => loadAllRows(api.products), []);
  const catalog = new Map((products.data || []).map((product) => [product.product_id, product]));
  const query = search.trim().toLowerCase();
  const visible = (orders.data || []).filter((order) =>
    (!status || order.order_status === status) &&
    (!payment || order.payment_status === payment) &&
    (!method || order.payment_method === method) &&
    matchesSearch(query, order.order_id, order.tracking_number, catalog.get(order.product_id)?.name, order.product_id)
  ).sort((a, b) => (Date.parse(a.placed_at) - Date.parse(b.placed_at)) * (oldest ? 1 : -1));
  const pagination = paginate(visible, visible.findIndex((order) => order.order_id === selectedOrder));

  function toggleOrder(orderId) {
    const next = new URLSearchParams(params);
    next.set("page", String(pagination.page));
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
          <div className="store-filters">
            <Field label="Search orders">
              <span className="store-search">
                <Search size={18} aria-hidden="true" />
                <input type="search" placeholder="Order number, product, or tracking number" value={search}
                  onChange={(event) => setFilter("q", event.target.value)} />
              </span>
            </Field>
            <FilterSelect label="Order status" value={status} onChange={(value) => setFilter("status", value)}
              all="All statuses" options={ORDER_STATUSES} />
            <FilterSelect label="Payment status" value={payment} onChange={(value) => setFilter("payment", value)}
              all="All payments" options={PAYMENT_STATUSES} />
            <FilterSelect label="Payment method" value={method} onChange={(value) => setFilter("method", value)}
              all="All methods" options={PAYMENT_METHODS} />
            <FilterSelect label="Sort by" value={oldest ? "oldest" : ""} onChange={(value) => setFilter("sort", value)}
              all="Newest first" options={[{ value: "oldest", label: "Oldest first" }]} />
            {FILTER_KEYS.some((key) => params.get(key)) && (
              <button type="button" className="btn btn-quiet" onClick={() => clearFilters(FILTER_KEYS)}>Clear filters</button>
            )}
          </div>
          {visible.length === 0 && <div className="panel"><Empty title="No matching orders" /></div>}
          <div className="customer-order-list">
            {pagination.rows.map((order) => (
              <OrderCard
                key={order.order_id}
                order={order}
                product={catalog.get(order.product_id)}
                expanded={selectedOrder === order.order_id}
                onToggle={() => toggleOrder(order.order_id)}
              />
            ))}
          </div>
          {pagination.total > 0 && <Pagination label="Orders" pagination={pagination} />}
        </>
      )}
    </div>
  );
}

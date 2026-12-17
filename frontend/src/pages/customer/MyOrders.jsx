import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../../lib/api.js";
import { formatDate, formatPKR, humanize } from "../../lib/format.js";
import { useAsync } from "../../lib/useAsync.js";
import { Badge, Empty, ErrorNote, KeyValues, Loading, PageHead } from "../../components/ui.jsx";

export default function MyOrders() {
  const [open, setOpen] = useState(null);
  const { data, error, loading, reload } = useAsync(async () => {
    const [orders, products] = await Promise.all([api.orders(), api.products()]);
    return { orders, products: Object.fromEntries(products.map((p) => [p.product_id, p])) };
  }, []);

  return (
    <div className="stack-lg">
      <PageHead title="My orders" />
      <ErrorNote error={error} onRetry={reload} />
      {loading && !data && <Loading />}
      {data && data.orders.length === 0 && <Empty title="No orders yet" />}
      {data && data.orders.length > 0 && (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>Order</th>
                <th>Item</th>
                <th>Total</th>
                <th>Status</th>
                <th>Placed</th>
                <th aria-label="Details" />
              </tr>
            </thead>
            <tbody>
              {data.orders.map((o) => {
                const product = data.products[o.product_id];
                const isOpen = open === o.order_id;
                return [
                  <tr key={o.order_id}>
                    <td className="nowrap">{o.order_id}</td>
                    <td>
                      {product?.name || o.product_id}
                      {o.quantity > 1 && <span className="muted"> × {o.quantity}</span>}
                    </td>
                    <td className="num">{formatPKR(o.total_pkr)}</td>
                    <td>
                      <Badge value={o.order_status} />
                    </td>
                    <td className="nowrap">{formatDate(o.placed_at, false)}</td>
                    <td>
                      <button
                        className="btn btn-quiet btn-sm"
                        aria-expanded={isOpen}
                        onClick={() => setOpen(isOpen ? null : o.order_id)}
                      >
                        {isOpen ? "Hide" : "Details"}
                      </button>
                    </td>
                  </tr>,
                  isOpen && (
                    <tr key={`${o.order_id}-detail`} className="detail-row">
                      <td colSpan={6}>
                        <KeyValues
                          items={[
                            ["Payment", `${humanize(o.payment_status)} by ${humanize(o.payment_method).toLowerCase()}`],
                            ["Tracking number", o.tracking_number || "Available once shipped"],
                            ["Shipped", formatDate(o.shipped_at)],
                            ["Expected", formatDate(o.estimated_delivery_at)],
                            ["Delivered", formatDate(o.delivered_at)],
                            ["Warranty", product ? `${product.warranty_months} months` : null],
                          ]}
                        />
                        <Link className="btn btn-quiet btn-sm" to="/portal/assistant" state={{ orderId: o.order_id }}>
                          Get help with this order
                        </Link>
                      </td>
                    </tr>
                  ),
                ];
              })}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

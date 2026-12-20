import { useRef, useState } from "react";
import { ArrowLeft, Banknote, ShoppingBag } from "lucide-react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { ErrorNote, Field, Loading, PageHead, useToast } from "../../components/ui.jsx";
import { api } from "../../lib/api.js";
import { formatPKR } from "../../lib/format.js";
import { useAsync } from "../../lib/useAsync.js";
import { ProductIcon } from "./ProductCard.jsx";

function newCheckoutRequestId() {
  // getRandomValues also works when the demo is served over plain HTTP.
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  bytes[6] = (bytes[6] & 0x0f) | 0x40; // UUID version 4
  bytes[8] = (bytes[8] & 0x3f) | 0x80; // RFC UUID variant
  const hex = Array.from(bytes, (byte) => byte.toString(16).padStart(2, "0")).join("");
  return [hex.slice(0, 8), hex.slice(8, 12), hex.slice(12, 16), hex.slice(16, 20), hex.slice(20)].join("-");
}

function CheckoutForm({ product, reloadProduct }) {
  const [quantity, setQuantity] = useState("1");
  const [error, setError] = useState(null);
  const [submitting, setSubmitting] = useState(false);
  const lastRequest = useRef(null);
  const navigate = useNavigate();
  const toast = useToast();
  const units = Number(quantity);
  const total = units * product.price_pkr;
  const valid = Number.isInteger(units) && units >= 1 && units <= product.stock_units && total <= 2 ** 31 - 1;

  async function placeOrder(event) {
    event.preventDefault();
    if (submitting || !valid) return;
    setSubmitting(true);
    setError(null);

    try {
      const price = product.price_pkr;
      const previous = lastRequest.current;
      if (!previous || previous.quantity !== units || previous.unit_price_pkr !== price) {
        lastRequest.current = {
          product_id: product.product_id,
          quantity: units,
          unit_price_pkr: price,
          request_id: newCheckoutRequestId(),
        };
      }
      const order = await api.checkout(lastRequest.current);
      toast(`Order ${order.order_id} placed`);
      navigate(`/portal/orders?order=${encodeURIComponent(order.order_id)}`, { replace: true });
    } catch (err) {
      setError(err);
      if (err.status === 409) await reloadProduct();
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <form className="checkout-grid" onSubmit={placeOrder}>
      <section className="panel store-section">
        <header className="customer-order-heading">
          <span className="store-row-icon"><ProductIcon category={product.category} size={24} /></span>
          <div>
            <h2>{product.name}</h2>
            <p>{formatPKR(product.price_pkr)} each</p>
          </div>
        </header>
        <Field label="Quantity" hint={product.stock_units ? `${product.stock_units} in stock` : "Out of stock"}>
          <input type="number" required min={1} max={product.stock_units} step={1} value={quantity}
            onChange={(event) => setQuantity(event.target.value)} disabled={submitting || !product.stock_units} />
        </Field>
        <div className="checkout-payment">
          <Banknote size={22} aria-hidden="true" />
          <div>
            <h3>Cash on delivery</h3>
            <p className="muted small">This demo records your order with payment pending.</p>
          </div>
        </div>
      </section>
      <section className="panel checkout-summary">
        <h2>Order summary</h2>
        <dl>
          <div><dt>Unit price</dt><dd>{formatPKR(product.price_pkr)}</dd></div>
          <div><dt>Quantity</dt><dd>{units > 0 ? units : "—"}</dd></div>
          <div className="checkout-total"><dt>Order total</dt><dd>{formatPKR(units > 0 ? total : null)}</dd></div>
        </dl>
        {total > 2 ** 31 - 1 && <p className="small">Choose a lower quantity to place this order.</p>}
        <ErrorNote error={error} />
        <button className="btn btn-primary" type="submit" disabled={submitting || !valid}>
          <ShoppingBag size={18} aria-hidden="true" /> {submitting ? "Placing order…" : "Place order"}
        </button>
      </section>
    </form>
  );
}

export default function Checkout() {
  const { productId } = useParams();
  const { data: product, error, loading, reload } = useAsync(() => api.product(productId), [productId]);

  return (
    <div className="store-stack">
      <PageHead title="Checkout">
        <Link className="btn btn-quiet" to="/portal/products"><ArrowLeft size={17} /> Back to products</Link>
      </PageHead>
      <ErrorNote error={error} onRetry={reload} />
      {loading && !product && <Loading label="Loading product" />}
      {product?.product_id === productId && (
        <CheckoutForm key={productId} product={product} reloadProduct={reload} />
      )}
    </div>
  );
}

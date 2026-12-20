import { ArrowUpRight, Cable, HardDrive, Headphones, Keyboard, Package, ShieldCheck, Zap } from "lucide-react";
import { Link } from "react-router-dom";
import { formatPKR, humanize } from "../../lib/format.js";
import { Badge } from "../../components/ui.jsx";

const categoryIcons = new Map([
  ["accessories", Cable],
  ["audio", Headphones],
  ["charging", Zap],
  ["peripherals", Keyboard],
  ["storage", HardDrive],
]);

// The contact sheet follows this order, left to right across four columns.
const catalogImageNames = [
  "Wireless Mouse M20", "Mechanical Keyboard K60", "USB-C 65W Charger", "Bluetooth Earbuds E2",
  "Noise-Cancelling Headphones H5", "Power Bank 20000mAh", "USB-C Cable 2m", "1080p Webcam W10",
  "Laptop Stand Aluminum", "Portable SSD 500GB", "Desk Microphone M1", "USB Hub 7-Port",
];

export function ProductIcon({ category, size }) {
  const Icon = categoryIcons.get(category) || Package;
  return <Icon size={size} strokeWidth={1.35} aria-hidden="true" />;
}

export default function ProductCard({ product }) {
  const imageIndex = catalogImageNames.indexOf(product.name);
  const hasImage = imageIndex !== -1;
  const imagePosition = hasImage ? {
    backgroundPosition: `${(imageIndex % 4) * 100 / 3}% ${Math.floor(imageIndex / 4) * 50}%`,
  } : undefined;

  return (
    <article className="product-card">
      <div className={`product-art${hasImage ? " product-photo" : ""}`}
        data-category={product.category} style={imagePosition} aria-hidden="true">
        {!hasImage && <ProductIcon category={product.category} size={48} />}
      </div>
      <div className="product-card-body">
        <p className="product-category">{humanize(product.category)}</p>
        <h3>{product.name}</h3>
        <div className="product-price">
          <strong>{formatPKR(product.price_pkr)}</strong>
          <Badge value={product.stock_units > 0 ? "active" : "closed"}>
            {product.stock_units > 0 ? "In stock" : "Out of stock"}
          </Badge>
        </div>
        <div className="product-card-footer">
          <span><ShieldCheck size={16} aria-hidden="true" />
            {product.warranty_months === 0 ? "No warranty" : `${product.warranty_months}-month warranty`}
          </span>
          <Link to="/portal/assistant" state={{ message: `I have a question about ${product.name}.` }}
            aria-label={`Ask about ${product.name}`}>
            Ask <ArrowUpRight size={16} aria-hidden="true" />
          </Link>
        </div>
        {product.stock_units > 0 && (
          <Link className="btn btn-primary product-buy"
            to={`/portal/products/${encodeURIComponent(product.product_id)}/checkout`}
            aria-label={`Buy ${product.name}`}>
            Buy now
          </Link>
        )}
      </div>
    </article>
  );
}

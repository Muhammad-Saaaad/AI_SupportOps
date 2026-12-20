import { Search } from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { ErrorNote, Empty, Field, Loading, PageHead } from "../../components/ui.jsx";
import { api } from "../../lib/api.js";
import { humanize } from "../../lib/format.js";
import { useAsync } from "../../lib/useAsync.js";
import ProductCard from "./ProductCard.jsx";

export default function Products() {
  const { data: products, error, loading, reload } = useAsync(api.products, []);
  const [params, setParams] = useSearchParams();
  const query = params.get("q") || "";
  const category = params.get("category") || "";
  const sort = params.get("sort") || "";
  const categories = [...new Set((products || []).map((product) => product.category))].sort();
  const search = query.trim().toLowerCase();
  const visible = (products || []).filter((product) =>
    (!category || product.category === category) &&
    [product.name, product.category, product.product_id].some((value) => value.toLowerCase().includes(search))
  );
  if (sort === "price-asc") visible.sort((a, b) => a.price_pkr - b.price_pkr);
  if (sort === "price-desc") visible.sort((a, b) => b.price_pkr - a.price_pkr);

  function setFilter(key, value) {
    setParams((current) => {
      const next = new URLSearchParams(current);
      if (value) next.set(key, value);
      else next.delete(key);
      return next;
    }, { replace: true });
  }

  return (
    <div className="store-stack">
      <PageHead title="Products" lede="Browse the CartNest catalog and check prices, availability, and warranty coverage." />
      <div className="store-filters">
        <Field label="Search products">
          <span className="store-search">
            <Search size={18} aria-hidden="true" />
            <input type="search" value={query} placeholder="Product name or ID"
              onChange={(event) => setFilter("q", event.target.value)} />
          </span>
        </Field>
        <Field label="Category">
          <select value={category} onChange={(event) => setFilter("category", event.target.value)}>
            <option value="">All categories</option>
            {categories.map((value) => <option key={value} value={value}>{humanize(value)}</option>)}
          </select>
        </Field>
        <Field label="Sort by">
          <select value={sort} onChange={(event) => setFilter("sort", event.target.value)}>
            <option value="">Catalog order</option>
            <option value="price-asc">Price, low to high</option>
            <option value="price-desc">Price, high to low</option>
          </select>
        </Field>
      </div>
      <ErrorNote error={error} onRetry={reload} />
      {loading && !products && <Loading label="Loading products" />}
      {products && !visible.length && (
        <div className="panel">
          <Empty title={products.length ? "No matching products" : "No products available"}
            action={products.length > 0 && (
              <button className="btn btn-quiet" onClick={() => setParams({}, { replace: true })}>Clear filters</button>
            )} />
        </div>
      )}
      {visible.length > 0 && (
        <section className="stack-sm" aria-label="Catalog results">
          <p className="muted small" aria-live="polite">
            {visible.length} {visible.length === 1 ? "product" : "products"}
          </p>
          <div className="product-grid">
            {visible.map((product) => <ProductCard key={product.product_id} product={product} />)}
          </div>
        </section>
      )}
    </div>
  );
}

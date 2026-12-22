import { Search } from "lucide-react";
import { FilterSelect, Pagination } from "../../components/ListControls.jsx";
import { ErrorNote, Empty, Field, Loading, PageHead } from "../../components/ui.jsx";
import { api, loadAllRows } from "../../lib/api.js";
import {
  AVAILABILITY_OPTIONS, WARRANTY_OPTIONS, matchesSearch, productAvailability, productWarranty, uniqueValues,
  useListControls,
} from "../../lib/listControls.js";
import { useAsync } from "../../lib/useAsync.js";
import ProductCard from "./ProductCard.jsx";

const FILTER_KEYS = ["q", "category", "availability", "warranty", "sort"];
const SORTS = [
  { value: "price-asc", label: "Price, low to high" },
  { value: "price-desc", label: "Price, high to low" },
  { value: "name", label: "Name, A to Z" },
];

export default function Products() {
  const { data: products, error, loading, reload } = useAsync(() => loadAllRows(api.products), []);
  const { params, setFilter, clearFilters, paginate } = useListControls(12);
  const query = params.get("q") || "";
  const category = params.get("category") || "";
  const availability = params.get("availability") || "";
  const warranty = params.get("warranty") || "";
  const sort = params.get("sort") || "";
  const categories = uniqueValues(products || [], "category");
  const search = query.trim().toLowerCase();
  const visible = (products || []).filter((product) =>
    (!category || product.category === category) &&
    (!availability || productAvailability(product) === availability) &&
    (!warranty || productWarranty(product) === warranty) &&
    matchesSearch(search, product.name, product.category, product.product_id)
  );
  if (sort === "price-asc") visible.sort((a, b) => a.price_pkr - b.price_pkr);
  if (sort === "price-desc") visible.sort((a, b) => b.price_pkr - a.price_pkr);
  if (sort === "name") visible.sort((a, b) => a.name.localeCompare(b.name));
  const pagination = paginate(visible);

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
        <FilterSelect label="Category" value={category} onChange={(value) => setFilter("category", value)}
          all="All categories" options={categories} />
        <FilterSelect label="Availability" value={availability} onChange={(value) => setFilter("availability", value)}
          all="Any availability" options={AVAILABILITY_OPTIONS} />
        <FilterSelect label="Warranty" value={warranty} onChange={(value) => setFilter("warranty", value)}
          all="Any warranty" options={WARRANTY_OPTIONS} />
        <FilterSelect label="Sort by" value={sort} onChange={(value) => setFilter("sort", value)}
          all="Catalog order" options={SORTS} />
        {FILTER_KEYS.some((key) => params.get(key)) && (
          <button type="button" className="btn btn-quiet" onClick={() => clearFilters(FILTER_KEYS)}>Clear filters</button>
        )}
      </div>
      <ErrorNote error={error} onRetry={reload} />
      {loading && !products && <Loading label="Loading products" />}
      {products && !visible.length && (
        <div className="panel">
          <Empty title={products.length ? "No matching products" : "No products available"} />
        </div>
      )}
      {visible.length > 0 && (
        <section className="stack-sm" aria-label="Catalog results">
          <div className="product-grid">
            {pagination.rows.map((product) => <ProductCard key={product.product_id} product={product} />)}
          </div>
          <Pagination label="Products" pagination={pagination} />
        </section>
      )}
    </div>
  );
}

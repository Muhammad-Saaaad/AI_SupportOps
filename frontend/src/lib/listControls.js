import { useSearchParams } from "react-router-dom";

export function useListControls(defaultSize = 10) {
  const [params, setParams] = useSearchParams();
  const sizes = [defaultSize, 25, 50];
  const size = Number(params.get("size"));
  const pageSize = sizes.includes(size) ? size : defaultSize;
  const requestedPage = Number(params.get("page"));
  const explicitPage = Number.isSafeInteger(requestedPage) && requestedPage > 0;

  function setFilter(key, value) {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    // A new search starts at the first page even if a detail is open.
    next.set("page", "1");
    setParams(next, { replace: true });
  }

  function clearFilters(keys) {
    const next = new URLSearchParams(params);
    keys.forEach((key) => next.delete(key));
    next.set("page", "1");
    setParams(next, { replace: true });
  }

  function paginate(items, selectedIndex = -1) {
    const total = items.length;
    const pageCount = Math.max(1, Math.ceil(total / pageSize));
    const selectedPage = selectedIndex < 0 ? 1 : Math.floor(selectedIndex / pageSize) + 1;
    const page = Math.min(explicitPage ? requestedPage : selectedPage, pageCount);
    const start = (page - 1) * pageSize;

    return {
      rows: items.slice(start, start + pageSize),
      total,
      page,
      pageCount,
      pageSize,
      sizes,
      first: total ? start + 1 : 0,
      last: Math.min(start + pageSize, total),
      onPage(nextPage) {
        const next = new URLSearchParams(params);
        next.set("page", String(nextPage));
        setParams(next);
      },
      onPageSize(nextSize) {
        setFilter("size", String(nextSize));
      },
    };
  }

  return { params, setParams, setFilter, clearFilters, paginate };
}

export function matchesSearch(query, ...values) {
  return !query || values.some((value) => String(value ?? "").toLowerCase().includes(query));
}

export function uniqueValues(rows, field) {
  return [...new Set(rows.map((row) => row[field]).filter(Boolean))].sort((a, b) => a.localeCompare(b));
}

export const AVAILABILITY_OPTIONS = [
  { value: "in_stock", label: "In stock" },
  { value: "out_of_stock", label: "Out of stock" },
];

export const WARRANTY_OPTIONS = [
  { value: "covered", label: "With warranty" },
  { value: "none", label: "No warranty" },
];

export const productAvailability = (product) => product.stock_units > 0 ? "in_stock" : "out_of_stock";
export const productWarranty = (product) => product.warranty_months > 0 ? "covered" : "none";

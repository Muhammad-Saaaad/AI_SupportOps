import { ChevronFirst, ChevronLast, ChevronLeft, ChevronRight } from "lucide-react";
import { humanize } from "../lib/format.js";
import { Field } from "./ui.jsx";

export function FilterSelect({ label, value, onChange, options, all }) {
  const hasValue = options.some((option) => (typeof option === "string" ? option : option.value) === value);
  return (
    <Field label={label}>
      <select value={value} onChange={(event) => onChange(event.target.value)}>
        {all && <option value="">{all}</option>}
        {value && !hasValue && <option value={value}>{humanize(value)}</option>}
        {options.map((option) => {
          const item = typeof option === "string" ? { value: option, label: humanize(option) } : option;
          return <option key={item.value} value={item.value}>{item.label}</option>;
        })}
      </select>
    </Field>
  );
}

function pageNumbers(page, pageCount) {
  const first = Math.max(1, Math.min(page - 1, pageCount - 2));
  const last = Math.min(pageCount, first + 2);
  return Array.from({ length: last - first + 1 }, (_, index) => first + index);
}

export function Pagination({ label, pagination }) {
  const { total, page, pageCount, pageSize, sizes, first, last, onPage, onPageSize } = pagination;
  const atStart = page === 1;
  const atEnd = page === pageCount;
  const pages = pageNumbers(page, pageCount);

  return (
    <nav className="pagination" aria-label={`${label} pagination`}>
      <div className="pagination-meta">
        <span className="small muted" role="status">
          Showing {first}–{last} of {total}{pageCount > 1 && ` · Page ${page} of ${pageCount}`}
        </span>
        <label className="pagination-size small">
          Per page
          <select value={pageSize} onChange={(event) => onPageSize(Number(event.target.value))}>
            {sizes.map((size) => <option key={size} value={size}>{size}</option>)}
          </select>
        </label>
      </div>
      {pageCount > 1 && (
        <div className="pagination-pages">
          <button type="button" className="btn btn-quiet btn-sm" aria-label="First page" title="First page"
            disabled={atStart} onClick={() => onPage(1)}><ChevronFirst size={16} aria-hidden="true" /></button>
          <button type="button" className="btn btn-quiet btn-sm" aria-label="Previous page" title="Previous page"
            disabled={atStart} onClick={() => onPage(page - 1)}><ChevronLeft size={16} aria-hidden="true" /></button>
          {pages.map((number) => (
            <button type="button" key={number} className={`btn btn-sm ${number === page ? "btn-primary" : "btn-quiet"}`}
              aria-current={number === page ? "page" : undefined}
              aria-label={`Page ${number} of ${pageCount}`} onClick={() => number !== page && onPage(number)}>
              {number}
            </button>
          ))}
          <button type="button" className="btn btn-quiet btn-sm" aria-label="Next page" title="Next page"
            disabled={atEnd} onClick={() => onPage(page + 1)}><ChevronRight size={16} aria-hidden="true" /></button>
          <button type="button" className="btn btn-quiet btn-sm" aria-label="Last page" title="Last page"
            disabled={atEnd} onClick={() => onPage(pageCount)}><ChevronLast size={16} aria-hidden="true" /></button>
        </div>
      )}
    </nav>
  );
}

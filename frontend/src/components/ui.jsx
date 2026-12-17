import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { humanize } from "../lib/format.js";

/* ---------- Status badges ---------- */

const TONES = {
  waiting_for_approval: "wait",
  pending: "wait",
  pending_review: "wait",
  delayed: "wait",
  high: "danger",
  rejected: "danger",
  escalated: "danger",
  payment_failed: "danger",
  failed: "danger",
  cancelled: "muted",
  closed: "muted",
  approved: "good",
  responded: "good",
  delivered: "good",
  paid: "good",
  active: "good",
  medium: "info",
  shipped: "info",
  in_transit: "info",
};

export function Badge({ value, children }) {
  const tone = TONES[typeof value === "string" ? value.toLowerCase() : value] || "plain";
  return <span className={`badge badge-${tone}`}>{children ?? humanize(value)}</span>;
}

/* ---------- Feedback ---------- */

export function ErrorNote({ error, onRetry }) {
  if (!error) return null;
  return (
    <div className="note note-error" role="alert">
      <span>{error.message || String(error)}</span>
      {onRetry && (
        <button className="btn btn-quiet btn-sm" onClick={onRetry}>
          Try again
        </button>
      )}
    </div>
  );
}

export function Loading({ label = "Loading" }) {
  return (
    <div className="loading" role="status">
      <span className="spinner" aria-hidden="true" />
      {label}…
    </div>
  );
}

export function Empty({ title, children, action }) {
  return (
    <div className="empty">
      <p className="empty-title">{title}</p>
      {children && <p className="muted">{children}</p>}
      {action}
    </div>
  );
}

/* ---------- Toasts ---------- */

const ToastContext = createContext(() => {});

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([]);
  const push = useCallback((message, tone = "good") => {
    const id = Math.random().toString(36).slice(2);
    setToasts((list) => [...list, { id, message, tone }]);
    setTimeout(() => setToasts((list) => list.filter((t) => t.id !== id)), 3500);
  }, []);
  return (
    <ToastContext.Provider value={push}>
      {children}
      <div className="toasts" aria-live="polite">
        {toasts.map((t) => (
          <div key={t.id} className={`toast toast-${t.tone}`}>
            {t.message}
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export const useToast = () => useContext(ToastContext);

/* ---------- Modal ---------- */

export function Modal({ title, onClose, children, wide }) {
  const ref = useRef(null);
  useEffect(() => {
    const previous = document.activeElement;
    ref.current?.querySelector("input, select, textarea, button")?.focus();
    const onKey = (e) => e.key === "Escape" && onClose();
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("keydown", onKey);
      previous?.focus?.();
    };
  }, [onClose]);
  return (
    <div className="modal-backdrop" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div
        className={`modal ${wide ? "modal-wide" : ""}`}
        role="dialog"
        aria-modal="true"
        aria-label={title}
        ref={ref}
      >
        <header className="modal-head">
          <h2>{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label="Close">
            ×
          </button>
        </header>
        <div className="modal-body">{children}</div>
      </div>
    </div>
  );
}

export function ConfirmButton({ onConfirm, children, prompt = "Are you sure?", className = "btn btn-danger" }) {
  const [busy, setBusy] = useState(false);
  return (
    <button
      type="button"
      className={className}
      disabled={busy}
      onClick={async () => {
        if (!window.confirm(prompt)) return;
        setBusy(true);
        try {
          await onConfirm();
        } finally {
          setBusy(false);
        }
      }}
    >
      {children}
    </button>
  );
}

/* ---------- Forms ---------- */

export function Field({ label, hint, children, full }) {
  return (
    <label className={`field ${full ? "field-full" : ""}`}>
      <span className="field-label">{label}</span>
      {children}
      {hint && <span className="field-hint">{hint}</span>}
    </label>
  );
}

/**
 * Renders a form from a list of field definitions.
 * field: { name, label, type: text|email|password|number|select|textarea|checkbox|datetime,
 *          options, required, hint, full, nullable }
 */
export function ResourceForm({ fields, initial = {}, onSubmit, submitLabel = "Save", onCancel }) {
  const [values, setValues] = useState(() => {
    const start = {};
    fields.forEach((f) => {
      let value = initial[f.name] ?? (f.type === "checkbox" ? false : "");
      // A required <select> shows its first option, so start the value there too.
      if (f.type === "select" && f.required && !f.placeholder && value === "" && f.options.length) {
        const first = f.options[0];
        value = typeof first === "string" ? first : first.value;
      }
      start[f.name] = value;
    });
    return start;
  });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const set = (name, value) => setValues((v) => ({ ...v, [name]: value }));

  async function handleSubmit(e) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    const payload = {};
    fields.forEach((f) => {
      let value = values[f.name];
      if (f.type === "number") value = value === "" ? null : Number(value);
      if (f.type === "datetime") value = value ? new Date(value).toISOString() : null;
      if (value === "" && f.nullable) value = null;
      if (value === "" && !f.required) return;
      if (value === null && !f.nullable && f.type !== "datetime") return;
      payload[f.name] = value;
    });
    try {
      await onSubmit(payload);
    } catch (err) {
      setError(err);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="form-grid" onSubmit={handleSubmit}>
      {fields.map((f) => (
        <Field key={f.name} label={f.label} hint={f.hint} full={f.full || f.type === "textarea"}>
          {f.type === "select" ? (
            <select
              value={values[f.name]}
              required={f.required}
              onChange={(e) => set(f.name, e.target.value)}
            >
              {(!f.required || f.placeholder) && <option value="">{f.placeholder || "—"}</option>}
              {initial[f.name] && !f.options.some((o) => (o.value ?? o) === initial[f.name]) && (
                <option value={initial[f.name]}>{initial[f.name]}</option>
              )}
              {f.options.map((o) => {
                const opt = typeof o === "string" ? { value: o, label: humanize(o) } : o;
                return (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                );
              })}
            </select>
          ) : f.type === "textarea" ? (
            <textarea
              rows={f.rows || 4}
              maxLength={f.maxLength}
              value={values[f.name]}
              required={f.required}
              onChange={(e) => set(f.name, e.target.value)}
            />
          ) : f.type === "checkbox" ? (
            <span className="check">
              <input
                type="checkbox"
                checked={Boolean(values[f.name])}
                onChange={(e) => set(f.name, e.target.checked)}
              />
              {f.checkLabel || "Yes"}
            </span>
          ) : (
            <input
              type={f.type === "datetime" ? "datetime-local" : f.type || "text"}
              value={values[f.name]}
              required={f.required}
              min={f.min}
              minLength={f.minLength}
              onChange={(e) => set(f.name, e.target.value)}
            />
          )}
        </Field>
      ))}
      <ErrorNote error={error} />
      <div className="form-actions">
        {onCancel && (
          <button type="button" className="btn btn-quiet" onClick={onCancel}>
            Cancel
          </button>
        )}
        <button className="btn btn-primary" disabled={busy}>
          {busy ? "Saving…" : submitLabel}
        </button>
      </div>
    </form>
  );
}

/* ---------- Layout bits ---------- */

export function PageHead({ title, children, lede }) {
  return (
    <header className="page-head">
      <div>
        <h1>{title}</h1>
        {lede && <p className="lede">{lede}</p>}
      </div>
      {children && <div className="page-actions">{children}</div>}
    </header>
  );
}

export function KeyValues({ items }) {
  return (
    <dl className="kv">
      {items
        .filter(Boolean)
        .map(([key, value]) => (
          <div key={key}>
            <dt>{key}</dt>
            <dd>{value ?? "—"}</dd>
          </div>
        ))}
    </dl>
  );
}

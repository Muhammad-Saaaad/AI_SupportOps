export const TICKET_STATUSES = [
  "new",
  "triaged",
  "waiting_for_approval",
  "approved",
  "rejected",
  "draft_ready",
  "pending_review",
  "responded",
  "escalated",
  "closed",
];

// Matches what the agent stores (TicketClassification.priority).
export const PRIORITIES = ["High", "Medium", "Low"];

export const CATEGORIES = [
  "delivery_tracking",
  "delivery_delay",
  "return_refund",
  "damaged_wrong_item",
  "warranty",
  "cancellation",
  "payment_problem",
  "product_question",
];

// Use the historical ticket subjects as values, with readable labels in the picker.
export const SUBJECTS = [
  { value: "Delivery Tracking", label: "Delivery tracking" },
  { value: "Delivery Delay", label: "Delivery delay" },
  { value: "Return Refund", label: "Return or refund" },
  { value: "Damaged Wrong Item", label: "Damaged or wrong item" },
  { value: "Warranty", label: "Warranty" },
  { value: "Cancellation", label: "Cancellation" },
  { value: "Payment Problem", label: "Payment problem" },
  { value: "Product Question", label: "Product question" },
];

export const SUBJECT_FIELD = {
  name: "subject",
  label: "Subject",
  type: "select",
  placeholder: "Choose a subject",
  required: true,
  full: true,
  options: SUBJECTS,
};

export const ORDER_STATUSES = [
  "placed",
  "processing",
  "shipped",
  "in_transit",
  "delayed",
  "delivered",
  "cancelled",
  "payment_failed",
];

export const PAYMENT_STATUSES = ["paid", "pending", "failed", "refunded"];
export const CHANNELS = ["web_form", "email", "chat"];
export const TIERS = ["standard", "business"];
export const ACCOUNT_STATUSES = ["active", "suspended", "closed"];
export const PAYMENT_METHODS = ["cash_on_delivery", "card", "bank_transfer"];

/** "waiting_for_approval" -> "Waiting for approval" */
export function humanize(value) {
  if (value === null || value === undefined || value === "") return "—";
  const text = String(value).replace(/_/g, " ");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

const pkr = new Intl.NumberFormat("en-PK", { maximumFractionDigits: 0 });
export function formatPKR(value) {
  if (value === null || value === undefined) return "—";
  return `Rs ${pkr.format(value)}`;
}

export function formatDate(value, withTime = true) {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return date.toLocaleString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    ...(withTime ? { hour: "2-digit", minute: "2-digit" } : {}),
  });
}

export function timeAgo(value) {
  if (!value) return "";
  const seconds = Math.round((Date.now() - new Date(value).getTime()) / 1000);
  if (seconds < 60) return "just now";
  const units = [
    ["year", 31536000],
    ["month", 2592000],
    ["day", 86400],
    ["hour", 3600],
    ["minute", 60],
  ];
  for (const [unit, size] of units) {
    const n = Math.floor(seconds / size);
    if (n >= 1) return `${n} ${unit}${n > 1 ? "s" : ""} ago`;
  }
  return "";
}

/** Value for <input type="datetime-local"> from an ISO string. */
export function toLocalInput(value) {
  if (!value) return "";
  const date = new Date(value);
  const offset = date.getTimezoneOffset() * 60000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
}

export function fromLocalInput(value) {
  return value ? new Date(value).toISOString() : null;
}

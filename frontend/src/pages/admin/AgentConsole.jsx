import { Link, useOutletContext } from "react-router-dom";
import { api } from "../../lib/api.js";
import { humanize, SUBJECTS } from "../../lib/format.js";
import { useAsync } from "../../lib/useAsync.js";
import { Badge, ErrorNote, Field, KeyValues, PageHead } from "../../components/ui.jsx";

export default function AgentConsole() {
  const { data: customers } = useAsync(() => api.customers(), []);
  const { form, result, error, busy, elapsed, setField, run } = useOutletContext();
  const { data: orders } = useAsync(
    () => (form.customer_id ? api.orders({ customer_id: form.customer_id }) : Promise.resolve([])),
    [form.customer_id]
  );
  const set = (name) => (event) => setField(name, event.target.value);

  function handleSubmit(e) {
    e.preventDefault();
    run();
  }

  return (
    <div className="stack-lg">
      <PageHead
        title="Agent console"
        lede="Send a message to the support agent as if a customer wrote it. This runs the real agent: it can create tickets and approval requests."
      />
      <div className="two-col">
        <form className="panel form-grid" onSubmit={handleSubmit}>
          <Field label="Customer">
            <select required value={form.customer_id} onChange={set("customer_id")}>
              <option value="">Choose a customer</option>
              {(customers || []).map((c) => (
                <option key={c.customer_id} value={c.customer_id}>
                  {c.customer_id} · {c.name}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Order (optional)">
            <select value={form.order_id} onChange={set("order_id")} disabled={!form.customer_id}>
              <option value="">None</option>
              {(orders || []).map((o) => (
                <option key={o.order_id} value={o.order_id}>
                  {o.order_id} · {humanize(o.order_status)}
                </option>
              ))}
            </select>
          </Field>
          <Field label="Subject (optional)" full>
            <select value={form.subject} onChange={set("subject")}>
              <option value="">No subject</option>
              {SUBJECTS.map(({ value, label }) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          </Field>
          <Field label="Message" full>
            <textarea rows={5} required maxLength={5000} value={form.message} onChange={set("message")} />
          </Field>
          <div className="form-actions">
            <button className="btn btn-primary" disabled={busy}>
              {busy ? "Running agent…" : "Run agent"}
            </button>
          </div>
        </form>

        <section className="panel stack">
          <h2 className="panel-title">Result{elapsed && !busy ? ` (${elapsed}s)` : ""}</h2>
          <ErrorNote error={error} />
          {busy && <p className="muted">The agent usually takes 5 to 20 seconds.</p>}
          {!busy && !result && !error && <p className="muted">Run the agent to see its output here.</p>}
          {result && (
            <>
              <KeyValues
                items={[
                  [
                    "Ticket",
                    result.ticket_id ? <Link to={`/admin/tickets/${result.ticket_id}`}>{result.ticket_id}</Link> : "None created",
                  ],
                  ["Category", humanize(result.category)],
                  ["Priority", result.priority ? <Badge value={result.priority} /> : "—"],
                  ["Needs approval", result.human_approval_required ? <Badge value="pending">Yes</Badge> : "No"],
                  ["Next action", humanize(result.next_action)],
                  ["Return eligibility", result.return_eligibility === null || result.return_eligibility === undefined ? "—" : result.return_eligibility ? "Eligible" : "Not eligible"],
                ]}
              />
              {result.review_reason && (
                <div>
                  <h3>Review reason</h3>
                  <p className="message-body">{result.review_reason}</p>
                </div>
              )}
              {result.action_result && (
                <div>
                  <h3>Action result</h3>
                  <p className="message-body">{result.action_result}</p>
                </div>
              )}
              <div>
                <h3>Draft reply</h3>
                <p className="message-body">{result.draft_response || "No draft returned."}</p>
              </div>
              <details>
                <summary>Raw response</summary>
                <pre className="raw">{JSON.stringify(result, null, 2)}</pre>
              </details>
            </>
          )}
        </section>
      </div>
    </div>
  );
}

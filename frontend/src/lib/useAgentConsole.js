import { useEffect, useState } from "react";
import { api } from "./api.js";

const STORAGE_KEY = "cartnest.agentConsole";
const emptyForm = { customer_id: "", order_id: "", subject: "", message: "" };

export function clearAgentConsole() {
  try {
    sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // Storage may be disabled. Signing out still unmounts the staff layout.
  }
}

function restoreConsole(userId) {
  try {
    const saved = JSON.parse(sessionStorage.getItem(STORAGE_KEY));
    if (saved?.userId === userId && saved?.form) {
      if (saved.busy) {
        // A reload disconnects the request. Replaying it could create a second ticket.
        return {
          form: saved.form,
          error: "The page reloaded during a run. Check Tickets and Approvals before running it again.",
        };
      }
      return saved;
    }
  } catch {
    // Start fresh if the tab's storage is unavailable or unreadable.
  }
  return { form: emptyForm };
}

// The staff layout stays mounted while a run completes on another admin page.
export function useAgentConsole(userId) {
  const [state, setState] = useState(() => restoreConsole(userId));

  useEffect(() => {
    if (state.form === emptyForm) return;
    try {
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ ...state, userId }));
    } catch {
      // Keep the in-memory session usable even if browser storage is full.
      clearAgentConsole();
    }
  }, [state, userId]);

  function setField(name, value) {
    setState((previous) => {
      const form = { ...previous.form, [name]: value };
      if (name === "customer_id") form.order_id = "";
      return { ...previous, form };
    });
  }

  async function run() {
    if (state.busy) return;
    const { form } = state;
    setState({ form, busy: true });
    const started = performance.now();
    let outcome;
    try {
      const result = await api.ask({
        ...form,
        subject: form.subject || null,
        order_id: form.order_id || null,
      });
      outcome = { result };
      window.dispatchEvent(new Event("approvals:changed"));
    } catch (err) {
      outcome = { error: err.message };
    }
    const elapsed = ((performance.now() - started) / 1000).toFixed(1);
    setState((previous) => ({ form: previous.form, ...outcome, elapsed }));
  }

  return { ...state, setField, run };
}

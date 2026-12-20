# %%
import sys
from pathlib import Path

from langgraph.graph import END, START, StateGraph

working_dir = Path.cwd().resolve()
repo_root = next(
    (path for path in (working_dir, *working_dir.parents)
     if (path / "backend" / "__init__.py").is_file()),
    None,
)
if repo_root is None:
    raise RuntimeError(f"Could not find repository root from {working_dir}")
if str(repo_root) not in sys.path:
    sys.path.insert(0, str(repo_root))

from backend.agents.support_agent.states import RequestRoute, SupportState, InputState

from backend.agents.support_agent.main_agent.nodes import (
    RequestRouteClassification,
    gather_context,
    order_exists,
    order_lookup_node,
    parse_ids,
    policy_rag,
    product_lookup,
    route_after_main_agent,
)

from backend.agents.support_agent.ticket_classifier.nodes import ticket_management_graph
from backend.app.modules.approvals.service import PENDING_TICKET_STATUS

builder = StateGraph(SupportState)
builder.add_node("extract_order_id", parse_ids)
builder.add_node("check_order_id", order_exists)
builder.add_node("main_agent", RequestRouteClassification)
builder.add_node("order_lookup", order_lookup_node)
builder.add_node("product_lookup", product_lookup)
builder.add_node("policy_rag", policy_rag)
builder.add_node("gather_context", gather_context, defer=True)
builder.add_node("ticket_management", ticket_management_graph)

builder.add_edge(START, "extract_order_id")
builder.add_edge("extract_order_id", "check_order_id")
builder.add_edge("check_order_id", "main_agent")
builder.add_conditional_edges(
    "main_agent",
    route_after_main_agent,
    {
        "order_lookup": "order_lookup",
        "product_lookup": "product_lookup",
        "policy_rag": "policy_rag",
        "gather_context": "gather_context",
    },
)
builder.add_edge("order_lookup", "gather_context")
builder.add_edge("product_lookup", "gather_context")
builder.add_edge("policy_rag", "gather_context")
builder.add_edge("gather_context", "ticket_management")
builder.add_edge("ticket_management", END)

graph = builder.compile()


def evaluation_output(result: dict) -> dict:
    priority = result.get("priority")
    return_eligibility = result.get("return_eligibility")
    eligibility_values = {
        "provisionally_eligible": True,
        "outside_window": False,
        "unknown": None,
    }

    if priority is not None and not isinstance(priority, str):
        raise TypeError("Agent priority must be a string or None")
    if return_eligibility is not None and return_eligibility not in eligibility_values:
        raise ValueError(f"Unsupported return eligibility: {return_eligibility}")

    return {
        "ticket_id": result.get("ticket_id"),
        "category": result.get("category"),
        "priority": priority.lower() if isinstance(priority, str) else priority,
        "human_approval_required": result.get("requires_review"),
        "review_reason": result.get("review_reason"),
        "next_action": result.get("recommended_action"),
        "action_result": result.get("action_result"),
        "return_eligibility": eligibility_values.get(return_eligibility),
        "product_info": result.get("product_info"),
        "draft_response": result.get("draft_response"),
    }


async def run_support_agent(
    ticket: InputState,
    *,
    evaluation_mode: bool = False,
) -> dict:
    result = await graph.ainvoke(
        {**ticket.model_dump(), "evaluation_mode": evaluation_mode}
    )
    output = evaluation_output(result)
    if not evaluation_mode:
        matched_ticket_id = result.get("matched_ticket_id")
        decision = result.get("ticket_decision")
        output["created_ticket"] = decision is not None and decision.action == "create_ticket"
        held_followup = (
            decision is not None
            and decision.action in {"update_ticket", "no_change"}
            and any(
                candidate["ticket_id"] == matched_ticket_id
                and candidate["status"] == PENDING_TICKET_STATUS
                for candidate in result.get("existing_ticket_candidates") or []
            )
        )
        output["reply_held"] = result.get("approval_request_id") is not None or held_followup
        if held_followup:
            output["ticket_id"] = matched_ticket_id
    return output


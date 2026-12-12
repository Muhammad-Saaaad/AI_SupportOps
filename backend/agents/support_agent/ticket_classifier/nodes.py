import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv
from langchain.messages import HumanMessage, SystemMessage
from langchain_deepseek import ChatDeepSeek
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from backend.agents.support_agent.main_agent.nodes import handle_direct_response
from backend.agents.support_agent.states import (
    RecommendedAction,
    ReturnEligibility,
    RequestRoute,
    SupportState,
    TicketDecision,
)
from backend.app.modules.tickets.schemas import TicketCreate, TicketUpdate
from backend.app.modules.tickets.service import TicketService
from backend.db.models import ApprovalRequest
from backend.db.session import SessionLocal

load_dotenv()

PROMPT_DIR = Path(__file__).resolve().parents[2] / "prompts"
model = ChatDeepSeek(model="deepseek-chat")


def load_prompt(prompt_name: str) -> str:
    prompt_path = PROMPT_DIR / prompt_name
    if not prompt_path.is_file():
        raise FileNotFoundError(f"Prompt file not found: {prompt_path}")
    return prompt_path.read_text(encoding="utf-8")


class AssignPriority(BaseModel):
    priority: Literal["High", "Medium", "Low"]


class HumanApproval(BaseModel):
    requires_review: bool
    reason: str


class TicketCategory(BaseModel):
    category: Literal[
        "delivery_tracking",
        "delivery_delay",
        "return_refund",
        "damaged_wrong_item",
        "warranty",
        "cancellation",
        "payment_problem",
        "product_question",
    ]


class RecommendedNextActionOutput(BaseModel):
    recommended_action: RecommendedAction


priority_prompt = SystemMessage(content=load_prompt("priority.md"))
approval_prompt = SystemMessage(content=load_prompt("human_approval.md"))
category_prompt = SystemMessage(content=load_prompt("extract_category.md"))
recommended_next_action_prompt = SystemMessage(
    content=load_prompt("recommended_next_action.md")
)
ticket_manager_prompt = SystemMessage(
    content=load_prompt("ticket_management_decision_maker.md")
)
ticket_response_prompt = SystemMessage(
    content=load_prompt("ticket_customer_response.md")
)


def assign_priority(subject: str, message: str) -> str:
    input_message = HumanMessage(
        content=(
            f"Give priority to the following issue:\n"
            f"<Subject>{subject}</Subject>\n<Message>{message}</Message>"
        )
    )
    response = model.with_structured_output(AssignPriority).invoke(
        [priority_prompt, input_message]
    )
    return response.priority


def human_approval(subject: str, message: str) -> dict:
    input_message = HumanMessage(
        content=(
            "Is human approval required for the following request? Explain why.\n"
            f"<Subject>{subject}</Subject>\n<Message>{message}</Message>"
        )
    )
    response = model.with_structured_output(HumanApproval).invoke(
        [approval_prompt, input_message]
    )
    return {
        "requires_review": response.requires_review,
        "reason": response.reason,
    }


def classify_ticket_category(subject: str, message: str) -> dict:
    input_message = HumanMessage(
        content=(
            f"Classify the following ticket:\n"
            f"<Subject>{subject}</Subject>\n<Message>{message}</Message>"
        )
    )
    response = model.with_structured_output(TicketCategory).invoke(
        [category_prompt, input_message]
    )
    return {"category": response.category}


async def find_related_tickets(state: SupportState) -> dict:
    order_id = (
        state.get("order_id")
        if state.get("order_id_available") is True
        else None
    )
    order_info = state.get("order_info") or []
    if order_id is None and len(order_info) == 1:
        order_id = order_info[0].get("order_id")
    if order_id is None:
        return {"existing_ticket_candidates": []}

    async with SessionLocal() as db:
        tickets = await TicketService(db).get_relevant_tickets(
            customer_id=state["customer_id"],
            order_id=order_id,
            limit=5,
        )
    return {"existing_ticket_candidates": tickets}


def ticket_manager(state: SupportState) -> dict:
    request_route = state.get("request_route")
    if request_route is not None and request_route.requires_clarification:
        decision = TicketDecision(
            action="clarify",
            matched_ticket_id=None,
            reason="The main router determined that customer clarification is required.",
            update_summary=None,
            clarification_question=(
                request_route.clarification_question
                or "Could you please clarify what you need help with?"
            ),
        )
        return {
            "ticket_decision": decision,
            "matched_ticket_id": None,
            "ticket_update_summary": None,
        }

    context = {
        "customer_id": state["customer_id"],
        "customer_message": state["message"],
        "subject": state.get("subject"),
        "request_route": state.get("request_route"),
        "order_info": state.get("order_info"),
        "product_info": state.get("product_info"),
        "policy_context": state.get("policy_context"),
        "policy_ref": state.get("policy_ref") or {},
        "existing_ticket_candidates": (
            state.get("existing_ticket_candidates") or []
        ),
    }
    response = model.with_structured_output(TicketDecision).invoke(
        [
            ticket_manager_prompt,
            HumanMessage(
                content=json.dumps(context, ensure_ascii=False, default=str)
            ),
        ]
    )
    return {
        "ticket_decision": response,
        "matched_ticket_id": response.matched_ticket_id,
        "ticket_update_summary": response.update_summary,
    }


def validate_ticket_decision(state: SupportState) -> dict:
    decision = state.get("ticket_decision")
    if decision is None:
        raise ValueError("ticket_manager did not return a ticket decision")

    if decision.action == "clarify" and not decision.clarification_question:
        decision = decision.model_copy(
            update={
                "clarification_question": (
                    "Could you please clarify what you need help with?"
                )
            }
        )
        return {"ticket_decision": decision}

    if decision.action in {"update_ticket", "no_change"}:
        candidate_ids = {
            candidate.get("ticket_id")
            for candidate in state.get("existing_ticket_candidates") or []
        }
        if (
            not decision.matched_ticket_id
            or decision.matched_ticket_id not in candidate_ids
        ):
            decision = decision.model_copy(
                update={
                    "action": "clarify",
                    "matched_ticket_id": None,
                    "update_summary": None,
                    "clarification_question": (
                        decision.clarification_question
                        or "Could you clarify which existing support request you mean?"
                    ),
                }
            )
            return {
                "ticket_decision": decision,
                "matched_ticket_id": None,
                "ticket_update_summary": None,
            }

    return {
        "matched_ticket_id": decision.matched_ticket_id,
        "ticket_update_summary": decision.update_summary,
    }


def route_ticket_decision(state: SupportState) -> str:
    decision = state.get("ticket_decision")
    if decision is None:
        raise ValueError("ticket_decision is missing during graph routing")
    request_route = state.get("request_route")
    if (
        request_route is not None
        and not request_route.requires_clarification
        and (
            state.get("evaluation_mode") is True
            or (
                decision.action == "respond_only"
                and request_route.request_type == "product_question"
            )
        )
    ):
        return "classify_without_ticket"
    if (
        state.get("evaluation_mode") is True
        and decision.action == "update_ticket"
    ):
        return "draft_response"
    if (
        decision.action == "respond_only"
        and request_route is not None
        and request_route.request_type == "product_question"
    ):
        return "classify_product_response"
    return decision.action


def route_after_action(state: SupportState) -> str:
    if state.get("evaluation_mode") is True:
        return "draft_response"
    return "create_ticket"


def classify_without_ticket_node(state: SupportState) -> dict:
    classification = classify_ticket_category(
        state.get("subject") or "", state["message"]
    )
    priority = assign_priority(state.get("subject") or "", state["message"])
    approval = human_approval(state.get("subject") or "", state["message"])
    classification_state = {
        **state,
        **classification,
        "priority": priority,
        "requires_review": approval["requires_review"],
        "review_reason": approval["reason"],
    }
    recommendation = recommend_next_action_node(classification_state)
    return {
        **classification,
        "priority": priority,
        "requires_review": approval["requires_review"],
        "review_reason": approval["reason"],
        **recommendation,
    }


def classify_ticket_node(state: SupportState) -> dict:
    return classify_ticket_category(
        state.get("subject") or "", state["message"]
    )


def assign_priority_node(state: SupportState) -> dict:
    return {
        "priority": assign_priority(
            state.get("subject") or "", state["message"]
        )
    }


def check_human_approval_node(state: SupportState) -> dict:
    result = human_approval(state.get("subject") or "", state["message"])
    return {
        "requires_review": result["requires_review"],
        "review_reason": result["reason"],
    }


HUMAN_ACTIONS = {
    "check_return_eligibility_and_propose_case",
    "request_evidence_and_propose_replacement_case",
    "check_warranty_and_propose_service_case",
    "propose_cancellation_for_approval",
    "check_payment_status_and_escalate",
}


def recommend_next_action_node(state: SupportState) -> dict:
    if state.get("category") is None or state.get("priority") is None:
        raise ValueError(
            "Ticket category and priority must be set before recommending an action"
        )
    if state.get("requires_review") is None:
        raise ValueError(
            "Human-review decision must be set before recommending an action"
        )

    context = {
        "policy_refs": state.get("policy_ref") or {},
        "category": state["category"],
        "priority": state["priority"],
        "requires_review": state["requires_review"],
        "review_reason": state.get("review_reason"),
        "customer_message": state["message"],
        "subject": state.get("subject"),
        "order_info": state.get("order_info"),
        "product_info": state.get("product_info"),
    }
    response = model.with_structured_output(
        RecommendedNextActionOutput
    ).invoke(
        [
            recommended_next_action_prompt,
            HumanMessage(
                content=json.dumps(context, ensure_ascii=False, default=str)
            ),
        ]
    )
    return {"recommended_action": response.recommended_action}


def _verified_order(state: SupportState) -> dict | None:
    orders = state.get("order_info") or []
    order_id = state.get("order_id")
    if order_id:
        return next(
            (order for order in orders if order.get("order_id") == order_id),
            None,
        )
    return orders[0] if len(orders) == 1 else None


def _delivery_date(order: dict) -> date | None:
    delivered_at = order.get("delivered_at")
    if delivered_at is None:
        return None
    if isinstance(delivered_at, datetime):
        parsed = delivered_at
    elif isinstance(delivered_at, str):
        parsed = datetime.fromisoformat(delivered_at.replace("Z", "+00:00"))
    else:
        raise TypeError("Order delivered_at must be a datetime or ISO date string")
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).date()


def _order_action_context(order: dict | None) -> str:
    if order is None:
        return (
            "No unique verified order record was available, so no order-specific "
            "action was completed."
        )

    details = [
        f"Recorded order status: {order.get('order_status') or 'not available'}",
        f"Recorded payment status: {order.get('payment_status') or 'not available'}",
    ]
    if order.get("estimated_delivery_at"):
        details.append(
            f"Estimated delivery in the order record: {order['estimated_delivery_at']}"
        )
    if order.get("tracking_number"):
        details.append(
            f"Tracking number in the order record: {order['tracking_number']}"
        )
    else:
        details.append("No tracking number is present in the order record.")
    details.append("No live carrier events were fetched.")
    return " ".join(details)


def execute_recommended_action_node(state: SupportState) -> dict:
    action = state.get("recommended_action")
    if action is None:
        raise ValueError("A recommended action is required before action processing")

    order = _verified_order(state)
    return_eligibility: ReturnEligibility | None = None
    action_requires_human = action in HUMAN_ACTIONS

    if action in {
        "read_tracking_and_explain",
        "read_tracking_and_escalate_if_needed",
    }:
        action_result = _order_action_context(order)
        if (
            action == "read_tracking_and_escalate_if_needed"
            and order is not None
            and (
                order.get("order_status") == "delayed"
                or (
                    order.get("order_status") in {"shipped", "in_transit"}
                    and not order.get("tracking_number")
                )
            )
        ):
            action_result += " The recorded status indicates human follow-up is needed."
            action_requires_human = True
    elif action == "check_return_eligibility_and_propose_case":
        if order is None:
            return_eligibility = "unknown"
            action_result = (
                "Return eligibility could not be assessed because there is no unique "
                "verified order."
            )
        else:
            delivered_date = _delivery_date(order)
            if delivered_date is None:
                return_eligibility = "unknown"
                action_result = (
                    "Return eligibility could not be assessed because the order record "
                    "has no delivery date."
                )
            else:
                days_since_delivery = (
                    datetime.now(timezone.utc).date() - delivered_date
                ).days
                if days_since_delivery < 0:
                    return_eligibility = "unknown"
                    action_result = "The recorded delivery date is in the future."
                elif days_since_delivery <= 7:
                    return_eligibility = "provisionally_eligible"
                    action_result = (
                        f"The recorded delivery date is {days_since_delivery} calendar "
                        "days ago and falls within the P-03 request window. Staff must "
                        "confirm the item is unopened and in its original packaging, "
                        "then approve any return."
                    )
                else:
                    return_eligibility = "outside_window"
                    action_result = (
                        f"The recorded delivery date is {days_since_delivery} calendar "
                        "days ago, outside the standard 7-day P-03 request window. "
                        "Do not promise a return or refund."
                    )
    elif action == "request_evidence_and_propose_replacement_case":
        action_result = (
            "The draft should request photos of the damage, the received item, and "
            "the shipping label, and ask the customer to keep the packaging. A "
            "replacement has not been approved."
        )
    elif action == "check_warranty_and_propose_service_case":
        product = state.get("product_info") or {}
        warranty_months = product.get("warranty_months")
        warranty = (
            f"The verified catalog lists a {warranty_months}-month warranty."
            if warranty_months is not None
            else "No verified warranty duration was available."
        )
        action_result = (
            f"{warranty} The order and claim require human review; no warranty "
            "coverage or service case is confirmed."
        )
    elif action == "propose_cancellation_for_approval":
        if order is None:
            action_result = (
                "No unique verified order was available, so cancellation eligibility "
                "could not be assessed."
            )
        elif order.get("order_status") in {"placed", "processing"}:
            action_result = (
                "The recorded order status may be eligible for a cancellation request. "
                "A human must approve it; the order has not been cancelled."
            )
        else:
            action_result = (
                "The recorded order status is already dispatched or is not eligible "
                "for an assistant cancellation. No cancellation was made."
            )
    elif action == "check_payment_status_and_escalate":
        action_result = _order_action_context(order)
        action_result += (
            " Any account-specific payment investigation is pending human review; "
            "no payment or refund was changed."
        )
    elif action == "retrieve_catalog_and_policy_answer":
        product_info = state.get("product_info")
        policy_refs = state.get("policy_ref") or {}
        action_result = json.dumps(
            {
                "verified_product_info": product_info,
                "retrieved_policy_refs": policy_refs,
            },
            ensure_ascii=False,
            default=str,
        )
    else:
        raise ValueError(f"Unsupported recommended action: {action}")

    return {
        "action_result": action_result,
        "human_action_pending": (
            state.get("requires_review") is True or action_requires_human
        ),
        "return_eligibility": return_eligibility,
    }


async def create_ticket_node(state: SupportState) -> dict:
    if state.get("category") is None or state.get("priority") is None:
        raise ValueError(
            "Ticket category and priority must be classified before creation"
        )
    if state.get("requires_review") is None:
        raise ValueError(
            "Human-review decision must be set before ticket creation"
        )
    recommended_action = state.get("recommended_action")
    if recommended_action is None:
        raise ValueError("Recommended action must be set before ticket creation")

    order_id = (
        state.get("order_id")
        if state.get("order_id_available") is True
        else None
    )
    order_info = state.get("order_info") or []
    if order_id is None and len(order_info) == 1:
        order_id = order_info[0].get("order_id")

    subject = (state.get("subject") or "").strip() or "Customer support request"
    human_action_pending = (
        state.get("human_action_pending") is True or state["requires_review"]
    )
    status = "waiting_for_approval" if human_action_pending else "new"
    payload = TicketCreate(
        customer_id=state["customer_id"],
        order_id=order_id,
        subject=subject,
        message=state["message"],
        category=state["category"],
        priority=state["priority"],
        requires_review=state["requires_review"],
        status=status,
        recommended_action=recommended_action,
        policy_refs=state.get("policy_ref") or {},
    )
    async with SessionLocal() as db:
        ticket = await TicketService(db).create(payload)
    return {"ticket_id": ticket.ticket_id}


async def queue_human_action_node(state: SupportState) -> dict:
    if state.get("human_action_pending") is not True:
        return {"approval_request_id": None}

    ticket_id = state.get("ticket_id")
    recommended_action = state.get("recommended_action")
    if not ticket_id or not recommended_action:
        raise ValueError(
            "A created ticket and recommended action are required to queue human work"
        )

    reason_parts = [
        f"Recommended action: {recommended_action}",
        state.get("review_reason") or "This action requires human review.",
        state.get("action_result") or "",
    ]
    request = ApprovalRequest(
        ticket_id=ticket_id,
        reason="\n\n".join(part for part in reason_parts if part),
    )
    async with SessionLocal() as db:
        db.add(request)
        await db.commit()
        await db.refresh(request)
    return {"approval_request_id": request.id}


async def update_ticket_node(state: SupportState) -> dict:
    ticket_id = state.get("matched_ticket_id")
    if not ticket_id:
        raise ValueError(
            "A validated matched_ticket_id is required to update a ticket"
        )

    async with SessionLocal() as db:
        service = TicketService(db)
        ticket = await service.get(ticket_id)
        if ticket.customer_id != state["customer_id"]:
            raise ValueError(
                "Matched ticket does not belong to the authenticated customer"
            )
        appended = [
            ticket.message.rstrip(),
            f"Customer follow-up: {state['message'].strip()}",
        ]
        summary = (state.get("ticket_update_summary") or "").strip()
        if summary:
            appended.append(f"Update summary: {summary}")
        await service.update(
            ticket_id,
            TicketUpdate(message="\n\n".join(appended)),
        )
    return {"ticket_id": ticket_id}


def clarification_context_node(state: SupportState) -> dict:
    decision = state.get("ticket_decision")
    if decision is None or decision.action != "clarify":
        raise ValueError(
            "A clarify ticket decision is required to prepare clarification context"
        )

    route = state.get("request_route")
    if route is None:
        route_data = {
            "request_type": "unclear",
            "needs_order_lookup": False,
            "needs_product_lookup": False,
            "needs_policy_search": False,
            "requires_classification": False,
            "requires_clarification": True,
            "clarification_question": decision.clarification_question,
        }
    else:
        route_data = (
            route.model_dump()
            if hasattr(route, "model_dump")
            else dict(route)
        )
        route_data["requires_clarification"] = True
        route_data["clarification_question"] = decision.clarification_question

    result = handle_direct_response(
        {**state, "request_route": RequestRoute(**route_data)}
    )
    messages = result.get("messages")
    response = messages[-1] if isinstance(messages, list) and messages else None
    content = getattr(response, "content", None)
    if not isinstance(content, str):
        raise TypeError("handle_direct_response must return a text message")
    return {"clarification_context": content}


def draft_ticket_response(state: SupportState) -> dict:
    decision = state.get("ticket_decision")
    if decision is None:
        raise ValueError(
            "ticket_decision is required to draft the customer response"
        )

    context = {
        "action": decision.action,
        "decision_reason": decision.reason,
        "clarification_question": decision.clarification_question,
        "clarification_context": state.get("clarification_context"),
        "customer_message": state["message"],
        "subject": state.get("subject"),
        "customer_id": state["customer_id"],
        "ticket_id": state.get("ticket_id"),
        "matched_ticket_id": state.get("matched_ticket_id"),
        "ticket_update_summary": state.get("ticket_update_summary"),
        "requires_review": state.get("requires_review"),
        "policy_context": state.get("policy_context"),
        "policy_ref": state.get("policy_ref") or {},
        "recommended_action": state.get("recommended_action"),
        "action_result": state.get("action_result"),
        "return_eligibility": state.get("return_eligibility"),
        "human_action_pending": state.get("human_action_pending"),
        "order_info": state.get("order_info"),
        "product_info": state.get("product_info"),
    }
    response = model.invoke(
        [
            ticket_response_prompt,
            HumanMessage(
                content=json.dumps(context, ensure_ascii=False, default=str)
            ),
        ]
    )
    if not isinstance(response.content, str):
        raise TypeError("Ticket response model returned non-text content")
    return {"messages": [response], "draft_response": response.content}


workflow = StateGraph(SupportState, name="ticket_management_graph")
workflow.add_node("find_related_tickets", find_related_tickets)
workflow.add_node("ticket_manager", ticket_manager)
workflow.add_node("validate_ticket_decision", validate_ticket_decision)
workflow.add_node(
    "classify_without_ticket", classify_without_ticket_node
)
workflow.add_node("classify_ticket", classify_ticket_node)
workflow.add_node("assign_priority", assign_priority_node)
workflow.add_node("check_human_approval", check_human_approval_node)
workflow.add_node("recommend_next_action", recommend_next_action_node)
workflow.add_node("execute_recommended_action", execute_recommended_action_node)
workflow.add_node("create_ticket", create_ticket_node)
workflow.add_node("queue_human_action", queue_human_action_node)
workflow.add_node("update_ticket", update_ticket_node)
workflow.add_node("clarification_context", clarification_context_node)
workflow.add_node("draft_response", draft_ticket_response)

workflow.add_edge(START, "find_related_tickets")
workflow.add_edge("find_related_tickets", "ticket_manager")
workflow.add_edge("ticket_manager", "validate_ticket_decision")
workflow.add_conditional_edges(
    "validate_ticket_decision",
    route_ticket_decision,
    {
        "create_ticket": "classify_ticket",
        "update_ticket": "update_ticket",
        "no_change": "draft_response",
        "respond_only": "draft_response",
        "classify_without_ticket": "classify_without_ticket",
        "clarify": "clarification_context",
    },
)
workflow.add_edge("classify_without_ticket", "draft_response")
workflow.add_edge("classify_ticket", "assign_priority")
workflow.add_edge("assign_priority", "check_human_approval")
workflow.add_edge("check_human_approval", "recommend_next_action")
workflow.add_edge("recommend_next_action", "execute_recommended_action")
workflow.add_conditional_edges(
    "execute_recommended_action",
    route_after_action,
    {
        "create_ticket": "create_ticket",
        "draft_response": "draft_response",
    },
)
workflow.add_edge("create_ticket", "queue_human_action")
workflow.add_edge("queue_human_action", "draft_response")
workflow.add_edge("update_ticket", "draft_response")
workflow.add_edge("clarification_context", "draft_response")
workflow.add_edge("draft_response", END)
ticket_management_graph = workflow.compile()

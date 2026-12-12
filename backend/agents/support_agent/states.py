from typing import Literal, TypedDict

from langgraph.graph import MessagesState
from pydantic import BaseModel, Field


class InputState(BaseModel):
    customer_id: str
    subject: str | None
    message: str
    order_id: str | None = None


class RequestRoute(BaseModel):
    request_type: Literal[
        "general_policy",
        "product_question",
        "order_issue",
        "mixed",
        "unclear",
    ] = Field(description="The main type of customer request.")

    needs_order_lookup: bool = Field(
        description="Whether verified customer order information is needed."
    )
    needs_product_lookup: bool = Field(
        description="Whether an independent product database lookup is needed."
    )
    needs_policy_search: bool = Field(
        description="Whether company policy information is needed from RAG."
    )
    requires_classification: bool = Field(
        description="Whether the request should enter the ticket classification workflow."
    )
    requires_clarification: bool = Field(
        description="Whether the customer must clarify their request before proceeding."
    )
    clarification_question: str | None = Field(
        description="The question to ask when clarification is necessary. Otherwise null."
    )


class TicketDecision(BaseModel):
    action: Literal[
        "create_ticket",
        "update_ticket",
        "no_change",
        "respond_only",
        "clarify",
    ] = Field(description="The action selected for ticket management.")
    matched_ticket_id: str | None = Field(
        description="The existing ticket selected for an update or no-change action."
    )
    reason: str = Field(description="Why this ticket-management action was selected.")
    update_summary: str | None = Field(
        description="New information to append when updating an existing ticket."
    )
    clarification_question: str | None = Field(
        description="The question to ask when more information is required."
    )


RecommendedAction = Literal[
    "read_tracking_and_explain",
    "read_tracking_and_escalate_if_needed",
    "check_return_eligibility_and_propose_case",
    "request_evidence_and_propose_replacement_case",
    "check_warranty_and_propose_service_case",
    "propose_cancellation_for_approval",
    "check_payment_status_and_escalate",
    "retrieve_catalog_and_policy_answer",
]

ReturnEligibility = Literal[
    "provisionally_eligible",
    "outside_window",
    "unknown",
]


class SupportState(MessagesState):
    evaluation_mode: bool
    customer_id: str
    order_id: str | None
    subject: str | None
    message: str

    request_route: RequestRoute | None

    order_info: list[dict] | None
    product_info: dict | None
    policy_context: str | None
    policy_ref: dict[str, str] | None

    category: str | None
    priority: str | None

    requires_review: bool | None
    review_reason: str | None

    recommended_action: RecommendedAction | None
    action_result: str | None
    human_action_pending: bool | None
    approval_request_id: int | None
    return_eligibility: ReturnEligibility | None

    ticket_id: str | None
    draft_response: str | None

    existing_ticket_candidates: list[dict] | None
    ticket_decision: TicketDecision | None
    matched_ticket_id: str | None
    ticket_update_summary: str | None
    clarification_context: str | None

    order_id_available: bool | None
    order_selection_question: str | None


class OrderState(TypedDict):
    customer_id: str
    order_id: str | None
    subject: str | None
    message: str

    order_info: list[dict] | None
    product_info: dict | None
    policy_context: str | None
    draft_response: str | None

    order_id_available: bool
    order_selection_question: str | None


OrderStatus = Literal[
    "cancelled",
    "placed",
    "payment_failed",
    "shipped",
    "delayed",
    "in_transit",
    "processing",
    "delivered",
]

class OrderStatusSelection(BaseModel):
    statuses: list[OrderStatus] = Field(max_length=2)
    requires_clarification: bool
    clarification_question: str | None

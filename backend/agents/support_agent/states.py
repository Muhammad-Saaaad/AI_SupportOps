from typing import Literal, TypedDict

from langgraph.graph import MessagesState
from pydantic import BaseModel, Field


class InputState(BaseModel):
    customer_id: str
    subject: str | None
    message: str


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


class SupportState(MessagesState):
    customer_id: str
    order_id: str | None
    subject: str | None
    message: str

    request_route: RequestRoute | None

    order_info: list[dict] | None
    product_info: dict | None
    policy_context: str | None

    category: str | None
    priority: str | None

    requires_review: bool | None
    review_reason: str | None

    ticket_id: str | None
    draft_response: str | None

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

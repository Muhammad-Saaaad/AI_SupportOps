import re

from dotenv import load_dotenv
from langchain.messages import HumanMessage
from langchain_core.documents import Document
from langchain_deepseek import ChatDeepSeek
from langsmith import traceable
from pydantic import BaseModel, TypeAdapter

from backend.agents.support_agent.order_agent.nodes import order_graph
from backend.agents.support_agent.prompt_loader import format_prompt_messages
from backend.agents.support_agent.states import InputState, RequestRoute, SupportState
from backend.agents.rag.rag_pipeline import TIMING_ONLY, loaded_vector_store
from backend.app.modules.orders.repository import OrderRepository
from backend.app.modules.products.repository import ProductRepository
from backend.app.modules.products.schemas import ProductResponse
from backend.db.session import SessionLocal

load_dotenv()

model = ChatDeepSeek(model="deepseek-chat", temperature=0)
ORDER_ID_PATTERN = re.compile(r"(?<![\w-])CN-[0-9]{5,}(?![\w-])", re.IGNORECASE)


class ParseOrderId(BaseModel):
    order_id: str | None


def parse_ids(state: InputState) -> SupportState:
    """Graph node `extract_order_id`: first step of the main graph.

    Uses the caller's `order_id` when given, then looks for one distinct
    CartNest order ID in the message. Falls back to `order_id_extraction`
    when there is no unique match.
    Returns a full SupportState with every other field reset to None.
    """
    order_id = state.order_id
    if order_id is None:
        matches = {match.upper() for match in ORDER_ID_PATTERN.findall(state.message)}
        if len(matches) == 1:
            order_id = matches.pop()

    if order_id is None:
        response = model.with_structured_output(ParseOrderId).invoke(
            format_prompt_messages(
                "order_id_extraction",
                {"message": state.message},
                fallback_human=HumanMessage(content=state.message),
            )
        )
        order_id = response.order_id
    return {
        "messages": [],
        "customer_id": state.customer_id,
        "order_id": order_id,
        "subject": state.subject,
        "message": state.message,
        "request_route": None,
        "order_info": None,
        "product_info": None,
        "policy_context": None,
        "policy_ref": None,
        "category": None,
        "priority": None,
        "requires_review": None,
        "review_reason": None,
        "recommended_action": None,
        "action_result": None,
        "human_action_pending": None,
        "approval_request_id": None,
        "return_eligibility": None,
        "ticket_id": None,
        "draft_response": None,
        "existing_ticket_candidates": None,
        "ticket_decision": None,
        "matched_ticket_id": None,
        "ticket_update_summary": None,
        "clarification_context": None,
        "order_id_available": None,
        "order_selection_question": None,
    }


async def order_exists(state: SupportState) -> dict:
    """Graph node `check_order_id`: keep the order ID only if it is the customer's.

    Looks the order up by (customer_id, order_id). Sets
    `order_id_available`; an unknown or foreign order clears `order_id`.
    """
    order_id = state.get("order_id")
    if not order_id:
        return {"order_id": None, "order_id_available": False}

    async with SessionLocal() as db:
        order = await OrderRepository(db).get_by_customer(
            state["customer_id"], order_id
        )
    if order is None:
        return {"order_id": None, "order_id_available": False}
    return {"order_id": order_id, "order_id_available": True}


def RequestRouteClassification(state: SupportState) -> dict:
    """Graph node `main_agent`: decide what context the request needs.

    Calls the LLM (prompt `main_router`) for a RequestRoute: the request
    type, which lookups to run (order, product, policy), and whether the
    customer must clarify first.
    """
    messages = format_prompt_messages(
        "main_router",
        {
            "customer_id": state["customer_id"],
            "subject": state.get("subject") or "",
            "message": state["message"],
            "order_id": state.get("order_id") or "",
        },
    )
    response = model.with_structured_output(RequestRoute).invoke(
        messages
    )
    return {"request_route": response}


def route_after_main_agent(state: SupportState) -> list[str]:
    route = state.get("request_route")
    if route is None:
        raise ValueError("request_route is required before main-agent routing")
    if route.requires_clarification:
        return ["gather_context"]

    selected_nodes = []
    if route.needs_order_lookup:
        selected_nodes.append("order_lookup")
    if route.needs_product_lookup:
        selected_nodes.append("product_lookup")
    if route.needs_policy_search:
        selected_nodes.append("policy_rag")
    if not selected_nodes:
        return ["gather_context"]
    return selected_nodes


async def product_lookup(state: SupportState) -> dict:
    """Graph node `product_lookup`: find the product named in the message.

    Matches catalog names inside the subject and message and keeps the
    longest match. Returns `product_info` as JSON-ready data, or None.
    Raises ValueError if two equally specific names both match.
    """
    query = "\n".join(
        part for part in (state.get("subject"), state["message"]) if part
    )
    async with SessionLocal() as db:
        product = await ProductRepository(db).find_mentioned_in_text(query)

    if product is None:
        return {"product_info": None}

    product_response = TypeAdapter(ProductResponse).validate_python(product)
    return {
        "product_info": TypeAdapter(ProductResponse).dump_python(
            product_response, mode="json"
        )
    }


def handle_direct_response(state: SupportState) -> dict:
    request_route = state.get("request_route")
    if request_route is None:
        raise ValueError("request_route is required to draft a direct response")

    messages = format_prompt_messages(
        "clarification",
        {
            "message": state["message"],
            "subject": state.get("subject") or "",
            "requires_clarification": request_route.requires_clarification,
            "clarification_question": request_route.clarification_question or "",
        },
    )
    response = model.invoke(messages)
    return {"messages": [response]}


@traceable(name="Build policy search query", **TIMING_ONLY)
def _build_policy_query(message: str, subject: str | None) -> str:
    return f"Customer issue: {message}\nSubject: {subject or ''}"


@traceable(name="Build policy context", **TIMING_ONLY)
def _build_policy_context(results: list[Document]) -> dict:
    policy_ref: dict[str, str] = {}
    for result in results:
        document_id = result.metadata.get("document_id")
        if not isinstance(document_id, str) or not document_id:
            raise ValueError("Retrieved policy document is missing document_id metadata")
        if document_id in policy_ref:
            raise ValueError(f"Duplicate policy reference retrieved: {document_id}")
        policy_ref[document_id] = result.page_content

    policy_context = "".join(
        f"Content: {result.page_content}\n----------------------\n"
        for result in results
    )
    return {"policy_context": policy_context, "policy_ref": policy_ref}


@traceable(name="Policy retrieval", **TIMING_ONLY)
def policy_rag(state: SupportState) -> dict:
    """Graph node `policy_rag`: retrieve the policies relevant to the message.

    Runs a top-4 similarity search on the Qdrant knowledge base. Returns
    `policy_context` (joined chunk text) and `policy_ref`
    (document_id -> chunk text). Raises ValueError on a chunk without a
    document_id or a duplicate document_id.
    """
    query = _build_policy_query(state["message"], state.get("subject"))
    results = loaded_vector_store.similarity_search(query, k=4)
    return _build_policy_context(results)


def gather_context(state: dict) -> dict:
    """Graph node `gather_context`: join point after the parallel lookups.

    Registered with defer=True so it waits for every branch that ran.
    Returns the state unchanged.
    """
    return state


async def order_lookup_node(state: SupportState) -> dict:
    """Graph node `order_lookup`: run the order sub-graph and copy back its result.

    Returns `order_info`, `product_info`, `order_id`, `order_id_available`
    and `order_selection_question` (a question asking which order the
    customer means, or None).
    """
    order_state = {
        "customer_id": state["customer_id"],
        "order_id": state.get("order_id"),
        "subject": state.get("subject"),
        "message": state["message"],
        "order_info": state.get("order_info"),
        "product_info": state.get("product_info"),
        "policy_context": state.get("policy_context"),
        "draft_response": state.get("draft_response"),
        "order_id_available": state.get("order_id_available") is True,
        "order_selection_question": None,
    }
    result = await order_graph.ainvoke(order_state)
    return {
        "order_info": result.get("order_info"),
        "product_info": result.get("product_info"),
        "order_selection_question": result.get("order_selection_question"),
        "order_id": result.get("order_id"),
        "order_id_available": result.get("order_id_available"),
    }

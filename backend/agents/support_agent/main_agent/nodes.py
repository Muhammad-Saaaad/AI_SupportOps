from pathlib import Path

from dotenv import load_dotenv
from langchain.messages import HumanMessage, SystemMessage
from langchain_deepseek import ChatDeepSeek
from pydantic import BaseModel, TypeAdapter

from backend.agents.support_agent.order_agent.nodes import order_graph
from backend.agents.support_agent.states import InputState, RequestRoute, SupportState
from backend.app.modules.orders.repository import OrderRepository
from backend.app.modules.products.repository import ProductRepository
from backend.app.modules.products.schemas import ProductResponse
from backend.db.session import SessionLocal

load_dotenv()

PROMPT_DIR = Path(__file__).resolve().parents[2] / "prompts"
model = ChatDeepSeek(model="deepseek-chat", temperature=0)


def load_prompt(prompt_name: str) -> str:
    prompt_path = PROMPT_DIR / prompt_name
    if not prompt_path.is_file():
        raise FileNotFoundError(f"Prompt file not found: {prompt_path}")
    return prompt_path.read_text(encoding="utf-8")


class ParseOrderId(BaseModel):
    order_id: str | None


main_router_prompt = SystemMessage(content=load_prompt("main_router.md"))
parse_order_id_prompt = SystemMessage(load_prompt("order_id_extraction.md"))
clarification_prompt = SystemMessage(load_prompt("clarification.md"))


def parse_ids(state: InputState) -> SupportState:
    order_id = state.order_id
    if order_id is None:
        response = model.with_structured_output(ParseOrderId).invoke(
            [parse_order_id_prompt, HumanMessage(content=state.message)]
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
    input_message = HumanMessage(
        content=(
            f"Here is the context:\n"
            f"<Subject>{state.get('subject') or ''}</Subject>\n"
            f"<Message>{state['message']}</Message>\n"
            f"<Customer ID>{state['customer_id']}</Customer ID>\n"
            f"<Order ID>{state.get('order_id') or ''}</Order ID>"
        )
    )
    response = model.with_structured_output(RequestRoute).invoke(
        [main_router_prompt, input_message]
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

    human_message = HumanMessage(
        content=(
            f"Customer message: {state['message']}\n"
            f"Subject: {state.get('subject') or ''}\n"
            f"Requires clarification: {request_route.requires_clarification}\n"
            f"Clarification question: {request_route.clarification_question or ''}"
        )
    )
    response = model.invoke([clarification_prompt, human_message])
    return {"messages": [response]}


def policy_rag(state: SupportState) -> dict:
    from backend.agents.rag.rag_pipeline import loaded_vector_store

    query = (
        f"Customer issue: {state['message']}\n"
        f"Subject: {state.get('subject') or ''}"
    )
    results = loaded_vector_store.similarity_search(query, k=4)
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


def gather_context(state: dict) -> dict:
    return state


async def order_lookup_node(state: SupportState) -> dict:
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

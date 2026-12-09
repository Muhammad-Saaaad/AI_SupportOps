import sys
from typing import Literal
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, TypeAdapter, Field
from langchain.messages import HumanMessage, SystemMessage
from langchain_deepseek import ChatDeepSeek

from backend.agents.rag.rag_pipeline import loaded_vector_store
from backend.app.modules.orders.service import OrderService
from backend.app.modules.products.service import ProductService
from backend.app.modules.orders.schemas import OrderResponse
from backend.app.modules.products.schemas import ProductResponse
from backend.app.modules.orders.repository import OrderRepository
from backend.db.session import SessionLocal
from backend.agents.support_agent.states import (
    InputState,
    OrderStatusSelection,
    RequestRoute,
    SupportState,
)

load_dotenv()

def find_prompt_dir() -> Path:
    working_dir = Path.cwd().resolve()
    for base_dir in (working_dir, *working_dir.parents):
        candidates = (
            base_dir / "prompts",
            base_dir / "agents" / "prompts",
            base_dir / "backend" / "agents" / "prompts",
        )
        for candidate in candidates:
            if (candidate / "main_router.md").is_file():
                return candidate

    raise FileNotFoundError(
        f"Could not locate prompts/main_router.md from {working_dir}"
    )

PROMPT_DIR = find_prompt_dir()

def load_prompt(prompt_name: str) -> str:
    prompt_path = PROMPT_DIR / prompt_name

    if not prompt_path.is_file():
        raise FileNotFoundError(
            f"Prompt file not found: {prompt_path}"
        )

    return prompt_path.read_text(encoding="utf-8")

# setting up the repository root for imports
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

# define model
model = ChatDeepSeek(model='deepseek-chat')

# Define structured output model for order ID parsing
class ParseOrderId(BaseModel):
    order_id : str | None

class AssignPriority(BaseModel):
    priority : Literal["High", "Medium", "Low"]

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
        "product_question"
    ]

# Define System proppts for different nodes.
parse_order_id_prompt = SystemMessage(
    load_prompt("order_id_extraction.md")
)

priority_system_mesage = SystemMessage(
    load_prompt("priority.md")
)

approval_prompt = SystemMessage(
    load_prompt("human_approval.md")
)

category_prompt = SystemMessage(
    load_prompt("extract_category.md")
)

clarification_prompt = SystemMessage(
    load_prompt("clarification.md")
)

order_status_selection_prompt = SystemMessage(
    load_prompt("order_status_selection.md")
)

parse_order_id_prompt = SystemMessage(
    load_prompt("order_id_extraction.md")
)

# Define Nodes for main agent

def parse_ids(state: InputState) -> SupportState:
    response = model.with_structured_output(ParseOrderId).invoke([parse_order_id_prompt] + [state.message])
    
    state = SupportState(
        customer_id=state.customer_id,
        order_id=response.order_id,
        subject=state.subject,
        message=state.message,

        request_route = None,
        order_info = None,
        product_info = None,
        policy_context = None,
        category = None,
        priority = None,
        requires_review = None,
        review_reason = None,
        ticket_id = None,
        draft_response = None,
        order_id_available = None,
        order_selection_question = None        
    )
    return state

async def order_exists(state: SupportState) -> dict:
    customer_id = state['customer_id']
    order_id = state['order_id']
    if not order_id:
        state['order_id_available'] = False
        return state

    async with SessionLocal() as db:
        order = await OrderRepository(db).get_by_customer(customer_id, order_id)
    exists = order is not None
    state['order_id_available'] = exists
    return state

def assign_priority(subject: str, message: str) -> dict:

    input_msg = HumanMessage(content=f"Give priority to the following issue: \n<Subject>: {subject} </Subject>\n<Message>: {message}</Message>")
    response = model.with_structured_output(AssignPriority).invoke([priority_system_mesage] + [input_msg])    
    return response.priority

def human_approval(subject: str, message: str) -> dict: # rag_policy: str | None

    input_msg = HumanMessage(content=f"Is human approval required for the following request: \n<Subject>: {subject} </Subject>\n<Message>: {message}</Message>\n. Also explain the reason.")
    response = model.with_structured_output(HumanApproval).invoke([approval_prompt] + [input_msg])
    return {"requires_review": response.requires_review, "reason": response.reason}


def classify_ticket_category(subject: str, message: str | None) -> dict:

    input_msg = HumanMessage(content=f"Classify the following ticket: \n<Subject>: {subject} </Subject>\n<Message>: {message}</Message>")
    response = model.with_structured_output(TicketCategory).invoke([category_prompt] + [input_msg])
    return {"category": response.category}

def handle_direct_response(state: SupportState) -> SupportState:
    request_route = state["request_route"]

    if request_route.requires_clarification:
        # Ask the clarification question
        question = request_route.clarification_question
        human_msg = HumanMessage(
            content=f"""
                Here is the context for you:
                    customer_message: {state['message']}
                    subject: {state['subject']}
                    requires_clarification: {request_route.requires_clarification}
                    Clarification question: {question}
            """
        )
        response = model.invoke([clarification_prompt, human_msg])
        return {"messages": response}
    else:
        human_msg = HumanMessage(
            content=f"""
                Here is the context for you:
                    customer_message: {state['message']}
                    subject: {state['subject']}
            """
        )
        response = model.invoke([clarification_prompt, human_msg])
        return {"messages": response}

def policy_rag(state: SupportState) -> dict:
    query = f"""
        Customer issue: {state['message']}
        Subject: {state['subject']}
    """
    results = loaded_vector_store.similarity_search(query, k=4)
    policy_context = ""

    for result in results:
        policy_context += "Content: " + result.page_content + "\n----------------------\n"
    return {"policy_context": policy_context}

def gather_context(dict_: dict) -> SupportState:
    # Gather all necessary context for response generation.
    # This is a placeholder function. Implement as needed.
    return dict_

# Define Nodes for order agent

async def fetch_orders(state: SupportState) -> SupportState:
    async with SessionLocal() as db:
        service = OrderService(db)
        if not state['order_id_available'] or state['order_id'] is None: 
            orders = await service.list(
                customer_id=state['customer_id'], offset=0, limit=50
            )
                
        else:
            orders = await service.get_by_customer(
                customer_id=state['customer_id'], order_id=state['order_id']
            )
            orders = [orders] if orders else []

    adapter = TypeAdapter(list[OrderResponse])
    validated_orders = adapter.validate_python(orders)
    state['order_info'] = adapter.dump_python(validated_orders, mode="json")
    return state

async def fetch_product(product_id: str) -> dict: # if we have only single order.
    async with SessionLocal() as db:
        product = await ProductService(db).get(product_id=product_id)

    adapter = TypeAdapter(ProductResponse)
    validated_product = adapter.validate_python(product)
    return adapter.dump_python(validated_product, mode="json")


async def fetch_first_order_product(state: SupportState) -> SupportState:
    orders = state.get("order_info") or []
    if not orders:
        return {}
    
    product_id = orders[0].get("product_id")
    if not product_id:
        raise ValueError("The first order does not contain a product ID")
    
    product = await fetch_product(product_id)
    state['product_info'] = product
    return state

async def order_selection_question_maker(state: SupportState) -> dict:
    selection = model.with_structured_output(OrderStatusSelection).invoke(
        [
            order_status_selection_prompt,
            HumanMessage(
                content=(
                    f"Subject: {state.get('subject') or '(not provided)'}\n"
                    f"Message: {state['message']}"
                )
            ),
        ]
    )

    if selection.requires_clarification or not selection.statuses:
        question = selection.clarification_question or (
            "Could you briefly describe the issue with your order so I can narrow down which order you mean?"
        )
        return {
            "order_info": [],
            "order_selection_question": question,
        }

    statuses = list(dict.fromkeys(selection.statuses))
    async with SessionLocal() as db:
        matching_orders = await OrderService(db).list_by_customer_and_statuses(
            customer_id=state["customer_id"],
            statuses=statuses,
            limit=10,
        )

    if not matching_orders:
        return {
            "order_info": [],
            "order_selection_question": (
                "I couldn't find any of your orders matching "
                f"{', '.join(statuses)}. Could you share the order ID or clarify the issue?"
            ),
        }

    validated_orders = TypeAdapter(list[OrderResponse]).validate_python(matching_orders)
    order_info = TypeAdapter(list[OrderResponse]).dump_python(
        validated_orders, mode="json"
    )
    if len(order_info) == 1:
        product_info = await fetch_product(order_info[0]["product_id"])
        return {
            "order_info": order_info,
            "product_info": product_info,
            "order_selection_question": None,
        }

    status_text = ", ".join(sorted({order["order_status"] for order in order_info}))
    product_cache: dict[str, dict] = {}
    order_lines = []
    for order in order_info:
        product_id = order["product_id"]
        if product_id not in product_cache:
            product_cache[product_id] = await fetch_product(product_id)
        product = product_cache[product_id]
        order_lines.append(
            "\n".join(
                [
                    f"- Order ID: {order['order_id']}",
                    f"  Product: {product['name']} ({product['category']})",
                    f"  Quantity: {order['quantity']}",
                    f"  Status: {order['order_status']}",
                    f"  Placed: {order['placed_at'] or 'Not available'}",
                    f"  Estimated delivery: {order['estimated_delivery_at'] or 'Not available'}",
                    f"  Tracking number: {order['tracking_number'] or 'Not available'}",
                ]
            )
        )
    output_message = (
        f"I found these up to 10 most recent orders matching {status_text}. "
        "Which one are you asking about? If yours isn't listed, please share its order ID.\n"
        + "\n".join(order_lines)
    )
    return {
        "order_info": order_info,
        "order_selection_question": output_message,
    }

def gather_order_context(state: SupportState) -> dict:
    order_selection_question = state.get("order_selection_question", None)
    order_info = state.get("order_info", None)
    product_info = state.get("product_info", None)

    return {
        "order_selection_question": order_selection_question,
        "order_info": order_info,
        "product_info": product_info
    }

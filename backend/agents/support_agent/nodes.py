import sys
from typing import Literal, TypedDict
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, TypeAdapter, Field
from langchain.messages import HumanMessage, SystemMessage
from langchain_deepseek import ChatDeepSeek
from langgraph.graph import END

from backend.app.modules.orders.service import OrderService
from backend.app.modules.products.service import ProductService
from backend.app.modules.orders.schemas import OrderResponse
from backend.app.modules.products.schemas import ProductResponse
from backend.app.modules.orders.repository import OrderRepository
from backend.db.session import SessionLocal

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

# define state schmea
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
        "unclear"
    ] = Field(description="The main type of customer request.")

    needs_order_lookup: bool = Field(description="Whether verified customer order information is needed.")
    needs_product_lookup: bool = Field(description="Whether an independent product database lookup is needed.")
    needs_policy_search: bool = Field(description="Whether company policy information is needed from RAG.")
    requires_classification: bool = Field(description="Whether the request should enter the ticket classification workflow.")
    requires_clarification: bool = Field(description="Whether the customer must clarify their request before proceeding.")
    clarification_question: str | None = Field(description="The question to ask when clarification is necessary. Otherwise null.")


class SupportState(TypedDict):

    # 1. Incoming customer information
    customer_id: str
    order_id: str | None
    subject: str | None
    message: str

    # 2. Main routing decision
    request_route: RequestRoute | None

    # 3. Retrieved information
    order_info: list[dict] | None
    product_info: dict | None
    policy_context: str | None

    # 4. Ticket classification
    category: str | None
    priority: str | None

    # 5. Human review
    requires_review: bool | None
    review_reason: str | None

    # 6. Ticket information
    ticket_id: str | None

    # 7. Response generation
    draft_response: str | None

    order_id_available: bool | None
    order_selection_question: str | None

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

class ParseOrderId(BaseModel):
    order_id : str | None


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

    if request_route['requires_clarification']:
        # Ask the clarification question
        question = request_route['clarification_question']
        human_msg = HumanMessage(
            content=f"""
                Here is the context for you:
                    customer_message: {state['message']}
                    subject: {state['subject']}
                    requires_clarification: {request_route['requires_clarification']}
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

async def order_selection_question_maker(state: SupportState) -> SupportState:
    output_message = "You have multiple orders. Please select one of the following order IDs:\n"
        
    for idx, order in enumerate(state['order_info']): # multiple orders.
        product_info = await fetch_product({"product_id": order['product_id']})
        output_message += f"""
            ### Order {idx + 1}
                - order ID: {order['order_id']}
                - product name: {product_info['name']}
                - product price: {product_info['price_pkr']}
                - product category: {product_info['category']}
                - product warranty in months: {product_info['warranty_months']}
                - quantity: {order['quantity']}
                - order price: {order['total_pkr']}
                - order status: {order['order_status']}
                - payment status: {order['payment_status']}
                - payment method: {order['payment_method']}
                - order placed at: {order['placed_at']}
                - order shipped at: {order['shipped_at']}
                - order delivered at: {order['delivered_at']}
                - order's estimated delivery date: {order['estimated_delivery_at']}
                - tracking_number: {order['tracking_number']}
            \n
        """

    state['order_selection_question'] = output_message
    return state

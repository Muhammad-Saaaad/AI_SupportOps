from typing import Literal

from dotenv import load_dotenv
from langchain_deepseek import ChatDeepSeek
from langgraph.graph import END, START, StateGraph
from pydantic import TypeAdapter

from backend.agents.support_agent.prompt_loader import format_prompt_messages
from backend.agents.support_agent.states import OrderState, OrderStatusSelection
from backend.app.modules.orders.schemas import OrderResponse
from backend.app.modules.orders.service import OrderService
from backend.app.modules.products.schemas import ProductResponse
from backend.app.modules.products.service import ProductService
from backend.db.session import SessionLocal

load_dotenv()

model = ChatDeepSeek(model="deepseek-chat")


async def fetch_orders(state: OrderState) -> dict:
    """Order-graph node: load the verified order for this customer.

    Returns `order_info` as a one-item list, or [] when no owned order ID
    is available.
    """
    if not state.get("order_id_available") or not state.get("order_id"):
        return {"order_info": []}

    async with SessionLocal() as db:
        order = await OrderService(db).get_by_customer(
            customer_id=state["customer_id"],
            order_id=state["order_id"],
        )
    orders = [order] if order else []
    validated_orders = TypeAdapter(list[OrderResponse]).validate_python(orders)
    return {
        "order_info": TypeAdapter(list[OrderResponse]).dump_python(
            validated_orders, mode="json"
        )
    }


async def fetch_product(product_id: str) -> dict:
    async with SessionLocal() as db:
        product = await ProductService(db).get(product_id=product_id)
    validated_product = TypeAdapter(ProductResponse).validate_python(product)
    return TypeAdapter(ProductResponse).dump_python(
        validated_product, mode="json"
    )


async def fetch_first_order_product(state: OrderState) -> dict:
    """Order-graph node: load the product of the first order into `product_info`.

    Returns {} when there are no orders. Raises ValueError if the order
    has no product ID.
    """
    orders = state.get("order_info") or []
    if not orders:
        return {}
    product_id = orders[0].get("product_id")
    if not product_id:
        raise ValueError("The first order does not contain a product ID")
    return {"product_info": await fetch_product(product_id)}


def multi_order_decision(
    state: OrderState,
) -> Literal["fetch_first_order_product", "order_selection_question_maker"]:
    orders = state.get("order_info") or []
    if len(orders) == 1:
        return "fetch_first_order_product"
    return "order_selection_question_maker"


async def order_selection_question_maker(state: OrderState) -> dict:
    """Order-graph node: find the order the customer means when no ID was given.

    Asks the LLM (prompt `order_status_selection`) which order statuses fit
    the message, then lists the customer's 10 most recent orders in those
    statuses. One match is selected automatically (order and product
    loaded). Several matches, or none, return an `order_selection_question`
    for the customer.
    """
    messages = format_prompt_messages(
        "order_status_selection",
        {
            "subject": state.get("subject") or "(not provided)",
            "message": state["message"],
        },
    )
    selection = model.with_structured_output(OrderStatusSelection).invoke(messages)

    if selection.requires_clarification or not selection.statuses:
        question = selection.clarification_question or (
            "Could you briefly describe the issue with your order so I can "
            "narrow down which order you mean?"
        )
        return {"order_info": [], "order_selection_question": question}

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
                f"{', '.join(statuses)}. Could you share the order ID or "
                "clarify the issue?"
            ),
        }

    order_adapter = TypeAdapter(list[OrderResponse])
    order_info = order_adapter.dump_python(
        order_adapter.validate_python(matching_orders), mode="json"
    )
    if len(order_info) == 1:
        return {
            "order_info": order_info,
            "order_id": order_info[0]["order_id"],
            "order_id_available": True,
            "product_info": await fetch_product(order_info[0]["product_id"]),
            "order_selection_question": None,
        }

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
                    "  Estimated delivery: "
                    f"{order['estimated_delivery_at'] or 'Not available'}",
                    f"  Tracking number: {order['tracking_number'] or 'Not available'}",
                ]
            )
        )
    matched_statuses = ", ".join(
        sorted({order["order_status"] for order in order_info})
    )
    return {
        "order_info": order_info,
        "order_selection_question": (
            f"I found these up to 10 most recent orders matching {matched_statuses}. "
            "Which one are you asking about? If yours isn't listed, please share "
            "its order ID.\n"
            + "\n".join(order_lines)
        ),
    }


def gather_order_context(state: OrderState) -> dict:
    """Order-graph node: last step; return the order fields to the main graph."""
    return {
        "order_selection_question": state.get("order_selection_question"),
        "order_info": state.get("order_info"),
        "product_info": state.get("product_info"),
        "order_id": state.get("order_id"),
        "order_id_available": state.get("order_id_available"),
    }


order_lookup_builder = StateGraph(OrderState, name="order_lookup_graph")
order_lookup_builder.add_node("fetch_orders", fetch_orders)
order_lookup_builder.add_node(
    "fetch_first_order_product", fetch_first_order_product
)
order_lookup_builder.add_node(
    "order_selection_question_maker", order_selection_question_maker
)
order_lookup_builder.add_node("gather_order_context", gather_order_context)
order_lookup_builder.add_edge(START, "fetch_orders")
order_lookup_builder.add_conditional_edges(
    "fetch_orders",
    multi_order_decision,
    {
        "fetch_first_order_product": "fetch_first_order_product",
        "order_selection_question_maker": "order_selection_question_maker",
    },
)
order_lookup_builder.add_edge(
    "order_selection_question_maker", "gather_order_context"
)
order_lookup_builder.add_edge("fetch_first_order_product", "gather_order_context")
order_lookup_builder.add_edge("gather_order_context", END)
order_graph = order_lookup_builder.compile()

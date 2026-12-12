# %%
from typing import Literal

from dotenv import load_dotenv
from pydantic import BaseModel
from langchain_deepseek import ChatDeepSeek
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import StateGraph, START, END

load_dotenv()

# %%
import sys
from pathlib import Path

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

# %%
model = ChatDeepSeek(model='deepseek-chat', temperature=0)

# %%
from pathlib import Path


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

# %%
from backend.agents.support_agent.states import RequestRoute, SupportState, InputState


# %%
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

# %%
from langgraph.graph import END, START, StateGraph
from backend.agents.support_agent.ticket_classifier.nodes import ticket_management_graph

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
    return evaluation_output(result)


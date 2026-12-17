"""Runs the LangGraph support agent from the API.

The agent package is imported lazily and only read, never modified, so the
rest of the API keeps working when its model keys or vector store are absent.
"""

import importlib.util
import logging
import sys
from functools import lru_cache
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from backend.db.models import User
from backend.app.modules.auth.dependencies import get_current_user

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/support", tags=["Support agent"])

AGENT_FILE = (
    Path(__file__).resolve().parents[3] / "agents" / "support_agent" / "main_agent.py"
)


@lru_cache(maxsize=1)
def load_agent():
    """Load support_agent/main_agent.py by path.

    A package named main_agent/ sits next to that file, so a plain
    `import ...main_agent` resolves to the package, not the graph module.
    """
    from backend.agents.support_agent.states import InputState

    name = "backend.agents.support_agent._main_agent_graph"
    spec = importlib.util.spec_from_file_location(name, AGENT_FILE)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(name, None)
        raise
    return module.run_support_agent, InputState


class AskRequest(BaseModel):
    message: str = Field(min_length=1, max_length=5000)
    subject: str | None = Field(default=None, max_length=255)
    order_id: str | None = Field(default=None, max_length=32)
    # Staff only: run the agent on behalf of this customer.
    customer_id: str | None = Field(default=None, max_length=32)


@router.post("/ask")
async def ask_support_agent(
    payload: AskRequest, user: User = Depends(get_current_user)
):
    if user.role == "admin":
        if not payload.customer_id:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "Choose the customer to run the agent for",
            )
        customer_id = payload.customer_id
    else:
        if user.customer_id is None:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "No customer profile")
        customer_id = user.customer_id

    try:
        run_support_agent, InputState = load_agent()
    except Exception as exc:  # noqa: BLE001 - surface any import failure
        logger.exception("Support agent failed to load")
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            f"The support agent could not be loaded: {exc}",
        ) from exc

    ticket = InputState(
        customer_id=customer_id,
        subject=payload.subject,
        message=payload.message,
        order_id=payload.order_id,
    )
    try:
        return await run_support_agent(ticket, evaluation_mode=False)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Support agent run failed")
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            f"The support agent failed while answering: {exc}",
        ) from exc

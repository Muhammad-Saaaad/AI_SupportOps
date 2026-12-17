from functools import lru_cache
from typing import Any

from dotenv import load_dotenv
from langchain.messages import HumanMessage, SystemMessage
from langchain_core.prompts import ChatPromptTemplate
from langsmith import Client

load_dotenv()

PROMPT_COMMITS = {
    "ticket_management_decision_maker": "bf36225e43558fa998a39eca456d459219706db187e469db60dca68d0c401d2c",
    "ticket_customer_response": "e0ccfdaff570a7db556d00258e043952e0d38f16f11ebd22655ed93bf170d766",
    "order_id_extraction": "f7e04a9c6e9f5afc6771310976b6d40e849ec6750edbdeb682d4b1b7825e0105",
    "recommend_next_action": "3ec6bf0f2153434fceb4e697df268834ab6959b6fe9b253facd5cb3636e27d6a",
    "priority": "e2d2ad47d93096f015032f342cc175a57210e07cbaee3b252495f4d1237bb2ca",
    "order_status_selection": "b407f604b03cde254856b018ec82a291f327b44b8ae94e366594264f63e79da6",
    "main_router": "be49893272e67c5fa69c84d7dcad2bef8621c2771edef4b9e9801db20463d5fb",
    "human_approval": "b9550db8f928aecd7189db55b08ff2f2e310587f731e257871a61451a15d051b",
    "clarification": "80e82b620c1d7e333567b72420534446887546457df6b7b2396c1b0f67606bd0",
    "extract_category": "188c515ca8f2bff985655fa8203169b27ff308628f045333c2b740421014c554",
    "predict_category_priority_human_approval": "bfae1c1edb9b7b3501df474d2a7c47c6ab633f8ca5eece0e33ab8779c081c6f7",
}

PROMPT_OWNERS = {
    "predict_category_priority_human_approval": "ticket-creation",
}

_client = Client()


@lru_cache(maxsize=len(PROMPT_COMMITS))
def get_prompt(prompt_name: str) -> ChatPromptTemplate:
    commit = PROMPT_COMMITS.get(prompt_name)
    if commit is None:
        raise KeyError(f"No pinned LangSmith commit configured for {prompt_name!r}")

    owner = PROMPT_OWNERS.get(prompt_name)
    identifier = (
        f"{owner}/{prompt_name}:{commit}"
        if owner
        else f"{prompt_name}:{commit}"
    )
    prompt = _client.pull_prompt(
        identifier,
        dangerously_pull_public_prompt=owner is not None,
    )
    if not isinstance(prompt, ChatPromptTemplate):
        raise TypeError(
            f"LangSmith prompt {prompt_name!r} must be a ChatPromptTemplate, "
            f"got {type(prompt).__name__}"
        )
    return prompt


def format_prompt_messages(
    prompt_name: str,
    values: dict[str, Any],
    *,
    fallback_human: HumanMessage | None = None,
) -> list:
    prompt = get_prompt(prompt_name)
    missing_variables = set(prompt.input_variables) - values.keys()
    if missing_variables:
        raise ValueError(
            f"Missing variables for LangSmith prompt {prompt_name!r}: "
            f"{sorted(missing_variables)}"
        )

    messages = prompt.format_messages(**values)
    if not any(isinstance(message, SystemMessage) for message in messages):
        raise ValueError(
            f"LangSmith prompt {prompt_name!r} must include a system message"
        )
    if not any(isinstance(message, HumanMessage) for message in messages):
        if fallback_human is None:
            raise ValueError(
                f"LangSmith prompt {prompt_name!r} has no human message template "
                "and no fallback human message was provided"
            )
        messages.append(fallback_human)
    return messages

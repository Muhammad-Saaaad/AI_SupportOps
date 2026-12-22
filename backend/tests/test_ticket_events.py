"""Ticket and approval writes record audit events, from the API and from the agent.

The agent nodes are called directly with SessionLocal pointed at in-memory
SQLite, so no LLM is involved.
"""

import base64
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backend.app.modules.approvals.service import ApprovalService
from backend.app.modules.tickets.schemas import TicketCreate, TicketUpdate
from backend.app.modules.tickets.service import TicketService
from backend.db.base import Base
from backend.db.models import ApprovalRequest, Customer, Draft, Order, Product, Ticket, TicketEvent

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def Session():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    maker = async_sessionmaker(engine, expire_on_commit=False)
    async with maker() as db:
        db.add(Product(product_id="P001", name="Kettle", price_pkr=5000,
                       category="kitchen", stock_units=3, warranty_months=12))
        db.add(Customer(customer_id="C0001", name="Iqra", email="c1@example.test"))
        await db.flush()
        db.add(Order(order_id="CN-00001", customer_id="C0001", product_id="P001",
                     quantity=1, total_pkr=5000, order_status="placed",
                     payment_status="paid", payment_method="card",
                     placed_at=datetime.now(timezone.utc)))
        await db.commit()
    yield maker
    await engine.dispose()


async def events_for(Session, ticket_id):
    async with Session() as db:
        result = await db.execute(
            select(TicketEvent).where(TicketEvent.ticket_id == ticket_id).order_by(TicketEvent.id)
        )
        return list(result.scalars())


async def test_service_records_create_and_update_events(Session):
    async with Session() as db:
        ticket = await TicketService(db).create(
            TicketCreate(customer_id="C0001", subject="s", message="m"),
            actor_id="someone@example.test",
            details={"via": "test"},
        )
        await TicketService(db).update(
            ticket.ticket_id, TicketUpdate(status="closed"), actor_id="admin@example.test"
        )

    created, updated = await events_for(Session, ticket.ticket_id)
    assert (created.event_type, created.actor_id, created.outcome) == (
        "ticket_created", "someone@example.test", "new")
    assert created.details["via"] == "test"
    assert updated.event_type == "ticket_updated"
    assert updated.details["status_from"] == "new"
    assert updated.details["status_to"] == "closed"


async def test_approval_service_marks_ticket_and_records_event(Session):
    async with Session() as db:
        ticket = await TicketService(db).create(
            TicketCreate(customer_id="C0001", subject="s", message="m"))
        approval = await ApprovalService(db).request(
            ticket.ticket_id, "needs a look", requested_by="admin@example.test")
        refreshed = await db.get(Ticket, ticket.ticket_id)
        await db.refresh(refreshed)
        assert refreshed.status == "waiting_for_approval"
        assert refreshed.requires_review is True

    events = await events_for(Session, ticket.ticket_id)
    assert events[-1].event_type == "approval_requested"
    assert events[-1].details["approval_id"] == approval.id


@pytest.fixture
def agent_nodes(Session, monkeypatch):
    monkeypatch.setenv("DEEPSEEK_API_KEY", "stub-deepseek-key")
    monkeypatch.setenv("PERPLEXITY_API_KEY", "stub-perplexity-key")
    qdrant = pytest.importorskip("qdrant_client")
    httpx = pytest.importorskip("httpx")
    qdrant_init = qdrant.QdrantClient.__init__
    encoded_vector = base64.b64encode(bytes([1]) * 1024).decode("ascii")

    def init_local_qdrant(client, **kwargs):
        qdrant_init(client, location=":memory:")
        client.create_collection(
            "cartnest_knowledge_base",
            vectors_config=qdrant.models.VectorParams(size=1024, distance=qdrant.models.Distance.COSINE),
        )

    def embed_locally(client, url, *, json, **kwargs):
        data = [{"index": index, "embedding": encoded_vector} for index, _ in enumerate(json["input"])]
        return httpx.Response(200, json={"data": data}, request=httpx.Request("POST", url))

    monkeypatch.setattr(qdrant.QdrantClient, "__init__", init_local_qdrant)
    monkeypatch.setattr(httpx.Client, "post", embed_locally)
    nodes = pytest.importorskip(
        "backend.agents.support_agent.ticket_classifier.nodes",
        reason="agent dependencies are not installed",
    )
    monkeypatch.setattr(nodes, "SessionLocal", Session)
    return nodes


@pytest.mark.parametrize(
    ("message", "provided_id", "expected_id"),
    [
        ("The USB hub in order CN-00044 arrived damaged.", None, "CN-00044"),
        ("Order (cn-00044) arrived damaged. Please check CN-00044.", None, "CN-00044"),
        ("Is this about CN-00044 or CN-00045?", "CN-00001", "CN-00001"),
    ],
)
async def test_extract_order_id_skips_prompt_and_model_when_clear(
    agent_nodes, monkeypatch, message, provided_id, expected_id
):
    from backend.agents.support_agent.main_agent import nodes

    prompt = Mock(side_effect=AssertionError("Unexpected prompt load"))
    model = Mock()
    model.with_structured_output.side_effect = AssertionError("Unexpected model call")
    monkeypatch.setattr(nodes, "format_prompt_messages", prompt)
    monkeypatch.setattr(nodes, "model", model)

    state = nodes.InputState(
        customer_id="C0001", message=message, subject=None, order_id=provided_id
    )
    assert nodes.parse_ids(state)["order_id"] == expected_id
    prompt.assert_not_called()
    model.with_structured_output.assert_not_called()


@pytest.mark.parametrize(
    "message",
    [
        "I have a question about CN-00044 and CN-00045.",
        "Can you check my order?",
        "Can you check product SKU XCN-00044?",
    ],
)
async def test_extract_order_id_falls_back_without_a_unique_match(agent_nodes, monkeypatch, message):
    from backend.agents.support_agent.main_agent import nodes

    prompt_messages = [object()]
    prompt = Mock(return_value=prompt_messages)
    model = Mock()
    model.with_structured_output.return_value.invoke.return_value = nodes.ParseOrderId(order_id=None)
    monkeypatch.setattr(nodes, "format_prompt_messages", prompt)
    monkeypatch.setattr(nodes, "model", model)

    state = nodes.InputState(customer_id="C0001", message=message, subject=None)
    assert nodes.parse_ids(state)["order_id"] is None
    assert prompt.call_args.args == ("order_id_extraction", {"message": message})
    model.with_structured_output.assert_called_once_with(nodes.ParseOrderId)
    model.with_structured_output.return_value.invoke.assert_called_once_with(prompt_messages)


async def test_policy_retrieval_traces_each_stage(agent_nodes):
    from langchain_core.tracers.langchain import LangChainTracer
    from langgraph.graph import END, START, StateGraph
    from langsmith import Client, tracing_context
    from qdrant_client.models import PointStruct

    from backend.agents.support_agent.main_agent import nodes
    from backend.agents.support_agent.states import SupportState

    store = nodes.loaded_vector_store
    store.client.upsert(
        store.collection_name,
        [
            PointStruct(
                id=1,
                vector=[1.0] * 1024,
                payload={"page_content": "Return policy text.", "metadata": {"document_id": "P-03"}},
            )
        ],
    )

    builder = StateGraph(SupportState)
    builder.add_node("policy_rag", nodes.policy_rag)
    builder.add_edge(START, "policy_rag")
    builder.add_edge("policy_rag", END)
    graph = builder.compile()

    client = Mock(spec=Client)
    tracer = LangChainTracer(project_name="test-policy-retrieval", client=client)
    with tracing_context(enabled=True, client=client, project_name="test-policy-retrieval"):
        result = await graph.ainvoke(
            {"message": "Can I return this?", "subject": "Return"},
            config={"callbacks": [tracer]},
        )

    assert result["policy_ref"] == {"P-03": "Return policy text."}
    assert result["policy_context"] == "Content: Return policy text.\n----------------------\n"
    runs = {call.kwargs["name"]: call.kwargs for call in client.create_run.call_args_list}
    parent = runs["Policy retrieval"]
    assert parent["parent_run_id"] == runs["policy_rag"]["id"]
    children = [run for run in runs.values() if run.get("parent_run_id") == parent["id"]]
    assert [run["name"] for run in children] == [
        "Build policy search query",
        "Perplexity query embedding",
        "Qdrant vector search",
        "Build policy context",
    ]
    updates = {call.kwargs["run_id"]: call.kwargs for call in client.update_run.call_args_list}
    for run in [parent, *children]:
        assert not run["inputs"]
        assert updates[run["id"]]["end_time"] is not None
        assert not updates[run["id"]]["outputs"]


async def test_agent_nodes_write_through_services(Session, agent_nodes):
    state = {
        "customer_id": "C0001",
        "order_id": "CN-00001",
        "order_id_available": True,
        "order_info": [],
        "subject": "Refund please",
        "message": "Please refund CN-00001",
        "category": "return_refund",
        "priority": "Medium",
        "requires_review": True,
        "review_reason": "Refund needs approval",
        "recommended_action": "check_return_eligibility_and_propose_case",
        "action_result": "Staff can review the refund request.",
        "human_action_pending": True,
        "policy_ref": {"P-03": "Returns"},
    }

    created = await agent_nodes.create_ticket_node(state)
    ticket_id = created["ticket_id"]
    queued = await agent_nodes.queue_human_action_node(
        {**state, "ticket_id": ticket_id, "draft_response": "Could you share photos?"}
    )
    await agent_nodes.update_ticket_node({
        **state,
        "matched_ticket_id": ticket_id,
        "message": "Any update?",
        "ticket_update_summary": "Customer is asking for progress",
    })

    async with Session() as db:
        ticket = await db.get(Ticket, ticket_id)
        approval = await db.get(ApprovalRequest, queued["approval_request_id"])
        draft = await db.get(Draft, approval.draft_id)
    assert ticket.status == "waiting_for_approval"
    assert ticket.first_reply_route == "held"
    assert "Customer follow-up: Any update?" in ticket.message
    assert approval.decision == "pending"
    assert approval.requested_by == "agent"
    assert (draft.ticket_id, draft.status, draft.content) == (
        ticket_id, "pending", "Could you share photos?"
    )

    events = await events_for(Session, ticket_id)
    assert [e.event_type for e in events] == [
        "ticket_created", "approval_requested", "customer_followup"]
    assert [e.actor_id for e in events] == ["support_agent", "agent", "support_agent"]
    assert events[0].details["review_reason"] == "Refund needs approval"
    assert events[1].details["draft_id"] == draft.id
    assert events[2].details["update_summary"] == "Customer is asking for progress"


@pytest.mark.parametrize("hold,evaluation_mode", [(True, False), (False, False), (True, True)])
async def test_ticket_graph_queues_only_live_held_drafts(Session, agent_nodes, monkeypatch, hold, evaluation_mode):
    from langchain.messages import AIMessage

    structured_outputs = {
        agent_nodes.TicketDecision: {
            "action": "create_ticket", "reason": "New ticket", "matched_ticket_id": None,
            "update_summary": None, "clarification_question": None,
        },
        agent_nodes.TicketClassification: {
            "category": "return_refund" if hold else "delivery_tracking",
            "priority": "Medium", "requires_review": hold, "reason": "Classified",
        },
        agent_nodes.RecommendedNextActionOutput: {
            "recommended_action": (
                "check_return_eligibility_and_propose_case" if hold else "read_tracking_and_explain"
            ),
        },
    }
    draft_text = "Thanks for sharing the details."

    def structured(schema):
        return SimpleNamespace(invoke=lambda _: schema(**structured_outputs[schema]))

    model = SimpleNamespace(
        invoke=lambda _: AIMessage(content=draft_text), with_structured_output=structured
    )
    monkeypatch.setattr(agent_nodes, "model", model)
    monkeypatch.setattr(agent_nodes, "format_prompt_messages", lambda *args, **kwargs: [])
    result = await agent_nodes.ticket_management_graph.ainvoke({
        "customer_id": "C0001", "subject": "Help with my order",
        "message": "I need help with this order", "evaluation_mode": evaluation_mode,
    })
    assert result["draft_response"] == draft_text
    async with Session() as db:
        tickets = (await db.scalars(select(Ticket))).all()
        drafts = (await db.scalars(select(Draft))).all()
        approvals = (await db.scalars(select(ApprovalRequest))).all()
    assert len(tickets) == int(not evaluation_mode)
    if hold and not evaluation_mode:
        assert len(drafts) == len(approvals) == 1
        assert drafts[0].content == draft_text
        assert approvals[0].draft_id == drafts[0].id
        assert result["approval_request_id"] == approvals[0].id
    else:
        assert not drafts and not approvals


async def test_reviewing_an_approval_records_event(Session):
    async with Session() as db:
        ticket = await TicketService(db).create(
            TicketCreate(customer_id="C0001", subject="s", message="m"))
        service = ApprovalService(db)
        approval = await service.request(ticket.ticket_id, "check", requested_by="support_agent")
        await service.review(approval.id, "rejected", reviewed_by="admin@example.test",
                             note="Already shipped")
        with pytest.raises(Exception) as already:
            await service.review(approval.id, "approved", reviewed_by="admin@example.test")
        assert getattr(already.value, "status_code", None) == 409

    events = await events_for(Session, ticket.ticket_id)
    assert [e.event_type for e in events] == [
        "ticket_created", "approval_requested", "approval_reviewed"]
    reviewed = events[-1]
    assert (reviewed.actor_id, reviewed.outcome) == ("admin@example.test", "rejected")
    assert reviewed.details["note"] == "Already shipped"
    assert reviewed.details["status_from"] == "waiting_for_approval"
    assert reviewed.details["status_to"] == "rejected"

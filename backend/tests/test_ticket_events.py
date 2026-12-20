"""Ticket and approval writes record audit events, from the API and from the agent.

The agent nodes are called directly with SessionLocal pointed at in-memory
SQLite, so no LLM is involved.
"""

from datetime import datetime, timezone
from types import SimpleNamespace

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
    nodes = pytest.importorskip(
        "backend.agents.support_agent.ticket_classifier.nodes",
        reason="agent dependencies are not installed",
    )
    monkeypatch.setattr(nodes, "SessionLocal", Session)
    return nodes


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

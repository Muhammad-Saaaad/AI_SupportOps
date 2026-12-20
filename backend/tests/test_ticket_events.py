"""Ticket and approval writes record audit events, from the API and from the agent.

The agent nodes are called directly with SessionLocal pointed at in-memory
SQLite, so no LLM is involved.
"""

from datetime import datetime, timezone

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backend.app.modules.approvals.service import ApprovalService
from backend.app.modules.tickets.schemas import TicketCreate, TicketUpdate
from backend.app.modules.tickets.service import TicketService
from backend.db.base import Base
from backend.db.models import ApprovalRequest, Customer, Order, Product, Ticket, TicketEvent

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
        "subject": "Cancel please",
        "message": "Please cancel CN-00001",
        "category": "cancellation",
        "priority": "Medium",
        "requires_review": True,
        "review_reason": "Cancellation needs approval",
        "recommended_action": "propose_cancellation_for_approval",
        "action_result": "Eligible for a cancellation request.",
        "human_action_pending": True,
        "policy_ref": {"P-06": "Cancellation"},
    }

    created = await agent_nodes.create_ticket_node(state)
    ticket_id = created["ticket_id"]
    queued = await agent_nodes.queue_human_action_node({**state, "ticket_id": ticket_id})
    await agent_nodes.update_ticket_node({
        **state,
        "matched_ticket_id": ticket_id,
        "message": "Any update?",
        "ticket_update_summary": "Customer is asking for progress",
    })

    async with Session() as db:
        ticket = await db.get(Ticket, ticket_id)
        approval = await db.get(ApprovalRequest, queued["approval_request_id"])
    assert ticket.status == "waiting_for_approval"
    assert "Customer follow-up: Any update?" in ticket.message
    assert approval.decision == "pending"
    assert approval.requested_by == "support_agent"

    events = await events_for(Session, ticket_id)
    assert [e.event_type for e in events] == [
        "ticket_created", "approval_requested", "customer_followup"]
    assert {e.actor_id for e in events} == {"support_agent"}
    assert events[0].details["review_reason"] == "Cancellation needs approval"
    assert events[2].details["update_summary"] == "Customer is asking for progress"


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

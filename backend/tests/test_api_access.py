"""API access-control and approval-flow tests against in-memory SQLite.

Run from the repository root:  python -m pytest backend/tests -q
"""

from datetime import datetime, timezone
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from backend.app.main import app
from backend.app.modules.auth.security import hash_password
from backend.db.base import Base
from backend.db.models import ApprovalRequest, Customer, Order, Product, Ticket, User
from backend.db.session import get_db

pytestmark = pytest.mark.anyio

PASSWORD = "Password123!"


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def client():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    Session = async_sessionmaker(engine, expire_on_commit=False)

    async with Session() as db:
        db.add(Product(product_id="P001", name="Kettle", price_pkr=5000,
                       category="kitchen", stock_units=3, warranty_months=12))
        for cid in ("C0001", "C0002"):
            db.add(Customer(customer_id=cid, name=f"Customer {cid}",
                            email=f"{cid.lower()}@example.test"))
        await db.flush()
        db.add_all([
            User(email="admin@example.test", password_hash=hash_password(PASSWORD), role="admin"),
            User(email="c0001@example.test", password_hash=hash_password(PASSWORD),
                 role="customer", customer_id="C0001"),
            User(email="c0002@example.test", password_hash=hash_password(PASSWORD),
                 role="customer", customer_id="C0002"),
        ])
        now = datetime.now(timezone.utc)
        for oid, cid in (("CN-00001", "C0001"), ("CN-00002", "C0002")):
            db.add(Order(order_id=oid, customer_id=cid, product_id="P001", quantity=1,
                         total_pkr=5000, order_status="placed", payment_status="paid",
                         payment_method="cod", placed_at=now))
        await db.flush()
        db.add(Ticket(ticket_id="T-000001", customer_id="C0002", order_id="CN-00002",
                      subject="Cancel please", message="Cancel my order",
                      status="waiting_for_approval", requires_review=True,
                      recommended_action="propose_cancellation_for_approval"))
        await db.flush()
        db.add(ApprovalRequest(ticket_id="T-000001", reason="Cancellation needs approval"))
        await db.commit()

    async def override_get_db():
        async with Session() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
    app.dependency_overrides.clear()
    await engine.dispose()


async def login(client, email, admin=False):
    path = "/auth/admin/login" if admin else "/auth/login"
    response = await client.post(path, json={"email": email, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


async def test_anonymous_requests_are_rejected(client):
    for path in ("/tickets", "/orders", "/customers", "/approvals", "/admin/stats"):
        assert (await client.get(path)).status_code == 401, path


async def test_customer_sees_only_own_orders_and_tickets(client):
    headers = await login(client, "c0001@example.test")
    orders = (await client.get("/orders?customer_id=C0002", headers=headers)).json()
    assert [o["order_id"] for o in orders] == ["CN-00001"]
    assert (await client.get("/orders/CN-00002", headers=headers)).status_code == 404
    assert (await client.get("/tickets/T-000001", headers=headers)).status_code == 404
    assert (await client.get("/tickets?customer_id=C0002", headers=headers)).json() == []
    assert (await client.get("/customers", headers=headers)).status_code == 403
    assert (await client.get("/customers/C0002", headers=headers)).status_code == 404
    assert (await client.get("/customers/C0001", headers=headers)).status_code == 200


async def test_customer_ticket_ignores_triage_fields_and_checks_order(client):
    headers = await login(client, "c0001@example.test")
    response = await client.post("/tickets", headers=headers, json={
        "customer_id": "C0002", "subject": "Where is it", "message": "Tracking?",
        "order_id": "CN-00001", "priority": "high", "status": "closed",
    })
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["customer_id"] == "C0001"
    assert body["priority"] is None and body["status"] == "new"

    stolen = await client.post("/tickets", headers=headers, json={
        "subject": "x", "message": "y", "order_id": "CN-00002"})
    assert stolen.status_code == 404
    assert (await client.patch(f"/tickets/{body['ticket_id']}", headers=headers,
                               json={"status": "closed"})).status_code == 403


async def test_customer_checkout_records_order_and_reserves_stock_once(client):
    customer = await login(client, "c0001@example.test")
    other_customer = await login(client, "c0002@example.test")
    checkout = {
        "product_id": "P001", "quantity": 2, "unit_price_pkr": 5000,
        "request_id": str(uuid4()),
    }
    assert (await client.post("/orders/checkout", json=checkout)).status_code == 401
    forbidden_fields = await client.post(
        "/orders/checkout", headers=customer, json={**checkout, "customer_id": "C0002"}
    )
    assert forbidden_fields.status_code == 422
    changed_price = await client.post(
        "/orders/checkout", headers=customer, json={**checkout, "unit_price_pkr": 1}
    )
    assert changed_price.status_code == 409
    assert (await client.get("/products/P001")).json()["stock_units"] == 3

    placed = await client.post("/orders/checkout", headers=customer, json=checkout)
    assert placed.status_code == 201, placed.text
    order = placed.json()
    assert order["customer_id"] == "C0001"
    assert order["quantity"] == 2
    assert order["total_pkr"] == 10000
    assert order["order_status"] == "placed"
    assert order["payment_status"] == "pending"
    assert order["payment_method"] == "cash_on_delivery"

    repeated = await client.post("/orders/checkout", headers=customer, json=checkout)
    assert repeated.status_code == 201, repeated.text
    assert repeated.json()["order_id"] == order["order_id"]
    changed_quantity = await client.post(
        "/orders/checkout", headers=customer, json={**checkout, "quantity": 1}
    )
    assert changed_quantity.status_code == 409
    short_stock = await client.post(
        "/orders/checkout", headers=other_customer, json={**checkout, "request_id": str(uuid4())}
    )
    assert short_stock.status_code == 409
    assert (await client.get("/products/P001")).json()["stock_units"] == 1

    order_url = f"/orders/{order['order_id']}"
    assert (await client.get(order_url, headers=customer)).json() == order
    assert (await client.get(order_url, headers=other_customer)).status_code == 404
    orders = (await client.get("/orders", headers=customer)).json()
    assert {item["order_id"] for item in orders} == {"CN-00001", order["order_id"]}


@pytest.mark.parametrize("decision", ["approved", "rejected"])
async def test_admin_reviews_pending_approval(client, decision):
    customer = await login(client, "c0001@example.test")
    assert (await client.get("/approvals", headers=customer)).status_code == 403

    admin = await login(client, "admin@example.test", admin=True)
    pending = (await client.get("/approvals?decision=pending", headers=admin)).json()
    assert len(pending) == 1 and pending[0]["ticket"]["ticket_id"] == "T-000001"

    approval_id = pending[0]["id"]
    # Older clients can still send ticket_status. The decision controls the status.
    review = await client.post(
        f"/approvals/{approval_id}/review",
        headers=admin,
        json={"decision": decision, "note": "Reviewed", "ticket_status": "closed"},
    )
    assert review.status_code == 200, review.text
    assert review.json()["decision"] == decision
    assert review.json()["reviewed_by"] == "admin@example.test"
    assert review.json()["ticket"]["status"] == decision

    opposite_decision = "rejected" if decision == "approved" else "approved"
    again = await client.post(f"/approvals/{approval_id}/review", headers=admin,
                              json={"decision": opposite_decision})
    assert again.status_code == 409

    events = (await client.get("/tickets/T-000001/events", headers=admin)).json()
    assert events[-1]["event_type"] == "approval_reviewed"
    assert events[-1]["details"]["note"] == "Reviewed"
    assert events[-1]["details"]["status_from"] == "waiting_for_approval"
    assert events[-1]["details"]["status_to"] == decision

    stats = (await client.get("/admin/stats", headers=admin)).json()
    assert stats["pending_approvals"] == 0
    assert stats["tickets_by_status"][decision] == 1


async def test_admin_can_request_approval_and_delete_ticket(client):
    admin = await login(client, "admin@example.test", admin=True)
    created = await client.post("/approvals", headers=admin,
                                json={"ticket_id": "T-000001", "reason": "Second look"})
    assert created.status_code == 201, created.text
    assert created.json()["requested_by"] == "admin@example.test"
    assert created.json()["ticket"]["status"] == "waiting_for_approval"
    assert (await client.delete("/tickets/T-000001", headers=admin)).status_code == 204
    assert (await client.get("/approvals", headers=admin)).json() == []


async def test_admin_cannot_delete_self(client):
    admin = await login(client, "admin@example.test", admin=True)
    me = (await client.get("/auth/me", headers=admin)).json()
    assert (await client.delete(f"/admin/users/{me['id']}", headers=admin)).status_code == 400

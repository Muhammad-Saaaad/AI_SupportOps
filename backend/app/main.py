from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.app.core.config import Settings
from backend.db.session import create_database_tables
from backend.app.modules.auth.router import router as auth_router
from backend.app.modules.admin.router import router as admin_router
from backend.app.modules.approvals.router import router as approvals_router
from backend.app.modules.customers.router import router as customers_router
from backend.app.modules.orders.router import router as orders_router
from backend.app.modules.products.router import router as products_router
from backend.app.modules.support.router import router as support_router
from backend.app.modules.tickets.router import router as tickets_router


@asynccontextmanager
async def lifespan(app: FastAPI):
    await create_database_tables()
    yield


app = FastAPI(
    title="AI SupportOps",
    description="An AI-powered support operations platform.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=Settings.FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(products_router)
app.include_router(customers_router)
app.include_router(orders_router)
app.include_router(tickets_router)
app.include_router(approvals_router)
app.include_router(support_router)
app.include_router(auth_router)
app.include_router(admin_router)


@app.get("/")
async def read_root():
    return {"message": "Welcome to AI SupportOps!"}


@app.get("/health")
async def health():
    return {"status": "ok"}

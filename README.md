# CartNest AI SupportOps

An AI support-ticket agent for **CartNest**, a fictional e-commerce store selling consumer accessories in Pakistan. The agent reads a customer's message, checks their real order and product data, retrieves the relevant company policy, classifies and prioritises the ticket, decides the next action, flags anything sensitive for human approval, and drafts a grounded reply.

It is built as a multi-step **LangGraph** workflow on top of a **FastAPI + PostgreSQL** backend, with **RAG over company policies (Qdrant)** and a **40-case labelled evaluation in LangSmith**.

> All customers, orders and tickets are synthetic. No real business data, payment, shipping or email provider is connected.

---

## Highlights

- **Multi-step LangGraph agent** with a router, an order-lookup sub-graph and a ticket-management sub-graph.
- **Grounded answers:** order status, tracking, payment state and warranty come from the database, never from the model's guesses.
- **Policy RAG:** policies and knowledge-base articles are chunked per section (`P-01`, `KB-003`, ...) and retrieved from Qdrant, so every decision can cite the policy it used.
- **Ownership checks:** an order is only used if it belongs to the customer who wrote in; ticket updates verify the ticket's owner.
- **Human-in-the-loop by design:** refunds, returns, replacements, warranty claims, cancellations and payment issues are never executed by the agent. They are proposed, the ticket is set to `waiting_for_approval`, and an approval request is queued for staff.
- **Structured outputs everywhere:** category, priority, route and next action are Pydantic schemas with fixed allowed values.
- **Versioned prompts:** every prompt is pulled from LangSmith at a pinned commit, so prompt changes are tracked and reproducible.
- **Evaluation:** a 40-ticket held-out dataset scored field by field in LangSmith.

---

## How it works

```mermaid
flowchart TD
    A[Customer ticket<br/>customer_id, subject, message, order_id?] --> B[Extract order ID]
    B --> C[Check order belongs to customer]
    C --> D[Main router<br/>what kind of request is this?]
    D -->|needs order data| E[Order lookup sub-graph]
    D -->|needs product data| F[Product lookup]
    D -->|needs policy| G[Policy RAG - Qdrant]
    D -->|needs clarification| H
    E --> H[Gather context]
    F --> H
    G --> H
    H --> I[Ticket management sub-graph]

    subgraph I [Ticket management]
        direction TB
        I1[Find customer's related tickets] --> I2[Decide: create / update / no change / respond only / clarify]
        I2 --> I3[Classify category]
        I3 --> I4[Assign priority]
        I4 --> I5[Human approval check]
        I5 --> I6[Recommend next action]
        I6 --> I7[Run safe checks<br/>tracking, return window, cancellation eligibility]
        I7 --> I8[Create ticket + queue approval request]
        I2 --> I9[Update existing ticket]
        I8 --> I10[Draft customer reply]
        I9 --> I10
        I2 --> I10
    end

    I --> J[Structured result + draft reply]
```

### Main graph (`backend/agents/support_agent/main_agent.py`)

| Step | What it does |
|---|---|
| `extract_order_id` | Pulls an order ID out of the message with the LLM if one wasn't supplied. |
| `check_order_id` | Confirms the order exists **and belongs to this customer**; otherwise it is discarded. |
| `main_agent` | Routes the request (`general_policy`, `product_question`, `order_issue`, `mixed`, `unclear`) and decides which lookups are needed. |
| `order_lookup` | Sub-graph that fetches the customer's orders, asks which one they mean if there are several, and attaches product details. |
| `product_lookup` | Finds a product mentioned in the message in the catalogue. |
| `policy_rag` | Retrieves the 4 most relevant policy / KB sections from Qdrant and keeps their IDs as `policy_ref`. |
| `ticket_management` | Sub-graph that classifies, prioritises, decides the next action and drafts the reply. |

### Ticket classification

- **Categories (8):** `delivery_tracking`, `delivery_delay`, `return_refund`, `damaged_wrong_item`, `warranty`, `cancellation`, `payment_problem`, `product_question`
- **Priority:** `High`, `Medium`, `Low`
- **Next actions (8):** `read_tracking_and_explain`, `read_tracking_and_escalate_if_needed`, `check_return_eligibility_and_propose_case`, `request_evidence_and_propose_replacement_case`, `check_warranty_and_propose_service_case`, `propose_cancellation_for_approval`, `check_payment_status_and_escalate`, `retrieve_catalog_and_policy_answer`

### Safety rules in the code

- Return eligibility is computed in code from the order's `delivered_at` date against the 7-day policy window (`P-03`), not decided by the model.
- Cancellation is only proposed for orders that are `placed` or `processing`, and always needs human approval.
- Any sensitive action sets the ticket to `waiting_for_approval` and writes an `approval_requests` row with the reason.
- The reply is returned as a **draft**; nothing is sent to the customer automatically.

---

## Evaluation

The agent is evaluated in LangSmith on a **held-out set of 40 labelled tickets** (`CartNest AI SupportOps Evaluation Dataset`), separate from the 160 historical tickets used to seed the database. Each output field is scored against the expected label.

| Field | Score |
|---|---|
| Category | 100% |
| Priority | 100% |
| Next action | 98% |
| Human approval required | 95% |

Return-eligibility checks compare the synthetic delivery dates with today's date, so those labels drift out of the 7-day window over time. Pinning a fixed reference date for evaluation runs is on the roadmap.

Evaluation code: `backend/agents/evaluation/experiments.ipynb`. In evaluation mode the graph skips database writes (ticket creation, approval queue, ticket updates) and returns the structured fields for scoring.

---

## Tech stack

| Area | Tools |
|---|---|
| Agent orchestration | LangGraph, LangChain |
| LLM | DeepSeek (`deepseek-chat`) via `langchain-deepseek` |
| RAG | Qdrant, Perplexity embeddings (`pplx-embed-v1-0.6b`, 1024-dim) |
| Prompts, tracing, evals | LangSmith (pinned prompt commits, datasets, experiments) |
| API | FastAPI, Pydantic |
| Database | PostgreSQL, SQLAlchemy (async, `asyncpg`), Alembic |
| Auth | JWT (`python-jose`), bcrypt, admin role |
| Language | Python 3.12 |

---

## Project structure

```
AI_SupportOps/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI app, routers, DB setup on startup
│   │   ├── core/config.py           # Settings read from environment variables
│   │   └── modules/                 # auth, admin, customers, orders, products, tickets
│   │                                # (router / service / repository / schemas)
│   ├── agents/
│   │   ├── support_agent/
│   │   │   ├── main_agent.py        # Main LangGraph graph + run_support_agent()
│   │   │   ├── main_agent/nodes.py  # Router, ID extraction, lookups, policy RAG
│   │   │   ├── order_agent/nodes.py # Order lookup sub-graph
│   │   │   ├── ticket_classifier/nodes.py  # Ticket management sub-graph
│   │   │   ├── states.py            # Graph state and Pydantic schemas
│   │   │   ├── prompt_loader.py     # Pulls pinned prompts from LangSmith
│   │   │   ├── langgraph.json       # LangGraph Studio config
│   │   │   └── *.ipynb              # Development notebooks
│   │   ├── rag/
│   │   │   ├── rag_pipeline.py      # Qdrant retriever used by the agent
│   │   │   └── rag_implementation.ipynb  # Builds the Qdrant collection
│   │   └── evaluation/experiments.ipynb  # LangSmith evaluations
│   ├── db/                          # Models, session, seed script, Alembic migrations
│   └── requirements.txt
└── CartNest_AI_SupportOps/          # Client brief, policies, PRD and synthetic data
    ├── docs/                        # CLIENT_BRIEF, POLICIES, PRD, KNOWLEDGE_BASE, IMPLEMENTATION_PLAN
    └── data/                        # products, customers, orders, labelled tickets
```

### Database tables

`products`, `customers`, `orders`, `tickets`, `ticket_events`, `drafts`, `approval_requests`, `users`

### API endpoints

| Prefix | Endpoints |
|---|---|
| `/auth` | `POST /register`, `POST /login`, `POST /admin/login`, `GET /me` |
| `/admin` (admin only) | list, create, update and delete users |
| `/customers`, `/orders`, `/products`, `/tickets` | create, list, get, update, delete |

Interactive docs are at `http://localhost:8000/docs` once the server is running.

---

## Getting started

### 1. Prerequisites

- Python 3.12
- PostgreSQL with a database named `CartNest`
- API access to DeepSeek, LangSmith, Perplexity and a Qdrant instance

### 2. Install

```bash
git clone https://github.com/Muhammad-Saaaad/AI_SupportOps.git
cd AI_SupportOps
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r backend/requirements.txt
pip install langgraph langchain langchain-deepseek langsmith langchain-qdrant qdrant-client numpy requests pandas
```

### 3. Environment variables

Create a `.env` file in the project root. Names only; use your own values.

| Variable | Used for |
|---|---|
| `DATABASE_URL` | Full async Postgres URL (optional) |
| `POSTGRESQL_PASSWORD` | Used to build the default local URL if `DATABASE_URL` is not set |
| `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES` | Authentication |
| `ADMIN_EMAIL`, `ADMIN_PASSWORD` | Seeded admin account |
| `CUSTOMER_DEFAULT_PASSWORD` | Password given to seeded demo customers |
| `DEEPSEEK_API_KEY` | LLM calls |
| `LANGSMITH_API_KEY` | Prompt loading, tracing and evaluation |
| `PERPLEXITY_API_KEY` | Embeddings for RAG |
| `QDRANT_URL`, `QDRANT_API_KEY` | Vector store |

### 4. Run the API

```bash
uvicorn backend.app.main:app --reload
```

On startup the app creates the tables and seeds products, customers, orders and the 160 historical tickets from `CartNest_AI_SupportOps/data/`. The 40 evaluation tickets are kept out of the database.

### 5. Build the policy index

Run `backend/agents/rag/rag_implementation.ipynb` once. It splits `POLICIES.md` and `KNOWLEDGE_BASE.md` into one record per section, embeds them and stores them in the `cartnest_knowledge_base` Qdrant collection.

### 6. Run the agent

From the project root:

```python
import asyncio
from backend.agents.support_agent.main_agent import run_support_agent
from backend.agents.support_agent.states import InputState

ticket = InputState(
    customer_id="C0001",  # a seeded demo customer
    subject="Where is my order?",
    message="I ordered a power bank last week and still have no tracking number.",
)
print(asyncio.run(run_support_agent(ticket)))
```

The graph can also be opened in LangGraph Studio using `backend/agents/support_agent/langgraph.json`.

> Prompts are loaded from LangSmith at pinned commits (see `prompt_loader.py`), so running the agent needs access to a LangSmith workspace that holds those prompts.

---

## Roadmap

- [ ] Expose the agent through a FastAPI endpoint
- [ ] Prompt-injection guard in every prompt that receives customer text, plus injection test cases in the eval set
- [ ] Store drafted replies as pending and require staff approval before any reply is sent
- [ ] Fixed reference date for return-eligibility checks in evaluation runs, and more boundary return cases
- [ ] Merge category, priority and review into one structured call to cut tokens and latency
- [ ] Fuller audit trail per ticket (review reason, model, prompt versions, trace ID)
- [ ] Integration tests for ticket creation, approval queue and ticket updates
- [ ] Docker Compose, CI that runs the evaluation on every prompt change, and deployment

---

## Author

**Muhammad Saad** · [GitHub](https://github.com/Muhammad-Saaaad)

# CartNest Support — frontend

React (Vite) app for the FastAPI backend in `../backend`.

## Run it

1. Start the backend from the repository root:

   ```
   python -m uvicorn backend.app.main:app --reload
   ```

2. In this folder, install and start the dev server (needs Node.js 18+):

   ```
   npm install
   npm run dev
   ```

3. Open http://localhost:5173.

The app calls `http://localhost:8000` by default. To point it elsewhere, copy
`.env.example` to `.env` and change `VITE_API_URL`. If you serve the app from a
different origin, add it to `FRONTEND_ORIGINS` in the backend `.env`
(comma-separated).

## Sign in

| Who | Where | Seeded login |
|---|---|---|
| Staff | `/staff/login` | `ADMIN_EMAIL` / `ADMIN_PASSWORD` from the backend `.env` (defaults: `admin@cartnest.example.test` / `Admin123!`) |
| Customers | `/login` | any `customerNNNN@example.test` from `customers.jsonl`, password `CUSTOMER_DEFAULT_PASSWORD` (default `Customer123!`) |

New customers can register at `/register`.

## What's where

Customer portal (`/portal`): home, **Ask for help** (runs the support agent),
my requests (tickets), my orders.

Staff desk (`/admin`): overview, **Approvals** (approve or reject what the agent
queued), tickets (edit, history, send for approval, delete), agent console (run
the agent as any customer), and records for customers, orders, products and
users.

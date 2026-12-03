# Automated Orders

Automated Orders is a proof of concept for processing purchase orders, built with SvelteKit, TypeScript, FastAPI, and Supabase.

## Current status

- Supabase login, the protected dashboard, and local sign-out work.
- FastAPI authentication works; public `GET /health` returns `{"status": "ok"}`.
- The `orders` and `order_items` tables exist, and protected `GET /orders` works.
- The dashboard displays orders in a table, or **No orders yet.** when the list is empty.

SvelteKit handles login and verifies the user with Supabase. Its dashboard server load forwards the user's access token to FastAPI `GET /me` as a Bearer token. FastAPI validates it with Supabase and returns the verified user's id and email. The dashboard checks that the ids match, displays the backend-provided email, and calls `GET /orders` with the same token to load orders.

## Tools tested

- Node.js 26.13.1
- npm 11.20.0
- Python 3.12.7

## Local setup

### Environment variables

From the repository root, copy the examples (`-n` preserves existing files):

```sh
cp -n frontend/.env.example frontend/.env
cp -n backend/.env.example backend/.env
```

Replace the placeholders below with your local settings in each `.env` file.

`frontend/.env`:

```dotenv
PUBLIC_SUPABASE_URL=<SUPABASE_PROJECT_URL>
PUBLIC_SUPABASE_PUBLISHABLE_KEY=<SUPABASE_PUBLISHABLE_KEY>
BACKEND_API_URL=<FASTAPI_BASE_URL>
```

`backend/.env`:

```dotenv
SUPABASE_URL=<SUPABASE_PROJECT_URL>
SUPABASE_PUBLISHABLE_KEY=<SUPABASE_PUBLISHABLE_KEY>
```

- `PUBLIC_SUPABASE_URL` and `SUPABASE_URL`: the same Supabase project's URL.
- `PUBLIC_SUPABASE_PUBLISHABLE_KEY` and `SUPABASE_PUBLISHABLE_KEY`: that project's publishable API key.
- `BACKEND_API_URL`: the FastAPI base URL, without a trailing slash. It is private to the SvelteKit server; `PUBLIC_` variables are browser-visible.

Keep real keys, passwords, and tokens out of committed files. Restart the servers after changing their environment settings.

### Database setup

For a new database, run these migrations in order in the Supabase SQL Editor. For an existing database, run only the migrations you have yet to apply.

1. [Orders and items](supabase/migrations/20261202000100_create_orders.sql)
2. [Create orders with their items](supabase/migrations/20261202000200_create_order_with_items.sql)
3. [Dashboard metrics](supabase/migrations/20261203000100_dashboard_kpis.sql)
4. [Demo order source](supabase/migrations/20261203000200_allow_demo_order_source.sql)

The metrics migration keeps existing orders. Their sources remain unknown unless they were recorded when submitted.

This is a single-company application: all signed-in employees share read and update access to orders and items. Accounts are created or invited by an administrator; public signup and anonymous sign-in must be disabled in Supabase Auth. The `created_by` field records who submitted the document.

### Confirmed test user

In the same Supabase project, open **Authentication → Users → Add user → Create new user**. Enter `<TEST_USER_EMAIL>` and `<TEST_USER_PASSWORD>`, enable **Auto Confirm User**, and create the user. Ensure the email is confirmed before signing in; see the [Supabase Auth user guide](https://supabase.com/docs/guides/auth/users). The app currently has no sign-up page.

### Frontend

From the repository root, run these commands in one terminal:

```sh
cd frontend
npm ci
npm run dev
```

The terminal prints the local website address. Open that address in your browser.

### Backend (macOS/Linux)

From the repository root, run these commands in a separate terminal:

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload
```

- Health endpoint: [http://127.0.0.1:8000/health](http://127.0.0.1:8000/health)
- API documentation: [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs)

Use the backend's base address as `<FASTAPI_BASE_URL>` in the frontend settings.

Keep both servers running in their own terminals while using the application. Press `Control+C` in a server's terminal to stop it.

### Frontend code check

From the `frontend` folder, run:

```sh
npm run check
```

## Routes

| Route | Behavior |
| --- | --- |
| Frontend `/login` | Employee email/password sign-in. |
| Frontend `/dashboard` | Requires authentication, calls FastAPI `/me`, `/orders` and `/orders/kpis`, displays orders and metrics, and offers sign-out. |
| FastAPI `GET /health` | Public; returns `{"status": "ok"}`. |
| FastAPI `GET /me` | Requires `Authorization: Bearer <ACCESS_TOKEN>`; returns only the verified id and email. |
| FastAPI `GET /orders` | Requires a Bearer token; returns shared order summaries, newest first, or `[]`. |
| FastAPI `GET /orders/kpis` | Requires a Bearer token and returns KPIs calculated across the shared order history. |
| FastAPI `POST /orders/demo` | Requires a Bearer token and saves a sample order and item without calling the extractor. |

Opening [FastAPI `/me`](http://127.0.0.1:8000/me) directly in a browser without a Bearer token returns **401 Unauthorized**, which is expected. The frontend login cookie alone does not authenticate a direct FastAPI request.

## Manual checks

The manual empty-list dashboard check passed: authenticated `GET /orders` returned `[]`, and the dashboard displayed **No orders yet.**

1. Open `/login` at the frontend address and sign in with the confirmed test user. Expect a redirect to `/dashboard`.
2. Confirm the dashboard shows **Signed in as** with the user's email and an orders table or **No orders yet.** Check the FastAPI terminal for `GET /me` and `GET /orders` returning `200 OK`; these calls run on the SvelteKit server.
3. Click **Sign out**. Expect a redirect to `/login`.
4. Open `/dashboard` again while signed out. Expect a redirect to `/login`.

Click **Create demo order** on the dashboard to add a fictional order with a `DEMO-` reference. This refreshes the orders and metrics. Demo orders count toward order volumes and are excluded from the email/PDF split and extraction rate.

## Dashboard metrics

- Orders submitted today uses the calendar day in Europe/Berlin. Total orders saved includes orders that need review.
- Review age starts at creation. The overdue count includes orders still marked `needs_review` after more than 24 hours.
- Employee usage counts distinct order submitters in the last 30 days.
- Possible duplicates count groups with the same customer and order reference, ignoring case, surrounding whitespace and missing values.
- The email/PDF split uses saved orders with known sources and reports unknown sources separately.
- Extraction success is a valid response from the extractor, including results flagged for review or classified as non-orders. Uploads rejected before extraction are excluded. Recording starts with the metrics migration. If logging an attempt fails, the order request still returns its own result.

## Project references

- [Question catalog](fragenkatalog.md)
- [Process diagram](prozessdiagramm.png)

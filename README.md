# Automated Orders

This proof of concept turns pasted purchase-order emails and text-based PDFs into structured orders. Employees sign in, submit documents and monitor a shared order list and metrics. The dashboard also creates a fictional order in one click for a demo without an AI call.

- [Customer questions](fragenkatalog.md)
- [Business process diagram, from incoming email through the dashboard](prozessdiagramm.png)

## Architecture

```mermaid
flowchart LR
    Employee["Employee browser"] -->|"Sign in, submit documents, view orders"| Web["SvelteKit server"]
    Web -->|"Email and password sign-in"| Auth["Supabase Auth"]
    Web -->|"Server-side requests with user token"| API["FastAPI"]
    API -->|"Verify user token"| Auth
    API -->|"Extract fields from document text"| AI["OpenAI structured outputs"]
    API -->|"Save orders and line items, read orders and metrics"| DB["Supabase Postgres"]
```

- **SvelteKit and TypeScript** provide the protected dashboard and forms. The server verifies the user with Supabase, checks the corresponding FastAPI identity via `GET /me`, and forwards the user's access token to FastAPI.
- **FastAPI and Python** keep ingestion and validation in a service that can also be called by a future mailbox worker. `pypdf` extracts the text from uploaded PDFs. OpenAI returns structured fields that the backend validates. The demo endpoint uses a fixed sample payload and follows the same save path.
- **Supabase** provides email/password authentication and Postgres. `orders` stores the customer, date, status, source and submitting employee. `order_items` stores the individual product lines. A Postgres function saves the order and its items in one transaction. Row-level security lets authorized employees work from the same shared list.

## Run locally

Tested with Node.js 26.13.1, npm 11.20.0 and Python 3.12.7. You need a Supabase project and a test employee account. The email and PDF workflows also require an OpenAI API key with access to the configured model.

### 1. Configure Supabase

In the project's **SQL Editor**, run each migration in order. If you've already applied any of them to that database, start with the first unapplied migration.

1. [Orders and items](supabase/migrations/20261202000100_create_orders.sql)
2. [Save an order and its items together](supabase/migrations/20261202000200_create_order_with_items.sql)
3. [Dashboard metrics](supabase/migrations/20261203000100_dashboard_kpis.sql)
4. [Demo order source](supabase/migrations/20261203000200_allow_demo_order_source.sql)
5. [Dashboard period aggregates (optional)](supabase/migrations/20261203000300_dashboard_periods.sql). Period filtering also works with the existing tables when this function has not been installed.

Keep public signup and anonymous sign-in disabled. Create a test employee under **Authentication → Users** with an email and password, and confirm the email so the account can sign in. Use a disposable account for the demo.

### 2. Configure environment variables

From the repository root, copy the templates:

```sh
cp -n frontend/.env.example frontend/.env
cp -n backend/.env.example backend/.env
```

Use the same Supabase project URL and publishable key in both files.

`frontend/.env`

```dotenv
PUBLIC_SUPABASE_URL=<supabase_project_url>
PUBLIC_SUPABASE_PUBLISHABLE_KEY=<supabase_publishable_key>
BACKEND_API_URL=http://127.0.0.1:8000
```

`backend/.env`

```dotenv
SUPABASE_URL=<supabase_project_url>
SUPABASE_PUBLISHABLE_KEY=<supabase_publishable_key>
OPENAI_API_KEY=<openai_api_key>
OPENAI_MODEL=gpt-6-luna
```

`OPENAI_MODEL` defaults to the value shown. For a demo using only **Create demo order**, set `OPENAI_API_KEY=demo-only` to satisfy the startup configuration. For email or PDF submissions, use a real API key. Keep both local `.env` files out of version control.

### 3. Start both services

Backend terminal, from the repository root (macOS/Linux):

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload
```

Frontend terminal, from the repository root:

```sh
cd frontend
npm ci
npm run dev
```

Keep both terminals running. Open [the frontend](http://localhost:5173) and sign in. The backend exposes a [health endpoint](http://127.0.0.1:8000/health) and [interactive API docs](http://127.0.0.1:8000/docs).

## Try the demo

1. Open `/` and sign in with the confirmed employee account. The main page shows **Paste email** and **Upload PDF**.
2. Click **Admin Dashboard** in the top right, then **Create demo order** beside the title. A `DEMO-` order should appear and the submitted-order total should increase by one if today is in the selected period. Choose **7 days**, **30 days**, **1 year**, or **Custom range** to update the KPIs, activity metrics and graph together. Custom ranges include both dates, support up to 10 years, and use Berlin time. The order list continues to show all saved orders.
3. Click **Back to main page**. With a real OpenAI key configured, paste the example below into **Paste email**. The order should be saved as `needs_review` because the address is missing. To test **Upload PDF**, export a similar order as a text-based PDF with a different order number.
4. Sign out and open `/dashboard` again. The app should redirect to the sign-in page.

```text
Subject: Purchase order PO-README-001
Customer: Example Office GmbH
Order date: 2026-12-03

Please ship 5 pieces of KB-001 (keyboard).
```

Run the checks from the respective folders:

| Folder | Command | Coverage |
| --- | --- | --- |
| `frontend` | `npm run check` | Svelte and TypeScript diagnostics |
| `frontend` | `node --test tests/dashboard-period.test.ts` | Period boundaries, leap dates, custom range validation and chart grouping |
| `backend` (venv active) | `python -B -m unittest discover -s tests -v` | Auth, extraction, PDF reading, ingestion, demo creation and the KPI endpoint. External calls are mocked. |

## Assumptions and limits

- **Intake is manual.** Employees paste order emails or upload text-based PDFs. The current workflow accepts up to 20,000 characters, and PDFs up to 5 MiB and 10 pages with readable text on each page. It stores the extracted text instead of retaining the PDF file. Automated mailbox intake and OCR are future work.
- **One company shares the order list.** An administrator provisions employee accounts. Before serving multiple companies, access would need to be scoped by organization and role.
- **Completeness uses prototype rules.** A clear order needs a customer name, address, order date and at least one product line with a code, quantity and unit. Incomplete or uncertain orders are saved as `needs_review`. `completed` means the order passed the prototype checks. Staff can see which data is missing when processing finishes. Review editing and ERP submission are future work.
- **Retries can create duplicates.** The dashboard flags groups with matching customer and order reference. Rejected uploads or extraction failures return a message without creating an order. Add durable job tracking, persistent review details and deduplication before automating intake at scale.
- **The metrics follow the selected period.** Orders are included by creation time in Berlin; extraction attempts use their own recorded time. The optional report function aggregates matching rows in Postgres. Without it, the backend reads all matching rows in pages and calculates the same metrics, keeping Supabase authentication and row permissions. Longer charts group days by calendar month, or year for ranges over two years. Review and completion counts reflect the current status of orders created in the period; review age starts at creation and is measured now. Duplicate groups count matching references within the period. Employee usage counts distinct submitters within the period. The extraction rate measures valid responses over recorded attempts, including valid responses that lead to review. Email/PDF percentages use saved orders with known sources. Older sources are shown as unknown. Demo orders count toward order volume and are excluded from the email/PDF split and extraction rate.

## Production outlook

**Azure hosting and CI/CD.** Package SvelteKit as a Node server and FastAPI as a Python container. Use [SvelteKit's Node adapter](https://svelte.dev/docs/kit/adapter-node) and configure the deployed request limit to accommodate the 5 MiB file and multipart overhead. Deploy both services to [Azure Container Apps](https://learn.microsoft.com/en-us/azure/container-apps/github-actions), with HTTPS on the frontend and internal access to FastAPI. Keep separate Supabase projects for staging and production, and inject secrets through [Azure Key Vault references with managed identity](https://learn.microsoft.com/en-us/azure/container-apps/manage-secrets).

Run the frontend check and backend tests on pull requests. After merging, build both images, tag them with the commit SHA, push them to Azure Container Registry and deploy to staging. Use [GitHub Actions with Azure OpenID Connect](https://learn.microsoft.com/en-us/azure/developer/github/connect-from-azure-openid-connect) for deployment credentials. Validate and apply backward-compatible database migrations in staging, then verify sign-in, order creation and report loading. Promote the same images to production after approval and retain the previous app revision for rollback.

**Mailbox intake and classification.** Use [Azure Logic Apps with Outlook](https://learn.microsoft.com/en-us/azure/connectors/connectors-create-api-office365-outlook) to pick up emails from the order mailbox. Keep the original in private storage and queue a reference for a Python worker through [Azure Service Bus](https://learn.microsoft.com/en-us/azure/connectors/connectors-create-api-servicebus). Use a stable email and attachment identifier so retries do not create duplicate submissions. For scans, use [Document Intelligence Read OCR](https://learn.microsoft.com/en-us/azure/ai-services/document-intelligence/concept-read). Send the resulting text to a [Microsoft Foundry model deployment that supports structured outputs](https://learn.microsoft.com/en-us/azure/foundry/openai/how-to/structured-outputs) and request a classification of `order`, `not_order` or `uncertain`. Validate the result against a schema and test it on a labeled set of real examples before enabling automation. Route uncertain documents and missing fields to human review. Add ERP submission only after validating the customer and product references, and record transmission after ERP confirmation.

## Reflection

The main success was getting the full data flow working with both email text and PDFs. I checked the saved product lines in Supabase as well as the order rows on the dashboard. The demo button also provided a predictable way to show the workflow without relying on an AI response.

One challenge was getting session refresh to finish before the frontend sent its response. Another was deciding what counts as a successful extraction. The incomplete-order test made that distinction clear: the model returned usable data, and the missing address still required human review.

For a real client, I would first validate the completeness rules, duplicate handling and ERP handoff with the order team on representative documents. I would then add a review screen with an audit trail, idempotent retries and production monitoring before connecting the mailbox or enabling ERP writes.

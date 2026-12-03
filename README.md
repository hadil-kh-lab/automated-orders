# Automated Orders

A proof of concept that turns purchase-order emails and text-based PDFs into structured orders using AI. Employees can sign in, submit documents, and track orders and key metrics in a shared dashboard.

[Customer questions](fragenkatalog.md) · [Process diagram](prozessdiagramm.png)

## Architecture

```mermaid
flowchart LR
    User[Employee] --> Frontend[SvelteKit frontend]
    Frontend --> Backend[FastAPI backend]
    Frontend --> Auth[Supabase Auth]
    Backend --> Auth
    Backend --> AI[OpenAI API]
    Backend --> DB[Supabase Postgres]
```

- **Frontend:** SvelteKit and TypeScript for document submission and the dashboard.
- **Backend:** A separate FastAPI service handles PDF text extraction and order validation. A future mailbox worker can reuse the same intake API.
- **Services:** OpenAI extracts structured order fields. Supabase provides authentication and stores orders and their line items in Postgres.

## Deployment

The frontend and backend are deployed on **Azure Container Apps**.

[Open the live demo](https://automated-orders-frontend.salmonsky-7e2e2a12.northeurope.azurecontainerapps.io/)

**CI/CD plan.** Run frontend checks, backend tests, and end-to-end tests in GitHub Actions. Deploy to staging. Verify sign-in, order creation, and reporting before promoting the release to production. Keep the frontend public over HTTPS, the backend internal, and secrets in Key Vault.

**Microsoft Foundry plan.** Replace the current OpenAI API integration with a model deployed in Microsoft Foundry for document classification.

## Run locally

You need **Python 3.12**, **Node.js 26**, and a **Supabase project**. Email and PDF extraction also require an **OpenAI API key**.

### 1. Set up Supabase

1. In the [Supabase Dashboard](https://supabase.com/dashboard), create new project.
2. In your new project, go to **Authentication → Sign In / Providers**. Under **User Signups**, turn off **Allow new users to sign up** and **Allow anonymous sign-ins**, then click **Save changes**.
3. Go to **Authentication → Users → Add user → Create new user**. Enter an email address and password. Email need to be verified.
4. Open **SQL Editor → New query**. For each file in [supabase/migrations](supabase/migrations/) run the migration script in order.

### 2. Configure environment variables

From the repository root:

```sh
cp -n backend/.env.example backend/.env
cp -n frontend/.env.example frontend/.env
```

Fill in the Supabase URL and publishable key in both files, using the same project. Set `OPENAI_API_KEY` in `backend/.env` and use a model available to your account. For **Create demo order** alone, use `OPENAI_API_KEY=demo-only`. Keep `BACKEND_API_URL=http://127.0.0.1:8000` in `frontend/.env`.

### 3. Start the backend

From the repository root, in a terminal (macOS/Linux):

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m uvicorn main:app --reload
```

### 4. Start the frontend

From the repository root, in a second terminal:

```sh
cd frontend
npm ci
npm run dev
```

Open [http://localhost:5173](http://localhost:5173) and sign in. Backend API documentation is available at [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs).

To test the setup, go to **Admin Dashboard → Create demo order** and save the prefilled order. It should appear in the table.

## Assumptions and limits

- Staff submit orders manually for one company, with a shared order list and accounts created by an administrator.
- PDF uploads require selectable text. Scanned PDFs require OCR before upload.
- All signed-in users have the same permissions, with no role-based access control.

## Reflection

The email and PDF workflows both saved structured orders and line items in Supabase. One challenge was deciding how to report extraction success when an order still needs review. The missing-address test made that distinction clear. In a customer project, I’d validate the rules against representative orders and add a review screen and audit trail before automating ERP handoff.

## Future improvements

- **OCR support:** Extract text from scanned PDFs so they can use the existing order-processing workflow.
- **Prompt injection protection:** Strengthen safeguards for email and PDF content with input and output checks, adversarial tests, and human review of suspicious results.
- **Automatic email intake:** Process incoming order emails and attachments directly from a connected mailbox.
- **ERP integration:** Transfer approved orders to the company's ERP system.
- **Role-based access:** Introduce administrator, reviewer, and employee roles with permissions for managing users, approving orders, and submitting documents.
- **Multilingual interface:** Add German alongside the existing English interface, with a language switcher.

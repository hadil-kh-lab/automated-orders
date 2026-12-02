# Automated Orders

Automated Orders is a proof of concept for processing purchase orders, built with SvelteKit, TypeScript, FastAPI, and Supabase.

## Current status

- Supabase login, the protected dashboard, and local sign-out work.
- FastAPI authentication works; public `GET /health` returns `{"status": "ok"}`.

SvelteKit handles login and verifies the user with Supabase. Its dashboard server load forwards the user's access token to FastAPI `GET /me` as a Bearer token. FastAPI validates it with Supabase and returns the verified user's id and email. The dashboard checks that the ids match and displays the backend-provided email.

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
| Frontend `/dashboard` | Requires authentication, calls FastAPI `/me`, and offers sign-out. |
| FastAPI `GET /health` | Public; returns `{"status": "ok"}`. |
| FastAPI `GET /me` | Requires `Authorization: Bearer <ACCESS_TOKEN>`; returns only the verified id and email. |

Opening [FastAPI `/me`](http://127.0.0.1:8000/me) directly in a browser without a Bearer token returns **401 Unauthorized**, which is expected. The frontend login cookie alone does not authenticate a direct FastAPI request.

## Manual checks

1. Open `/login` at the frontend address and sign in with the confirmed test user. Expect a redirect to `/dashboard`.
2. Confirm the dashboard shows **Signed in as** with the user's email. Check the FastAPI terminal for `GET /me` returning `200 OK`; this call runs on the SvelteKit server.
3. Click **Sign out**. Expect a redirect to `/login`.
4. Open `/dashboard` again while signed out. Expect a redirect to `/login`.

## Future work

- Order processing from pasted emails and uploaded PDFs.
- LLM extraction and validation of order information.
- Custom order tables and database integration for orders.
- Dashboard order statuses and metrics.

The LLM provider and deployment approach are still to be selected.

## Project references

- [Question catalog](fragenkatalog.md)
- [Process diagram](prozessdiagramm.png)

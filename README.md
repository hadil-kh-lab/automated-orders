# Automated Orders

Automated Orders is a proof of concept for processing purchase orders. The planned workflow accepts pasted email text or uploaded PDFs, uses a large language model (LLM) to extract order information, validates and stores the extracted results, and displays orders, statuses, and metrics in a dashboard.

## Current status

- The SvelteKit starter frontend runs locally.
- FastAPI `GET /health` returns `{"status": "ok"}`.
- Authentication, LLM extraction, database integration, and dashboard features are planned.

## Tools tested

- Node.js 26.13.1
- npm 11.20.0
- Python 3.12.7

## Local setup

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

Keep both servers running in their own terminals while using the application. Press `Control+C` in a server's terminal to stop it.

### Frontend code check

From the `frontend` folder, run:

```sh
npm run check
```

## Planned Technologies

- **Frontend:** SvelteKit with TypeScript
- **Backend:** Python with FastAPI
- **Database and authentication:** Supabase
- **LLM provider:** To be selected
- **Deployment:** To be decided

## Project references

- [Question catalog](fragenkatalog.md)
- [Process diagram](prozessdiagramm.png)

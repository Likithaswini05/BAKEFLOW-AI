# OVENIQ — Intelligence Behind Every Order

**OVENIQ** is an AI-powered bakery management platform built with **Flask**, **SQLAlchemy**, **PostgreSQL / SQLite**, **Bootstrap 5**, **Chart.js**, and **Groq AI**, demonstrated using clearly labelled fictional sample data for **BakeFlow Demo Bakery** in Indian Rupees (`INR` / `₹`).

## Implemented Features (Stages 1–4 + OVENIQ Redesign)

- **OVENIQ Pastel SaaS Storefront (`/`, `/menu`, `/product/<id>`, `/custom-order`, `/track-order`)**:
  - Lavender, coral-peach, butter-yellow, mint-green, and sky-blue responsive design.
  - Database-driven catalog with `en-IN` INR formatting (`₹1,250.00`), category filtering, keyword search, custom cake enquiry workflow (`PENDING_APPROVAL`), and verification-protected order tracking.
- **Groq-Powered Website AI Customer Agent (`/api/chat`)**:
  - Floating accessible chat widget across all customer pages.
  - Grounded strictly in live SQLAlchemy `BusinessSettings`, `ProductCategory`, and `Product` records—quoting `₹` prices only from the database and never confirming orders or inventing prices.
  - Session-isolated `Conversation` and `Message` persistence, CSRF protection, rate limiting, and graceful handling if `GROQ_API_KEY` is missing.
- **Protected Owner Portal (`/owner/register`, `/owner/login`, `/owner/dashboard`)**:
  - First-time owner registration (automatically closed after first owner is created).
  - Modern SaaS KPI cards, Chart.js analytics (`Products by Category`, `Orders by Status`), Recent Order Requests table, and Catalog Preview.

## Required Environment Variables

Copy `.env.example` to `.env` for local development (never commit `.env` to Git):

```env
FLASK_APP=run.py
FLASK_ENV=development
FLASK_DEBUG=1
SECRET_KEY=replace-with-a-long-random-secret-key
PORT=5000
DEFAULT_CURRENCY=INR

# Leave DATABASE_URL unset locally to use SQLite (instance/bakeflow_dev.db).
# In production (Render PostgreSQL), set DATABASE_URL to your PostgreSQL connection URI.
# DATABASE_URL=postgresql://username:password@hostname:5432/oveniq_db

GROQ_API_KEY=your_groq_api_key_here
GROQ_MODEL=llama-3.3-70b-versatile
GROQ_TIMEOUT_SECONDS=20
```

## Local Setup & Testing (PowerShell)

```powershell
cd "C:\Users\likit\OneDrive\Desktop - Copy\Desktop\BAKEFLOW AGENT"

# Install dependencies
.\.venv\Scripts\pip.exe install -r requirements.txt

# Apply migrations & seed fictional INR demo data
$env:FLASK_APP="run.py"
.\.venv\Scripts\flask.exe db upgrade
.\.venv\Scripts\python.exe seed.py

# Run complete test suite (Groq API calls are mocked in tests)
.\.venv\Scripts\python.exe -m pytest -v

# Start local server
.\.venv\Scripts\python.exe run.py
```

## Deploying to Render with PostgreSQL (`render.yaml`)

This repository includes a complete Render Blueprint in [render.yaml](render.yaml):

- **PostgreSQL Database**: `oveniq-db` (managed Render PostgreSQL, automatically injected into `DATABASE_URL`).
- **Web Service**: `oveniq-web` (Python 3.11.9 runtime).
  - Build command: `pip install -r requirements.txt`
  - Start command: `flask db upgrade && python seed.py && gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 2 --threads 4 --timeout 60`
  - Health check path: `/health`

### Render Dashboard Steps

1. Push this repository to GitHub (`https://github.com/Likithaswini05/BAKEFLOW-AGENT`).
2. Sign in to [Render Dashboard](https://dashboard.render.com/) and click **New + → Blueprint**.
3. Connect your GitHub account and select `Likithaswini05/BAKEFLOW-AGENT`.
4. Render will read `render.yaml` and create both `oveniq-db` (PostgreSQL) and `oveniq-web` (Web Service).
5. When prompted (or under **Environment** for `oveniq-web`), enter your `GROQ_API_KEY` (and confirm `GROQ_MODEL=llama-3.3-70b-versatile`). `SECRET_KEY` and `DATABASE_URL` are generated/linked automatically.
6. After the first deploy finishes, open `https://<your-service>.onrender.com/owner/register` to create your owner account, then verify `/`, `/menu`, `/custom-order`, `/track-order`, `/health`, and the floating **Ask OVENIQ AI** chat widget.

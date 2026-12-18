# University Companion — FastAPI + HTML Frontend

This migration adds a real HTML/CSS/JavaScript frontend served by FastAPI while retaining the existing Python services and data layout.

## Preserved project data and services

The existing modules are retained: `auth/`, `database/`, `document_processing/`, `embeddings/`, `vector_store/`, `llm/`, `chat/chat_history_service.py`, `admin/admin_dashboard.py`, and `tests/`.

The existing SQLite database (`database/users.db`), ChromaDB directory (`chroma_db/`), and uploaded files (`uploads/`) are not recreated or deleted by this migration. The original Streamlit entry point `app.py` is retained; the new web entry point is `web_app.py`.

## Run locally on Windows

1. Keep your existing `.env` file in the project root. Do not upload or commit it.
2. Add a strong `SESSION_SECRET` value to `.env`, for example a long random string. Keep your existing `ADMIN_EMAIL` and `ADMIN_PASSWORD`.
3. Open PowerShell in the project folder and activate your existing virtual environment:
   ```powershell
   .\venv\Scripts\Activate.ps1
   ```
4. Install the added web dependencies:
   ```powershell
   python -m pip install -r requirements.txt
   ```
5. Start the new web app:
   ```powershell
   python -m uvicorn web_app:app --host 127.0.0.1 --port 8000 --reload
   ```
6. Open `http://127.0.0.1:8000`.

You can also run `run_web.bat` from File Explorer.

## Main routes

- `/login`, `/register`
- `/dashboard`, `/upload`, `/chat`, `/history`, `/profile`
- `/admin`
- `/health`

The frontend uses same-origin session cookies. The server stores only the user ID in the signed session and re-fetches the current user and role from SQLite for authenticated requests.

## Important notes

- The new FastAPI frontend is an additional entry point. `app.py` remains untouched so you can still run the old Streamlit app while validating the migration.
- Existing services that depend on Streamlit remain in the dependency list for backward compatibility; the new browser UI itself is HTML/CSS/JavaScript.
- The supplied source ZIP did not include `.env`, the live SQLite database, ChromaDB data, upload files, or official BDU image assets. Those are expected to remain in your existing local project folder.
- The left-side BDU emblem and campus illustration currently use a neutral BDU text mark and CSS illustration because no official logo/campus image assets were included in the source ZIP. Add verified university images under `frontend/static/images/` before replacing those placeholders.
- Before any public deployment, set a unique `SESSION_SECRET`, enable HTTPS, set `COOKIE_HTTPS_ONLY=true`, and review production security configuration.
- This is a migration starter built against the uploaded source code. Run the existing regression tests in your original environment and complete manual browser testing before treating it as production-ready.

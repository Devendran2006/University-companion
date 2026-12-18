import logging
import mimetypes
import os
import secrets
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List, Literal, Optional

import pymupdf
from fastapi import (
    FastAPI, File, Form, HTTPException, Request, UploadFile
)
from fastapi.responses import (
    FileResponse, JSONResponse, RedirectResponse, Response
)
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from starlette.middleware.sessions import SessionMiddleware

from config import ADMIN_EMAIL, ADMIN_PASSWORD
from database.db import initialize_database, create_admin
from auth.auth import register_user, login_user
from auth.authorization import get_user_by_id

from document_processing.upload_service import (
    get_upload_count,
    save_student_uploads,
    MAX_FILE_SIZE
)
from document_processing.indexing_service import (
    index_all_approved_documents
)
from chat.chat_history_service import (
    create_conversation,
    save_message,
    get_user_conversations,
    get_conversation_messages
)
from llm.rag_service import generate_rag_answer

from web_service import (
    PENDING_DIR,
    get_safe_document_path,
    get_pending_document,
    load_dashboard_data,
    update_document_status,
    get_user_documents,
    get_approved_document,
    get_approved_file_path
)

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"

SECRET_KEY = os.getenv("SECRET_KEY")

if not SECRET_KEY:
    # Sessions reset on every restart unless SECRET_KEY is set in .env
    SECRET_KEY = secrets.token_hex(32)
    logger.warning("SECRET_KEY not set in .env; using a temporary key.")


# --------------------------------------------------
# APP SETUP
# --------------------------------------------------

@asynccontextmanager
async def lifespan(app):
    initialize_database()

    if not ADMIN_EMAIL or not ADMIN_PASSWORD:
        raise RuntimeError(
            "Admin email or password is missing. Please check your .env file."
        )

    create_admin(ADMIN_EMAIL, ADMIN_PASSWORD)
    yield


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None)

app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET_KEY,
    session_cookie="bdu_session",
    same_site="lax",
    https_only=False,
    max_age=60 * 60 * 8
)

app.mount(
    "/static",
    StaticFiles(directory=BASE_DIR / "static"),
    name="static"
)

if ASSETS_DIR.exists():
    app.mount(
        "/assets",
        StaticFiles(directory=ASSETS_DIR),
        name="assets"
    )

templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


# --------------------------------------------------
# SESSION / AUTH HELPERS
# --------------------------------------------------

class AuthRedirect(Exception):
    def __init__(self, url):
        self.url = url


@app.exception_handler(AuthRedirect)
async def auth_redirect_handler(request: Request, exc: AuthRedirect):
    return RedirectResponse(exc.url, status_code=303)


def get_session_user(request: Request):
    """Always re-read identity and role from the database."""

    user_id = request.session.get("user_id")

    if user_id is None:
        return None

    user = get_user_by_id(user_id)

    if user is None:
        request.session.clear()

    return user


def _deny(api, status, url):
    if api:
        raise HTTPException(status_code=status, detail="Not authorised.")
    raise AuthRedirect(url)


def student_required(request: Request, api=False):
    user = get_session_user(request)

    if user is None:
        _deny(api, 401, "/login")

    if user["role"] == "admin":
        _deny(api, 403, "/admin")

    if user["role"] != "student":
        request.session.clear()
        _deny(api, 401, "/login")

    return user


def admin_required(request: Request, api=False):
    user = get_session_user(request)

    if user is None:
        _deny(api, 401, "/login")

    if user["role"] != "admin":
        _deny(api, 403, "/dashboard")

    return user


def any_user_required(request: Request, api=False):
    user = get_session_user(request)

    if user is None:
        _deny(api, 401, "/login")

    return user


def csrf_token(request: Request):
    token = request.session.get("csrf")

    if not token:
        token = secrets.token_urlsafe(32)
        request.session["csrf"] = token

    return token


def verify_csrf(request: Request, token):
    expected = request.session.get("csrf")

    if (
        not expected
        or not token
        or not secrets.compare_digest(expected, token)
    ):
        raise HTTPException(status_code=403, detail="Invalid CSRF token.")


def header_csrf(request: Request):
    verify_csrf(request, request.headers.get("x-csrf-token"))


def flash(request: Request, message, kind="info"):
    items = request.session.get("flash", [])
    items.append({"kind": kind, "message": message})
    request.session["flash"] = items


def render(request: Request, template, user=None, **context):
    context.update(
        user=user,
        csrf=csrf_token(request),
        flashes=request.session.pop("flash", []),
        path=request.url.path
    )
    return templates.TemplateResponse(request, template, context)


def redirect(url):
    return RedirectResponse(url, status_code=303)


# --------------------------------------------------
# AUTH ROUTES
# --------------------------------------------------

@app.get("/", include_in_schema=False)
def root(request: Request):
    user = get_session_user(request)

    if not user:
        return redirect("/login")

    return redirect("/admin" if user["role"] == "admin" else "/dashboard")


@app.get("/login")
def login_page(request: Request):
    if get_session_user(request):
        return redirect("/")

    return render(request, "auth.html", mode="login")


@app.post("/login")
def login_submit(
    request: Request,
    email: str = Form(""),
    password: str = Form(""),
    csrf_token_field: str = Form("", alias="csrf_token")
):
    verify_csrf(request, csrf_token_field)

    if not email.strip() or not password:
        flash(request, "Please enter your email and password.", "warning")
        return redirect("/login")

    user = login_user(email, password)

    if not user:
        flash(request, "Invalid email or password.", "error")
        return redirect("/login")

    request.session.clear()
    request.session["user_id"] = user["id"]

    return redirect("/")


@app.get("/register")
def register_page(request: Request):
    if get_session_user(request):
        return redirect("/")

    return render(request, "auth.html", mode="register")


@app.post("/register")
def register_submit(
    request: Request,
    name: str = Form(""),
    email: str = Form(""),
    department: str = Form(""),
    password: str = Form(""),
    confirm_password: str = Form(""),
    csrf_token_field: str = Form("", alias="csrf_token")
):
    verify_csrf(request, csrf_token_field)

    if password != confirm_password:
        flash(request, "Passwords do not match.", "error")
        return redirect("/register")

    if email.strip().lower() == ADMIN_EMAIL.strip().lower():
        flash(request, "This email is reserved for administration.", "error")
        return redirect("/register")

    success, message = register_user(name, email, department, password)

    if success:
        flash(request, message, "success")
        return redirect("/login")

    flash(request, message, "error")
    return redirect("/register")


@app.post("/logout")
def logout(
    request: Request,
    csrf_token_field: str = Form("", alias="csrf_token")
):
    verify_csrf(request, csrf_token_field)
    request.session.clear()
    return redirect("/login")


# --------------------------------------------------
# STUDENT PAGES
# --------------------------------------------------

@app.get("/dashboard")
def dashboard(request: Request):
    user = student_required(request)

    try:
        upload_count = get_upload_count(user["id"])
    except Exception:
        upload_count = 0

    try:
        conversation_count = len(get_user_conversations(user["id"]))
    except Exception:
        conversation_count = 0

    return render(
        request, "dashboard.html", user,
        upload_count=upload_count,
        conversation_count=conversation_count
    )


def collect_uploads(files):
    """Adapt web uploads to the interface upload_service expects."""

    class WebUpload:
        def __init__(self, name, data):
            self.name = name
            self._data = data

        def getvalue(self):
            return self._data

    uploads = []

    for item in files or []:
        if not item.filename:
            continue

        uploads.append(
            WebUpload(item.filename, item.file.read(MAX_FILE_SIZE + 1))
        )

    return uploads


def process_upload(user_id, files):
    """Same checks the Streamlit pages performed before saving."""

    remaining = max(0, 5 - get_upload_count(user_id))
    uploads = collect_uploads(files)

    if remaining <= 0:
        return False, [
            "You have reached the maximum limit of 5 uploaded files."
        ]

    if not uploads:
        return False, ["Please select at least one file."]

    if len(uploads) > remaining:
        return False, [f"You can upload only {remaining} more file(s)."]

    return save_student_uploads(user_id, uploads)


def message_kind(message):
    return "success" if "Uploaded successfully" in message else "warning"


@app.get("/upload")
def upload_page(request: Request):
    user = student_required(request)

    count = get_upload_count(user["id"])

    return render(
        request, "upload.html", user,
        current_count=count,
        remaining=max(0, 5 - count),
        documents=get_user_documents(user["id"])
    )


@app.post("/upload")
def upload_submit(
    request: Request,
    files: List[UploadFile] = File(default=[]),
    csrf_token_field: str = Form("", alias="csrf_token")
):
    user = student_required(request)
    verify_csrf(request, csrf_token_field)

    try:
        _, messages = process_upload(user["id"], files)
    except Exception:
        logger.exception("Student upload failed.")
        messages = ["Upload failed. Please try again."]

    for message in messages:
        flash(request, message, message_kind(message))

    return redirect("/upload")


@app.post("/api/upload")
def upload_api(
    request: Request,
    files: List[UploadFile] = File(default=[])
):
    user = student_required(request, api=True)
    header_csrf(request)

    try:
        success, messages = process_upload(user["id"], files)
    except Exception:
        logger.exception("Student upload failed.")
        success, messages = False, ["Upload failed. Please try again."]

    return {
        "success": success,
        "messages": [
            {"kind": message_kind(m), "text": m} for m in messages
        ]
    }


@app.get("/chat")
def chat_page(request: Request, c: Optional[int] = None):
    user = student_required(request)

    messages = []

    if c is not None:
        try:
            messages = get_conversation_messages(c, user["id"])
        except (PermissionError, ValueError):
            flash(request, "Conversation not found.", "error")
            return redirect("/chat")

    return render(
        request, "chat.html", user,
        conversation_id=c,
        messages=messages
    )


class ChatBody(BaseModel):
    message: str
    conversation_id: Optional[int] = None


@app.post("/api/chat")
def chat_api(request: Request, body: ChatBody):
    user = student_required(request, api=True)
    header_csrf(request)

    prompt = body.message.strip()

    if not prompt:
        raise HTTPException(status_code=400, detail="Message is empty.")

    if len(prompt) > 4000:
        raise HTTPException(status_code=400, detail="Message is too long.")

    user_id = user["id"]

    try:
        conversation_id = body.conversation_id

        if conversation_id is None:
            conversation_id = create_conversation(user_id=user_id)

        save_message(
            conversation_id=conversation_id,
            user_id=user_id,
            role="user",
            content=prompt
        )

        try:
            result = generate_rag_answer(question=prompt, top_k=3)
            response = result["answer"]
            sources = result.get("sources", [])

        except Exception:
            logger.exception("RAG ERROR")
            response = (
                "Sorry, the answer could not be generated "
                "right now. Please try again later."
            )
            sources = []

        save_message(
            conversation_id=conversation_id,
            user_id=user_id,
            role="assistant",
            content=response,
            sources=sources
        )

        return {
            "conversation_id": conversation_id,
            "answer": response,
            "sources": sources
        }

    except PermissionError:
        raise HTTPException(status_code=403, detail="Access denied.")

    except Exception:
        logger.exception("CHAT ERROR")
        raise HTTPException(
            status_code=500,
            detail="Unable to save this conversation."
        )


@app.get("/history")
def history_page(request: Request):
    user = student_required(request)

    return render(
        request, "history.html", user,
        conversations=get_user_conversations(user["id"])
    )


@app.get("/profile")
def profile_page(request: Request):
    user = student_required(request)
    return render(request, "profile.html", user)


# --------------------------------------------------
# DOCUMENT VIEWER (replaces source_preview_service UI)
# --------------------------------------------------

def load_viewable_document(request: Request, document_id: int):
    any_user_required(request, api=True)

    document = get_approved_document(document_id)

    if not document:
        raise HTTPException(
            status_code=404,
            detail="This document is unavailable or not approved."
        )

    path = get_approved_file_path(document)

    if path is None:
        raise HTTPException(
            status_code=404,
            detail="Original document file could not be found."
        )

    return document, path


@app.get("/document/{document_id}/info")
def document_info(request: Request, document_id: int):
    document, path = load_viewable_document(request, document_id)

    extension = Path(document["original_name"]).suffix.lower()
    info = {"name": document["original_name"], "pages": 0}

    if extension == ".pdf":
        info["kind"] = "pdf"
        with pymupdf.open(str(path)) as pdf:
            info["pages"] = len(pdf)

    elif extension in (".png", ".jpg", ".jpeg"):
        info["kind"] = "image"

    elif extension == ".txt":
        info["kind"] = "text"

    else:
        info["kind"] = "other"

    return info


@app.get("/document/{document_id}/page/{page_number}.png")
def document_page(request: Request, document_id: int, page_number: int):
    document, path = load_viewable_document(request, document_id)

    with pymupdf.open(str(path)) as pdf:

        if not 1 <= page_number <= len(pdf):
            raise HTTPException(status_code=404, detail="Invalid page.")

        pixmap = pdf.load_page(page_number - 1).get_pixmap(
            matrix=pymupdf.Matrix(1.5, 1.5),
            alpha=False
        )

        png = pixmap.tobytes("png")

    return Response(content=png, media_type="image/png")


@app.get("/document/{document_id}/text")
def document_text(request: Request, document_id: int):
    document, path = load_viewable_document(request, document_id)

    try:
        content = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        content = path.read_text(encoding="cp1252")

    return {"text": content[:100000]}


@app.get("/document/{document_id}/file")
def document_file(
    request: Request,
    document_id: int,
    download: int = 0
):
    document, path = load_viewable_document(request, document_id)

    media_type = (
        mimetypes.guess_type(document["original_name"])[0]
        or "application/octet-stream"
    )

    if download:
        return FileResponse(
            path,
            media_type=media_type,
            filename=document["original_name"]
        )

    return FileResponse(path, media_type=media_type)


# --------------------------------------------------
# ADMIN PAGES
# --------------------------------------------------

def render_admin(request: Request, user, page, results=None):
    try:
        data = load_dashboard_data(user["id"])
    except Exception:
        logger.exception("Unable to load admin dashboard.")
        flash(request, "Unable to load dashboard information.", "error")
        data = load_empty_data()

    eligible = [
        d for d in data["approved"]
        if d["index_status"] in ("not_indexed", "failed")
    ]

    return render(
        request, "admin.html", user,
        page=page,
        data=data,
        eligible=eligible,
        results=results
    )


def load_empty_data():
    return {
        "pending": [], "approved": [], "rejected_count": 0,
        "indexed_count": 0, "processing_count": 0, "failed_count": 0
    }


@app.get("/admin")
def admin_overview(request: Request):
    return render_admin(request, admin_required(request), "overview")


@app.get("/admin/pending")
def admin_pending(request: Request):
    return render_admin(request, admin_required(request), "pending")


@app.get("/admin/approved")
def admin_approved(request: Request):
    return render_admin(request, admin_required(request), "approved")


@app.get("/admin/indexing")
def admin_indexing(request: Request):
    return render_admin(request, admin_required(request), "indexing")


@app.post("/admin/documents/{document_id}/{action}")
def admin_review(
    request: Request,
    document_id: int,
    action: Literal["approve", "reject"],
    csrf_token_field: str = Form("", alias="csrf_token")
):
    user = admin_required(request)
    verify_csrf(request, csrf_token_field)

    new_status = "approved" if action == "approve" else "rejected"

    try:
        success, message = update_document_status(
            user["id"], document_id, new_status
        )
    except Exception:
        logger.exception("Document review failed.")
        success, message = False, f"Unable to {action} this document."

    flash(request, message, "success" if success else "error")

    return redirect("/admin/pending")


@app.get("/admin/documents/{document_id}/download")
def admin_download(request: Request, document_id: int):
    user = admin_required(request)

    document = get_pending_document(user["id"], document_id)

    if not document:
        raise HTTPException(status_code=404, detail="Document not found.")

    try:
        path = get_safe_document_path(
            PENDING_DIR, document["user_id"], document["stored_name"]
        )
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Document path validation failed."
        )

    if not path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Uploaded file is missing."
        )

    return FileResponse(path, filename=document["original_name"])


@app.post("/admin/indexing/run")
def admin_run_indexing(
    request: Request,
    csrf_token_field: str = Form("", alias="csrf_token")
):
    user = admin_required(request)
    verify_csrf(request, csrf_token_field)

    try:
        results = index_all_approved_documents(user["id"])
    except Exception:
        logger.exception("Document indexing failed.")
        flash(request, "Document indexing failed. Please try again.", "error")
        return redirect("/admin/indexing")

    return render_admin(request, user, "indexing", results=results)


import logging
import os
import hashlib
import uuid
import mimetypes
import secrets
import smtplib
import time
import hmac
import re
import bcrypt
import ssl

from email.message import EmailMessage
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

# ==========================================
# ENVIRONMENT CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"

# Load project .env before importing modules
# that may read environment variables.
load_dotenv(dotenv_path=ENV_FILE, override=True)

import logging

from fastapi import FastAPI, Request, UploadFile, File, Form, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

from config import ADMIN_EMAIL, ADMIN_PASSWORD
from database.db import initialize_database, create_admin, get_connection
from auth.auth import login_user, register_user
from auth.authorization import get_user_by_id, require_admin
from chat.chat_history_service import (
    create_conversation, save_message,
    get_user_conversations, get_conversation_messages
)
from document_processing.upload_service import (
    get_upload_count, save_student_uploads, sanitize_filename,
    validate_file_content, ALLOWED_EXTENSIONS, MAX_FILE_SIZE
)
from document_processing.indexing_service import index_all_approved_documents
from llm.rag_service import generate_rag_answer
from admin.admin_dashboard import (
    get_pending_documents, get_approved_documents,
    get_rejected_count, update_document_status, get_safe_document_path,
    PENDING_DIR, APPROVED_DIR
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("university_companion")

templates = Jinja2Templates(
    directory=str(BASE_DIR / "frontend" / "templates")
)

app = FastAPI(
    title="University Companion API",
    version="1.0.0"
)

app.add_middleware(
    SessionMiddleware,
    secret_key=os.getenv(
        "SESSION_SECRET",
        "CHANGE_THIS_SESSION_SECRET_BEFORE_DEPLOYMENT"
    ),
    session_cookie="bdu_session",
    same_site="lax",
    https_only=os.getenv("COOKIE_HTTPS_ONLY", "false").lower() == "true",
    max_age=60 * 60 * 8,
)

app.mount(
    "/static",
    StaticFiles(directory=str(BASE_DIR / "frontend" / "static")),
    name="static"
)


# ==========================================
# STARTUP
# ==========================================

@app.on_event("startup")
def startup():
    initialize_database()

    if ADMIN_EMAIL and ADMIN_PASSWORD:
        create_admin(ADMIN_EMAIL, ADMIN_PASSWORD)
    else:
        logger.warning(
            "ADMIN_EMAIL / ADMIN_PASSWORD are not configured; "
            "admin bootstrap skipped."
        )

    logger.info("University Companion API started.")
    logger.info("Environment file loaded from: %s", ENV_FILE)
    logger.info("SMTP host configured: %s", os.getenv("SMTP_HOST", "smtp.gmail.com"))
    logger.info("SMTP port configured: %s", os.getenv("SMTP_PORT", "465"))
    logger.info(
        "SMTP username configured: %s",
        bool(os.getenv("SMTP_USERNAME", "").strip())
    )
    logger.info(
        "SMTP password configured: %s",
        bool(os.getenv("SMTP_PASSWORD", "").replace(" ", ""))
    )


# ==========================================
# USER HELPERS
# ==========================================

def current_user(request: Request):
    user_id = request.session.get("user_id")

    if not isinstance(user_id, int):
        return None

    user = get_user_by_id(user_id)

    if user is None:
        request.session.clear()
        return None

    return user


def require_user(request: Request):
    user = current_user(request)

    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Please log in."
        )

    return user


def require_student_user(request: Request):
    user = require_user(request)

    if user.get("role") != "student":
        raise HTTPException(
            status_code=403,
            detail="Student access required."
        )

    return user


def require_admin_user(request: Request):
    user = require_user(request)

    try:
        require_admin(user["id"])
    except PermissionError:
        raise HTTPException(
            status_code=403,
            detail="Administrator access required."
        )

    return user


def page(request: Request, template: str, **context):
    return templates.TemplateResponse(
        request=request,
        name=template,
        context={
            "request": request,
            "user": current_user(request),
            **context
        }
    )


# ==========================================
# GENERAL PAGE ROUTES
# ==========================================

@app.get("/", response_class=HTMLResponse)
def home(request: Request):
    user = current_user(request)

    if user:
        return RedirectResponse(
            "/admin" if user["role"] == "admin" else "/dashboard",
            status_code=303
        )

    return page(request, "login.html", page_title="Login")


@app.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    if current_user(request):
        return RedirectResponse("/dashboard", status_code=303)

    return page(request, "login.html", page_title="Login")


@app.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    if current_user(request):
        return RedirectResponse("/dashboard", status_code=303)

    return page(request, "register.html", page_title="Register")


@app.get("/dashboard", response_class=HTMLResponse)
def dashboard_page(request: Request):
    user = require_user(request)

    if user["role"] == "admin":
        return RedirectResponse("/admin", status_code=303)

    return page(
        request,
        "workspace.html",
        page_title="Dashboard",
        active_page="dashboard",
        view="dashboard"
    )


@app.get("/upload", response_class=HTMLResponse)
def upload_page(request: Request):
    require_student_user(request)

    return page(
        request,
        "workspace.html",
        page_title="Upload Documents",
        active_page="upload",
        view="upload"
    )


@app.get("/chat", response_class=HTMLResponse)
def chat_page(request: Request):
    require_student_user(request)

    return page(
        request,
        "workspace.html",
        page_title="Chat with AI",
        active_page="chat",
        view="chat"
    )


@app.get("/history", response_class=HTMLResponse)
def history_page(request: Request):
    require_student_user(request)

    return page(
        request,
        "workspace.html",
        page_title="Chat History",
        active_page="history",
        view="history"
    )


@app.get("/profile", response_class=HTMLResponse)
def profile_page(request: Request):
    require_user(request)

    return page(
        request,
        "workspace.html",
        page_title="My Profile",
        active_page="profile",
        view="profile"
    )


@app.get("/admin", response_class=HTMLResponse)
def admin_page(request: Request):
    require_admin_user(request)

    return page(
        request,
        "workspace.html",
        page_title="Admin Dashboard",
        active_page="overview",
        view="admin"
    )


# ==========================================
# AUTHENTICATION API
# ==========================================

@app.get("/api/me")
def api_me(request: Request):
    user = require_user(request)
    return {"user": user}


@app.post("/api/auth/login")
def api_login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...)
):
    user = login_user(email, password)

    if not user:
        raise HTTPException(
            status_code=401,
            detail="Invalid email or password."
        )

    request.session.clear()
    request.session["user_id"] = user["id"]

    return {
        "success": True,
        "redirect": "/admin" if user["role"] == "admin" else "/chat"
    }


@app.post("/api/auth/register")
def api_register(
    name: str = Form(...),
    email: str = Form(...),
    department: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...)
):
    if password != confirm_password:
        raise HTTPException(
            status_code=400,
            detail="Passwords do not match."
        )

    if ADMIN_EMAIL and email.strip().lower() == ADMIN_EMAIL.strip().lower():
        raise HTTPException(
            status_code=400,
            detail="This email is reserved for administration."
        )

    success, message = register_user(
        name,
        email,
        department,
        password
    )

    if not success:
        raise HTTPException(
            status_code=400,
            detail=message
        )

    return {
        "success": True,
        "message": message,
        "redirect": "/login"
    }


@app.post("/api/auth/logout")
def api_logout(request: Request):
    request.session.clear()

    return {
        "success": True,
        "redirect": "/login"
    }


# ==========================================
# FORGOT PASSWORD - EMAIL OTP
# ==========================================

def send_password_reset_otp(email: str, otp: str):
    """
    Send password reset OTP using Gmail SMTP.

    Port 465: SMTP over SSL.
    Other ports: SMTP with optional STARTTLS.
    """

    smtp_host = os.getenv(
        "SMTP_HOST",
        "smtp.gmail.com"
    ).strip()

    smtp_port = int(
        os.getenv("SMTP_PORT", "465").strip()
    )

    smtp_username = os.getenv(
        "SMTP_USERNAME",
        ""
    ).strip()

    smtp_password = os.getenv(
        "SMTP_PASSWORD",
        ""
    ).replace(" ", "").strip()

    smtp_sender = os.getenv(
        "SMTP_FROM",
        smtp_username
    ).strip()

    smtp_use_tls = (
        os.getenv("SMTP_USE_TLS", "false").strip().lower() == "true"
    )

    if not all([
        smtp_host,
        smtp_username,
        smtp_password,
        smtp_sender
    ]):
        raise RuntimeError(
            "SMTP configuration is incomplete. "
            "Check SMTP_HOST, SMTP_USERNAME, SMTP_PASSWORD and SMTP_FROM."
        )

    if smtp_port not in (465, 587, 25, 2525):
        logger.warning(
            "Using non-standard SMTP port: %s",
            smtp_port
        )

    logger.info(
        "Starting password reset email delivery. "
        "Host=%s Port=%s Username=%s PasswordConfigured=%s",
        smtp_host,
        smtp_port,
        smtp_username,
        bool(smtp_password)
    )

    message = EmailMessage()

    message["Subject"] = (
        "University Companion - Password Reset OTP"
    )

    message["From"] = smtp_sender
    message["To"] = email

    message.set_content(f"""
Hello,

We received a request to reset your University Companion password.

Your OTP is: {otp}

This OTP expires in 10 minutes.

If you did not request this password reset, please ignore this email.

University Companion
Bharathidasan University
""")

    try:
        if smtp_port == 465:

            ssl_context = ssl.create_default_context()

            with smtplib.SMTP_SSL(
                host=smtp_host,
                port=smtp_port,
                timeout=30,
                context=ssl_context
            ) as server:

                server.ehlo()

                server.login(
                    smtp_username,
                    smtp_password
                )

                server.send_message(message)

        else:

            with smtplib.SMTP(
                host=smtp_host,
                port=smtp_port,
                timeout=30
            ) as server:

                server.ehlo()

                if smtp_use_tls or smtp_port == 587:
                    server.starttls(
                        context=ssl.create_default_context()
                    )
                    server.ehlo()

                server.login(
                    smtp_username,
                    smtp_password
                )

                server.send_message(message)

        logger.info(
            "Password reset email sent successfully to %s",
            email
        )

    except smtplib.SMTPAuthenticationError:
        logger.exception(
            "Gmail SMTP authentication failed. "
            "Check the Gmail username and App Password."
        )
        raise

    except smtplib.SMTPServerDisconnected:
        logger.exception(
            "Gmail SMTP server disconnected during email delivery."
        )
        raise

    except Exception:
        logger.exception(
            "SMTP password reset email failed."
        )
        raise


@app.get("/forgot-password", response_class=HTMLResponse)
def forgot_password_page(request: Request):

    if current_user(request):
        return RedirectResponse(
            "/dashboard",
            status_code=303
        )

    return page(
        request,
        "forgot_password.html",
        page_title="Forgot Password",
        otp_stage=False,
        message=None,
        email=""
    )


@app.post(
    "/forgot-password/send-otp",
    response_class=HTMLResponse
)
def send_reset_otp(
    request: Request,
    email: str = Form(...)
):

    if current_user(request):
        return RedirectResponse(
            "/dashboard",
            status_code=303
        )

    email = email.strip().lower()

    if len(email) > 254 or not re.fullmatch(
        r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$",
        email
    ):

        return page(
            request,
            "forgot_password.html",
            page_title="Forgot Password",
            otp_stage=False,
            message="Enter a valid email address.",
            email=email
        )

    with get_connection() as conn:
        user = conn.execute(
            "SELECT email FROM users WHERE email=?",
            (email,)
        ).fetchone()

    # Keep public response identical whether
    # the account exists or not.

    if user:

        otp = f"{secrets.randbelow(1000000):06d}"

        otp_hash = hashlib.sha256(
            otp.encode()
        ).hexdigest()

        expires_at = int(time.time()) + 600

        try:

            with get_connection() as conn:
                conn.execute("""
                    INSERT INTO password_reset_otps
                        (email, otp_hash, expires_at, attempts)
                    VALUES (?, ?, ?, 0)

                    ON CONFLICT(email) DO UPDATE SET
                        otp_hash=excluded.otp_hash,
                        expires_at=excluded.expires_at,
                        attempts=0,
                        created_at=CURRENT_TIMESTAMP
                """, (
                    email,
                    otp_hash,
                    expires_at
                ))

            send_password_reset_otp(
                email,
                otp
            )

        except Exception:

            logger.exception(
                "Password reset email could not be sent."
            )

            try:
                with get_connection() as conn:
                    conn.execute(
                        """
                        DELETE FROM password_reset_otps
                        WHERE email=?
                        """,
                        (email,)
                    )

            except Exception:
                logger.exception(
                    "Could not remove failed password reset OTP."
                )

            return page(
                request,
                "forgot_password.html",
                page_title="Forgot Password",
                otp_stage=False,
                message=(
                    "Unable to send the OTP right now. "
                    "Please try again later."
                ),
                email=email
            )

    return page(
        request,
        "forgot_password.html",
        page_title="Verify OTP",
        otp_stage=True,
        message=(
            "If this email is registered, an OTP has been sent. "
            "Check your inbox."
        ),
        email=email
    )


@app.post(
    "/forgot-password/reset",
    response_class=HTMLResponse
)
def reset_password(
    request: Request,
    email: str = Form(...),
    otp: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...)
):

    if current_user(request):
        return RedirectResponse(
            "/dashboard",
            status_code=303
        )

    email = email.strip().lower()
    otp = otp.strip()

    def reset_error(message):
        return page(
            request,
            "forgot_password.html",
            page_title="Reset Password",
            otp_stage=True,
            message=message,
            email=email
        )

    if not re.fullmatch(r"\d{6}", otp):
        return reset_error(
            "Enter the valid 6-digit OTP."
        )

    if new_password != confirm_password:
        return reset_error(
            "Passwords do not match."
        )

    if len(new_password) < 8:
        return reset_error(
            "Password must contain at least 8 characters."
        )

    if len(new_password.encode("utf-8")) > 72:
        return reset_error(
            "Password exceeds the allowed length."
        )

    with get_connection() as conn:

        record = conn.execute("""
            SELECT otp_hash, expires_at, attempts
            FROM password_reset_otps
            WHERE email=?
        """, (email,)).fetchone()

        if not record:
            return reset_error(
                "Invalid or expired OTP. Request a new OTP."
            )

        if record["expires_at"] < int(time.time()):

            conn.execute(
                """
                DELETE FROM password_reset_otps
                WHERE email=?
                """,
                (email,)
            )

            return reset_error(
                "OTP expired. Request a new OTP."
            )

        if record["attempts"] >= 5:

            conn.execute(
                """
                DELETE FROM password_reset_otps
                WHERE email=?
                """,
                (email,)
            )

            return reset_error(
                "Too many attempts. Request a new OTP."
            )

        submitted_hash = hashlib.sha256(
            otp.encode()
        ).hexdigest()

        if not hmac.compare_digest(
            submitted_hash,
            record["otp_hash"]
        ):

            conn.execute("""
                UPDATE password_reset_otps
                SET attempts=attempts+1
                WHERE email=?
            """, (email,))

            return reset_error(
                "Incorrect OTP. Please try again."
            )

        hashed_password = bcrypt.hashpw(
            new_password.encode("utf-8"),
            bcrypt.gensalt()
        ).decode("utf-8")

        conn.execute("""
            UPDATE users
            SET password_hash=?
            WHERE email=?
        """, (
            hashed_password,
            email
        ))

        conn.execute(
            """
            DELETE FROM password_reset_otps
            WHERE email=?
            """,
            (email,)
        )

    return RedirectResponse(
        "/login?password_reset=success",
        status_code=303
    )


# ==========================================
# STUDENT API
# ==========================================

@app.get("/api/student/summary")
def student_summary(request: Request):

    user = require_student_user(request)

    count = get_upload_count(user["id"])

    conversations = get_user_conversations(
        user["id"]
    )

    with get_connection() as conn:

        pending = conn.execute(
            """
            SELECT COUNT(*)
            FROM documents
            WHERE user_id=? AND status='pending'
            """,
            (user["id"],)
        ).fetchone()[0]

        approved = conn.execute(
            """
            SELECT COUNT(*)
            FROM documents
            WHERE user_id=? AND status='approved'
            """,
            (user["id"],)
        ).fetchone()[0]

    return {
        "upload_count": count,
        "remaining_uploads": max(0, 5 - count),
        "pending": pending,
        "approved": approved,
        "conversation_count": len(conversations)
    }


class UploadPayload:
    """Adapts FastAPI-uploaded bytes to the existing upload service interface."""

    def __init__(self, name: str, content: bytes):
        self.name = name
        self._content = content

    def getvalue(self):
        return self._content


@app.post("/api/student/uploads")
async def student_uploads(
    request: Request,
    files: list[UploadFile] = File(...)
):

    user = require_student_user(request)

    if not files:
        raise HTTPException(
            status_code=400,
            detail="Select at least one file."
        )

    current_count = get_upload_count(user["id"])

    remaining = max(
        0,
        5 - current_count
    )

    if remaining == 0:
        raise HTTPException(
            status_code=400,
            detail="Maximum five uploaded files reached."
        )

    if len(files) > remaining:
        raise HTTPException(
            status_code=400,
            detail=f"You can upload only {remaining} more file(s)."
        )

    payloads = []

    for file in files:

        content = await file.read()

        payloads.append(
            UploadPayload(
                file.filename or "",
                content
            )
        )

    success, messages = save_student_uploads(
        user["id"],
        payloads
    )

    return {
        "success": success,
        "messages": messages,
        "upload_count": get_upload_count(user["id"])
    }


@app.get("/api/student/conversations")
def student_conversations(request: Request):

    user = require_student_user(request)

    return {
        "conversations": get_user_conversations(
            user["id"]
        )
    }


@app.get("/api/student/conversations/{conversation_id}")
def student_conversation(
    request: Request,
    conversation_id: int
):

    user = require_student_user(request)

    try:
        messages = get_conversation_messages(
            conversation_id,
            user["id"]
        )

    except PermissionError:
        raise HTTPException(
            status_code=403,
            detail="Conversation access denied."
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )

    return {"messages": messages}


@app.post("/api/student/chat")
def student_chat(
    request: Request,
    question: str = Form(...),
    conversation_id: Optional[int] = Form(None)
):

    user = require_student_user(request)

    question = question.strip()

    if not question:
        raise HTTPException(
            status_code=400,
            detail="Enter a question."
        )

    if len(question) > 10000:
        raise HTTPException(
            status_code=400,
            detail="Question is too long."
        )

    try:

        if conversation_id is None:
            conversation_id = create_conversation(
                user["id"]
            )

        save_message(
            conversation_id,
            user["id"],
            "user",
            question
        )

        result = generate_rag_answer(
            question=question,
            top_k=3
        )

        answer = result.get(
            "answer",
            "Sorry, an answer could not be generated."
        )

        sources = result.get("sources", [])

        save_message(
            conversation_id,
            user["id"],
            "assistant",
            answer,
            sources
        )

        return {
            "conversation_id": conversation_id,
            "answer": answer,
            "sources": sources,
            "success": result.get("success", True)
        }

    except PermissionError:
        raise HTTPException(
            status_code=403,
            detail="Conversation access denied."
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc)
        )

    except Exception:
        logger.exception(
            "Chat request failed."
        )

        raise HTTPException(
            status_code=500,
            detail="Unable to process this question right now."
        )


@app.get("/api/student/source/{document_id}")
def student_source(
    request: Request,
    document_id: int
):

    require_student_user(request)

    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id, user_id, original_name, stored_name,
                   file_type, status
            FROM documents
            WHERE id=? AND status='approved'
            """,
            (document_id,)
        ).fetchone()

    document = dict(row) if row else None

    if not document:
        raise HTTPException(
            status_code=404,
            detail="Approved document not found."
        )

    try:
        path = get_safe_document_path(
            APPROVED_DIR,
            document["user_id"],
            document["stored_name"]
        )

    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid document path."
        )

    if not path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Document file is missing."
        )

    media_type = (
        mimetypes.guess_type(document["original_name"])[0]
        or "application/octet-stream"
    )

    return FileResponse(
        path,
        filename=document["original_name"],
        media_type=media_type,
        content_disposition_type="inline"
    )


# ==========================================
# ADMIN API
# ==========================================

@app.get("/api/admin/summary")
def admin_summary(request: Request):

    user = require_admin_user(request)

    pending = get_pending_documents(user["id"])
    approved = [dict(document) for document in get_approved_documents(user["id"])]

    # Include the student profile department and original upload timestamp
    # in the admin uploads table payload (the helper's approved query
    # historically omitted these two fields).
    for document in approved:
        document_id = document["id"]
        with get_connection() as conn:
            details = conn.execute(
                """SELECT d.uploaded_at, u.department
                   FROM documents d
                   JOIN users u ON u.id = d.user_id
                   WHERE d.id = ?""",
                (document_id,)
            ).fetchone()
        if details:
            document["uploaded_at"] = details["uploaded_at"]
            document["department"] = details["department"]

    rejected = get_rejected_count(user["id"])

    indexed = sum(
        1 for d in approved
        if d["index_status"] == "indexed"
    )

    processing = sum(
        1 for d in approved
        if d["index_status"] == "processing"
    )

    failed = sum(
        1 for d in approved
        if d["index_status"] == "failed"
    )

    return {
        "pending": [dict(d) for d in pending],
        "approved": approved,
        "pending_count": len(pending),
        "approved_count": len(approved),
        "rejected_count": rejected,
        "indexed_count": indexed,
        "processing_count": processing,
        "failed_count": failed
    }


@app.post("/api/admin/documents/{document_id}/review")
def admin_review(
    request: Request,
    document_id: int,
    status: str = Form(...)
):

    user = require_admin_user(request)

    if status not in ("approved", "rejected"):
        raise HTTPException(
            status_code=400,
            detail="Invalid review status."
        )

    success, message = update_document_status(
        user["id"],
        document_id,
        status
    )

    if not success:
        raise HTTPException(
            status_code=400,
            detail=message
        )

    return {
        "success": True,
        "message": message
    }


@app.get("/api/admin/documents/{document_id}/download")
def admin_download(
    request: Request,
    document_id: int
):

    require_admin_user(request)

    with get_connection() as conn:
        doc = conn.execute(
            """
            SELECT id, user_id, original_name, stored_name
            FROM documents
            WHERE id=? AND status='pending'
            """,
            (document_id,)
        ).fetchone()

    if not doc:
        raise HTTPException(
            status_code=404,
            detail="Pending document not found."
        )

    try:
        path = get_safe_document_path(
            PENDING_DIR,
            doc["user_id"],
            doc["stored_name"]
        )

    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid document path."
        )

    if not path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Document file is missing."
        )

    return FileResponse(
        path,
        filename=doc["original_name"],
        media_type="application/octet-stream"
    )


# ==========================================
# ADMIN DOCUMENT STORAGE AND VIEW API
# ==========================================

def get_admin_document_record(document_id: int):
    """Fetch a student document record for admin operations."""

    with get_connection() as conn:
        doc = conn.execute(
            """
            SELECT id, user_id, original_name, stored_name, status
            FROM documents
            WHERE id = ?
            """,
            (document_id,)
        ).fetchone()

    return dict(doc) if doc else None


def get_admin_document_file_path(doc: dict) -> Path:
    """
    Resolve the document from this FastAPI project's uploads folder.

    This avoids relying on a potentially outdated APPROVED_DIR or
    PENDING_DIR imported from another project location.
    """

    if doc["status"] not in ("pending", "approved"):
        raise HTTPException(
            status_code=404,
            detail="Document is not available for viewing."
        )

    stored_name = str(doc["stored_name"])
    user_id = str(doc["user_id"])

    # Prevent directory traversal or unexpected stored filenames.
    if (
        not stored_name
        or Path(stored_name).name != stored_name
        or stored_name in (".", "..")
        or not user_id.isdigit()
    ):
        raise HTTPException(
            status_code=400,
            detail="Invalid document storage information."
        )

    storage_root = (
        BASE_DIR / "uploads" / doc["status"]
    ).resolve()

    file_path = (
        storage_root / user_id / stored_name
    ).resolve()

    try:
        file_path.relative_to(storage_root)
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail="Invalid document path."
        )

    return file_path


@app.get("/api/admin/documents/{document_id}/storage-check")
def admin_storage_check(
    request: Request,
    document_id: int
):
    require_admin_user(request)

    doc = get_admin_document_record(document_id)

    if not doc:
        return {"found": False}

    pending_path = (
        BASE_DIR / "uploads" / "pending"
        / str(doc["user_id"]) / doc["stored_name"]
    )

    approved_path = (
        BASE_DIR / "uploads" / "approved"
        / str(doc["user_id"]) / doc["stored_name"]
    )

    return {
        "found": True,
        "document": doc,
        "pending_file_exists": pending_path.is_file(),
        "approved_file_exists": approved_path.is_file(),
        "pending_path": str(pending_path),
        "approved_path": str(approved_path)
    }


@app.get("/api/admin/missing-files")
def admin_missing_files(request: Request):
    require_admin_user(request)

    missing = []

    with get_connection() as conn:
        docs = conn.execute(
            """
            SELECT id, user_id, original_name,
                   stored_name, status
            FROM documents
            WHERE status IN ('pending', 'approved')
            """
        ).fetchall()

    for row in docs:
        doc = dict(row)

        try:
            path = get_admin_document_file_path(doc)
        except HTTPException:
            missing.append({
                "id": doc["id"],
                "filename": doc["original_name"],
                "status": doc["status"],
                "reason": "Invalid document path"
            })
            continue

        if not path.is_file():
            missing.append({
                "id": doc["id"],
                "filename": doc["original_name"],
                "stored_name": doc["stored_name"],
                "status": doc["status"]
            })

    return {
        "missing_count": len(missing),
        "missing_documents": missing
    }


@app.get("/api/admin/documents/{document_id}/view-check")
def admin_view_check(
    request: Request,
    document_id: int
):
    require_admin_user(request)

    doc = get_admin_document_record(document_id)

    if not doc:
        return {
            "found": False,
            "reason": "Database record not found"
        }

    try:
        path = get_admin_document_file_path(doc)
    except HTTPException as exc:
        return {
            "found": True,
            "status": doc["status"],
            "file_exists": False,
            "reason": exc.detail
        }

    return {
        "found": True,
        "status": doc["status"],
        "file_exists": path.is_file(),
        "filename": doc["original_name"],
        "resolved_path": str(path)
    }


@app.get("/api/admin/documents/{document_id}/view")
def admin_view_document(
    request: Request,
    document_id: int
):
    """Open an approved or pending student document inline."""

    require_admin_user(request)

    doc = get_admin_document_record(document_id)

    if not doc or doc["status"] not in ("pending", "approved"):
        raise HTTPException(
            status_code=404,
            detail="Student document not found."
        )

    path = get_admin_document_file_path(doc)

    if not path.is_file():
        logger.error(
            "Admin document file missing. ID=%s Path=%s",
            document_id,
            path
        )
        raise HTTPException(
            status_code=404,
            detail="Document file is missing."
        )

    media_type = (
        mimetypes.guess_type(doc["original_name"])[0]
        or "application/octet-stream"
    )

    return FileResponse(
        path=str(path),
        filename=doc["original_name"],
        media_type=media_type,
        content_disposition_type="inline"
    )

@app.post("/api/admin/uploads")
async def admin_official_uploads(
    request: Request,
    files: list[UploadFile] = File(...)
):

    """Store administrator-provided official resources directly as approved."""

    user = require_admin_user(request)

    if not files:
        raise HTTPException(
            status_code=400,
            detail="Select at least one file."
        )

    from document_processing.upload_service import (
        BASE_DIR as UPLOAD_BASE_DIR
    )

    approved_root = (
        UPLOAD_BASE_DIR / "uploads" / "approved"
    )

    messages = []
    saved = 0

    for uploaded in files:

        original_name = sanitize_filename(
            uploaded.filename or ""
        )

        if not original_name:
            messages.append(
                "Upload rejected: invalid filename."
            )
            continue

        extension = Path(original_name).suffix.lower()

        if extension not in ALLOWED_EXTENSIONS:
            messages.append(
                f"{original_name}: unsupported file type."
            )
            continue

        content = await uploaded.read()

        if not content:
            messages.append(
                f"{original_name}: empty file."
            )
            continue

        if len(content) > MAX_FILE_SIZE:
            messages.append(
                f"{original_name}: maximum file size is 10 MB."
            )
            continue

        valid, reason = validate_file_content(
            extension,
            content
        )

        if not valid:
            messages.append(
                f"{original_name}: {reason}"
            )
            continue

        digest = hashlib.sha256(content).hexdigest()

        stored_name = (
            f"{uuid.uuid4().hex}{extension}"
        )

        target_dir = approved_root / str(user["id"])
        target = target_dir / stored_name

        try:
            with get_connection() as conn:

                conn.execute("BEGIN IMMEDIATE")

                duplicate = conn.execute(
                    """
                    SELECT id
                    FROM documents
                    WHERE file_hash=?
                    """,
                    (digest,)
                ).fetchone()

                if duplicate:
                    messages.append(
                        f"{original_name}: duplicate file detected."
                    )
                    continue

                target_dir.mkdir(
                    parents=True,
                    exist_ok=True
                )

                target.write_bytes(content)

                try:
                    conn.execute("""
                        INSERT INTO documents (
                            user_id,
                            original_name,
                            stored_name,
                            file_hash,
                            file_type,
                            file_size,
                            status,
                            index_status
                        )
                        VALUES (?, ?, ?, ?, ?, ?, 'approved', 'not_indexed')
                    """, (
                        user["id"],
                        original_name,
                        stored_name,
                        digest,
                        extension,
                        len(content)
                    ))

                    conn.commit()

                    saved += 1

                    messages.append(
                        f"{original_name}: uploaded as an official approved resource."
                    )

                except Exception:
                    if target.exists():
                        target.unlink()
                    raise

        except Exception:
            logger.exception(
                "Administrator upload failed."
            )

            messages.append(
                f"{original_name}: upload failed due to a server error."
            )

    return {
        "success": saved > 0,
        "messages": messages
    }


@app.post("/api/admin/index")
def admin_index(request: Request):

    user = require_admin_user(request)

    results = index_all_approved_documents(
        user["id"]
    )

    return {"results": results}


# ==========================================
# HEALTH CHECK
# ==========================================

@app.get("/health")
def health():
    return {"status": "ok"}

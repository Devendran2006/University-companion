
import sqlite3
import bcrypt
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

DATABASE_PATH = (
    Path(r"C:\University_Companion_BDU")
    / "database"
    / "users.db"
)


def get_connection():
    """Create and return SQLite database connection."""

    DATABASE_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    connection = sqlite3.connect(DATABASE_PATH)

    connection.row_factory = sqlite3.Row

    connection.execute("PRAGMA foreign_keys = ON")

    return connection


def initialize_database():
    """Create and update all application database tables."""

    connection = get_connection()

    try:

        # ------------------------------------------
        # USERS TABLE
        # ------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                department TEXT NOT NULL,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'student',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # ------------------------------------------
        # DOCUMENTS TABLE
        # ------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                original_name TEXT NOT NULL,
                stored_name TEXT NOT NULL,
                file_hash TEXT NOT NULL UNIQUE,
                file_type TEXT NOT NULL,
                file_size INTEGER NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                uploaded_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id)
            )
        """)

        # Check existing document columns
        document_columns = [
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(documents)"
            ).fetchall()
        ]

        if "index_status" not in document_columns:

            connection.execute("""
                ALTER TABLE documents
                ADD COLUMN index_status
                TEXT NOT NULL DEFAULT 'not_indexed'
            """)

        if "indexed_at" not in document_columns:

            connection.execute("""
                ALTER TABLE documents
                ADD COLUMN indexed_at TIMESTAMP
            """)

        if "index_error" not in document_columns:

            connection.execute("""
                ALTER TABLE documents
                ADD COLUMN index_error TEXT
            """)

        # ------------------------------------------
        # CONVERSATIONS TABLE
        # ------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                title TEXT NOT NULL DEFAULT 'New Chat',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (user_id)
                REFERENCES users(id)
                ON DELETE CASCADE
            )
        """)

        # ------------------------------------------
        # MESSAGES TABLE
        # ------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                conversation_id INTEGER NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                sources_json TEXT NOT NULL DEFAULT '[]',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (conversation_id)
                REFERENCES conversations(id)
                ON DELETE CASCADE
            )
        """)

        # ------------------------------------------
        # PASSWORD RESET OTP TABLE
        # ------------------------------------------

        connection.execute("""
            CREATE TABLE IF NOT EXISTS password_reset_otps (
                email TEXT PRIMARY KEY,
                otp_hash TEXT NOT NULL,
                expires_at INTEGER NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

                FOREIGN KEY (email)
                REFERENCES users(email)
                ON DELETE CASCADE
            )
        """)

        # ------------------------------------------
        # DATABASE INDEXES
        # ------------------------------------------

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_conversations_user
            ON conversations(user_id, updated_at)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS
            idx_messages_conversation
            ON messages(conversation_id, created_at)
        """)

        connection.commit()

    except Exception:

        connection.rollback()

        raise

    finally:

        connection.close()


def create_admin(email, password):
    """Create admin account if it does not already exist."""

    if not isinstance(email, str) or not isinstance(password, str):
        raise ValueError("Invalid admin credentials.")

    email = email.strip().lower()

    if not email or not password:
        raise ValueError("Admin email and password are required.")

    if len(password.encode("utf-8")) > 72:
        raise ValueError("Admin password exceeds bcrypt's 72-byte limit.")

    connection = get_connection()

    try:

        # Verify the expected password column exists
        columns = [
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(users)"
            ).fetchall()
        ]

        if "password_hash" not in columns:
            raise RuntimeError(
                "Database schema mismatch: password_hash column missing."
            )

        # Check whether admin already exists
        existing_admin = connection.execute(
            """
            SELECT id
            FROM users
            WHERE email = ?
            """,
            (email,)
        ).fetchone()

        if existing_admin:
            return

        # Hash admin password
        hashed_password = bcrypt.hashpw(
            password.encode("utf-8"),
            bcrypt.gensalt()
        ).decode("utf-8")

        # Create trusted admin account
        connection.execute("""
            INSERT INTO users (
                name,
                email,
                department,
                password_hash,
                role
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            "BDU Administrator",
            email,
            "Administration",
            hashed_password,
            "admin"
        ))

        connection.commit()

    except Exception:

        connection.rollback()

        raise

    finally:

        connection.close()

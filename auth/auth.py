
import re
import sqlite3
import bcrypt

from database.db import get_connection


def validate_email(email):
    if not isinstance(email, str):
        return False

    email = email.strip()

    if len(email) > 254:
        return False

    pattern = r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"

    return bool(re.fullmatch(pattern, email))


def register_user(name, email, department, password):

    if not all(isinstance(value, str) for value in [
        name, email, department, password
    ]):
        return False, "Invalid input."

    name = name.strip()
    email = email.strip().lower()
    department = department.strip()

    if not name or not email or not department or not password:
        return False, "All fields are required."

    if len(name) > 100 or len(department) > 100:
        return False, "Name or department is too long."

    if not validate_email(email):
        return False, "Please enter a valid email address."

    if len(password) < 8:
        return False, "Password must contain at least 8 characters."

    if len(password.encode("utf-8")) > 72:
        return False, "Password is too long."

    hashed_password = bcrypt.hashpw(
        password.encode("utf-8"),
        bcrypt.gensalt()
    ).decode("utf-8")

    try:
        with get_connection() as conn:

            conn.execute("""
                INSERT INTO users
                (name, email, department, password_hash, role)
                VALUES (?, ?, ?, ?, 'student')
            """, (
                name,
                email,
                department,
                hashed_password
            ))

        return True, "Registration successful!"

    except sqlite3.IntegrityError:
        return False, "Email already registered."


def login_user(email, password):

    if not isinstance(email, str) or not isinstance(password, str):
        return None

    email = email.strip().lower()

    if not email or not password:
        return None

    if len(password.encode("utf-8")) > 72:
        return None

    if not validate_email(email):
        return None

    try:
        with get_connection() as conn:

            user = conn.execute("""
                SELECT id, name, email, department,
                       password_hash, role
                FROM users
                WHERE email = ?
            """, (email,)).fetchone()

        if not user:
            return None

        password_valid = bcrypt.checkpw(
            password.encode("utf-8"),
            user[4].encode("utf-8")
        )

        if not password_valid:
            return None

        return {
            "id": user[0],
            "name": user[1],
            "email": user[2],
            "department": user[3],
            "role": user[5]
        }

    except (sqlite3.Error, ValueError, TypeError):
        return None

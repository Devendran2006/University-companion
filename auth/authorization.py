
from database.db import get_connection


def get_user_by_id(user_id):

    if isinstance(user_id, bool) or not isinstance(user_id, int):
        return None

    if user_id <= 0:
        return None

    try:
        with get_connection() as conn:

            user = conn.execute("""
                SELECT id, name, email, department, role
                FROM users
                WHERE id = ?
            """, (user_id,)).fetchone()

        if not user:
            return None

        return dict(user)

    except Exception:
        return None


def is_admin(user_id):

    user = get_user_by_id(user_id)

    if not user:
        return False

    return user["role"] == "admin"


def require_admin(user_id):

    if not is_admin(user_id):
        raise PermissionError(
            "Access denied. Admin permission required."
        )

    return True

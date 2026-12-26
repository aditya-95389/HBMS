from flask import g
from .db import get_db


def log_action(action, entity_type, entity_id, details, user_id=None):
    uid = user_id if user_id is not None else (g.user["id"] if getattr(g, "user", None) else None)
    db = get_db()
    db.execute(
        """INSERT INTO audit_logs (user_id, action, entity_type, entity_id, details)
           VALUES (?, ?, ?, ?, ?)""",
        (uid, action, entity_type, entity_id, details),
    )

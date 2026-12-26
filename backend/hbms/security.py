from functools import wraps
from flask import current_app, g, jsonify, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from .db import get_db


def _serializer():
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="hbms-api-auth")


def create_access_token(user_id, role):
    return _serializer().dumps({"uid": user_id, "role": role})


def load_token_user():
    g.user = None
    if request.method == "OPTIONS":
        return
    token = None
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
    elif request.args.get("token"):
        # Useful for direct CSV download links
        token = request.args.get("token").strip()

    if not token:
        return
    try:
        payload = _serializer().loads(token, max_age=current_app.config["TOKEN_MAX_AGE_SECONDS"])
    except (BadSignature, SignatureExpired):
        return
    if not isinstance(payload, dict):
        return
    uid = payload.get("uid")
    if isinstance(uid, bool) or not isinstance(uid, int):
        return

    user = get_db().execute(
        "SELECT id, username, full_name, role, is_active FROM users WHERE id = ?",
        (uid,),
    ).fetchone()
    if user and user["is_active"]:
        g.user = user


def auth_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if g.user is None:
            return jsonify({"error": "Authentication required."}), 401
        return view(*args, **kwargs)
    return wrapped


def roles_required(*allowed_roles):
    def decorator(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.user is None:
                return jsonify({"error": "Authentication required."}), 401
            if g.user["role"] not in allowed_roles:
                return jsonify({"error": "You do not have permission to perform this action."}), 403
            return view(*args, **kwargs)
        return wrapped
    return decorator

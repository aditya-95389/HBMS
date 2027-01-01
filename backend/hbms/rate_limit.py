"""Thread-safe in-memory sliding-window rate limiter (zero external dependencies)."""

import math
import threading
import time
from collections import deque
from flask import current_app, g, jsonify, request


class SlidingWindowRateLimiter:
    def __init__(self):
        self._lock = threading.Lock()
        self._buckets = {}
        self._last_prune = time.monotonic()

    def reset(self):
        with self._lock:
            self._buckets.clear()
            self._last_prune = time.monotonic()

    def check(self, key, limit, window_seconds):
        """Record a request if under limit.

        Returns (allowed, remaining, reset_epoch_seconds, retry_after_seconds).
        """
        now_mono = time.monotonic()
        now_wall = time.time()
        cutoff = now_mono - window_seconds

        with self._lock:
            # Periodic cleanup of idle buckets so memory stays bounded
            if now_mono - self._last_prune > max(window_seconds, 60):
                stale_keys = [k for k, dq in self._buckets.items() if not dq or dq[-1] <= cutoff]
                for k in stale_keys:
                    del self._buckets[k]
                self._last_prune = now_mono

            dq = self._buckets.get(key)
            if dq is None:
                dq = deque()
                self._buckets[key] = dq

            while dq and dq[0] <= cutoff:
                dq.popleft()

            if len(dq) >= limit:
                retry_after = max(1, math.ceil(dq[0] + window_seconds - now_mono))
                reset_at = int(now_wall + retry_after)
                return False, 0, reset_at, retry_after

            dq.append(now_mono)
            remaining = max(0, limit - len(dq))
            reset_at = int(now_wall + window_seconds)
            return True, remaining, reset_at, 0


def _client_ip():
    # Use direct remote_addr (safe default when not behind a trusted reverse proxy)
    return request.remote_addr or "unknown"


def _select_rule(app_config, path, method):
    window = max(1, int(app_config.get("RATE_LIMIT_WINDOW_SECONDS", 60)))
    auth_limit = max(1, int(app_config.get("RATE_LIMIT_AUTH_MAX", 10)))
    default_limit = max(1, int(app_config.get("RATE_LIMIT_DEFAULT_MAX", 120)))

    if method == "POST" and path in ("/api/auth/login", "/api/setup", "/api/auth/change-password"):
        return f"auth:{path}", auth_limit, window
    if method == "POST" and path.startswith("/api/admin/users/") and path.endswith("/reset-password"):
        return "auth:reset-password", auth_limit, window
    return "global", default_limit, window


def register_rate_limiter(app):
    limiter = SlidingWindowRateLimiter()
    app.extensions["rate_limiter"] = limiter

    @app.before_request
    def enforce_rate_limit():
        if not app.config.get("RATE_LIMIT_ENABLED", True):
            return None
        if request.method == "OPTIONS" or not request.path.startswith("/api/"):
            return None

        bucket_name, limit, window = _select_rule(app.config, request.path, request.method)
        key = f"{bucket_name}:{_client_ip()}"
        allowed, remaining, reset_at, retry_after = limiter.check(key, limit, window)

        g.rate_limit_headers = {
            "X-RateLimit-Limit": str(limit),
            "X-RateLimit-Remaining": str(remaining),
            "X-RateLimit-Reset": str(reset_at),
        }

        if not allowed:
            resp = jsonify({
                "error": f"Too many requests. Please try again in {retry_after} second(s).",
            })
            resp.status_code = 429
            resp.headers["Retry-After"] = str(retry_after)
            for k, v in g.rate_limit_headers.items():
                resp.headers[k] = v
            return resp
        return None

    @app.after_request
    def attach_rate_limit_headers(response):
        headers = getattr(g, "rate_limit_headers", None)
        if headers:
            for k, v in headers.items():
                response.headers[k] = v
        return response

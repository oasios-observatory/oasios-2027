"""Token authentication (env-only), role checks, rate limiting, and audit logging."""

from __future__ import annotations

import hashlib
import hmac
import os
import time
from collections import deque
from typing import Deque, Optional

from core.logging_manager import logging_manager


class ApiAuthError(PermissionError):
    """Raised when authentication fails (HTTP 401)."""


class ApiForbiddenError(PermissionError):
    """Raised when a caller lacks the required role (HTTP 403)."""


class ApiRateLimitError(RuntimeError):
    """Raised when a caller exceeds the per-minute rate limit (HTTP 429)."""


class ApiSecurity:
    """Environment-backed token auth (reader/reviewer), sliding-window rate limiter, and logging."""

    def __init__(
        self,
        *,
        rate_limit_per_min: Optional[int] = None,
    ) -> None:
        self.logger = logging_manager.get_logger("application")
        if rate_limit_per_min is not None:
            self.rate_limit_per_min = int(rate_limit_per_min)
        else:
            self.rate_limit_per_min = int(
                os.environ.get("OASIOS_API_RATE_LIMIT_PER_MIN", "120")
            )
        self._windows: dict[str, Deque[float]] = {}

    @staticmethod
    def _load_tokens(env_var: str) -> set[str]:
        raw = os.environ.get(env_var, "")
        return {tok.strip() for tok in raw.split(",") if tok.strip()}

    @staticmethod
    def _extract_token(authorization: Optional[str], x_api_key: Optional[str]) -> str:
        if authorization:
            parts = authorization.strip().split(None, 1)
            if len(parts) == 2 and parts[0].lower() == "bearer":
                return parts[1].strip()
        if x_api_key:
            return x_api_key.strip()
        return ""

    def authenticate(
        self,
        *,
        authorization: Optional[str] = None,
        x_api_key: Optional[str] = None,
    ) -> tuple[str, str]:
        """Return (role, token_fingerprint). Raises ApiAuthError if invalid or unconfigured."""
        token = self._extract_token(authorization, x_api_key)
        if not token:
            raise ApiAuthError("Missing Bearer or X-API-Key token.")

        reviewer_tokens = self._load_tokens("OASIOS_API_REVIEWER_TOKENS")
        reader_tokens = self._load_tokens("OASIOS_API_READER_TOKENS")
        if any(hmac.compare_digest(token, t) for t in reviewer_tokens):
            role = "reviewer"
        elif any(hmac.compare_digest(token, t) for t in reader_tokens):
            role = "reader"
        else:
            raise ApiAuthError("Invalid API token.")

        fp = hashlib.sha256(token.encode("utf-8")).hexdigest()[:12]
        self.check_rate_limit(fp)
        return role, fp

    def check_rate_limit(self, token_fp: str) -> None:
        now = time.monotonic()
        win = self._windows.setdefault(token_fp, deque())
        cutoff = now - 60.0
        while win and win[0] < cutoff:
            win.popleft()
        if len(win) >= self.rate_limit_per_min:
            raise ApiRateLimitError(
                f"Rate limit exceeded ({self.rate_limit_per_min} requests/minute)."
            )
        win.append(now)
        if len(self._windows) > 256:
            stale = [k for k, v in self._windows.items() if not v or v[-1] < cutoff]
            for k in stale:
                del self._windows[k]

    @staticmethod
    def require_reviewer(role: str) -> None:
        if role != "reviewer":
            raise ApiForbiddenError("Reviewer role required for review endpoints.")

    def log_request(
        self, *, method: str, path: str, role: str, token_fp: str, status_code: int
    ) -> None:
        self.logger.info(
            "API %s %s role=%s token=%s status=%d",
            method,
            path,
            role,
            token_fp,
            status_code,
        )

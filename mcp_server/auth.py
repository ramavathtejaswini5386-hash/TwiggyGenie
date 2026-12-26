
import json
from contextvars import ContextVar

from backend.auth import hash_token
from backend.database import SessionLocal
from backend.models import User


# Each request gets its own authenticated user ID.
current_user_id: ContextVar[int | None] = ContextVar(
    "current_user_id",
    default=None
)

current_bearer_token: ContextVar[str | None] = ContextVar(
    "current_bearer_token",
    default=None
)


def get_authenticated_user() -> User:
    """Return the authenticated user for the current MCP request."""
    user_id = current_user_id.get()

    if user_id is None:
        raise PermissionError("Authentication required")

    db = SessionLocal()
    try:
        user = db.query(User).filter(User.id == user_id).first()

        if user is None:
            raise PermissionError("User account not found")

        return user
    finally:
        db.close()


class BearerAuthMiddleware:
    """Authenticate MCP requests using existing Twiggy API tokens."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", [])
        }

        authorization = headers.get("authorization", "")

        if not authorization.startswith("Bearer "):
            await self._unauthorized(send, "Missing Bearer token")
            return

        raw_token = authorization[7:].strip()

        if not raw_token:
            await self._unauthorized(send, "Invalid Bearer token")
            return

        db = SessionLocal()
        try:
            user = db.query(User).filter(
                User.token_hash == hash_token(raw_token)
            ).first()

            user_id = user.id if user else None
        finally:
            db.close()

        if user_id is None:
            await self._unauthorized(send, "Invalid Bearer token")
            return

        context_token = current_user_id.set(user_id)
        bearer_context_token = current_bearer_token.set(raw_token)

        try:
            await self.app(scope, receive, send)
        finally:
            current_user_id.reset(context_token)
            current_bearer_token.reset(bearer_context_token)

    @staticmethod
    async def _unauthorized(send, message):
        body = json.dumps({"detail": message}).encode("utf-8")

        await send({
            "type": "http.response.start",
            "status": 401,
            "headers": [
                (b"content-type", b"application/json"),
                (b"www-authenticate", b"Bearer"),
                (b"content-length", str(len(body)).encode()),
            ],
        })

        await send({
            "type": "http.response.body",
            "body": body,
        })

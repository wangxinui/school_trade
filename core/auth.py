"""Token authentication and permission helpers.

Login is passwordless: an in-whitelist campus email provisions/returns a user.
The bearer token is a signed, time-limited payload (django.core.signing).
"""
from django.conf import settings
from django.core import signing
from rest_framework.authentication import BaseAuthentication

from .errors import AccountBanned, Forbidden, Unauthenticated
from .models import User

TOKEN_SALT = "school_trade.auth.token"


def issue_token(user):
    return signing.TimestampSigner(salt=TOKEN_SALT).sign_object({"uid": user.id})


def _unsign_token(token):
    return signing.TimestampSigner(salt=TOKEN_SALT).unsign_object(
        token, max_age=settings.TOKEN_TTL
    )


class BearerTokenAuthentication(BaseAuthentication):
    def authenticate(self, request):
        header = request.META.get("HTTP_AUTHORIZATION", "")
        if not header.startswith("Bearer "):
            return None
        token = header[len("Bearer "):].strip()
        if not token:
            return None
        try:
            data = _unsign_token(token)
            user = User.objects.get(pk=data["uid"])
        except (signing.BadSignature, signing.SignatureExpired, User.DoesNotExist, KeyError):
            raise Unauthenticated()
        return (user, token)


def current_user(request):
    """Return the authenticated user or raise 401."""
    user = getattr(request, "user", None)
    if user is None:
        raise Unauthenticated()
    return user


def require_active(request):
    """Return the user or raise 401/403; banned users may read but not write."""
    user = current_user(request)
    if user.is_banned:
        raise AccountBanned(user.banned_reason)
    return user


def require_role(user, roles):
    if user.role not in roles:
        raise Forbidden()
    return user

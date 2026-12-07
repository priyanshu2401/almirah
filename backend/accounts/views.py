"""Sign up, log in, log out and "who am I", using Django's cookie sessions.

The React app first calls GET /api/auth/me/, which also sets the CSRF cookie.
Every request that changes something must send that cookie's value back in
the X-CSRFToken header (the frontend's api.js does this).
"""
from django.contrib.auth import authenticate, get_user_model, login, logout
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django.db import transaction
from django.views.decorators.csrf import ensure_csrf_cookie
from rest_framework.authentication import SessionAuthentication
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from items.models import Item
from outfits.models import Outfit

User = get_user_model()


def _check_csrf(request):
    """DRF skips CSRF for logged-out requests; login and signup should still be protected."""
    SessionAuthentication().enforce_csrf(request)


def _user_data(user):
    if not user.is_authenticated:
        return {"authenticated": False}
    return {
        "authenticated": True,
        "email": user.email,
        "name": user.first_name or user.email.split("@")[0],
    }


def _claim_unowned(user):
    """Clothes added before login existed belong to nobody. They go to the first
    account that logs in while no one else has any clothes."""
    if Item.objects.exclude(owner=None).exclude(owner=user).exists():
        return 0
    with transaction.atomic():
        count = Item.objects.filter(owner=None).update(owner=user)
        Outfit.objects.filter(owner=None).update(owner=user)
    return count


@api_view(["GET"])
@authentication_classes([SessionAuthentication])
@permission_classes([AllowAny])
@ensure_csrf_cookie
def me(request):
    return Response(_user_data(request.user))


@api_view(["POST"])
@authentication_classes([SessionAuthentication])
@permission_classes([AllowAny])
def signup(request):
    _check_csrf(request)
    email = str(request.data.get("email", "")).strip().lower()
    password = str(request.data.get("password", ""))
    name = str(request.data.get("name", "")).strip()[:60]

    errors = {}
    try:
        validate_email(email)
    except ValidationError:
        errors["email"] = ["Enter a valid email address."]
    if not errors and User.objects.filter(username=email).exists():
        errors["email"] = ["An account with this email already exists. Log in instead."]
    try:
        validate_password(password, user=User(username=email, email=email, first_name=name))
    except ValidationError as exc:
        errors["password"] = list(exc.messages)
    if errors:
        return Response(errors, status=400)

    user = User.objects.create_user(username=email, email=email, password=password, first_name=name)
    login(request, user)
    claimed = _claim_unowned(user)
    return Response({**_user_data(user), "claimed_items": claimed}, status=201)


@api_view(["POST"])
@authentication_classes([SessionAuthentication])
@permission_classes([AllowAny])
def login_view(request):
    _check_csrf(request)
    email = str(request.data.get("email", "")).strip().lower()
    password = str(request.data.get("password", ""))
    user = authenticate(request, username=email, password=password)
    if user is None:
        return Response({"detail": "That email and password don't match an account."}, status=400)
    login(request, user)
    claimed = _claim_unowned(user)
    return Response({**_user_data(user), "claimed_items": claimed})


@api_view(["POST"])
@authentication_classes([SessionAuthentication])
@permission_classes([AllowAny])
def logout_view(request):
    if request.user.is_authenticated:
        _check_csrf(request)
    logout(request)
    return Response({"authenticated": False})


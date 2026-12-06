"""Auth endpoints: login, refresh, logout, password reset, profile."""

from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Cookie, Request, Response, status

from app.api.deps import CurrentUser, Db
from app.core.config import get_settings
from app.core.rate_limit import client_ip, hit
from app.models.user import (
    ChangePasswordRequest,
    ForgotPasswordRequest,
    LoginRequest,
    MeUpdate,
    ResetPasswordRequest,
    TokenResponse,
    UserOut,
)
from app.services import audit_service, auth_service, user_service

router = APIRouter(prefix="/auth", tags=["auth"])

REFRESH_COOKIE = "sv_refresh"


def _set_refresh_cookie(response: Response, token: str, expires: datetime) -> None:
    s = get_settings()
    response.set_cookie(
        REFRESH_COOKIE,
        token,
        expires=expires,
        httponly=True,  # JavaScript can never read it (XSS-safe)
        secure=s.cookie_secure,
        samesite=s.cookie_samesite,
        path=f"{s.api_prefix}/auth",  # only sent to auth endpoints
    )


def _clear_refresh_cookie(response: Response) -> None:
    s = get_settings()
    response.delete_cookie(REFRESH_COOKIE, path=f"{s.api_prefix}/auth")


def _token_response(user: dict, tokens: auth_service.IssuedTokens) -> TokenResponse:
    return TokenResponse(
        access_token=tokens.access_token,
        expires_at=tokens.access_expires_at,
        user=UserOut.model_validate(user),
    )


@router.post("/login", response_model=TokenResponse, summary="Sign in with email and password")
async def login(body: LoginRequest, request: Request, response: Response, db: Db) -> TokenResponse:
    s = get_settings()
    ip = client_ip(request)
    # Two limits: per IP (stops spraying) and per email (stops guessing one account).
    await hit("login-ip", ip, s.login_rate_limit * 4, s.login_rate_window_seconds)
    await hit("login-email", body.email.lower(), s.login_rate_limit, s.login_rate_window_seconds)
    user, tokens = await auth_service.login(db, body.email, body.password)
    _set_refresh_cookie(response, tokens.refresh_token, tokens.refresh_expires_at)
    await audit_service.record(db, action="auth.login", entity_type="user", entity_id=str(user["_id"]), actor=user, ip=ip)
    return _token_response(user, tokens)


@router.post("/refresh", response_model=TokenResponse, summary="Get a new access token")
async def refresh(
    response: Response,
    db: Db,
    sv_refresh: Annotated[str | None, Cookie()] = None,
) -> TokenResponse:
    try:
        user, tokens = await auth_service.refresh(db, sv_refresh)
    except Exception:
        _clear_refresh_cookie(response)
        raise
    _set_refresh_cookie(response, tokens.refresh_token, tokens.refresh_expires_at)
    return _token_response(user, tokens)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT, summary="Sign out this device")
async def logout(response: Response, sv_refresh: Annotated[str | None, Cookie()] = None) -> Response:
    await auth_service.logout(sv_refresh)
    response.status_code = status.HTTP_204_NO_CONTENT
    _clear_refresh_cookie(response)
    return response


@router.post(
    "/forgot-password",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Send a password reset link (always answers 202)",
)
async def forgot_password(body: ForgotPasswordRequest, request: Request, db: Db) -> dict[str, str]:
    s = get_settings()
    await hit("reset-ip", client_ip(request), s.reset_rate_limit * 3, s.reset_rate_window_seconds)
    await hit("reset-email", body.email.lower(), s.reset_rate_limit, s.reset_rate_window_seconds)
    await auth_service.start_password_reset(db, body.email)
    return {"message": "If that email has an account, a reset link is on its way."}


@router.post("/reset-password", status_code=status.HTTP_204_NO_CONTENT, summary="Set a new password from a reset link")
async def reset_password(body: ResetPasswordRequest, request: Request, db: Db) -> Response:
    s = get_settings()
    await hit("reset-ip", client_ip(request), s.reset_rate_limit * 3, s.reset_rate_window_seconds)
    user = await auth_service.finish_password_reset(db, body.token, body.password)
    await audit_service.record(
        db, action="auth.password_reset", entity_type="user", entity_id=str(user["_id"]), actor=user, ip=client_ip(request)
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserOut, summary="The signed-in user")
async def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.patch("/me", response_model=UserOut, summary="Update my profile and preferences")
async def update_me(body: MeUpdate, user: CurrentUser, db: Db) -> UserOut:
    changes = body.model_dump(exclude_unset=True, exclude_none=True)
    updated = await user_service.update_me(db, user["_id"], changes)
    return UserOut.model_validate(updated)


@router.post("/change-password", status_code=status.HTTP_204_NO_CONTENT, summary="Change my password")
async def change_password(body: ChangePasswordRequest, request: Request, user: CurrentUser, db: Db) -> Response:
    await auth_service.change_password(db, user, body.current_password, body.new_password)
    await audit_service.record(
        db, action="auth.password_change", entity_type="user", entity_id=str(user["_id"]), actor=user, ip=client_ip(request)
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)

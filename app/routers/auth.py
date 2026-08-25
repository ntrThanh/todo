import logging
import urllib.parse
from datetime import timedelta
from pathlib import Path

import httpx
from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, decode_access_token
from app.database.session import get_db
from app.models.user import User
from app.schemas.user import UserCreate
from app.services.auth_service import AuthService

logger = logging.getLogger("auth_router")

auth_router = APIRouter(prefix="/auth", tags=["Authentication"])

BASE_DIR = Path(__file__).resolve().parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


def get_current_user_optional(request: Request, db: Session = Depends(get_db)) -> User | None:
    token = request.cookies.get(settings.COOKIE_NAME)
    if not token:
        return None
    payload = decode_access_token(token)
    if not payload:
        return None
    user_id = payload.get("sub")
    if not user_id:
        return None
    try:
        user = db.query(User).filter(User.id == int(user_id)).first()
        if user and user.is_active:
            return user
        return None
    except Exception:
        return None


def get_current_user(request: Request, db: Session = Depends(get_db)) -> User:
    user = get_current_user_optional(request, db)
    if not user:
        # Check if HTMX request
        if request.headers.get("HX-Request") == "true":
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                headers={"HX-Redirect": "/auth/login"},
                detail="Not authenticated",
            )
        # Check if JSON API request
        accept_header = request.headers.get("accept", "")
        if "application/json" in accept_header and "text/html" not in accept_header:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Not authenticated",
            )
        # Web Page request -> redirect to login
        raise HTTPException(
            status_code=status.HTTP_303_SEE_OTHER,
            headers={"Location": "/auth/login"},
            detail="Redirect to login",
        )
    return user


@auth_router.get("/login", response_class=HTMLResponse)
async def get_login_page(
    request: Request,
    email: str | None = None,
    reset_success: int | None = None,
    registered: int | None = None,
    error: str | None = None,
    current_user: User | None = Depends(get_current_user_optional),
):
    if current_user:
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)

    success_msg = None
    if reset_success:
        success_msg = "Mật khẩu đã được cập nhật thành công! Vui lòng đăng nhập bằng mật khẩu mới."
    elif registered:
        success_msg = "Đăng ký tài khoản thành công!"

    return templates.TemplateResponse(
        request=request,
        name="auth/login.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "email": email or "",
            "error": error,
            "success": success_msg,
            "is_locked": False,
            "google_enabled": bool(settings.GOOGLE_CLIENT_ID),
        },
    )


@auth_router.post("/login", response_class=HTMLResponse)
async def post_login(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    db: Session = Depends(get_db),
):
    service = AuthService(db)
    user, error_msg = service.authenticate_user(email=email, password=password)

    if not user:
        is_locked = False
        if error_msg and "LOCKED_MUST_RESET" in error_msg:
            is_locked = True
            error_msg = error_msg.replace("LOCKED_MUST_RESET: ", "")

        return templates.TemplateResponse(
            request=request,
            name="auth/login.html",
            context={
                "request": request,
                "app_name": settings.APP_NAME,
                "email": email,
                "error": error_msg,
                "is_locked": is_locked,
                "locked_email": email if is_locked else "",
                "google_enabled": bool(settings.GOOGLE_CLIENT_ID),
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    # Issue JWT Cookie
    token = create_access_token(
        data={"sub": str(user.id), "email": user.email},
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )

    response = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        key=settings.COOKIE_NAME,
        value=token,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
    )
    return response


@auth_router.get("/register", response_class=HTMLResponse)
async def get_register_page(
    request: Request,
    current_user: User | None = Depends(get_current_user_optional),
):
    if current_user:
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)

    return templates.TemplateResponse(
        request=request,
        name="auth/register.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "google_enabled": bool(settings.GOOGLE_CLIENT_ID),
        },
    )


@auth_router.post("/register", response_class=HTMLResponse)
async def post_register(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    confirm_password: str = Form(...),
    full_name: str | None = Form(None),
    db: Session = Depends(get_db),
):
    error_msg = None

    if password != confirm_password:
        error_msg = "Mật khẩu xác nhận không khớp. Vui lòng nhập lại."
    elif len(password) < 6:
        error_msg = "Mật khẩu phải có ít nhất 6 ký tự."

    if error_msg:
        return templates.TemplateResponse(
            request=request,
            name="auth/register.html",
            context={
                "request": request,
                "app_name": settings.APP_NAME,
                "email": email,
                "full_name": full_name or "",
                "error": error_msg,
                "google_enabled": bool(settings.GOOGLE_CLIENT_ID),
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    try:
        user_data = UserCreate(email=email, password=password, full_name=full_name)
    except ValidationError:
        return templates.TemplateResponse(
            request=request,
            name="auth/register.html",
            context={
                "request": request,
                "app_name": settings.APP_NAME,
                "email": email,
                "full_name": full_name or "",
                "error": "Email không hợp lệ hoặc dữ liệu không đúng định dạng.",
                "google_enabled": bool(settings.GOOGLE_CLIENT_ID),
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    service = AuthService(db)
    try:
        user = service.register_user(user_data)
    except ValueError as e:
        return templates.TemplateResponse(
            request=request,
            name="auth/register.html",
            context={
                "request": request,
                "app_name": settings.APP_NAME,
                "email": email,
                "full_name": full_name or "",
                "error": str(e),
                "google_enabled": bool(settings.GOOGLE_CLIENT_ID),
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    # Automatic login on register
    token = create_access_token(
        data={"sub": str(user.id), "email": user.email},
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )

    response = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        key=settings.COOKIE_NAME,
        value=token,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
    )
    return response


@auth_router.get("/logout")
async def logout():
    response = RedirectResponse(url="/auth/login", status_code=status.HTTP_303_SEE_OTHER)
    response.delete_cookie(key=settings.COOKIE_NAME)
    return response


@auth_router.get("/forgot-password", response_class=HTMLResponse)
async def get_forgot_password_page(
    request: Request,
    email: str | None = None,
):
    return templates.TemplateResponse(
        request=request,
        name="auth/forgot_password.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "email": email or "",
        },
    )


@auth_router.post("/forgot-password", response_class=HTMLResponse)
async def post_forgot_password(
    request: Request,
    email: str = Form(...),
    db: Session = Depends(get_db),
):
    clean_email = email.strip().lower()
    service = AuthService(db)
    success, msg = service.request_password_reset(clean_email)

    return templates.TemplateResponse(
        request=request,
        name="auth/forgot_password.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "email": clean_email,
            "success": msg,
        },
    )


@auth_router.get("/reset-password", response_class=HTMLResponse)
async def get_reset_password_page(
    request: Request,
    token: str = Query(""),
):
    if not token:
        return RedirectResponse(url="/auth/forgot-password", status_code=status.HTTP_303_SEE_OTHER)

    return templates.TemplateResponse(
        request=request,
        name="auth/reset_password.html",
        context={
            "request": request,
            "app_name": settings.APP_NAME,
            "token": token,
        },
    )


@auth_router.post("/reset-password", response_class=HTMLResponse)
async def post_reset_password(
    request: Request,
    token: str = Form(...),
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    db: Session = Depends(get_db),
):
    if new_password != confirm_password:
        return templates.TemplateResponse(
            request=request,
            name="auth/reset_password.html",
            context={
                "request": request,
                "app_name": settings.APP_NAME,
                "token": token,
                "error": "Mật khẩu xác nhận không trùng khớp.",
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    if len(new_password) < 6:
        return templates.TemplateResponse(
            request=request,
            name="auth/reset_password.html",
            context={
                "request": request,
                "app_name": settings.APP_NAME,
                "token": token,
                "error": "Mật khẩu mới phải có độ dài ít nhất 6 ký tự.",
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    service = AuthService(db)
    success, msg = service.reset_password_with_token(token=token, new_password=new_password)

    if not success:
        return templates.TemplateResponse(
            request=request,
            name="auth/reset_password.html",
            context={
                "request": request,
                "app_name": settings.APP_NAME,
                "token": token,
                "error": msg,
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )

    return RedirectResponse(
        url="/auth/login?reset_success=1", status_code=status.HTTP_303_SEE_OTHER
    )


# =========================================================================
# Google OAuth Endpoints
# =========================================================================
@auth_router.get("/google/login")
async def google_login():
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        error_param = urllib.parse.quote(
            "Tính năng đăng nhập Google chưa được kích hoạt (thiếu GOOGLE_CLIENT_ID trong .env)."
        )
        return RedirectResponse(
            url=f"/auth/login?error={error_param}", status_code=status.HTTP_303_SEE_OTHER
        )

    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "access_type": "offline",
        "prompt": "select_account",
    }
    google_auth_url = (
        f"https://accounts.google.com/o/oauth2/v2/auth?{urllib.parse.urlencode(params)}"
    )
    return RedirectResponse(url=google_auth_url, status_code=status.HTTP_303_SEE_OTHER)


@auth_router.get("/google/callback")
async def google_callback(
    code: str | None = None,
    error: str | None = None,
    db: Session = Depends(get_db),
):
    if error or not code:
        err_msg = urllib.parse.quote("Đăng nhập Google bị hủy hoặc gặp sự cố.")
        return RedirectResponse(
            url=f"/auth/login?error={err_msg}", status_code=status.HTTP_303_SEE_OTHER
        )

    token_url = "https://oauth2.googleapis.com/token"
    token_data = {
        "code": code,
        "client_id": settings.GOOGLE_CLIENT_ID,
        "client_secret": settings.GOOGLE_CLIENT_SECRET,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "grant_type": "authorization_code",
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            token_resp = await client.post(token_url, data=token_data)
            if token_resp.status_code != 200:
                logger.error("Google token exchange failed: %s", token_resp.text)
                err_msg = urllib.parse.quote("Không thể xác thực mã từ Google.")
                return RedirectResponse(
                    url=f"/auth/login?error={err_msg}", status_code=status.HTTP_303_SEE_OTHER
                )

            tokens = token_resp.json()
            access_token = tokens.get("access_token")

            userinfo_resp = await client.get(
                "https://www.googleapis.com/oauth2/v3/userinfo",
                headers={"Authorization": f"Bearer {access_token}"},
            )
            if userinfo_resp.status_code != 200:
                logger.error("Google userinfo failed: %s", userinfo_resp.text)
                err_msg = urllib.parse.quote("Không lấy được thông tin tài khoản Google.")
                return RedirectResponse(
                    url=f"/auth/login?error={err_msg}", status_code=status.HTTP_303_SEE_OTHER
                )

            userinfo = userinfo_resp.json()
    except Exception as e:
        logger.error("Google OAuth error: %s", str(e))
        err_msg = urllib.parse.quote("Lỗi kết nối tới máy chủ Google.")
        return RedirectResponse(
            url=f"/auth/login?error={err_msg}", status_code=status.HTTP_303_SEE_OTHER
        )

    service = AuthService(db)
    try:
        user = service.authenticate_or_create_google_user(userinfo)
    except ValueError as e:
        err_msg = urllib.parse.quote(str(e))
        return RedirectResponse(
            url=f"/auth/login?error={err_msg}", status_code=status.HTTP_303_SEE_OTHER
        )

    token = create_access_token(
        data={"sub": str(user.id), "email": user.email},
        expires_delta=timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
    )

    response = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    response.set_cookie(
        key=settings.COOKIE_NAME,
        value=token,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
    )
    return response

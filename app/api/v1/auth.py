from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.config import settings
from app.core.rate_limit import RateLimiter
from app.core.security import (
    TokenValidationError,
    create_access_token,
    create_refresh_token,
    decode_token,
    get_password_hash,
    verify_password,
)
from app.models.models import Profile
from app.schemas.auth import (
    AccountDeletion,
    Message,
    PasswordChange,
    PasswordResetConfirm,
    PasswordResetRequest,
    ProfileResponse,
    ProfileUpdate,
    RefreshTokenRequest,
    Token,
    UserLogin,
    UserRegister,
)
from app.services import account_service, session_service
from app.services.email_service import is_email_configured, send_password_reset_email

router = APIRouter()

_auth_login_limit = RateLimiter(max_requests=20, window_seconds=60, scope="auth_login")
_auth_register_limit = RateLimiter(max_requests=10, window_seconds=60, scope="auth_register")
_auth_refresh_limit = RateLimiter(max_requests=30, window_seconds=60, scope="auth_refresh")
_auth_password_limit = RateLimiter(max_requests=10, window_seconds=60, scope="auth_password")
_auth_reset_limit = RateLimiter(max_requests=10, window_seconds=300, scope="auth_reset")


@router.post(
    "/register",
    response_model=ProfileResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(_auth_register_limit)],
)
async def register_user(
    user_in: UserRegister,
    db: AsyncSession = Depends(get_db),
):
    username_clean = user_in.username.strip().lower()
    result = await db.execute(select(Profile).where(Profile.username == username_clean))
    existing_user = result.scalars().first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already registered",
        )

    hashed_pw = get_password_hash(user_in.password)
    user = Profile(
        username=username_clean,
        password=hashed_pw,
        nickname=user_in.nickname.strip() if user_in.nickname else None,
        function=user_in.function.strip() if user_in.function else None,
        address=user_in.address.strip() if user_in.address else None,
        dob=user_in.dob,
        sex=user_in.sex,
        first_diagnosis_date=user_in.first_diagnosis_date,
        smoking_status=user_in.smoking_status,
        alcohol_consumption=user_in.alcohol_consumption,
    )
    db.add(user)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        taken = await db.execute(select(Profile.id).where(Profile.username == username_clean))
        if taken.first() is None:
            # Not a duplicate name, so report the real database problem
            raise
        # Someone else registered the same name between the check and the insert
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already registered",
        )
    await db.refresh(user)
    return user


async def _find_user(db: AsyncSession, username: str) -> Optional[Profile]:
    username_clean = username.strip().lower()
    result = await db.execute(
        select(Profile).where(
            Profile.username == username_clean,
            Profile.deleted_at.is_(None),
        )
    )
    user = result.scalars().first()
    if not user:
        # Backward compatibility for pre-existing mixed-case usernames
        result_exact = await db.execute(
            select(Profile).where(
                Profile.username == username.strip(),
                Profile.deleted_at.is_(None),
            )
        )
        user = result_exact.scalars().first()
    return user


async def _authenticate_user(
    db: AsyncSession,
    username: str,
    password: str,
) -> Profile:
    user = await _find_user(db, username)
    if not user or not verify_password(password, user.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def _require_password(user: Profile, password: str) -> None:
    # Not 401: the app would take that as an expired session
    if not verify_password(password, user.password):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Incorrect password",
        )


async def _sign_in(db: AsyncSession, user: Profile) -> Token:
    """Open a new session for this user and return its tokens."""
    session_id, refresh_jti = await session_service.open_session(db, user.id)
    await db.commit()
    return _build_token_response(user, session_id, refresh_jti)


def _build_token_response(user: Profile, session_id: str, refresh_jti: str) -> Token:
    access_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(
        subject=user.id, session_id=session_id, expires_delta=access_expires
    )
    refresh_token = create_refresh_token(
        subject=user.id, session_id=session_id, jti=refresh_jti
    )
    return Token(
        access_token=access_token,
        refresh_token=refresh_token,
        token_type="bearer",
        expires_in=int(access_expires.total_seconds()),
        user_id=user.id,
        user_uuid=str(user.user_uuid),
        username=user.username,
    )


@router.post("/login", response_model=Token, dependencies=[Depends(_auth_login_limit)])
async def login_user(
    user_in: UserLogin,
    db: AsyncSession = Depends(get_db),
):
    user = await _authenticate_user(db, user_in.username, user_in.password)
    return await _sign_in(db, user)


@router.post(
    "/login/form",
    response_model=Token,
    dependencies=[Depends(_auth_login_limit)],
)
async def login_user_oauth2_form(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
):
    user = await _authenticate_user(db, form_data.username, form_data.password)
    return await _sign_in(db, user)


@router.post(
    "/refresh",
    response_model=Token,
    dependencies=[Depends(_auth_refresh_limit)],
)
async def refresh_access_token(
    body: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired refresh token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = decode_token(body.refresh_token, expected_type="refresh")
        user_id = int(payload["sub"])
        session_id = str(payload["sid"])
        refresh_jti = str(payload["jti"])
    except (TokenValidationError, KeyError, ValueError, TypeError):
        raise credentials_exception

    result = await db.execute(
        select(Profile).where(Profile.id == user_id, Profile.deleted_at.is_(None))
    )
    user = result.scalars().first()
    if user is None:
        raise credentials_exception
    next_jti = await session_service.rotate_session(db, user_id, session_id, refresh_jti)
    if next_jti is None:
        raise credentials_exception
    return _build_token_response(user, session_id, next_jti)


@router.post(
    "/logout",
    response_model=Message,
    dependencies=[Depends(_auth_refresh_limit)],
)
async def logout_user(
    body: RefreshTokenRequest,
    db: AsyncSession = Depends(get_db),
):
    """Sign this device out. Takes the refresh token, so it works after the access token expires."""
    try:
        payload = decode_token(body.refresh_token, expected_type="refresh")
        user_id = int(payload["sub"])
        session_id = str(payload["sid"])
    except (TokenValidationError, KeyError, ValueError, TypeError):
        # Nothing to end: the token no longer works
        return Message(detail="Signed out")
    await session_service.close_session(db, user_id, session_id)
    await db.commit()
    return Message(detail="Signed out")


@router.post(
    "/change-password",
    response_model=Token,
    dependencies=[Depends(_auth_password_limit)],
)
async def change_password(
    body: PasswordChange,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    """Set a new password, sign out every device, and return new tokens for this one."""
    _require_password(current_user, body.current_password)
    current_user.password = get_password_hash(body.new_password)
    await session_service.close_all_sessions(db, current_user.id)
    await account_service.clear_reset_codes(db, current_user.id)
    return await _sign_in(db, current_user)


@router.post(
    "/password-reset/request",
    response_model=Message,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(_auth_reset_limit)],
)
async def request_password_reset(
    body: PasswordResetRequest,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    """Email a reset code. The reply is the same whether or not the account exists."""
    if not is_email_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Password reset by email is not available. Please contact your DiaCare clinic.",
        )
    user = await _find_user(db, body.username)
    if user is not None and "@" in user.username:
        code = await account_service.create_reset_code(db, user.id)
        if code is not None:
            background_tasks.add_task(
                send_password_reset_email,
                user.username,
                code,
                account_service.RESET_CODE_MINUTES,
            )
    return Message(detail="If this email has an account, a reset code is on its way.")


@router.post(
    "/password-reset/confirm",
    response_model=Message,
    dependencies=[Depends(_auth_reset_limit)],
)
async def confirm_password_reset(
    body: PasswordResetConfirm,
    db: AsyncSession = Depends(get_db),
):
    user = await _find_user(db, body.username)
    if user is None or not await account_service.check_reset_code(
        db, user.id, body.code.strip()
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This code is wrong or has expired. Please ask for a new one.",
        )
    user.password = get_password_hash(body.new_password)
    await session_service.close_all_sessions(db, user.id)
    await account_service.clear_reset_codes(db, user.id)
    await db.commit()
    return Message(detail="Your password has been changed. Please sign in.")


@router.post(
    "/delete-account",
    response_model=Message,
    dependencies=[Depends(_auth_password_limit)],
)
async def delete_account(
    body: AccountDeletion,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    """Permanently delete the account and all of its health records."""
    _require_password(current_user, body.password)
    await account_service.delete_account(db, current_user.id)
    return Message(detail="Your account and health records have been deleted.")


@router.get("/me", response_model=ProfileResponse)
async def read_users_me(
    current_user: Profile = Depends(get_current_user),
):
    return current_user


@router.put("/me", response_model=ProfileResponse)
async def update_users_me(
    profile_in: ProfileUpdate,
    db: AsyncSession = Depends(get_db),
    current_user: Profile = Depends(get_current_user),
):
    update_data = profile_in.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(current_user, field, value)
    await db.commit()
    await db.refresh(current_user)
    return current_user

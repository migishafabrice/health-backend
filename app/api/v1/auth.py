from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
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
    ProfileResponse,
    ProfileUpdate,
    RefreshTokenRequest,
    Token,
    UserLogin,
    UserRegister,
)

router = APIRouter()

_auth_login_limit = RateLimiter(max_requests=20, window_seconds=60, scope="auth_login")
_auth_register_limit = RateLimiter(max_requests=10, window_seconds=60, scope="auth_register")
_auth_refresh_limit = RateLimiter(max_requests=30, window_seconds=60, scope="auth_refresh")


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
    await db.commit()
    await db.refresh(user)
    return user


async def _authenticate_user(
    db: AsyncSession,
    username: str,
    password: str,
) -> Profile:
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

    if not user or not verify_password(password, user.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def _build_token_response(user: Profile) -> Token:
    access_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    access_token = create_access_token(subject=user.id, expires_delta=access_expires)
    refresh_token = create_refresh_token(subject=user.id)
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
    return _build_token_response(user)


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
    return _build_token_response(user)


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
    except (TokenValidationError, KeyError, ValueError, TypeError):
        raise credentials_exception

    result = await db.execute(
        select(Profile).where(Profile.id == user_id, Profile.deleted_at.is_(None))
    )
    user = result.scalars().first()
    if user is None:
        raise credentials_exception
    return _build_token_response(user)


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

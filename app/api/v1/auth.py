from datetime import timedelta
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user, get_db
from app.core.config import settings
from app.core.security import create_access_token, get_password_hash, verify_password
from app.models.models import Profile
from app.schemas.auth import ProfileResponse, Token, UserLogin, UserRegister

router = APIRouter()


@router.post("/register", response_model=ProfileResponse, status_code=status.HTTP_201_CREATED)
async def register_user(
    user_in: UserRegister,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Profile).where(Profile.username == user_in.username))
    existing_user = result.scalars().first()
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Username already registered",
        )

    hashed_pw = get_password_hash(user_in.password)
    user = Profile(
        username=user_in.username,
        password=hashed_pw,
        nickname=user_in.nickname,
        function=user_in.function,
        address=user_in.address,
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
    result = await db.execute(select(Profile).where(Profile.username == username))
    user = result.scalars().first()

    if not user or not verify_password(password, user.password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


def _build_token_response(user: Profile) -> Token:
    access_token_expires = timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    token = create_access_token(subject=user.id, expires_delta=access_token_expires)
    return Token(
        access_token=token,
        token_type="bearer",
        user_id=user.id,
        username=user.username,
    )


@router.post("/login", response_model=Token)
async def login_user(
    user_in: UserLogin,
    db: AsyncSession = Depends(get_db),
):
    user = await _authenticate_user(db, user_in.username, user_in.password)
    return _build_token_response(user)


try:
    from fastapi.security import OAuth2PasswordRequestForm

    @router.post("/login/form", response_model=Token)
    async def login_user_oauth2_form(
        form_data: OAuth2PasswordRequestForm = Depends(),
        db: AsyncSession = Depends(get_db),
    ):
        user = await _authenticate_user(db, form_data.username, form_data.password)
        return _build_token_response(user)
except Exception:
    pass


@router.get("/me", response_model=ProfileResponse)
async def read_users_me(
    current_user: Profile = Depends(get_current_user),
):
    return current_user

from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class UserRegister(BaseModel):
    username: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=8, max_length=128)
    nickname: Optional[str] = Field(default=None, max_length=255)
    function: Optional[str] = Field(default=None, max_length=100)
    address: Optional[str] = Field(default=None, max_length=500)
    dob: Optional[date] = None
    sex: Optional[str] = Field(default=None, max_length=20)
    first_diagnosis_date: Optional[date] = None
    smoking_status: Optional[str] = Field(default=None, max_length=50)
    alcohol_consumption: Optional[str] = Field(default=None, max_length=50)


class UserLogin(BaseModel):
    username: str = Field(..., min_length=1, max_length=255)
    password: str = Field(..., min_length=1, max_length=128)


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(..., min_length=10)


class PasswordChange(BaseModel):
    current_password: str = Field(..., min_length=1, max_length=128)
    new_password: str = Field(..., min_length=8, max_length=128)


class PasswordResetRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=255)


class PasswordResetConfirm(BaseModel):
    username: str = Field(..., min_length=1, max_length=255)
    code: str = Field(..., min_length=1, max_length=20)
    new_password: str = Field(..., min_length=8, max_length=128)


class AccountDeletion(BaseModel):
    password: str = Field(..., min_length=1, max_length=128)


class Message(BaseModel):
    detail: str


class ProfileUpdate(BaseModel):
    nickname: Optional[str] = Field(default=None, max_length=255)
    function: Optional[str] = Field(default=None, max_length=100)
    address: Optional[str] = Field(default=None, max_length=500)
    dob: Optional[date] = None
    sex: Optional[str] = Field(default=None, max_length=20)
    first_diagnosis_date: Optional[date] = None
    smoking_status: Optional[str] = Field(default=None, max_length=50)
    alcohol_consumption: Optional[str] = Field(default=None, max_length=50)


class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user_id: int
    user_uuid: str
    username: str


class ProfileResponse(BaseModel):
    id: int
    user_uuid: str
    username: str
    nickname: Optional[str] = None
    function: Optional[str] = None
    address: Optional[str] = None
    dob: Optional[date] = None
    sex: Optional[str] = None
    first_diagnosis_date: Optional[date] = None
    smoking_status: Optional[str] = None
    alcohol_consumption: Optional[str] = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

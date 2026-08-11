from datetime import date, datetime
from typing import Optional
from pydantic import BaseModel, Field


class UserRegister(BaseModel):
    username: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6)
    nickname: Optional[str] = None
    function: Optional[str] = None
    address: Optional[str] = None
    dob: Optional[date] = None
    sex: Optional[str] = None
    first_diagnosis_date: Optional[date] = None
    smoking_status: Optional[str] = None
    alcohol_consumption: Optional[str] = None


class UserLogin(BaseModel):
    username: str
    password: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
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

    class Config:
        from_attributes = True

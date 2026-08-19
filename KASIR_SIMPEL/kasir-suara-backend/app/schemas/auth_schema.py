from pydantic import BaseModel, Field, field_validator
import re

class RegisterRequest(BaseModel):
    phone: str = Field(..., description="Nomor HP pedagang, contoh: 08123456789")
    pin: str = Field(..., description="PIN 6 digit angka")
    referred_by_phone: str | None = Field(None, description="Nomor HP pengundang (opsional)")

    @field_validator('phone', 'referred_by_phone')
    @classmethod
    def validate_phone(cls, v: str | None) -> str | None:
        if v is None:
            return v
        if not re.match(r'^[0-9]{10,15}$', v):
            raise ValueError("Format nomor HP tidak valid. Gunakan hanya angka (10-15 digit).")
        return v

    @field_validator('pin')
    @classmethod
    def validate_pin(cls, v: str) -> str:
        if not re.match(r'^[0-9]{6}$', v):
            raise ValueError("PIN harus berupa 6 digit angka.")
        return v

class LoginRequest(BaseModel):
    phone: str
    pin: str

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

class MerchantResponse(BaseModel):
    phone: str
    balance: int
    is_verified: bool
    is_tutorial_completed: bool

    class Config:
        from_attributes = True

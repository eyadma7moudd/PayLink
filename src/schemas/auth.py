import re

from pydantic import BaseModel, EmailStr, Field, field_validator


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=100)
    phone_number: str = Field(pattern=r"^01[0125]\d{8}$")
    email: EmailStr
    password: str

    @field_validator("password")
    @classmethod
    def validate_password(cls, value):
        if len(value) < 8 or len(value) > 128:
            raise ValueError(
                "Password must be between 8 and 128 characters."
            )

        if not re.search(r"[A-Z]", value):
            raise ValueError("Password must contain an uppercase letter.")

        if not re.search(r"[a-z]", value):
            raise ValueError("Password must contain a lowercase letter.")

        if not re.search(r"\d", value):
            raise ValueError("Password must contain a number.")

        if not re.search(r"[^A-Za-z0-9]", value):
            raise ValueError("Password must contain a special character.")

        return value


class VerifyOTPRequest(BaseModel):
    otp: str = Field(pattern=r"^\d{6}$")


class LoginRequest(BaseModel):
    phone_number: str = Field(pattern=r"^01[0125]\d{8}$")
    password: str

    @field_validator("password")
    @classmethod
    def validate_password(cls, value):
        if len(value) < 8 or len(value) > 128:
            raise ValueError(
                "Password must be between 8 and 128 characters."
            )

        return value
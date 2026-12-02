from pydantic import BaseModel


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"


class MeResponse(BaseModel):
    username: str
    full_name: str
    role_code: str
    role_name: str
    office_code: str
    office_name: str
    referral_code: str | None = None
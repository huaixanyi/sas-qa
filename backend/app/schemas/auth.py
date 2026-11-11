from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class AuthUserResponse(BaseModel):
    id: str
    username: str


class AuthSessionResponse(AuthUserResponse):
    csrfToken: str


class LoginResponse(BaseModel):
    user: AuthUserResponse
    csrfToken: str
    expiresIn: int

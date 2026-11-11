import secrets

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.api.v1.dependencies.auth import get_current_user
from backend.app.core.config import settings
from backend.app.core.database import get_db
from backend.app.models.user import UserModel
from backend.app.schemas.auth import AuthSessionResponse, AuthUserResponse, LoginRequest, LoginResponse
from backend.app.services.auth_service import AuthService

router = APIRouter()


def user_response(user: UserModel) -> AuthUserResponse:
    return AuthUserResponse(id=user.id, username=user.username)


@router.post('/login', response_model=LoginResponse)
async def login(payload: LoginRequest, response: Response, db: AsyncSession = Depends(get_db)):
    user = await AuthService.authenticate(db, payload.username, payload.password)
    if user is None:
        raise HTTPException(status_code=401, detail='用户名或密码错误')
    csrf = secrets.token_urlsafe(32)
    token = AuthService.create_access_token(user.id, user.username, csrf)
    response.set_cookie('sas_qa_access', token, httponly=True, secure=settings.AUTH_COOKIE_SECURE,
                        samesite='lax', max_age=settings.AUTH_TOKEN_EXPIRE_MINUTES * 60, path='/api/v1')
    return LoginResponse(user=user_response(user), csrfToken=csrf,
                         expiresIn=settings.AUTH_TOKEN_EXPIRE_MINUTES * 60)


@router.post('/logout', status_code=204)
async def logout(response: Response):
    response.delete_cookie('sas_qa_access', path='/api/v1')


@router.get('/me', response_model=AuthSessionResponse)
async def me(request: Request, current_user: UserModel = Depends(get_current_user)):
    claims = request.state.auth_claims
    return AuthSessionResponse(
        id=current_user.id,
        username=current_user.username,
        csrfToken=claims['csrf'],
    )

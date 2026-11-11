import secrets

from fastapi import Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.database import get_db
from backend.app.models.user import UserModel
from backend.app.services.auth_service import AuthService, AuthenticationError


async def get_current_user(request: Request, db: AsyncSession = Depends(get_db)) -> UserModel:
    try:
        claims = AuthService.decode_access_token(request.cookies.get('sas_qa_access', ''))
    except AuthenticationError:
        raise HTTPException(status_code=401, detail='未登录或登录已失效')
    user = await AuthService.get_user_by_id(db, claims['sub'])
    if user is None:
        raise HTTPException(status_code=401, detail='未登录或登录已失效')
    if not user.is_active:
        raise HTTPException(status_code=403, detail='当前用户已被停用')
    request.state.auth_claims = claims
    return user


async def require_csrf(request: Request, _current_user: UserModel = Depends(get_current_user)) -> None:
    if request.method in {'GET', 'HEAD', 'OPTIONS'}:
        return
    token = request.headers.get('X-CSRF-Token', '')
    if not secrets.compare_digest(token, request.state.auth_claims['csrf']):
        raise HTTPException(status_code=403, detail='CSRF 校验失败')

"""Password and signed session-token operations for local SAS-QA users."""

import datetime
import uuid

import jwt
from jwt import ExpiredSignatureError, InvalidTokenError
from pwdlib import PasswordHash
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.app.core.config import settings
from backend.app.models.user import UserModel


class AuthenticationError(Exception):
    pass


class AuthService:
    _password_hash = PasswordHash.recommended()

    @staticmethod
    def new_user_id() -> str:
        return f'user-{uuid.uuid4().hex[:16]}'

    @classmethod
    def hash_password(cls, password: str) -> str:
        return cls._password_hash.hash(password)

    @classmethod
    def verify_password(cls, password: str, password_hash: str) -> bool:
        try:
            return cls._password_hash.verify(password, password_hash)
        except Exception:
            return False

    @staticmethod
    def _secret() -> str:
        if len(settings.AUTH_JWT_SECRET) < 32:
            raise AuthenticationError('认证服务未完成安全配置')
        return settings.AUTH_JWT_SECRET

    @classmethod
    def create_access_token(cls, user_id: str, username: str, csrf: str, *, expires_minutes: int | None = None) -> str:
        now = datetime.datetime.now(datetime.UTC)
        lifetime = settings.AUTH_TOKEN_EXPIRE_MINUTES if expires_minutes is None else expires_minutes
        payload = {
            'sub': user_id,
            'username': username,
            'csrf': csrf,
            'iat': now,
            'exp': now + datetime.timedelta(minutes=lifetime),
        }
        return jwt.encode(payload, cls._secret(), algorithm='HS256')

    @classmethod
    def decode_access_token(cls, token: str) -> dict:
        if not token:
            raise AuthenticationError('未登录或登录已失效')
        try:
            return jwt.decode(token, cls._secret(), algorithms=['HS256'], options={'require': ['sub', 'username', 'csrf', 'iat', 'exp']})
        except ExpiredSignatureError as exc:
            raise AuthenticationError('登录已过期') from exc
        except InvalidTokenError as exc:
            raise AuthenticationError('未登录或登录已失效') from exc

    @staticmethod
    async def get_user_by_id(db: AsyncSession, user_id: str) -> UserModel | None:
        result = await db.execute(select(UserModel).where(UserModel.id == user_id))
        return result.scalar_one_or_none()

    @staticmethod
    async def get_user_by_username(db: AsyncSession, username: str) -> UserModel | None:
        result = await db.execute(select(UserModel).where(UserModel.username == username.strip()))
        return result.scalar_one_or_none()

    @classmethod
    async def authenticate(cls, db: AsyncSession, username: str, password: str) -> UserModel | None:
        user = await cls.get_user_by_username(db, username)
        if user is None or not user.is_active or not cls.verify_password(password, user.password_hash):
            return None
        return user

    @classmethod
    async def ensure_bootstrap_admin(cls, db: AsyncSession) -> UserModel | None:
        existing = (await db.execute(select(UserModel).limit(1))).scalar_one_or_none()
        if existing is not None:
            return existing
        username = settings.AUTH_BOOTSTRAP_USERNAME.strip()
        password = settings.AUTH_BOOTSTRAP_PASSWORD
        if not username or len(password) < 12:
            raise RuntimeError('首次启动需配置 AUTH_BOOTSTRAP_USERNAME 与至少 12 位的 AUTH_BOOTSTRAP_PASSWORD')
        user = UserModel(id=cls.new_user_id(), username=username,
                         password_hash=cls.hash_password(password), is_active=True)
        db.add(user)
        await db.commit()
        await db.refresh(user)
        return user

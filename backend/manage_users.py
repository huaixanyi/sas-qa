"""Create or update local SAS-QA users without exposing passwords in shell history."""

import argparse
import asyncio
import getpass
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from sqlalchemy import select

from backend.app.core.database import AsyncSessionLocal, init_db
from backend.app.models.user import UserModel
from backend.app.services.auth_service import AuthService


async def create_or_update_user(username: str, password: str) -> None:
    normalized = username.strip()
    if not normalized or len(normalized) > 64:
        raise ValueError('用户名长度必须为 1 至 64 个字符。')
    if len(password) < 12:
        raise ValueError('密码至少需要 12 个字符。')

    await init_db()
    async with AsyncSessionLocal() as db:
        result = await db.execute(select(UserModel).where(UserModel.username == normalized))
        user = result.scalar_one_or_none()
        if user is None:
            user = UserModel(id=AuthService.new_user_id(), username=normalized,
                             password_hash=AuthService.hash_password(password), is_active=True)
            db.add(user)
            action = '已创建'
        else:
            user.password_hash = AuthService.hash_password(password)
            user.is_active = True
            action = '已更新'
        await db.commit()
    print(f'{action}用户：{normalized}')


def main() -> None:
    parser = argparse.ArgumentParser(description='SAS-QA 本地用户管理')
    parser.add_argument('username', help='用户名')
    args = parser.parse_args()
    password = getpass.getpass('输入密码（至少 12 个字符）: ')
    confirm = getpass.getpass('再次输入密码: ')
    if password != confirm:
        raise SystemExit('两次输入的密码不一致。')
    asyncio.run(create_or_update_user(args.username, password))


if __name__ == '__main__':
    main()

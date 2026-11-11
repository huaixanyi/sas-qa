# SAS-QA 登录、用户隔离与 Token 校验 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use `superpowers:subagent-driven-development` (recommended) or `superpowers:executing-plans` to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 为 SAS-QA 增加用户名/密码登录、服务端 JWT 校验和按用户隔离的文档、解析记录及问卷数据。

**Architecture:** 后端以 `users` 表保存用户名、Argon2 密码哈希和启用状态。登录后服务端签发包含用户 ID、过期时间和 CSRF 随机值的短期 JWT，并以 HttpOnly Cookie 保存；所有业务 API 通过 FastAPI 依赖验证签名、有效期和用户启用状态。记录与文档新增 `owner_id`，所有查询和变更均按当前用户过滤，问卷通过其 `record_id` 间接校验所有权。

**Tech Stack:** FastAPI、SQLAlchemy 2 Async、MySQL/SQLite、PyJWT、`pwdlib[argon2]`、Vue 3、Pinia、Vue Router、Vite。

---

## 当前系统分析

- 现有系统没有用户模型、密码哈希、登录路由、JWT 配置或 FastAPI 鉴权依赖。
- `HistoryRecordModel`、`DocumentModel` 和 `QuestionnaireModel` 当前不含用户归属；`RecordService` 与 `DocumentService` 会查询全部记录。因此仅增加登录页不能保护数据。
- `src/api/index.ts` 的 `fetch` 与 `EventSource` 不会携带身份信息；原 CORS 使用 `*` 且 `allow_credentials=True`，不能安全支持 Cookie 鉴权。
- 解析进度使用 SSE。浏览器原生 `EventSource` 不能自定义 Authorization 请求头，因此 Token 应放入 HttpOnly 同站 Cookie，而非仅放在 Bearer Header 或 URL 参数。
- 项目没有迁移框架；`backend/app/core/database.py` 已用 `create_all` 加 `inspect` 增量添加历史表列。用户和所有权迁移应沿用此方式，兼容 MySQL 与 SQLite。

## 设计决策与范围

1. **不提供公开注册。** 首次启动根据环境变量创建一个管理员；以后使用受保护的命令行工具创建或停用用户。这样不会暴露注册入口，也符合当前内部工具定位。
2. **访问 Token 有效期 60 分钟。** Payload 含 `sub`、`username`、`csrf`、`iat`、`exp`；每次请求都查询用户，已停用用户的旧 Token 立即失效。初期不实现刷新 Token，过期后重新登录。
3. **Cookie + CSRF 双重校验。** 登录设置 `sas_qa_access`（HttpOnly）及返回 `csrfToken`；前端仅把 CSRF 值保存在 Pinia 内存，所有 POST/PUT/DELETE 用 `X-CSRF-Token` 发送。后端只接受与 JWT claim 相同的 CSRF 值。GET 和 SSE 不要求 CSRF。
4. **所有历史数据迁移给首次管理员。** 已存在的无所有者记录、文档在首次管理员创建后写入该管理员 ID，避免旧项目数据变成任何登录用户均可见。
5. **公开端点仅保留健康检查、登录、登出和当前用户查询。** 文档、解析、记录、问卷、下载、导出、重解析、SSE 均需要当前有效用户。

## 文件结构

| 文件 | 责任 |
| --- | --- |
| `backend/requirements.txt` | 添加 JWT 与 Argon2 密码哈希依赖。 |
| `backend/.env.example` | 记录认证密钥、Token 时长、Cookie 和首次管理员配置。 |
| `backend/app/core/config.py` | 读取并校验认证配置。 |
| `backend/app/models/user.py` | `UserModel` 数据库实体。 |
| `backend/app/models/record.py`、`backend/app/models/document.py` | 增加数据所有者字段与索引。 |
| `backend/app/core/database.py` | 增量迁移所有权列，启动时创建/迁移首次管理员。 |
| `backend/app/schemas/auth.py` | 登录、用户和会话响应 Schema。 |
| `backend/app/services/auth_service.py` | 密码哈希、JWT 签发/解码、CSRF 与用户查询。 |
| `backend/app/api/v1/dependencies/auth.py` | `get_current_user`、`require_csrf`、资源归属检查依赖。 |
| `backend/app/api/v1/endpoints/auth.py` | 登录、登出、`/me` 接口。 |
| `backend/app/api/v1/router.py`、`backend/app/main.py` | 注册认证路由与安全 CORS。 |
| `backend/app/services/document_service.py`、`backend/app/services/record_service.py` | 所有读取、上传、重命名、删除、解析资源按 `owner_id` 过滤。 |
| `backend/app/api/v1/endpoints/{documents,parse,records,questionnaire}.py` | 注入认证依赖、传递用户 ID、拒绝越权访问。 |
| `backend/app/commands/create_user.py` | 管理员在无公开注册页时创建/停用用户的 CLI。 |
| `src/types/auth.ts`、`src/stores/useAuthStore.ts` | 登录用户、初始化会话、登录、登出状态。 |
| `src/api/index.ts` | 统一 Cookie、CSRF Header、401 处理及 SSE 凭据。 |
| `src/views/LoginView.vue` | 登录页。 |
| `src/router/index.ts`、`src/main.ts` | 路由保护与应用启动时会话初始化。 |
| `src/components/common/UserAvatarMenu.vue`、`src/components/workbench/WorkbenchNavbar.vue` | 显示真实用户名与退出登录。 |
| `backend/tests/test_auth.py`、`backend/tests/test_resource_ownership.py`、`backend/tests/test_auth_migration.py` | 登录、Token、CSRF、迁移和跨用户隔离回归测试。 |

## 实施任务

### Task 1: 建立认证配置、依赖和用户模型

**Files:**
- Modify: `backend/requirements.txt`
- Modify: `backend/.env.example`
- Modify: `backend/app/core/config.py`
- Create: `backend/app/models/user.py`
- Modify: `backend/app/models/__init__.py`
- Test: `backend/tests/test_auth_migration.py`

- [ ] **Step 1: 先写失败测试，描述首次启动必须具备可登录管理员。**

```python
async def test_bootstrap_admin_is_created_once(session, monkeypatch):
    monkeypatch.setattr(settings, 'AUTH_BOOTSTRAP_USERNAME', 'admin')
    monkeypatch.setattr(settings, 'AUTH_BOOTSTRAP_PASSWORD', 'correct horse battery staple')
    await AuthService.ensure_bootstrap_admin(session)
    user = await AuthService.get_user_by_username(session, 'admin')
    assert user is not None
    assert user.is_active is True
    assert AuthService.verify_password('correct horse battery staple', user.password_hash)
```

- [ ] **Step 2: 运行测试确认失败。**

Run: `rtk python -c "import sys,pytest; sys.path.insert(0,'.'); raise SystemExit(pytest.main(['-q','backend/tests/test_auth_migration.py::test_bootstrap_admin_is_created_once']))"`

Expected: FAIL，因为 `AuthService`、用户表和认证配置尚不存在。

- [ ] **Step 3: 添加依赖和配置。**

在 `backend/requirements.txt` 添加：

```text
PyJWT>=2.10.0
pwdlib[argon2]>=0.2.1
```

在 `Settings` 中添加并在启动时拒绝不安全配置：

```python
AUTH_JWT_SECRET: str = os.getenv('AUTH_JWT_SECRET', '')
AUTH_TOKEN_EXPIRE_MINUTES: int = int(os.getenv('AUTH_TOKEN_EXPIRE_MINUTES', '60'))
AUTH_COOKIE_SECURE: bool = os.getenv('AUTH_COOKIE_SECURE', 'false').lower() in ('true', '1', 'yes')
AUTH_BOOTSTRAP_USERNAME: str = os.getenv('AUTH_BOOTSTRAP_USERNAME', '')
AUTH_BOOTSTRAP_PASSWORD: str = os.getenv('AUTH_BOOTSTRAP_PASSWORD', '')
```

要求 `AUTH_JWT_SECRET` 至少 32 字符、首次库为空时 bootstrap 用户名非空且密码至少 12 字符。`.env.example` 只放占位符和生成命令，绝不放真实密钥：

```text
AUTH_JWT_SECRET=replace-with-python-secrets-token_urlsafe-48
AUTH_TOKEN_EXPIRE_MINUTES=60
AUTH_COOKIE_SECURE=false
AUTH_BOOTSTRAP_USERNAME=admin
AUTH_BOOTSTRAP_PASSWORD=replace-with-a-12-character-or-longer-password
```

- [ ] **Step 4: 实现用户模型并注册。**

```python
class UserModel(Base):
    __tablename__ = 'users'
    id = Column(String(64), primary_key=True)
    username = Column(String(64), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_at = Column(DateTime, default=datetime.datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.datetime.utcnow,
                        onupdate=datetime.datetime.utcnow, nullable=False)
```

在 `backend/app/models/__init__.py` 导入 `UserModel`，使现有 `Base.metadata.create_all` 能创建表。

- [ ] **Step 5: 运行测试确认通过。**

Run: 与 Step 2 相同。

Expected: PASS。

### Task 2: 实现密码、JWT、当前用户和 CSRF 依赖

**Files:**
- Create: `backend/app/schemas/auth.py`
- Create: `backend/app/services/auth_service.py`
- Create: `backend/app/api/v1/dependencies/auth.py`
- Test: `backend/tests/test_auth.py`

- [ ] **Step 1: 写失败测试，固定 Token 的有效、过期和禁用用户语义。**

```python
def test_access_token_rejects_tampering_and_expiry():
    token = AuthService.create_access_token('user-1', 'alice', csrf='csrf-value', expires_minutes=-1)
    with pytest.raises(AuthenticationError, match='已过期'):
        AuthService.decode_access_token(token)
    with pytest.raises(AuthenticationError):
        AuthService.decode_access_token(token + 'x')

async def test_current_user_rejects_disabled_account(client, disabled_user):
    token = AuthService.create_access_token(disabled_user.id, disabled_user.username, csrf='csrf')
    response = await client.get('/api/v1/auth/me', cookies={'sas_qa_access': token})
    assert response.status_code == 403
```

- [ ] **Step 2: 运行测试确认失败。**

Run: `rtk python -c "import sys,pytest; sys.path.insert(0,'.'); raise SystemExit(pytest.main(['-q','backend/tests/test_auth.py']))"`

Expected: FAIL，因为 JWT、依赖和认证路由尚不存在。

- [ ] **Step 3: 定义认证请求和响应。**

```python
class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)

class AuthUserResponse(BaseModel):
    id: str
    username: str

class LoginResponse(BaseModel):
    user: AuthUserResponse
    csrfToken: str
    expiresIn: int
```

- [ ] **Step 4: 实现 `AuthService`。**

使用 `PasswordHash.recommended()` 创建全局 Argon2 哈希器；`hash_password`、`verify_password` 必须只返回布尔结果。JWT 固定使用 HS256，payload 必须含 `sub`、`username`、`csrf`、`iat`、`exp`；解码时要求这些 claims、验证签名和有效期。无效、篡改与过期 Token 一律映射为不泄漏细节的 `401 未登录或登录已失效`，服务端日志可保留具体原因。

- [ ] **Step 5: 实现依赖。**

```python
async def get_current_user(
    request: Request, db: AsyncSession = Depends(get_db),
) -> UserModel:
    token = request.cookies.get('sas_qa_access')
    claims = AuthService.decode_access_token_or_401(token)
    user = await AuthService.get_user_by_id(db, claims['sub'])
    if user is None:
        raise HTTPException(401, '未登录或登录已失效')
    if not user.is_active:
        raise HTTPException(403, '当前用户已被停用')
    request.state.auth_claims = claims
    return user

async def require_csrf(
    request: Request,
    _current_user: UserModel = Depends(get_current_user),
) -> None:
    if request.method in {'GET', 'HEAD', 'OPTIONS'}:
        return
    claims = request.state.auth_claims
    if not secrets.compare_digest(request.headers.get('X-CSRF-Token', ''), claims['csrf']):
        raise HTTPException(403, 'CSRF 校验失败')
```

将需要写入数据的 endpoint 依赖写成 `current_user: UserModel = Depends(get_current_user)` 与 `_csrf: None = Depends(require_csrf)`。`require_csrf` 自己依赖 `get_current_user`，FastAPI 会在同一请求中缓存该依赖的结果，因此不依赖参数声明顺序。

- [ ] **Step 6: 重跑认证测试。**

Run: 与 Step 2 相同。

Expected: PASS。

### Task 3: 添加登录、登出、当前用户接口并安全配置 CORS

**Files:**
- Create: `backend/app/api/v1/endpoints/auth.py`
- Modify: `backend/app/api/v1/router.py`
- Modify: `backend/app/main.py`
- Test: `backend/tests/test_auth.py`

- [ ] **Step 1: 扩展失败测试，覆盖登录与 Cookie 属性。**

```python
async def test_login_sets_httponly_token_and_returns_csrf(client, active_user):
    response = await client.post('/api/v1/auth/login', json={
        'username': active_user.username, 'password': 'known password value',
    })
    assert response.status_code == 200
    assert response.json()['user']['username'] == active_user.username
    assert response.json()['csrfToken']
    assert 'HttpOnly' in response.headers['set-cookie']
    assert 'sas_qa_access=' in response.headers['set-cookie']

async def test_login_uses_one_error_for_unknown_user_and_wrong_password(client):
    for body in ({'username': 'missing', 'password': 'x'}, {'username': 'admin', 'password': 'wrong'}):
        response = await client.post('/api/v1/auth/login', json=body)
        assert response.status_code == 401
        assert response.json()['detail'] == '用户名或密码错误'
```

- [ ] **Step 2: 运行该测试确认失败。**

Run: `rtk python -c "import sys,pytest; sys.path.insert(0,'.'); raise SystemExit(pytest.main(['-q','backend/tests/test_auth.py::test_login_sets_httponly_token_and_returns_csrf','backend/tests/test_auth.py::test_login_uses_one_error_for_unknown_user_and_wrong_password']))"`

Expected: FAIL，因为 `/auth/login` 尚未注册。

- [ ] **Step 3: 实现认证路由。**

```python
@router.post('/login', response_model=LoginResponse)
async def login(payload: LoginRequest, response: Response, db: AsyncSession = Depends(get_db)):
    user = await AuthService.authenticate(db, payload.username, payload.password)
    if user is None:
        raise HTTPException(401, '用户名或密码错误')
    csrf = secrets.token_urlsafe(32)
    token = AuthService.create_access_token(user.id, user.username, csrf)
    response.set_cookie('sas_qa_access', token, httponly=True,
        secure=settings.AUTH_COOKIE_SECURE, samesite='lax', max_age=settings.AUTH_TOKEN_EXPIRE_MINUTES * 60,
        path='/api/v1')
    return LoginResponse(user=AuthUserResponse(id=user.id, username=user.username), csrfToken=csrf,
                         expiresIn=settings.AUTH_TOKEN_EXPIRE_MINUTES * 60)
```

`POST /auth/logout` 清除 Cookie，`GET /auth/me` 返回 `AuthUserResponse`。在 `router.py` 注册 `/auth`；CORS 改为显式 `settings.CORS_ORIGINS`，禁止 `*` 与 `allow_credentials=True` 同时出现，允许 `X-CSRF-Token` 请求头与 Cookie 凭据。

- [ ] **Step 4: 运行全部认证 API 测试。**

Run: `rtk python -c "import sys,pytest; sys.path.insert(0,'.'); raise SystemExit(pytest.main(['-q','backend/tests/test_auth.py']))"`

Expected: PASS。

### Task 4: 迁移资源所有权并隔离服务层数据

**Files:**
- Modify: `backend/app/models/record.py`
- Modify: `backend/app/models/document.py`
- Modify: `backend/app/core/database.py`
- Modify: `backend/app/services/record_service.py`
- Modify: `backend/app/services/document_service.py`
- Create: `backend/app/commands/create_user.py`
- Test: `backend/tests/test_auth_migration.py`
- Test: `backend/tests/test_resource_ownership.py`

- [ ] **Step 1: 写失败测试，定义跨用户不可见和旧数据迁移。**

```python
async def test_record_service_only_lists_its_owner_records(session, alice, bob, record_factory):
    await record_factory(session, owner_id=alice.id, record_id='rec-alice')
    await record_factory(session, owner_id=bob.id, record_id='rec-bob')
    records = await RecordService.get_all_records(session, owner_id=alice.id)
    assert [record.id for record in records] == ['rec-alice']

async def test_legacy_unowned_rows_are_assigned_to_bootstrap_admin(session, bootstrap_user, legacy_record):
    await migrate_legacy_ownership(session, bootstrap_user.id)
    await session.refresh(legacy_record)
    assert legacy_record.owner_id == bootstrap_user.id
```

- [ ] **Step 2: 运行测试确认失败。**

Run: `rtk python -c "import sys,pytest; sys.path.insert(0,'.'); raise SystemExit(pytest.main(['-q','backend/tests/test_resource_ownership.py','backend/tests/test_auth_migration.py']))"`

Expected: FAIL，因为模型和 Service 方法尚无 `owner_id`。

- [ ] **Step 3: 添加字段与启动迁移。**

在 `HistoryRecordModel` 和 `DocumentModel` 添加：

```python
owner_id = Column(String(64), nullable=True, index=True, comment='所属用户 ID')
```

`QuestionnaireModel` 不重复保存 owner；它始终通过唯一 `record_id` 检查所属记录。`database.py` 增加 `_migrate_auth_columns(sync_conn)`：用 inspector 检查 `owner_id`，缺失时分别 `ALTER TABLE history_records ADD COLUMN owner_id VARCHAR(64) NULL` 与 `ALTER TABLE documents ADD COLUMN owner_id VARCHAR(64) NULL`，并创建索引。`init_db` 在迁移后异步调用 `AuthService.ensure_bootstrap_admin`，将 `owner_id IS NULL` 的历史记录更新为该管理员，再按 `record_id` 回填文档；没有记录关联的旧文档也归该管理员。

- [ ] **Step 4: 将用户 ID 贯穿 Service 方法。**

将下列公开服务方法要求 `owner_id: str`：

```python
RecordService.get_all_records(db, owner_id, status=None, keyword=None)
RecordService.get_record_by_id(db, record_id, owner_id)
RecordService.rename_record(db, record_id, owner_id, new_name)
RecordService.delete_record(db, record_id, owner_id)
RecordService.get_document_content(db, record_id, owner_id)
RecordService.get_document_model(db, record_id, owner_id)
DocumentService.handle_upload(db, upload_file, owner_id, create_record=True)
DocumentService.get_document_by_id(db, doc_id, owner_id)
DocumentService.list_documents(db, owner_id, limit=20, offset=0)
DocumentService.delete_document(db, doc_id, owner_id)
```

所有 `select` 使用 `where(Model.owner_id == owner_id)`。上传新建历史记录和文档时均写入 `owner_id`。按 hash 的重复文件可复用同一物理路径，但不得复用另一用户的文档元数据或返回它的记录 ID。

- [ ] **Step 5: 添加受控用户创建命令。**

`python -m backend.app.commands.create_user --username alice --password '...'` 使用 `getpass` 作为无 `--password` 时的输入，拒绝少于 12 字符的密码和重复用户名；`--deactivate alice` 将 `is_active=False`。命令不打印密码或 Token。

- [ ] **Step 6: 运行迁移和隔离测试。**

Run: 与 Step 2 相同。

Expected: PASS。

### Task 5: 为全部业务 API 加入认证、CSRF 与归属检查

**Files:**
- Modify: `backend/app/api/v1/endpoints/documents.py`
- Modify: `backend/app/api/v1/endpoints/parse.py`
- Modify: `backend/app/api/v1/endpoints/records.py`
- Modify: `backend/app/api/v1/endpoints/questionnaire.py`
- Test: `backend/tests/test_resource_ownership.py`

- [ ] **Step 1: 写失败的端到端测试。**

```python
async def test_business_endpoints_require_login(client):
    for method, url in [('get', '/api/v1/records'), ('post', '/api/v1/parse/upload'),
                        ('get', '/api/v1/questionnaire/rec-any/export?format=json')]:
        response = await getattr(client, method)(url)
        assert response.status_code == 401

async def test_user_cannot_read_or_export_another_users_record(client, alice_session, bob_record):
    response = await client.get(f'/api/v1/records/{bob_record.id}', cookies=alice_session.cookies)
    assert response.status_code == 404
    response = await client.get(f'/api/v1/questionnaire/{bob_record.id}/export?format=json', cookies=alice_session.cookies)
    assert response.status_code == 404
```

- [ ] **Step 2: 运行测试确认失败。**

Run: `rtk python -c "import sys,pytest; sys.path.insert(0,'.'); raise SystemExit(pytest.main(['-q','backend/tests/test_resource_ownership.py::test_business_endpoints_require_login','backend/tests/test_resource_ownership.py::test_user_cannot_read_or_export_another_users_record']))"`

Expected: FAIL，因为当前业务接口允许匿名和跨记录访问。

- [ ] **Step 3: 注入身份和写操作 CSRF。**

每个 endpoint 从 `current_user: UserModel = Depends(get_current_user)` 得到用户。GET 使用 owner filter，找不到返回 404；POST/PUT/DELETE 额外声明 `_csrf: None = Depends(require_csrf)`。上传和重解析将 `current_user.id` 传到 Service。

对 `parse/progress/{task_id}`，先解析 task 对应的 `record_id`，再调用 `RecordService.get_record_by_id(db, record_id, current_user.id)`；无权时 404，之后才创建 `EventSourceResponse`。这样不能用 task ID 订阅他人的进度。

- [ ] **Step 4: 验证 CSRF。**

```python
async def test_mutation_requires_csrf_even_with_valid_login(client, authenticated_cookie):
    response = await client.delete('/api/v1/records/rec-owned', cookies=authenticated_cookie)
    assert response.status_code == 403
```

随后带 JWT claim 中的 `X-CSRF-Token` 重试，断言请求进入资源所有权检查。

- [ ] **Step 5: 运行 API 隔离测试。**

Run: `rtk python -c "import sys,pytest; sys.path.insert(0,'.'); raise SystemExit(pytest.main(['-q','backend/tests/test_resource_ownership.py']))"`

Expected: PASS。

### Task 6: 前端统一携带凭据并增加登录页与会话状态

**Files:**
- Create: `src/types/auth.ts`
- Create: `src/stores/useAuthStore.ts`
- Create: `src/views/LoginView.vue`
- Modify: `src/api/index.ts`
- Modify: `src/router/index.ts`
- Modify: `src/main.ts`
- Modify: `src/components/common/UserAvatarMenu.vue`
- Modify: `src/components/workbench/WorkbenchNavbar.vue`
- Modify: `src/types/index.ts`

- [ ] **Step 1: 写前端类型和认证 Store 的最小失败测试。**

新增 `src/stores/useAuthStore.test.ts`，用 Vitest 验证：`initialize()` 收到 `/auth/me` 的用户时进入已登录状态；401 时清空用户；`logout()` 后路由跳转 `/login`。先在 `package.json` 增加：

```json
"test": "vitest run"
```

Run: `rtk pnpm test src/stores/useAuthStore.test.ts`

Expected: FAIL，因为 Store 尚不存在。

- [ ] **Step 2: 在 API 客户端实现唯一请求入口。**

`apiFetch(path, init={})` 必须合并：

```ts
credentials: 'include',
headers: {
  ...init.headers,
  ...(csrfToken && !['GET', 'HEAD'].includes((init.method || 'GET').toUpperCase())
    ? { 'X-CSRF-Token': csrfToken } : {})
}
```

登录调用不带 CSRF；成功后把 `csrfToken` 仅保存在 auth store 内存。替换 `src/api/index.ts` 的所有 `fetch`，`EventSource` 改为 `new EventSource(url, { withCredentials: true })`。响应 401 时触发 auth store 清理并由路由跳登录，保留当前 URL 作为 `redirect` 参数。

- [ ] **Step 3: 实现登录与路由保护。**

登录页只含用户名、密码、错误提示和提交按钮；成功后去 `redirect` 或 `/workbench`。路由元数据：`/login` 为 `publicOnly`，`/`、`/workbench`、`/history`、`/preview/:id` 标为 `requiresAuth`。`router.beforeEach` 等待 `authStore.initialize()` 一次后：未登录访问受保护页跳 `/login?redirect=...`；已登录访问 `/login` 跳 `/workbench`。

- [ ] **Step 4: 将用户菜单从静态演示信息改为真实会话。**

```vue
<p class="text-sm font-bold text-slate-800 truncate">{{ auth.user?.username }}</p>
<button @click="auth.logout()">退出登录</button>
```

移除“重置演示数据”以及写 `localStorage.clear()` 的行为，不能在退出登录时清除无关浏览器数据。

- [ ] **Step 5: 运行前端认证测试和构建。**

Run: `rtk pnpm test src/stores/useAuthStore.test.ts && rtk pnpm build`

Expected: 认证 Store 测试 PASS，Vite 构建 PASS。

### Task 7: 完整回归、配置验收与安全验收

**Files:**
- Modify: `README.md`
- Modify: `backend/README.md`
- Test: `backend/tests/test_auth.py`
- Test: `backend/tests/test_resource_ownership.py`
- Test: `backend/tests/test_auth_migration.py`

- [ ] **Step 1: 更新运行文档。**

说明首次启动前必须设置 `AUTH_JWT_SECRET`、`AUTH_BOOTSTRAP_USERNAME`、`AUTH_BOOTSTRAP_PASSWORD`；列出生成密钥命令：

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

说明开发环境 `AUTH_COOKIE_SECURE=false`，HTTPS 部署必须为 `true`；说明创建用户命令、60 分钟会话时长和既有数据迁移给 bootstrap 管理员的规则。

- [ ] **Step 2: 运行后端全量测试。**

Run: `rtk python -c "import sys,pytest; sys.path.insert(0,'.'); raise SystemExit(pytest.main(['-q','backend/tests']))"`

Expected: 全部通过；原有匿名 API 测试需更新为先取得登录 Cookie 与 CSRF Token，不能通过移除断言来掩盖认证行为。

- [ ] **Step 3: 进行浏览器验收。**

1. 未登录访问 `/workbench`，确认跳转登录页。
2. 错误用户名和密码只显示“用户名或密码错误”。
3. 正确登录后可上传、查看本人历史、打开预览和导出。
4. 用第二个用户登录，确认看不到第一个用户的记录；直接输入其 `rec-...`、`doc-...` 和 SSE task URL 均为 404。
5. 删除 Cookie 或等待 Token 过期，确认下一次业务请求跳登录；退出后不能再访问受保护页面。
6. 检查浏览器存储，确认访问 JWT 不在 localStorage 或 sessionStorage，且登录 Cookie 标记 HttpOnly。

- [ ] **Step 4: 提交。**

```bash
git add backend src README.md AUTHENTICATION_IMPLEMENTATION_PLAN.md
git commit -m "feat: add authenticated user workspaces"
```

## 计划自检

- 覆盖登录、密码校验、Token 签名/过期校验、用户启用校验、CSRF、前端路由保护与退出登录。
- 覆盖最关键的访问控制缺口：记录、文档、问卷、导出、重解析及 SSE 均按用户所有权检查。
- 明确了无迁移框架时的旧数据迁移路径，避免升级后历史数据丢失或公开。
- 未包含公开注册、找回密码、刷新 Token、用户管理 UI、SSO 和角色权限；这些不属于当前“登录和用户校验”的必要范围。

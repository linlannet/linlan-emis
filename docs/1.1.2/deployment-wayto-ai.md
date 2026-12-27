# v1.1.2 FastAPI 部署到 wayto.ai/emis 记录

> 日期：2026-12-24
> 部署目标：`https://wayto.ai/emis/api/***`（cPanel app_uri=`/emis`）
> 对应实现：`fastapi/`（v1.1.2）+ 本地 5 处补丁
> 关联文档：`docs/1.1.2/release-notes.md`、`docs/1.1.2/design.md`、`docs/1.1.2/spec.md`

---

## 一、部署事实（已上线）

| 项 | 值 |
|---|---|
| 应用目录 | `/home/waytoai/apps/wayto-emis/` |
| Web 挂载 | `/home/waytoai/public_html/emis/.htaccess`（`PassengerAppRoot` + `PassengerBaseURI /emis`）+ `passenger_wsgi.py` |
| Python 运行时 | `/home/waytoai/virtualenv/apps/wayto-api/3.12/bin/python`（复用 wayto-api venv，补装 `httpx 0.29.0`） |
| WSGI 入口 | `wsgi.py` → `a2wsgi.ASGIMiddleware(create_app())` |
| 数据库 | 复用 `waytoai_wtdb10`（localhost:3306），新建 8 张表：`emis_tenant` / `emis_user` / `emis_federated_identity` / `emis_auth_audit` / `emis_federated_audit` + `oauth2_registered_client` / `oauth2_authorization` / `oauth2_authorization_consent` |
| 环境变量文件 | `/home/waytoai/apps/wayto-emis/.env`（0600），复用 wayto 的 DB 凭据与 64 字节 `EMIS_JWT_SECRET` |
| 版本 | `linlan-emis (FastAPI v1.1.2)`，11 个端点 |

### 关键环境变量

```bash
EMIS_DB_URL=mysql+pymysql://<USER>:<PWD>@localhost:3306/waytoai_wtdb10?charset=utf8mb4
EMIS_DB_USERNAME=<USER>
EMIS_DB_PASSWORD=<PWD>
EMIS_JWT_SECRET=<与 wayto-api 共享，>=32B>
EMIS_CORS_ORIGINS=https://wayto.ai
# 必须覆盖 Cookie 路径，否则 /emis 下回调收不到 state Cookie（40111）
EMIS_FEDERATED_COOKIE_PATH=/emis/api/auth/federated
EMIS_FEDERATED_REDIRECT_WHITELIST=https://wayto.ai/login/callback
# 联合登录（待注入真实凭证后置为 true）
EMIS_FEDERATED_GITHUB_ENABLED=false
EMIS_FEDERATED_GITHUB_REDIRECT_URI=https://wayto.ai/emis/api/auth/federated/github/callback
EMIS_FEDERATED_WECHAT_ENABLED=false
EMIS_FEDERATED_WECHAT_REDIRECT_URI=https://wayto.ai/emis/api/auth/federated/wechat/callback
```

> 说明：数据库由原计划的独立库 `emisdb_2.0` 调整为同实例复用 `waytoai_wtdb10`（与 wayto.ai 业务表隔离，仅新建 `emis_*` / `oauth2_*` 表），避免多库凭据分散。`schema.sql` 全部为 `CREATE TABLE IF NOT EXISTS`，可幂等执行。

## 二、本次对 EMIS 源码的改动（5 处 FastAPI 补丁）

以下改动位于本地 `fastapi/` 工作区（未提交到远端 `d87d17a`），已同步部署到 `/home/waytoai/apps/wayto-emis/`：

| 文件 | 改动 | 目的 |
|---|---|---|
| `app/config.py` | 新增 `fed_state_cookie_path` 字段与 `EMIS_FEDERATED_COOKIE_PATH` 读取（默认 `/api/auth/federated`） | 支持 `/emis` 子路径部署时覆盖 state Cookie 路径，避免回调 40111 |
| `app/state.py` | `write_cookie` 的 `path` 改用 `get_settings().fed_state_cookie_path` | 使 Cookie 路径与部署 app_uri 一致 |
| `app/security.py` | `create_token` 增加可选 `email` 参数，写入 JWT `email` claim | 联合登录用户邮箱透传给 wayto.ai |
| `app/services/user_service.py` | `_to_login` 调 `create_token` 时传 `email=user.email` | 本地登录同样带邮箱 claim |
| `app/services/federated_service.py` | 新增 `with_token_fragment()`；`_issue_login` 传 `email=user.email`；redirect 回调改为 `with_token_fragment(target, response.token)` | redirect 回调把 JWT 放进 `#access_token=` fragment：不随请求发往服务器、不进访问日志，供 wayto.ai 前端落盘 |

配套新增测试：`fastapi/tests/test_federated_redirect.py`（redirect fragment + Cookie path）、`fastapi/tests/test_jwt_claims_contract.py`（含 email claim）。

> Java 侧 `backend/` 同步存在 header-trust 默认 false、cookie-path 配置与 schema 调整，见工作区 diff；本批次线上运行的是 FastAPI 实现，Java 侧保持契约等价。

## 三、端点与验证

线上挂载于 `/emis/api/***`（11 个端点）：

```
POST   /emis/api/auth/login
POST   /emis/api/auth/register
GET    /emis/api/auth/me
DELETE /emis/api/auth/user/{user_id}
GET    /emis/api/auth/federated/{provider}/authorize
GET    /emis/api/auth/federated/{provider}/bind/authorize
GET    /emis/api/auth/federated/{provider}/callback
GET    /emis/api/auth/federated/bindings
DELETE /emis/api/auth/federated/bindings/{binding_id}
GET    /emis/api/auth/federated/providers
GET    /emis/api/auth/federated/wechat/in-app-browser-guide
GET    /emis/health          # 应用健康（/health，不含 /api 前缀）
GET    /emis/docs            # Swagger
GET    /emis/openapi.json    # OpenAPI
```

上线验证结果（2026-12-24）：

| 检查 | 结果 |
|---|---|
| `/emis/health` | 200 `status: ok` |
| `/emis/openapi.json` | 11 个 auth 端点完整 |
| `/emis/api/auth/federated/providers` | 401「未登录」（鉴权正常） |
| `/emis/api/auth/federated/github/authorize` | 50300「该登录方式已停用」（GitHub 未启用，符合预期） |
| `/api/health`（wayto 原后端） | 200，未受影响 |

## 四、GitHub 授权登录申请与启用

### 4.1 申请 OAuth App
1. 登录 GitHub → 右上角头像 → **Settings** → 左侧 **Developer settings** → **OAuth Apps** → **New OAuth App**。
2. 填写：
   - **Application name**：如 `wayto.ai`
   - **Homepage URL**：`https://wayto.ai`
   - **Authorization callback URL**：`https://wayto.ai/emis/api/auth/federated/github/callback`（必须与 `EMIS_FEDERATED_GITHUB_REDIRECT_URI` 完全一致）
3. 点 **Register application**，生成 **Client ID**；点 **Generate a new client secret** 生成 **Client Secret**（仅显示一次，妥善保存）。
4. 无需创建 GitHub App：FastAPI 的 `GitHubProvider.exchange` 使用标准 OAuth App 的 `client_id/client_secret` 换 token + PKCE S256；`EMIS_FEDERATED_GITHUB_APP_ID` / `PRIVATE_KEY_PATH` 为可选探针字段，主流程用不到。

### 4.2 注入配置并启用
在 `/home/waytoai/apps/wayto-emis/.env` 写入：

```bash
EMIS_FEDERATED_GITHUB_ENABLED=true
EMIS_FEDERATED_GITHUB_CLIENT_ID=<Client ID>
EMIS_FEDERATED_GITHUB_CLIENT_SECRET=<Client Secret>
EMIS_FEDERATED_GITHUB_REDIRECT_URI=https://wayto.ai/emis/api/auth/federated/github/callback
```

重启 Passenger 应用（`touch /home/waytoai/apps/wayto-emis/tmp/restart.txt` 或 cPanel Restart）后生效。

### 4.3 联调验收
1. `GET /emis/api/auth/federated/providers` → `github` 显示 `enabled=true`、`configured=true`。
2. 前端 `LoginView` 点「使用 GitHub 登录」→ 跳 `https://wayto.ai/emis/api/auth/federated/github/authorize?response_mode=redirect&redirect_uri=https://wayto.ai/login/callback`。
3. GitHub 授权 → 回 EMIS callback → 302 到 `https://wayto.ai/login/callback#access_token=<JWT>`。
4. `emis_user` + `emis_federated_identity` 落库，`emis_auth_audit` / `emis_federated_audit` 有记录；`GET /emis/api/auth/me` 带 token 返回用户信息。

## 五、前端配合项
- `frontend/src/api/index.ts` 的 `AUTH_BASE` 当前默认 `https://linlan.net/emis`，需改为 `https://wayto.ai/emis`（或构建时注入 `VITE_AUTH_URL=https://wayto.ai/emis`）。
- `LoginView.vue` 与 `AuthCallbackView.vue` 已按 EMIS 对接改造（跳绝对地址 + `sessionStorage` 保存回跳 + 读 `#access_token` fragment），无需改逻辑。

## 六、体验租户幂等播种（2026-12-28 补记）

**现象**：GitHub 授权成功后自动开户报 `40314 体验通道已关闭，请联系管理员`。

**根因**：`federated_service.provision` 要求 `emis_tenant` 中存在 `tenant_id = EMIS_FEDERATED_PROVISIONING_DEFAULT_TENANT_ID`（默认 `2`）、`status='0'` 的体验租户。Java 版由 `DataInitializer.seedExperienceTenant()` 启动时幂等播种 `(2, '体验租户', '0')`，但 wayto.ai 只部署 FastAPI、无 Java 进程，`schema.sql` 也只建表不带种子行，空库导致查不到租户。

**修复**（对齐 Java 播种语义，仅告警、不阻断启动）：
- `fastapi/app/database.py` 新增 `seed_experience_tenant()`：按 `tenant_name='体验租户'` 幂等查询，不存在则插入 `emis_tenant (2, '体验租户', '0', NOW())`，主键冲突只告警。
- `fastapi/app/main.py` 在 `lifespan` 中 `check_connectivity()` 之后调用 `seed_experience_tenant()`。
- **cPanel 适配**：`a2wsgi.ASGIMiddleware` 的 `lifespan` 分支仅空回应 `lifespan.startup.complete`，不会真正执行 FastAPI lifespan。故在 `wsgi.py` 启动时显式调用一次 `seed_experience_tenant()`（`try/except` 包裹，仅告警不阻断），保证 LSWSGI 环境生效；标准 ASGI 部署（uvicorn 等）仍由 lifespan 负责。

**线上配置**：`EMIS_FEDERATED_PROVISIONING_DEFAULT_TENANT_ID=2`、`EMIS_REGISTER_DEFAULT_TENANT_ID=2`；`emis_tenant` 清空后触发请求自动补回，`SELECT tenant_id, tenant_name, status FROM emis_tenant` 确认为 `((2, '体验租户', '0'),)`。

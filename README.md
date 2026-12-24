# linlan-emis（BuddyOne）

> 企业多租户身份认证与访问管理中台（IAM/SSO）。统一账号、多租户、OAuth2/OIDC 登录与基础角色。
> 技术栈与 dsh-java 对齐：Spring Boot 3.5.16 / Java 17 / MyBatis 3.0.5 / jjwt 0.12.6。
> **For AI**：[llms.txt](./llms.txt) · [AGENTS.md](./AGENTS.md)

linlan-emis（代号 **BuddyOne**）是独立部署的多租户身份与访问管理中台，作为 Linlan 产品家族的统一身份提供商（IdP/SSO）：DSH-Desktop 以 OIDC 公共客户端登录；dsh-java / linlan-xiaolan 作为 OAuth2 资源服务器消费其签发的 JWT。当前版本 **1.1.2**：Java 后端 v1.1.1 为身份事实来源，FastAPI v1.1.2 为契约等价的 Python 并存实现，用于 cPanel 上的 wayto.ai 集成。

- **仓库**：<https://github.com/linlannet/linlan-emis>
- **端口**：`8080`（H2 本地模式开箱即用）
- **许可**：见仓库根目录 LICENSE

---

## 功能

- **认证**：本地账号（用户名/密码，BCrypt）；**GitHub App + 微信扫码联合登录**（v1.1.0，按需启用）；OTP/短信/MFA（规划中）。
- **授权**：标准 **OAuth2 + OIDC** 授权服务器（spring-authorization-server 1.x），签发 access/refresh/id_token（JWT，JWKS 可验）；仅 Java 版提供 OIDC Provider 端点。
- **多租户**：`tenant_id` 内核 + `TenantContext` + 行级隔离。
- **基础角色**：`role_level`（0 主任 / 1 研究员 / 2 访客）作为跨产品统一语义。
- **默认失败拒绝**：`@RequiresRole` 与 `RoleInterceptor` 默认拒绝。
- **scope（v1.1.1）**：封闭字典 v1 + 角色映射配置化；缺 scope 返回 `40320`；可 `EMIS_SCOPE_ENABLED=false` 回滚。
- **FastAPI 并存实现（v1.1.2）**：11 个端点契约级复刻 Java v1.1.1，共用 `emisdb_2.0`，共享 JWT 密钥供 wayto.ai 本地验签；不新增端点、不做 OIDC Provider。

## 技术栈

（与 dsh-java 对齐）Spring Boot 3.5.16 · Java 17 · MyBatis 3.0.5 · jjwt 0.12.6 · spring-security-crypto（BCrypt）· spring-security-oauth2-authorization-server 1.x · MySQL（生产）/ H2（本地）。

FastAPI 实现（v1.1.2）：Python 3.12 · FastAPI · SQLAlchemy 2.x · PyMySQL · PyJWT · bcrypt · httpx · a2wsgi（WSGI 适配）；依赖均为纯 Python 包，适配 cPanel 无编译环境。

## 快速开始

### 构建

```bash
cd backend && mvn -q -DskipTests clean package
```

### TypeScript（server/，暂停）

`server/` 的最终定位是 **DeepSeek Harness 插件**，不是 Java 后端的 BFF。当前仅有临时骨架，**待后续按 DSH 插件协议重做**；现阶段请以 `backend/`（Java）为准。

TypeScript 工程（pnpm workspace、`packages/`、`tests/`、`package.json`、`tsconfig.base.json`、`pnpm-lock.yaml`）全部收敛在 `server/` 内：

```bash
cd server && pnpm install
cd server && pnpm build && pnpm -r build    # API + 共享包
cd server && pnpm -r test                   # Vitest
```

### FastAPI（v1.1.2，验证 / 本地开发）

```bash
cd fastapi
pip install -r requirements.txt
cp .env.example .env        # 填入真实值；禁止提交
uvicorn app.main:app --reload
curl http://localhost:8000/health
```

契约测试：`cd fastapi && pytest tests/`。生产通过 cPanel Python app 加载 `wsgi.py:application`（`a2wsgi`，`app_uri=/auth`）。

### 本地运行（H2，零外部依赖）

```bash
./scripts/start-local-jar.sh --build
```

启动后访问 http://localhost:8080 （H2 控制台 http://localhost:8080/h2-console）。

### 默认账号（DataInitializer 播种）

| 用户 | 密码 | role_level |
|---|---|---|
| admin | admin123 | 0（主任，可注销他人） |
| guest | guest123 | 2（普通用户） |

### 主要接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/auth/login` | `{ userName, password }` -> `Result<LoginResponse>`（Java 8080；TS 8091 同路径转发） |
| POST | `/api/auth/register` | 注册（忽略请求体 `tenantId`，落体验租户 2） |
| GET | `/api/auth/me` | 当前用户 |
| DELETE | `/api/auth/user/{id}` | 注销用户（需 roleLevel=0） |
| GET | `/api/auth/federated/{provider}/authorize` | 发起联合登录（`github` / `wechat`；`response_mode=redirect\|json`） |
| GET | `/api/auth/federated/{provider}/bind/authorize` | 已登录用户发起绑定（目标只取会话身份） |
| GET | `/api/auth/federated/{provider}/callback` | 统一回调（登录/绑定由服务端 state 决定） |
| GET | `/api/auth/federated/bindings` | 当前用户绑定列表（subject 掩码） |
| DELETE | `/api/auth/federated/bindings/{bindingId}` | 解绑（仅本人） |
| GET | `/api/auth/federated/providers` | provider 状态（需 roleLevel=0，仅三个布尔） |
| GET | `/h2-console` | H2 控制台（本地，生产关闭） |

#### 登出与令牌边界

- `POST /logout`：登出 **formLogin 浏览器会话**；`GET/POST /connect/logout`：OIDC RP-Initiated Logout，仅结束授权服务器会话。
- **HS256 平台 JWT 无状态**：签发后至 `exp`（默认 24h）前不可即时吊销；改密/停用需等待过期，重新登录获取新令牌。
- `POST /oauth2/introspect` 与 `POST /oauth2/revoke` **仅对 SAS 存储的令牌**有效；HS256 平台 JWT 在 introspect 中恒为 `active=false`，不可撤销。下游内省客户端默认关闭，需 `EMIS_OAUTH2_SEED_INTROSPECTOR_*` 显式开启。

### 联合登录（v1.1.0）

- **GitHub**：GitHub **App** 的 user-to-server 授权码换码（`ghu_` token）；身份主键为数字用户 ID，不使用 login/邮箱；不依赖 installation，不限制组织成员。App 私钥可选，仅服务端读取，缺失不阻断登录。
- **微信**：微信开放平台**网站应用扫码**（`snsapi_login`）；身份主键为 **unionid**，openid 仅记录最近一次；unionid 缺失直接拒绝（`40115`），不回退 openid。
- **首次登录**：无需管理员审批，直接落库；无本地账号时自动开户，默认落入 **体验租户（`tenant_id=2`）** + **体验角色（`role_level=2`）**。
- **冲突处理**：同邮箱/手机号命中既有账号时返回 `40910`，必须先本地登录后绑定，禁止静默合并。
- **令牌**：复用既有 HS256 平台 JWT（claims 与本地登录完全一致）；OIDC 侧仍为 RS256 + `/oauth2/jwks`。
- **微信内置浏览器**：检测到 `MicroMessenger` 时返回引导页，提示在系统浏览器打开，并保留账号密码登录兜底。
- **错误码**：`50300` 未配置 / `40110` 取消 / `40111` state 失效 / `40112` code 失效 / `40113` 身份缺失 / `40114` 配置被拒 / `40115` unionid 缺失 / `40310` 未绑定 / `40311` 停用 / `40312` 绑定冲突 / `40313` 最后登录方式 / `40314` 体验租户不可用 / `40320` scope 不足 / `40910` 邮箱冲突 / `42900` 限流 / `50200` 第三方异常。

### 1.1.1 安全基线与权限（已实施）

```bash
# 生产数据源（缺任一则启动失败）
export EMIS_DB_URL='jdbc:mysql://127.0.0.1:3306/emisdb_2.0?useUnicode=true&characterEncoding=UTF-8&serverTimezone=Asia/Shanghai&useSSL=false'
export EMIS_DB_USERNAME=<user>
export EMIS_DB_PASSWORD=<rotated-password>

# 平台 JWT（>=32 字节；轮换会使全部 HS256 令牌失效）
export EMIS_JWT_SECRET=<32B+ random>

# OIDC JWKS（生产 file 模式；standalone 默认 auto 临时密钥）
export EMIS_OAUTH2_JWK_MODE=file
export EMIS_OAUTH2_JWK_PRIVATE_KEY_PATH=/run/secrets/emis-jwk.pem

# scope（可一键回滚）
export EMIS_SCOPE_ENABLED=true
export EMIS_SCOPE_ROLE_MAPPING_LEVEL_2='openid profile tenant binding:read binding:write'

# 服务客户端（默认关闭；启用时 tenant-id 必填）
export EMIS_OAUTH2_SERVICE_CLIENT_ENABLED=false
export EMIS_OAUTH2_SERVICE_CLIENT_CLIENT_SECRET=
export EMIS_OAUTH2_SERVICE_CLIENT_TENANT_ID=2

# 仅可信代理才开启
export EMIS_RATE_LIMIT_TRUST_FORWARDED_FOR=false
```

- `scope` 字典：`openid`、`profile`、`tenant`、`binding:read`、`binding:write`、`user:read`、`audit:read`、`token:introspect`、`token:revoke`；`role_level` 0/1/2 分别映射，level-2 不含 audit/token 类。
- 缺失 scope 返回 `40320`；1.1.0 旧令牌无 `scope` 时按 `role_level` 兜底。
- 机器令牌（`client_credentials`）`sub=client_id`，**禁止访问 `/api/**`**，只能访问 SAS/业务约定的资源端点。

配置全部通过环境变量注入，仓库内 yml 不含密钥：

```bash
# 本地开发
export EMIS_FEDERATED_GITHUB_ENABLED=true
export EMIS_FEDERATED_GITHUB_CLIENT_ID=<GitHub App client_id>
export EMIS_FEDERATED_GITHUB_CLIENT_SECRET=<GitHub App client_secret>
export EMIS_FEDERATED_GITHUB_REDIRECT_URI=http://localhost:8080/api/auth/federated/github/callback

export EMIS_FEDERATED_WECHAT_ENABLED=true
export EMIS_FEDERATED_WECHAT_APP_ID=<开放平台网站应用 AppID>
export EMIS_FEDERATED_WECHAT_APP_SECRET=<AppSecret>
export EMIS_FEDERATED_WECHAT_REDIRECT_URI=http://localhost:8080/api/auth/federated/wechat/callback

# 生产部署在 https://wayto.ai/emis/（app_uri=/emis，FastAPI 版）
export EMIS_FEDERATED_GITHUB_REDIRECT_URI=https://wayto.ai/emis/api/auth/federated/github/callback
export EMIS_FEDERATED_WECHAT_REDIRECT_URI=https://wayto.ai/emis/api/auth/federated/wechat/callback
# 必须覆盖 Cookie 路径，否则回调收不到 state Cookie（40111）
export EMIS_FEDERATED_COOKIE_PATH=/emis/api/auth/federated
export EMIS_FEDERATED_REDIRECT_WHITELIST=https://wayto.ai/login/callback
export EMIS_CORS_ORIGINS=https://wayto.ai
```

> `redirect` 模式回调会把签发的 JWT 放到回跳地址的 fragment（`...#access_token=...`），供 wayto.ai 前端落盘；fragment 不进入服务器访问日志。微信开放平台「授权回调域名」需填 `wayto.ai`（若同时部署 `linlan.net/emis` 则填 `linlan.net`）。
> FastAPI 版已部署到 `https://wayto.ai/emis/api/***`，部署细节、5 处代码补丁与 GitHub OAuth App 申请步骤见 `docs/1.1.2/deployment-wayto-ai.md`。

> `emis.tenant.header-trust-enabled` 默认 `false`：不可信 `X-Role-Level` / `X-User-Id` / `X-Tenant-Id` 不再覆盖 JWT 身份；仅可信服务间链路可显式开启。

### v1.1.2 FastAPI 版本（与 Java v1.1.1 并存，不替换）

- **范围**：契约级复刻 11 个端点（账号认证 4 + 联合登录 7），路径、camelCase 字段、`Result<T>` 行为、错误码、Cookie、state、限流与 Java 逐项一致；TS contracts（`server/packages/contracts`）为 golden source，不改。
- **不做**：OIDC Provider 端点、用户管理后台、MFA/SCIM/LDAP/SAML、多副本 state 外置、Java `backend/` 与 `schema.sql` 改动、新增端点（需另立 1.1.3）。
- **数据**：固定 `emisdb_2.0`，SQLAlchemy 只读复用 `schema.sql` 的 5 张表（`emis_tenant` / `emis_user` / `emis_federated_identity` / `emis_auth_audit` / `emis_federated_audit`）；BCrypt 与 Java 互验；wayto.ai 同实例不同库（默认 `waytoai_wt2`），互不写对方表。
- **令牌与集成**：与 Java 共享 `EMIS_JWT_SECRET`（≥32B），HS256 claim 为 `sub`（字符串 userId）/ `user_name` / `preferred_username` / `role_level` / `tenant_id` / `scope` / `iat` / `exp`，24h；wayto.ai 本地验签、`sub` 作 user_id、按 token 的 `tenant_id` 过滤业务表；角色映射 0/1/2 → 管理员/服务商/普通用户。
- **安全**：请求身份只从 ContextVar 取（禁止 query/body/header 注入）；state 一次性 + `EMIS_FED_STATE` SHA-256 摘要 Cookie（Path=`/api/auth/federated`、Max-Age=600、HttpOnly、SameSite=Lax、非 localhost 加 Secure）；PKCE S256；重定向白名单；限流 register 5 / authorize 20 / callback 30 / local-login 10 每分钟；subject 掩码；本地/联合审计分表写入。
- **运行约束**：单实例（state/限流/授权码去重进程内，禁止水平扩展）；`EMIS_DOCS_ENABLED=false`（或 basic auth）、CORS 收紧为 wayto.ai 域名、生产关 debug；密钥仅环境变量 / 0600 文件。
- **当前状态**：FB0–FB3 代码完成并通过语法/静态校验，口令/密钥扫描 0 命中；FB4 已部署到 `https://wayto.ai/emis/api/***`（`/emis/health` 200、11 端点挂载、鉴权正常，复用 `waytoai_wtdb10` 并新建 8 张表，含 5 处 redirect/Cookie-path/email 补丁）；GitHub/微信 provider 待注入真实凭证后启用。真依赖冒烟、golden JSON 采集与 Java `mvn` 回归未执行，启用 provider 后须补跑 11 端点冒烟。详见 `docs/1.1.2/release-notes.md` 与 `docs/1.1.2/deployment-wayto-ai.md`。

## 模块

- `backend/` —— `emis-backend`（Java Spring Boot IAM 核心，v1.1.1）
- `fastapi/` —— v1.1.2 FastAPI 契约等价实现：`app/`（config/database/models/schemas/errors/security/context/ratelimit/state/routes/services/providers）、`wsgi.py`（a2wsgi）、`requirements.txt`、`.env.example`
- `server/` —— **DeepSeek Harness 插件**（TypeScript，暂停）；pnpm workspace 根，内含 `src/`（Fastify 骨架）、`packages/contracts`（与 Java 对齐的契约）、`packages/api-core`（HTTP/租户上下文）、`tests/`（Vitest）
- `backend/test-client/` —— `linlan-emis-test-client`（演示 OIDC 授权码客户端，v1.0.0；随 Java 工程统一置于 backend 下）
- `py-api/` —— Python API（占位；FastAPI 实现现位于 `fastapi/`）
- `frontend/` —— Web 控制台（占位）
- `scripts/` —— `package.sh` / `start-local-jar.sh` / `start-mysql-jar.sh` / `verify-oidc.sh`
- `docs/1.1.2/` —— v1.1.2 设计四件套：`spec.md`（需求规格）/ `design.md`（实现方案）/ `tasks.md`（任务清单）/ `release-notes.md`（交付记录）
- `docs/1.1.1/` —— v1.1.1 四件套（安全基线补丁 + scope + 服务客户端）+ DSH 插件规划 / MOVO 对标分析
- `docs/1.1.0/` —— v1.1.0 设计四件套：`spec.md`（联合登录需求规格）/ `design.md`（实现方案）/ `tasks.md`（任务清单）/ `release-v1.1.0-development-notes.md`（交付记录）
- `docs/1.0.0/` —— 设计四件套：`spec.md`（需求规格）/ `design.md`（技术方案）/ `tasks.md`（任务清单）/ `release-v1.0.0-development-notes.md`（开发说明）；既有设计：`01-architecture.md` / `02-user-tenant-model.md` / `03-oauth2-authorization-server.md` / `04-permission-model.md`

## 安全与隔离

- 密码使用 BCrypt（`spring-security-crypto` / Python `bcrypt`）哈希存储，Java 与 FastAPI 互验。
- JWT 通过 jjwt 0.12.x（Java）/ PyJWT（FastAPI）签发校验，共享 `EMIS_JWT_SECRET`（≥32 字节）。
- `TenantContext` 传播 `tenant_id`；`@RequiresRole` / FastAPI 依赖按 `role_level` 默认失败拒绝。
- 登录 state 一次性（TTL ≤10 分钟）+ 摘要 Cookie；GitHub 启用 PKCE(S256)；授权码一次性去重；重定向白名单防开放重定向。
- 联合登录密钥（client_secret / AppSecret）只从环境变量读取，零入库、零日志、零响应；仓库与文档禁止真实口令/密钥。
- FastAPI 身份只从请求级 ContextVar 读取；`default-director=false`；单实例部署，不做水平扩展。
- 禁止记录明文密钥 / 令牌 / 授权码；审计与日志中的 subject 一律掩码。

## 演进路线

- **P0**（已完成）：最小后端骨架——本地登录 + JJWT + 租户 + 角色。
- **P1**（已完成，v1.1.0）：GitHub App + 微信扫码联合登录（体验租户/体验角色、免审批自助开户）；短信/OTP 仍为后续候选。
- **P2**（已完成）：spring-authorization-server 1.x 标准化 OAuth2/OIDC + JWKS。
- **P3**：`tenant_id` 硬隔离 + 权限语义统一。
- **FastAPI 轨道**（v1.1.2，FB0–FB3 完成）：Java v1.1.1 契约等价 Python 实现，cPanel `app_uri=/auth` + wayto.ai 共享密钥验 token；不做 OIDC Provider；FB4 部署与全量契约测试待做。

## 版本记录

各版本变更见 [CHANGELOG.md](./CHANGELOG.md)；英文文档见 [README.en.md](./README.en.md)。

# linlan-emis (BuddyOne) v1.1.2 需求规格 —— FastAPI 接口复刻

> 对应设计：`docs/1.1.2/design.md`
> 版本性质：v1.1.2 是与 v1.1.1（Java 版）并存的 FastAPI 实现，不替换 Java 实现。
> 需求表达：EARS（Easy Approach to Requirements Syntax）：Ubiquitous / Event-driven / State-driven / Unwanted / Optional。
> 契约来源：Java v1.1.1 源码 `AuthController` / `FederatedAuthController` / `UserController` / `JwtUtil` / `StateCookieSupport` / `RateLimitGuard` / `SensitiveMasker`，以及 `server/packages/contracts/src/index.ts`。

## 章节导航

- [1. 定位与范围](#1-定位与范围)
- [2. 术语](#2-术语)
- [3. 需求总览](#3-需求总览)
- [4. 基础设施需求](#4-基础设施需求)
- [5. 契约需求（账号认证）](#5-契约需求账号认证)
- [6. 契约需求（联合登录）](#6-契约需求联合登录)
- [7. 认证与安全需求](#7-认证与安全需求)
- [8. 数据需求](#8-数据需求)
- [9. 集成与部署需求](#9-集成与部署需求)
- [10. 非功能需求](#10-非功能需求)
- [11. 验收标准](#11-验收标准)
- [12. 开放问题](#12-开放问题)
- [13. 变更记录](#13-变更记录)

---

## 1. 定位与范围

### 1.1 产品定位

(v1.1.2) EMIS 作为独立身份提供者（IAM），为 wayto.ai 及后续系统提供统一的人员与登录管理；FastAPI 版本是 Java 版本在 Python 技术栈的**契约等价实现**，部署在 cPanel 共享主机，与 wayto.ai 共用技术栈。

### 1.2 本版本范围（全部必做）

| # | 需求 | 对应设计章节 |
|---|---|---|
| R-01 | `fastapi/` 目录骨架与配置（DB/JWT/Provider 环境变量注入） | 3.1, 3.2 |
| R-02 | `Result<T>` 统一响应与 11 个错误码（联合登录）+ 5 个通用码 | 2.1, 附录B |
| R-03 | JWT 签发/验证契约复刻（claim、算法、有效期、header） | 5.1, 8.3 Q2 |
| R-04 | SQLAlchemy ORM 映射 5 张表（emisdb_2.0，只读复用 schema.sql） | 4 |
| R-05 | 账号认证 4 端点：`login`/`register`/`me`/`user/{id}` DELETE | 2.2 #1-4 |
| R-06 | 联合登录 7 端点：authorize/bind/callback/bindings/unbind/providers/wechat-guide | 2.2 #5-11 |
| R-07 | state 存储 + `EMIS_FED_STATE` 摘要 Cookie + PKCE + 重定向白名单 | 3.3, 8.3 Q3 |
| R-08 | 限流：register 5 / authorize 20 / callback 30 / local-login 10 每分钟 | 8.3 Q4 |
| R-09 | subject 掩码：前3+***+后3（≤6 → ***） | 8.3 Q5 |
| R-10 | 审计写入 `emis_auth_audit` / `emis_federated_audit` | 4.1 |
| R-11 | a2wsgi WSGI 适配 + cPanel 部署（app_uri=/auth）+ wayto.ai 验 token 对接 | 6 |
| R-12 | 契约一致性测试（TS contracts 为 golden source） | 7 |

### 1.3 明确不做

- 不做 OIDC Provider 端点（Java SAS 的 authorize/token/jwks/userinfo/introspect/revoke）
- 不做用户管理后台、MFA、SCIM、LDAP、SAML
- 不做多副本 state 外置 Redis；不做水平扩展
- 不改 Java `backend/` 任何代码，不改 `schema.sql`
- 不在仓库写真实口令/密钥；不做 wayto.ai 业务表

### 1.4 与 wayto.ai 的分工

- EMIS（`emisdb_2.0`）：管身份表、登录、token 签发
- wayto.ai（独立库，如 `waytoai_wt2`）：管业务表，用共享 `EMIS_JWT_SECRET` 本地验 token，不写用户/登录接口
- 两库同实例不同库（design.md C2.1/R4 已决定）

---

## 2. 术语

| 术语 | 含义 |
|---|---|
| Result<T> | 统一响应包装 `{code,message,data}`，Java `@JsonInclude(NON_NULL)` |
| EMIS | Enterprise Multiple Identity System，本系统（BuddyOne） |
| platform token | HS256 JWT，由 `EMIS_JWT_SECRET` 签发，wayto.ai 本地验签 |
| OIDC token | RS256 token，Java SAS 颁发，v1.1.2 不涉及 |
| provider | 联合登录提供方：`github` / `wechat` |
| state | 一次性授权请求标识，防 CSRF，摘要存 Cookie |
| PKCE | Proof Key for Code Exchange，GitHub 授权码流程的 S256 challenge |
| subject | provider 侧的用户唯一标识，响应中掩码返回 |
| role_level | 角色级别整数，0=主任/超管、1=研究员、2=访客（数值越小权限越高） |
| scope | 权限范围字符串，空格分隔，如 `binding:read binding:write` |
| tenant_id | 租户 ID；wayto.ai 使用默认 2 |

---

## 3. 需求总览

| ID | 类别 | 需求摘要 | 优先级 |
|---|---|---|---|
| R-01 | 基础设施 | 骨架与配置 | P0 |
| R-02 | 契约 | 响应包装 + 错误码 | P0 |
| R-03 | 安全 | JWT 契约 | P0 |
| R-04 | 数据 | ORM 映射 | P0 |
| R-05 | 契约 | 账号认证 4 端点 | P0 |
| R-06 | 契约 | 联合登录 7 端点 | P0 |
| R-07 | 安全 | state/Cookie/PKCE/白名单 | P0 |
| R-08 | 安全 | 限流 | P1 |
| R-09 | 安全 | 掩码 | P1 |
| R-10 | 数据 | 审计日志 | P1 |
| R-11 | 部署 | cPanel + wayto.ai 集成 | P0 |
| R-12 | 测试 | 契约一致性 | P0 |

---

## 4. 基础设施需求

### 4.1 配置（EARS）

- **U-01**：系统**必须**仅从环境变量读取以下配置，仓库与文档中**不得**出现真实值：`EMIS_DB_URL`、`EMIS_DB_USERNAME`、`EMIS_DB_PASSWORD`、`EMIS_JWT_SECRET`、`EMIS_FEDERATED_GITHUB_CLIENT_ID/SECRET`、`EMIS_FEDERATED_WECHAT_APP_ID/SECRET`。
- **U-02**：`EMIS_DB_URL` 指向 `emisdb_2.0`，格式 `mysql+pymysql://<user>:<pwd>@<host>:3306/emisdb_2.0?charset=utf8mb4`。
- **U-03**：`EMIS_JWT_SECRET` 长度**必须** ≥ 32 字节，缺失或不足时启动失败并指出变量名（不回显值）。
- **E-01**：当应用启动时，系统**必须**验证数据库连通性；失败时记录错误并退出（非降级启动）。
- **E-02**：当 provider enabled=false 或未配置时，系统**必须**使对应 provider 端点返回 `50300 NOT_CONFIGURED`。

### 4.2 运行时（EARS）

- **U-04**：运行时**必须**为 Python 3.12 + PyMySQL + SQLAlchemy 2.x，依赖为纯 Python 包（cPanel 无编译环境）。
- **U-05**：应用**必须**通过 `wsgi.py` 暴露 `application = ASGIMiddleware(create_app())` 供 cPanel WSGI 加载。
- **U-06**：应用**必须**单实例部署；state、限流、PKCE verifier 存进程内。

---

## 5. 契约需求（账号认证）

### 5.1 POST /api/auth/login（EARS）

- **E-03**：当收到 `{"userName":"...","password":"..."}` 时，系统**必须**先执行 local-login 限流（10/min，按 client IP）。
- **E-04**：当凭据正确时，系统**必须**返回 `Result<LoginResponse>`，`code=200`，`message="success"`，`data` 含 `token`/`userId`/`userName`/`nickName`/`roleLevel`/`tenantId` 六个字段（camelCase）。
- **E-05**：当凭据错误时，系统**必须**返回通用错误（`code=500` 或 401，与 Java `Result.fail/unauthorized` 对齐），`data=null`（省略字段）。
- **E-06**：token **必须**用 HS256 签发，claim 见 8.3 Q2，`exp=now+86400000ms`。

### 5.2 POST /api/auth/register（EARS）

- **E-07**：当收到注册请求时，系统**必须**先执行 register 限流（5/min）。
- **E-08**：`tenantId` 在请求中**必须被忽略**（对齐 Java `UserService.register`：无论是否传入，均以 provisioning 默认租户为准）；缺省落 `EMIS_FEDERATED_PROVISIONING_DEFAULT_TENANT_ID`（默认 2），返回 `LoginResponse.tenantId` 为实际值。
- **E-09**：当 userName 已存在时，系统**必须**拒绝并给出明确错误（与 Java `UserService.register` 行为对齐）。
- **E-10**：注册成功**必须**写 `emis_auth_audit`（register 类型）。

### 5.3 GET /api/auth/me（EARS）

- **E-11**：当收到请求且 token 有效时，系统**必须**返回 `Result<UserInfoResponse>`，11 个字段：`userId`/`tenantId`/`roleLevel`/`userName`/`nickName`/`email`/`phonenumber`/`status`/`loginIp`/`loginDate`/`createdAt`/`remark`；时间格式 `yyyy-MM-ddTHH:mm:ss`。
- **U-07**：`/me` **必须**要求 role_level ≤ 2（任意已登录用户）。

### 5.4 DELETE /api/auth/user/{id}（EARS）

- **U-08**：注销用户端点**必须**要求 role_level = 0（主任/超管）。
- **E-12**：注销**必须**写 `emis_auth_audit`（delete 类型）。

---

## 6. 契约需求（联合登录）

### 6.1 GET /api/auth/federated/{provider}/authorize（EARS）

- **E-13**：当 provider=`github`，系统**必须**生成 PKCE verifier + S256 challenge，创建 LOGIN 模式 state，写摘要 Cookie，返回 302 到 `buildAuthorizeUrl(state, challenge)`。
- **E-14**：当 provider=`wechat` 且 User-Agent 含 `MicroMessenger`，系统**必须**返回 200 `text/html` 引导页（提示系统浏览器打开），不跳转。
- **E-15**：当 provider 不在 `github|wechat` 中时，系统**必须**返回 404 类错误。
- **E-16**：authorize **必须**限流 20/min。
- **E-17**：`redirect_uri` **必须**经白名单校验（`RedirectWhitelist`），不在白名单则拒绝。

### 6.2 GET /api/auth/federated/{provider}/bind/authorize（EARS）

- **U-09**：绑定端点**必须**要求已登录（role_level ≤ 2）。
- **E-18**：绑定目标 user_id **必须**只从会话 token（ContextVar）读取，**禁止**从请求参数/Header 中的 `user_id`/`tenant_id`/`role_level` 取值。
- **E-19**：绑定流程 state 模式为 BIND，携带会话 user_id。

### 6.3 GET /api/auth/federated/{provider}/callback（EARS）

- **E-20**：当 state 校验失败（不存在/已消费/过期/Cookie 摘要不匹配）时，**必须**返回 `40111 STATE_INVALID`。
- **E-21**：当 `error` 参数存在（用户取消）时，**必须**返回 `40110 CANCELLED`。
- **E-22**：当 code 换 token 失败时，**必须**返回 `40112 CODE_INVALID` 或 `50200 PROVIDER_ERROR`。
- **E-23**：当 state 模式为 LOGIN 且 response_mode=redirect，**必须**返回 302 + Location（白名单校验后的目标）；response_mode=json 时返回 200 + `Result<LoginResponse>`。
- **E-24**：当 state 模式为 BIND，**必须**完成绑定并返回 `Result<BindResult>`（json）或 302（redirect）。
- **E-25**：callback **必须**限流 30/min；**必须**写 `emis_federated_audit`（成功与失败均记录）。
- **E-26**：微信登录 unionid 缺失且 `require-unionid=true` 时，**必须**返回 `40115 UNIONID_MISSING`。

### 6.4 绑定管理（EARS）

- **E-27**：`GET /bindings` **必须**返回当前用户有效绑定列表 `Result<List<BindingView>>`，`subjectMasked` 按 8.3 Q5 掩码。
- **E-28**：`GET /bindings` **必须**要求 scope `binding:read`；`DELETE /bindings/{bindingId}` **必须**要求 scope `binding:write`。
- **E-29**：解绑**必须**校验仅本人绑定；当该绑定是最后登录方式（无本地密码）时**必须**返回 `40313 UNBIND_LAST_METHOD`。
- **E-30**：`GET /providers` **必须**要求 role_level=0，返回 `Result<List<ProviderStatusView>>`，每项仅 `provider`/`enabled`/`configured`/`privateKeyLoaded` 四个字段（GitHub 有 privateKeyLoaded，微信为 null）。
- **E-31**：`GET /wechat/in-app-browser-guide` **必须**返回 200 `text/html`，`return` 参数经白名单校验。

---

## 7. 认证与安全需求

### 7.1 身份上下文（EARS）

- **U-10**：所有受保护端点**必须**从 `Authorization: Bearer <token>` 解析身份，填入 ContextVar：`user_id`/`role_level`/`tenant_id`/`scope`。
- **U-11**：身份上下文**必须**按请求隔离（ContextVar），请求结束清除。
- **U-12**：`default-director-enabled` **必须**默认 false（生产禁止无 token 按主任放行）。

### 7.2 审计（EARS）

- **U-13**：`emis_auth_audit` 记录本地登录/注册/删除事件；`emis_federated_audit` 记录联合登录/绑定/解绑事件；两者不混写。
- **E-32**：审计记录**必须**含 subject 掩码（非明文）、client IP、User-Agent（截断 255）、request_id、结果码。

### 7.3 重定向与 Cookie（EARS）

- **U-14**：所有 `redirect_uri` / `return` 参数**必须**经白名单解析，禁止开放重定向。
- **U-15**：state Cookie `EMIS_FED_STATE` **必须**：值为 SHA-256(state) 十六进制、Path=`/api/auth/federated`、Max-Age=600、`HttpOnly`、`SameSite=Lax`、非 localhost 加 `Secure`。

---

## 8. 数据需求

### 8.1 数据库（EARS）

- **U-16**：数据库固定为 `emisdb_2.0`；表结构**必须**复用 `backend/src/main/resources/schema.sql`，不新增/不修改列。
- **U-17**：wayto.ai 数据库与 EMIS **同实例不同库**（如 `waytoai_wt2`），连接凭据分别注入。
- **U-18**：FastAPI **不得**写 wayto.ai 业务表；wayto.ai **不得**写 EMIS 身份表。

### 8.2 ORM 映射（EARS）

- **U-19**：SQLAlchemy 模型**必须**映射 5 张表：`emis_tenant`/`emis_user`/`emis_federated_identity`/`emis_auth_audit`/`emis_federated_audit`。
- **U-20**：密码哈希**必须**与 Java BCryptPasswordEncoder 兼容（`$2a$`/`$2b$` 前缀均可验证）。
- **E-33**：当读取 Java 版写入的 `emis_user` 记录时，系统**必须**能正确解析 status、role_level、tenant_id 字段语义。

---

## 9. 集成与部署需求

### 9.1 cPanel 部署（EARS）

- **U-21**：应用**必须**部署在 cPanel Python app，`app_uri=/auth`，源码位于 `public_html` 之外的 `apps/emis-auth/`。
- **U-22**：`requirements.txt` **必须**锁定版本，依赖可安装（纯 Python）。
- **E-34**：当 `/docs` 与 `/openapi.json` 可访问时，**必须**在生产通过 basic auth 或关闭保护（可选，P1）。

### 9.2 wayto.ai 集成（EARS）

- **U-23**：wayto.ai **必须**用同一 `EMIS_JWT_SECRET` 本地验签，不调 EMIS HTTP 验 token。
- **U-24**：wayto.ai 业务表 `user_id` **必须**逻辑关联 `emis_user.user_id`，`tenant_id` 用 token 中的值过滤。
- **U-25**：角色映射：EMIS role_level 0/1/2 → wayto.ai 管理员/服务商/普通用户。

---

## 10. 非功能需求

- **N-01** 性能：健康检查 < 100ms；登录 < 500ms（本地密码校验）。
- **N-02** 安全：仓库与文档不得出现真实口令/密钥；生产关闭 debug；CORS 收紧为 wayto.ai 域名。
- **N-03** 兼容：契约与 Java v1.1.1 逐字段一致，TS contracts 不改。
- **N-04** 可观测：记录 request_id、审计日志、错误码。
- **N-05** 可用性：单实例；不做水平扩展；state/限流进程内。

---

## 11. 验收标准

### 11.1 契约验收（每个端点）

| # | 检查项 |
|---|---|
| C-01 | 11 个端点路径、Method 与 Java 完全一致 |
| C-02 | 请求字段 camelCase 完全一致（userName/tenantId...） |
| C-03 | 响应字段与 TS contracts 逐字段一致（含 `boundAtOrUnboundAt`） |
| C-04 | `Result` 的 `code`/`message`/`data` 与 NON_NULL 行为一致 |
| C-05 | 16 个联合登录错误码（含 40320 SCOPE_INSUFFICIENT）+ 5 个通用码值一致 |
| C-06 | JWT claim、算法、有效期、header 一致 |
| C-07 | Cookie 名/值/属性一致 |
| C-08 | 限流阈值一致（第 6 次 register → 42900） |
| C-09 | subject 掩码一致 |
| C-10 | HTTP 状态码：authorize=302、callback(redirect)=302、callback(json)=200、微信引导=200 |

### 11.2 数据验收

| # | 检查项 |
|---|---|
| D-01 | 同一 `emisdb_2.0`，SQLAlchemy 可读 Java 写入的用户 |
| D-02 | Java 生成的 BCrypt hash 可被 FastAPI 验证 |
| D-03 | `emis_auth_audit` / `emis_federated_audit` 写入成功 |
| D-04 | 5 张表字段无缺失、无多余 |

### 11.3 集成验收

| # | 检查项 |
|---|---|
| I-01 | cPanel Python app `/auth` 可访问，`/auth/api/auth/login` 返回 200 |
| I-02 | wayto.ai `/api` 用共享 secret 验 token 成功 |
| I-03 | 未带 token 访问受保护端点返回 401 |
| I-04 | role_level=2 token 访问 `/providers` 返回 403 |
| I-05 | wayto.ai 与 EMIS 同实例不同库，互不写对方表 |

### 11.4 回归门槛

- 11 个端点契约测试全部通过
- Java 版 v1.1.1 现有测试不受影响（不修改 Java 代码）
- 数据库无数据丢失

---

## 12. 开放问题

| ID | 问题 | 默认取向 |
|---|---|---|
| O-01 | wayto.ai 独立库名 | `waytoai_wt2`（待 cPanel 创建） |
| O-02 | GitHub App 私钥 PEM 部署路径 | `EMIS_OAUTH2_JWK_PRIVATE_KEY_PATH` 指向的 0600 文件 |
| O-03 | `EMIS_JWT_SECRET` 轮换窗口 | 部署时确定；轮换会使所有 HS256 token 失效 |
| O-04 | `/docs` 生产是否暴露 | 默认关闭或 basic auth |
| O-05 | Java 与 FastAPI 是否同时在线接受写操作 | 建议单写多读；切换期观察审计一致性 |

---

## 13. 变更记录

| 版本 | 日期 | 变更 |
|---|---|---|
| v1.1.2-spec-draft | 2026-12-16 | 初稿；覆盖 R-01..R-12；B0 契约核对结果已落入（design.md 8.3） |

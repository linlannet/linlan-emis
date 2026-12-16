# linlan-emis (BuddyOne) v1.1.2 FastAPI 版本接口复刻 实现方案

> 需求来源：用户提出启动 FastAPI 版本接口、契约参考 Java 实现复刻；部署到 cPanel 共享主机，与 wayto.ai 共用技术栈与身份数据。
> 版本性质：**实现方案**——v1.1.2 是与 v1.1.1（Java 版）并存的 FastAPI 实现，不替换 Java 实现。
> 前置版本：v1.1.1（`docs/1.1.1/`，Java Spring Boot 3 + Spring Authorization Server）。
> 文档状态：本文含【决定】与【待确认】标记；标【待确认】的项在 tasks/spec 前应落入决定清单。

## 章节导航

- [一、需求与存量功能关系分析](#一需求与存量功能关系分析)
- [二、契约复刻范围与分析](#二契约复刻范围与分析)
- [三、详细设计](#三详细设计)
- [四、数据模型](#四数据模型)
- [五、认证与安全设计](#五认证与安全设计)
- [六、集成与部署设计](#六集成与部署设计)
- [七、测试策略](#七测试策略)
- [八、风险、回滚与待确认事项](#八风险回滚与待确认事项)
- [九、实施批次建议](#九实施批次建议)
- [附录 A：契约对照表](#附录-a契约对照表)
- [附录 B：错误码表](#附录-b错误码表)

---

# 一、需求与存量功能关系分析

## 1.1 目标

1. 在 `linlan-emis/fastapi/` 下创建 Python FastAPI 应用，复刻 Java v1.1.1 的 `/api/**` 业务接口（账号密码认证、联合登录、绑定管理）。
2. **数据库表与 Java 版共用同一份 `schema.sql`**——不新建表、不改列、不改语义。
3. 契约层与 Java 完全对齐：`Result<T>` 响应包装、字段名、错误码、端点路径、查询参数、Cookie 名、state 行为均复刻，`server/packages/contracts` 的 TS 类型不改。
4. 部署到 Namecheap cPanel 共享主机（Python 3.12 + WSGI via a2wsgi），作为 `wayto.ai` 的统一身份提供者：wayto.ai 不写用户/登录接口，只用共享 JWT 密钥验 token。

## 1.2 硬约束

- 【决定】C1：**不复制/不修改 Java `backend/` 任何代码**；FastAPI 是独立目录 `fastapi/`，独立运行，双实现并存。
- 【决定】C2：**数据库固定为 `emisdb_2.0`**（MySQL，见 `scripts/start-mysql-jar.sh:5-9` 与 `README.md:98`），表直接复用 `backend/src/main/resources/schema.sql`（emis_tenant / emis_user / emis_federated_identity / emis_auth_audit / emis_federated_audit），不在 FastAPI 侧写迁移脚本建新表；Java 与 FastAPI 连接同一个库。
- 【决定】C2.1：数据库连接同样用环境变量注入（`EMIS_DB_URL` / `EMIS_DB_USERNAME` / `EMIS_DB_PASSWORD`），**仓库与文档中不得出现真实口令**；Java 1.1.1 已将明文口令视为泄露并轮换，FastAPI 沿用新口令。DSN 示例：`mysql+pymysql://<user>:<rotated-password>@<host>:3306/emisdb_2.0?charset=utf8mb4`。
- 【决定】C3：Java 版是身份事实来源（IAM authority），FastAPI 是其在 Python 技术栈的等价实现；两边写同一组表时，必须保证语义一致（字段含义、状态流转、审计日志行为）。
- 【决定】C4：cPanel 无 root、无容器、单实例部署；state、限流、PKCE verifier 用进程内存储（与 Java 版一致的单实例假设）。
- 【决定】C5：Python 3.12 + PyMySQL + SQLAlchemy；依赖必须是纯 Python 包（`python_install` 无编译环境）。
- 【决定】C6：FastAPI 是 ASGI，cPanel 跑 WSGI，用 `a2wsgi` 适配；入口 `wsgi.py` 暴露 `application`。
- 【决定】C7：v1.1.2 **不实现 OIDC Provider**（Java SAS 的 `/oauth2/authorize`、`/oauth2/token`、`/jwks`、`/userinfo`、`/introspect`、`/revoke` 不纳入本期）；wayto.ai 采用共享 HS256 密钥验 token 的简化集成方案。Java 版 OIDC 端点仍独立存在于阿里云部署。
- 【决定】C8：双实现并存期间，Java 与 FastAPI **共享同一 JWT 密钥** `EMIS_JWT_SECRET`（≥32 字节，环境变量注入），使 wayto.ai 可本地验 token；不各用密钥，避免改走 OIDC 增加复杂度。

## 1.3 明确不做

- 不做 OIDC Provider 端点（C7）
- 不做用户管理后台 / 客户端注册界面（Java 版也没有）
- 不做 MFA / SCIM / LDAP / SAML（Java 版不支持）
- 不做多副本 state 外置到 Redis（C4，单实例）
- 不迁移/改写 Java 代码，不改 `schema.sql`
- 不做 dsh-java / wayto.ai 的业务表（技能、订单、收藏等属于 wayto.ai，不属于 EMIS）

## 1.4 与存量功能的关系

| 存量（Java v1.1.1） | v1.1.2 FastAPI 处理 | 关系 |
|---|---|---|
| `AuthController` 3 端点 | 原样复刻 | 契约级等价 |
| `UserController` 用户删除 | 原样复刻 | 契约级等价 |
| `FederatedAuthController` 7 端点 | 原样复刻 | 契约级等价，含 state/Cookie/PKCE/错误码 |
| `schema.sql` 5 张表 | SQLAlchemy ORM 映射 | 只读复用，不改结构 |
| `JwtUtil` HS256 平台 token | PyJWT 实现，共享 secret | 契约级等价 |
| `JwtAuthenticationFilter` + TenantContext | FastAPI middleware + ContextVar | 等价实现 |
| GitHub/微信 provider | httpx 请求 + PKCE + state | 等价实现 |
| `RateLimitGuard` | 进程内滑动窗口 | 等价实现 |
| OIDC Provider (Spring SAS) | **不实现** | Java 独有能力，C7 |
| `server/` Fastify 代理 | **不动** | Java BFF 骨架保留 |

---

# 二、契约复刻范围与分析

## 2.1 必须逐字对齐的契约元素

1. **HTTP 路径**：`/api/auth/login`、`/api/auth/register`、`/api/auth/me`、`/api/auth/user/{id}`（DELETE）、`/api/auth/federated/**` 共 11 个端点。
2. **统一响应**：`{"code":200,"message":"success","data":...}`；`Result.fail/unauthorized/forbidden/notFound` 的状态码与 `data:null` 行为。
3. **请求字段名**：userName / password / nickName / email / phonenumber / tenantId（camelCase，不做 snake_case 转换）。
4. **响应字段名**：LoginResponse、UserInfoResponse 全部字段（camelCase，含 `loginDate`/`createdAt` 的 ISO 时间格式）。
5. **错误码**：`FEDERATED_ERROR_CODES` 16 个 code 值（TS contracts 为准，含 `40320 SCOPE_INSUFFICIENT`；Java 枚举 15 个，FastAPI 补齐 16 个）；`Result` 通用 200/401/403/404/500。
6. **Cookie 名与属性**：联合登录 state Cookie（Java `StateCookieSupport`），SameSite / HttpOnly / Secure / MaxAge 行为一致。
7. **state 行为**：state 一次性消费、LOGIN/BIND 模式、redirect/json 响应模式、redirect_uri 白名单校验。
8. **HTTP 状态码**：`authorize` 和 `callback(redirect)` 返回 302 + Location；`callback(json)` 返回 200 + Result；微信内置浏览器返回 200 + text/html。
9. **联合登录 API 响应体**：`ProviderStatusView`（仅 3 个布尔字段）、`BindingView`（subject 掩码）、`BindResult`（boundAtOrUnboundAt 组合字段）。
10. **TS 契约**：`server/packages/contracts/src/index.ts` 不改，FastAPI 的 Pydantic 模型必须能序列化为该 TS 接口的结构。

## 2.2 端点复刻清单（11 个）

| # | Method | Path | 认证 | 说明 |
|---|---|---|---|---|
| 1 | POST | `/api/auth/login` | Public | 限流 → 校验密码 → 签发 JWT → `Result<LoginResponse>` |
| 2 | POST | `/api/auth/register` | Public | 限流 → 建用户 → `Result<LoginResponse>` |
| 3 | GET | `/api/auth/me` | role≥2 | 当前用户 → `Result<UserInfoResponse>` |
| 4 | DELETE | `/api/auth/user/{id}` | role=0 | 注销用户 |
| 5 | GET | `/api/auth/federated/{provider}/authorize` | Public | 302 跳 provider；微信内置浏览器返回引导 HTML |
| 6 | GET | `/api/auth/federated/{provider}/bind/authorize` | role≥2 | 302 跳 provider；绑定目标只取会话身份 |
| 7 | GET | `/api/auth/federated/{provider}/callback` | Public | 统一回调；state 决定 LOGIN/BIND + redirect/json |
| 8 | GET | `/api/auth/federated/bindings` | role≥2 + scope | subject 掩码列表 |
| 9 | DELETE | `/api/auth/federated/bindings/{bindingId}` | role≥2 + scope | 仅本人解绑 |
| 10 | GET | `/api/auth/federated/providers` | role=0 | provider 状态（3 布尔） |
| 11 | GET | `/api/auth/federated/wechat/in-app-browser-guide` | Public | 微信内置浏览器引导页 HTML |

【决定】v1.1.2 复刻这 11 个端点，不增不减；新增端点需另立 1.1.3。

## 2.3 复刻时的已知坑（来自 Java 实现细节）

- `Result` 用 `@JsonInclude(NON_NULL)`：Java 只在**顶层**省略 null 字段。**FastAPI 不能简单用全局 `response_model_exclude_none=True`**（会连 `data` 内部的 null 一起删掉，破坏 TS 契约中 `nickName: string | null` / `tenantId: number | null`）。实现方案：路由上保留该设置，但通过 `Result.to_response()` 只省略顶层 `data`，`data` 内部 null 原样保留。
- `register` 的 `tenantId`：**无论是否传入都被忽略**（对齐 Java `UserService.register`），落 provisioning 默认租户 `EMIS_FEDERATED_PROVISIONING_DEFAULT_TENANT_ID`（默认 2）；注册后 `LoginResponse.tenantId` 返回实际值。
- `/me` 的 `loginDate`/`createdAt` 是 `LocalDateTime`，序列化为 `yyyy-MM-ddTHH:mm:ss`（无时区），FastAPI 用 `datetime.isoformat()` 对齐。
- 联合登录绑定流程中，`user_id`/`tenant_id`/`role_level` **只从会话 token 取**，不从 query/body/header 读；FastAPI 用 ContextVar 存当前身份，禁止从请求参数取值。
- `subjectMasked` 掩码规则：`trim` 后长度≤6 → `***`，否则前3 + `***` + 后3；邮箱掩码首字符 + `***` + @域名（已确认，见 8.3 Q5）。
- 错误码 `40313 UNBIND_LAST_METHOD`（最后一个登录方式不可解绑）需要在解绑前检查本地密码可用性。
- 限流：Java `RateLimitGuard` 对 register(5/min)/authorize(20/min)/callback(30/min)/local-login(10/min) 分别限流；FastAPI 复刻同规则（已确认，见 8.3 Q4）。

---

# 三、详细设计

## 3.1 目录结构

```
linlan-emis/
├── backend/                 # Java v1.1.1（不动）
├── fastapi/                 # v1.1.2 新增（本版本范围）
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py              # FastAPI 应用工厂 + 中间件 + 路由注册
│   │   ├── config.py            # 环境变量 → Settings（DB/JWT/Provider/Path）
│   │   ├── database.py          # SQLAlchemy engine/session（PyMySQL）
│   │   ├── models.py            # 5 张表的 ORM 映射（对齐 schema.sql）
│   │   ├── schemas.py           # Pydantic：Result<T> + DTO 全部字段
│   │   ├── errors.py            # 错误码常量 + FederatedException + handler
│   │   ├── security.py          # JWT 签发/验证（PyJWT HS256）+ 角色/scope 依赖
│   │   ├── context.py           # ContextVar：user_id/tenant_id/role_level/scope
│   │   ├── ratelimit.py         # 进程内滑动窗口（复刻 RateLimitGuard）
│   │   ├── state.py             # state 存储 + Cookie（复刻 FederatedStateService）
│   │   ├── redirect_whitelist.py# redirect_uri 白名单（复刻 RedirectWhitelist）
│   │   ├── routes/
│   │   │   ├── auth.py          # 端点 1-4
│   │   │   └── federated.py     # 端点 5-11
│   │   └── providers/
│   │       ├── base.py          # FederatedProvider 抽象
│   │       ├── github.py        # GitHub OAuth + PKCE
│   │       └── wechat.py        # 微信 OAuth + unionid
│   ├── wsgi.py                  # a2wsgi 入口：application = ASGIMiddleware(app)
│   ├── requirements.txt
│   ├── .env.example
│   ├── tests/
│   │   ├── test_contract_auth.py
│   │   ├── test_contract_federated.py
│   │   ├── test_errors.py
│   │   └── test_db_compat.py
│   └── README.md
├── server/                  # Fastify 临时骨架（不动）
└── docs/1.1.2/
    ├── design.md            # 本文
    ├── spec.md              # （待写）契约规范
    ├── tasks.md             # （待写）实施与验收任务
    └── release-notes.md     # （待写）发布说明
```

## 3.2 分层与依赖方向

```
routes → services(业务) → models(ORM) → database
   ↓
schemas(Pydantic) / security / context / ratelimit / state / providers
```

规则：
- routes 不直接写 SQL，统一走 service 函数
- 所有身份取值走 `context.py` 的 ContextVar（middleware 从 token 填充）
- providers 只负责 OAuth 协议交互，不写库

## 3.3 关键组件设计

**main.py**：
- `create_app()` 工厂；注册异常 handler（`FederatedException` → `Result` 包装）、中间件（JWT 解析 → ContextVar）、静态页面（`/h2-console` 不复刻）
- 生命周期：启动时校验 DB 连通、provider 配置；关闭时 dispose engine

**schemas.py**：
- `class Result(BaseModel, Generic[T])`：`code:int`、`message:str`、`data:T|None`；提供 `to_response()` 方法只省略顶层 null（不破坏 data 内部可为 null 的字段）
- DTO 字段名用 alias 保持 camelCase：`Field(alias="userName")`，`populate_by_name=True`
- `ProviderStatusView` / `BindingView` / `BindResult` 与 TS 契约逐字段对应

**security.py**：
- `create_token(user_id, user_name, role_level, tenant_id, scopes)` → HS256，claim 见 8.3 Q2：`sub`/`user_name`/`preferred_username`/`role_level`/`tenant_id`/`scope`/`iat`/`exp`
- `decode_token(token)` → Claims；验证签名、exp；失败抛 401
- 角色依赖：`require_role(min_level)`、`require_scope(scope)`

**state.py**：
- `StateStore`：dict[state → State]，一次性消费（pop），含过期时间
- Cookie 名/属性（已确认，见 8.3 Q3）：`EMIS_FED_STATE`，值为 SHA-256(state) 十六进制，Path=`/api/auth/federated`，Max-Age=600，`HttpOnly; SameSite=Lax`，非 localhost 加 `Secure`
- PKCE：GitHub 用 `secrets.token_urlsafe` + SHA256 base64url（复刻 `PkceUtil`）

---

# 四、数据模型

## 4.1 表清单（只读复用 `schema.sql`）

| 表 | 用途 | FastAPI 操作 |
|---|---|---|
| `emis_tenant` | 租户 | 读 |
| `emis_user` | 用户主表（user_name/password_hash/nick_name/email/phonenumber/role_level/tenant_id/status/last_login_ip/date） | 读/写 |
| `emis_federated_identity` | 外部身份绑定（provider/provider_subject/unionid/display_name/avatar_url/status/bound_at/last_login_at） | 读/写 |
| `emis_auth_audit` | 登录审计 | 写 |
| `emis_federated_audit` | 联合登录审计 | 写 |

## 4.2 ORM 约定

- 表名/列名/类型完全按 `schema.sql`；`id` 自增、时间戳字段等同 Java（`LocalDateTime` → `datetime`）
- 密码哈希：bcrypt，与 Java BCryptPasswordEncoder 兼容（`$2a$`/`$2b$` 前缀均可验）
- 不创建外键约束（Java 版未显式声明），用逻辑关联

## 4.3 与 wayto.ai 的数据关系

- wayto.ai 业务表不建 `wt_user`，用 `emis_user.user_id` 作为用户主键
- wayto.ai 的订单/收藏/分享表 `user_id` 外键逻辑指向 `emis_user`
- wayto.ai 与 EMIS 连接同一数据库实例；EMIS 管身份表，wayto.ai 管业务表
- 【决定】wayto.ai 不写 EMIS 的表；EMIS 不写 wayto.ai 的表——各自 schema 边界清晰

---

# 五、认证与安全设计

## 5.1 JWT

- 算法：HS256（`PyJWT`），共享 secret `EMIS_JWT_SECRET`
- claim（已确认，见 8.3 Q2）：`sub`=userId 字符串、`user_name`、`preferred_username`、`role_level`、`tenant_id`、`scope`（空格分隔）、`iat`、`exp`
- 有效期：86400000ms（24h）
- wayto.ai 侧：用同一 secret 本地验签，不调 EMIS HTTP

## 5.2 权限模型

- 复刻 Java 的 `role_level` 整数分级：0=主任/超级管理员、1=研究员/服务商、2=访客/普通用户（数值越小权限越高，`@RequiresRole(2)` 表示任意已登录用户）
- scope：复刻 `ScopeCatalog.BINDING_READ` / `BINDING_WRITE`，token 中 scope 字符串校验
- 联合登录绑定：目标 user_id 只从 ContextVar 取，禁止请求参数注入

## 5.3 安全基线

- redirect_uri 白名单：复刻 `RedirectWhitelist`，防开放重定向
- state：一次性 + 过期 + Cookie 双校验，防 CSRF
- PKCE：GitHub 授权走 S256 challenge
- 限流：账号密码登录、注册、authorize 三处进程内滑动窗口
- 密钥/JWT secret/第三方 client_secret：全部走 `.env`，不进代码库
- 生产部署关闭 debug、关闭 `/docs`（或加 basic auth）、CORS 收紧为 wayto.ai 域名

---

# 六、集成与部署设计

## 6.1 cPanel 部署拓扑

```
/home/waytoai/
├── public_html/              # Vue 3 前端（wayto.ai）
├── apps/
│   ├── emis-auth/            # FastAPI EMIS（本版本）
│   │   ├── app/              # 源码
│   │   ├── wsgi.py           # 入口
│   │   ├── .env              # 密钥（gitignore）
│   │   └── requirements.txt
│   └── wayto-api/            # wayto.ai 业务 FastAPI（另项目）
```

- EMIS 注册为 Python app，app_uri = `/auth`
- wayto.ai 注册为 Python app，app_uri = `/api`
- 前端登录跳 `wayto.ai/auth/api/auth/federated/github/authorize` 等

## 6.2 WSGI 适配

```python
# wsgi.py
from a2wsgi import ASGIMiddleware
from app.main import create_app
application = ASGIMiddleware(create_app())
```

【决定】adapter 在模块级创建一次（Java 版单实例假设；a2wsgi 在 WSGI 进程内管理 event loop，无 fork 失效问题）。

## 6.3 依赖清单（requirements.txt）

```
fastapi
uvicorn[standard]
a2wsgi
sqlalchemy>=2.0
pymysql
pydantic>=2
python-jose[cryptography]   # 或 PyJWT，二选一，见 5.1
bcrypt
httpx
python-dotenv
```

## 6.4 与 wayto.ai 的集成契约

- wayto.ai 前端调 EMIS 登录：`POST /auth/api/auth/login`，拿 `data.token`
- wayto.ai 业务 API 校验：本地用共享 secret 解 token，取 `sub` 为 user_id
- 前端存 token：`localStorage`，请求头 `Authorization: Bearer <token>`
- 角色映射：EMIS `role_level` 0/1/2 → wayto.ai 管理员/服务商/普通用户
- 租户隔离：wayto.ai 业务表加 `tenant_id` 字段，用 token 中的 tenant_id 过滤（防跨租户数据泄漏）

---

# 七、测试策略

## 7.1 测试分层

| 层 | 工具 | 覆盖 |
|---|---|---|
| 契约测试 | pytest + httpx TestClient | 11 个端点的请求/响应字段名、状态码、错误码与 Java 一致 |
| 单元测试 | pytest | JWT 签发/验证、限流、state 一次性消费、PKCE、掩码算法 |
| 数据库兼容 | pytest + 同一 schema.sql | ORM 映射不丢字段、bcrypt 密码可互验、审计日志写入 |
| 集成测试 | httpx 打 mock provider | authorize→callback→login 全流程、bind→unbind 流程 |

## 7.2 契约一致性保障

1. TS 契约（`server/packages/contracts`）作为 golden source，不修改
2. Python Pydantic 模型字段逐个对照 TS interface 写注释
3. 每个端点至少一个 golden response 测试（JSON 结构快照）
4. 【决定】Java 版不动，FastAPI 单方面对齐

---

# 八、风险、回滚与待确认事项

## 8.1 风险

| 风险 | 影响 | 应对 |
|---|---|---|
| Java 与 FastAPI 双实现写同一库产生数据竞争 | 中 | 初期单实例部署；写操作加行锁/唯一约束；关键操作审计可追溯 |
| JWT secret 共享导致密钥泄露面扩大 | 高 | 密钥只进 `.env` 和 cPanel 配置文件，不进代码库 |
| FastAPI 与 Java 的 bcrypt 实现前缀差异 | 中 | 契约测试用 Java 生成的 hash 验证 FastAPI 可登录 |
| cPanel Python 版本与本地不一致 | 低 | 用 3.12 开发，requirements 锁版本 |
| state/限流进程内存储多副本失效 | 中 | 明确单实例部署（C4），不做水平扩展 |
| 联合登录 provider 配置（client_id/secret/私钥） | 中 | 从 Java 配置迁移，走环境变量；GitHub App JWT 私钥需 P8 格式兼容 |

## 8.2 回滚

- 本版本是新增实现，不影响 Java 版：回滚 = 停用 cPanel 上的 `emis-auth` app，Java 版继续服务
- 数据层双写风险：上线前备份数据库；上线后观察审计日志一致性

## 8.3 B0 契约核对结果（已读 Java 源码确认）

以下细节已通过阅读 Java 源码落为【决定】：

| ID | 项目 | 确认结果 | 来源 |
|---|---|---|---|
| Q1 | JWT secret 共享 | 共享 `EMIS_JWT_SECRET` | C8 |
| Q2 | JWT claim 键名 | `sub`=userId（字符串）、`user_name`、`preferred_username`、`role_level`、`tenant_id`、`scope`（空格分隔字符串）、`iat`、`exp`；HS256；有效期 86400000ms（24h）；header=`Authorization`、prefix=`Bearer `；secret ≥32 字节 | `JwtUtil.java:33-54`、`application.yml:33-41` |
| Q3 | state Cookie | 名 `EMIS_FED_STATE`；值为 SHA-256(state) 的十六进制（非明文）；Path=`/api/auth/federated`；Max-Age=600；`HttpOnly; SameSite=Lax`；非 localhost 时加 `Secure` | `StateCookieSupport.java:19-31,58-65` |
| Q4 | 限流阈值 | register=5/min、authorize=20/min、callback=30/min、local-login=10/min；默认不信任 `X-Forwarded-For` | `application.yml:97-101,105-107` |
| Q5 | subject 掩码 | `trim` 后长度≤6 → `***`；否则前3 + `***` + 后3。邮箱掩码：首字符 + `***` + @域名 | `SensitiveMasker.java:11-33` |
| Q6 | provider 配置 | 全部走环境变量，见 `application.yml:73-104`：GitHub（enabled/client-id/client-secret/redirect-uri/app-id/private-key-path）、WeChat（app-id/app-secret/redirect-uri/require-unionid=true）、provisioning（default-tenant-id=2、default-role-level=2）、state（ttl=10m、max-entries=10000）、http（connect=3s/read=5s）、redirect-whitelist、audit | `application.yml:73-104` |
| Q7 | wayto.ai 租户 | 默认 provider provisioning 租户已是 `tenant_id=2`（`application.yml:89`），与建议一致；wayto.ai 业务表用 tenant_id=2 过滤 | `application.yml:89` |

## 8.4 仍待确认（需部署时决定）

| ID | 问题 | 说明 |
|---|---|---|
| R1 | `EMIS_DB_*` 的真实值 | 部署时环境变量注入，不得写入仓库 |
| R2 | `EMIS_JWT_SECRET` 的真实值 | 部署时注入；轮换会导致所有 HS256 token 失效，需窗口期 |
| R3 | GitHub App 私钥 PEM 路径与 kid | 按 `EMIS_OAUTH2_JWK_PRIVATE_KEY_PATH` 模式挂载 |
| R4 | wayto.ai 在 cPanel 的数据库是否与 `emisdb_2.0` 同一实例 | 【决定】同实例不同库：EMIS 用 `emisdb_2.0`，wayto.ai 用独立库 `waytoai_wt10`（2026-12-16 由 `db_create` 创建，用户期望名 `waytodb_1.0` 因 cPanel 命名规则映射为 wt10），凭据分别注入，避免双写冲突 |

---

# 九、实施批次建议

| 批次 | 内容 | 交付物 | 依赖 |
|---|---|---|---|
| B0 契约核对 | 读 Java 源码确认 Q1-Q6，锁定 claim/cookie/限流/掩码细节 | 契约核对表（更新本文待确认项） | 无 |
| B1 骨架 | `fastapi/` 目录、requirements、config/database/models/schemas | 可启动的空壳 app + `/health` | B0 |
| B2 账号认证 | 端点 1-4 + JWT + 限流 + 审计 | 账号认证可用，契约测试通过 | B1 |
| B3 联合登录 | 端点 5-11 + state/Cookie/PKCE/provider | GitHub/微信登录+绑定可用 | B2 |
| B4 集成 | cPanel 部署 + wayto.ai 验 token 对接 | 线上可用 | B3 |
| B5 加固 | `/docs` 保护、CORS 收紧、监控告警 | 生产就绪 | B4 |

【建议】先做 B0（契约核对），因为 claim 名、Cookie 名、限流阈值、掩码算法这些细节不读 Java 源码无法确定，直接开发会导致契约不一致返工。

---

# 附录 A：契约对照表

| Java 类 | FastAPI 对应 | 对齐要求 |
|---|---|---|
| `Result<T>` | `schemas.Result[T]` (Pydantic Generic) | code/message/data 字段名与 NON_NULL 行为 |
| `LoginRequest` | `schemas.LoginRequest` | userName/password |
| `RegisterRequest` | `schemas.RegisterRequest` | 6 字段 + tenantId 可选 |
| `LoginResponse` | `schemas.LoginResponse` | 6 字段 |
| `UserInfoResponse` | `schemas.UserInfoResponse` | 11 字段，时间格式 |
| `ProviderStatusView` | `schemas.ProviderStatusView` | provider/enabled/configured/privateKeyLoaded |
| `BindingView` | `schemas.BindingView` | bindingId/provider/subjectMasked/... |
| `BindResult` | `schemas.BindResult` | 组合字段 boundAtOrUnboundAt |
| `FEDERATED_ERROR_CODES` | `errors.FederatedErrorCode` | 16 个 code 值逐一对齐（TS 契约为准） |
| `JwtUtil` | `security.create_token/decode_token` | claim 名、算法、有效期 |
| `TenantContext` | `context.CurrentIdentity` (ContextVar) | user_id/role_level/tenant_id/scope |
| `RateLimitGuard` | `ratelimit.check_*` | 三处限流 |
| `FederatedStateService` | `state.StateStore` | 一次性 state + 过期 |
| `StateCookieSupport` | `state.cookie_*` | Cookie 名/属性 |
| `PkceUtil` | `providers.github.pkce_*` | verifier/challenge S256 |
| `RedirectWhitelist` | `redirect_whitelist.resolve` | 白名单行为 |
| `FederatedProvider` | `providers.base.FederatedProvider` | code/enabled/configured/buildAuthorizeUrl |
| `FederatedException` | `errors.FederatedException` + handler | code → Result 包装 |

# 附录 B：错误码表

与 `server/packages/contracts/src/index.ts` 的 `FEDERATED_ERROR_CODES` 完全一致：

| code | 常量 | 含义 |
|---|---|---|
| 50300 | NOT_CONFIGURED | provider 未配置/停用 |
| 40110 | CANCELLED | 用户取消授权 |
| 40111 | STATE_INVALID | state 失效 |
| 40112 | CODE_INVALID | 授权 code 失效 |
| 40113 | SUBJECT_MISSING | 外部身份 subject 缺失 |
| 40114 | APP_CREDENTIAL_INVALID | 第三方应用凭证被拒 |
| 40115 | UNIONID_MISSING | 微信 unionid 缺失 |
| 40310 | REBIND_REQUIRED | 需要重新绑定 |
| 40311 | ACCOUNT_DISABLED | 账号停用 |
| 40312 | BIND_CONFLICT | 绑定冲突 |
| 40313 | UNBIND_LAST_METHOD | 不可解绑最后登录方式 |
| 40314 | EXPERIENCE_TENANT_UNAVAILABLE | 体验租户不可用 |
| 40320 | SCOPE_INSUFFICIENT | scope 不足 |
| 40910 | EMAIL_CONFLICT | 邮箱冲突 |
| 42900 | RATE_LIMITED | 限流 |
| 50200 | PROVIDER_ERROR | 第三方服务异常 |

通用 Result 码：200 success / 401 unauthorized / 403 forbidden / 404 notFound / 500 fail。

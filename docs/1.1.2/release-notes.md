# v1.1.2 交付记录（FastAPI 版接口复刻：FB0–FB4 完成，已部署）

> 日期：2026-12-16（初版）/ 2026-12-24（FB4 部署补记）｜ 需求：`docs/1.1.2/spec.md` ｜ 设计：`docs/1.1.2/design.md` ｜ 任务：`docs/1.1.2/tasks.md`
> **当前状态：FB0–FB3 代码完成并通过语法/静态校验；FB4 已部署到 `https://wayto.ai/emis/api/***`（2026-12-24，`/emis/health` 200、11 端点挂载、鉴权正常）；GitHub/微信 provider 待注入真实凭证启用；T-FB5-02（Java mvn 回归）与 FB0-01（golden JSON 采集）需 Java 实跑环境，本轮未执行。**

## 1. 交付范围

| 批次 | 内容 | 状态 |
| --- | --- | --- |
| FB0 契约基线 | errors.py（16 码）、schemas.py（全部 DTO + camelCase alias） | 已实施 |
| FB1 骨架与数据层 | create_app 工厂、config/database/models、wsgi.py、requirements.txt、.env.example | 已实施 |
| FB2 账号认证 | JWT/ContextVar/限流/本地审计 + login/register/me/user delete 4 端点 | 已实施 |
| FB3 联合登录 | state/Cookie/PKCE/白名单/provider + 7 端点 + 联合审计 | 已实施 |
| FB4 集成与部署 | cPanel app 注册、wayto.ai 验 token 对接、全量契约测试 | **已部署**（2026-12-24，`https://wayto.ai/emis/api/***`；provider 待凭证） |
| FB5 收口 | T-FB5-01 口令/密钥扫描、T-FB5-03 发布说明 | 已实施 |
| FB5 其余 | T-FB5-02（mvn 回归）、FB0-01 golden JSON | 未执行（需 Java 实跑/依赖环境） |

## 2. 实现清单

| 模块 | 文件 | 内容 |
| --- | --- | --- |
| 契约基线 | `fastapi/app/errors.py` | 通用码 200/401/403/404/500 + 16 个联合登录码（含 40320）、FederatedException / FederatedNotFoundException / AuthError / DomainError |
| 契约基线 | `fastapi/app/schemas.py` | `Result[T]`、`LoginRequest`、`RegisterRequest`、`LoginResponse`、`UserInfoResponse`、`ProviderStatusView`、`BindingView`、`BindResult`；全部 `Field(alias=...)`；时间 `yyyy-MM-ddTHH:mm:ss` |
| 配置与数据层 | `fastapi/app/config.py` | 仅从环境变量读取配置；必需项缺失或 `EMIS_JWT_SECRET<32B` 启动失败（只报变量名，不回显值） |
| 配置与数据层 | `fastapi/app/database.py`、`models.py` | SQLAlchemy 2.x + PyMySQL 延迟引擎；5 张表严格映射 `schema.sql`，不建新表 |
| 应用骨架 | `fastapi/app/main.py`、`wsgi.py` | `create_app()` 工厂、JWT→ContextVar 中间件、6 类异常 handler、`/health`、`a2wsgi` 暴露 `application` |
| 账号认证 | `fastapi/app/security.py`、`context.py`、`ratelimit.py`、`audit.py` | HS256 JWT（8 项 claim）、请求级身份隔离、4 组限流阈值、`emis_auth_audit` 写入 |
| 账号认证 | `fastapi/app/routes/auth.py`、`services/user_service.py` | login / register / me / DELETE user/{id}；BCrypt 兼容 Java；注册落租户 2 |
| 联合登录 | `fastapi/app/state.py`、`redirect_whitelist.py` | 一次性 state + `EMIS_FED_STATE` SHA-256 摘要 Cookie；授权码去重；白名单精确匹配（防开放重定向） |
| 联合登录 | `fastapi/app/providers/` | provider 抽象、GitHub（PKCE S256、code 换 token、privateKeyLoaded）、微信（unionid 强校验、内置浏览器引导页）、httpx 有界超时 |
| 联合登录 | `fastapi/app/routes/federated.py`、`services/federated_service.py` | 7 端点、身份解析 5 步、自助开户、绑定/解绑/列表、回调双模式、`emis_federated_audit` |
| 运行支撑 | `fastapi/requirements.txt`、`.env.example` | 全纯 Python 依赖；环境变量占位符，无真实口令/密钥 |

## 3. 契约对齐要点（含三处裁定）

1. **16 个错误码**：以 TS contracts（`server/packages/contracts/src/index.ts`）为 golden source，包含 Java 枚举未单列的 `40320 SCOPE_INSUFFICIENT`。其余 15 个与 Java `FederatedErrorCode` 逐值一致。
2. **注册缺省租户 = 2**：以 Java golden source 为准——忽略请求中的 `tenantId`，落 `EMIS_FEDERATED_PROVISIONING_DEFAULT_TENANT_ID`（默认 2）与体验角色（`role_level=2`）。`spec.md` / `tasks.md` 中早期"落租户 1"的推测已由 team-lead 同步修正。
3. **Result NON_NULL 语义**：`response_model_exclude_none=True` 保留在各路由声明；序列化统一走 `Result.to_response()`，**只省略顶层 `data=None`**，保留 `data` 内部的 `null` 字段（TS 契约中 `nickName` / `tenantId` 可为 null），避免误删契约字段。
4. **JWT**：HS256、`sub/user_name/preferred_username/role_level/tenant_id/scope/iat/exp` 共 8 项 claim、有效期 86400000ms、共享 `EMIS_JWT_SECRET`（≥32 字节）。
5. **state/Cookie/PKCE/限流/掩码**：`EMIS_FED_STATE` = SHA-256(state) 十六进制，Path=`/api/auth/federated`、Max-Age=600、HttpOnly、SameSite=Lax、非 localhost 加 Secure；PKCE S256；register=5 / authorize=20 / callback=30 / local-login=10 每分钟；subject 掩码"前3+***+后3，≤6 则 ***"。
6. **身份来源**：所有受保护端点只从 ContextVar 读取 `user_id/tenant_id/role_level/scope`，禁止从 query/body/Header 注入，绑定目标同理。

## 4. 验收门槛与实测结果

| 项 | 结果 |
| --- | --- |
| 语法检查 | `python3 -m py_compile` 全部 27 个 `.py` 文件通过 |
| 模块导入 | 静态相对导入检查通过；第三方依赖 stub 后全模块 import 冒烟通过（无循环导入/模块级 NameError） |
| 纯逻辑断言 | 16 码、40320、异常 cause、404 映射、掩码、白名单子域/userinfo 绕过全部通过 |
| 密钥与口令扫描（T-FB5-01） | 28 个文件、9 类模式（历史库口令标识、PEM 块、AKIA、GitHub PAT、JWT/DB/客户端口令字面量）**全部 0 命中**；`.env.example` 敏感项均为占位符或空值 |
| 真依赖冒烟（fastapi/pydantic/sqlalchemy/httpx） | **未执行**（本机无依赖且无网络） |
| 契约 golden JSON（FB0-01） | **未采集**（需 Java 实跑） |
| Java v1.1.1 `mvn` 回归（T-FB5-02） | **未执行**（本轮明确不做） |

## 5. 部署前提

1. 数据库：固定 `emisdb_2.0`，`EMIS_DB_URL` / `EMIS_DB_USERNAME` / `EMIS_DB_PASSWORD` 由 cPanel 环境变量注入；仓库与文档不得出现真实值。
2. JWT：`EMIS_JWT_SECRET`（≥32 字节）在 EMIS 与 wayto.ai 两侧一致；轮换会使全部 HS256 token 失效，需低峰窗口。
3. Provider：GitHub / 微信的 client_id / client_secret / app_secret / redirect_uri 全部走环境变量；redirect_uri 白名单经 `EMIS_FEDERATED_REDIRECT_WHITELIST` 配置。
4. 运行时：Python 3.12、`requirements.txt` 纯 Python 依赖可安装；`wsgi.py` 暴露 `application`，cPanel app_uri=`/auth`。
5. 安全加固：生产环境 `EMIS_DOCS_ENABLED=false`（或 basic auth）、CORS 收紧为 wayto.ai 域名、`EMIS_SKIP_DB_CHECK=false`。

## 6. 已知限制与风险

| 项 | 说明 |
| --- | --- |
| 无真依赖冒烟 | 未用真实 fastapi/pydantic/sqlalchemy/httpx 跑 `create_app()` 与 TestClient 契约测试；部署后须补跑 11 端点冒烟 |
| golden JSON 未采集 | 缺少 Java 实跑采集的 golden response 快照，逐字段契约比对尚未自动化 |
| 单实例假设 | state、限流、授权码去重均存进程内；多副本部署会失效，禁止水平扩展 |
| 双写一致性 | Java 与 FastAPI 暂时写同一组表，上线后需观察 `emis_auth_audit` / `emis_federated_audit` 一致性，建议单写多读 |
| 注册租户裁定 | 文档"租户 1"为早期推测，实现按 Java 的 2；前端若依赖旧假设需同步 |
| `/docs` 默认开启 | FB4 生产加固阶段需关闭或加 basic auth，避免接口结构外泄 |

## 7. 升级与回滚

**升级**：注入 `EMIS_DB_*` / `EMIS_JWT_SECRET` / provider 凭据 → 安装 `requirements.txt` → 注册 cPanel Python app（`app_uri=/auth`，入口 `wsgi.py:application`）→ 观察 `/auth/health`、`/auth/api/auth/login` 与审计表 → wayto.ai 用共享 secret 本地验 token（取 `sub` 为 user_id）。

**回滚**：停用 cPanel 上的 `/auth` Python app，Java v1.1.1 继续服务；数据库表与审计记录保留（不删除、不回退 schema）；不得恢复任何口令明文或默认 JWT 密钥；已签发的 HS256 token 在 TTL 内仍有效，如需立即失效须轮换 secret（会影响 Java 侧 token）。

## 8. 变更记录

| 日期 | 变更 |
| --- | --- |
| 2026-12-16 | 创建 v1.1.2 发布说明；FB0–FB3 代码完成，FB4 部署待做 |
| 2026-12-16 | T-FB5-01 口令/密钥扫描完成（28 文件 0 命中）；T-FB5-03 本说明发布 |
| 2026-12-24 | FB4 部署完成：FastAPI 版部署到 `https://wayto.ai/emis/api/***`（app_uri=`/emis`，复用 `waytoai_wtdb10` 新建 8 张表），含 5 处 redirect fragment / Cookie path / email claim 补丁；`/emis/health` 200、11 端点挂载、鉴权正常；GitHub/微信 provider 待凭证启用。详见 `docs/1.1.2/deployment-wayto-ai.md` |

## 9. FB4 部署补记（2026-12-24）

实际部署与原设计差异（以 `docs/1.1.2/deployment-wayto-ai.md` 为准）：

- **挂载路径**：由 `/auth` 调整为 `/emis`（`https://wayto.ai/emis/api/***`），`EMIS_FEDERATED_COOKIE_PATH=/emis/api/auth/federated`。
- **数据库**：由独立库 `emisdb_2.0` 调整为同实例复用 `waytoai_wtdb10`，仅新建 `emis_*` / `oauth2_*` 共 8 张表，与 wayto.ai 业务表隔离。
- **代码补丁**：新增 `EMIS_FEDERATED_COOKIE_PATH`、redirect 回调 `#access_token=` fragment、JWT `email` claim（5 个文件 + 2 个测试），对齐 `linlan.net/emis` / `wayto.ai/emis` 双重部署场景。
- **前端对接**：`AUTH_BASE` 需指向 `https://wayto.ai/emis`；`LoginView` / `AuthCallbackView` 已按 fragment token 改造。
- **待办**：GitHub OAuth App 申请与凭证注入、微信网站应用 AppID 确认、provider 启用后 11 端点冒烟与 Java `mvn` 回归。

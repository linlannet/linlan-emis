# 版本

> 各版本详情见 `docs/1.0.0/` 架构文档；以下按模块记录功能更新。

## 版本号：1.1.2
- 更新日期：2026-12-16
- 状态：FastAPI 契约等价实现（FB0–FB3 代码完成并通过语法/静态校验；FB4 cPanel 部署与 wayto.ai 对接待做；golden JSON 采集与 Java `mvn` 回归未执行）

- **定位**：v1.1.2 是与 Java v1.1.1 **并存**的 Python FastAPI 实现，不替换 Java 版；共用 `emisdb_2.0` 表结构（`schema.sql` 5 张表），部署于 cPanel（Python 3.12 + `a2wsgi`，`app_uri=/auth`），作为 wayto.ai 的统一身份提供者。不做 OIDC Provider 端点（Java SAS 仍是唯一 OIDC 签发方）。
- **契约复刻**：11 个端点（账号认证 4 + 联合登录 7）与 Java v1.1.1 逐字段一致；`Result<T>` / camelCase / 16 个联合登录错误码（含 `40320 SCOPE_INSUFFICIENT`）+ 5 个通用码；TS contracts（`server/packages/contracts`）为 golden source，不改；`Result.to_response()` 只省略顶层 `data=None`，保留 `data` 内部可空字段。
- **认证与安全**：HS256 共享 `EMIS_JWT_SECRET`（≥32B，8 项 claim，24h），wayto.ai 本地验签（`sub`=user_id）；请求级 ContextVar 身份；state 一次性 + `EMIS_FED_STATE` SHA-256 摘要 Cookie + PKCE S256 + 重定向白名单；限流 register 5 / authorize 20 / callback 30 / local-login 10 每分钟；subject 掩码；本地/联合审计分表写入。
- **数据**：SQLAlchemy 2.x + PyMySQL 只读复用 `schema.sql`，不建新表、不改列；BCrypt 与 Java 互通；wayto.ai 同实例不同库（`waytoai_wt2`），互不写对方表。
- **配置与密钥**：仅环境变量 / 0600 文件注入，缺 `EMIS_DB_*` 或 secret<32B 启动失败（只报变量名）；28 个文件、9 类模式扫描 0 命中（T-FB5-01）。
- **文档**：新增 `docs/1.1.2/` 四件套（`spec.md` / `design.md` / `tasks.md` / `release-notes.md`）；根目录 `README.md` / `README.en.md` / `llms.txt` / `AGENTS.md` 同步 v1.1.2。
- **已知限制**：单实例（state/限流/授权码去重进程内，禁止水平扩展）；真依赖冒烟与 golden JSON 未执行，部署后须补跑 11 端点冒烟；`/docs` 生产需关闭或加 basic auth；双实现写同一组表需观察审计一致性（建议单写多读）。

## 版本号：1.1.1
- 更新日期：2026-11-19
- 状态：安全基线补丁 + scope + 服务客户端（Java 后端已实施，测试通过；真实 GitHub/微信手工验证待执行）

- **安全基线补丁（PATCH-01..13）**：
  - 移除仓库明文数据库口令，生产仅 `EMIS_DB_*` 注入；缺变量启动失败
  - JWT secret 生产必须 `EMIS_JWT_SECRET` 且 ≥32 字节；standalone 仅本地 dev 值
  - OIDC JWKS 支持 `file`（PKCS#8 PEM + 稳定 `kid`）与 `standalone auto`；重启不再失效
  - `/api/auth/register` 增加 5 次/分钟限流；`X-Forwarded-For` 默认不信任
  - 新增 `emis_auth_audit`（登录/注册/注销 8 类事件，失败降级）
  - introspect/revoke 种子客户端（默认关闭，仅 SAS 令牌有效）
  - 修正 1.0.0 架构注记、CHANGELOG 演进分期、§6.1 快照列/头像长度、登出边界
- **scope（CAND-13）**：封闭字典 v1；角色白名单配置驱动；HS256/SAS 令牌新增 `scope` claim；旧令牌按角色兜底；缺少 scope 返回 `40320`；支持 `EMIS_SCOPE_ENABLED=false` 回滚
- **服务客户端（CAND-14）**：SAS 原生 `client_credentials`；`sub=client_id`、`tenant_id`/`scope`/`grant_type`/`principal_type` claims；默认关闭、无管理 CRUD；禁止 `/api/**`
- **测试**：58 项单元测试 + `FederatedLoginIT` 5/5

### 工程结构调整（TypeScript DSH 插件骨架，暂停）
- **说明**（对齐 dsh-ontology 的 packages/tests/docs 模式；TypeScript 工程全部收敛到 `server/`，Java 工程（`backend` + `test-client`）全部收敛到 `backend/`）：
  - 新增 `server/` —— TypeScript API（Fastify BFF 网关，默认 8091，转发到 Java `EMIS_BACKEND_URL`），不再使用 Python
  - 新增 `packages/contracts`（与 Java 对齐的 `Result`/`LoginResponse`/业务码/联合登录 DTO）与 `packages/api-core`
  - 新增 `tests/`（Vitest）与根 `package.json` / `pnpm-workspace.yaml` / `tsconfig.base.json`
  - Java 核心保留在 `backend/`；TS 层只做网关，不重写 IAM
  - `docs/1.1.1/` 四件套（补丁 + scope + 服务客户端）已就绪，代码待实施

## 版本号：1.1.0
- 更新日期：2026-11-17
- 状态：联合登录（GitHub App + 微信扫码）交付
- 设计文档：`docs/1.1.0/`（`spec.md` / `design.md` / `tasks.md` / `release-v1.1.0-development-notes.md`）

- **后端 backend（emis-backend，v1.1.0）**：
  - **联合登录**：GitHub **App** user-to-server 授权（PKCE S256，`ghu_` token，不依赖 installation、不限制组织成员）；微信开放平台**网站扫码**（`snsapi_login`）
  - **身份主键**：GitHub = 数字用户 ID；微信 = **unionid**（缺失直接 `40115`，禁止回退 openid；openid 仅记录最近一次）
  - **自助开户**：免管理员审批，无本地账号时直接落库，默认 **体验租户 `tenant_id=2`** + **体验角色 `role_level=2`**
  - **账号映射**：同邮箱/手机号命中既有账号 → `40910`，必须先本地登录后绑定，禁止静默合并；历史解绑/失效 → `40310`
  - **绑定/解绑**：7 个端点（发起登录/发起绑定/统一回调/绑定列表/解绑/provider 状态/微信内置浏览器引导）；解绑最后一个登录方式 → `40313`；绑定/解绑不改变 `user_name`/`tenant_id`/`role_level`
  - **令牌**：平台令牌复用既有 **HS256** JWT（claims 与本地登录完全一致）；OIDC 侧保持 **RS256 + `/oauth2/jwks`**
  - **安全**：state 一次性（≤10 分钟）+ 摘要 Cookie、授权码一次性去重、GitHub 启用 PKCE、密钥零入库（环境变量）、日志与审计 subject 掩码、最小限流（发起 20/回调 30/本地登录 10 每分钟）
  - **错误码**：15 个业务码（`50300`、`40110~40115`、`40310~40314`、`40910`、`42900`、`50200`）
  - **安全修复**：`emis.tenant.header-trust-enabled` 默认 `false`，伪造 `X-Role-Level`/`X-User-Id`/`X-Tenant-Id` 不再覆盖 JWT 身份（修复 `@RequiresRole` 绕过风险）；`UserController.delete` 重复调用 `softDelete` 修正；登录新增限流
  - **安全链拆分**：授权服务器（SAS，RS256）与 `/api`（HS256 JWT）分链，修复带平台 JWT 调用 `/api/**` 被 RS256 Bearer 解析拦截的问题
  - **行为变更**：`/api/auth/register` 忽略请求体 `tenantId`，统一落体验租户、`role_level=2`
  - **数据模型**：新增 `emis_federated_identity`（active/unbound/invalid 三态，`active_flag` 复合唯一）与 `emis_federated_audit`（27 类事件，双库幂等 DDL）
  - **测试**：新增 16 个测试类（含 `FederatedLoginIT` 端到端：首登开户、授权码重放、邮箱冲突、unionid 缺失、伪造 Header）
- **1.2+ 候选（本期不实现）**：其他 IdP（飞书/企微/任意 OIDC，dsh-java 侧自行接入）、provider 注册表/SPI/优先级路由/管理后台、SAML/CAS、MFA/OTP/短信、令牌吊销黑名单、跨租户绑定、微信多端 openid 管理、审计看板、体验租户升级接口、GitHub App JWT/私钥托管
- **AI agent 友好性优化**：README 中英双语同步联合登录能力、环境变量与错误码；`AGENTS.md` 补齐 `federated` 包边界、7 端点与零密钥约定；`llms.txt` 更新为 v1.1.0 能力摘要；新增 `docs/1.1.0/` 四件套

## 版本号：1.0.0
- 更新日期：2026-11-13
- 状态：开发预览（P0 最小后端骨架已落地）

- **后端 backend（emis-backend）**：
  - 本地账号登录（用户名/密码，BCrypt）+ JWT（jjwt 0.12.6）签发
  - 多租户内核：`tenant_id` + `TenantContext` + 行级隔离
  - 基础角色：`role_level`（0 主任 / 1 研究员 / 2 访客）+ `@RequiresRole`（fail-closed）
  - 接口：`POST /api/auth/login`、`POST /api/auth/register`、`GET /api/auth/me`、`DELETE /api/auth/user/{id}`（需 roleLevel=0）
  - 默认账号：`admin/admin123`(roleLevel=0)、`guest/guest123`(roleLevel=2)
  - 数据源：H2（standalone 零依赖）/ MySQL（生产）
- **测试客户端 test-client（linlan-emis-test-client）**：
  - 标准 OIDC 授权码登录 BuddyOne，展示 id_token 中的 `tenant_id` / `role_level` claim
  - 对标 DSH-Desktop / xiaolan 接入 SSO 的参考实现
- **AI 可发现性（默认文件补齐，参考 dsh-java）**：
  - 新增 `AGENTS.md`（构建/测试命令与约定）、`llms.txt`（面向 LLM 的项目摘要）、`README.en.md`（英文 README），以及本 `CHANGELOG.md`
  - `README.md` 补充 "For AI" 链接（指向 `llms.txt` / `AGENTS.md`）
  - **设计四件套初始化（参考 dsh-java 0.2.3 模板）**：新增 `docs/1.0.0/spec.md`（需求规格）/ `design.md`（技术方案）/ `tasks.md`（任务清单）/ `release-v1.0.0-development-notes.md`（开发说明），复用既有 `01-architecture.md`~`04-permission-model.md`；架构文档由 `docs/` 重组至 `docs/1.0.0/`
  - **版本对齐**：backend / test-client 版本统一为 `1.0.0`（与文档版本一致）

## 演进分期
- **P0（已完成）**：最小后端骨架——本地登录 + JJWT 签发 + `tenant_id`/`role_level` + `TenantContext` + `@RequiresRole`(fail-closed)
- **P1**（已完成，v1.1.0）：**GitHub App + 微信扫码**两条联合登录（Google/飞书/企微/任意 OIDC 由 dsh-java 自行接入）；短信/OTP 仍为后续候选
- **P2**（已完成）：**spring-authorization-server 1.x** 标准化 OAuth2/OIDC 端点 + JWKS；dsh-java/DSH-Desktop/xiaolan 作为客户端/资源服务器接入
- **P3**：`tenant_id` 硬隔离（MyBatis 行级隔离插件）+ 权限语义统一（`role_level`/`@RequiresRole` 与下游对齐）
- **FastAPI 轨道**（v1.1.2，FB0–FB3 完成）：Java v1.1.1 契约等价 Python 实现，共用 `emisdb_2.0`，cPanel + wayto.ai 共享密钥验 token；不做 OIDC Provider；FB4 部署与全量契约测试待做

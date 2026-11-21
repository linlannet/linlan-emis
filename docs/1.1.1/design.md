# linlan-emis (BuddyOne) v1.1.1 实现方案 —— 安全基线补丁 + scope 白名单 + 服务客户端（PATCH-01..13 / CAND-13 / CAND-14）

> **需求来源**：`docs/1.1.0/spec.md` §14.5（R5，2026-11-18）PATCH-01..13、§14.8 优先级矩阵、§14.10 计数口径；`docs/1.1.0/design.md`（v1.1.0 实现方案）；`docs/1.1.0/linlan-emis交叉分析-MOVO对标.md`。
> **性质**：1.1.1 是**缺陷修复 / 文档纠错 / 安全加固**补丁包，**不新增业务功能**（spec §14.5 版本归属约束）。1.1.0 已交付的 `federated` 包、7 个端点、15 个错误码、27 类审计事件**不重写**，只做增量补丁。
> **文档状态**：首版（2026-11-19）。文中标注 **【决定】** 为设计阶段自主决定、**【待确认】** 为需评审/实测确认项。所有代码位置为当前仓库实际行号，实施时以符号定位为准。

---

> **版本合并（2026-11-19）**：用户决定取消独立 v1.2.0 版本，原 `docs/1.2.0/design.md` 已**整体并入本文件第三部分**。PATCH-01..13 与 CAND-13 / CAND-14 同属 v1.1.1；CAND-15..22 只作候选边界，不在本版本实施。后续如需新增版本（1.1.2 / 1.2.x），须经用户批准后再建目录并同步 `pom.xml`。
>
> **阅读顺序**：第一、二部分 = 补丁包；第三部分 = 功能增量（原 1.2.0 规划，编号保留）。交付批次见 §2.9 与 §三-2.6。

## 章节导航（PATCH → 第一/二部分）

| 编号 | 主题 | 本文落位 |
| --- | --- | --- |
| PATCH-01 | 明文库口令 | §2.2.1 |
| PATCH-02 | JWT 默认密钥 | §2.2.2 |
| PATCH-03 | JWKS 持久化 + 稳定 `kid` | §2.2.3 |
| PATCH-04 | 注册限流 | §2.3.1 |
| PATCH-05 | XFF 信任 | §2.3.2 |
| PATCH-06 | 本地登录/注册/注销审计 | §2.4 |
| PATCH-07..12 | 文档一致性 | §2.6 |
| PATCH-13 | introspect/revoke 客户端 | §2.5 |
| 横切 | 契约、数据模型、测试、批次、回滚 | §2.7 / §2.8 / §2.9 / §2.10 / §2.11 |

---

# 一、需求与存量功能关系分析

## 1.1 补丁包定位与硬约束

### 1.1.1 目标

1. **关闭可被利用的安全缺陷**：仓库内明文库口令、可预测的 JWT 密钥、重启即变的 JWKS、公开注册无限流、可伪造的 `X-Forwarded-For`。
2. **补齐审计起点**：local 登录成功/失败、注册、注销进入与联合登录**同构**的审计存储（`provider` 语义不混用）。
3. **消除文档与实现的漂移**：计数、`CHANGELOG` 演进分期、1.0.0 架构注记、§6.1 数据约束、两条登出路径、AC 表格断行。
4. **登记令牌生命周期事实**：`/oauth2/introspect`、`/oauth2/revoke` 已由 SAS 提供，但缺下游客户端与"HS256 平台 JWT 不可撤销"的明确说明。

### 1.1.2 硬约束（来自 spec §14.5 / §14.7 / AGENTS.md，设计不得回退）

| # | 约束 | 设计侧落实 |
| --- | --- | --- |
| H-1 | 补丁批次不得夹带 CAND 功能 | CAND-13/14 已并入本文件**第三部分**（原 `docs/1.2.0/design.md`），与补丁同属 v1.1.1 但**批次分离**（PB0–PB4 全绿后才开 FC1）；补丁阶段唯一"前向"动作为审计表预留 `subject_type` / `client_id` 两列（见 §2.4.5 与 §2.11 D-1.11） |
| H-2 | 零新增第三方依赖 | 密钥解析、IP 解析、审计写入全部用 JDK + Spring 既有能力（§2.11 D-1.01） |
| H-3 | 密钥零入库、零日志、零响应 | 库口令只经环境变量注入；JWT 密钥与 RSA 私钥只经环境变量/受限文件；任何日志只输出布尔/长度/指纹前缀 |
| H-4 | HS256 平台 JWT 与 RS256 OIDC 令牌边界不得混淆 | 1.1.1 不改变两条链的签发器与过滤器（`JwtUtil` / `SecurityConfig` 链拆分保持）；PATCH-03 只替换 RSA 密钥来源 |
| H-5 | 1.1.0 已交付代码不得重写 | `federated/**` 仅做"取 IP 的单一替换点"（PATCH-05）与"审计写入点外置"（PATCH-06 新增包），不改 27 事件语义 |
| H-6 | 不引入 provider 注册表/SPI/优先级路由/管理后台/配置热更新 | PATCH-13 的 introspect 客户端是**标准 OAuth2 客户端**（`RegisteredClient`），不是 provider；CAND-14 同理（1.2.0 说明） |
| H-7 | 不改既有响应契约 | PATCH-04 超限沿用 `42900` + HTTP 429；PATCH-06 审计失败不阻断主流程、不改 HTTP 码 |

### 1.1.3 本期明确不做

- 不做密钥轮换调度、KMS/Vault 集成（CAND-20，1.2.x）。
- 不做令牌黑名单、不做平台 JWT 即时失效（CAND-06 已关闭，OQ-01）。
- 不做审计查询接口 / 看板 / 外发（CAND-15，1.2.0；PATCH-06 只写不读）。
- 不做多实例共享 state / 限流外置（CAND-19）。
- 不做 MFA、会话治理、管理控制台（CAND-17/18，§14.7）。

---

## 1.2 需求功能与存量功能对比

### 1.2.1 已实现功能（可直接复用，100% / 75%）

| 需求功能 | 存量功能 | 代码位置 | 匹配度 |
| --- | --- | --- | --- |
| 登录失败限流（PATCH-04 的复用基座） | `RateLimitGuard` 1 分钟固定窗口，按 `(scope, ip)` 计数，超限抛 `RATE_LIMITED(42900)` | `federated/security/RateLimitGuard.java:27-73` | 100% |
| 登录接口已接入限流（先例） | `/api/auth/login` 已调用 `checkLocalLogin`，`RateLimitGuard` 已注入 `AuthController` | `user/controller/AuthController.java:32-41` | 100% |
| 限流阈值可配 | `emis.federated.rate-limit.*`（authorize 20 / callback 30 / local-login 10） | `federated/config/FederatedProperties.java:151-165`；`application.yml:67-70` | 100% |
| 审计落表 + 结构化日志 + 失败降级 | `FederatedAuditService.record`（try/catch 包裹 insert，再 `log.info`） | `federated/audit/FederatedAuditService.java:28-60` | 75%（可复用模式，不可复用表） |
| 审计表字段（结果/错误码/request_id/IP/UA/掩码 subject） | `emis_federated_audit` 11 列 | `schema.sql:129-143` | 75%（字段同构，`provider` 语义不符） |
| 请求关联 ID | `RequestIdFilter` 写入 MDC `request_id` | `federated/security/RequestIdFilter.java` | 100% |
| 敏感值掩码 | `SensitiveMasker.maskSubject` | `federated/security/SensitiveMasker.java` | 100% |
| SAS 令牌端点（introspect/revoke/jwks） | `getEndpointsMatcher()` 全量纳入 `@Order(1)` 链 | `security/SecurityConfig.java:50-64` | 100%（端点已具备） |
| 客户端注册仓库 | `JdbcRegisteredClientRepository` + `oauth2_registered_client` | `security/SecurityConfig.java:100-102`；`schema.sql:36-52` | 100% |
| 客户端种子模式 | `DataInitializer.seedTestClient` 幂等 `findByClientId → save` | `config/DataInitializer.java:143-161` | 100% |
| 服务端 issuer 配置 | `spring.security.oauth2.authorizationserver.issuer` | `application.yml:24`、`application-standalone.yml:24` | 100% |
| standalone / 生产双 profile 开关 | 脚本 `--spring.profiles.active=standalone` | `scripts/start-local-jar.sh:79` | 100% |

### 1.2.2 需要扩展的功能（部分匹配，需改造后复用）

| 需求功能 | 存量功能 | 差异说明 | 扩展方向 |
| --- | --- | --- | --- |
| PATCH-02 JWT 密钥强制注入 | `emis.jwt.secret` 在 `application.yml:34` 与 `application-standalone.yml:34` 都有硬编码默认串；`JwtUtil` 构造直接 `Keys.hmacShaKeyFor` | ①输入差异：生产需要"缺失即失败"，现状是"有默认值即通过"；②校验差异：jjwt 只在 <256 bit 时抛 `WeakKeyException`（运行期隐式），无启动期显式语义 | `JwtUtil` 增加显式校验（空 → 启动失败；`< 32B` → 启动失败；等于内置 dev 串且非 standalone → `WARN`）；yml 改为 `${EMIS_JWT_SECRET:}`（standalone 保留 dev 值） |
| PATCH-03 JWKS 持久化 | `SecurityConfig.jwkSource()` 每次启动 `KeyPairGenerator` + `UUID.randomUUID()` 作 `kid` | ①输入差异：现状无"密钥文件"概念；②一致性差异：多实例/重启后 `kid` 与公钥全变；③语义差异：现状无"缺失/不可读"分支 | 新增 `OAuth2JwkProperties` + `JwkSourceFactory`：`mode=file` 读 PKCS#8 PEM，`mode=auto` 仅 standalone 生成；`kid` 用公钥指纹派生；`SecurityConfig` 改为注入工厂产出的 `JWKSource` |
| PATCH-04 注册限流 | `/register` 未调用 `RateLimitGuard`；`RateLimitGuard` 只定义 3 个 scope | ①入口差异：`register` 方法无 `HttpServletRequest` 参数；②scope 差异：无 `local.register` | `AuthController.register` 增加 `HttpServletRequest` 形参并首行调用；`RateLimitGuard` 增加 `SCOPE_REGISTER` + `checkRegister`；`RateLimit` 增加 `registerPerMinute`（默认 5） |
| PATCH-05 XFF 信任 | `RateLimitGuard.clientIp` 与 `FederatedAuditService.clientIp` 各自实现且**无条件**取 `X-Forwarded-For` 首段 | ①重复实现两处（漂移风险）；②默认不安全；③无配置开关 | 抽取 `ClientIpResolver`（Spring 组件）+ `emis.rate-limit.trust-forwarded-for=false`；两处改为注入调用 |
| PATCH-06 本地审计 | 仅 `federated` 审计；`UserService.login/register/softDelete` 无任何审计调用 | ①事件域差异：本地事件不得带 `provider`；②表语义差异：`emis_federated_audit.event_type` 注释绑定 `FederatedAuditEventType`（27 项），塞入本地事件会让枚举与注释失真；③事务差异：`softDelete` 有 `@Transactional`，审计写入需定义回滚语义 | **新增** `emis_auth_audit` 表 + `net.linlan.emis.audit` 包（见 §2.4 二选一结论） |
| PATCH-13 introspect/revoke 客户端 | 只有 `test-client`（授权码 + 刷新），无下游资源服务器客户端 | ①客户端差异：缺 `introspect`/`revoke` 用途的凭据；②文档差异：README/AGENTS/llms 未声明"仅 SAS 存储令牌可撤销" | `DataInitializer` 幂等种子 `emis-introspector`（secret 由 env 注入，缺失则跳过 + `WARN`）；文档补 §2.6 与 README/AGENTS/llms |

### 1.2.3 需要新增的功能或接口（存量 0%）

按模块分组，只列"新增类型/新增配置"，不列实现细节。

**（1）配置与密钥域（`net.linlan.emis.security` / `net.linlan.emis.config`）**

| 新增单元 | 输入 | 输出 | 核心逻辑 | 依赖 |
| --- | --- | --- | --- | --- |
| `OAuth2JwkProperties`（`@ConfigurationProperties("emis.oauth2.jwk")`） | `mode`、`private-key-path`、`kid`（可选覆盖） | 不可变配置视图 | 启动期校验 `mode` 取值、`file` 模式必填 path | Spring Boot 配置绑定 |
| `JwkSourceFactory`（`@Component`） | `OAuth2JwkProperties` | `JWKSource<SecurityContext>` | `file`：读 PEM → `RSAPrivateCrtKey` → 推导公钥 → `RSAKey(kid=指纹)`；`auto`：生成 2048 位临时密钥 + `WARN`；不可读/格式错 → 启动失败 | JDK `KeyFactory`；`com.nimbusds.jose.jwk.RSAKey`（SAS 传递依赖，零新增） |
| `JwtSecretValidator`（或 `JwtUtil` 构造内校验） | `emis.jwt.secret`、`emis.jwt.expiration-ms`、当前 profile | 校验结果 / 启动异常 | 空 → 失败；`< 32B` → 失败；等于内置 dev 串且非 standalone → `WARN` | `Environment` |

**（2）请求边界域（`net.linlan.emis.security`）**

| 新增单元 | 输入 | 输出 | 核心逻辑 | 依赖 |
| --- | --- | --- | --- | --- |
| `ClientIpResolver`（`@Component`） | `HttpServletRequest` | `String` 客户端 IP（≤64 字符） | `trust-forwarded-for=false` → `getRemoteAddr()`；`true` → `X-Forwarded-For` 首段（非空）；两者都做长度截断与空值兜底 `"unknown"` | `emis.rate-limit.trust-forwarded-for` |

**（3）本地审计域（`net.linlan.emis.audit`，新增包）**

| 新增单元 | 输入 | 输出 | 核心逻辑 | 依赖 |
| --- | --- | --- | --- | --- |
| `LocalAuditEventType`（enum） | — | 稳定事件名 | 8 个事件（`LOCAL_LOGIN_SUCCESS`/`FAILED`/`ACCOUNT_DISABLED`/`PASSWORD_UNUSABLE`、`LOCAL_REGISTER_SUCCESS`/`FAILED`、`LOCAL_USER_DELETED`/`FAILED`） | 无 |
| `AuthAuditEvent`（record） | 事件类型/结果/错误码/request_id/user_id/tenant_id/subject_type/client_id/IP/UA/extra | 不可变事件 | 长度截断在构造内完成 | 无 |
| `AuthAuditMapper`（MyBatis） | `AuthAuditEvent` | `int` 影响行数 | 单条 `INSERT`，无查询方法（本期） | `schema.sql` 新表 |
| `AuthAuditService` | `AuthAuditEvent` | `void` | `enabled` 开关 → insert；异常 catch → `WARN` + 计数指标占位；`log.info` 结构化脱敏日志 | `AuthAuditMapper`、`ClientIpResolver`、`emis.audit.enabled` |

**（4）令牌生命周期域**

| 新增单元 | 输入 | 输出 | 核心逻辑 | 依赖 |
| --- | --- | --- | --- | --- |
| `OAuth2ClientSeedProperties`（`@ConfigurationProperties("emis.oauth2.seed")`） | introspector 的 `enabled`/`client-id`/`client-secret`/`scopes` | 配置视图 | 未启用或缺 secret → 跳过种子 | Spring Boot 配置绑定 |
| `DataInitializer.seedIntrospectorClient()`（既有类新增私有方法） | 上述配置 | 幂等注册结果 | `CLIENT_SECRET_BASIC` + `client_credentials`（SAS 要求 grant 非空）+ `scope=token:introspect,token:revoke` + `accessTokenTimeToLive(5m)` | `RegisteredClientRepository` |

> **不新增**：业务端点、Controller、DTO、错误码、审计事件（联合登录 27 类不变）。

---

## 1.3 PATCH → 设计落位映射（逐条）

| 编号 | 需求层处置 | 设计落位（包/类/文件） | 交付形态 | 验收映射 |
| --- | --- | --- | --- | --- |
| PATCH-01 | 生产数据源仅环境变量注入；仓库无真实口令；口令视为已泄露需轮换 | `application.yml`（datasource 三段）、新增 `DataSourceCredentialsValidator`、`scripts/start-mysql-jar.sh` 注释、`README.md`/`README.en.md` 运维段 | 配置 + 校验 + 文档 | AC-P01-1..3 |
| PATCH-02 | 非 standalone 缺 secret 启动失败；≥32B；standalone 保留 dev 值并显式标注 | `application.yml`、`application-standalone.yml`、`JwtUtil`（校验） | 配置 + 代码 + 文档 | AC-P02-1..4 |
| PATCH-03 | 生产从受限文件加载 RSA 并稳定 `kid`；无配置仅 standalone 生成临时密钥 + `WARN` | `OAuth2JwkProperties`、`JwkSourceFactory`、`SecurityConfig`（改注入）、`application*.yml`、`README` | 配置 + 代码 + DDL 无 | AC-P03-1..5 |
| PATCH-04 | 注册与登录同级限流；超限 `42900`；不改响应契约 | `RateLimitGuard`（+scope/method）、`FederatedProperties.RateLimit`、`AuthController.register`、`application*.yml` | 代码 + 配置 | AC-P04-1..3 |
| PATCH-05 | 默认不信任转发头；统一取 IP 工具 | `ClientIpResolver`、`RateLimitGuard`（替换静态方法）、`FederatedAuditService`（替换私有方法）、`application*.yml` | 代码 + 配置 | AC-P05-1..3 |
| PATCH-06 | 本地事件进入同一审计存储且 `provider` 为空；字段与联合审计一致且脱敏 | `schema.sql`（`emis_auth_audit`）、`net.linlan.emis.audit.*`、`UserService`（3 个写入点） | DDL + 代码 | AC-P06-1..5 |
| PATCH-07 | 计数 106 / 104（R5 已修） | `docs/1.1.0/spec.md:1831-1841` 校验项 | 文档校验 | AC-P07-1 |
| PATCH-08 | `CHANGELOG` P1 演进分期改写 + v1.1.1 分节 | `CHANGELOG.md:45-50`（演进分期）、新增 v1.1.1 节 | 文档 | AC-P08-1 |
| PATCH-09 | `01-architecture.md` 增加 R4 注记，不改历史语义 | `docs/1.0.0/01-architecture.md:24`、`:85` 附近插入注记块 | 文档 | AC-P09-1 |
| PATCH-10 | §6.1 增补 `tenant_id` 快照与头像 255 截断 | `docs/1.1.0/spec.md:1008-1028`（§6.1 追加两条） | 文档 | AC-P10-1 |
| PATCH-11 | README/AGENTS 说明两条登出路径与 JWT 无状态边界；AC-24 手工步骤补登出 | `README.md` 端点表后、`AGENTS.md` Federation 段、`docs/1.1.0/design.md:1976-1983`（§2.8.6 手工步骤） | 文档 | AC-P11-1 |
| PATCH-12 | AC 表格断行（R5 已修） | `docs/1.1.0/spec.md:1141-1142` 校验项 | 文档校验 | AC-P12-1 |
| PATCH-13 | 注册最小 introspect/revoke 客户端；文档明确 HS256 不可撤销 | `OAuth2ClientSeedProperties`、`DataInitializer`、`application*.yml`、`README`/`AGENTS`/`llms.txt` | 配置 + 代码 + 文档 | AC-P13-1..5 |

---

## 1.4 存量功能详细分析（契约级）

### 1.4.1 `JwtUtil`（平台令牌唯一签发点）

| 维度 | 现状 | 对补丁的含义 |
| --- | --- | --- |
| 接口契约 | `JwtUtil(String secret, long expirationMs)`；`generateToken(Long, String, Integer, Long)`；`parseToken/validateToken` + 4 个 getter | PATCH-02 只在构造期加校验；**方法签名不变**（1.2.0 才考虑 `scope` 重载） |
| 业务规则 | `Keys.hmacShaKeyFor(secret.getBytes(UTF_8))`；claims = `sub/user_name/preferred_username/role_level/tenant_id`；`exp = now + expirationMs` | 密钥长度不足时 jjwt 抛 `WeakKeyException`，发生在**首次签发**而非启动 → 必须在构造期前置校验（PATCH-02） |
| 扩展点 | 无接口、无 SPI | 不引入（红线）；校验用同一构造参数，不新增 bean 依赖 |
| 约束 | 单例无状态；`SecretKey` 常驻内存 | 禁止把 secret 写日志/异常文案；异常文案只报"长度不足"，不回报值 |

### 1.4.2 `SecurityConfig`（两条安全链 + JWKS）

| 维度 | 现状 | 对补丁的含义 |
| --- | --- | --- |
| `@Order(1)` 链 | `securityMatcher(getEndpointsMatcher())`；`oidc()`；`/oauth2/**` CSRF 豁免；`/oauth2/authorize` 入口改 `/login` | PATCH-13 无需改链（introspect/revoke 已在该链内） |
| `@Order(2)` 链 | permitAll `/api/**`、`/login`、`/h2-console`、`/error`；`formLogin`；`/api/**` CSRF 豁免；CORS `*` | 不改（PATCH-05 的 IP 解析不依赖链） |
| `registeredClientRepository` | `JdbcRegisteredClientRepository`（`oauth2_registered_client`） | PATCH-13 种子直接 `save`；1.2.0 服务客户端同路径 |
| `jwkSource` | 每次启动 `generateRsaKey()` + `UUID` kid；`ImmutableJWKSet` | PATCH-03 替换为 `JwkSourceFactory.create()`；**bean 类型与签名保持不变**（`JWKSource<SecurityContext>`），`jwtEncoder` 无需改动 |
| `jwtTokenCustomizer` | 仅当 `principal instanceof EmisUserDetails` 注入 5 个 claims | 1.1.1 不改；1.2.0 需增加 `client_credentials` 分支（见 1.2.0 §2.3.3 风险 R-2.6） |
| 约束 | `/oauth2/jwks` 由 SAS 从 `JWKSource` 自动发布 | 只要 `JWKSource` 稳定，端点输出即稳定；无需自定义 Controller |

### 1.4.3 `RateLimitGuard` / `FederatedAuditService`（IP 取值双实现）

| 维度 | `RateLimitGuard` | `FederatedAuditService` |
| --- | --- | --- |
| 取值实现 | `static String clientIp(HttpServletRequest)`：XFF 首段优先，否则 `remoteAddr` | `private static String clientIp(...)`：与上实现相同（复制） |
| 调用点 | `checkAuthorize/checkCallback/checkLocalLogin` | `record(...)` 内 |
| 约束 | 纯静态方法，**无配置注入能力** → 必须改为实例方法或委托组件 | 已是 `@Service`，可直接构造注入 |
| 风险 | 伪造 `X-Forwarded-For: 1.2.3.4` 即绕过限流（每次换值即新窗口） | 审计 `client_ip` 可被伪造，污染取证 |

### 1.4.4 `UserService`（本地认证三个写入点）

| 方法 | 现有分支 | 事务 | 审计缺口 |
| --- | --- | --- | --- |
| `login` | 用户不存在 → `IllegalArgumentException`；`status=1` → `IllegalStateException`；哨兵密码 → `IllegalArgumentException`；密码不匹配 → `IllegalArgumentException`；成功 → `toLogin` | 无（MyBatis 自动提交） | 5 个分支全无审计；失败原因未分类落地 |
| `register` | 用户名已存在 → `IllegalArgumentException`；成功 → 落体验租户 + `role_level=2` + `created_by=register` + `toLogin` | 无 | 成功/冲突均无审计 |
| `softDelete` | `@Transactional`；`rows>0` → `federatedIdentityService.invalidateByUser` | 有 | 无注销审计；未命中（`rows=0`）无审计 |

> **重要事实**：`login`/`register` 抛出的 `IllegalArgumentException` 目前**没有**统一异常处理器（仓库仅有 `FederatedExceptionHandler`），HTTP 表现为 500。1.1.1 **不改**该行为（超出补丁范围，且会改变既有契约）；审计只按"业务原因"归类，不承诺 HTTP 码。

### 1.4.5 `DataInitializer` / `schema.sql`

| 项 | 现状 | 对补丁的含义 |
| --- | --- | --- |
| 播种顺序 | 租户 → 体验租户 → 默认账号 → `seedTestClient` → 索引 | PATCH-13 在 `seedTestClient` 之后追加 `seedIntrospectorClient`（`@Order(10)` 顺序不变） |
| 幂等策略 | `findByClientId(...) != null` 即返回 | 沿用；配置变更（如 scope）不会自动更新已有客户端 → 文档声明"改配置需先删行"（避免"看似生效实际未生效"） |
| 密钥存储 | `client_secret` 存 BCrypt 哈希（`encoder.encode`） | PATCH-13 沿用；**禁止**把明文 secret 写入任何表/yml |
| 建表 | `CREATE TABLE IF NOT EXISTS` | 新增 `emis_auth_audit` 用同一策略；生产 MySQL 与 H2 双兼容（不使用 `JSON`/`CHECK` 等方言特性） |

### 1.4.6 配置装载顺序（PATCH-01/02/03 的关键前提）

- `application.yml` 是**默认 profile** 的完整配置；`application-standalone.yml` 是 `standalone` profile 的**覆盖层**（未覆盖的属性仍取 `application.yml`）。
- 因此：把 `emis.oauth2.jwk.mode` 在 `application.yml` 写 `file`、在 `application-standalone.yml` 写 `auto`，即可实现"生产必须文件、standalone 可自动生成"，无需 `@Profile` 分支。
- 数据源在 standalone 中被完整覆盖为 H2（`url/username/password/driver`），故 PATCH-01 的"生产三段必填"不会阻断 standalone。

---

## 1.5 现状冲突与缺口（本轮核实，需评审）

| 编号 | 事实 | 证据 | 设计处理 |
| --- | --- | --- | --- |
| C-1 | `AuthController` 已注入 `RateLimitGuard`（说明 1.1.0 已为 PATCH-04 铺路），但 `register` 未调用，且方法签名缺 `HttpServletRequest` | `AuthController.java:32-41` | PATCH-04 只加形参与一行调用，不改其他端点 |
| C-2 | `application.yml` 的 `datasource` 明文口令**同时**出现在启动脚本注释中 | `scripts/start-mysql-jar.sh:5-9`、`:46` | PATCH-01 范围扩展为"配置 + 脚本注释"，二者必须同批清理（否则等于没修） |
| C-3 | `FederatedProperties` 承载 `rate-limit`（名字带 federated，但已被 `/api/auth/login` 复用） | `FederatedProperties.java:151-165`；`AuthController.java:35` | PATCH-04 沿用该配置类（零改造）；**【待确认】** 是否在 1.2.0 抽出 `emis.web.rate-limit`（1.1.1 不做，避免迁移） |
| C-4 | `emis_federated_audit.event_type` 注释绑定 `FederatedAuditEventType`（27 项），`provider` 允许 NULL 但语义是"平台级联邦事件" | `schema.sql:129-143` | 不塞本地事件；新增 `emis_auth_audit`（§2.4） |
| C-5 | `seedTestClient` 的 client secret 为硬编码 `test-secret`（BCrypt 入库，非明文） | `DataInitializer.java:143-161` | 1.1.1 不改（已交付、演示用途）；**观察项**记入 §2.11 N-1.3，1.2.0 统一治理 |
| C-6 | `SecurityConfig` 注释仍写"RSA 密钥（演示用，每次启动随机生成）" | `SecurityConfig.java:104-114` | PATCH-03 同批更新注释（避免文档与代码再次漂移） |
| C-7 | `/api/auth/**` 失败响应无统一 `Result`（500） | 无 `@RestControllerAdvice` 覆盖 `IllegalArgumentException` | 不在 1.1.1 修复；审计按业务原因记录，AC 只断言"审计落库"不断言 HTTP 码 |
| C-8 | `docs/1.1.0/spec.md` §6.1 尚无 `tenant_id` 快照与头像截断说明，但实现（`schema.sql:104,109`）已存在 | `spec.md:1008-1028` vs `schema.sql:100-110` | PATCH-10 以"追加约束条目（标注 1.1.1 补注）"方式修正，不改 1.1.0 语义 |
| C-9 | `docs/1.1.0/tasks.md` / `design.md` 已按 106/104，仅 spec §11/§14.10 曾有双重扣减 | `tasks.md:11-19`、`design.md:134` | PATCH-07 降级为"一致性复核"，非改写 |
| C-10 | **spec 的行号引用已随代码演进偏移**（同一事实，位置变了） | spec F12 记 `AuthController.java:32-37`／`application-standalone.yml:36`／`CHANGELOG.md:55`／`RateLimitGuard.java:70-77`；实际为 `:39-41`／`:34`／`:48`／`:68-73`（2026-11-19 核实） | 本文全部行号按**实际值**记录；PATCH 实施时以"符号定位 + 实际行号复核"为准，不按 spec 的旧行号机械替换 |

---

# 二、增量设计方案

## 2.1 实现模型

### 2.1.1 上下文视图（补丁影响面）

```mermaid
flowchart LR
  subgraph OPS["部署/运维"]
    ENV["环境变量<br/>EMIS_DB_* / EMIS_JWT_SECRET<br/>EMIS_OAUTH2_JWK_*"]
    FILE["受限文件<br/>RSA PKCS#8 PEM<br/>(0600)"]
  end
  subgraph APP["emis-backend（单体，单模块）"]
    CFG["application.yml<br/>+ standalone 覆盖层"]
    JWT["JwtUtil (HS256)<br/>平台会话令牌"]
    JWK["JwkSourceFactory<br/>+ SecurityConfig (RS256)"]
    RL["ClientIpResolver<br/>→ RateLimitGuard"]
    AU["AuthAuditService<br/>AuthAuditMapper"]
    FED["federated 包<br/>（27 事件，不改语义）"]
    SEED["DataInitializer<br/>（test-client + introspector）"]
  end
  DB[("MySQL / H2<br/>emis_auth_audit（新）<br/>oauth2_registered_client")]
  DOWN["下游资源服务器<br/>/oauth2/jwks /introspect /revoke"]
  ENV --> CFG
  FILE --> JWK
  CFG --> JWT
  CFG --> JWK
  RL --> AU
  FED --> AU
  AU --> DB
  SEED --> DB
  JWK --> DOWN
  DOWN -->|client_credentials + Basic| APP
```

**读法**：1.1.1 只新增三条"注入边"（env → 配置、PEM 文件 → JWK、审计 → 新表），不新增跨进程协议；对下游暴露面唯一变化是 JWKS 的 `kid` 变为稳定值。

### 2.1.2 组件总体架构（新增/改造单元）

| 层 | 单元 | 状态 | 职责 | 依赖方向 |
| --- | --- | --- | --- | --- |
| 配置 | `OAuth2JwkProperties` | 新增 | 承载 `emis.oauth2.jwk.*` | 无 |
| 配置 | `OAuth2ClientSeedProperties` | 新增 | 承载 `emis.oauth2.seed.introspector.*` | 无 |
| 配置 | `RateLimit.trustForwardedFor` / `registerPerMinute` | 扩展 | IP 信任开关 + 注册阈值 | 无 |
| 安全 | `JwkSourceFactory` | 新增 | PEM → `RSAPrivateCrtKey` → `RSAKey`（稳定 `kid`） | JDK + Nimbus |
| 安全 | `ClientIpResolver` | 新增 | 唯一 IP 取值点 | `emis.rate-limit.trust-forwarded-for` |
| 安全 | `SecurityConfig` | 改造 | `jwkSource()` 委托工厂 | `JwkSourceFactory` |
| 限流 | `RateLimitGuard` | 改造 | +`checkRegister`；`clientIp` 委托 | `ClientIpResolver` |
| 审计 | `LocalAuditEventType` / `AuthAuditEvent` / `AuthAuditMapper` / `AuthAuditService` | 新增 | 本地事件写表 + 日志 + 降级 | `ClientIpResolver`、`schema.sql` |
| 认证 | `UserService` | 改造 | 3 个方法加审计调用（不改返回值/异常） | `AuthAuditService` |
| 认证 | `AuthController` | 改造 | `register` 加限流 | `RateLimitGuard` |
| 种子 | `DataInitializer` | 改造 | +`seedIntrospectorClient` | `OAuth2ClientSeedProperties` |
| 审计（既有） | `FederatedAuditService` | 改造 | `clientIp` 委托（仅此一处） | `ClientIpResolver` |

**依赖规则（不可违反）**：
1. `net.linlan.emis.audit` **不得**依赖 `net.linlan.emis.federated`（反向依赖即破坏"本地/联合"边界）。
2. `federated` 不得依赖 `audit`（1.1.1 不把联合事件迁入新表）。
3. `ClientIpResolver` 只依赖配置，不依赖任何业务包（被 audit 与 federated 同时使用）。
4. `JwkSourceFactory` 不依赖 `DataSource`（密钥与库解耦）。

### 2.1.3 密钥生命周期状态机（PATCH-02 / PATCH-03）

```mermaid
stateDiagram-v2
  [*] --> BootCheck
  BootCheck --> Fatal: secret 空 / <32B / mode=file 但文件缺失或不可读
  BootCheck --> DevKey: profile=standalone 且 mode=auto
  BootCheck --> FileKey: mode=file 且 PEM 可读
  DevKey --> Running: kid=指纹(临时公钥) + WARN
  FileKey --> Running: kid=指纹(文件公钥) 或 kid 覆盖值
  Running --> Running: 重启 → kid/公钥不变（file 模式）
  Running --> [*]: 停机
  Fatal --> [*]
```

**状态语义**：
- `Fatal`：抛 `IllegalStateException`，进程退出（fail-fast）。**不允许**"降级随机生成"——那正是 PATCH-03 要消除的行为。
- `DevKey`：仅 `standalone` + `mode=auto`；生成后**不落盘**（内存），重启即变，并在启动日志 `WARN` 明示"仅本地有效"。
- `FileKey`：`mode=file`（生产默认）；文件不写入、不自动创建；多实例只读共享同一文件。

### 2.1.4 重启后 JWKS 稳定性的验收时序（PATCH-03）

```mermaid
sequenceDiagram
  participant OPS as 运维
  participant A1 as 实例A(重启前)
  participant A2 as 实例A(重启后)
  participant RS as 下游资源服务器
  OPS->>A1: 启动（mode=file, PEM）
  A1-->>RS: GET /oauth2/jwks → {kid=K1, n=E1}
  A1-->>RS: 签发 RS256 token T1（kid=K1）
  OPS->>A1: 重启（同一 PEM）
  A1->>A2: 进程替换
  A2-->>RS: GET /oauth2/jwks → {kid=K1, n=E1}
  RS->>RS: 用缓存公钥验签 T1 → 通过
  A2-->>RS: 签发 T2（kid=K1）
  Note over RS: 验收：K1 与 n 在重启前后完全一致；T1 在 exp 内仍可验签
```

**验收口径**：`kid` 与公钥模数 `n` 的字符串比较（不是"都能验签"这种弱断言）。

### 2.1.5 事务与失败语义

| 场景 | 事务边界 | 失败语义 |
| --- | --- | --- |
| `login` 失败审计 | 无事务（MyBatis 自动提交） | 审计写失败 → `WARN`，异常照常抛出（不改 500 行为） |
| `login` 成功审计 | 无事务（先 `toLogin` 生成响应，再写审计） | 审计失败不影响令牌签发 |
| `register` 成功审计 | 无事务 | 同上；审计失败不导致注册失败 |
| `register` 冲突审计 | 无事务（抛异常前写入） | 同上 |
| `softDelete` 成功审计 | 与业务同事务（`@Transactional`） | 审计异常被 catch → **不回滚**（catch 掉即不触发 rollback-only）；注销成功但审计缺失时仅 `WARN` |
| `JwkSourceFactory` | 启动期（无事务） | 任何失败 → 启动失败 |

---

## 2.2 密钥与配置基线（PATCH-01 / 02 / 03）

### 2.2.1 PATCH-01 明文库口令

**问题事实**：`application.yml:9-11` 含 `jdbc:mysql://127.0.0.1:3306/emisdb_2.0`、`lldba`、明文口令（**本文不复述**，见原文件；该口令视为已泄露）；`scripts/start-mysql-jar.sh:5-9,44-46` 重复出现同一口令与账号。

**设计决定（【决定】D-1.01）**：生产数据源三段全部改为环境变量占位，**不设默认值**；本地开发走两条路——① `standalone`（H2，零配置）；② MySQL 本地用 `.env`-风格的 shell 环境变量。

落位与写法（精确到键）：

| 文件 | 现状 | 改为 | 说明 |
| --- | --- | --- | --- |
| `backend/src/main/resources/application.yml:9` | 明文 `url` | `url: ${EMIS_DB_URL:}` | 空值由校验器拦截 |
| 同文件 `:10` | `username: lldba` | `username: ${EMIS_DB_USERNAME:}` | 同上 |
| 同文件 `:11` | `password: <明文口令，已泄露>` | `password: ${EMIS_DB_PASSWORD:}` | **任何情况下不得回填** |
| `scripts/start-mysql-jar.sh:5-9,44-46` | 注释含库名/账号/口令 | 改为 `库名/账号/口令：由 EMIS_DB_* 注入（不写入仓库）` | 同批清理（C-2） |
| `README.md` / `README.en.md` | 无 | 新增"生产启动前必须导出 `EMIS_DB_URL/USERNAME/PASSWORD`"段 + 轮换步骤 | 运维可用 |
| `AGENTS.md` | 已有"Do not write any secret into application*.yml" | 增补 `EMIS_DB_*` 说明 | 与 Do Not 段一致 |

**启动校验（【决定】D-1.02）**：新增 `net.linlan.emis.config.DataSourceCredentialsValidator`。

| 项 | 规则 | 失败语义 | 追溯 |
| --- | --- | --- | --- |
| 生效条件 | `@Profile("!standalone")`（standalone 用 H2，不校验） | — | PATCH-01 |
| 必填 | `EMIS_DB_URL`、`EMIS_DB_USERNAME`、`EMIS_DB_PASSWORD` 三者非空（`trim` 后） | 启动失败，异常文案列出**缺失的变量名**，禁止回显值 | PATCH-01 |
| 格式 | `url` 必须以 `jdbc:` 开头 | 启动失败，文案"EMIS_DB_URL 必须以 jdbc: 开头" | 防止误填空串/占位符 |
| 口令强度 | 仅 `WARN` 若长度 < 12，或命中“已泄露口令黑名单”（黑名单以 **SHA-256 哈希**形式内置，源码不出现明文） | 不阻断 | PATCH-01 |

**本地开发可用方案（必须"开箱能跑"）**：

```bash
# 方式 A：H2（推荐，零依赖）
./scripts/start-local-jar.sh            # profile=standalone，H2 内存库

# 方式 B：本地 MySQL（变量不入仓库）
export EMIS_DB_URL='jdbc:mysql://127.0.0.1:3306/emisdb_2.0?useUnicode=true&characterEncoding=UTF-8&serverTimezone=Asia/Shanghai&useSSL=false&allowPublicKeyRetrieval=true'
export EMIS_DB_USERNAME='lldba'
read -rs EMIS_DB_PASSWORD && export EMIS_DB_PASSWORD   # 交互输入，不回显、不落 history
./scripts/start-mysql-jar.sh
```

> 脚本只做 `exec java -jar`，不读取 `.env` 文件（避免"文件里又存口令"）。若团队需要 `.env`，由个人 shell 加载并确保 `.env` 已在 `.gitignore`（【待确认】仓库当前非 git 管理，需在初始化时加入）。

**轮换指引（文档内容，写入 README/AGENTS）**：
1. 该口令视为**已泄露**（曾提交至仓库）；在 MySQL 侧立即改密（**文档/代码均不再复述明文**）。
2. 更新部署环境的 `EMIS_DB_PASSWORD`（Secret 管理/CI 变量），滚动重启。
3. 验证：`SELECT 1` 连通 + 应用健康（1.1.1 无健康端点，以启动日志"Started EmisApplication"为准）。
4. 轮换后全仓检索确认：`grep -rn "DB_Lldba" .` 应为 0 命中（**验收命令**）。

**明确禁止**：把口令搬进 `application-mysql.yml`、`application-local.yml` 或任何 `*.properties` 再提交；禁止写进 `schema.sql` 注释；禁止写进 `scripts/*.sh`。

### 2.2.2 PATCH-02 JWT 默认密钥

**问题事实**：`application.yml:34` 与 `application-standalone.yml:34` 同为 `"linlan-emis-change-me-in-production-0123456789abcdef"`（51 字节）；`JwtUtil` 构造直接使用，无空值/长度校验。

**设计决定（【决定】D-1.03）**：**默认值只允许存在于 standalone 覆盖层**。

| 文件 | 键 | 改为 | 语义 |
| --- | --- | --- | --- |
| `application.yml:34` | `emis.jwt.secret` | `${EMIS_JWT_SECRET:}` | 生产缺失 → 启动失败 |
| `application-standalone.yml:34` | 同上 | `${EMIS_JWT_SECRET:linlan-emis-standalone-dev-secret-please-rotate-0123456789}` | 显式 dev 值（≥32B），并在同文件加注释"仅本地/演示，生产必须覆盖" |
| 两者 `:35/:37` | `expiration-ms: 86400000` | 不变 | AC-23/AC-42 要求 24h |

**校验规则（【决定】D-1.04，落在 `JwtUtil` 构造期）**：

| 规则 | 判定 | 结果 | 理由 |
| --- | --- | --- | --- |
| 非空 | `secret == null || secret.isBlank()` | `IllegalStateException("EMIS_JWT_SECRET 未配置：生产环境必须注入至少 32 字节的随机密钥")` | 缺失即失败（PATCH-02 硬要求） |
| 长度 ≥ 32 字节 | `secret.getBytes(UTF_8).length < 32` | `IllegalStateException("EMIS_JWT_SECRET 长度不足 32 字节（HS256 最小强度）")` | 与 jjwt `WeakKeyException` 阈值一致，但**提前到启动期** |
| 已知 dev 值 | 等于内置常量 `DEV_SECRET` 且 **非** standalone | `log.warn("检测到 standalone 开发密钥被用于非 standalone 环境，请立即轮换")` | 不阻断（可能是本地 MySQL 调试），但必须告警 |
| 字符集 | 任意 UTF-8 | 通过 | 现有行为不变 |

**失败语义**：`IllegalStateException` 抛出 → Spring 容器启动失败 → 进程非 0 退出；日志**只输出规则名**，不输出 secret 值、长度以外的任何派生信息。

**【待确认】Q-1.01**：是否允许 `EMIS_JWT_SECRET` 以 Base64 形式注入（`emis.jwt.secret-base64=true`）？本设计**默认不支持**（保持 1.1.0 契约：直接 UTF-8 字节），原因：新增编码开关会让同一环境出现两种解释方式，属"配置热更新/多形态"复杂度。

**与 HS256/RS256 边界的关系**：本次只换 secret 来源与校验，**不改变** `JwtUtil` 的算法（`signWith(key, Jwts.SIG.HS256)`）与 claims 集合；RS256 链完全独立（PATCH-03 单独处理）。

### 2.2.3 PATCH-03 JWKS 持久化 + 稳定 `kid`

**问题事实**：`SecurityConfig.java:104-151` 每次启动 `KeyPairGenerator.getInstance("RSA").initialize(2048)` + `keyID(UUID.randomUUID().toString())`；重启或多实例后 `/oauth2/jwks` 变化，历史 RS256 token 无法验签。

**设计决定（【决定】D-1.05）**：**零新依赖的 PEM 文件方案**（不引入 KMS/Vault/JWK 库；`nimbus-jose-jwt` 已是 SAS 的传递依赖，可复用其 `RSAKey`，但**解析只用 JDK**）。

#### （1）配置项

| 键 | 环境变量 | 默认（`application.yml`） | 默认（standalone） | 说明 |
| --- | --- | --- | --- | --- |
| `emis.oauth2.jwk.mode` | `EMIS_OAUTH2_JWK_MODE` | `file` | `auto` | `file` / `auto` |
| `emis.oauth2.jwk.private-key-path` | `EMIS_OAUTH2_JWK_PRIVATE_KEY_PATH` | 空 | 空 | `mode=file` 必填；PKCS#8 PEM |
| `emis.oauth2.jwk.kid` | `EMIS_OAUTH2_JWK_KID` | 空（= 自动指纹） | 空 | 可选覆盖；一旦设置**不得再变** |
| `emis.oauth2.jwk.key-size` | `EMIS_OAUTH2_JWK_KEY_SIZE` | `2048` | `2048` | 仅 `auto` 生效；<2048 → 启动失败 |

#### （2）加载算法（文件模式）

| 步骤 | 处理 | 失败语义 |
| --- | --- | --- |
| 1 | `Files.isReadable(path)` + `Files.size > 0`；`Files.readString(path, UTF_8)`，**不跟随符号链接**（`LinkOption.NOFOLLOW_LINKS`） | 不存在/不可读 → 启动失败，文案含**路径**（路径非敏感；**禁止**打印内容） |
| 2 | 校验 PEM 头 `-----BEGIN PRIVATE KEY-----`（PKCS#8）或 `-----BEGIN RSA PRIVATE KEY-----`（PKCS#1） | 头不符 → 启动失败，文案"必须为 PKCS#8 或 PKCS#1 PEM" |
| 3 | 去头尾、去换行 → `Base64.getMimeDecoder().decode` → `PKCS8EncodedKeySpec`（PKCS#8）或 PKCS#1 走 ASN.1 手工解析 | 解析失败 → 启动失败（**不**打印 DER 片段） |
| 4 | `KeyFactory.getInstance("RSA").generatePrivate(spec)` → 断言 `instanceof RSAPrivateCrtKey`（用于推导公钥） | 非 CRT 私钥 → 启动失败（无法推导公钥） |
| 5 | 公钥 = `RSAPublicKeySpec(modulus, publicExponent)`；`kid` = `"emis-" + base64url(SHA-256(modulus ‖ exponent))` 前 16 字符；若配置了 `kid` 覆盖值则用之 | 指纹计算异常 → 启动失败 |
| 6 | `new RSAKey.Builder(pub).privateKey(priv).keyID(kid).build()` → `new ImmutableJWKSet<>(new JWKSet(rsaKey))` | — |

**为什么用指纹而非文件元数据**：`kid` 必须"由密钥本身决定"，否则同一密钥在不同机器的 mtime 不同 → 多实例 `kid` 漂移。指纹法保证"同 PEM ⇒ 同 kid"。

**为什么要求 `RSAPrivateCrtKey`**：只提供私钥文件时，公钥必须从 CRT 参数（modulus/publicExponent）推导；非 CRT（如 PKCS#8 仅存 d 的极简形式）无法推导，需额外提供公钥文件。**【待确认】Q-1.02**：是否需要支持"私钥 + 公钥两个文件"？本设计默认只支持单文件 PKCS#8（由 `openssl genpkey` 生成的即为 CRT 形式），若实测不满足再补 `public-key-path`。

#### （3）`auto` 模式的边界

| 项 | 规则 |
| --- | --- |
| 允许场景 | **仅** `standalone` profile（`application-standalone.yml` 显式 `mode: auto`） |
| 行为 | 2048 位临时密钥 + `kid` 指纹 + `log.warn("JWKS 为临时密钥，重启后已签发令牌将无法验签；生产必须使用 mode=file")` |
| 是否落盘 | **不落盘**（落盘会产生"隐式密钥文件"，带来权限与残留风险） |
| 非 standalone 使用 `auto` | 启动失败（`mode=auto` 且非 standalone → `IllegalStateException`） |

#### （4）多实例只读共享

| 项 | 设计 |
| --- | --- |
| 共享方式 | 所有实例挂载**同一** PEM 文件（K8s Secret volume / NFS / 只读 ConfigMap + init 生成） |
| 写权限 | 应用**只读**；运行用户仅 `r`；`mode=file` 下**永不**写文件 |
| 权限检查 | POSIX 系统下若 group/others 有读权限 → `log.warn("JWK 私钥文件权限过宽，建议 0600")`；不阻断（Windows 跳过） |
| 首次生成 | 由运维用 `openssl` 生成后挂载（文档给出命令，应用不代劳）；`mode=file` 文件缺失**不自动生成**（避免多实例竞态与"每个实例一把钥匙"） |
| 失败一致性 | 任一实例读不到文件 → 该实例启动失败（fail-fast），不允许"部分实例可用"的隐性不一致 |

**运维生成命令（写入 README/AGENTS）**：

```bash
# 生成 PKCS#8 私钥（2048 位），权限 0600
umask 077
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:2048 -out /etc/emis/jwk/rsa-pkcs8.pem
chmod 600 /etc/emis/jwk/rsa-pkcs8.pem
# 部署侧仅挂载该文件，应用以只读方式打开
```

#### （5）`SecurityConfig` 改造点

| 现状 | 改为 | 不变项 |
| --- | --- | --- |
| `@Bean JWKSource<SecurityContext> jwkSource()` 内 `generateRsaKey()` + `UUID` | 注入 `JwkSourceFactory`，`return factory.create()`；删除 `generateRsaKey()` 私有方法 | bean 名称/类型/`@Bean` 语义不变；`jwtEncoder(JWKSource)` 不变；`jwtTokenCustomizer` 不变 |
| 注释"演示用，每次启动随机生成" | 注释改为"密钥来源见 `emis.oauth2.jwk.*`；生产必须 `mode=file`" | — |

#### （6）验收（不因重启失效）

| 编号 | Given / When / Then | 方式 |
| --- | --- | --- |
| AC-P03-1 | 给定 `mode=file` + 有效 PEM，启动后 `GET /oauth2/jwks` 记录 `kid`、`n`；重启后再次请求 | 两次 `kid` 与 `n` 字符串完全一致 | 集成 |
| AC-P03-2 | 给定重启前签发的 RS256 access token（未过期），重启后调用 `/userinfo` | 200，claims 一致 | 集成 |
| AC-P03-3 | 给定 `mode=file` 但文件路径不存在 | 启动失败，日志含路径、无 PEM 内容 | 集成 |
| AC-P03-4 | 给定 `standalone` + `mode=auto` | 启动成功 + `WARN`；`/oauth2/jwks` 可访问；重启后 `kid` 变化（**明确预期**） | 集成 |
| AC-P03-5 | 给定非 standalone + `mode=auto` | 启动失败 | 集成 |

---

## 2.3 请求边界（PATCH-04 / 05）

### 2.3.1 PATCH-04 注册限流

**问题事实**：`AuthController.register`（`user/controller/AuthController.java:39-41`）无 `HttpServletRequest` 形参、无 `rateLimitGuard` 调用；`RateLimitGuard` 只有 3 个 scope。

**设计决定（【决定】D-1.06）**：复用 `RateLimitGuard`，新增 `local.register` scope，**默认 5 次/分钟/IP**。

| 单元 | 变更 | 签名/取值 |
| --- | --- | --- |
| `RateLimitGuard` | 新增常量 | `public static final String SCOPE_REGISTER = "local.register"` |
| `RateLimitGuard` | 新增方法 | `public void checkRegister(HttpServletRequest request)` → `check(SCOPE_REGISTER, clientIp(request), props.getRateLimit().getRegisterPerMinute())` |
| `RateLimitGuard` | `clientIp` | 改为委托 `ClientIpResolver`（见 §2.3.2） |
| `FederatedProperties.RateLimit` | 新增字段 | `private int registerPerMinute = 5;` + getter/setter |
| `AuthController.register` | 加形参 + 首行调用 | `register(@RequestBody RegisterRequest request, HttpServletRequest httpRequest)`；`rateLimitGuard.checkRegister(httpRequest);` |
| `application.yml` / `application-standalone.yml` | 新增键 | `rate-limit.register-per-minute: ${EMIS_FEDERATED_RATE_LIMIT_REGISTER_PER_MINUTE:5}` |

**阈值理由（需评审）**：正常用户不会在 1 分钟内注册 5 次；注册会写 `emis_user`（体验租户），批量注册会污染体验租户并放大 `40910` 冲突检测成本。5 与 `local-login=10` 形成"注册更严"的梯度。

**对既有契约的影响**：

| 维度 | 影响 | 说明 |
| --- | --- | --- |
| 成功响应 | 无 | `Result<LoginResponse>` 不变 |
| 超限响应 | 新增可能出现 | `HTTP 429` + `{"code":42900,"message":"操作过于频繁，请稍后重试"}`（由 `FederatedExceptionHandler` 统一处理，与登录一致） |
| 错误码语义 | 复用 | `42900` 已是 15 个稳定码之一，不新增码 |
| 触发时机 | 在**读请求体之后、业务之前** | 与 `login` 一致；不改变 body 解析失败的行为 |
| 计数键 | `local.register|<ip>` | 与 `local.login` 独立窗口，互不影响 |

**【待确认】Q-1.03**：`FederatedProperties` 承载非联邦配置（`local.register`）是否可接受？本设计沿用（零迁移成本），并建议 1.2.0 由 `emis.web.rate-limit` 统一承接（CAND-19 一并外置）。

### 2.3.2 PATCH-05 XFF 信任

**问题事实**：`RateLimitGuard.java:68-73` 与 `FederatedAuditService.java:68-74` 两处**各自**无条件读取 `X-Forwarded-For` 首段。

**设计决定（【决定】D-1.07）**：抽取 `net.linlan.emis.security.ClientIpResolver`，默认**不信任**转发头。

| 项 | 设计 |
| --- | --- |
| 配置 | `emis.rate-limit.trust-forwarded-for`（`EMIS_RATE_LIMIT_TRUST_FORWARDED_FOR`），默认 `false` |
| 关闭时 | 返回 `request.getRemoteAddr()`（连接对端地址，不可伪造） |
| 开启时 | 取 `X-Forwarded-For` **首段**（`split(",")[0].trim()`，与现状一致）；为空/空白 → 回退 `remoteAddr` |
| 兜底 | 返回 `null` 或空 → `"unknown"`（限流键稳定，不会因空值产生新桶） |
| 截断 | 结果截断到 64 字符（与 `emis_federated_audit.client_ip VARCHAR(64)` 对齐） |
| 唯一实现 | `RateLimitGuard.clientIp` 与 `FederatedAuditService.clientIp` 全部删除，改为注入 `ClientIpResolver` |
| 不做 | 不解析 `Forwarded`（RFC 7239）、不做可信代理 CIDR 白名单、不做多级 XFF 取第 N 段（`【待确认】Q-1.04`：若部署在 CDN + LB 双层代理后，需按跳数取；本设计显式标注"仅支持单层可信代理"） |

**为什么不做 CIDR 白名单**：引入"可信代理网段"需要额外配置解析与校验（且容易配错成 `0.0.0.0/0`），收益低于成本；把"是否信任"做成显式布尔开关，符合"轻量"定位。

**回归测试点（必须覆盖）**：

| 测试 | 断言 |
| --- | --- |
| `ClientIpResolverTest.defaultIgnoresXff` | `trust=false`，请求带 `X-Forwarded-For: 9.9.9.9`，返回 `remoteAddr` |
| `ClientIpResolverTest.trustedUsesFirstHop` | `trust=true`，`"9.9.9.9, 10.0.0.1"` → `9.9.9.9` |
| `ClientIpResolverTest.blankOrNull` | 空串/`null` → `remoteAddr`；两者皆空 → `unknown` |
| `RateLimitGuardTest.xffCannotBypassByDefault` | 默认配置下，10 次不同 XFF 值仍共享同一桶，第 N+1 次 429；（替换原"XFF 生效"用例） |
| `FederatedAuditServiceTest.recordsRemoteAddrByDefault` | 审计 `client_ip` = `remoteAddr` |

---

## 2.4 本地审计（PATCH-06）

### 2.4.1 二选一结论

**问题约束**：需求明确"不得把本地事件塞进 `emis_federated_audit`（provider 语义不符）"，并要求给出最小方案（新增表 or 通用化改造）**二选一**。

| 方案 | 内容 | 代价 | 风险 | 结论 |
| --- | --- | --- | --- | --- |
| A. **新增 `emis_auth_audit`** | 新表 + 新包 `net.linlan.emis.audit`；联合审计保持不变 | 1 张表（+1 索引）、4 个类 | 两表并存，1.2.0 统一查询需 `UNION ALL` | **【决定】D-1.08 采用** |
| B. 通用化改造 `emis_federated_audit` → `emis_audit` | 改表名/列语义、`provider` 可空、扩枚举、改 Mapper/测试 | 触达 1.1.0 已交付代码与 27 事件枚举 | 破坏性变更（表重命名/枚举扩展），违反 H-5"不得重写"；回归面覆盖 `FederatedLoginIT` 与 `FederatedAuditServiceTest` | 不采用 |

**选 A 的核心理由**：
1. **不触碰 1.1.0 已交付面**（H-5 硬约束）——B 方案必然改 `FederatedAuditEventType`（27 项）与其注释、Mapper、集成测试。
2. **语义清晰**：`emis_federated_audit` = "联邦身份事件"；`emis_auth_audit` = "本地账号与令牌主体事件"。1.2.0 的 CAND-15 用只读视图/查询服务聚合，不迁移数据。
3. **回滚零成本**：删代码后表可留（`IF NOT EXISTS`），不影响既有表。

**A 方案的代价与对冲**：两表 → CAND-15 必须做聚合层（1.2.0 已规划，见 1.2.0 §2.5）；本期**不做查询接口**（PATCH-06 边界）。

### 2.4.2 DDL（`backend/src/main/resources/schema.sql` 追加）

**表名**：`emis_auth_audit`（前缀 `emis_` 与既有表一致；`auth` 表达"登录域"，不带 `federated`）。

| 列 | 类型 | 空 | 语义 | 备注 |
| --- | --- | --- | --- | --- |
| `audit_id` | `BIGINT AUTO_INCREMENT` | NOT NULL | 主键 | PK |
| `event_time` | `DATETIME` | NOT NULL | 事件时间 | 与联合审计同名同型 |
| `event_type` | `VARCHAR(64)` | NOT NULL | `LocalAuditEventType` 名 | **不含** `provider` 语义 |
| `event_result` | `VARCHAR(16)` | NOT NULL | `success` / `failure` / `rejected` | 与联合审计一致 |
| `error_code` | `VARCHAR(16)` | NULL | 业务码（如 `42900`）；本地登录失败可为空 | 稳定契约 |
| `request_id` | `VARCHAR(64)` | NULL | `MDC.request_id` | 排障 |
| `subject_type` | `VARCHAR(16)` | NULL | `user` / `client`（预留） | 见 §2.4.5 |
| `user_id` | `BIGINT` | NULL | 已知时填写 | 不改 `emis_user` |
| `tenant_id` | `BIGINT` | NULL | 已知时填写 | 不改 `emis_user` |
| `client_id` | `VARCHAR(100)` | NULL | 预留（服务客户端事件） | 见 §2.4.5 |
| `client_ip` | `VARCHAR(64)` | NULL | `ClientIpResolver` 结果 | 与联合审计一致 |
| `user_agent` | `VARCHAR(255)` | NULL | 截断 255 | 与联合审计一致 |
| `subject_mask` | `VARCHAR(64)` | NULL | 用户名掩码（如 `ad***in`） | **禁止**存密码/令牌 |
| `extra_info` | `VARCHAR(1000)` | NULL | 脱敏补充（如 `reason=bad_password`） | **禁止**存敏感值 |

**索引（本期最小）**：

| 索引 | 列 | 理由 |
| --- | --- | --- |
| `ix_auth_audit_time` | `event_time` | CAND-15 按时间检索的前置（本期不做查询，但避免 1.2.0 改表） |
| `ix_auth_audit_tenant_time` | `tenant_id, event_time` | 租户隔离检索 |

**双库兼容**：只用 `BIGINT / VARCHAR / DATETIME / AUTO_INCREMENT`；不使用 `JSON`、`CHECK`、`COMMENT` 以外方言特性（H2 MySQL 模式已验证同类 DDL）。**【待确认】Q-1.05**：联合审计表已有 `provider` 列允许 NULL，是否需要在 1.2.0 给两表加统一视图 `v_emis_audit`？本设计留待 CAND-15。

### 2.4.3 事件类型（`LocalAuditEventType`，8 个）

| 事件 | 触发点 | `event_result` | `error_code` | `extra_info`（脱敏） |
| --- | --- | --- | --- | --- |
| `LOCAL_LOGIN_SUCCESS` | `UserService.login` 成功（`toLogin` 前） | `success` | NULL | NULL |
| `LOCAL_LOGIN_FAILED` | 用户不存在 / 密码不匹配 | `failure` | NULL | `reason=unknown_user` / `reason=bad_password` |
| `LOCAL_LOGIN_ACCOUNT_DISABLED` | `status=1` | `rejected` | NULL | `reason=account_disabled` |
| `LOCAL_LOGIN_PASSWORD_UNUSABLE` | 哨兵密码（纯联合用户） | `rejected` | NULL | `reason=federated_only_account` |
| `LOCAL_REGISTER_SUCCESS` | `register` 成功后 | `success` | NULL | `created_by=register` |
| `LOCAL_REGISTER_FAILED` | 用户名已存在 | `rejected` | NULL | `reason=user_name_taken` |
| `LOCAL_USER_DELETED` | `softDelete` 且 `rows>0` | `success` | NULL | `rows=1` |
| `LOCAL_USER_DELETE_FAILED` | `softDelete` 且 `rows=0` | `failure` | NULL | `reason=not_found_or_already_deleted` |

> **不做**：`LOCAL_LOGIN_RATE_LIMITED` 在 2.4.3 中不单列（限流拦截发生在 `AuthController`，`UserService` 无感知）。**【决定】D-1.09**：限流事件由 `RateLimitGuard` 抛 `42900` 时**不**写审计（保持 `RateLimitGuard` 无审计依赖），1.2.0 的 CAND-21 用指标补充。若评审要求"限流也要审计"，则在 `AuthController` 的 catch 中补写（成本 +1 处）。

### 2.4.4 写入点与代码落位

| 方法 | 插入位置 | 记录内容 | 事务 |
| --- | --- | --- | --- |
| `UserService.login` | 每个 `throw` **之前** | 对应事件 + `subjectMask(userName)` + `userId`（查到时）+ `tenantId`（查到时） | 无 |
| `UserService.login` | `toLogin(user)` **之后**、`return` 之前 | `LOCAL_LOGIN_SUCCESS` + `userId/tenantId` | 无 |
| `UserService.register` | 用户名冲突 `throw` 之前 | `LOCAL_REGISTER_FAILED` | 无 |
| `UserService.register` | `userMapper.insert` 之后、`toLogin` 之后 | `LOCAL_REGISTER_SUCCESS` + `userId/tenantId` | 无 |
| `UserService.softDelete` | `rows > 0` 分支（联动失效前后均可，建议在 `invalidateByUser` 之后） | `LOCAL_USER_DELETED` | 同事务 |
| `UserService.softDelete` | `rows == 0` 分支 | `LOCAL_USER_DELETE_FAILED` | 同事务 |

**注入方式**：`UserService` 构造器新增 `AuthAuditService`（第 6 个依赖）。**【待确认】Q-1.06**：`UserService` 依赖数增至 6，是否需要拆 `AuthenticationService`？本设计不拆（拆分属重构，超出补丁范围；1.2.0 若引入 scope 再评估）。

**禁止**：审计不得改变 `UserService` 的返回值、异常类型、异常文案；不得在审计里调用 `userMapper` 二次查询（用已查到的对象）；不得记录 `request.getPassword()`。

### 2.4.5 与 1.2.0 的预留（`subject_type` / `client_id`）

| 项 | 说明 |
| --- | --- |
| 为什么现在加 | PATCH-06 建表是本项目**唯一**一次建"通用账号审计表"的机会；1.2.0 CAND-14 的服务客户端事件需要表达"主体是 client 而非 user"。若届时再加列，MySQL `ALTER TABLE` 与 H2 双库回归成本更高 |
| 是否夹带功能 | **否**：两列默认 `NULL`，1.1.1 写入路径只填 `subject_type='user'`（或留空）；不新增任何端点/查询/事件语义 |
| 风险 | 评审可能认为"为未来预留"违反最小补丁原则 → 已标注 **【待确认】Q-1.07**；若否决，删两列不影响 1.1.1 任何验收（仅 1.2.0 需补 DDL） |

### 2.4.6 失败降级与查询边界

| 项 | 设计 |
| --- | --- |
| 开关 | `emis.audit.enabled`（`EMIS_AUTH_AUDIT_ENABLED`，默认 `true`）；`false` → 跳过 insert，仍打结构化日志 |
| 降级 | `try { mapper.insert } catch (Exception) { log.warn("auth audit insert failed type={} result={}", ...) }`；**不**抛出、**不**标记事务回滚 |
| 日志 | `log.info("auth event={} result={} uid={} tid={} ip={} req={}", ...)`；不输出密码/令牌/完整 UA |
| 写入失败可见性 | 1.1.1 只 `WARN` 计数（进程内 `AtomicLong`，不暴露端点）；端点/指标属 CAND-21 |
| 查询边界 | **本期不做**查询接口、不做 Controller、不做 Mapper 查询方法；仅运维 SQL 可读（文档给出示例 `SELECT ... WHERE tenant_id=? AND event_time>=?`） |
| 保留期 | 沿用 OQ-04 默认 180 天建议；本期不实现清理任务 |

### 2.4.7 验收

| 编号 | Given / When / Then | 方式 |
| --- | --- | --- |
| AC-P06-1 | 正确密码登录成功 | `emis_auth_audit` 新增 1 行 `LOCAL_LOGIN_SUCCESS`，`user_id/tenant_id` 正确，无密码/令牌 | 集成 + 日志 |
| AC-P06-2 | 错误密码登录 | 新增 `LOCAL_LOGIN_FAILED`，`extra_info=reason=bad_password`，`subject_mask` 为掩码 | 集成 |
| AC-P06-3 | 停用账号登录 | 新增 `LOCAL_LOGIN_ACCOUNT_DISABLED`，`event_result=rejected` | 集成 |
| AC-P06-4 | 注册成功 + 重复用户名 | 分别 `LOCAL_REGISTER_SUCCESS` / `LOCAL_REGISTER_FAILED` | 集成 |
| AC-P06-5 | 注销存在/不存在用户 | `LOCAL_USER_DELETED` / `LOCAL_USER_DELETE_FAILED`；审计表无 `provider` 列 | 集成 |
| AC-P06-6 | 审计表不可写（模拟 mapper 异常） | 登录仍成功返回 200；日志出现 `auth audit insert failed` | 单测 |
| AC-P06-7 | 全表检索 | 无 `password` / `Bearer ` / `eyJ` 字样 | 日志检查 |

---

## 2.5 令牌生命周期客户端（PATCH-13）

### 2.5.1 事实与适用范围（先陈述，再设计）

| 事实 | 证据 | 结论 |
| --- | --- | --- |
| `/oauth2/introspect`、`/oauth2/revoke` 由 SAS 默认提供并已在 `@Order(1)` 链内 | `SecurityConfig.java:50-64`；SAS 1.5.x `getEndpointsMatcher()` | **无需自研端点** |
| introspect/revoke 只作用于 **SAS 存储的** 令牌（`oauth2_authorization`） | SAS `OAuth2TokenIntrospectionAuthenticationProvider` / `RevocationAuthenticationProvider` | RS256 OIDC access/refresh/id_token 可撤销 |
| HS256 平台 JWT 不经 SAS 存储、由 `JwtUtil` 自签 | `JwtUtil.java:30-46` | **不可 introspect（返回 inactive）/不可 revoke**；只能等 `exp` 或改密钥（全量失效） |
| SAS 的客户端认证默认 `client_secret_basic`/`client_secret_post`，secret 以 BCrypt 校验 | `DataInitializer.java:143-161` 注释；`RegisteredClientAuthenticationProvider` | 种子客户端 secret 存哈希，不存明文 |

### 2.5.2 最小客户端设计

**设计决定（【决定】D-1.10）**：注册**一个**用途受限的客户端 `emis-introspector`（不做多客户端管理、不做 CRUD）。

| 项 | 取值 | 理由 |
| --- | --- | --- |
| `client_id` | `emis-introspector`（可由 `EMIS_OAUTH2_SEED_INTROSPECTOR_CLIENT_ID` 覆盖） | 语义直白："内省者" |
| `client_secret` | 仅 `EMIS_OAUTH2_SEED_INTROSPECTOR_CLIENT_SECRET` 注入；`BCrypt` 后入库 | 密钥零入库（存哈希） |
| 认证方式 | `CLIENT_SECRET_BASIC` | 标准、可被 curl 直接使用；不引入 `private_key_jwt` |
| grant | `client_credentials`（**仅一种**） | SAS `RegisteredClient` 要求 grant 非空；该 grant 不授予任何业务 scope，客户端**不能**换到可用 access token（除非显式给 scope） |
| scope | `token:introspect`、`token:revoke` | 语义标记；**不**作为端点授权条件（SAS 不按 scope 限制 introspect） |
| `accessTokenTimeToLive` | 5 分钟（若该客户端误用 `client_credentials`） | 缩短误用窗口 |
| `requireAuthorizationConsent` | `false` | 无授权码流程 |
| `redirect_uri` | 无 | 不支持授权码 |
| 启用开关 | `emis.oauth2.seed.introspector.enabled=false`（默认关闭） | 默认最小攻击面；需要时显式开启 |

**种子逻辑（`DataInitializer.seedIntrospectorClient`）**：

| 条件 | 行为 |
| --- | --- |
| `enabled=false` | 跳过，`log.info`（不 WARN） |
| `enabled=true` 且 secret 为空 | **跳过** + `log.warn("introspector 客户端未注册：secret 未注入")`；**不**启动失败（避免因下游未就绪阻断本服务） |
| `enabled=true` 且 secret 非空、`findByClientId` 已存在 | 跳过（幂等）；`log.info("introspector 客户端已存在，配置变更需先删除记录")` |
| 不存在 | `save`；日志只输出 `client_id` 与 scope 列表，**不输出 secret** |

### 2.5.3 下游调用示例（文档内容，不泄露 secret）

```bash
# 1) 内省（只对 SAS 存储令牌有效；HS256 平台 JWT 恒为 active=false）
curl -s -u "$EMIS_INTROSPECT_CLIENT_ID:$EMIS_INTROSPECT_CLIENT_SECRET" \
  -d "token=$ACCESS_TOKEN" -d "token_type_hint=access_token" \
  http://localhost:8080/oauth2/introspect

# 2) 撤销（只失效 SAS 存储令牌）
curl -s -o /dev/null -w "%{http_code}\n" \
  -u "$EMIS_INTROSPECT_CLIENT_ID:$EMIS_INTROSPECT_CLIENT_SECRET" \
  -d "token=$REFRESH_TOKEN" -d "token_type_hint=refresh_token" \
  http://localhost:8080/oauth2/revoke
```

**文档必须写明的四句话**：
1. introspect/revoke **需要客户端认证**（Basic），不是 scope 授权。
2. revoke 后 `introspect` 返回 `active=false`；**若资源服务器只做 JWKS 离线验签，revoke 无效**——必须调用 introspect 才能感知撤销。
3. HS256 平台 JWT（`/api/auth/login` 签发）**不在 SAS 存储内**：introspect 返回 `active=false`，revoke 对其无影响。
4. 客户端 secret 通过环境变量/密钥管理注入；**禁止**写进 yml、脚本、文档示例的真实值。

### 2.5.4 验收

| 编号 | Given / When / Then | 方式 |
| --- | --- | --- |
| AC-P13-1 | `enabled=true` + secret 注入，启动后 `findByClientId("emis-introspector")` 存在，grant=仅 `client_credentials` | 集成 |
| AC-P13-2 | 用该客户端 Basic 认证内省一枚有效 RS256 access token | `active=true`，含 `scope`/`client_id` | 接口 |
| AC-P13-3 | revoke 该 access token 后再 introspect | `active=false` | 接口 |
| AC-P13-4 | 用 HS256 平台 JWT 调 introspect | `active=false`（**并验证** `/api/auth/me` 仍 200，证明互不影响） | 接口 |
| AC-P13-5 | `enabled=false` 或 secret 为空 | 启动成功；无该客户端；日志有 `WARN`（仅 secret 空时） | 集成 |

**【待确认】Q-1.08**：SAS 1.5.x 的 introspect 是否默认允许"任意已认证客户端内省任意客户端令牌"？若为"是"，需在文档声明"该客户端属可信内网组件，凭证按高危保管"；若为"否"（按 client 隔离），则同一资源服务器只能内省自己签发的令牌——需按实际行为调整文档措辞。**实施时以一次真实调用实测为准**。

---

## 2.6 文档一致性（PATCH-07..12）

> 本节给出**逐文件、逐行**修改点。原则：①不改写 1.0.0 历史语义；②不复制粘贴代码/需求正文；③每条改动都要能被"文档检查"验收。

### 2.6.1 PATCH-07 计数口径（106 / 104）

| 文件 | 位置 | 现状 | 动作 | 验收 |
| --- | --- | --- | --- | --- |
| `docs/1.1.0/spec.md` | §11 表格（`:1207-1234`）与 §14.10（`:1831-1841`） | R5 已改为"编号 106 / 实际功能交付 104" | **不改**（只复核） | 两处数字一致；`104 = 106 - 2` |
| `docs/1.1.0/tasks.md` | `:11-19`（0.1 计数口径） | 已按 106/104 | **不改** | 与 spec 一致 |
| `docs/1.1.0/design.md` | `:134`（§1.3 引导段） | 已按 106/104 | **不改** | 同上 |

**复核命令（写入交付说明，不写入业务日志）**：
```bash
grep -n "106\|104\|102" docs/1.1.0/spec.md docs/1.1.0/tasks.md | head
```
**判定**：除"102"作为历史争议描述出现外，任何"合计 104 / 交付 102"的表述都视为未关闭。

### 2.6.2 PATCH-08 `CHANGELOG.md` 演进分期

| 位置 | 现状（`:55`） | 改为 |
| --- | --- | --- |
| `CHANGELOG.md:48`（演进分期 P1 行） | `- **P1**：第三方联合登录（GitHub/Google/微信/飞书）+ 短信/OTP 登录` | `- **P1（已完成，v1.1.0）**：GitHub App + 微信网站扫码两条联合登录（unionid 主键）；**其他 IdP（Google/飞书/钉钉/企业微信等）由 dsh-java 等下游自行接入，本组件不代理**；OTP/MFA 为 1.2+ 候选（CAND-17），短信通道不做` |
| 新增 `## [1.1.1] - 2026-11-19` 分节（置于 v1.1.0 节之前） | 无 | 列 6 条：明文口令改环境变量、JWT 强校验、JWKS 持久化、注册限流、XFF 默认不信任、本地审计；"文档纠错"4 条；"行为变更"1 条（非 standalone 缺 `EMIS_JWT_SECRET` 启动失败） |

**写法约束**：CHANGELOG 只描述"用户可感知的变化"，不写类名/实现细节；不含任何密钥示例值。

### 2.6.3 PATCH-09 `docs/1.0.0/01-architecture.md` 的 R4 注记

| 位置 | 现状 | 动作 |
| --- | --- | --- |
| `:24`（§2 系统定位，"认证"条目） | `第三方联合登录（GitHub/Google/微信/飞书…）、OTP/短信、MFA` | **保留原文**，在其后插入注记块：`> **注记（v1.1.0 R4）**：实际交付收敛为 GitHub App + 微信网站扫码两条；Google/飞书/钉钉/企业微信由 dsh-java 等下游自行接入，本组件不代理；OTP/短信/MFA 未在本期交付（CAND-17 候选）。` |
| `:85`（§5 演进分期，P1 行） | `P1：第三方联合登录（搬 emis-module-social/module-authn）+ 短信/OTP 登录` | **保留原文**，在 P1 行末追加：`（**注记（v1.1.0 R4）**：未搬参考实现任何模块；实际以本项目自研 federated 切片交付 GitHub App + 微信两条，见 docs/1.1.0/）` |

**写法约束**：用引用块（`>`）+ "注记"前缀，避免与历史正文混淆；**禁止**删除/改写 1.0.0 原文（历史可追溯）。

### 2.6.4 PATCH-10 `spec.md` §6.1 补注（`tenant_id` 快照 / 头像截断）

| 位置 | 动作 | 建议文字（要点，不复制代码） |
| --- | --- | --- |
| `docs/1.1.0/spec.md` §6.1 列表末尾（`:1028` 之后、"## 6.2"之前） | 追加第 15 条 | `15. **tenant_id（绑定表快照列，1.1.1 补注）**：绑定记录在创建时写入用户当时的 tenant_id 作为只读快照；权威值始终在平台用户表，绑定/解绑/登录均不修改该快照。该列仅用于只读聚合与未来按租户隔离，不作为身份判定或唯一键的一部分。` |
| 同上 | 追加第 16 条 | `16. **avatar_url 写入截断（1.1.1 补注）**：绑定记录可保存最长 512 的头像地址；写入平台用户表 avatar_url 时必须截断到 255（超长截断而非失败），不得因头像超长导致开户失败。` |

**为什么改 1.1.0 spec 而不是只写 1.1.1**：§6.1 是**数据约束的唯一事实来源**，1.2.0 及下游都会引用；在 1.1.1 只写补丁说明会造成"约束在补丁文档里、事实在旧 spec 里"的二次漂移。补注以"（1.1.1 补注）"显式标注来源，不改语义版本号。

### 2.6.5 PATCH-11 两条登出路径与 JWT 无状态边界

| 文件 | 位置 | 动作 | 内容要点 |
| --- | --- | --- | --- |
| `README.md` | 端点表（`:54-63`）之后 | 新增"登出与会话"小节 | ①`POST /logout`：Spring Security `formLogin` 默认端点，使 `HttpSession` 失效（浏览器 OIDC 流程用）；②`GET/POST /connect/logout`：OIDC RP-Initiated Logout（需 `id_token_hint`/`post_logout_redirect_uri`），只作用于 OIDC 会话；③**平台 HS256 JWT 无状态**：服务端不保存、无法服务端失效，客户端必须丢弃令牌；已签发令牌在 `exp` 前仍可验签（CAND-06 明确不做黑名单） |
| `README.en.md` | 同上位置 | 与中文同步（英文副本） | 同上 |
| `AGENTS.md` | `## Federation (v1.1.0)` 段末 | 追加 3 行 | 同上；并加"Do Not：不要把 `/logout` 当成 JWT 失效手段" |
| `llms.txt` | `Federation endpoints` 之后 | 追加 2 行 | `/logout` 与 `/connect/logout` 的适用场景 + "HS256 不可撤销" |
| `docs/1.1.0/design.md` | `§2.8.6 手工验证步骤`（`:1976-1983`） | 在 AC-24 步骤后追加"登出验证" | 步骤：完成 OIDC 登录 → 记录平台 JWT → `POST /logout` → 再访问 `/oauth2/authorize` 应要求重新登录 → **用同一平台 JWT 调 `/api/auth/me` 仍 200**（证明无状态边界） |

**关键措辞（避免对外承诺）**：不得写"登出即令牌失效"；必须写"登出使**会话**失效；平台 JWT 需客户端丢弃"。

### 2.6.6 PATCH-12 AC 表格断行（已修，复核）

| 位置 | 现状 | 动作 |
| --- | --- | --- |
| `docs/1.1.0/spec.md:1141-1142` | AC-43 与 AC-44 连续，无空行 | **不改**；复核 46 条在同一表内（`AC-01..AC-46` 均以 `|` 开头） |

**复核命令**：`awk '/^\| AC-/{c++} END{print c}' docs/1.1.0/spec.md` 应为 `46`。

### 2.6.7 文档一致性验收汇总

| 编号 | 断言 | 方式 |
| --- | --- | --- |
| AC-P07-1 | spec §11 与 §14.10 数字一致（106/104），tasks/design 引用一致 | 文档 |
| AC-P08-1 | `CHANGELOG.md` P1 行不含"Google/飞书"；存在 1.1.1 分节 | 文档 |
| AC-P09-1 | `01-architecture.md` 含 2 处"注记（v1.1.0 R4）"，原文未被删除 | 文档 |
| AC-P10-1 | §6.1 含"tenant_id（绑定表快照列"与"截断到 255"两条 | 文档 |
| AC-P11-1 | README/README.en/AGENTS/llms 均出现 `/connect/logout` 与"HS256 不可撤销"表述 | 文档 |
| AC-P12-1 | AC 条数 = 46，AC-43/44 同行相邻 | 文档 |

---

## 2.7 接口、配置与数据模型

### 2.7.1 接口变更总览（1.1.1 不新增业务端点）

| 接口 | 变更 | 稳定性 |
| --- | --- | --- |
| `POST /api/auth/register` | **签名不变**（HTTP 层）；行为新增"限流可能返回 42900" | 稳定 |
| `POST /api/auth/login` | 行为不变（IP 取值改为 `ClientIpResolver`） | 稳定 |
| `DELETE /api/auth/user/{id}` | 行为不变；新增审计写入 | 稳定 |
| `GET /api/auth/federated/bindings` 等 7 端点 | 行为不变 | 稳定 |
| `GET /oauth2/jwks` | 输出**内容**变化：`kid` 稳定、公钥固定（file 模式） | 稳定（契约不变） |
| `POST /oauth2/introspect` | 新增**可用性**（注册了客户端），端点本身 1.1.0 已存在 | 稳定 |
| `POST /oauth2/revoke` | 同上 | 稳定 |
| `POST /logout`、`/connect/logout` | 已存在；仅文档补说明 | 稳定 |

### 2.7.2 配置项清单（新增/修改，共 14 项）

| 属性 | 环境变量 | 默认 | 生效范围 | 失败语义 | 追溯 |
| --- | --- | --- | --- | --- | --- |
| `spring.datasource.url` | `EMIS_DB_URL` | 空 | 非 standalone | 空 → 启动失败 | P-01 |
| `spring.datasource.username` | `EMIS_DB_USERNAME` | 空 | 非 standalone | 同上 | P-01 |
| `spring.datasource.password` | `EMIS_DB_PASSWORD` | 空 | 非 standalone | 同上 | P-01 |
| `emis.jwt.secret` | `EMIS_JWT_SECRET` | 空（standalone=dev 串） | 全部 | 空或 <32B → 启动失败 | P-02 |
| `emis.oauth2.jwk.mode` | `EMIS_OAUTH2_JWK_MODE` | `file`（standalone=`auto`） | 全部 | 非法值 → 启动失败；非 standalone + auto → 启动失败 | P-03 |
| `emis.oauth2.jwk.private-key-path` | `EMIS_OAUTH2_JWK_PRIVATE_KEY_PATH` | 空 | `file` | 空/不可读 → 启动失败 | P-03 |
| `emis.oauth2.jwk.kid` | `EMIS_OAUTH2_JWK_KID` | 空 | 全部 | — | P-03 |
| `emis.oauth2.jwk.key-size` | `EMIS_OAUTH2_JWK_KEY_SIZE` | `2048` | `auto` | <2048 → 启动失败 | P-03 |
| `emis.federated.rate-limit.register-per-minute` | `EMIS_FEDERATED_RATE_LIMIT_REGISTER_PER_MINUTE` | `5` | 全部 | ≤0 → 关闭限流 | P-04 |
| `emis.rate-limit.trust-forwarded-for` | `EMIS_RATE_LIMIT_TRUST_FORWARDED_FOR` | `false` | 全部 | — | P-05 |
| `emis.audit.enabled` | `EMIS_AUTH_AUDIT_ENABLED` | `true` | 全部 | `false` → 不落表（仍打日志） | P-06 |
| `emis.oauth2.seed.introspector.enabled` | `EMIS_OAUTH2_SEED_INTROSPECTOR_ENABLED` | `false` | 全部 | — | P-13 |
| `emis.oauth2.seed.introspector.client-id` | `EMIS_OAUTH2_SEED_INTROSPECTOR_CLIENT_ID` | `emis-introspector` | 全部 | 空 → 跳过 | P-13 |
| `emis.oauth2.seed.introspector.client-secret` | `EMIS_OAUTH2_SEED_INTROSPECTOR_CLIENT_SECRET` | 空 | 全部 | 空 → 跳过 + WARN | P-13 |

**统一写法约束**：仓库 yml 中所有敏感项都是 `${ENV:}` 或 `${ENV:非敏感默认}`；**不存在**明文密钥字面量（`EMIS_DB_PASSWORD`/`EMIS_JWT_SECRET`/`..._CLIENT_SECRET`/`..._PRIVATE_KEY_PATH` 均无默认值）。

### 2.7.3 数据模型（新增 1 张表，无领域对象图）

| 项 | 设计 |
| --- | --- |
| 新增表 | `emis_auth_audit`（§2.4.2，14 列 + 2 索引） |
| 领域对象 | `AuthAuditEvent`（record，不可变）；**不建实体/聚合根**（审计是事件流，无生命周期状态机） |
| 关系 | 不设外键（`user_id`/`tenant_id` 逻辑引用；审计必须"即使主体被删也可读"） |
| 生命周期 | 只追加（append-only）；本期不删除、不更新；保留期策略属 CAND-15 |
| 持久化策略 | MyBatis 单条 INSERT；无批量（本期量级 < 100 QPS） |
| 兼容策略 | `CREATE TABLE IF NOT EXISTS`；既有表零改动 |

【决定】D-1.11：**不设外键**。理由：①审计需保留"已删除用户"的事件；②外键会让 `softDelete` 与审计写入相互约束；③1.2.0 聚合查询不依赖外键。

---

## 2.8 测试策略

### 2.8.1 分层与工具（零新增测试依赖）

| 层 | 工具 | 覆盖对象 |
| --- | --- | --- |
| 单测 | JUnit 5 + Mockito（Boot 已提供） | `ClientIpResolver`、`JwtUtil` 校验、`JwkSourceFactory`（临时目录 PEM）、`RateLimitGuard`（register scope）、`AuthAuditService`（降级） |
| 集成 | `@SpringBootTest` + H2 + `@MockitoBean`（既有 `FederatedLoginIT` 模式） | 启动校验（缺 env → 失败）、JWKS 重启稳定性（同进程内重建 `JwkSourceFactory`）、本地审计落表、introspect/revoke |
| 文档 | 人工/脚本 grep | PATCH-07..12 |
| 日志 | 人工检索 | 无密钥/令牌泄漏 |

### 2.8.2 新增/修改测试清单（8 个新增测试类 + 2 处修改 + 全量回归）

| 测试类 | 类型 | 用例 | 对应 PATCH |
| --- | --- | --- | --- |
| `ClientIpResolverTest`（新） | 单测 | 默认忽略 XFF / 信任取首跳 / 空值兜底 / 截断 64 | P-05 |
| `RateLimitGuardTest`（改） | 单测 | 删除"XFF 生效"旧断言；新增 `register` 第 6 次 429；默认 XFF 不可绕过 | P-04/05 |
| `FederatedAuditServiceTest`（改） | 单测 | 断言 `client_ip=remoteAddr`（默认） | P-05 |
| `JwtSecretValidatorTest`（新） | 单测 | 空 → 异常；31B → 异常；32B → 通过；dev 串非 standalone → WARN（日志断言） | P-02 |
| `JwkSourceFactoryTest`（新） | 单测 | 生成 PKCS#8 临时文件 → `kid` 稳定两次；缺失文件 → 异常；非法 PEM → 异常；`auto` 启发 `kid` 一致 | P-03 |
| `JwksRestartIT`（新） | 集成 | 同一 PEM 构建两次工厂 → `/oauth2/jwks` JSON 的 `kid`/`n` 相同；`auto` 两次不同 | P-03 |
| `AuthAuditServiceTest`（新） | 单测 | enabled=false 不写；mapper 抛异常 → 不冒泡；字段截断 | P-06 |
| `LocalAuthAuditIT`（新） | 集成 | 登录成功/失败/停用/哨兵、注册成功/冲突、注销命中/未命中 → 8 类事件各 1 行 | P-06 |
| `IntrospectorClientIT`（新） | 集成 | 种子注册、grant 仅 `client_credentials`、introspect `active`、revoke 后 `inactive`、HS256 → inactive | P-13 |
| `DataSourceCredentialsValidatorTest`（新） | 单测 | 三变量缺失各报对应名；`jdbc:` 前缀校验；口令黑名单 WARN | P-01 |
| `FederatedLoginIT`（不改） | 集成 | **必须全绿**（证明 PATCH-05/06 未破坏 1.1.0） | 回归 |
| 既有 15 个单测类 | 单测 | **必须全绿** | 回归 |

> **测试数据约束**：PEM 用测试内 `openssl` 预生成或用 JDK 生成后 `PEM` 编码写入 `@TempDir`；**不得**把真实私钥提交到仓库；测试日志断言不得打印 secret/PEM。

### 2.8.3 AC 映射（1.1.1 新增验收 → PATCH）

| 验收组 | 条数 | 覆盖 PATCH | 说明 |
| --- | --- | --- | --- |
| AC-P01-1..3 | 3 | PATCH-01 | 缺变量启动失败 / 全仓无口令 / standalone 可启动 |
| AC-P02-1..4 | 4 | PATCH-02 | 缺 secret 失败 / <32B 失败 / dev 串 WARN / standalone 正常 |
| AC-P03-1..5 | 5 | PATCH-03 | 重启 kid 稳定 / 旧令牌可验 / 文件缺失失败 / auto 边界 ×2 |
| AC-P04-1..3 | 3 | PATCH-04 | 第 6 次 429 / 响应体 42900 / 成功契约不变 |
| AC-P05-1..3 | 3 | PATCH-05 | 默认不信任 / 显式开启生效 / 审计记录 remoteAddr |
| AC-P06-1..7 | 7 | PATCH-06 | 8 类事件 + 降级 + 无敏感值 |
| AC-P07-1..12-1 | 6 | PATCH-07..12 | 文档检查（每 PATCH 1 条） |
| AC-P13-1..5 | 5 | PATCH-13 | 种子 / introspect / revoke / HS256 隔离 / 关闭态 |
| **合计** | **36** | 13/13 | 覆盖率 100% |

**1.1.0 既有 46 条 AC 的回归责任**：PATCH-05 改 IP 取值 → 影响 AC-25（限流）的"同 IP 高频"前置（默认取 `remoteAddr`，测试需确保所有请求来自同一 loopback，天然满足）；PATCH-06 改 `UserService` → 影响 AC-01..05/36/37/40/41 的用户创建路径（审计调用不得改变返回值）；`FederatedLoginIT` 必须全绿作为门槛。

---

## 2.9 实施批次、关键路径与验收门槛

### 2.9.1 批次顺序（4 批，可并行度已标注）

| 批次 | 内容 | 交付物 | 依赖 | 可并行 |
| --- | --- | --- | --- | --- |
| **PB0 配置与密钥基线** | `application*.yml`（P-01/02/03 的键一次改完）、`DataSourceCredentialsValidator`、`JwtUtil` 校验、`OAuth2JwkProperties`、`JwkSourceFactory`、`SecurityConfig` 改注入、`scripts/start-mysql-jar.sh` 注释、README 运维段 | 启动矩阵可验：standalone 起、生产缺 env 失败、file/auto 边界 | 无 | 否（yml 单点写入，避免冲突） |
| **PB1 请求边界** | `ClientIpResolver`、`RateLimitGuard`（+register、-静态 clientIp）、`FederatedProperties.RateLimit.registerPerMinute`、`AuthController.register`、`FederatedAuditService` 改委托 + 回归测试 | 限流与 IP 语义可验 | PB0（yml 键已存在；可提前，但需 rebase） | 与 PB2 并行（不同文件） |
| **PB2 本地审计** | `schema.sql`、`net.linlan.emis.audit` 4 类、`UserService` 3 个写入点、`LocalAuthAuditIT` | 8 类事件落表 | PB1（依赖 `ClientIpResolver`） | 否（依赖 PB1） |
| **PB3 令牌生命周期与文档** | `OAuth2ClientSeedProperties`、`DataInitializer.seedIntrospectorClient`、`IntrospectorClientIT`；PATCH-07..12 全部文档改动 | 下游可 introspect/revoke；文档一致 | PB0（`SecurityConfig` 已稳定） | PB3 文档部分与 PB1/PB2 并行 |
| **PB4 回归与验收** | `mvn -q test`、`mvn -q -Dtest=FederatedLoginIT test`、`JwksRestartIT`、`LocalAuthAuditIT`、`IntrospectorClientIT`、Grep 验收（密钥/口令） | 全绿 + 验收报告 | PB0–PB3 | 否 |

### 2.9.2 关键路径（最长链）

```
PB0（yml + JWK 工厂 + JWT 校验）
  → PB1（ClientIpResolver + RateLimitGuard + register）
    → PB2（audit 表 + service + UserService）
      → PB4（回归）
PB3（seed + 文档）可在 PB1 后并行，但 PB4 必须等 PB3
```
**关键节点**：`application*.yml` 是**唯一冲突热点**（P-01/02/03 都要改），因此必须由**同一人一次性提交**（PB0），否则三人并行会产生覆盖与回退。

### 2.9.3 升级步骤（运维视角）

| 步骤 | 操作 | 校验 |
| --- | --- | --- |
| 1 | 生成并挂载 RSA PKCS#8 PEM（0600），设置 `EMIS_OAUTH2_JWK_MODE=file` + `EMIS_OAUTH2_JWK_PRIVATE_KEY_PATH` | 启动日志无密钥错误 |
| 2 | 导出 `EMIS_DB_URL/USERNAME/PASSWORD`（改密后的新口令） | 启动成功，`grep -rn "DB_Lldba" .` = 0 |
| 3 | 导出 `EMIS_JWT_SECRET`（≥32B 随机；**改密会导致所有 HS256 令牌立即失效**，需窗口期） | 本地登录 200 |
| 4 | 如需下游内省：`EMIS_OAUTH2_SEED_INTROSPECTOR_ENABLED=true` + secret 注入 | `findByClientId` 可见，introspect 200 |
| 5 | 观察 24h：审计表 `emis_auth_audit` 有本地事件；`/oauth2/jwks` 的 `kid` 稳定 | AC-P03/P06 |

**窗口期提示**：JWT secret 轮换 = 全量 HS256 令牌失效（无状态、无平滑双密钥机制）。**1.1.1 不引入双密钥验签**（属 CAND-06 范畴）；运维需在低峰执行并通知下游重新登录。

### 2.9.4 回滚

| 补丁 | 回滚方式 | 残留/影响 |
| --- | --- | --- |
| P-01 | 恢复旧 yml 会**重新引入明文口令**（禁止）；正确回滚是"保留占位 + 用环境变量指回旧库" | 口令必须已改密；旧口令永久作废 |
| P-02 | 回滚代码后，若旧 yml 仍为 `${EMIS_JWT_SECRET:}` 且未注入 → 启动失败；回滚需同时恢复 yml 默认值（不推荐）或继续注入 | 轮换后的 secret 不可回退（否则令牌可被旧泄露 key 伪造） |
| P-03 | 临时改 `mode=auto`（**仅应急**）→ `kid` 每次启动变化，下游验签全断；正确回滚是换回上一份 PEM 文件 | 保留旧 PEM 文件即可回滚；**禁止**删文件 |
| P-04 | 改 `register-per-minute=0`（关闭）或回滚 `AuthController` 一行 | 无残留 |
| P-05 | `trust-forwarded-for=true`（恢复旧行为，不推荐）或回滚类 | 无残留 |
| P-06 | 回滚代码；`emis_auth_audit` 表可保留（`IF NOT EXISTS`） | 不影响既有表；删表前确认无合规需求 |
| P-13 | `enabled=false` + 删除 `oauth2_registered_client` 对应行 | 已签发 OIDC token 不受影响（revoke 不追溯） |
| P-07..12 | 文档回滚 = 恢复旧文本（不推荐，会重新产生漂移） | 无运行时影响 |

---

## 2.10 风险与缓解

| # | 风险 | 概率/影响 | 缓解 |
| --- | --- | --- | --- |
| R-1.01 | yml 多点并行修改导致密钥占位被覆盖 | 中/高 | PB0 单人一次提交；CI 加 `grep` 守卫（禁止 `DB_Lldba`、`linlan-emis-change-me` 字面量） |
| R-1.02 | `mode=file` 上线时文件未挂载 → 全部实例启动失败 | 中/高 | 发布清单强制项；先用 `standalone` 验证加载器；启动失败文案含路径 |
| R-1.03 | `kid` 变更导致下游 JWKS 缓存未刷新 | 中/中 | `kid` 由公钥指纹决定（首次上线即固定）；文档要求下游按 `Cache-Control`（SAS 默认）刷新；上线前与下游对表 |
| R-1.04 | JWT secret 轮换造成全量会话失效 | 高/中 | 低峰窗口 + 通知；文档明确"无平滑轮换"（CAND-06 才解决） |
| R-1.05 | `ClientIpResolver` 默认 `remoteAddr` 在反向代理后导致"所有用户同 IP" → 限流误伤 | 中/高 | 部署文档强制：有代理时必须显式 `trust-forwarded-for=true`；启动 `WARN` 提示"检测到 XFF 但未开启信任"（可加） |
| R-1.06 | 本地审计写失败被静默 | 中/中 | `WARN` + 进程内失败计数；CAND-21 暴露指标 |
| R-1.07 | `softDelete` 同事务审计异常导致业务回滚 | 低/中 | 捕获异常不传播；单测覆盖"mapper 抛异常 → 注销仍返回" |
| R-1.08 | introspect 客户端 secret 泄露 → 任意令牌内省 | 中/高 | 默认关闭；Basic over TLS；sceret 轮换 = 删除行后重启；文档标"高危凭证" |
| R-1.09 | PKCS#1 PEM 解析（ASN.1）实现出错 | 中/中 | 首选 PKCS#8；PKCS#1 若实现成本高，可拒绝并提示转换命令（`openssl pkcs8 -topk8 -nocrypt`） |
| R-1.10 | 测试用 PEM 落盘到 `target/` 或仓库 | 低/中 | `@TempDir`；CI 扫描 `*.pem` |

---

## 2.11 设计决定与待确认

### 2.11.1 设计决定（【决定】，需评审确认）

| # | 决定 | 理由 | 可回退性 |
| --- | --- | --- | --- |
| D-1.01 | 库口令只经 `EMIS_DB_*` 注入，yml 无默认值；本地开发走 H2 或 shell 环境变量 | PATCH-01；"文件里无密钥"是唯一可审计的形态 | 高（改配置） |
| D-1.02 | 非 standalone 缺 `EMIS_DB_*` → 启动失败（fail-fast） | 静默降级到空数据源会以更难诊断的方式失败 | 中（改校验） |
| D-1.03 | JWT dev 默认值只存在于 `application-standalone.yml` | 用"profile 覆盖层"表达环境差异，代码无需 profile 分支 | 高 |
| D-1.04 | HS256 secret `< 32B` 一律启动失败（含 standalone） | 与 jjwt 阈值一致，提前暴露 | 高 |
| D-1.05 | JWKS 用**单文件 PKCS#8 PEM + 公钥指纹 kid**，零新依赖 | 满足 PATCH-03；不引入 KMS/JWK 库；指纹保证多实例一致 | 中 |
| D-1.06 | `mode=auto` 仅 standalone，且**不落盘** | 防止"隐式密钥文件"与多实例各生成一把 | 高 |
| D-1.07 | `ClientIpResolver` 单一实现 + `trust-forwarded-for` 默认 false | 消除双实现漂移；默认安全 | 高 |
| D-1.08 | 本地审计**新增 `emis_auth_audit`**，不改造 federated 审计 | 不触碰 1.1.0 已交付面（H-5）；语义清晰 | 高（删表） |
| D-1.09 | 限流事件不写审计（本期） | `RateLimitGuard` 保持无审计依赖；指标归 CAND-21 | 高 |
| D-1.10 | introspect/revoke 用**一个**受限 `client_credentials` 客户端，默认关闭 | SAS 要求 grant 非空；不给业务 scope 即无法换到可用令牌 | 高 |
| D-1.11 | `emis_auth_audit` 预留 `subject_type` / `client_id` | 避免 1.2.0 再 `ALTER TABLE`；本期只写 `user` | 高（删列） |
| D-1.12 | 审计不设外键、append-only | 保留已删主体事件；避免与 `softDelete` 相互约束 | 高 |

### 2.11.2 待确认（【待确认】，需评审/实测）

| # | 问题 | 默认取向 | 影响 |
| --- | --- | --- | --- |
| Q-1.01 | JWT secret 是否支持 Base64 注入 | 不支持（保持 UTF-8 字节语义） | 配置写法 |
| Q-1.02 | 是否需要"私钥 + 公钥两文件"模式 | 只支持单文件 PKCS#8（CRT 私钥推导公钥） | JWK 加载器分支数 |
| Q-1.03 | `rate-limit` 配置留在 `FederatedProperties` 是否可接受 | 接受（1.2.0 再迁移） | 配置类归属 |
| Q-1.04 | 是否支持多级代理（按 XFF 跳数取 IP） | 不支持（仅单层可信代理） | `ClientIpResolver` 复杂度 |
| Q-1.05 | 是否在 1.2.0 建 `v_emis_audit` 统一视图 | 留待 CAND-15 | 数据模型 |
| Q-1.06 | `UserService` 依赖增至 6 个是否需拆分 | 不拆（补丁范围） | 类结构 |
| Q-1.07 | 审计表预留 `subject_type`/`client_id` 是否算"夹带 1.2.0" | 视为最小必要字段（可删） | DDL |
| Q-1.08 | SAS introspect 是否按 client 隔离 | 以实测为准；文档措辞待定 | PATCH-13 文档 |
| Q-1.09 | 是否需要启动 `WARN`："检测到 XFF 但 trust=false" | 建议加（运维友好） | 启动日志 |

### 2.11.3 观察项（1.1.1 不处理，登记）

| # | 项 | 说明 |
| --- | --- | --- |
| N-1.1 | `test-client` 使用硬编码 `test-secret`（BCrypt 入库） | 演示客户端，非生产；1.2.0 统一改为 env 注入 |
| N-1.2 | `/api/auth/**` 业务异常无统一 `Result` 包装（500） | 1.1.0 既有行为；改动会变更契约，另立补丁 |
| N-1.3 | CORS `allowedOriginPatterns("*")` | 本地联调放开；生产收紧属部署/1.2.0 事项 |
| N-1.4 | `h2-console` 在生产 profile 仍 `enabled: true` | 无鉴权风险；建议生产 profile 显式关闭（可在 P-01 批次顺手加 `spring.h2.console.enabled: false` 到 `application.yml`）——**【待确认】Q-1.10** |

---

## 附录 A：1.1.1 交付自检清单

| # | 检查项 | 通过条件 |
| --- | --- | --- |
| 1 | `grep -rn "DB_Lldba" .` | 0 命中（含脚本/文档/yml） |
| 2 | `grep -rn "linlan-emis-change-me" backend/src/main/resources` | 仅 `application-standalone.yml` 1 处且带"仅本地"注释 |
| 3 | `grep -rn "X-Forwarded-For" backend/src/main/java` | 仅 `ClientIpResolver` 1 处 |
| 4 | `grep -rn "KeyPairGenerator" backend/src/main/java` | 仅 `JwkSourceFactory` 1 处 |
| 5 | `emis_auth_audit` 建表 | H2 + MySQL 各启动一次成功 |
| 6 | `kid` 稳定性 | 两次启动 `kid`/`n` 相同（file 模式） |
| 7 | `mvn -q test` | 全绿（含新增 11 个测试类） |
| 8 | `mvn -q -Dtest=FederatedLoginIT test` | 5/5 绿 |
| 9 | 日志扫描 | 无 `password=`、`Bearer `、`eyJ`、`BEGIN PRIVATE KEY` |
| 10 | 文档 6 项 | AC-P07..12 全通过 |
| 11 | 无新依赖 | `git diff pom.xml` = 空（若仓库非 git，人工比对依赖树） |
| 12 | 15 错误码 / 27 联合事件 | 数量与语义未变 |

---

# 三、功能增量：scope 白名单 + 服务客户端（原 v1.2.0 设计并入，2026-11-19）

> **合并说明**：以下为合并前的原 `docs/1.2.0/design.md` 正文，**保留其内部编号（1.x / 2.x）**以便追溯与评审；本部分内出现的“1.2.0”均指 v1.1.1 的功能增量。CAND-15..22 只给边界，不拆任务、不实施。
> **交付顺序**：PB0–PB4（补丁）全绿 → FC1（CAND-13）→ FC2（CAND-14）→ FC3（灰度收口），详见 `tasks.md`。


> **需求来源**：`docs/1.1.0/spec.md` §14.6（R5，2026-11-18）CAND-13..22、§14.4 路线图采纳结论、§14.7 不做清单、§14.8 优先级矩阵、OQ-09 / OQ-10。
> **前置依赖**：`docs/1.1.1/design.md`（PATCH-01..13）**必须先完成**——本方案复用其 `emis_auth_audit` 表（PATCH-06）、稳定 `kid`（PATCH-03）、`ClientIpResolver`（PATCH-05）与受限 introspect 客户端（PATCH-13）的结论，**不重复描述**。
> **范围**：CAND-13（scope 白名单 + 授权摘要）与 CAND-14（服务客户端）做**详细设计**（类/表/配置/验收）；CAND-15..22 只给**边界、依赖、风险、建议版本**，不设计类与表。
> **文档状态**：首版（2026-11-19）。**【决定】** = 设计阶段自主决定；**【待确认】** = 需评审或实测确认。

---

## 章节导航（CAND → 第三部分落位）

| 需求 | 主题 | 本文落位 |
| --- | --- | --- |
| CAND-13 | scope 命名、授权载体、签发收敛、claims 兼容、资源白名单 | §2.2 |
| CAND-14 | `client_credentials` 服务客户端、claims、审计、吊销 | §2.3 |
| CAND-15..22 | 边界与依赖（不细化类/表） | §2.4 |
| 横切 | 契约、配置、批次、风险、回滚、决定 | §2.5 / §2.6 / §2.7 |

---

## 3.0 需求与存量功能关系分析（原 CAND 设计 §一）

## 1.1 目标与硬约束

### 1.1.1 目标（只做两件 P0）

1. **CAND-13**：让"本次授权能做什么"可被下游**看见**（`scope` claim）与**校验**（`@RequiresScope`），在 `role_level` 之外提供可枚举、可收窄的授权摘要；**不替换** `role_level`。
2. **CAND-14**：给非人类调用方一个**独立、可吊销、可审计**的标准 OAuth2 身份（`client_credentials` + `tenant_id` + scope 白名单 + 短 TTL），不再借用人类账号。

### 1.1.2 硬约束（spec §14.3 / §14.7 / §14.11）

| # | 约束 | 设计落实 |
| --- | --- | --- |
| H-1 | 不做 ABAC / ReBAC / 策略语言 / 资源实例级授权 | 只到"**资源类型 + 动作**"（`audit:read`），无资源 ID、无 `Condition`、无 PDP |
| H-2 | 不做 Workload Identity（mTLS / DPoP / SPIFFE / attestation） | 只做标准 `client_credentials`；不引证书/证明链 |
| H-3 | 不做 provider 注册表 / 服务账号管理 UI / 自助注册 | 客户端注册 = **种子 + 环境变量**；无 CRUD、无门户 |
| H-4 | 不做通用 OAuth2 客户端框架 | 不改 `RegisteredClient` 的存储与认证实现；不新增 `oauth2-client` 依赖 |
| H-5 | 不替换 `role_level` | `@RequiresRole` 保持 fail-closed 与最高优先级；scope 是**增量** |
| H-6 | 零新增第三方依赖 | 全部基于 SAS 1.5.x 原生能力 + JDK |
| H-7 | HS256 平台 JWT 与 RS256 OIDC 令牌边界不得混淆 | 两条链各有 scope 来源但**同一字典**；机器令牌（RS256）**不得**访问 `/api/**`（OQ-10 默认） |
| H-8 | 1.1.0/1.1.1 已交付面不重写 | 只新增 `net.linlan.emis.scope` 包与既有 3 个类的**增量分支** |

### 1.1.3 本期明确不做

- 不做 scope 管理 UI、不提供"用户自选 scope"（consent 关闭 + 签发收敛）。
- 不做 scope 版本协商端点（字典版本写入文档与 CHANGELOG）。
- 不做机器令牌访问 `/api/**`（OQ-10 结论：**禁止**）。
- 不做多服务客户端管理（只有一个种子客户端；多客户端属后续版本）。
- 不做审计查询（CAND-15）、委托链（CAND-16）、MFA（CAND-17）。

---

## 1.2 需求功能与存量功能对比

### 1.2.1 已实现功能（可直接复用）

| 需求功能 | 存量功能 | 代码位置 | 匹配度 |
| --- | --- | --- | --- |
| 客户端注册与 scope 存储 | `RegisteredClient.scopes` + `oauth2_registered_client.scopes`（`VARCHAR(1000)`） | `security/SecurityConfig.java:100-102`；`schema.sql:36-52`；`config/DataInitializer.java:143-161` | 100% |
| 客户端 scope 超范围拒绝 | SAS `/oauth2/authorize` 原生 `invalid_scope`（请求 scope ⊄ registered） | SAS 1.5.x `OAuth2AuthorizationCodeRequestAuthenticationValidator` | 100% |
| OIDC 令牌签发与 claim 定制 | `OAuth2TokenCustomizer<JwtEncodingContext>` | `SecurityConfig.java:127-140` | 75%（无 scope 收敛、无 client 分支） |
| 平台 JWT 签发 | `JwtUtil.generateToken`（5 claims） | `user/security/JwtUtil.java:30-46` | 75%（无 scope） |
| 角色 fail-closed 拦截 | `RoleInterceptor` + `@RequiresRole`（未注解即 403） | `user/security/RoleInterceptor.java:25-55` | 100%（scope 需并列而非替代） |
| 客户端认证（Basic） | `RegisteredClientAuthenticationProvider` + BCrypt | `DataInitializer.java:146-148` | 100% |
| 令牌内省/撤销 | SAS `/oauth2/introspect`、`/oauth2/revoke` + 1.1.1 的 `emis-introspector` | `SecurityConfig.java:50-64`；`docs/1.1.1/design.md §2.5` | 100% |
| 本地审计表（多主体扩展位） | `emis_auth_audit`（含 `subject_type`/`client_id`） | `docs/1.1.1/design.md §2.4.2` | 100%（1.1.1 交付） |

### 1.2.2 需要扩展的功能

| 需求功能 | 存量功能 | 差异说明 | 扩展方向 |
| --- | --- | --- | --- |
| `scope` claim（两条链） | HS256/RS256 各 5 claims，**无 scope**（F6） | ①HS256 无 `authorizedScopes` 概念；②RS256 的 SAS 默认是否写 `scope` claim **待实测**；③旧令牌无该 claim | `JwtUtil` 注入 `ScopeResolver` 计算并写 `scope`（空格分隔）；`jwtTokenCustomizer` 显式写 `scope`（幂等覆盖）；读取侧缺省兜底 |
| 授权收敛（角色白名单） | SAS 只校验"⊆ registered"，不按角色裁剪 | ①现状：任何注册 scope 都可被授予；②需求：scope 由"客户端注册 + 角色映射"产生，用户不可自选 | 新增 `ScopeResolver` + 签发期收敛；收敛差异写审计 `SCOPE_DOWNGRADED` |
| `@RequiresScope` | 仅 `@RequiresRole` | 无 scope 注解、无 scope 拦截器 | 新增注解 + `ScopeInterceptor`（在 `RoleInterceptor` 之后） |
| `client_credentials` 客户端 | 仅 `test-client`（授权码 + 刷新） | ①无 `client_credentials` grant；②无 `tenant_id` 绑定；③customizer 对 client principal 直接跳过 | 新增种子 + `ClientSettings` 存 `emis.tenant_id`；customizer 增 `client_credentials` 分支 |
| 令牌端点审计 | 无（SAS 端点不在 MVC 链） | ①签发/拒绝/吊销无审计；②不能读 body（含 secret/token） | 新增 `TokenEndpointAuditFilter`（只读 `grant_type`/`client_id`/状态码） |

### 1.2.3 需要新增的功能（存量 0%）

**（1）scope 域（`net.linlan.emis.scope`，新增包）**

| 单元 | 输入 | 输出 | 核心逻辑 | 依赖 |
| --- | --- | --- | --- | --- |
| `ScopeCatalog`（final 常量类） | — | scope 常量 + 全部合法集合 + 字典版本 | 只读；区分"基础 OIDC"与"资源动作" | 无 |
| `Scopes`（工具类） | scope 集合/字符串 | 规范化集合 / 空格串 | `parse`（空格分隔去重）、`join`、`isSubset`、`retain`| 无 |
| `ScopeResolver`（`@Component`） | `role_level`、客户端注册范围（可选） | 允许的 scope 集合 | 读 `emis.scope.role-mapping.level-{0,1,2}`；`∩ clientScopes`；角色未知 → 空集（fail-closed） | `ScopeProperties` |
| `ScopeProperties`（`@ConfigurationProperties("emis.scope")`） | 角色映射、开关 | 配置视图 | 启动校验：scope 必须 ∈ `ScopeCatalog`（**禁止**自由字符串） | Spring 配置绑定 |
| `@RequiresScope`（注解） | `String[] value`、`boolean all`（默认 true） | — | 方法级；与 `@RequiresRole` 并用 | 无 |
| `ScopeInterceptor`（`@Component`） | `HandlerMethod`、`TenantContext` | 放行 / 403 | 缺 scope claim → 用 `ScopeResolver(roleLevel)` 兜底；有 claim → 要求包含；`all=false` 时任一满足 | `ScopeResolver` |

**（2）服务客户端域**

| 单元 | 输入 | 输出 | 核心逻辑 | 依赖 |
| --- | --- | --- | --- | --- |
| `OAuth2ServiceClientProperties`（`@ConfigurationProperties("emis.oauth2.service-client")`） | `enabled/client-id/client-secret/tenant-id/scopes/token-ttl` | 配置视图 | 启用时必填校验（id/secret/tenant/scopes 非空）；scope 必须 ∈ `ScopeCatalog` | Spring 配置绑定 |
| `DataInitializer.seedServiceClient()`（既有类新增私有方法） | 上述配置 | 幂等注册 | `CLIENT_SECRET_BASIC` + `CLIENT_CREDENTIALS`；`ClientSettings.setting("emis.tenant_id", ...)`；`TokenSettings.accessTokenTimeToLive(5m)` | `RegisteredClientRepository` |
| `TokenEndpointAuditFilter`（`@Component`，`net.linlan.emis.security`） | `HttpServletRequest/Response` | 审计写入 | 匹配 `/oauth2/token`、`/oauth2/revoke`；只读 `grant_type`、`client_id`（Basic 头优先）、响应状态；**不读 body/token/secret** | `AuthAuditService`（1.1.1） |
| `SecurityConfig`（改造 customizer） | `JwtEncodingContext` | claims | 增 `client_credentials` 分支（`sub=client_id`、`tenant_id`、`client_id`、`grant_type`、`principal_type=client`；**不写** `role_level`/`user_name`） | `OAuth2ServiceClientProperties`、`ScopeResolver` |

**（3）不新增**：业务端点（除 CAND-15 后续）、表（复用 `emis_auth_audit` 与 `oauth2_registered_client`）、第三方依赖、错误码族（仅新增 `40320` 一个，见 §2.2.6）。

---

## 1.3 CAND → 设计落位映射

| 编号 | 需求层要求 | 设计落位 | 交付形态 | 验收 |
| --- | --- | --- | --- | --- |
| CAND-13 | scope 白名单 + 授权摘要；OIDC 与平台令牌同源一致；超注册拒绝；旧令牌按 role 兜底 | `net.linlan.emis.scope.*`、`JwtUtil`（+scope）、`SecurityConfig.jwtTokenCustomizer`（+收敛）、`AuthController`/`FederatedAuthController`（+`@RequiresScope`） | 代码 + 配置 + 文档 | AC-C13-1..6 |
| CAND-14 | `client_credentials` + tenant/scope + 审计 + 吊销；不许冒充用户 | `OAuth2ServiceClientProperties`、`DataInitializer.seedServiceClient`、`SecurityConfig`（client 分支）、`TokenEndpointAuditFilter`、配置/文档 | 代码 + 配置 + 文档 | AC-C14-1..7 |
| CAND-15..22 | 边界与依赖 | §2.4（不设计类/表） | 说明 | — |

---

## 1.4 存量功能详细分析（契约级）

### 1.4.1 `RegisteredClient` 与 `oauth2_registered_client`（授权载体）

| 维度 | 现状 | 本方案用法 |
| --- | --- | --- |
| `scopes` | `Set<String>`，序列化到 `scopes VARCHAR(1000)`（空格分隔） | **客户端注册上限**；只允许 `ScopeCatalog` 内的值（种子期校验） |
| `clientSettings` | `Map<String,Object>`，JSON 序列化到 `client_settings VARCHAR(2000)` | 存 `emis.tenant_id`（服务客户端租户绑定），**不改表结构** |
| `tokenSettings` | JSON；`accessTokenTimeToLive` | 服务客户端设 5 分钟（压缩撤销窗口） |
| grant | 现有 `AUTHORIZATION_CODE` + `REFRESH_TOKEN` | 服务客户端只用 `CLIENT_CREDENTIALS`（SAS 要求 grant 非空） |
| 约束 | `client_secret` 存 **BCrypt 哈希**（非明文密钥） | 种子 secret 只从 env 读，哈希后入库；无 CRUD |
| 约束 | SAS 无 `enabled` 字段 | "停用"= 删除行（之后 `invalid_client`）；**已签发 JWT 仍可离线验签至 exp**（§2.3.5） |

### 1.4.2 `SecurityConfig.jwtTokenCustomizer`（现状行为，必须理解才能扩展）

| 事实 | 代码 | 含义 |
| --- | --- | --- |
| 条件 | `if (authentication.getPrincipal() instanceof EmisUserDetails user)` | **仅用户主体**（授权码流程）会写 5 claims |
| `client_credentials` 场景 | principal 为 `OAuth2ClientAuthenticationToken`，**不是** `EmisUserDetails` | 现状下**静默跳过** → 机器令牌只有 SAS 默认 claims（无 `tenant_id`） |
| 注释意图 | 注释已写"不限定 Authentication 具体类型，避免 client_credentials 等场景被静默跳过" | 但实际 `instanceof` 仍会跳过 → 1.2.0 必须显式增分支（不是"改一行"，是新增分支） |
| 风险 | customizer 抛异常 → token 签发失败 | 分支内不得做 IO/DB 查询（用 clientSettings 已加载的值） |

### 1.4.3 `JwtUtil` 与 `RoleInterceptor`（平台链）

| 维度 | 现状 | 本方案 |
| --- | --- | --- |
| claims | `sub/user_name/preferred_username/role_level/tenant_id` | **新增 `scope`**（空格分隔）；其余不变（AC-23/42 的"键集合一致"在 1.2.0 需重述，见 §2.2.5） |
| 签发点 | `UserService.toLogin`（本地登录/注册）、`FederatedTokenIssuer`（联合登录） | 两处**不改调用**：`JwtUtil` 内部按 role 计算 scope（委托 `ScopeResolver`） |
| 解析 | `parseToken/validateToken` | 新增 `getScopes(Claims)`；缺失 → 空集（不抛异常） |
| 拦截顺序 | `WebMvcConfig` 先 `RoleInterceptor`，后 `TenantContextInterceptor` | 需在 `RoleInterceptor` **之后**插入 `ScopeInterceptor`（否则角色未校验先判 scope，语义颠倒） |
| fail-closed | 未注解 → 403；`roleLevel=null` → 401 | scope 同样 fail-closed：无法解析 scope 且角色不可用 → 403（不 500） |

### 1.4.4 `FederatedTokenIssuer`（联合登录签发点）

| 维度 | 现状 | 本方案 |
| --- | --- | --- |
| 职责 | 复用 `JwtUtil.generateToken(userId, userName, roleLevel, tenantId)` | 调用签名不变；scope 由 `JwtUtil` 内部解析 |
| 影响 | 联合登录令牌将自动获得 scope | 需回归 AC-23/AC-42（claims 键集合变化） |

### 1.4.5 SAS 端点与 `getEndpointsMatcher()`（机器令牌路径）

| 维度 | 事实 | 含义 |
| --- | --- | --- |
| `/oauth2/token` | 由 SAS filter 处理，**不经 Spring MVC** | `@ControllerAdvice`/`HandlerInterceptor` **无法**拦截 → 审计用 servlet `Filter` |
| `client_credentials` provider | SAS 1.5.x 原生存在 | 无需自研 token 端点（H-4） |
| Bearer 验证 | `@Order(1)` 链用 RS256 JWK 验证 | 机器令牌（RS256）只能访问 `@Order(1)` 链内资源（`/userinfo` 等） |
| `/api/**` | `@Order(2)` permitAll + 自管 HS256 `JwtAuthenticationFilter` | 机器令牌进入 `/api/**` 时 HS256 验签失败 → 无身份 → 401（**天然隔离**） |

---

## 1.5 现状冲突与缺口（需评审）

| # | 缺口 | 证据 | 设计处理 |
| --- | --- | --- | --- |
| G-1 | 两条链都无 `scope` claim（F6） | `JwtUtil.java:30-41`；`SecurityConfig.java:127-140` | CAND-13 增加；旧令牌缺省兜底 |
| G-2 | SAS 是否默认写 `scope` claim **未实测** | SAS 1.5.x `JwtGenerator`（版本随 Boot 3.5.16） | **设计为幂等显式写**：无论 SAS 是否写，customizer 覆盖为收敛后的值（`【待确认】Q-2.1` 实测后简化） |
| G-3 | customizer 对 client principal 静默跳过 | `SecurityConfig.java:130` | CAND-14 增显式分支（不是改条件，是加 `else if`） |
| G-4 | `FederatedAuthController` 的绑定列表只有 `@RequiresRole(2)` | `federated/web/FederatedAuthController.java`（`bindings` 方法） | 加 `@RequiresScope("binding:read")`；角色 2 白名单含该 scope → 旧令牌兜底仍通过 |
| G-5 | 无 `ScopeCatalog`，scope 若允许自由字符串会"爆炸" | 无 | 白名单 + 启动校验（配置里出现未知 scope → 启动失败） |
| G-6 | 角色→scope 映射无存储（v1.0.0 无 role 表） | `RoleLevels` 常量 | 用配置映射（`emis.scope.role-mapping.level-2=...`），不建表（H-1/H-3） |
| G-7 | `/oauth2/token` 失败无审计 | SAS filter 链 | `TokenEndpointAuditFilter`（只读非敏感参数） |
| G-8 | OQ-09（scope 命名与 dsh-java 对齐）未定 | spec §9 OQ-09 | 本设计给出**建议字典 v1** + 版本化约定；标注待对齐 |
| G-9 | OQ-10（机器令牌能否访问 `/api/**`）未定 | spec §9 OQ-10 | 本设计给出**结论：禁止**（§2.2.7），并给理由；不改变 OQ 状态（仍待确认） |

---

## 3.1 增量设计方案（原 CAND 设计 §二）

## 2.1 实现模型

### 2.1.1 上下文视图（scope 与机器身份的两条路径）

```mermaid
flowchart TB
  subgraph CALLER["调用方"]
    B["浏览器（授权码）"]
    SVC["服务/任务（client_credentials）"]
  end
  subgraph APP["emis-backend"]
    AS["SAS /oauth2/authorize|token"]
    RES["ScopeResolver<br/>（角色白名单 ∩ 客户端注册）"]
    CUS["jwtTokenCustomizer<br/>（用户分支 / client 分支）"]
    HS["JwtUtil（HS256）"]
    SI["ScopeInterceptor<br/>（/api/**）"]
    AUD["TokenEndpointAuditFilter<br/>→ emis_auth_audit"]
  end
  R1["资源服务器 A<br/>（JWKS 验签）"]
  R2["资源服务器 B<br/>（introspect）"]
  DB[("oauth2_registered_client<br/>emis_auth_audit")]
  B -->|scope 请求| AS
  AS -->|"⊆ registered? 否则 invalid_scope"| AS
  AS --> CUS
  CUS --> RES
  CUS -->|"RS256 access_token(scope,tenant_id)"| R1
  CUS -->|id_token| B
  HS -->|"HS256 会话令牌(scope)"| SI
  SI -->|"角色 + scope 双判"| SI
  SVC -->|Basic + client_credentials| AS
  AS --> CUS
  CUS -->|"sub=client_id（禁止用户ID）"| R1
  AS --> AUD
  AUD --> DB
  RES --> DB
  R1 --> R2
```

**读法**：R1 是"只验签"的资源服务器（改 scope 无感，但撤销无效）；R2 是"内省"的资源服务器（可感知撤销）。两条链共用**同一 scope 字典**，但**不共用**验签器。

### 2.1.2 组件与依赖规则

| 层 | 单元 | 依赖 | 不允许依赖 |
| --- | --- | --- | --- |
| `scope` | `ScopeCatalog` / `Scopes` | 无 | 任何业务包 |
| `scope` | `ScopeResolver` / `ScopeProperties` | `RoleLevels`、`ScopeCatalog` | `federated`、`audit`、`security` |
| `security` | `ScopeInterceptor` | `scope`、`TenantContext` | `federated` |
| `security` | `TokenEndpointAuditFilter` | `audit`、`ClientIpResolver` | `federated` |
| `config` | `OAuth2ServiceClientProperties` | `scope`（校验用） | `security` |
| `security` | `SecurityConfig`（customizer） | `scope`、`OAuth2ServiceClientProperties` | `audit`（**不在 customizer 写审计**，见 §2.3.4） |

**红线**：`scope` 包**不得**依赖 `security` / `federated` / `user`（否则会形成循环）；`role_level` 的语义仍只由 `RoleInterceptor` 解释，`ScopeResolver` 只做"映射"，不复刻拦截逻辑。

### 2.1.3 授权摘要的签发与校验时序（CAND-13 核心，1 张图覆盖用户与客户端）

```mermaid
sequenceDiagram
  participant C as 客户端
  participant AS as SAS /oauth2/authorize|token
  participant SR as ScopeResolver
  participant TC as jwtTokenCustomizer
  participant RS as 资源服务器
  C->>AS: authorize(scope="openid profile audit:read")
  AS->>AS: 校验 scope ⊆ RegisteredClient.scopes（否则 invalid_scope）
  AS->>SR: resolve(role_level, clientScopes)
  SR-->>AS: allowed = {openid, profile}（角色 2 无 audit:read）
  AS->>TC: 生成令牌
  TC->>TC: scope = requested ∩ allowed（收敛；差异→SCOPE_DOWNGRADED 审计）
  TC-->>RS: access_token(scope="openid profile", tenant_id, sub)
  RS->>RS: @RequiresScope("audit:read") → 40320
  Note over C,RS: 机器令牌路径：sub=client_id、scope ⊆ 注册范围、无 role_level；/api/** 一律 401
```

---

## 2.2 CAND-13：scope 白名单 + 授权摘要

### 2.2.1 scope 命名与层级（OQ-09 的设计建议）

**命名规则（【决定】D-2.1）**：

| 规则 | 内容 |
| --- | --- |
| 形态 | 小写；单词用 `-` 分隔；`<资源>:<动作>` 仅用于**本组件资源**；基础 scope 不带冒号（沿用 OIDC） |
| 正则 | `^[a-z][a-z0-9-]{0,31}(:[a-z][a-z0-9-]{0,15})?$`（总长 ≤ 64） |
| 禁止 | 资源实例 ID（`doc:123:read`）、通配符（`*`、`audit:*`）、大写、空格 |
| 动作词表（封闭） | `read` / `write` / `introspect` / `revoke` / `export`（新增动词须评审并升字典版本） |
| 版本化 | `emis.scope.dictionary-version=v1` 写入文档与 CHANGELOG；**不**写入 JWT（避免每次新增 scope 都改 claim 集合） |
| 下游扩展 | 下游自有 scope（如 `dsh:tool:invoke`）**不得**进入本组件字典；本组件只负责"用户身份→平台 scope"，业务 scope 由客户端注册并在下游解释（§2.2.4） |

**字典 v1（【决定】D-2.2，全部只到"资源类型 + 动作"）**：

| scope | 类别 | 语义 | 谁消费 |
| --- | --- | --- | --- |
| `openid` | OIDC 基础 | 可发起 OIDC 授权、获得 `id_token` | SAS 自身 |
| `profile` | OIDC 基础 | 可读取 `user_name`/`preferred_username` 等资料 claim | 下游 |
| `tenant` | 平台声明 | 令牌携带有效 `tenant_id`，可做租户隔离判定 | 下游 |
| `binding:read` | 资源动作 | 可读取**本人**外部身份绑定列表（`provider`/掩码 subject） | `/api/auth/federated/bindings` |
| `audit:read` | 资源动作 | 可按租户/时间读取审计事件（CAND-15 才启用） | 未来审计查询 |
| `audit:export` | 资源动作（预留） | 可订阅/拉取审计外发（CAND-15 可选外发） | 未来 |
| `token:introspect` | 资源动作（语义标记） | 标识该主体被允许做令牌内省（**不**作为 SAS 端点授权条件） | 下游/运维 |
| `token:revoke` | 资源动作（语义标记） | 同上，撤销 | 下游/运维 |
| `session:read` / `session:revoke` | 资源动作（**预留**，1.3+） | 会话列表/强制登出（CAND-18） | 不实现 |

**不提供的 scope（明确不做）**：`admin`、`user:write`、`role:write`、`resource:*` —— 管理操作由 `role_level=0` 独占，**不得**用 scope 表达（H-5）。

### 2.2.2 角色 → scope 白名单（配置驱动，不建表）

**默认映射（【决定】D-2.3）**：

| 角色 | `role_level` | 默认 scope 集合 |
| --- | --- | --- |
| 主任 | 0 | `openid profile tenant binding:read audit:read audit:export token:introspect token:revoke` |
| 研究员 | 1 | `openid profile tenant binding:read` |
| 访客/体验 | 2 | `openid profile tenant binding:read` |

**配置键（避免 YAML 数字键的引号问题，用 `level-N`）**：

| 键 | 默认值（逗号分隔） |
| --- | --- |
| `emis.scope.role-mapping.level-0` | `openid,profile,tenant,binding:read,audit:read,audit:export,token:introspect,token:revoke` |
| `emis.scope.role-mapping.level-1` | `openid,profile,tenant,binding:read` |
| `emis.scope.role-mapping.level-2` | `openid,profile,tenant,binding:read` |
| `emis.scope.enabled` | `true`（**回滚开关**：`false` → 不写 scope claim、`@RequiresScope` 退化为仅 `@RequiresRole`） |

**启动校验（`ScopeProperties.validate()`，【决定】D-2.4）**：

| 校验 | 失败语义 |
| --- | --- |
| 每个映射值 ∈ `ScopeCatalog` | 启动失败（列未知 scope，禁止自由字符串） |
| `level-0` 必须包含 `tenant` 与 `audit:read`（若启用审计查询） | 启动失败（防止"主任无权查审计"的配置事故） |
| `level-2` **不得**包含 `audit:read`/`audit:export`/`token:*` | 启动失败（防止体验租户被配置提权） |
| `enabled=false` | 跳过以上校验（完全不参与判定） |

**为什么用配置而非表**：v1.0.0 无角色表（`RoleLevels` 是常量），建"角色-权限表"即引入 RBAC 建模（H-1 与 D-03 既有决定）；配置映射是"可枚举、可审阅、不引入运行时策略引擎"的最小形态。

### 2.2.3 授权载体与收敛链路（四道关）

| 关 | 位置 | 行为 | 失败/差异 |
| --- | --- | --- | --- |
| ① 注册上限 | `RegisteredClient.scopes`（种子/运维写入） | 只有登记过的 scope 可被请求 | 未登记 → 无法授予 |
| ② 请求校验 | SAS `/oauth2/authorize` | `requested ⊄ registered` → `invalid_scope`，**不签发任何令牌** | 标准 OAuth2 错误 |
| ③ 角色收敛 | `jwtTokenCustomizer`（用户分支） | `granted = requested ∩ ScopeResolver(roleLevel) ∩ clientScopes` | 差异 → 审计 `SCOPE_DOWNGRADED`（§2.2.8） |
| ④ 读取校验 | `ScopeInterceptor`（`/api/**`） | 有 `scope` claim → 必须包含；无 claim（旧令牌）→ `ScopeResolver(roleLevel)` 兜底 | 不满足 → `40320`（HTTP 403） |

**"用户不可自选"如何成立（【决定】D-2.5）**：
- SAS 的 `requireAuthorizationConsent=false`（现状）→ 用户看不到 scope 勾选，且 SAS 会授予"请求中且已注册"的全部 scope；
- 因此"用户可控"的唯一入口是**客户端**构造的 `scope` 参数；本设计用 ③ 收敛，把客户端"要多了"的部分裁掉（不报错，记审计）。
- **注意**：③ 是"裁剪"不是"拒绝"。若需要"客户端越权即拒绝"，应改成"③ 发现差异 → `invalid_scope` 并中止签发"（更严格但会破坏既有客户端的宽松请求）。**【待确认】Q-2.2**：默认采用"裁剪 + 审计"（可用性优先），评审可改为"拒绝"。

### 2.2.4 资源白名单（哪些端点需要 scope）

| 端点 | 现有保护 | 1.2.0 增量 | 结论与理由 |
| --- | --- | --- | --- |
| `POST /api/auth/login`、`/register` | `@PublicApi` | 无 | 认证入口，无身份可判 |
| `GET /api/auth/me` | `@RequiresRole(2)` | 无 | 读自己资料，角色已足够；加 scope 会增加客户端负担而无收益 |
| `GET/DELETE /api/auth/user/**`、`/count` | `@RequiresRole(0)` | **不加 scope** | 管理操作由角色独占；用 scope 表达会导致"scope 提权 = 管理员"，违背 H-5 |
| `GET /api/auth/federated/bindings` | `@RequiresRole(2)` | `@RequiresScope("binding:read")` | 读"本人绑定"，语义明确；角色 2 白名单已含该 scope → 旧令牌兜底通过 |
| `POST .../bind/authorize`、`DELETE .../bindings/{id}` | `@RequiresRole(2)` | **不加**（写操作仍靠会话身份 + 角色） | 绑定/解绑是高危副作用，scope 不增加安全（同一用户），且会阻断旧客户端 |
| `GET .../providers` | `@RequiresRole(0)` | 无 | 只读布尔，管理面 |
| `/oauth2/introspect`、`/oauth2/revoke` | SAS 客户端认证（Basic） | 无（`token:*` 仅语义标记） | SAS 不按 scope 限制；**文档必须写明**"需客户端认证，不是 scope 授权" |
| 未来 `GET /api/audit/**`（CAND-15） | `@RequiresRole(0)` | `@RequiresScope("audit:read")` | 双条件：角色 + scope（防"主任令牌被下游误用"） |
| `/api/**` + 机器令牌 | — | **禁止** | 见 §2.2.7 |

### 2.2.5 claims 与兼容策略

**（1）claim 形态（【决定】D-2.6）**：

| 链 | claim | 形态 | 示例 |
| --- | --- | --- | --- |
| HS256（`JwtUtil`） | `scope` | 空格分隔字符串（与 OAuth2 一致，非数组） | `"openid profile tenant"` |
| RS256（SAS access_token） | `scope` | 同上（customizer 覆盖为收敛值） | `"openid profile"` |
| RS256（id_token） | `scope` | **不写**（OIDC 规范不使用；`profile` 通过 claim 体现） | — |

**为什么用字符串不用数组**：①与 RFC 8693/OAuth2 `scope` 参数一致；②下游解析简单（`split(" ")`）；③避免"数组 vs 逗号"的多形态。

**（2）旧令牌兼容（【决定】D-2.7，对应 spec CAND-13 验收第 3 条）**：

| 场景 | 行为 |
| --- | --- |
| 1.1.0/1.1.1 签发的 HS256 令牌（无 `scope`） | `JwtAuthenticationFilter` 照常解析（不因缺 claim 失败）；`ScopeInterceptor` 走 `ScopeResolver(roleLevel)` 兜底 |
| 旧令牌访问 `/api/**` 既有端点 | 与 1.0/1.1 完全一致（`@RequiresRole` 判定不变） |
| 旧令牌访问新增 `@RequiresScope` 端点 | 按角色兜底：role 2 含 `binding:read` → 通过；role 2 无 `audit:read` → 403（与"有 scope 的新令牌"结果一致） |
| `roleLevel=null` 且无 scope | 401（沿用 `RoleInterceptor` 语义；`ScopeInterceptor` 不重复判定） |
| 解析异常（`scope` 非字符串/超长） | 视为空集（fail-closed），**不得** 500 |

**"role_level 兜底不回退"的精确含义**：兜底只用于**旧令牌**；新令牌一旦携带 `scope`，就以 `scope` 为准（即使角色更高，也不因为 role 而自动获得未授予的 scope）。这与"scope 不替代角色"不矛盾：**角色决定"能有多少"，scope 决定"这次给了多少"**。

**（3）AC-23 / AC-42 的重述（【决定】D-2.8）**：
1.1.0 的 AC-23/42 要求"claims 键集合一致"。1.2.0 新增 `scope` 后，表述必须改为：**"同一签发器内一致 + 新增 claim 有默认值 + 旧令牌向后兼容"**。具体：
- 本地登录、注册、GitHub、微信四条路径的平台 JWT **均有 `scope`**（同一 `JwtUtil`）；
- 旧令牌无 `scope` 仍可用；
- 不要求"1.1.0 的键集合与 1.2.0 完全相等"。

### 2.2.6 `@RequiresScope` 与 `40320`

| 项 | 设计 |
| --- | --- |
| 注解 | `@RequiresScope(value = {"audit:read"}, all = true)`，`@Target(METHOD)`，`@Retention(RUNTIME)` |
| 判定 | ①`RoleInterceptor` 先执行（未登录 401 / 角色不足 403）；②`ScopeInterceptor` 取 `Claims.scope`（由 `JwtAuthenticationFilter` 解析后放入 `TenantContext` 的新属性或 request attribute）；③有 claim → `containsAll`（`all=true`）；④无 claim → `ScopeResolver(roleLevel)` 兜底 |
| 失败响应 | HTTP 403 + `{"code":40320,"message":"缺少所需的授权范围","data":null}` |
| 为什么新增 `40320` | 下游需要区分"角色不足（403/权限不足）"与"scope 不足（40320）"；不新增会让两者同为 403 无法编程判定。**不影响既有 15 码**（新增码不改旧码语义） |
| `emis.scope.enabled=false` | `ScopeInterceptor` 直接放行（只留 `@RequiresRole`），`JwtUtil` 不写 `scope`（完全回到 1.1.1 行为） |
| `【待确认】Q-2.3` | 是否把 `40320` 纳入 spec §7 错误码表（1.2.0 应新增一行）；本设计建议纳入 |

**`TenantContext` 的扩展（【决定】D-2.9）**：新增 `ThreadLocal<String> CURRENT_SCOPES`（或 `Set<String>`），由 `JwtAuthenticationFilter` 在解析令牌后写入、`clear()` 时清理。**不改** `JwtUtil` 的既有 getter 签名。`【待确认】Q-2.4`：用 `ThreadLocal` 还是 `request.setAttribute`？前者与现有 `TenantContext` 一致（最小改动），后者更"无状态"。默认 `ThreadLocal`（对齐现状）。

### 2.2.7 OQ-10 结论：机器令牌**禁止**访问 `/api/**`

| 维度 | 分析 |
| --- | --- |
| 现状机制 | `/api/**` 在 `@Order(2)` 链 permitAll，由 `JwtAuthenticationFilter` 用 **HS256** 密钥验签；机器令牌是 **RS256** → 验签失败 → 无 `TenantContext` → `@RequiresRole` 返回 401 |
| 若要允许 | 需在 `/api/**` 过滤器增加 RS256 验签（依赖 JWKS/公钥）、把 `scope` 映射为角色、并解决"机器令牌无 `role_level`"的语义空洞 → 等于在一条链上混用两种令牌（违反 H-7、AC-42 的边界） |
| 收益 | 机器令牌能调 `/api/**` 的唯一价值是"调用管理/绑定接口"，而这正是高危及用户语义的操作 |
| 结论 | **默认禁止**；OQ-10 保持开放（如需变更须单独立项，并先改令牌链边界）。机器令牌的消费方是"OIDC 资源服务器/下游服务"，不是本组件的 `/api/**` |
| 验收 | 用机器令牌调 `/api/auth/me` → 401；调 `/userinfo` → 403（无用户主体） |

### 2.2.8 scope 相关审计（复用 1.1.1 的 `emis_auth_audit`）

| 事件 | 触发 | 字段 |
| --- | --- | --- |
| `SCOPE_DOWNGRADED` | ③ 收敛发生差异（`requested ≠ granted`） | `subject_type=user`、`client_id`（来自 `RegisteredClient`）、`user_id`、`tenant_id`、`extra_info=requested=openid profile audit:read; granted=openid profile`（**不含令牌**） |
| `SCOPE_REJECTED` | ② SAS `invalid_scope`（由 `TokenEndpointAuditFilter` 观察 400 + `error=invalid_scope`？**不可读 body**） | 本期**不做**（无法在不读 body 的前提下拿到 error code）；用 400 状态 + `grant_type=authorization_code` 记 `TOKEN_DENIED`（§2.3.4） |

**【决定】D-2.10**：`SCOPE_DOWNGRADED` 的写入点在 `jwtTokenCustomizer`（用户分支）→ 但 §2.1.2 规定 `SecurityConfig` 不得依赖 `audit`。**解决**：由 `ScopeResolver` 返回一个 `ResolveResult(granted, downgraded)`，customizer 只把结果放进**请求作用域**（`RequestContextHolder` 的 request attribute），由 `TokenEndpointAuditFilter` 在响应阶段读取并写审计。这样 customizer 保持"纯计算"，审计集中在 filter。`【待确认】Q-2.5`：该"请求属性中转"是否比"customizer 直接注入 audit"更可接受？默认采用前者（保持依赖方向干净）。

### 2.2.9 CAND-13 验收

| 编号 | Given / When / Then | 方式 |
| --- | --- | --- |
| AC-C13-1 | 客户端只注册 `profile`，授权请求 `scope=admin` | 返回 `invalid_scope`（HTTP 400），**不签发任何令牌** | 接口 |
| AC-C13-2 | 体验用户（`role_level=2`）完成本地登录 | 平台 JWT 的 `scope` ⊆ level-2 白名单，且不含 `audit:read`/`token:*` | 单测 |
| AC-C13-3 | 同一用户经 GitHub / 微信登录 | 平台 JWT 的 `scope` 与本地登录**完全一致**（同一 `ScopeResolver`） | 单测 |
| AC-C13-4 | 1.1.0 签发的旧令牌（无 `scope`）访问 `/api/auth/user/count` | 仍 403（角色 2），**不 500**；访问 `/api/auth/federated/bindings` → 200（兜底含 `binding:read`） | 集成 |
| AC-C13-5 | 主任（role 0）令牌访问未来 `/api/audit/**`（以 mock 端点验证） | 200；体验用户令牌 → 403 + `40320` | 单测 |
| AC-C13-6 | 请求 `scope=openid profile audit:read`，角色 2 | 令牌 `scope="openid profile"`（裁剪），且审计出现 `SCOPE_DOWNGRADED` | 集成 |
| AC-C13-7 | 机器令牌（RS256）调 `/api/auth/me` | 401；调 `/userinfo` → 403（机器令牌无用户主体） | 集成 |

---

## 2.3 CAND-14：服务客户端（机器身份最小形态）

### 2.3.1 与"禁 provider 注册表"红线的区别（必须先讲清）

| 维度 | 禁止的对象（红线） | CAND-14 的做法 |
| --- | --- | --- |
| 本质 | **第三方 IdP 接入**的注册表/SPI/优先级路由（"用哪个外部身份源登录"） | **OAuth2 客户端**（"谁在调用本授权服务器"） |
| 标准 | `provider` 是自造概念，无标准协议 | `RegisteredClient` + `client_credentials` 是 **RFC 6749 §4.4 标准** |
| 存储 | 自建 provider 表 + 配置 + 管理 UI | 复用 SAS 官方 `oauth2_registered_client` 表（1.1.0 已在用） |
| 管理面 | 需要 provider CRUD/排序/启停页面 | **无 CRUD**；种子 + 环境变量 |
| 结论 | 不做 | 做（这是"用标准客户端表达机器身份"，不是"做 IdP 平台"） |

### 2.3.2 注册方式（种子 + 环境变量覆盖，无管理 CRUD）

**配置项（【决定】D-2.11）**：

| 键 | 环境变量 | 默认 | 校验 |
| --- | --- | --- | --- |
| `emis.oauth2.service-client.enabled` | `EMIS_OAUTH2_SERVICE_CLIENT_ENABLED` | `false` | — |
| `emis.oauth2.service-client.client-id` | `EMIS_OAUTH2_SERVICE_CLIENT_ID` | `emis-service` | 启用时非空；不得等于 `emis-introspector` / `test-client` |
| `emis.oauth2.service-client.client-secret` | `EMIS_OAUTH2_SERVICE_CLIENT_SECRET` | 空 | 启用时非空（否则跳过注册 + `WARN`） |
| `emis.oauth2.service-client.tenant-id` | `EMIS_OAUTH2_SERVICE_CLIENT_TENANT_ID` | 空 | 启用时必填且 > 0；不校验租户是否存在（启动期不查库，运行期由下游判定）`【待确认】Q-2.6` |
| `emis.oauth2.service-client.scopes` | `EMIS_OAUTH2_SERVICE_CLIENT_SCOPES` | `tenant` | 启用时非空；每项 ∈ `ScopeCatalog`；**不得**含 `openid`（机器无 OIDC 会话） |
| `emis.oauth2.service-client.token-ttl` | `EMIS_OAUTH2_SERVICE_CLIENT_TOKEN_TTL` | `5m` | `> 15m` → 启动失败（压缩撤销窗口） |
| `emis.oauth2.service-client.grant` | —（不开放） | `client_credentials`（写死） | 不可配置（防止误开授权码） |

**只支持一个种子客户端（【决定】D-2.12）**：多客户端 = 需要管理面/凭据分发，属"服务账号管理平台"（§14.7 不做）。若运维需第二个，**不在本期**；如需临时多客户端，走"删除行 + 重启 + 改配置"，不允许并发多套。

**种子逻辑（`DataInitializer.seedServiceClient`）**：

| 条件 | 行为 |
| --- | --- |
| `enabled=false` | 跳过（`log.info`） |
| `enabled=true` 但 secret 空 | 跳过 + `WARN "service-client 未注册：secret 未注入"`；**不**阻断启动 |
| 已存在同 `client_id` | 跳过 + `INFO`（配置变更需先删行，文档写明） |
| 不存在 | `RegisteredClient.withId(clientId)`；`clientSecret=BCrypt(secret)`；`CLIENT_SECRET_BASIC`；`CLIENT_CREDENTIALS`；`scopes=配置`；`ClientSettings.setting("emis.tenant_id", tenantId)`；`TokenSettings.accessTokenTimeToLive(ttl)`；`save` |

### 2.3.3 claims 与"防冒充用户"

**（1）机器令牌 claims（【决定】D-2.13）**：

| claim | 值 | 说明 |
| --- | --- | --- |
| `sub` | **`client_id`** | **禁止**为用户 ID；这是"机器身份"的唯一标识 |
| `client_id` | `client_id` | 显式，便于下游审计 |
| `tenant_id` | 注册时的 `emis.tenant_id` | 租户绑定；来自 `clientSettings`，**不查库** |
| `scope` | 收敛后的集合（⊆ 注册 scope） | 空格分隔 |
| `grant_type` | `client_credentials` | 下游可据此区分令牌类型 |
| `principal_type` | `client` | 新增标记（【决定】）→ 下游无需靠"缺 role_level"猜测 |
| `role_level` | **不写** | 机器身份无角色；`@RequiresRole` 天然不通过 |
| `user_name` / `preferred_username` | **不写** | 防止被当作人类账号 |
| `iss` / `aud` / `exp` / `iat` / `jti` | SAS 默认 | 不变 |

**（2）"如何防止服务客户端冒充用户"——四重隔离**：

| # | 机制 | 说明 |
| --- | --- | --- |
| ① | `sub = client_id`（且 **`RegisteredClient` 的 `clientId` 与 `emis_user.user_name` 不同命名空间**） | 不会与用户 ID 冲突；下游若按 `sub` 查用户表，查不到（fail-closed） |
| ② | 无 `role_level` / 无 `user_name` | `@RequiresRole` 无法满足（即使绕过链，也 401/403） |
| ③ | 令牌链隔离 | RS256 令牌进 `/api/**` 验签失败 → 401（§2.2.7） |
| ④ | `principal_type=client` + `grant_type` | 下游可硬性拒绝"机器令牌访问用户级接口" |
| ⑤ | `aud` 保持 SAS 默认（令牌受众） | 不接受"机器令牌当用户令牌"的跨受众使用 |

**（3）`tenant_id` 的存储方式（【决定】D-2.14）**：写入 `ClientSettings` 的自定义键 `emis.tenant_id`（JSON 序列化到 `client_settings`），**不新增列、不新建表**。
- 读取：`RegisteredClient client = ...; Long tenantId = ((Number) client.getClientSettings().getSetting("emis.tenant_id")).longValue()`。
- `【待确认】Q-2.7`：SAS 的 `ClientSettings` 是否保留未知键（不做白名单过滤）？1.5.x 的 `ClientSettings.Builder.setting(k,v)` 写入任意键并整体 JSON 化；实施时需用一次"注册后读回"验证。若被丢弃 → 退回"从 `client_id` 约定解析"或"加一列 `client_tenant_id`"（后者需 DDL，列为 Plan B）。

### 2.3.4 审计（复用 1.1.1 的 `emis_auth_audit`）

**设计决定（【决定】D-2.15）**：审计**只在 `TokenEndpointAuditFilter` 写**，不写在 `jwtTokenCustomizer`。

| 事件 | 触发条件 | 字段（全部非敏感） |
| --- | --- | --- |
| `CLIENT_TOKEN_ISSUED` | `/oauth2/token` 响应 200 且 `grant_type=client_credentials` | `subject_type=client`、`client_id`、`tenant_id`（从请求属性/`ClientSettings`）、`client_ip`、`extra_info=grant_type=client_credentials; scope=<请求 scope>` |
| `CLIENT_TOKEN_DENIED` | `/oauth2/token` 响应 ≥400（含 `invalid_client`/`unauthorized_client`/`invalid_scope`） | `subject_type=client`（若能从 Basic 头解析 `client_id`，否则 NULL）、`client_id`、`client_ip`、`extra_info=http_status=<code>; grant_type=<g>` |
| `CLIENT_TOKEN_REVOKED` | `/oauth2/revoke` 响应 200 | `subject_type=client`、`client_id`、`client_ip`、`extra_info=grant_type=revoke` |

**为什么用 Filter 而不是 EventListener**：SAS 不发布"令牌签发/吊销"应用事件；`OAuth2TokenCustomizer` 只在"即将签发"时可用，**捕获不到失败**。Filter 是唯一能同时观察"成功/失败/吊销"且不改 SAS 的位置。

**Filter 的安全约束（必须写进代码注释）**：

| 约束 | 做法 |
| --- | --- |
| 不读 body | 只取 `request.getParameter("grant_type")` / `client_id`；Spring/Tomcat 已解析 form 参数，重复读参数**不消耗流**（`【待确认】Q-2.8`：需实测 `Content-Type: application/x-www-form-urlencoded` 下读取参数不破坏 SAS 解析） |
| 优先 Basic 头 | `Authorization: Basic base64(client_id:secret)` → 只 Base64 解出 `client_id` 前半段，**丢弃后半段（secret）**，不落变量名 |
| 不记 token | 不读 `token` 参数、不读响应 body |
| 超限保护 | `extra_info` ≤ 1000 字符（1.1.1 的 `AuthAuditEvent` 已截断） |
| 失败降级 | 审计异常不影响 SAS 响应（`try/catch` + `WARN`） |

**"不产生 `emis_user` 记录"**：`client_credentials` 流程不经过 `UserService`/`EmisUserDetailsService`，天然成立；验收断言 `SELECT COUNT(*) FROM emis_user` 前后不变。

### 2.3.5 吊销与"已签发 access token 的失效边界"

| 动作 | 效果 | 边界 |
| --- | --- | --- |
| `POST /oauth2/revoke`（客户端认证） | SAS 删除/失效该令牌在 `oauth2_authorization` 的记录 | 只对 **introspect** 生效；**JWKS 离线验签的资源服务器不受影响**（JWT 自包含） |
| 停用客户端（删除 `oauth2_registered_client` 行） | 新认证 → `invalid_client`；**不再签发**新令牌 | 已签发令牌仍在 `exp` 前有效（除非 introspect） |
| TTL = 5 分钟（【决定】D-2.16） | 把"撤销窗口"压到 ≤5 分钟 | `>15m` 启动失败；如需更长须评审（与安全权衡） |
| 平台 HS256 令牌 | **完全不受** revoke 影响 | 无状态（CAND-06 不做）；必须等 `exp` 或轮换 secret |
| 文档必须写明 | "revoke ≠ 即时失效" | 资源服务器若要求强一致撤销，**必须**调 introspect（每请求或短缓存） |

### 2.3.6 CAND-14 验收

| 编号 | Given / When / Then | 方式 |
| --- | --- | --- |
| AC-C14-1 | 客户端已注册 `client_credentials` + `tenant_id=T` + scope `S`，调用 `/oauth2/token` | 200 + RS256 `access_token`；claims 含 `client_id=T`、`tenant_id=T`、`scope`、`grant_type=client_credentials`、`principal_type=client`；**不含** `role_level`/`user_name` | 集成 |
| AC-C14-2 | 未注册 `client_credentials` 的客户端（如 `test-client`）调用 | `unauthorized_client`，不签发 | 集成 |
| AC-C14-3 | 用 JWKS 验签机器令牌 | 验签通过；`kid` 与 1.1.1 的稳定值一致 | 集成 |
| AC-C14-4 | 请求 `scope` 超出注册范围 | `invalid_scope`（400）或按 §2.2.3 裁剪（取决于 Q-2.2 的最终取向；**默认裁剪**并在审计留痕） | 接口 |
| AC-C14-5 | 停用客户端（删除行）后再次请求 | `invalid_client`；`emis_auth_audit` 出现 `CLIENT_TOKEN_DENIED` | 集成 |
| AC-C14-6 | revoke 后 introspect | `active=false`；**同时**验证 `emis_user` 行数不变 | 集成 |
| AC-C14-7 | 机器令牌调 `/api/auth/me` | 401；`/userinfo` → 403（无用户主体） | 集成 |
| AC-C14-8 | 关闭开关（`enabled=false`） | 无该客户端；启动成功；日志无 secret | 集成 |

---

## 2.4 CAND-15..22 边界（只给目标 / 最小形态 / 依赖 / 风险 / 版本）

### 2.4.1 CAND-15 统一审计（只读查询 + 可选外发）— P1，1.2.x

- **目标**：把 `emis_federated_audit`（27 事件）与 `emis_auth_audit`（本地 + 客户端事件）放进**一个按租户/时间/事件类型检索**的只读视图。
- **最小形态**：只读查询端点（`role_level=0` + `audit:read`），查询层用"两表 UNION ALL 的 Mapper"或数据库视图（`v_emis_audit`），**不迁数据**；外发仅"可选 webhook（签名 + 重试 + 幂等）"，默认关闭。
- **依赖**：PATCH-06（表存在）+ CAND-13（`audit:read` scope）+ 1.1.1 的 `ClientIpResolver`。
- **风险**：两表语义漂移（需统一字段契约）；审计增长与保留期（OQ-04）；webhook 重放/伪造。
- **版本**：1.2.1（在 CAND-13/14 之后）。

### 2.4.2 CAND-16 委托链（RFC 8693，默认关闭）— P1 条件触发

- **目标**：Agent 以用户身份换取**收窄**令牌访问下游，形成可审计 on-behalf-of 链。
- **最小形态**：启用 SAS 原生 `TOKEN_EXCHANGE` grant；`subject_token` 只接受 SAS 存储令牌（**不含** HS256 平台 JWT）；scope 只能收窄；每跳写 `DELEGATION` 审计。
- **依赖**：CAND-13（scope 收窄语义）+ CAND-14（客户端身份）+ PATCH-13（introspect 验证 subject 有效）。
- **风险**：权限放大（必须强制 `scope ⊆ 原 scope`）；令牌链过深（限制跳数）；下游不支持则零价值。
- **版本**：1.2.x（仅在"下游明确提出 on-behalf-of"时启动；默认关闭）。

### 2.4.3 CAND-17 MFA / TOTP — P1，1.2.x

- **目标**：为本地密码登录增加第二因子，降低密码泄露接管风险。
- **最小形态**：TOTP（RFC 6238）+ 一次性恢复码；按角色/账号强制；开启/关闭/重置 + 失败限流。
- **依赖**：PATCH-06（登录审计）+ 既有登录限流；**前置决策**：TOTP secret 属"需解密的凭据"，与"密钥零入库"冲突，必须先定义加密与来源（否则不得开工）。
- **风险**：secret 存储例外；恢复码重放；时钟漂移；对联合登录是否强制需单独决策。
- **版本**：1.2.x（在 CAND-13/14 之后；优先级低于 scope 与服务客户端）。

### 2.4.4 CAND-18 浏览器会话治理 — P1，1.2.x

- **目标**：暴露"我的会话"并支持"登出全部/主任终止本租户用户会话"。
- **最小形态**：只读会话列表（创建时间/最近活动/UA 摘要）+ 终止；操作审计。
- **依赖**：**CAND-19**（多实例下 `SessionRegistry` 必须共享，否则只对一个实例生效）+ PATCH-11（登出语义文档）。
- **风险**：SAS 内置注册表为内存实现、重启即丢（需文档声明）；误伤共享账号；**平台 HS256 JWT 仍不可即时失效**（不宣称）。
- **版本**：1.2.x（必须与 CAND-19 同批）。

### 2.4.5 CAND-19 多实例一致性 — P2，1.2.x

- **目标**：水平扩展/滚动发布时 state、已用授权码、限流窗口不失效、不重放。
- **最小形态**：三者做成**可替换存储接口**（默认进程内，配置后外置）；存储不可用 → **fail-closed**（不得跳过 state 校验）。
- **依赖**：无（但与 CAND-18 强绑定）；部署侧提供共享存储。
- **风险**：新增运维组件与网络依赖；配置错误导致"看似启用实际未启用"（需启动校验 + 健康检查，见 CAND-21）。
- **版本**：1.2.x（扩缩容前必做）。

### 2.4.6 CAND-20 JWKS 轮换 — P2，1.2.x

- **目标**：不中断下游验签地轮换 RS256 签名密钥。
- **最小形态**：多 `kid` 并存（新钥签发、旧公钥保留窗口）；`/oauth2/jwks` 同时发布新旧；轮换动作可回滚 + 审计。
- **依赖**：**PATCH-03**（持久化 + 稳定 `kid` 已提供单钥基线）；密钥保管在部署侧（不做 KMS/Vault）。
- **风险**：下游 JWKS 缓存 TTL 与保留窗口不匹配；轮换失误 → 全量令牌失效（需演练与回滚）。
- **版本**：1.2.x（1.1.1 只保证"不随机"，不含轮换）。

### 2.4.7 CAND-21 只读运维可观测 — P2，1.2.x

- **目标**：运维可判断"服务可用、登录异常、审计在写"，不引监控平台。
- **最小形态**：健康检查（DB + 必要配置是否存在，**不泄露连接串**）+ 最小指标（登录成功/失败、开户量、审计写失败、限流触发）+ 审计写失败可见信号。
- **依赖**：**可能新增官方 actuator/micrometer 依赖** → 与"零新增依赖"红线冲突，须**单独立项评审**；若否决，改用"只读自定义端点 + 进程内计数器"。
- **风险**：指标基数与敏感标签（禁止 `user_id`/`subject`/`tenant_name`）；健康检查被外部滥用（需只读 + 限流）。
- **版本**：1.2.x（进预生产前）。

### 2.4.8 CAND-22 集成说明文档 — P2，1.2.x

- **目标**：让外部平台**按事实**接入（OIDC、JWKS、introspect/revoke、scope、审计边界）。
- **最小形态**：一份"接入说明"，每个端点/claim/限制都与实现一致；未实现能力**不以"支持"表述**。
- **依赖**：CAND-13（scope 字典）+ CAND-14（机器身份）+ PATCH-13（introspect 客户端）；**必须在能力落地后写**，否则文档先于能力。
- **风险**：对外承诺风险；随版本失效（需版本化与变更记录）；与 README/AGENTS 重复（需单一事实来源）。
- **版本**：1.2.x（紧随 CAND-13/14，不早于）。

---

## 2.5 接口、配置与数据模型

### 2.5.1 接口变更总览

| 接口 | 变更 | 稳定性 |
| --- | --- | --- |
| `GET /oauth2/authorize` | 行为增强：`scope` 超注册 → `invalid_scope`（SAS 原生，1.2.0 起"角色收敛"在签发期生效） | 稳定（标准错误） |
| `POST /oauth2/token`（`client_credentials`） | **新增可用性**（种子客户端）；claims 增加 | 稳定（标准 grant） |
| `POST /oauth2/token`（授权码） | access_token 新增 `scope` claim（收敛后） | 稳定 |
| `POST /api/auth/login` / `/register` | 返回的 HS256 令牌新增 `scope` claim | 稳定（向后兼容） |
| `GET /api/auth/federated/bindings` | 新增 `@RequiresScope("binding:read")`；旧令牌兜底通过 | 稳定 |
| `GET /api/auth/me`、`/api/auth/user/**` | **不变** | 稳定 |
| 未来 `GET /api/audit/**`（CAND-15） | `@RequiresRole(0)` + `@RequiresScope("audit:read")` | 1.2.1 |
| `POST /oauth2/revoke` | 行为不变；新增审计 | 稳定 |

**错误码**：新增 `40320 SCOPE_INSUFFICIENT`（HTTP 403，`缺少所需的授权范围`）；其余 15 码语义不变。**【待确认】Q-2.3** 是否纳入 spec §7。

### 2.5.2 配置项清单（1.2.0 新增 12 项）

| 属性 | 环境变量 | 默认 | 失败语义 | 追溯 |
| --- | --- | --- | --- | --- |
| `emis.scope.enabled` | `EMIS_SCOPE_ENABLED` | `true` | `false` → 完全回到 1.1.1 行为（回滚开关） | CAND-13 |
| `emis.scope.role-mapping.level-0` | `EMIS_SCOPE_ROLE_MAPPING_LEVEL_0` | 见 §2.2.2 | 含未知 scope → 启动失败 | CAND-13 |
| `emis.scope.role-mapping.level-1` | `EMIS_SCOPE_ROLE_MAPPING_LEVEL_1` | 见 §2.2.2 | 同上 | CAND-13 |
| `emis.scope.role-mapping.level-2` | `EMIS_SCOPE_ROLE_MAPPING_LEVEL_2` | 见 §2.2.2 | 含 `audit:*`/`token:*` → 启动失败 | CAND-13 |
| `emis.oauth2.service-client.enabled` | `EMIS_OAUTH2_SERVICE_CLIENT_ENABLED` | `false` | — | CAND-14 |
| `emis.oauth2.service-client.client-id` | `EMIS_OAUTH2_SERVICE_CLIENT_ID` | `emis-service` | 启用时为空 → 跳过 + WARN | CAND-14 |
| `emis.oauth2.service-client.client-secret` | `EMIS_OAUTH2_SERVICE_CLIENT_SECRET` | 空 | 空 → 跳过 + WARN | CAND-14 |
| `emis.oauth2.service-client.tenant-id` | `EMIS_OAUTH2_SERVICE_CLIENT_TENANT_ID` | 空 | 启用时为空 → 启动失败 | CAND-14 |
| `emis.oauth2.service-client.scopes` | `EMIS_OAUTH2_SERVICE_CLIENT_SCOPES` | `tenant` | 含 `openid` 或未知 scope → 启动失败 | CAND-13/14 |
| `emis.oauth2.service-client.token-ttl` | `EMIS_OAUTH2_SERVICE_CLIENT_TOKEN_TTL` | `5m` | `>15m` → 启动失败 | CAND-14 |
| `emis.scope.audit-downgrade-enabled` | `EMIS_SCOPE_AUDIT_DOWNGRADE_ENABLED` | `true` | `false` → 收敛不写审计（仅日志） | CAND-13 |
| `emis.scope.dictionary-version` | `EMIS_SCOPE_DICTIONARY_VERSION` | `v1` | 仅用于日志/文档标注（不写入 JWT） | OQ-09 |

**仓库 yml 约束**：`client-secret` 只写 `${EMIS_OAUTH2_SERVICE_CLIENT_SECRET:}`；**不存在**任何默认 secret。

### 2.5.3 数据模型

| 项 | 设计 |
| --- | --- |
| 新增表 | **0 张** |
| 复用表 | `oauth2_registered_client`（客户端 + scope + `client_settings.emis.tenant_id`）、`emis_auth_audit`（1.1.1） |
| 新增列 | **0 列**（`subject_type`/`client_id` 由 1.1.1 预留） |
| 领域对象 | `ScopeSet`（值对象：规范化集合 + 并/交/差）；`ResolveResult`（granted + downgraded）；**不建 scope 实体表** |
| 生命周期 | scope 是"令牌属性"，随令牌过期消失；无独立生命周期、无状态机 |
| 兼容 | 旧令牌无 `scope`；旧客户端注册无额外 scope → 收敛为角色白名单 ∩ 已注册（可能为空 → 仅 `openid` 若已注册） |

**说明**：CAND-13/14 刻意**不加表**——scope 是签发期计算产物，落表会形成"第二套权限真相"，与"`role_level` + 客户端注册是唯一来源"冲突。

---

## 2.6 实施批次、关键路径与风险

### 2.6.1 批次（6 批）

| 批次 | 内容 | 可验收的最小闭环 | 依赖 |
| --- | --- | --- | --- |
| **C0 字典与解析器** | `ScopeCatalog`、`Scopes`、`ScopeProperties`、`ScopeResolver` + 启动校验 + 单测 | 单测：映射/交集/未知 scope 拒绝/level-2 提权拒绝 | 1.1.1 PB0 |
| **C1 平台令牌 scope** | `TenantContext` 加 scopes、`JwtAuthenticationFilter` 写 scopes、`JwtUtil` 加 scope claim + `getScopes`、`Scopes` 工具 | 本地/注册/联合登录令牌均含 `scope`；旧令牌可解析（单测） | C0 |
| **C2 OIDC 收敛** | `SecurityConfig.jwtTokenCustomizer` 用户分支 + `ScopeResolver` 收敛 + 请求属性中转 | `invalid_scope`（超注册）；体验用户令牌无 `audit:read`（集成） | C0 |
| **C3 读取校验** | `@RequiresScope`、`ScopeInterceptor`、`40320`、`bindings` 加注解 | 旧令牌兜底通过；体验用户访问 mock 审计端点 40320（单测） | C1 |
| **C4 服务客户端** | `OAuth2ServiceClientProperties`、`seedServiceClient`、customizer client 分支、`TokenEndpointAuditFilter` | `client_credentials` 换 RS256 + claims 正确 + 审计落库 + 停用拒绝（集成） | C0（scope 字典）、1.1.1 PATCH-06 |
| **C5 文档与验收** | CAND-22 的"事实说明"初版（OIDC/scope/机器身份/introspect 边界）+ CHANGELOG + 验收报告 | 文档与实现逐条对照 | C1–C4 |

### 2.6.2 关键路径

```
C0（字典/解析器）
 ├─→ C1（平台链 scope）→ C3（注解/拦截器）──┐
 ├─→ C2（OIDC 收敛）──────────────────────┤
 └─→ C4（服务客户端 + 审计）──────────────┴─→ C5（文档/验收）
```
**关键节点**：`ScopeResolver` 是 C1/C2/C4 的共同前置；`RoleInterceptor` 与 `ScopeInterceptor` 的**顺序**是唯一"不可交换"的实现细节（否则 401/403 语义错乱）。

### 2.6.3 风险与缓解

| # | 风险 | 影响 | 缓解 |
| --- | --- | --- | --- |
| R-2.1 | 把 scope 当"权限真相"，下游绕过 `role_level` | 高/高 | 文档强约束"scope 是增量"；管理端点**不加 scope**（仍只 `role_level=0`）；`40320` 不返回角色信息 |
| R-2.2 | scope 爆炸（自由字符串/下游塞业务 scope） | 高/中 | `ScopeCatalog` 白名单 + 启动校验；下游业务 scope 不入本字典（§2.2.1） |
| R-2.3 | SAS 默认已写 `scope`，customizer 覆盖导致"预期外裁剪" | 中/中 | 幂等覆盖 + 审计 `SCOPE_DOWNGRADED`；实测后再决定是否保留 SAS 值（Q-2.1） |
| R-2.4 | 旧客户端拿不到 `binding:read`（角色映射配置漏项） | 中/中 | 默认 level-2 含 `binding:read`；启动校验 level-0 必含 `tenant` |
| R-2.5 | `ClientSettings` 自定义键被 SAS 丢弃 → `tenant_id` 为空 | 中/高 | 注册后读回断言（AC-C14-1 覆盖）；Plan B：加列（需 DDL） |
| R-2.6 | customizer client 分支读 DB → 签发变慢/失败 | 低/中 | 只用已加载的 `RegisteredClient`（`context.getRegisteredClient()`），禁止 DB 查询 |
| R-2.7 | `TokenEndpointAuditFilter` 读 form 参数破坏 SAS 解析 | 中/高 | 优先 Basic 头；**不读 body**；集成测试覆盖 form 与非 form 两种 |
| R-2.8 | 机器令牌被当用户令牌使用 | 中/高 | `sub=client_id` + 无 `role_level` + `principal_type` + 两链隔离（五重） |
| R-2.9 | revoke 被误认为"即时失效" | 高/中 | 文档 + AC-C14-6（必须 introspect 才 inactive）；TTL 5 分钟 |
| R-2.10 | scope 收敛导致下游能力突然变少（上线事故） | 中/高 | 灰度：先 `emis.scope.enabled=false` 上线（不写 scope），再开 `true`；`SCOPE_DOWNGRADED` 审计观察 1 周 |
| R-2.11 | 服务客户端 secret 泄露 | 中/高 | 默认关闭；Basic over TLS；轮换 = 删行 + 重启；`>15m` TTL 禁止 |

### 2.6.4 回滚

| 能力 | 回滚开关/步骤 | 残留 |
| --- | --- | --- |
| CAND-13 全部 | `EMIS_SCOPE_ENABLED=false` → 不写 `scope`、`ScopeInterceptor` 放行（只留 `@RequiresRole`）；**令牌立即回到 1.1.1 形态** | `SCOPE_DOWNGRADED` 审计可留 |
| CAND-13 收敛策略 | 改配置（role-mapping）→ 重启；scope 是签发期属性，旧令牌不受影响（等过期） | 无 |
| CAND-14 | `EMIS_OAUTH2_SERVICE_CLIENT_ENABLED=false` + 删除 `oauth2_registered_client` 行；旧机器令牌仍有效至 exp（≤5m） | 审计事件可留 |
| 机器令牌审计 | `emis.auth-audit.enabled=false`（1.1.1 开关） | 无 |

---

## 2.7 设计决定与待确认

### 2.7.1 设计决定（【决定】）

| # | 决定 | 理由 | 可回退性 |
| --- | --- | --- | --- |
| D-2.1 | scope 命名正则 + 封闭动词表 + 版本化 | 防爆炸、可枚举、可对齐下游 | 高 |
| D-2.2 | 字典 v1 = 9 个（含 2 个预留）+ 2 个 OIDC 基础 | 只到"资源类型 + 动作"（H-1） | 中（升版本） |
| D-2.3 | 角色映射用配置（`level-N`），不建表 | 无角色表；避免引入 RBAC 建模 | 高 |
| D-2.4 | level-2 不得含 `audit:*`/`token:*`（启动失败） | 防"体验租户被配置提权" | 高 |
| D-2.5 | "裁剪 + 审计"而非"越权即拒绝" | 兼容既有客户端宽松请求；差异可观测 | 高（改一行策略） |
| D-2.6 | `scope` 用空格分隔字符串（两条链一致） | 与 OAuth2 一致、解析简单 | 中（改格式需双读） |
| D-2.7 | 旧令牌按 `role_level` 兜底，新令牌以 `scope` 为准 | 满足 CAND-13 验收第 3 条；不回退权限 | 高 |
| D-2.8 | AC-23/42 重述为"同签发器一致 + 默认值 + 向后兼容" | 新增 claim 不可避免 | — |
| D-2.9 | `TenantContext` 增 `CURRENT_SCOPES`（ThreadLocal） | 与现有上下文一致；最小改动 | 中 |
| D-2.10 | `SCOPE_DOWNGRADED` 由 filter 统一写（customizer 只计算） | 保持依赖方向（security 不依赖 audit） | 中 |
| D-2.11 | 服务客户端 = 单一种子 + env，grant 写死 | 不做管理面（H-3） | 高 |
| D-2.12 | 只支持 1 个服务客户端 | 多客户端需凭据分发/管理，属平台化 | 中（后续加） |
| D-2.13 | 机器令牌 claims：`sub=client_id`、`principal_type=client`、无 `role_level` | 五重防冒充 | 中 |
| D-2.14 | `tenant_id` 存 `ClientSettings` 自定义键 | 零 DDL | 中（Plan B 加列） |
| D-2.15 | 令牌端点审计用 Servlet Filter，不读 body | SAS 端点不经 MVC；唯一能观察失败的位置 | 高 |
| D-2.16 | 机器令牌 TTL 5 分钟（>15m 启动失败） | 压缩撤销窗口（revoke 非即时） | 高（配置） |
| D-2.17 | 机器令牌禁止访问 `/api/**` | 两链隔离（H-7）；允许则需跨链验签，破坏边界 | 高（需新立项） |

### 2.7.2 待确认（【待确认】）

| # | 问题 | 默认取向 | 影响面 |
| --- | --- | --- | --- |
| Q-2.1 | SAS 1.5.x 是否已默认写 `scope` claim | 视为"可能已写"，customizer 幂等覆盖 | 是否可删覆盖逻辑 |
| Q-2.2 | 越权 scope 是"裁剪"还是"拒绝（invalid_scope）" | 裁剪 + 审计 | 客户端行为、验收措辞 |
| Q-2.3 | 是否新增 `40320` 到 spec §7 错误码表 | 新增（1.2.0 契约增量） | 下游编程判定 |
| Q-2.4 | `scope` 上下文用 `ThreadLocal` 还是 `request.setAttribute` | `ThreadLocal`（对齐现状） | 实现细节 |
| Q-2.5 | `SCOPE_DOWNGRADED` 用"请求属性中转 + filter 写" | 采用 | 依赖方向 |
| Q-2.6 | 服务客户端 `tenant-id` 是否校验租户存在/启用 | 不校验（运行期由下游判定） | 启动期 DB 依赖 |
| Q-2.7 | `ClientSettings` 是否保留未知键 | 视为保留；注册后读回验证 | `tenant_id` 是否为空 |
| Q-2.8 | `TokenEndpointAuditFilter` 读 form 参数是否影响 SAS 解析 | 视为不影响（实测验证） | 审计准确性 |
| Q-2.9 | 是否给 `test-client` 注册 `binding:read` 等平台 scope | 建议加（否则授权码客户端拿不到 scope，仅 `openid/profile`） | 既有客户端体验 |
| Q-2.10 | OQ-09 的最终字典是否包含 `tenant`（非标准 OIDC） | 建议保留（本组件核心语义） | 下游对齐 |

### 2.7.3 观察项（登记，本期不做）

| # | 项 | 说明 |
| --- | --- | --- |
| N-2.1 | `ScopeResolver` 的角色映射与未来"角色表"（若 1.3+ 引入 RBAC） | 届时迁移为表驱动，配置保留为覆盖 |
| N-2.2 | 下游业务 scope（`dsh:*`） | 由下游资源服务器自行解释；本组件只做"透传登记"（不在字典校验） |
| N-2.3 | 机器令牌的"角色继承" | 明确不做（§14.7）；如需另立候选 |
| N-2.4 | scope 变更的"令牌重签"通知 | 无状态令牌不支持推送；下游按 `exp` 自然更新 |

---

## 附录 A：1.2.0 交付自检清单

| # | 检查项 | 通过条件 |
| --- | --- | --- |
| 1 | 新增依赖 | `pom.xml` 无变化（零新增） |
| 2 | 新增表/列 | 0（复用 1.1.1 的 `emis_auth_audit` 预留列） |
| 3 | scope 字典 | 所有 scope 字面量只出现在 `ScopeCatalog`（`grep` 唯一来源） |
| 4 | 拦截器顺序 | `RoleInterceptor` → `ScopeInterceptor` → `TenantContextInterceptor` |
| 5 | 旧令牌 | 无 `scope` 的 1.1.0 令牌访问既有 `/api/**` 行为不变（集成测试） |
| 6 | 机器令牌 | `sub=client_id`；无 `role_level`；`/api/**` → 401 |
| 7 | 审计 | `CLIENT_TOKEN_ISSUED`/`DENIED`/`REVOKED` 落 `emis_auth_audit`；无 secret/token |
| 8 | 撤销边界 | revoke 后 introspect=`false`；JWKS 验签仍通过（文档 + 测试声明） |
| 9 | 回滚 | `EMIS_SCOPE_ENABLED=false` + `EMIS_OAUTH2_SERVICE_CLIENT_ENABLED=false` 后行为等同 1.1.1 |
| 10 | 文档 | CAND-22 初版：端点/claim/限制与实现逐条一致；无"未实现能力"表述 |

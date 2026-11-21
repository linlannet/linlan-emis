# linlan-emis (BuddyOne) v1.1.1 需求规格 —— 安全基线补丁 + scope 白名单 + 服务客户端

> 版本：`v1.1.1`（2026-11-19）｜ 基线：`v1.1.0`（R4 定位 + R5 预登记）
> **本版本范围 = 13 条补丁（PATCH-01..13）+ 2 条功能（CAND-13 / CAND-14）**。原规划的 `v1.2.0` 已**整体并入 1.1.1**，不再单独建版本目录、不再单独调整 pom。
> **版本策略（用户 2026-11-19 决定）**：后续如需新增版本（1.1.2 / 1.2.x / 2.x），必须由用户确认后再创建 `docs/<version>/` 并同步 `pom.xml`；本规格不含任何未获批准的版本承诺。
>
> **文档定位**：本文件是 v1.1.1 四件套中的需求规格（What + 验收），不含实现方案。实现见同目录 `design.md`（含原 1.2.0 设计并入的"第三部分"），任务拆分见 `tasks.md`，交付记录见 `release-v1.1.1-development-notes.md`。
>
> **与 1.1.0 的关系**：1.1.0 的定位、联合登录、15 个业务码、27 类审计事件**全部保持不变**；1.1.1 只做补丁与两个 P0 增量，不重写既有实现语义。1.1.0 的 R5 增量（本规格的前身）已迁移到此文件，`docs/1.1.0/spec.md` 保留追溯入口。

---

## 1. 定位与范围

### 1.1 产品定位（继承 1.1.0 R4，不变）

linlan-emis（BuddyOne）是**多租户 + 多角色语义的本地扩展型 IAM 中台**：本地账号、租户隔离、`role_level` 为主干，GitHub App 与微信扫码为两条按需选用的联合登录入口。**不是**全量 IdP/SSO 平台。

### 1.2 本版本范围（15 项，全部必做）

| 类别 | 编号 | 一句话 |
| --- | --- | --- |
| 补丁 | PATCH-01 | 移除仓库内明文数据库口令，生产数据源仅环境变量注入 |
| 补丁 | PATCH-02 | 生产 JWT secret 必须环境注入且 ≥32 字节；移除可用的默认密钥 |
| 补丁 | PATCH-03 | OIDC JWKS 持久化（单文件 PKCS#8 PEM）并生成稳定 `kid`，重启不失效 |
| 补丁 | PATCH-04 | `/api/auth/register` 增加与登录同级的限流 |
| 补丁 | PATCH-05 | 默认不信任 `X-Forwarded-For`；统一 IP 取值实现 |
| 补丁 | PATCH-06 | 本地登录/注册/注销补审计（独立 `emis_auth_audit`，与联合审计语义分离） |
| 补丁 | PATCH-07 | 1.1.0 文档计数修正为"106 编号 / 104 实际交付"（已随 R5 修正，复核） |
| 补丁 | PATCH-08 | `CHANGELOG.md` 演进分期与 v1.1.0 实际能力对齐，新增 v1.1.1 分节 |
| 补丁 | PATCH-09 | `docs/1.0.0/01-architecture.md` 增加 v1.1.0 R4 注记，不改历史语义 |
| 补丁 | PATCH-10 | `docs/1.1.0/spec.md` §6.1 补 `tenant_id` 快照列与头像 255/512 说明 |
| 补丁 | PATCH-11 | 文档化两条登出路径（`/logout`、`/connect/logout`）与 JWT 无状态边界 |
| 补丁 | PATCH-12 | 修复 1.1.0 验收表 AC-43/AC-44 断行（已随 R5 修正，复核） |
| 补丁 | PATCH-13 | 提供最小 introspect/revoke 客户端，并写明"仅对 SAS 令牌有效" |
| 功能 | CAND-13 | scope 白名单 + 授权摘要 claim；`role_level` 保留兜底；不做 ABAC/ReBAC |
| 功能 | CAND-14 | 服务客户端（SAS 原生 `client_credentials` + tenant/scope + 审计 + 吊销）；不做 Workload Identity |

### 1.3 明确不做（本版本与后续候选的边界）

- **归 `dsh-java`**：钉钉/飞书/企业微信/Google/任意 OIDC/SAML/CAS 接入、SCIM 2.0、LDAP/AD、部门组织树。
- **归平台/产品层**：管理控制台、工具级审批 PDP、配额与成本 claims、知识库/RAG/Skill 执行。
- **不做**：ABAC/ReBAC/策略引擎、Workload Identity（mTLS/DPoP/SPIFFE/attestation）、服务账号自助门户、OIDC back-channel logout、HS256 平台 JWT 黑名单、provider 注册表/SPI/优先级路由。
- **归部署侧**：MySQL 主从/集群编排、KMS/Vault 集成（1.1.1 只做文件级 PEM 加载）。
- **不做"做一半"**：SCIM、组织树、控制台、高可用、KMS 均不进入本版本，也不做极小验证。

### 1.4 与 dsh-java 的分工（不变）

本平台负责：本地账号、租户/角色、两条联合登录、scope 与服务客户端（标准 OAuth2）。`dsh-java` 负责：其他 IdP 接入、Agent 平台侧的工具/知识/配额/审批与运维可视化。双方通过 OIDC/JWKS、introspect、scope claim 对接。

---

## 2. 术语

| 术语 | 含义 |
| --- | --- |
| 补丁（PATCH） | 不改变产品能力、以安全/一致性/文档为主的修复项 |
| 功能增量（CAND） | 本版本新增的能力项；原 1.2.0 的 P0 已整体并入 |
| scope | OAuth2 授权范围字符串；本版本只做"资源类型 + 动作"的封闭字典 |
| 授权摘要 | 令牌中的 `scope` claim，表示该令牌被裁剪后的实际授权范围 |
| 服务客户端 | 使用 `client_credentials` 获取机器令牌的 OAuth2 客户端（非用户） |
| 机器令牌 | 服务客户端换取的 RS256 access token，`sub=client_id`，禁止访问 `/api/**` |
| 稳定 kid | 由 JWKS 公钥指纹推导的 Key ID，重启/多实例保持一致 |

---

## 3. 需求总览

| 域 | 编号 | 条数 |
| --- | --- | --- |
| 安全基线补丁 | PATCH-01..13 | 13 |
| 授权摘要 | CAND-13 | 1（需求条目展开为 8 条 EARS） |
| 服务客户端 | CAND-14 | 1（需求条目展开为 9 条 EARS） |
| **合计** | — | **15 个需求编号 / 51 条 EARS（补丁 34 + scope 8 + 服务客户端 9）/ 51 条验收** |

---

## 4. 补丁需求（EARS）

### 4.1 PATCH-01 明文数据库口令

- **P01-R1**：当运行非 `standalone` profile 时，系统**必须**仅从 `EMIS_DB_URL` / `EMIS_DB_USERNAME` / `EMIS_DB_PASSWORD` 读取数据源，且仓库内任何文件**不得**出现真实口令字面量。
- **P01-R2**：当上述任一变量缺失时，系统**必须**启动失败并指出缺失的变量名，不得静默使用空口令。
- **P01-R3**：当使用 `standalone` profile 时，系统**应当**保持零外部依赖可启动（H2）。
- **P01-R4**：仓库中曾出现的口令**必须**视为已泄露，升级说明**应当**要求轮换。

验收：AC-P01-1..3（见 §8.1）。

### 4.2 PATCH-02 JWT 密钥

- **P02-R1**：当运行非 `standalone` profile 且 `EMIS_JWT_SECRET` 为空时，系统**必须**启动失败。
- **P02-R2**：当 `EMIS_JWT_SECRET` 的 UTF-8 字节长度小于 32 时，系统**必须**启动失败（含 standalone）。
- **P02-R3**：`standalone` profile **可以**保留仅本地使用的开发密钥，但仓库文档**必须**显式标注"仅本地"。
- **P02-R4**：任何日志、异常、响应**不得**输出密钥内容或长度以外的细节。

### 4.3 PATCH-03 JWKS 持久化与稳定 kid

- **P03-R1**：当 `emis.oauth2.jwk.mode=file` 时，系统**必须**从 `EMIS_OAUTH2_JWK_PRIVATE_KEY_PATH` 指定的 PKCS#8 PEM 文件加载 RSA 私钥，且不把私钥写入数据库或日志。
- **P03-R2**：当该文件缺失、不可读或格式非法时，系统**必须**启动失败并给出可操作的错误信息（不含私钥内容）。
- **P03-R3**：`kid` **必须**由公钥指纹决定，同一 PEM 在重启与多实例间**必须**保持一致。
- **P03-R4**：`mode=auto` **仅允许**在 `standalone` 使用，且**不得**落盘；非 standalone 使用 `auto` **必须**启动失败。
- **P03-R5**：重启后，此前签发的 RS256 OIDC 令牌**必须**仍可被 `/oauth2/jwks` 验签。

### 4.4 PATCH-04 注册限流

- **P04-R1**：`POST /api/auth/register` **必须**与本地登录同级限流，键为客户端 IP，默认阈值 5 次/分钟。
- **P04-R2**：超限时**必须**返回 `42900`（HTTP 429），且**不得**创建用户。
- **P04-R3**：阈值**必须**可配置（`EMIS_FEDERATED_RATE_LIMIT_REGISTER_PER_MINUTE`），`<=0` 表示关闭。

### 4.5 PATCH-05 转发头信任

- **P05-R1**：当 `EMIS_RATE_LIMIT_TRUST_FORWARDED_FOR=false`（默认）时，系统**必须**忽略 `X-Forwarded-For`，使用 `remoteAddr`。
- **P05-R2**：仅当显式设置为 `true` 时，系统**可以**取 XFF 首跳作为客户端 IP。
- **P05-R3**：限流与审计**必须**使用同一 IP 取值实现（`ClientIpResolver`），不得保留两套逻辑。

### 4.6 PATCH-06 本地认证审计

- **P06-R1**：本地登录成功/失败、账号停用、哨兵密码拒绝、注册成功/冲突、注销命中/未命中**必须**写入 `emis_auth_audit`。
- **P06-R2**：审计记录**必须**与联合登录审计字段对齐（时间、事件类型、结果、错误码、请求 ID、用户/租户、IP、UA、脱敏主体）。
- **P06-R3**：审计写入失败**不得**阻断主流程，只记录 WARN。
- **P06-R4**：不得记录密码、令牌、密钥、授权码；邮箱/手机号**必须**掩码。
- **P06-R5**：本版本**不提供**审计查询接口（属后续 CAND-15）。

### 4.7 PATCH-07..12 文档一致性

- **P07-R1**：1.1.0 需求计数**必须**为"106 编号 / 104 实际交付"，与 design/tasks 一致。
- **P08-R1**：`CHANGELOG.md` 的演进分期**不得**再宣称 Google/飞书已规划或"搬参考模块"，并**必须**新增 v1.1.1 分节。
- **P09-R1**：`docs/1.0.0/01-architecture.md` **必须**增加"v1.1.0 已收敛为 GitHub App + 微信两条、不搬参考实现"的注记，且不改写历史语义。
- **P10-R1**：1.1.0 §6.1 **必须**说明绑定表 `tenant_id` 为绑定快照、权威值在用户表，并说明头像写入用户表时截断到 255。
- **P11-R1**：README / AGENTS **必须**说明两条登出路径与"HS256 平台 JWT 无状态、不可即时吊销"的边界。
- **P12-R1**：1.1.0 验收表 AC-43/AC-44 **必须**处于同一表格内（无断行）。

### 4.8 PATCH-13 introspect / revoke 可用性

- **P13-R1**：当 `EMIS_OAUTH2_SEED_INTROSPECTOR_ENABLED=true` 且 secret 非空时，系统**必须**注册一个仅含 `client_credentials`、无业务 scope 的 `emis-introspector` 客户端。
- **P13-R2**：当开关关闭或 secret 为空时，系统**必须**跳过注册并记录 WARN，启动不受影响。
- **P13-R3**：文档**必须**明确：`/oauth2/introspect` 与 `/oauth2/revoke` 仅对 **SAS 存储的令牌**有效；HS256 平台 JWT **恒为 `active=false`**，且不可撤销。
- **P13-R4**：下游调用示例**不得**包含真实 secret。

---

## 5. CAND-13：scope 白名单 + 授权摘要

### 5.1 需求（EARS）

- **C13-R1**：系统**必须**定义封闭的 scope 字典（v1：`openid`、`profile`、`tenant`、`binding:read`、`audit:read`、`token:introspect`、`token:revoke` 等），未在字典内的 scope **必须**被拒绝或裁剪。
- **C13-R2**：`role_level` → scope 白名单**必须**由配置驱动（`level-0/1/2`），**不得**新建角色/scope 实体表。
- **C13-R3**：平台 HS256 JWT **必须**在保持既有 5 个 claims 的基础上新增 `scope` claim；同一用户的本地登录与联合登录**必须**产生完全一致的 `scope`。
- **C13-R4**：当令牌不含 `scope`（1.1.0 签发的旧令牌）时，系统**必须**按 `role_level` 白名单兜底，不得 500，不得拒绝原本可访问的端点。
- **C13-R5**：当请求的 scope 超出客户端注册范围时，SAS **必须**返回 `invalid_scope`（HTTP 400），不签发令牌。
- **C13-R6**：当用户请求的 scope 超出其角色白名单时，系统**必须**裁剪为交集并写入 `SCOPE_DOWNGRADED` 审计（默认开启，可关闭审计开关）。
- **C13-R7**：受保护端点**必须**使用 `@RequiresScope("<scope>")` 表达所需范围；缺失时返回 `40320`（HTTP 403，`缺少所需的授权范围`）。
- **C13-R8**：机器令牌（`principal_type=client`）**必须禁止**访问 `/api/**`（返回 401），仅可访问标准 OIDC/SAS 端点。

### 5.2 兼容与回滚

- `EMIS_SCOPE_ENABLED=false` 时行为**必须**完全回到 1.1.1 补丁完成后的状态（仅 `role_level`）。
- 灰度顺序**必须**为：关闭 → 观察 → 开启；回滚只切换开关，不回退令牌。

### 5.3 验收

AC-C13-1..7（见 §8.2）。

---

## 6. CAND-14：服务客户端（机器身份最小形态）

### 6.1 需求（EARS）

- **C14-R1**：系统**必须**复用 SAS `RegisteredClient` + `client_credentials` 表达服务客户端，**不得**新增自研 token 端点或 provider 注册表。
- **C14-R2**：客户端注册**必须**只通过"种子 + 环境变量"完成，**不得**提供管理 CRUD 接口。
- **C14-R3**：机器令牌 claims **必须**包含 `client_id`、`tenant_id`、`scope`、`grant_type=client_credentials`、`principal_type=client`，且**不得**包含 `role_level`/`user_name`。
- **C14-R4**：机器令牌的 `sub` **必须**为 `client_id`，**不得**为任何用户 ID；`tenant_id` **必须**来自客户端注册（`client_settings`），不得由请求方指定。
- **C14-R5**：机器令牌**必须**为 RS256 并由 `/oauth2/jwks` 验签，`kid` 与 PATCH-03 保持一致。
- **C14-R6**：token TTL **必须**可配置且默认 5 分钟，超过 15 分钟**必须**启动失败。
- **C14-R7**：签发、拒绝、吊销**必须**写入 `emis_auth_audit`（`principal_type=client`），且**不得**创建 `emis_user` 记录。
- **C14-R8**：客户端停用（删除注册行）后，新令牌请求**必须**返回 `invalid_client`；已签发令牌在 TTL 内仍可离线验签（边界必须文档化）。
- **C14-R9**：`client_credentials` 客户端**不得**包含 `openid` scope，**不得**授予用户侧 scope（`binding:read` 等）。

### 6.2 验收

AC-C14-1..8（见 §8.3）。

---

## 7. 非功能与安全约束

1. **零新增依赖**：本版本不得新增第三方依赖；优先复用 SAS 1.5.8 原生能力。
2. **密钥零入库/零日志/零响应**：数据库口令、JWT secret、PEM、客户端 secret 均不得进入仓库、日志、审计与响应。
3. **双令牌链不合并**：平台 HS256 与 OIDC RS256 保持分离；机器令牌只走 SAS 链。
4. **失败关闭**：限流、scope、认证、审计缺失时默认拒绝或降级为非阻断（仅审计失败可降级）。
5. **可回滚**：每个补丁必须有配置级回滚路径；scope 必须有一键关闭开关。
6. **双库兼容**：所有 DDL 必须在 MySQL 8 与 H2（MODE=MySQL）上可重复执行。
7. **文档一致性**：README 中英双语、AGENTS、llms.txt、CHANGELOG 必须与实现一致。

---

## 8. 验收标准

### 8.1 补丁验收（36 条）

| 组 | 条数 | 覆盖 | 关键断言 |
| --- | --- | --- | --- |
| AC-P01-1..3 | 3 | PATCH-01 | 缺变量启动失败 / 全仓无口令字面量 / standalone 可启动 |
| AC-P02-1..4 | 4 | PATCH-02 | 缺 secret 失败 / `<32B` 失败 / dev 串仅 standalone / 日志无密钥 |
| AC-P03-1..5 | 5 | PATCH-03 | 文件缺失失败 / 两次启动 `kid`+`n` 相同 / 重启后旧令牌可验 / 非 standalone `auto` 失败 / PEM 不入库不入日志 |
| AC-P04-1..3 | 3 | PATCH-04 | 第 6 次 `42900` / 未创建用户 / 成功契约不变 |
| AC-P05-1..3 | 3 | PATCH-05 | 默认忽略 XFF / 显式开启生效 / 审计记录 `remoteAddr` |
| AC-P06-1..7 | 7 | PATCH-06 | 8 类事件各 1 行 / 字段对齐 / 写入失败不阻断 / 无敏感值 / 无查询接口 |
| AC-P07..P12 | 6 | PATCH-07..12 | 文档检查各 1 条 |
| AC-P13-1..5 | 5 | PATCH-13 | 种子注册 / introspect `active` / revoke 后 `inactive` / HS256 恒 `inactive` / 关闭态跳过 |

### 8.2 scope 验收（7 条）

| 编号 | Given / When / Then | 方式 |
| --- | --- | --- |
| AC-C13-1 | 客户端只注册 `profile`，授权请求 `scope=admin` → `invalid_scope`（400），不签发 | 接口 |
| AC-C13-2 | 体验用户（role 2）本地登录 → `scope` ⊆ level-2 白名单，不含 `audit:read`/`token:*` | 单测 |
| AC-C13-3 | 同一用户 GitHub / 微信登录 → `scope` 与本地登录完全一致 | 单测 |
| AC-C13-4 | 1.1.0 旧令牌（无 scope）访问 `/api/auth/user/count` → 403（角色 2），不 500；访问 bindings → 200 | 集成 |
| AC-C13-5 | 主任令牌访问 mock `/api/audit/**` → 200；体验用户 → 403 + `40320` | 单测 |
| AC-C13-6 | 请求 `scope=openid profile audit:read`（role 2）→ 令牌 `scope="openid profile"`，审计出现 `SCOPE_DOWNGRADED` | 集成 |
| AC-C13-7 | 机器令牌调 `/api/auth/me` → 401；调 `/userinfo` → 403（无用户主体） | 集成 |

### 8.3 服务客户端验收（8 条）

| 编号 | Given / When / Then | 方式 |
| --- | --- | --- |
| AC-C14-1 | 已注册 `client_credentials` + tenant + scope → 200 + RS256 token，claims 符合 C14-R3/R4 | 集成 |
| AC-C14-2 | 未注册 `client_credentials` 的客户端（如 `test-client`）→ `unauthorized_client` | 集成 |
| AC-C14-3 | JWKS 验签机器令牌通过，`kid` 与 PATCH-03 一致 | 集成 |
| AC-C14-4 | 请求 scope 超注册范围 → 裁剪或 `invalid_scope`（按 Q-2.2 最终取向；默认裁剪并审计） | 接口 |
| AC-C14-5 | 停用客户端后请求 → `invalid_client`；审计出现 `CLIENT_TOKEN_DENIED` | 集成 |
| AC-C14-6 | revoke 后 introspect → `active=false`；`emis_user` 行数不变 | 集成 |
| AC-C14-7 | 机器令牌调 `/api/auth/me` → 401；`/userinfo` → 403（无用户主体） | 集成 |
| AC-C14-8 | `enabled=false` → 无该客户端，启动成功，日志无 secret | 集成 |

### 8.4 回归门槛

- 1.1.0 既有 46 条验收语义不变；`mvn -q test` 与 `mvn -q -Dtest=FederatedLoginIT test` **必须**全绿。
- 1.1.1 不得夹带 CAND-15..22 的功能。

**统计**：补丁 36 + scope 7 + 服务客户端 8 = **51 条验收**。

---

## 9. 开放问题（8 项，含默认取向）

| # | 问题 | 默认取向 | 归属 |
| --- | --- | --- | --- |
| Q-1.02 | 是否需要"私钥 + 公钥两文件"模式 | 只支持单文件 PKCS#8，公钥由私钥推导 | PATCH-03 |
| Q-1.07 | 审计表预留 `subject_type`/`client_id` 是否算夹带 | 视为最小必要字段，保留 | PATCH-06 |
| Q-1.08 | SAS introspect 是否按 client 隔离 | 以实测为准，文档按实测措辞 | PATCH-13 |
| Q-1.10 | 生产 profile 是否关闭 `h2-console` | 建议关闭，随 PATCH-01 批次执行 | PATCH-01 |
| Q-2.1 | SAS 是否已默认写 `scope` claim | 以实测为准；本项目在 `jwtTokenCustomizer` 显式补 | CAND-13 |
| Q-2.2 | scope 越权：裁剪 vs `invalid_scope` | **裁剪 + 审计**（不直接拒绝用户） | CAND-13 |
| Q-2.3 | `40320` 是否纳入 spec §7 错误码表 | 纳入本规格；1.1.0 的 15 码表不改 | CAND-13 |
| Q-2.9 | `test-client` 是否补平台 scope | 补最小 `tenant`/`profile`，保持演示可用 | CAND-13 |

---

## 10. 后续候选（不创建新版本，版本待用户批准）

以下内容**不在 1.1.1**，仅登记边界；`CAND-15..22` 原样保留编号，待用户确认版本后再立项：

| 编号 | 目标 | 建议 |
| --- | --- | --- |
| CAND-15 | 统一审计只读查询（按租户/时间/类型），可选 webhook | 后续版本 |
| CAND-16 | RFC 8693 委托链（默认关闭、仅 SAS 令牌、scope 收窄） | 后续版本（依赖 CAND-13/14） |
| CAND-17 | MFA / TOTP 最小形态 | 后续版本 |
| CAND-18 | 浏览器会话列表 + 强制登出 | 后续版本 |
| CAND-19 | state/used-code/限流可外置（默认内存，故障 fail-closed） | 后续版本 |
| CAND-20 | JWKS 双 `kid` 轮换（KMS 归部署侧） | 后续版本 |
| CAND-21 | 健康检查 + 最小指标 + 审计失败可见 | 后续版本 |
| CAND-22 | 集成说明文档（只写已实现能力） | 后续版本 |

> 版本纪律：**未获用户批准，不创建 `docs/<新版本>/`、不修改 `pom.xml` 版本号。** 本表只作候选池。

---

## 11. 统计与变更记录

| 项 | 数量 |
| --- | --- |
| 需求编号（PATCH + CAND） | **15** |
| EARS 需求条目 | **51**（补丁 34 + scope 8 + 服务客户端 9） |
| 验收条目 | **51**（36 + 7 + 8） |
| 开放问题 | **8**（均有默认取向） |
| 新增数据表 | **1**（`emis_auth_audit`） |
| 新增错误码 | **1**（`40320`） |
| 后续候选（不建版本） | **8**（CAND-15..22） |

**变更记录**

| 日期 | 版本 | 变更 |
| --- | --- | --- |
| 2026-11-18 | 1.1.1 预登记（原 1.1.0 R5） | MOVO 对标结论、12 项判定、13 条补丁、CAND-13..22 |
| 2026-11-19 | 1.1.1 R1 | 原 1.2.0 的 CAND-13/14 并入本版本；创建本规格；确认"新增版本须用户批准"；CAND-15..22 转为候选池 |

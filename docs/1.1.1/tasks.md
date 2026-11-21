# linlan-emis (BuddyOne) v1.1.1 编码任务清单

> 版本：`v1.1.1`（2026-11-19）｜ 需求：`docs/1.1.1/spec.md` ｜ 设计：`docs/1.1.1/design.md`（含原 1.2.0 并入的第三部分）
> 范围：PATCH-01..13 + CAND-13 / CAND-14；**不含** CAND-15..22。
> 版本纪律：不新增版本目录、不改 `pom.xml` 版本号；如需 1.1.2/1.2.x，须用户批准后另立。

---

## 0. 开工前确认（不阻塞安全基线）

| 编号 | 确认项 | 默认取向 | 不确认的风险 | 建议时点 |
| --- | --- | --- | --- | --- |
| T-00-01 | Q-1.02 单文件 PKCS#8 是否够 | 单文件，公钥由私钥推导 | 若需双文件，JWK 加载器与发布清单要改 | PB0 开工前 |
| T-00-02 | Q-1.07 审计表预留 `subject_type`/`client_id` | 保留 | 后续 CAND-14 需 `ALTER TABLE` | PB2 开工前 |
| T-00-03 | Q-1.08 introspect 是否按 client 隔离 | 以实测为准，文档按实测写 | 文档措辞可能返工 | PB3 前 |
| T-00-04 | Q-1.10 生产关闭 `h2-console` | 关闭 | 生产暴露 H2 控制台 | PB0 一并做 |
| T-00-05 | Q-2.2 scope 越权：裁剪 vs 拒绝 | 裁剪 + 审计 | 下游可能收到"能力变少" | FC1 前 |
| T-00-06 | Q-2.3 `40320` 是否入错误码表 | 入本规格（不改 1.1.0 15 码） | 前端需新增分支 | FC1 前 |
| T-00-07 | Q-2.9 `test-client` 补 scope | 补 `tenant`/`profile` | 演示客户端可能验签失败 | FC1 前 |

---

## 1. 批次与任务

### PB0 配置与密钥基线

| 编号 | 标题 | 对位 | 设计 | 文件 | 依赖 | 验证 | 规模 | DoD |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| T-PB0-01 | 三组配置一次改完 | PATCH-01/02/03 | §2.2.1-2.2.3、D-1.01..06 | `application.yml`、`application-standalone.yml` | T-00-01/04 | 启动矩阵 | M | yml 无口令/密钥字面量；standalone 可起；生产缺 env 失败；`h2-console=false` |
| T-PB0-02 | 数据源凭据校验器 | PATCH-01 | §2.2.1 | 新增 `config/DataSourceCredentialsValidator.java` + 单测 | PB0-01 | 单测 | S | 缺变量报变量名；`jdbc:` 前缀校验；口令黑名单 WARN |
| T-PB0-03 | JWT secret 长度校验 | PATCH-02 | §2.2.2 | `JwtUtil.java` + 单测 | PB0-01 | 单测 | S | 空/31B 失败，32B 通过；异常不含密钥 |
| T-PB0-04 | JWK 工厂与稳定 kid | PATCH-03 | §2.2.3、D-1.05/06 | 新增 `OAuth2JwkProperties.java`、`JwkSourceFactory.java`；改 `SecurityConfig.java` | PB0-01 | 单测 + 启动 | L | file 缺失失败；两次启动 `kid`/`n` 相同；auto 仅 standalone |
| T-PB0-05 | 运维文档与脚本注释 | PATCH-01/03 | §2.2.1、§2.9.3 | `scripts/start-mysql-jar.sh`、`README.md`、`README.en.md` | PB0-01 | 人工 | S | 无口令字面量；PEM 生成/挂载/轮换步骤完整 |

### PB1 请求边界

| 编号 | 标题 | 对位 | 设计 | 文件 | 依赖 | 验证 | 规模 | DoD |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| T-PB1-01 | 统一 IP 解析 | PATCH-05 | §2.3.2、D-1.07 | 新增 `federated/security/ClientIpResolver.java` + 单测 | PB0-01 | 单测 | S | 默认忽略 XFF；trust=true 取首跳；空值兜底；截断 64 |
| T-PB1-02 | 限流接入 register | PATCH-04/05 | §2.3.1-2.3.2 | `RateLimitGuard.java`、`FederatedProperties.java`、`application*.yml` | PB1-01 | 单测 | S | register scope 5/分钟；第 6 次 42900；删除旧静态 clientIp |
| T-PB1-03 | 注册端点接入限流 | PATCH-04 | §2.3.1 | `AuthController.java` | PB1-02 | 单测/接口 | S | 超限不创建用户；成功响应契约不变 |
| T-PB1-04 | 审计 IP 改用统一实现 | PATCH-05 | §2.3.2 | `FederatedAuditService.java`、`FederatedAuditServiceTest.java` | PB1-01 | 单测 | S | 默认记录 `remoteAddr`；旧断言删除 |

### PB2 本地认证审计

| 编号 | 标题 | 对位 | 设计 | 文件 | 依赖 | 验证 | 规模 | DoD |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| T-PB2-01 | 新增审计表 | PATCH-06 | §2.4.2 | `schema.sql`、`DataInitializer`（索引幂等） | T-00-02 | H2+MySQL 启动 | M | `CREATE TABLE IF NOT EXISTS`；14 列；双库可重复执行 |
| T-PB2-02 | 审计 4 类实现 | PATCH-06 | §2.4.3-2.4.4 | 新增 `audit/LocalAuditEventType`、`AuthAuditEvent`、`AuthAuditMapper`、`AuthAuditService` | PB2-01 | 单测 | M | 8 类事件；失败降级；字段截断 |
| T-PB2-03 | 三个写入点 | PATCH-06 | §2.4.4、§1.4.4 | `UserService.java` | PB2-02 | 单测 | M | 登录成功/失败/停用/哨兵；注册成功/冲突；注销命中/未命中 |
| T-PB2-04 | 本地审计集成测试 | PATCH-06 | §2.8.2 | 新增 `LocalAuthAuditIT.java` | PB2-03 | 集成 | M | 8 类事件各 1 行；无密码/令牌 |

### PB3 令牌生命周期与文档

| 编号 | 标题 | 对位 | 设计 | 文件 | 依赖 | 验证 | 规模 | DoD |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| T-PB3-01 | introspector 种子客户端 | PATCH-13 | §2.5.2、D-1.10 | 新增 `OAuth2ClientSeedProperties.java`；改 `DataInitializer.java`、`application*.yml` | PB0-04 | 集成 | M | 默认关闭；仅 client_credentials；无业务 scope；secret 不入库前哈希 |
| T-PB3-02 | introspect/revoke 集成测试 | PATCH-13 | §2.5.4 | 新增 `IntrospectorClientIT.java` | PB3-01 | 集成 | M | active/inactive；HS256 恒 inactive |
| T-PB3-03 | 文档一致性 PATCH-07..12 | PATCH-07..12 | §2.6 | `docs/1.1.0/spec.md`、`CHANGELOG.md`、`docs/1.0.0/01-architecture.md` | 无 | 文档检查 | M | 6 条 AC 全过 |
| T-PB3-04 | 下游调用边界文档 | PATCH-11/13 | §2.5.3、§2.6.5 | `README.md`、`README.en.md`、`AGENTS.md`、`llms.txt`、`CHANGELOG.md` | PB3-01 | 人工 | S | 两条登出路径；HS256 不可吊销；示例无 secret |

### PB4 回归与验收

| 编号 | 标题 | 对位 | 依赖 | 验证 | 规模 | DoD |
| --- | --- | --- | --- | --- | --- | --- |
| T-PB4-01 | 单测 + 联合登录回归 | 全部 PATCH | PB0–PB3 | `mvn -q test`、`mvn -q -Dtest=FederatedLoginIT test` | M | 全绿；1.1.0 46 条语义未变 |
| T-PB4-02 | JWKS 重启与启动矩阵 | PATCH-02/03 | PB0 | `JwksRestartIT`、手工启动矩阵 | M | 稳定 kid；旧令牌可验；缺 env 失败 |
| T-PB4-03 | 密钥/口令扫描与自检 | PATCH-01..13 | PB1–PB3 | grep 脚本 + design 附录 A 12 项 | S | 0 命中；无新依赖 |

### FC1 CAND-13 scope（PB4 全绿后开工）

| 编号 | 标题 | 对位 | 设计 | 文件 | 依赖 | 验证 | 规模 | DoD |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| T-FC1-01 | scope 字典与值对象 | CAND-13 | §2.2.1 | 新增 `scope/ScopeCatalog`、`ScopeSet`、`ScopeParser` + 单测 | T-00-05/06 | 单测 | M | 封闭字典；空格串规范；未知 scope 拒绝 |
| T-FC1-02 | 角色白名单配置 | CAND-13 | §2.2.2 | `ScopeProperties` + `application*.yml` + 启动校验 | FC1-01 | 单测 | S | level-0/1/2 可配；level-2 含敏感项启动失败 |
| T-FC1-03 | 签发侧 scope | CAND-13 | §2.2.5 | `JwtUtil`（重载）、`ScopeResolver`、`UserService`、`FederatedTokenIssuer` | FC1-02 | 单测 | M | 本地/联合 claims 一致；旧调用默认空 scope |
| T-FC1-04 | SAS 签发收敛 | CAND-13 | §2.2.3 | `SecurityConfig.jwtTokenCustomizer`、`SCOPE_DOWNGRADED` 审计 | FC1-03 | 集成 | M | 注册 scope ∩ 角色白名单；裁剪审计 |
| T-FC1-05 | 端点 scope 校验 | CAND-13 | §2.2.4/2.2.6 | 新增 `@RequiresScope` + 拦截实现；改 `FederatedAuthController` | FC1-04 | 接口 | M | 缺失 40320；旧令牌 role 兜底 |
| T-FC1-06 | 兼容与验收 | CAND-13 | §2.2.5/2.2.9 | 测试类 | FC1-05 | 集成 | M | AC-C13-1..7 全过 |

### FC2 CAND-14 服务客户端（FC1 验收后开工）

| 编号 | 标题 | 对位 | 设计 | 文件 | 依赖 | 验证 | 规模 | DoD |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| T-FC2-01 | 服务客户端种子 | CAND-14 | §2.3.2、D-2.11 | 新增 `OAuth2ServiceClientProperties`；改 `DataInitializer`、`application*.yml` | FC1-06 | 集成 | M | 默认关闭；secret 仅 env；grant 写死 |
| T-FC2-02 | 机器令牌 claims | CAND-14 | §2.3.3 | `SecurityConfig.jwtTokenCustomizer`（client 分支） | FC2-01 | 集成 | M | sub=client_id；无 role/user；tenant 来自注册 |
| T-FC2-03 | 令牌端点审计 | CAND-14 | §2.3.4 | 新增 `TokenEndpointAuditFilter` | FC2-02 | 集成 | M | 签发/拒绝/吊销事件；不读 body |
| T-FC2-04 | 防护与吊销边界 | CAND-14 | §2.3.5 | 配置校验 + 文档 | FC2-02 | 集成/文档 | S | 禁 openid/用户 scope；TTL≤15m；停用=invalid_client |
| T-FC2-05 | 服务客户端验收 | CAND-14 | §2.3.6 | 测试类 | FC2-04 | 集成 | M | AC-C14-1..8 全过；`emis_user` 不增 |

### PB5 工程结构（TypeScript 全部收敛到 `server/`，DSH 插件骨架暂停）

| 编号 | 标题 | 对位 | 文件 | 验证 | 规模 | 状态 |
| --- | --- | --- | --- | --- | --- | --- |
| T-PB5-01 | pnpm 工作区与 TS 基础配置 | 目录模式 | `package.json`、`pnpm-workspace.yaml`、`tsconfig.base.json`、`.gitignore` | `pnpm install` | S | 已完成 |
| T-PB5-02 | 共享契约与 API core | 契约对齐 | `packages/contracts/src/index.ts`、`packages/api-core/src/*` | `pnpm -r build` | M | 已完成 |
| T-PB5-03 | Fastify API 骨架与 BFF 代理 | server 目录 | `server/src/{app,index,config}.ts`、`routes/{health,proxy}.ts` | `pnpm dev:api` / `/health` | M | 已完成 |
| T-PB5-04 | TS 测试基线 | tests 目录 | `tests/src/health.test.ts`、`tests/package.json` | `pnpm test` | S | 已完成 |
| T-PB5-05 | 文档与 AI 可发现性同步 | AGENTS/llms | `README.md`、`README.en.md`、`AGENTS.md`、`llms.txt`、`CHANGELOG.md` | 人工检查 | S | 已完成 |

> `server/` 的最终定位是 **DeepSeek Harness 插件**，不是 Java BFF；当前仅临时骨架，**暂停至 1.1.1 稳定后再按 DSH 插件协议重做**。Java `backend/` 是 IAM 唯一事实来源。pnpm workspace 根、`packages/`、`tests/`、`package.json`、`tsconfig.base.json` 与 lock 均已置于 `server/` 内。

### FC3 灰度与收口

| 编号 | 标题 | 对位 | 依赖 | 验证 | DoD |
| --- | --- | --- | --- | --- | --- |
| T-FC3-01 | scope 灰度上线 | CAND-13 | FC1-06 | `EMIS_SCOPE_ENABLED=false` → 观察 → `true` | 观察期 1 周；`SCOPE_DOWNGRADED` 可查 |
| T-FC3-02 | 全量回归与交付 | 全部 | FC1/FC2 | `mvn test` + `FederatedLoginIT` + 51 条验收 | 全绿；文档/CHANGELOG 终检 |

---

## 2. 依赖图与关键路径

```mermaid
graph LR
  T00 --> PB0[PB0-01..05] --> PB1[PB1-01..04] --> PB2[PB2-01..04] --> PB4[PB4-01..03]
  PB0 --> PB3[PB3-01..04] --> PB4
  PB4 --> FC1[FC1-01..06] --> FC2[FC2-01..05] --> FC3[FC3-01..02]
```

**关键路径**：`T-00 → PB0-01 → PB0-02/03/04 → PB1-01 → PB1-02 → PB2-01 → PB2-02 → PB2-03 → PB4-01 → FC1-01 → FC1-02 → FC1-03 → FC1-04 → FC1-05 → FC1-06 → FC2-01 → FC2-02 → FC2-05 → FC3-02`。

**并行**：PB1 与 PB3 文档部分可并行；FC1 与 FC2 不可并行（claims 与注册相互依赖）。

**冲突热点**：`application*.yml`（PB0 一次改完）、`SecurityConfig.java`（PB0-04 / FC1-04 / FC2-02 串行）、`UserService.java`（PB2-03 / FC1-03 串行）。

---

## 3. 三向矩阵（需求 → 任务 → 验收）

| 需求 | 任务 | 验收 |
| --- | --- | --- |
| PATCH-01 | T-PB0-01/02/05 | AC-P01-1..3 |
| PATCH-02 | T-PB0-01/03 | AC-P02-1..4 |
| PATCH-03 | T-PB0-01/04/05 | AC-P03-1..5 |
| PATCH-04 | T-PB1-02/03 | AC-P04-1..3 |
| PATCH-05 | T-PB1-01/04 | AC-P05-1..3 |
| PATCH-06 | T-PB2-01..04 | AC-P06-1..7 |
| PATCH-07..12 | T-PB3-03 | AC-P07..P12 |
| PATCH-13 | T-PB3-01/02/04 | AC-P13-1..5 |
| CAND-13 | T-FC1-01..06、T-FC3-01 | AC-C13-1..7 |
| CAND-14 | T-FC2-01..05 | AC-C14-1..8 |

**覆盖率**：PATCH 13/13、CAND 2/2、验收 51/51。

---

## 4. 发布清单（生产必检）

1. `EMIS_DB_URL` / `EMIS_DB_USERNAME` / `EMIS_DB_PASSWORD` 已注入，旧口令已轮换。
2. `EMIS_JWT_SECRET` ≥32 字节随机值，已记录轮换窗口。
3. PEM 已按 0600 挂载到 `EMIS_OAUTH2_JWK_PRIVATE_KEY_PATH`，`EMIS_OAUTH2_JWK_MODE=file`。
4. `EMIS_RATE_LIMIT_TRUST_FORWARDED_FOR=true` 仅在确有可信代理时开启。
5. 如需下游内省：`EMIS_OAUTH2_SEED_INTROSPECTOR_*` 已配置，secret 不入库。
6. CAND-13 上线先 `EMIS_SCOPE_ENABLED=false`，观察后再开启。
7. CAND-14 上线前确认 tenant-id、scope 白名单与 TTL ≤15m。
8. 回滚方式见 `design.md` §2.9.4 / §三-2.6.4；scope 回滚 = 关闭开关。

---

## 4.1 实施状态（2026-11-19）

| 批次 | 状态 | 说明 |
| --- | --- | --- |
| PB0 配置与密钥基线 | 已完成 | 数据源/JWT/JWK 环境注入；缺变量启动失败；file 模式 kid 稳定 |
| PB1 请求边界 | 已完成 | ClientIpResolver；注册限流 5/分钟 |
| PB2 本地认证审计 | 已完成 | `emis_auth_audit` + 8 类事件 + 降级 |
| PB3 令牌生命周期与文档 | 已完成 | introspector 客户端；PATCH-07..12 文档 |
| PB4 回归与验收 | 已完成 | 58 单测 + 5 集成 + 启动矩阵 |
| PB5 工程结构（DSH 插件骨架） | 暂停 | 待 1.1.1 稳定后按 DSH 协议重做 |
| FC1 scope | 已完成 | 字典/白名单/claims/40320/灰度开关 |
| FC2 服务客户端 | 已完成 | 种子/claims/审计/停用/禁 `/api` |
| FC3 灰度与收口 | 待上线执行 | 需真实环境观察 `SCOPE_DOWNGRADED` |

## 5. 统计

| 项 | 数量 |
| --- | --- |
| 任务总数 | **45**（T-00 7 + PB0 5 + PB1 4 + PB2 4 + PB3 4 + PB4 3 + PB5 5 + FC1 6 + FC2 5 + FC3 2） |
| 补丁任务 | 20 |
| 功能任务 | 11 |
| 确认/收口 | 9 |
| 首个可开工 | `T-PB0-01`（T-00-01/04 确认后即可） |

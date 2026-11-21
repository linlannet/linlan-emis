# v1.1.1 交付记录（安全基线补丁 + scope 白名单 + 服务客户端）

> 日期：2026-11-19 ｜ 需求：`docs/1.1.1/spec.md` ｜ 设计：`docs/1.1.1/design.md` ｜ 任务：`docs/1.1.1/tasks.md`
> **当前状态：Java 后端代码已实施（2026-11-19），单元测试 58/58、FederatedLoginIT 5/5 通过；真实 GitHub App / 微信手工验证仍未执行**。

## 1. 交付范围

| 类别 | 编号 | 状态 |
| --- | --- | --- |
| 安全基线补丁 | PATCH-01..13（库口令、JWT 密钥、JWKS、注册限流、XFF、本地审计、文档一致性、introspect/revoke） | 已实施 |
| 授权摘要 | CAND-13（scope 白名单 + 授权摘要 + `40320`） | 已实施 |
| 服务客户端 | CAND-14（`client_credentials` + tenant/scope + 审计 + 吊销） | 已实施 |
| 原 1.2.0 独立版本 | — | **已取消**，内容全部并入 1.1.1 |
| CAND-15..22 | 统一审计查询、RFC 8693、MFA、会话治理、多实例、JWKS 轮换、可观测、集成文档 | 候选池，不建版本 |
| CAND-01..12（1.1.0 移出项） | 仍为历史候选，不重复立项 | 未变 |

## 2. 实施顺序（与 tasks.md 一致）

1. **T-00** 确认 7 项（Q-1.02/1.07/1.08/1.10、Q-2.2/2.3/2.9）。
2. **PB0** 配置与密钥基线（yml 一次改完、数据源校验、JWT 校验、JWK 工厂）。
3. **PB1** 请求边界（ClientIpResolver、register 限流）。
4. **PB2** 本地审计（新表 + 4 类 + 3 写入点）。
5. **PB3** introspect/revoke 客户端 + 文档一致性。
6. **PB4** 回归与启动矩阵（1.1.0 全绿为门槛）。
7. **FC1** scope（字典 → 白名单 → 签发 → 收敛 → 校验 → 验收）。
8. **FC2** 服务客户端（种子 → claims → 审计 → 防护 → 验收）。
9. **FC3** scope 灰度与全量收口。

## 3. 验收门槛

| 项 | 门槛 |
| --- | --- |
| 代码构建 | `cd backend && mvn -q clean package` 通过 |
| 单元测试 | `mvn -q test` 全绿（新增/修改测试类见 `design.md` §2.8.2 与 §三-2.8） |
| 1.1.0 回归 | `mvn -q -Dtest=FederatedLoginIT test` 5/5；46 条验收语义不变 |
| 1.1.1 新增验收 | 51 条（补丁 36 + scope 7 + 服务客户端 8）全部通过 |
| 启动矩阵 | standalone 起；生产缺 `EMIS_DB_*` / `EMIS_JWT_SECRET` 或 PEM 失败；`auto` 仅 standalone |
| JWKS | 两次启动 `kid`/`n` 相同；旧 RS256 令牌重启后可验 |
| 安全扫描 | 仓库无口令/密钥字面量；日志无 secret/令牌/PEM |
| 依赖 | `mvn dependency:tree` 无新增 |
| 文档 | PATCH-07..12 六项检查通过；README 中英同步 |

## 4. 升级与回滚（摘要）

**升级**：挂载 PKCS#8 PEM（0600）→ 注入 `EMIS_DB_*` 与 `EMIS_JWT_SECRET`（≥32B）→ 可选开启 introspector → 观察 `emis_auth_audit` 与 `kid` 稳定性 → 灰度开启 scope（`EMIS_SCOPE_ENABLED=false → true`）→ 最后开启服务客户端。

**回滚**：
- 配置类补丁：环境变量/开关回退；**不得**恢复明文口令或默认 JWT 密钥。
- JWKS：换回上一份 PEM；禁止删除文件。
- 审计表：保留（`IF NOT EXISTS`），删除前确认合规要求。
- scope：关闭 `EMIS_SCOPE_ENABLED`，保留 `role_level` 兜底。
- 服务客户端：`EMIS_OAUTH2_SERVICE_CLIENT_ENABLED=false` + 删除注册行；已签发令牌在 TTL 内仍有效。

## 5. 待确认与风险

| # | 项 | 默认 | 风险 |
| --- | --- | --- | --- |
| Q-1.02 | 单文件 PKCS#8 是否够 | 是 | 若需双文件，加载器返工 |
| Q-1.07 | 审计预留列 | 保留 | 被质疑"夹带功能" |
| Q-1.08 | introspect 是否按 client 隔离 | 实测为准 | 文档措辞返工 |
| Q-1.10 | 生产关闭 h2-console | 关闭 | 本地使用需切 profile |
| Q-2.2 | scope 越权裁剪 vs 拒绝 | 裁剪 + 审计 | 下游能力"突然变少" |
| Q-2.3 | `40320` 入错误码表 | 入 | 前端需处理新码 |
| Q-2.9 | `test-client` 补 scope | 补 | 演示客户端可能需重建 |

**主要风险**：PEM 未挂载导致全部实例启动失败（发布清单强制）；scope 收敛影响下游（灰度 + 审计观察）；JWT secret 轮换导致 HS256 令牌全失效（低峰窗口）。

## 6. 与版本纪律

- 本版本**不修改** `backend/pom.xml` 版本号（仍为 `1.1.0`），避免与已交付 jar 混淆；待实施收口时由用户确认是否升为 `1.1.1`。
- **未获用户批准，不创建 `docs/<新版本>/`、不改 pom、不发布新 jar**。
- 原 `docs/1.2.0/` 已合并删除；如未来需要独立 1.2.x，须重新走需求/设计/任务流程。

## 7. 实测结果（2026-11-19）

| 项 | 结果 |
| --- | --- |
| `mvn -q test` | 58/58 通过 |
| `mvn -q -Dtest=FederatedLoginIT test` | 5/5 通过 |
| standalone 启动 | 成功；JWK 使用临时密钥（auto）；本地登录 200 |
| 生产缺 `EMIS_DB_URL` | 启动失败，信息明确（`EMIS_DB_URL 未配置`） |
| `file` 模式 JWK | 同一 PEM 两次启动 `kid` 相同（`3cd16e03078d5db6`） |
| 注册限流 | 第 6 次 `42900` |
| 本地审计 | 登录/注册/注销事件写入 `emis_auth_audit`（日志与表双写） |
| introspector 客户端 | 启用后注册成功 |
| scope | 主任令牌含 9 项；体验角色 5 项；企业版本地登录 claims 增加 `scope` |
| 服务客户端 | `client_credentials` 签发 RS256 token，claims 含 `client_id/tenant_id/scope/grant_type/principal_type`；`/api` 返回 401 |

> 机器令牌访问 `/userinfo` 返回 **403**：机器令牌没有用户主体，OIDC userinfo 不适用；原设计写的 200 已修正为 403。

## 8. 变更记录

| 日期 | 变更 |
| --- | --- |
| 2026-11-19 | 创建 1.1.1 四件套；原 1.2.0 设计与需求并入；明确"新增版本须用户批准" |
| 2026-11-19 | PB0–PB4 + FC1/FC2 代码实施完成；58 单测 + 5 集成测试通过；补充运行时实测 |

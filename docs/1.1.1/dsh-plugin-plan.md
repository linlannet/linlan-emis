# linlan-emis 作为 dsh-java 插件的规划（方案 A：身份能力插件）

> 日期：2026-11-19 ｜ 状态：**规划待审**，未编码、未新建版本
> 前置：emis 1.1.1（安全补丁 + scope + 服务客户端）稳定；dsh-java 允许新增插件模块
> 结论：能做，但插件只能扩展“工具 + Hook + 提示词”，**不能**靠插件改 dsh-java 的登录页/用户表。

## 1. 定位与边界

- **定位**：`dsh-emis-plugin` 是 dsh-java 的**企业身份能力插件**：把 emis 的多租户、角色、scope、联合登录入口以“工具 + 前置鉴权 Hook”的形式提供给 Agent。
- **身份事实来源**：仍是 linlan-emis（本地账号、租户、`role_level`、scope、GitHub/微信联合登录、审计）。
- **不做**：不在 dsh-java 内复制用户/租户表，不做登录页，不做用户同步/SCIM，不做 provider 注册表，不把 emis 作为 dsh-java 的 Maven 依赖（保持独立部署）。
- **插件运行时**：Java 原生插件（`dsh-java-types` 的 `AbstractHarnessPlugin` + `PluginContext`），JAR 放入 harness `plugins/`；JS 插件不适用。

## 2. 集成模型

```
Agent / 用户
   │ 工具调用（plugin__emis-identity__*）
   ▼
dsh-java 宿主 ──PRE_TOOL_USE Hook──► dsh-emis-plugin
   │                                   │ HTTP（TLS）
   │                                   ▼
   │                            linlan-emis（1.1.1）
   │                            /oauth2/jwks、/oauth2/introspect、
   │                            /api/auth/me、/api/auth/federated/bindings
   ▼
工具执行 / 会话
```

- 插件**不直连 emis 数据库**，只通过标准端点交互；密钥仅环境变量/宿主注入。
- 插件对宿主只注册：工具、`PRE_TOOL_USE` Hook、系统提示词、事件订阅；不注册路由。

## 3. 能力矩阵（分期）

| 期 | 能力 | 说明 | 依赖 |
| --- | --- | --- | --- |
| **P0** | `emis_identity` 工具 | 输入平台/ OIDC access token，返回 `user_id/tenant_id/role_level/scope/exp`（RS256 用 JWKS 本地验签） | emis 1.1.1 JWKS、dsh 插件模块 |
| P0 | `emis_scope_check` 工具 | 入参 `scope`，判断当前令牌是否具备；供 Agent 在敏感动作前自检 | 同上 |
| P0 | `PRE_TOOL_USE` 鉴权 Hook | 按插件配置的工具→scope 策略，在工具执行前校验；不满足返回 `BLOCK`（fail-closed） | 同上 |
| P0 | 系统提示词 | 声明“企业身份由 emis 管理；租户/角色/scope 以令牌为准” | — |
| **P1** | `emis_login_url` 工具 | 生成 OIDC 授权 URL（含 state/PKCE），返回给前端/桌面端跳转；不代理回调 | emis `/oauth2/authorize` |
| P1 | `emis_bindings` 工具 | 查询当前用户 GitHub/微信绑定（subject 掩码） | emis `/api/auth/federated/bindings`（需用户令牌） |
| P1 | `emis_introspect` 工具 | 在线内省 SAS 令牌；明确 HS256 平台令牌恒 `active=false` | emis introspector（1.1.1） |
| P1 | 审计事件 | `tool.called` → emis 审计/日志（不写 token） | — |
| **P2** | HS256 在线校验 | 若必须校验平台 JWT，新增 emis `POST /api/auth/introspect`（服务客户端鉴权） | 需新增 1.1.x 需求 |
| P2 | 多租户工具策略 | 按 `tenant_id`/`role_level` 配置允许的工具集 | — |
| P2 | 发布 | 纳入 dsh-java 插件清单与 release 产物 | 需版本联动批准 |

## 4. 令牌验证策略（关键设计点）

emis 有两条令牌链，插件必须区分：

| 令牌 | 算法 | 插件验证方式 | 结论 |
| --- | --- | --- | --- |
| OIDC access/id token | RS256 + JWKS | 拉取 `/oauth2/jwks` 本地验签（缓存 `kid`，轮换时刷新） | **P0 主路径**，零新增 emis 端点 |
| 平台 HS256 JWT | HS256 对称 | 插件**不能**验签（需要共享 secret，禁止外发） | P0 只能依赖在线校验；P1 用 introspect（仅 SAS 令牌）；P2 新增专用在线校验端点 |

**决策建议**：dsh-java 侧统一使用 **RS256 OIDC access token**（作为资源服务器消费），插件只做 JWKS 验签 + scope 判定；避免把 HS256 平台令牌发给插件。若存量桌面端仍用 HS256，再走 P2 在线校验。

## 5. 工具与配置契约

**插件标识**：`pluginId = emis-identity`；工具名由宿主加前缀：`plugin__emis-identity__<tool>`。

| 工具 | 输入 | 输出 |
| --- | --- | --- |
| `whoami` | 无（读取会话令牌） | `{userId, tenantId, roleLevel, scopes[], exp}` |
| `scope_check` | `scope` | `{allowed, reason}` |
| `login_url` | `redirectUri?` | `{authorizeUrl, state}`（不落日志） |
| `bindings` | 无 | 掩码后的绑定列表 |

**配置（plugin.yaml / preset，非敏感）**：
- `emis.base-url`（必填，HTTPS）
- `emis.jwks-path`（默认 `/oauth2/jwks`）
- `emis.timeout-ms`（默认 3000）
- `emis.tenant-allowlist`（可选）
- `tool.<name>.required-scope`（如 `shell_execute: binding:write`）
- `fail-mode`：`closed`（默认）/`open`（仅本地调试）

**密钥**：`EMIS_PLUGIN_CLIENT_ID` / `EMIS_PLUGIN_CLIENT_SECRET` 仅环境变量；`client_secret` 不入 plugin.yaml、不入日志、不入 JAR。

## 6. 多租户 / 角色 / scope 映射

- 令牌 `tenant_id` → 插件上下文租户；`role_level` 仅作兜底，**权限判断以 `scope` 为准**。
- 默认策略：所有工具至少要求 `openid`；敏感工具（shell/file/外部写入）要求 `binding:write` 或 `user:read`；`audit:read`/`token:*` 仅 role 0。
- 租户不一致（令牌 tenant 与宿主会话 tenant 不同）→ `BLOCK` + 审计；不做跨租户请求。
- 旧令牌无 `scope` → 按 `role_level` 白名单兜底（与 emis 1.1.1 一致）。

## 7. 分期路线与工作量

| 阶段 | 内容 | 验收 | 规模 |
| --- | --- | --- | --- |
| **P0 插件最小可用** | `dsh-java/plugins/dsh-emis-plugin` 骨架、`plugin.yaml`、配置、JWKS 验签、`whoami`/`scope_check`、PRE_TOOL_USE、单测、可加载 | JAR 可加载；无 token 时 fail-closed；scope 不足 BLOCK；密钥零泄露 | 中 |
| **P1 登录与绑定** | `login_url`、`bindings`、introspect、审计事件、错误码映射 | 生成授权 URL；绑定列表掩码；introspect 语义正确 | 中 |
| **P2 平台令牌与策略** | HS256 在线校验（需 emis 新端点）、租户工具策略、发布清单 | 端到端桌面/Agent 场景；release 产物校验 | 大（需批准） |

**P0 前置**：
1. emis 1.1.1 稳定（当前已实施、测试通过）。
2. 允许在 dsh-java 新增 `plugins/dsh-emis-plugin` 与聚合 `pom.xml`/版本声明（需你批准）。
3. 确认 dsh-java 侧消费的是 RS256 OIDC token（而非 HS256 平台 token）。

## 8. 验收标准（P0）

1. 插件 JAR 放入 `plugins/` 后可被加载，`plugin.yaml` id/entrypoint 正确。
2. 无令牌调用 `whoami` → 返回未认证且不执行后续工具。
3. 有效 RS256 令牌 → `userId/tenantId/roleLevel/scope` 与 emis 令牌一致。
4. scope 不足调用受保护工具 → `PRE_TOOL_USE` 返回 BLOCK，工具不执行。
5. JWKS 不可达 → fail-closed（不降级匿名），记录告警且不泄露令牌。
6. 租户不一致 → BLOCK。
7. 插件日志/trace/异常中无 token、secret、PEM、完整 subject。
8. 密钥仅环境变量；JAR 内无 secret。

## 9. 风险与不做清单

**风险**：JWKS 缓存与 kid 轮换（需刷新策略）；HTTP 超时导致工具误拦截（fail-closed + 可配置超时）；dsh-java 版本联动（插件依赖 `dsh-java-types` 版本）；HS256 令牌无法验签（P0 不支持）。

**不做**：登录页/用户表/组织树/SCIM、用户同步、provider 管理、配额/计费、工具审批流、ABAC/ReBAC、把 emis 打进 dsh-java 依赖、插件内直连数据库。

## 10. 需要你拍板

1. dsh-java 侧统一用 RS256 OIDC token 吗？（决定 P0 是否可行）
2. 是否允许新增 `dsh-java/plugins/dsh-emis-plugin` 并改聚合 `pom.xml`/版本？
3. 敏感工具的默认 scope 策略（`binding:write` / `user:read` / 其他）？
4. P0 是否包含 `login_url`（涉及桌面端/前端跳转）还是只做鉴权工具？

# linlan-emis (BuddyOne) v1.1.2 编码任务清单

> 对应设计：`docs/1.1.2/design.md`；需求规格：`docs/1.1.2/spec.md`
> 版本性质：v1.1.2 是 FastAPI 复刻实现，与 Java v1.1.1 并存，共用 `emisdb_2.0` 表结构。
> 规模标记：S（半日）、M（1-2 日）、L（3-5 日）。
> 执行纪律：批次内可并行，批次间按依赖图串行；每批次 DoD 未达成不开下一批。

## 0. 开工前确认（不阻塞骨架）

| 编号 | 事项 | 负责人 | 完成标准 |
|---|---|---|---|
| T-00-01 | 读 Java 源码核对契约（design.md 8.3 Q2-Q6 已完成，复核即可） | 开发 | claim/Cookie/限流/掩码与 8.3 表一致 |
| T-00-02 | cPanel Python 3.12 app 可创建、`python_install` 可装纯 Python 包 | 运维 | 空壳 app + `/health` 可访问 |
| T-00-03 | `emisdb_2.0` 连接信息（环境变量）就绪，凭据不入仓库 | 运维 | `grep -rn "DB_Lldba\|明文口令" .` = 0 |
| T-00-04 | wayto.ai 独立库名确定（默认 `waytoai_wt2`） | 运维 | cPanel 已建库，`db_create` 返回 DSN |
| T-00-05 | `EMIS_JWT_SECRET`（≥32B）在两台应用间共享 | 运维 | 已注入 cPanel 环境变量，不落盘明文 |

---

## 1. 批次与任务

### FB0 契约基线（对应设计 B0）

| 编号 | 标题 | 对位 | 设计 | 文件 | 依赖 | 验证 | 规模 | DoD |
|---|---|---|---|---|---|---|---|---|
| T-FB0-01 | 契约 golden source 固化 | R-02/R-12 | §2.1, §7.2 | 新增 `fastapi/tests/contracts/golden/*.json`（从 Java 实跑采集） | T-00-01 | 文件比对 | M | 11 端点 golden response 齐备；TS contracts 未改 |
| T-FB0-02 | 错误码常量对齐 | R-02 | 附录B | 新增 `fastapi/app/errors.py` | T-FB0-01 | 单测 | S | 16 个联合码（含 40320）+ 5 个通用码逐值一致；以 TS contracts 为准 |
| T-FB0-03 | Pydantic 模型骨架 | R-02 | §3.3 | 新增 `fastapi/app/schemas.py` | T-FB0-01 | 类型检查 | M | Result/LoginRequest/RegisterRequest/LoginResponse/UserInfoResponse/ProviderStatusView/BindingView/BindResult 字段齐全，camelCase alias |

### FB1 骨架与数据层（对应设计 B1）

| 编号 | 标题 | 对位 | 设计 | 文件 | 依赖 | 验证 | 规模 | DoD |
|---|---|---|---|---|---|---|---|---|
| T-FB1-01 | 项目骨架与配置 | R-01 | §3.1 | `fastapi/app/{__init__,config,main}.py`、`wsgi.py`、`requirements.txt`、`.env.example` | T-00-02/03 | 启动 | M | `.env.example` 无真实值；`create_app()` 可构造；`/health` 200 |
| T-FB1-02 | DB 引擎与 ORM 映射 | R-04 | §4 | 新增 `fastapi/app/{database,models}.py` | T-FB1-01 | 集成 | M | 5 张表映射齐全；可读 Java 写入的 `emis_user` |
| T-FB1-03 | 环境变量校验 | R-01 | §4.1 | `config.py` + 单测 | T-FB1-01 | 单测 | S | 缺 `EMIS_DB_*`/`EMIS_JWT_SECRET` 启动失败并报变量名；secret<32B 失败 |
| T-FB1-04 | WSGI 适配 | R-11 | §6.2 | `wsgi.py` | T-FB1-01 | cPanel 部署 | S | `application` 可被 WSGI 加载；无 fork event loop 错误 |
| T-FB1-05 | 依赖锁定 | R-01 | §6.3 | `requirements.txt` | T-FB1-01 | 安装 | S | 全为纯 Python 包；cPanel `python_install` 成功 |

### FB2 账号认证（对应设计 B2）

| 编号 | 标题 | 对位 | 设计 | 文件 | 依赖 | 验证 | 规模 | DoD |
|---|---|---|---|---|---|---|---|---|
| T-FB2-01 | JWT 签发/验证 | R-03 | §5.1, 8.3 Q2 | 新增 `fastapi/app/security.py` + 单测 | FB1-03 | 单测 | M | claim 8 项齐全；HS256；24h；Java token 可被验证、FastAPI token 可被 Java 验 |
| T-FB2-02 | 身份上下文中间件 | R-03 | §7.1 | 新增 `fastapi/app/context.py`；改 `main.py` | FB2-01 | 单测 | M | ContextVar 按请求隔离；请求结束清除；`default-director=false` |
| T-FB2-03 | 限流器 | R-08 | 8.3 Q4 | 新增 `fastapi/app/ratelimit.py` + 单测 | FB1-01 | 单测 | M | 4 组阈值一致；第 6 次 register → 42900；不信任 XFF |
| T-FB2-04 | 本地审计写入 | R-10 | §7.2 | 新增 `fastapi/app/audit.py` | FB1-02 | 集成 | M | 登录成功/失败、注册、删除事件写 `emis_auth_audit`；subject 掩码 |
| T-FB2-05 | login 端点 | R-05 | §5.1 | 新增 `fastapi/app/routes/auth.py` | FB2-01/03/04 | 契约测试 | M | 200 `Result<LoginResponse>` 六字段；错误码一致；限流生效 |
| T-FB2-06 | register 端点 | R-05 | §5.2 | `routes/auth.py` | FB2-05 | 契约测试 | S | 请求 tenantId 被忽略，落 provisioning 默认租户 2；userName 冲突拒绝；审计写入 |
| T-FB2-07 | me 端点 | R-05 | §5.3 | `routes/auth.py` | FB2-02 | 契约测试 | S | 11 字段；时间格式 `yyyy-MM-ddTHH:mm:ss`；role≤2 |
| T-FB2-08 | 用户删除端点 | R-05 | §5.4 | `routes/auth.py` | FB2-02/04 | 契约测试 | S | role=0 校验；审计写入 |

### FB3 联合登录（对应设计 B3）

| 编号 | 标题 | 对位 | 设计 | 文件 | 依赖 | 验证 | 规模 | DoD |
|---|---|---|---|---|---|---|---|---|
| T-FB3-01 | state 存储与摘要 Cookie | R-07 | 8.3 Q3 | 新增 `fastapi/app/state.py` + 单测 | FB2-02 | 单测 | M | 一次性消费；TTL 10m；Cookie 名/值/Path/Max-Age/属性一致 |
| T-FB3-02 | 重定向白名单 | R-07 | §7.3 | 新增 `fastapi/app/redirect_whitelist.py` | FB1-01 | 单测 | S | 白名单外目标拒绝；开放重定向测试通过 |
| T-FB3-03 | PKCE 工具 | R-07 | §3.3 | `providers/github.py` + 单测 | FB3-01 | 单测 | S | verifier/challenge S256 与 Java `PkceUtil` 互操作 |
| T-FB3-04 | Provider 抽象与 GitHub 实现 | R-06 | §3.3 | `providers/{base,github}.py` | FB3-02/03 | 集成 | L | buildAuthorizeUrl 参数一致；code 换 token 正确；privateKeyLoaded 探测 |
| T-FB3-05 | 微信 Provider 实现 | R-06 | §3.3 | `providers/wechat.py` | FB3-04 | 集成 | M | unionid 校验；内置浏览器引导页 HTML |
| T-FB3-06 | authorize 端点 | R-06 | §6.1 | `routes/federated.py` | FB3-04/05、FB2-03 | 契约测试 | M | 302 + Location；微信 UA 返回 HTML；未知 provider 404；限流 20/min |
| T-FB3-07 | bind authorize 端点 | R-06 | §6.2 | `routes/federated.py` | FB3-06 | 契约测试 | S | 身份只从 ContextVar；state 模式 BIND |
| T-FB3-08 | callback 端点 | R-06 | §6.3 | `routes/federated.py` | FB3-06/07 | 契约测试 | L | state 校验、cancel、code 失效、redirect/json 双模式、unionid、审计 |
| T-FB3-09 | 绑定列表与解绑 | R-06 | §6.4 | `routes/federated.py` | FB3-08 | 契约测试 | M | subject 掩码；scope 校验；本人校验；40313 最后方式 |
| T-FB3-10 | providers 与微信引导 | R-06 | §6.4 | `routes/federated.py` | FB3-05 | 契约测试 | S | role=0；4 字段；微信 200 HTML + return 白名单 |
| T-FB3-11 | 联合审计写入 | R-10 | §7.2 | `routes/federated.py` + `audit.py` | FB3-08/09 | 集成 | M | 成功/失败均写 `emis_federated_audit`；subject 掩码 |

### FB4 集成与部署（对应设计 B4）

| 编号 | 标题 | 对位 | 设计 | 文件 | 依赖 | 验证 | 规模 | DoD |
|---|---|---|---|---|---|---|---|---|
| T-FB4-01 | cPanel 应用注册 | R-11 | §6.1 | cPanel `python_app` 配置 | FB1-04 | 部署 | M | `app_uri=/auth`；`/auth/api/auth/login` 200 |
| T-FB4-02 | wayto.ai 验 token 对接 | R-11 | §6.4 | wayto.ai `backend/auth.py`（另项目） | FB2-01、T-FB4-01 | 集成 | M | 共享 secret 验签成功；无 token 401；role 映射正确 |
| T-FB4-03 | 数据库隔离验证 | R-04 | §8.1 | 集成测试 | T-00-04 | 集成 | S | EMIS 与 wayto.ai 同实例不同库；互不写对方表 |
| T-FB4-04 | 契约一致性全量测试 | R-12 | §7.2 | `pytest tests/` | FB2、FB3 全部 | 测试 | L | C-01..C-10、D-01..D-04、I-01..I-05 全通过 |
| T-FB4-05 | 生产安全加固 | N-02 | §10 | `config.py`、`main.py` | FB4-01 | 人工 | S | debug 关；CORS 收紧；`/docs` 关闭或 basic auth |

### FB5 收口（对应设计 B5）

| 编号 | 标题 | 对位 | 依赖 | 验证 | 规模 | DoD |
|---|---|---|---|---|---|---|
| T-FB5-01 | 密钥与口令扫描 | N-02 | FB1–FB4 | grep 脚本 | S | 仓库 0 命中真实口令/密钥 |
| T-FB5-02 | Java 版回归确认 | 1.3 | 无 | `mvn -q test` | S | Java v1.1.1 测试全绿（未改 Java 代码） |
| T-FB5-03 | 发布说明 | — | FB4 全绿 | `docs/1.1.2/release-notes.md` | S | 变更、部署、回滚、已知限制齐全 |

---

## 2. 依赖图与关键路径

```
T-00-01..05（开工前确认）
    │
    ├── FB0 契约基线 ──────────────┐
    │                              │
    └── FB1 骨架与数据层 ──────────┤
              │                    │
              ├── FB2 账号认证 ◄────┘
              │       │
              │       ├── FB3 联合登录
              │       │
              └───────┴── FB4 集成与部署 ── FB5 收口
```

**关键路径**：T-00-03 → FB1-02（DB 映射）→ FB2-01（JWT）→ FB2-05（login）→ FB3-08（callback）→ FB4-04（全量契约测试）

**并行机会**：FB0 与 FB1 可并行；FB2 内部 T-FB2-03（限流）与 T-FB2-01/02 可并行；FB3 内部 GitHub/微信 Provider 可并行。

---

## 3. 三向矩阵（需求 → 任务 → 验收）

| 需求 | 任务 | 验收 |
|---|---|---|
| R-01 骨架与配置 | FB1-01/03/05 | D-01、N-02 |
| R-02 响应与错误码 | FB0-02/03 | C-02、C-03、C-04、C-05 |
| R-03 JWT 契约 | FB2-01/02 | C-06、I-01、I-02 |
| R-04 ORM 映射 | FB1-02 | D-01、D-02、D-04 |
| R-05 账号认证 4 端点 | FB2-05..08 | C-01、C-02、C-03、C-10 |
| R-06 联合登录 7 端点 | FB3-04..10 | C-01、C-07、C-10 |
| R-07 state/Cookie/PKCE | FB3-01/02/03 | C-07、C-10 |
| R-08 限流 | FB2-03 | C-08 |
| R-09 掩码 | FB0-02、FB3-09 | C-09 |
| R-10 审计 | FB2-04、FB3-11 | D-03 |
| R-11 cPanel + wayto.ai | FB1-04、FB4-01/02/03 | I-01..I-05 |
| R-12 契约测试 | FB0-01、FB4-04 | C-01..C-10 全通过 |

---

## 4. 发布清单（生产必检）

1. `EMIS_DB_URL` / `EMIS_DB_USERNAME` / `EMIS_DB_PASSWORD` 已注入 EMIS app，`emisdb_2.0` 可达。
2. wayto.ai 独立库（`waytoai_wt2`）已建，凭据独立注入，两库互不写。
3. `EMIS_JWT_SECRET` ≥32 字节，EMIS 与 wayto.ai 两侧值一致，已记录轮换窗口。
4. 仓库 `grep -rn "DB_Lldba\|明文口令\|BEGIN PRIVATE KEY" .` = 0 命中。
5. GitHub/微信 provider 的 client_secret 与 App 私钥经环境变量/0600 文件注入，不落仓库。
6. `/auth/api/auth/login` 200；`/auth/api/auth/federated/providers` 仅 role=0 可访问。
7. cPanel Python app 日志无 `event loop closed` / `fork` 相关错误（a2wsgi 适配正确）。
8. `/docs` 与 `/openapi.json` 已关闭或加 basic auth。
9. 11 个端点契约测试、D-01..D-04、I-01..I-05 全部通过。
10. Java v1.1.1 回归测试全绿（未修改 Java 代码）。

---

## 4.1 实施状态

| 批次 | 状态 | 完成日期 | 备注 |
|---|---|---|---|
| FB0 契约基线 | 未开始 | — | Q2-Q6 已在 design.md 8.3 确认 |
| FB1 骨架与数据层 | 未开始 | — | — |
| FB2 账号认证 | 未开始 | — | — |
| FB3 联合登录 | 未开始 | — | — |
| FB4 集成与部署 | 未开始 | — | — |
| FB5 收口 | 未开始 | — | — |

---

## 5. 统计

| 批次 | 任务数 | S | M | L |
|---|---|---|---|---|
| FB0 | 3 | 1 | 2 | 0 |
| FB1 | 5 | 3 | 2 | 0 |
| FB2 | 8 | 3 | 4 | 1 |
| FB3 | 11 | 4 | 4 | 3 |
| FB4 | 5 | 1 | 2 | 2 |
| FB5 | 3 | 3 | 0 | 0 |
| **合计** | **35** | **15** | **14** | **6** |

### 关键约束回顾

- 不复制/不修改 Java `backend/`（C1）
- 数据库 `emisdb_2.0` 共用表结构、同实例不同库（C2/C2.1/R4）
- 不写真实口令/密钥（C2.1、U-01）
- 不做 OIDC Provider（C7）
- 单实例部署（C4）
- TS contracts 为 golden source，不改（R-12）

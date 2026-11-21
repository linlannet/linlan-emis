# server/ — DeepSeek Harness 插件（暂停）

> 状态：临时骨架，**暂停实施**。最终定位是 **DeepSeek Harness（DSH）插件**，不是 Java 后端的 BFF/网关。
> 本目录同时是**唯一的 TypeScript 工程根**：根级 `package.json` / `pnpm-workspace.yaml` / `tsconfig.base.json` / `pnpm-lock.yaml` 均已收敛在此。

## 目录

```
server/
├── package.json              # pnpm workspace 根（@linlan/emis-api，Fastify 骨架）
├── pnpm-workspace.yaml       # packages/* + tests
├── tsconfig.base.json
├── pnpm-lock.yaml
├── src/                      # Fastify 骨架（临时，待 DSH 插件协议重做）
├── packages/contracts/       # 与 Java 对齐的 TS 契约
├── packages/api-core/        # TS 共享（HTTP 类型、租户上下文）
└── tests/                    # Vitest（health / 502）
```

## 命令

```bash
cd server
pnpm install
pnpm build && pnpm -r build     # API + 共享包
pnpm -r test                    # Vitest
```

## 决策（2026-11-19 起）

- 先完成 Java `backend/` 的 1.1.1（补丁 + scope + 服务客户端），稳定后再调整本目录。
- 现有 Fastify 代理代码仅用于验证 TS 工作区可运行，**不作为最终形态**；后续按 DSH 插件协议重做（工具调用、事件、权限、生命周期）。
- Java `backend/` 是 IAM 的唯一事实来源；本目录不得复制或分叉 IAM 业务。

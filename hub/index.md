# hub 域文档索引

> 控制面实现（Go + Gin + GORM + PG）。代码仓：<https://github.com/rouroumaibing/software-distribution-platform-hub>
> 状态判断一律以 [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md) 为准。
> **归属原则（修订，范围优先）**：横跨 ≥2 组件的文档整体归 `../shared/`——本域曾收纳的 DATA-MODEL / API-REFERENCE / DELETE-CONTRACT / ACCOUNT-PERMISSION-MODEL / KEYCLOAK / ADR-dispatch-durable-queue 六份横切文档已迁入 shared/（不拆分、不设主从）。

## hub 消费的跨组件文档（住户在 shared/）

| 文件 | 说明 |
| --- | --- |
| [DATA-MODEL.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DATA-MODEL.md) | 领域模型 + §6 下发与进展回收（§6.6 取消/重跑裁定）+ §7 授权模型 + §9 接入拓扑（§9.0 三层边界 / §9.11 自升级裁决） |
| [API-REFERENCE.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/API-REFERENCE.md) | REST API 权威端点清单 + old→new 映射 + 设计钢人论证 |
| [DELETE-CONTRACT.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DELETE-CONTRACT.md) | 删除契约：级联校验 + `409 + {reasons}` verdict |
| [ACCOUNT-PERMISSION-MODEL.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ACCOUNT-PERMISSION-MODEL.md) | 账号与权限规范：三条不动式 + 两层 RBAC + 审计 + 申请审批 + §12.1 实施裁定归档 |
| [KEYCLOAK.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/KEYCLOAK.md) | 认证子系统：keycloakx 子 chart + realm 预置 + 与 console/hub 交互 + 账号改密 |
| [ADR-dispatch-durable-queue.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ADR-dispatch-durable-queue.md) | 下发持久队列 ADR |
| [CROSS-COMPONENT-ALIGNMENT.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/CROSS-COMPONENT-ALIGNMENT.md) | 跨组件对齐总览（北极星 / 授权 / 执行模型 / 术语） |
| [runner-reflux-spec.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/runner-reflux-spec.md) | runner→hub 执行态回流协议（hub 为落库权威：ApplyStatus 扩展/身份帧对账/通知已读） |
| [install-upgrade-executor-design.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/install-upgrade-executor-design.md) | agent_ops install/upgrade 执行器（hub 派发放行 + 双对账终态判定） |
| [alerting-rules-design.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/alerting-rules-design.md) | 离线告警规则（hub gateway gauge 指标补齐 + 通知流注入） |
| [NETWORKING-GATEWAY.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/NETWORKING-GATEWAY.md) | 平台入口网关：Gateway 级资源归运行方/脚手架，本仓 chart 只带 hub/keycloak HTTPRoute + BackendTLSPolicy；部署顺序、WS 长连 Policy 入口与运维 |
| [VERSIONING.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/VERSIONING.md) | 版本号与制品包命名规范：SemVer 语法版本号 + 制品包 `{组件}_{版本}_{架构}_{北京时间（UTC+8）时间戳}.tar.gz`；版本身份与制品身份区分 |
| [features/object-storage-switch.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/object-storage-switch.md) | 制品存储抽象：文件系统默认 + 客户自备 S3 可插拔、平台设置中的管理员切换配置、凭据加密与热切换 |
| [features/run-retry-generation.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/run-retry-generation.md) | 任务重跑代际可见性 + per-run token 换发（#30）：UID 代际门、历史表、rerun/redispatch token 换发 |
| [features/default-entity-delete-guard.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/default-entity-delete-guard.md) | 三类默认实体删除保护：hub 403 拦截 + console 删除入口置灰 |
| [features/org-all-scope.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/org-all-scope.md) | 组织"All 级别"作用域：`org_members.org_id` NULL 通配行 + 授权期展开 |
| [features/permission-action-vocabulary.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/permission-action-vocabulary.md) | 权限点词表：三段式命名 + 通配能力 + 内置角色显式枚举 |

完整住户清单与维护纪律见 [shared/README.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/README.md)。

## hub 自有文档（单组件叙事）

| 文件 | 说明 |
| --- | --- |
| [STORY-hub-implementation.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/STORY-hub-implementation.md) | hub 控制面实现 Story |
| [STORY-BACKLOG.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/STORY-BACKLOG.md) | 实现 Backlog（B-01~B-21 + C-01~C-13）；**状态以 PLANS.md 为准，本表只记叙事** |
| [STORY-TEMPLATE.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/STORY-TEMPLATE.md) | Story 模板 |
| [user-stories.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/user-stories.md) | 用户故事（裁定已折进正文标记） |
| [features/coordination-design.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/features/coordination-design.md) | hub 协调框架设计（共享库租约两级选主：集群锁+实例锁；worker 注册心跳与分片映射重算；限流队列分片消费；优雅停止；业务经 ShardSource 挂接待裁定） |
| [assets/](https://github.com/rouroumaibing/software-distribution-platform-docs/tree/main/hub/assets) | 架构图源（png + 流水线.pptx，独立图源，未被 md 引用） |

## features/ 与 plans/（按需建立）

git 不跟踪空目录，且按「无内容不建壳」原则：目录在**首份内容落档时创建**，不预建空壳。`features/` 已随 coordination-design.md 落档创建；`plans/` 待首份实施计划落档时创建。已有 Story 若按 feature 拆分（如审批子系统、agent_ops 各自成篇），落 `features/`；活跃实施计划落 `plans/`。

## 跨域引用

- 前端消费侧：[console/index.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/index.md)
- runner 消费侧：[runner/index.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/runner/index.md)
- 全局状态：[plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md)

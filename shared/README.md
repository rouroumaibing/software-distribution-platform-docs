# shared/ — 跨组件文档（横跨 ≥2 组件的整体性内容）

> **入住判据（范围优先）**：内容横跨 ≥2 个组件（hub / console / 身份基础设施）即入住，**整体迁入、不拆分、不设主从**——不以"变更权威在谁"为由留在某组件目录下。各概念的**行为权威仍在实现它的代码**，文档内保留的「权威实现在 hub」等标注是事实陈述，不是归属主张。
>
> 目录位置表达的是**文档的治理范围主张**（这份内容属于整个平台），不是变更流程的镜像。防腐不靠位置，靠本 README 的维护纪律 + PLANS.md / DONE.md 指针协议 + 各域 index 交叉引用。

## 当前住户

### 跨组件规范

| 文件 | 横跨范围 |
| --- | --- |
| [CROSS-COMPONENT-ALIGNMENT.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/CROSS-COMPONENT-ALIGNMENT.md) | 北极星 / 授权 / 执行模型 / 三层边界 / 术语 / 接入层对齐视图 |
| [ACCOUNT-PERMISSION-MODEL.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ACCOUNT-PERMISSION-MODEL.md) | 权限与审批：三条不动式（KC 身份 / hub 强制 / console 展示） |
| [ACCESS-CONTROL.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ACCESS-CONTROL.md) | 访问控制：用户/用户组/组织 + L1 / L2 双层角色 + K8s RBAC 授权层（CRB 下发、kubeconfig 签发与吊销） |
| [AUTH-ARCHITECTURE.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/AUTH-ARCHITECTURE.md) | 认证架构：OIDC / 会话 / 首登改密闭环 |
| [KEYCLOAK.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/KEYCLOAK.md) | 认证子系统：keycloakx 子 chart + realm 预置 + console/hub 交互 + 账号改密 |
| [invariants.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/invariants.md) | 平台不变量（必须始终成立的约束） |
| [DATA-MODEL.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DATA-MODEL.md) | 领域/数据模型：hub 写、console 读；含执行/授权模型与接入拓扑 |
| [API-REFERENCE.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/API-REFERENCE.md) | REST 端点契约：hub 实现、console 消费 |
| [DELETE-CONTRACT.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DELETE-CONTRACT.md) | 删除契约：console 入口 + hub 级联校验（`409 + {reasons}`） |
| [FUNCTION-NAMING.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/FUNCTION-NAMING.md) | 函数命名规则（Go / TypeScript / Python 语言格式映射） |
| [VERSIONING.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/VERSIONING.md) | 版本号与制品包命名规范 |
| [BUILD-TOOLCHAIN.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/BUILD-TOOLCHAIN.md) | 镜像构建工具链版本要求（containerd 路线）、build.sh 行为要点、mirrors 配置 |
| [ADR-dispatch-durable-queue.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ADR-dispatch-durable-queue.md) | 下发机制 ADR：`dispatch_jobs` 耐久执行队列为 exec 唯一通道（控制指令不入队）+ 线协议类型一致性约定 |
| [ADR-0003-image-supply-chain.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ADR-0003-image-supply-chain.md) | 第三方镜像供应路线：离线镜像 tar 备货 + goharbor 官方镜像源定向；hub 仓 `sdp-node-ops.sh stock` 为备货入口 |

### 部署与运维

| 文件 | 横跨范围 |
| --- | --- |
| [NETWORKING-GATEWAY.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/NETWORKING-GATEWAY.md) | 平台入口网关（Envoy Gateway / Gateway API）：资源边界、路由清单、Policy、部署顺序 |
| [CERTIFICATES.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/CERTIFICATES.md) | 平台 TLS 证书：生成器（真源 hub 仓 `scripts/cert-build/`）+ 各组件 secret 引用契约 |
| [certificate-lifecycle.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/certificate-lifecycle.md) | 证书生命周期：自签续期（check / renew + CA key 保管）与正规 CA 替换步骤 |
| [backup-restore.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/backup-restore.md) | 备份与恢复：制品 + PG 元数据 + 证书 secrets，远端目标三形态（none / ssh / s3） |
| [alerting-rules-design.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/alerting-rules-design.md) | 告警规则设计：规则集与 exec 路径对齐（[hub#40](https://github.com/rouroumaibing/software-distribution-platform-hub/issues/40)） |

### feature 规格（`features/`）

| 文件 | 横跨范围 |
| --- | --- |
| [features/object-storage-switch.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/object-storage-switch.md) | 制品存储抽象：文件系统默认 + S3 兼容存储可插拔 + 管理员切换；凭据加密与热切换 |
| [features/registry-replaceable.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/registry-replaceable.md) | 镜像仓库可替换：harbor 为默认但非强制 |
| [features/run-retry-generation.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/run-retry-generation.md) | 任务重跑代际可见性 + per-run token 换发 |
| [features/run-governance.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/run-governance.md) | 运行治理：取消 / 重跑 / 相位策略 |
| [features/run-initiator-identity.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/run-initiator-identity.md) | 「我发起的」身份归属 + 自审豁免：`*_sub` 身份快照列、认证层注入、服务主体 |
| [features/approval-assignee-identity.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/approval-assignee-identity.md) | 待我审批身份过滤 + Dashboard 三卡 |
| [features/notifications.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/notifications.md) | 通知中心：待审批运行聚合为铃铛通知流 |
| [features/user-group-delete.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/user-group-delete.md) | 用户/用户组删除：目录代理 DELETE 路由、级联清理、console 删除入口 |
| [features/default-entity-delete-guard.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/default-entity-delete-guard.md) | 三类默认实体删除保护：hub 403 + console 置灰 |
| [features/org-all-scope.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/org-all-scope.md) | 组织「All 级别」作用域：`org_members.org_id` NULL 通配行 |
| [features/permission-action-vocabulary.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/permission-action-vocabulary.md) | 权限点词表：三段式命名、通配能力、内置角色枚举 |
| [features/target-access-modes.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/target-access-modes.md) | 目标接入模式（test / exec 两态） |
| [features/backend-tls.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/backend-tls.md) | 后端 TLS：hub svc 链信任与 BackendTLSPolicy |
| [features/api-edge-hardening.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/api-edge-hardening.md) | API 边缘加固：限流 / CORS / 审计 / body 上限 |

### 治理权威

| 文件 | 横跨范围 |
| --- | --- |
| [governance/redlines.base.yaml](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/governance/redlines.base.yaml) + [sync.py](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/governance/sync.py) | 各仓 harness redlines 的同构键权威源与同步脚本 |
| [governance/CONTRACT-GATE-FEEDBACK.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/governance/CONTRACT-GATE-FEEDBACK.md) | 契约 gate 漏检回流记录 |
| [pins/console.pin](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/pins/console.pin) · [pins/hub.pin](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/pins/hub.pin) | 本仓 CI 跨仓检出点（完整 SHA） |

### 档案（决策记录 / 历史论证，只追加）

| 文件 | 性质 |
| --- | --- |
| [ADR-0001-runner-first-connect-enrollment.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ADR-0001-runner-first-connect-enrollment.md) | **Superseded**：runner 首连自注册 |
| [ADR-0002-runner-install-bootstrap.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ADR-0002-runner-install-bootstrap.md) | **Superseded**：runner 安装引导 join-bundle |
| [E2E-THREE-PIPELINES-2026-09-26.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/E2E-THREE-PIPELINES-2026-09-26.md) | 三流水线 E2E 记录与 G-1 ~ G-14 缺口登记（编号落点见 ID-INDEX） |
| [ACCOUNT-PERMISSION-STEELMAN-2026-10-27.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ACCOUNT-PERMISSION-STEELMAN-2026-10-27.md) | 权限模型钢人论证记录 |
| [IDENTITY-RENAME-ADMIN-VIEWER.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/IDENTITY-RENAME-ADMIN-VIEWER.md) | admin / viewer 角色改名迁移记录 |

## 维护纪律

- 住户文件**整体维护**：修改时直接改 shared/ 下的文件，禁止为"某组件视角"另拆副本（单组件视角的内容写进该组件自己的 STORY / feature 文档并互链）。
- 各域 `index.md` 必须交叉引用被本域消费的住户文件。
- 状态判断一律以 [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md) 为准；住户文件不自持状态标记。
- 若某住户日后收敛为单组件内容（横跨不再成立），迁回该域并在本 README 记录一笔。

## 不入住（单组件内容）

- `hub/STORY-*` / `user-stories.md`：hub 实现叙事。
- `console/features/*`：前端既成设计事实。

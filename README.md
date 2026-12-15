# software-distribution-platform-docs

软件发布平台 · **统一设计文档库**（设计文档的单一真相源）

## 1. 本仓库与三个代码仓库的关系

平台由三个**相互独立的 git 仓库**组成，各自只管自己的**代码**；设计文档统一收口到本仓库。

| 仓库                                        | 仓库地址（代码库级别）                                                               | 角色                                               | 设计文档现归属       |
| ----------------------------------------- | ------------------------------------------------------------------------- | ------------------------------------------------ | ------------- |
| `software-distribution-platform-console`  | <https://github.com/rouroumaibing/software-distribution-platform-console> | 前端控制台（Vue3 + Pinia + Vue Router + OIDC/Keycloak） | 本库 `console/` |
| `software-distribution-platform-hub`      | <https://github.com/rouroumaibing/software-distribution-platform-hub>     | 控制面 / 领域模型 / 数据模型 / API（Go）                      | 本库 `hub/`     |
| `software-distribution-platform-runner`   | <https://github.com/rouroumaibing/software-distribution-platform-runner>  | 执行器（接收 hub 下发 → k8s CRD → 任务执行 → 状态回写）           | 本库 `runner/`  |
| `software-distribution-platform-docs`（本库） | <https://github.com/rouroumaibing/software-distribution-platform-docs>    | 设计文档单一真相源                                        | ——            |
| `software-distribution-platform-example`   | <https://github.com/rouroumaibing/software-distribution-platform-example> | 案例库（示例软件构建与部署样例；可经平台发布，也可直接 k8s 部署）          | 独立仓库，本库不纳入    |

- **本库只放设计文档**，不放代码。
- hub 仓库 `docs/` 根下的 `docs.go` / `swagger.json` / `swagger.yaml` 是 swaggo **自动生成的 API 文档，非设计文档**，仍留在 hub 仓库，不纳入本库。
- 设计文档的修改只在本库进行；三个组件仓库的旧 `docs/design/` 仅保留指针指回本仓库、不再承载内容（单一真相源原则，防止双源漂移）。

## 2. 代码库级别关联（Directory ↔ Repository）

跨文档引用一律使用各仓库的 GitHub 链接（blob 路径），**不使用相对路径（`../`）或绝对文件路径**。

| 本库目录             | 对应代码仓库                                                                    | 说明           |
| ---------------- | ------------------------------------------------------------------------- | ------------ |
| `console/`       | <https://github.com/rouroumaibing/software-distribution-platform-console> | 前端代码仓库       |
| `hub/`           | <https://github.com/rouroumaibing/software-distribution-platform-hub>     | 控制面代码仓库      |
| `runner/`        | <https://github.com/rouroumaibing/software-distribution-platform-runner>  | 执行器代码仓库      |
| （本库根 / `plans/`） | <https://github.com/rouroumaibing/software-distribution-platform-docs>    | 统一设计文档仓库（本库） |

常用文档的 GitHub 链接：

- console 设计文档：<https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/CONSOLE-UI-DESIGN.md>
- hub 数据模型：<https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DATA-MODEL.md>
- runner 实现 Story：<https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/runner/STORY-runner-implementation.md>
- hub 控制面 Story：<https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/STORY-hub-implementation.md>
- hub Backlog：<https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/STORY-BACKLOG.md>
- hub 下发队列 ADR：<https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ADR-dispatch-durable-queue.md>
- 平台状态权威：未落地 = <https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md>；已落地 = <https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/DONE.md>

## 3. 目录结构

> 本节只列各域入口与全仓入口；具体文件清单以各域 `index.md` / `shared/README.md` 为准，状态以 `plans/PLANS.md`（未落地）/ `plans/DONE.md`（已落地）为准。

```
software-distribution-platform-docs/
├── README.md                      # 本索引 + 文档体系规则（§6）
├── TERMINOLOGY.md                 # 术语规范（全仓唯一入口）
├── ID-INDEX.md                    # 编号 → 权威文件映射（全仓唯一入口）
├── console/
│   ├── index.md                   # console 域入口索引
│   └── features/                  # 前端既成设计事实（一主题一文件）
├── hub/
│   ├── index.md                   # hub 域入口索引
│   ├── features/                  # hub 既成设计事实（一主题一文件）
│   └── STORY-BACKLOG.md           # B-/C- 编号定义
├── runner/
│   ├── index.md                   # runner 域入口索引
│   └── features/                  # runner 既成设计事实（一主题一文件）
├── shared/
│   └── README.md                  # 跨组件文档目录（住户清单权威）
└── plans/
    ├── PLANS.md                  # 未落地状态权威（#N / O-N 编号登记）+ 刻意不做
    ├── DONE.md                   # 已落地清单（域级，含证据落点）
    ├── CLOUD-GATE-CHECKLIST.md    # 云上验收 gate 待确认清单（执行编排）
    ├── audits/                    # 历史审计 / 探索记录归档（结论已迁域文档）
    └── ...                        # 其余 GAP / 审计 / 测试清单文档（完整清单见下方索引表）
```

> **E2E 验收脚本**（e2e-smoke.sh / e2e-cancel-rerun.sh / e2e-canary.sh / e2e-coordination.sh）：已全部转译 pytest 仓用例（api/ssh 层，见 `TestCase/api/` 与 `TestCase/ssh/`）；env 仓已退役，真源 env 仓 `test/` 的历史表述见各域文档变更历史。

> **已删档的历史计划文档**（设计信息已迁入各域文档，git 历史可查）：`UNIMPLEMENTED-MODULES-PLAN.md`（批次记录 → 钢人裁定迁 APM §12.1 / DATA-MODEL §6.6·§9.11 / DELETE-CONTRACT §6.6-5）、`PENDING-TASKS-AUDIT-2026-09-23.md`（净结论 → STATUS）、`E2E-VERIFY-PLAN.md`（P6 → DATA-MODEL §9.11）、`ACCOUNT-PERMISSION-DECISIONS.md`（D1–D6 结论 → APM §12）。旧引用中的 §x.y 编号均指删档文档章节；编号映射见 ID-INDEX.md。

> **已删档的历史论证文档**（git 历史可查）：STEELMAN-ADR2-LEFTOVERS-2026-10-22（#1 已落码 → `runner/features/per-target-auth.md`；#2 → PLANS.md #29、#3 → PLANS.md #35）、UNIMPLEMENTED-ANALYSIS-2026-10-23（裁定被 2026-10-26 反转取代 → O-34~O-41 已全部落地，见 `plans/DONE.md` §1）。`old/` 目录与 `plans/STATUS.md` 均于 2026-12-08 删档：STATUS 拆分为 `PLANS.md`（未落地）+ `DONE.md`（已落地）。

## 4. 文档索引

| 文件（GitHub 链接）                                                                                                                                                 | 组件      | 核心内容                | 关键章节                                                             |
| ------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------- | ------------------- | ---------------------------------------------------------------- |
| [TERMINOLOGY.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/TERMINOLOGY.md) | 跨组件 | **术语规范**：Environment 四义 / target·agent·runner 映射 / Service·component·组件 / Release·Deploy·Rollout·Canary / pipeline run·task·job | —— |
| [ID-INDEX.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/ID-INDEX.md) | 跨组件 | **编号 → 权威文件映射**：B-/C-/N-/G-/O-/§ 编号族与高频单号落点 | —— |
| [console/index.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/index.md) | console | **console 域入口索引**（事实源 stub / features / plans / 跨域引用） | —— |
| [console/CONSOLE-UI-DESIGN.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/CONSOLE-UI-DESIGN.md) | console | **前端设计唯一事实源（索引 stub）**：§0 文档边界与章节约定 + §0.4 章节→文件映射；修订史见文末「变更历史」 | §1 目标/4 类流水线模式 → `features/ui-01`、§5 IA → `ui-03`、§6 执行模型 → `ui-04`、§7.9 权限 UX → `ui-05`、§8.2 四态 → `ui-06`、§10.2/§10.3 验收 → `ui-08` |
| [console/CONSOLE-UI-prototype.html](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/CONSOLE-UI-prototype.html)                           | console | IA v3 可交互原型         | ——                                                               |
| [hub/index.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/index.md) | hub | **hub 域入口索引**（自有 Story + 消费的 shared 住户清单 + 按需建立 features/plans 的约定） | —— |
| [shared/DATA-MODEL.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DATA-MODEL.md)                                         | 跨组件 | 领域关系链 + 执行/授权模型（hub 写 / runner 写 / console 读）     | §6 下发与进展回收（含 §6.6 取消/重跑裁定）、§7 授权模型、§9 接入拓扑（§9.11 平台自身升级裁决） |
| [shared/API-REFERENCE.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/API-REFERENCE.md) | 跨组件 | **REST API 权威端点清单** + old→new 映射 + 设计钢人论证 | 全部 hub 端点（按资源分组）、old 接口组成、合理性论证 |
| [shared/features/object-storage-switch.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/object-storage-switch.md) | 跨组件 | **制品存储抽象规格**：文件系统默认（PVC/RWX）+ 客户自备 S3 兼容存储可插拔、两阶段上传、统一下载（302/流式）、GC 生命周期、凭据加密与热切换 | §4 Store 接口 / §6 FS 要点 / §8 上传 / §9 下载 / §11 GC |
| [shared/features/run-retry-generation.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/run-retry-generation.md) | 跨组件 | **任务重跑代际可见性 + per-run token 换发**（hub issue #30）：UID 代际门、`task_run_attempts` 历史表、rerun/redispatch token 换发 | §1 问题陈述 / §2 设计决策 D1–D6 / §8 实施清单 |
| [shared/features/default-entity-delete-guard.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/default-entity-delete-guard.md) | 跨组件 | **三类默认实体删除保护**：hub 403 拦截 + console 删除入口置灰 | §1 流程拆解 / §2 真源裁定 |
| [shared/features/org-all-scope.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/org-all-scope.md) | 跨组件 | **组织"All 级别"作用域**：`org_members.org_id` NULL 通配行 + 授权期展开 | §0 结论 / §2 设计裁定 |
| [shared/features/permission-action-vocabulary.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/permission-action-vocabulary.md) | 跨组件 | **权限点词表（服务 → 资源 → 动作）**：三段式命名、通配能力、内置角色显式枚举 | §1 决策记录 / §2 命名规约 |
| [shared/DELETE-CONTRACT.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DELETE-CONTRACT.md) | 跨组件 | **删除端点行为契约：级联校验 + `409 + {reasons}` verdict** | §0 总则 / §1 服务树节点删除（N-15）/ §2 流水线删除（N-5）/ §3 验证 gate / §4 后端实现计划 / §6 双向钢人 + 拍板决策（含 §6.6-5 GC 裁定） |
| [shared/ACCOUNT-PERMISSION-MODEL.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ACCOUNT-PERMISSION-MODEL.md) | 跨组件 | **账号与权限规范（治理三端）** | §0 三条不动式 / §2 token 读什么 / §3 资源归属单表 / §5 RBAC 引擎与 Casbin 边界 / §7 审批与到期回收 / §10 现状对账 / §12 决策状态 + §12.1 实施裁定归档 |
| [shared/KEYCLOAK.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/KEYCLOAK.md) | 跨组件 | **认证子系统：keycloakx 子 chart + realm 预置** | §1 来源 / §2 本地共存 / §3 参数透传 / §4 安装步骤 / §5 realm 预置 / §6 与 console·hub 交互 / §7 账号改密 |
| [shared/NETWORKING-GATEWAY.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/NETWORKING-GATEWAY.md) | 跨组件 | **平台入口网关（Envoy Gateway / Gateway API）**：控制面/数据面、资源模型与职责分工、双环境入口形态、资产边界、三仓路由清单、Policy 现状、部署顺序与运维 | §1 角色 / §3 双环境形态 / §4 资产边界 / §5 路由清单 / §6 Policy 映射 / §7 部署顺序与运维 |
| [shared/ADR-dispatch-durable-queue.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ADR-dispatch-durable-queue.md)         | 跨组件 | 下发持久队列 ADR（hub↔runner 线协议）          | ——                                                               |
| [shared/CROSS-COMPONENT-ALIGNMENT.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/CROSS-COMPONENT-ALIGNMENT.md) | 跨组件 | **跨组件对齐总览**（北极星 / 授权 G7 / 执行模型 / 三层边界 / 术语 / 接入） | 六块对齐内容 + 逐条权威落点 + 同步纪律 |
| [hub/STORY-hub-implementation.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/STORY-hub-implementation.md)             | hub     | hub 控制面实现 Story     | ——                                                               |
| [hub/STORY-BACKLOG.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/STORY-BACKLOG.md)                                   | hub     | 实现 Backlog（B-01~B-21 + 补充 C-01~C-13；编号映射见 ID-INDEX.md） | ——                                                               |
| [hub/STORY-TEMPLATE.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/STORY-TEMPLATE.md)                                 | hub     | Story 模板            | ——                                                               |
| [hub/user-stories.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/user-stories.md)                                     | hub     | 用户故事                | ——                                                               |
| [runner/index.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/runner/index.md) | runner  | **runner 域入口索引** | —— |
| [runner/STORY-runner-implementation.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/runner/STORY-runner-implementation.md) | runner  | runner 实现 Story     | §4.2.3 kubebuilder 安装、§4.3 任务处理/DAG 推进、§4.4 授权边界                 |
| [shared/BUILD-TOOLCHAIN.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/BUILD-TOOLCHAIN.md) | 跨组件 | **三组件镜像构建工具链版本要求**（containerd 路线） | §1 版本要求（nerdctl >= 2.x / buildkit >= v0.34）/ §2 build.sh 行为要点 / §3 buildkitd mirrors / §4 落地位置 |
| [shared/README.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/README.md) | 跨组件 | **跨组件文档目录**（判据：横跨 ≥2 组件整体迁入，不拆分、不设主从；住户清单以 shared/README.md 为准） | 住户清单 / 维护纪律 / 不入住说明 |
| [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md) | 跨组件 | **平台状态总览（唯一状态权威）**：已完成清单 / 未完成清单 / 刻意不做 | §1 已完成（hub/runner/console/跨组件验证）、§2 未完成（25 项，含性质与前置；云上验收专项执行清单见 `plans/CLOUD-GATE-CHECKLIST.md`）、§3 刻意不做 |
| [plans/console-ui-verification-testcases.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/console-ui-verification-testcases.md) | console | **UI 验证测试用例计划**：行为交互 / 五态异常 / 视觉基线 / 业务链路 38 例，逐条步骤+判据+证据落点 | §1 覆盖与 DoD / §3~§7 用例 / §8 批次 gate / §10 已知降级点 |
| [plans/audits/2026-archived-FIDELITY-KIND-VS-CLOUD-2026-10-09.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/audits/2026-archived-FIDELITY-KIND-VS-CLOUD-2026-10-09.md) | 跨组件 | 保真度差异清单 kind vs 云上（状态见 PLANS.md） | §1 差异项 / §2 收敛结论 |
| [plans/GAP-GATEWAY-POLICY-2026-10-26.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/GAP-GATEWAY-POLICY-2026-10-26.md) | 跨组件 | 网关流量策略余量 Gap 跟踪（WS 长连 idle timeout 显式化 + 云上 ELB 健康检查探针核实；PLANS.md O-42） | §1 缺口清单 / §2·§3 方案候选 / §4 验证 gate |
| [plans/HARBOR-REGISTRY-INTEGRATION-2026-09-28.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/HARBOR-REGISTRY-INTEGRATION-2026-09-28.md) | 跨组件 | Harbor 默认对接盘点（registry 可配置、harbor 非强制；①③收口；② Build→Harbor 留守 open） | §结论 默认 registry 全切 / §剩余 open 项 / §变更历史 |
| [plans/HARBOR-DEPENDENCY-GAP-2026-10-20.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/HARBOR-DEPENDENCY-GAP-2026-10-20.md) | 跨组件 | 镜像仓库可替换 Gap 跟踪（设计已定；实现改点 A–D 待落实，E 已完成） | §1 Gap 定义 / §3 分层盘点 / §5 改点清单 / §7 gate 总表 |
| [plans/audits/2026-archived-LOCAL-RUNTIME-ISSUES.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/audits/2026-archived-LOCAL-RUNTIME-ISSUES.md) | 跨组件 | 本地运行时问题排查与根因修复报告（启动期瞬态失败永久化根因；§10 为云上 gate P0-5 证据） | §2 问题清单与根因 / §3 修复记录 / §7 Status-Spec 机制隔离 / §10 对照实验 |
| [plans/audits/2026-archived-ONBOARDING-COGNITIVE-COST-AUDIT.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/audits/2026-archived-ONBOARDING-COGNITIVE-COST-AUDIT.md) | 跨组件 | 项目认知成本与可理解性审计（隐性依赖三类；含新人阅读路径与残余风险） | §2 高成本问题清单 / §3 简化方案 / §5 新人阅读路径 / §8 残余风险 |
| [plans/audits/2026-archived-QUALITY-GATE-3TOOLS-REPORT.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/audits/2026-archived-QUALITY-GATE-3TOOLS-REPORT.md) | 跨组件 | 三工具质量门核对报告（crapper/dryer/mutator；只读审计基线） | §2–§4 三工具结果 / §5 综合结论（测试盲区与未决项） |
| [shared/ADR-0001-runner-first-connect-enrollment.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ADR-0001-runner-first-connect-enrollment.md) | 跨组件 | Runner 首连自注册 ADR（跨 hub+runner 线协议） | —— |
| [shared/E2E-THREE-PIPELINES-2026-09-26.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/E2E-THREE-PIPELINES-2026-09-26.md) | 跨组件 | 三流水线整体 E2E 权威记录（场景/流程/缺口 G-1~G-14） | §9 缺口修复 |
| [shared/ADR-0002-runner-install-bootstrap.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ADR-0002-runner-install-bootstrap.md) | 跨组件 | Runner 安装引导 ADR（join-bundle API：网关 URL + CA 信任根 + enroll token 一次性下发，安装数据收编为 hub 能力） | §2 备选方案与双向钢人 / §6 遗留项 |
| [shared/runner-reflux-spec.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/runner-reflux-spec.md) | 跨组件 | runner→hub 执行态回流协议设计（灰度权重/产物/agent_version/通知已读）：runner 发、hub 落、console 消费 | §3–§6 各缺口设计 / §12 变更历史 |
| [shared/install-upgrade-executor-design.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/install-upgrade-executor-design.md) | 跨组件 | agent_ops install/upgrade 执行器设计（runner 自升级 Job + hub enroll 对账，台账终态闭环） | §2 设计逻辑 / §7 变更历史 |
| [shared/alerting-rules-design.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/alerting-rules-design.md) | 跨组件 | 集群离线告警规则设计（hub/runner 指标 → Prometheus rules → 通知流） | §3 核心数据结构/接口定义 / §5 变更历史 |
| [shared/backup-restore.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/backup-restore.md) | 跨组件 | 备份与恢复（O-26）：制品（主）+ PG 元数据 + 证书 secrets，远端目标三形态（none/ssh/s3） | §2 备份对象与形态 / §3 远端目标 / §5 变更历史 |
| [shared/certificate-lifecycle.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/certificate-lifecycle.md) | 跨组件 | 证书生命周期（O-27/O-29）：自签续期 + 正规 CA 替换权威步骤（公网入口替换、后端 svc 链保持自签） | §2 自签续期 / §3 正规 CA 替换 / §5 变更历史 |
| [shared/VERSIONING.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/VERSIONING.md) | 跨组件 | **平台版本号与制品包命名规范**（SemVer 语法版本号 + 制品包 `{组件}_{版本}_{架构}_{北京时间（UTC+8）时间戳}.tar.gz`） | §1 版本号规则 / §2 制品包命名规则 / §3 版本身份与制品身份 |
| [shared/FUNCTION-NAMING.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/FUNCTION-NAMING.md) | 跨组件 | **函数命名规则**（跨 hub/runner Go、console TS、pytest/testkit Python 的统一编码约定） | §1 核心原则 / §2 命名内容 / §3 词汇与一致性 / §5 语言格式（三仓映射）/ §6 要避免的 / §7 快速自检 |

## 5. 跨组件对齐（重点：跨组件概念必须保持一致）

整体目标（北极星）/ 授权模型（G7）/ 执行模型与进展回收 / 三层边界与部署形态 / 术语消歧 / 目标接入六块对齐内容的**完整视图 → [shared/CROSS-COMPONENT-ALIGNMENT.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/CROSS-COMPONENT-ALIGNMENT.md)**（自本节迁入——横跨三组件、无单一变更权威，是 shared/ 首位住户）。

同步纪律：修改任一对齐概念时，**先改各域权威文档，再同步 shared 对齐视图**；两边不一致时以各域权威文档为准。

## 6. 文档组织与体系规则

- 设计文档已从三个组件仓库的 `docs/design/` 统一收口到本仓库，作为**单一真源**；本库只放设计文档，不放代码。
- 文档内部互引统一使用 GitHub blob 链接（代码库级别），不使用相对路径或绝对文件路径。
- `hub/assets/` 下的架构图源（9 png + 1 pptx）为**独立图源（待接入，可选）**，当前未被任何 md 引用；具体文件名见 hub/assets/ 目录。后续接入到 DATA-MODEL / hub STORY 等文档时再补引用，避免静默腐烂。

### 6.1 文档形态论（定稿）

> 计划文档天然腐烂（描述"应该是什么"，会过时）；设计文档描述既成事实，不腐烂。目录结构按此分拣，**放错目录一眼可见**。

| 层 | 位置 | 收什么 | 追加/维护纪律 |
| --- | --- | --- | --- |
| 全局状态权威（未落地） | `plans/PLANS.md` | 未完成登记（`#N` / `O-N` 编号，含双向钢人结论）+ 刻意不做裁定；**唯一未完成状态权威** | 先改 PLANS.md 再动域文档；域文档不自持状态标记 |
| 全局状态权威（已落地） | `plans/DONE.md` | 已落地清单（域级一行 + 证据落点，【未运行验证】显式标注）；**唯一完成状态权威** | 验收 gate 全闭才移入；行为规格不在本文件 |
| feature | `<域>/features/` | 已完成/既成事实的设计文档，**一主题一文件** | 各自**只追加**，禁止改写历史段落 |
| 活跃计划 | `<域>/plans/` | 只收**带实质设计内容的进行中计划**（有实施路径与验收 Gate） | 收口后归档/删除，结论迁 feature 文件 |
| 裸待办 | 仅 PLANS.md | 无设计内容的待办条目 | **禁止**为待办建文档；开工且产生设计内容后才建 plans/ 文件 |
| 真全局文档 | `shared/` | 横跨 ≥2 组件的跨组件文档（整体迁入，不拆分、不设主从） | 判据与住户清单见 `shared/README.md`；住户数不在本表维护（详见 shared/README） |

### 6.2 归属原则：范围优先（第二次修订）

- **判据 = 治理范围**：内容横跨 ≥2 个组件（hub / console / runner / 身份基础设施）的文档，**整体迁入 `shared/`**，不以"变更权威在谁"为由留在某组件目录下，也**不做契约/实现拆分、不设主从**。
- 归属判据 = **治理范围**（旧判据「无单一变更权威才入住」不适用）：权限 / 删除 / 数据模型等虽由 hub 代码先行变更，但治理的是三端行为，按范围判据归 shared/。裁定全程与代价确认（跨目录耦合被明确接受、判据终局）见 [shared/README.md §判据裁定记录](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/README.md)。
- 各概念的**行为权威仍在实现它的代码**（权限强制点在 hub、schema SSOT=AutoMigrate 等）——文档内的「权威实现在 hub」标注是事实陈述，不是归属主张。
- 每域 `index.md` 是该域唯一入口页：收录本域自有文档 + 本域消费的 shared 住户交叉引用。域内文档增删必须同步 index。

### 6.3 大文件拆分先例（CONSOLE-UI-DESIGN）

1686 行单文件超出可解析上限 → 按章节拆入 `console/features/`（`ui-01`~`ui-11`），原文件保留为**索引 stub**（§0 文档边界与章节约定 + §0.4 章节→文件映射；修订史见文末「变更历史」）。拆分三原则：**章节号全局唯一且不变**（外部文本引用 `§N.x` 仍有效）、**外部引用落点不变**（stub 文件名保留）、**只追加铁律随文件下放**。后续大文件（>1000 行）达阈值时照此办理。

# 术语规范（TERMINOLOGY）

> 本文是平台术语的规范用词表，只记录现状。每个词的权威定义仍在其所属文档，本文给全限定名与落点指针。
> 引用术语时写全限定名，不裸用「环境」「组件」「目标」等单字词。

## 1. Environment 的四个含义

「环境」在平台内有四个互不等价的含义，必须按语境写全限定名。

| 规范用词 | 现状定义 | 权威落点 |
| --- | --- | --- |
| **pipeline environment**（流水线环境） | 领域对象 `environments`：挂在组件下的一行，绑定 `namespace` + `access`（`kubeconfig` / `ssh`）+ `access_config`（凭据引用），是流水线运行级参数 `environmentId` 的指向对象，也是**唯一的对接单元**（D-15）。dev / test / prod 在这里是用途区分，不是平台运行环境。 | `shared/DATA-MODEL.md` §9.0 术语消歧表「环境」含义 A、§9.2（`pipeline_runs.environment_id` NOT NULL） |
| **production target flag**（生产目标标记） | 平台级策略标记：按「目标是否关联了 production 类型环境」判定，命中则生产强审批 fail-closed，返回 `409 + reasons`（`ERR.08409005`）。不是一条环境记录，也不是部署目标本身。 | hub `run/service/production_guard.go`、`environment/repository.ProductionTargets`；编号 B-11 见 `hub/STORY-BACKLOG.md` §1；E2E 反向用例见 `shared/E2E-THREE-PIPELINES-2026-09-26.md` §3.5-4 |
| **EnvironmentType**（环境类型枚举） | 协议枚举 `EnvironmentType`（`dev/test/staging/prod/canary/bluegreen`）与 `IsValidEnvironment`，用于 spec 层标注任务运行环境；与 `environments` 表行不是同一层概念。 | hub `internal/runner/exec/api/v1/pipelinerun_types.go`；编号 C-13 见 `hub/STORY-BACKLOG.md` §3 |
| **deployment env**（部署环境） | 运维概念：本机 Docker Desktop K8s 与云上托管 K8s 两套部署拓扑，含各自的镜像仓库、网关、DNS、证书链路。不是领域对象。 | 部署入口与配置真源：pytest 仓 `config.yaml` + `node_pool.yaml`；证书链路见 `shared/CERTIFICATES.md` |

写法约定：裸「环境」→ 写 `pipeline environment`；裸「生产环境」→ 按语境写 `production target flag`（策略判定）或 `production pipeline environment`（领域对象）；讲本地/云上部署时写 `deployment env`。

## 2. target / agent / runner 硬映射

| 词 | 规范所指 | 权威落点 |
| --- | --- | --- |
| **target（目标）** | `targets` 表的一行注册记录，即一个被管对象；`targetKind` = `k8s` 或 `host`，console 菜单名为「接入管理」。指被纳管对象时一律写「目标（Target）」，不写「集群」；K8s 技术词（`ClusterRole` / `ClusterIP` 等）保留「集群」。 | `shared/DATA-MODEL.md` §9.0 术语消歧表「目标」「集群」、§9.1 |
| **agent（代理进程）** | **已退役**：原指 runner 出站回连 hub 的常驻进程（`agent_version` / 心跳 / enroll）。agent 接入模型随 runner 仓 Archive 整体删除，现行无常驻代理进程；`access_mode=agent` 与 `environments.access=agent` 在 service 边界被拒（400），常量已删；`targets` 的 `agent_version` / `last_heartbeat_at` 两列已随 hub#102 物理删除（migrations/0030）。 | `shared/DATA-MODEL.md` §9.9（接入编排退役）；`shared/features/target-access-modes.md` §2 |
| **runner（执行器）** | 执行体二进制 / 镜像名（`software-distribution-platform-runner`，制品名长期不变）。源码在 hub `internal/runner/exec/`，由 hub 拉起为一次性 Job 容器执行 DAG 后退出，不再独立部署。文档统一用 `runner` / `exec` 指代执行体与执行通道。 | `hub/features/exec-architecture.md` |
| **access（接入通道）** | 平台怎么够到环境：现行两态 `kubeconfig` / `ssh`，凭据归 hub 侧（`credentials` 表，task-scoped Secret 挂进 Job）。`environments.access` 两态必填（kubeconfig \| ssh），无默认值，`agent` 400。 | `shared/features/target-access-modes.md`；`hub/features/exec-architecture.md` §2.3 |

硬映射一句话：**target = 注册行 / runner = 一次性执行体 / access = 通道**。`agent` 一词仅存于历史记录与存量列名。

## 3. Service / component / 组件

| 词 | 规范所指 | 权威落点 |
| --- | --- | --- |
| **components（组件）** | 领域对象 `components`：服务树叶子，绑定一个 git 仓库；文档统一写 `components（组件）`。 | `shared/DATA-MODEL.md` §9.0 术语消歧表「组件」、§1 |
| **service（服务）** | 服务树中的中间节点（`services`），恒属于一个服务群。代码里 `service` 同时是架构层包名（如 `hub/internal/catalog/service`），为避免同形歧义，catalog 应用层类型命名为 `Catalog`；引用时写「服务（service，服务树节点）」或「service 包（架构层）」。 | `shared/DATA-MODEL.md` §1；`shared/ACCOUNT-PERMISSION-MODEL.md` |
| **service group（服务群）** | 服务树的**根**（`service_groups`），独立资源，经 `org_id` 归属一个组织；一个组织可关联多个服务群，组织本身只是隔离边界、**不是**树根。文档统一写「服务群（service group）」。 | `shared/features/service-group.md`；`shared/DATA-MODEL.md` §1 / §9.0 |
| **服务群管理员 / 服务管理员** | L2.5 域管理员（`service_role_bindings`，`resource_type` = `service_group` / `service`），可绑用户或用户组、可设到期；在其域内拥有全部 action（组织管理员对其下属服务群 / 服务同样全覆盖）。引用时写「服务群管理员（service group admin）」/「服务管理员（service admin）」，勿与组织管理员（org admin）/ 平台管理员（platform admin）混用。 | `shared/ACCESS-CONTROL.md` §3.3；`shared/features/service-group.md` §2.3 / §5.3 |
| **平台组件** | hub / console 这类平台自身构件，不进服务树模型；runner 执行体随 hub 部署（`EXEC_IMAGE` 由 hub chart 注入），属平台自身。 | `shared/DATA-MODEL.md` §9.0 术语消歧表「组件」、§9.3 / §9.4 |
| **服务群级变量组** | 前端需求用词原为「Service 级变量组」；落地时改挂**服务群**（`variable_groups.service_group_id`），经服务群继承组织归属；组件页按 `GET /components/:id/service-group` 反查其服务群后列变量组（Org 级强管控延后）。 | `console/features/ui-09-backend-deps-api-contract.md` 附 A 补充 N-26；`shared/DATA-MODEL.md` §4 |

## 4. Release / Deploy / Rollout / Canary

| 规范用词 | 所指与出现位置 | 权威落点 |
| --- | --- | --- |
| **Release** | 任务类型枚举 `Release`（声明式施加软件单元）及发布记录资源；任务类型枚举为 `Build / Release / Approval / Test`（C-13）。Test 与 Build 共用脚本 Job 执行路径，按退出码判定。 | hub `internal/runner/exec/api/v1/pipelinerun_types.go`；`console/features/ui-09-backend-deps-api-contract.md` 附 D.3；`hub/STORY-BACKLOG.md` §4 C-13 |
| **deploy（部署动作）** | 文档中不作为任务类型使用。描述类型与资源写 `Release`，描述灰度施加过程写 `rollout`；错误与注释统一写 Release / Rollout。 | `hub/features/exec-architecture.md` §4 |
| **Rollout** | 灰度发布的一次执行实例：hub `rollout_runs` 表一行 + `internal/rollout.Controller` 单 goroutine 状态机（pause / promote / rollback / 健康检查连败回滚）。Rollout **CR 已删除**，状态只在 hub 表。 | hub `internal/rollout/controller.go`；`hub/features/exec-architecture.md` §4 |
| **Canary** | 金丝雀纯决策引擎 hub `internal/canary`：按权重步进（如 10/50/100、25/50/100）+ 暂停窗口 + HTTP/Prometheus 健康检查 + DeploymentWeight 流量切分。规范用词 `Release` + `Canary`，不用 deploy 指代类型或策略。 | hub `internal/canary`；`shared/E2E-THREE-PIPELINES-2026-09-26.md` §9；`plans/PLANS.md` §1.4 |

## 5. pipeline run / task / job

| 规范用词 | 所指与生命周期 | 权威落点 |
| --- | --- | --- |
| **pipeline run（运行）** | `pipeline_runs` 一行（CR 已删除，hub 表为唯一状态源）：一次触发的执行实例，相位含 Pending / Running / WaitingApproval / Succeeded / Failed / Cancelled；可由参数决定运行级 target 与 namespace。 | `shared/DATA-MODEL.md` §6；hub `internal/run/service/orchestrator.go` |
| **task（任务运行）** | `task_runs` 一行（CR 已删除）：PipelineRun 内单个任务的执行实例，类型 Build / Release / Approval / Test；阶段运行由 `task_runs` 读时聚合（`stage-progress`），无独立 stage run 表。 | hub `internal/run/service/orchestrator.go`（`TaskState` 读模型）；`shared/CROSS-COMPONENT-ALIGNMENT.md` §4 |
| **job（执行 Job）** | k8s `Job`，两级：hub 在自身集群创建的 **exec Job**（`sdp-exec-<jobID>`，跑 runner 执行体）；执行体在目标集群创建的 **task Job**（每个任务一个，用目标资源）。均非平台资源。 | hub `internal/executor/k8s_driver.go`、`internal/runner/exec/jobbuild/job_builder.go`；`shared/ADR-dispatch-durable-queue.md` §8 |

写法约定：「运行」= PipelineRun，「任务」= TaskRun，「执行 Job」= k8s Job；不把 Job 叫任务，不把 TaskRun 叫 job。定义态的 `PipelineStage` / `PipelineTaskTemplate` 写「阶段定义 / 任务模板」，与运行态分开。

## 6. 兼容读取与编号

- 暂停计时由 hub 侧 `internal/canary.Status` 的 `PauseStartTime` / `PauseStepIndex` 承载，`internal/rollout` 的 controller 单一写入；协议包的 `RolloutSpec` 不承载控制意图（`DesiredAction` 已删），rollout 的 pause / promote / rollback 指令经 hub 本地 `RolloutCoordinator.ControlRollout` 落到 `rollout_runs` 状态机。
- 已删档文档中的 `§x.y` 编号：只指向当时章节；当前状态一律以 `plans/PLANS.md` 为准，编号落点见 `docs/ID-INDEX.md`。

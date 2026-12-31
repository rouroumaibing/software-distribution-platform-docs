# 数据模型关系说明（Data Model Relationship）

> 本文档钉死软件分发平台 hub 的核心关系链，作为后续建模与代码审查的权威参考。
> 来源：`internal/org`、`internal/catalog`、`internal/component`、`internal/pipeline`、`internal/run` 各 `models` 包（已读源码核实，非推测）。
>
> **项目目标（对齐 console / 执行体）**：hub 是 SDP 的控制平面，为"通过界面交互把软件构建、测试、发布到多套环境"提供数据模型与 REST API 支撑。核心能力 = 组织 / 服务树 / 组件 / 环境 / 配置 / 流水线 / 运行 的 CRUD 与执行编排，以及运行态状态回收。标准流水线模式（日常 / 版本归档 / 转测 / 生产，见 console `CONSOLE-UI-DESIGN.md` §1.1）由 Pipeline（锚定单 Component）+ 阶段 + 三态任务（Build/Release/Approval）表达。权限管控已落实（建表 / 审批子系统 / Enforcement，见 §7）。

## 0. 四条不动式（先记住这四句话）

1. **服务树是"导航/归属"层级，不是执行层级。**
2. **Component（服务组件）是资源边界**——流水线、环境、制品、组件配置、权限绑定都以它为锚。
3. **Pipeline 永远锚定单个 Component（不变式）**：一条流水线只关联一个组件，跨 component/service 编排不在范围内。
4. **运行期是快照语义**：`TaskRun` / `PipelineRun` 记录的是"触发那一刻的 DAG"，不持有对可变定义的对外键，权威阶段靠 `TaskTemplateID` 反查。

---

## 1. 定义链（配置态，规范化、有外键）

```
Org  ──1:N──▶  ServiceGroup        (service_groups.org_id)   服务树的根 = 服务群；组织 = 权限隔离边界（features/service-group.md）
  │
  └──1:N──▶  Service             (services.service_group_id)   业务服务分组，如"交易服务"；经服务群继承组织
               │
               └──1:N──▶  Component   (components.service_id)  叶子=服务组件，绑定一个 git 仓库
                              │
                              └──1:N──▶  Pipeline       (pipelines.component_id, not null)  定义级模板
                                             │
                                             └──1:N──▶  PipelineStage       (pipeline_stages.pipeline_id, sequence 排序)
                                                            │
                                                            └──1:N──▶  PipelineTaskTemplate (pipeline_task_templates.stage_id)
                                                                      Type: Build / Release / Approval
                                                                      Produces / Consumes (JSON) = 任务间产物依赖
                                                                      Build: Image + Command/Args（或 ScriptPath 脚本逃生通道）
                                                                      Release: ReleaseConfig（chart/manifest 源 + 从参数管理注入的 values）
                                                                      Approval: ApprovalConfig（Approval 专用）
```

### 1.1 关键交互语义
- **阶段间顺序执行**：`PipelineStage.Sequence` 决定先后。
- **阶段内子任务按 `ExecutionMode` 执行**（`PipelineStage.ExecutionMode`，列 `pipeline_stages.execution_mode`）：`Parallel`（**默认值**，同阶段子任务同时可运行、无相互依赖）/ `Serial`（同阶段子任务按模板顺序执行，由 hub `buildSpec` 推导阶段内「紧邻前驱」`DependsOn` 链，与跨阶段推导叠加；调用方手写 `DependsOn` 完全优先）。执行体消费的是已解析 DAG，不感知"串行/并行"——它只看 `DependsOn`。阶段间恒串行（跨阶段 `DependsOn`）。
- **子任务交互**：`Produces`/`Consumes`（JSON 键）描述产物产出与消费；触发时 run service 直接 copy 进执行 spec，并跨 stage 推导 `DependsOn`。
- **类型分工**：`Build`=内联命令执行（如 `pytest`/`go build`，跑在 `Image` 工具镜像里；也支持 `ScriptPath` 脚本逃生通道）；`Release`=施加一个软件单元（`ReleaseConfig` 里的 chart/manifest 源 + 从参数管理注入的 `values`），可选 `RolloutConfig` 做金丝雀；`Approval`=人工卡点（审批决定落 hub `pipeline_approvals`，§7.4）。

---

## 2. 运行链（执行态，快照）

```
Pipeline  ──1:N──▶  PipelineRun    (pipeline_runs.pipeline_id + environment_id + CRName + CRNamespace + pipeline_version)
                       │               PipelineRun 是运行态唯一状态源（hub 表；目标侧无常驻对象）
                       │
                       └──1:N──▶  TaskRun   (task_runs.pipeline_run_id)
                                     TaskTemplateID ──▶ PipelineTaskTemplate（反查权威 StageID）
                                     StageName        ── denormalized 快照字符串（带索引，仅供查询/分组，非 FK）
                                     Type / Phase / RetryCount / ExitCode / LogsRef / Message
```

### 2.1 为什么运行期不持有 Stage 外键
- `PipelineRun` 应比可变的 `Pipeline` 定义活得更久；pipeline 有 `version`，run 记录的是触发那一刻的 DAG 快照。
- 若给 `TaskRun` 加 `PipelineStage` 外键，会在 pipeline 版本变更/编辑时制造迁移痛，且破坏快照自洽性。
- 因此：**子任务↔阶段的权威关联在定义层靠 `stage_id`（FK），在运行层靠 `TaskTemplateID → StageID`（反查） + `StageName`（快照展示）。两者一致即可。**

---

### 2.2 阶段进展聚合（可选 `stage_runs`，高频查询用）

`task_runs` 已含 `StageName`（带索引），"阶段进展"可由 `WHERE pipeline_run_id=? GROUP BY stage_name` 现算（derive-on-read，零额外维护，**MVP 采用，已确认**）。若运行子任务极多、轮询频率高，可加 `stage_runs` 冗余聚合表（见 §6.4），由 `ApplyStatus` 同路径在每次 task save 后重算阶段 rollup，保持与 `task_runs` 一致。两种方案**双向钢人论证**见 §6.3（结论：确认不建 `stage_runs`，用户决策）。

---

## 3. Component 是资源边界（锚点一览）

以下资源表均以 `component_id` 为锚，印证"进组件页管理其全部资源"的使用方式：

| 资源 | 模型文件 | 锚点字段 |
|------|----------|----------|
| Pipeline（流水线） | `internal/pipeline/models/pipeline.go` | `ComponentID` |
| Environment（环境） | `internal/environment/models/environment.go` | `ComponentID` |
| Artifact（制品） | `internal/artifact/models/artifact.go` | `ComponentID` |
| Component Config（组件配置） | `internal/component/models/env_config.go`（`ComponentEnvConfig`，环境级配置文档；逐 key 的 `models/config.go` 已随迁移 0027 退役） | `ComponentID` + `EnvironmentID` |
| Permission Binding（权限绑定） | `internal/permission/models/binding.go` | `ComponentID` |

---

## 4. 外键关系速查表

| 子表 | 字段 | 父表 | 说明 |
|------|------|------|------|
| `service_groups` | `org_id` | `orgs` | 1:N（服务树根；同组织内 `name` 唯一） |
| `services` | `service_group_id` | `service_groups` | 1:N |
| `variable_groups` | `service_group_id` | `service_groups` | 1:N（共享变量组挂服务群） |
| `service_role_bindings` | `resource_id` + `resource_type` | `service_groups` / `services` | N:1（两级管理员授权，见 §10.10） |
| `components` | `service_id` | `services` | 1:N |
| `pipelines` | `component_id` | `components` | 1:N（不变式：单组件） |
| `pipeline_stages` | `pipeline_id` | `pipelines` | 1:N，按 `sequence` 顺序 |
| `pipeline_task_templates` | `stage_id` | `pipeline_stages` | 1:N（子任务↔阶段权威关联） |
| `pipeline_runs` | `pipeline_id` | `pipelines` | 1:N，加 `environment_id` + `version` 快照 |
| `task_runs` | `pipeline_run_id` | `pipeline_runs` | 1:N |
| `task_runs` | `task_template_id` | `pipeline_task_templates` | 可空，反查权威 `stage_id`（**不是** stage FK） |
| `environments` | `component_id` | `components` | 1:N（`ON DELETE CASCADE`，但组件是**软删** → cascade 不触发，见 §8.4） |
| `environments` | `component_id` | `components` | **NOT NULL**；环境是唯一对接单元（D-15），接入通道与凭据引用都在本行（§9.1） |
| `environments` | `group_id` | `environment_groups` | 可空（§8；见 §8.9） |
| `pipeline_versions` | `pipeline_id` | `pipelines` | 1:N，`(pipeline_id, version)` 唯一（§10.1） |
| `task_run_logs` | `pipeline_run_id` | `pipeline_runs` | 1:N，日志分片（§10.2） |
| `rollout_runs` | `task_run_id` | `task_runs` | 1:N，渐进发布历史（§10.3） |

---

## 5. 维护约定（给后续开发）

- 新增"资源"时，默认以 `Component` 为锚，保持组件页是唯一管理入口。
- 任何让 `Pipeline` 脱离单 `Component` 的改动的都违反不变式 #3，需先回到设计评审。
- 改动 `TaskRun.StageName` 语义前，先读 `internal/run/models/task_run.go` 的字段注释（快照、非 FK）。
- 运行态与定义态的关联一律走 `TaskTemplateID` 反查，不要在运行表新建对定义表的外键。

---

## 6. 流水线下发与进展回收（含双向钢人论证）

> 本章是 console `CONSOLE-UI-DESIGN.md` §6.0 的落地依据；执行侧契约见 [hub 内置执行架构](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/features/exec-architecture.md)。§6.1 为现行机制；§6.2 / §6.3 为设计论证及其结论；§6.4–§6.6 为表、API 与运行控制的现状。

### 6.1 任务落地与下发机制（exec 模型）

触发 `POST /pipelines/:id/runs` → `PipelineRunService.Trigger`：
0. **envType 一致性前置校验**：`pipelines.env_type`（`kubernetes` / `vm`，创建时必填、不可改）必须与每个所选环境的接入通道（`environments.access`：`kubeconfig` ↔ `kubernetes`，`ssh` ↔ `vm`）一致，否则 `400 seq 1`；扇出路径（`triggerFanout`）同一条校验。该列同时决定子任务模板允许的字段：`vm` 流水线下 `image` / `privileged` / `releaseConfig` / `rolloutConfig` 无语义，模板 Create / Update 携带即 `400 seq 10`（console 侧由 `utils/task-fields.ts` 的单一字段清单在表单层屏蔽）；
1. 落 `pipeline_runs` 一行（Pending）+ 按 spec 种子 `task_runs`（每 DAG 节点一行，Pending）—— **"任务先落实到数据库"在 hub 侧成立**；
2. `Decide` 纯函数按 spec 声明序算出可运行任务集（`ResumeFrom` = 已成功集），入队 `dispatch_jobs`（Pending，`exec_kind` 非空）；
3. Executor 领取 dispatch 行（`MarkDispatching` CAS，多副本唯一赢家）→ 在 hub 集群拉起一次性 Job（`sdp-exec-<jobID>`，镜像 = `EXEC_IMAGE`）；
4. Job 容器以 task-scoped Secret 中的目标连接材料连到目标环境执行该段 DAG（k8s：kubeconfig 建 task Job；vm：ssh 跑脚本），每状态变更经 https `exec-callback` 回灌 → hub `ApplyStatus` 写回 `task_runs` / `pipeline_runs`；
5. `segment_done` 帧触发 `Advance` 重新决策，推进下一段；审批门处停车直至 hub 侧审批决定落库。

> 结论：hub 表是运行态唯一状态源；不存在目标侧 CR、无常驻代理、无 WS 推送。完整契约见 [exec-architecture.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/features/exec-architecture.md)。§6.2 / §6.3 的论证对象是「执行侧是否可直连 hub DB」与「是否建 `stage_runs`」，数据面结论（任务先落 DB、进展记 `task_runs`、不建 `stage_runs`）为现行。

### 6.2 双向钢人论证①：执行侧直连 hub DB vs 由 hub 下发 spec

**正方（执行体直接读 hub DB 拉任务）**
- 极简心智：执行体是无状态 worker，定时 `SELECT * FROM task_runs WHERE environment_id=? AND phase=Pending`，天然幂等，断线重连零成本；
- 单一真相源在 Postgres，排查只查一处；无需回调通道；
- "任务先落 DB、按 DB 执行"一步到位。

**反方（hub 下发 spec 快照，执行体不持 DB 凭据）** —— 现状采用
- **安全边界**：执行体运行在 hub 拉起的一次性 Job 里，用 task-scoped Secret 持目标连接材料，不持有 hub Postgres 凭据；凭证/权限留在 hub（§7 在 hub 侧统一落实）；
- **离线容忍已内建**：`dispatch_jobs` 状态机让"目标暂时离线"不丢工作、不失败触发（行留在 pending / failed 等待重扫），比 DB 轮询更易保证"至少一次"投递；
- **执行态与控制面分离**：任务实际跑在目标环境的 Job / 远程进程里；让执行体回头查 hub DB 是把执行平面耦合进控制面；
- **实时回流**：https 回调让状态秒级回写，DB 轮询要么高频打库、要么延迟大；
- **代价**：需维护回调通道与重试，复杂度高于轮询。

**结论**：保留下发模型，DB 直连被否决。"任务先落 DB"诉求已通过 `pipeline_runs`+`task_runs`+`dispatch_jobs` 在 hub 侧满足——执行体执行的是 hub 已落库并下发的 spec 快照。若未来要支持"执行侧主动拉取"（如边缘离线集群），应做**拉取适配器**：经 hub 只读 API + 游标/租约，而非让执行体直连 Postgres。

### 6.3 双向钢人论证②：进展记在哪 + 高频查询（聚焦「`stage_runs` 表的创建必要性」）

**共识**：hub `task_runs` 是进展的**系统记录（system of record）**，目标侧对象只是执行载体。console 只问 hub，不直接问目标集群。阶段进展 = 在 `task_runs` 上按 `StageName`+`sequence` 分组聚合的结果。

**方案 A：derive-on-read（读时聚合，不建 `stage_runs`）** —— 当前采用
- 每次 `GET /runs/:id/stage-progress`（或 `progress`）由 hub 后端按 `StageName` 分组现算阶段 rollup，随响应一并发出。
- 正方：零额外表、零一致性风险；`task_runs` 已有 `pipeline_run_id` 与 `stage_name` **两个单列索引**（`internal/run/models/task_run.go:16,27`，**非复合索引**），单次轮询 O(N_tasks)，在现实并发（数十运行、每运行 <100 任务）下可接受；阶段状态永远等于其子任务状态的函数，**无漂移**。
- 反方：子任务极多（数百/千）时每次轮询扫全量 task 行，虽有索引仍随规模线性增长；阶段级"开始/结束时间"需从子任务 min/max 推算。

**方案 B：冗余 `stage_runs` 聚合表（建表）**

> 下面把"是否该建这张表"本身当作命题，做**正反双向钢人论证**。

**正方（应该建 `stage_runs`）—— 站在「高频查询 + 阶段级操作」立场**
1. **读路径与写路径解耦**：进度轮询是读主导（console 每运行 2~3s 一次的 stage 卡），而 `task_runs` 同时承受高频写（每个子任务状态变更）。把阶段级聚合固化成 `stage_runs` 一行，轮询只读几行、不再扫 task 热表，避免"读放大打在写热点上"。
2. **阶段状态机有唯一落点**："阶段完成 → 推进下一阶段""阶段失败 → 整阶段跳过/重试"这类**门控决策**目前需实时聚合全部子任务来判定。固化 `stage_runs.status` 后，门控逻辑与 DAG 推进只读一行，避免重复计算与"计算值 ≠ 存储值"的漂移。
3. **天然服务阶段级 UI 与操作**：console §7.6 顶部阶段卡要 X/Y 与阶段级起止时间；未来"暂停/恢复/重跑某一阶段"需一个阶段级实体来挂载。当前 `StageName` 只是字符串，没有实体身份，无法挂状态/操作。
4. **索引友好**：`stage_runs(pipeline_run_id, sequence)` 是极小顺序读（每运行仅数行），而 `task_runs` 聚合是范围扫 + group。运行规模越大，差距越显著。

**反方（不该建 / 暂缓）—— 站在「单一真相源 + 不做 YAGNI」立场**
1. **派生态永远正确，存储态会漂移**：阶段状态是子任务的纯函数。另存一份就要在每次子任务变更时同步更新第二个写入路径；任何同步 bug 都会让 `stage_runs` 陈旧而 `task_runs` 为真——"两个真相源"是经典数据完整性陷阱。
2. **尚未测到需要它的规模**：诉求是"高频查询"，但还没人测量过。YAGNI：真实并发下带复合索引 `(pipeline_run_id, stage, phase)` 的 derive-on-read 足够快。建冗余表是 premature optimization。
3. **写放大 + 热行争用**：方案 B 让每次 `task_runs` 相位变更都连带 upsert 父阶段行（重算或增计数）。并行阶段里大量子任务"同时"完成会**全部争用同一 `stage_runs` 行**，引入行级锁争用——可能比它要替代的读聚合更糟（热行问题）。
4. **执行侧已有阶段态**：exec Job 在内存里持有本段 DAG 的推进状态，但它是短命的——Job 结束即消失，且 hub 多副本下不可见。实时进展需要跨 Job、跨副本可查询，只能落 hub 表；问题只剩「落 `task_runs` 还是再落 `stage_runs`」。
5. **更简单的正确路径**：保留 `task_runs` 为唯一真相源，优化读路径即可：(a) 复合覆盖索引；(b) `stage-progress` 由 hub 后端算一次（非客户端聚合）；(c) 必要时服务端对"上次算出的阶段 rollup"做带失效的 memoize。`stage_runs` 相对"良好索引的派生计算"收益有限。

**钢人结论（不建 `stage_runs`）**
- **采用方案 A**：后端在 `Progress`/`stage-progress` 响应里**顺手算好阶段 rollup** 一起下发（一次查询、后端聚合、前端零计算）。
- **未来若规模迫使必须引入，触发条件如下**：① 实测 progress 查询 p95 延迟在真实并发下超预算；或 ② 出现"阶段级操作"需求（暂停/恢复/重跑某一阶段）需要阶段实体身份。届时 `stage_runs` **只能作为派生缓存**——由 `ApplyStatus` 同一事务/路径、从 `task_runs` **重算**（而非增计数）写入，杜绝双真相源漂移。
- 阶段进展 API：`GET /runs/:id/stage-progress`（见 §6.5）—— `PipelineRunHandler.StageProgress`（`cmd/hub/main.go` `scoped.GET("/runs/:id/stage-progress")`）在读取时聚合阶段 rollup（`name/sequence/executionMode/status/done/total`）；`GET /runs/:id/progress` 保留为高频轮询端点（返回 `phase + per-task`）。

### 6.4 DB 表设计变更

**① `pipeline_stages.execution_mode`**（实现阶段内串行/并行；方向为放 Stage 级）：
```sql
ALTER TABLE pipeline_stages ADD COLUMN execution_mode varchar(16) NOT NULL DEFAULT 'parallel';  -- 取值统一**小写**（以面向客户端的 API 契约为准）；实际落地见 migrations/0010
-- 枚举: 'parallel' | 'serial'
```
- `Serial` 时 hub `buildSpec` 在同阶段任务间按模板顺序推导「紧邻前驱」`DependsOn` 链（与跨阶段推导叠加；调用方手写 `DependsOn` 完全优先）；parallel 阶段不派生阶段内依赖，语义不变。执行体无新字段，纯消费 DAG。`pipeline_run_serial_test.go` / `stage_execution_mode_test.go` 钉住。
- store 层 `ListByPipelineID` 按 `sequence` 返回；UI 并行/串行开关写入此列后由 `buildSpec` 消费。

**②（不建）`stage_runs` 聚合表** —— 见 §6.3 双向钢人论证，结论：**不建**，derive-on-read 为终态方案；DDL 仅留作未来参考（若触发条件出现再评估）。
```sql
CREATE TABLE stage_runs (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  pipeline_run_id uuid NOT NULL REFERENCES pipeline_runs(id),
  stage_name varchar(128) NOT NULL,
  sequence int NOT NULL,
  status varchar(32) NOT NULL DEFAULT 'Pending',
  started_at timestamptz,
  completed_at timestamptz,
  UNIQUE (pipeline_run_id, stage_name)
);
```

**③ 命令执行**：`Build`/`Release`（非金丝雀）→ 目标 namespace 的 K8s Job（init 容器 git checkout + 构件 fetch，主容器跑 `command`/`sh {ScriptPath}`）；`Release`+`RolloutSpec` → `Rollout` CR 渐进发布；`Approval` → 不建 Job、挂起等 hub 决策。Job 规格由 hub `internal/runner/exec/jobbuild` 构造。

### 6.5 进展相关 API（落 hub `internal/run/handler`）

| 方法 & 路径 | 返回 | 说明 |
| --- | --- | --- |
| `GET /runs/:id/progress` | `{ phase, message, tasks: TaskRun[] }` | 高频轮询主入口；**不含 `run` 对象**，仅相位 + 消息 + 任务行（`internal/run/handler/pipeline_run.go` `Progress`） |
| `GET /runs/:id/stage-progress` | `{ run: {id, phase, message}, stages: [{name, sequence, executionMode, status, done, total}] }` | derive-on-read 实现；`run` 为**瘦对象**（仅 `id`/`phase`/`message`，非完整 PipelineRun，`StageProgress`）；后端按 `StageName` 聚合，供 console §7.6 顶部阶段卡；定义漂移（快照名不在定义中）以合成行追加（`sequence=0`） |

### 6.6 运行终态操作：取消与单任务重跑

> 两条规则共用一个前提：**hub 是运行态相位的唯一 status writer**——控制指令（取消 / 重跑 / 审批 / 灰度）不入队、不经执行体中转，全部在 hub 本地以 CAS 改相位；执行体只回灌事实（`ApplyStatus`）。

**取消运行中流水线**（`POST /runs/:id/cancel`，hub `CancelRun`，`internal/run/service/run_control.go`）：
- **排队态**（`PendingQueue`）：hub 侧本地终态——`TransitionPhase` CAS 置 `Cancelled`，并把该 run 的 held dispatch 行 `MarkDead`（否则唤醒后仍被投递）；若 CAS 输给并发晋升，重读后按活动态路径处理。
- **活动态**（`Pending` / `Running` / `WaitingApproval`）：先停该 run 的灰度轮询（`StopRollouts`），把全部 active 段 `MarkDead`（不能再被拉起或被 reap），再 `TransitionPhase` CAS 到 `Cancelled`。目标侧 Job 的物理清理由 executor 的终态清理 / TTL 兜底，hub 不直接删 Job。
- **取消写入必须可观测**：CAS 行数为 0 说明 run 已自行到达终态，返回 `409`（`Run has already finished`），不得对未取消成功的 run 报成功。

**单任务重跑**（`POST /runs/:id/tasks/:name/rerun`，hub `RerunTask`）：
- 复位该 task 及其下游的 hub task 行，入队一条 resume 段；**不删不重建目标侧 Job**——exec 体对每个 Pending 行都新建 Job。
- **重跑须把 `Failed` 的 run 拉回 `Running`**；`Cancelled` 与 `Succeeded` 是终态，重跑不得改写（用户显式取消的语义优先）。

---

## 7. 授权模型（两层 RBAC + 审批表，全部 RBAC 表带 `org_id`）

> 双向钢人论证结论（见 [console 设计文档 §7.9](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/CONSOLE-UI-DESIGN.md)）：Keycloak 与 k8s RBAC 均**退到边界**——KC 只做身份+组，k8s RBAC 只管目标集群内执行体的操作边界；承载"用户对组件能做什么 + 谁能审批"的是 **hub 内的两层 RBAC + 审批表**。这同时满足：① 组件级权限以"管理员/组映射为主"（无运行时自助需求 → 不引入 Keycloak UMA）；② 默认审批人 = 组件 owner/管理员（所有权在 app，见 §7.4）。

> **模型与端点**：§7 表 + Enforcement 中间件、平台级 HTTP 端点（`internal/permission/handler/platform_role.go` / `platform_binding.go`；`main.go` 接线）。两张绑定表带 **`expires_at`**（`migrations/0011`），`ListMatching` **排除过期授权**——到期行保留供审计，由回收作业另行清理（§7.4）。Keycloak 组目录经 hub 代理暴露（`GET /keycloak/groups`，`internal/permission/handler/keycloak_directory.go`），console 绑定主体时从目录选取而非手填。console 平台权限页 `PlatformAdminView` 与组件 `PermissionsTab` 均已接入。

> **V1 `roles` 表与 §7 表并存**是有意为之的增量迁移：
>
> | 维度 | V1（保留） | §7 模型（多 org，现行） | 说明 |
> | --- | --- | --- | --- |
> | 角色表 | 单张 `roles`（`permissions jsonb`，`org_id` 归属） | `platform_roles` + `component_roles`（`actions[]` 枚举，**均带 `org_id`**） | §7 action 为权威 |
> | 绑定主体 | `component_role_bindings` 原为 `user_id uuid NOT NULL`（无组） | `subject_type[user\|group] + subject_id` + **`org_id`**（冗余隔离） | 迁移 `0015` 已删 `user_id`/`role_id` |
> | 平台级 | 无 | `platform_roles` / `platform_role_bindings` | 含 `expires_at`（`0011`） |
> | 组件所有权 | 无 owner 列 | `components.owner_sub`（text，= token `sub`）/`owner_group` | 迁移 `0015` 把 `owner_user` 回填为 `owner_sub` |
> | 审批表 | 无（`pipeline_approvals` 即唯一审批表） | `pipeline_approvals`（`org_id, run_id, task_run_id, component_id, status, requested_by, approver, ...`） | — |
> | **org 维度** | `roles.org_id` 有；其余表无 | **所有 RBAC 表均带 `org_id`** | — |
>
> **多 org 决策**：平台按多租户推进，故 §7 全部 RBAC 表带 `org_id`；`component_role_bindings.org_id` / `pipeline_approvals.org_id` / `service_role_bindings.org_id` 由「组件 → 服务 → 服务群 → org」解析后冗余存储，使鉴权查询可按 org 隔离而无需 join。服务群改所属组织时这些冗余列在同事务级联更新（features/service-group.md §3.5）。
>
> 代码锚点：`internal/permission/models/{role.go,binding.go,platform_role.go,platform_role_binding.go,component_role.go}`、`internal/run/models/pipeline_approval.go`、`internal/component/models/component.go`、`internal/db/db.go`（AutoMigrate 上述全部表）；回填迁移见 `migrations/0004_rbac_multiorg.sql` + `migrations/0005_rbac_p3.sql`，预置角色见 `cmd/hub/conf/09_rbac_multiorg.sql`（含 `component-admin`）。
>
> **Enforcement 现状**：
> - §7 action 枚举为权威（`internal/permission/models/role.go`）；`BindingService` 的 `ResolveComponentActions` / `HasPermission` / `HasPlatformPermission` 合并 §7 绑定 + owner override + V1 回退；中间件 `rbac.go` 路由判定使用 §7 action（`ActionPipelineTrigger` / `ActionComponentRead` / `ActionApprovalApprove`）；Keycloak `groups` claim 经 `UserContext` 注入（`CurrentGroups`）。
> - 组件创建自动把 owner 绑 `component-admin`（非致命失败），`Create` 写入 `owner_sub`（= 当前请求的 token `sub`）；handler 手写路由、owner 未填时从会话补。见 `internal/component/{service,handler}/component.go`、`internal/permission/handler/binding.go`。
> - 审批子系统使用 §7 表：run 触发时为每个 Approval 子任务 seed `PipelineApproval`（org/component/run 作用域，`requested_by`=触发人）；`Approve` 为状态机 + **防自审**（`requested_by == approver` 直接拒绝）+ 审计字段；审批决定落库后由 hub 本地 `advance()` 推进 DAG（§6.6 前提）。见 `internal/run/{repository/approval.go,service/pipeline_run.go}`。
> - **遗留**：V1 `roles` 表与代码路径保留为迁移窗口兼容（全仓仍有活引用，DROP 需用户显式确认）。

### 7.1 分层授权模型（总览）

| 层 | 负责什么 | 落点 | 理由（钢人论证） |
| --- | --- | --- | --- |
| 0 身份 | 你是谁、属于哪个组 | **Keycloak / OIDC（已用）** | 仅认证 + 返回 `sub`/`groups`，不当授权引擎 |
| 1 平台级 | console 各页面可见/可操作 | **Keycloak 组 → hub 解析 `platform_role`**（§7.2） | 页面权限粗粒度、角色少，组映射最省事 |
| 2 组件级 | 某组件的 CRUD / 触发流水线 | **hub DB：`ComponentRole` + `ComponentRoleBinding`**（§7.3，参考 ArgoCD Project-scoped RBAC） | 所有权在 app、无运行时自助 → UMA 卖点用不上；app 内一张绑定表最一致 |
| 3 审批 | 选谁审 / 默认谁审 / 通过拒绝 | **hub 内审批子系统（表 + 状态机，§7.4）** | 审批是工作流+审计，KC/k8s 均无；默认审批人=owner/admin 是 app 域数据 |
| 4 部署边界 | 执行体在目标集群能碰哪些 namespace | **目标集群 k8s RBAC**（kubeconfig 所带身份的权限） | hub 下发的 task-scoped 连接材料决定执行体身份；`internal/k8srbac` 模块管理 hub 对目标集群的 `ClusterBinding`（`/api/v1/cluster-permissions/*`） |

### 7.2 平台级角色（platform-level）

- **`platform_roles`**：`(id, name, description, actions[])`，`actions` 为平台级 action 枚举，如 `console:overview:view`、`console:servicetree:view`、`console:settings:view`、`org:org:manage`、`iam:user:manage`、`component:component:create`（全局建组件）。（修正：原列 `environment:environment:create` 不在 §7 action 词汇表 `internal/permission/models/role.go:25-46` 与种子 `cmd/hub/conf/09_rbac_multiorg.sql` 中，已删。）
- **`platform_role_bindings`**：`(id, subject_type[user|group], subject_id, platform_role_id)`。`subject_type=group` 由 Keycloak `groups` claim 登录时自动解析（hub 把 KC group → platform_role 映射灌入会话/ token）。
- **映射机制**：hub 配置 `keycloak_group → platform_role`（如 `admin` → 全部 actions；`viewer` → 仅 `*:view`）。Enforcement 见 §7.5。
- **颗粒度**：平台级只到"页面/全局动作"粒度，不细分单个组件。

### 7.3 组件级角色（component-level；参考 ArgoCD Project-scoped RBAC）

> 直接对应 ArgoCD 两层模型：`ArgoCDRole`（全局角色定义）+ `ArgoCDProjectRoleBinding`（绑定到具体 AppProject）。我们换成 `ComponentRole`（全局定义）+ `ComponentRoleBinding`（绑定到具体 Component）。

- **`component_roles`**：`(id, org_id, name, description, actions[])`，`org_id` 为 NULL 表示内置角色（`component-viewer`/`component-editor`/`component-approver`/`component-admin`），非 NULL 表示某 org 自定义角色。action 枚举（三段式 `服务:资源:动作`，见 `shared/features/permission-action-vocabulary.md`）：
  - `component:component:read` / `component:component:update` / `component:component:delete`
  - `pipeline:pipeline:read` / `pipeline:pipeline:create` / `pipeline:pipeline:update` / `pipeline:pipeline:delete` / `pipeline:pipeline:trigger`
  - `config:config:read` / `config:config:update`
  - `artifact:artifact:read` / `artifact:artifact:download`（修正：原列 `artifact:delete` 不在 §7 action 词汇表 `internal/permission/models/role.go:25-46` 与预置角色种子里，已删）
  - `pipeline:approval:approve`（仅 approver 持有）
  - 预置四种角色（built-in，`org_id IS NULL`，见 `cmd/hub/conf/09_rbac_multiorg.sql`）：`component-viewer`(read 类)、`component-editor`(read+update+trigger+create/delete pipeline+config)、`component-approver`(+`pipeline:approval:approve`)、`component-admin`(+ **全部组件动作**，含 `pipeline:approval:approve` 与 `component:component:manage`；创建组件的 owner 自动绑定此角色，见 §7.4)。
- **`component_role_bindings`**：`(id, component_id, subject_type[user|group], subject_id, component_role_id)`。同一组件可多绑定；`subject_type=group` 复用 KC 组。
- **默认绑定（满足"默认审批人=组件 owner/admin"）**：创建组件时**自动把组件 owner（user 或 group）绑 `component-admin`**——owner 即拥有全部组件动作（含 `pipeline:approval:approve` 与 `component:component:manage`），无需再显式授予。该自动绑定非致命（失败不影响组件创建，仅记日志告警）。owner 来源见 §7.4 所有权。**group owner 的绑定行写 `subject_kc_id`（Keycloak 组 id），不写组路径**：`bindOwner` 经 `GroupIDResolver.GetGroupByName` 解析路径取 id（KC 不可达 → 502、组不存在 → 404、resolver 未注入 → 503，均 fail-closed 不落半截行），`ListMatching` 与 `DeleteBindingsByGroupKCID` 都按 id 匹配；组路径字符串在任何情况下不作匹配键。读侧 `ownerActions` 安全网（无绑定行时生效）同样先查 id-keyed 绑定行，再经 resolver 把路径解析成 id 比对，不比路径字面量。
- **增删改查颗粒度**：逐 action 授权，支持"能看不能改""能触发不能删"等组合；前端权限页为组件详情 `PermissionsTab`（12 Tab 之一，需 `component:manage` 能力可见）与平台级 `PlatformAdminView`。

### 7.4 审批子系统（pipeline approvals）

> 开源参考：GitHub Environments（required reviewers + prevent self-review + wait timer）、GitLab Protected Environments（manual job + required approvers）、Spinnaker Manual Judgment（审批=独立 stage）、Backstage Permission Framework（ownership 驱动默认权限）。

- **`pipeline_approvals`**：`(id, run_id, task_run_id, component_id, status[Pending|Approved|Rejected|Cancelled], requested_by, approver, decision_comment, created_at, decided_at)`。`task_run_id` 关联处于 `WaitingApproval` 的 Approval 子任务。
- **选谁审批**：编排流水线时可在 Approval 任务上指定 `approver`（用户/组）；**未指定则默认 = 组件 owner / 组件 admin 组**（取自 §7.3 默认绑定 / 组件所有权）。
- **默认审批人来源**：组件所有权模型（app 数据）——组件表 `owner_sub` / `owner_group`；创建组件时写入，并同步**把 owner 自动绑 `component-admin`**（见 §7.3），因此 owner 天然持有 `pipeline:approval:approve`，即默认审批人。
- **通过 / 拒绝语义**：
  - `Approve`：写 `status=Approved` + `decided_at`，hub 本地 `advance()` 解除 Approval 挂起并推进下一段 → 流程继续（§6.6 前提：控制指令不入队）。
  - `Reject`：写 `status=Rejected`，整条 `PipelineRun` 标 `Failed`（或按策略 `Cancelled`），终止后续阶段。
  - **防自审（prevent self-review）**：若 `requested_by == approver`（或申请人在 approver 组内），强制要求另一名 approver 决策；UI 在 console §7.9 提示。
  - **审计**：`pipeline_approvals` 全量留痕（谁、何时、何种决策、意见），独立于运行记录，供合规查询。
- **状态机**：`Pending → {Approved → 继续} | {Rejected → 运行终止} | {Cancelled → 运行取消}`。

### 7.5 Enforcement 点（鉴权中间件）

hub 在 API 网关/中间件层统一鉴权：

1. 解析请求 JWT（Keycloak 签发）→ 取 `sub` + `groups`。
2. `groups` + `subject=user` → 查 `platform_role_bindings` + `component_role_bindings` → 展开该用户**有效 action 集**（含组继承）。
3. 按路由判定所需 action（如 `POST /components/:id/pipelines` → `pipeline:pipeline:create@component_id`），校验是否在有效 action 集内；否 → `403`。
4. Approval 类端点额外校验 `pipeline:approval:approve` 且申请人 ≠ 审批人（防自审）。

- **落点**：上述校验在 hub 路由/中间件层——`BindingService.HasPermission` 合并 §7 绑定 + owner override + V1 回退；路由判定使用 §7 action（`ActionPipelineTrigger` / `ActionComponentRead` / `ActionApprovalApprove`）；Keycloak `groups` claim 经 `UserContext` 注入并参与绑定解析。

### 7.6 开源参考映射

| 子问题 | 参考 | 借鉴点 |
| --- | --- | --- |
| 平台级 / 组件级 两层颗粒度 | **ArgoCD** Global vs Project-scoped RBAC（`ArgoCDRole`/`ArgoCDRoleBinding`） | 全局角色定义 + 组件级绑定两张表 |
| 组件级细粒度 + 组映射 | **Keycloak** group/role（仅作身份+组，不做 UMA 资源授权） | KC 组 → hub 角色映射 |
| 默认审批人 = owner | **Backstage** ownership 驱动权限 | 所有权是 app 数据，驱动默认审批 |
| 选谁审 / 通过拒绝 / 防自审 | **GitHub Environments / GitLab Protected Environments / Spinnaker Manual Judgment** | 审批=独立门禁节点；required reviewers + 防自审 + wait timer |
| 动态策略（可选） | **OPA / Casbin** | 未来"仅工作时间可发布生产"等用策略引擎，**不在本期**（D4 判定 = 「延后 + 登记」；触发条件与引入时的硬约束见 [hub/STORY-BACKLOG.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/STORY-BACKLOG.md) **B-19**，边界见 [shared/ACCOUNT-PERMISSION-MODEL.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ACCOUNT-PERMISSION-MODEL.md) §5.2） |

### 7.7 表结构（⚠️ 以下 DDL 为**示意**，SSOT = AutoMigrate 模型）

> 三处以模型为准（`internal/permission/models/`）：
> 1. `actions` 实为 `datatypes.JSON`（Postgres `jsonb`；`platform_role.go:22`、`component_role.go:32`），**非 `TEXT[]`**；
> 2. 两张绑定表**无 UNIQUE 约束**——仅普通索引（`component_role_bindings`：`component_id` / `org_id` / `component_role_id` 单列索引；`platform_role_bindings`：`(subject_type, subject_id)` 复合索引 + `expires_at` 索引），防重由**服务层 `ExistsActive`** 承担（`internal/permission/repository/platform_role_binding.go:105`）；
> 3. `subject_type` 与 `pipeline_approvals.status` 的 **CHECK 约束未落**（`pipeline_approval.go:20` 仅以注释枚举取值）。

```sql
-- 平台级
CREATE TABLE platform_roles (
  id UUID PRIMARY KEY, org_id UUID,            -- NULL = 全局内置角色
  name TEXT NOT NULL, description TEXT,
  actions TEXT[] NOT NULL DEFAULT '{}', is_system BOOLEAN NOT NULL DEFAULT false,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE platform_role_bindings (
  id UUID PRIMARY KEY, org_id UUID,            -- 冗余，按 org 隔离
  subject_type TEXT NOT NULL CHECK (subject_type IN ('user','group')),
  subject_id TEXT NOT NULL, platform_role_id UUID NOT NULL REFERENCES platform_roles(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (org_id, subject_type, subject_id, platform_role_id)
);

-- 组件级
CREATE TABLE component_roles (
  id UUID PRIMARY KEY, org_id UUID,            -- NULL = 内置角色
  name TEXT NOT NULL, description TEXT,
  actions TEXT[] NOT NULL DEFAULT '{}', is_system BOOLEAN NOT NULL DEFAULT false,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE component_role_bindings (
  id UUID PRIMARY KEY, component_id UUID NOT NULL REFERENCES components(id),
  org_id UUID,                                -- 冗余，由组件→服务→服务群→org 解析
  -- §7 主体模型（P3）：subject_type/subject_id + component_role_id
  subject_type TEXT CHECK (subject_type IN ('user','group')),
  subject_id TEXT, component_role_id UUID REFERENCES component_roles(id),
  -- 无 V1 兼容列 user_id / role_id，也无本地 `users` 表（D3，迁移 0015）：
  -- hub 不存用户身份（§2.2），主体只有 `sub` 一条路。
  granted_by TEXT, granted_at TIMESTAMPTZ NOT NULL DEFAULT now(), expires_at TIMESTAMPTZ,
  UNIQUE (component_id, org_id, subject_type, subject_id, component_role_id)
);

-- 审批（§7.4）
CREATE TABLE pipeline_approvals (
  id UUID PRIMARY KEY, org_id UUID NOT NULL,   -- 按 org 隔离
  run_id UUID NOT NULL REFERENCES pipeline_runs(id),
  task_run_id UUID REFERENCES task_runs(id),
  component_id UUID NOT NULL REFERENCES components(id),
  status TEXT NOT NULL CHECK (status IN ('Pending','Approved','Rejected','Cancelled')),
  requested_by TEXT NOT NULL, approver TEXT, decision_comment TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(), decided_at TIMESTAMPTZ
);
```

---

## 8. 环境分组（`environment_groups`）

分组（类生产 / 生产）是 console 环境页 / 配置页左侧的导航层级，落库为组件级数据 `environment_groups`。

### 8.1 方案选择
| 方案 | 评估 |
| --- | --- |
| A. 给 `environments` 加 `group_name varchar` | ✗ 无法表达**空分组**（原型允许先建组、后建环境）；改名需批量 UPDATE；组内顺序无处表达 |
| B. 新表 `environment_groups` + `environments.group_id`（可空） | ✓ 支持空分组、可排序、改名不动环境、可稳定引用 |

**采纳 B。**

### 8.2 DDL（示意；实际模型以 AutoMigrate 为准，差异见 §8.9）
```sql
create table environment_groups (
    id            uuid primary key default gen_random_uuid(),
    component_id  uuid not null references components(id) on delete cascade,
    key           varchar(64)  not null,   -- 稳定标识，如 prod-like / prod
    name          varchar(128) not null,   -- 展示名，如「类生产」「生产」
    display_order integer      not null default 0,
    created_at    timestamptz  not null default now(),
    updated_at    timestamptz  not null default now(),
    unique (component_id, key)
);
create index idx_env_groups_component on environment_groups(component_id);

alter table environments add column group_id uuid references environment_groups(id);
create index idx_environments_group on environments(group_id);
```

### 8.3 关系与不变式
```
Component ──1:N──▶ environment_groups     (component_id NOT NULL)
Component ──1:N──▶ environments           (component_id NOT NULL)
environment_groups ──1:N──▶ environments  (environments.group_id，可空)
```
- **锚定 Component**（与 §3 不变式一致）：分组是**组件内**概念，不跨组件。
- `environments.group_id` **可空** → 兼容既有数据（0001 建的环境无分组），并表达"未分组"这一合法状态。
- **不加 `(component_id, group_id)` 复合外键**：与 `component_configs.environment_id` 的既有缺口同构（见 DELETE-CONTRACT §6.2 机制②）。建议**统一靠服务层校验**，避免 DB 层约束与软删语义打架。

### 8.4 删除语义（与 DELETE-CONTRACT §6 同源）
| 操作 | 行为 | 理由 |
| --- | --- | --- |
| 删分组（组内**有**环境） | **`409 + {reasons}`** 拒绝，列出未清理环境 | 分组是用户显式建立的组织结构；静默降级为"未分组"会丢失归类信息（语义清晰优先，非残留考虑） |
| 删分组（组内**空**） | 允许（硬删；本表与 `environments` 同为无 `deleted_at` 表） | 空壳无引用 |
| 删环境 | 允许，但**删除前须告知**该环境上的配置覆盖行数 | `component_configs.environment_id` 现为 `ON DELETE CASCADE`，**会静默删**（见 DELETE-CONTRACT §6.3 ⑧） |
| 删组件 | 分组应随之消失 | ⚠️ 组件是**软删**，`ON DELETE CASCADE` **不触发**（见 DELETE-CONTRACT §6.2 机制①）→ 须服务层显式级联软删 |

### 8.5 与 `type` 的区别（勿混淆）
| | `environments.type` | `environment_groups` |
| --- | --- | --- |
| 语义 | **平台级策略标记**（`test` / `production`，create/update 值域校验强约束） | **用户自定义归类**（"类生产""预发"） |
| 谁定义 | 平台 | 用户 |
| 影响执行行为 | 是（如生产环境强审批） | 否（纯组织语义） |

两者**正交**。原型里的"类生产 / 生产"是**分组**，不要与 `type` 合并；UI 文案应避免同名造成误读。环境的接入通道判别在 `environments.access`（`kubeconfig` / `ssh`），与环境的 `type` 档位正交，console 文案须区分"接入通道"与"环境档位"。

### 8.6 折叠状态不落库
分组的折叠/展开（原型 `S.collapsedGroups`）是**用户级 UI 偏好**，非组件级数据 → 不进入 `environment_groups`。落点：前端 localStorage（或未来的 per-user preference 表），避免组件数据被个人偏好污染。

### 8.7 落地现状

- 表 `environment_groups` + `environments.group_id`（可空）由启动时 GORM `AutoMigrate` 建出，不另写迁移文件。
- `GET /components/:id/environment-groups` 已注册（`EnvironmentGroupHandler.RegisterRoutes`）；`GET /components/:id/environments` 响应带 `groupId`。
- 单测：空分组可删 / 非空分组 `409 + {reasons}`（`internal/environmentgroup/service/delete_test.go`）。
- **已知缺口**：「删环境前统计配置覆盖行数」无单测——该行为由 `EnvironmentService.Delete` 内一次计数 + 审计日志承担，构造 `component_configs` 行需真实 DB；「删组件 → 分组随之消失」未实现（组件软删不触发 DB cascade，需服务层显式级联），状态以 [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md) 为准。

### 8.8 删除语义（与 `DELETE-CONTRACT.md` §6.5 / §6.6 同源）

| 决策 | 结论 | 对本章的影响 |
| --- | --- | --- |
| 删环境 / 删组件时，目标侧已部署资源是否回收 | **不回收**（平台侧与目标侧生命周期解耦） | §8.4「删环境」行只处理**平台侧**（DB 行 + 审计） |
| 「残留」的定义 | **只指平台侧**遗留（DB 行 / 对象存储对象 / 配置与审计） | §8.4「删组件」行的"分组应随之消失"须**服务层显式级联**（组件软删，DB `ON DELETE CASCADE` 不触发） |
| `component_config_history.environment_id` | **去 FK + 加 `environment_key` 快照列** | 删环境不再随机 500；历史按快照 key 可读 |
| `pipeline_stages` / `pipeline_task_templates` | **补 `deleted_at`** + **封父存在性校验** + **修 `pipelines` 唯一约束** | 见 `DELETE-CONTRACT.md` §6.6-3 |
| Artifact 孤儿对象 | **先堵源头 → 后做对账（仅报告，不自动删）** | 见 `DELETE-CONTRACT.md` §6.6-4 |
| Artifact 保留期回收 | 过期行**先删对象、后删行**；对象删失败 ⇒ 行保留 + `cleanup_state='pending_deletion'`，下轮自动重试 | `artifact/service/gc.go` = `expires_at` 的**唯一读取点**（`migrations/0016`） |
| Artifact 域内级联软删 | **未做** —— 删 org→service→component→pipeline 时的制品/对象处理 | `DELETE-CONTRACT.md` §6.4 |

**仍然有效**：§8.4 的"组内有环境则 `409 + {reasons}` 拒绝 / 组内空则允许硬删"；§8.5 的 `type`（平台策略标记）与分组**正交，不合并**；§8.6 的折叠状态**不落库**。

### 8.9 落地锚点

| 项 | 落地内容 | 代码 / 迁移锚点 |
| --- | --- | --- |
| 分组落库（§8.2） | 模型为 `Name` / `Description` / `OrderIndex`，**无** §8.2 DDL 中的 `key` 列、`(component_id, key)` 唯一约束与 `display_order`（排序列为 `order_index`）；§8.2 DDL 仅作示意 | `internal/environmentgroup/{models,repository,service,handler}`、`internal/environment/models/environment.go` |
| 删分组语义（§8.4 第 1/2 行） | `409 + {reasons}`（reasons 带组内环境条数）；空组硬删 | `internal/environmentgroup/service/environment_group.go`；单测 `delete_test.go` |
| 删环境告知（§8.4 第 3 行） | 删前统计该环境的配置覆盖行数并写审计告警，**不拒绝**（现行表为 `component_env_configs`，见 §10.8；旧 `component_configs` 已于 `0027` 退役） | `internal/environment/service/environment.go`；`internal/component/repository/env_config.go` 的 `CountByEnvironment` |
| 配置历史去 FK（B-14） | **已随旧模型退役**：`component_config_history` 于 `0027` DROP，现行版本序列直接内嵌于 `component_env_configs.version`（§10.8），环境信息以 FK 指向 `environments` | `migrations/0027_component_env_configs.sql` |
| stages/templates 补 `deleted_at`（B-15） | 两模型改 `common.Base`；旧唯一约束改 partial unique index（`where deleted_at is null`）；`StageService.Delete` 服务层级联软删模板 | `migrations/0009_stage_template_soft_delete.sql`、`internal/pipeline/models/{stage,task_template}.go`、`internal/pipeline/service/stage.go` |
| §8.4 第 4 行"删组件 → 分组应随之消失" | **未做**（组件软删不触发 DB cascade，需服务层显式级联 + 跨 repo 事务） | 状态以 [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md) 为准 |

---

## 9. 环境对接与部署拓扑（含「单机版」；裁定）

> **变更（2026-12-29，D-15 / hub#117 PR-2）**：「接入目标」（`targets`）已退役，**环境是唯一的对接单元**。`targets` 表、`environments.target_id` / `pipeline_runs.target_id` / `dispatch_jobs.target_id` 列与 `/targets` API 已物理删除；一次对接 = 一个环境行（`environments`），接入通道与凭据引用都在该行上。历史论证见 [console ui-10 决策记录 D-15](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-10-decision-records.md)。

> **起因**：console §7.12 补环境对接（`kubeconfig` / `ssh`）时暴露出「集群」一词被三种语境混用。本节钉死环境的语义、它与接入通道的关系、以及"平台自身所在的集群"这一特殊情形。

### 9.0 三层边界与术语消歧速查（本节为唯一权威落点）

**三层边界**：「集群 / 环境 / 组件」在多种语境下被混用——先钉死三层的边界与归属：

| 层 | 内容 | 归属 | 权威落点 |
| --- | --- | --- | --- |
| ① 能力 | 平台对环境做：构建 / 测试 / 发布 | 产品语义 | console §7 · hub API-REFERENCE · [exec-architecture](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/features/exec-architecture.md) |
| ② 接入 | 平台怎么够到环境：`kubeconfig` / `ssh`（hub 出站） | 产品语义 | 本节 §9.5 / §9.7 · console §7.12 |
| ③ 自身 | 平台自己（**hub / console + 数据库 + 内置执行体**）装在哪、谁装、怎么升级 | **运维实践，不进产品模型** | 本文件 §9.11 |

**现行事实**（一行结论；完整论证见 §9.1–§9.11）：

- **③ 的起点是手工 helm**，Gen0 基线**长期保留** → [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md)。
- **执行体属「平台自身」**：由 hub 在自身集群拉起一次性 Job，随 hub chart 部署（`EXEC_IMAGE`），环境侧无任何常驻组件 → §9.3 / §9.4。
- **② 通道 = `environments.access`（`kubeconfig` / `ssh`），hub 出站**：连接材料经 `credentials` 表（AES-GCM 信封加密）落 hub DB，环境行只持引用（`access_config.kubeCredRef` / `access_config.sshSecretRef`）→ §9.5 / §9.7。
- **单机版 = 环境恰好是平台自身所在集群**（部署位置巧合；勿为平台自身另建组件 / 环境）→ §9.3。
- **平台自身不进服务树 / 组件 / 环境模型**（避免自指契约漏洞）→ §9.4。
- **平台自身的部署与升级留在平台之外**（构建可吃狗粮；`Release` 不发布平台自身；六条理由见 §9.11）。
- **发布动作 = 推两组件镜像 + 版本矩阵 CM**（`console` / `hub` 两键，人工维护）→ §9.10。

**术语消歧**（同一词的不同含义，引用前先确认；每个词的权威定义仍在其所属章节）：

| 词 | 含义 A | 含义 B | 消歧做法 |
| --- | --- | --- | --- |
| **自举** | ⛔ **已停用**：曾指"平台发布平台自己"（随方案一并撤销） | ✅ **读时播种默认数据**（seed-on-read） | 含义 A 一律写「平台发布平台自己（已撤销）」；含义 B 写「seed-on-read」。**不再单用「自举」二字** |
| **集群** | ⛔ 被纳管对象一律写「**环境（Environment）**」，**不写**「集群」 | ③ **平台底座所在**的 K8s 集群；K8s 技术词（`ClusterRole` / `ClusterIP` 等）仍用「集群」 | 指"被纳管的对象"一律写「**环境（Environment）**」 |
| **环境** | ✅ 领域对象：`environments`（挂组件下，绑 `namespace` + `access` + `access_config`），**唯一的对接单元** | ⛔ 平台的运行环境（dev / staging / prod）——**不是领域对象** | 后者一律写「平台的运行环境（运维概念）」 |
| **组件** | ✅ 领域对象：`components`（叶子 = 服务组件，绑一个 git 仓库） | 平台自身的组件（**hub / console**，不进服务模型） | 后者一律写「**平台组件（hub / console）**」；执行体镜像随 hub 部署，同属平台自身 |
| **目标（Target）** | ⛔ **已退役**（D-15）：原 `targets` 表一行，现已删除；文档 / 代码 / UI 一律不再使用 | ⛔ 平台的运行环境 | 需要指代对接对象时一律写「**环境**」；历史论证见 D-15 |
| **通道（接入方式）** | ✅ `environments.access`：平台**怎么够到**环境 —— `kubeconfig` / `ssh`，均 hub 出站 | ⛔「网络通道」等泛称 | 一律写 `access=<值>`，凭据归属恒为 hub 侧（`credentials` 表） |
| **服务群（Service Group）** | ✅ 领域对象：`service_groups`，**服务树的根**，经 `org_id` 归属组织；一个组织可挂多个服务群 | ⛔ 不是组织——组织只是**权限隔离边界**（`orgs`），不带服务树 | 指服务树顶层一律写「**服务群**」；指隔离边界写「**组织**」。`service_trees` 表已删除（features/service-group.md） |

### 9.1 环境是对接单元

`environments` 一行 = **一个对接环境**，挂在一个组件下（`component_id`），承载三类信息：

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `component_id` / `key` / `name` | uuid / varchar | 归属组件 + 组件内唯一 key + 展示名 |
| `type` | varchar | 环境档位：`test` / `production`（与接入通道正交，见 §8.5） |
| `namespace` | varchar | 任务 Job / 发布在目标集群内的落脚 namespace |
| `access` | varchar(16) not null | 接入通道：`kubeconfig` / `ssh`；无默认值，服务边界 `validateAccess` 拒绝 `agent`（退役通道不得因缺省复活） |
| `access_config` | json | 非密配置 + 凭据引用（§9.7）：`kubeCredRef` / `sshSecretRef` / `kubeServer` / `sshTargets` 等；**本列不含凭据明文** |
| `status` | varchar | 可达性状态机：`unconfigured` → `configured_unverified` → `verified` / `failed`（console「运行连接测试」驱动） |

hub 以 `access_config` 引用的连接材料在自身集群拉起一次性 exec Job 执行任务；环境侧没有常驻进程，平台也没有入站暴露面（`internal/environment/models/environment.go`）。

> 流水线按 `env_type` 作用域化：`pipelines.env_type` 与环境的 `access` 通道须匹配，不一致的环境在 Trigger 入口被拒绝（§6.1 第 0 步）。

### 9.2 关系与不变式

```
components ──1:N──▶ environments   (environments.component_id，NOT NULL)
pipelines  ──1:N──▶ pipeline_runs  (pipeline_runs.environment_id，NOT NULL)
```

- `pipeline_runs.environment_id` 是 **NOT NULL FK** → **触发必须命名环境**（`TriggerRequest.environmentId` / `environmentIds`），不命名返回 400；环境必须属于流水线所属组件，否则 400。
- `dispatch_jobs.environment_id` 同为 NOT NULL，是 executor 领取与回调的路由键（原 `(cr_name, target_id)` 索引已改键为 `environment_id`）。
- 环境删除仍受 `DELETE-CONTRACT.md` §6 约束（被运行记录引用时的行为不变）。

### 9.3 「单机版」：环境恰好是平台自身所在集群

平台**允许与环境部署在同一个集群**——hub / console 装进同一 K8s 集群（如 [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md) 所记拓扑：kind `sdp-dev` + ns `sdp-workflow`），此时：

- 执行体 Job 在 hub 所在集群拉起，连到的环境**恰好也是本地集群**，流水线任务在本地集群内执行生效；
- 环境行里的 kubeconfig 指向的集群**恰好也是平台自身所在集群**——这只是**部署位置**上的巧合，不改变任何组件身份。

> **不变式**：不要为"平台自身"另建组件 / 另建环境——那会造出两个指向同一集群的行。
> 凡文档 / 代码 / UI 出现「环境」或「集群」，须能回答：**这里说的是哪个角色（被发布环境 / 平台底座）？**

### 9.4 平台自身不进产品模型（范围 = hub / console + 数据库 + 内置执行体）

平台自身 = **hub / console（+ 其数据库 + 内置执行体）**。平台自身**不进服务树 / 组件 / 环境**模型：

- 它不是 `components` 锚定的资源，故不受 `DELETE /components/:id` 级联约束——避免"删掉平台自己的组件"这类自指契约漏洞；
- 它的部署与升级**留在平台之外**：各仓 `build.sh` 产出的镜像 + chart 交付包 → **外部 helm / CI** 发布。裁决与六条理由见 §9.11。
- **执行体镜像随 hub 升级**：`EXEC_IMAGE` 由 hub chart 注入，执行体与 hub 同批升级，属 ③ 自身。

### 9.5 接入通道：`kubeconfig` / `ssh`（均 hub 出站）

② 接入层有两条通道，由环境的 `access` 选择，连接材料一律归 hub 侧（`credentials` 表，§9.7）：

| 通道 `access` | 发起方 | 凭据归属 | 执行形态 |
| --- | --- | --- | --- |
| `kubeconfig` | exec Job → 环境 apiserver | hub 侧（`credentials`，AES-GCM） | 环境 namespace 内建任务 Job（`internal/runner/exec/jobbuild`） |
| `ssh` | exec Job → 环境 sshd | hub 侧（`credentials`，AES-GCM） | 远程命令 / 脚本（`internal/runner/exec/execmode/vm.go`） |

**能力矩阵：谁执行由通道决定**

| 用户能力 | `kubeconfig` | `ssh` |
| --- | --- | --- |
| 连接 | exec Job → 环境 apiserver | exec Job → 环境 sshd |
| 测试 | 建 Job 跑 test 脚本 | 远程跑 test 脚本 |
| 发布 | Job：`helm` / `kubectl` | **制品分发到主机 + 启停服务**（脚本） |
| 执行命令 | 任务 Job 容器内 | **远程命令 / 脚本** |
| 工作区 | EmptyDir 卷 | **环境主机上的临时目录** |
| 隔离边界 | ns + SA + RoleBinding | **无**（SSH 用户身份即边界） |
| 凭据方向 | **平台 → 环境** | **平台 → 环境** |

**凭据风险**：hub 须主动网络可达环境；凭据与条目**一一对应**（不存在共享的万能凭据），单条失守影响面限于该条环境、不横向扩散；暴露量随直连条目数**线性叠加**。凭据物理存放：**AES-GCM 信封加密落 hub DB**（§9.7），明文不进 DB、API 只回显 `xxxSet: bool`。

**边界**：直连通道**进流水线执行路径**（发布 / 执行命令），不是仅手动诊断。

### 9.6 落地 gate

- 触发不命名环境 → 400；环境不属于流水线所属组件 → 400（hub `resolveEnvironmentBinding`）。
- `dispatch_jobs.exec_kind` 由环境的 `access` 盖章（`kubernetes` / `vm`），入队前拒绝其他通道。

### 9.7 环境接入模型与凭据承载

**模型**（SSOT = AutoMigrate）：

| 表 / 列 | 内容 |
| --- | --- |
| `environments.access` | `kubeconfig` / `ssh`，无默认值；服务边界 `validateAccess` 拒绝 `agent`（退役通道不得因缺省复活） |
| `environments.access_config` | 非密配置（JSON 列）：`kubeCredRef` / `sshSecretRef` 指向 `credentials` 行；`kubeServer` / `kubeInsecureSkipTLS` / `sshTargets` 等非敏感项 |
| `credentials` | 凭据值，**AES-GCM 信封加密**（`internal/credentials/codec`，密钥 `CREDENTIAL_ENCRYPTION_KEY`；未设时 dev 明文兼容并告警）。**明文不进 DB、API 只回显 `xxxSet: bool`** |

**三条形状约定**：

1. 同一张 `environments` 表承载两类通道（`access` 判别），凭据不以列挂环境，统一落 `credentials`。
2. 凭据直接存值但加密落库；不走「只存 ref、指向 hub K8s Secret / 外部 Vault」的引用名方案——本库拓扑无独立 secret manager。
3. 环境与组件一一归属（`component_id` NOT NULL），不做跨组件共享环境；多组件对接同一集群时各自建环境行、各自引用凭据。

**未定**：

- SSH 直连执行的**逐条命令审计落点**：`task_runs` 状态回流可依，但命令级证据链无独立表。
- 是否引入 `executor backend` 抽象（现按 `execmode` 包分 `kubernetes` / `vm` 两种实现，无插件化抽象）。

### 9.8 归档目标也可能是非容器机器

制品归档的落点（对象存储桶 / NFS 机 / 文件服务器）同样可能不是 K8s 资源。它与发布环境共享同一套 `access` 通道语义，但**生命周期不同**——归档是长期存储 + 保留策略，不是发布槽位（保留策略见 console §7.10）。console §7.10 归档说明条（MinIO + NFS 镜像）描述的是**参考形态**。

### 9.9 接入编排（已退役）

环境侧不再安装常驻代理：执行体由 hub 在自身集群按任务拉起一次性 Job（§6.1），用 task-scoped Secret 里的环境连接材料出站连到环境。原「runner 安装 / 升级编排」（join-bundle、enroll-token、agent_ops install/upgrade、版本比对）随 agent 接入模型整体删除。


### 9.10 版本矩阵（`package-versions` ConfigMap）

**机制**：部署平台时把**指定版本**的 console / hub 镜像**一并推入镜像仓库**；两者的版本对应关系由一份 **ConfigMap** 维护，**集成在 hub 的 chart 内**随 hub 一起分发。console 接入管理页**按该 CM 取值**展示配套版本。镜像仓库 = **平台默认 harbor**（`harbor.sdpworkflow.com`，sdp project，443 无显式端口；起为平台默认镜像事实源，harbor 为默认 registry 而非强制依赖；`localhost:5000` 仅作 harbor 未起时的 bootstrap 中转——详见 PLANS.md O-22 与 pytest 部署用例 `render_harbor_values`）。**registry 为可配置后端**：镜像地址经 `imageAddr` / `HARBOR_REGISTRY` / `HARBOR_PROJECT` 注入，可指向私有 harbor、云厂商镜像仓库、公网 harbor 或纯 docker registry 等任意兼容 OCI Distribution 的仓库，平台不钉死 harbor 产品或 harbor 专属 API。

| 要点 | 约定 |
| --- | --- |
| 内容 | `console` / `hub` 两个版本号（镜像 tag）的对应关系；执行体版本由 `execImage` 独立指定 |
| 载体 | ConfigMap 名 **`package-versions`**（用户定名），**集成在 hub chart 内**（随 hub 部署、随 hub 升级） |
| 部署形态 | 平台安装 = **一体化**：console / hub + 数据库 + 内置执行体镜像**同批装齐** |
| 事实源 | **hub 仓 `build/hub/versions.yaml`**（人工维护的配套清单，构建时渲染进 chart）；它是"当前官方发布版本"的**唯一事实源**。**仓库不参与推断**——各仓独立 release、tag 互不知情，"哪个 console 配哪个 hub"是**人的发布决定**，无法从任何仓的 tag 推导 |
| 消费方 | console 经 `GET /package-versions` 只读展示 |

### 9.11 平台自身的部署与升级（裁决）

> **裁决**：平台自身的部署与升级**永远在平台之外**——官方通道 = 各仓 `build.sh` 产出的镜像 + chart 交付包，由**外部 helm / CI** 发布。

**不采纳「自升级」的理由**：

1. **hub 是四重自指**：控制面 + 编排存储 + 制品来源 + 制品消费。升级 hub 的编排存在 hub DB 里、chart 由 hub 的制品库供、签名 URL 指向 hub Service——hub 起不来则**升级通道与回滚通道同时消失**，无法自救。
2. **必须放宽安全边界**：让 hub 对自己所在的 `sdp-workflow` 做 helm-upgrade 是**实质扩权**，需要集群级权限。
3. **不可灰度、不可回滚**：hub 建表靠启动时 AutoMigrate（只加不删），helm rollback 不还原已迁移的 schema。新版本一旦把控制面锁死，唯一救生索是手工 `kubectl`。
4. **观测真空恰好覆盖最关键的那次运行**：hub 重启期间，这次升级的记录 / 日志 / DAG 全在重启中的 hub 里——**最需要看清的运行恰好看不见**。
5. **收益错配**：平台组件数量固定（hub / console），升级者就是平台运维本人；通用流水线（版本历史 / 参数管理 / 一键回滚 / 审批）在自升级上边际收益低，而这些恰是外部 CI + helm 的强项。

**允许与不允许的分界**

| | 内容 | 理由 |
|---|---|---|
| ✅ 允许 | **hub / console** 的**构建**走平台流水线（编译、打镜像、打 chart tgz 并归档进制品库） | 吃狗粮验证 Build 链路；失败可重跑，无自指风险 |
| ❌ 不允许 | 平台组件的**发布 / 升级**走平台（`Release` 不发布平台自身） | 见上述理由；升级失败时平台无法自救 |
| ✅ 保留 | **Gen0 手工 helm 基线长期保留**，不是一次性过渡；每次破坏性变更（DB schema）都回到手工通道 | — |

**"独立升级页面上传组件包升级平台"**：**不做**。它不能挂在 console 下（console 本身是被升级对象，它挂了正是最需要该页的时候）；唯一可行形态是**平台之外常驻的 upgrade-controller**（Gen0 手工安装、永不自升级，自己服务静态页 + 执行其余两者的 helm 升级）——那是把"平台之外"这条通道产品化，不是把自升级做进平台。若将来要做，作为独立提案重开。

**DB schema 变更的处理**：hub 建表靠启动时 AutoMigrate（只加不删），破坏性变更（删列 / 改类型 / 收紧约束）不走 AutoMigrate——先备份存量表再手工迁移。

**写入点** —— 回答"发 release 时，版本写在哪里、由谁检查"

| 环节 | 落点 | 说明 |
| --- | --- | --- |
| ① 事实源（人工） | hub 仓 `build/hub/versions.yaml` | 两组件配套版本的**唯一人工填写点**。各仓独立 release（tag 互不知情），配套关系必须显式写下来 |
| ② 版本检查 | `build/hub/build.sh` → `resolve_versions()` | 清单缺失 / **任一键为空或非法 SemVer** → **构建失败**（带人话提示）；带 `-r1` 这类后缀 → 构建日志给 **NOTE**（非致命，提示其 SemVer 语义，见下）；`hub` 键 ≠ 本次 tag → **告警**（以 tag 为准）。`console` 键按清单取值 |
| ③ 渲染 | `build/hub/build.sh` → `render_chart_version()` + `render_package_versions()` | 把 tag 与清单值写进**交付包内的 chart 副本**（`output/charts/...`）；**不动仓内源文件**（源文件仍是模板基线 `v0.0.1`） |
| ④ 载体 | chart `templates/configmap-package-versions.yaml` + `values.yaml` 的 `packageVersions:` 段 | 渲染出 CM `package-versions`。**写入 `metadata.namespace`**（取 `{{ .Values.namespace }}`，默认 `sdp-workflow`）：所有名字空间内资源（Deployment / Service / PVC / 本 CM 及 console 两个 CM）统一注入 `metadata.namespace`，使 `helm template`（未带 `-n`）与 `kubectl apply -n <ns>` 渲染结果一致、`configMapKeyRef` 同 ns 解析正常（证据：`configmap-package-versions.yaml` 头部注释）。 |
| ⑤ 消费 | `templates/deployment-hub.yaml` → env `PACKAGE_VERSION_{CONSOLE,HUB}` | hub 端点 `GET /package-versions`（`internal/packageversion`） |
| ⑥ 触发 | `.github/workflows/release.yml`（GitHub Release published → `build.sh <tag>`） | — |

**版本号规范（SemVer 2.0.0）** —— 两组件版本号统一遵循 <https://semver.org/lang/zh-CN/>

| 规则 | 说明 |
| --- | --- |
| 形态 | `vMAJOR.MINOR.PATCH`，可带后缀 `-PRERELEASE` / `+BUILD`。`v` 前缀是 **git tag 约定、不属于 SemVer 本体**，写进 `Chart.yaml` 的 `version` 时去掉（`render_chart_version()` 已如此处理） |
| 谁维护 | **人工填写并维护**（`build/hub/versions.yaml`）。仓库**不知道**版本对应关系——各仓独立 release，配套关系是发布决定、不是可推导的事实 |
| 两组件可不同号 | 各自独立演进。**一套版本 = 两者的某一条组合**。现行约定为**同车交付**：`versions.yaml` 两键写同一版本号（如 `26.12.0`） |
| ⚠️ `-r1` 的语义陷阱 | `-r1` 是 **pre-release**，SemVer 规定其优先级**低于**同号正式版（`0.1.2-r1 < 0.1.2`）。若本意是"正式版之后的重制"，语义上更贴切的是升 patch（`0.1.3`）；`build metadata`（`+r1`）不参与优先级比较，**但 Docker/OCI 镜像 tag 不允许 `+`**，故镜像 tag 上只能用 `-` 形式 |
| 校验落点 | 见上表 ②：非法/空值 → 构建失败；带后缀 → NOTE。已实测 `helm lint` 接受 `Chart.yaml version: 0.1.2-r1`（0 failed） |

`build.sh` 同时把 tag 与清单值渲染进交付包内的 chart 副本（`render_chart_version()` 写 `Chart.yaml` `version` 与 `values.yaml` `imageAddr`；`render_package_versions()` 写 `packageVersions:` 段），**不动仓内源文件**。

**后续可选**：CI 侧增加"被引用的 console tag 是否真实存在"的一致性校验（需 GitHub API 查询）。这只能是**校验**，不得演化为"自动取各仓最新 tag 填进 CM"——配套关系是人工发布决定。

---

## 10. 补录表（按模型结构体补记）

> SSOT = `internal/db/db.go:83-105` 的 AutoMigrate 清单。本节补录 §1–§9 未覆盖的 9 张表，字段以各 model 结构体为准（非 DDL 推测）。

### 10.1 `pipeline_versions`（`internal/pipeline/models/version.go:19`；迁移 `0013`）

流水线定义的**不可变快照**：每次结构性编辑保存时捕获 stages+tasks 全量，触发时物化进运行 spec 的 `Tasks[]`。

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `pipeline_id` | uuid not null, index | 父流水线（FK 语义，§4） |
| `version` | int not null | 递增版本号；`(pipeline_id, version)` 唯一（`idx_pipeline_versions_pipeline_version`） |
| `snapshot` | jsonb not null | 快照体（`Snapshot` = pipeline 元信息 + stages/tasks 全保真副本；JSON 列以 `json.RawMessage` 存原字节，保证回滚还原原样） |
| `created_by` | varchar(128) | 触发保存的主体 |
| `created_at` | timestamptz | — |

### 10.2 `task_run_logs`（`internal/run/models/task_run_log.go:18`）

Runner 经 `MessageLogChunk` 流式回传的**日志分片**，hub 落库持久化（Runner Pod 消失后日志仍可查），是 `GET /runs/:id/tasks/:name/log` 的查询源。

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `pipeline_run_id` | uuid not null, index | 所属运行 |
| `task_name` | varchar(128) not null, index | 任务名；run 级输出用伪桶 `__run__`（`RunLevelLogBucket`） |
| `stream` | varchar(16) | `stdout` / `stderr` |
| `chunk` | text not null | 日志分片内容 |
| `created_at` | timestamptz | 排序键 = `(created_at, id)` 保序（Runner 单 WS 连接按序推流，无需显式 seq） |

### 10.3 `rollout_runs`（`internal/run/models/rollout_run.go:13`）

Deploy 型 TaskRun 的**渐进发布历史**，供 console 展示金丝雀权重随时间的变化。

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `task_run_id` | uuid not null, index | 所属 TaskRun（§4） |
| `phase` | varchar(32) not null default `Progressing` | Rollout 相位 |
| `current_step_index` / `current_weight` | int not null default 0 | 当前步进 / 权重 |
| `start_time` / `completion_time` | timestamptz 可空 | 起止时间 |

### 10.4 `resource_ownership`（`internal/permission/models/resource_ownership.go:20`；迁移 `0012`）

资源归属**权威源**（ACCOUNT-PERMISSION-MODEL §3）；`component_role_bindings.org_id` 冗余列降级为派生缓存（可重建、不可手改）。

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `resource_type` | varchar(32) not null, index | 资源类型 |
| `resource_id` | uuid not null, index | 资源 id；`(resource_type, resource_id)` 唯一（单属主 + 共享集，`0012` DDL 唯一索引） |
| `owner_org` | uuid, index | 属主 org |
| `allowed_orgs` | jsonb | 共享 org 集 |
| `created_at` | timestamptz | — |

### 10.5 `role_api_mappings`（`internal/permission/models/role_api_mapping.go:14`；迁移 `0012`）

「角色 → 接口」映射落表（ACCOUNT-PERMISSION-MODEL §5.1③），让某角色能打哪些接口可被独立审阅与对账，而不是散在路由注册语句里。

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `role_kind` | varchar(16) not null, index | `platform` / `component`（CHECK 落在 `0012` DDL） |
| `role_id` | uuid not null, index | 角色行 id |
| `action` | varchar(64) not null | action；`(role_kind, role_id, action)` 唯一（`0012` DDL 唯一索引） |
| `description` | text | — |

### 10.6 `audit_log`（`internal/permission/models/audit_log.go:13`；迁移 `0012`）

写操作审计**单表**（ACCOUNT-PERMISSION-MODEL §6），由审计中间件统一写、业务零手写；写失败降级为告警，不阻塞操作。

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `timestamp` | timestamptz not null, index | 事件时间 |
| `subject_type` / `subject` | varchar(16) / varchar(128) index | 主体（`sub` 或 `/group`） |
| `roles` | varchar(512) | 逗号连接的有效 action 集（供快速审阅） |
| `source_ip` | varchar(64) | 来源 IP |
| `action` | varchar(64) index | 如 `component:component:create` |
| `resource_type` / `resource_id` | varchar(32) / varchar(64) index | 目标资源 |
| `result` / `status_code` | varchar(16)（`success`/`failure`） / int | 结果与 HTTP 状态码 |
| `detail` | text | 补充信息 |

### 10.7 `permission_requests`（`internal/permission/models/permission_request.go:15`；迁移 `0012`）

权限申请审批流（ACCOUNT-PERMISSION-MODEL §7.2）；与 `pipeline_approvals` 是**两件事**（后者是流水线审批门），两模块只通过数据对接、无函数调用——审批通过经权限服务写一条带 `expires_at` 的绑定。

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `requester` | varchar(128) not null, index | 申请人（Keycloak `sub`） |
| `requested_role_id` / `requested_role_kind` | uuid not null index / varchar(16) not null | 申请的角色（`platform` / `component`，CHECK 落在 `0012` DDL） |
| `requested_resource_type` / `requested_resource_id` | varchar(32) / uuid | 资源范围（nil = 平台级） |
| `reason` | text not null | 申请理由 |
| `approver` | varchar(128) | 审批人 |
| `status` | varchar(16) not null default `Pending` | `Pending` / `Approved` / `Rejected`（CHECK 落在 `0012` DDL） |
| `effective_at` / `expires_at` | timestamptz 可空 | 生效 / 过期时间 |
| `created_at` / `decided_at` | timestamptz | 申请 / 决策时间 |

### 10.8 `component_env_configs`（`internal/component/models/env_config.go`；迁移 `0027`）

组件在**一个环境**的 values 文档：部署实际消费的每环境配置，按 `(component_id, environment_id)` 单调递增、只追加的版本序列（同 `PipelineVersion` 的形态）。run 通过 `config_snapshot_id` 钉住启动时使用的版本，rerun 默认复用该版本、可选 `useLatestConfig` 取最新。

取代旧的扁平行模型 `component_configs` / `component_config_history` / `component_config_snapshots`（`0027` 直接 DROP，当前无已 release 版本包、无兼容包袱）。§8.4 / §8.8 / §8.9 中对旧表的描述保留为**当时的决策记录**，现行表以本节为准。

一行承载两份文档：

- **`overrides`**：用户为本环境**显式设置**的键。只有这些键会作为 values 文件下发给部署；用户从未设置的键回落到 chart 自身默认值。从 `overrides` 删除一个键的语义是「恢复使用 chart 默认值」，而非「从部署中移除该键」。要显式移除某棵子树，写 `null`（如 `{"resources": null}`）——hub 的 unknown-key 校验对已知叶子的**祖先前缀**放行，对叶子的后代或错键拒绝（`ERR.05400004`）。
- **`base_chart_values`**：保存本版本时对组件 chart 默认值（`component_chart_values.values`，§10.9）的**快照**。它是 console 比对「chart 自上次保存后新增了哪些键」的基线；默认值本体不在此列。

secret 不进 values 文档：需保密的键以引用形态放在 `secret_refs`（`{ref, secret, key}`），被引用的 Kubernetes Secret **预存于目标集群**，chart 经 `secretKeyRef` 消费；exec 不创建、hub 不持有明文。

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `id` | uuid PK | — |
| `component_id` / `environment_id` | uuid not null | 作用域；与 `version` 组成唯一索引 `idx_component_env_configs_scope_version` |
| `version` | bigint not null | 每 (component, environment) 单调递增 |
| `comment` | varchar(512) | 版本说明 |
| `overrides` | jsonb not null default `{}` | 用户显式覆盖（嵌套文档） |
| `base_chart_values` | jsonb not null default `{}` | 保存时的 chart 默认值快照 |
| `secret_refs` | jsonb not null default `{}` | values 键 → Secret 引用 |
| `created_by` / `created_at` | varchar(128) / timestamptz | — |

### 10.9 `component_chart_values`（`internal/component/models/env_config.go`；迁移 `0029`）

组件的**当前 chart 默认值**：最近一次成功 Build 所产版本包内的 `values.yaml`。每组件一行、随成功构建覆盖；默认值归包所有，与用户覆盖解耦（同 VS Code settings / JSON Schema forms 的「默认值跟包走、覆盖独立」）。

**组件级而非环境级**：同一组件的全部环境渲染时共用这一份默认值，环境之间只在 `overrides` 上不同。

写入通路：Build 任务的 postflight 从交付包抽 `values.yaml`，以原始 YAML `PUT /runs/:id/chart-values`（run token）上传，hub 解码后 `UpsertChartValues` 覆盖本行（同时记录来源 run / chart 名 / chart 版本）。console 经 `GET /components/:id/chart-values` 读取。

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `component_id` | uuid PK | 每组件一行 |
| `values` | jsonb not null default `{}` | 解码后的 `values.yaml`（嵌套文档） |
| `source` | varchar(512) | 来源包名 |
| `chart_name` / `chart_version` | varchar(128) / varchar(64) | 抽取自包内 `Chart.yaml` |
| `last_run_id` | uuid | 产出该文档的 run |
| `updated_at` | timestamptz | 最近覆盖时间 |

**配置在 Release 中的消费形态**：环境 `overrides`（嵌套）与流水线模板自身的 values（扁平点路径）在 exec 侧合并为**单一** values 文件经 `-f` 交给 helm——helm `--set` 优先级高于 `-f`，两层若走不同通道会让模板压过环境。合并规则：环境赢、`null` 删键、chart 自带 `values.yaml` 未被覆盖的键保留。

### 10.10 `service_role_bindings`（`internal/permission/models/service_role_binding.go`；AutoMigrate，无独立迁移）

**服务群 / 服务两级管理员授权**（features/service-group.md §2.3 / §5.3）。一张表承载两级：两级授权在主体 / 角色 / 过期形态上完全一致，分表只会重复列。`resource_type` = `service_group` | `service` 决定 `resource_id` 指向谁。

| 列 | 类型 | 说明 |
| --- | --- | --- |
| `resource_type` | varchar(16) not null | `service_group` / `service`（与 `resource_id` 组唯一索引） |
| `resource_id` | uuid not null | 指向 `service_groups.id` 或 `services.id` |
| `org_id` | uuid（可空） | 冗余：写入时按资源反查 `service_groups.org_id`；服务群换组织时同事务级联（§3.5） |
| `subject_type` / `subject_id` | varchar(16) / varchar(256) | `user`（KC `sub`）/ `group`（组路径，带前导斜杠） |
| `subject_kc_id` | varchar(64) | KC 组 id——组授权**唯一**匹配键；建组同名重建不继承授权 |
| `role` | varchar(16) default `admin` | 首版只有 `admin` |
| `granted_by` / `granted_at` / `expires_at` | varchar(128) / timestamptz / timestamptz | `expires_at` NULL = 永久；过期行在 `ListMatching` 过滤，不是权限来源 |

**唯一索引** `(resource_type, resource_id, subject_type, subject_id)`——同一主体在同一资源上只有一行；重复授权 409。**守卫**：写入端点的鉴权在 handler（`CanManage`：组织管理员 → 服务群管理员 → 服务管理员），`DomainWriteGuard` 的 `(method, path)` 规则表表达不了「是否本资源管理员」；都不满足时回退平台级 `iam:user:manage`。

**与 `component_role_bindings` 的关系**：三者都是「主体 × 资源 × 角色」，但组件绑定面向**运行态动作**（viewer/editor/approver/admin 四角色 + 组织自定义），服务绑定面向**管理权**（谁能在服务群 / 服务下建资源、增删管理员）。组件级授权仍在组件详情·权限 Tab；服务群 / 服务级授权在服务树页详情卡。

# hub 内置执行架构（exec architecture）设计文档

> 模块：hub `internal/executor`（执行协调）+ `internal/runner/exec`（执行体）+ `internal/run/service`（运行态状态机）+ `internal/rollout` / `internal/canary`（灰度）；代码基线：hub `main` @ `20f45dc`。
> 相关文档：[coordination-design.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/features/coordination-design.md)（多副本门控与选主）、[run-retry-generation.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/run-retry-generation.md)（重跑代际与 per-run token）、[target-access-modes.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/target-access-modes.md)（目标连接材料）。
> 执行体源码真源：hub `internal/runner/exec/api/v1`（协议类型）；hub 与 exec 直接 import 同一包，无快照，依赖方向由 `./hack/wire-boundary.sh` 守卫。

## 1. 设计目的

**现状**：hub 是运行态唯一状态源——流水线运行的推进、审批门、重试、取消、灰度全部以 hub 关系表（`pipeline_runs` / `task_runs` / `pipeline_approvals` / `dispatch_jobs` / `rollout_runs`）为准，不存在第二个状态持有者。执行体不常驻：hub 在自身集群内按需拉起一次性 Job，Job 容器以目标连接材料连到目标环境完成一段 DAG 后退出。目标环境零写入——不装 CRD、不建 CR、不留常驻组件。

**问题**：运行态状态机需要同时满足四项约束：多副本下只有一个实例推进同一 run；审批门必须无 Job 在跑；重试必须跳过已成功任务；回调必须不可伪造。本文件描述这四项约束的落点。

**目的**：定义 exec 执行模型、运行态状态机、灰度观测三者的行为契约。

## 2. exec 执行模型

### 2.1 角色

| 角色 | 落点 | 职责 |
| --- | --- | --- |
| Executor | `internal/executor` | 领取 `dispatch_jobs` 行（`exec_kind` 非空的 apply 行）、拉起 Job、回收超时 |
| JobDriver | `internal/executor/k8s_driver.go` | 把一行 `ExecutableJob` 物化为 Secret + Job |
| 执行体 | `internal/runner/exec/execmode` | Job 容器入口（`cmd/runner/main.go` → `execmode.Run()`），按 `SDP_ENV_TYPE` 分派 kubernetes / vm |
| CallbackHandler | `internal/executor/callback.go` | `POST /api/v1/runs/:id/exec-callback`，回灌状态、日志、段终结 |

### 2.2 领取与多副本互斥

`RunExecutionRound` 每轮 `ListPendingExec(batch)` 取候选行，逐行 `MarkDispatching` CAS 占坑（`RowsAffected == 0` 即他实例已赢，静默跳过）。领取后的每个终局都落标记：`MarkLaunched`（成功）/ `MarkFailed`（退避重试）/ `MarkDead`（预算耗尽）。退避从 5s 指数增长、上限 2m；`maxExecAttempts = 10`。

一轮的触发有两个来源：run service 在 dispatch 行落 `pending` 时直接唤醒 executor（`Executor.Wake`，非阻塞、容量 1 可合并），以及 `EXEC_TICK_MS`（默认 5s）的兜底 ticker。ticker 只服务无人发信号的行——hub 重启留下的孤儿行、queued-run sweep 释放的 held 行、退避到期的 failed 行。standby 实例由 gate 拦住不跑 round，多副本同时被唤醒时由同一套 CAS 去重。

Executor 受协调框架门控：`SetSweepGate` 使 standby 实例整轮静默跳过，接管后续跑。

**并发上限的来源**（两级）：`EXEC_CONCURRENCY`（chart `execConcurrency`）是回退值；运维在 console「平台设置 → 执行容量」写入后（`PUT /api/v1/platform/settings/exec-capacity`，落 `platform_settings` 表 key `exec_capacity`，取值 1–500），executor 每轮领取前经 `CapacitySource` 读该值覆盖回退值。未写入 / 行损坏 / 越界 → 回退；其他 DB 错误 → 跳过本轮领取（不猜值）。调小上限**不终止在飞 Job**，只让后续轮次不再领取直到在飞数低于新上限。平台设置改完下一轮领取即生效；改 chart 值需 helm upgrade。路由挂 `platformGroup`（`RequirePlatformPermission(user:manage)`），并登记在 mutation census `guardedRoutes`。

### 2.3 Job 物化

Job 与其 task-scoped Secret 同名 `sdp-exec-<jobID>`，清理路径恒为一次删除对。

**Secret 内容**（`/var/run/sdp/conn`，0400 只读挂载）：

| key | 用途 |
| --- | --- |
| `ca.crt` | 平台 CA，回调 TLS 信任根 |
| `payload.json` | `ApplyPipelineRunPayload` 原样：hub 指定的 CR 名/命名空间 + 已解析 DAG；容器按声明顺序执行，不重排序 |
| `kubeconfig` | `exec_kind=kubernetes` 时必有 |
| `ssh_hosts.json` + `ssh_key` / `ssh_password` | `exec_kind=vm` 时必有（key 与 password 至少其一） |

**Job 容器**：单容器 `executor`，镜像 = `EXEC_IMAGE`（hub 启动必填，缺失 Fatal），无 command/args——镜像 ENTRYPOINT 即执行体。`BackoffLimit=0`、`RestartPolicy=Never`、`TTLSecondsAfterFinished=3600`（兜底，正常路径由 executor 显式删除）。

**Job 模板**（ConfigMap `sdp-exec-job-template`，chart 随装）：hub executor 每次拉起 exec Job 读取其 `template` 键，解析后只改写执行契约字段再提交。运维调整 pod 形态（resources / nodeSelector / tolerations / imagePullSecrets / `serviceAccountName` / 安全上下文 / 附加 env、卷）改模板即可（`kubectl edit` 或 helm `execJob.*` values），不改 hub 代码。

executor 接管、模板不可覆盖的字段：

| 字段 | 处理 |
| --- | --- |
| `metadata.name / namespace / labels` | 改写为 `sdp-exec-<jobID>` + 执行标签（Job/Secret 配对键 + 回收选择器） |
| `spec.selector / manualSelector` | 出现即拒绝 launch |
| `spec.completions / parallelism` | 强制 1/1，非 1 拒绝 |
| `spec.backoffLimit` | 强制 0（重试归 hub，k8s 侧重跑会重复消费 per-run token） |
| `spec.ttlSecondsAfterFinished` | 强制 3600 |
| `spec.template.spec.restartPolicy` | 强制 Never |
| `containers[0].name / image / imagePullPolicy` | 改写为 `executor` / `EXEC_IMAGE` / IfNotPresent |
| `containers[0].env` 中 7 个 `SDP_*` 契约项 | 剥掉模板同名项后追加，保证唯一 |
| 名为 `conn` 的卷与挂载 | 替换为任务级 Secret 挂载 |

ConfigMap 不存在 → 用内置默认形状（与 chart 默认模板等价）；ConfigMap 存在但非法（非 Job / 无容器 / 含冲突契约字段）→ launch 失败并在 dispatch 行记录解析错误，不静默回退；读取 ConfigMap 的 API 错误（如 RBAC 回退）同样上抛。

**hub 集群 RBAC**（chart `execRbac`，默认启用）：hub Deployment 挂 ServiceAccount `hub`，Role `hub-exec` 授予本命名空间内 `batch/jobs` 的 create/delete/get/list/watch、`secrets` 的 create/delete/get/list、ConfigMap `sdp-exec-job-template` 的 get。exec Job pod 自身身份由模板 `serviceAccountName` 决定（chart 默认留空 = 命名空间 default SA；exec 容器不访问本集群 API，无需额外权限；若填写则该 SA 须预先存在，chart 不创建）。

**注入 env**：`SDP_CALLBACK_BASE` / `SDP_RUN_TOKEN` / `SDP_RUN_ID` / `SDP_DISPATCH_JOB_ID` / `SDP_ENV_TYPE` / `SDP_EXEC_CONN_DIR` / `SDP_EXEC_IMAGE`。`SDP_EXEC_IMAGE` 的值是 exec Job 自身的镜像；Release task Job 的 helm / kubectl 容器默认复用该镜像（exec 镜像内置这两个工具），无需在镜像仓库中单独准备 helm / kubectl 镜像。

### 2.4 目标侧执行

- **kubernetes**：容器内以 kubeconfig 连目标集群，逐 task 建一次性 task Job（每个 TaskRun 恰好 1 个 Job / 1 个 Pod：0~2 个 init 容器 + 恰好 1 个主容器，用目标资源）。目标集群不出现任何平台 CRD/CR。
  - **init 容器按物料条件出现，与任务类型无关**：任务声明 `repo` 时加 `checkout`（git clone），声明 `consumes` 时加 `consume`（curl 下载制品）；两者共享 workspace EmptyDir。四个工具镜像（git / curl / helm / kubectl）的解析链一致：`SDP_JOB_IMAGE_<TOOL>` → `SDP_EXEC_IMAGE` → 编译期常量。exec 镜像自带 git 2.34 / curl 7.81 / sh / helm 3.14 / kubectl 1.30，所以部署态不需要 registry 里另有工具镜像；常量只在 `SDP_EXEC_IMAGE` 缺席（单测、裸本地运行）时到达。
  - **主容器按「hub 代写命令 / 用户自写命令」二选一**：Release 且无 Canary → `releaseContainer`（hub 生成 `kubectl apply` 或 `helm upgrade`，镜像取任务 `image`，缺省回退 helm / kubectl 工具镜像）；其余（Build / Test / Release+Canary）→ `mainContainer`（原样执行任务 `image` + `command`/`args`；Build 额外包一层制品契约 postflight）。Build / Test / Release+Canary 在容器层完全同构，差异只在命令内容与挂载。
  - **task Job 的 resources 有两级来源**：任务模板声明了 `resources`（流水线任务表单「资源配额」四项：CPU / 内存的 request / limit）时优先；未声明时由 exec 容器读自身 env `SDP_TASK_CPU_REQUEST` / `SDP_TASK_MEMORY_REQUEST` / `SDP_TASK_CPU_LIMIT` / `SDP_TASK_MEMORY_LIMIT`（chart `execJob.taskResources` 渲染进 exec Job 模板）填默认值；两级都空 = task Job 不设 resources。注意与 `execJob.resources` 的区别：后者是**底座集群 exec Job 自身**的配额，前者是**目标集群 task Job** 的，两层独立。任务级只声明 requests 时 limits 仍取默认值（两张 map 各自判空），不互相覆盖；但**同一张 map 内不做 key 级合并**——`requests` 一旦声明就整张采用任务级的，未写的 key（如只写 `cpu` 时的 `memory`）不会从默认值补齐，想保留默认 memory 就必须一并写出。任一默认值不是合法 k8s quantity 时四项整体放弃（不部分应用）。PriorityClass 不做，一律用目标集群默认值。
- **目标集群 RBAC**：只有一类身份——**kubeconfig 自带的 exec 身份**，平台不代为授权、也不在目标集群创建任何 Role / RoleBinding。
  - exec 以该身份建 namespace / `sdp-hub-ca` ConfigMap / task Job，并在每个 Release task Job 建成后立刻写入一个与 Job 同名的 Secret（`sdp-kubeconfig-<job>`，内容为 kubeconfig 原始字节，ownerReference 指向该 Job）。exec 删除 task Job 时**必须显式指定 `propagationPolicy=Background`**：ownerReference 只有在 owner 被删除且依赖项随之回收时才生效，不指定策略时 API server 会保留 Job 的 Pod 并把依赖项的 ownerReference 摘除，导致目标 namespace 残留孤儿 Pod 与 kubeconfig Secret。因此 kubeconfig 身份需要 job 命名空间内 `namespaces` 的 get/create、`configmaps`（`sdp-hub-ca`）的 get/create/update、`secrets` 的 create/delete、`jobs.batch` 的 create/delete；缺权限时 launch 失败并在 run message 中指明 verb / resource / namespace。
  - **所有 Release task Job 的主容器**（无论无 Canary 的 `release` 容器，还是 Release+Canary 走 `mainContainer` 的用户部署命令）都以只读卷挂载该 Secret，并通过 `KUBECONFIG` 环境变量指向它——**任务容器内的操作身份就是 kubeconfig 身份**，与 exec 容器完全一致，不做任何编码或转换。Release+Canary 任务的部署命令（`kubectl apply` 出 stable / canary 工作负载）同样要访问目标 API，容器级挂载与 Job 级卷声明必须对齐（hub `88d8c90` 补上了此前缺失的容器级挂载）。目标集群管理员通过控制 kubeconfig 的权限范围来控制平台能做什么，无需在目标集群预置任何 SA 或 Role。
  - task Job 不设置 `serviceAccountName`。只有 Release 任务会写入并挂载 kubeconfig Secret；Build / Test 任务既不挂载，也不会把 kubeconfig 落到目标命名空间。
- **vm**：容器内 ssh 到目标机执行 shell 脚本，退出码 0 = 成功、非 0 = 失败。目标机缺工具即失败，平台不补全。

### 2.5 回调

容器以 `SDP_RUN_TOKEN`（`sdp_run_` 前缀 per-run token，兼作制品上传身份）为 Bearer，经 https POST 帧。hub **不信任容器自报身份**：中间件校验 token 作用域，且 token 自带的 RunID 必须等于路径 `:id`；status 帧的 `EnvironmentID` / `PipelineRunName` / `PipelineRunNamespace` 由 hub 按 run 行覆写，容器声明一律丢弃。status 帧的 `runnerVersion` 是**唯一按容器自报采信**的字段：它是执行体二进制的构建标识（ldflags 注入，SemVer.stamp），hub 配置的是镜像 tag、无法得知实际运行的二进制，故以容器自报为准；该值只在协议帧内承载，hub 不落库（原 `targets` 两列回流链路因无消费方已随 hub#102 删除）。帧类型：`status_update` / `log_chunk` / `segment_done`。`segment_done` 触发段终结标记（dispatch 行清理）并推进状态机；run 终态时 `onTerminal` 钩子接管后续清理。

### 2.6 退役通道（不再存在）

gateway WS 长连、claim 轮询路由、`notify_jobs` 推送、`agent_op` 通道、target enroll/rotate/instance/heartbeat 均已物理删除。`internal/runner/exec/api/v1/protocol.go` 只声明 exec 回调通道实际承载的三种帧类型（`status_update` / `log_chunk` / `segment_done`），`execmode/callback.go` 的 `Send` 对其余类型一律丢弃。

## 3. 运行态状态机

### 3.1 读模型

触发时 hub 为每个 DAG 节点种一行 `task_runs`；`ApplyStatus` 回灌 phase。`TaskState`（名称/类型/依赖/phase/重试计数/审批判定）是该行的快照，是决策唯一输入。审批判定读自 `pipeline_approvals`（审计真源）。

### 3.2 决策函数

`Decide(spec, states) → Decision`，纯函数，不触持久化。按 spec 声明顺序遍历，任务可运行 ⇔ 所有 `DependsOn` 均 Succeeded 且自身 Pending。

| Action | 触发条件 | 调用方动作 |
| --- | --- | --- |
| `launch` | 存在可运行任务 | 入队一个 segment Job（`LaunchTasks` 按声明序），`ResumeFrom` = 已成功集 |
| `wait-approval` | 审批任务到达前沿且无判定 | 停车，不拉 Job |
| `wait-inflight` | 存在 Running 任务 | 等回调，不重拉 |
| `approved` | 审批通过 | 审批节点标 Succeeded（不跑 Job），重新决策 |
| `reject` | 审批拒绝 | 整 run 终态 Failed（无部分失败语义） |
| `retry` | 任务 Failed 且 `RetryCount < MaxRetries` | 重新入队 resume Job，跳过已成功 |
| `fail` | 重试耗尽 / 死锁（无可运行且无门） | 整 run 终态 Failed |
| `succeed` | 全部 Succeeded | run 终态 Succeeded |

审批节点通过后被归一化为 Succeeded（即便回流尚未写入），使下游依赖检查立即通过；拒绝节点不归一化，由 `firstRejected` 捕获。

### 3.3 推进入口

`PipelineRunService.Advance(runID)`：读取最新 apply payload → 组装 `taskStates` → `Decide` → 按 Action 执行（`enqueueSegment` / `setRunPhase`）。调用时机：触发、`segment_done` 回调、审批决定、重跑、取消、审批超时 sweep（`ApprovalExpired` 纯谓词，sweep 与人工决定经 Pending CAS 互斥）。

### 3.4 取消 / 重跑 / 审批超时

三者均 hub 本地终态，不经任何推送通道：取消直接置 Cancelled 并由 executor 终止在飞 Job；单任务重跑按 [run-retry-generation.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/features/run-retry-generation.md) 换发 token、按 `ResumeFrom` 重入；审批超时由 sweep 本地判负后 Advance。

## 4. 灰度观测与控制

### 4.1 角色

| 角色 | 落点 | 职责 |
| --- | --- | --- |
| `canary.Evaluate` | `internal/canary` | 纯决策函数（CR-free `State`），语义与原 runner 引擎逐字节对齐：步进权重、健康判定、暂停/晋升/回滚 |
| `rollout.Controller` | `internal/rollout/controller.go` | 单 rollout 单 goroutine 串行化 Advance + Control；每 tick 观察→决策→应用 |
| `rollout.Poller` | `internal/rollout/poller.go` | 持有全部活跃 Controller，按 `ClientFactory(targetID)` 连目标集群，受协调门控 |

### 4.2 观测与写入边界

canary / stable 工作负载由用户的 release task Job 部署，hub **只观测 + 决策 + patch 权重**（`DeploymentWeight`），不创建工作负载。每 tick 快照写 `rollout_runs`（`SnapshotSink`），终态经 `ResultSink` 映射回 `task_run` 并触发 Advance。

**副本预算在 rollout 生命周期内锁定（hub#121）**。权重拆分 `canary = ceil(weight × total / 100)`、`stable = total − canary` 里的 `total` 不能每 tick 从 live stable Deployment 的 `spec.replicas` 重读——`ApplyWeight` 恰好每轮都在改写这个字段，重读等于把自己上一轮的输出当分母，`replicas > 1` 的工作负载会在 2–3 个 tick 内被缩到全零。`Controller` 的取值顺序：`RolloutSpec.Replicas`（设置即覆盖，此前该字段实际是死字段）→ 首轮观测到的 live stable `spec.replicas`（读一次后锁定）→ `defaultTotalReplicas = 2`（首轮 stable 尚未建出的兜底）。`controller_test.go` 的 `reflectTotal` 让 fake 像真集群一样把上一轮写入的 stable 数量回报为 `TotalReplicas`，锁住这个不变量。

**灰度计划的唯一载体是任务的顶层 `PipelineTaskSpec.RolloutSpec`**（`json: rolloutSpec`），由 hub `buildSpec` 从任务模板的 `rolloutConfig` 填入；`jobbuild` 以它是否为空判定 Release 任务走哪条主容器路径。协议里曾另有一个 `ReleaseSpec.Canary` 字段，全仓无写入方，hub `d29dd62` 已删除；不要再往 `releaseConfig` 下挂 `canary`，配置只认 `rolloutConfig`。

**rollout 的启动权属于 master 扫描，不属于回调（hub#119）**。架构原则有两条：任务容器执行完任务只更新数据库里任务的对应字段，不与 hub 交互；hub master 定期扫描数据库进展、处理事务，与 runner 完全分离。据此 `exec-callback → ApplyStatus` 只写 `task_runs` 字段，**不再拉起 poller**；master 副本的 `Poller.tick`（已经 `coordGate` 门控）每轮扫描「Release 类型 + Succeeded + 带 `RolloutSpec` + 本地无 entry」的任务，从 `dispatch_jobs.payload` 反序列化灰度计划（`latestApply`）后注册 Controller。互斥由「master 唯一 + 本地 `entries` 即集群真相」给出，不需要跨副本锁，也不改 schema。候选集还要剔除 `rollout_runs` 里已终态的任务（hub#122）：Controller 到终态即被回收，否则下一 tick 会把仍然 Succeeded 的任务当成新候选、把已完成的灰度从 step 0 无限重启；非终态快照（Paused / Progressing）保留，master 切换后的 in-flight 接管不受影响。

这样同时消除了三个旧限制：多副本双开（两个副本各起一个 Controller 竞写 `rollout_runs`）、hub 重启丢 in-flight rollout（新 master 下一个 tick 自动接管）、`pause` 只命中持有 Controller 的副本（控制命令打到非 master 时由该副本经 pod 网络转发到 master，见下）。代价是启动延迟最多一个 tick（5s）。

**跨副本的三个保证（hub#120）**。「master 唯一」靠 lease，lease 有 10s TTL、2s 续约；旧 master 若暂停超过 TTL 后恢复，它的内存角色在下一个 coordination tick 之前仍是 master，`coordGate` 会放行一次 `discover`——此时新 master 已当选，两者都可能为同一任务注册 Controller。三项措施把这个窗口和它暴露的其他缺口一起收口：

- **注册前 CAS 认领（owner）**。`rollout_runs.owner_pod_ip` 记录当前持有 Controller 的副本。`Poller.Start` 先做条件 `UPDATE`，影响行数为 0 即认领失败、不注册；每 tick 复核本地 entry 的 owner，行已被别的副本接管则主动 retire。lease 窗口内的双开由「先到先得 + 后到放弃」兜底，不再依赖时序。
  **认领条件必须能区分「活着的对手」和「死掉的前任」**（kind e2e 抓到的第一版缺陷：条件写成 `owner='' OR owner=self`，master 死后 PodIP 留在行上，新 master 永远认领失败，灰度带着 `operator_paused=true` 却没有任何 Controller，`step_history` 冻结）。现行条件以 coordination 的活跃副本集（`Coordinator.ActivePodIPs`，与分片映射同源 `ListActive`）为判据：owner 在活跃集里且不是自己 → 对手，拒绝；owner 不在活跃集 → 鬼影，接管；活跃集为 nil（无信息）→ 保守拒绝外来 owner；活跃集只有自己（单副本幸存，failover 最常见形态）→ 任何外来 owner 都是鬼影，接管。最后一条必须显式分支：GORM 把空 slice 渲染成 `NOT IN (NULL)`，三值逻辑下恒不为真，朴素写法会把唯一幸存者永久锁在门外。
- **决策状态落库并在接管时恢复**。`canary.Status` 有 7 个决策字段，此前只有 phase / step / weight 到达 `rollout_runs`；新 master 重建 Controller 时从零状态起步，**操作员暂停会在首 tick 被静默释放**，失败计数归零，暂停计时时钟丢失。现在 `operator_paused / pause_start_time / pause_step_index / consecutive_failures` 四列随每次快照写入；discovery 对非终态快照构造 `Restore` 交给 `NewController`。**Phase 不恢复**——`Evaluate` 首 tick 按实时副本数重算，恢复 `RollingBack` 这类瞬态反而会把 Controller 钉死。恢复的 Controller 用默认副本预算（2）而不是在 stable 上重新锁定，因为 stable 的 `spec.replicas` 可能已被上一任的 `ApplyWeight` 缩小（否则复现 hub#121）。
- **控制命令经 hub 转发，不靠客户端跟随 hint**。浏览器只能到达 Envoy HTTPRoute → Service `hub:8080`（副本间负载均衡），master 的 Pod IP 从集群外不可路由；旧方案「standby 返回 409 + `master=<ip>` 让 console 重试」在浏览器端物理上不可行。现在 standby 收到 `POST /runs/:id/tasks/:name/rollout` 后，经 pod 网络转发到 `POST /internal/rollout/control`（与 coordination report 端点同一边界：外部网关不路由 `/internal`）。TLS 以 `hub.sdp-workflow.svc` 为 ServerName 验 hub 自身 CA——服务证书没有 Pod IP SAN，所以必须覆盖 ServerName，不用 `InsecureSkipVerify`。409 + hint 降级为 forwarder 无法构建或 master 未知时的兜底。

**定时暂停的时钟由 Controller 持有，引擎保持纯函数**。`Evaluate` 不读系统时钟：它接收 `now` 参数，并在首次落到带 `Duration` 的 pause step 时返回 `Decision.PauseStarted=true`；Controller 收到信号后写入 `PauseStartTime=now, PauseStepIndex=step`。**step index 一变就清空时钟**——无论是因为定时到期推进、操作员 promote 还是跳过畸形 step——否则上一个 pause step 的时间戳会泄漏进紧邻的下一个 pause step。此前 `PauseStartTime` 全库只有一个写入点且是置 nil，引擎的到期分支永远走不到，定时暂停只能靠 promote 放行（hub `135afd1`）。

**灰度读端点必须带 org 可见域中间件**：`GET /releases` 与 `GET /releases/snapshot/stream` 都从 ctx 读 `OrgScopeIDs`，读不到就 fail-closed 成空集。两者经 `ReleaseHandler.RegisterListRoute` 挂在 `scoped` 组、前置 `ResolveOrgScope`（hub `5fbf64f`），与 `/runs`、`/runs/facets` 同一装配方式；不要再把它们放回 `RegisterRoutes` 的裸挂载——那样 admin 也看不到任何灰度行，发布页的「暂停」会一直禁用。`release_routes_test.go` 锁住该装配。

### 4.3 操作指令

`Control(taskRunID, action)`：`pause` / `promote` / `rollback`，映射 `ControlAction` 1:1，在 Controller goroutine 内串行执行，不与 Advance 竞争。定时暂停经 `PauseStartTime` 记进入时刻、到时且健康才推进；时钟的上膛与清空都在 `applyDecisionState`（见上），promote 只是清空的路径之一。

## 5. 不变量

| # | 不变量 | 机制 |
| --- | --- | --- |
| E1 | 同一 dispatch 行最多一实例拉起 Job | `MarkDispatching` CAS + RowsAffected 门控 |
| E2 | 审批门前无 Job 在跑，审批停车后无残留 Job | `wait-approval` 不入队；reaper 杀 `dispatching` 超 `ExecTimeout` 的行；对已拉起的 `dispatched` 行按 Job 存在性探测（随 executor ticker，`EXEC_TICK_MS` 默认 5s），Job 已不在则连同 Secret 终止并转 `failed` 待重试，Job 仍在则仅刷新 `updated_at` 推迟下次探测 |
| E3 | 回调者即持 token 者 | 按 run 行反查校验，容器自报身份不采信 |
| E4 | resume / retry 不重复副作用 | `ResumeFrom` 携已成功集，容器跳过 |
| E5 | 一个 rollout 的 Advance 与 Control 不交错 | Controller 单 goroutine 串行 |
| E6 | 目标环境零平台对象 | 执行体不装 CRD、不建 CR（k8s 路径只建 task Job） |
| E7 | 平台不在目标集群授予或伪造任何身份 | exec 只以 kubeconfig 身份建 namespace / CA ConfigMap / task Job / kubeconfig Secret，从不创建 ServiceAccount / Role / RoleBinding；task Job 内的 helm / kubectl 同样以 kubeconfig 身份执行，权限边界完全由 kubeconfig 决定 |
| E8 | `dispatched` 行的回收只以 Job 存在性为准，时间不作回收依据 | `ReapTimedOut` 末尾 `reapOrphanedDispatched`：Job 存在 → `TouchDispatched` 只刷新 `updated_at`；Job 不存在 → `Terminate`（连带删同名 Secret）后 `MarkFailed` 进退避重试；探测出错不动行。`updated_at` 仅决定何时被再次探测（`ListStaleDispatched` cutoff），超时判定仍只在 `dispatching` 态 |

## 6. 验证 gate

- hub `go build / vet / test` + `gofmt`（含 `orchestrator_test.go` 决策矩阵、`callback_test.go` token 校验与 `runnerVersion` 转发、`poller_test.go` 串行化、`reap_dispatched_test.go` dispatched 行 Job 存在性探测四分支、`k8s_driver_test.go` Job 不在仍删 Secret）。
- `./hack/wire-boundary.sh`：hub 二进制不依赖 exec 实现包、协议包保持叶子（import 白名单）PASS。
- helm template：`execImage` 为 required，缺失即渲染失败；`execRbac.enabled=true` 渲染 SA/Role/RoleBinding 三件套且 hub Deployment 挂 `serviceAccountName`，关闭时三者均不渲染。
- `executor` 包 `job_template_test.go`：无模板走内置默认、模板 pod 形态保留 + 契约字段改写、非法模板 / 缺 key / API 错误三种失败路径均不创建资源。
- 真集群 E2E（kind / 云）：触发 → segment Job → 回调 → 终态；审批停车与通过；重试跳过；灰度 patch 权重。随部署窗口执行。

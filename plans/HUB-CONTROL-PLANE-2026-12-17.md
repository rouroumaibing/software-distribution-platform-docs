# hub 唯一控制面设计（推翻裁决 1 / 作废 EXEC-CONTROL-CHANNEL）

> 状态：**已裁决（2026-12-17），待实施**。本文修订 `RUNNER-INHUB-EXECUTOR-2026-12-17.md` 的裁决 1（DAG/CR 归属），并作废 `EXEC-CONTROL-CHANNEL-2026-12-17.md`。设计措辞与结构依据 software-story-design。

## 1. 设计目的

### 1.1 先校正问题定义

动笔前先剥离被混为一谈的四层——这是需求得以正确落地的第一步：

| 层次 | 内容 | 判定 |
|---|---|---|
| 症状 | 目标环境被写入 CRD / CR / 执行 Job | 真实：runner 的 controller 用目标 kubeconfig 建 manager（`execmode/kube.go:92`），CRD 装在目标（`:60`），CR 建在目标（`:78`），执行 Job 建在目标（`taskrun_controller.go:116`） |
| 曾被当成原因 | "CR 建在目标集群"（裁决 1） | 只是症状的位置描述，不是根因 |
| 曾被当成目标 | "去掉 CR / 不装 CRD" | 是手段，不是目标 |
| **真正底层需求** | 目标环境零侵入（平台不留任何常驻组件或私有对象）+ hub 为唯一控制面与唯一状态源 + 页面功能（灰度/重试/审批门）完整保留 | 这才是要达成的东西 |

根因：编排的"状态机"与"执行"历史上都绑在 runner 常驻的目标集群上。runner 收编进 hub 后，这个"就近"前提已消失，但 CR 的位置没跟着变，于是目标集群继续被写入平台对象。

两条被否决的路径（避免反复）：
- **否决"CR 搬到底座 + controller 跨集群"**：controller-runtime 单 manager 只能 watch 一个集群；要观测目标工作负载就又得在目标跑 controller，回到侵入；且双状态机（hub 表 + CR）并存。
- **否决"去掉 CR 同时砍掉页面功能"**：灰度/重试/审批门是用户明确要保留的业务功能，不能因改造退化。它们的可观测语义本就来自 hub 的表（`StageProgress` derived on read from TaskRuns，`pipeline_run.go:240`），页面从不读目标 CR——保留功能根本不需要保留 CR。

### 1.2 关键澄清：两种"编排"不是一回事

- **静态定序**（用户裁决 1）：前端配置时把任务执行顺序定死，写进 JSON 的 `stage`/`dependsOn`/`executionMode`；hub 与 runner 都不重新排序。这一条**完全不变**。
- **运行态状态机**（本文"hub 唯一控制面"指的就是这个）：哪个任务现在该启动、审批是否通过、失败要不要重试、灰度走到第几步——这些**动态推进**由谁做。本文裁定由 hub 做。

证据表明静态定序已经落地且无重排：hub 生成 payload 时把 stage/serial 翻译成 `DependsOn`（`pipeline_run.go:1490-1511`，手填 DependsOn 优先）；controller 运行时只读 payload 里定好的 DependsOn 与声明顺序放行（`findRunnableTasks`/`serialBlocked`），不重算拓扑。本文要消掉的是 controller 里**重复的第二套 serial 判断**（`serialBlocked` 与 hub 的 `pipeline_run.go:1504` 语义重叠）——顺序只认 payload 一处。

### 1.3 目标与基线

- 类型：架构重构（改变运行态状态机归属与 CR/CRD 去向，不改页面功能、不改静态定序规则）。
- 硬约束（用户裁定）：① 目标环境零写入、零常驻、零 CRD；② 执行 Job 一律建在 hub 底座集群；③ 灰度/重试/审批门完整保留；④ 顺序前端静态定死，运行时不重排。
- 基线：`RUNNER-INHUB-EXECUTOR` 六项裁决（裁决 1 由本文推翻，其余 2-6 不变）；hub/runner/docs 三仓 main，本轮开始均 clean。

## 2. 核心方案（结论先行）

**一句话方案**：删除 PipelineRun/TaskRun/Rollout CR 与 runner 的 controller stack，把运行态状态机（定序推进、审批门、重试、灰度）整体实现在 hub 进程内、以 hub 的关系表为唯一状态源；hub 按前端静态定好的顺序，逐个把 task 级一次性 Job 建在底座集群，Job 内用注入的目标 kubeconfig 直接对目标环境执行 kubectl/helm/ssh；状态经 exec-callback 回灌 hub，页面读 hub 表。

```
前端（静态定序，唯一顺序来源）
  └─ JSON: stage / dependsOn / executionMode
       ↓ 触发时照抄进 payload（不重排）
hub 底座集群（唯一控制面 + 唯一状态源）
  ├─ pipeline_runs / task_runs / pipeline_approvals / rollout 状态表
  ├─ 运行态状态机：按 DependsOn 推进 + 审批门 + 重试 + 灰度决策
  ├─ executor：逐个 task 建一次性 Job（底座）
  │    └─ Job 内 target client（目标 kubeconfig）→ kubectl/helm/ssh → 目标环境
  └─ exec-callback：Job 回灌状态 → hub 表 → 页面
目标环境（纯被操作对象）
  └─ 只有业务负载（Deployment/Service/Ingress/产物），零 CRD / 零 CR / 零 runner / 零平台 Job
```

## 3. 设计逻辑（取舍与因果链）

### 3.1 唯一状态源：hub 关系表，不双写

现状 hub 已经有完整编排状态表：`task_runs`（含 CRName、phase、timing）、`pipeline_approvals`、`pipeline_runs`，且 `ApplyStatus`（`pipeline_run.go:970`）已经把 runner 上报的 task 状态回灌到这些表。也就是说 hub 早就是"对外呈现/审计"的权威，CR 状态机只是执行层又复制了一份。

修订后：hub 表从"审计副本"升格为"唯一状态源"，CR 消失，回灌链路保留（callback 帧形状沿用 runnerproto），双状态机问题从根上消除。

### 3.2 灰度状态机迁 hub（最大的工作量，必须说清）

灰度 controller 的 34KB 逻辑（`rollout_controller.go`）本质是"观测目标工作负载状态 + 按 step/pause/weight 推进 canary/stable"。它依赖 controller-runtime 的 `Owns(Deployment/Service/Ingress)` 事件加速与 `RequeueAfter` 定时回查（`:110,155,267`）。

迁 hub 的形态：
- **观测**：hub 侧起一个轻量 poller，用目标 kubeconfig 构造 client-go clientset，按 `healthCheckInterval` 定时读目标 Deployment/Service/Ingress 状态（替代 `Owns` watch）——这正是"目标侧零 watch"的要求，与零侵入一致。
- **决策**：`rollout_controller.go` 里的纯决策函数（canary decision / step 推进 / 权重计算）是与 K8s 事件机制解耦的纯逻辑，可整体移植到 hub；事件驱动 wrapper 换成 hub 的 tick 驱动。
- **执行**：决策产物（改权重、切流量、回滚）由 hub 经 target client 直接 patch 到目标工作负载，不再写 Rollout CR 的 Spec/Status。

取舍：从事件驱动变定时轮询，灰度收敛延迟从毫秒级变为 `healthCheckInterval` 级（秒级）——这是零侵入的代价，可接受，且原 controller 本就有 `RequeueAfter` 定时回查，行为差异可控。

### 3.3 静态定序的执行语义（对齐裁决 1）

hub 状态机严格按 payload 里的 `spec.Tasks` 顺序与 `DependsOn` 推进，不引入任何拓扑重排：

- 初始化：hub 触发时为每个 task 建一条 `task_runs`（phase=Pending），顺序与 payload 一致；
- 推进时机：每次 callback 回灌某 task 终态后，hub 扫描 Pending task，仅当 `DependsOn` 引用的 task 全部 Succeeded 时才放行下一个（等价于现有 `dependenciesSatisfied`）；
- 串行阶段：顺序已在 payload 的 DependsOn 里（hub 触发时由 stage/executionMode 编译，`pipeline_run.go:1504`），hub 不再用 `serialBlocked` 二次判断；
- 审批门：审批 type 的 task 不建 Job，停在 WaitingApproval，等 `pipeline_approvals` 有决定后放行（复用 hub 现有 ApproveTask 逻辑）；
- 重试：task 失败时 hub 按 `RetryPolicy.MaxRetries/Backoff` 重新入队 task 级 Job（逻辑从 `taskrun_controller.go:151-162` 移植）；
- 灰度：release task 带 RolloutSpec 时，hub 启动 §3.2 的灰度 poller，task 终态由灰度状态机判定。

状态机建模见 §5。

### 3.4 target client 的边界（概念）

引入概念 **跨集群执行客户端（target client）**：由目标 kubeconfig 构造的 client-go client，仅在 hub 侧使用，职责严格限定：
- 允许：对目标集群业务负载 Get/List/Create/Update/Patch；Job 内 kubectl/helm 经它连接目标；灰度 poller 经它读状态。
- 禁止：watch/ListWatch 目标集群（零侵入）；读写平台 CRD/CR（目标没有）。

## 4. 核心数据结构与接口

本次为重构（结构与接口多数已存在），只列主要修改点：

| 组件 | 修改点 | 文件 |
|---|---|---|
| hub 状态机 | 新增 run 编排器：按 payload DependsOn 推进 task 级 Job、审批门、重试；替代 controller 的 `findRunnableTasks`/`serialBlocked` | `internal/run/service/`（新增 orchestrator.go） |
| hub 灰度 | 移植 canary 决策纯函数 + 目标工作负载 poller（RequeueAfter → hub tick） | `internal/run/service/`（port rollout decision） |
| hub executor | 从"一个 run 一个 Job"改为"一个 task 一个 Job"；`buildJob` 注入 `KUBECONFIG` 指向挂载的目标 kubeconfig | `internal/executor/k8s_driver.go` |
| hub callback | 沿用 runnerproto 帧形状； ApplyStatus 回灌后触发编排器推进下一 task | `internal/executor/callback.go` |
| hub 配置 | 新增灰度 poll 间隔等；沿用 EXEC_CA_FILE / target kubeconfig 解析 | `internal/config/config.go` |
| runner | execmode 的 k8s controller stack 退役；保留 execmode 入口，改为"单 task 执行器"（kubectl/helm/ssh，回报 status） | `internal/execmode/`、`internal/controller/`（退役） |

**作废**：`EXEC-CONTROL-CHANNEL-2026-12-17.md` 整体作废——hub 即唯一状态源，审批/取消/重跑/灰度直接改 hub 表与调度，不需要 WS push，也不需要 Job pull 命令通道。

## 5. 状态机与端到端验证

### 5.1 run 状态机（hub 编排器）

```mermaid
stateDiagram-v2
    [*] --> Pending: 触发 run，建 task_runs(Pending)
    Pending --> Running: 存在 DependsOn 全 Succeeded 的 Pending task → 建 task Job
    Running --> WaitingApproval: 审批 type task 启动，无决定
    WaitingApproval --> Running: pipeline_approvals 有通过决定 → 放行后续 task
    WaitingApproval --> Failed: 拒绝决定
    Running --> Running: task 失败且 retry < MaxRetries → 重新入队（Backoff）
    Running --> Failed: task 失败且重试耗尽
    Running --> RolloutProgressing: release task 带 RolloutSpec → 启动灰度 poller
    RolloutProgressing --> Succeeded: 灰度权重到 100% 且健康
    RolloutProgressing --> Failed: 灰度决策失败/回滚
    Running --> Succeeded: 所有 task Succeeded
    Pending --> Cancelled: 取消命令
    Running --> Cancelled: 取消命令
    Succeeded --> [*]
    Failed --> [*]
    Cancelled --> [*]
```

非法事件（终态后再回灌、stale generation 帧）沿用现有 generation gate（`pipeline_run.go:977-1000`）丢弃，不迁移。

### 5.2 端到端验证

触发 kubernetes run → 前端静态顺序写入 payload → 断言 payload 顺序与前端配置一致（不重排）→ hub 入队 → executor 在**底座**建 task Job + Secret → 目标集群巡检断言**无** CRD/CR/平台 Job → Job 内 target client kubectl/helm 部署到目标 → callback 回灌 hub task_runs → hub 编排器放行下一 task → 审批 task 停 WaitingApproval，点通过后放行 → 失败 task 按策略重试 → release task 灰度 poller 推进权重到 100% → run Succeeded → 页面 stage/灰度进度/审批状态与 hub 表一致。

四类控制指令（审批/取消/重跑/灰度）端到端生效；多 run 并行按 runID 隔离，无串台；目标集群全链路零平台对象写入。

### 5.3 资源闭环

底座 task Job + Secret：executor 在 task 终态 callback 后删除（沿用现有终态清理 + TTL 兜底）；hub 灰度 poller：随 release task 终态停止；target client：无长连接，poller 用短请求；目标业务负载：平台创建/更新，非平台私有对象，不属回收范围。多 run 并行靠 run 级 namespace/label 隔离。

## 6. 一致性校验

| 维度 | 结论 |
|---|---|
| 核心前置性 | 核心方案第一屏可见；静态定序与运行态状态机分离讲清；推进流程到可实现粒度 |
| 概念一致性 | "编排"已拆为静态定序 / 运行态状态机；target client 全文同义 |
| 状态机完备性 | §5.1 每状态含迁移条件与事件去向；非法事件沿用 generation gate |
| 层次一致性 | hub 表为唯一状态源；target client 只碰业务负载，不碰平台对象 |
| 端到端闭环 | 零侵入可巡检断言；四类控制可验证；资源释放责任明确 |
| 安全性 | 复用 per-run token 回调鉴权与 target kubeconfig secretRef；无新凭据面 |
| 可靠性 | 重试/回滚/generation gate 沿用并移植；定时轮询替代 watch，行为可控 |
| 可测试性 | 编排器、灰度决策纯函数可单测；目标零写入可巡检；端到端可观测 |
| 未决 | 灰度 34KB 移植是主要工作量，实施前需拆分任务并评估回归面 |

## 7. 变更历史

| 日期 | 变更内容 | 原因 |
|---|---|---|
| 2026-12-17 | 首版：推翻裁决 1（CR 建目标集群），确立 hub 唯一运行态状态机 + 前端静态定序不变 + 目标零侵入 + 页面功能保留；作废 EXEC-CONTROL-CHANNEL | 用户校正问题定义：零侵入是最初背景；页面功能与 CR 解耦；"hub 编排"指运行态状态机而非重新排序 |

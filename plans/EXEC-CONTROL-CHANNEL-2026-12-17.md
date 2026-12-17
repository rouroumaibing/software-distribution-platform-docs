# exec 控制通道设计文档（in-hub executor 运行时控制指令下发）

> 状态：**已作废（2026-12-17，保留作历史设计稿，不实施）**。本文的 Job-pull 控制命令通道建立在"CR 建在目标集群、controller 在目标侧消费 intent"的前提上；该前提随裁决 1 被 `HUB-CONTROL-PLANE-2026-12-17.md`（PLANS #41）推翻而不再成立。hub 成为唯一运行态状态源后，审批/取消/重跑/灰度直接改 hub 表与调度，无需 WS push 也无需 Job pull 通道。原触发源：裁决 2 B2 阻塞点，登记 #40（已作废）。
>
> 代码起点：hub `c1928ba`、runner `ecf75bb`（均为 2026-12-17 阶段 4-B1 完成后）。

## 1. 设计目的

in-hub executor 已把"执行"收编为 hub 集群内的**一次性 Job**：apply 类 dispatch 行（`exec_kind` 非空）由 executor CAS 领取、拉起 runner 镜像 Job，容器内连目标环境执行 DAG 并经 HTTPS `exec-callback` 回灌状态（阶段 1-3 已落地）。但**运行时控制指令**——人工审批（approve）、取消（cancel）、单任务重跑（rerun）、灰度控制（rollout）——仍走另一条轨：

```
Approve/Cancel/Rerun/ControlRollout (run service)
  → enqueueControlJob → dispatch_jobs 控制行 (exec_kind 空, kind=approve|cancel|rerun|rollout)
  → gateway 投递泵 ListPending + HTTP ServeClaim (per-instance 凭据鉴权)
  → 常驻 runner 进程 claim → dispatch handler 打 intent 到目标集群 CR → controller stack 消费
```

按裁决 2 摘除 gateway WS / claim / runner_instances 后，这条轨的**消费者（常驻 runner）消失**，四类控制指令入队后无人领取：审批点了不生效、取消/重跑/灰度命令石沉大海。这不是可接受的"已知限制"——审批是人工门禁的核心、取消是运行安全的兜底。

本设计目的：**在一次性 Job 模型下重建运行时控制指令的下发通道**，使裁决 2 可以完整摘除 gateway WS 而不损失这四类功能。目标类型：新功能（复用 dispatch_jobs 行形状、四个 dispatch handler、exec-callback 鉴权链），非新模块。

约束前提（来自既有裁决，非重新仲裁）：
- 裁决 1：PipelineRun/TaskRun/Rollout CR 建在**目标集群**，任务内核随 runner 镜像带走；hub 不持有目标集群的 controller runtime。
- 裁决 3：上报走 HTTPS + 任务级一次性 runtoken；本通道复用同一鉴权与信任锚，不新建机器身份。
- 裁决 2：gateway WS / per-instance 凭据 / enroll / runner_instances 全链退役，控制通道不得复活它们。
- 无历史 release，测试环境拆装重建，不做存量迁移。

## 2. 核心方案（结论先行）

**一句话方案**：把控制指令的下发从"hub push 给常驻 runner"翻转为"**Job 内 runner 用其 runtoken 定期向 hub pull 本 run 的待处理控制指令**"；hub 侧四个控制入口（approve/cancel/rerun/rollout）照旧写 `dispatch_jobs` 控制行（审批仍双写 `pipeline_approvals` 做审计与状态机），新增一个只读 GET 端点按 runtoken 鉴权返回该 run 的未消费命令；Job 内复刻 WS 轨的四步——拉到命令交给现成的 dispatch handler 打 intent 到目标 CR，收到的命令行标记 `dispatched` 避免重复消费。

**为什么是 pull 而不是 push**：
- 一次性 Job 生命周期短、IP/端口不可寻址、Pod 重建频繁——push 需要地址发现 + 长连接保活 + 重连，等于把退役的 gateway 又搬回容器侧。
- runtoken 已随任务 Secret 注入 Job、已能 authorize `exec-callback`（POST）；同一 token 开一个只读 GET 是**对称复用**，无需新凭据、新握手。
- hub 侧"决定"本来就落库（审批落 `pipeline_approvals`，命令落 `dispatch_jobs`）——DB 是天然的命令总线，pull 只是读它。

**核心链路**（四类命令同型，以审批为例）：

```mermaid
sequenceDiagram
    participant U as 审批人(console)
    participant H as hub (run service)
    participant DB as PG dispatch_jobs / pipeline_approvals
    participant J as Job 内 runner (execmode)
    participant T as 目标集群 (CR + controller stack)
    U->>H: POST approve (决策)
    H->>DB: 事务写 approve 控制行 + pipeline_approvals 终态
    Note over J: 周期内 poll (默认 2s, 复用 pollInterval)
    J->>H: GET /api/v1/runs/:id/control-commands (Bearer runtoken)
    H->>H: RunTokenScopeGuard 校验 runID==token.runID
    H->>DB: 查该 run 未消费的控制行 (state=pending, kind in 四类)
    H-->>J: 命令列表 (kind + payload)
    J->>T: 本地 dispatch handler 打 intent (annotation/spec)
    J->>J: controller stack 消费 intent, 推进 DAG
    J->>T: (rerun) 删目标 TaskRun 触发重建
    J->>H: POST exec-callback status_update (回灌终态)
    J->>H: 确认命令已消费 (见 §3.4 ack)
    H->>DB: 命令行标 dispatched
```

**取消的等价简化**：cancel 命令拉到后，Job 内 `CancelHandler` 打 `AnnCancelRequested` → PipelineReconciler 删除在途 TaskRun → run 落 Cancelled → execmode 的终态 poll 检测到 Cancelled → Job 退出（非 0，hub reaper 不再重排终态 run）。无需 hub 直接 `Terminate`（Job 在 hub 集群，hub 当然能删，但让命令路径统一经目标 CR 可保持"hub 不碰目标集群"边界与审计一致）。

## 3. 设计逻辑

### 3.1 核心取舍

| 决策点 | 选择 | 理由 | 代价 |
|---|---|---|---|
| 下发方向 | Job pull（GET）而非 hub push | 一次性 Job 不可寻址；runtoken 已双向可用；DB 已是命令总线 | 秒级轮询延迟（审批/取消这类人工操作可接受）；hub 多一个 GET 端点 |
| 命令存储 | 复用 `dispatch_jobs` 控制行（kind 四类），不建新表 | 行形状/索引/invariants 已验证；与 WS 轨同形，切换期可对照 | 需给控制行加"消费确认"语义（见 §3.4） |
| 审批一致性源 | `pipeline_approvals` 表为准，控制行为"投递载体" | 审批状态机/审计/双写事务已落地；pull 端可直接读审批表派生命令，避免双源 | 审批入口需保证"审批表终态"与"控制行"同事务（现状已是，不动） |
| 鉴权 | 复用 runtoken + `RunTokenScopeGuard` 白名单加 GET 路径 | 零新机器身份、零握手；越权面与 exec-callback 同型（token.runID 绑定 run） | GET 需加入 scope guard 白名单与 domain_guard |
| 与 WS 轨关系 | 新增 pull 端点与现有 `ServeClaim` 并存过渡；全部 gate 绿后随 B2 摘 `ServeClaim` | 降低切换风险，四个 handler 不用改 | 过渡期两种轨并存（靠 `exec_kind` 分行隔离，互不消费） |

### 3.2 命令生命周期状态机

控制行复用 `dispatch_jobs.state`，语义收窄为审批/命令投递专用：

```mermaid
stateDiagram-v2
    [*] --> pending: 控制入口写行 (approve/cancel/rerun/rollout)
    pending --> dispatched: Job pull 到 + 本地 handler 应用 intents 成功
    pending --> pending: Job pull 到但目标 CR 尚未就绪 (handler 返回 not-found, 下轮重试)
    dispatched --> [*]
    pending --> dead: 行超过命令 TTL (run 已终态/超时 reap)
    note right of pending: pull 是无状态的: GET 不改状态;<br/>dispatched 由独立的 ack 写入 (§3.4)
```

非法/边界事件：
- run 已终态（Succeeded/Failed/Cancelled）时 pull 到 pending 命令 → handler 对终态 CR 打 intent 是幂等 no-op（现有 handler 已判 `isTerminalRunPhase`），命令标 dispatched 丢弃。
- 同一命令被两个 Job 副本 pull（rerun/重建导致短暂双 Job）→ handler 幂等（approve 按 approver 去重、cancel/rollout 是幂等写、rerun 是 delete-only），双写无害。
- Job 拉到命令后崩溃、未 ack → 行仍 pending，重建的 Job 下一轮重新拉取并重放（幂等保证安全）。

### 3.3 核心流程具体实现

**（1）hub 侧控制入口（改动最小）**：`Approve` / `CancelRun` / `RerunTask` / `ControlRollout` 的业务校验与写库逻辑**完全保留**，仅移除 `dispatcher.HasLocalConn` / `tryDeliver` / `ErrRunnerOffline` 这一组 push 相关分支——控制行的 acceptance point 从"入队+即时投递"收敛为"入队即可"，无需关心哪个副本持连接。审批的双写事务（`approveTx`）不动。

**（2）hub 侧新增 pull 端点**：`GET /api/v1/runs/:id/control-commands`
- 鉴权：`RunTokenScopeGuard` 加该路径白名单（与 `exec-callback` 并列），handler 内 defense-in-depth 校验 `token.RunID == :id`（复用 `middleware.CurrentRunToken`）。
- 查询：`dispatch_jobs WHERE pipeline_run_id=:id AND state=pending AND kind IN (approve,cancel,rerun,rollout) ORDER BY created_at ASC LIMIT n`。
- 响应：命令数组 `[{job_id, kind, payload}]`（payload 直接透传 `dispatch_jobs.payload`，即既有 runnerproto payload）。
- 幂等保证：**GET 本身不改 state**（供重建 Job 重放）；消费确认走独立 ack（§3.4）。

**（3）命令消费确认（ack）**：两个候选，本设计选 A：
- **A（选中）**：pull 响应即快照，Job 本地应用成功后 `POST /api/v1/runs/:id/control-commands/ack {job_ids:[...]}`（同一 runtoken）批量标 `dispatched`。理由：与 exec-callback 的 POST 回灌同型、无新传输机制；ack 与状态回灌可合并进 callback 帧（见 §3.5 优化项）。
- B（否决）：GET 时即 CAS 标 `dispatched`。否决理由：崩溃在"标记后、应用前"会永久丢命令；pull 无状态才能靠重放兜底。

**（4）Job 内 runner（execmode）改造**：在 `runKubernetes` 启动 controller stack 后，加一个 control-poll goroutine（与终态 poll 并存的轻量循环，间隔 `CONTROL_POLL_INTERVAL_MS` 默认 2s）：
- 复用 `CallbackClient` 的 HTTP client/TLS/token，新增 `FetchCommands(ctx)` 与 `AckCommands(ctx, ids)` 方法（同一 base、同一 runtoken，仅路径与 verb 不同）。
- 拉到命令按 kind 分派到**现成的四个 dispatch handler**（`ApproverHandler` / `CancelHandler` / `RerunHandler` / `RolloutControlHandler`，传入 `direct` client），与 WS 轨完全同构，handler 零改动。
- handler 全部成功后 ack 该批 job_ids；单个失败则该条不 ack、下轮重试（其余成功项照常 ack）。
- 时序前提：poll goroutine 随 `mgrCtx` 取消而退出；run 终态、Job 进入退出流程时停止拉取（残留命令由 §3.4 的 dead/reap 兜底）。

**（5）vm 目标的控制指令**：vm 执行路径（`vm.go`）没有 CR/controller stack——四个 handler 都是 CR 操作，无对应目标。裁定：**vm 目标当前不支持运行时控制指令**（cancel 除外，可映射为向 ssh 会话发 SIGTERM/终止脚本——见 §4 接口 `ControlApplier` 的 vm 实现留白）。此裁定与既有"审批/灰度面向 kubernetes 流水线"的产品语义一致；pytest 契约需在 vm+approve 组合上断言"不期望控制生效"。

### 3.4 命令的可见性与收尾（资源闭环的一部分）

- **命令 TTL / dead**：控制行也有 `next_retry_at`/`attempts`（dispatch_jobs 已有列）。pull 端只取 `state=pending`；超过 `CONTROL_CMD_TTL`（默认 30min，可配）仍 pending 的行由既有 `reapLost` 同型 sweep 标 dead——防止已结束 run 的残留命令永远挂在 pending。
- **审批终态兜底**：审批决定以 `pipeline_approvals` 为准。若控制行 dead 但审批表已 Approved，说明命令投递失败——由 run service 的审批超时 sweep（既有 `approval_timeout.go`）同型逻辑记录告警，不自动重投（Job 已退出，重投无消费者）。
- **幂等**：四类 handler 现状已幂等（见 §3.2），pull 重放安全。

### 3.5 与 exec-callback 合并的优化（非本期必做，记待办）

pull GET + ack POST 可合并进 exec-callback 的双向帧：Job 每次 POST status 时，响应体携带"待处理命令"，省一个 GET 往返与一个端点。本期采用独立端点（改动隔离、可独立测试），合并留后续优化。

## 4. 核心数据结构

复用 `dispatch_jobs` 控制行（Kind 四类），**不新增表**。本期无字段变更（ack 用既有 state 的 `dispatched`）。新增的是一个查询投影（非落库结构）：

```go
// ControlCommand 是 pull 端点的响应项：dispatch_jobs 控制行的只读投影。
type ControlCommand struct {
    JobID   uuid.UUID       `json:"job_id"`
    Kind    DispatchJobKind `json:"kind"`     // approve | cancel | rerun | rollout
    Payload json.RawMessage `json:"payload"`  // 既有 runnerproto payload, 原样透传
}

// ControlAck 是 ack 端点的请求体：本轮已成功应用的命令 job_id 列表。
type ControlAck struct {
    JobIDs []uuid.UUID `json:"job_ids"`
}
```

配置新增（hub `config.go` + runner execmode env）：
- `CONTROL_POLL_INTERVAL_MS`（runner，默认 2000）：Job 内拉取间隔。
- `CONTROL_CMD_TTL`（hub，默认 1800s）：控制行 pending 存活上限，reap 用。
- `CONTROL_POLL_BATCH`（hub，默认 25）：单次 pull 返回上限。

## 5. 接口定义

hub 侧（新增，均挂 runtoken 鉴权）：
```go
// GET /api/v1/runs/:id/control-commands
// 返回该 run 未消费的控制命令快照 (不改 state)。token.runID 必须 == :id。
func ControlCommandsHandler(...) // → 200 {commands: [...]}

// POST /api/v1/runs/:id/control-commands/ack
// 批量确认命令已应用, 标 dispatched。token.runID 必须 == :id。
func ControlAckHandler(...) // → 204
```

hub 侧（改动，run service）：
```go
// Approve / CancelRun / RerunTask / ControlRollout 四个入口：
// 保留校验 + 写行 + 审批双写事务; 删除 HasLocalConn / tryDeliver 推送分支。
// acceptance point 收敛为 "控制行入队成功"。
```

runner 侧（execmode，新增）：
```go
// ControlApplier 把一条命令应用到目标环境 (kubernetes: 调 dispatch handler 打 CR intent)。
type ControlApplier interface {
    Apply(ctx context.Context, cmd ControlCommand) error
}

// CallbackClient 增补 (复用现有 TLS/token/base):
func (c *CallbackClient) FetchCommands(ctx context.Context) ([]ControlCommand, error)
func (c *CallbackClient) AckCommands(ctx context.Context, ids []uuid.UUID) error
```

协作总结：控制入口写行 → Job 内 control-poll 循环 `FetchCommands` → 每条交给 `ControlApplier.Apply`（kubernetes=四个 dispatch handler）→ 成功项 `AckCommands` → 终态经 exec-callback 回灌。四类命令共用一条通道，vm 的 `ControlApplier` 除 cancel 外返回 no-op（§3.3(5)）。

## 6. 端到端验证与资源闭环

**端到端验证**（四类各一条 + 边界）：
1. **审批**：kubernetes run 跑到 approval task（WaitingApproval）→ console 点通过 → 断言 approve 控制行 pending + `pipeline_approvals` Approved → Job 内 poll 拉到 → `ApproverHandler` 打 intent → TaskRun 放行 → run succeeded → 命令行 dispatched。**拒绝分支**：点拒绝 → run failed。
2. **取消**：running run → 点取消 → cancel 行 → Job 拉到 → `CancelHandler` 打 `AnnCancelRequested` → 在途 TaskRun 删除 → run Cancelled → Job 退出。
3. **重跑**：failed run → 点单任务重跑 → rerun 行（含新 runtoken）→ Job 拉到 → `RerunHandler` 删目标 TaskRun → DAG 重建 → 新 token 生效 → run 回到 running。
4. **灰度**：release 任务 running → 暂停/推进 → rollout 行 → `RolloutControlHandler` 写 `DesiredAction` → RolloutReconciler 应用。
5. **越权**：伪造 runtoken 拉另一个 run 的命令 → 401（scope guard + handler 双校验）。
6. **重放幂等**：同一 approve 命令连续拉两次 → ApproverHandler 按 approver 去重，审批不重复生效。
7. **TTL 兜底**：构造终态 run 的残留 pending 命令 → reap sweep 标 dead，不阻塞。

**资源闭环**：

| 资源 | 申请点 | 使用范围 | 释放点 |
|---|---|---|---|
| 控制行 (dispatch_jobs) | 四个控制入口写行 | 直到 Job ack | ack 标 dispatched；残留由 reap 标 dead |
| pull GET 长轮询连接 | Job control-poll | 单次请求 | HTTP 超时（15s）/ctx 取消即释放 |
| runtoken | 既有铸造（exec apply） | GET/POST/ack 全程 | run 终态作废（既有生命周期） |
| control-poll goroutine | execmode 启动 | Job 存续期 | `mgrCtx` 取消随 Job 退出 |
| 审批审计行 | Approve 双写 | 永久审计 | 不释放（审计留存） |

## 7. 一致性校验

- **概念一致性**：控制行 = `dispatch_jobs` kind 四类的行；控制通道 = pull GET + ack POST 端点 + Job 内 poll；概念沿用既有 `dispatch_jobs`/`exec-callback`/`runtoken`，无新命名。
- **状态机完备性**：pending→dispatched/pending/dead 全覆盖；终态 run 收到命令幂等丢弃；双 Job 重放幂等；崩溃未 ack 靠重放兜底。
- **接口完备性**：§3.3 五步流程（写行→pull→apply→ack→回灌）均有接口；vm 留白显式标注。
- **层次一致性**：控制通道只做"投递"，不改 run 状态机（ApplyStatus 仍由 exec-callback 回灌）；审批状态机/handler 语义仍属各自既有层。
- **安全性**：GET 端点在 runtoken scope guard 白名单内；handler 双校验 token.runID；命令 payload 原样透传不经容器自报身份；无新机器身份、无凭据落盘。
- **可靠性**：pull 无状态 + ack 分离保证崩溃重放安全；四类 handler 幂等；TTL/reap 兜底残留；审批以 DB 终态为准（投递失败不丢审计）。
- **可测试性**：hub pull/ack 端点可单测（fake store + runtoken）；Job control-poll 可注入 fake `ControlApplier`；四个 handler 已有单测。
- **可调试性**：pull/ack/apply 关键节点打 log（runID、kind、jobID）；命令行 state 可在 DB 观测。
- **非目标**：不复活 gateway WS / per-instance 凭据 / enroll；不建新命令表；vm 运行时控制（除 cancel）暂不支持；不合并进 callbacks 帧（留待办）。

## 8. 变更历史

| 日期 | 变更内容 | 原因 |
|---|---|---|
| 2026-12-17 | 首版：控制指令下发从 hub-push(WS claim) 翻转为 Job-pull(runtoken GET + ack)，复用 dispatch_jobs 控制行与四个 dispatch handler；审批以 pipeline_approvals 为准；vm 控制留白（cancel 除外）；列 TTL/reap 兜底、越权/重放/时序边界验证 | 用户裁定"先设计 exec 控制通道再摘 gateway WS"（RUNNER-INHUB 裁决 2 的 B2 阻塞点），避免审批/取消/重跑/灰度四类功能退化 |

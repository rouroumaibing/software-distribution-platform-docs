# ADR-002: Hub 下发机制 —— 耐久执行队列

- **状态**：Accepted
- **决策者**：平台 owner（经多轮双向钢人论证确认）
- **相关文档**：[exec-architecture.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/features/exec-architecture.md)（hub 内置执行架构）、[coordination-design.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/features/coordination-design.md)（后台工作 master 门控）、[DATA-MODEL.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DATA-MODEL.md)

---

## 1. 背景（Context）

hub 触发流水线时需要把「在某目标环境上执行这份 spec」这一工作单元交给执行者。本 ADR 约束该交接机制的形状：

- 交接必须有**耐久记录**——hub 崩溃、目标集群暂时不可达都不应使工作丢失；
- 一条 `PipelineRun` 会**扇出到多个目标环境**，且支持**页面重投**，因此下发记录与 run 是 1:多；
- 状态真相源始终是 DB（`pipeline_runs` / `task_runs` / `dispatch_jobs`），前端只轮询 DB。

---

## 2. 决策（Decisions）

### 决策 A：下发 = 先落耐久记录，再由 hub 内置 executor 领取执行

- hub 下发不依赖任何对端的实时在线状态：`Trigger` 先把待执行单元作为 `dispatch_jobs` 行落库（`pending`），即视为受理。
- hub 内置 executor 在 master 门控下周期领取到期行（`pending` 与退避到期的 `failed`），经 `MarkDispatching` CAS 占坑后在** hub 自身集群**拉起一次性 exec Job（`sdp-exec-<jobID>`）；执行体在目标集群创建 task Job 完成实际执行。
- 执行结果经 exec 回调通道（`POST /api/v1/runs/:id/exec-callback`）回写 hub，hub 是唯一的运行态状态机。
- exec Job 启动失败 → 行置 `failed` 并按退避重试（`attempts++`、`next_retry_at` 推后），重试预算耗尽判 `dead`。

> 否决的方案：「hub 经 WebSocket 把 spec 主动推送给常驻 runner，推送失败即 run 失败」。理由：推送是同步硬闸门——对端离线即触发失败、无排队无重投；且多副本下「连接在哪个实例」进入正确性路径。

### 决策 B：下发缓冲用**独立队列表 `dispatch_jobs`**，不用 `pipeline_runs` 上的列

- `dispatch_jobs` 为 1:多表：一条 `PipelineRun` 可对应多条执行记录（每目标环境一条；重投再生成新行）。
- 字段：`id` / `pipeline_run_id`(FK) / `target_id` / `payload`(JSON，完整 apply payload 含 per-run token) / `kind` / `exec_kind` / `state` / `attempts` / `last_error` / `next_retry_at` / `exec_pod_ref` / `created_at` / `updated_at`。
- 状态集：`pending | dispatching | dispatched | failed | dead | completed | held`。`held` 表示 run 处于 O-41 排队态（payload 已持久化但不得投递，run 晋升为 Pending 后由后台 sweep 翻回 `pending`）；`completed` 为段完成终态（不再回收、不再拉起，保留 `exec_pod_ref` 供清理）。
- 索引按查询形状定义：`(target_id, state, created_at)` 定位目标的活跃行；`(state, created_at)` 喂 executor 领取扫描（`WHERE state IN (pending, failed-due) ORDER BY created_at`）。

> 否决的方案：在 `pipeline_runs` 上加 `dispatch_state / attempts / next_retry_at` 列。理由：把「下发」锁死为 run 行的 1:1 属性，扇出/重投时必返工。

### 决策 C：`dispatch_jobs` 是 exec 的唯一执行通道；控制指令不入队

- `Kind` 只有 `apply`；`ExecKind` 取 `kubernetes | vm`，由目标的 access mode 与 env type 映射，映射失败在服务边界 fail-fast（不留 `exec_kind=""` 孤儿行）。
- `enqueueDispatch` 是 `dispatch_jobs` 的**唯一写入点**：stamp `Kind` / `ExecKind` 并铸造 per-run token，铸造或映射失败即拒绝入队。`Trigger`、`Redispatch`、`enqueueSegment`（rerun 续跑段）三个上游全部经它。
- 审批决策、rollout 控制、rerun、cancel、审批超时等控制指令**全部在 hub 本地经 `advance()` 状态机推进**，不产生 `dispatch_jobs` 行。

---

## 3. 决策变量（决定 B 走向）

- **目标环境 ↔ 执行记录 1:1**：一条执行记录只在一个目标上执行；
- **一次流水线触发会扇出到多个环境 / region / k8s 集群**；
- **页面可「重新投递」**（同一 run 再次下发）。

→ 一条 `PipelineRun` 对应**多条执行记录**。列方案把「下发」锁死成 run 行的 1:1 属性，扇出/重试时直接撑爆；独立表的 1:多形状原生支持扇出 + 重试，零 schema 变更即可扩展。

---

## 4. 依赖的上游不变式（Upstream invariants）

1. **流水线锁死单个 component**：pipeline 永远锚定一个 Component；「多环境扇出」是同一 pipeline 对不同目标的多次执行，不涉跨组件编排。
2. **三表规范化拆分**：`Pipeline / PipelineStage / PipelineTaskTemplate` + `pipeline_versions` 快照。执行期进度按 `(pipeline_run_id, stage_name, status)` 细粒度索引化；前端轮询走轻量进度端点，不返回整份定义。
3. **前端有独立视图模型**：DAG 编辑器 → `toPipelineDefinition()` 映射器 → 一次性发送聚合 `PipelineDefinition`。

---

## 5. 后果（Consequences）

**正面**
- 执行与目标集群可用性解耦：行落库即受理，拉起失败自动退避重试。
- 状态真相源仍是 DB；前端只轮询 DB。
- 原生支持多环境扇出 + 页面重投，无后续 schema 变更。
- 多副本安全：领取经 DB 行级 CAS，master 门控保证单实例执行后台领取。

**负面 / 成本**
- 新增一张表、一个 repository、executor 领取循环与崩溃回收 sweep。
- `EXEC_TIMEOUT`（默认 120s）只覆盖 exec Job **启动路径的崩溃窗口**；执行期超时由 run 级 `SweepRunTimeouts` 兜底，两者边界须理解清楚。

---

## 6. 验证门禁（Verification gates）

- hub：`go build` / `go vet` / `gofmt` / `go test ./...` 全绿。
- executor 单测：①`pending` 行被领取并拉起；②拉起失败 → `attempts++`、退避后可再领；③预算耗尽 → `dead`；④`held` 行不被领取，run 晋升后翻回 `pending`。
- run service 单测：扇出每目标一条独立 run + 一条执行行；`Redispatch` 换发 token；mint 失败拒绝入队。

---

## 7. 备选方案（Alternatives considered）

| 方案 | 结论 |
|---|---|
| hub 经 WS 同步推送 spec 给常驻 runner | 否决：离线即失败、无队列/重投；多副本下连接亲和进入正确性路径 |
| 目标侧常驻 worker 轮询 DB/Redis 领取 | 否决：需在目标环境常驻组件，与「hub 单边拉起一次性执行体」相悖 |
| `pipeline_runs` 加列表达下发状态 | 否决：1:1 锁死，扇出/重试返工 |
| 独立 `dispatch_jobs` 队列表 + hub 内置 executor（**选中**） | 采用：1:多、耐久、解耦、多副本安全 |

---

## 8. 线协议类型一致性约定

> 本节约束 hub 与 exec 执行体之间**线协议类型定义**的归属、副本与变更流程。

### 8.1 事实来源（SSOT）

- **hub 仓 `internal/runner/exec/api/v1` 是 hub↔exec 执行体线协议的唯一事实来源**：协议类型、枚举值、JSON tag、`MessageType` 常量、各 `*Payload` 的信封结构。
- hub 二进制与 exec 二进制**直接 import 同一个包**，不存在快照或镜像副本；类型漂移在编译期即不可能发生。hub 私有状态（如 `PendingQueue` 排队态）与 hub 侧校验（如 `ValidTaskType`）放 `internal/run/models/wire_ext.go`，不放协议包。

### 8.2 变更同步流程

1. 在 `internal/runner/exec/api/v1` 改类型 / 枚举 / JSON tag；
2. 运行 `./hack/wire-boundary.sh` 确认依赖方向未被破坏；
3. 协议包内的 `contract_test.go` 锁定枚举字符串值与各 payload 的 JSON 形态，改协议须同步更新 `testdata/contract/*.json` 样本。

### 8.3 兼容性规则

- 线协议字段与枚举**只增不删、不改枚举字符串值**——枚举字符串已落库（`pipeline_runs` / `task_runs` / `rollout_runs` 的 `phase` 列等）；
- 新增字段必须 `omitempty` / 向后兼容；
- 破坏性变更须升协议版本（`v1beta1` 或 `v1`）并做双版本过渡。

### 8.4 守卫

依赖方向由 hub 仓 `hack/wire-boundary.sh` 守护（CI 步骤 Wire boundary），违反即 CI 失败：
- hub 二进制不得依赖 `internal/runner/exec/{execmode,jobbuild,config}`（exec 实现体会拖入 `golang.org/x/crypto` 与目标集群客户端代码）；
- 协议包必须是叶子包，import 白名单仅 `encoding/json`、`k8s.io/api/core/v1`、`k8s.io/apimachinery/pkg/apis/meta/v1`——任何项目内 import 都会把一侧代码静默带进另一侧二进制。

### 8.5 协议包的导出面

`protocol.go` 只声明 exec 回调通道实际承载的 `MessageStatusUpdate` / `MessageLogChunk` / `MessageSegmentDone` 三种帧类型；对应的 payload 为 `StatusUpdatePayload` / `LogChunkPayload` / `SegmentDoneFrame`。hub→exec 的 apply 输入 `ApplyPipelineRunPayload` 不经消息通道，持久化在 `dispatch_jobs.payload`（jsonb）并挂载为 exec Job Secret 的 `payload.json`。agent 接入模型与控制指令入队已整体退役，其消息类型与 payload 不在协议包内声明。

## 变更历史

| 日期 | 变更内容 | 原因 |
| --- | --- | --- |
| 2026-12-23 | §8 线协议类型一致性约定重写：删除 hub 侧派生快照 `internal/runner/hub`（36 个镜像类型 + 对账 fixtures），删除 410 行 AST 对账脚本 `hack/protocol-contract`；hub 与 exec 二进制改为直接 import 同一包 `internal/runner/exec/api/v1`（hub `c30694e`）。hub 私有的 `PendingQueue` 排队态与 `ValidTaskType` 写侧白名单迁至 `internal/run/models/wire_ext.go`。守卫改为 `hack/wire-boundary.sh`（CI 步骤 Wire boundary）：hub 禁依赖 exec 实现包、协议包 import 白名单、过期快照路径检测；`go list` 失败即视为违规。 | 快照的两个立项前提已失效：① 跨仓物理隔离（hub 与 runner 分仓）自 #38 exec 闭包迁入后不复存在；② 依赖隔离量化后仅剩 `execmode` 的 6 个 `golang.org/x/crypto/ssh*` 包，且可由 import 规则表达而非复制类型。快照实际成本：136 行逐字重复（历次审计均报且均以「有意为之」豁免）、410 行对账脚本、改协议须双写。单一包下类型漂移为编译错误，比对账脚本更强。兼容性规则（§8.3）与退役常量说明（§8.5）不变。 |
| 2026-12-23 | §8.5 由「退役常量说明」改为「协议包的导出面」：删除 `protocol.go` 中 12 个无生产者/消费者的 `Message*` 常量及其专属 payload（`RolloutControlPayload` / `ApproveTaskPayload` / `RerunTaskPayload` / `CancelPipelineRunPayload` / `CredentialRotatePayload` / `CredentialAckPayload`）与命令意图注解常量；删除 `RolloutSpec.DesiredAction` / `DesiredActionOperator`（hub 的 rollout 控制走 `run/service` 的 `RolloutCoordinator`，从不读写该 CR 字段）。hub `ade60bf`。 | 上一行变更已把「保留退役常量以保 wire 对账完整性」的前提消解：对账脚本已删，协议包是唯一真源，保留无消费者的声明只剩误导——读者会以为存在对应的通道。`ApplyPipelineRunPayload` 走 `dispatch_jobs.payload` 而非消息，与 `Message*` 无耦合，不受影响。 |

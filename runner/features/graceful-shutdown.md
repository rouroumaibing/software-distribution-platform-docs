# Runner 优雅退出（SIGTERM 连接卫生）

- **状态**：Design（设计定稿，随 install-upgrade-executor-design 终态收敛轮落实）
- **住户依据**：单组件 runner（connector 生命周期 + agentops 在跑 op 收尾），按「组件私有」入住 `runner/features/`
- **关联**：[connector-backpressure.md](connector-backpressure.md)（同一发送面的背压语义）；[shared/install-upgrade-executor-design.md](../../shared/install-upgrade-executor-design.md)（升级替换 pod 是本机制的高频触发场景之一）

## 1. 问题与目标

chart 已配 `terminationGracePeriodSeconds: 30`，但 runner 代码零 SIGTERM 处理——30s 宽限期空转：SIGTERM 到达即默认退出，WS 不干净关闭（hub 需等心跳超时才知道离线），在跑的 agent op 没有任何收尾。触发场景不止自升级：节点驱逐、扩缩容、任何 pod 替换都走这条路。

**目标**：SIGTERM → 停止接收新 op → 在跑 op 收尾窗 → WS 随 ctx 取消干净关闭 → 宽限期内退出。

## 2. 设计

```go
// internal/agentops/handler.go —— 在跑 op 追踪
//   Handler 增持 WaitGroup：execute() 启动 op goroutine 前 Add(1)，终态上报
//   完成后 Done()。Handle 在退出期（ShutdownRequested）直接拒绝新 op
//   （回 failed "runner is shutting down"，不静默吞——hub 台账需要可见终态）。
//
//   Shutdown(timeout): 原子置退出旗标 → 带 timeout 等 WaitGroup（限时等待，
//   不无限等：exec op 整体超时可达 10min，远超 30s 宽限期，只能尽力收尾）。
//
// cmd/runner/main.go —— 接线
//   ctrl.SetupSignalHandler() 的 ctx 取消后（manager 停止、RunClaimPoller
//   停止），main 退出前调 agentOpHandler.Shutdown(graceWindow)，
//   graceWindow = terminationGracePeriod(30s) − 预留（默认 20s）。
//   WS 关闭零新增代码：connectAndServe 的 ctx.Done 分支 + defer conn.Close()
//   已保证 TCP FIN 干净关闭，hub readLoop 立即感知离线（无心跳超时等待）。
```

| 场景 | 行为 |
|---|---|
| SIGTERM 时无在跑 op | Shutdown 立即返回，进程秒级退出 |
| SIGTERM 时有在跑 op | 等 op 终态上报完成（≤ graceWindow）；超时未完成的 op 放弃等待——hub 侧 queued/running sweep 已兜底收口（§4.2），不产生永久悬挂 |
| 退出期到达的新 op | 显式 failed("runner is shutting down")，hub 台账可见 |
| 自升级 patch 后 pod 替换 | 与 SIGTERM 同路径：patch 成功后静默，hub 对账收终态（升级链语义不变） |

## 3. 验证 gate

- 单测：Shutdown 限时等待（在跑 op 完成即返回 / 超时返回）、退出期 Handle 拒绝、WaitGroup 泄漏为零（go test -race）。
- E2E：升级一轮 + `kubectl delete pod`（模拟驱逐）——hub 侧 op 终态全部可见（无永久 queued/running）。

## 4. 变更历史

| 日期 | 变更内容 | 原因 |
|---|---|---|
| 2026-12-10 | v1 初稿 | install-upgrade-executor-design 终态收敛轮发现：chart 宽限期配置与代码零信号处理之间的缺口独立于升级模型存在，节点驱逐/扩缩容同样受益 |

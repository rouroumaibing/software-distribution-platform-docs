# PERF-REASSESS：全链路提速重新评估（hub#39）

> **目的**：hub#39 登记的六条链路目标与七个杠杆改点写于 runner 退役前，状态标注一律是「未实施」。本文件逐项对账 hub / console / pytest 现行代码，判定每项的真实状态，并给出剩余项的实施路径与验收门。评估后仍 open 的项继续由 hub#39 跟踪；本文件收口后删除，结论迁入 `PLANS.md`。

## 1. 逐项对账

### 1.1 链路目标

| # | 目标 | 现状判定 | 证据 |
| --- | --- | --- | --- |
| T-1 | 触发 → segment Job 创建亚秒级 | **代码已落（hub `bc4dbee`，hub#49）** | executor 改为 wake channel + 5s ticker 兜底；`enqueueDispatch` 落 pending 即唤醒，`ReleaseHeld` 后唤醒。度量门（P95 <200ms）待云上跑 |
| T-2 | 事件推送 ≤ 100ms，轮询兜底 | **已达成** | hub 三路 SSE（`run/handler/progress_stream.go` / `run_stream.go` / `notification/handler_stream.go`）+ `releases/snapshot/stream`；console `api/run.ts` / `api/notification.ts` 全部消费，`setInterval` 仅作兜底；`main.go:850` 注明轮询端点保留为降级 |
| T-3 | 冷构建命中共享缓存 ≤ 30s | **未实施，且无基线** | 节点只有单 buildkitd，无跨构建缓存层；从未度量过冷构建耗时 |
| T-4 | 制品 1→N P2P 扇出 | **未实施，前提待核** | 设计时假设「hub 中转 = 带宽单点」；现行 exec 模型下制品由 exec Job 直接从 OCI 仓拉取（`jobbuild`），hub 不再中转——单点前提已变，需先确认是否仍有瓶颈 |
| T-5 | 任务 Pod 冷启动 ≤ 5s | **部分达成，无度量** | Job 模板 `imagePullPolicy: IfNotPresent`（`job_template.go:167`），节点有缓存时不拉取；但无预热机制，首次调度到新节点仍冷拉 |
| T-6 | pytest 分片并行 | **已达成** | `pytest-xdist>=3.5` 已入依赖，`pytest.ini` 配 `--dist loadgroup`；ssh / 部署套件按设计串行 |

### 1.2 杠杆改点

| 杠杆 | 现状判定 | 证据 / 备注 |
| --- | --- | --- |
| P-1 console 全面 SSE 化 | **已完成** | 见 T-2；issue 正文状态过期 |
| P-2 离线重投 backoff 收紧 | **无需再做** | 现行 `execBackoff` 5s 起、上限 2m（`executor/service.go:194`）；离线目标的行留在 pending，`ListPendingExec` 每 tick 重扫，不靠 backoff 重投——「离线重投」是 runner 时代的语义，已不存在 |
| P-3 慢查询索引审计 | **dispatch 面已完成，console 列表面未审计** | `dispatch_jobs` 已有 `idx_dispatch_jobs_state_created` / `idx_dispatch_jobs_target_state_created`（`models/dispatch_job.go:70-94`）；但 `ListPendingExec` 用 `state = A OR (state = B AND next_retry_at <= now)` 形状，`OR` 两支能否都走索引须 EXPLAIN 确认（§2.3） |
| P-4 pytest 分片并行 | **已完成** | 见 T-6 |
| 构建共享缓存层 | **未实施，无基线** | 同 T-3 |
| 制品扇出 P2P | **未实施，前提待核** | 同 T-4 |
| 镜像预热 | **未实施** | 同 T-5 |

## 2. 剩余项实施路径

### 2.1 T-1 executor 唤醒（已落码，hub `bc4dbee`）

**问题**：executor 只靠 1s ticker 盲轮询，`enqueueDispatch` 写完 pending 行后没有任何通知。

**改点**：在 `Executor` 加一个非阻塞唤醒 channel；`enqueueDispatch` 成功写行后调 `executor.Wake()`。`Run` 的 `select` 同时监听 `ticker.C` 与 `wake` channel，ticker 保留作兜底（唤醒丢失、hub 重启后的孤儿行、backoff 到期的 failed 行）。ticker 间隔可从 1s 放宽到 5s。

**边界**：
- 协调框架下 standby 实例不执行 round（`gated()`），唤醒信号对 standby 是空操作，不改变选主语义。
- 多副本同时被唤醒时由 `MarkDispatching` 的 CAS 保证只有一个实例领到行，与现行一致。
- `Wake()` 必须非阻塞（`select default`），不能让 run service 的写路径被 executor 背压。

**验收门**（第 3 项单测已落 `internal/executor/wake_test.go`；第 1/2 项度量待云上）：
1. 基线：触发 100 次，记录 `dispatch_jobs.created_at` 到 `exec_pod_ref` 首次非空的间隔分布（P50 / P95）。
2. 改后同一负载重测，P95 从 ≥1s 降到 <200ms。
3. `go test ./internal/executor/...` 新增 wake 用例：写入即唤醒、channel 满不阻塞、standby 不触发 round。

### 2.2 T-3 / 共享构建缓存：先要基线

没有度量就没有优化对象。**第一步不是搭缓存层**，而是在远程构建节点跑 10 次单组件冷构建记录耗时分布。若 P95 已 <30s，T-3 关闭；若远超，再按 `shared/BUILD-TOOLCHAIN.md` 的 buildkitd 配置加 registry 缓存后端（`--registry-cache` 模式，不改 CCE 节点的 containerd 配置）。实施前须核对 CCE 节点的 buildkitd 是否允许挂外部缓存卷。

### 2.3 T-4 / P2P 扇出：先证伪单点前提

执行一次「同一制品扇出到 ≥3 个节点」的实测，看 hub 出口带宽是否成为瓶颈。exec 模型下制品路径是 OCI 仓 → exec Job 所在节点，hub 只下发 payload，不经手制品字节。若 hub 出口无压力，T-4 关闭（设计前提已随 runner 退役消失）。

### 2.4 T-5 / 镜像预热：按观测决定

`IfNotPresent` 已让二次调度零拉取。首次调度到新节点的冷拉时间取决于镜像体积与节点到 registry 的带宽。先记录 exec 镜像体积与冷拉耗时；若 P95 >5s，候选方案是 DaemonSet 预拉（CCE 上需核对是否允许）或把常用工具二进制从镜像里剥离以缩体积。

### 2.5 P-3 console 列表面索引审计

对 `listPaged` 用到的每个列表端点（runs / components / environments / targets / dispatch_jobs）在云上 PG 跑 `EXPLAIN (ANALYZE, BUFFERS)`，记录是否 Seq Scan、rows 与 n_live 行数比。有 Seq Scan 且表大的加索引；没有就关闭。`ListPendingExec` 的 `OR` 形状一并 EXPLAIN，必要时拆成两条 `UNION ALL` 查询让两支各走索引。

## 3. 建议的 issue 处置

| 项 | 处置 |
| --- | --- |
| P-1、P-2、P-4、T-2、T-6 | 在 hub#39 评论中对账证据后标为已完成 / 不再适用，从 issue 正文移除 |
| T-1 | 已拆 [hub#49](https://github.com/rouroumaibing/software-distribution-platform-hub/issues/49) 并落码（hub `bc4dbee`）；P95 度量留云上 |
| T-3、T-4、T-5 | 各拆一个「先落基线」issue，度量后决定是否继续 |
| P-3 剩余面 | 并入 §2.5 的索引审计 issue |

## 4. 变更历史

| 日期 | 变更 |
| --- | --- |
| 2026-12-18 | 首版：对账 hub `5750880` / console `64bd65f` / pytest `34194b4` |
| 2026-12-18 | T-1 落码（hub `bc4dbee`，hub#49）；P95 度量待云上 |

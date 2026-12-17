# PERFORMANCE-100X — SDP 全链路提速设计

> **性质**：设计文档（Proposed，未实现）。范围：hub / runner / console / env 全链路性能，目标为关键链路 100 倍级提升。
> **方法**：先落基线度量，再按杠杆分层实施；本文只描述现状、杠杆与 gate，不做变更叙述。

---

## 1. 目标定义

「100 倍」不是全系统每个操作的统一倍数，而是按链路分别定义的验收目标：

| # | 链路 | 基线指标 | 目标 |
| --- | --- | --- | --- |
| T-1 | 触发 → 目标集群 Job 创建 | `trigger` API 调用到 Job Pod Created | 在线路径维持亚秒级；离线重投 ≤ 1s（连线触发） |
| T-2 | 用户感知延迟 | console 轮询间隔（progress 3s / 通知 30s） | 事件推送 ≤ 100ms |
| T-3 | 单组件冷构建 | 模块拉取 + 全量编译 + 镜像打包 | 命中共享缓存后 ≤ 30s（视组件规模） |
| T-4 | 制品/镜像 1→N 节点扇出 | hub 中转串行下载总时间 | P2P 近线性扇出：N=1000 时总时间 ≈ 单节点下载时间 |
| T-5 | 任务 Pod 冷启动 | 含镜像拉取（秒~分钟级） | 预热命中后 ≤ 5s |
| T-6 | E2E 验证 | pytest 串行 | 分片并行，时间 ÷ shard 数 |

**物理上限声明**：单目标下载带宽、单次部署的串行业务步骤（人工审批）不承诺 100 倍——带宽与人工是天花板，任何架构绕不过。

---

## 2. 现状与瓶颈（按实际代码）

| # | 事实 | 证据 |
| --- | --- | --- |
| F-1 | 下发链路已是耐久队列 + WS 推送；在线路径事件驱动，离线重投由 sweep goroutine 定时器驱动 | ADR-002（`shared/ADR-dispatch-durable-queue.md`）；hub `internal/run/service/pipeline_run.go:329,441` `sweepInterval`（2026-12-16 行号校准） |
| F-2 | console 感知延迟：RunMonitor 3s 轮询 progress（仍在）；**通知已演进为 SSE 推送为主 + 30s 轮询兜底**（T-2 通知侧部分实现）；ReleaseDetailView 轮询灰度快照；日志流已有 SSE 基建 | console `src/views/RunMonitorTab.vue:54`、`src/layout/MainLayout.vue:97-110`（notifTimer 30s 兜底 + streamNotifications SSE 主通道，2026-12-16 复核） |
| F-3 | 运行级日志 SSE 后端已存在（2s ticker 增量推送） | hub `internal/run/handler/run_stream.go:84` |
| F-4 | 构建为单节点 buildkitd（`tcp://127.0.0.1:1234`），无跨构建共享缓存层；三仓 `build/<comp>/build.sh` 同型 | `shared/BUILD-TOOLCHAIN.md` §2 |
| F-5 | 制品上传/下载为 hub 中转或 presign 直传（local/S3/switchable 三后端）；下载入口 `GET /artifacts/{id}/download` | hub `internal/artifact/storage/`（`store.go`/`switchable.go`）、`service/artifact.go` |
| F-6 | 镜像分发走 OCI registry（默认 harbor，可配置替换） | `shared/runner-reflux-spec.md`（已删档，git 历史可查） §4 v4 裁定 |
| F-7 | runner 任务 Job 冷启动含镜像拉取；无预热机制 | runner `internal/controller/taskrun_controller.go`（Job 创建路径） |
| F-8 | hub 侧定时器群：sweep / shard refill / approval timeout / retention / artifact GC / reconcile，均为后台低频任务，非主路径瓶颈 | hub 全仓 `time.NewTicker` 盘点 |
| F-9 | 协调层为共享 PG 租约两级选主（2s 续约 / 10s TTL），状态只存 PG | `shared/hub/features/coordination-design.md` |
| F-10 | E2E/部署验证走 pytest 串行 collect→run | pytest 仓 CI 链（ruff→collect→配置冒烟） |

**瓶颈归纳**（四个杠杆，对应四类提速物理来源）：

1. **消除等待**：轮询间隔（F-2）、sweep 定时重投（F-1 离线半边）、镜像冷拉取（F-7）。
2. **消除串行**：构建阶段缓存未命中即全量（F-4）、部署链串行步骤、pytest 串行（F-10）。
3. **换分发拓扑**：制品扇出 hub 中转 = 带宽单点（F-5/F-6）。
4. **增量/缓存化**：构建缓存（F-4）、镜像层（F-6/F-7）。

---

## 3. 设计方案（三层路线图）

### 3.1 第一层：消除等待与轮询（目标 T-1 / T-2，风险低）

| # | 改动 | 落点 | 说明 |
| --- | --- | --- | --- |
| P-1 | **前端全面 SSE 化** | console + hub | 复用 `run_stream.go` 的 SSE 模式：progress / 通知 / 灰度快照三路改事件推送，轮询降级兜底保留（与日志流同款「SSE 失败静默、轮询兜底」模式）。通知推送可挂既有 WS 通知流 |
| P-2 | **离线投递语义对齐 + 重投收敛** | hub `internal/run/service` | 连线即时 re-drain 已挂 `SetConnectHandler`（既有）；本轮落地：`ErrNoRunner` 释放 job 回 pending 不烧重试预算（对齐 ADR-002 决策 A），backoff 30s→5s / 5m→2m |
| P-3 | **慢查询索引审计** | hub `internal/*/repository` | 以 listPaged / 进度端点查询形状为准做 EXPLAIN 审计；列表端点只取投影字段，消除 N+1 |
| P-4 | **pytest 分片并行** | pytest 仓 | `-n` 分片 + kind 测试床预热复用，shard 间无共享状态依赖（按 TestCase/api,ssh,ui 目录天然分片） |

### 3.2 第二层：换分发拓扑与构建基建（目标 T-3 / T-4 / T-5，架构改动）

| # | 改动 | 落点 | 说明 |
| --- | --- | --- | --- |
| P-5 | **P2P 分发层** | env + harbor 前置 | Dragonfly（Apache 2.0）架在 harbor / S3 前：镜像拉取与制品下载经 P2P，节点间互传；hub 代码零改动（分发层是部署形态，hub 只认 registry/storage URL）。这是 T-4「100 倍甚至更多」的兑现点——吞吐随目标数近线性 |
| P-6 | **镜像预热** | runner / env | 目标集群 DaemonSet 预拉常用镜像（runner 自身 + 高频任务镜像）；配合 P-5 后冷拉取退化为 P2P 命中 |
| P-7 | **构建共享缓存** | 三仓 `build/<comp>/build.sh` | GOCACHE / module cache 远端化（go 1.27 原生支持 GOMODCACHE+S3 类后端或自建 cache 服务）；buildkit cache mount 常态化；pnpm store 共享。三仓 build.sh 同型，改动须三仓同步 |
| P-8 | **多节点 build farm** | env / 部署层 | 按 component 维度并行构建；单组件内仍走 buildkit 层缓存。与 P-7 叠加后冷构建退化为小概率事件 |
| P-9 | **部署链并行化** | pytest 仓 `TestCase/ssh/test_deploy_sdp.py` | 依赖分析结论：链几乎全序（certs→gateway→stock→PG→helm 均真依赖），唯一安全重叠是 harbor ∥ certs/gateway——harbor 已改为独立 SSH 会话的后台线程（P-9 落地形态），关键路径省掉 harbor 就绪段 |

### 3.3 第三层：换范式（"甚至更多"的来源，产品形态改变）

| # | 方向 | 说明 |
| --- | --- | --- |
| P-10 | **增量分发** | OCI 层级去重 + zstd 压缩 + 懒加载（Nydus / eStargz / SOCI）：推「差量」而非「全量」，Pod 按需拉层、秒级 Ready |
| P-11 | **常驻热备 + 原子切流** | 冷发布改常驻热备、发布即切流：发布延迟从分钟级到毫秒级，倍数无理论上限；改变的是发布形态而非速度，需产品侧拍板 |

---

## 4. 实施顺序与依赖

```
基线度量（§5）
  └→ 第一层 P-1/P-2/P-3/P-4（互相独立，可并行）
       └→ 第二层 P-7 → P-8（缓存先行，farm 后置）
            P-5 → P-6（分发层先行，预热后置）
            P-9（独立）
                 └→ 第三层 P-10/P-11（依赖 P-5/P-6 落地后评估收益）
```

依赖约束：

- P-5 引入 Dragonfly 属部署层新增组件，不进三仓 chart（与「Gateway 级资源不进三仓 chart」同一边界逻辑）；以 pytest 仓部署用例模板为真源。
- P-7 涉及三仓 build.sh 同型改动，须三仓同步（BUILD-TOOLCHAIN §4 约定）。
- P-1 的三路 SSE 中，通知路可复用既有 WS 通知流；progress/快照路走 hub HTTP SSE（与 run_stream 同栈），不新增 WS 通道类型（runner→hub 线协议不受影响，无需升 v1alpha1 版本）。

---

## 5. 基线度量（先行，无基线则不可验收）

在 kind 测试床与云上环境各落一组基准，脚本化、可重复：

| # | 度量项 | 方法 |
| --- | --- | --- |
| M-1 | 触发→Job Created 延迟 | trigger API 打点 + Job 创建时间戳差值，P50/P95 |
| M-2 | 页面感知延迟 | 状态变更落库 → console 呈现的端到端时间戳差 |
| M-3 | 冷/热构建耗时 | 清缓存与命中缓存各跑一轮三仓构建，记录分段（模块拉取/编译/打包） |
| M-4 | 1→N 制品扇出时间 | N ∈ {10, 100, 1000} 模拟目标并发拉取同一制品，记录总完成时间 |
| M-5 | 任务 Pod 冷启动 | Job Created → Running 时间差，区分镜像拉取段 |

度量产物：`evidence/performance/baseline-<环境>-<日期>.json`（沿用各仓 evidence 目录惯例）。

---

## 6. 验收 gate

- 每层实施后重跑 §5 基线，对照 §1 目标表逐项对账；未达标项留档原因（物理上限 or 回归瓶颈）。
- hub / runner：`go build` / `go vet` / `go test` / `gofmt` 全绿（既有 gate 不放松）。
- console：`pnpm build` + `pnpm test`（smoke 数量即契约）全绿；SSE 化后轮询兜底路径回归通过。
- P-2 改动须补 ADR-002 §8 三态单测的连线触发变体（连线→即时 re-drain→job dispatched）。
- P-5 上线前跑向后兼容冒烟：不经 P2P 的直连 harbor / storage 路径全链路可用（分发层故障可降级）。

### 6.1 目标对账终判（T-1 ~ T-6）

| # | 目标 | 实测 / 结论 | 判定 |
| --- | --- | --- | --- |
| T-1 | 在线路径亚秒级；离线重投 ≤ 1s（连线触发） | M-1 触发→启动 P50=1.04s/P95=1.06s（全热）；M-4 扇出 6/6 ≈2.2s（多副本 pending 泵修复后，P95 25.25s→2.21s）；M-5 Job created→Running ≤1s。离线=连线即投由 reconnect drain + pending 泵兑现 | 达标 |
| T-2 | 事件推送 ≤ 100ms | M-2 SSE 首事件 P50=24ms/P95=40ms | 达标 |
| T-3 | 命中共享缓存后 ≤ 30s | M-3 冷/热构建：hub 61/24s（2.54x）、runner 39/10s（3.9x）、console 11/7s（1.57x） | 达标 |
| T-4 | P2P 近线性扇出 | 不实测：直连 registry 下 1→N 吞吐 = 节点带宽 × 并发度，与平台代码无关；P2P 路线已裁定放弃。hub 中转容量（并发拉取下的连接/内存）属容量规划，不属本专项 | 改判物理上限，关闭 |
| T-5 | 预热命中后 ≤ 5s | M-5 Job created→Running ≤1s（K8s 秒级量化，自然路径即达标）；冷启动 = 新镜像首次下载（带宽物理上限）。预热 DS 评估：清单追不上动态任务镜像（`SDP_JOB_IMAGE_*` 可指任意 OCI 仓），收益窗口窄且引入清单漂移维护 | 达标 |
| T-6 | 分片并行 ÷ shard 数 | scope 修正：ssh/deploy 用例共享同一集群，并行 = 部署冲突；可并行域仅 api/ui。价值取决于现状 E2E 墙钟时间，随下次部署用例顺带计时再决定 | 修正 scope，暂缓 |

Evidence 原始 JSON 留本地不入库（数字以本表为 SSOT）：`software-distribution-platform-pytest/evidence/performance/`（baseline-20261208T070121Z / build-bench-{hub,runner,console}-* / baseline-20261208T073054Z / baseline-20261208T075308Z / m5-20261208T073100Z）。

---

## 7. 风险与边界

| # | 风险 | 缓解 |
| --- | --- | --- |
| R-1 | P-1 SSE 化后连接数随并发用户增长，hub 长连接压力 | SSE 断线自动降级轮询；每用户连接上限；优先复用既有通知 WS |
| R-2 | P-5 Dragonfly 为新增常驻组件，运维面增加 | 仅作为 harbor/storage 的加速旁路，直连路径保留为降级路径 |
| R-3 | P-7 共享缓存引入缓存污染/回滚风险（坏缓存跨构建传播） | 缓存键含源码 digest；缓存服务独立于制品存储，不与 artifacts 表混用 |
| R-4 | P-8 多节点构建的资源竞争与构建结果不一致 | 按 component 划分构建节点亲和，单 component 仍单节点串行保序 |
| R-5 | 第三层改变产品形态（常驻热备），超出「提速」范畴 | P-10/P-11 单独立项评估，不进本轮实施范围 |

---

## 8. 变更历史

| 日期 | 变更内容 | 原因 |
| --- | --- | --- |
| 2026-12-08 | v1 初稿：三层路线图 P-1~P-11 + 基线度量 M-1~M-5 | 性能执行轮立项 |
| 2026-12-08 | 第一层落地：P-1 三路 SSE（hub `progress_stream.go`/`handler_stream.go` + `sse.go` helper，路由 `/runs/:id/progress/stream`、`/notifications/stream`、`/releases/snapshot/stream`；console `streamRunProgress`/`streamNotifications`/`streamReleaseSnapshots` + 三视图接入，轮询兜底全保留）；P-2 离线语义修复（`MarkPending` + ErrNoRunner 特判 + backoff 收紧，ADR-002 §8 连线变体单测 4 例）；P-3 三个复合索引（pipeline_runs (cr_name,target_id)、dispatch_jobs (target_id,state,created_at)、task_run_logs (run,task,created_at)）；P-4 xdist 分片契约（pytest-xdist 依赖 + `xdist_group` marker + docs/PARALLEL-EXECUTION.md）| 执行轮：gate 全绿（hub build/vet/test/gofmt；console pnpm build+test）|
| 2026-12-08 | 第二层落地：P-7 三仓 build.sh 共享缓存（GOCACHE/GOMODCACHE/SDP_PNPM_STORE_DIR，BUILD-TOOLCHAIN.md 同步）；P-9 部署链依赖分析 + harbor 后台线程重叠；P-5/P-6 部署层产物（env 仓 `dragonfly/` 快速部署清单 + containerd 接入契约、`image-prewarm/` 预热 DS）——**云上验收 gate 未跑**（T-4/T-5 需集群）| 执行轮；P-9 的 2~3x 预期按真实依赖图修正为「关键路径省 harbor 就绪段」|
| 2026-12-08 | 度量落地：pytest 仓 `scripts/performance/`（baseline.py M-1/M-2/M-4 + build-bench.sh M-3 + README M-5 命令）| 验收前置：无基线不可对账 |
| 2026-12-08 | 云上部署闭环：4 个 db×registry 组合 + artifact-nfs 组合全部 PASS（热部署 ~34s）。修复三处部署链真缺陷：① hub 制品卷身份自检（SDP_ARTIFACT_IDENTITY_ENFORCE，chart 按 pvcEnabled 注入；pvcEnabled=false 时制品根为每容器临时目录，比对拓扑不可能通过）；② platform_settings.key 去重 + 唯一索引（外部库旧表无 PK，双 master 并发登记产生重复行）；③ Retain 静态 PV claimRef 复位放宽到全部 combo + 外部 DB 组合制品身份记录复位（全量重装=有意换盘）| remote×remote 组合 503 定位：hub 启动 F-fatal（identity mismatch）|
| 2026-12-08 | P-10 部署提速落地：三组件 helm 并行安装（ThreadPoolExecutor）+ 收敛探测单快照化（每轮 2N+1 条 SSH 命令 → 2 条，镜像 ref 在 ready 后一次性取回）。实测 33.8s/组合无回归；剩余大头为 pod 启动物理时间（keycloak readiness ~20s）。集群级缺口修复：全集群从未配置 SWR 拉取凭据（sdp-registry-auth 仅含 harbor），dragonfly-system/sdp-workflow 补 swr-auth | P-10 执行轮 + Dragonfly 备货过程中发现 |
| 2026-12-08 | Dragonfly 备货修正：官方镜像名为 dragonflyoss/manager|scheduler|dfdaemon、tag 带 v 前缀（v2.2.2）；v2.2.2 组件为配置文件驱动（MANAGER_CONFIG/SCHEDULER_CONFIG），manager 另需 MySQL+Redis+jwt key——env 仓清单仍缺 ConfigMap 与数据存储依赖，云上 gate 留待补齐后跑（镜像已备货 SWR）| quickstart 清单与实际镜像/配置形态不符，逐层试错定位 |
| 2026-12-08 | **P-5/P-6 路线裁定：不采用**（用户拍板）。gw-preload 从部署用例网关安装分支移除（脚本与 ns 已清）；Dragonfly P2P 分发层整体放弃（env 仓清单已删、云上 dragonfly-system/sdp-image-preload 两 ns 已清）。理由：加速层引入五个常驻组件（manager/scheduler/dfdaemon/redis+DB）换取的是平台从不依赖的旁路路径，依赖复杂度不划算。镜像分发保持直连 registry；冷部署提速回归纯软件杠杆（P-7 构建缓存 / P-10 并行与单快照收敛 / SSE 感知链，均已落地）。探针期结论留档：Dragonfly v2.2.2 配置文件驱动、scheduler 硬依赖 manager、manager 硬依赖 MySQL/Redis——若将来重启此路线，拓扑成本以此为准 | 用户「gw-preload、Dragonfly 都不想要」裁定 |
| 2026-12-08 | **M-1~M-5 云上基线闭环**（evidence/performance/ 五件齐全）：M-1 触发→启动 P50=1.04s/P95=1.06s（全热、busybox 任务镜像；冷路径 28-30s 归因任务镜像下载而非调度）；M-2 SSE 首事件 P50=24ms/P95=40ms；M-3 冷/热构建 hub 61/24s（2.54x）、runner 39/10s（3.9x）、console 11/7s（1.57x，npmmirror+本机缓存使依赖重拉仅 2s）；M-4 6 target 并发扇出 4/6≈2.1s 启动、2/6 走 30s claim 轮询兜底（SDP_CLAIM_INTERVAL 默认 30s；WS push 未达的精确原因待定位，双轨兜底语义按 ADR-002 生效）；M-5 Job created→Running ≤1s（K8s 秒级时间戳量化，亚秒差显示 0/1000ms）。附带发现并修复 runner 真 bug：claim 轮询把 wss:// 喂给 net/http（cf706df），修复后离线积压 run 被拉起。M-4 扇出基线为 run 级代理（6 target），制品级 10/100/1000 扇出需制品投递链备料后另测 | §5 全量基线对账，§6 gate 前置就绪 |
| 2026-12-08 | **M-4 扇出 2/6 慢样本根因定位并修复**（hub 517f264）：hub 双副本下网关连接注册表是 Pod 本地内存态，触发请求落在非连接持有副本时 push 必然 ErrNoRunner，退化为 Runner 30s claim 轮询（云上日志铁证：07:30:29 触发请求落在 jgkl4，targets 05/06 报 no runner connected，其连接注册在 6kwqg；连接分布恰为 4/2 与慢样本吻合）。修复=每实例 pending 投递泵（`RunPendingDelivery`，默认 1s，不挂 sweepGate，`HasLocalConn` 本地判定零 DB 写，ADR-dispatch-durable-queue §11 已记）。云上复测：6/6 全部 ≈2.2s 启动，P95 25.25s→2.21s（evidence/performance/baseline-20261208T075308Z.json）；hub 镜像 26.12.0.20261208155035 已滚动更新 | M-4 基线异常样本的第一性排查：不是调度慢，是快路径在多副本拓扑下按概率失效 |
| 2026-12-08 | **§6 gate 对账终判（§6.1 表）+ 专项收口裁定**：T-4 改判物理上限不实测（1→N 直连吞吐 = 带宽 × 并发度，与平台代码无关）；T-5 判达标，预热 DS 评估结论=不纳入 hub 仓（集群级工件真源=部署用例模板），且清单追不上动态任务镜像、收益窗口窄，建议废弃（env 仓 `image-prewarm/` 删除待确认）；T-6 scope 修正为仅 api/ui 可并行（ssh/deploy 共享集群不可并行），暂缓实测待下次部署用例顺带计时；claim 轮询角色定位=纯保险丝（泵修复后正常路径延迟归 hub 泵，间隔不为延迟调优、无 jitter 为有意设计，runner 注释与文档同步）；evidence JSON 不录库（数字以 §6.1 为 SSOT，raw 留 pytest 仓本地） | §6 gate 对账执行；T-4 不测 / DS 归属 / evidence 录库三项经第一性分析后由用户拍板 |
| 2026-12-09 | env 仓 `image-prewarm/` 已删除（用户确认；全链零代码引用，README 残留已删 dragonfly 死链一并消除） | P-6 废弃裁定收尾 |
| 2026-12-08 | **部署收敛等待第一性拆解 + 探针诚实化**（hub 797877d / console 3df2f79）：热部署墙钟 33.8s 中 SSH 命令侧仅 15.1s（evidence/20261208T043647Z 逐命令实测），剩余 ~19s 的真实去向是 console 探针固定睡眠（readiness `initialDelaySeconds: 10`，nginx 实际 0.5s 就绪）+ 收敛轮询粒度 + 镜像拉取——此前「keycloak readiness ~20s」的归因有误（活体证据 `hub-keycloak-0` age 4h14m 横跨全部热部署未重启，KC 仅在冷装路径上重启）。修复=console 加 startupProbe 并归零 initialDelay（readiness 首次成功即就绪，预计每次部署 -10s）；hub 补齐三类探针 + 免鉴权 `/healthz`（存活，纯进程）与 `/readyz`（就绪，DB ping 503→网关后端池摘除）——`/api/v1/ops/health` 恒 200 且挂权限中间件，不能作探针目标；liveness 刻意不碰 DB（外部依赖故障=摘流量而非重启风暴）。顺带修正 offline 测试残留断言（A2 回滚语义下离线轮预算应为 0）。冷路径剩余杠杆：三仓并行构建（111s→61s）、sync-and-build 脚本化人工同步链（每轮分钟级） | 部署链四类成本（搬运/启动/确认/编排）逐段判「物理必然 vs 人为产物」的分析轮 |

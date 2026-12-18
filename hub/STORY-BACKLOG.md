# STORY 设计文档待办汇总（BACKLOG）

> **定位**：本文件是 `B-01`~`B-21` / `C-01`~`C-13` 编号族的权威定义处（`ID-INDEX.md` §1），各行的「功能域 + 结论」是编号的语义锚点，**编号不变**。状态一律以 `plans/PLANS.md` 为准；本文证据列只指向现行代码。执行模型见 [hub 内置执行架构](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/hub/features/exec-architecture.md)：hub 是唯一运行态状态机，exec Job 是唯一执行通道，目标环境零常驻组件。

> 来源：`hub/STORY-hub-implementation.md`（SDP-HUB-001）与已删档的 runner 实现 Story 中标记为待办的项，按功能域去重合并后编号；每行结论对照现行代码核实。

---

## 1. 真实未做项（去重后，按功能域）

| # | 功能域 | 待办项 | 状态 | 来源 | 关联 Epic |
|---|--------|--------|------|------|-----------|
| B-01 | **Console 前端** | 服务树导航、流水线可视化编排、运行 DAG 监控、灰度监控页面 | ✅ **已完成（复核）** —— `ServiceTreeView`（服务树导航 + 懒加载 + 服务端搜索）、流水线编排器（C-12）、`RunMonitorView`「DAG 执行图」（阶段列 + 相位着色 + 箭头 + 图例）、`ReleaseDetailView` 金丝雀步骤器/暂停·晋升·回滚；审计时判「未做」系误判 | hub §6:381 | Epic 2/4/5/6 |
| B-02 | **实时日志流** | `log_chunk` 仅打印未落库；Runner 侧 Pod 日志抓取与发送未实现（类型/`LogChunkPayload` 已定义） | ✅ **已完成** —— exec 容器把日志切块经 `log_chunk` 帧回流，hub `internal/executor/callback.go` 在回调通道落库 `task_run_logs`；不再有目标侧 Pod 日志抓取进程 | hub §6:383 | Epic 7 |
| B-03 | **审批下发闭环** | Hub 侧补齐 approve_task 决策发送：新增 `POST /pipelines/:id/runs/:runId/tasks/:taskName/decision`，经 `gateway.Approve` → `MessageApproveTask` 下发，接上 Runner 已就绪的 `ApproveTask` handler | ✅ 已完成 —— 审批决定落 hub 表后由本地 `advance()` 推进，不经投递队列（`internal/run/service/run_control.go`） | hub run svc + handler | Epic 7 |
| B-04 | **IngressCanary 路由** | `TrafficRoutingIngressCanary` 已记录，M1 降级为副本切分；专用 canary Ingress 资源为后续项 | ✅ **已完成** —— `internal/canary/engine.go` 计算金丝雀权重，exec 容器按权重改写目标集群的 Ingress / Deployment；RBAC 由 exec Job 的 task-scoped 角色承担 | hub §6:194 | Epic 6 |
| B-05 | **HTTP/Prometheus 健康检查** | M1 实际只校验 `PodReady`；`HTTPProbe`/`PrometheusQuery` 引擎分支已留但未接真实探测 | ✅ **已完成** —— `internal/health/health.go` `HTTPProbe`（真实 GET + 2xx 判定）/ `PrometheusQueryOK`（真实查询 + 阈值）已接入 release 健康判定 | hub §6:195 | Epic 6 |
| B-06 | **Rollout 副本数读取真实 Deployment** | M1 默认 `total=2`，未读线上 Deployment 的 `spec.replicas` | ✅ **已完成** —— exec 容器读线上 stable Deployment 的 `spec.replicas`（回退 `RolloutSpec.Replicas` → 默认 2）作为灰度基数 | hub §6:196 | — |
| B-07 | **端到端验证** | ✅ **已执行** —— 本机 Docker Desktop k8s 全栈部署绿，run `Running → Succeeded`；执行中揪出并修复 3 个真 bug（deploy 脚本空数组 / RBAC 缺 ingresses / component 删 500）。证据见 `plans/DONE.md` | ✅ 已执行 | hub §6:197 | M1 验收 |
| B-08 | **单元测试** | 核心逻辑（`buildSpec`/`selectTarget`/`ApplyStatus`/canary 引擎）具备单测条件，M1 未补用例，当前以 `go build`+`go vet` 作门禁 | ✅ **已补齐** —— hub 46 个包全部带测试（调度 / exec 回调 / 审批超时 / 生产强审批 / 灰度引擎 / 租约 / 协议对账），gate = `go build / vet / gofmt / test` | hub §5:371 | 质量基线 |
| B-09 | **监控告警与降级开关验证** | 依赖后续 Epic 5 离线告警与 console 灰度监控；Prometheus 指标埋点未接入 | ✅ **已完成** —— hub `internal/metrics` 零依赖文本导出（HTTP 计数 + exec 三计数器 + `GET /metrics`）；告警规则 `scripts/alerting/sdp-alerts.yaml` 经 promtool check / test 通过（hub#40 已关）。降级开关验证属运维环境项 | hub §5:374 | Epic 5 |
| B-10 | **QA 负责人待补** | Story 责任人 QA 字段、（3-Corner 澄清）QA 待补 | ⬜ **流程项（非代码）** —— 待人工指定 QA 负责人后回填，不阻塞代码验收；状态跟踪见 `plans/PLANS.md` #44 | hub §1:13, hub §5:370 | 协作流程 |
| B-11 | **主规格细化项** | ✅ **已完成（Epic E）** —— ① **审批超时**：`internal/run/service/approval_timeout.go`（超时判负，hub 本地记 `Cancelled` 并推进；env `APPROVAL_TIMEOUT_INTERVAL` 默认 60s）；② **生产强审批**：`run/service/production_guard.go`（**fail-closed**，`409 + reasons`，`ERR.08409005`）+ `environment/repository.ProductionTargets` + console 触发对话框原样渲染拒绝；③ **产物签名下载**：核对待办为**过时标记** —— `GET /artifacts/:id/download` → `DownloadURL` → `PresignDownload`（S3 presigned / Local HMAC）与 console 下载入口**早已完整**，本轮仅更正文档；④ **版本对比**：由 C-09 交付；⑤ **自定义角色**：平台级 = C-10，组件级本轮补齐 `POST/PUT/DELETE /component-roles`（**读挂裸 `api`、写要求平台级 `iam:user:manage`**）+ `(org_id, name)` 唯一（`migrations/0014`）。见 `plans/UNIMPLEMENTED-MODULES-PLAN.md` §11.1（该文档已删档；结论落点见 `plans/PLANS.md` §1.1「审批」行，编号映射见 ID-INDEX.md B-11 行） | ✅ 已完成 | hub §6:384 | 多 Epic |
| B-12 | **后端 DELETE 级联校验** | ✅ **已完成** —— 协议层 `APIError.Reasons` + `Envelope.reasons` 已落地；`PipelineService.Delete` 收窄为"仅活跃 phase（Pending/Running/WaitingApproval）拒绝、历史放行"；Component/Service 注入活跃运行计数 → `409 + {reasons}`；Environment.Delete 改为"删前统计配置覆盖并写审计日志"（不拒绝，§6.4 #8）。**本轮未做**：§6.4 的"域内级联软删"（org→service→component→pipeline 的子资源物理清理）按 `plans/UNIMPLEMENTED-MODULES-PLAN.md` §3.3 留作独立任务 | ✅ 已完成 | DELETE-CONTRACT §4 | N-15 / N-5 |
| B-13 | **环境分组落库** | ✅ **已完成** —— 新表 `environment_groups` + `environments.group_id`（可空）已落地；删非空分组 `409 + {reasons}`，空组硬删。DDL + 删除语义 + gate 见 `shared/DATA-MODEL.md` §8 | ✅ 已完成 | DATA-MODEL §8 | 环境/配置 |
| B-14 | **`component_config_history` 去 FK + 快照列** | ✅ **已完成** —— 模型加 `EnvironmentKey`；config 服务经窄接口 `EnvKeyResolver` 在写历史时落快照（解析失败降级为 `""`，**不阻断配置写入**）；`migrations/0008_config_history_env_key.sql` 摘除 `component_config_history_environment_id_fkey` 并补列（AutoMigrate 只加列、不删约束，故去 FK 必须手跑 SQL）。`environment_id` 保留为"尽力引用"，列不删 | ✅ 已完成 | DELETE-CONTRACT §6.6-2 | 配置审计 |
| B-15 | **stages/templates 软删标记 + 父存在性校验 + `pipelines` 唯一约束** | ✅ **已完成** —— (a) 父存在性校验、(b) `pipelines` 改 partial unique index、(c) 模型时间列映射：****；`deleted_at`（原"待拍板"项）：**** —— 两模型 `BaseNoSoftDelete` → `common.Base`，`StageService.Delete` 做服务层级联软删模板（DDL cascade 对软删不触发），旧 `unique(pipeline_id,sequence)` / `unique(stage_id,name)` 改为 `where deleted_at is null` 的 partial unique index（`migrations/0009`） | ✅ 已完成 | DELETE-CONTRACT §6.6-3 | 流水线定义 |
| B-16 | **Artifact 治理（源头 + 对账）** | ✅ **已完成** —— (a) **已堵源头**：`ArtifactService.Delete` 不再吞错，对象清理失败记结构化日志；元数据删除即成功，**不**把对象删除失败升级成 API 错误（行已不在，返回失败等于对调用方撒谎）。(c) **已落地（第十五批）**：`cleanup_state` 清理标记 + `expires_at` 生效（保留期 GC：`artifact/service/gc.go` + `migrations/0016` + env `ARTIFACT_GC_INTERVAL` **默认 0 = 关闭**；先删对象、后删行，对象删失败的行保留并标记 `pending_deletion`、下轮自动重试）。⚠️ 本行此前把 (c) 三项**误记为已完成** —— 实测 `cleanup_state` 列不存在、`expires_at` 全仓无读取点，本批补齐实现并把描述改准。**仍缺**：域内级联软删（见 `DELETE-CONTRACT.md` §6.4）。(d) **周期性孤儿对账已落地（Epic E）**：`artifact/service/reconcile.go`（`ArtifactReconciler.Run` / `RunOnce` + 纯 `DiffStorageKeys`）+ 驱动侧 `Enumerator` 接口（S3/Local 各自 `ListObjects`）+ env `ARTIFACT_RECONCILE_INTERVAL`（**默认 0 = 关闭**）/ `ARTIFACT_RECONCILE_PREFIX`。**只报告、绝不删除**；驱动不支持列举时**告警"未启用"而非报"干净"**。见 `plans/UNIMPLEMENTED-MODULES-PLAN.md` §11.3 | ✅ 已完成 | DELETE-CONTRACT §6.6-4 | 产物管理 |
| B-17 | **跨资源搜索端点** | ✅ **已完成** —— 新模块 `internal/search` + `GET /search?q=&type=&limit=`（附 A N-8）：service / component / pipeline 三类各取 `limit` 条，`ILIKE` 匹配名称与 key（**转义 LIKE 元字符**），排序为「精确命中 > 名称前缀 > 名称包含」，JOIN 出展示路径（`组织 / 服务 / 组件`），逐表过滤软删；`type` 未知取值与超上限的 `limit` 均 **400 而不是静默降级**。同批补 `GET /orgs/:id/services`（附 A N-9）。查询形状由 DB-free 回归测试钉住（`internal/search/repository/search_dryrun_test.go`）。**刻意未做**：权限过滤（等账号权限模型 D1–D6 拍板）。端点清单见 `shared/API-REFERENCE.md` §2「跨资源搜索」 | ✅ 已完成 | console R-8 / 附 A N-8·N-9 | Console 前端 / 账号权限 |
| B-18 | **鉴权强制点 id 反查** | ✅ **已完成** —— `ACCOUNT-PERMISSION-MODEL.md` §10 第 14 行：4 条强制点路由的 `:id` 实为 **pipeline/run id**，却被当 component id 查绑定 ⇒ 开鉴权后**恒 403**。修法：`middleware.RequirePermission` 改为按 `Requirement.Resource`（component / pipeline / run）解析，`internal/permission/service/locator.go` 负责反查（run 走 run → pipeline → component 两跳）；拒码语义固定为 401 / 400 / 404 / 403 / **500（查询失败 ≠ 无权限）**。单测 16 例（`rbac_test.go` 10 + `locator_test.go` 6，全部 DB-free）。**注意**：本次**未动**「主体 = 本地 `users.id` 还是 token `sub`」——那属 §12 D3（Epic C） | ✅ 已完成 | ACCOUNT-PERMISSION-MODEL §10 #14 | 账号权限（Epic C 前置） |
| B-19 | **复杂策略引擎（Casbin / OPA）需求点登记** | ⬜ **未做（条件触发；登记本身即交付）** —— `shared/ACCOUNT-PERMISSION-MODEL.md` §5.2 已划边界：简单 `resource:action`（有/无）走 hub 内置判定，**字段级 / 角色继承 / 临时条件策略**才归 Casbin；`shared/DATA-MODEL.md` §7.6 亦记为「不在本期」。当前仓库只有简单判定（`go.mod` **无** casbin 依赖），故 **D4 判定 = 延后**。**触发条件（写死）**：出现第一条**无法用 `resource:action` 表达**的策略（典型：仅工作时间可发生产、环境/金额阈值以上需双人审批）时，**在那一期**引入。**引入时的硬约束（写死）**：Casbin **只做决策**；策略**由 hub 表导出、不得反向写** hub 表（保持不动式②「hub 是唯一权限权威」）；不替代 §6 审计与 §7 审批流。论证见 `plans/ACCOUNT-PERMISSION-DECISIONS.md` §4 | ⬜ 未做 | ACCOUNT-PERMISSION-MODEL §5.2 / D4 | 账号权限（Epic C） |
| B-20 | **软件包版本选择 / 制品→发布联动**（E2E G-3） | ◐ **最小版已完成（第三批）** —— 触发对话框「从制品库选版本」picker（TriggerRunDialog：列组件已登记制品版本去重列表，选中即填/更新 VERSION 参数行），依赖 G-2/G-5/G-14 修复后真实生效；kind 实测 UI 触发 run 一次通过。同批修 **G-15**：`runApi.trigger` 对 hub `{data:[run]}` 列表契约未取 `[0]` → toast 显示 undefined（run.ts，唯一同型点已扫）。**⬜ 完整联动留守**：版本 → Release chartVersion/manifest 联动属产品语义，等形态定稿单独立项 | ◐ 最小版完成 | E2E-THREE-PIPELINES §6 G-3 / §9.2 | 流水线/制品 |
| B-21 | **专用构建环境模板**（E2E G-4 完整版） | ⬜ **未做（最小版已落地）** —— 任务级 privileged 开关已贯通四层（模板列→spec→Job securityContext→console 勾选），dind/cind 镜像 + privileged 即可构建；「linux/dind/cind 预置构建环境」作为模板库属产品功能。**拍板：等构建场景真实需求出现再立项** | ⬜ 未做 | E2E-THREE-PIPELINES §6 G-4 | 流水线/构建 |

---

## 2. 汇总统计

- **B-01 ~ B-21**：✅ 已完成 = B-01/02/03/04/05/06/07/08/09/11/12/13/14/15/16/17/18；◐ 最小版 = B-20（制品→发布完整联动留守）；⬜ = B-10（QA 流程项，`plans/PLANS.md` #44）、B-19（Casbin，条件触发，PLANS #4）、B-21（专用构建环境模板，PLANS O-18）。
- **C-01 ~ C-13**：除 C-08（DAG 画布，刻意不做）、C-11（一键接入编排留守）外均已完成。
- **G-1 ~ G-14**：全部已修（§4）。
- **未完成项的唯一状态权威 = `plans/PLANS.md`**；本表只定义编号语义。

---

## 3. 补充缺口（合并自 FEATURE-GAP-BACKLOG.html，快照）

> 该 HTML 已删除，其未覆盖于 B-01~B-16 的缺口并入此处。P0-1（Releases 端点）、P0-2（全局 `/pipelines`）**已实现**（后代码新增，见 `shared/API-REFERENCE.md`），不重复列；P1-4/1-5、P2-1~5/12 已分别含于 B-01/B-02/B-05/B-11/B-16。

| # | 功能域 | 待办项 | 状态 | 原编号 |
| --- | --- | --- | --- | --- |
| C-01 | Console | ⌘K 全局搜索（Cmd/Ctrl+K 浮层，资源直达） | ✅ **已完成** —— `components/CommandPalette.vue`（四态 + ↑↓/Enter/Esc，上限 20）+ `utils/search.ts`（**零 import** 分档打分：全等 > 名称前缀 > 名称子串 > 路径 > 类型 > 别名）+ `composables/useGlobalSearch.ts`（索引 / 200ms 防抖 / 请求序号丢弃过期响应）；浮层已改「**服务端优先、客户端索引兜底**」并在降级时明示（不静默）。门禁 `pnpm test:theme-search` 25 条 | P1-2 |
| C-02 | Console | 暗色主题（dark token 集 + 切换开关 + WCAG AA 对比度） | ✅ **已完成** —— `styles/tokens.css` 重写为双主题（`:root` + `:root[data-theme="dark"]`，§9.2 权威名与工程别名同值并存）+ `utils/theme.ts`（**零 import**：归一 / 优先级 / 切换 / 灰阶）+ `composables/useTheme.ts`；首屏防白闪用 `index.html` 内联脚本（其键名与 `theme.ts` 的同步由静态断言钉住） | P1-3 |
| C-03 | Hub | Pipeline 触发时 stages/tasks 快照序列化固化 | ✅ **已完成（Epic E）** —— `PipelineVersionService.Publish`（去重同 body）在阶段/子任务结构变更时留档；`models.BuildSnapshot`/`currentSnapshot` 组装快照；`PipelineRun` 记 `PipelineVersion`，历史运行可回溯到不可变快照（`internal/pipeline/service/version.go`） | P1-7 |
| C-04 | Hub | 清理未调用的 `PipelineRunHandler.RegisterRoutes`（冗余/遗留代码） | ✅ **已完成** —— 该方法从未被调用（`cmd/hub/main.go` 逐个注册 run 路由并加权限包装），且是旧路由子集；已删除并以注释说明为何不用聚合注册。`internal/run/handler/pipeline_run.go` | P1-8 |
| C-05 | Hub | 在途运行重对账 | ✅ **已完成（形态变化）** —— exec 模型下 hub 是唯一状态源，无常驻连接可断；在途运行由 `SweepRunTimeouts` / `ReapTimedOut` 兜底，`failed` 行由 `ListPendingExec` 按 `next_retry_at` 直领重试 | P1-6 |
| C-06 | Hub | ExecutionMode=Serial（阶段内串行） | ✅ **已完成** —— hub `buildSpec` 为 serial 阶段派生「紧邻前驱」`DependsOn` 链，`Decide` 纯函数按依赖判定可运行集；`internal/run/service/pipeline_run_serial_test.go` | P2-10 |
| C-07 | Hub | 失败节点单任务重跑 | ✅ **已完成** —— `PipelineRunService.RerunTask`（`internal/run/service/run_control.go`）重置任务及其下游并把 `Failed` 运行拉回 `Running`（`Cancelled` 不复活），`POST /runs/:id/tasks/:name/rerun`；console 失败/跳过任务有「重跑任务（含下游）」 | P2-9 |
| C-08 | Console | DAG 自由画布编辑器（当前 stage/task 列表式编排） | ⬜ **刻意不做**（§4.2）—— 沿用「列表式编排 + `DependsOn` 需求明确后再评估 vue-flow」的结论；非缺口 | P2-6 |
| C-09 | Hub/Console | 流水线版本历史 / 对比 / 回滚 | ✅ **已完成（Epic E）** —— hub：结构性保存自动留档（stage/task 增删改挂 `VersionPublisher`，去重同 body）+ `GET /pipelines/:id/versions` · `GET .../versions/:version` · `GET .../versions/:version/diff?against=` · `POST .../versions/:version/rollback`；diff **按对象名**对齐（不按 row id），**回滚 = 结构回填 + 追加新版本，绝不重写历史**（`migrations/0013`）。console：`PipelineVersionPanel.vue`（对比选择器 + 差异表 + 版本列表 + 结构预览 + 回滚二次确认）+ 编辑器「版本历史」入口。见 `plans/UNIMPLEMENTED-MODULES-PLAN.md` §11.2 | ✅ 已完成 | P2-7/P2-8 |
| C-10 | Hub | 平台级 RBAC HTTP 端点（`/platform-roles`、`/platform-role-bindings`） | ✅ **已完成** —— repo 扩 CRUD（含 `ExistsActive` / `CountBindings`）+ `PlatformRoleService` / `PlatformBindingService`（§5.3 主体校验 + `/org:` 保留前缀 + 到期校验）+ 两个 handler + `main.go` 注册；**同批加 `expires_at` ×2**（`migrations/0011`）并让 `ListMatching` 排除过期授权；种入 `/admin` 组 → `admin` 绑定；47 条新测试。见 `plans/UNIMPLEMENTED-MODULES-PLAN.md` §8 | P1-1 / DATA-MODEL §7 |
| C-11 | Hub | 目标接入引导（install/upgrade 一键接入） | ✅ **已作废（随 agent 模型退役）** —— 目标侧不再安装任何组件（hub 集群内起 exec Job），`enroll-token` / install / upgrade 台账端点已删；`agent_version` 列改由 exec 回流写入（hub#44）。版本矩阵链路（`build/hub/versions.yaml` → CM `package-versions`）仍用于 exec 镜像版本对齐 | ✅ 作废 | P2-11 |
| C-12 | Console | 流水线全生命周期 UI（新建/删除入口、编辑器支持 build/release/approval 编排） | ✅ **已完成** —— 列表五列 + `＋ 新建流水线` + 删除强确认（输入名称）+ 渲染 `409 + {reasons}`；编辑器支持阶段 `◀ ▶` / 子任务 `▲▼` 重排、阶段 `executionMode` 切换、保存前弹 JSON/YAML 预览与实际调用序列；子任务表单改为**配置派生**（去掉违反 §7.4 的三选一）；删掉过时的 `kind !== 'build'` 客户端闸门（N-7）。落地记录见 `plans/UNIMPLEMENTED-MODULES-PLAN.md` §5（`pnpm test:pipeline` 41 条） | P0-3 |
| C-13 | Hub | Test 类型 / 环境模型 | ✅ **已完成** —— 协议类型 `TaskTypeTest` + `EnvironmentType`（`internal/runner/exec/api/v1alpha1`，快照 `internal/runner/hub`）；环境档位以 hub `environments.type`（test | production）为准 | P2-1 |

---

## 4. E2E 缺口修复闭环（第二批）

> 来源：三流水线整体 E2E（构建/日常/发布 + 审批 + 409 反向）揪出 **G-1~G-12 共 12 缺口**，回归中另发现 **G-13（执行侧 RBAC 授予权限不足）/ G-14（RegisterProduced 非幂等）**；全部于同批（第二批）修复，kind 回归 **11/11 通过**。
> 权威记录：`shared/E2E-THREE-PIPELINES-2026-09-26.md` §6（登记）+ §9（修复方案 + 双向钢人结论 + 回归台账）；状态总览见 `plans/PLANS.md` §1.4。
> 本批缺口**均为 E2E 实测发现的接线 / 契约断裂，非 STORY 抽取项**，故不入 §1 的 B- 序列待办；仅其延伸产品能力（版本选择联动、专用构建环境模板）沉淀为 follow-up **B-20 / B-21**（见 §1）。

| 缺口 | 严重度 | 本质 | 修复 | 状态 |
| --- | --- | --- | --- | --- |
| G-1 | P0 | 执行 Job 无 ServiceAccount → Release 无部署权限 | exec Job 携带 task-scoped 角色访问目标集群（`internal/runner/exec/jobbuild`） | ✅ 已修（kind 实测：sdp-test 内自动建 sdp-deploy SA/Role/RoleBinding） |
| G-2 | P0 | 制品登记断链 → 前端制品 Tab 恒空 | `ApplyStatus` Succeeded 时 `RegisterProduced` 入库（幂等） | ✅ 已修 |
| G-5 | P0 | 参数注入断裂（两侧互推、谁都没实现） | hub 触发时 `${KEY}` 文本替换 + exec 容器把 Params 注入任务容器 env（保留字 denylist） | ✅ 已修 |
| G-8 | P0 | 签名存储路由从未挂载（`localArtifactStore` 漏赋值） | `case "local"` 补 `localArtifactStore = localStore` | ✅ 已修（upload-url 签发的 PUT/GET 200） |
| G-9 | P0 | Release 任务丢 ReleaseSpec → 普通 Release 必败 | `buildTaskRun` 补拷 `ReleaseSpec`（+ Params/Privileged） | ✅ 已修（真 Release 任务 5s Succeeded） |
| G-10 | P0 | `GetOrgID` GORM Scan 类型错 → 审批通知/审计/超时全断 | 改 `database/sql` `Row().Scan`（uuid.UUID 实现 Scanner） | ✅ 已修（`/notifications` 返回待审批、pipeline_approvals 落库） |
| G-11 | P0 | console config.js 混 YAML 注释 → SKIP_AUTH 下卡登录页 | 注释移出 `config.js:` 块，JS 内只用 `//` | ✅ 已修（helm 重装后直进应用） |
| G-3 | P1 | 无软件包版本选择 / 制品→发布无联动 | 最小版：触发对话框「从制品库选版本」picker | ◐ 最小版已落（B-20）；完整联动留守 |
| G-4 | P1 | 无构建环境选择（dind/cind） | 任务级 privileged 开关贯通 | ◐ 最小版已落（B-21）；专用模板留守 |
| G-6 | P1 | 制品 consume 为占位 | consume init 容器实装：新增 `POST /artifacts/storage-url` 按 key 签 GET 下载 | ✅ 已修（两阶段 produces→consumes 交接） |
| G-7 | P2 | job 镜像硬编码裸名 | 四个默认镜像全可配（env `SDP_JOB_IMAGE_*` + chart `jobImages.*`） | ✅ 已修 |
| G-12 | 回归 | console↔hub ReleaseConfig 契约断裂（manifest 字符串 / chartUrl 假字段） | console 类型对齐 hub 协议快照 `internal/runner/hub` + 移除假字段 chartUrl | ✅ 已修 |
| G-13 | 回归 | 执行侧 ClusterRole 权限不足 → K8s 特权提升防护拒绝授予 | 补 deployments/services/configmaps/secrets/pods 全 CRUD 动词 + 清理脏 Role | ✅ 已修 |
| G-14 | 回归 | `RegisterProduced` 非幂等 → 同 key 重复 7 行 | 按 (component_id, storage_key) 存在即跳过 | ✅ 已修（同 key 恒 1 行） |

> 仍 open 的 follow-up（非 P0，见 §1 / PLANS.md）：**B-20** 制品→发布语义联动（选版本同时改 chartVersion/manifest）、**B-21** 专用构建环境模板。canary 权重与执行体版本已经 exec 回流帧回传（hub#44）；**产物元数据回流**（O-22②）仍是唯一留守的回流缺口。

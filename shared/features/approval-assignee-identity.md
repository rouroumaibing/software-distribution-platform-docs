# 待我审批身份过滤设计（N-2 收口 / Dashboard 三卡）

> **来源**：`console/features/ui-09-backend-deps-api-contract.md` 附 A · N-2「待我审批端点」；`shared/runner-reflux-spec.md`（已删档，git 历史可查） §6 留守裁定；`plans/PLANS.md` #36 指针。
> **权威关系**：行为规格以本文档为准；状态（未落地 / 已落地）只由 `plans/PLANS.md` #36 维护；身份主键语义以 `shared/ACCOUNT-PERMISSION-MODEL.md` §5.3 为准。
> **范围**：运行视图「待我审批」筛选的身份过滤 + Dashboard 三张待办卡的数据源与深链。审批中心第三视图 `view=approvals` 不在改造范围（它已是真实身份过滤，见 §2）。

## 1. 问题诊断

| 层 | 内容 |
| --- | --- |
| 症状 | 运行视图点「待我审批」，列出的是**所有人**处于 `WaitingApproval` 的运行；Dashboard 无「待我审批 / 失败运行 / 暂停灰度」三张待办卡（设计文档与原型有，实现版无）。 |
| 当前代码事实 | `console/src/constants/runCenter.ts` 的「待我审批」筛选 value = `WaitingApproval`，下推 `GET /runs?phase=WaitingApproval`；hub `internal/run/repository/pipeline_run.go:FindAll` 只按 `phase / componentId / createdAfter / triggeredBy` 过滤，**无身份维度**。 |
| 底层原因 | `phase=WaitingApproval` 是**运行级状态**，不含"谁该决策"信息。把状态筛选当身份筛选用，是手段误当目标——标签写「待我」，谓词只有 `phase`。 |
| 归因修正 | 「hub 的 `assignee=me` 未接」这一表述**部分失真**：hub 已在 `GET /approvals?view=pending` 实现真实身份过滤（`PipelineApproval.Assignee` + `ListCenter` 按 token `sub` 匹配，见 §2），console 审批中心第三视图也已对接。真正缺的是**运行视图这条入口没有身份谓词**，以及 Dashboard 三卡从未实现。 |
| 目标 | 运行视图的「待我审批」= 「**待我决策**」而非「有人待决策」；三张待办卡的数量与深链都指向**真实生效**的筛选，不出现"点了跳过去但筛选没生效"。 |

## 2. 真源消解（已裁定，不重复提请）

| 真源 | 原文口径 | 采用结论 |
| --- | --- | --- |
| `ui-09` 附 A · N-2 | 建议 `GET /runs?filter=awaiting_me` 或 `assignee=me&phase=WaitingApproval` | 采用后者：`assignee=me` 作为**可选参数**加在 `GET /runs`，与既有 phase 参数正交组合。`filter=awaiting_me` 不引入（新枚举无必要）。 |
| hub `internal/run/handler/approval_center.go` + `repository/approval.go` | `GET /approvals?view=pending` 已按 `middleware.CurrentSubject(c)` 过滤：`assignee = '' OR assignee LIKE '%"<sub>"%'` | **身份谓词以此为准**。`GET /runs?assignee=me` 复用同一谓词（抽公共函数），禁止两套实现漂移。 |
| `shared/runner-reflux-spec.md`（已删档，git 历史可查） §6 | `GET /notifications?assignee=me` 留守权限控制主线；console 暂用 `phase=WaitingApproval` 近似 | 留守部分**不推翻**（通知中心域不在本设计范围）；但运行视图的近似在此收口——有现成审批实体可关联，无需等通知侧的 per-user 权限解析。 |
| `ui-12` §5.1 | 审批中心三视图 `GET /approvals?view=pending\|initiated\|decided` | 保持不动。它与运行视图「待我审批」是**同一身份谓词的两个呈现面**（审批实体 vs 运行实体），不合并入口。 |
| `ui-04` §79 / `ui-05` §51 / 原型 `todoCard` | 待办卡深链：`/runs?view=runs&phase=WaitingApproval`、`phase=Failed`、发布视图 | 深链形态沿用，只把数量来源与筛选语义写实（见 §4.3）。 |

## 3. 身份口径契约（关键裁定）

| 项 | 契约 | 理由 |
| --- | --- | --- |
| 「我」的定义 | `middleware.CurrentSubject(c)`，即 token `sub`（Keycloak 不可变身份键；auth 关闭时为 `dev`） | `ACCOUNT-PERMISSION-MODEL` §5.3：sub 是系统**唯一**身份键；`preferred_username` 仅供审计展示，不作 key。 |
| 策略指派值 | `ApprovalPolicy.Assignees` / `PipelineApproval.Assignee` 的 JSON 数组元素填 **sub**，不是显示名 | 代码注释与测试示例用 `["alice","bob"]`，但 console 尚无策略配置 UI（`api/approval.ts` 只有 API 封装），**无历史数据包袱**，可直接钉死 sub 口径，无需迁移。 |
| 空指派 | `assignee = ''` 表示任意持 `approval:approve` 权限者可决 → 对**所有**用户都算"待我" | 现有 `ListCenter` 语义，保留。否则没配策略的审批会让所有人看不到待办。 |
| 参数取值 | `assignee` 只接受字面量 `me`；其他值返回 400 | 前端不能指定他人身份做越权查询；subject 只从 token 取。 |
| 历史数据边界 | `WaitingApproval` 但**无** `pipeline_approvals` 行的 run，不出现在「待我审批」 | 无审批实体即无从判定"待谁"；属有意收敛，不是数据丢失。 |

## 4. 目标行为契约

### 4.1 hub：`GET /runs` 新增 `assignee` 参数

| 项 | 契约 |
| --- | --- |
| 请求 | `GET /api/v1/runs?phase=WaitingApproval&assignee=me&page=&pageSize=&componentId=&createdAfter=&triggeredBy=` |
| 参数组合 | `assignee` 与既有 5 个过滤参数**正交**；不传 = 不过滤（保持现状，兼容既有调用方） |
| 过滤谓词 | 仅当 `assignee=me` 且 subject 非空时，追加 `EXISTS (SELECT 1 FROM pipeline_approvals pa WHERE pa.run_id = pipeline_runs.id AND pa.status = 'Pending' AND (pa.assignee = '' OR pa.assignee LIKE '%"<sub>"%'))` |
| 返回 | 仍是 `PipelineRun` 分页信封，列结构不变；用 `EXISTS` 而非 `JOIN` 避免一个 run 多条审批记录导致重复行 |
| 谓词复用 | 把上述 `assignee` 子句抽成 repository 包内公共函数，`ListCenter("pending")` 与 `FindAll` 共用；两处行为差异 = 缺陷 |

> handler 侧 `subject, _ := middleware.CurrentSubject(c)` 的写法沿用 `approval_center.go:31`；subject 缺失时按 §3 空指派规则处理，不静默返回全量。

### 4.2 console：运行视图「待我审批」筛选

- 筛选按钮 value 仍为 `WaitingApproval`（URL 契约不变：`?view=runs&phase=WaitingApproval`），深链与分享链接无需改动。
- `runApi.listAll` 在 `phase === 'WaitingApproval'` 时下推 `assignee: 'me'`；hub 为旧版（不识别该参数）时退化为现状语义，需在发布说明中标注版本前置。
- 运行视图的**表格仍是运行行**（组件 / 环境 / 流水线 / 状态 / 时间），不改成审批行——这是用户选定"这个页面比较合适"的形态。

### 4.3 console：Dashboard 三张待办卡（net-new）

当前实现版 `DashboardView.vue` 只有 KPI 四卡 + 最近运行表，三卡属**新增实现**，不是修复。

| 卡 | 数量数据源 | 深链 | 空态 |
| --- | --- | --- | --- |
| 待我审批 | `GET /runs?phase=WaitingApproval&assignee=me&pageSize=1` 取 `total` | `/runs?view=runs&phase=WaitingApproval` | 0 → 卡片显示 0，点击仍可进入（引导空态） |
| 失败运行 | `GET /runs?phase=Failed&createdAfter=<now-24h>&pageSize=1` 取 `total` | `/runs?view=runs&phase=Failed&time=24h` | 同上 |
| 暂停的灰度 | `GET /releases?scope=global&state=paused&page=1&pageSize=1` 取 `total` | `/runs?view=releases&phase=paused` | 同上 |

五态按 `console/features/CONSOLE-FRONTEND-FIVES-STATES-2026-10-11.md`：加载中显示 `…`；403 就地提示无权限（不跳页）；请求失败显示重试，不伪装成 0。

## 5. 实施改点清单

| 仓 | 文件 | 改动 | 验收 |
| --- | --- | --- | --- |
| hub | `internal/run/models/` 或 `common/` | 身份谓词公共函数（§4.1） | 单测：sub 精确匹配 / 不匹配 / 空指派 / 无审批行 四例 |
| hub | `internal/run/repository/pipeline_run.go` | `FindAll` 增加 assignee 条件（EXISTS） | repository 单测；既有 5 参数调用不变 |
| hub | `internal/run/handler/pipeline_run.go`、`internal/run/service/pipeline_run.go` | 透传 `assignee=me`（非法值 400）+ swagger 注解 `@Param assignee` | `go build` / `go vet` / `go test ./...` / `gofmt` |
| console | `src/api/run.ts` | `listAll` 增 `assignee?: 'me'`；`phase=WaitingApproval` 时自动下推 | `runcenter-url-smoke` 增断言 |
| console | `src/views/DashboardView.vue` | 新增三卡 + 三个 total 查询 + 深链 | 新增 dashboard 冒烟；`vue-tsc` / `vite build` |
| console | `scripts/*.mjs` | 三卡数据源、深链、身份下推的契约断言 | 全量冒烟绿 |
| docs | `console/CONSOLE-UI-prototype.html`、`features/ui-04/05/09/10/12` | NOTE 文案："assignee=me 未落地"改为真实状态；原型三卡数字改为状态描述而非写死 3/2/1 | `prototype-contract-smoke` + 原型 `node --check` |

> 骨架仅示意。实施前按 `automation-task-execution` §8 核对现有调用点：命名前缀、参数形态、方法名以 hub `FindAll` / `ListCenter` 真实签名为准，不凭印象发明。

## 6. 验证 gate

- **hub**：`go build ./...` + `go vet ./...` + `go test ./...` + `gofmt -l`（改动文件零输出）。
- **console**：`vue-tsc --noEmit` + `vite build` + 全量 12 套冒烟（runcenter / prototype-contract 必绿）。
- **契约**：`assignee=me` 与 `/approvals?view=pending` 对同一 subject 返回**同一批 run**（审批实体→runId 映射后集合相等）；空指派 run 同时出现在两边。
- **不变量**：`?view=releases&phase=WaitingApproval` 仍被 `isValidRunFilter` 拒绝；Dashboard 三卡深链落地后筛选控件处于选中态（不是仅跳页）。

## 7. 已知边界与不做

| 项 | 裁定 | 理由 |
| --- | --- | --- |
| 审批中心第三视图 | 不改 | 已真身份过滤；用户明确"运行视图这个页面比较合适"，不合并入口 |
| `GET /notifications?assignee=me` | 留守 | 权限模型的 per-user 解析未定，本设计不依赖通知侧 |
| 策略配置 UI（填 sub） | 不在本设计 | console 只有 API 封装；待 assignees 口径落稳后随审批配置 UI 一并实现 |
| `phase=WaitingApproval` 旧语义 | 不删除 | `assignee` 是可选参数，不传时行为不变，避免破坏其他调用方 |
| Dashboard 三卡数字 | 用真实 total，不写死 | 原型的 3/2/1 是示意值；实现版写死会立刻失真 |
| 审批中心「我发起的」视图 | **已另案成文，见 `shared/features/run-initiator-identity.md`（#38）** | `PipelineApproval.RequestedBy = run.TriggeredBy`（`pipeline_run.go:681`），而 console 手动触发根本不传 `triggeredBy`、定时触发写 `cron:<name>`；`ListCenter("initiated")` 却按 `requested_by = subject` 匹配。同型风险已独立设计：身份列与展示列分离、服务端注入、自审按角色豁免。本设计范围只含「待我审批」，不夹带修复 |

## 8. 变更历史

| 日期 | 变更 |
| --- | --- |
| 2026-12-09 | 首次成文：N-2 从"后端依赖未落地"重诊断为真源已具备、运行视图入口缺失；裁定 `GET /runs?assignee=me` 复用审批中心身份谓词；sub 作为 assignees 唯一口径；Dashboard 三卡纳入设计；`plans/PLANS.md` #36 登记指针。 |
| 2026-12-09 | §7「我发起的」由"另案登记"改为指向 `shared/features/run-initiator-identity.md`（#38）；经代码复核，其归因从"用户名 vs sub 不同源"修正为"手动触发不写触发人、展示字段被当身份主键"。 |
| 2026-12-09 | **已实施**：hub `GET /runs?assignee=me`（谓词抽 `assigneePendingClause` 公共函数与审批中心共用、`EXISTS` 防重复行、非法值 400、swagger 注解）+ console `listAll` 增 `assignee` 并在 `WaitingApproval` 时自动下推 + Dashboard 三卡 net-new（真实 total / 深链 / 五态 / 403 就地呈现）+ `runcenter-url-smoke` 增 6 项断言（26/26）。gate 全绿：hub build/vet/test 38 包/gofmt；console vue-tsc + vite build + 全量 12 套冒烟。PLANS #36 改「代码侧完成」。 |

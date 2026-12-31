> **来源**：[CONSOLE-UI-DESIGN.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/CONSOLE-UI-DESIGN.md) · 附 A 后端依赖与待确认 + 附 D API 契约与三层数据模型
> **拆分说明**：原文 1686 行按章节拆分归档至 `console/features/`，**章节号与原文一致**，外部引用「CONSOLE-UI-DESIGN §N.x」仍有效（章节→文件映射见原文档 §0.4）。
> **维护规则（双区制）**：正文各章节是**规格区**，只描述当前有效的设计，**就地改写**使其与现状一致——不新增「R1 / 修订」并列章节，不在正文保留被取代的旧表述。决策缘由与「从什么改成什么」记入 [ui-10-decision-records.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-10-decision-records.md) 与主文档变更历史，**那是档案区，只追加**。两条硬约束：**章节号一经分配永久不变**（新增内容用新编号，废弃章节保留编号并标注去向）；**改写前先检索机器引用**（console 仓 `scripts/*.mjs` 会按文案与 `§N.x` 断言本目录文档）。状态判断一律以 [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md) 为准。

---

## 附 A：后端依赖与待确认

| # | 项 | 类型 | 说明 |
| --- | --- | --- | --- |
| N-1 | 全局运行聚合端点 | **已落地** | `GET /runs` 已存在（hub `cmd/hub/main.go` 的 `scoped.GET("/runs", pipelineRunHandler.ListAll)`，service/repo 按 `created_at desc` 排序，支持 `page/pageSize/phase` 精确匹配）。**【更新】时间窗过滤已落地**：`?createdAfter=`（RFC3339）；**【更新】`?assignee=me` 已落地**（N-2，身份谓词与审批中心共用） |
| N-2 | 待我审批端点 | **已落地** | `GET /runs?phase=WaitingApproval&assignee=me`（设计见 `shared/features/approval-assignee-identity.md`）：身份谓词与审批中心 `ListCenter("pending")` 共用 `assigneePendingClause`（空指派 = 任意审批人；非空按 JSON 成员精确引号匹配），`EXISTS` 防重复行；`assignee` 只接受字面量 `me`（其他值 400），主体只从登录态解析。「待我审批」筛选不再名不符实 |
| N-3 | 跨组件发布列表 + 全局流水线端点 | **部分落地 / 部分消解** | hub 现已暴露全局 `GET /pipelines`（列表）与完整 `/releases` CRUD（`POST`/`GET`/`GET/:id`/`PUT`/`DELETE`）。**v4.4 后"全局流水线列表"无消费面**（流水线列表归组件「交付」）；发布视图在**设计层面**可直接走后端全局端点，无需前端聚合兜底（**实现版仍走扫描 + kind 聚合** —— console 侧尚无 `releaseApi` 封装，见 附 B B.10「刻意不做」①）。另：**「已暂停」筛选已落地【核对】**：`GET /releases?scope=global&state=paused` 已支持（hub `run/service/release.go:32-55` 将 `state` 语义键 `all/running/paused/succeeded` 映射为 RolloutPhase、非法键 400；handler 校验 `scope` 仅接受 `global`；`Paused` 属 Rollout 任务级状态，见 §7.6），无需逐 run 拉 tasks（N+1） |
| N-4 | `/pipelines` CRUD 端点存在性 | **已核对后端有** | `internal/pipeline/handler/pipeline.go` 显式注册了 `POST /pipelines`、`GET/PUT/DELETE /pipelines/:id`、`GET /components/:id/pipelines`（注释里写明"exposes the pipeline CRUD surface consumed by the console's createCrud('/pipelines')"）。**旧文 附 A.1「后端无 GET/POST/PUT/DELETE `/pipelines/:id`」的说法作废** |
| N-5 | 流水线删除语义 + 级联校验契约 | 【待确认 + 后端依赖】 | 行为契约（残留判定 + `409 + {reasons}` 规格 + 实现态）见 [`shared/DELETE-CONTRACT.md`](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DELETE-CONTRACT.md) §2，与服务树删除同模式（附 C / N-15）；前端零判断、只渲染 verdict。原型 `delPipeline` 走后端 verdict 模式（见 §6.1 D1 / §7.4） |
| N-6 | 流水线 `version` 递增策略 | 【待确认】 | 更新后是否 `version+1`；无历史表时仅作展示 |
| N-7 | 编排 `kind` 限制 | **已消解【核对】** | 客户端不设「仅 `kind==='build'` 可编排」闸门（`PipelinesTab.vue:73-77` 注明：hub 的 `kind` 是自由分类、无服务端校验，与可编排范围无关，见 附 H.5-3）；release/custom 均可编排 |
| N-8 | 全局搜索端点 | ✅ **已落地（消费面已收窄）** | hub `GET /search`（`internal/search`：`type` 三类各取 `limit` 条、`ILIKE` + LIKE 元字符转义、精确命中 > 前缀 > 包含 排序；响应 `[{type,id,name,path,keyword}]`）。**D-13 后唯一消费方是服务树页内搜索**（就地定位节点，含未展开深层节点；服务端优先）。顶栏 ⌘K 全局搜索、`useResourceMap.buildResourceIndex()` 客户端索引、`useGlobalSearch.ts` 均已删除（[ui-10 D-13](ui-10-decision-records.md)），不再存在「首次 ⌘K 全量拉取」的代价。落地记录见 附 G（R-7 部分已撤销）、附 I |
| N-9 | 树分层懒加载端点 | ✅ **已落地（D-16 改根后形态）** | 三条端点全部存在：`GET /service-groups`（服务树根，`ResolveOrgScope` 过滤可见域）、`GET /service-groups/:id/services`（展开服务群列直接子服务；`GET /orgs/:id/services` 仍保留，内部 JOIN `service_groups` 按组织聚合）、`GET /services/:id/components`。懒加载按此实现，S5 的"分层请求"成立；服务树页展开服务群 = 1 次请求、展开服务 = 1 次请求，挂载 = 2 次（服务群列表 + 首个服务群的服务），不随服务数线性膨胀。见 附 I |
| ~~N-10~~ | ~~「最近访问」持久化~~ | **已废** | 左栏无「最近访问」分组（S5 恒定不变量），无需持久化方案 |
| N-11 | 两个搜索入口是否合并 | **已消解（D-13）** | 顶栏 ⌘K 全局搜索整体移除，服务树页内搜索成为**唯一搜索入口**，三选项（保留分工 / 页内降级 / 去掉页内）均不再需要裁定。资源定位改走归属路径：服务树页内搜索 → 组件页 → 流水线 / 运行（跨组织先切组织，D1(a)），见 [ui-10 D-13](ui-10-decision-records.md) |
| N-12 | 目标 KPI 与接入管理页的关系 | 【已随 D-15 失效】 | 「接入管理」页与「在线目标」KPI 均已删除（hub#117 / console#32），环境是唯一对接单元，不再有目标口径 |
| N-13 | 运行中心视图的路由形态 | **已裁决（A）** | 取 `?view=runs\|releases`（query），**不**用嵌套子路由。双向钢人论证 + 5 条硬约束见 **附 B**。**真实 console 已于 同步为两视图**（`src/constants/runCenter.ts` + `router` redirect + `pnpm test:runcenter` 断言 + §10.2 用例一次原子改，落地记录见 附 B B.10） |
| N-14 | 全局视图的状态筛选是否需要后端参数 | **已落地** | 运行视图 `phase` 下推 `GET /runs?phase=`；发布视图 `state` 下推 `GET /releases?scope=global&state=`（服务端过滤 + 分页，`paused` 已支持）。前端聚合过渡方案已废弃 |
| N-15 | 服务树节点删除的级联校验端点 | **已落地** | hub 端点已实现：**活跃 run → `409 + {reasons}`，其余一律级联软删**（hub `catalog/service/service.go:145-168`：fast-path 即时 409 + 级联事务内 guard 复检、同一事务；`common/errors.go:153-158` 提供 `409 + {reasons}` 结构）。console 侧 `ServiceTreeView.vue:565-640` 真调用 `DELETE` 并渲染 409 reasons（非 mock）。行为契约详见 [`shared/DELETE-CONTRACT.md`](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DELETE-CONTRACT.md) §1，论证与前端分工见 **附 C**。清理顺序提示：组件 → 流水线/环境 → 服务 → 组件 … → Org |

---

## 附 D：API 契约与三层数据模型（console 侧事实来源）

> **边界**：本附录只保留 **console 侧的消费状态**（哪个桩接了哪个端点）。**请求体 / 响应 / 字段名的权威定义在** [`shared/API-REFERENCE.md`](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/API-REFERENCE.md)；**删除语义**在 [`shared/DELETE-CONTRACT.md`](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DELETE-CONTRACT.md)；**数据模型**在 [`shared/DATA-MODEL.md`](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DATA-MODEL.md)。

### D.1 hub `/api/v1` 端点契约（console 桩状态）

| 域 | 方法 & 路径 | console 桩 |
| --- | --- | --- |
| Org | `GET /orgs` | org.ts ✅（仅组织目录 / 管理页；服务树页以服务群为根） |
| Service group | `GET /service-groups` · `GET /service-groups/:id` · `POST/PUT/DELETE /service-groups…` | serviceGroup.ts ✅（服务树根；`ResolveOrgScope` 过滤，平台管理员全量） |
| Service group | `GET /service-groups/:id/services` | catalog.ts ✅（`list({serviceGroupId})`；替代旧 `/service-trees/:treeId/services` 与 `/orgs/:id/service-tree`，两者已删） |
| Service group | `GET/POST /service-groups/:id/role-bindings` · `DELETE /service-role-bindings/:id` | permission.ts ✅（服务群 / 服务管理员，`service_group` / `service` 两类资源） |
| Component | `GET /services/:serviceId/components` | component.ts ✅ |
| Component | `GET /components/:id/service-group` | component.ts ✅（组件 → 所属服务群；VarsTab 据此列服务群级变量组） |
| Config | `GET /components/:componentId/env-configs/:envId` | envconfig.ts ✅ |
| Config | `PUT /components/:componentId/env-configs/:envId` | envconfig.ts ✅ |
| Config | `GET /components/:componentId/env-configs/:envId/versions` · `…/diff` | envconfig.ts ✅（旧 `configs/:key` 形态随迁移 0027 退役） |
| Environment | `GET /components/:componentId/environments` | environment.ts ✅ |
| Pipeline | `GET /components/:componentId/pipelines` | pipeline.ts ✅ |
| Pipeline | `POST /pipelines`、`GET/PUT/DELETE /pipelines/:id` | **后端已有**（N-4 已核对）；console 的新建/更新/删除入口见 §6.1 |
| Stage | `POST/GET/DELETE /pipelines/:id/stages` `/stages/:id` | pipeline.ts ✅ |
| Task | `POST/GET/PUT/DELETE /stages/:stageId/tasks` `/tasks/:id` | pipeline.ts ✅ |
| Run | `POST /pipelines/:id/runs` | run.ts ✅ |
| Run | `GET /pipelines/:id/runs` `/runs/:id` `/runs/:id/tasks` | run.ts ✅ |
| Run | `GET /runs`（全局列表，`page/pageSize/phase/createdAfter/assignee/triggeredBy/componentId`） | **后端已有**（N-1）；运行中心运行视图的数据源。**D-13 后每行由 hub JOIN 带出归属名**：`pipelineName / componentId / componentName / componentKey / serviceId / serviceName / orgName`（组件为空时 `componentId` 为全零 UUID）；行内显示不再依赖任何全局组件/流水线索引 |
| Run | `GET /runs/facets`（`componentId` 被忽略，其余过滤器与 `GET /runs` 同） | **新增（D-13）**；运行中心组件筛选下拉数据源：`GROUP BY` 六列去重，只列当前筛选下有运行记录的组件，响应 `{items:[{componentId,componentName,serviceId,serviceName,orgId,orgName}],total}`；挂 `ResolveOrgScope`，与列表同可见域 |
| Run | `GET /runs/:id/progress` | run.ts ✅ |
| Run | `GET /runs/:id/stage-progress` | run.ts ✅（后端按 `StageName` 聚合下发） |
| Run | `POST /runs/:id/redispatch`（全局路径【核对】，hub `cmd/hub/main.go` 的 `scoped.POST("/runs/:id/redispatch", pipelineRunHandler.Redispatch)`；console `src/api/run.ts:113` 同步） | run.ts ✅ |
| Run | `POST /pipelines/:id/runs/:runId/tasks/:taskName/decision` | run.ts ✅（后端 `h.Approve` 已实现） |
| Artifact | `GET /components/:componentId/artifacts` `/artifacts/:id` `/download` `/DELETE` | artifact.ts ✅ |
| Permission | `GET /component-roles`（§7.9 角色选择器数据源）`POST/GET /components/:componentId/role-bindings` `/DELETE /role-bindings/:id` `GET /roles` | permission.ts ✅（**无 `GET /users`**【核对】：hub 不存用户表（D3），主体取「绑定表派生 + 手输 `sub`」，裁定见 `shared/ACCOUNT-PERMISSION-MODEL.md` §12 D3） |
| Release | `GET /releases`、`POST/GET/PUT/DELETE /releases/:id` | **后端已有**（N-3，全局端点、非组件作用域）；发布视图数据源。**【核对】`?scope=global&state=` 细粒度筛选已落地**（hub `run/service/release.go:32-55`：`state` 语义键 `all/running/paused/succeeded` → RolloutPhase，非法键 400；handler 校验 `scope` 仅 `global`）。「前端聚合 + 数据截断显式提示」为筛选落地前的历史过渡态描述 |
| Search | `GET /search?q=&type=&limit=` | **后端已有**（N-8）；result = `[{type,id,name,path,keyword}]`，`type` ∈ `service,component,pipeline`（逗号分隔、缺省三类全搜）。D-13 后仅服务树页内搜索消费，`nav` 类型已删 |
| Platform | `GET/PUT /platform/settings/change-window` | platform.ts ✅（§5.1 变更窗口；PUT 窗外触发由 hub Trigger 入口 409 强校验） |
| Platform | `GET/PUT /platform/settings/object-storage` `POST .../object-storage/test` | platform.ts ✅（对象存储对接；凭据只写不回显） |

> **作废声明**：本表旧版曾写"后端无 `GET/POST/PUT/DELETE /pipelines/:id`（仅按组件列出）→ 流水线自身 CRUD 曾受 G1 影响"、"无 `PUT /stages/:id`（G6 已修）"、"无独立 Rollout 控制/日志读取端点（G4/G2 已修）"。**这些结论均已过期**：`/pipelines` 的 CRUD 已于 N-4 核对存在；G1–G6 全部关闭。

### D.2 三层数据模型

| 层 | 来源 | console 关注 |
| --- | --- | --- |
| 定义态 | `PipelineStage` + `PipelineTaskTemplate` | 编排器画法 / 子任务表单 |
| 运行态 | `PipelineRun` + `TaskRun` | DAG / 进度轮询 |
| 参数态 | `ComponentConfig` + `TriggerRequest.Params` | 参数管理 + 触发注入 |

### D.3 三态子任务表单（MOD-3，核心）

| 类型 | 含义 | 表单字段 |
| --- | --- | --- |
| **Build** | 命令型：工具镜像跑命令 | `image` + `command`([]string) + `args` + 可选 `scriptPath` + `produces`/`consumes` + `timeoutSeconds` + `retryPolicy` + `privileged`（G-4，dind/cind 构建镜像）+ `resources`（hub#106：`requests`/`limits` 各含可选 `cpu`/`memory`，仅 kubernetes 作用域；四项全空不下发键，由执行器默认值兜底；**requests 与 limits 各自按 map 整体生效**——填了任一 request 则另一项 request 不再补默认值，limit 同理，见 `src/components/TaskFormDrawer.vue` `collectResources()`） |
| **Release** | 声明式施加软件单元 | `releaseConfig.chart`(repoURL/name/version；【更新】`chartUrl` 字段名已更正为 `repoURL`，对齐 runner ChartSource，见 `src/api/pipeline.ts:45` 与 附 G-12) + `releaseConfig.values` + `releaseConfig.manifest`；带 `rolloutConfig` 走金丝雀（**注意**：常被称作「发布目标」的那个目标是**运行级**参数、由触发时选定，**不是**任务级字段 —— 见 附 H.2） |
| **Approval** | 人工卡点 | `approvalConfig.allowedApprovers`（审批人）+ `requiredApprovals`（需几人通过）+ `timeoutSeconds`；原型字段名 `approvers` |

保存 = `POST /stages/:stageId/tasks`（新建）或 `PUT /tasks/:id`（更新）。

> **产品语言（拍板）**：`Build` / `Release` / `Approval` 是**内部派发码**，不是用户可选分类。编辑器只显示「构建 / 运行任务」「发布任务」「人工审核阶段」，`type` 由配置**派生**（见 §7.4）。✅ **已落地**：派生规则在 `src/utils/pipeline.ts` 的 `deriveTaskType()`；派生信号取**真实落库**的 `releaseConfig`（chart / manifest）与 `approvalConfig.allowedApprovers` —— **不用**不存在的任务级「发布目标」（见 附 H.2）。

### D.4 编排请求体（console → hub）

编排完成「保存」时 console 生成的请求体结构（原型 `buildPipelineRequest()`；字段映射以 [`shared/API-REFERENCE.md`](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/API-REFERENCE.md) 为准）：

```
{ componentId, name, kind, description,
  stages: [ { name, sequence, executionMode,
              tasks: [ { type, name, displayOrder, image?, command?[], args?[], timeoutSeconds?, resources?: { requests?: { cpu?, memory? }, limits?: { cpu?, memory? } }, ... } ] } ] }
```

- 目标端点：已在 hub 的流水线 = `PUT /api/v1/pipelines/:id`（更新）；本次新建 = `POST /api/v1/pipelines`（创建）。
- **已知落差**：hub 的 `POST /pipelines` 是**扁平创建**（仅 `componentId`/`name`/`kind`/`description`），阶段/任务需经 `POST /pipelines/:id/stages` → `POST /stages/:id/tasks` 级联落库；console 侧发出完整 DAG，**由 console 展开为多次调用**。【待拍：是否新增"整 DAG 一次提交"端点】 ✅ **已按此实现**：见 **附 H.3**。

---

## 附 A 补充：原型补齐轮新增/澄清

> 本节接续附 A 的编号（N-16 起），记录运行域闭环与平台管理补齐（ui-05 §7.13 / ui-11 附 K）触发的依赖与端点。各行的「现状 / 落地状态」以行内最新表述为准。

| # | 项 | 类型 | 说明 |
| --- | --- | --- | --- |
| N-16 | 平台审计日志查询端点 | 【后端依赖】 | 原型「用户与权限」页新增平台审计日志表，覆盖：审批（decision）、运行取消（cancel）、手动执行（`POST /environments/:id/exec`，`target:exec` 逐条审计）、凭据轮转/创建、目标注册、组映射变更。建议 `GET /audit?who=&act=&page=`；写入面 hub 侧已具备，**统一查询端点是否存在待核对**，缺则登记为新端点 |
| N-17 | 通知聚合数据源 | 【待确认】 | 顶栏通知中心（待审批 / 失败运行 / 目标异常 + 未读角标）。**前端聚合可先行、零新端点**：待审批 = `GET /runs?phase=WaitingApproval`、失败 = `GET /runs?phase=Failed&createdAfter=`（N-1 时间窗已落地）、目标异常 = targets 心跳状态；独立 `GET /notifications` 仅在需要已读状态 / 跨设备同步时立项 |
| N-18 | 配置版本化层（整环境快照 + comment + 回滚） | 【后端依赖】 | 4.1 需求：配置按环境保存版本、版本列表/详情/回滚、保存接口收 `comment`。**现状**：`ComponentConfigHistory`（key 级 append log、secret 已脱敏 `<secret>`）已存在 → 缺"整环境 YAML 快照版本 + `comment` 字段 + 两版整配置 diff + 回滚生成新版本"。**决策 #2**：与 pipeline 定义版本（N-19 同表）共用 UI 层、分离数据层 |
| N-19 | 版本晋级 / 按版本回滚（跨环境） | 【后端依赖】 | 4.2 需求：版本实体与查询、晋级接口、按版本回滚、与制品/运行关联。**现状**：pipeline **定义**版本 `PipelineVersionService`(List/Compare/Rollback, append-only) 已存在；"发布版本跨环境晋级 / 部署状态徽章 / 指定版本回滚"净新增（`packageversion` 仅平台三版本部署常量矩阵，不可晋级）。**决策 #2/#7**：版本视图复用 N-18 的版本抽屉 UI；回滚后发布状态置 `rolled_back`（见 N-23） |
| N-20 | 整 spec 提交端点 `PUT /pipelines/:id/spec` | 【后端依赖】 | 4.3 需求（**决策 #3**）：编排 + 触发器 + 变量 + 设置 四分区原子提交，错误按分区/字段分组返回（如 `{triggers:[...], dag:[...]}`）。**现状**：hub 已有 pipeline 更新路径，但四 Tab 拆多次 PUT 易产生"触发器已存、DAG 没存"中间态；新增整提交端点降低竞态 |
| N-21 | 触发器 CRUD / Webhook 签名 / 调度 / 并发策略 | 【后端依赖】 | 4.3 需求：多类型触发器（手动/Git 事件/cron/上游完成/Webhook）、Webhook 签名与轮换、调度器、并发策略字段（排队/取消旧运行/拒绝新运行）。**现状**：`TriggerRequest` 仅为手动运行输入体，无类型/调度/签名/并发策略 |
| N-22 | 审计 `reason` / `ticket` 字段 + 组件级入口 | 【后端依赖】 | 4.4 / 5.4 需求：审计新增结构化 `reason`/`ticket`、前后差异、服务端筛选分页、`component:component:manage` 组件级审计入口。**现状**：`GET /audit-logs` 六维 filter + 分页已存在（N-16 已核对）；缺 `reason`/`ticket` 过滤（依赖本项）与组件级作用域 |
| N-23 | `RolloutPhase` 补 `Failed` / `RolledBack` 终态 | 【后端依赖】 | 4.5 需求（**决策 #7**）：发布状态独立为 进行中/已暂停/成功/失败/**已回滚**。**重要更正**：`Environment.Status` 后端已是 4 值枚举（`unconfigured/configured_unverified/verified/failed`），计划的"paused 混用"在后端模型层已不成立；真正缺口在 `RolloutPhase` 缺 `Failed`/`RolledBack` 终态 |
| N-24 | 审批策略实体 + `assignee` + 变更窗口 | 【后端依赖】 | 5.1 需求（**决策 #4**）：审批策略（环境级默认 + 组件级覆盖）、`assignee=me` 过滤、超时调度、转交、变更窗口。**现状**：`PipelineApproval`(run/component/org 三级作用域, Pending/Approved/Rejected/Cancelled) 已存在；缺 `Assignee` 字段（无法 `assignee=me`）、策略配置实体、审批中心后端、变更窗口。配置动作需 net-new `approval:configure`（见 N-32） |
| N-25 | 通知订阅规则 / 渠道适配 / 静默 | 【后端依赖】 | 5.2 需求（**决策 #5**）：事件总线、订阅规则存储、渠道适配（站内+Webhook+邮件首批；企业 IM 作适配器插件）、已读状态、静默时段。**现状**：`GET /notifications` + `POST /notifications/read-mark` 已存在（N-17）；缺订阅规则/渠道/静默 |
| N-26 | 普通变量 / 共享变量组实体 | 【后端依赖】 | 5.3 需求（**决策 #6**）：普通变量、共享变量组（首批 Service 级，Org 级延迟强管控）、运行时参数声明、日志脱敏规则。**现状**：`credentials/` 全 CRUD + AES-GCM + 不回明文已存在（密钥底座）；缺普通变量/变量组/运行时参数声明 |
| N-27 | 运行级 SSE 包装 / 续跑 / 批量逐对象 | 【部分落地】 | 5.5 需求：流式日志（运行级 SSE 包装）、进度指示、失败点续跑、批量终止/重跑逐对象返回。**现状**：运行 / 审批 / 日志三路 SSE 已落地（hub `internal/run/handler/run_stream.go`，console `utils/sse.ts` 解析）；`TaskRunLog` 持久化 + 查询端点、`run_control` 批量终止 / 重跑已存在。缺：失败点续跑、批量逐对象结果 |
| N-28 | 服务树治理属性（owner/tags/lifecycle/dependency） | 【后端依赖】 | 6.1 需求：节点 owner/描述/标签/生命周期（活跃/冻结/废弃）、组件依赖图与被谁依赖。**现状**：org/component CRUD 基础在；缺治理属性模型与依赖关系 |
| N-29 | 制品签名 / SBOM / 漏洞扫描 / 跨组件检索 | 【后端依赖】 | 6.2 需求：制品校验和/签名状态/SBOM/漏洞扫描、跨组件检索、被使用环境。**现状**：`Artifact`(checksum/ExpiresAt/CleanupState) 已存在；缺签名/SBOM/扫描/跨组件检索/被使用环境。**决策 #1**：制品表预留 nullable `tenant_id`/`external_ref`（外部分发耦合保险，不实现逻辑） |
| N-30 | 平台运维视图后端：全局策略 | 【部分落地】 | ~~hub `GET /ops/health` 与 `GET /ops/quota`~~ 2026-12-25 随 hub#103 删除（无消费场景；原「存储用量 + 超配额提示」从未实现，hub 侧只有运行计数）；平台设置变更窗口 `GET/PUT /platform/settings/change-window`；对象存储对接 `GET/PUT/POST /platform/settings/object-storage[/test]`。全局默认策略 / 系统公告未立项 |
| N-31 | PAT 实体（用户级，复用 `iam:user:manage`） | 【后端依赖】 | 6.4 需求：个人访问令牌（范围/有效期、创建/列表/吊销、明文仅展示一次、写审计）。**现状**：净新增实体；权限上复用 `iam:user:manage`（自身范围），不引入新组件级动作 |
| N-32 | 权限词表扩展：`notification:read`/`configure`、`approval:configure` | 【后端依赖】 | 前端补全计划引入的新动作（5.1/5.2），不在 hub §7 词表内：建议新增 `notification:read`/`notification:configure`（通知读取与配置）、`approval:configure`（审批策略配置，或复用 `component:component:manage`/`org:org:manage`，待 N-24 冻结时拍板）。其余工作项均复用既有 `component:*`/`pipeline:*`/`config:*`/`artifact:*`/`page:*`/`org:org:manage`/`iam:user:manage` |
| N-33 | 组件可部署版本列表 `GET /components/:id/versions` | 【已撤销】 | ~~4.2「指定版本回滚」目标来源：组件全部可部署版本（新→旧；版本号 / 构建时间 / 大小 / SHA256）~~ 2026-12-26 随 hub `00acde1` 删除：console 从未消费此端点，组件版本是构建时传入的参数、随制品记录，无需单独枚举；两个回滚面（流水线定义 / 环境配置）各有版本历史端点。原核对结论（`packageversion` 端点是平台自身三版本，N-19 已述）仍有效 |
| N-34 | Keycloak 用户/组管理代理端点组（D3 重估后管理面） | 【已落地】 | 端点组（挂平台级 `iam:user:manage`）：`GET/POST /keycloak/users` · `PUT /keycloak/users/:id`（启停/邮箱）· `PUT /keycloak/users/:id/password`（重置；body 省略 = 生成 16 位临时口令，**响应返回一次**，`requiredActions=[UPDATE_PASSWORD]` 首登强制改密）· `GET/POST /keycloak/groups` · `GET /keycloak/groups/:id` · `GET/PUT/DELETE /keycloak/groups/:id/members(/:userId)`。实现：`internal/keycloak` `DirectoryAdmin`（10 方法，httptest 全覆盖）+ `internal/permission/handler/keycloak_directory.go`；SA 凭据集 `manage-users` / `query-groups` / `query-users` / `view-users`（realm 种子已补后两者）；`/org:*` 对代理只读由 handler 侧 403 强制（建组 403 / 成员变更 403）。KC 未配置时不挂载，console 退化手输主体。决策记录见 ACCOUNT-PERMISSION-MODEL §14 |
| N-35 | 过期绑定手动清理端点 | 【消解】 | `BindingReaper` 已做定期回收（判定时过滤 + 定期物理删除，§7.4）；管理面手动清理复用既有 `DELETE /role-bindings/:id`、`DELETE /platform-role-bindings/:id`——service `Delete` 不筛过期（物理删），且平台绑定 List **刻意返回过期行**供管理视图。可见 → 可清链路闭合，无新增端点 |
| N-36 | 前端补全计划后端契约缺口清单（ui-12 §4.1–§6.4 逐项） | 【登记】 | ui-12 各工作项的后端契约落点：§4.1 **已落地**（hub #74，`component_env_configs` / `component_chart_values`）：每环境 values 文档 + append-only 版本 + `comment` + 两版键级 diff；「回滚」为前端编排（取旧版 overrides 填入编辑器后保存为新版本），旧 key 级 `ComponentConfigHistory` / `/configs` / `config-versions` 已退役；§4.2 发布版本跨环境晋级 / 部署状态徽章 / 指定版本回滚（pipeline 定义版本 List/Compare/Rollback 已有；`packageversion` 仅部署常量矩阵，组件级版本矩阵见 N-33）；§4.3 触发器（cron / webhook / event）净新增（`TriggerRequest` 仅手动输入体）；§4.4 审计 `reason` / `ticket` 字段（`production_guard` 已 fail-closed 409）；§4.5 `RolloutPhase` 补 `Failed` / `RolledBack` 终态；§5.1 审批策略 + 变更窗口（`PipelineApproval` 三级作用域 + `Assignee` + `assignee=me` 已有）；§5.2 通知订阅规则 / 渠道适配 / 按类型过滤 / 静默（`GET /notifications` + read-mark 已有）；§5.3 普通变量 / 变量组 / 运行时参数声明 / 脱敏规则（credentials CRUD + AES-GCM 已有）；§5.4 审计 `reason` / `ticket` 过滤 + 组件级入口 + 前后差异（`GET /audit-logs` 六维 filter 已有）；§6.1 org / component 治理字段 owner / tags / lifecycle / dependency；§6.2 制品签名 / SBOM / 漏洞扫描 / 跨组件检索 / 被使用环境；§6.4 PAT 实体（见 N-31）；§6.5 不起草。状态以 `plans/PLANS.md` 为准 |

> **补记（前端设计补全计划）**：N-18–N-32 由原三份后端契约文档（已并入 ui-12 后删除）逐条核对 hub 源码后抽取；多数 P0/P1 后端底座已存在（credentials AES-GCM、`PipelineApproval`、`PipelineVersionService`、`TaskRunLog`、运行级 SSE、`Artifact` 等），净新增集中在触发器 / 版本晋级 / 审批策略 / 通知订阅 / 变量组 / 制品扫描 / PAT。决策挂钩见 [ui-10 决策记录](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-10-decision-records.md)。

**D.1 补记（不改上方 D.1 表历史行）**：Run 域取消桩在 D.1 表中缺登记，本轮补记——`POST /runs/:id/cancel`（console `src/api/run.ts:149-150`；hub 侧取消运行中流水线已落地，语义 = 停掉 Pending/Running/WaitingApproval 的 run）。审批决策（`run.ts:124`）与单任务重跑（`run.ts:112` redispatch）上表已列。**原型 补齐轮的 终止 / 审批 / 仅失败任务重跑 三个动作，实现版直接消费以上既有桩，无新后端依赖**。

---

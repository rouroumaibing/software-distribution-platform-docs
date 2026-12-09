# 「我发起的」身份归属设计（发起主体与展示名分离）

> **来源**：`plans/ASSIGNEE-ME-PENDING-APPROVAL-2026-12-09.md` §7 登记的同型风险；`console/features/ui-12-console-completion-design.md` §5.1 审批中心第三视图；`plans/PLANS.md` #38 指针。
> **权威关系**：行为规格以本文档为准；状态（未落地 / 已落地）只由 `plans/PLANS.md` #38 维护；身份主键语义以 `shared/ACCOUNT-PERMISSION-MODEL.md` §5.3 为准。
> **范围**：审批中心「我发起的」视图的身份归属 + 同根因的自审判定。运行视图「待我审批」与 Dashboard 三卡属 #36，不在本文改造范围；两文共用同一身份口径。

## 1. 问题诊断

| 层 | 内容 |
| --- | --- |
| 症状 | 审批中心「我发起的」永远为空——手动触发的运行一条都查不到。 |
| 当前代码事实 | `repository/approval.go:72` 用 `requested_by = ?` 匹配 token `sub`；`service/pipeline_run.go:681` 把 `RequestedBy` 写成 `run.TriggeredBy`；而 `components/TriggerRunDialog.vue:123-127` 触发时**不传 `triggeredBy`**，`handler/pipeline_run.go:50-55` 原样收下请求体，`service/pipeline_run.go:548` 原样落库 → 手动触发的 `requested_by = ''`。定时触发写的是 `cron:<name>`（`pipeline/service/trigger.go:284`），同样不等于任何 `sub`。 |
| 底层原因 | **把"给人看的文字"当成"身份主键"用**。`TriggeredBy` 是可空、可伪造、多来源的展示字段，从未承载过认证层身份；拿它去做身份判定，结果必然是空集。不是"用户名和 sub 没对齐"这种口径微调，而是身份事实从未产生。 |
| 归因修正 | 上一份文档 §7 表述为"用户名 vs sub 不同源"——偏轻。真实情况更严重：console 手动触发根本不写该字段，连用户名都没有。 |
| 同根因第二处 | `service/pipeline_run.go:825` 的自审判定 `pa.RequestedBy == approver` 用的是同一字段；因该值恒为空或来源串，**"禁止审批自己发起的运行"这条防线同样从未真正生效**。 |
| 目标 | 「我发起的」按认证层身份返回我触发的运行；身份由服务端写入、客户端无法伪造；自审判定按用户裁定改为角色豁免，不再依赖展示名。 |

## 2. 第一性原理与跨领域对照

### 2.1 三条公理

| # | 公理 | 违反的后果（本系统现状） |
| --- | --- | --- |
| 1 | **身份只能由认证层注入，不能由请求体声明** | 请求体字段可留空、可填任意值；手动触发恰好留空 → 身份缺失 |
| 2 | **身份与展示必须分列**：身份不可变且机读，展示可变且人读 | 一列两用；改名、改名前缀、来源串都会让身份判定漂移 |
| 3 | **自动触发必须有服务主体**（service principal），不能把触发器名塞进人名字段 | `cron:every-minute` 既不是人也不是身份，永远匹配不到用户 |

### 2.2 跨领域共识

| 领域 | 身份字段（可信层写入） | 展示字段（可变） | 谁注入身份 |
| --- | --- | --- | --- |
| OIDC / 本项目 RBAC | `sub` | `preferred_username` | IdP（§5.3 已钉死此口径） |
| Kubernetes 审计 | `user.username` / `user.uid` | 请求体、annotations | apiserver 认证层 |
| AWS CloudTrail | `userIdentity.arn` / `accountId` / `sessionContext` | `userAgent` / `sourceIPAddress` | 控制面 |
| GitHub Actions | `actor` / `triggering_actor` | commit author 名 | 平台运行时 |
| Git 提交 | GPG/SSH 签名者 | `author` 名字与邮箱 | 签名覆盖，名字本身不作身份 |
| Jira / Linear | `reporter` = 用户 ID | display name | 目录 join 渲染 |

共识落在一点：**身份在可信层产生并以稳定 ID 持久化，展示名是可空快照，两者不做同一列**。本设计与之一致，不发明新范式。

### 2.3 真源消解（已裁定，不重复提请）

| 真源 | 原文口径 | 采用结论 |
| --- | --- | --- |
| `shared/ACCOUNT-PERMISSION-MODEL.md` §5.3 | `subject_id` 用户主体必须写 Keycloak `sub`；本地 UUID / email / username 一律反例 | 「我」= `middleware.CurrentSubject(c)`，展示名只落展示列 |
| `ui-12` §5.1 | 审批中心第三视图「我发起的」，后端 `GET /approvals?view=initiated` | 入口与路由不动；只修谓词与写入链路 |
| `repository/approval.go:71-72` | `initiated` → `requested_by = ?` | 改为 `requested_by_sub = ?`；其余两视图谓词不动 |
| `handler/pipeline_run.go:347-351` | 审批决策时 `approver` 缺省取 `CurrentSubject` | 既有"服务端注入身份"先例，触发链路照此办理 |
| `middleware/user_context.go` | `CurrentSubject`（sub）与 `CurrentPreferredUsername`（审计展示）已分离 | 直接复用，不新建身份解析 |
| `permission/service/bootstrap.go` | 内置角色 `platform-admin` / `component-admin`（含 `component:manage`）/ `component-approver`（含 `approval:approve`） | 角色豁免复用现有 `BindingService.HasPermission` / `HasPlatformPermission`，不新建角色体系 |
| `notification/service.go:155` | 注释称「RequestedBy 是 token sub，可能带 issuer 后缀」 | 与代码事实不符，属过时注释；随本文改正为"展示名或来源串" |
| `plans/ASSIGNEE-ME-PENDING-APPROVAL-2026-12-09.md` §7 | 建议把 `TriggeredBy` 与 `RequestedBy` 拆成两列 | 采纳方向但更彻底：身份在**运行创建时**注入并向下继承，审批行只复制，不在审批侧单独补洞 |

## 3. 身份口径契约（关键裁定）

| 项 | 契约 | 理由 |
| --- | --- | --- |
| 「我」的定义 | `middleware.CurrentSubject(c)`（token `sub`；auth 关闭时为 `dev`） | §5.3 唯一身份键 |
| 身份写入方 | **只能由 hub handler / trigger service 从认证上下文注入**；请求体里的同名字段不接受客户端值 | 公理 1；客户端可伪造身份会扩大越权面 |
| 展示列 | `pipeline_runs.triggered_by`、`pipeline_approvals.requested_by` 保留原语义（展示名 / 来源串 / 空），不删不改名 | 运行列表「触发人」与通知文案依赖它；AutoMigrate 只加不删 |
| 身份列 | `pipeline_runs.triggered_by_sub`、`pipeline_approvals.requested_by_sub`，`size:128; not null; default:''` | 公理 2；旧行空串即"身份未知"，不猜 |
| 手动触发的展示名 | hub 从 `CurrentPreferredUsername` 写入展示列，console 无需改请求体 | 一处注入，两端受益；console 现状即正确 |
| 自动触发的服务主体 | 统一 `svc:<source>:<name>`（cron / webhook / event 三通道同构；如 `svc:cron:nightly`） | 公理 3；服务主体不对应任何用户，`initiated` 自然查不到，符合预期；带通道与名称便于审计追溯 |
| 空身份 | `requested_by_sub = ''` 的行对任何用户都不算"我发起的"；不回落展示名匹配 | 回落即重新引入公理 2 的缺陷 |
| 历史数据 | **不回填**：旧行从未记录身份，无法可靠还原 | 猜回填比空集更危险；旧行在「我发起的」不可见属已知边界 |
| 改名影响 | 用户改名后旧行展示名保持创建时快照；身份列不受影响 | 展示与身份分离的直接收益 |

## 4. 目标行为契约

### 4.1 数据模型（两列，AutoMigrate 加列）

| 表 | 新列 | 写入时机 |
| --- | --- | --- |
| `pipeline_runs` | `triggered_by_sub varchar(128) not null default ''` | `createRun` 落库时，取认证上下文身份 |
| `pipeline_approvals` | `requested_by_sub varchar(128) not null default ''` | `seedApprovals` 从所属 run 复制，不重新解析身份 |

> 不建用户表、不建身份映射表；hub 无 `users` 表（D3）的约束不变。

### 4.2 写入链路

| 步骤 | 契约 |
| --- | --- |
| 手动触发 | `handler.Trigger` 取 `CurrentSubject` + `CurrentPreferredUsername`，以**不暴露给客户端的内部字段**（`json:"-"`）传给 service；`createRun` 写 `triggered_by_sub` 与展示列 |
| 客户端传值 | 请求体中即使携带 `triggeredBy` / 伪造的 sub 字段，也只影响展示列或整体被忽略；身份列一律以服务端取值为准 |
| 定时 / webhook / event | `pipeline/service/trigger.go` 按其通道写服务主体到 `triggered_by_sub`，展示列沿用 `svc:...` 文案 |
| 审批行播种 | `seedApprovals` 把 `run.TriggeredBySub` 复制到 `pa.RequestedBySub`；展示列继续复制 `run.TriggeredBy` |
| 通知 | `notifySink` 的 `RequestedBy` 参数继续传展示列；修正 `notification/service.go` 的过时注释 |

### 4.3 查询契约

- `GET /approvals?view=initiated` → `WHERE requested_by_sub = <subject>`，`subject` 为空仍按现有行为报错（service 层 `ApprovalCenter` 已有守卫）。
- `view=pending` / `view=decided` 谓词不动；三视图共用 `limit` 默认值与上限。
- 前端 `CenterApproval` 类型增可选 `requestedBySub` 字段（仅用于展示兜底，不参与前端过滤）。

### 4.4 自审裁定（按用户拍板）

| 项 | 契约 |
| --- | --- |
| 豁免角色 | 平台管理员、组件管理员、组件审批人 **可以审批自己发起的运行** |
| 判定依据 | 一律改按 `requested_by_sub = approver`；不再用展示名 `RequestedBy` |
| 能力判定 | 复用 `BindingService.HasPermission(componentID, subject, groups, "component:manage")` / `HasPlatformPermission(...)`；平台管理员取内置 `platform-admin` 绑定。实施前按 `RequirePermission` 现有调用点核对签名，不凭印象发明 |
| **逻辑后果（必须知晓）** | `approval:approve` 本身是所有审批人的准入权限，而「组件审批人」角色正持有它——因此"组件审批人豁免"等价于**所有合法审批人均可自审**。拦截分支实际只对越权调用生效，而那类调用已被权限中间件挡住。 |
| 据此实现 | **移除 `service.Decide` 中的自审拦截**，改为审计留痕：`requested_by_sub == approver` 两列均已持久化，审计侧直接比对（派生判定，不新增 `selfApproved` 列）；决策发生时 hub 日志记录 self-approved 事件。不为一条永不触发的死规则保留代码 |
| 若本意不同 | 把豁免名单收缩为"平台管理员 + 组件管理员"（排除组件审批人）即可恢复对普通审批人的自审限制；只改一处常量，不改数据模型 |

### 4.5 console 与文案

- 「我发起的」表格继续显示 `requestedBy` 展示列；为空且 `requestedBySub` 非空时显示该 ID，两者皆空显示"系统触发"。
- 空态文案「你尚未发起过需审批的运行」保持不变；历史数据不可见时即为该空态，符合 §3 的历史数据裁定。
- `api/approval.ts` 的 `CenterApproval` 增可选字段；`parseAssignees` 等既有工具不动。

## 5. 实施改点清单

| 仓 | 文件 | 改动 | 验收 |
| --- | --- | --- | --- |
| hub | `internal/run/models/pipeline_run.go`、`pipeline_approval.go` | 各加一列 `*_sub`（`gorm` 标签与 §4.1 一致） | AutoMigrate dry-run：只加列、不改名不删列 |
| hub | `internal/run/handler/pipeline_run.go` | `Trigger` 从认证上下文注入内部身份字段；`Decide` 移除自审拦截、传豁免判定结果 | `go build` / `go vet` / `gofmt` |
| hub | `internal/run/service/pipeline_run.go` | `createRun` 写 `triggered_by_sub`；`seedApprovals` 复制为 `requested_by_sub`；`Decide` 改为自审留痕 | 单测：手动 / cron / 伪造请求体 / 历史空行 四例 |
| hub | `internal/run/repository/approval.go` | `initiated` 谓词改 `requested_by_sub = ?` | 三视图单测：`initiated` 只返回本人、另两视图不变 |
| hub | `internal/pipeline/service/trigger.go` | 三通道写服务主体 | 既有 `trigger_test.go` 增 `triggered_by_sub` 断言 |
| hub | `internal/notification/service.go` | 改正过时注释；文案继续用展示列 | 注释与代码一致 |
| console | `src/api/approval.ts` | `CenterApproval` 增可选 `requestedBySub` | `vue-tsc --noEmit` |
| console | `src/views/RunCenterShell.vue` | 发起人列空值兜底显示 | 审批中心冒烟断言 |
| docs | `console/features/ui-12-console-completion-design.md`、`CONSOLE-UI-prototype.html`、`features/ui-09-backend-deps-api-contract.md` | 写明「我发起的」按身份列过滤、自审按角色豁免；原型 NOTE 同步 | 三方契约冒烟 + 原型 `node --check` |

> 骨架仅示意。实施前按 `automation-task-execution` §8 核对现有调用点：内部字段形态、service 签名、角色判定方法名以 hub 真实代码为准，不凭印象发明。

## 6. 验证 gate

- **hub**：`go build ./...` + `go vet ./...` + `go test ./...` + `gofmt -l`（改动文件零输出）。
- **console**：`vue-tsc --noEmit` + `vite build` + 全量 12 套冒烟。
- **契约**：手动触发一条含审批任务的运行 → `GET /approvals?view=initiated` 能查到该 run；同一 run 对另一用户不可见；cron 触发的 run 对任何用户都不可见。
- **防伪造**：请求体携带任意身份字段时，落库的 `triggered_by_sub` 仍等于 token `sub`。
- **自审**：平台管理员 / 组件管理员 / 组件审批人各自审批自己发起的运行 → 放行且留痕；其他主体按 §4.4 的收缩分支判定。
- **不变量**：`view=pending` 与 `view=decided` 的结果集与改动前逐例一致；旧行不出现在 `initiated`。

## 7. 已知边界与不做

| 项 | 裁定 | 理由 |
| --- | --- | --- |
| 历史数据回填 | 不做 | 旧行从未记录身份，回填只能靠猜；空集是诚实结果 |
| 用户表 / 身份目录 | 不建 | hub D3 无用户表；展示名在触发时快照，不依赖目录 join |
| 运行视图「待我审批」 | 不在本文 | 属 #36，两文共用 `sub` 口径但入口不同 |
| `GET /notifications?assignee=me` | 留守 | per-user 权限解析未定；本文不依赖通知侧 |
| 展示名改名同步 | 不做 | 快照语义：历史记录反映触发当时显示名 |
| 自审拦截的存废 | 按 §4.4：移除拦截、保留审计留痕 | 用户裁定三类角色可自审；组件审批人豁免在权限模型下等价于全体审批人豁免 |
| 身份列命名 | `triggered_by_sub` / `requested_by_sub` | 与既有 `sub` 命名一致；不引入 `subjectId` 等易混写法 |

## 8. 变更历史

| 日期 | 变更 |
| --- | --- |
| 2026-12-09 | 首次成文：从"手动触发不写触发人"这一代码事实重诊断为"展示字段被当身份主键"；按三条公理与六个领域对照裁定身份列与展示列分离、服务端注入；「我发起的」谓词改按 `requested_by_sub`；按用户裁定三类角色豁免自审并指出其等价于全体审批人豁免；`plans/PLANS.md` #38 登记指针。 |
| 2026-12-09 | **已实施**：hub 两列落库（AutoMigrate 只加列）+ handler 认证层注入（`TriggeredByName` 优先、客户端直传值兜底）+ cron/webhook/event 服务主体统一 `svc:<source>:<name>`（对 §3 原逐通道写法的泛化）+ `initiated` 谓词改按身份快照 + 自审移除拦截改派生留痕（不新增 `selfApproved` 列）+ notification 过时注释改正；身份归属 5 例单测（json:"-" 防伪造 / sub+展示名落列 / 无注入兜底 / 审批行复制 / assignee 守卫）+ cron svc 主体断言。gate 全绿：hub build/vet/test 38 包/gofmt；console vue-tsc + vite build + 全量 12 套冒烟。PLANS #38 改「代码侧完成」。 |

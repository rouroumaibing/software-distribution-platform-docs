> **来源**：本文件是 [`CONSOLE-UI-DESIGN.md`](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/CONSOLE-UI-DESIGN.md) 的配套特性文档，承接 `前端设计补全计划（已完成并删除，内容并入本文）`（计划分析与落地）与 `四份前端 spec（已并入本文各节，计划文档已删除）`、`CONSOLE-FRONTEND-FIVES-STATES-2026-10-11.md`、`CONSOLE-DECISIONS-STEELMAN-2026-10-11.md`。
> **拆分说明**：前端设计补全计划（四期、15 个工作项）的**前端侧设计事实**集中落地于此，章节号沿用计划原编号（4.1–4.5 / 5.1–5.5 / 6.1–6.5 / 第四期 §4.1–4.5），外部可引用「ui-12 §4.1」等。
> **维护规则（双区制）**：正文各章节（§1–§7 及附 A–I）是**规格区**，只描述当前有效的设计，**就地改写**使其与现状一致——不新增并列的修订章节，不在正文保留被取代的旧表述。决策缘由与「从什么改成什么」记入 [ui-10-decision-records.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-10-decision-records.md)（档案区），本文件不自留变更历史。两条硬约束：**章节号一经分配永久不变**（章节号沿用计划原编号 4.1–4.5 / 5.1–5.5 / 6.1–6.5 / 第四期 §4.1–4.5，新增内容用新编号，废弃章节保留编号并标注去向）；**改写前先检索机器引用**（console 仓 `scripts/*.mjs` 会按文案与 `§N.x` 断言本目录文档）。状态判断以 [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md) 为准。
> **标记约定**：`【假设】` / `【待确认】` / `【后端依赖】` / 【原型未展开】。
> **权限事实源**：hub `internal/permission/models/role.go` §7 action 词表（Casbin 式 `resource:action`）：`component:component:read/update/delete/create/manage`、`pipeline:pipeline:read/trigger/create/update/delete`、`pipeline:approval:approve`、`config:config:read/update`、`artifact:artifact:read/download`、`page:overview/servicetree/settings:view`、`org:org:manage`、`iam:user:manage`；内置组件角色 `component-viewer/editor/approver/admin`。

---

## 0. 总览与 IA 约束

目标：在不改动现有信息架构（左栏 2 组 5 项、服务树独立页、运行中心三视图、组件详情 12 个扁平 Tab）前提下，分四期把 Console 从「主链路可用」推进到「可放心用于生产发布」。

| 期 | 主题 | 优先级 | 工作项 |
|---|---|---|---|
| 第一期 | 生产发布可控 | P0 | 4.1 配置版本历史与 diff；4.2 版本一等对象与指定版本回滚；4.3 流水线触发方式；4.4 高危操作变更原因；4.5 状态枚举修正 |
| 第二期 | 流程完整 | P1 | 5.1 审批配置与历史；5.2 通知订阅；5.3 变量与密钥；5.4 审计增强；5.5 实时日志与运行体验 |
| 第三期 | 治理与规模 | P2 | 6.1 服务树治理；6.2 全局制品库；6.3 平台运维视图；6.4 PAT 与 API 入口；6.5 外部客户分发（决策 #1：单独立项，本期不实现） |
| 第四期 | 通用体验层 | P1–P2 | §4.1 无权限态与按钮规则（即 `CONSOLE-FRONTEND-FIVES-STATES-2026-10-11.md`）；§4.2 分页检索全覆盖；§4.3 总览趋势与下钻；§4.4 未保存守卫；§4.5 i18n 与响应式 |

**IA 落点纪律**：所有新增入口严格落在现有页面 Tab / 子视图 / 弹窗，**不新增左栏项**（左栏 2 组 5 项，条目表见 [ui-03 §5.1](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-03-information-architecture.md)；事实源 `src/layout/MainLayout.vue:visibleGroups`）。新增能力若需新页面，必须过评审（沿用 §11 风险应对）。

**四件套**：每个工作项设计评审提交「交互稿 + 五态 + 权限矩阵 + 后端契约」，缺一不过审（计划 §12）。后端契约见 [ui-09 附 A](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-09-backend-deps-api-contract.md)；五态规范见 `CONSOLE-FRONTEND-FIVES-STATES-2026-10-11.md`。

---

## 第一期（P0）：生产发布可控

### §4.1 环境配置编辑、版本历史与 diff

- **模型**：组件配置 = **每环境一份 values 文档**，由三部分组成：组件级 chart 默认值（最新成功构建包的 `values.yaml`，所有环境共用）⊕ 环境显式覆盖（`overrides`）⊕ secret 引用（`secretRefs`，值在目标集群 Secret，不进 values）。部署消费 merged 文档；覆盖里删键 = 恢复默认，写 `null` = 显式移除子树。
- **入口**：组件详情「配置」Tab（不新增左栏项）。顶部环境选择器锁定当前环境；工具栏：筛选键路径 / 只看已覆盖·失效 / 导入 / 导出 / 版本历史 / 新增键 / 保存。
- **编辑形态——可编辑键表是单一真相源**：行集合 = chart 默认叶子 ∪ 覆盖叶子 ∪ secret 引用键（只按 merged 扁平化会静默隐藏 secret 键；只按 overrides 则看不到可覆盖的 chart 键）。列：键（按深度缩进）/ 默认值（chart，灰显）/ 类型（从默认值推断，可改：string · number · boolean · list · null）/ 覆盖值（空 = 用默认）/ 状态（已覆盖 · 新增 · 失效 · secret）/ 操作（清除覆盖 · 移除 secret 引用）。**类型列驱动保存转换**：number 默认的键输入 `"3"` 存为 `3`，string 默认的键输入 `"2.0"` 保持字符串（镜像 tag 不被 YAML 读成数字）。
- **导入 / 导出**：导入 = 解析 values YAML 后**填进键表的输入列**（同名键以导入为准），不直写后端，核对后保存才生效；导出 = 当前覆盖集的 YAML，每键行尾注释 chart 默认值，字符串值按 JSON 规则加引号保证往返类型不变。
- **版本历史**：右滑抽屉列版本（版本号/说明/操作人/时间，当前版标记）；单版详情按叶子平铺显示 merged 视图（secret 只显示引用）；选两版出**键级 diff**（新增/删除/修改）；旧版「载入到编辑器」= 取该版 `overrides` 填入键表并标记未保存，**不是服务端回滚**——用户核对后保存才追加新版本，历史只追加不改写。
- **去重语义**：保存的覆盖集 + secretRefs 与最新版语义相同时不追加版本（后端按解码后的文档比对，与存储层的 JSON 渲染形态无关）。
- **权限矩阵**：查看 `config:config:read`（viewer+）；保存 `config:config:update`（editor/admin）。无权限 → 列表 403 态 / 按钮禁用+tooltip `config:config:update`。
- **五态**：引用 `CONSOLE-FRONTEND-FIVES-STATES` §2（键表、版本抽屉列表、diff 视图覆盖五态）。特殊态：无环境 → 空态引导去「环境」页签创建；chart 尚未构建 → 键表仍可用（「新增键」/「导入」），默认值列在首次成功构建后出现；类型转换失败（number 列输入非数字）→ 字段校验拦截。
- **后端契约**（已落地，hub #74）：`GET/PUT /components/:id/env-configs/:envId`（生效视图 / 整文档替换覆盖集并追加版本）、`GET …/versions`（版本行）、`GET …/versions/:v`（钉住单版）、`GET …/diff?from&to`（键级 diff，含 `identical`）、`GET /components/:id/chart-values`（组件级 chart 默认值）。数据模型见 `shared/DATA-MODEL.md` §10.8 / §10.9。旧的 key 级 `/configs` 与 `config-versions` 端点已退役。
- **决策挂钩**：#2（版本组件共用 UI 层、分离数据层）；落地记录见 [ui-11 附 N-38](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-11-implementation-records.md)。

### §4.2 版本作为一等对象，支持指定版本回滚

- **入口**：组件详情「交付」下新增子视图「版本」（与流水线/运行/发布并列，不新增左栏项）。
- **关键交互**：版本列表（版本号/构建来源运行/制品/创建时间/各环境部署状态徽章）；版本详情（Release Notes 可编辑、关联制品与校验、关联运行、已部署环境矩阵、晋级历史）；版本对比（选两版对比制品/配置/说明）；晋级（详情内「晋级到下一环境」，staging→prod 串联，prod 晋级触发审批）；回滚（灰度弹窗选目标版本→填原因→确认，完成后状态置 `rolled_back` 非 `failed`）；版本矩阵升级为独立面板、单元格可点跳详情。
- **权限矩阵**：查看 `component:component:read`/`pipeline:pipeline:read`；晋级/回滚 `component:component:manage`（admin）；prod 晋级额外需 `pipeline:approval:approve`（走审批中心）；编辑 Release Notes `component:component:update`。
- **五态**：引用共享规范 §2（版本列表/详情环境矩阵/对比覆盖五态）。特殊态：环境部署状态徽章在数据未回流时用「未知/聚合兜底」占位并标注。
- **后端契约**：[ui-09 附 A 补充 N-36](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-09-backend-deps-api-contract.md) §4.2（pipeline **定义**版本 List/Compare/Rollback 已存在；"发布版本跨环境晋级/部署状态徽章/指定版本回滚" net-new，`packageversion` 仅部署常量矩阵）。
- **决策挂钩**：#7（新增 `rolled_back`）、#2。

### §4.3 流水线触发方式

- **入口**：流水线编辑器新增「触发器」Tab（与编排/变量/设置并列四 Tab）。
- **关键交互**：触发器列表（类型图标+名称+启停开关+最近触发，多触发器分别启停）；类型配置（手动/Git 事件/定时 cron+未来5次预览+非法即时校验/上游完成/Webhook 签名 URL 可轮换）；设置分区（并发策略排队/取消旧运行/拒绝新运行、最大并发、超时、重试）；运行列表「触发方式」列 + 详情触发上下文；触发器经 `POST/PUT/DELETE /pipelines/:id/triggers/:triggerId` 独立维护（`console/src/api/trigger.ts`），设置分区随 `PUT /pipelines/:id` 落库（`console/src/api/pipeline.ts`）——决策 #3 登记的整提交端点 `PUT /pipelines/:id/spec`（N-20）为未建的后端依赖，「四分区原子提交」为设计目标。
- **权限矩阵**：查看 `pipeline:pipeline:read`；增删改触发器/设置 `pipeline:pipeline:update`（editor/admin）；手动触发 `pipeline:pipeline:trigger`；Webhook 签名轮换 `pipeline:pipeline:update`。
- **五态**：引用共享规范 §2（触发器列表、运行列表触发方式列覆盖五态）。特殊态：cron 非法 → 字段级即时校验；Webhook 签名仅展示一次 + 轮换。
- **后端契约**：[ui-09 附 A 补充 N-36](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-09-backend-deps-api-contract.md) §4.3（触发器净新增；`TriggerRequest` 仅手动运行输入体）。
- **决策挂钩**：#3（整 DAG/spec 提交端点）。

### §4.4 高危操作统一确认与变更原因

- **入口**：横切组件 `HighRiskConfirmDialog`，被 4.2 晋级/回滚、配置保存/回滚、审批通过/驳回、凭据轮转统一调用。
- **关键交互**：显示影响范围（环境/组件/当前版本→目标版本）、必填原因、可选工单号；最高危操作要求输入对象名称二次确认；原因+工单号结构化写入审计（后端需扩 `reason`/`ticket`）。
- **权限矩阵**：生产晋级/回滚 `component:component:manage` + `pipeline:approval:approve`（prod）；生产配置 `config:config:update`；审批 `pipeline:approval:approve`；凭据轮转 `component:component:manage`。
- **五态**：本工作项无独立列表；宿主列表按共享规范覆盖五态。特殊态：未填原因 → 提交拦截；最高危未输对象名 → 二次确认拦截。
- **后端契约**：[ui-09 附 A 补充 N-36](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-09-backend-deps-api-contract.md) §4.4（`production_guard` 已存在 fail-closed 409；审计缺 `reason`/`ticket` 字段）。

### §4.5 状态枚举修正

- **入口**：状态词表集中修订（设计备注 + 徽章样式表），无新页面。
- **关键交互**：环境状态独立词表（未配置/已配置未验证/验证通过/验证失败）；发布状态独立词表（进行中/已暂停/成功/失败/**已回滚**）；两套徽章样式表分开维护；全站同一状态同一图标+文案。
- **权限矩阵**：纯前端词表修正，不引入新权限；读取沿用 `component:component:read`/`pipeline:pipeline:read`。
- **五态**：影响状态徽章（发布/环境），非新增列表；特殊态：状态词表集中管理，新增状态须同步 `StatusVocab` 与两套徽章表，杜绝 `paused` 混用复发。
- **后端契约**：[ui-09 附 A 补充 N-36](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-09-backend-deps-api-contract.md) §4.5（**重要更正**：`Environment.Status` 后端已是 4 值枚举，计划的"paused 混用"在后端模型层已不成立；真正缺口在 `RolloutPhase` 缺 `Failed`/`RolledBack` 终态）。
- **决策挂钩**：#7。

---

## 第二期（P1）：流程完整

### §5.1 审批配置与历史

- **入口**：运行中心下第三视图「审批」（待我审批/我发起的/已处理，已接后端 `GET /approvals?view=`；「待我审批」身份谓词见 `shared/features/approval-assignee-identity.md`，「我发起的」身份归属见 `shared/features/run-initiator-identity.md`）；流水线编辑器「人工审核阶段」审批人改从策略选；运行详情审批时间线。
- **关键交互**：审批策略配置（环境级默认 + 组件级覆盖，决策 #4）；通过规则（任一/全部/N 人）、超时 + 超时动作（提醒/升级/自动驳回）、转交委托；变更窗口（环境级禁发布时段 + 例外审批）。
- **权限矩阵**：查看审批中心 `pipeline:approval:approve`（approver）；配置策略 `org:org:manage`/`component:component:manage`（组件级覆盖，net-new `approval:configure` 或复用 manage）；通过/驳回/转交 `pipeline:approval:approve`。
- **五态**：引用共享规范 §2（审批中心三视图、策略列表、时间线覆盖五态）。特殊态：待我审批空 → 空态引导；超时自动驳回 → 时间线标记。
- **后端契约**：[ui-09 附 A 补充 N-36](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-09-backend-deps-api-contract.md) §5.1（`PipelineApproval` 三级作用域 + `Assignee` 字段 + 策略实体 + `assignee=me` 均已存在；仍缺变更窗口）。
- **决策挂钩**：#4。

### §5.2 通知订阅与通知中心

- **入口**：顶栏铃铛通知中心（已存在，扩展已读/未读/过滤/分页）；个人中心「通知设置」；组件详情订阅规则。
- **关键交互**：订阅规则（按事件类型选渠道：站内/邮件/Webhook；企业 IM 作适配器插件，决策 #5）；通知中心已读/未读/全部标记已读/按类型过滤/分页；告警静默（指定目标/组件静默时段 + 留痕）。
- **权限矩阵**：查看通知（自身）net-new `notification:read`；配置个人通知 `notification:configure`；配置组件订阅/静默 `component:component:manage`。
- **五态**：引用共享规范 §2（通知中心、订阅规则、渠道配置覆盖五态）。特殊态：未读计数 badge；静默生效中标记。
- **后端契约**：[ui-09 附 A 补充 N-36](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-09-backend-deps-api-contract.md) §5.2（`GET /notifications` + `POST /notifications/read-mark` 已存在；缺订阅规则/渠道适配/按类型过滤/静默）。
- **决策挂钩**：#5。

### §5.3 变量与密钥管理

- **入口**：组件详情「配置」Tab 扩展为「参数（YAML）/ 变量」两子分区；流水线编辑器「变量」Tab 声明运行时参数。
- **关键交互**：变量三类（普通变量/密钥只写不回显复用 `xxxSet:true`/共享变量组首批 Service 级，决策 #6）；作用域优先级可视化（运行时参数>环境变量>组件变量>变量组）；触发弹窗按声明渲染表单；日志脱敏规则声明。
- **权限矩阵**：查看 `config:config:read`；普通变量增删改 `config:config:update`；密钥创建/轮转 `component:component:manage`（沿用凭据库）；变量组（Service 级）`component:component:manage`；（Org 级延迟）`org:org:manage`。
- **五态**：引用共享规范 §2（变量/密钥列表仅引用名/变量组覆盖五态）。特殊态：密钥永不明文；日志脱敏。
- **后端契约**：[ui-09 附 A 补充 N-36](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-09-backend-deps-api-contract.md) §5.3（credentials 全 CRUD+AES-GCM+不回明文已存在；缺普通变量/变量组/运行时参数声明/脱敏规则）。
- **决策挂钩**：#6。

### §5.4 审计增强

- **入口**：审计页筛选+分页增强；组件详情「日志」Tab 子视图（组件管理员看本组件范围）。
- **关键交互**：筛选（时间/操作人/动作类型/对象/结果/原因关键词）；服务端分页；CSV 导出带筛选；审计详情抽屉（请求摘要/前后差异/来源 IP 与客户端）。
- **权限矩阵**：平台审计 `console:settings:view` + 平台角色；组件审计 `component:component:manage`（组件 admin）。
- **五态**：引用共享规范 §2（审计列表、组件审计子视图覆盖五态）。特殊态：10 万级数据服务端分页，筛选无结果 → 空态。
- **后端契约**：[ui-09 附 A 补充 N-36](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-09-backend-deps-api-contract.md) §5.4（`GET /audit-logs` 六维 filter+分页已存在；缺 `reason`/`ticket` 过滤（依赖 4.4）、组件级入口、前后差异）。

### §5.5 实时日志与运行体验

- **入口**：运行详情/日志页接入流式日志；运行列表批量操作；运行详情产物区。
- **关键交互**：SSE 流式日志（自动滚动/暂停/断线重连/"跳到末尾"）；运行中进度（当前阶段/已耗时）+ 列表周期性刷新；产物区（制品列表+下载 `artifact:artifact:download`）；批量终止/重跑（强确认+权限校验，逐对象返回）；失败运行「从失败点续跑」。
- **权限矩阵**：查看 `pipeline:pipeline:read`；终止 `pipeline:pipeline:update`；重跑/续跑 `pipeline:pipeline:trigger`；下载 `artifact:artifact:download`；批量按动作组合、逐项校验。
- **五态**：引用共享规范 §2（运行列表批量/产物区/实时日志区覆盖五态）。特殊态：日志断线重连属错误态子类；产物区无制品 → 空态。
- **后端契约**：`TaskRunLog` 持久化 + 查询已存在；运行 / 审批 / 日志三路 SSE 已落地（hub `internal/run/handler/run_stream.go`，console `utils/sse.ts` 解析）。

---

## 第三期（P2）：治理与规模

### §6.1 服务树治理

- **入口**：服务树节点详情/编辑表单（替换 toast 占位）；搜索增强（按标签/负责人/生命周期过滤）。
- **关键交互**：真实表单（负责人/描述/标签/生命周期 活跃/冻结/废弃）；组件依赖图 + 被谁依赖；废弃流程（禁新触发+保留历史+逐层清理校验）。
- **权限矩阵**：查看 `component:component:read`/`console:servicetree:view`；编辑 `component:component:update`；新建 `component:component:create`；删除/废弃 `component:component:delete`（高危确认）；Org 级 `org:org:manage`。
- **五态**：引用共享规范 §2（节点详情/依赖图/搜索结果覆盖五态）。特殊态：废弃节点横幅；环状依赖警告。
- **后端契约**：[ui-09 附 A 补充 N-36](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-09-backend-deps-api-contract.md) §6.1（org/component CRUD 基础在；缺 owner/tags/lifecycle/dependency 模型）。

### §6.2 全局制品库

- **入口**：服务树页第二视图（跨组件制品检索，不新增左栏项）。
- **关键交互**：按名称/版本/组件/时间/环境筛选；制品详情（校验和/签名状态/SBOM 摘要/漏洞扫描严重级别计数与明细/被哪些环境使用）；策略可视化（保留期/冷热层/即将过期/"被使用中的制品不可过期"）；不开放删除（仅展示 GC 状态）；按决策 #1 预留 nullable `tenant_id`/`external_ref`。
- **权限矩阵**：检索/查看 `artifact:artifact:read`；下载 `artifact:artifact:download`；删除不开放（隐藏入口）。
- **五态**：引用共享规范 §2（跨组件检索结果、制品详情覆盖五态）。特殊态：未扫描/扫描中占位；即将过期徽章。
- **后端契约**：[ui-09 附 A 补充 N-36](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-09-backend-deps-api-contract.md) §6.2（`Artifact` checksum/ExpiresAt/CleanupState 已存在；缺签名/SBOM/漏洞扫描/跨组件检索/被使用环境）。
- **决策挂钩**：#1。

### §6.3 平台运维视图

- **入口**：左栏「平台管理」组「平台设置」（`/admin/settings`）；接入管理页目标表。平台管理入口页（`/admin/dashboard`）仅作各管理页的导航入口，不聚合数据。
- **关键交互**：平台设置承载变更窗口（`GET/PUT /platform/settings/change-window`）与对象存储对接（客户自备 S3 兼容存储 MinIO / OBS / OSS / COS 模板预填 + 连接校验，`GET/PUT/POST /platform/settings/object-storage[/test]`）；接入管理目标表含「OS / 架构」只读事实列（执行体上报，不可配置）。对象存储行为规格见 `shared/features/object-storage-switch.md`。
- **权限矩阵**：查看 / 操作均平台级权限（`page:settings:view` / `org:org:manage`），非授权用户隐藏入口。
- **五态**：引用共享规范 §2（设置覆盖五态）。特殊态：存储连接失败错误态。
- **历史勘误（2026-12-25）**：本节原承诺「平台管理台展示 hub 健康（`GET /ops/health`）与配额用量（`GET /ops/quota`）」。经查 hub 的运行治理（`shared/features/run-governance.md` §1）是 pipeline 级并发策略，不按 target / org 限制运行次数；hub 侧 `/ops/quota` 只是对 `pipeline_runs` 的计数，没有配额上限、存储用量与超配额判定。两需求无消费场景，hub 端点已随 hub#103 删除。
- **后端契约**：hub `internal/platform`（handler / ops / window / objectstore）+ `internal/health` / `internal/metrics`；console `AdminSettingsView.vue` / `AdminObjectStorageSettings.vue`。

### §6.4 PAT 与 API 入口

- **入口**：个人中心「访问令牌」。
- **关键交互**：创建（范围/有效期，明文仅展示一次）；列表（掩码）/吊销（高危确认）；令牌创建/使用/吊销写审计；API 文档入口。
- **权限矩阵**：自身令牌管理复用 `iam:user:manage`（自身范围），任意登录用户可管理自身令牌——**权限上不净新增**（后端实体净新增）。
- **五态**：引用共享规范 §2（令牌列表覆盖五态）。特殊态：明文仅创建时展示；无令牌 → 空态引导。
- **后端契约**：[ui-09 附 A 补充 N-36](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-09-backend-deps-api-contract.md) §6.4（PAT 净新增；credentials 是组件级密钥非用户 PAT）。

### §6.5 外部客户分发（决策 #1：单独立项，本期不实现）

- **本期不交付**，仅在 6.2 制品 schema 预留 `tenant_id`/`external_ref`（决策 #1 保险）。预期需 net-new 租户/许可证动作（`tenant:manage`/`license:read`），待立项补。
- **权限矩阵**：本期无（模块未立项）。
- **后端契约**：不起草（决策 #1，见 [ui-10 决策记录](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-10-decision-records.md)）。

---

## 第四期（通用体验层，可并行）

> §4.1 无权限态与按钮规则 = `CONSOLE-FRONTEND-FIVES-STATES-2026-10-11.md`（已交付，含五态定义 + 无权限三策略 + 覆盖清单）。本文件不重复。

### §4.2 分页与检索全覆盖
- **交互**：统一分页组件（页码/页大小/总数/翻页）+ 检索栏（关键词 + 适用筛选），复用运行中心分页组件；契约 `page`/`pageSize`/`keyword`/`filters` → `{items,total,page,pageSize}`。
- **权限**：沿用各列表既有读取动作；无权限按共享规范三策略。
- **五态**：引用共享规范 §2（统一分页列表覆盖五态）。特殊态：筛选无结果 → 空态；大数据量仅渲染当前页，禁用"全选所有页"。

### §4.3 总览趋势与下钻
- **交互**：KPI 时间范围切换（7/30 天）+ 趋势图（成功率/耗时）；KPI/图表点击 → 运行中心带筛选下钻（如失败段 → `result=failed`+时间窗）。
- **权限**：读取 `console:overview:view`；下钻目标 `pipeline:pipeline:read`。
- **五态**：引用共享规范 §2（趋势图无数据 → 空态；加载超时 → 错误态重试）。特殊态：区间切换骨架；下钻空结果 → 运行中心空态。

### §4.4 未保存守卫
- **交互**：`UnsavedGuard` 路由守卫泛化到配置 YAML/环境表单/变量编辑；dirty 状态离开 → "有未保存更改，确认离开？"（保留/丢弃）；明确 dirty 白名单。
- **权限**：纯客户端，不引入权限。
- **五态**：不适用（交互安全层）。特殊态：守卫弹窗模态强确认，高亮"丢弃"为高危。

### §4.5 i18n 与响应式
- **交互**：文案抽离语言包（先中+英）**——未立项**；现行方案为 `src/constants/labels.ts` 枚举→中文映射入口（console#23）+ 模板中文硬编码，console 无 vue-i18n / 无 locales 目录；响应式断点 1280/1024/768（左栏收起/表格降列/卡片化）；键盘可达 + 焦点管理。
- **权限**：纯前端，不引入权限。
- **五态**：不适用（全局层）。特殊态：窄屏五态提示同样可读；语言切换不丢 dirty 状态（与 §4.4 协同）。

---

## 7. 落实清单与交叉引用

| 工作项 | 交互稿 | 权限矩阵 | 五态 | 后端契约 | 决策 |
|---|---|---|---|---|---|
| 4.1 | 本文件 §4.1 | 本文件 §4.1 | FIVES §2 | P0 契约 §4.1 | #2 |
| 4.2 | 本文件 §4.2 | 本文件 §4.2 | FIVES §2 | P0 契约 §4.2 | #2/#7 |
| 4.3 | 本文件 §4.3 | 本文件 §4.3 | FIVES §2 | P0 契约 §4.3 | #3 |
| 4.4 | 本文件 §4.4 | 本文件 §4.4 | （宿主列表） | P0 契约 §4.4 | — |
| 4.5 | 本文件 §4.5 | （无新权限） | （徽章） | P0 契约 §4.5 | #7 |
| 5.1 | 本文件 §5.1 | 本文件 §5.1 | FIVES §2 | P1 契约 §5.1 | #4 |
| 5.2 | 本文件 §5.2 | 本文件 §5.2 | FIVES §2 | P1 契约 §5.2 | #5 |
| 5.3 | 本文件 §5.3 | 本文件 §5.3 | FIVES §2 | P1 契约 §5.3 | #6 |
| 5.4 | 本文件 §5.4 | 本文件 §5.4 | FIVES §2 | P1 契约 §5.4 | — |
| 5.5 | 本文件 §5.5 | 本文件 §5.5 | FIVES §2 | P1 契约 §5.5 | — |
| 6.1 | 本文件 §6.1 | 本文件 §6.1 | FIVES §2 | P2 契约 §6.1 | — |
| 6.2 | 本文件 §6.2 | 本文件 §6.2 | FIVES §2 | P2 契约 §6.2 | #1 |
| 6.3 | 本文件 §6.3 | 本文件 §6.3 | FIVES §2 | P2 契约 §6.3 | — |
| 6.4 | 本文件 §6.4 | 本文件 §6.4 | FIVES §2 | P2 契约 §6.4 | — |
| 6.5 | （不实现） | （无） | （无） | （不起草） | #1 |
| 第四期 §4.1 | FIVES 规范 | FIVES 规范 | FIVES 规范 | N/A | — |
| 第四期 §4.2–4.5 | 本文件 §4.2–4.5 | 本文件 §4.2–4.5 | FIVES §2 | N/A | — |

> 详版四件套（含组件清单、字段级契约、错误响应）见本文各节与 [ui-10 决策记录](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-10-decision-records.md)；后端端点 / 实体 / 字段级契约以 [ui-09 附 A 及补充](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-09-backend-deps-api-contract.md)为准。

---

## 附 A · 原型落点对账（集成轮，以原型为准）

> 补全内容已按评审意见**分布集成进 [`CONSOLE-UI-prototype.html`](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/CONSOLE-UI-prototype.html) 原有页面**（每个工作项落在既有页面，不新增独立原型）。下表为原型**实际落点**与上文各节「设计入口」的对照；有差异处以原型渲染结果为准（事实源声明），上文入口描述保留作设计初衷记录。6.5（决策 #1 不实现）与第四期 §4.2–4.5 属设计稿层面，未做原型页。

| 工作项 | 设计入口（上文） | 原型实际落点 | 差异说明 |
|---|---|---|---|
| 4.1 | 配置 Tab 工具栏「历史」 | 配置 Tab 工具栏「⟳ 版本历史」按钮 → 整环境快照抽屉（快照 + diff + 回滚） | 一致 |
| 4.2 | 交付下子视图「版本」 | 版本一等对象承载于 4.1 抽屉内（版本列表 / 回滚），未单开交付子视图 | 入口收敛进 4.1 抽屉，避免交付 Tab 再膨胀 |
| 4.3 | 编辑器「触发器」Tab（四 Tab 并列） | 编辑器工具栏「⚙ 触发器」按钮 → 弹窗（手动 / Cron / Webhook / 事件 + 并发 / 签名） | Tab 改工具栏弹窗，避免编辑器 Tab 膨胀 |
| 4.4 | 横切 `HighRiskConfirmDialog` | 灰度控制弹窗内联：晋级 / 回滚必填原因（写入审计），回滚落 `rolled_back` 终态 | 首批仅灰度场景内联，复用场景增多后再抽横切组件 |
| 4.5 | 状态词表集中修订 | `PH` 词表扩 `rolled_back` / `verified` / `configuring` + 发布视图示例行 r4 | 一致 |
| 5.1 | 运行中心第三视图「审批」 | `RUN_VIEWS` 第三视图「审批」（真实数据源 `GET /approvals?view=pending\|initiated\|decided`；「待我审批」谓词 = `assigneePendingClause` 与运行视图共用，`initiated` 按 `requested_by_sub` 身份快照过滤——两份设计文档 #36/#38 已落地） | 一致 |
| 5.2 | 顶栏铃铛 + 个人中心通知设置 | 顶栏铃铛下拉 →「查看全部通知 →」通知中心全页（未读 / 已读 + 条目直达）；个人中心「通知设置」未落 | 部分落地 |
| 5.3 | 配置 Tab 扩「参数 / 变量」两子分区 | 组件详情独立「变量与密钥」Tab（第 8 主 Tab；密钥掩码不回明文） | 子分区改独立主 Tab |
| 5.4 | 审计筛选 + 分页增强 | 用户与权限页审计区分类段控件（审批 / 运行 / 凭据 / 目标 / 权限）；分页未加 | 部分落地 |
| 5.5 | 运行详情 / 日志流式接入 | 日志 Tab「● 实时流」徽章 + SSE 实时流（断线轮询兜底） | 一致 |
| 6.1 | 节点详情 / 编辑表单 | 服务树节点详情治理属性卡片（只读展示） | 只读先行，编辑表单待后端治理字段（ui-09 附 A） |
| 6.2 | 服务树页第二视图 | 组件制品 Tab →「查看全局制品库 →」独立页（sha256 / 签名 / SBOM / 扫描） | 入口改经制品 Tab，独立页贴合「库」语义 |
| 6.3 | 平台运维视图 | 平台设置（变更窗口 / 对象存储）；平台管理入口页仅导航 | 一致（2026-12-25 勘误：健康 / 配额已删，见 §6.3） |
| 6.4 | 个人中心「访问令牌」 | 右上用户菜单「个人访问令牌」→ PAT 页（创建明文一次展示 / 吊销） | 一致 |

---

---

## 服务树页形态

服务树页（`/service-tree`）的形态为 **一棵树 + 页内搜索框**：不设「树 / 制品库」视图切换，不设组织下拉（按树过滤）；树本身列出全部组织，点选组织节点即切换「当前组织」，「＋ 添加服务」作用于该组织。搜索框走服务端搜索（输入即查 `GET /search`，不需要展开树）。

制品检索不作为服务树页的第二视图：组件级制品经组件详情「制品」Tab 查看，跨组件制品检索的入口为组件制品 Tab 的「查看全局制品库 →」独立页（独立页未落地，见附 A N-29）。事实源 `src/views/ServiceTreeView.vue`；`scripts/service-tree-smoke.mjs` 有防回归断言。


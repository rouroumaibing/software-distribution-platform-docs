> **来源**：[CONSOLE-UI-DESIGN.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/CONSOLE-UI-DESIGN.md) · §7 页面布局
> **拆分说明**：原文 1686 行按章节拆分归档至 `console/features/`，**章节号与原文一致**，外部引用「CONSOLE-UI-DESIGN §N.x」仍有效（章节→文件映射见原文档 §0.4）。
> **维护规则（双区制）**：正文各章节是**规格区**，只描述当前有效的设计，**就地改写**使其与现状一致——不新增「R1 / 修订」并列章节，不在正文保留被取代的旧表述。决策缘由与「从什么改成什么」记入 [ui-10-decision-records.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-10-decision-records.md) 与主文档变更历史，**那是档案区，只追加**。两条硬约束：**章节号一经分配永久不变**（新增内容用新编号，废弃章节保留编号并标注去向）；**改写前先检索机器引用**（console 仓 `scripts/*.mjs` 会按文案与 `§N.x` 断言本目录文档）。状态判断一律以 [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md) 为准。

---

## 7. 页面布局

### 7.1 全局骨架（重设计）

```
┌───────────────┬────────────────────────────────────────────────┐
│ 左栏 268px     │ 顶栏 56px：面包屑  🔍搜索(⌘K) ◐主题 灰阶 ⓘ备注 👤│
│ (折叠→64px)    ├────────────────────────────────────────────────┤
│ 品牌+折叠      │  主内容区（全宽，永不被树挤压）                  │
│ 总览           │  padding 24 · 背景 bg · max-width 1280          │
│ 服务树         │                                                 │
│ 运行中心       │                                                 │
│ ── 平台管理(2) │                                                 │
│ ── 用户与权限   │                                                 │
│ ── 接入管理    │                                                 │
└───────────────┴────────────────────────────────────────────────┘
```

- 左栏背景随主题：light 用 `surface`（**非海军蓝**）；dark 用更深 surface。选中项 = 圆角块 + `accent-soft` 底 + `accent` 字（不用 3px 竖条）。
- **左栏无树、无"最近访问"**：资源树只在 `/service-tree` 页内出现（见 7.5）；跳转靠顶栏 ⌘K。
- 主区三项（总览/服务树/运行中心）**不挂分组标签**；仅「平台管理」有标签（见 §5.1 v4.1 调整）。
- 泛化约束：左栏宽度**恒定**（268/64），不随内容伸缩；条目数**恒 5**（见 S5）。
- **面包屑只有顶栏一条**（原型 `#crumb`，`renderCrumb()`），中间层可点；内容区不重复。段位规则：
  | 页面 | 面包屑 |
  | --- | --- |
  | 总览 / 服务树 / 运行中心（运行视图） | `SDP / 总览`｜`SDP / 服务树`｜`SDP / 运行中心` |
  | 运行中心（发布视图） | `SDP / 运行中心 / 发布`（第二段与 `RUN_VIEWS` 同源） |
  | 组件详情 | `SDP / 服务树 / <组件名 · uuid>`（`服务树` 可点） |
  | 编排页 | `SDP / <组件名> / 交付 / <流水线名>` |
  | 平台管理 | `SDP / 平台管理 / 用户与权限｜接入管理` |

### 7.2 总览指挥中心（重写）

```
你好，张三 👋                         [+ 新建组件] [▶ 触发运行]
⚠ 1 个目标离线（kind-e2e-02），Runner 重连后将自动重放 Pending 任务。
┌ 待办 ─────────────────────────────────────────────┐
│ ⏳ 待我审批 3   ✕ 失败运行 2   ⏸ 暂停的灰度 1       │  ← 可点击的行动卡
┐ 运行态势 ────────────────────── 目标健康 → ────────┐
│ 今日运行 42 │ 成功率 93% │ 运行中 4 │ 在线目标 3/4*│  ← *可点直达接入管理页
┌ 最近运行 ──────────────────── 查看全部 42 条 → ────┐
│ 流水线 | 流水线ID | 组件 | 触发人 | 状态 | 耗时 | 开始时间 │  ← 3 条速览
```

- 待办卡是**行动导向**（数量 + CTA），且**点击即落到对应视图+筛选**（筛选真实生效）：`待我审批 3` → 运行视图 / 待我审批；`失败运行 2` → 运行视图 / 失败；`暂停的灰度 1` → **发布视图**（发布归运行中心发布视图，无独立 `/releases` 页）。
- 「最近运行」只放 **3 条速览 + 出口**，完整列表归运行中心（避免与运行中心同表重复，见 §8.4）。
- **目标离线提示条（warnbox）** 只讲行动（离线→自动重放），数字口径归 KPI（§8.4）。
- KPI 与最近运行**要求全局聚合**——见 附 A。

### 7.3 组件详情（7 主 Tab）

头部（名称 + `git@…/<comp>.git` + 语言/分支 + **uuid**）→ `[编辑] [▶ 触发] [⋯ 删除]` → 主 Tab 一行 7 个 → 子 Tab pill（仅「交付」）→ 内容。

- **概览 Tab** = KPI 卡（最近一次运行 / 活跃环境 / 成员 / 待处理，数据取 `GET /api/component/:uuid`）。**不设"快速入口"按钮组**——那与主 Tab 重复（§8.4）。
- **交付 · 流水线** = 流水线列表（列：名称 / 类型 / 版本 / 最近运行 / 操作 `运行 · 编辑 · 删除`）+ 右上 `＋ 新建流水线`。**这是流水线列表的唯一归属地**（v4.4）。
- **交付 · 运行** = 该组件运行记录（列：流水线 / 流水线ID / 状态 / 开始时间；原型取前 3 条）。
- **交付 · 发布** = 该组件发布记录（列：环境 / 灰度步骤 / 健康度 / 状态）。
- **配置** = 左环境树（分组 → 环境）+ 右 `values.yaml`（查看 / 编辑 / 导入 / 导出）。
- **环境** = 环境与分组管理：分组可折叠、hover `＋` 新建环境（走**两步向导**）；**分组的删除入口只在"分组为空"时出现**（非空分组不给删除入口，避免误删）；环境删除走右侧详情面板。右侧面板即**对接配置**（基本信息 / 接入方式三选一 / 按接入方式分流的凭据区 / 逐项连接测试），完整规格见 **§7.12**。
- 面包屑只有顶栏一条；内容区不重复（§8.4）。
- **制品 / 权限 / 日志** 三个 Tab 均已展开（原型同步设计）：制品库（筛选 + 表格 + 行内操作，§7.10）、组件级权限（`component_role_bindings`，§7.9）、运行日志聚合（§7.11）。权限的 UX 规格见 §7.9。

### 7.4 流水线 CRUD 页面

- **列表（组件交付→流水线）**：列 = 名称 / 类型 / 版本 / 最近运行 / 操作（运行 · 编辑 · 删除）；右上 `＋ 新建流水线`。
- **跨组件视角**：v4.4 裁决：**无**独立/视图化的跨组件流水线列表；跨组件巡视只保留运行与发布两个切面。
- **编辑器**：沿用阶段组横向流；顶部工具条 `[保存] [▶ 触发] [🗑 删除流水线]`，阶段头有 `executionMode` 开关与 `[+ 子任务]`，任务卡 hover 出 `[编辑] [删除]`。
- **子任务的"产品语言"（拍板，原型已实现）**：编辑器**不露 `Build` / `Release` / `Approval` 原词**，只显示「构建 / 运行任务」「发布任务」「人工审核阶段」三种描述；三者由配置**派生**（填了发布目标 → `Release`，填了审批人 → `Approval`，否则 `Build`），`type` 仅作为请求体序列化产物进入 hub 供 runner 派发。**不引入模版目录**。
- **请求体预览**：保存时弹出 JSON / YAML 双视图，标注 `PUT /pipelines/:id`（更新）或 `POST /pipelines`（新建），字段映射见附 D。
- **删除确认弹窗**：标题「删除流水线 <名>？」，**强确认（输入名称）**；提交 `DELETE` 后由**后端判定**——`409 + {reasons}` 时渲染"无法删除"弹窗（reasons 来自后端，含进行中 / 待审批运行等逐条清单），成功则 toast + 列表移除（并提示"历史运行日志保留"）。**前端不预先计算影响面**，契约与服务树删除一致（附 C / N-15）。

> **落地状态**：本节 5 条已全部落地，实现清单 / 显式差异 / 门禁见 **附 H**。

### 7.5 服务树页与全局搜索

```
┌ 服务树 ──────────────────── [+ 新建 Service] [+ 新建组件] ┐
│ ┌ 左卡（290px）───────┬ 右卡 ─────────────────────────┐ │
│ │ 🔍 搜索(服务端)      │  [进入组件详情][编辑]          │ │
│ │ ─────────────────── │  ── 节点信息 ──                │ │
│ │ ▾ platform-eng      │  路径   platform-eng/svc-a/... │ │
│ │   ▾ svc-a           │  仓库   git@…/comp-web.git     │ │
│ │     • comp-web      │  语言   Go · main              │ │
│ │   ▸ svc-b  3 项·点开 │  流水线 2 条                    │ │
│ │ ─────────────────── │                                │ │
│ │ ⚡ 懒加载 · 虚拟滚动  │                                │ │
│ └─────────────────────┴────────────────────────────────┘ │
└───────────────────────────────────────────────────────────┘
```

- 树面板**自身滚动**，页面不随树变长；懒加载提示挂在未展开节点右侧。
- 右卡只放**节点自身信息**；同级节点已在左卡树中可见，不重复列表（§8.4）。
- 全局搜索浮层：`⌘K` → 输入 → 结果（类型 + 名称 + 路径）→ Enter 打开。

### 7.6 运行中心（两视图，v4 新增、v4.4 收敛，取代原「全局流水线页 / 全局发布页」）

```
┌ 运行中心 ──────────────────────────────────────────────┐
│ 跨组件巡视 · 运行 / 发布                                 │
│ [运行][发布]   [视图内状态筛选]              共 N 条     │
│ ┌──────────────────────────────────────────────────┐  │
│ │ 运行   → 流水线 | 流水线ID | 组件 | 触发人 | 状态 | 耗时 | 开始时间 │
│ │ 发布   → 组件 | 环境 | 灰度步骤 | 健康度 | 状态 | 控制→ │
│ └──────────────────────────────────────────────────┘  │
└────────────────────────────────────────────────────────┘
```

- **为什么只有一个入口**：运行与发布是"跨组件的同一批数据的不同切面"，各自独立成菜单会让左栏出现同类项膨胀。合并后主区只剩 3 项（总览/服务树/运行中心），且新增切面（如"制品"）不需要再动导航。
- **URL 形态（N-13 已裁决，见附 B）**：`/runs?view=runs|releases`（+ `&phase=` / `&page=`）。视图是**同一页的状态**，不是子页面 —— 因此不进路径层级；切换视图用 `replace`（返回键一次退出运行中心）。
- **视图内筛选真实生效**，且取值只能落在真正存在的枚举里（原型 `RUN_FILTERS`，已逐项核对）：

  | 视图 | 筛选项 | 过滤位置 |
  | --- | --- | --- |
  | 运行 | 全部 / 运行中 `Running` / 失败 `Failed` / **待我审批** `WaitingApproval` | 下推 `GET /runs?phase=`；`WaitingApproval` 时自动下推 `assignee=me`（N-2 已落地），**服务端过滤** |
  | 发布 | 全部 / 进行中 `running` / **已暂停** `paused` / 成功 `succeeded` | 下推 `GET /releases?scope=global&state=`，**服务端过滤 + 分页** |

  > **发布视图已接真实数据源**：`GET /releases?scope=global&state=` 返回 `RolloutRun` 灰度实体（`workloadRef` / `RolloutPhase` / `currentWeight` / `currentStepIndex`），hub `mapReleaseState` 把 `all/running/paused/succeeded` 映射为 RolloutPhase；`paused` 已在实现版渲染为一等筛选。原「扫描 `GET /runs` + 按 `kind=release` 前端聚合」的过渡方案已废弃（附 A N-3）。
  > 📐 **两套枚举不可混**：运行视图筛选用 `PipelineRunPhase` 真实枚举值（`Running` / `Failed` / `WaitingApproval`），发布视图用 release state 语义键（`running` / `paused` / `succeeded`）。两套枚举共用 URL 的 `phase` 槽、靠 `view` 区分，切视图时重置；`isValidRunFilter` 按 view 校验。
  > ⚠️ **发布视图不渲染 createdAfter / componentId / triggeredBy**：`/releases` 端点不支持这三个参数，深链携带时在 `canonicalRunQuery` 里丢弃，避免"点了没反应"的死控件。
  > ⚠️ **两处不对称（待拍板，非缺陷）**：运行视图无「成功」、发布视图无「失败」/「待审批」，系原型现行形态（`全部` 已覆盖）。若要放开成状态全集，改 `RUN_VIEWS` 一处即可（纯前端、可逆）；非法值由 `pnpm test:runcenter`「筛选值只落在各视图真实枚举内」断言兜住。

  > **「待我审批」的命名与身份语义**：筛选标签用「待我审批」（原型），状态徽章用「待审批」（原型 `PH.waiting`）。二者指同一 `WaitingApproval` 状态；**N-2 已落地**——`phase=WaitingApproval` 时运行视图自动下推 `assignee=me`（身份谓词与审批中心 `ListCenter("pending")` 共用，空指派 = 任意审批人），"待我"已名符其实；URL 契约不变（身份由登录态解析，不进 URL）——见附 A N-2 与 `shared/features/approval-assignee-identity.md`。
- 面包屑体现到视图级：`SDP / 运行中心 / 发布`（第二段与 `RUN_VIEWS` 常量同源，附 B 硬约束 ②）；左栏点「运行中心」= 回到**默认"运行"视图、筛选重置**（菜单点击语义 = 回默认态）。
- **运行视图以「流水线名称」为主标识 + 附「流水线ID(uuid)」**（v4.4）：名称是链接（`data-act="open-pl-runs"`），点开看该流水线的运行历史；ID 以 mono 字体并排展示，供精确定位。

### 7.7 发布 / 灰度

- 发布视图行 → `控制 →` 进入灰度控制：步骤器（10%→50%→100%）+ 健康指标 3 卡 + 控制按钮（暂停/晋升/回滚）+ 规则说明。
- 环境状态在环境树中以状态点表达：`succeeded` 绿 / `paused` 黄 / `unknown` 灰（原型 `.dot.*`）。

### 7.8 其余列表页

权限 = 「筛选栏 + 表格 + 分页 + 行内操作」标准布局；**环境不是列表页** = 左侧环境树 + 右侧**对接配置面板**（见 §7.12）；制品库为**版本包清单**（6 列 + 行内下载 / 删除，无筛选栏，见 §7.10）。

### 7.9 权限与审批 UX（对应 [hub 数据模型 §7](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DATA-MODEL.md)）

> 授权分层与后端表设计见 [hub 数据模型](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DATA-MODEL.md) §7：**Keycloak 管身份、k8s 管 runner 部署边界、hub 内两层 RBAC + 审批表**。前端只消费 hub 鉴权结果。钢人论证结论：组件级权限以"管理员/组映射为主" → 不引入 Keycloak UMA；默认审批人 = 组件 owner/管理员。

**授权分层（前端视角）**

| 层 | 前端表现 | 数据来源 |
| --- | --- | --- |
| 平台级 | 顶部导航/页面按 `platform_role` 显隐；设置页仅管理员可见 | hub `platform_role_bindings`（KC 组映射） |
| 组件级 | 组件详情「权限 (permissions)」Tab；按 `component_role` 控制按钮 | hub `component_role_bindings` |
| 审批 | 运行监控 Approval 节点展开审批卡（§7.6） | hub `pipeline_approvals` |

**平台级权限页（页面 × 增删改查颗粒度全面分析）**

平台管理员在「用户与权限」管理 `keycloak_group → platform_role` 映射。各页面颗粒度：

| 页面 / 资源 | 查看 | 新增 | 修改 | 删除 | 备注 |
| --- | --- | --- | --- | --- | --- |
| 总览 Dashboard | ✅ 登录用户 | — | — | — | 只读聚合 |
| 服务树 | ✅ | 🔒 `org:org:manage` | 🔒 `org:org:manage` | 🔒 `org:org:manage` | 组织/目录管理归平台管理员 |
| 组件（列表/详情） | ✅ 平台级 view | 🔒 `component:component:create`（全局） | 组件级 `component:component:update` | 组件级 `component:component:delete` | 单组件 CRUD 走组件级角色 |
| 流水线（编排/触发） | 组件级 `pipeline:pipeline:read` | 组件级 `pipeline:pipeline:create` | 组件级 `pipeline:pipeline:update/delete` | 组件级 `pipeline:pipeline:delete` | 触发 = `pipeline:pipeline:trigger` |
| 配置 config | 组件级 `config:config:read` | — | 组件级 `config:config:update` | — | 仅修改 |
| 环境 | 组件级 `config:config:read` | 组件级 `config:config:update` | 组件级 `config:config:update` | 组件级 `config:config:update` | 环境与分组同属"接入准备" |
| 运行监控 / 日志 | 组件级 `pipeline:pipeline:read` | — | — | — | 随流水线权限 |
| 发布 / 灰度 | 组件级 `pipeline:pipeline:read` | — | 🔒 `release:manage`（建议 editor/approver） | — | 灰度控制收紧 |
| 制品库 | 组件级 `artifact:artifact:read` | — | — | 🔒 `artifact:delete`（管理员） | 下载 = read |
| 用户与权限 / 接入管理（平台） | 🔒 `iam:user:manage`/`org:org:manage` | 🔒 | 🔒 | 🔒 | 仅平台管理员 |

> 🔒 = 需对应角色；未持有则按钮隐藏 + 路由守卫拦截（见错误态）。

**组件级「权限 (permissions)」Tab**

组件详情的「权限」Tab 管理 `component_role_bindings`（已展开，§5.4 / §7.3）：

| 操作 | UI | 权限要求 |
| --- | --- | --- |
| 查看成员列表 | 表格（类型/主体/角色/来源） | `component:component:read` |
| 添加成员/组 | 抽屉：选主体类型（`user`/`group`）+ 主体标识 + 选角色 | `component:component:update` |
| 修改成员角色 | 行内下拉 | `component:component:update` |
| 移除成员 | 行内删除（确认） | `component:component:update` |

- 四种组件角色（hub `component_roles` 预置，[hub 数据模型 §7.3](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DATA-MODEL.md)）：`component-viewer`（只读）/ `component-editor`（读写+触发+配置）/ `component-approver`（+`pipeline:approval:approve`）/ `component-admin`（全部组件动作 + `component:component:manage`）。
- 主体支持 **user 或 group**（`subject_type`/`subject_id`）：组名当前由用户在 console 手填（hub 暂未暴露 Keycloak 组目录，待补 `/groups` 接口）；角色选择器枚举来自 hub `GET /component-roles`（P3c 新增）。
- **默认成员（创建组件时自动生成，满足"默认审批人=owner/admin"）**：组件 owner（user 或 group）**自动绑 `component-admin`**（P3b，含 `pipeline:approval:approve` + 全量管理动作，非致命失败）；因此 owner 天然是默认审批人（[hub 数据模型 §7.4](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DATA-MODEL.md)）。
- V1 旧绑定行（`userId`/`roleId`）在界面回显兼容，新建/修改一律走 §7 字段。
- 权限实时生效；无权限按钮在界面禁用/隐藏，而非仅报错。

**审批卡 UX（对应 审批分支 §6.2）**

运行监控中 Approval 子任务 `phase==WaitingApproval` 时展开审批卡：

- **审批人显示**：编排指定 approver → 显示「指定：X」；否则显示「默认：组件 owner / 管理员」（取自组件所有权）。
- **操作区**：`批准` / `拒绝` + 意见输入框（必填，见 §8.3）。
- **通过**：提交 → 后端写 `Approved` → runner 解除挂起 → 流程继续（§6.2）。
- **拒绝**：提交 → 后端写 `Rejected` → 运行终止并标 `Failed`（§6.2 审批拒绝分支）。
- **防自审**：当前用户是申请人（或在申请人组内）→ UI 提示并禁用按钮，需另一名 approver 处理（参考 GitHub Environments / GitLab Protected Environments 的 prevent self-review）。
- **审计留痕**：卡下方展示历史决策（谁/何时/意见），数据来自 `pipeline_approvals`。

**权限不足错误态（接入 §8.2）**

- **路由守卫**：未持 `platform_role` → 重定向或显示 §8.2 错误态「无权限访问该页面，请联系管理员」+ 申请入口。
- **按钮级**：无 `component:component:update` 等 → 按钮禁用 + hover「需要 X 权限」，不依赖点击后才报错。
- **API 403**：偶发越权 → §8.2 错误态「操作被拒绝（403），请申请组件 X 的 Y 角色」。

**开源参考**：平台/组件两层 RBAC ← ArgoCD；默认审批人=owner ← Backstage ownership；选谁审/通过拒绝/防自审 ← GitHub Environments / GitLab Protected Environments / Spinnaker Manual Judgment。

### 7.10 制品库（Artifacts，组件级）

组件详情「制品」Tab = **版本包清单**，作用域主键 = 组件 uuid（`GET /components/:componentId/artifacts`）。本页只展示**流水线构建 / 发布产物**，不是上传入口；支持行内**下载 / 删除**。

- **列（共 6 列，实现 `ArtifactsTab.vue` 实测）**：
  - **版本**：mono 加粗（`version`）。
  - **类型**：chip 徽章（`artifactType`：image / binary / archive / generic）。
  - **大小**：人类可读体积（`sizeBytes`，B/KB/MB）。
  - **Commit**：mono 短哈希（`commitSha` 前 7 位，无则 `—`）。
  - **创建时间**：本地时间（`createdAt`）。
  - **操作**：`下载`（统一入口 `GET /artifacts/:id/download` **跟随响应**：对象存储后端 `302` 到短时效预签名 URL——大文件流量不经 hub；文件系统后端 hub 流式回传二进制。对象存储凭据只出现在 XHR 请求内、浏览器直接打开链接拿不到鉴权头，故前端以 blob 接收后触发本地保存，失败 toast）· `删除`（`DELETE /artifacts/:id`，成功 toast + 行移除）。
- **状态**：加载中 / 空态（"该组件下暂无制品"）/ 列表；**错误态未实现**（拉取失败无重试 UI，§8.3 的设计尚未落到本页）。
- **归档与备份（本页顶部信息条，参考实现）**：
  - **存储**：默认**文件系统后端**（部署即挂载 PVC，开箱即用）；可在**平台设置**切换到**客户自备** S3 兼容对象存储（平台不分发对象存储产品，AK/SK 服务端加密保存、读取不回显；见 `shared/features/object-storage-switch.md`）。示意环境：MinIO（3 副本 · 跨 AZ 同步），bucket `sdp-artifacts`，对外域名 `artifacts.sdp.local`；并镜像至 NFS 归档盘 `/data/artifacts/{org}/{component}/{version}/`（断网可取用）。
  - **目录布局**：`sdp-artifacts/{org}/{service_tree_path}/{component}/{run_id}/{artifact_name}`（以 run 为单位归集，便于复现某次构建）。
  - **备份周期**：每日 02:00 增量快照 + 每周日 03:00 全量快照；保留策略为**热层（可下载）90 天 → 转冷归档 1 年（合规留痕）→ GC 报告 + 人工确认后清理**。
  - **过期**：`expires_at` **已生效**（B-16 收口）—— hub 保留期 GC（`ARTIFACT_GC_INTERVAL`，**默认关闭**）按该声明回收，**先删对象、后删行**；对象删失败的行标记 `cleanup_state='pending_deletion'`（**不出现在本页列表**）并由下一轮自动重试。对账本身仍是**仅报告 + 人工确认**（见 hub `DELETE-CONTRACT.md` §6.5 / §6.6-4）。
- **行内删除**：本页提供行内删除（`artifactApi.remove`）；上传不提供。产物批量清理由 GC 与过期策略统一处理（`artifact:delete` 权限语义不变）。
- 端点（`src/api/artifact.ts`）：`GET /components/:componentId/artifacts`（分页）、`GET /artifacts/:id`、`GET /artifacts/:id/download`（跟随响应：对象存储后端 302 预签名 URL / 文件系统后端流式回传；前端 blob 本地导出）、`DELETE /artifacts/:id`。

### 7.11 日志（Logs，组件级运行日志聚合）

组件级「日志」Tab = **运行日志聚合视图**，不是独立日志服务。作用域主键 = 组件 uuid；每运行经 `GET /runs/:id/tasks/:name/log` 拉取（§7.6），本视图按运行合并、按任务标注、按级别着色。

- **顶部**：运行选择（组件最近运行，默认取首条）+ 级别筛选（`info` · `warn` · `error` · 全部）+ 关键字搜索 + 刷新。
- **日志面板**：等宽、按 `时间戳 [级别] 任务 消息` 渲染；`error` 红、`warn` 黄、`info` 默认色。
- **下钻**：选某运行即切换该运行的 task 日志；可深链到运行监控的日志面板（§7.6）。
- **空态**：运行刚起 / 无输出 → "等待输出"（§8.3 日志面板空态）。
- **加载态**：首次连接日志流用骨架 / spinner；轮询刷新不进加载态（§8.3）。
- **错误态**：日志拉取 / 流失败 → 重试。
- 端点（§7.6）：`GET /runs/:id/tasks/:name/log`。

### 7.12 环境对接配置（创建向导 + 凭据模型，新增）

> **起因**：组件详情「环境」Tab 此前只有一个 `target` / `namespace` 自由文本框，「新建环境」也只收名称/目标/命名空间 —— **kubeconfig、kube-apiserver 地址、SSH 主机与凭据无处可填**。本节按 hub 实测代码把这件事补完。
>
> **层次前提（裁定）**：本节讲的是**② 平台怎么够到目标**（目标 = 被纳管集群 / 主机），**不涉及 ③ 平台自身装在哪、怎么升级**。平台自身不进服务树 / 组件 / 环境模型，其部署与升级留在平台之外——三层边界见 [README.md「5.4 平台自身定位与部署形态」](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/README.md)，不采纳自升级的六条理由见 [shared/DATA-MODEL.md §9.11](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DATA-MODEL.md)（原 E2E-VERIFY-PLAN P6，已删档归位）。另注：**单机版**（平台与目标同集群）下，`targets` 里那一行目标指向的集群同时也是**平台底座所在**；但 **runner 是接入侧代理组件，其身份与部署形态无关**（二次裁定），故下文凡提"目标"均指**被接入的目标**角色。
>
> **口径校准（更正）**：本节早前把 `kubeconfig` / `ssh` 的凭据挂在 **runner 侧 Secret**，并称其"尚未裁决"——**两处都已更正**。用户已澄清：**两条直连通道都由 hub 侧发起连接**（不是给 runner 用），且**发布目标与归档机器都可能是非 K8s 的**，平台须覆盖非容器环境的「连接 / 测试 / 发布 / 执行命令」全链路。跨组件裁定见 [README.md §5.6](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/README.md) + `shared/DATA-MODEL.md` §9.5 / §9.7。

#### 7.12.1 接入方式：三条通道，凭据归属不同

对账实测代码（`hub/internal/target/models/target.go`、`hub/internal/environment/models/environment.go`、`runner/pkg/executor/job_builder.go`、`migrations/0001_init_schema.sql`）：

| 事实 | 代码依据 | 对设计的影响 |
| --- | --- | --- |
| `targets` 表只有 `name / vendor / region / status / agent_version / last_heartbeat_at` | `target.go` | 本表**只描述 `agent` 通道的目标**，不含任何凭据列 |
| `environments` = `component_id` + `key` + `name` + **`target_id`**(NOT NULL) + `type` + `namespace` | `environment.go` / `0001_init_schema.sql` L89 | `agent` 通道的"接入" = 引用目标 + 命名空间；**但 NOT NULL 的 `target_id` 表达不出非容器目标**（`shared/DATA-MODEL.md` §9.7） |
| `type` 只有 `test` / `production`（create/update 值域校验） | `environment.go` 常量 | 环境档位选择器只给这两项（审批策略看它，§7.9）；目标类型判别在 `targets.env_type`（`kubernetes`/`vm`） |
| 既有凭据惯例是**存引用不落明文**：`components.repo_secret_ref` · `component_configs.secret_ref` | `component.go` L18 / `config.go` L21 + DDL L61/L74 | 直连通道**沿用同一惯例**（只落 `credentialRef`），但**凭据的物理位置从"目标侧"变为"hub 侧"**——这是与旧注释的**结构性**差异 |
| runner 把任务翻译成**目标集群里的一个 K8s Job**（`sh {ScriptPath}` / `helm upgrade` / `kubectl apply`；工作区 EmptyDir 卷） | `runner/pkg/executor/job_builder.go` | Job / ns / SA / RoleBinding / 卷在物理机上都不存在 → **非容器目标无法走 Runner**，只能 hub 直连 `ssh` |
| hub **零 `client-go`**、全仓**零 SSH 代码** | `hub/go.mod` / `git grep ssh` 无命中 | 两条直连通道都是净新增能力 |

**结论**：环境对接不是"往环境里塞一份 kubeconfig"，而是**目标类型 × 接入通道**两个正交维度的组合：

| 目标类型 `targetKind` | 可用通道 `access` |
| --- | --- |
| `k8s`（K8s 集群） | `agent`（推荐 · 现有架构）· `kubeconfig`（hub 直连 apiserver） |
| `host`（**非容器目标**：物理机 / VM / 裸金属 / 归档机） | **仅 `ssh`**（hub 直连主机） |

| `access` | 适用 | 需要填什么 | **谁持有凭据** |
| --- | --- | --- | --- |
| **`agent`**（推荐） | 目标已注册且 Runner Agent 在线 | 目标（下拉 `GET /targets`）+ `namespace` | **不需要凭据** —— Agent 出站回连，hub 零凭据 |
| **`kubeconfig`** | 集群装不了 Agent，或 hub 需主动连 | 凭据来源三选一 + `namespace` | **hub 侧**（环境只存 `kubeconfigSecretRef`） |
| **`ssh`** | **非 K8s 的虚机 / 裸机 / 归档机** | 目标主机列表 + 凭据引用 | **hub 侧**（环境只存 `sshSecretRef`） |

- `agent` 模式下面板显式写一句"不需要 kubeconfig，也不需要 kube-apiserver 地址"，避免用户按旧习惯去找填 kubeconfig 的位置。
- **非容器目标（`ssh`）的能力范围**：连接 / 测试 / **发布（制品分发到主机 + 启停服务）** / **执行命令**；与容器目标的差异在 **无 Job、无命名空间、无 RBAC 隔离**（SSH 用户身份即边界）、**工作区是目标主机上的临时目录**。
- 三种方式**互斥**（一个环境一种主接入方式）；若某次发布同时要动 K8s 与主机，可拆成两个环境，或由发布任务自身去连第二目标。

#### 7.12.2 新建环境 = 两步向导

单弹窗只有名称/目标/命名空间，且创建后**没有落点继续配置**，故拆为两步：

- **Step 1 基本信息**：环境名称 / 所属分组（只读，来自左树）/ 环境类型（`test` | `production`）。
  - 附说明：**分组 ≠ 环境类型** —— 分组只是归类（可折叠、可为空），与环境类型正交；审批策略只看环境类型（§7.9）。
- **Step 2 接入配置**：接入方式 seg 三选一 → 只渲染该方式的**最小必填项**（`agent` = 目标 + ns；`kubeconfig` = 凭据来源 + ns；`ssh` = 首台主机 + 凭据引用）。
- **最小必填校验**：不通过则停在当前步 + toast（原型约定：`openModal` 回调返回 `false` 时保持弹窗打开）。**凭据细节允许创建后再补**，不把向导做成凭据表单。
- 创建后：自动选中新环境并落到环境详情面板继续完善；初始状态 = 未配置。

#### 7.12.3 环境详情 = 对接配置面板

自上而下四段（原型 `.sec` 分段）：**基本信息 → 接入方式 → 凭据区（按 `access` 分流）→ 连接测试**。字段绑定统一走 `data-env-field="路径"`（支持 `kube.credRef` / `ssh.sudo` 这类嵌套路径）。

**① Kubernetes：凭据三种提供方式**（`kube.source`）

| 方式 | 字段 | 何时用 |
| --- | --- | --- |
| `ref` **引用凭据**（推荐） | 从凭据库选一条 `kubeconfig` 凭据（显示"被 N 个环境引用"） | 多环境共用同一集群；轮换只改一处 |
| `paste` **粘贴 kubeconfig** | 全文 YAML → 「解析并回显」 | 一次性对接，手上已有 kubeconfig |
| `manual` **手工填写** | `server`（kube-apiserver 地址）+ 认证方式 + 默认 context + `namespace` + TLS 开关 | 拿不到完整 kubeconfig，只能拿到 apiserver 地址 + Token |

**② 粘贴后必须"解析并回显"** —— 这是用户确认"我连的是哪台"的唯一手段（原型 `parseKubeconfig` 做预览；权威校验由 hub 侧 `yaml.Unmarshal` + `clientcmd` 完成）：

| 回显项 | 来源 |
| --- | --- |
| kube-apiserver 地址（server） | `clusters[].cluster.server` |
| CA 证书 | 有 `certificate-authority(-data)` |
| 跳过 TLS 校验 | `insecure-skip-tls-verify: true` |
| 认证方式 | `client-certificate(-data)` → 客户端证书；`token` → Bearer Token；`username`+`password` → basic |
| current-context | `current-context` |
| 默认命名空间 | `contexts[].context.namespace` |

解析失败**逐条给原因**，不笼统说"格式错误"：

| 情形 | 提示 |
| --- | --- |
| 无 `clusters:` 段 | 不是合法 kubeconfig |
| 有 `clusters:` 但缺 `server` | 无法定位 kube-apiserver 地址 |
| 命中 `exec:` | **平台不支持**（需执行本地二进制来签发证书；直连通道下等于在 **hub 侧允许任意代码执行**）→ 引导改用静态 Token / 客户端证书 |
| 认证材料全缺 | 未找到可用认证材料（`token` / `client-certificate-data` / `username+password` 至少其一） |

解析完成后**明文即被消费**：粘贴框清空、只留结构摘要卡，`raw` 不进环境记录。

**③ 主机（SSH）：目标主机列表**

| 字段 | 说明 |
| --- | --- |
| `host` / `port` | IP 或域名；端口默认 `22` |
| `user` | 登录用户，建议专用**非 root** 部署账号 |
| `authType` | `password`（用户名 + 密码）\| `key`（免密密钥 PEM + 可选 passphrase） |
| `secretRef` | **凭据引用名**（**hub 侧** Secret）；面板只显示"已配置 / 未配置" |
| `bastion` | 可选，跳板机 `ProxyJump`（`host:port`） |
| 环境级 `ssh.sudo` | 部署时用 `sudo` 提权（配合非 root 账号） |

- 主机可增删改（弹窗），面板以紧凑表格列 host / port / user / 认证 / 凭据引用 / 跳板机 / 操作。
- 多主机 = 一个环境的 `ssh.targets[]`；跨环境复用凭据 = `secretRef` 相同。

#### 7.12.4 凭据存储与脱敏（**沿用既有铁律：只存引用名，凭据物理位置在 hub 侧**）

> ⚠️ 直连通道的凭据**由 hub 持有**（hub 侧发起连接），**不是 runner 侧**——勿改回目标 / runner 侧 Secret。

1. **记录只存引用名**：环境 / 目标记录只落 `credentialRef`，**与 `repo_secret_ref` / `secret_ref` 同一套铁律**；hub **不新增"凭据明文列"**。
2. **凭据物理位置——未定**：候选 ① **hub 自身运行环境的 K8s Secret**（与 hub 的 Postgres DSN / 对象存储 key 同级托管）、② hub DB 加密列、③ 外部 Vault / KMS。注意本库 P0 拓扑**没有**独立 secret manager，故 ① 与 ② 的实际隔离差异比直觉小——**这条需单独拍板**（`shared/DATA-MODEL.md` §9.7 已登记）。
3. **敏感字段单向**：接口回显 `xxxSet: true` 布尔，**永不返回明文**；原型用 `••••••••` 掩码 + 「已配置」chip + 「重新设置」。
4. **输入即丢弃**：认证材料输入后立刻从内存态清空（原型在 `input` 监听里置 `credSet=true` 并清 `token/cert/password`），后续渲染只出掩码。
5. **权限**：看环境 = `config:config:read`（能看到"已配置"，看不到明文）；改凭据 = `config:config:update`（沿用 §7.9 的"环境与分组同属接入准备"）。
6. **审计**：凭据的新增 / 更新 / 引用变更写审计（谁在何时换了哪台集群或主机的凭据）；⚠️ **`ssh` / `kubeconfig` 直连执行的逐条命令证据链无现成表**（`shared/DATA-MODEL.md` §9.7 未定项）。

#### 7.12.5 连接测试 = 逐项 checklist，不是笼统一句"成功"

入口在面板「连接测试」分段右侧。**分维度探测、各项独立超时（建议 5s）**，避免一个不可达把整次测试挂死。

| `access` | 探测项（顺序即依赖） |
| --- | --- |
| `agent` | ① 目标已注册 ② Runner Agent 在线（心跳新鲜度） ③ 命名空间已声明 ④ 部署权限（dry-run create deployment） |
| `kubeconfig` | ① kube-apiserver 可达（TCP/TLS 握手） ② TLS / CA 校验（或已显式跳过） ③ 认证通过 ④ 命名空间可访问 ⑤ 部署权限（dry-run create/update deployment） |
| `ssh` | ① TCP 可达 ② 主机指纹校验（known_hosts） ③ SSH 认证通过 ④ 部署目录可写 ⑤ sudo 提权可用（未启用则记"无需提权"） |

- 渲染：`✓/✕` + 项名 + 明细（如 `心跳 12s 前 · agent v0.4.2`）+ "N/M 项通过"徽章 + 最近测试时间。
- 前置项未过时，后续项标"前置项未通过，跳过"，**不伪造成功**。
- **测试失败不阻塞保存，但挡住发布门禁**（与 §1.2「权限不足」同类：触发即拒 vs 运行中拒）。

#### 7.12.6 环境状态机

`env.status` 复用环境树的状态点（`.dot.succeeded / paused / unknown`，§7.7）：

| 状态 | 含义 | 树上的点 |
| --- | --- | --- |
| **未配置** | 关键字段缺失 | 灰 `unknown` |
| **已配置 · 未验证** | 字段齐了但没测过 | 灰 `unknown` |
| **验证通过** | 连接测试 N/N 通过 | 绿 `succeeded` |
| **验证失败** | 存在未通过项 | 黄 `paused` |

改动任一关键字段（`targetId` / `ns` / `kube.credRef` / `kube.server`）→ **状态回落**为"已配置 · 未验证"并清空上次测试结果。

#### 7.12.7 端点与后端依赖

| 用途 | 端点 | 状态 |
| --- | --- | --- |
| 目标下拉 | `GET /api/v1/targets` | ✅ 已有（`RegisterCRUD`） |
| 环境 CRUD | `POST/GET/PUT/DELETE /api/v1/environments`、`GET /components/:id/environments` | ✅ 已有 |
| 环境创建 | `POST /api/v1/environments` | ✅ **请求体已扩齐（核对）**：`componentId` / `key` / `name` / `targetId` / `envType` / `namespace` / `access`（`agent`/`kubeconfig`/`ssh`）/ `accessConfig`（各通道非敏感配置 + 凭据引用，如 `kube.credRef` / `ssh.secretRef`）/ `groupId` / `status`（hub `internal/environment/models/environment.go`，CRUD 泛型绑定模型体） |
| 环境分组 | `environment_groups` + `environments.group_id` | ✅ **已落库（核对）** —— hub `internal/environmentgroup` 全套（handler / repository / service / models）+ `cmd/hub/main.go` 注册（:48-50 import、:471 `RegisterRoutes`），表经 GORM `AutoMigrate` 建于 `internal/db/db.go`；见 [hub 数据模型 §8](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DATA-MODEL.md) |
| 连接测试 | `POST /api/v1/environments/:id/test` → 逐项 checklist | ✅ **已落地** —— `EnvironmentService.Test` / `TestReport`（配置完整性结构校验；连通性项如实返回 `skip`，hub 无出站能力），结果持久化到 env |
| 凭据库 | `GET/POST/PUT/DELETE /api/v1/credentials`（只回 `valueSet`，不返明文） | ✅ **已落地** —— `internal/credentials`（AES-GCM 信封加密落库，列前缀 `enc:v1:`；API 仅回 `valueSet`）+ console `CredentialsView.vue`（平台管理第 3 个 Tab） |
| kubeconfig 解析 | `POST /api/v1/credentials/parse-kubeconfig` | ✅ **已落地** —— 结构化回显 `server`/`caPresent`/`insecureSkipTLS`/`authMethod`/`currentContext`/`defaultNamespace` + `errors`（**拒绝 `exec:` 插件**） |
| 目标注册 token | `POST /api/v1/targets/:id/enroll-token`（一次性） | ✅ **端点已落地** —— `TargetHandler.EnrollToken` / `TargetService.GenerateEnrollToken`（一次性 + 过期）。per-target 身份约束整链已落地（2026-12-16）：enroll token 首拨换发 per-target 凭据 + WS 轮换自续期，共享 `GATEWAY_TOKEN` 已摘除（`runner/features/per-target-auth.md`（已删档，git 历史可查） §11） |

> **SSH 直连仍未实现（更新）**：`POST /environments/:id/test`（逐项 checklist）与 `POST /environments/:id/exec`（校验并排队 agent 操作，执行归 runner）**端点均已注册**（hub `internal/environment/handler/environment.go:24,27`）；但 hub `go.mod` **无 `x/crypto/ssh` 依赖**，`ssh` 通道的出站直连拨号能力仍属净新增，hub 亦无 `client-go`。按层分写约定，列定义应落 `docs/shared/DATA-MODEL.md`、请求体与响应落 `docs/shared/API-REFERENCE.md`；本节只给 console 侧的消费形状。**凭据由 hub 侧持有**（§7.12.4）。

> ⚠️ **`targets` 只覆盖 `agent` 通道**：`environments.target_id` 是 **NOT NULL FK**，**表达不出非容器目标**；非容器目标需给 `targets` **扩表**（`targetKind` + 直连凭据列，`shared/DATA-MODEL.md` §9.7）。本节的 `ssh.targets[]` 只是**环境内**的主机清单，**不等于**跨环境复用的目标注册表。

#### 7.12.8 「执行命令」的两条路径（**别混用**）

非容器环境要支持「执行命令」。这个能力有**两条形态不同**的路径，文档与 UI 都必须区分：

| | ① 流水线任务（自动化 · 主路径） | ② 面板手动诊断（人工 · 辅助） |
| --- | --- | --- |
| 入口 | 编排页的流水线任务（`Build` / `Release` 的类型扩展，见下） | 环境详情面板「接入方式」区的 **「▷ 远程执行（诊断）」**按钮 |
| 粒度 | 一次运行 = 一套 DAG（多阶段 / 多任务 / 可并行） | **一次一条命令**，不建 DAG、不重试 |
| 触发者 | 流水线触发（含审批门禁） | 有 `target:exec` 权限的操作人 |
| 审计 | `task_runs` 状态回流 + 运行记录（DAG + 截图式日志） | **逐条命令审计**（谁在何时对哪台目标执行了什么） |
| 走哪条通道 | 全部（`agent` / `kubeconfig` / `ssh` 按环境 `access` 分流） | 仅**直连通道**（`kubeconfig` / `ssh`）；`agent` 通道无此入口 |
| 输出 | 落 `GET /runs/:id/tasks/:name/log` | **流式回显在弹窗内**，不落运行记录 |

**任务侧的执行后端（未立项，仅登记形状）**：现 `TaskRunSpec` 只有一种执行实现（目标集群里的 K8s Job，`runner/pkg/executor/job_builder.go`）。`ssh` 目标没有 Job / 命名空间 / 卷，其任务语义应为**「制品分发到主机 + 在主机上执行脚本」**，工作区是**目标主机上的临时目录**。这需要一个 `executor backend` 判别维度（`README.md` §5.6 / `shared/DATA-MODEL.md` §9.7 未定项）。

> 原型现状：**② 已做出**（kubeconfig 面板与 SSH 面板各有「▷ 远程执行（诊断）」，mock 输出）；**① 的任务类型扩展尚未设计**（属编排页任务模型改造，需连同 `TaskRunSpec` 一起立项）。

---

### 7.13 运行域闭环与平台管理补齐（原型，· 只追加，冲突处以本节为准）

> 一轮针对「看得到状态、执行不了动作」的原型缺口补齐（`CONSOLE-UI-prototype.html` 2562 → 约 2860 行）。
> 本节只描述**新增形态**，不改写 §7.6 / §7.7 / §7.9 历史段落；落地记录与显式差异见 ui-11 **附 K**，新增依赖 N-16/N-17 见 ui-09 **附 A 补充**。

**① 运行中心行动作（§7.6 补充）**：运行视图行加 `详情`（进单次运行详情页，见 ③）与 `审批`（仅 `waiting` 行，见 ④）；发布视图 `控制 →` 从无 handler 占位接为**灰度控制台弹窗**（见 ②）。

**② 灰度控制台弹窗（§7.7 落地形态）**：原 §7.7 的"步骤器 + 健康卡 + 控制按钮"整页收敛为**弹窗**——头部（当前步宽 / 健康度 / 状态徽章）+ 步宽按钮（10/25/50/100%）+ `回滚` / `暂停` / `继续晋级`，操作真实改发布状态并写审计。「Paused 是 Rollout 任务级状态」的判定引注维持 §7.6 不变。

**③ 单次运行详情页（新增页面）**
- 头部：run id + 状态徽章 + `流水线ID(uuid)` / 组件 / 触发人 / 耗时 / 开始时间；
- 动作区随 phase：`running|waiting → 终止运行`；`succeeded|failed|canceled → 重跑`；`failed → 仅失败任务`（单任务重跑 = `POST /runs/:id/redispatch`，桩已有 `run.ts:112`）；
- 主体：stage 卡（序号 + 名称 + `executionMode` 并行/串行 chip）→ 任务卡（状态徽章 + 镜像 + 耗时 + 日志块）；任务级明细未回流时显示空态提示（runner→hub 任务级回流为已知协议缺口，不伪装）；
- **URL 形态【待拍板】**：N-13 只裁决了两视图的 `?view=` query 形态；运行详情取独立路由（建议 `/runs/:id`）还是运行视图内 drawer 未裁决。原型以内存页面态模拟（`S.runDetail`）。

**④ 审批操作 UX（§7.9 审批卡的原型落点）**：`waiting` 时详情页顶部出审批警示条（卡点组 + production 强制审批说明）+「✓ 审批」按钮 → 弹窗（`批准并继续` / `驳回` + 意见可选）→ 提交 `POST /pipelines/:id/runs/:runId/tasks/:taskName/decision`（桩已有 `run.ts:124`，后端 `h.Approve` 已实现）。§7.9 的**防自审**与**历史决策留痕展示**原型尚未展开（见 ui-11 附 K.2-4）。

**⑤ 运行中心表格增强（§7.6 补充）**：分页控件（`page/pageSize`，对齐 N-1 已支持参数）+ 时间范围筛选（全部 / 近 1 小时 / 近 24 小时 / 近 7 天；**hub 侧 `?createdAfter=` 已落地**，见 ui-09 N-1【更新】）。

**⑥ 顶栏通知中心（§7.1 补充）**：铃铛 + 未读角标 + 下拉面板；条目 = 待审批 / 失败运行 / 目标异常三类，点击按 todoCard 同一跳转语义直达（视图 + 筛选）。数据源为**前端聚合**（复用 `GET /runs?phase=` / targets 心跳），独立通知端点未立项（ui-09 N-17【待确认】）。

**⑦ 平台管理页补齐**：
- 「用户与权限」从只读两行扩为四块：Keycloak 组 → `platform_role` 映射（**可编辑**）+ 平台用户列表（只读视图，成员来自 KC 组，对齐「hub 不存用户表」的既有结论）+ **平台审计日志表**（附导出入口）+ 审计范围声明（审批 / 取消 / 手动执行 `target:exec` / 凭据轮转与创建 / 目标注册 / 组映射变更）；
- 「接入管理」补齐弹窗：注册 K8s 集群 / 登记主机（真实进注册表）、Runner 安装 / 升级（agent 行「Runner」动作）、凭据轮转（明文单向 `valueSet` 语义）与新建凭据；
- 「制品」页工具栏加「版本矩阵」（`GET /package-versions` 消费 UI，组件 × 环境部署版本）。

---

### 7.14 权限管理 UX 全面设计（M1–M6，· 只追加，冲突处以本节为准）

> 一轮把「前端权限管理当产品能力重新设计」的落地规格。决策记录：D3 重估闭卷（§3.5 触发条件「全量用户目录」成立，用户拍板 B 路线）见 [ACCOUNT-PERMISSION-MODEL §14](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ACCOUNT-PERMISSION-MODEL.md)——hub 经 Keycloak Admin REST 代理提供用户/组目录。本节**取代 §7.9 / §7.13⑦ 中与之冲突的段落**（「KC 组→角色映射」表、只读平台用户视图、「组名由用户手填」）；§7.9 的授权分层、页面 × CRUD 颗粒度矩阵、运行审批卡、权限不足错误态**继续有效**。

**M0 模型锚点（不重新开题）**：权限模型以 [ACCOUNT-PERMISSION-MODEL](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ACCOUNT-PERMISSION-MODEL.md) 为权威——主体 = token `sub`（user）/ 组路径（group，前导斜杠，§5.3）；两层 RBAC（`platform_roles`/`platform_role_bindings` 全局 + org 作用域、`component_roles`/`component_role_bindings` 组件作用域）；动作词表 `resource:action`（hub `internal/permission/models/role.go`）；预置内置角色（`isSystem`，不可改删）+ 组织自定义角色；绑定带 `expires_at`；权限申请流（`permission_requests`）**独立于**运行审批（`pipeline_approvals`）。UI 不发明新权限分类，动作清单与 hub 词表**逐字对齐**。

**M1 用户与组管理（新增分区；D3 重估后的管理面）**

- 数据源 = hub **Keycloak Admin 代理**端点组【N-34 已落地】：`GET/POST /keycloak/users` · `PUT /keycloak/users/:id`（启停/邮箱）· `PUT /keycloak/users/:id/password` · `GET/POST /keycloak/groups` · `GET /keycloak/groups/:id(/members)` · `PUT/DELETE /keycloak/groups/:id/members/:userId`；全部挂平台级 `iam:user:manage`。
- **前端不直调 Keycloak**：console 是 public client（无 Admin 凭据），一切经 hub 代理。
- 用户列表：搜索 + 启用态 + email + 所属组；行动作 = 启用/禁用、重置密码、编辑资料。
- 密码语义：密码只存 Keycloak，console 不落库；创建与重置由 hub 生成 16 位临时口令（去易混字符），**响应返回一次**供管理员线下转交，`requiredActions=[UPDATE_PASSWORD]` 首登强制改密——「不存不显」指不持久、不二次查看。
- 创建用户：弹窗（用户名 / email / 临时密码 / 所属组多选）→ hub 代理建 KC 用户 + `requiredActions=UPDATE_PASSWORD`（首登强制改密）。
- 组管理：组列表（名称 / 成员数 / 描述）+ 建组弹窗 + 成员管理（加人 / 移人）。
- **组织归属（org_members）**：创建用户 / 组**不携带组织**——归属由列表行「组织」弹窗显式绑定（选组织 + 角色 member/admin），落 hub `POST /org-memberships`；列表按 `GET /org-memberships` 全量关系渲染「所属组织」列；移除走 `DELETE /org-memberships/:id`。组织本体是独立 CRUD（`/orgs`）。运行时 `userinfo.orgs` / `userinfo.orgAdmins` 由 hub 从 `org_members` 解析（token groups 仅作 resolver 故障时的回落）。
- **`/org:` 保留前缀组只读（存量 legacy）**：hub 不再随组织创建 Keycloak 载体组；存量 `/org:<slug>` 组仍禁建 / 禁改 / 禁删 / 禁手工挂 RBAC 绑定，仅展示并提示来源——守住「组织不作 RBAC 主体」（ACCOUNT-PERMISSION-MODEL §5.3）。

**M2 平台级授权（对齐 `platform_role_bindings`）**

- **主体选择器三级**：用户目录下拉（M1 数据源）→ 组下拉 → 手输 `sub` / 组路径兜底（联邦 / 服务账号场景）。手输沿用 `utils/permission.ts` 的 `validateSubjectInput`（组必须带前导斜杠，否则绑定静默不生效）+ `subjectInputHint` 非阻塞提示；§7.9 的「只列已绑定主体」降级为兜底候选。
- 绑定表单：主体 + 角色（`GET /platform-roles`）+ **有效期**（`expires_at`，datetime-local → RFC3339；显式勾选「永久」才允许空，**不允许默认永久挂账**）。
- org 作用域：绑定表单暴露 `orgId` 选择（空 = 全局绑定）；本期 UI 先全局，组织下拉随多租户二期放开（表结构已支持）。

**M3 组件级授权（升级权限 Tab）**

- 主体选择器同 M2；角色 = `GET /component-roles`（预置 4 角色 + 组织自定义）。
- 绑定表补两列：**有效期**（`—` = 永久；临期 / 已过期徽章）与**授权人**（`grantedBy`）。
- owner 行只读（创建时自动绑定，不可移除 / 改角色——对齐 hub P3b 兜底）。
- **「申请权限」入口**（非管理员视角）：无 `component:component:manage` 时 Tab 顶部出申请条 → 弹窗（目标角色 + 理由必填 + 期望有效期）→ `POST /permission-requests`（端点已存在）。

**M4 角色与动作管理（对齐动作词表）**

- 动作清单按 hub 词表分组展示：组件 / 流水线 / 审批·配置·制品（组件级）；页面可见性（`page:*`）/ `org:org:manage` / `iam:user:manage` / `ops:ops:manage`（平台级）。前端镜像 `COMPONENT_ROLE_ACTION_GROUPS` 需**补平台侧动作组**。
- 自定义角色创建：名称 + 描述 + 动作勾选（分组多选）→ `POST /platform-roles` / `POST /component-roles`（写端点需 `iam:user:manage`）。两个入口：「用户与权限」页角色区（平台角色 + 组件角色统一管理）、组件权限 Tab（快捷建组件角色）。
- 内置角色（`isSystem`）只读展示；删除被拒（`409 + {reasons}`）时把 reasons 渲染进弹窗（对齐服务树删除契约模式，附 C）。
- `role_api_mappings` 由 hub `SyncFromRoles` 启动同步，UI 不直接编辑、仅随角色详情展示。

**M5 权限审批中心（`permission_requests`，原型此前未画）**

- 入口：「用户与权限」页审批分区（需 `iam:user:manage`）。端点已存在：`GET /permission-requests` / `POST /:id/approve` / `POST /:id/reject`。
- 待审列表：申请人（`sub` + 展示名）/ 申请角色 / 目标资源（平台级可空）/ 理由（必填字段）/ 申请时间 / 状态徽章（Pending）。
- 行动作：**批准**（弹窗确认生效时间 + 有效期，默认按申请填）→ hub 自动写绑定（带 `expires_at`）；**驳回**（理由，留痕）。
- 历史列表：Approved / Rejected（`approver` / `decidedAt`）。
- 与运行审批严格分区：本节是**权限申请审批**，不出现在运行详情页；`pipeline_approvals` 审批卡维持 §7.9。

**M6 「用户与权限」页信息架构（取代 §7.13⑦ 的四块结构）**

页内分段（Tab 化，左栏恒 5 不变——全部收在本页内）：

| # | 分区 | 内容 | 权限要求 |
| --- | --- | --- | --- |
| 1 | 用户 | M1 列表 + 创建 / 启停 / 重置密码 | `iam:user:manage` |
| 2 | 用户组 | M1 组列表 + 成员管理；`/org:` 只读 | `iam:user:manage` |
| 3 | 角色与绑定 | 平台角色 CRUD（M4）+ 平台绑定管理（M2） | `iam:user:manage` |
| 4 | 权限审批 | M5 待审 + 历史 | `iam:user:manage` |
| 5 | 审计日志 | 现有审计表保留；补「到期绑定清理」视图（过期行不删（§12.1 RBAC 七条 #1），管理面可见、可手动清理【后端依赖 N-35】） | `iam:user:manage` |

- **组件权限 Tab 同步升级**：主体选择器（M2/M3）+ 有效期列 + 自定义角色 + 申请入口；四角色 legend 卡扩为「预置 + 自定义」完整清单。
- **五态**：用户/组列表沿用共享五态规范；403（非平台管理员）→ §8.2 错误态；Keycloak 代理不可达（502/503）→ 错误态 + 重试，**不伪装成「无用户」**。
- **审计**：用户/组的创建 / 启停 / 改密触发、角色 CRUD、绑定增删、审批决策全部落 `audit_log`（hub 中间件统一上报，前端零手写）。

**开源参考（延续 §7.9）**：用户/组目录代理 ← Keycloak Admin Console 的最小化嵌入式形态；审批中心 ← GitHub Org role requests / GitLab member access requests；有效期绑定 ← AWS IAM temporary credentials / tempify 模式。

---

### 7.15 认证：bootstrap admin 首登强制改密闭环（· 只追加）

> 承接 §7.14 M1（管理员建用户的临时口令首登改密）——把同一闭环延伸到 realm 种子引导的 bootstrap admin 账号。决策记录见 [CONSOLE-UI-DESIGN 变更历史](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/CONSOLE-UI-DESIGN.md)。

**设定**：realm JSON 引导创建的 admin 账号，其初始口令（仓库内公开值）只用于引导；首次登录必须走完强制改密闭环才能进入后台，**全环境统一**（本地 kind dev / 云上验收 / 生产），不存在「跳过改密直接使用」的路径：

```
登录页 /user/login（admin + 初始口令，state.mode=login）
  → POST /api/auth/login ⇒ 400 reason=UPDATE_PASSWORD（password grant 命中 not-fully-set-up）
  → 前端 state.mode=updatePassword（新密码 + 确认，URL 不变）
  → POST /api/auth/password {oldPassword, newPassword}
  → 200 session cookie（旧密码验证放行 not-fully-set-up + temporary=false + 清 RA + 清 session）
  → 前端 state.mode=login，用新密码走 /api/auth/login ⇒ 200 ⇒ 入系统
```

**机制**：完整架构与端点契约见 [shared/AUTH-ARCHITECTURE.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/AUTH-ARCHITECTURE.md)（BFF 模型，hub 是会话权威，浏览器不持 KC token）。本文仅述 console 侧 UX 约束：

- **触发**：Keycloak `requiredActions=[UPDATE_PASSWORD]`——realm JSON import 确定生效的机制；credential 的 `temporary` 字段在 import 中不可靠，不作依赖。realm 种子落 hub chart `keycloak-realm-secret.yaml`；存量环境经 KC Admin API 补授。
- **登录页自有**：`/user/login` 单路由，`state.mode` 在 `login` / `updatePassword` 间切换，URL 不变。**不**走 Keycloak 托管登录/改密页——强制改密状态经 Flow A 的 password grant 显式暴露（`Account is not fully set up`），前端结构化可见，无需启发式检测。
- **密码语义与 M1 一致**：密码只存 Keycloak，console 不落库、不回显。
- **初始口令生命周期**：bootstrap admin 完成改密后，仓库内初始口令对该环境即失效；口令遗失经 master admin 重置。
- 实现状态以 [PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md) 为准。

#### 7.15.1 登录入口：自有 /user/login 页（取消 login-hint 中间说明页）

- 未认证访问任何受保护路由 → 重定向到 `/user/login`（自有登录页，console 拥有 UI）；认证入口与 Keycloak 之间不再有中间说明页。
- `/user/login` 是 Flow A 的前端载体（见 [shared/AUTH-ARCHITECTURE.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/AUTH-ARCHITECTURE.md) §2）：`state.mode` 在 `login` / `updatePassword` 间切换，URL 不变。Flow B（OIDC code / SSO）的入口经 `GET /api/auth/login-url` 跳 Keycloak 托管页，回调检测 `oauth.code` 后 `POST /api/auth/session/code`。
- **取消** `/login-hint` 说明页（预置账号凭证表格 + 「继续登录」按钮）：`LoginHintView`、router 未认证回退、`VITE_LOGIN_HINT_*` 运行时注入一并移除。凭证展示与 §7.15 的安全设定相悖——仓库公开口令不应渲染到 UI；初始凭证的告知语义由强制改密闭环承担。
- redirect 语义保留：登录成功后回跳原目标路由（经 router query 承载，登录前目标路由）。

---

### 7.16 平台管理页面布局重排（· 只追加，冲突处以本节为准）

> 承接 §7.14 M6，并按 ui-03 §5.1.2 的导航重排调整页面承载。用户反馈「平台管理左菜单与页面展示不合理」；判据：**Tab 只用于同一对象的多切面；不同管理对象平铺为一级页；待办类一等入口 + 角标**。

**M6 页面拆分**（取代 §7.14 M6 的五分区 Tab 结构）：

| 现页 | 路由 | 承载 | 对应原五分区 |
| --- | --- | --- | --- |
| 用户与权限 | `/admin/permissions` | 5 个 Tab：用户 / 用户组 / 组织管理 / 角色绑定 / 角色管理 | #1 #2 #3 |
| 权限审批（新） | `/admin/permission-approvals` | 待审列表（申请人/角色/目标/理由/有效期）+ 批准/驳回 + 已处理历史；左栏待办角标取 `permission_requests` pending 数 | #4 |
| 审计日志（独立） | `/admin/audit` | 全局审计查询视图：分类筛选 + 导出 CSV；覆盖审批/运行/凭据/目标/权限多域 | #5 |

**审计独立的原因**：`audit_log` 覆盖运行取消、凭据轮转、目标注册等多域操作，挂在「用户与权限」下属名实不符——跨域对照（GitHub Org Settings / AWS IAM）审计日志均为独立一级项。

**审批独立的原因**：`permission_requests` 是待办工作流，埋在 Tab 后左栏不可见；提升为一级页 + 角标后，待办一眼可见。运行审批（`pipeline_approvals`）不在本页，仍留运行详情页，两者严格分区。

**权限与五态**：三页均需 `admin`（L1 守卫）；Keycloak 代理不可达时沿用 §7.14 M1 的错误态 + 重试，不伪装空数据；批准/驳回与审计筛选/导出沿用既有交互。

#### 变更历史

- 2026-11-25：§7.14 M6 五分区 Tab 拆为 3 Tab + 2 个独立一级页（权限审批带角标、审计日志全局化）；路由、待办角标与五态约束落定。
- 2026-12-09：权限页 Tab 化在 console 落地（用户 / 用户组 / 角色与绑定）；原型同步移除原第 4 个「认证设置」页签——认证设置本就是左栏独立一级页，原型 / 设计文档 / 代码三处口径对齐。

---

### 7.17 管理域页面布局：去页内切换条（· 只追加，冲突处以本节为准）

> 承接 ui-03 §5.1.3。§7.16 把 4 个域拆成独立一级页后，代码侧每个管理页仍在页头下渲染 8 项 `router-link` 切换条——与左栏重复，且是用户观察到的「详情页小页签」。

**布局裁定**：管理页页头只保留标题 + 副标题（取自 `section.ts` 单一真源）；管理域之间的跳转一律走左栏，页内不再出现跨管理域的导航条。

**保留的页内分段**：各域内部的 radio/分段控件（如接入目标类型 `k8s|host`、主体类型 `user|group`、登录模式 `default|keycloak`）是**同一对象的表单切面**，不属于导航，继续保留。

**新增域的原型处理**：认证设置 / 平台设置 / 升级审批 / 凭据管理 / 集群权限在原型中为占位页（明确标注"原型占位，完整交互见 console 源码"），不造假列表数据；原型承担导航结构与分组判据的验证，不承担这些域的交互规格。

#### 变更历史

- 2026-11-26：删除 AdminPageHeader 跨管理域切换条；管理页导航收敛到左栏两组 9 项；保留域内表单分段控件；5 个新增域在原型中为显式占位页。

## 导航不变量修订

本文 §7.1 与分页章节的「恒 5」历史表述已被取代：左栏固定为 4 组 13 项（2026-12-10 显性化：工作台 3 · 权限与审计 5 · 接入与环境 3 · 平台运维 2）。左栏宽度恒定（268/64）的约束不变；平台管理台入口页保留为全景聚合。以 `CONSOLE-UI-DESIGN.md` §0「左栏导航基线」为准。


# SDP Console 前端设计文档（CONSOLE-UI-DESIGN）

> **事实源声明（合并）**：三类产物职责严格分层，**冲突时按下述顺序裁定**，不得再以「XX 为准」的笼统表述替代：
> - **① 已落地行为的事实源 = console 源码**（`software-distribution-platform-console/src/`）。用户实际看到的行为由它决定；路由、视图 key、Tab 集合、筛选枚举一律以源码常量为准（`src/router/index.ts`、`src/constants/runCenter.ts`、`src/views/ComponentDetailView.vue:31-43` 等）。
> - **② 未落地设计的事实源 = 本文 + `features/` 分章**。只描述尚未实现的目标态与决策；凡已落地项必须与 ① 同源，发现冲突 = 文档缺陷，须回写（决策缘由记入 ui-10 决策记录）。状态判断另以 `plans/PLANS.md` 为准。
> - **③ 原型 [`CONSOLE-UI-prototype.html`](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/CONSOLE-UI-prototype.html) = 交互示意，非任何事实源**：它是 IA 的交互化快照，允许领先于实现（探索增量）也允许落后（如组件详情 11 Tab、认证 BFF/会话模型、审计 Tab 曾落后）。**文档与原型不一致时既不自动信文档也不自动信原型——一律先与 ① 代码对账，再把落后方补齐**。原型顶部标注同步基线与已知差异；不得从原型推断 URL / 枚举 / 计数契约。
> - **强制同步关卡**：`software-distribution-platform-console/scripts/prototype-contract-smoke.mjs`（`pnpm test:prototype-contract`）机械比对三方页面集合、视图 key、Tab key、筛选枚举；漂移即 FAIL。ui-08 §10.4 的人工核对项由该 gate 取代。
> - **后端接口契约**（请求体 / 响应 / 字段名 / 端点 / DAG 映射）→ [`shared/API-REFERENCE.md`](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/API-REFERENCE.md)；**删除语义** → [`shared/DELETE-CONTRACT.md`](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DELETE-CONTRACT.md)；**数据模型 / RBAC 表** → [`shared/DATA-MODEL.md`](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DATA-MODEL.md)。本文不重复这些契约，只写 console 侧的消费方式。
> - 章节号沿用自旧文档：仍具权威性的章节（执行模型、异常分支、权限与审批 UX、四态、验收、流水线 4 类模式、API 桩状态）按**原章节号**收录于本文，以保证 `hub/`、`README.md` 与 console 仓 `scripts/*.mjs` 中的既有引用继续有效（见 §0.1 / §0.4）。此前的 `CONSOLE-UI重设计文档.md`（IA v3 重设计）与 `CONSOLE-UI设计文档.md`（IA v2 合并版）已由本文取代，仓内不存在。
> - 标注约定：`【假设】`= 据上下文推导，需确认；`【待确认】`= 存在歧义 / 待拍板；`【后端依赖】`= 需 hub 补端点或核对；`【原型未展开】`= 原型中为占位页，只有结构没有内容。

<!-- @sdp-contract BEGIN:contract_table（源码生成，勿手改） -->
| 契约对象 | 事实源（唯一） | 当前值 |
| --- | --- | --- |
| 运行中心视图 key | `src/constants/runCenter.ts:RUN_VIEWS` | `runs` / `releases` / `approvals` |
| 组件详情 Tab key | `src/views/ComponentDetailView.vue:allTabs` | `overview` / `config` / `pipelines` / `runs` / `releases` / `artifacts` / `environments` / `approval-policies` / `permissions` / `audit` / `logs` / `vars` |
| 左栏导航分组 | `src/layout/MainLayout.vue:visibleGroups` | 工作台（`dashboard` / `service-tree` / `runs`） · 平台管理（`admin/dashboard` / `admin/settings`） |
<!-- @sdp-contract END:contract_table -->

---

## 0. 文档边界与章节约定

### 0.1 章节号稳定性约定

迁移时刻意保持旧文档的章节号不变，**新引用请沿用这些号**：

| 章节 | 内容 | 来源 |
| --- | --- | --- |
| §1.1 | 标准流水线模式（4 类） | 旧文（hub / runner 有引用） |
| §1.2 | 落地顺序（基本功能优先，权限紧随） | 旧文 |
| §2 | 用户与场景（角色定义 + 场景 A–I） | 旧文 + 新 |
| §6.0 | 执行模型 | 旧文（hub `DATA-MODEL` §6 有引用） |
| §6.2 | 异常分支（子任务 → 阶段 → 运行 三级） | 旧文 |
| §7.9 | 权限与审批 UX | 旧文（hub `DATA-MODEL` §7 有引用） |
| §8.2 | 各页面四态 | 旧文 |
| §9 | 视觉设计系统（旧 §9 + 新双主题令牌合并） | 双方 |
| §10.1 / §10.2 / §10.3 | 验证门禁 / 用户侧验收 / API 组合测试范围 | 旧文（`README.md` 有引用） |
| 附 A / 附 B / 附 C | 后端依赖与待确认 / N-13 决策 / 服务树删除决策 | 新 |
| 附 D | API 契约与三层数据模型 / 三态子任务表单 | 旧文 附 A 迁入 |
| 附 E | 历史未完成项快照 | 旧文 附 B 迁入 |
| 计划 §4.1–§4.5（前端设计补全） | [ui-12-console-completion-design.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-12-console-completion-design.md) | 四期 15 工作项逐项设计（交互/权限矩阵/五态/契约引用/决策挂钩）；配套契约/spec 已并入 ui-12 后删除 |

## 0.4 章节拆分布局

原文 1686 行，正文按章节拆入 `console/features/`（每份文件头部标注来源与双区制维护规则）；本文件保留为**事实源索引 stub**。章节号全局唯一且不变，文本引用「§N.x」按下表定位：

| 原文章节 | 拆分后文件 |
| --- | --- |
| §1 / §2 / §3 | `features/ui-01-goals-users-competitors.md` |
| §4 | `features/ui-02-scope.md` |
| §5 | `features/ui-03-information-architecture.md` |
| §6 | `features/ui-04-task-flows.md` |
| §7 | `features/ui-05-page-layouts.md` |
| §8 | `features/ui-06-interactions.md` |
| §9 | `features/ui-07-visual-system.md` |
| §10 + 附 F | `features/ui-08-testing-acceptance.md` |
| 附 A + 附 D | `features/ui-09-backend-deps-api-contract.md` |
| 附 B + 附 C | `features/ui-10-decision-records.md` |
| 附 E + 附 G/H/I | `features/ui-11-implementation-records.md` |

> 追加落点：设计规格变更就地改写对应 `ui-*.md` 的规格区；决策缘由与落地记录分别追加到 `ui-10-decision-records.md` / `ui-11-implementation-records.md`（档案区）。

## 当前基线摘要

> **左栏导航基线**：左栏固定为 **2 组 5 项** —— 工作台（总览 · 服务树 · 运行中心）· 平台管理（平台管理 · 平台设置）。S5 不变量的核心是「条目数与资源规模解耦」，此处的 5 是固定功能入口数，不是随资源增长的上限。其余管理域（用户与权限 / 权限审批 / 认证设置 / 审计日志 / 集群权限 / 凭据管理）从「平台管理」入口页卡片进入，不占左栏（D-14）。事实源 = `src/layout/MainLayout.vue:visibleGroups`；原型 `NAV_GROUPS` 与 `scripts/prototype-contract-smoke.mjs` 已逐字对齐。条目表见 [ui-03 §5.1](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-03-information-architecture.md)，本条只做摘要。

> **服务树页形态基线**：服务树页（`/service-tree`）固定为 **一棵树 + 页内搜索框**——不设「树 / 制品库」视图切换、不设组织下拉（按树过滤）。树的根是**服务群**（`service_groups`，经 `orgId` 归属组织；组织只是隔离边界，不是树根）；树按 `ResolveOrgScope` 列出可见服务群（平台管理员全量，普通用户仅其绑定组织下的），展开服务群才加载服务，再展开才加载组件。「＋ 创建服务群」时选择所属组织；服务群 / 服务详情卡可「＋ 添加管理员」（服务群管理员 / 服务管理员，绑用户或用户组，可设到期）。搜索框走服务端搜索，输入即查且不需要展开树。制品检索不占服务树页第二视图：组件级制品在组件详情「制品」Tab，跨组件检索以组件制品 Tab 的「查看全局制品库 →」独立页为入口（真实代码独立页未落地，属既有缺口；见 ui-12 附 A N-29）。事实源 = `src/views/ServiceTreeView.vue` + `src/utils/serviceGroup.ts`；`scripts/service-tree-smoke.mjs` 有防回归断言。

> **三方一致性生成基线**：机械枚举（运行中心视图 key、组件详情 Tab key、左栏导航分组）不再靠人工同步，改为从 console 源码单向生成。生成链 = `scripts/contract-lib.mjs` 提取 → `contract/console-contract.json` 快照 → 原型与设计文档的 `@sdp-contract` 生成块；`pnpm contract:sync` 写入，`pnpm contract:check` 逐层核对。生成块内手改即 FAIL；原型领先于实现的探索项写在生成块外并标 `PLANNED`。`prototype-contract-smoke.mjs` 把生成链纳入三方契约，console CI 与 docs CI 各自执行，console 侧 pre-commit 亦执行。事实源仍为 `src/`，本文 §0 的层级声明不变。

# SDP Console 前端设计文档（CONSOLE-UI-DESIGN）

> **事实源声明（合并）**：三类产物职责严格分层，**冲突时按下述顺序裁定**，不得再以「XX 为准」的笼统表述替代：
> - **① 已落地行为的事实源 = console 源码**（`software-distribution-platform-console/src/`）。用户实际看到的行为由它决定；路由、视图 key、Tab 集合、筛选枚举一律以源码常量为准（`src/router/index.ts`、`src/constants/runCenter.ts`、`src/views/ComponentDetailView.vue:31-43` 等）。
> - **② 未落地设计的事实源 = 本文 + `features/` 分章**。只描述尚未实现的目标态与决策；凡已落地项必须与 ① 同源，发现冲突 = 文档缺陷，须回写并记入变更历史。状态判断另以 `plans/PLANS.md` 为准。
> - **③ 原型 [`CONSOLE-UI-prototype.html`](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/CONSOLE-UI-prototype.html) = 交互示意，非任何事实源**：它是 IA 的交互化快照，允许领先于实现（探索增量）也允许落后（如组件详情 11 Tab、认证 BFF/会话模型、审计 Tab 曾落后）。**文档与原型不一致时既不自动信文档也不自动信原型——一律先与 ① 代码对账，再把落后方补齐**。原型顶部标注同步基线与已知差异；不得从原型推断 URL / 枚举 / 计数契约。
> - **强制同步关卡**：`software-distribution-platform-console/scripts/prototype-contract-smoke.mjs`（`pnpm test:prototype-contract`）机械比对三方页面集合、视图 key、Tab key、筛选枚举；漂移即 FAIL。ui-08 §10.4 的人工核对项由该 gate 取代。
> - **后端接口契约**（请求体 / 响应 / 字段名 / 端点 / DAG 映射）→ [`shared/API-REFERENCE.md`](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/API-REFERENCE.md)；**删除语义** → [`shared/DELETE-CONTRACT.md`](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DELETE-CONTRACT.md)；**数据模型 / RBAC 表** → [`shared/DATA-MODEL.md`](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DATA-MODEL.md)。本文不重复这些契约，只写 console 侧的消费方式。
> - 章节号沿用自旧文档：仍具权威性的章节（执行模型、异常分支、权限与审批 UX、四态、验收、流水线 4 类模式、API 桩状态）按**原章节号**收录于本文，以保证 `hub/`、`runner/`、`README.md` 中的既有引用继续有效（见文末「章节号稳定性约定」）。此前的 `CONSOLE-UI重设计文档.md`（IA v3 重设计）与 `CONSOLE-UI设计文档.md`（IA v2 合并版）已由本文取代，仓内不存在。
> - 标注约定：`【假设】`= 据上下文推导，需确认；`【待确认】`= 存在歧义 / 待拍板；`【后端依赖】`= 需 hub 补端点或核对；`【原型未展开】`= 原型中为占位页，只有结构没有内容。

<!-- @sdp-contract BEGIN:contract_table（源码生成，勿手改） -->
| 契约对象 | 事实源（唯一） | 当前值 |
| --- | --- | --- |
| 运行中心视图 key | `src/constants/runCenter.ts:RUN_VIEWS` | `runs` / `releases` / `approvals` |
| 组件详情 Tab key | `src/views/ComponentDetailView.vue:allTabs` | `overview` / `config` / `pipelines` / `runs` / `releases` / `artifacts` / `environments` / `approval-policies` / `permissions` / `audit` / `logs` / `vars` |
| 左栏导航分组 | `src/layout/MainLayout.vue:visibleGroups` | 工作台（`dashboard` / `service-tree` / `runs`） · 权限与审计（`admin/permissions` / `admin/permission-approvals` / `admin/auth` / `admin/audit`） · 接入与环境（`admin/targets` / `admin/cluster-permissions` / `admin/credentials`） · 平台运维（`admin/dashboard` / `admin/settings`） |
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
| 计划 §4.1–§4.5（前端设计补全） | [ui-12-console-completion-design.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/console/features/ui-12-console-completion-design.md) | 四期 15 工作项逐项设计（交互/权限矩阵/五态/契约引用/决策挂钩）；配套契约/spec 已并入 ui-12（见 ui-12 变更历史 R3）后删除 |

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

> 新增修订轮次的追加落点：设计规格变更 → 追加到对应 `ui-*.md` 文件尾；新一轮落地记录 → 参照附 G/H/I 形态追加到 `ui-11-implementation-records.md`（或新建 `ui-12-*`）；修订史索引 → 见文末「变更历史」章节。

## 变更历史

> 本节收口设计演进与各轮修订决策（含日期与理由），按 clean-change-comments 规则 4 收口于此；正文只描述当前设计状态。

### 变更历史 · 0.2 修订史索引（v1 → v4.5 + 实现同步，21 轮）

> 详细原文保留在 §0.3。索引表用途：**一次修订动了哪些章节，回查时先看这里**（审计发现「修订史跑在正文前面」是本文档历史最常见的病灶，故建索引）。

| 序 | 版本 | 日期 | 一句话 | 主要受影响章节 |
| --- | --- | --- | --- | --- |
| 1 | v1（初稿） | | 左栏内联资源树 → **用户否决**（条目无界增长） | §1(S1)、§3、§4、§5.1 |
| 2 | v1 → v2 | | 左栏只放恒定全局导航；服务树回独立页；直达改 ⌘K | §1(S1)、§3、§4(R-1)、§5.1、§5.3、§7.1、§10、附 A |
| 3 | v2 → v3 | | 清两类冗余（评审信息污染 UI / 同信息多入口） | §5.2、§7.2、§7.3、§7.5、§8.4、§10.4 |
| 4 | v3 → v4 | | 左栏再砍 3 项（最近访问 / 流水线 / 发布）→ **恒 5 项** | §1(S2/S5)、§2(E)、§4(R-2)、§5.1、§5.5 |
| 5 | v4 → v4.1 | | 主区顺序 → `总览 · 服务树 · 运行中心`；去掉两个分组标签 | §5.1、§7.1、§10.2 |
| 6 | v4.2 | | **N-13 裁决**：运行中心视图取 `?view=`（query），不用嵌套子路由 | §5.5、§7.6、§10.2、附 A(N-13)、附 B |
| 7 | v4.3 | | **服务树删除**：判定权威唯一在后端，前端只触发 + 渲染 `409 + {reasons}` | §5.2、附 A(N-15)、附 C |
| 8 | v4.4 | | **运行中心三视图 → 两视图**（运行 / 发布），移除「流水线」视图 | §1(S2)、§2(E)、§4(R-2)、§5.1、§5.5、§6.1、§6.2、§7.6、§8.4、§10.2、附 A(N-3/N-13) |
| 9 | v4.5 | | 删除原则延伸到**流水线删除**（同一 `409 + {reasons}` 契约） | §6.1(D1)、§7.4、附 A(N-5) |
| 10 | 合并 | **** | **以原型为准**：两视图回写、主 Tab 6→**7**、筛选枚举与状态集按原型对齐；旧文合并进本文后删除；文件名改为 `CONSOLE-UI-DESIGN.md` | §1(S2)、§2(E)、§4(R-2/R-4)、§5.1、§5.4、§5.5、§7.3、§7.6、§8.1、§8.4、§10.2、附 A |
| 11 | 同步 | **** | **设计→实现原子对齐**：console 落两视图（`runCenter.ts` + `router` redirect + `pnpm test:runcenter` 断言 + §10.2 用例同批改），`/pipelines` 旧链改落 `/service-tree`；原型三处过期设计备注修正；原型改名 `CONSOLE-UI-prototype.html` | §5.5、§7.6、§10.2、附 A(N-13)、附 B(B.6/B.7/B.9/B.10) |
| 12 | 同步 | **** | **C-01 ⌘K 全局搜索 + C-02 暗色主题落地**：双主题令牌（`:root[data-theme]`）+ 首屏防白闪引导 + 顶栏「搜索/主题/灰阶」；左栏纠正为 `--rail-bg`（清海军蓝与 3px 竖条，落 P4）；搜索浮层 + 客户端索引（N-8 降级路径）+ `?node=` 深链定位；门禁加 `pnpm test:theme-search`（25 条断言）。落地记录与**显式差异/顺带缺陷**见 **附 G** | §5.3、§7.1、§7.5、§9.1、§9.2、§9.5、§9.6、§10.1、附 A(N-8)、附 G |
| 13 | 同步 | **** | **C-12 流水线全生命周期落地**：列表五列 + `＋ 新建流水线` + 删除强确认（`409 + {reasons}`）；编辑器改**直取** `GET /pipelines/:id`、阶段/子任务重排、阶段 `executionMode` 开关、保存前请求体预览；子任务表单改**配置派生**（不露三态原词，落 §7.4 拍板）；`kind` 编排闸门放开。hub 侧补 `pipeline_stages.execution_mode`（`migrations/0010`）+ `GET /runs?componentId=`；门禁加 `pnpm test:pipeline`（**63 条断言**；注：落地当时口径为 41 条，断言随后续迭代扩至 63，以 `scripts/pipeline-editor-smoke.mjs` 的 `check()` 用例实测为准）。落地记录与**显式差异**见 **附 H** |
| 14 | 同步 | **** | **R-8 服务树规模化落地**：懒加载（展开才请求，改走附 A N-9 新增的 `GET /orgs/:id/services`） + **服务端搜索**（hub 新端点 `GET /search`，附 A N-8，结果带所属路径） + 虚拟滚动（≥200 节点窗口化） + 独立滚动容器；hub 新增 `internal/search`（三类各取 limit 条 / ILIKE + 元字符转义 / 精确命中优先排序）；⌘K 浮层改**服务端优先、客户端索引兜底**（降级时浮层明示）；门禁加 `pnpm test:service-tree`（22 条断言）。落地记录、**显式差异**与顺带修掉的真实缺陷见 **附 I** | §4.1(R-8)、§5.2、§5.3、§5.1.1、附 A(N-8/N-9)、附 D、附 I |
| 15 | 同步 | **** | **原型缺口补齐轮（仅原型，console 实现未动）**：针对「看得到状态、执行不了动作」——**单次运行详情页**（stage/task 时间线 + phase 感知动作区）、**审批操作**（批准/驳回 + 意见 + 审计）、**终止/重跑/仅失败任务**（消费既有 cancel/decision/redispatch 桩）、**灰度控制台弹窗**（步宽/暂停/晋级/回滚）、**带参触发对话框**、运行中心**分页 + 时间范围筛选**（`?createdAfter=` 已落地）、**顶栏通知中心**、平台管理补齐（组映射可编辑 + 平台用户表 + **审计日志** + 目标注册/Runner 安装升级/凭据轮转与新建）、制品页**版本矩阵**（`GET /package-versions` 消费 UI）、个人中心/退出弹窗。规格增量见 ui-05 **§7.13**（新增节）；依赖 **N-16/N-17** 见 ui-09 附 A 补充；落地记录与显式差异（含 `canceled` vs `Cancelled` 枚举命名）见 ui-11 **附 K**；运行详情 URL 形态【待拍板】 | §7.1、§7.6、§7.7、§7.9、附 A(N-16/N-17)、ui-05 §7.13、ui-09、ui-11 附 K |
| 16 | 实现 | **（下午）** | **§7.13 落码到 console 仓**：先全仓核对，**多数 P0 缺口仓内已实现**（RunMonitorView 详情/审批/取消/重跑、TriggerRunDialog、PaginationBar、通知铃铛、AgentOpsView 安装升级、rollout 控制——K.2 预期与仓情不符，见附 L.1 对照表）；本轮实际落 6 项：①时间范围筛选全链路（`?time=` URL 契约 + `timeToCreatedAfter` 下推 hub `?createdAfter=`，runcenter smoke 16→21 断言）②注册接入目标 Modal（kubeconfig 预检 + 一次性 enrollToken 展示 + Target 补 `targetKind` + 表加类型列）③显式凭据轮转（rotateMode 值必填）④版本矩阵消费（`api/packageversion.ts` + AgentOpsView 展示，落点改 Runner 域——端点实为平台三版本部署常量，非制品域）⑤个人中心下拉 ⑥通知 30s 轮询。门禁：vue-tsc+vite build ✅、7 smoke 全绿。**B 类上报**：审计日志（hub 有表/仓储无查询端点，N-16）、灰度步宽（CurrentWeight 回流缺口）、通知已读语义、403/404 页 —— 均未做假实现 | ui-11 附 L、§7.13、附 A(N-16) |
| 17 | 实现 | **（傍晚）** | **B 类缺口收口轮（双向钢人裁定驱动）**：①审计日志全链路——hub 新增 `GET /audit-logs`（`AuditLogRepository.Query` 六维 filter + limit 钳制，**挂 platformGroup 过平台级 `iam:user:manage`** 非裸挂；DryRun 查询形状回归 3 案 + 路由注册测试），console `api/audit.ts` + `/admin/audit` section；②通知已读游标（localStorage 按 sub 存 `lastReadAt` + 60s skew 容忍，修「角标恒亮」负 UX 债；hub 半边入 `runner-reflux-spec` §6）；③403/404 全局错误态（`ErrorView.vue` + router catch-all + http 拦截器 403 统一跳 `/forbidden`，`skip403Redirect` 豁免口）；④runner 五默认镜像切 `harbor.sdpworkflow.com/sdp/*`（harbor 重装入 kind + CoreDNS rewrite→网关 ClusterIP + kubelet CRI mirror 443 拉取实测 Succeeded；五镜像本体入库被宿主 docker daemon 网络问题阻塞，见 PLANS.md O-22）；⑤runner→hub 回流协议 spec 定稿（`shared/runner-reflux-spec-2026-10-08.md`（已删档，git 历史可查），实现 gate=真流量）。门禁：hub `go test ./...` 全绿、runner gate 全绿、console build+171 断言全绿 | ui-11 附 L.5、shared/runner-reflux-spec、DONE.md/§2 |
| 18 | 设计 | **** | **前端设计补全计划落实（四期 15 工作项）**：把 `plans/CONSOLE-FRONTEND-DESIGN-COMPLETION-PLAN-2026-10-11.md` 及其三份后端契约、四份前端 spec、五态规范、7 项决策钢人论证，**逐项落实到 console 设计文档体系**——① 新建 `features/ui-12-console-completion-design.md`（按工作项 4.1–4.5 / 5.1–5.5 / 6.1–6.5 / §4.1–4.5 落地 入口/交互/权限矩阵（`role.go` §7 词表）/五态/契约引用/决策挂钩）② 后端净缺口续接 `ui-09` 附 A（N-18–N-32，挂钩决策 #1–#7）③ 7 项决策钢人论证折叠入 `ui-10` 附 E ④ 配套 companion 原型 `CONSOLE-UI-补全原型.html`。**关键判定**：多数 P0/P1 后端底座已存在，前端本质是 UI 补全；`RolloutPhase` 缺 `Failed`/`RolledBack` 为净缺口（更正计划"paused 混用"误判）；共享五态规范兼第四期 §4.1 | ui-12、`ui-09` 附 A(N-18~N-32)、`ui-10` 附 E、`plans/CONSOLE-DECISIONS-STEELMAN-2026-10-11.md`、`CONSOLE-UI-补全原型.html` |
| 19 | 原型 | **（下午）** | **补全内容分布集成进主控原型（14 工作项）**：companion 原型「15 工作项独立左栏」形态被评审否决（位置不对 + 违背左栏恒 5）——补全内容改为逐项嵌入 `CONSOLE-UI-prototype.html` 原有页面：组件详情新增「变量与密钥」Tab(5.3)、接入管理「Runner」Tab(6.3)、运行中心第三视图「审批」(5.1)、配置工具栏「⟳ 版本历史」抽屉(4.1/4.2)、编排工具栏「⚙ 触发器」弹窗(4.3)、灰度晋级/回滚必填原因(4.4)、发布视图 `rolled_back`/`verified`/`configuring` 徽章(4.5)、日志 Tab「● 实时流」徽章(5.5)、服务树节点治理卡片(6.1)、审计分类筛选(5.4)；通知中心(5.2)/PAT(6.4)/全局制品库(6.2) 经顶栏铃铛 / 用户菜单 / 制品 Tab 链接进入，**不占左栏（恒 5 不变）**。内联 JS `node --check` 通过（191,803 字符）。companion 原型先改指针页，随后按用户决定**删除**（文档体系无死链：仅 §0.2 #18 历史行提及）。原型实际落点与 ui-12 设计入口的差异对账见 **ui-12 附 A** | ui-12 附 A、`CONSOLE-UI-prototype.html` |
| 20 | 原型 | **** | **原型路线图落地轮（4.1 / 4.2 / 4.3 / 4.4 / 5.1 / 5.2 收口）**：4.2 版本一等对象 + 指定版本回滚（append 新 release 记录、新契约 `GET /components/:id/versions` = N-33）、4.1 版本 diff + 变更说明、4.4 高危原因必填三处扩展、4.3 触发器 Tab / cron 校验预览 / 写回、5.1 审批策略卡 + 时间线、5.2 订阅规则；顺带 5 项代码小修 + 文件名实际落盘对齐（#11 早记录）+ 版本矩阵语义勘误。权威：ui-12 R5 / ui-10 E.8 / ui-09 N-33；plan 已删 | ui-12 R5、ui-10 附 E.8、ui-09 附 A(N-33)、`CONSOLE-UI-prototype.html` |
| 21 | 修复 | **（晚）** | **原型运行时缺陷修复轮（jsdom 门禁）**：用户 jsdom 回归报 2 处崩溃——①`renderNotif()` 加载期调用早于 `NOTIF_READ` 声明 → TDZ 脚本中断、后续数据块全未初始化；②服务树 `${nodeGovernanceHtml(node)}` 在 IIFE 外求值 → `node is not defined`。修复：①**全部 17 个 const 数据块前移至 boot 之前**（「数据块统一区」，整类 TDZ 根治，强于单点前移）②插值移入 IIFE。复验时 jsdom harness 另抓出 ③**铃铛下拉深链全死**（`stopPropagation` 吞掉 `#topbar` 委托 → 通知中心整页不可达），drop handler 内直接 `go()` 修复。门禁：加载零报错 + 64 入口穷举 + **34/34 行为断言**。落地记录见 ui-11 **M.2** | ui-11 M.2、`CONSOLE-UI-prototype.html` |
| 22 | 设计 | 2026-10-27 | **权限管理 UX 全面设计（M1–M6）+ D3 重估闭卷**：「用户/组生命周期管理进 console」拍板（B 路线）→ ACCOUNT-PERMISSION-MODEL §14 记 D3 重估（hub 经 KC Admin 代理提供用户/组目录，主体键/鉴权路径不变）。设计规格落 ui-05 **§7.14**（取代 §7.9 组映射表/只读用户视图与 §7.13⑦ 四块结构）：M1 用户与组管理（`/org:` 组只读）、M2 平台级授权（目录下拉 + 手输兜底 + 有效期必显式）、M3 组件级授权（有效期列 + 申请入口）、M4 角色与动作管理（对齐词表 + 自定义角色）、M5 权限审批中心（permission_requests 首次入 UX）、M6「用户与权限」页五分区 Tab 化（左栏恒 5 不变）。后端依赖：N-34（KC 代理端点组，净新增）、N-35（过期绑定清理，待核对或消解） | ui-05 §7.14、ui-09 附 A(N-34/N-35)、shared/ACCOUNT-PERMISSION-MODEL §14、`CONSOLE-UI-prototype.html` |
| 23 | 实现 | 2026-10-27 | **N-34 目录代理落地 + N-35 消解 + M2 目录下拉接入**：hub `internal/keycloak` 新增 `DirectoryAdmin`（10 方法）与 `/keycloak/*` 代理端点组（挂 `iam:user:manage`，`/org:*` 只读 403 handler 强制；临时口令 16 位一次性返回 + `UPDATE_PASSWORD`）；realm 种子补 `query-users` / `view-users`；N-35 消解（BindingReaper + 既有逐条 DELETE 覆盖，无新端点）。console `api/permission.ts` 新增 `directoryApi`，平台绑定表单 datalist 候选并入用户目录（sub + username）与组目录（full.path），目录不可用退化手输兜底。Gate：hub build/vet/test/gofmt 全绿（keycloak + permission handler 新增 9 组单测）；console vue-tsc build + 8 套 smoke 全绿 | shared/API-REFERENCE、ui-09 附 A(N-34→已落地/N-35→消解)、ACCOUNT-PERMISSION-MODEL §14 |
| 24 | 设计 | 2026-11-03 | **bootstrap admin 首登强制改密闭环**：realm 种子 admin 的初始口令（仓库公开值）仅作引导，首登必须走完「登录 → 改密页（密码+确认）→ 提交 → 强制登出回登录页 → 新密码重登」闭环才能进后台，**全环境统一**（含本地 dev，用户裁定 scope A）。机制 = `requiredActions=[UPDATE_PASSWORD]`（realm JSON import 确定生效；credential `temporary` 字段 import 不可靠，不依赖）；「提交后回登录页」非 Keycloak 原生行为（原生改完直接进 console），console auth callback 须检测改密完成后登出重定向（未实现，状态以 PLANS.md 为准）。已落地：hub chart realm 种子补 requiredActions（hub 仓 4dae495；存量环境经 KC Admin 补授） | ui-05 §7.15、§7.14 M1 |
| 25 | 设计 | 2026-11-03 | **登录直达（取消 login-hint 中间页）**：未认证访问受保护路由**直接**跳 Keycloak 托管登录页，取消 `/login-hint` 说明页与「继续登录」按钮（用户裁定：说明页无必要）；`VITE_LOGIN_HINT_*` 凭证展示随之取消——初始凭证语义由 §7.15 强制改密闭环承担，仓库公开口令不渲染到 UI。redirect 回跳语义保留。console 侧落地待实现（`LoginHintView` + router 未认证回退 + config 注入清理），状态以 PLANS.md 为准 | ui-05 §7.15.1 |
| 26 | 实现 | 2026-11-03 | **首登强制改密闭环 + 登录直达 console 落地（R24/R25 收口）**：①检测信号实锤——Keycloak 26 持久 requiredAction 完成后 callback 不带 `kc_action_status`（AIA 专有）、token 无 requiredActions claim，采用密码凭证 `createdDate` ≈ token `auth_time` 比对（用户自身 token 调 KC Account API `/account/credentials?credentialType=password`，≥ auth_time−5s 即刚改密；失败降级放行不阻断登录），协议级实测验证（curl 走完整浏览器流：改密后 createdDate 1793677386524 vs auth_time 1793677386）。②console 实现：`auth.ts` 检测 + `login(target)` state 承载回跳 + `logout()` end_session（`post_logout_redirect_uri`=首页，实测 302 命中）；`AuthCallback.vue` 命中即登出回登录页；router 守卫改直达 `auth.login()`；删 `LoginHintView.vue` / `/login-hint` 路由 / `VITE_LOGIN_HINT_*`（chart values+config 注入清理）。Gate：console pnpm build + 全套 smoke 绿 | ui-05 §7.15/§7.15.1、PLANS.md（认证行/O-25） |
| 27 | 设计+实现 | 2026-11-03 | **认证架构迁移到 BFF 模型（A+B 互补双入口）**：旧「浏览器持 KC token + oidc-client-ts + createdDate 启发式检测」整体废弃，改 hub 作会话权威、浏览器只持 httpOnly session cookie。新建 `shared/AUTH-ARCHITECTURE.md` 作 SSOT。Flow A（凭据面）：自有 `/user/login` + `POST /api/auth/login`（password grant，400 `reason=UPDATE_PASSWORD` 显式暴露强制改密）+ `POST /api/auth/password`（旧密码验证放行 not-fully-set-up + `temporary=false` + 清 RA + 清 session）。Flow B（会话面）：`GET /api/auth/login-url`（后端持 PKCE verifier）→ KC 托管页 → 回调 `oauth.code` → `POST /api/auth/session/code`。公共尾：CreateSession（DB `sessions` 表 + AES-GCM cookie）→ `GET /api/userinfo`。六项关键决策：D1 session 存 DB 非 K8s CR（栈适配）；D2 单 client 无 LoginClientImpersonate（hub 已校验 sdp-console azp）；D3 `directAccessGrantsEnabled` 保 true（Flow A 需要）；D4 PKCE 后端持 verifier；D5 KC token 不出后端；D6 cookie AES-GCM+httpOnly+SameSite=Lax。三坑约束落代码：清 RA 用 `[""]`（Go omitempty 丢空数组）、旧密码验证放行 not-fully-set-up、`temporary=true` 分路径（import 不可靠/REST 有效）。ui-05 §7.15/§7.15.1 重写指向新 SSOT；KEYCLOAK.md §6 加废弃指引。落地：hub session 层 + auth 端点 + middleware cookie 路径 + console `/user/login` + http cookie。**联调待开展**（跳过 gate 省 token） | shared/AUTH-ARCHITECTURE.md、ui-05 §7.15/§7.15.1、KEYCLOAK.md §6/§9、PLANS.md（认证行/O-25） |
| 28 | 修复 | 2026-11-11 | **"原型为准"声明矫正 + 组件 Tab 口径对齐**：§0 事实源声明原写"IA/页面/交互/视觉以原型为准"，但原型（2026-10-27 快照）已落后于已落地实现（11 扁平 Tab + BFF/会话认证 + 审计 Tab），改为"原型为早期交互参考、文档 + 真实实现为准、原型须补齐"；ui-03 §5.4 明确 7 Tab 收敛为待落地设计目标（现状 11，见 ui-08 §10.2），消除"7=已落地"误读；原型顶部契约注释补快照状态标注 | §0、ui-03 §5.4、`CONSOLE-UI-prototype.html` |
| 29 | 设计+实现 | 2026-11-25 | **平台管理导航重排（跨域判据）**：用户反馈"平台管理左菜单与页面展示不合理"。跨域对照（Keycloak Admin / GitHub Org Settings / AWS IAM）判据——管理对象平铺一级导航、Tab 只用于同一对象多切面、待办一等入口+角标。原型先落地：ADMIN_NAV 2→4 项（权限审批/用户与权限/审计日志/接入管理），pageAdminPerm 从 5 Tab 收窄为 3，新增独立审批页（左栏角标）与全局审计页；S5 不变量从"恒 5"表述为"恒 7"，约束语义（不随资源/用户行为增长）不变。文档同步：ui-03 §5.1.2、ui-05 §7.16 | ui-03 §5.1.2、ui-05 §7.16、`CONSOLE-UI-prototype.html` |
| 30 | 设计+实现 | 2026-11-26 | **管理域分类与单一导航源**：用户反馈"详情页小页签与左菜单重复、平台管理与流水线前置混在一起"。跨域判据（GitHub / GitLab / Rancher / AWS）——一个层级一个导航源、按治理对象分组。左栏管理域 4→9 项分「平台治理 6」（权限审批/用户与权限/认证设置/审计日志/平台设置/升级审批）+「交付前置 3」（接入管理/凭据管理/集群权限）；集群权限从孤儿页归位。删除 AdminPageHeader 的 8 项切换条（页内仅保留表单分段控件）；S5 从"恒 7"表述为"恒 12"。原型新增 5 个显式占位页（不造假数据）。文档同步 ui-03 §5.1.3、ui-05 §7.17 | ui-03 §5.1.3、ui-05 §7.17、`CONSOLE-UI-prototype.html` |
| 31 | 设计+实现 | 2026-12-02 | **接入目标 OS/架构只读事实列**：targets 表加「OS / 架构」列，数据源 = runner 身份帧（agent_info）上报的 `agent_os` / `agent_arch` / `agent_go_version`（hub `targets` 表新三列，此前帧内字段被丢弃）；**事实上报不可配置**——跨域裁定（K8s nodeInfo / Actions runner labels / Ansible facts 同款模式）：事实由 agent 探测上报 + 前端只读，用户配置的是约束/偏好；容器引擎类型不采集（CRI 抽象）。console `api/target.ts` + `AdminTargetsView.vue`；hub `RecordAgentInfo` 扩参落库；原型同步（mock `osarch` + 只读列 + infobar 边界说明）。权威：`shared/runner-reflux-spec.md`（已删档，git 历史可查） v6；落地记录 ui-11 N.1 | ui-11 N.1、ui-12 §6.3、`CONSOLE-UI-prototype.html` |

| 32 | 设计+实现 | 2026-12-09 | **接入管理 Runner 升级入口**：目标表动作补「升级」，仅在版本矩阵 `GET /package-versions.runner` 严格新于该行 `agentVersion` 时可点（主.次.修.构建戳逐段数值比较、fail-closed）；提交走 `POST /targets/:id/upgrade` 落 `pending_approval`，重复在途升级由台账查询拦截。纯判定抽 `src/utils/runnerVersion.ts`，console `target-smoke` 与三方 `prototype-contract-smoke` 增契约断言；原型目标表 / Runner Tab / 安装命令弹窗同步。**【2026-12-17 已随 S5 agent 通道退役而整体删除，见第 36 条】** | §接入管理 Runner 升级按钮基线、`CONSOLE-UI-prototype.html`、ui-12 |
| 33 | 设计+实现 | 2026-12-09 | **三处口径对齐 + 发布视图接真实数据源**：①权限页 Tab 化（用户 / 用户组 / 角色与绑定），原型移除多余「认证设置」页签；②发布视图改走 `GET /releases?scope=global&state=`（RolloutRun 灰度实体），hub List 回填 `pipelineRunId` 保住灰度控制台下钻，补「已暂停」一等筛选；③登录固定落地 `/dashboard`、服务树详情面板去冗余展开按钮。原型 / 设计文档 / 代码三方契约冒烟加断言 | §7.16、§7.6、`CONSOLE-UI-prototype.html`、ui-09 N-14 |
| 34 | 设计+实现 | 2026-12-09 | **审批身份语义落地（#36/#38）**：①运行视图「待我审批」接真身份——`phase=WaitingApproval` 自动下推 `assignee=me`（hub 与审批中心共用 `assigneePendingClause` 谓词，`assignee` 只收 `me`、其他值 400）；②Dashboard 三张待办卡 net-new（待我审批 / 失败运行近 24h / 暂停灰度），数量取真实 total、深链指向真实生效筛选、五态就地呈现；③「我发起的」身份归属——hub 新增 `pipeline_runs.triggered_by_sub` / `pipeline_approvals.requested_by_sub`（认证层注入、请求体不可声明），`initiated` 改按身份快照过滤；④自审按用户裁定豁免三类角色（等价全体审批人可自审），移除拦截改审计留痕 | ui-04 §6.4、ui-05 §7.6、ui-09 N-1/N-2、ui-12 §5.1、`CONSOLE-UI-prototype.html`、`shared/features/approval-assignee-identity.md`、`shared/features/run-initiator-identity.md` |
| 35 | 设计+实现 | 2026-12-11 | **玻璃质感视觉层（桌面端，glass-style-ui）**：四层材质分家（Z0 天光底+1.8% 纸纹 / Z1 安静阅读卡 / Z2 连续毛玻璃侧栏与顶栏 / Z3 表镜切割玻璃控件）；顶栏控件关 `backdrop-filter` 禁玻璃叠玻璃；补 4/8px 间距令牌、1px 45° 亮棱与 pointermove 追光、`100dvh` / `viewport-fit` / Reduce Transparency 与 prefers-reduced-motion 实底回退、内联 SVG 图标替换 Emoji、开源字体栈。事实源 `src/styles/tokens.css` + `src/layout/MainLayout.vue`，原型与 ui-07 §9.7 同步 | ui-07 §9.7、`CONSOLE-UI-prototype.html`、`src/styles/tokens.css`、`src/layout/MainLayout.vue` |
| 36 | 退役 | 2026-12-17 | **S5 agent 通道整体摘除（PLANS #41 / hub S5）**：runner 出站回连模型作废（hub gateway/WS/claim 已删，exec 成为唯一通道——hub 底座 Job 连目标侧一次性 task Job / ssh 脚本）。console 同步删除 `AgentOpsView.vue`、`AdminUpgradeApprovalsView.vue`、`api/agentOp.ts`、`utils/agentOp.ts`、`utils/runnerInstall.ts`、`utils/runnerVersion.ts`；`AdminTargetsView.vue` 去 Runner tab / enroll-token / join-bundle / install / upgrade / 心跳聚合，收敛为「目标登记 + 连接测试」；左栏「升级审批」移除（4 组 13 项 → 12 项）；`api/target.ts` 去 enrollToken/joinBundle。通用纯函数保留并迁中立命名：`parseSSERawEvent`→`utils/sse.ts`（运行/通知日志流复用）、`copyText`→`utils/clipboard.ts`（用户与权限页复用）。契约链同步：`prototype-contract-smoke` 契约 7 改为「无 agent 残留符号」正向断言、`contract-lib` NAV 映射去 upgrade-approvals、`target-smoke` 收敛为 copyText、`utils-pure-smoke` 去 agentOp 断言；删 `agent-op-smoke`。原型叙事改为 exec 唯一通道 + 新架构迁移声明。gate：typecheck/build/test(全绿) + contract:check PASS | §接入管理 Runner 升级按钮基线（历史）、`CONSOLE-UI-prototype.html`、ui-12、PLANS #41/#6 |
| 37 | 设计+实现 | 2026-12-18 | **玻璃质感视觉层修订（桌面端，glass-style-ui v2）**：①Z3 表镜控件补前景与底色令牌——`--glass-ctl-fg`（亮色次级 / 暗色一级色）与 `--glass-ctl-bg`（半透明），修正暗色下控件文字对比不足、以及不透明实底把 1px 亮棱衬成描边的问题；②降低透明度补用户入口——个人中心下拉新增「玻璃透明效果」开关，落 `<html data-glass="off">`、存储键 `sdp.console.glass`，与系统 `prefers-reduced-transparency` 取并集共用同一组实底回退，首屏由 `index.html` 内联脚本防闪；③输入框防缩放判据由视口宽度改为主输入方式（`pointer: coarse`），窄桌面窗口不再被放大输入框；④壳层间距令牌化（`--shell-row/pad-x/pad-y/gutter/icon`），清除 9 / 11 / 14 / 22 / 28 等随手数；⑤折叠按钮由文本字符改内联 SVG 双箭头，折叠态镜像指向「展开」；⑥主角数字统一为 32px / 字重 400——此前代码 32px/700、原型 30px/400、文档两处表述不一，按事实源与 §9.3 字号阶裁定。新增冒烟断言 2 条（玻璃开关存储键与属性、`index.html` 同步落 `data-glass` 及回退层级叠顺序）。gate：typecheck / lint / test / build / contract:check 全绿 | ui-07 §9.7-R1、`CONSOLE-UI-prototype.html`、`tokens.css`、`MainLayout.vue`、`useTheme.ts`、`utils/theme.ts`、`index.html`、`DashboardView.vue` |
| 38 | 治理 | 2026-12-18 | **features 文档维护规则改为双区制**：原「本文件只追加——禁止改写历史段落」铁律（2026-09-24 拆分时下放）把整份 feature 文件当档案，导致设计修订只能以「R1 / 修订」并列章节追加、正文保留被取代的旧表述，文件随迭代线性膨胀且读者需自行比对多轮才知现状。改为：**规格区**（正文各章节）就地改写以反映现状；**档案区**（ui-10 决策记录、ui-11 落地记录、各文变更历史）只追加。铁律真正要保的两件事转为显式硬约束：**章节号一经分配永久不变**、**改写前先检索机器引用**（console 仓 `scripts/*.mjs` 按文案与 `§N.x` 断言本目录文档）。本次落地：①ui-07 的 `§9.7-R1` 并入 `§9.7` 成单一现状描述（#37 所引 `§9.7-R1` 去向即 `§9.7`）；②console `ui-01`~`ui-09`、`ui-12` 与 shared 5 份 features 文件头同步换规则，`ui-10` / `ui-11` 保持只追加（档案区本职）；③根 README、PLANS 指针协议、console/index 的旧表述同步；④清除 #37 ④ 项中无消费方的 `--shell-pad-x` / `--shell-pad-y` / `--shell-gutter` 令牌（定义后从未被引用），壳层间距令牌收敛为 `--shell-row`（36px）与 `--shell-icon`（20px） | ui-07 §9.7、console `features/ui-01`~`ui-09`/`ui-12`、shared `features/`、README、PLANS、console/index、`tokens.css`、`CONSOLE-UI-prototype.html` |
| 39 | 治理 | 2026-12-18 | **按双区制合并并列修订章节**（#38 的落地续篇）：①ui-03 §5.1 族——S5 不变量原有四代并列表述（§5.1「恒 5」/ §5.1.2「恒 7」/ §5.1.3「恒 12」/ §5.1.4「恒 13，以本节为准」）收敛为 §5.1 一处现状（4 组 12 项条目表）+ §5.1.4 一张演进时间线；§5.1.2 / §5.1.3 降为决策记录（保留判据与实现落点，删重复条目表与各节内嵌变更历史）。②ui-05 §7.13–§7.17 标题去「只追加」过程标注；§7.13 ⑦ 删除被 §7.14/§7.16 取代的「用户与权限四块」与已退役的「Runner 安装/升级」；§7.14 M6 由被取代的五分区表改为指向 §7.16 的现状说明（保留「到期绑定清理」视图与「组件权限 Tab 升级」两条独立规格）；§7.16 表删「对应原五分区」列；文末「导航不变量修订」改为指向 ui-03 §5.1。③ui-09「附 A 补充」标题去过程标注。④**顺带修正代码-文档不一致**：左栏实为 4 组 **12** 项（#36 S5 退役已删「升级审批」），ui-03 §5.1.4、ui-05 文末、本文件 §0 基线三处仍写 13 项，全部对齐代码 `visibleGroups` 与原型 `NAV_GROUPS`。所有被引用章节号（§5.1.x / §7.13–§7.17 / §7.15.1 / M1–M6 / 附 A 补充）保留；CI 断言「5 个 Tab…」仍在 §7.16。ui-03 219 → 184 行 | ui-03 §5.1–§5.1.4、ui-05 §7.13–§7.17 与导航不变量、ui-09 附 A 补充、本文件 §0 左栏导航基线 |

### 变更历史 · 0.3 修订史原文（v1 → v4.5，逐条保留）

> **重设计范围（本次用户拍板）**：① 信息架构与导航 ② 总览 Dashboard ③ 组件详情 Tab 收敛 ④ 流水线创建/编辑/删除/更新（CRUD）全面设计 ⑤ 双主题视觉系统。
> 导航方向：**左栏极简固定导航（恒 5 项）+ 服务树独立页（懒加载）**；视觉方向：**明/暗双主题**。

> ⚠️ **v1 → v2 修订（用户反馈）**：初稿把 Org→Service→Component 资源树放进常驻左栏，用户否决——**组件会持续新增，左栏会无限变长且拖慢首屏**。本版修订为：**左栏只放数量恒定的全局导航**（+ 有界的"最近访问"，≤5），**服务树回归独立页**并做懒加载 / 服务端搜索 / 虚拟滚动；"任意资源直达"改由**全局搜索（⌘K）**承担。受影响章节：§1(S1)、§3、§4(R-1)、§5.1、§5.3、§7.1、§10、附 A(N-8/N-9)。

> ⚠️ **v2 → v3 修订（用户反馈「页面有很多冗余」）**：清掉两类冗余——① **评审说明污染产品 UI**（附 A 的依赖说明被渲染成 6 处界面文案，且与文档重复）；② **同信息多入口/多处渲染**。措施见 **§8.4**。原型的后端依赖说明统一收进顶栏「ⓘ 设计备注」开关（默认关闭）。受影响章节：§5.2、§7.2、§7.3、§7.5、§8.4、§10.4。

> ⚠️ **v3 → v4 修订（用户反馈「左边的菜单不需要 最近访问 / 流水线 / 发布」）**：左栏**再砍三项，收敛为恒 5 项** —— `总览 · 运行中心` / `服务树` / `用户与权限 · 接入管理`。

> ⚠️ **v4 → v4.1 修订（用户反馈「左边菜单运行中心移动到资源服务树菜单下方」）**：主区顺序改为 `总览 · 服务树 · 运行中心`，并**去掉「全局」「资源」两个分组标签**（调整后它们要么只剩单条目、要么语义不符）。条目数不变（恒 5）。详见 §5.1。
> （补注：旧文 §4 曾把这组命名为「工作台」—— 若日后要恢复标签，用**旧文既有名**「工作台」，不要新造词；本次去掉标签是因为下拉只剩 3 项且与"平台管理"已有明确分界。）

> ⚠️ **v4.2 修订**：**N-13 裁决 —— 运行中心视图的 URL 形态取 `?view=`（query），不用嵌套子路由**。论证（事实依据 → 双方钢人/反方 → 10 条判据 → 5 条硬约束 → 验证 gate → 回滚成本）见 **附 B**。受影响章节：§5.5、§7.6、§10.2、附 A(N-13)。

> ⚠️ **v4.3 修订**：**服务树节点删除的「前后端分工 + 逐层级联校验」裁决**。沉淀自一轮针对"删除判定权归谁"的**双向钢人论证**：结论 = **判定权威唯一在后端**，前端只负责"触发 + 渲染后端 verdict"，不持有任何数据判断逻辑。契约 = `DELETE /api/servicetree/:id`，级联不满足时返回 **`409 + {reasons:[...]}`**（逐层未清理清单）；前端把 `reasons` 直接渲染进"无法删除"弹窗。级联规则：组件需流水线+环境清零、服务需其下组件清零、Org 需其下服务清零，递归向上。论证与 10 条判据见 **附 C**；后端待补的依赖登记为 **附 A N-15**。受影响章节：§5.2、附 A(N-15)。（注：old 前端 `ServiceTreeManage.vue` 仅"增加"、无删除 UI；删除能力原只存在于后端 `DeleteServiceTreeById`，本次仅把前端 UX 与后端契约对齐。）

> ⚠️ **v4.4 修订**：**运行中心由三视图收敛为两视图（运行 / 发布），移除「流水线」视图**（用户反馈「运行中心页面去除流水线，只需要运行和发布」）。理由：流水线是**组件级资源**，其列表天然归属「组件详情 · 交付 · 流水线」；跨组件再单列一份 = 同信息多入口，且与"跨组件巡视运行/发布"不同层。**连带效果**：① N-13 的 `?view=` URL 形态裁决**对余下两视图继续有效**，附 B 保留为历史决策记录、其"三视图"框架被本次覆盖；② 附 A **N-3（缺全局 `GET /pipelines` 端点）随之消解** —— 不再有"全局流水线列表"这个消费面，流水线列表改走组件作用域 `GET /components/:id/pipelines`（已存在）；③ 运行实例呈现改为**以「流水线名称」为主标识 + 附「流水线ID(uuid)」**，点流水线名称弹窗看该流水线运行历史。受影响章节：§1(S2)、§2(E)、§4(R-2)、§5.1、§5.5、§6.1、§7.6、§8.4、§10.2、附 A(N-3/N-13)。（真实 console 代码 `src/constants/runCenter.ts` 当时尚未同步 —— **已于 同步为两视图**，见附 A N-13 备注与 附 B B.10。）

> ⚠️ **v4.5 修订**：**删除逻辑前后端联动原则延伸到流水线删除，消除文档自相矛盾**。v4.3 已裁决"服务树节点删除判定权唯一在后端、前端只触发 + 渲染 `409 + {reasons}`"（附 C / N-15）；但 §6.1 D1 与 §7.4 的流水线删除仍残留"前端预计算影响面 + 默认禁止删除"的旧前端判定写法，与本原则冲突。本次把流水线删除改为同一契约：前端只做**强确认（输入名称）→ `DELETE` → 渲染后端 verdict**，级联/残留判定全在后端 `DELETE /pipelines/:id` 事务内完成，契约登记为 **N-5**（同 N-15 模式）。受影响章节：§6.1（D1 + 异常分支）、§7.4、附 A(N-5)。原型 `deletePipelineModal` 旧"前端影响面"模式待随真实 console 一并改为后端 verdict（见 N-5 备注）。

> ⚠️ **合并修订（本轮）**：**本文合并旧 `CONSOLE-UI设计文档.md` 并以其章节号迁入；正文按原型对齐**。逐项：
> ① **两视图回写**：v4.4 只在通知层宣布"三视图→两视图"，正文 9 处仍写三视图；本轮全部回写为 **运行 / 发布 两视图**（原型 `RUN_VIEWS` 为两元素，已核对）。
> ② **主 Tab 6 → 7**：原型 `mainTabs` 实为 **7 项**（`环境` 已升为顶级 Tab，`配置` 不再含子 Tab）。v3 的"6 主 Tab + 2 组子 Tab"作废。
> ③ **筛选枚举按原型**：运行 = 全部 / 运行中 / 失败 / **待我审批**；发布 = 全部 / 进行中 / **已暂停** / 成功。原 §7.6 的"运行含成功、发布含待审批/失败、刻意无已暂停"作废。
> ④ **「已暂停」升为一等状态**：原型 `PH` 含 6 态（含 `paused ⏸ 已暂停`），发布数据含 `phase:'paused'` 行；原 §7.6“刻意没有已暂停”的结论作废，改为**后端依赖**（需 `GET /releases?scope=global&state=paused`）。**原型 `NOTE['runs-releases']` 第 2 条已于 同步修正**（改为“已暂停已是本原型的一等状态；后端端点待补”），原“实现版刻意未提供”的表述作废；同条第 1 条“hub 无全局发布端点”亦按 N-3（全局 `/releases` CRUD 已落地）一并改写。
> ⑤ **旧文合并**：`CONSOLE-UI设计文档.md` 删除；其 §1.1 / §1.2 / §2 / §6.0 / §6.2 / §7.9 / §8.2 / §9 / §10.1–10.3 / 附 A / 附 B 按**原号**迁入本文（见 §0.1）。
> ⑥ **文件名**：`CONSOLE-UI重设计文档.md` → **`CONSOLE-UI-DESIGN.md`**（不再有"重设计"，因为已无"旧设计"可对照）。

> ① **删「最近访问」**：它仍是"随用户行为变长的列表"，属于 v2 没清干净的尾巴（与"左栏条目数恒定"自相矛盾）；高频组件的 1 击直达改由 **⌘K 搜索（≤2 步）** 单独承担。
> ② **删「流水线」「发布」两个顶层菜单**：它们是**资源的两个视图**，不是导航目的地；跨组件浏览**并入「运行中心」**（v3 时为 运行 / 流水线 / 发布 三视图；**v4.4 起为 运行 / 发布 两视图**，流水线列表归属「组件详情 · 交付 · 流水线」），左栏只保留一个"跨组件巡视"入口。
> 受影响章节：§1(S1/S2/S5)、§2(E)、§4(R-1/R-2)、§5.1、§5.1.1、§5.5、§7.1、§7.2、§8.4、§10.2、附 A(N-3/N-10/N-11)。

> **左栏导航基线**：左栏固定为 **4 组 12 项** —— 工作台（总览 · 服务树 · 运行中心）· 权限与审计（用户与权限 · 权限审批 · 认证设置 · 审计日志）· 接入与环境（接入管理 · 集群权限 · 凭据管理）· 平台运维（平台管理台 · 平台设置）。S5 不变量的核心是「条目数与资源规模解耦」，此处的 12 是固定功能入口数，不是随资源增长的上限。平台管理台入口页保留为全景聚合，各域同时是左栏实项。事实源 = `src/layout/MainLayout.vue:visibleGroups`；原型 `NAV_GROUPS` 与 `scripts/prototype-contract-smoke.mjs` 已逐字对齐。条目表与演进时间线（5 → 7 → 12 → 13 → 12）见 [ui-03 §5.1 / §5.1.4](./features/ui-03-information-architecture.md)，本条只做摘要。

> **服务树页形态基线**：服务树页（`/service-tree`）固定为 **一棵树 + 页内搜索框**——不设「树 / 制品库」视图切换、不设组织下拉（按树过滤）。树本身列出全部组织，点选组织节点即切换「当前组织」；搜索框走服务端搜索，输入即查且不需要展开树。制品检索不占服务树页第二视图：组件级制品在组件详情「制品」Tab，跨组件检索以组件制品 Tab 的「查看全局制品库 →」独立页为入口（真实代码独立页未落地，属既有缺口；见 ui-12 附 A N-29）。事实源 = `src/views/ServiceTreeView.vue`；`scripts/service-tree-smoke.mjs` 有防回归断言。ui-12 §6.2 正文「入口：服务树页第二视图」及任何「树 / 制品库切换」「组织下拉」表述均为历史版本，以本条为准。

> **【已退役·2026-12-17 S5】接入管理 Runner 升级按钮基线**： runner 出站回连通道整体摘除后，本基线描述的「安装命令 / 操作记录 / 升级」动作、版本矩阵比对、agentVersion 列均已从 console 源码与原型同步删除（`AdminTargetsView.vue` 收敛为目标登记 + 连接测试），相关契约断言亦从 `target-smoke` / `prototype-contract-smoke` 移除。以下原文仅作历史留档，**不代表现行行为**：接入管理目标表每行动作为 **安装命令 / 操作记录 / 升级**，升级按钮常驻、按版本可用性置灰并在悬停说明原因；Agent 版本列在可升级时带「可升级」标记。期望态 = `GET /package-versions.runner`（hub 版本矩阵人工维护的 channel head，不扫 registry latest），观测态 = 该行 `Target.agentVersion`（runner 身份帧自报）。比对按 `主.次.修.构建戳` 逐段数值比较，只有期望态**严格大于**观测态才开放；相等 / 回滚 / `dev` / 空值 / 无法解析一律禁用（fail-closed），裸 SemVer 与带构建戳 imageTag 主次修相同视为同版本。提交走 `POST /targets/:id/upgrade` 落 `pending_approval`，已有在途升级时不再重复申请。

> **三方一致性生成基线**：机械枚举（运行中心视图 key、组件详情 Tab key、左栏导航分组）不再靠人工同步，改为从 console 源码单向生成。生成链 = `scripts/contract-lib.mjs` 提取 → `contract/console-contract.json` 快照 → 原型与设计文档的 `@sdp-contract` 生成块；`pnpm contract:sync` 写入，`pnpm contract:check` 逐层核对。生成块内手改即 FAIL；原型领先于实现的探索项写在生成块外并标 `PLANNED`。`prototype-contract-smoke.mjs` 把生成链纳入三方契约，console CI 与 docs CI 各自执行，console 侧 pre-commit 亦执行。事实源仍为 `src/`，本文 §0 的层级声明不变。

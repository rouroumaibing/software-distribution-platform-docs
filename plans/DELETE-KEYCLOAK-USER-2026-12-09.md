# Hub 补齐用户 / 用户组删除能力设计（平台管理面生命周期）

> **来源**：`console/features/ui-05-page-layouts.md` §7.14 M1「用户与组管理」（平台产品能力，用户/组全生命周期）；`shared/ACCOUNT-PERMISSION-MODEL.md` §5.3（主体键 = token `sub` / 组路径）与 §14（D3 重估：hub 经 KC Admin 代理提供目录）；`permission.ts` `directoryApi.users/groups`；pytest 仓 `docs/automation/business-scenario-plan.md` N8 是**下游受益方之一**，不是本设计动机。
> **权威关系**：行为规格以本文档为准；状态由 `plans/PLANS.md` 维护；页面规格以 ui-05 §7.14 M1 为准（`/org:` 组只读禁令同源于此）；主体语义以 `shared/ACCOUNT-PERMISSION-MODEL.md` §5.3 为准。
> **状态**：**hub + console 代码已落地，本地 gate 全绿**；云上真删与 token 失效窗口【未运行验证】。pytest 清理仍为软禁用，升级硬删除另立一轮。
> **范围**：hub 目录代理补用户与用户组两条 DELETE 路由（含组删除 handler）、修复级联装配；console 补 `directoryApi` 删除方法与页面删除入口；pytest 清理待上述 gate 通过后另行升级硬删除。**不做**：org-scoped 删除路径的行为变更、`/org:` 载体组删除、自审与高危自保护规则。

## 1. 问题诊断（真源消解）

平台管理页的用户与组管理（ui-05 §7.14 M1）已落地新建、启停、重置密码、成员增删，但**用户与用户组都没有删除**。这不是为自动化用例补的口子，而是账号生命周期本身缺一环：建错的用户、废弃的组无法从管理面清掉，残留身份还会继续持有 hub 权限绑定与活动会话。

| 层 | 代码事实 | 结论 |
| --- | --- | --- |
| 产品规格 | ui-05 §7.14 M1 定义「用户与组管理」，其端点清单列到 `GET/POST` users/groups、`PUT` 用户与成员、`DELETE` 组成员，**无用户删除与组删除**；`/org:` 组禁建/禁改/禁删由该节明确 | **需求缺口**：页面生命周期不完整，且删除必须保留 `/org:` 禁令 |
| console 页面 | `AdminDirectoryView.vue` 用户行动作原有「重置密码 / 启停」（:166-169），组行动作原有「成员」（:190-193）；`permission.ts` 的 `directoryApi.users` / `directoryApi.groups` 原无 `remove` | **前端缺口**：页面无法下发删除 |
| KC client | `internal/keycloak/client.go:387` `Client.DeleteUser`、`:319` `Client.DeleteGroup` 均已实现，404 由 `mapAdminStatus` 映射 `ErrNotFound` | 底层删除能力**已在位** |
| handler | `keycloak_directory.go:477` `DeleteOrgUser`、`:553` `DeleteOrgGroup` 已实现「级联清理 + KC 删除 + 204」，但均为 org-scoped 语义（按 org+group 名解析、保护 `admins` 子组） | 业务删除逻辑**已在位**，但目录代理的顶层组无对应 handler |
| **路由** | `RegisterRoutes` 原只挂 `DELETE /users/:id` 与 `DELETE /organizations/:org/groups/:group`；目录代理命名空间只有 `DELETE /keycloak/groups/:id/members/:userId` | **缺口 ①**：缺 `DELETE /keycloak/users/:id` 与 `DELETE /keycloak/groups/:id` |
| **级联装配** | `cmd/hub/main.go` 目录代理构造原未接 `.WithCascade(...)`；`grep WithCascade` 仅 handler 定义处 + catalog/component 两处 → 三个 repo 为 nil，`cascadeClearForSubject` 静默跳过 | **缺口 ②**：既有两条删除路径的生产级联也未生效，属既存缺陷 |
| 权限 | 目录代理挂平台组，`RequirePlatformPermission(ActionUserManage)`；与现有用户/组写端点一致 | 无需新增权限动作 |
| pytest | N8 原写「hub 无删除端点」部分失真：能力已在位，缺的是路由与装配；清理侧当前 `enabled:false` 软禁用 | **受益方**：本次能力落地后，后续单独一轮把软禁用升级为硬删除 |

**修正后的问题陈述**：平台管理面需要删除用户与用户组（生命周期完备 + 清掉残留 grant），hub 底层 KC 删除与 org-scoped 删除逻辑已在位，但（a）目录代理命名空间缺用户/组两条 DELETE 路由（组删除还缺顶层组 handler），（b）级联装配未接通。pytest 动态账号清理是同一能力缺口的受益方，不构成设计动机。两条一起收口。

## 2. 目标行为契约

### 2.1 `DELETE /api/v1/keycloak/users/:id`

| 项 | 契约 |
| --- | --- |
| 请求 | `DELETE /api/v1/keycloak/users/:id`，无 body；`id` = KC 用户 id（= token `sub`，非用户名） |
| 权限 | 平台组 + `user:manage`，与建号/改号/组成员管理一致；KC 未配置时整组不挂载 |
| 删除序列 | ① `cascadeClearForSubject(ctx, "user", id)` 清 platform bindings + component bindings + sessions（best-effort）→ ② `kc.DeleteUser(ctx, id)` → ③ 204 |
| 级联失败 | 沿用 `cascadeClearForSubject`：单项失败不阻断 KC 删除（错误被 `_` 丢弃）；理由=主体已删则残留 grant 无身份可匹配，但需审计可见（§4） |
| 不存在 | KC `ErrNotFound` → `failDirectory` 映射 404；重复删除第二次 404（非幂等 204），调用方须把 404 当作「已不存在」的成功语义 |
| 路由复用 | 与 `DELETE /users/:id` 指向同一 handler（`DeleteOrgUser`）；两条路径只是命名空间别名，禁止复制第二份删除逻辑 |

### 2.2 `DELETE /api/v1/keycloak/groups/:id`（新增 handler）

| 项 | 契约 |
| --- | --- |
| 请求 | `DELETE /api/v1/keycloak/groups/:id`，无 body；`id` = KC 组 id（`GetGroup` 用的同一 id） |
| 组路径保护 | 复用已有守卫 `assertMutableGroup`：一次 `GetGroup` 同时拿 `Path` 与挡 `/org:` 前缀 → 403（`ui-05 §7.14 M1`：组织载体组禁删，服务端强制，不只靠 UI 隐藏）；错误码沿用既有 35 |
| 级联键 | 主体键用**组路径**而非组 id：`cascadeClearForSubject(ctx, "group", path)`——与 `DeleteOrgGroup` 用 `"/"+org+"/"+group` 及 `ACCOUNT-PERMISSION-MODEL` §5.3 一致 |
| 删除序列 | ① `assertMutableGroup`（GetGroup + `/org:` 校验）→ ② 级联清 bindings/sessions（best-effort）→ ③ `kc.DeleteGroup(ctx, id)` → ④ 204 |
| 不存在 | `GetGroup` 或 `DeleteGroup` 返回 `ErrNotFound` → 404；重复删除第二次 404 |
| 与 org 删除路径的区别 | `/organizations/:org/groups/:group` 按 org+组名解析、保护保留子组 `admins`；本路由按 id 解析、保护 `/org:` 顶层载体组。两者共用 `cascadeClearForSubject`，不共用 handler（解析维度与保护对象不同） |
| 权限 | 同 2.1：平台组 + `user:manage` |

### 2.3 级联装配修复（实施时修正了一处设计假设）

| 项 | 契约 |
| --- | --- |
| 装配点 | `cmd/hub/main.go` 目录代理构造处改为 `NewKeycloakDirectoryHandler(kcAdmin).WithCascade(platformBindRepo, bindingRepo, session.NewRepository(gdb)).RegisterRoutes(platformGroup)` |
| **设计假设修正** | 设计初稿写「三个 repo 在该位置均已构造」**不成立**：`platformBindRepo`、`bindingRepo` 在 main.go 作用域，但 `sessionRepo` 只在 `auth_setup.go:42` 的 `setupBFFAuth` 局部函数内构造，main.go 取不到。`session.Repository` 只是 `*gorm.DB` 的无状态薄包装（`NewRepository(db) = &Repository{db: db}`），故在装配点用同一 `gdb` 新建实例——语义等价、无共享状态风险 |
| dev/无级联 | `WithCascade` 为可选注入；单测用 `directoryRouter` 不注入，保持既有测试可独立运行 |
| 双路径一致 | `/keycloak/users/:id` 与 `/users/:id` 共用 handler，级联行为天然一致 |

### 2.4 console 页面下发

| 项 | 契约 |
| --- | --- |
| API 封装 | `permission.ts` `directoryApi.users.remove(id)` / `directoryApi.groups.remove(id)`，分别 `DELETE /keycloak/users/${id}` / `DELETE /keycloak/groups/${id}`，直接返回 `http.delete` promise（204 无 body，404 交由调用方判定） |
| 页面入口 | `AdminDirectoryView.vue` 用户行动作增「删除」（在「重置密码 / 启停」之后），组行动作增「删除」（在「成员」之后） |
| 确认门 | 删除不可逆，共用单个 Modal：输入用户名 / 组名逐字 trim 相等才启用「确认删除」；现有 `window.confirm` 只用于启停、重置密码、移成员，不足以承载硬删 |
| 404 幂等 | `isAxiosStatus(e, 404)` 视为「已不存在」，关弹窗 + 刷新目录 + 提示；其余错误 `apiErrorMessage(e)` toast |
| `/org:` 组 | 组行已有「系统管理」标记；该行不渲染删除入口，与服务端 403 双闸 |
| 失败态 | KC 代理不可达时目录区整块隐藏，不伪装空数据（ui-05 §7.14 M1） |

### 2.5 pytest 侧受益（下游，本轮不改码）

| 步骤 | 现状 | 后续 |
| --- | --- | --- |
| 账号清理 | `PUT /keycloak/users/:id {enabled:false}`，禁用账号残留需巡检 | hub gate 通过后改 `DELETE /keycloak/users/:id`，404 视为幂等成功 |
| 断言 | 清理失败告警不静默 | 新增「删后该 id 从 `GET /keycloak/users` 消失」独立核对 |
| 夹具 | `autotest_` 前缀防重跑冲突 | 前缀保留作审计，巡检责任降级 |

## 3. 实施改点清单（均已落地）

| 仓 | 文件 | 实际改动 | 验收 |
| --- | --- | --- | --- |
| hub | `internal/permission/handler/keycloak_directory.go` `RegisterRoutes` | 增 `rg.DELETE("/keycloak/users/:id", h.DeleteOrgUser)` 与 `rg.DELETE("/keycloak/groups/:id", h.DeleteGroup)` | 路由契约测试绿 |
| hub | 同文件 `assertMutableGroup` | 签名由 `bool` 改为 `(keycloak.Group, bool)`，一次 GetGroup 兼顾守卫与级联键；两处成员调用点改 `if _, ok := ...; !ok` | `go test ./internal/permission/handler/...` 绿 |
| hub | 同文件新增 `DeleteGroup` | `assertMutableGroup` → cascade(group, path) → `kc.DeleteGroup` → 204；用户删除复用 `DeleteOrgUser` | 行为单测绿 |
| hub | `cmd/hub/main.go` | 加 `internal/session` import；目录代理构造接 `.WithCascade(platformBindRepo, bindingRepo, session.NewRepository(gdb))` | `go build` + `go vet` 绿 |
| hub | `internal/permission/handler/keycloak_directory_test.go` | `want` 增两条路由；新增用户删 204/404（双路由）、组删 204/404/403（`/org:`，且 KC 删除不发生） | `go test ./...` 全绿 |
| console | `src/api/permission.ts` | `directoryApi.users.remove` / `groups.remove` | typecheck + smoke |
| console | `src/views/admin/AdminDirectoryView.vue` | 用户/组行增删除动作 + 共用输入名确认 Modal + `/org:` 行隐藏 + 404 幂等刷新 | typecheck + build + smoke |
| console | `scripts/platform-perm-smoke.mjs` | 增 5 条删除契约断言（两条 API 路径、确认门 disabled、404 幂等、`/org:` 隐藏） | 26/26 通过 |
| docs | 本文件 + `plans/PLANS.md` | 定位改为平台管理面生命周期；记录实施期两处真源修正；PLANS 状态更新为已落地 | 指针可达、无死链 |
| pytest | 下游，本轮不改 | hub gate 后再把清理从软禁用升级硬删除 | 另立一轮 |

> swagger 注解未补（两条 DELETE 为既有 handler 复用 + 一个同型 handler，注解风格待统一时一并处理）；若补，按 `swag init -g cmd/hub/main.go -o docs`，类型引用只用短包名（跨 service 包类型名须唯一）。

## 4. 验证 gate（实测结果）

- **hub**：`go build ./...`、`go vet ./...`、`go test ./...` 全绿；`gofmt -l` 对三个改动文件零输出。
- **路由契约**：`want` 含两条新路由；`/keycloak/users/:id` 与 `/users/:id` 共用 `DeleteOrgUser`（同一 handler 方法引用，测试双路由均 204）。
- **删除行为单测**：用户删 204（双路由）/404；组删 204/404/403（`/org:` 组删后 stub 中仍在，证明 KC 调用被守卫挡住）；无级联依赖仍 204（best-effort 分支）。
- **级联行为【验证降级】**：设计初稿要求「stub 注入三个 fake repo 断言各被清一次」——实施期发现三个依赖是**具体类型**（`*repository.PlatformRoleBindingRepository` 等，非接口），且仓内无 sqlite 依赖与 DB 测试先例，注入 fake 成本与收益不匹配。实际采用：① main.go 级联接线由代码审查 + `WithCascade` 全仓 grep 确认（装配点唯一）；② `cascadeClearForSubject` 的 best-effort 语义由「不注入仍 204」单测覆盖。**未做到**的是「cascade 调用次数」的自动化断言，在此如实标注，不冒充通过。若要补，正解是把三个 repo 依赖抽成接口再注入（独立重构，另立条目）。
- **console**：`vue-tsc --noEmit` 通过；`vite build` 通过；12 个 smoke 脚本退出码全 0，其中 `platform-perm-smoke` 由 21 增至 26（新增 5 条删除契约断言）。**注**：pnpm 依赖预检在本环境触发 workbuddy store 冲突（`ERR_PNPM_EIO`），按项目约定绕过 pnpm 直接调用本地 `node_modules/.bin` 与 `node scripts/*`。
- **云上真跑**【未运行验证】：KC 真删除 + 已签发 token 失效窗口（`shared/AUTH-ARCHITECTURE.md` 的 `notBefore` 语义）+ 页面真删用户/组后目录与权限同步消失；本设计不把本地静态结论当 PASS。

## 5. 双向钢人论证

| 决策点 | 正方（最强） | 反方（最强） | 裁决与推翻条件 |
| --- | --- | --- | --- |
| 设计动机定为平台管理面生命周期，而非 pytest | ui-05 §7.14 M1 是产品权威，页面已建用户/组却不能删；pytest 只在动态账号清理一侧受益，写成 pytest 专属会把页面需求掩盖 | 从 pytest N8 切入更聚焦，改动面小，容易验收 | **改为平台能力定位**：N8 只作受益方记录。推翻条件：用户裁定本期只服务自动化测试，页面删除另立条目 |
| 用户组删除与用户删除同批做 | 同根因（目录代理缺 DELETE 路由 + 级联未装配），KC client 已有 `DeleteGroup`；分开做会留下「能删用户不能删组」的半截生命周期 | 组删除涉及路径主体键与 `/org:` 保护，比用户删除复杂，混在一起扩大改动面 | **同批做但独立 handler**：组按 id 解析、按 path 级联、挡 `/org:`；复用 `assertMutableGroup` 避免守卫漂移。推翻条件：实施时发现路径主体键与绑定表不一致 → 停下上报 |
| 保留两条用户删除路径共用 handler | 目录代理 API 对称性与 org 用户管理语义各有来源，共用 handler 零逻辑漂移，成本仅一行路由 | 两个 URL 做同一件事是 API 冗余，调用方易困惑 | **保留**：后续可 deprecate 一条。推翻条件：console 与 pytest 统一到单一路径后 |
| console 删除入口本轮一并实现（原设计写「只写设计，另起一轮」） | 用户明确要求「全部开发代码落地」；后端有能力、页面无入口的半截状态正是本设计要消除的缺口 | 原设计以改动面为由推迟前端，提前实现可能越界 | **一并实现**：用户指令覆盖了原裁定的前置条件。推翻条件：用户再次收窄范围到仅 hub |
| `/org:` 组在服务端也挡 403 | ui-05 §7.14 M1 明确禁删；只靠 UI 隐藏挡不住 API 直调 | 前端已隐藏入口，服务端重复校验增加一次 GetGroup 往返 | **双闸**：主体键是路径，删错组会连带清掉组织 RBAC 绑定，代价高。推翻条件：组织组改为平台统一治理、不再经目录代理 |
| 硬删除确认门用输入名，不用 `window.confirm` | 删除不可逆且会连带清绑定/会话；输入名能挡误点 | 与现有启停/重置密码交互不一致，增加管理员操作步骤 | **输入名确认**：对齐不可逆操作护栏（九对账第 7 项）。推翻条件：产品裁定统一用 confirm |
| 级联验证降级（未注入 fake 断言调用次数） | 三个 repo 是具体类型、无 DB 测试先例，注入成本高；行为语义已由 best-effort 单测与装配审查覆盖 | 缺调用次数断言 = 级联是否真的执行没有自动化证据，只能靠人审 | **如实标注降级**：不把代码审查冒充测试通过；补测正解是抽接口（独立重构）。推翻条件：出现级联失效导致的残留 grant 实例 |

## 6. 已知边界与不做

| 项 | 裁定 | 理由 |
| --- | --- | --- |
| org-scoped 两条删除路径 | 行为不变 | 服务组织管理语义；本次只补目录代理命名空间，避免双路径语义漂移 |
| `/org:` 载体组删除 | 403，不做 | ui-05 §7.14 M1 禁令；组织组由 orgsvc 管理，不作 RBAC 主体 |
| 删除自审 / 删除最后一个 platform-admin | 不在本设计 | 高危自保护属独立产品裁定（需明确「谁不可删」），另立条目 |
| 硬删除不可逆确认门 | console 侧输入名确认；pytest 侧仅 `autotest_` 前缀自动删 | 人工删号与测试账号清理风险不同，分场景处理 |
| token 即时失效 | 依赖 KC 语义 | KC 删除后已签发 token 的失效窗口由 `notBefore` / session 清理共同决定【未运行验证】，不强承诺「删除即刻全端失效」 |
| swagger 注解 | 本轮不补 | 两条 DELETE 为既有 handler 复用 + 一个同型 handler；注解风格统一时一并处理 |
| N8 原表述 | 更正而非删除 | 保留编号便于追溯；pytest 文档已从 pytest 视角写「hub 已有删除端点」，无需再改 |

## 7. 变更历史

| 日期 | 变更 |
| --- | --- |
| 2026-12-09 | 首次成文：真源消解修正 N8（删除能力已在位，缺路由别名 + 级联装配），定义 `DELETE /keycloak/users/:id` 契约与级联装配修复。 |
| 2026-12-09 | 修订定位：需求源改为 ui-05 §7.14 M1 平台用户/组生命周期，pytest 降为下游受益方；补 `DELETE /keycloak/groups/:id`（含 `/org:` 保护、路径级联键）与 console API/页面删除入口设计；钢人论证与验证 gate 同步扩展。 |
| 2026-12-09 | 代码落地：hub 两条 DELETE 路由 + `DeleteGroup` handler（复用 `assertMutableGroup`）+ `WithCascade` 装配 + 行为单测；console 两条 `directoryApi.remove` + 输入名确认 Modal + 404 幂等 + 5 条 smoke 断言。记录实施期两处真源修正（session repo 作用域、级联 fake 注入不可行）与验证降级；本地 gate 全绿，云上真跑待验。 |

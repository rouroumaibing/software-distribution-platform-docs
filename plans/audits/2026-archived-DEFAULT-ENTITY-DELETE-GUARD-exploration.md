# 探索记录 — 三类默认实体删除保护

> **状态**：已归档（设计结论已迁 `shared/features/default-entity-delete-guard.md`）。
> 本文件是后续实现与回归的唯一事实来源。探索期不写自动化代码。
> 探索方式：静态探索（读 hub / console 源码），因为本次是代码行为改造而非接口契约录制。

## 0. 探索对象

| 项 | 内容 |
|---|---|
| 用例来源 | 用户口头需求：默认组织 default、默认用户组 admin、默认平台权限绑定 admin，前端删除置灰 + hub API 拦截 |
| 环境 | 本地 main HEAD；hub `e65356c` / console `0b64f31` / runner `51f7846`（探索时） |
| 探索方式 | 静态源码探索 + 现有单测结构核对 |
| 探索人 | AI |

## 1. 三类实体删除链路（回显原文 + 行号）

### 默认组织 default
- 判定真源：`internal/org/models/org.go:51-53` → `func DefaultOrg() *Org { return &Org{Name: "Default", Slug: "default"} }`
- 删除入口：`internal/org/handler/org.go:37-39` `rg.DELETE("/orgs/:id", h.Delete)`（挂在 admin 路由组，已有平台守卫）
- handler：`org.go:86-97` `uuid.Parse(c.Param("id"))` → `h.svc.Delete(id)` → 204
- service：`internal/org/service/org.go:225-242` `OrgService.Delete(id)` → 权限注释（路由层已完成）→ `s.orgRepo.Delete(id)`（软删）
- **缺口**：service 层无"是否默认组织"校验，任意 org id 可删。
- 可拿到的判定数据：`OrgService.Get(id)`（org.go:198）→ `*models.Org`（含 Slug）。

### 默认用户组 admin
- 判定真源：`internal/permission/service/bootstrap.go:30` → `const builtinAdminGroup = "/admin"`；`:173-184` bootstrap 绑定 `(SubjectTypeGroup, "/admin")`。
- 删除入口：`internal/permission/handler/keycloak_directory.go:121` `rg.DELETE("/keycloak/groups/:id", h.DeleteGroup)`
- handler：`keycloak_directory.go:354-364` → `assertMutableGroup(c)` → `h.kc.DeleteGroup(id)` → 204
- 现有保护：`assertMutableGroup`（`:336-348`）只挡 `strings.HasPrefix(g.Path, "/org:")`（错误码 35），**不挡 `/admin`**。
- **缺口**：顶层 `/admin` 组可删；删掉后 bootstrap admin 失去主组。
- 可拿到的判定数据：`assertMutableGroup` 已 `GetGroup(id)` 返回 `keycloak.Group`（含 `Path`）——判定零额外调用。

### 默认平台权限绑定 admin
- 判定真源：`bootstrap.go:173-184` → `EnsureBuiltinPlatformRBAC` 写入 `(SubjectTypeGroup, builtinAdminGroup, adminRole.ID)`。
- 删除入口：`internal/permission/handler/platform_binding.go:31` `rg.DELETE("/platform-role-bindings/:id", h.Delete)`
- handler：`platform_binding.go:67-78` → `h.svc.Delete(id)` → 204
- service：`internal/permission/service/platform_binding.go:163-168` → `store.GetByID(id)` → `store.Delete(id)`，**无任何保留校验**。
- **缺口**：bootstrap 默认绑定可被解绑，解绑后 bootstrap admin 失去平台权限（重启会由 EnsureBuiltinPlatformRBAC 补回，但窗口期内失效）。
- 可拿到的判定数据：`store.GetByID` 返回 `*models.PlatformRoleBinding`（含 `SubjectType` / `SubjectID`）。

## 2. 与推测的差异表

| # | 推测 | 实际 | 证据 | 判定 |
|---|---|---|---|---|
| 1 | 三类默认实体已有系统保护 | 只有组织载体组(`/org:`)、`admins` 子组、`IsSystem` 角色有保护，三条默认实体全部 unprotected | keycloak_directory.go:342/593、platform_role.go:141、org.go:225 | 推测不成立 |
| 2 | 删除保护集中在 handler 层 | 角色用 service 层（platform_role.go:136-152），组织/绑定也是 service 层，仅组在 handler 层（已有 GetGroup） | 同上 | 推测不成立 |

## 3. 隐含前提清单

| # | 类别 | 要求 | 获取方式 | 是否已验证 |
|---|---|---|---|---|
| 1 | 环境 | hub/console 本地 main 工作区干净 | git status | 是 |
| 2 | 判定 | 组织靠 slug、组靠 path、绑定靠 subject | 代码真源 §1 | 是 |
| 3 | 错误码 | KindOrg=03 / KindPermission=10，格式 `ERR.<mod><http><seq>` | common/errors.go:45-58,116-121 | 是 |
| 4 | 测试 | hub 用 go test + stub；console 用 node smoke 脚本直读源码 .ts | platform_binding_test.go:13-63、platform-perm-smoke.mjs:4-5 | 是 |
| 5 | 样式 | 全局 tokens.css 由 main.ts:6 引入；`.link:disabled` 先在 PipelineVersionPanel.vue:313 | grep | 是 |
| 6 | 三方一致 | 本次改 src 但不改枚举/路由 key，无需 contract:sync；仍在 plans/ 落文档不碰生成块 | console AGENTS.md | 是 |

## 4. 本次探索未覆盖

- 真实删除 API 的运行时行为：留到 Phase 5 部署后 curl 验证（当前部署的镜像是上一轮构建，不含本次改动）。
- 非默认实体的回归删除：单测覆盖 + 部署后不实际删除真实数据（避免破坏环境），靠单测保证。

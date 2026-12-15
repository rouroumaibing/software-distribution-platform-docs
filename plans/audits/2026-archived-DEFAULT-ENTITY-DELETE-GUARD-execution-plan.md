# 执行方案 — 三类默认实体删除保护

> **状态**：已归档（设计结论已迁 `shared/features/default-entity-delete-guard.md`）。
> 事实来源：`plans/audits/2026-archived-DEFAULT-ENTITY-DELETE-GUARD-exploration.md`。本方案不重复探索结论，只引用。

## 0. 核心结论（结论先行）

对三类默认实体（default 组织 / `/admin` 组 / `(group,/admin)` 平台绑定）做**前后端双拦截**：hub 在 service/handler 层按代码真源判定并返回 403，console 对对应删除按钮置灰 + title 说明且不下发请求。以单测 + 冒烟脚本 + 构建 gate 为验收闭环，部署后 curl 只验证"默认返回 403 / 自定义不误伤"（不真实删除生产数据）。

## 1. 用例总览

| 用例 ID | 名称 | 依赖 | 优先级 |
|---|---|---|---|
| UC-01 | 默认组织 default 不可删 | 无 | P0 |
| UC-02 | 默认用户组 /admin 不可删 | 无 | P0 |
| UC-03 | 默认平台绑定 (group,/admin) 不可解绑 | 无 | P0 |
| UC-04 | 非默认实体仍可删（回归） | 无 | P0 |
| UC-05 | 前端三处按钮置灰且不下发 | 无 | P0 |

## 2. 用例步骤拆解

### UC-01 默认组织
- 操作：在 `OrgService.Delete` 内，先 `Get(id)` 拿 org；`Slug == "default"` → 返回 `DomainError(KindOrg, 403, 1, ...)`。
- 断言：默认组织删除返回 `ERR.03403001`；repo.Delete 未被调用；非默认组织删除成功。
- 来源：真源 `models.DefaultOrg()`；错误码 `common/errors.go` ERR.<mod><http><seq>。

### UC-02 默认用户组
- 操作：`assertMutableGroup` 在 `/org:` 判定后追加 `g.Path == "/admin"` → 403（新 seq 38）。
- 断言：`DELETE /keycloak/groups/:id` 对 `/admin` 返回 403 且 stub 中组仍在；`/team-a` 仍 204。
- 来源：真源 `builtinAdminGroup`；先例 `TestDeleteGroup_SuccessAndGuards`。

### UC-03 默认平台绑定
- 操作：`PlatformBindingService.Delete` 内 `store.GetByID` 后判 `SubjectType=="group" && SubjectID=="/admin"` → 403（seq 26）。
- 断言：默认绑定解绑返回 `ERR.10403026`（403）；store.Delete 未调用；自定义主体解绑成功。
- 来源：真源 `EnsureBuiltinPlatformRBAC`；先例 `TestPlatformBindingDelete_MapsMissingTo404`。

### UC-04 回归
- 断言：三类 service/handler 对自定义对象均放行（204 / Delete 被调用）。与 UC-01~03 同测表内的反例分支。

### UC-05 前端置灰
- 操作：
  - `AdminOrgsView.vue:96` 删除链接：`o.slug === 'default'` → disabled + title，click 早退。
  - `AdminDirectoryView.vue:261`：`g.path === '/admin' || isOrgCarrier(g)` → disabled + title，click 早退（组织载体组从"隐藏"改为"置灰"？否——保留隐藏，只对 `/admin` 置灰；见 §4b-2）。
  - `AdminBindingsView.vue:120`：默认绑定 → disabled + title，click 早退。
- 断言：冒烟脚本直读源码确认三处条件与 class 存在；构建通过。
- 来源：`PipelineVersionPanel.vue:313` `.link:disabled` 先例。

## 3. 运行前提清单

| # | 类别 | 要求 |
|---|---|---|
| 1 | 环境 | 四仓本地 main 工作区干净 |
| 2 | hub gate | `make swagger-check`（未改注解，预期无变化）+ `go vet/build/test` + 契约 gate |
| 3 | console gate | `pnpm contract:check && lint && typecheck && test && build` |
| 4 | 部署 | 不上报为本次必做——用户要求是"改代码 + API 检查"，构建部署按用户后续指令；若部署则 curl 验证 |

## 4. 待确认项

无（判定口径全部来自代码真源，置灰方式来自用户明确指令）。

## 4b. 已采用的默认假设（D 类）

见缺口分析 §6-7：默认绑定只判主体不判角色；前端 `/admin` 置灰、组织载体组仍隐藏（不一致但尊重用户"置灰"指令与既有先例并存）。

## 5. 完成判据

- hub：三类删除拦截单测全绿 + 非默认回归绿；`go vet/build/test` 通过。
- console：冒烟脚本断言三类置灰 + `pnpm test/build` 通过。
- 部署（如执行）：默认实体 API 返回 403、自定义实体不误伤、前端按钮置灰可见。

## 6. 成员关系不可变（同一身份锚点的延伸）

三类默认实体不能在成员维度被绕过：删掉 `/admin` 组、解绑 `(group,/admin)` 平台绑定后，仍可从组成员或组织归属侧面拆掉同一 bootstrap 身份。两者共用「身份锚点不可变」公理，按同一「hub 拦截 + 前端置灰 + 冒烟钉死」模式实现。

| 关系 | hub 拦截 | 判定维度 | 错误码 | 前端置灰 |
|---|---|---|---|---|
| `/admin` 组成员 | `assertMutableGroup` 在 `RemoveGroupMember`/`AddGroupMember` 挡在 KC 调用前 | 组 path == `/admin`（沿用删组同一守卫与文案，覆盖增删移三类变更） | `ERR.10403038` | 成员弹窗"移出"链接置灰，`removeMember` 早退 |
| bootstrap 组织归属 | `OrgMemberService.Unbind` 先 `GetByID` 再判 | `group` + `/admin` + `default` 组织 + `admin` 角色，四维全中才算锚点 | `ERR.03403003` | 归属弹窗"移除"链接置灰，`removeOrgBinding` 早退 |

只读侧（列组成员、列归属）均放行，保证选择器与列表可展示。非锚点（其它组、其它组织、member 角色）与查不到的行按幂等放行。单测覆盖两类拦截 + 回归分支；`scripts/platform-perm-smoke.mjs` 直读源码钉死判定函数、模板置灰与函数早退。

# ORG-ALL-SCOPE：组织"All 级别"作用域设计

> **状态**：已落地（hub `org_members.org_id` 可空 + 授权期展开，console 同款判定）。

## 0. 结论

组织维度的"全部组织权限"采用 **all-org 通配作用域行 + 授权期展开**：`org_members.org_id`
改为可空，`NULL` = All 级别行。授权（orgs / orgAdmins 维度解析）在读取时把 All 行展开为
**当前全部组织**，新建组织自动覆盖——绝不逐组织物化成员行。

## 1. 需求与判定

1. 创建用户 / 用户组弹窗须选择组织，默认 default（创建即落归属）。
2. 用户列表中 admin 的组织维度显示为 All（全部组织）。
3. admin 用户 / 用户组须持有全部组织权限——增加 All 级别。

第 3 条是根源（能力模型），第 1、2 条是其创建路径与显示面。admin 的组织身份是
bootstrap 身份锚点的一部分（`/admin` 组 claim + 平台绑定 + 组织归属三处投影），
任一处断开即自锁，因此 All 行与 default 行同样纳入不可解绑保护。

## 2. 跨领域对照与选型

| 领域 | 全域权限建模 | 启示 |
|---|---|---|
| Kubernetes RBAC | `ClusterRoleBinding` 一条顶层绑定，不随 namespace 增长 | 作用域升级，不物化 |
| GCP IAM | org/folder 级绑定按层级继承，新建 project 自动覆盖 | 授权期解析 + 继承 |
| AWS IAM | `Resource: "*"` 通配 + Organizations SCP | 通配，撤销/覆盖语义天然正确 |
| MySQL | `GRANT … ON *.*` vs 逐库 GRANT | `*.*` 自动覆盖新建库 |
| Windows AD / Unix | Domain Admins / wheel | 平台管理员定义在资源维度之外 |
| 多租户 SaaS | platform-admin 租户通配 | 超管不做逐租户插行 |

共识：**通配作用域 + 授权期解析**。反面模式（每组织一行 + 创建钩子回填）存在三类缺陷：
新建组织漂移（钩子漏一次就缺权）、回收需枚举（删行 N 条）、种子依赖创建时序。
注：平台权限动作词表（`console:overview:view` / `org:org:manage` 等）是具体命名，仓库内
并无 `admin:*:*` 通配实现；本设计引入的是**组织维度**的通配，不动动作词表。

## 3. 数据与实现映射

| 层 | 落点 |
|---|---|
| 模型 | `OrgMember.OrgID *uuid.UUID`（NULL = All 行）；`IsAllOrg()` |
| 种子 | `OrgService.EnsureDefaultOrgWithAdmin` 幂等补 `(group,/admin, NULL, admin)` All 行；default 行保留 |
| 解析 | `OrgMemberRepository.ResolveForSubjects` 命中 All 行 → `expandAllOrgScope` 合成每个现有组织的行（scope 角色前置，中间件首条去重使其压过同组织显式行）；All 行本身不出现在解析输出 |
| 保护 | `OrgMemberService.Unbind`：All 行锚点 = group `/admin` + role admin + org NULL，403 `ERR.03403003`；default 行锚点保护不变 |
| 边界 | Bind API 仍要求 orgId 非空——All 行只由 bootstrap 注入，UI 不可手工授予（最小安全面） |
| 前端 | `isAllOrgMembership`（orgId 缺失）；用户/组列表与归属弹窗显示 `All（全部组织）`；`isDefaultAdminMembership` 同时覆盖两种锚点形态 |
| 原型 | 创建弹窗组织下拉（默认 default）、All chip、mock all 行 |

## 4. 已采用的默认假设（D 类，交付后可修正）

1. **需求 2 解读**：用户列表 / 归属弹窗中 admin 的组织显示为 All（全部组织）——All
   能力的显示面；未发现独立的"组织过滤下拉"。
2. **All 行不做 UI 授予**：仅 bootstrap 注入；如需"平台管理员可给任意主体授予 All"，
   在 Bind API 放开 orgId 校验并加专用确认门，属后续增量。
3. **左栏组织导航**：admin 经解析获得全部组织后，左栏"组织"组会列出每个组织的
   工作台入口（能力如实呈现）；若要收敛为单个"全部组织"入口，属 UI 打磨增量。

## 5. 完成判据

- hub：All 行展开单测（合成行 / 无 All 行原样 / 角色透传）+ All 锚点 403 单测 +
  非 admin 主体 All 行放行单测；`go vet/build/test` 全绿。
- console：冒烟断言 isAllOrgMembership、All chip 三处渲染入口、创建弹窗默认组织
  与绑定落点；`pnpm test`、typecheck、build 全绿。
- 部署后：All 行解绑 403；`userinfo.orgAdmins` 对含 All 行的管理员返回所覆盖的全部组织
  （`/org/dashboard` 守卫判据随 console#14 路由下线而移除）。

## 6. 变更历史

| 日期 | 变更 | 触发 |
|---|---|---|
| 2026-12-25 | §5 部署后判据：移除「`/org/dashboard` 守卫通过」（路由已下线），改为 `userinfo.orgAdmins` 返回全量覆盖组织 + All 行解绑 403 | docs#8：原判据引用 console#14 已下线路由，不可执行 |

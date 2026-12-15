# 三类默认实体删除保护（设计事实）

> **状态**：已落地（hub 拦截 + console 置灰；探索/执行方案已归档至 `plans/audits/2026-archived-DEFAULT-ENTITY-DELETE-GUARD-{exploration,execution-plan}.md`）。
> 四类流向：A = AI 可自取 | B = 只能人提供（不允许假设）| C = 只能运行时发现 | D = 可假设并标注
> 本文件独立成文件，不合并进 exploration / execution-plan。

## 1. 流程步骤拆解

| # | 步骤 | 需要的输入 / 前提 | 输入由谁产生 | 结果怎么验证 | 缺口？ |
|---|---|---|---|---|---|
| 1 | 判定三类默认实体 | 默认组织的 slug、默认组 path、默认绑定主体 | 代码真源 `DefaultOrg()` / `builtinAdminGroup` / `EnsureBuiltinPlatformRBAC` | 判定函数单测 | 无（真源明确） |
| 2 | 前端删除按钮置灰 | 三类对象的字段（slug / path / subjectType+subjectId） | 列表 API 已返回 | 冒烟脚本断言 + 部署后页面 | 无 |
| 3 | hub API 拦截 | 删除入口的实体对象 | service/handler 已能拿到 | go test + 部署后 curl 403 | 无 |
| 4 | 放行非默认实体 | 自定义实体 | 存量流程 | 回归用例 | 无 |

## 2. 真源消解（已裁定项，不入缺口表）

| 项 | 真源 | 裁定 |
|---|---|---|
| 默认组织判定 | `internal/org/models/org.go:51` `DefaultOrg()` → `{Name:"Default", Slug:"default"}` | slug == `default` |
| 默认用户组判定 | `internal/permission/service/bootstrap.go:30` `builtinAdminGroup = "/admin"`；`keycloak_directory.go:342` 现有 `/org:` 保护先例 | KC 组 path == `/admin` |
| 默认平台绑定判定 | `bootstrap.go:173-184` `EnsureBuiltinPlatformRBAC` → `(group, /admin) → 内置 admin 角色` | subjectType=group && subjectId=`/admin` |
| 错误码分配 | `common/errors.go:45` KindOrg=03 / KindPermission=10；`ERR.<mod><http><seq>` | 新增 seq 见 §6 |
| 禁用态样式 | `PipelineVersionPanel.vue:313` `.link:disabled{opacity:.35;cursor:not-allowed}`；`tokens.css:256` `.btn:disabled` | 复用 `/` 新增同类 class |

## 3. 缺口表

| # | 缺口 | 维度 | 类型 | 影响 | 处理 | 状态 |
|---|---|---|---|---|---|---|
| 1 | 三类"默认"判定口径 | 业务术语与技术字段对齐 | A | 无 | 真源已裁定（§2） | 已解决（真源） |
| 2 | 后端拦截放 handler 还是 service | 代码模式 | A | 无 | 组织/绑定放 service 层（绕过 handler 也挡住）；组放 handler 层（已有 assertMutableGroup 先例） | 已解决（先例） |
| 3 | 前端置灰是隐藏还是 disabled | 期望值来源 | B | 不阻塞 | 用户明确"置灰"= disabled + title 说明，不是隐藏 | 已明确（用户指令） |
| 4 | 自定义实体是否仍可删 | 完成判据未来场景 | A | 无 | 回归用例必须覆盖，防止过度拦截 | 已解决 |
| 5 | 部署后真实 API 行为 | 状态本身 | C | 不阻塞 | Phase 5 curl 验证；先按代码真源实现 | 转探针 |

## 4. B 类集中提问

无阻塞性 B 类。用户指令已明确三类对象、置灰方式、前后端双层拦截，判定口径全部有代码真源。

## 5. 回填台账

| 暴露的问题 | 该归入 §2 哪个维度 | 是否新增检查项 |
|---|---|---|
| org/service 原无测试文件，且依赖具体 `*OrgRepository` 无法 stub（DryRun 不返回行） | 测试基础设施 / 代码模式 | 新增：写 service 层守卫单测前，先确认依赖是否为接口；非接口则按 `PlatformBindingStore` 先例抽窄接口，勿依赖 DryRun 测分支 |
| 改 AdminDirectoryView 删除链接条件后，既有冒烟断言 `v-if="!isOrgCarrier(g)"` 失配 | 产出物验收 / 契约回归 | 新增：改 view 模板条件后，全仓 grep 冒烟脚本里的对应正则断言，同步精确更新（不放宽） |
| 抽窄接口时漏掉 `List` 的可变参数 `...func(*gorm.DB)*gorm.DB`，局部 `go build ./internal/org/...` 通过但 `go build ./...` 在 cmd/hub 暴露 | 质量门对账 | 新增：改公开接口签名后必须跑**全量** `go build ./...`（含 cmd 消费方），局部包编译不足以证明集成 |
| console 串行 gate 里 `pnpm build` 偶发 exit 1，单独/串行复跑 rc=0 | 环境故障归因 | 新增：瞬时失败先串行复跑取新假设，不放宽 gate；此次判为并发瞬时故障 |

## 6. 已采用的默认假设（D 类）

| # | 假设内容 | 默认取值 | 何时确认 |
|---|---|---|---|
| 1 | 默认平台绑定判定按 subject（group + `/admin`），不额外校验角色是否内置 | 只判主体 | 交付汇总 |
| 2 | 前端置灰用 disabled + title 提示，保留行可见（不隐藏）——与现有"组织载体组隐藏"策略不同，因为用户明确要"置灰" | disabled | 交付汇总 |

## 7. B/D 类裁决记录

| # | 项 | 类型 | 裁决 | 最强正方 | 最强反方 | 裁决依据 / 推翻条件 |
|---|---|---|---|---|---|---|
| 1 | 默认绑定只判 subject 不判角色 | D | 采用 | bootstrap 唯一写入 `(group,/admin)`；人工再加的 `/admin` 绑定也是默认 admin 主体，一并保护符合"默认 admin 不可解绑"语义 | 若用户手工给 `/admin` 加临时角色绑定，会被连带保护、无法解绑 | 推翻条件：出现"需对 /admin 绑定临时角色再解绑"的真实场景 |
| 2 | 前端置灰而非隐藏 | D | 采用 | 用户原话"置灰"；保留可见便于理解为何不可删 | 现有组织载体组用隐藏，`/admin` 组置灰会造成两种策略并存 | 推翻条件：用户改口要求统一隐藏 |

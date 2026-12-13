# 内置身份改名：admin 组 / admin 角色 / viewer 角色

平台内置身份从三套前缀不一的命名统一为 `admin` 体系。新安装由 realm JSON + SQL seed + hub 启动播种自动得到新名；**已有安装不自动迁移**，须按本文手工收敛，否则开鉴权后平台管理面恒 403。

## 1. 改名映射

| 实体 | 旧 | 新 | 载体 |
|---|---|---|---|
| Keycloak 组 | `/sdp-admin`（group `sdp-admin`） | `/admin`（group `admin`） | realm JSON `groups` + user `groups` |
| Keycloak realm role | `platform-admin` | `admin` | realm JSON `roles.realm` + user `realmRoles` |
| hub 平台角色 | `platform-admin` | `admin` | `platform_roles.name` |
| hub 平台角色 | `sdp-viewer` | `viewer` | `platform_roles.name` |
| hub 平台绑定主体 | `group:/sdp-admin` | `group:/admin` | `platform_role_bindings.subject_id` |
| console L1 守卫 | `roles.includes('platform-admin')` | `roles.includes('admin')` | `router/index.ts` + `MainLayout.vue` |

内置用户名 `admin` 不变。组件角色 `component-*` 带作用域前缀，不在本次范围。

## 2. 新安装（无需额外操作）

- realm：`keycloak-realm-configmap.yaml` 已含 role `admin`、group `/admin`，且 bootstrap user `admin` 挂 `admin` role + `/admin` 组。
- DB：`09_rbac_multiorg.sql` 种 `admin` / `viewer` 两角色与 `group:/admin` 绑定；不导该 SQL 时，hub 启动的 `EnsureBuiltinPlatformRBAC` / `EnsureBuiltinPlatformViewerRole` 也会幂等种出同样结果。

## 3. 已有安装迁移（必须手工）

> **前置警告**：`--import-realm` **不覆盖已存在的 realm**。仅重装 chart 不会改掉已有 realm 里的 role / group 名，也不会重挂 user。必须按 3.1 在 Keycloak 里改名，再按 3.2 收敛 DB。两步缺一即开鉴权后恒 403。

### 3.1 Keycloak 侧（`sdp` realm）

1. `Realm roles` → `platform-admin` → Rename 为 `admin`（role id 不变，已持有该 role 的用户自动跟随）。
2. `Groups` → `sdp-admin` → Rename 为 `admin`。groups mapper 为 `full.path=true`，改后 token 的 `groups` claim 变为 `/admin`。
3. 确认 bootstrap 用户 `admin` 仍在 `admin` 组、`admin` realm role 下（role rename 自动跟随，group rename 亦跟随成员）。
4. 重新登录一次，确认 `/api/v1/userinfo` 返回 `roles` 含 `admin`、`groups` 含 `/admin`。

### 3.2 数据库侧（先 `pg_dump` 备份）

在事务内按自然键改名，不用固定 UUID：

```sql
BEGIN;

-- 幂等守卫：新名已存在时先停手人工核对，避免唯一键冲突后半途而废。
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM platform_roles WHERE name = 'admin' AND org_id IS NULL)
     AND EXISTS (SELECT 1 FROM platform_roles WHERE name = 'platform-admin' AND org_id IS NULL) THEN
    RAISE EXCEPTION 'both admin and platform-admin exist; resolve manually before rename';
  END IF;
END $$;

-- 角色改名（org_id IS NULL 的内置角色，名字全局唯一）。
UPDATE platform_roles SET name = 'admin'  WHERE name = 'platform-admin' AND org_id IS NULL;
UPDATE platform_roles SET name = 'viewer' WHERE name = 'sdp-viewer'    AND org_id IS NULL;

-- 绑定主体改名：claim 逐字匹配，必须与 3.1 的组 rename 保持一致。
UPDATE platform_role_bindings SET subject_id = '/admin'
 WHERE subject_type = 'group' AND subject_id = '/sdp-admin';

COMMIT;
```

改名后跑一次 hub 启动播种：它按新名 `admin` / `viewer` 查得到角色、按 `group:/admin` 查得到绑定，不会重复插入；若查不到才补种（即原库完全没有内置角色时的自愈）。

### 3.3 验收

- console 用 `admin` 登录，`/admin/*` 可进入（L1 守卫读 `userinfo.roles` 含 `admin`）。
- 平台绑定页能解析 `group:/admin` 主体；原有绑定仍生效。
- `platform_roles` 含 `admin` / `viewer` 各一行（`org_id IS NULL`），无 `platform-admin` / `sdp-viewer` 残留。

## 变更历史

- 2026-12-13：内置身份统一为 admin 体系；`sdp-viewer` 补齐 Go 启动播种，消除代码播种与 SQL seed 的角色集漂移。

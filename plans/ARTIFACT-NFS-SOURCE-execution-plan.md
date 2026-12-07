# ARTIFACT-NFS-SOURCE — 执行方案（execution-plan）

> 日期：2026-12-07 | 依据：同目录 exploration / gap-analysis + 用户 B 类答复（chart 建预置静态 PV/PVC；Go 仅补 `.store-id` 比对与原子创建；DB 落 platform_settings 同表新 key + 受限写方法；首启锁复用 coordination 租约）。

## 1. 改动面总览

| 仓 | 文件 | 改动 |
| --- | --- | --- |
| hub | `internal/artifact/storage/local.go` | `ensureStoreID` 原子化（O_EXCL create + 败者重读；空文件恢复；Sync 后 close） |
| hub | `internal/platform/models/setting.go` | 新常量 `SettingKeyArtifactFsIdentity = "artifact_fs_identity"` |
| hub | `internal/platform/setting_store.go` | 受限访问器 `LoadArtifactFsIdentity(db)` / `SaveArtifactFsIdentity(db, id)`（CAS insert-if-absent + 回读校验；key 钉死常量，不暴露通用 Put） |
| hub | `cmd/hub/wire.go` | `wireArtifactStorage` 增身份依赖（SettingStore + gdb + coord）；filesystem 分支接 `ensureFsStoreIdentity` 决策函数 |
| hub | `cmd/hub/main.go` | `settingStore` 构造前移；传 coord/gdb |
| hub | 测试 | local_test 并发原子创建收敛；wire 决策函数四状态 + 租约等待闭包测试 |
| hub chart | `values.yaml` | `artifact.source: pvc`；`artifact.nfs.{server,path,storage,pvName,mountOptions}` |
| hub chart | `templates/artifacts-pvc.yaml` | source 分治：pvc=现状（动态供给+RWO fail-fast）；nfs=预置静态 PV+PVC（volumeName 绑定、RWX、Retain、helm.sh/resource-policy: keep、mountOptions 可控）；nfs 缺 server/path fail-fast |
| hub chart | `deployment-hub.yaml` | 零改动（claimName 两态同名） |
| pytest | `common/config_models.py` | `ArtifactNfsConfig` 文档语义更新（pv_name 语义 = chart PV 名锚定） |
| pytest | `TestCase/ssh/test_deploy_sdp.py` | 删外部 PV apply；nfs 组合改 --set artifact.source/nfs.*；新增 `ensure_nfs_utils` + `check_artifact_nfs_real_mount`（真实 mount 预检） |
| docs | `shared/features/object-storage-switch.md` | §6/§7/§12/§16/§17/§18 现状更新 + §19 变更历史 |
| console / runner | — | 零改动 |

## 2. 关键语义

- **chart**：source 仅在 driver=filesystem 且 pvcEnabled=true 时生效；source=nfs 渲染 1 个静态 PV（`<nfs.pvName|component>-artifacts-nfs`，storageClassName: ""，mountOptions 默认 vers=4.1/hard/timeo=600/retrans=2）+ 1 个静态 PVC（`<component>-artifacts`，volumeName 绑定，RWX）——多副本共享同一 PVC，不做动态供给、不按副本建卷。RWO×多副本 fail-fast 只挂在 source=pvc。PV 加 `helm.sh/resource-policy: keep`：release 卸载不删 PV 对象（数据真身在 NFS 服务端）。
- **Go 身份校验决策**（`ensureFsStoreIdentity`）：DB 有记录 ≠ 文件 id → Fatal；DB 读错（非 not-found）→ Fatal；无记录 → coord==nil 直接 CAS 保存，否则有界等待（≤30s，1s 步进）：记录出现 → 比对；本实例持集群租约 → CAS 保存；超时 → Fatal（fail-closed）。CAS 冲突（已存在且值不同）→ Fatal。
- **运行时切换**：仍限 S3，本任务不动 Switchable/admin 路径。
- **预检**：保留 2049 TCP 探测（快速失败）→ `ensure_nfs_utils`（mount.nfs 存在性，缺失 yum/apt 安装，仍缺 fail 不 SKIP，对齐 ensure_node_tools 先例）→ `check_artifact_nfs_real_mount`（真实 mount→写探针→umount，失败信息带行动指引）。集群节点 nfs-utils 覆盖交收敛断言（D4 已登记）。

## 3. 断言清单（期望值来源 = 真源文档 / 既有先例）

| # | 断言 | 来源 |
| --- | --- | --- |
| A1 | 并发 NewLocal 同 root → 所有实例 StoreID 一致，文件仅一份 | 竞态语义（§7） |
| A2 | DB 记录 ≠ 文件 id → 返回错误 | §7 |
| A3 | DB 无记录 + 单实例 → CAS 写入后幂等重跑 | §7 + 幂等铁律 |
| A4 | DB 无记录 + 多实例 → 持租约者写入，等待者读到一致记录 | 用户裁定（首启锁=coordination 租约） |
| A5 | helm template source=nfs → PV+PVC 各 1、volumeName 绑定、mountOptions 注入、多副本不触发 RWO fail | chart 契约 |
| A6 | helm template source=pvc 回归 → 现状产物不变（动态 PVC、fail-fast 仍在） | 回归保护 |
| A7 | source=nfs 缺 server/path → helm template fail | fail-fast 先例（artifacts-pvc fail 语句） |
| A8 | pytest 收敛断言：PVC Bound 且 volumeName == config pv_name | 既有 get_artifacts_pvc |

## 4. 运行前提 / 验证 gate

- hub：`/usr/local/go/bin/go build ./... && go vet ./... && go test ./... && gofmt -l`。
- chart：`helm lint` + `helm template` 三态（pvc 默认 / nfs / pvcEnabled=false）。
- pytest：`ruff check` + `pytest --collect-only`（配置冒烟）。
- 【未运行验证】真实 mount 预检、NFS 环境端到端、SaveArtifactFsIdentity 的 PG CAS（本地无 PG/sqlite 测试基座；SQL 为单条 OnConflict DoNothing + 回读，部署期验证）。

## 5. 明确不做

- 不新增 driver、不改 `Store` 接口、不改业务路由。
- 不动 nfsServer（形态 B ganesha）模板与 values。
- 不加 podSecurityContext/fsGroup values（UID/权限落文档风险节，D6）。
- 不做迁移搬字节（真源 §2.2 已裁定）。

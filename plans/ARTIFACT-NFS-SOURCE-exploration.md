# ARTIFACT-NFS-SOURCE — 探索记录（exploration）

> 任务：chart 增加 `artifact.source: pvc|nfs` 与 `nfs.server/path`（静态 PV/PVC），部署脚本补 nfs-utils 与真实 mount 预检，Go 侧补 `.store-id` DB 比对与原子创建。不新增 driver、Store 接口零改动。
> 日期：2026-12-07 | 状态：静态探索（本地代码 + 设计文档 + 部署用例），运行时探针随 Phase 3 冒烟补记。

## 1. 真源消解结论（已裁定项，来源标注）

| 事项 | 裁定 | 来源 |
| --- | --- | --- |
| 默认后端 = 文件系统，不新增第三种 driver | 已定 | docs/shared/features/object-storage-switch.md §1 |
| `.store-id` 启动自检须与 DB 记录比对，不一致拒绝启动 | 已定未实现 | 同上 §7；`local.go` storeIDFile 注释明示"cross-restart consistency … layered on by the wiring" |
| 运行时切换只针对 S3（admin profile driver 固定 s3） | 已定 | 同上 §12/§13 |
| 历史制品字节不迁移 | 已定 | 同上 §2.2/§16 |
| 多副本 filesystem 须 RWX；RWO×多副本 chart fail-fast | 已定 | 同上 §6/§17 + `artifacts-pvc.yaml` 模板 fail |
| NFS 上 fsync 后 rename / .tmp 同盘 / 大量小文件 runner 先打包 | 已定 | 同上 §6/§8 |
| chart 只在 hub 侧（runner chart 无制品挂载） | 本次探索确认 | runner chart grep `artifact` 无 PVC/volume |

## 2. 现状事实（代码位置与行为）

### hub Go 侧
- `internal/artifact/storage/local.go`
  - `storeIDFile = ".store-id"`、`tmpDirName = ".tmp"`；`NewLocal`：MkdirAll root/.tmp → OpenRoot → `ensureStoreID` → `probeWritable`。
  - **`ensureStoreID` 非原子**（L87-102）：`ReadFile` 不存在 → `uuid.NewString()` → `rfs.WriteFile`（O_CREATE|O_TRUNC 语义）。多副本同时首启：两副本各生成不同 UUID，后写覆盖先写，持有内存 id ≠ 盘上 id。空卷（错挂/unmount 后重挂空）→ 静默生成全新 id 开新库，无 DB 侧拦截。
  - `Local.StoreID()` 已暴露 id（wire.go L127 启动日志在用）。
- `cmd/hub/wire.go` `wireArtifactStorage(cfg)`（L73-138）：driver=filesystem|s3 分支；filesystem 分支建 Local + Check + 日志。**签名只收 cfg，无 DB**。
- `cmd/hub/main.go`：gdb 在 L289（`wireArtifactStorage`）之前已打开（L240 起已在用）；`settingStore := platform.NewGormSettingStore(gdb)` 在 L338（**在 artifactWire 之后**，接线时需把 SettingStore 构造提前或就地构造）。admin profile 在 L349 起 Load 后经 Switchable 覆盖 bootstrap。
- `internal/platform/setting_store.go`：`SettingStore{Get/Put}` + Gorm 实现；`models/setting.go` 仅 `SettingKeyChangeWindow` 一个常量（新 key 加常量即可，platform_settings 表 AutoMigrate 已有）。

### hub chart（build/hub/charts/software-distribution-platform-hub）
- `values.yaml` `artifact` 段：driver/localRoot/pvcEnabled/publicUrl/maxSize/signSecret/storage/storageClassName/sharedStorageClassName/accessModes/s3.*/encKey/nfsServer.*（形态 B ganesha，默认关）。
- `templates/artifacts-pvc.yaml`：`pvcEnabled` 时建动态 PVC（storageClassName 取 shared|storage）；fail-fast：多副本 + filesystem + 无 RWX → fail。
- `templates/deployment-hub.yaml`：`pvcEnabled` 时挂 `artifacts` → `<localRoot>`，claimName `<component>-artifacts`。
- `templates/nfs-server.yaml`：形态 B nfs-ganesha（本任务不动）。

### pytest 部署用例（TestCase/ssh/test_deploy_sdp.py，3079 行）
- 已有 artifact_nfs 组合（`_run_deploy` 的 `artifact_nfs=True` 参数，四命名组合之一，与 db×registry 正交）：
  - `check_artifact_nfs_reachable`（L714）：部署节点 → NFS server:2049 **TCP 探测**（bash /dev/tcp），不是真实 mount。
  - `apply_artifact_nfs_pv`（L731）：kubectl apply **外部静态 PV**（vers=4.1/hard/timeo=600/retrans=2，Retain，apply 前先删旧 PV）。**chart 接管静态 PV 渲染后此函数成为同名冲突源，须切换/删除**。
  - `get_artifacts_pvc`（L772）：收敛断言读 PVC 绑定态。
  - config.yaml 已有 `artifact_nfs: server/path/storage/pv_name`（192.168.0.96:/data/nfs/sdp-artifacts，pv_name=sdp-artifacts-nfs）。
- 无 nfs-utils 检查、无真实 mount 预检。`ensure_node_tools`（L2239）是工具预检先例（command -v → 缺失自举安装 → version 验收，缺失即 fail 不 SKIP）。
- StorageClass 预检先例（L2653，A-sc）：helm_extra_sets 指定 SC 而集群没有 → 确定性早失败。

### 环境事实
- 部署节点经 SSH 执行（1.92.124.255），与集群同 VPC；部署节点是否即集群节点未确认（NFS 组合预检只依赖部署节点可达性，kubelet 挂载发生在集群节点）→ 集群节点 nfs-utils 覆盖问题见缺口表。

## 3. 与设计文档的差异 / 未接线项
1. §7 第 2 条（`.store-id` 与 DB 比对）**未实现**——代码只有文件级自检。
2. §6 供给形态 A 描述为"客户已有 RWX → PVC 直接挂载"，未覆盖"chart 渲染静态 NFS PV/PVC"的产品化形态（当前由 pytest 用例外部 apply 承担，非产品能力）。
3. `ensureStoreID` 原子性：文档未提及多副本首启竞态。

## 4. 前提清单（运行前提）
- Go gate：`go build/vet/test + gofmt`（hub 仓）；chart gate：`helm lint + helm template`；pytest gate：ruff → collect。
- 【未运行验证】NFS 真实 mount 行为（vers=4.1、root_squash、属主 UID）留 Phase 3/部署期验证；本地 kind 无 NFS 服务端。

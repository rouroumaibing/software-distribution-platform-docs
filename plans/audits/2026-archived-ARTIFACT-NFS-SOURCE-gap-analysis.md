# ARTIFACT-NFS-SOURCE — 缺口分析（gap-analysis）

> 日期：2026-12-07 | 真源消解已完成（见同目录 exploration.md §1），下表只列真源无法回答的项。

## 1. 缺口表（四类分流）

| # | 缺口 | 类 | 分流 / 处置 |
| --- | --- | --- | --- |
| G1 | "NFS用静态pv/pvc…**不建pvc**" 与"静态 pv/pvc"字面冲突：source=nfs 时 chart 建（volumeName 绑定的静态 PVC，不走 StorageClass 动态供给）还是完全不建 PVC（引用 existingClaim）？ | B | 集中提问（阻塞：是——决定 chart 模板形态与 deployment 引用方式） |
| G2 | `.store-id` DB 记录落点：platform_settings 新 KV 键 vs 专表/专列 | D | 默认 = platform_settings 新键（真源 §7 只说"与数据库记录的 store id 比对"，未定形态；platform_settings 是既有 KV 真源、表已 AutoMigrate） |
| G3 | DB 比对失败语义：文件缺 + DB 有记录 / 文件与 DB 不一致 / DB 读失败，三种是否全部 Fatal 拒启 | D | 默认 = 全部 Fatal（fail-closed：身份校验无法完成即拒绝写制品；hub 本就把 PG 当硬依赖） |
| G4 | 预检层次：部署节点 nfs-utils + 真实 mount 是否足够，要不要加集群内 probe Pod 覆盖 kubelet 节点 nfs-utils | D | 默认 = 部署节点两层预检（nfs-utils 存在性 + 真实 mount/umound），集群节点覆盖交收敛断言（Pod 卡 ContainerCreating 时失败信息带 nfs-utils 行动指引）；不建 probe Pod |
| G5 | chart 接管静态 PV 渲染后，pytest `apply_artifact_nfs_pv` 外部 PV 与 chart PV 是否同名冲突 | A | 推导：同名（config pv_name 与 chart PV 名可对齐）→ pytest 组合改为只 helm --set artifact.source/nfs.*，删除外部 apply（保留 config 项作 --set 值来源） |
| G6 | source=pvc 现有 fail-fast（RWO×多副本）在 source=nfs 下豁免；pvcEnabled 与 source 的组合矩阵 | A | 推导：driver=filesystem+pvcEnabled=true 才看 source；nfs 恒 RWX 不 fail；s3 时 pvcEnabled=false 与 source 无关 |
| G7 | NFS 预检真实 mount 的 mountOptions 与 chart values 的关系（预检用哪份参数） | D | 默认 = 预检读 config.yaml 的 artifact_nfs 段（server/path 已有），mountOptions 固定 vers=4.1/hard/timeo=600/retrans=2（与现 PV 模板一致）；chart values `artifact.nfs.mountOptions` 默认同款 |

## 2. 数据流推演（关键三问）

- `.store-id` 比对的输入"DB 记录"：由谁产生 → 首启原子创建后由 wiring 写入（G2 落点）；怎么验证 → 单测覆盖四种状态组合（文件缺/DB 有、文件有/DB 无、一致、不一致）+ 竞态（并发创建同 id）。
- chart source=nfs 的输入 server/path/mountOptions：由 values 提供（pytest 经 helm_extra_sets/--set 注入）；验证 → helm lint/template 渲染断言 + 部署组合收敛断言（已有 get_artifacts_pvc）。
- 预检"真实 mount"的输出：deploy 节点 mount 成功且 umount 干净；验证 → mount -t nfs exit 0 + probe 文件可写。

## 3. 已采用的默认假设（D 类汇总，交付时人事后确认）

| # | 假设 | 推翻条件 |
| --- | --- | --- |
| D1 | "Go侧零改动"指**不新增 driver、Store 接口零改动**；`.store-id` 补强（原子创建 + wiring 层 DB 比对）仍属本任务 Go 改动 | 用户明示 Go 代码一行不动（则 G2/G3 整体作废） |
| D2 | DB 记录落 platform_settings 新键 | 用户要求专表 |
| D3 | 三种比对失败全 Fatal | 用户要求某类降级告警 |
| D4 | 预检两层（部署节点），不加集群内 probe Pod | 用户要求覆盖 kubelet 节点 |
| D5 | chart 的 NFS PV 复用 pytest 现有 mountOptions 默认值（vers=4.1/hard/timeo=600/retrans=2），values 可覆盖 | — |
| D6 | UID/权限、单 NFS 单点、迁移不搬字节：只落 chart 注释与设计文档风险节，不加代码（如 fsGroup/podSecurityContext） | 用户要求加 podSecurityContext values |

## 4. B/D 裁决记录（双向正反论证）

### G1：source=nfs 是否由 chart 建（静态绑定的）PVC
- **正方（chart 建静态 PV+PVC，"不建pvc"=不走动态供给）**：①"静态pv/pvc"字面把 PVC 列入产物；②PVC 名保持 `<component>-artifacts`，deployment-hub.yaml 挂载零改动；③与 pytest 现有 combo 语义一致（外部 PV + 空 SC 的 PVC 绑定 = 同一机制产品化）；④运维少一步手工建 PVC。
- **反方（chart 完全不建 PVC，existingClaim 引用）**：①"不建pvc"字面明确；②NFS export 常由客户平台/运维管理，PV/PVC 全由客户预建更符合"客户已有共享盘"形态 A 定位；③chart 渲染 PV 会把客户存储端点烧进 release（helm upgrade 时 PV 对象生命周期被 release 接管，删 release 默认连带删 PV——Retain 只保数据不保对象）。
- **裁决**：待用户拍板（B 类阻塞）。**建议 = chart 建静态 PV+PVC（volumeName 绑定）**，理由：G1 反方第 ③ 条的 release 删 PV 风险可用 annotation `helm.sh/resource-policy: keep` 化解；若用户取反方，则 chart 增加 `artifact.nfs.existingClaim` 分支。
- **推翻条件**：用户在提问轮明确选择。

### G2/G3/G4：按默认建议执行，不阻塞（D 类）

## 5. C 类探针（排入 Phase 3 / 部署期）

| # | 探针 | 验证点 |
| --- | --- | --- |
| C1 | `helm template` 渲染 source=nfs | PV/PVC 产出、volumeName 绑定、mountOptions 注入、多副本不 fail |
| C2 | source=pvc 渲染回归 | 现有产物不变（动态 PVC 仍在） |
| C3 | Go 并发 ensureStoreID | 多 goroutine 首启收敛到同一 id（单测，本地即可真实跑） |
| C4 | DB 比对四状态 | 单测覆盖（内存 sqlite/gorm 或 fake SettingStore） |
| C5 | 部署节点真实 mount | 留部署期【未运行验证】标注 |

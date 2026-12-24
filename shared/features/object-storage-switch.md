> **来源**：制品既有行为见 [shared/API-REFERENCE.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/API-REFERENCE.md)「制品」小节与 [shared/DATA-MODEL.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/DATA-MODEL.md) 制品段；配置入口沿用 hub chart `artifact.*` 与平台设置 KV。状态权威为 [plans/PLANS.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/plans/PLANS.md)。
> **定位**：本文件是**行为规格**（存储抽象与后端选择、默认文件系统形态、管理员切换语义、上传/下载/GC 行为）。端点完整清单在 [shared/API-REFERENCE.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/API-REFERENCE.md)，平台级权限模型在 [shared/ACCESS-CONTROL.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/ACCESS-CONTROL.md)，裁定与探索证据见 git 历史（audits 目录已清理）。
> **记录约定**：正文只呈现最新现状；修订决策与时间记录在 git 历史（commit message）。

---

## 1. 问题与目标

制品存储要同时满足：多副本共享、可私有化开箱部署、大文件流量可控、客户可复用已有存储设施。裁定：

- **默认后端 = 文件系统**（PVC 挂载：单副本 RWO、多副本 RWX/NFS/CephFS），开箱即用，不捆绑任何第三方存储产品。
- **S3 兼容对象存储 = 可插拔后端**，对接客户自备的存储（自有 MinIO、华为 OBS、阿里 OSS、腾讯 COS、AWS S3 均走同一条 S3 协议路径）——只兼容、不分发。
- **不随产品分发任何对象存储**：MinIO 为 AGPLv3，捆绑分发有合规负担，且其社区版维护与镜像发布策略变化大；不作为产品默认依赖。若客户希望"一键自带对象存储"，可选自部署 SeaweedFS（Apache 2.0）后经 S3 路径接入，产品不内置。
- 平台管理员可在前端把存储切到客户自备的 S3 兼容存储，无需改 chart 或重启 hub；凭据只在服务端持有，前端永不回显 AK/SK。

## 2. 范围

### 2.1 In-scope

- hub `storage.Store` 存储抽象（`Put / Open / Delete / PresignGet / Check`）与文件系统实现。
- 制品两阶段上传（数据库状态机 + API 流式接收）。
- 统一下载入口（对象存储 302 预签名 / 文件系统 `ServeContent` 流式）。
- GC 生命周期（过期标记、上传超时清理、临时文件清理、孤儿扫描）与多副本锁门控。
- 平台级存储配置 API（读 / 写 / 连通性校验）、运行时热切换与跨副本收敛（沿用既有实现）。
- console 存储配置 UI 与制品下载交互调整。
- 可选 NFS 供给依赖（部署形态 B）：chart 可开关的 nfs-ganesha StatefulSet 把节点盘导出为集群内 RWX PVC，供无现成共享盘的私有化环境兜底。

### 2.2 Out-of-scope

- 捆绑分发任何对象存储产品（MinIO / SeaweedFS 等均不进 chart）。
- 历史制品字节迁移：切换只影响之后产生的 storage key，旧对象留在原处。
- 租户级自选存储：配置是平台级基础设施，不是组件/组织级资源。
- S3 预签名 multipart 直传（执行侧直传对象存储绕过 hub）：列为 S3 后端的后续增强，首版统一走 API 上传。
- 独立自研存储服务：存储抽象已在 hub 进程内（`Store` + `Switchable` + 管理员切换），跨进程抽象属重复建设；制品下载不开放绕过 hub 的直链（§9 安全边界），自研文件服务的直链模式因此被否决。

## 3. 架构与职责边界

| 层 | 持有什么 | 不持有什么 |
| --- | --- | --- |
| console | 连接元数据表单（endpoint / bucket / region / TLS / 建桶开关）、一次性提交的凭据 | 不保存 AK/SK、不直连存储 |
| hub | 平台设置中的加密配置、`Store` 客户端工厂、下载响应（302 或流式）、上传状态机 | 不做存储 List 的业务查询（元数据以 DB 为准） |
| 存储后端 | 制品字节（文件系统目录或 S3 桶） | 不感知组件/流水线语义 |
| chart | bootstrap 配置、凭据/加密密钥 Secret、制品 PVC | 不持有管理员切换后的配置、不含存储产品工作负载 |

跨领域对照：GitLab / Argo Workflows 把 artifact storage 作为管理员配置、凭据存服务端 Secret；Artifactory 把 blob store 元数据存 DB、凭据加密由服务端解密。文件系统后端的"API 流式 + `ServeContent`"等价于 Nexus 的托管仓库下载路径。本方案取三者交集：**元数据在数据库、凭据加密落库、字节路径按后端分治**。

## 4. Store 接口

```go
package storage

var ErrUnsupported = errors.New("operation not supported") // 如文件系统请求 Presign
var ErrNotFound = errors.New("object not found")

type ObjectInfo struct {
    Key     string
    Size    int64
    SHA256  string
    ModTime time.Time
}

type Store interface {
    Put(ctx context.Context, key string, r io.Reader, maxSize int64) (ObjectInfo, error)
    Open(ctx context.Context, key string) (io.ReadSeekCloser, ObjectInfo, error)
    Delete(ctx context.Context, key string) error
    // 仅对象存储实现；文件系统返回 ErrUnsupported
    PresignGet(ctx context.Context, key, filename string, ttl time.Duration) (string, error)
    // 启动自检：目录可写、挂载正常
    Check(ctx context.Context) error
}
```

- `Open` 返回 `io.ReadSeekCloser`：下载 handler 直接交给 `http.ServeContent`，Range / 断点续传 / 条件请求由标准库承担。
- `PresignGet` 是能力接口而非通用接口：文件系统返回 `ErrUnsupported`，调用方按错误降级为本地流式——**不得假装支持**。
- 只读列举保留独立窄接口 `Enumerator`（孤儿对账专用，接口隔离不变）；不支持列举的驱动如实报告"跳过"，不与"零孤儿"混淆。
- 业务层（service / handler / GC）只依赖 `Store`，换后端不影响上层。

## 5. 存储布局与 Key 规则

**存储 key 用不透明 ID，不用用户给的文件名。** 原始文件名只存数据库，下载时放进 `Content-Disposition`。规避特殊字符、超长路径、大小写不敏感、路径穿越一整类问题。

```text
<root>/
  .tmp/                      # 临时文件，必须与数据文件在同一文件系统（rename 原子性）
  .store-id                  # 启动校验用（见 §7）
  artifacts/
    ab/cd/abcd1234-...       # artifact_id 前 4 位分两级，避免单目录文件过多
```

- `ValidateKey` 规则沿用（拒绝空 key、`..`、绝对路径、超长）。
- 产物写入后视为不可变；同名更新走新 artifact 行 + 新 key，不做就地覆盖。

## 6. 文件系统实现要点

- **`os.Root`**（go 1.24+；hub 当前 go 1.27）：自动拒绝 `..` 与符号链接逃逸，作为目录穿越的硬防线。
- **先写 `.tmp` 再 `rename`**：下载方永远看不到半成品；临时文件与目标必须同一挂载点，否则 rename 失去原子性。
- **边写边算 sha256**（`io.MultiWriter`），不二次读文件；校验和入 `artifacts.checksum`。
- **大小上限**：`io.LimitReader(r, maxSize+1)` 多读 1 字节判超限，防撑爆磁盘。
- **`f.Sync()` 后再 rename**：NFS 上尤其重要，保证宕机后不留空洞文件。
- 对 `ENOSPC` 返回明确错误（可结合 `Statfs` 预检剩余空间）。
- NFS 对大量小文件与元数据操作慢：**大量小文件由执行侧先打包 tar.gz 再上传**（见 §8）。
- 多副本 API 服务需要 RWX（NFS / CephFS）挂载同一 `root`；单副本用 RWO 即可。NFS 的 `fsync` 语义与属性缓存作为上线测试的重点验证项。

### 存储供给形态（部署层）

hub 代码只认 `Store` 接口；共享盘与对象存储"从哪来"是部署形态，三个形态并存，全部不进产品代码：

| 形态 | 供给 | 适用 | 代价 |
| --- | --- | --- | --- |
| A（首选） | 客户已有 RWX 存储（NFS / SFS / CephFS）→ 制品 PVC 直接挂载；NFS 场景由 chart `artifact.source=nfs` 渲染**预置静态 PV/PVC**（`nfs.server/path` + mountOptions，volumeName 绑定，不做动态供给、不按副本建卷，多副本共享同一 PVC） | 有现成共享盘的环境 | 零新组件 |
| B（兜底） | chart 可选依赖：nfs-ganesha StatefulSet 把节点盘导出为集群内 RWX PVC | 无现成共享盘的私有化环境一键自供 | 多一个常驻工作负载 |
| C（规模） | 客户自备 S3 兼容存储（OBS / OSS / COS / MinIO / SeaweedFS） | 大规模 / 多云 / 已有对象存储 | 切换与凭据管理（§13） |

形态 B 的设计约束：

- **nfs-ganesha**（LGPL、用户态 NFS server）而非 kernel NFS（GPL、容器内 privileged + 内核模块安全面）。
- chart 可开关（`artifact.nfsServer.enabled`，默认 `false`）；不启用时零资源、零镜像、零许可负担——与 harbor chart 捆绑 postgres/redis 的"部署模板可选依赖"同一先例，不属产品组件。
- **下载不开放直链**：NFS server 只承担"把本地盘变成集群 RWX PVC"一个角色，制品下载统一走 hub 鉴权与 attachment 安全头（§9）。
- 供给链：StatefulSet（local PV / hostPath 数据盘）→ nfs-csi 或集群 NFS provisioner 把 export 动态供给为 RWX StorageClass → 制品 PVC 指向该 StorageClass。ganesha 镜像随部署环境镜像仓分发，不进产品发布包镜像清单。

## 7. 启动自检

PVC 没挂载成功时，程序可能静默写进容器本地盘，重启后制品全丢。启动时检查：

1. 根目录存在且可写（写临时文件再删除）。
2. 读取 `.store-id`：首次启动生成并写入；之后与平台设置 `platform_settings` 键 `artifact_fs_identity` 的记录比对，不一致（挂了空卷 / 换了卷）则拒绝启动。记录缺失视为首启：持有集群租约的副本以 compare-and-set 写入受限 key（`platform.Load/SaveArtifactFsIdentity`，只允许写该键、冲突即拒绝），standby 副本等待记录出现或自己接管租约，超时（30s）拒绝启动；单实例（未启用协调）直接登记。
3. `.store-id` 的创建是原子的（`O_EXCL`）：多副本共享 RWX 卷同时首启时恰好一个副本胜出，其余重读胜者 id 收敛到同一值；败者读到"文件已在、内容未落"的窗口先短等写者落盘，空状态持续超时限才按崩溃残骸截断重写。DB 记录比对是错配的最终防线（fail-closed），文件级协议只保证收敛。

## 8. 上传流程（两阶段 + 数据库配合）

```text
1. INSERT artifact(status='uploading', key=..., name=...)
2. store.Put(...)          // FS：tmp→rename；S3：Put
3. UPDATE artifact SET status='ready', size=?, sha256=?
```

- 上传接口为流式 `PUT /api/v1/runs/{runId}/artifacts/{name}`（run 作用域鉴权），Body 直接交给 `Put`，前置 `http.MaxBytesReader` 限制请求体。
- multipart 场景用 `r.MultipartReader()` 流式解析，**不用** `ParseMultipartForm`（后者整表单缓存到内存或磁盘）。
- **流水线 Pod 不挂载共享 PVC**：执行侧统一经 hub API 用短期 token 上传，权限隔离清晰。
- 大量小文件由执行侧先打包 tar.gz 再上传（NFS 小文件性能 + 请求数双重考虑）。
- **per-run 机器 token**：hub dispatch 时铸造短时效 `SDP_RUN_TOKEN`（线格式 `sdp_run_<JWT>`，签名密钥 `RUN_TOKEN_SECRET`，未配置时 dispatch 期 fail-fast），随 dispatch payload（`RunToken` 字段）下发 → 可执行体 `execmode` 写入 `TaskRun.Spec.HubRunToken` → Job env `SDP_RUN_TOKEN`（main + consume/fetch-artifacts 容器）；任务脚本上传与 consume 下载时以它作 bearer。授权谓词 = key ∈ 本 run 声明集（§9 矩阵）。
- 对象存储后端的 presign multipart 直传是后续增强，不改变本节的状态机。

## 9. 下载设计

统一入口 `GET /api/v1/artifacts/{id}/download`，后端按存储类型分治：

- **对象存储**：鉴权后返回 `302` 到预签名 URL，大文件流量不经过 hub。内部 endpoint 与浏览器可达的外部 endpoint 往往不同——**单独配置 `public_endpoint` 用于签名**。华为 OBS 等 S3 兼容实现需注意虚拟主机风格 / 路径风格、签名版本差异，必要时单独适配。
- **文件系统**：hub 流式返回。`Content-Disposition: attachment`（`mime.FormatMediaType` 自动处理中文文件名）、`ETag: "<sha256>"`、`X-Content-Type-Options: nosniff`、`Content-Type: application/octet-stream`，再交给 `http.ServeContent`（Range / If-None-Match 由标准库处理），流式拷贝不全量进内存。
- **产物一律 attachment + octet-stream**：不让浏览器内联渲染，防止产物内 HTML 变成存储型 XSS。
- "下载整个流水线全部产物"：`archive/zip` 直接写入 `ResponseWriter` 流式打包，不生成临时 zip 文件。
- **不开放存储直链**：文件系统后端不存在绕过 hub 的下载 URL；S3 预签名 URL 由 hub 短时效签发，是唯一的"直连存储"例外。任何形态的存储服务都不提供裸下载端点。

### 签发端点授权矩阵（upload-url / storage-url）

签发授权谓词是「对 key 有权」而非「持任意有效 bearer」。run → pipeline → component 归属校验沿用既有 `RunSource` 解析面。

| 调用方 | upload-url | storage-url |
| --- | --- | --- |
| run token（`sdp_run_<JWT>`） | key ∈ 本 run produces | key ∈ 本 run produces ∪ consumes（跨任务 consume 是平台明确场景，consumes 声明即授权） |
| 无 run 身份（无 token / 用户 JWT） | **403** `ERR.11403006` —— 引导走 `GET /artifacts/:id/download`（行级 + RBAC 面）；机器流改用 per-run token | 同左 |

`403` 语义：无 run 身份或 key 不在该 run 声明集均拒签。请求体契约见 [shared/API-REFERENCE.md](https://github.com/rouroumaibing/software-distribution-platform-docs/blob/main/shared/API-REFERENCE.md) 制品小节。

## 10. 元数据

业务查询以数据库为准，不依赖存储 List。`artifacts` 表在既有合规字段之外新增两列（AutoMigrate 只加不删）：`name`（原始文件名，下载时进 Content-Disposition）与 `upload_status`（`uploading → ready` 两阶段上传生命周期，列默认 `ready` 使存量行免迁移即可下载）。上传中的行对列表与下载不可见（listing 谓词过滤）；滞留 `uploading` 超过阈值的行由 GC 回收。`upload_status` 独立于 `cleanup_state`（清理状态），保证 GC 的过期查询谓词单一。

key 由服务端从 artifact ID 派生：`artifacts/<id[0:2]>/<id[2:4]>/<id>`（不透明 ID + 两级分桶）；产物写入后不可变。

## 11. 生命周期与 GC

- **保留策略**（按天数 / 按最近 N 次构建）+ **配额限制**。
- 对象存储可用桶生命周期规则辅助，但**不单独依赖**——删除的权威状态在数据库。
- **删除**：先在 DB 标记 `pending_deletion`，再删对象；对象不存在视为成功；失败由 GC 重试（现有 `ArtifactGC` 语义已如此）。
- **GC 定时任务四件事**（现有 `ArtifactGC` / `ArtifactReconciler` 是第 1、4 件的基础）：
  1. 按保留策略与配额把过期产物标记 `pending_deletion`（已有）。
  2. 清理 `uploading` 超过 24 小时的记录与对应文件（新增）。
  3. 清理 `.tmp` 下超过 1 小时的残留文件（新增）。
  4. 低频扫描孤儿文件（存储有、DB 无），**只删超过宽限期（24 小时）的**，避免误删正在上传的文件（对账骨架已有，补宽限期语义）。
- **多副本锁**：复用 hub 协调框架（`Coordinator.Role()` master 门控，`coordGate` 同 `wireArtifactBackground` / `execCleanup.SetSweepGate` 一型），对账（Reconciler）与 GC 均只有 master 副本执行，standby 静默跳过、接管后自动恢复；单实例部署（无 Coordinator）不门控，行为不变。删除虽幂等（键不存在即成功），但全量扫描多副本并发执行是纯浪费，且"对象先删、行后删"的窗口会被并发趟次放大。

## 12. 配置模型

```yaml
# chart values（bootstrap 层，与 hub chart values.yaml 的 artifact 段一致）
artifact:
  driver: filesystem        # filesystem | s3（"local" 保留为兼容别名）
  localRoot: /data/artifacts
  pvcEnabled: true          # driver=filesystem 时挂载 artifacts PVC
  source: pvc               # pvc=动态供给（accessModes/storageClassName）| nfs=预置静态 PV/PVC
  nfs:                      # source=nfs 时生效：server/path 必填（缺任一渲染失败）
    server: ""
    path: ""
    storage: ""             # PV 声明容量 / PVC 申请量；空取 artifact.storage
    pvName: ""              # 静态 PV 名；空取 <component>-artifacts-nfs
    mountOptions: ["vers=4.1", "hard", "timeo=600", "retrans=2"]
  publicUrl: https://www.sdpworkflow.com:8443
  maxSize: 2147483648       # 单次流式上传请求体上限（字节），env ARTIFACT_STORE_MAX_SIZE
  storage: 10Gi
  storageClassName: ""
  sharedStorageClassName: ""
  accessModes: ["ReadWriteOnce"]   # 多副本须指向 RWX 存储类
  s3:                        # 客户自备存储（自有 MinIO / OBS / OSS / COS / AWS S3）
    endpoint: ""
    bucket: ""
    region: ""
    secure: true
    autoCreateBucket: false # 云上桶属账号所有者，默认不建
    existingSecret: ""      # 凭据 Secret（accessKey/secretKey[/sessionToken]）
  # 部署形态 B：无现成共享盘时的可选 NFS 供给，默认关闭
  nfsServer:
    enabled: false
    image: ""               # ganesha 镜像随部署环境镜像仓分发
    dataStorage:
      size: 100Gi
      storageClassName: ""
    exportNetwork: "10.0.0.0/8"

# hub 进程侧环境变量（chart 注入）：ARTIFACT_UPLOAD_STALE_SECONDS（默认 24h）、
# ARTIFACT_TMP_MAX_AGE_SECONDS（默认 1h）、ARTIFACT_ORPHAN_GRACE_SECONDS（默认
# 服务端 24h）分别控制 GC 生命周期第 2/3/4 件事的阈值。
```

两层配置沿用：bootstrap（chart values → hub 环境变量）+ admin profile（`platform_settings` 键 `objectStorage`，写入即时生效、其他副本轮询收敛）。admin profile 的 `driver` 仍固定 `s3`（管理员切换的目标是客户自备对象存储；默认文件系统不走平台设置）。

凭据与加密边界不变：AES-GCM 密钥来自 `ARTIFACT_STORE_ENC_KEY`（chart 从 Secret 注入），平台设置只存密文；缺少加密密钥时读接口可用、写接口拒绝；连接校验发生在持久化之前，失败不写入、不切换。

## 13. 管理员切换（保留能力，预设更新）

- `storage.Switchable` 热切换代理、`GET/PUT /platform/settings/object-storage`、`POST .../test`、跨副本 30 秒收敛——全部沿用既有实现。
- 预设：MinIO / OBS / OSS / COS / 自定义 S3 兼容存储（预填模板均指客户自备 endpoint），无内置存储选项，页面明示**存储由客户提供**。
- GC / 对账 / 上传 / 下载全部经 Switchable 跟随当前驱动；驱动不支持列举时如实告警。

## 14. API 契约（摘要）

| 方法 | 路径 | 行为 |
| --- | --- | --- |
| GET | `/platform/settings/object-storage` | 返回当前 S3 profile（凭据不回显）；未配置返回空 |
| PUT | `/platform/settings/object-storage` | 校验（连通性 + 可选建桶）+ 落库 + 本副本立即切换 |
| POST | `/platform/settings/object-storage/test` | 只校验连通性，不落库、不切换 |
| PUT | `/api/v1/runs/{runId}/artifacts/{name}` | 两阶段上传（streaming body） |
| GET | `/api/v1/artifacts/{id}/download` | 统一下载：S3 → 302 预签名；FS → 流式 `ServeContent` |
| POST | `/api/v1/artifacts/storage-url` | 上传路径已废弃（上传改走流式端点）；仅 consume 下载在过渡期保留 |

平台设置三条端点在平台管理组（鉴权开启后要求 `iam:user:manage`）；制品端点沿用制品域权限。完整字段与错误语义见 `shared/API-REFERENCE.md`。

## 15. 前端行为

- 入口：平台管理 → 平台设置 → 对象存储对接（预设为 MinIO / OBS / OSS / COS / 自定义 S3 模板，均指客户自备 endpoint）。
- 凭据输入框为空时显示"已配置，留空保持不变"；"测试连接"只校验；"保存并生效"落库并切换；页面明示切换不迁移历史制品。
- 制品下载交互从"取 URL 再跳转"改为**直接跟随响应**（302 由浏览器自动跟随；FS 响应为流式附件）。

## 16. 风险与边界

- 历史制品的 `storage_key` 不带后端标识：切换后旧对象下载会打到新后端。缓解：制品行登记后端标识（§10）+ 切换 UI 警示 + 运维迁移流程。
- 跨副本 30 秒收敛窗口内不同副本可能短暂使用不同后端；上传键空间不重叠，窗口内无冲突。
- FS 多副本依赖 RWX 存储类；云上无合适 RWX 时应转用 S3 后端而非降级运行。
- `.tmp` 与数据同盘是 rename 原子性的前提；PVC 扩容或迁移时须整体迁移（`.store-id` 校验会拦住错挂空卷的启动）。
- NFS 预置静态卷（形态 A `source=nfs`）的运维边界：**UID/权限**——hub 容器以 root 写入，服务端 root_squash 会把写操作映射为匿名 UID，导出目录须对该 UID 可写（或经 mountOptions anonuid/all_squash 显式约定）；**单点**——单个 NFS server 是可用性单点，制品写入在其宕机期间失败（hard 挂载下挂起而非丢数据）；**不迁移**——换 server/路径不做字节搬运，`.store-id` 与 DB 比对会拦下指向旧数据的错配启动，搬数据须运维手动整体复制（含 `.store-id` 与 `.tmp`）。kubelet 挂载要求**每个集群节点**装 nfs-utils（部署用例有部署节点预检与真实 mount 探针，节点侧由收敛断言兜底）。

## 17. 测试与验收

- hub：`go build ./...`、`go vet ./...`、`go test ./...`、`gofmt -l`；FS 实现单测覆盖原子写入、超限、sha256、启动自检、路径逃逸拒绝。
- chart：`helm lint` + `helm template` 校验制品 PVC 与 S3 环境变量；确认无存储产品工作负载残留。
- console：`vue-tsc --noEmit` + `vite build`。
- 部署验收：多副本（RWX）制品上传下载、302 与流式两条下载路径、GC 四件事、管理员切换后全部副本收敛。

### 验证矩阵（形态 × 环境能力）

存储形态能否部署由目标环境的存储能力决定（RWO-only / RWX / 可达 S3），验证按"形态 × 具备该能力的环境"分派，不存在单一组合覆盖所有环境（对标 K8s conformance profiles 按能力域分派的思路）：

| 形态 | 验证环境 | 说明 |
| --- | --- | --- |
| filesystem + PVC（默认） | 本地 Docker Desktop k8s（单副本 RWO；多副本走形态 B nfs-server） | chart fail-fast 保证 RWO×多副本不自洽组合起不来；云上 RWO-only 环境（如 csi-disk）显式 `artifact.pvcEnabled=false`，制品功能待 s3 形态接入 |
| filesystem + nfs-server（形态 B） | 本地 Docker Desktop k8s / 有共享盘客户环境 | 多副本 + RWX 全功能验证场 |
| S3 兼容（形态 C） | 两级：①协议级——任一 S3 兼容端点（本地模拟器 / 测试桶）验证驱动协议路径；②生产级——真 OBS + AK/SK 验权限与边界 | S3 是协议不是厂商，集成验证不阻塞在云资源到位前（对标 moto/MinIO testcontainer 模拟器先行、真云只验鉴权边界的惯例）；chart values `artifact.s3.*` 已全量可配 |

## 18. 实现落点

| 关注点 | 位置 |
| --- | --- |
| Store 接口与 FS 实现 | `hub/internal/artifact/storage/{store.go,local.go}`（接口与两个驱动同包；S3/Local/Switchable 均满足 `Store` + 旧 `Client` 双面） |
| S3 驱动（Put/Open/PresignGet/Check/EnsureBucket） | `hub/internal/artifact/storage/s3.go` |
| 两阶段上传状态机 / 统一下载 / GC 四件事 | `hub/internal/artifact/{service,handler}/`；上传端点 `PUT /runs/:id/artifacts/:name`（归属经 run→pipeline→component 服务端解析） |
| 配置模型 / 加密 / 切换 API | `hub/internal/platform/objectstore/` |
| chart | `hub/build/hub/charts/software-distribution-platform-hub/{values.yaml,templates/artifact-*.yaml,templates/nfs-server.yaml,templates/artifacts-pvc.yaml}` |
| 上传/消费脚本 | hub `internal/runner/exec/jobbuild/job_builder.go`：main 容器注入 `SDP_RUN_ID` + `SDP_RUN_TOKEN`（per-run 机器 token），任务脚本 `curl -T <file> $SDP_HUB_BASE_URL/api/v1/runs/$SDP_RUN_ID/artifacts/<name>`；consume 下载保留 storage-url 通道（过渡期） |
| runId 透传链 | hub dispatch payload（`RunID` / `RunToken`）→ 可执行体 `execmode/kube.go` 直接写入 `TaskRun.Spec.HubRunID` / `HubRunToken` → Job env `SDP_RUN_ID` / `SDP_RUN_TOKEN` |
| 孤儿宽限期删除 | hub `internal/artifact/service/reconcile.go`（`WithDeletion(deleter, grace)`，mtime 早于宽限期才删，mtime 未知一律保留）+ `ARTIFACT_ORPHAN_GRACE_SECONDS`；deleter 缺省时退化为 report-only |
| `.store-id` 原子创建 + DB 比对 | hub `internal/artifact/storage/local.go`（`ensureStoreID` O_EXCL + 空标记等待/残骸重写）；wiring 层 `cmd/hub/wire.go`（`ensureFsStoreIdentity` 四状态决策 + 集群租约等待）+ `internal/platform/setting_store.go`（`Load/SaveArtifactFsIdentity` 受限 CAS 访问器，键 `artifact_fs_identity`） |
| 预置静态 NFS PV/PVC（形态 A 产品化） | chart `templates/artifacts-pvc.yaml`（source=pvc 动态供给 + RWO×多副本 fail-fast / source=nfs 静态 PV+volumeName 绑定 PVC，PV 带 `helm.sh/resource-policy: keep` 与 Retain）+ values `artifact.source` / `artifact.nfs.*` |
| 部署用例 NFS 预检与组合 | pytest `TestCase/ssh/test_ssh_deploy_sdp.py`：2049 探测 → `ensure_nfs_utils`（mount.nfs 预检 + 自举安装）→ `check_artifact_nfs_real_mount`（部署节点真实 mount，PV 同款 mountOptions）→ 收敛断言 PVC 绑定 volumeName == `artifact_nfs.pv_name`（`--set artifact.source=nfs ...` 注入，不再用例内 apply PV） |
| 前端 | `console/src/views/admin/AdminObjectStorageSettings.vue` + `console/src/api/artifact.ts`（下载 blob 直接收存）+ `console/src/views/component/tabs/ArtifactsTab.vue` |
| 可选 NFS 供给（形态 B） | chart `templates/nfs-server.yaml` + values `artifact.nfsServer.*`（默认 `enabled: false`，启用时强制 image 与 dataStorage.storageClassName 必填） |

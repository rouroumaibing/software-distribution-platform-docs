# 制品存储 FS 默认化 — 探索记录（2026-12-02）

> 架构反转裁定来源：用户 2026-12-02 消息（两段设计：存储抽象层 + 文件系统后端详细设计）。
> 本轮范围：**只落设计文档**，代码实施待用户确认后进行。

## 1. 裁定（真源消解结果，均来自用户消息）

| # | 裁定 | 依据 |
| --- | --- | --- |
| R-1 | **撤销 chart 内置 MinIO**：AGPLv3 捆绑分发有合规负担，社区版维护/镜像策略变化风险大 | 用户消息 §关于 MinIO |
| R-2 | **默认后端 = 文件系统**（PVC/NFS 经 RWX 挂载，代码只做目录读写；单副本 RWO、多副本 RWX） | 用户消息 §推荐思路 / §文件系统后端注意点 |
| R-3 | **S3 兼容对象存储留给客户自带**（自有 MinIO endpoint、华为 OBS、阿里 OSS、腾讯 COS、AWS S3 走同一条 S3 协议路径）；只兼容、不分发 | 用户消息 §关于 MinIO |
| R-4 | 可选"一键对象存储"用 SeaweedFS（Apache 2.0）备选，但**不进默认**，默认就是文件系统 | 用户消息 §关于 MinIO |
| R-5 | 上传统一走 API 流式（`http.MaxBytesReader` / `MultipartReader`），**流水线 Pod 不挂共享 PVC**；对象存储后端可后续加 presign multipart 直传 | 用户消息 §上传流程 |
| R-6 | 下载统一入口 `GET /artifacts/{id}/download`：对象存储 302 → presign URL（字节不经 hub）；文件系统 hub 流式（`http.ServeContent`，Range/断点原生支持） | 用户消息 §下载设计 |
| R-7 | 元数据以数据库为准（不依赖存储 List 做业务查询）；key 用不透明 ID + 前缀分桶，原始文件名只存 DB、下载时进 `Content-Disposition` | 用户消息 §元数据 / §Key 与目录布局 |
| R-8 | GC 四件事（过期标记 / uploading 超时 / .tmp 清理 / 孤儿扫描带宽限期），多副本须分布式锁 | 用户消息 §删除与 GC |
| R-9 | 实施优先级：**原子写入+sha256 → DB 两阶段状态 → 启动自检 → GC → 配额** | 用户消息 §先做哪些 |
| R-10 | 存储供给三形态并存：**A** RWX PVC（客户已有共享盘，首选）/ **B** chart 可选 nfs-ganesha 供给（默认关闭）/ **C** S3 客户自备；全部是部署层形态，hub 代码只认 Store 接口 | 用户拍板（2026-12-02 二轮） |
| R-11 | 否决"独立自研存储服务"：抽象已在进程内（Store + Switchable + 管理员切换），跨进程抽象重复建设；跨领域证据 = Docker Registry storage driver / CSI / JuiceFS 客户端均把抽象放调用方进程内，独立存储服务只在多消费方共享时成立（Nexus） | 用户拍板 + 跨领域对比 |
| R-12 | 制品下载不开放绕过 hub 的直链（鉴权 + attachment + nosniff 边界），S3 短时效 presign 是唯一例外；NFS server 选型 nfs-ganesha（LGPL 用户态）而非 kernel NFS（GPL + privileged） | 用户拍板；安全边界推导 |

## 2. 探索发现（静态探索，A 类自取）

| # | 事实 | 影响 |
| --- | --- | --- |
| F-1 | hub `go.mod` = **go 1.27.0** | 用户设计的 `os.Root`（1.24+）可用；`http.ServeContent`/`io.ReadSeekCloser` 标准路径成立 |
| F-2 | 现有 `storage.Client` 是 **presign 模型**：`PresignDownload/PresignUpload/Delete` + 独立 `Enumerator`（接口隔离，B-16 对账用）；Local driver 用 HMAC 签名 URL 指回 hub 流式转发 | 新 `Store` 接口（`Put/Open/Delete/PresignGet/Check`）是**接口形态替换**，非追加；`Enumerator` 保留语义可并入新设计；Local 的 HMAC 回指方案被"API 流式 + ServeContent"替代 |
| F-3 | `Artifact` 模型已有：`StorageKey/SizeBytes/Checksum/ExpiresAt/CleanupState(active|pending_deletion)/ScanStatus` 等合规字段 | 元数据 §R-7 大部分已满足；两阶段上传需**新增状态**（`uploading`）——现 `CleanupState` 只有两态，扩展或新列待实施定 |
| F-4 | runner `job_builder.go` G-6：init 容器 curl `POST /artifacts/storage-url` 拿 presigned URL 做**消费下载**；产出上传走同端点的 PUT URL | 上传模型改造（R-5）落点：runner 仓 `job_builder.go` 两段脚本 + hub 端点 |
| F-5 | console `ArtifactsTab.vue` → `GET /artifacts/{id}/download` 取 `{url}` 再跳转 | R-6 落点：前端改直接跟随响应（302 或流式 blob），不再拿 URL 字段 |
| F-6 | **GC 已有骨架**：`ArtifactGC.RunOnce/Run/collectOnce`（过期标记 + 对象删除重试）+ `ArtifactReconciler`（DB vs 对象集合对账，B-16） | R-8 四件事中第 1、4 件有基础；第 2（uploading>24h）、3（.tmp>1h）新增；**分布式锁直接复用 `Coordinator.Role()` / `OneShotLock`**（租约框架现成，无需引入新机制） |
| F-7 | 待撤销 MinIO 资产清单（上一轮已实施未提交）：chart `templates/minio-{deployment,pvc,secret,service}.yaml` 4 个 + values `minio:` 段（L131-147）+ values `artifact.s3` 默认值指向 `hub-minio:9000` | R-1 落点：撤销清单进设计文档 §实施落点 |
| F-8 | 上一轮已实施且**保留有效**的部分：`storage.Switchable` 热切换代理、`S3.Check/EnsureBucket`、`internal/platform/objectstore`（管理员配置 API + AES-GCM 凭据加密 + 跨副本 watcher）、chart S3 环境变量注入 + `artifact-s3-secret.yaml`（含 `---` 分隔符修复） | 管理员切换能力与 R-3 兼容——切换目标改为"客户自带 S3 兼容存储"，预设去掉"内置 MinIO" |

## 3. 影响面矩阵（架构反转 vs 上一轮实施）

| 上一轮产物 | 处置 |
| --- | --- |
| chart `minio-*.yaml` ×4 + values `minio:` 段 | **撤销**（R-1） |
| values `artifact.driver: s3` 默认 + `s3.endpoint: hub-minio:9000` | **改回 filesystem 默认**；s3 段保留为可选配置（customer-provided） |
| `storage.Switchable` + admin 切换 API + 加密落库 + watcher | **保留**（预设文案调整） |
| `artifact-s3-secret.yaml`（凭据 Secret） | **保留**（driver=s3 时才渲染；已有 `---` 修复） |
| `S3.EnsureBucket`（含启动重试 10 次） | **保留**；`autoCreateBucket` 默认值改 false（云上桶属账号所有者） |
| `artifact-s3` PVC 挂载链（localRoot + pvcEnabled） | **升级为默认路径**：driver=filesystem 默认启用，补 RWX 存储类约定与启动自检 |

## 4. 待实施清单（不在本轮，等用户确认）

1. hub：新 `Store` 接口 + `fs.Store` 实现（tmp+rename+sha256+os.Root+启动自检）+ factory；`Client` 旧接口迁移
2. hub：两阶段上传端点（run-scoped artifacts PUT）+ `uploading` 状态 + `MaxBytesReader`/`MultipartReader`
3. hub：下载 handler 重写（302 / ServeContent / attachment 安全头）；storage-url 端点废弃
4. hub：GC 扩展（uploading 超时、.tmp 清理、孤儿宽限期复核）+ `Coordinator.Role()` 门控
5. hub chart：撤 4 个 minio 模板 + values 反转默认 + RWX storageClass 约定
6. runner：`job_builder.go` 上传/消费脚本改 API 流式
7. console：`ArtifactsTab.vue` 下载改直接跟随；admin 卡片预设更新
8. pytest/env：部署组合与 values 默认对齐（artifact.storageClassName RWX）

## 变更历史

| 日期 | 变更 |
| --- | --- |
| 2026-12-02 | 首次成文：架构反转裁定（撤内置 MinIO、FS 默认、S3 客户自带）登记；静态探索 F-1..F-8；影响面矩阵与待实施清单。代码未动，实施待确认。 |
| 2026-12-02（二轮） | 存储供给路线拍板：A+B+C 并存、否决独立自研存储服务（R-10..R-12）；设计文档补 §6 供给形态子节、§9 直链边界、§12 nfsServer 配置、§18 形态 B 落点。 |

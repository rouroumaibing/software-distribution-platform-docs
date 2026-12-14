# 备份与恢复（O-26）

> **状态**：设计 + 脚本落地（脚本真源=hub 仓 `scripts/backup/backup.sh`，随版本包发布；pytest 用例覆盖 dry-run/secrets 真跑/remote ssh/s3 形态），云节点真集群首跑待演练。
> 状态权威见 [plans/PLANS.md](../plans/PLANS.md) §2 O-26。

## 目标

PG 元数据、制品库、证书此前均无定期备份，环境重建 = 重跑部署链 + 全量重配。本设计给出「产物为主 + 元数据 + 证书」三类内容的单机备份与可配置远端目标，先解决有无，生产化（异地多活、增量、演练制度化）随 O-29 hardening 立项推进。

## 备份对象与形态（2026-12-06 裁定：内容以产物为主）

| 内容 | 来源 | 形态 | 恢复方式 |
| --- | --- | --- | --- |
| 制品（主） | hub 制品 PVC（`driver=filesystem`，默认挂 `/data/artifacts`） | `kubectl exec tar -cf -` 流式拉取，不在 pod 内落盘 | tar 流式写回 PVC |
| PG 元数据 | `postgres-0`，库 `CMDB`（hub 全部业务行：org/pipeline/run/approval/artifact 登记行） | `pg_dump -Fc`（custom 格式，支持选择性恢复） | `pg_restore --clean --if-exists` |
| 证书 secrets | console-tls / console-ingress-tls / hub-tls / hub-keycloak-tls / sdp-ca | secret manifest YAML 原样导出 | `kubectl apply` |
| 平台 secrets | `sdp-platform-secrets`（credential-encryption-key / gateway-token / backend-client-secret / admin-password；pytest 部署用例随机生成持久化，升级继承、生成 key 永不覆写） | secret manifest YAML 原样导出 | `kubectl apply` |

⚠️ `credential-encryption-key` 写过凭据后不可换（AES-GCM 信封加密绑死，见 hub values.yaml）：该 Secret 丢失 = 库内加密凭据全部不可解密，必须随本清单备份恢复。

取舍记录（进变更历史，不在正文展开）：

- **制品为主，PG 为元**：制品是不可再生产物（构建脚本产物 + 上传登记），PG 行为可重建索引的结构化状态；重建环境 = 重跑部署链 + 恢复两类即可闭合。
- **整包 tar.gz + manifest**（字节数 + stamp）：恢复端核对用；不引入额外备份工具（pgBackRest/WAL-G 属生产化立项范围）。
- **harbor 镜像不备份**：镜像可由 CI 重推（源头在构建侧），备份它们只会放大存储成本——SWR 形态下镜像库本就在远端仓库，天然多副本。

## 远端目标（可配置，三形态）

| 形态 | 机制 | 适用 |
| --- | --- | --- |
| `none`（默认） | 仅本地 staging（`/root/sdp/backup-staging/<stamp>/`） | 先解决有无；配合本地盘 + N 份轮转 |
| `ssh` | rsync 推 ECS（`--remote-dest user@host:/path`） | 有闲置 ECS 时最省依赖 |
| `s3` | aws cli `s3 sync`（`--s3-endpoint` 指向 OBS/MinIO 兼容端点） | 对象存储长期保留 |

轮转：本地按 `--keep` 保留最近 N 份 stamp；远端轮转交由目标侧生命周期规则（OBS/SS 配置），脚本不做远端删除（防误删最后一道防线）。

## 定时与演练

- cron：每日 02:30 `backup.sh --keep 7`；新增改动先 `--dry-run` 演练。
- 恢复演练节奏：随 O-29 生产 hardening 立项时定「季度恢复演练」基线；当前最低要求 = 云节点首跑真集群验证一次 + 恢复三步命令走通一次。

## 边界与非目标

- 【未运行验证】PG pod 名 / hub pod label / 制品挂载点按 chart 默认值预置，云节点首跑前以 `--dry-run` + 分类型演练核对。
- 单机形态：backup 脚本跑在部署节点（kubeconfig 本机可达）；hub 多副本生产化后制品若切 s3 驱动，备份对象收敛为「PG + secrets」（s3 侧由存储后端自身冗余）。
- 数据库增量备份（WAL 归档）、跨 region 复制、密钥托管备份不在本期。

## 变更历史

| 日期 | 变更 | 依据 |
| --- | --- | --- |
| 2026-12-14 | 平台 secrets 纳入备份对象：`sdp-platform-secrets`（部署用例随机生成持久化、升级继承永不覆写生成 key；credential-encryption-key 写过凭据不可换，丢失=加密凭据不可解密）；backup.sh `CERT_SECRETS` 默认清单同步 | secret 随机生成→Secret 持久化改造（用户裁定：一次生成升级全部继承，资产清单强制登记） |
| 2026-12-06 | 初版：产物为主 + PG 元数据 + 证书 secrets，三形态远端目标，`backup.sh` 落 env 仓 | O-26 裁定（备份目标=远端存储可选；内容以产物为主） |
| 2026-12-09 | 脚本真源迁 hub 仓 `scripts/backup/backup.sh`（随版本包发布；pytest 仓 `scripts/backup/` 测试副本；env 仓 backup/ 定位为部署节点执行现场副本） | 运维配套资产归属裁定：随版本包发布，执行位置不变 |
| 2026-12-10 | remote ssh/s3 形态真跑补齐（pytest 用例：ssh=节点自连回环 manifest sha256 比对、s3=SeaweedFS 短生命周期网关，两形态 PASSED）；`--s3-endpoint` 文档/实现差异登记（endpoint 实走 `S3_ENDPOINT` 环境变量）；env 仓退役后本文状态表述去 env 化 | 用户裁定（backup 远程形态补测 + env 仓完全移除不影响）；MinIO 开源版归档停发（dl.min.io 410）改用 SeaweedFS 单二进制 |

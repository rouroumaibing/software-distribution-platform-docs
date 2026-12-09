# 证书生命周期（O-27 / O-29）

> **状态**：自签续期 + 正规 CA 替换脚本落地（脚本真源=hub 仓 `scripts/cert-build/`，随版本包发布；env 仓 `cert-build/` 为本地执行现场副本，CA key 所在地），正规 CA 换入待生产化窗口执行。
> 状态权威见 [plans/PLANS.md](../plans/PLANS.md) §2 O-25/O-27/O-29。

## 1. 现状事实（决定方案形态）

- 自签 CA（`cert-build/self-signed-ca-cert.sh` 生成）：CA 持久在 cert-build 工作目录 `certs/`（ca.key + ca.crt），**不进集群**——`sdp-ca` secret 只含 ca.crt；leaf 有效期 10000 天。
- secret 家族：`console-tls`/`hub-tls`/`hub-keycloak-tls`（generic 三 key）、`console-ingress-tls`（tls 型）、`sdp-ca`（后端 TLS 校验 + runner/job CA 信任链）。
- 到期不是现实风险（27 年有效期）；**真实风险是 ca.key 单点保管**：工作目录丢失 = 全链不可续签，只能重新签发 + 全组件滚动重启 + runner/job 侧 CA 重新分发。

## 2. 自签续期（O-27 收口）

机制：续期 = 同 CA 重签 leaf + 重 apply secret + 滚动重启 TLS 挂载方。`cert-create.sh` 天然幂等（CA 存在则复用，只重签 leaf），无需新签名逻辑。

`cert-renew.sh` 双模式：

- `--check-only`：只读打印各 secret 证书剩余天数（openssl 逐 secret 校验）+ CA key 在位检查；任一低于阈值（默认 30 天）退出码 1——cron + 告警接线形态：`0 8 * * 1 cert-renew.sh --check-only`。
- `--renew`：重跑 cert-create.sh → apply 全部 secret → `kubectl rollout restart` hub/console。

CA key 保管约定：ca.key 必须进入备份（`backup.sh` 的 secrets 类备份**不含**本地 ca.key，因此续期脚本显式检查在位性并告警）；ca.key 恢复路径 = 从 cert-build 工作目录的离线备份（节点盘 + O-26 远端目标）取回。

## 3. 正规 CA 替换（O-29 生产 hardening 权威步骤）

**边界裁定**：正规 CA 只替换公网入口（`console-ingress-tls` + harbor 服务端证书）；集群内部名（`hub.sdp-workflow.svc` 等）无法被正规 CA 签发，后端 svc 链（`hub-tls`/`hub-keycloak-tls`/`sdp-ca` + BackendTLSPolicy）**保持自签不动**——runner/job 的 `sdp-hub-ca` 信任链因此零影响。

替换步骤（`cert-replace-ca.sh` 一键执行）：

1. 取证：向正规 CA 申请 `www.<domain>` 与 `harbor.<domain>` 证书（leaf + 中间链 + key）。
2. 静态门（脚本内置，全过才 apply）：cert/key modulus 匹配校验；SAN 覆盖入口域校验。
3. 组装：tls 型 secret 的 `tls.crt` = leaf + chain 拼接（正规链验证必须带中间证书）；harbor 用 generic `tls.crt`/`tls.key` 两 key（harbor chart 挂载约定）。
4. apply：`console-ingress-tls`（tls 型）+ `harbor-tls`（generic，secret 名可 `--harbor-secret` 覆盖）。
5. 滚动重启：console（网关入口证书消费者）；harbor 时连带 core/jobservice。
6. 回归判定：`curl -sSI https://www.sdpworkflow.com` 200 且签发方为正规 CA；runner→hub wss/https 走 `sdp-hub-ca` 不受影响；taskjob 内 `curl` 调 hub 同上。

配套 O-25 生产 hardening（master 强随机 + `valueFrom.secretKeyRef` 注入 + 凭据轮换）与 harbor `imagePullSecrets`/private（chart 已支持）在 O-29 收口轮一并执行。

## 4. 边界与非目标

- 【未运行验证】替换脚本在真集群首跑前以 `--dry-run=client` 渲染 secret 清单核对；本仓本地无集群，脚本层只过语法与参数门。
- ACME 自动签发（cert-manager / HTTP-01）不在本期：正规 CA 替换是低频一次性动作，脚本化即可；连续自动化签发随生产化立项评估。
- sdp-ca 信任链轮换（CA 更换 + 双 CA 并存过渡窗）不在本期——自签 CA 保持不动即可。

## 变更历史

| 日期 | 变更 | 依据 |
| --- | --- | --- |
| 2026-12-06 | 初版：续期机制收口（check/renew 双模式 + CA key 保管告警）、正规 CA 替换权威步骤与边界裁定（公网入口替换、后端 svc 链保持自签）、两脚本落 env 仓 | O-27/O-29 裁定（自签+自动续期；正规 CA 替换步骤落设计文档并配替换脚本） |
| 2026-12-09 | 脚本真源迁 hub 仓 `scripts/cert-build/`（随版本包发布；pytest 仓 `scripts/cert-build/` 测试副本；env 仓 cert-build/ 定位为本地执行现场 + cert 脚本同步为 CERT_OUTPUT_DIR/CERTPATH 可覆盖演进版） | 运维配套资产归属裁定：随版本包发布，执行位置不变（CA key 不进集群） |

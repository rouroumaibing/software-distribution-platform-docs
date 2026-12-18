# Docs 仓 AI 约定

## 三方一致（硬性）

- 已落地行为的事实源 = console 仓 `src/`；本仓 `console/CONSOLE-UI-DESIGN.md` §0 是未落地规格；`console/CONSOLE-UI-prototype.html` 是交互示意，非事实源。
- 改原型或设计文档前，先对账 console 源码；冲突时一律先与源码对齐，再补齐落后方。
- 原型与设计文档中的 `<!-- @sdp-contract BEGIN/END -->` 与 `// @sdp-contract BEGIN/END` 生成块由 console 仓 `pnpm contract:sync` 写入，**不要手改**；手改会被契约 gate 判 FAIL。
- 原型领先于实现的探索项写在生成块**外**并标 `PLANNED`，不参与比对。
- 权威层级与映射规则正文只在 `console/CONSOLE-UI-DESIGN.md` §0 与 `scripts/contract-lib.mjs`，本文件不复制。

## hub / runner 契约

- wire 协议真源 = hub 仓 `internal/runner/exec/api/v1alpha1`（exec 闭包，issue 38 迁入）；hub 仓 `internal/runner/hub/` 是派生快照。对账工具 = hub 仓 `hack/protocol-contract/main.go`（设计允许的单向不对称在工具内白名单登记并写明理由）。
- hub `docs/{docs.go,swagger.json,swagger.yaml}` 由源码注解生成且入库；freshness gate = hub `make swagger-check`。
- runner CRD 副本一致性 = runner `make check-crds`。
- 设计正文：`hub/index.md`、`runner/index.md`（已删档，git 历史可查）、`shared/DATA-MODEL.md`（执行模型 §6 权威在 hub）、`shared/runner-reflux-spec.md`（已删档，git 历史可查）（runner 为发送端权威）。本文件不复制规则。

## 治理权威目录（产品级）

- 本仓是产品级治理权威：`shared/governance/redlines.base.yaml` 定义三仓 harness redlines 的**同构键**；`shared/governance/sync.py` 把权威块写入 console / hub / runner 各自的 `governance/redlines.yaml`。
- 仓特化键（risk_patterns / review_required_paths / static_risk_allowlist）留在各仓，不在本目录。
- 改同构键：先改 base → 跑 `python3 shared/governance/sync.py` → 连同三仓生成块一起提交。`--check` 只读校验，手改任一仓生成块会 FAIL。
- 两套 gate 的分工：契约 gate 管「契约事实源 + 生成」，harness 审计管「AI 改动行为 + 举证」；两者不互抄规则，但契约 gate 漏检回流到各仓 `governance/miss-log.md`。
- harness-workflow 的多仓「审计域」模型已写入 skill 正文（`SKILL.md` 定位声明与归档章节、`rule-registry.md` 单一事实源纪律、`framework.md` §三、`audit/scripts/README.md` 判据来源），改治理分层或审计口径前按这些锚点查阅。

## 跨仓检出语义与 pin 纪律

跨仓 CI 检出的 ref 由依赖方向决定，不是全跟 main：

- **权威验派生 → 必须 pin**：本仓 `shared/pins/{console,hub,runner}.pin` 记录三仓检出点（完整 SHA），本仓 CI 的 contract job 按此检出三仓校验生成块；console 仓 CI 检出本仓用其 `contract/docs.pin`（原型生成块是 console src 的派生物）。不 pin 的判定会取决于跨仓推送时序（假红/漏检）。
- **派生读权威 → 跟随 live head**：三仓 CI 各自的 governance 自检读本仓 baseline @main；本仓 CI 的 contract check 读 console src @main。读权威当前头就是「服从当前权威」的定义，live 语义正确。
- **pin 维护时机**：改 baseline 或 console 契约源这类配套变更，先推派生仓（console/hub/runner），再在本仓同一 commit 内更新对应 pin 后推送本仓。
- **稳态收敛巡检**：本仓 CI 另有 `convergence` job（每日定时 + 手动触发），四仓全 live heads 重跑两项检查，兜住 stale pin 与「baseline 已改、三仓未跟齐」的收敛窗口；它不 gate 任何 push，FAIL 即真信号。

## 提交前 gate

`node ../software-distribution-platform-console/scripts/contract-sync.mjs --check && python3 shared/governance/sync.py --check`

- 本仓 CI（`.github/workflows/contract.yml`）push/PR 触发 contract job（三仓按 pin 检出重跑这两项，console 另以 @main 参与 contract check），只改文档或原型也会触发；每日定时触发 convergence job（全 live heads）。

# Docs 仓 AI 约定

## 三方一致（硬性）

- 已落地行为的事实源 = console 仓 `src/`；本仓 `console/CONSOLE-UI-DESIGN.md` §0 是未落地规格；`console/CONSOLE-UI-prototype.html` 是交互示意，非事实源。
- 改原型或设计文档前，先对账 console 源码；冲突时一律先与源码对齐，再补齐落后方。
- 原型与设计文档中的 `<!-- @sdp-contract BEGIN/END -->` 与 `// @sdp-contract BEGIN/END` 生成块由 console 仓 `pnpm contract:sync` 写入，**不要手改**；手改会被契约 gate 判 FAIL。
- 原型领先于实现的探索项写在生成块**外**并标 `PLANNED`，不参与比对。
- 权威层级与映射规则正文只在 `console/CONSOLE-UI-DESIGN.md` §0 与 `scripts/contract-lib.mjs`，本文件不复制。

## 提交前 gate

`node ../software-distribution-platform-console/scripts/contract-sync.mjs --check`

- 本仓 CI（`.github/workflows/contract.yml`）会在每次 push/PR 重复该检查，只改文档或原型也会触发。

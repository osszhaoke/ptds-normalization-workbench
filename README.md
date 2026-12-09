# PTDS 归一化工作台

Apple Silicon Mac 本地合成报告研究工具。工作台提供 OCR 逐行复核、归一化预览和 sJIA-MAS 三套 H5 规则的原文回查。专业审核为 `PENDING`，研究候选为 `adoptable=false`。

**[下载 1.0.3 Mac 便携版 ZIP](https://github.com/osszhaoke/ptds-normalization-workbench/releases/download/v1.0.3/PTDS-Workbench-Mac-arm64-sJIA-1.0.3.zip)** · [发布说明](https://github.com/osszhaoke/ptds-normalization-workbench/releases/tag/v1.0.3)

1. 在 Apple Silicon Mac 上完整解压 ZIP。随包 Node.js 的最低系统版本为 macOS 13.5。
2. 双击 **启动测试台.command**，浏览器会打开本机工作台。终端窗口显示本机网址；按 Control-C 停止服务。
3. 进入「OCR 报告复核」，从 `examples/` 载入 `sjia-yes.json`、`sjia-no.json` 或 `sjia-unknown.json`，与同名合成 PDF 对照。

CPython 3.13.18、Node.js 24.23.0 和 Rust CLI 随包提供。可选的 TermX 映射执行仍需 Java 17+。本研究包未经 Apple 公证；有额外安全策略的设备可能需要管理员批准。仅使用合成材料。

## 验收与组件

macOS 15 arm64 验收在引入测试包前检查新的文件系统根目录，确认没有 Python 或 Node.js。随后从解压目录运行服务，核对 SQLite 写入和回读、Rust CLI 与 HTTP 完整 JSON，并验证三组合成报告的 R1、R2、R3 结果。仓库内 `portable/` 提供固定上游输入的打包脚本和验收入口。还通过 macOS Launch Services 打开原包启动器并验证了本机服务。[验收记录](https://github.com/osszhaoke/ptds-normalization-workbench/actions/runs/48256340117)

第三方组件保留各自的许可证及版权声明，见包内 `licenses/` 和 `static/editor/3rdpartylicenses.txt`。TermX FML 编辑器已适配静态资源路径和同源消息检查。Mirobody Web 使用研究入口。新增运行时的版本、来源和 SHA-256 在 `RUNTIMES.json` 中。[1.0.2 历史版本](https://github.com/osszhaoke/ptds-normalization-workbench/releases/tag/v1.0.2)

This material contains content from LOINC (http://loinc.org). LOINC is copyright © Regenstrief Institute, Inc. and the Logical Observation Identifiers Names and Codes (LOINC) Committee and is available at no cost under the license at http://loinc.org/license. LOINC® is a registered United States trademark of Regenstrief Institute, Inc.

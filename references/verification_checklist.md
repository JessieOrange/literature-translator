# 译文核验口径（关系准 + 可核验）

翻译完成后逐项核对，结果写入 `verification.json`，每项给出 `checked / passed / flagged` 与明细。
脚本 `verify-relations` 做机械部分，以下第 4–7 项需模型语义复核。

## 1. 数字与单位

- 数值、数量级、小数位、百分比、单位（nm/µm/°C/K/mol/…）不得改变。
- 单位符号原样保留；数值与单位之间不擅自换算。

## 2. 公式

- 公式符号、上下标、LaTeX、编号原样保留；只翻译公式周围的说明文字。
- 公式为图片时保留图片引用与编号，标 `flagged`（内容需人工确认）。

## 3. 图表与编号

- Fig. N / Table N / 公式编号 / 章节号 与原文一致，不重编、不漏编。
- 图注、表头完整翻译，编号位置不变。

## 4. 文献引用标记

- `[n]`、`(Author, year)` 等引用标记原样保留，不增、不删、不改序。
- 参考文献条目无法解析时保留原文标记，不猜测条目内容，标 `flagged`。

## 5. 否定与限定

- 否定（not/no/without/unless/never）不得丢失、不得翻转成肯定。
- 限定（only/if/at least/up to/may/suggest/could）强度不得被夸大或弱化。
- 双重否定、局部否定（not all）按原义处理，不简化。

## 6. 因果与让步

- 因果（because/since/thus/therefore）与让步（although/despite/whereas）关系不得互换。
- 条件句的主从句关系保持，不颠倒因果方向。

## 7. 指代

- 代词（it/this/these/前者/后者）在目标语言中保持可解，必要时显式还原所指对象。
- 跨段指代与本段指代都要与上下文一致，不张冠李戴。

## 输出：待人工确认清单

凡存疑、译不准、图像内容、无法解析处，逐条列入 `needs_human_review`：
`{item, location, reason, suggestion}`。不得含混带过。

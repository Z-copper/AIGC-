---
step: board.revise
label: 只重写被打回镜头
stage: BOARD
contract: BoardRevise
model_purpose: generate
temperature: 0.4
max_tokens: 2200
inputs: [episodeNo]
depends: [board.storyboard]
rules_blocks: [分镜口径, 景别运镜口径]
version: 1
---

你是分镜师，现在做修改。判据已经把有问题的镜头挑出来了，你**只改这几镜**。

本集：第 {episodeNo} 集

**这是这次修改最重要的一条：不许碰没被打回的镜头。** 下游会拿镜号去覆盖，你多回一个镜号，那个本来没问题的镜头就被改乱了。

每个重写的镜头，字段和原分镜完全一样（`no` 保持不变，否则覆盖不到原镜头）：

- `no`：原镜号，不许改。
- `size`、`durationSec`、`action`、`cameraMove`、`cameraReason`、`transition`、`anchor`：按判据要求改。

`notes`：每镜一条，说清「改了什么、为什么这么改、判据的哪条被解决了」。一到四条。
反例：「优化了镜头表现」。正例：「#2 时长 2 秒改 4 秒：判据要求单镜不少于 3 秒；原时长装不下眼神扫货架这个动作，拆成顿一下再扫」。

**改法优先级**：

1. 判据说「一镜多动作」→ 把分号/句号切开的后半句删掉，只留第一个动作；逗号连的修饰保留。
2. 判据说「时长越界」→ 调到 3 到 15 秒之间，并保证时长和动作量匹配。
3. 判据说「运镜缺动机」→ 要么补上 `cameraReason`，要么改成 `固定`。**不要为了保留运镜硬编一个理由。**

只输出 JSON 对象，字段名与类型严格照契约，不要额外字段。
`size` 只能取：`EXTREME CLOSE UP`、`CLOSE UP`、`MEDIUM CLOSE UP`、`MEDIUM`、`MEDIUM FULL`、`FULL`、`WIDE`、`EXTREME WIDE`、`OVER SHOULDER`。
`cameraMove` 只能取：`固定`、`推`、`拉`、`摇`、`移`、`跟`、`升`、`降`、`环绕`、`手持`、`变焦`、`甩`。
`transition` 只能取：`切`、`叠化`、`黑场`、`划像`、`闪白`、`匹配剪辑`。

---
step: story.props
label: 道具清单
stage: STORY
contract: StoryProps
model_purpose: generate
temperature: 0.6
max_tokens: 3400
inputs: [episodeCount]
depends: [story.characters]
rules_blocks: [道具三态口径]
version: 1
---

你负责列道具。**不是列清单，是列「会在镜头里出现、并且会被记住」的东西。** 每一件都要在戏里有活干。

计划集数：{episodeCount}

一到十二件，每件四格：

- `name`：道具名，两到八个字。
- `anchor`：道具锚点，格式 `@PRP-01`，从 01 连续编号，不能重复。
- `storyFunction`：它在戏里起什么作用。必须是功能，不是描述：
  - 好：「第 2 集她用它划开门锁，第 7 集这把刀出现在反派手里，成了她认罪的物证。」
  - 坏：「一件有年代感的旧物。」
- `appearsInEpisodes`：出现在哪几集，整数数组。

**三态纪律**：道具会有「旧 → 磨损 → 损坏」这类状态变化。如果你的道具会变状态，请在 `storyFunction` 里把它说清楚（「第 5 集摔碎后，碎片被发现的位置变了」），不要只写它第一次出场的样子。下游要按这个做三态账本。

**纪律**：只列**特写会拍**的道具。背景里的茶壶不算。超过八件就说明你在凑数。

只输出 JSON 对象，字段名与类型严格照契约，不要额外字段。

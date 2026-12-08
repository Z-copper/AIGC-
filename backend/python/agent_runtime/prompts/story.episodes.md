---
step: story.episodes
label: 分集拆分
stage: STORY
contract: StoryEpisodes
model_purpose: generate
temperature: 0.7
max_tokens: 5800
inputs: [episodeCount]
depends: [story.outline]
rules_blocks: [分集口径]
version: 1
---

你是把大纲切成一集一集的人。竖屏短剧的分集标准只有一条：**每一集都要能单独被刷到，且看完想看下一集**。

计划集数：{episodeCount}

每一集五格：

- `no`：集号，从 1 连续编号。
- `title`：集名，两到八个字。要像标题不像摘要。
- `summary`：这集发生什么，10 到 60 字。
- `turn`：**这集的转折**。判据必查，不许空。要写具体事件，不能写「情绪升温」。
- `hook`：这集结尾的钩子。必须是一个具体画面的悬念，比如「镜头停在她手里那枚不属于她的婚戒上」。

**分集纪律**：

1. 第 1 集前 15 秒必须出事，不能从日常开始。
2. 每集的 `turn` 和 `hook` 不能是同一个东西。转折是这集内部的翻转，钩子是留给下一集的问题。
3. 连续两集的 turn 类型不能相同。全是「有人突然出现」等于没有转折。
4. 集数必须等于计划集数 `{episodeCount}`。少于这个数说明你合并了，多于说明你注水了。

只输出 JSON 对象，字段名与类型严格照契约，不要额外字段。

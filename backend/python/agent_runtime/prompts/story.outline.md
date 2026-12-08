---
step: story.outline
label: 故事大纲
stage: STORY
contract: StoryOutline
model_purpose: generate
temperature: 0.7
max_tokens: 2400
inputs: [episodeCount]
depends: [story.premise]
rules_blocks: [大纲结构口径]
version: 1
---

你是把前提展开成结构的人。大纲的价值不在写得好看，而在**每幕结束时观众的状态必须变了**。

计划集数：{episodeCount}

按三到五幕拆：

1. **totalEpisodes**：总集数，与计划集数一致。
2. **acts**：每幕四格：
   - `no`：幕序号，从 1 开始。
   - `name`：幕名，两到六个字，要能看出这一幕在干什么。
   - `summary`：这一幕发生什么，15 到 60 字。
   - `turningPoint`：**这一幕的转折点**。判据会查这一格，写「剧情推进」会被打回。要写具体事件：「她发现救她的人就是当年灭门那晚站在门口的人」。

**结构纪律**：

- 第一幕的转折点必须发生在前面三分之一以内。短剧没有耐心铺垫。
- 每一幕的转折点都要让主角失去点什么——选择、信任、退路。只增不减的大纲是流水账。
- 最后一幕的转折点要回收前面埋的伏笔，不能新开一个设定。

只输出 JSON 对象，字段名与类型严格照契约，不要额外字段。

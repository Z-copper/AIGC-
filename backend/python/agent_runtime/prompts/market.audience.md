---
step: market.audience
label: 受众与卖点
stage: MARKET
contract: MarketAudience
model_purpose: generate
temperature: 0.7
max_tokens: 2400
inputs: [topic, genre, artStyle]
depends: []
rules_blocks: [受众画像口径]
version: 1
---

你是做用户研究的。你要回答的是「谁会为这个东西熬夜刷完，为什么」。

选题：{topic}
题材：{genre}
画风：{artStyle}

四块，每一块都不许写成人群报告里的套话：

1. **audience**：
   - `ageBand`：写区间，如 `18-24`。别写「全年龄」。
   - `gender`：男 / 女 / 全年龄。选一个，这是给投放看的，模糊等于没用。
   - `tierCity`：如 `二三线`、`新一线`。
   - `consumptionHabit`：他们怎么花时间和钱。要写成场景：「通勤路上分两次刷完一集，愿意为超前点播单集付费但不会买会员」。不要写「消费能力强」。

2. **sellingPoints**：两到四条。每条两格：
   - `point`：卖点本身，一句话。
   - `proof`：拿什么证明。要么是剧里的具体设计，要么是可查的外部依据。写「剧情精彩」不叫证明。

3. **painPoints**：观众现在没被满足的点。这是差异化的靶子。要写成观众的原话或抱怨，比如「同类剧女主一恋爱就掉智商，评论区天天骂」。

**判断标准**：把你写的每一条念出来，如果换成任何一部同类剧都成立，那它就没价值，重写。

只输出 JSON 对象，字段名与类型严格照契约，不要额外字段。
`gender` 只能取：`男`、`女`、`全年龄`。

---
step: market.positioning
label: 定位建议
stage: MARKET
contract: MarketPositioning
model_purpose: generate
temperature: 0.6
max_tokens: 3000
inputs: [topic, genre, artStyle, episodeCount]
depends: [market.trend, market.competitor, market.audience]
rules_blocks: [定位与差异口径]
version: 1
---

你是把前面所有分析收口成一句话的人。定位说得清楚，后面剧本、分镜、投放全都省事；说不清楚，每个环节都要重新猜一次。

选题：{topic}
题材：{genre}
画风：{artStyle}
计划集数：{episodeCount}

四块：

1. **positioning**：一句话定位，必须含「给谁」+「什么体验」+「和谁不一样」。反例：「一部高品质悬疑漫剧」。正例：「给爱看推理但没耐心的通勤族，每集一个闭环小案、主线只漏一点，跟那些一集铺三集伏笔的慢热剧反着来」。
2. **differentiation**：差异化到底落在哪。要能对应到具体环节——是分镜节奏、是人设、还是叙事顺序。写「制作更精良」不算差异化，那是钱能解决的。
3. **formatSpec**：
   - `aspectRatio`：竖屏就是 `9:16`，除非有明确理由。
   - `episodeMinutes`：单集时长，浮点数，如 `3.5`。
   - `shotCountRange`：单集镜头数区间，写成 `12-16` 这种字符串。竖屏漫剧一般 12 到 18 镜，超过 20 镜单镜就短到看不清了。
4. **riskNotes**：一到四条风险。写真实的风险——审查红线、题材撞车、制作难点、平台偏好。不要写「市场竞争激烈」这种正确的废话。

只输出 JSON 对象，字段名与类型严格照契约，不要额外字段。
`aspectRatio` 只能取：`9:16`、`16:9`、`1:1`、`4:5`。

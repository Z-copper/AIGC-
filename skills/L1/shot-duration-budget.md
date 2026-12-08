---
name: shot-duration-budget
priority: 15
task_types: [board.timing, board.storyboard]
domain: 分镜
source: 自建，依据竖屏漫剧 3 分钟单集的实测节奏
license: 自有
applies_to: 单集分镜的时长排布、总时长核算
invalid_when: 做横屏或单集超过 10 分钟时，3 到 15 秒的单镜区间不再适用
---

# 单镜时长区间

单个镜头时长控制在 3–15 秒。这个区间来自视频模型的可生成范围，超出就得拆镜或改时长。

- 低于 3 秒：观众看不清，模型也很难稳定出片
- 高于 15 秒：超出单次生成上限，必须拆
- 一集 3 分钟竖屏漫剧，通常 12–16 镜；镜头数明显偏离就要回头看分集拆分

判据对应：`shot.duration_range`

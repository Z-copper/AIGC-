---
name: shot-duration-budget
priority: 15
task_types: [board.timing, board.storyboard]
---

# 单镜时长区间

单个镜头时长控制在 3–15 秒。这个区间来自视频模型的可生成范围，超出就得拆镜或改时长。

- 低于 3 秒：观众看不清，模型也很难稳定出片
- 高于 15 秒：超出单次生成上限，必须拆
- 一集 3 分钟竖屏漫剧，通常 12–16 镜；镜头数明显偏离就要回头看分集拆分

判据对应：`shot.duration_range`

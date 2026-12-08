---
name: shot-one-action
priority: 10
task_types: [board.storyboard, board.revise, board.judge]
domain: 分镜
source: 自建，依据判据 shot.one_action 的踩坑记录
license: 自有
applies_to: 分镜稿生成、镜头判据检查
invalid_when: 长镜头调度类内容（一镜到底）不适用，那类镜头本就要求连续动作
---

# 一镜一动作

一个镜头只写一个可拍动作。要写第二个动作，就开下一个镜头。

- 「推门进店并回头瞪他一眼」→ 拆成两镜：推门进店 / 回头瞪眼
- 动作太多时，时长会被迫拉长，模型出片也更容易糊
- 拆分后如果总时长超了，优先砍信息量最低的那一镜，不要合并动作

判据对应：`shot.one_action`

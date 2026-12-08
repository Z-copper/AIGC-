---
name: camera-motivation
priority: 20
task_types: [board.storyboard, board.revise]
domain: 分镜
source: 自建，依据判据 shot.camera_motivation 的踩坑记录
license: 自有
applies_to: 分镜稿生成、被打回镜头的定向重写
invalid_when: 单镜短于 4 秒时运镜来不及成立，此时应变固定而非补理由
---

# 运镜必须有动机

运镜不是装饰。写运镜就得说清为什么动。

- 固定：信息已经够，动反而干扰
- 推：观众需要更近地看清情绪或细节
- 拉：要交代人物与环境的关系
- 跟：主体在移动，镜头得跟上

只写「推/拉/摇」而不给理由的，判据直接打回。

判据对应：`shot.camera_motivation`

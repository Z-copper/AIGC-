# 第三期：接真实出图出片

> 状态：**代码完成，仅图片真跑通**。视频/配音/人脸比对已接线，未真跑（余额不足、能力未接）。

## 已经接通的

| 环节 | 实现 | 引擎 | 真跑过 | 成本 |
|---|---|---|---|---|
| `board.refimage` 角色定妆照 | `agents/imagegen.py` | 即梦 CLI（创作画布） | ✅ 2 张 | 3 积分/张（2K） |
| `board.firstframe` 镜头首帧图 | 同上 | 同上 | ❌ | 3 积分/张 |
| `media.sample` 样片 | `agents/videogen.py` | 同上（Seedance 1.0 Fast） | ❌ | 2 积分/秒（5 秒=10） |
| `media.render` 全量出片 | 同上 | 同上 | ❌ | 同上 |
| `media.redo` 漂移重出 | 同上 | 同上 | ❌ | 同上 |
| `media.edit` 剪辑合成 | `agents/editor.py` | 本地 ffmpeg | ✅ 3 段拼 15 秒 | 0 |
| `media.final` 成片校验 | 同上 | 同上 | ✅ | 0 |
| `media.audio` 配音清单 | `agents/deterministic.py` | 纯计算 | ✅ 13 条 | 0 |
| `media.sample-check` 样片检查 | 同上 | 纯计算（结构） | ❌ | 0 |
| `media.identity` 逐镜身份比对 | 同上 | **仅结构，人脸比对未接** | ❌ | 0 |

## 开关（都在 `launchers/svc-agent.bat`）

```bat
set JIMENG_IMAGE_MODE=real        REM mock 则不联网、不出图，回落占位
set JIMENG_IMAGE_MAX_CHARS=2      REM 每次最多出几张定妆照（3 积分/张）
set JIMENG_VIDEO_MODE=mock        REM 视频默认关，改 real 才出片（2 积分/秒）
set JIMENG_VIDEO_MAX_SHOTS=3      REM 单轮最多出几镜
```

两个 `_MODE` 缺省都是 `mock`；**不显式打开就不会花钱**。幂等侧车（`*.json` 记 resourceId）保证同 runNo 重跑不重复扣费。

## 能力边界（实测出来的，别再猜）

1. **非会员**：短剧画布（`jimeng-novel`）所有视频模型都要求会员；只有创作画布（`dreamina-canvas`）的 `seedance_pro_fast`（Seedance 1.0 Fast）能跑。
2. **t2v 不收参考图**（`materials max=0`），`first_last_frame` 只收 1 张首帧。所以人物一致性靠提示词外观白描，不靠参考图。
3. **时长只有 5 / 10 秒两档**（`duration_ms` 5000–10000 step 1000）。分镜写 4 秒会被就近拉到 5 秒。
4. **视频无音轨**：1.0 Fast 不出声，配音要另接 TTS（`media.audio` 目前只出清单）。
5. **人脸比对未接入**：`media.identity` 只做结构校验，`drifted` 恒为空，重出需人工指定 `variables.driftShots`。
6. **水印**：左下/右下「AI生成」「即梦AI」是平台合规标识，不裁不抹。

## 落位约定

```
.artifacts/<runNo>/cast/<ANCHOR>_FRONT.png      定妆照
.artifacts/<runNo>/boards/firstframe/S01.png    首帧图
.artifacts/<runNo>/shots/S01.mp4                片段
.artifacts/<runNo>/episode/E01.mp4              成片
```

payload 一律返回 `/artifacts/...` 相对地址，控制面 `WebConfig` 直出、前端 `isRealImage` 认账；`mock://` 一律当没有图。

## 判据

这 10 个环节都挂了**自己的**判据（`judges/rules.py`），不再走阶段兜底——否则分镜规则会拿去判视频产物，时长/景别对不上就误杀。其中 `media.audio` 和 `media.identity` 有「不许假装」的硬约束：声明 `not-wired` 时可以过，但编造漂移清单或伪造配音状态会被打回。

## 还没做

- 三视图 SIDE/BACK（3 积分/人/张）
- TTS：选音色、按字计费、字幕对齐
- 人脸比对：本地模型或云端接口
- 首帧图 → 视频的首帧模式串起来（`first_last_frame` 已验证可传 1 张图，但还没串进 `media.render`）

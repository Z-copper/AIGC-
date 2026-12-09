# 第三期：接真实出图出片

> 状态：**代码全部接线完成（34/34 环节无占位兜底）**。真跑过的只有图片与本地合成；视频与 TTS 代码就绪、未真跑。

## 已经接通的

| 环节 | 实现 | 引擎 | 真跑过 | 成本 |
|---|---|---|---|---|
| `board.refimage` 角色定妆照 | `agents/imagegen.py` | 即梦 CLI（创作画布） | ✅ 2 张正面 | 3 积分/张（2K） |
| `board.refimage` 侧/背三视图 | 同上（`i2i` 挂正面图作参考） | 同上 | ❌ | 3 积分/张 |
| `board.firstframe` 镜头首帧图 | 同上 | 同上 | ❌ | 3 积分/张 |
| `media.sample` 样片 | `agents/videogen.py` | 同上（Seedance 1.0 Fast） | ❌ | 2 积分/秒（5 秒=10） |
| `media.render` 全量出片 | 同上（默认吃首帧图走首帧模式） | 同上 | ❌ | 同上 |
| `media.redo` 漂移重出 | 同上（按 `drifted` 或 `variables.driftShots`） | 同上 | ❌ | 同上 |
| `media.audio` 配音 | `agents/audiogen.py`（默认只出清单） | 即梦 TTS（seedtts3） | ✅ 清单 13 条 | 按字计费 |
| `media.edit` 剪辑合成 | `agents/editor.py` | 本地 ffmpeg | ✅ 3 段拼 15 秒 | 0 |
| `media.final` 成片校验 | 同上 | 同上 | ✅ | 0 |
| `media.sample-check` 样片检查 | `agents/deterministic.py` | 纯计算（结构） | ❌ | 0 |
| `media.identity` 逐镜身份比对 | 同上（首帧 dHash） | 纯计算（ffmpeg） | ✅ 真视频 3 段 | 0 |

## 开关（都在 `launchers/svc-agent.bat`）

```bat
set JIMENG_IMAGE_MODE=real          REM mock 则不联网、不出图，回落占位
set JIMENG_IMAGE_MAX_CHARS=2        REM 每次最多出几个角色（每张 3 积分）
set JIMENG_REFIMAGE_VIEWS=FRONT     REM FRONT / FRONT,SIDE,BACK —— 三视图要显式打开
set JIMENG_VIDEO_MODE=mock          REM 视频默认关，改 real 才出片（2 积分/秒）
set JIMENG_VIDEO_MAX_SHOTS=3        REM 单轮最多出几镜
set JIMENG_CHAIN=firstframe         REM 有首帧图就用首帧模式锁脸；none 退回纯文生视频
set JIMENG_AUDIO_MODE=plan          REM plan=只出配音清单；real=逐条合成
set JIMENG_TTS_VOICE=               REM 不填则按模型取第一个可用音色
set JIMENG_IDENTITY_MAX_DIST=16     REM dHash 漂移阈值（越大越宽松）
```

`_MODE` 缺省全是 mock / plan；**不显式打开就不会花钱**。幂等侧车（`*.json` 记 resourceId）保证同 runNo 重跑不重复扣费。

## 能力边界（实测出来的，别再猜）

1. **非会员**：短剧画布（`jimeng-novel`）所有视频模型都要求会员；只有创作画布（`dreamina-canvas`）的 `seedance_pro_fast`（Seedance 1.0 Fast）能跑。
2. **t2v 不收参考图**（`materials max=0`），`first_last_frame` 只收 1 张首帧。所以要么纯提示词，要么首帧模式，没有「多参考图」这条路。
3. **时长只有 5 / 10 秒两档**（`duration_ms` 5000–10000 step 1000）。分镜写 4 秒会被就近拉到 5 秒。
4. **视频无音轨**：1.0 Fast 不出声，配音走 TTS 另接。
5. **身份比对是 dHash，不是人脸识别**：能反映「画面整体像不像」（实测三段不同场景距离 34–38，同图 0），回答不了「是不是同一张脸」。真要人脸，得装本地人脸库或接云端。
6. **水印**：左下/右下「AI生成」「即梦AI」是平台合规标识，不裁不抹。

## 落位约定

```
.artifacts/<runNo>/cast/<ANCHOR>_<VIEW>.png      定妆照（FRONT/SIDE/BACK）
.artifacts/<runNo>/boards/firstframe/S01.png     首帧图
.artifacts/<runNo>/shots/S01.mp4                 片段
.artifacts/<runNo>/audio/S01_B01.mp3             配音
.artifacts/<runNo>/episode/E01.mp4               成片
```

payload 一律返回 `/artifacts/...` 相对地址，控制面 `WebConfig` 直出、前端 `isRealImage` 认账；`mock://` 一律当没有图。

## 判据

这 10 个环节都挂了**自己的**判据（`judges/rules.py`），不再走阶段兜底——否则分镜规则会拿去判视频产物，时长/景别对不上就误杀。其中三条是「不许假装」的硬约束：

- `media.audio`：`plan` 模式可以过，但把配音项标成「已配音」会被打回；`real` 模式必须有 `audioUrl`
- `media.identity`：必须声明比对方式；`dhash-frame` 必须给阈值，漂移镜号不能凭空出现
- `board.refimage`：每个角色的 views 必须是真图或显式 mock

## 字幕（`media.edit` / `media.final`，本地 ffmpeg，0 积分）

时间轴怎么来的（这一步是重点，不是「有字幕就行」）：

1. 镜头窗口 = `media.render` 里每个 `durationSec` 累加出的 `[start, end]`；
2. 台词顺序吃 `media.audio` 的 `voiceoverItems`（剧本顺序，不做语义重排）；
3. 一条台词优先落在它开始时的镜头窗口内，装不下就顺延到下一个窗口，
   **宁可截短也不跨镜头**——跨镜头的字幕观众读不到；
4. 长台词按标点切成 ≤18 字的小句，按字数比例分时间（中文 5 字/秒）。
5. 真配音存在时（`voiceoverItems` 带 `audioUrl`）读 mp3 真实时长，精度更高。

三种输出模式（`JIMENG_SUBTITLE_MODE`）：

| 值 | 行为 | 适用 |
|---|---|---|
| `soft`（缺省） | 作为独立字幕轨封进 mp4（`mov_text`），视频流直接复制 | 后期还要改字幕，不损画质 |
| `burn` | 用 libass 烧进画面（微软雅黑、白字黑边、底边距 36） | 直接发平台，任何播放器都显示 |
| `off` | 不生成 | 不需要字幕时 |

产物字段：`subtitles`（soft/burn/srt-only/off/no-lines）、`subtitleCues`、`subtitlePath`、`subtitleSource`（chars-weighted / tts-duration）、`subtitleError`。
**没有台词时写 `no-lines`，不编空字幕**；封装失败降级为 `srt-only` 并保留错误信息，不让一条已经能播的成片变 FAILED。

## 人脸比对（`media.identity`）

三档后端，按可用性自动选，`identityCheck` / `backend` 明确写进产物，绝不混说：

| 后端 | 检测 | 比对 | 能力 |
|---|---|---|---|
| `yunet-sface` | YuNet（DNN） | SFace 128 维 embedding，余弦距离 | **真·人脸识别**，跨镜头认人 |
| `yunet` / `cv2-haar` | YuNet / Haar | HOG 特征，余弦距离 | 比画面指纹强，但不如 embedding |
| `skin-region` | 肤色分割 + 连通域 | 同上 | 零依赖兜底，雨夜暖光下会误检 |
| `dhash-frame` | 无 | 整幅首帧 9×8 指纹 | 只能说画面像不像 |

**阈值必须按后端分开**，这是踩过的坑：SFace 和 HOG 的数值根本不在一个尺度。

| 后端 | 默认阈值 | 标定样本 |
|---|---|---|
| SFace | **0.55** | 同人同片 0.24 / 同角色跨镜头生成 0.49 / 异人 0.93~0.96 |
| HOG | 0.32 | 同人 0.18 / 异人 0.52~0.60 |
| dHash | 0.25（16/64 比特） | 整幅画面，本来就粗 |

> 之前统一用 0.32 时，「同一角色相邻两次生成」距离 0.485 会被判成漂移，白白触发重出（每个镜头都要花积分）。改成按后端取值后不会了。

检测层的四道过滤（Haar 路径用，YuNet 自带置信度门槛）：

1. **多参数投票**——真脸会被 4 组参数反复检出，误检只在宽松组出现；
2. **肤色占比 ≥ 0.30**——真脸 0.53、暖光窗户 0.11、积水反光 0.41；
3. 脸中心必须在画面上 58% 以内；
4. 框内亮度均值 28~215、标准差 ≥ 10。

### 模型怎么来（不进仓库）

```bash
python scripts/fetch_vision_models.py -x 127.0.0.1:7897   # 走本地代理
```

- `yunet.onnx` 232 KB、`sface.onnx` 38 MB，来源是 `opencv/opencv_zoo`
- **必须走 `media.githubusercontent.com`**：走 `raw.githubusercontent.com` 只会拿到 131 字节的 Git LFS 指针
- 缺模型不会崩：自动降级到 Haar / HOG / dHash，并在 `backend` 里声明

### 中文路径（同一个坑，两处）

opencv 读模型打不开含中文的路径（项目根目录就叫「AIGC漫剧自动化」）：

- Haar xml → 报 `Can't open file ... in read mode`，**静默返回空框**
- onnx → 抛 `Bad argument` 直接失败

代码里统一用 `_ascii_safe()`：模型仍放项目里，加载时复制到 `%TEMP%\aigc-cv-models\` 再读。

## 还没做

- 真跑一次全链路（出图 → 首帧 → 出片 → 比对 → 重出 → 合成 → 对账）
- 人脸库的「预建底库」：现在每批只在批内比第一张脸，跨**运行**比对还没接




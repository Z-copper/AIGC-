"""封闭词表。

「封闭」的意思是：模型只能从这些值里挑，吐别的值直接判校验失败。
好处是下游判据、前端下拉、数据库枚举全都对得上，不用写「同义词归一化」这种泥巴代码。

这批词表在 P2-4 分镜规格引擎里还会再用一次（景别 / 运镜 / 转场），
所以集中一处，别让两份枚举悄悄漂移。
"""

from __future__ import annotations

from typing import Literal, get_args

# ---- 题材 ----
SubGenre = Literal[
    "都市异能", "古装权谋", "悬疑推理", "甜宠", "复仇",
    "末世", "玄幻", "校园", "职场", "家庭",
    "科幻", "民俗恐怖",
]

# ---- 热度态势 ----
HeatLevel = Literal["HOT", "RISING", "STABLE", "COOLING"]

# ---- 分发平台 ----
Platform = Literal["抖音", "快手", "红果", "番茄", "B站", "视频号"]

# ---- 市场结论 ----
Verdict = Literal["GO", "GO_WITH_RISK", "HOLD", "NO_GO"]

# ---- 剧本审稿结论（story.review）----
# pass=可进制作；warn=有瑕疵但能放行；fail=必须改
ReviewVerdict = Literal["pass", "warn", "fail"]

# ---- 受众性别 ----
AudienceGender = Literal["男", "女", "全年龄"]

# ---- 画幅 ----
AspectRatio = Literal["9:16", "16:9", "1:1", "4:5"]

# ---- 景别（9 种，与分镜规格引擎同源）----
ShotSize = Literal[
    "EXTREME CLOSE UP", "CLOSE UP", "MEDIUM CLOSE UP",
    "MEDIUM", "MEDIUM FULL", "FULL",
    "WIDE", "EXTREME WIDE", "OVER SHOULDER",
]

# ---- 运镜（12 种）----
CameraMove = Literal[
    "固定", "推", "拉", "摇", "移", "跟",
    "升", "降", "环绕", "手持", "变焦", "甩",
]

# ---- 转场（6 种）----
Transition = Literal["切", "叠化", "黑场", "划像", "闪白", "匹配剪辑"]

# ---- 情绪基调 ----
Tone = Literal["压抑", "紧张", "轻快", "温情", "悲怆", "荒诞", "热血"]


def allowed(value: object) -> list[str]:
    """取出某个 Literal 的全部合法值，用于写进提示词。"""
    return list(get_args(value))


def render_vocab(hint: str) -> str:
    """把词表渲染成提示词里的一段，避免模型自己发明值。"""
    table = {
        "SubGenre": SubGenre,
        "HeatLevel": HeatLevel,
        "Platform": Platform,
        "Verdict": Verdict,
        "AudienceGender": AudienceGender,
        "AspectRatio": AspectRatio,
        "ShotSize": ShotSize,
        "CameraMove": CameraMove,
        "Transition": Transition,
        "Tone": Tone,
    }
    values = table.get(hint)
    if not values:
        return ""
    return "、".join(f"`{v}`" for v in allowed(values))

"""15 个文本环节的输出契约。

三条纪律，写在最前面免得后来人推翻：

1. **extra="forbid"**。模型多吐一个字段就是校验失败。不加这条，模型会自作主张
   加 `explanation`、`confidence`，下游只能靠 `payload.get()` 猜有没有，脏得很快。
2. **字段名用 camelCase**，和现有 payload / 前端 / 判据一致。改革字段名等于让
   三个地方同时改，收益为零。
3. **枚举一律来自 lexicon**，不在模型里写裸 str。裸 str 等于没有约束。

`_meta` 不在这里：它是运行时注入的记账信息，不属于模型的产出。
"""

from __future__ import annotations

from typing import List, Literal, Type

from pydantic import BaseModel, ConfigDict, Field

from agents.lexicon import (
    AspectRatio, AudienceGender, CameraMove, HeatLevel, Platform,
    ReviewVerdict, ShotSize, SubGenre, Tone, Transition, Verdict,
)


class _Base(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


# ======================= 复用子结构 =======================

class Comparable(_Base):
    """对标作品。market.competitor 与 market.report 共用。"""

    title: str = Field(min_length=1, max_length=40)
    platform: Platform
    heatLevel: HeatLevel
    why: str = Field(min_length=4, max_length=150, description="本作可以借它的什么")
    gap: str = Field(min_length=4, max_length=150, description="它没做好、我们能补的缺口")


class AudienceProfile(_Base):
    ageBand: str = Field(min_length=2, max_length=12, description="如 18-30")
    gender: AudienceGender
    tierCity: str = Field(min_length=2, max_length=20, description="如 二三线")
    consumptionHabit: str = Field(min_length=4, max_length=150)


class FormatSpec(_Base):
    aspectRatio: AspectRatio
    episodeMinutes: float = Field(gt=0, le=30)
    shotCountRange: str = Field(min_length=3, max_length=12, description="如 12-16")


class Shot(_Base):
    """分镜镜头。字段是判据直接读的，改名等于判据失效。"""

    no: int = Field(ge=1, le=99)
    size: ShotSize
    durationSec: float = Field(ge=3.0, le=15.0)
    action: str = Field(min_length=2, max_length=80, description="单一动作，不要用分号串多个")
    cameraMove: CameraMove
    cameraReason: str = Field(max_length=100, description="运镜为固定时可为空串")
    transition: Transition | None = None
    anchor: str = Field(min_length=1, max_length=24, description="场景锚点，如 @SCN-01")


class CharacterAnchor(_Base):
    name: str = Field(min_length=1, max_length=20)
    anchor: str = Field(min_length=1, max_length=24, description="如 @CHR-01")


# ======================= MARKET 六个环节 =======================

class MarketTopic(_Base):
    """market.topic 选题拆解"""

    subgenre: SubGenre
    coreConflict: str = Field(min_length=8, max_length=140, description="一句话说清谁和谁为什么斗")
    protagonist: str = Field(min_length=6, max_length=140)
    targetReader: str = Field(min_length=6, max_length=140)
    hookLines: List[str] = Field(min_length=1, max_length=4, description="开头三秒抓人的钩子")
    subgenreMatch: str = Field(
        default="",
        max_length=200,
        description="自定义题材时必填：它对应市面上的哪几类题材族、竞争烈度如何；词表内题材填空串",
    )
    marketKeywords: List[str] = Field(
        default=[],
        max_length=6,
        description="自定义题材时给出 2-6 个可在内容平台搜到对标题材的关键词；词表内题材给空列表",
    )


class TrendItem(_Base):
    name: str = Field(min_length=2, max_length=30)
    evidence: str = Field(min_length=6, max_length=150, description="凭什么这么说，要具体")
    implication: str = Field(min_length=6, max_length=150, description="对本作意味着什么")


class MarketTrend(_Base):
    """market.trend 题材趋势分析"""

    genre: SubGenre
    heatLevel: HeatLevel
    windowMonths: int = Field(ge=1, le=24)
    trends: List[TrendItem] = Field(min_length=1, max_length=6)


class MarketCompetitor(_Base):
    """market.competitor 对标作品拆解"""

    comparables: List[Comparable] = Field(min_length=2, max_length=6)


class SellingPoint(_Base):
    point: str = Field(min_length=4, max_length=40)
    proof: str = Field(min_length=6, max_length=150, description="拿什么证明这个卖点成立")


class MarketAudience(_Base):
    """market.audience 受众与卖点"""

    audience: AudienceProfile
    sellingPoints: List[SellingPoint] = Field(min_length=2, max_length=5)
    painPoints: List[str] = Field(min_length=1, max_length=6, description="观众当下没被满足的点")


class MarketPositioning(_Base):
    """market.positioning 定位建议"""

    positioning: str = Field(min_length=10, max_length=150, description="一句话定位，含差异点")
    differentiation: str = Field(min_length=10, max_length=150)
    formatSpec: FormatSpec
    riskNotes: List[str] = Field(min_length=1, max_length=5)


class MarketReport(_Base):
    """market.report 市场分析报告（本阶段唯一带 GATE 的环节）"""

    summary: str = Field(min_length=30, max_length=300)
    verdict: Verdict
    comparables: List[Comparable] = Field(min_length=2, max_length=6)
    audience: AudienceProfile
    positioning: str = Field(min_length=10, max_length=150)
    risks: List[str] = Field(min_length=1, max_length=6)


# ======================= STORY 七个环节 =======================

class CharacterBrief(_Base):
    name: str = Field(min_length=1, max_length=20)
    want: str = Field(min_length=4, max_length=60, description="他想要的")
    wound: str = Field(min_length=4, max_length=60, description="他被什么伤过")
    flaw: str = Field(min_length=4, max_length=60, description="他的致命缺陷")


class StoryPremise(_Base):
    """story.premise 故事前提"""

    logline: str = Field(min_length=15, max_length=200, description="一句话卖点")
    genre: SubGenre
    protagonist: CharacterBrief
    dilemma: str = Field(min_length=10, max_length=160, description="主角当下最大的困境")
    twist: str = Field(min_length=10, max_length=160, description="全剧最大的反转")
    tone: Tone


class Act(_Base):
    no: int = Field(ge=1, le=9)
    name: str = Field(min_length=2, max_length=20)
    summary: str = Field(min_length=15, max_length=150)
    turningPoint: str = Field(min_length=6, max_length=140)


class StoryOutline(_Base):
    """story.outline 故事大纲（GATE）"""

    totalEpisodes: int = Field(ge=1, le=40)
    acts: List[Act] = Field(min_length=3, max_length=6)


class Episode(_Base):
    no: int = Field(ge=1, le=40)
    title: str = Field(min_length=2, max_length=24)
    summary: str = Field(min_length=10, max_length=150)
    turn: str = Field(min_length=6, max_length=110, description="本集转折，判据必查")
    hook: str = Field(min_length=6, max_length=110, description="结尾钩子")


class StoryEpisodes(_Base):
    """story.episodes 分集拆分（GATE）"""

    episodes: List[Episode] = Field(min_length=1, max_length=40)


class Scene(_Base):
    anchor: str = Field(min_length=1, max_length=24, description="如 @SCN-01")
    name: str = Field(min_length=1, max_length=24)
    timeOfDay: str = Field(min_length=1, max_length=12, description="如 夜/雨夜/清晨")
    description: str = Field(min_length=10, max_length=150)


class StoryWorld(_Base):
    """story.world 世界观与场景"""

    rules: List[str] = Field(min_length=1, max_length=8, description="这个世界必须遵守的硬规则")
    scenes: List[Scene] = Field(min_length=1, max_length=12)


class Character(_Base):
    name: str = Field(min_length=1, max_length=20)
    anchor: str = Field(min_length=1, max_length=24, description="如 @CHR-01")
    role: str = Field(min_length=1, max_length=16, description="如 主角/对手/帮手")
    # 人物内核三项：语义评审按 want/wound/flaw 是否互为因果来判人物是不是空的。
    # 以前契约里只有外形六项，评审却要这三项，模型永远产不出来 → 每轮 fail → 两轮转人工。
    want: str = Field(min_length=4, max_length=60, description="他想要什么（驱动行动的目标）")
    wound: str = Field(min_length=4, max_length=60, description="他被什么伤过（造就现在的他）")
    flaw: str = Field(min_length=4, max_length=60, description="致命缺陷（会让他付出代价）")
    look: str = Field(min_length=10, max_length=160, description="可画的外貌，要能落笔")
    ageBand: str = Field(min_length=2, max_length=12)
    locked: List[str] = Field(min_length=1, max_length=8, description="出图时不许变的特征")


class StoryCharacters(_Base):
    """story.characters 角色设定"""

    characters: List[Character] = Field(min_length=1, max_length=10)


class Prop(_Base):
    name: str = Field(min_length=1, max_length=20)
    anchor: str = Field(min_length=1, max_length=24, description="如 @PRP-01")
    storyFunction: str = Field(min_length=6, max_length=150, description="它在戏里起什么作用")
    appearsInEpisodes: List[int] = Field(min_length=1, max_length=24)


class StoryProps(_Base):
    """story.props 道具清单"""

    props: List[Prop] = Field(min_length=1, max_length=16)


class Beat(_Base):
    characterAnchor: str = Field(min_length=1, max_length=24)
    action: str = Field(min_length=2, max_length=100, description="可拍的动作，不要写心理")
    dialogue: str = Field(max_length=120, description="没有台词写空串")


class ScriptScene(_Base):
    no: int = Field(ge=1, le=99)
    sceneAnchor: str = Field(min_length=1, max_length=24)
    beats: List[Beat] = Field(min_length=1, max_length=15)


class StoryScript(_Base):
    """story.script 剧本（GATE）"""

    episodeNo: int = Field(ge=1, le=40)
    scenes: List[ScriptScene] = Field(min_length=1, max_length=15)


class ReviewIssue(_Base):
    aspect: Literal["逻辑", "人物", "台词", "节奏"]
    issue: str = Field(min_length=6, max_length=120,
                       description="哪里有问题，要指到具体场次或台词")
    suggestion: str = Field(min_length=6, max_length=140,
                            description="怎么改，给能直接落笔的改法")


class StoryReview(_Base):
    """story.review 剧本审稿（GATE）

    这个环节以前只有 DAG 节点没有契约与提示词，执行时落到 mock 兜底，
    产出是「占位一句话故事」，判据 global.no_placeholder 如实抓住并两轮打回转人工。
    现在补成真环节：读上游剧本，按逻辑/人物/台词/节奏四个维度出审稿意见。
    """

    verdict: ReviewVerdict
    score: int = Field(ge=0, le=100, description="综合分，90 以上可直接进制作")
    summary: str = Field(min_length=10, max_length=200, description="一段话说清这集能不能用")
    issues: List[ReviewIssue] = Field(min_length=1, max_length=8,
                                      description="必须指出的问题，至少一条")
    strengths: List[str] = Field(default_factory=list, max_length=4,
                                 description="写得好的地方；没有就给空数组，不要硬夸")


# ======================= BOARD 两个文本环节 =======================

class BoardStoryboard(_Base):
    """board.storyboard 分镜稿（GATE）"""

    episodeNo: int = Field(ge=1, le=40)
    shots: List[Shot] = Field(min_length=1, max_length=20)
    characters: List[CharacterAnchor] = Field(min_length=1, max_length=8)


class BoardRevise(_Base):
    """board.revise 只重写被打回镜头

    只回被打回的那几镜，不回整集——回整集等于把没问题的镜头也改乱，
    这是第二期一定要守住的边界。
    """

    episodeNo: int = Field(ge=1, le=40)
    shots: List[Shot] = Field(min_length=1, max_length=10, description="只含被重写的镜头")
    notes: List[str] = Field(min_length=1, max_length=5, description="每镜改了什么、为什么")


# ======================= BOARD 五个确定性环节 =======================
# 这几个环节不调模型：按上游产物算出来。字段刻意做成「下游能直接吃」的形状，
# 不做成散文——它们的价值在结构，不在文采。
# 以前它们没有实现，落到通用占位一律返回分镜镜头，产物结构完全不对。

class AssetEntry(_Base):
    anchor: str = Field(min_length=1, max_length=24)
    kind: Literal["角色", "场景", "道具"]
    name: str = Field(min_length=1, max_length=20)
    note: str = Field(default="", max_length=80, description="首次出场或用途，一句话")


class BoardAssets(_Base):
    """board.assets 资产登记：把角色/场景/道具统一编号，后续环节只认 anchor"""

    episodeCount: int = Field(ge=1, le=40)
    assets: List[AssetEntry] = Field(min_length=1, max_length=60)


class AnchorIssue(_Base):
    anchor: str = Field(min_length=1, max_length=24)
    problem: str = Field(min_length=2, max_length=80)


class BoardAnchorCheck(_Base):
    """board.anchor-check 锚点引用校验"""

    total: int = Field(ge=0, le=200)
    ok: int = Field(ge=0, le=200)
    issues: List[AnchorIssue] = Field(default_factory=list, max_length=20)


class TimedShot(_Base):
    no: int = Field(ge=1, le=99)
    startSec: float = Field(ge=0)
    endSec: float = Field(ge=0)
    durationSec: float = Field(ge=0)


class BoardTiming(_Base):
    """board.timing 时长排布：按分镜顺序累加起止秒数"""

    totalSec: float = Field(ge=0)
    shotCount: int = Field(ge=1, le=99)
    shots: List[TimedShot] = Field(min_length=1, max_length=99)
    warnings: List[str] = Field(default_factory=list, max_length=10)


class JudgeItem(_Base):
    rule: str = Field(min_length=2, max_length=40)
    passed: bool
    message: str = Field(default="", max_length=120)


class BoardJudge(_Base):
    """board.judge 分镜判据检查"""

    passed: int = Field(ge=0, le=200)
    failed: int = Field(ge=0, le=200)
    items: List[JudgeItem] = Field(min_length=1, max_length=40)


class PropState(_Base):
    anchor: str = Field(min_length=1, max_length=24)
    name: str = Field(min_length=1, max_length=20)
    appearsIn: List[int] = Field(default_factory=list, max_length=40)
    state: Literal["已登记", "已使用", "未回收"]


class BoardProps(_Base):
    """board.props 道具三态账本"""

    props: List[PropState] = Field(min_length=1, max_length=30)


# ======================= MEDIA 三个账务环节 =======================
# 同样是算出来的。单价与 media_gateway 的 PRICE_TABLE 同口径：
# 图 2/镜、视频 8/秒、音频 1/秒、剪辑 1/镜。改价要两处一起改。

class CostLine(_Base):
    channel: Literal["IMAGE", "VIDEO", "AUDIO", "EDIT"]
    label: str = Field(min_length=2, max_length=20)
    units: float = Field(ge=0, description="计费单位数：镜数或秒数")
    unitLabel: Literal["镜", "秒"]
    unitCredit: int = Field(ge=0, description="单价，积分")
    subtotal: int = Field(ge=0)


class MediaEstimate(_Base):
    """media.estimate 费用预估（GATE）：这一集要花多少，让用户先看清再确认"""

    episodeNo: int = Field(ge=1, le=40)
    shotCount: int = Field(ge=1, le=99)
    totalSeconds: float = Field(ge=0)
    lines: List[CostLine] = Field(min_length=1, max_length=6)
    totalCredits: int = Field(ge=0)
    note: str = Field(default="", max_length=120)


class MediaReserve(_Base):
    """media.reserve 预算预占：预占多少、上限多少、够不够

    remaining 允许为负：负数就是还缺多少积分，这是要显示给用户看的结论，
    不是非法值——把它设成 ge=0 会让「预算不够」这一正常情形直接校验失败。
    """

    reserved: int = Field(ge=0)
    limit: int = Field(ge=0)
    remaining: int = Field(description="预算减预占；负数表示还缺多少")
    ok: bool


class MediaReconcile(_Base):
    """media.reconcile 实扣与预估对账"""

    estimateCredits: int = Field(ge=0)
    budgetCredits: int = Field(ge=0)
    diffCredits: int = Field(description="预估减预算，正数表示超预算")
    overBudget: bool
    note: str = Field(default="", max_length=120)


# ======================= 注册表 =======================

CONTRACTS: dict[str, Type[BaseModel]] = {
    "market.topic": MarketTopic,
    "market.trend": MarketTrend,
    "market.competitor": MarketCompetitor,
    "market.audience": MarketAudience,
    "market.positioning": MarketPositioning,
    "market.report": MarketReport,
    "story.premise": StoryPremise,
    "story.outline": StoryOutline,
    "story.episodes": StoryEpisodes,
    "story.world": StoryWorld,
    "story.characters": StoryCharacters,
    "story.props": StoryProps,
    "story.script": StoryScript,
    "story.review": StoryReview,
    "board.storyboard": BoardStoryboard,
    "board.revise": BoardRevise,
}


# 确定性环节：有契约、没有提示词、不调模型（算出来的，见 agents/deterministic.py）。
# 故意和 CONTRACTS 分开：CONTRACTS 的语义是「要靠提示词驱动模型的环节」，
# check-prompts 与契约测试都按这个口径和提示词文件对表。
DETERMINISTIC_CONTRACTS: dict[str, Type[BaseModel]] = {
    "board.assets": BoardAssets,
    "board.anchor-check": BoardAnchorCheck,
    "board.timing": BoardTiming,
    "board.judge": BoardJudge,
    "board.props": BoardProps,
    "media.estimate": MediaEstimate,
    "media.reserve": MediaReserve,
    "media.reconcile": MediaReconcile,
}


def contract_for(step_key: str) -> Type[BaseModel] | None:
    return CONTRACTS.get(step_key) or DETERMINISTIC_CONTRACTS.get(step_key)


# 提示词文件里写的是契约类名（`contract: MarketTopic`），不是 stepKey。
# 两种查法都要有，否则「按类名查 stepKey 表」会静默拿到 None 再炸成一句难懂的话。
BY_MODEL_NAME: dict[str, Type[BaseModel]] = {m.__name__: m for m in CONTRACTS.values()}


def contract_by_name(name: str) -> Type[BaseModel] | None:
    return BY_MODEL_NAME.get(name)

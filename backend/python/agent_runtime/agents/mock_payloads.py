"""每个环节一份「合规输出」黄金样例，mock 引擎直接拿它当产物。

三个用途，缺一个都会出问题：
  1. **mock 产物必须合规**。P2-2 拆环节后每环节一套契约，mock 再随手造结构就会
     被自己的判据打回，离线跑不出「通过」，等于回归能力丢了。
  2. **断言契约不误伤**。min_length 设太严这类错误只有真跑才暴露，这里就是那条基线。
  3. **离线给前端/文档提供字段示例**，不用起真模型、不用花钱。

`inject_deficit` 是给演示用的：mock 模式下对三个环节的第 0 轮故意留一个真实缺陷，
用来验证「初审 → 打回 → 修订 → 通过」闭环。接真模型时不会注入——那会白烧一次调用，
而且真判据本来就会挑真问题。

**改契约时同步改这里**，否则测试会立刻红——这是故意的。
"""

from __future__ import annotations

import copy
from typing import Any, Dict

# 只在这三个环节注入演示缺陷：它们分别对应评测集里的三条闭环用例
DEMO_DEFECT_STEPS = {"market.report", "story.episodes", "board.storyboard"}

MOCK_PAYLOADS: Dict[str, Dict[str, Any]] = {
    "market.topic": {
        "subgenre": "古装权谋",
        "coreConflict": "哑巴账房想拿回被族叔吞掉的铺子，可每查一步就多露一页养母当年卖他的旧账",
        "protagonist": "二十三岁的哑巴账房，在族里管了七年账，右手三指被夹断",
        "targetReader": "睡前刷手机的通勤族，爱看憋屈后翻盘，没耐心看铺垫",
        "hookLines": ["他一开口，全族都听不见声音了"],
    },
    "market.trend": {
        "genre": "古装权谋",
        "heatLevel": "RISING",
        "windowMonths": 8,
        "trends": [{
            "name": "爽点前置化",
            "evidence": "平台热榜前十里同类占三席，但评论区反复抱怨前三集太慢",
            "implication": "把家族戏压到二十秒内，先出主角被夺权那一下",
        }],
    },
    "market.competitor": {
        "comparables": [
            {"title": "《锦绣账》", "platform": "红果", "heatLevel": "HOT",
             "why": "前十五秒双线并置，观众先知道主角不知道的事",
             "gap": "第三集后反派动机一直没交代，评论区反复在问"},
            {"title": "《哑奴》", "platform": "抖音", "heatLevel": "RISING",
             "why": "用账本特写代替台词交代信息，成本低且有效",
             "gap": "女性角色全是工具人，二创热度上不去"},
        ],
    },
    "market.audience": {
        "audience": {"ageBand": "18-30", "gender": "女", "tierCity": "二三线",
                     "consumptionHabit": "通勤路上分两次刷完一集，愿意单集付费但不开会员"},
        "sellingPoints": [
            {"point": "哑巴主角靠写字翻盘", "proof": "同类哑主角作品二创量高出均值三成"},
            {"point": "每集一个闭环小局", "proof": "分集结构里每集都有独立冲突与了结"},
        ],
        "painPoints": ["同类剧女主一恋爱就掉智商，评论区天天骂"],
    },
    "market.positioning": {
        "positioning": "给爱看权谋但没耐心的通勤族，每集一个闭环小局、主线只漏一点，跟那些一集铺三集伏笔的慢热剧反着来",
        "differentiation": "差异落在分镜节奏：把信息交代全部压进道具特写，不靠人物对话解释",
        "formatSpec": {"aspectRatio": "9:16", "episodeMinutes": 3.5, "shotCountRange": "12-16"},
        "riskNotes": ["哑主角的内心戏要靠旁白补，旁白一多就显廉价"],
    },
    "market.report": {
        "summary": "这是一个哑巴账房查旧账的故事，给睡前刷手机、爱看憋屈翻盘的通勤族看。"
                   "同类题材在平台热榜仍有位置但已过最热的时候，机会在于同类普遍慢热、"
                   "而本作把爽点压进前十五秒。最大的不确定性是哑主角的表达方式，"
                   "处理不好会变成大段旁白。",
        "verdict": "GO_WITH_RISK",
        "comparables": [
            {"title": "《锦绣账》", "platform": "红果", "heatLevel": "HOT",
             "why": "双线并置的信息差结构可以直接借", "gap": "反派动机交代太晚"},
            {"title": "《哑奴》", "platform": "抖音", "heatLevel": "RISING",
             "why": "账本特写交代信息的做法成本低", "gap": "女性角色工具化"},
        ],
        "audience": {"ageBand": "18-30", "gender": "女", "tierCity": "二三线",
                     "consumptionHabit": "通勤刷完一集，单集付费为主"},
        "positioning": "给没耐心的权谋观众，每集一个闭环小局",
        "risks": ["哑主角依赖旁白，旁白过量会劝退", "古装账房题材与近期审查口径可能冲突"],
    },
    "story.premise": {
        "logline": "哑巴账房为了拿回族产，不得不一笔笔查清养母当年卖掉他的账，查到最后一页才发现买家是自己",
        "genre": "古装权谋",
        "protagonist": {"name": "沈砚", "want": "拿回被族叔吞掉的铺子",
                        "wound": "七岁被养母卖进族里当账房",
                        "flaw": "宁可自己吞下委屈也不肯开口求助"},
        "dilemma": "查清旧账能拿回铺子，但账查到底就会揭出养母卖他的真相",
        "twist": "当年买下他的那笔银子，来自他自己后来经手的第一笔账",
        "tone": "压抑",
    },
    "story.outline": {
        "totalEpisodes": 12,
        "acts": [
            {"no": 1, "name": "夺产", "summary": "族叔当众收回铺子，沈砚被赶出账房",
             "turningPoint": "他发现铺子的地契上写着自己的名字"},
            {"no": 2, "name": "查账", "summary": "沈砚借修账之名回府，逐页翻旧账",
             "turningPoint": "养母深夜烧账，被他撞见"},
            {"no": 3, "name": "反噬", "summary": "旧账查到最后一页，买家身份浮出",
             "turningPoint": "买家签名是他自己的笔迹"},
        ],
    },
    "story.episodes": {
        "episodes": [
            {"no": 1, "title": "夺铺", "summary": "族叔当众收铺，沈砚被赶出门",
             "turn": "地契上写着沈砚的名字", "hook": "他掏出那枚不属于他的印章"},
            {"no": 2, "title": "回府", "summary": "沈砚借修账之名回到府中",
             "turn": "养母当众否认他的身份", "hook": "账房桌上多了一页新账"},
        ],
    },
    "story.world": {
        "rules": ["族中账本一旦落笔，改一字需三房画押，否则视为伪造"],
        "scenes": [
            {"anchor": "@SCN-01", "name": "族中账房", "timeOfDay": "雨夜",
             "description": "一盏油灯，长条案，账册堆到齐胸；窗纸破了一角，雨光斜进来"},
            {"anchor": "@SCN-02", "name": "后院柴房", "timeOfDay": "深夜",
             "description": "潮湿泥地，一堆干柴，门缝漏出走廊的一线光"},
        ],
    },
    "story.characters": {
        "characters": [
            {"name": "沈砚", "anchor": "@CHR-01", "role": "主角",
             "want": "把父亲抵押出去的铺子赎回来，让母亲的名字重新写进族谱",
             "wound": "十二岁那年父亲为保铺子把他抵给债主，右手三根手指就是那时压断的",
             "flaw": "他不肯欠任何人情，宁可自己扛断手也不开口求人，每次都要多付一倍代价",
             "look": "瘦高，黑发束紧，左眉尾旧疤，常年穿青灰短打洗得发白，右手三指弯折成钩",
             "ageBand": "20 出头", "locked": ["左眉尾旧疤", "青灰短打", "右手三指弯折"]},
            {"name": "沈崇山", "anchor": "@CHR-02", "role": "对手",
             "want": "把沈家最后一间铺子收进自己名下，让族里认他是这一支的当家人",
             "wound": "年轻时被兄长当众夺了继承权，此后他做的每件事都要留一份字据",
             "flaw": "他习惯把所有事都写成白纸黑字的把柄，这些字据最后成了别人扳倒他的证据",
             "look": "花白短须，酱色缎袍，拇指常年戴一枚墨玉扳指，站着时下巴抬高",
             "ageBand": "50 上下", "locked": ["墨玉扳指", "酱色缎袍", "花白短须"]},
        ],
    },
    "story.props": {
        "props": [
            {"name": "旧账册", "anchor": "@PRP-01",
             "storyFunction": "第三集被撕去一页，第七集在反派手里出现完整版，成了他知情不报的证据",
             "appearsInEpisodes": [1, 2, 3, 7]},
            {"name": "墨玉扳指", "anchor": "@PRP-02",
             "storyFunction": "第五集从反派手上滑落，被沈砚捡到，成为地契归属的关键物证",
             "appearsInEpisodes": [1, 5, 9]},
        ],
    },
    "story.script": {
        "episodeNo": 1,
        "scenes": [
            {"no": 1, "sceneAnchor": "@SCN-01", "beats": [
                {"characterAnchor": "@CHR-02", "action": "把账册从案上推下去", "dialogue": "铺子，收回。"},
                {"characterAnchor": "@CHR-01", "action": "蹲下去捡账册，手指停在纸角", "dialogue": ""},
                {"characterAnchor": "@CHR-02", "action": "转身，扳指在灯下转了一下", "dialogue": "你算什么东西。"},
            ]},
            {"no": 2, "sceneAnchor": "@SCN-02", "beats": [
                {"characterAnchor": "@CHR-01", "action": "把账册塞进怀里，靠在柴堆上", "dialogue": ""},
            ]},
        ],
    },
    "story.review": {
        "verdict": "warn",
        "score": 82,
        "summary": "第三场转折立得住，但第二场主角拿账册太顺，前一场立的「债主盯梢」白设了，观众会觉得他白得一次机会。",
        "issues": [
            {"aspect": "逻辑",
             "issue": "第二场沈砚直接拿到账册，没有任何阻力，第一场债主当众收铺的威胁没有落地",
             "suggestion": "让债主在同一场追进来，沈砚只来得及撕下三页就跑，后续查证因此缺了一页关键内容"},
            {"aspect": "台词",
             "issue": "第五场「我必须查清这件事」是书面语，不像二十岁的手艺人会说的话",
             "suggestion": "改成「这页纸我撕下来的时候，手是抖的」——用动作说动机，不要用宣言"},
        ],
        "strengths": ["第一场用断指按在账册上的动作立住人物，没有一个字的解释"],
    },
    "board.storyboard": {
        "episodeNo": 1,
        "shots": [
            {"no": 1, "size": "WIDE", "durationSec": 5.0, "action": "空荡账房里账册被推落",
             "cameraMove": "固定", "cameraReason": "", "transition": "切", "anchor": "@SCN-01"},
            {"no": 2, "size": "CLOSE UP", "durationSec": 4.0, "action": "纸角在灯下翻起",
             "cameraMove": "推", "cameraReason": "跟着视线把落点从案面带到地面", "anchor": "@SCN-01"},
            {"no": 3, "size": "MEDIUM", "durationSec": 6.0, "action": "沈砚蹲下捡账册",
             "cameraMove": "固定", "cameraReason": "", "transition": "切", "anchor": "@SCN-01"},
            {"no": 4, "size": "OVER SHOULDER", "durationSec": 5.0, "action": "沈崇山转身离开",
             "cameraMove": "固定", "cameraReason": "", "anchor": "@SCN-01"},
        ],
        "characters": [{"name": "沈砚", "anchor": "@CHR-01"},
                       {"name": "沈崇山", "anchor": "@CHR-02"}],
    },
    "board.revise": {
        "episodeNo": 1,
        "shots": [
            {"no": 2, "size": "CLOSE UP", "durationSec": 4.0, "action": "纸角在灯下翻起",
             "cameraMove": "固定", "cameraReason": "", "anchor": "@SCN-01"},
        ],
        "notes": ["#2 运镜由推改固定：原动机说不清，改动后靠纸角自身翻动带出信息"],
    },
}


def mock_payload(step_key: str, revision_no: int, inject: bool = True) -> Dict[str, Any] | None:
    """取某环节的 mock 产物。没有对应样例时返回 None，由调用方兜底。"""
    base = MOCK_PAYLOADS.get(step_key)
    if base is None:
        return None
    payload = copy.deepcopy(base)
    if inject and revision_no == 0:
        return inject_deficit(step_key, payload)
    return payload


def inject_deficit(step_key: str, payload: Dict[str, Any]) -> Dict[str, Any]:
    """第 0 轮留一个能被机判抓到的缺陷。修订轮不再注入，链路才能收敛。"""
    if step_key == "market.report":
        payload["comparables"] = payload["comparables"][:1]      # 对标不足 2 个
    elif step_key == "story.episodes":
        if len(payload.get("episodes", [])) > 1:
            payload["episodes"][1]["turn"] = ""                  # 第二集缺转折
    elif step_key == "board.storyboard":
        second = payload["shots"][1] if len(payload.get("shots", [])) > 1 else None
        if second:
            second["durationSec"] = 2.0                           # 低于 3 秒下限
            second["cameraMove"] = "推"
            second["cameraReason"] = ""                           # 运镜缺动机
    return payload

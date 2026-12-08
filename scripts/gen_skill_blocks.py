"""行业规则块扩充（P2-7）：skills/L1 从 3 块扩到 28 块。

每块都是「能在提示词里直接执行」的 knowhow，不是名词解释。
front-matter 字段与既有块一致：name/priority/task_types/domain/source/
license/applies_to/invalid_when。assembler 按 task_types 过滤、按 priority
升序装配、超预算整块丢弃——所以每块正文控制在 200 字内（约 100 token），
28 块全量装配约 2800 token，4000 预算装得下。

跑法：
    .venv/Scripts/python.exe scripts/gen_skill_blocks.py   # 已存在的块跳过不覆盖
"""

from pathlib import Path

BLOCKS = [
    # ============ 分镜类（board.*） ============
    dict(name="hook-3s-rule", priority=10, task_types=["market.topic", "story.script", "board.storyboard"],
         domain="钩子", source="自建，综合竖屏短剧完播率口径",
         applies_to="开场镜与开场节拍的写法", invalid_when="观众是买过会员的长视频用户（容忍前 10 秒铺垫）",
         body="""黄金三秒：开场镜必须同时给出「人物 + 反常事件」。
铺垫世界观、报角色名单的镜头一律砍掉。
首镜景别用近景系（CLOSE UP / MEDIUM CLOSE UP），远景系放第二镜交代空间。"""),

    dict(name="vertical-composition", priority=30, task_types=["board.storyboard"],
         domain="构图", source="自建，9:16 画幅拍摄经验",
         applies_to="分镜稿的景别与站位", invalid_when="横版投放版本",
         body="""竖屏画面宽度只够一个主体：单镜只安排一个视觉焦点。
双人同框必须写明左右站位（"左他右她"），否则出图必翻车。
头顶留白一成、脚下贴底——竖屏人物惯例占画面 80% 高度。"""),

    dict(name="cliffhanger-design", priority=15, task_types=["story.episodes", "board.storyboard"],
         domain="卡点", source="自建，平台完播/追更数据口径",
         applies_to="每集结尾镜与结尾节拍", invalid_when="免费放送的最后一集",
         body="""卡点三型：危机悬置（刀架脖子上画面黑）、反转预告（下一集标题人物入画）、
信息缺口（关键台词只说一半）。
卡点镜头的转场固定用「黑场」——别的转场会泄掉悬念的气。"""),

    dict(name="pacing-density", priority=25, task_types=["story.episodes", "story.script"],
         domain="节奏", source="自建，对标头部平台爆款拆解",
         applies_to="分集大纲与单集剧本的节拍密度", invalid_when="纯文戏情感集（允许降速一档）",
         body="""每 30 秒必须发生一次「信息增量」：新冲突、新证据、新反转，三选一。
连续两拍都在交代已知信息 = 注水，删。
单集节拍数 8-15 拍为健康区间，低于 6 拍撑不满 90 秒。"""),

    dict(name="shot-reverse-shot", priority=40, task_types=["board.storyboard"],
         domain="对话拍摄", source="自建，经典正反打规范",
         applies_to="两人对话的镜头序列", invalid_when="三人以上群戏",
         body="""对话正反打序列：过肩镜开 → 交替单人近景 → 冲突升级时插特写。
轴线一旦确立不跨越：两人左右站位在整场戏内不变。
正反打的运镜固定——对话里运动镜头是噪音。"""),

    dict(name="b-roll-economy", priority=55, task_types=["board.storyboard"],
         domain="空镜", source="自建，成本侧复盘",
         applies_to="空镜/转场镜的数量控制", invalid_when="氛围恐怖类（空镜本身是叙事）",
         body="""空镜一集不超过 2 个，每个不超过 4 秒。
空镜必须携带信息（雨夜+救护车=事故），纯氛围空镜是预算小偷。
AI 出图管线里空镜是最便宜的镜，但观众划走率最高的也是它。"""),

    dict(name="music-cue-basics", priority=60, task_types=["board.storyboard"],
         domain="音乐", source="自建，后期对接口径",
         applies_to="分镜备注与转场标注", invalid_when="静音投放版本",
         body="""每集最多 3 段音乐：开场动机、冲突段、卡点重音。
卡点重音必须在分镜里标注（写进末镜 cameraReason 末尾「cue:重音」）。
转场「闪白」配上行音、「黑场」配下行音，别反着来。"""),

    dict(name="ai-content-disclosure", priority=12, task_types=["board.storyboard", "story.script"],
         domain="合规", source="《人工智能生成合成内容标识办法》(2025-09-01 施行) 及平台实施细则",
         license="公开法规引用",
         applies_to="AI 生成画面的分镜标注与发布物料", invalid_when="纯实拍素材片段",
         body="""AI 生成画面必须在导出物料带显式标识，元数据带隐式标识。
分镜稿里 AI 出图镜在 action 末尾标注「[AI]」，混剪时实拍镜不标。
人物口型由 AI 生成的，按深度合成口径需要额外显著提示。"""),

    dict(name="platform-audit-redlines", priority=11, task_types=["story.script", "story.episodes"],
         domain="审核", source="自建，各平台内容安全口径汇总",
         license="公开规范引用",
         applies_to="剧本台词与情节设计", invalid_when="无",
         body="""高危词不写进台词：具体金额数字、真实品牌名、医疗效果承诺。
未成年人不得出现在危险情节里；校园霸凌必须带处置结果。
悬疑案的作案手法写到「能看懂但无法复刻」为止。"""),

    # ============ 剧本类（story.*） ============
    dict(name="dialogue-subtext", priority=35, task_types=["story.script"],
         domain="台词", source="自建，剧本医生工作法",
         applies_to="对白写作", invalid_when="广播剧形态（无画面辅助）",
         body="""台词只写一半意思，另一半交给动作镜。
人物不说「我难过」，说「今天风好大」——情绪用环境与动作外化。
每句台词删到删不动为止：删完不影响理解的字都删。"""),

    dict(name="cast-consistency", priority=14, task_types=["story.characters"],
         domain="人设", source="自建，AI 出图一致性踩坑记录",
         applies_to="角色设定与锁定特征", invalid_when="单集客串角色（无需锁定）",
         body="""锁定特征 2-4 条，全是「画得出」的视觉项：发型、疤、瞳色、固定配饰。
性格词（冷酷/温柔）不能当锁定特征——那是演技不是外观。
每条锁定特征必须原样出现在 look 描述里，锁而不写等于没锁。"""),

    dict(name="costume-anchor", priority=45, task_types=["story.characters"],
         domain="服装", source="自建，服装组对接口径",
         applies_to="角色外貌与换装", invalid_when="每集换装的人设（换装剧要加换装表）",
         body="""主要角色全剧一套主服装，换装=换人设事件，单独立卡。
服装写三层：款式（工装马甲）、颜色（深蓝）、状态（洗得发白）。
配饰是锁定的核心：眼镜、耳钉、扳指，比发型更稳。"""),

    dict(name="prop-payoff", priority=50, task_types=["story.props"],
         domain="道具", source="自建，契诃夫之枪原则",
         applies_to="道具清单与出场集数", invalid_when="纯氛围道具（无叙事功能）",
         body="""第一集出现的道具必须在十集内被使用，否则删。
道具功能写「谁用它改变了什么」，不写「很重要」。
道具出场集数要排序，首次出现不晚于第 10 集。"""),

    dict(name="scene-recycling", priority=65, task_types=["story.world"],
         domain="场景", source="自建，制作成本复盘",
         applies_to="场景清单与场景数", invalid_when="末世/公路题材（场景天然分散）",
         body="""全剧主场景 3-5 个，每加一个场景=加一份出图与美术成本。
每个场景写「日/夜/雨夜」三种光位，出图时一次出三版。
场景描述必须带一个可视锚点物（霓虹灯牌、掉漆的门），跨集复用时锚点不变。"""),

    # ============ 市场类（market.*） ============
    dict(name="tropes-bank", priority=18, task_types=["market.topic"],
         domain="题材", source="自建，近两年爆款题材复盘",
         applies_to="选题拆解", invalid_when="平台明令限制的题材",
         body=["当前验证有效的题材引擎：身份反转（赘婿/隐藏大佬）、时间循环（72小时）、",
               "替身文学（白月光替身）、复仇爽文（离婚后她杀疯了）。",
               "选题时写清用了哪个引擎 + 加了什么新变量，纯套引擎不给过。"],),

    dict(name="competitor-teardown", priority=22, task_types=["market.competitor"],
         domain="对标", source="自建，竞品拆解模板",
         applies_to="对标作品拆解", invalid_when="没有可查公开数据的平台",
         body="""对标拆三层：题材引擎、卡点节奏（首集几个钩子）、付费点位置。
gap 必须是「它能做没做好的」，不是「它没有的」——没有的可能是错的。
对标数量 2-4 个：1 个是抄，5 个以上是没主见。"""),

    dict(name="audience-persona-method", priority=28, task_types=["market.audience"],
         domain="受众", source="自建，投放侧画像口径",
         applies_to="受众画像与痛点", invalid_when="ToB 内容",
         body="""画像三件套：年龄段（跨度≤15岁）、性别倾向、城市层级。
痛点写「当下的场景+没被满足的期待」，不写人群标签。
痛点至少 2 条且互不重复——一条痛点的剧只有一层观众。"""),

    dict(name="title-formulas", priority=32, task_types=["market.positioning"],
         domain="定位", source="自建，爆款标题结构统计",
         applies_to="一句话定位", invalid_when="品牌剧（标题走调性不走钩子）",
         body="""定位句式：「身份 + 反常处境 + 悬念」三段，不超过 30 字。
差异化写「同引擎下我们的新变量」，不要复述定位。
画幅锁 9:16，单集 1.5-3 分钟，镜头数 12-16。"""),

    dict(name="data-metrics-map", priority=26, task_types=["market.trend"],
         domain="数据", source="自建，平台公开榜口径",
         applies_to="趋势分析的证据", invalid_when="内部未公开数据（无法引用）",
         body="""趋势证据必须带数字：播放量级、充值榜排名、在榜天数。
引用窗口不超过 3 个月——短剧赛道半年一代。
退潮题材（COOLING）不给超过 12 个月的观察窗口。"""),

    dict(name="paywall-placement", priority=16, task_types=["market.positioning", "story.episodes"],
         domain="付费", source="自建，充值卡点 A/B 数据",
         applies_to="分集卡点与付费设计", invalid_when="IAA 广告变现模式",
         body="""首卡点放第 8-12 集：早了劝退，晚了错过情绪峰值。
卡点前 30 秒必须有一个「未爆弹」（已铺垫未引爆的冲突）。
免费试看集数里至少完成一次完整反转，付费后第一个钩子 30 秒内到。"""),

    dict(name="episode-count-strategy", priority=20, task_types=["story.outline"],
         domain="集数", source="自建，完播率与成本平衡口径",
         applies_to="总集数规划", invalid_when="品牌定制短剧（集数甲方定）",
         body="""都市题材 60-80 集、古装 80-100 集、悬疑 50-70 集为常规区间。
集数×90 秒=总时长，倒推每集节拍预算。
集数规划先于分集：totalEpisodes 写进大纲后分集按它对齐。"""),

    # ============ 预算类（media.*） ============
    dict(name="budget-tiering", priority=70, task_types=["media.estimate"],
         domain="预算", source="自建，制作预算分层口径",
         applies_to="媒体估价与预算上限", invalid_when="特殊特效集（另立预算）",
         body="""单集预算分三档：轻（纯文戏）、中（+特效妆造）、重（+场景搭建）。
预估积分超预算 90% 时触发降档：减镜数而不是压单价。
每镜积分合理带 0.5-20，超出先查规格再查单价。"""),

    dict(name="shot-budget-mapping", priority=72, task_types=["media.estimate", "board.storyboard"],
         domain="预算", source="自建，镜数-成本线性模型",
         applies_to="分镜镜数与预算换算", invalid_when="已打包报价的合作",
         body="""单集 12-16 镜是预算甜点位；18 镜以上成本超线性增长。
镜数×每镜积分+10% 余量=单集预估。
砍预算先砍空镜与过场镜，主叙事镜不动。"""),

    # ============ 修订类（board.revise） ============
    dict(name="revision-etiquette", priority=80, task_types=["board.revise"],
         domain="修订", source="自建，修订回环踩坑记录",
         applies_to="被打回镜头的定向重写", invalid_when="整集重写指令（另起任务）",
         body="""只重写被打回的镜，未被打回的镜一个字不动。
每镜修订说明一句话：改了什么+为什么，不写过程。
修订说明与镜头数量必须一一对应，多写的说明删掉。"""),

    dict(name="transition-grammar", priority=48, task_types=["board.storyboard"],
         domain="转场", source="自建，转场语义表",
         applies_to="转场选择", invalid_when="一镜到底段落",
         body="""切=同空间推进；叠化=时间流逝；黑场=段落终结或悬念；
闪白=冲击瞬间；匹配剪辑=意象呼应；划像=复古幽默（慎用）。
同一集转场至少两种，全片只「切」是幻灯片。
末镜收尾用黑场/叠化/闪白三选一。"""),
]

assert len(BLOCKS) == 25, len(BLOCKS)


def main() -> int:
    out_dir = Path(__file__).resolve().parents[1] / "skills" / "L1"
    written, skipped = 0, []
    for b in BLOCKS:
        path = out_dir / f"{b['name']}.md"
        if path.exists():
            skipped.append(b["name"])
            continue
        body = "\n".join(b["body"]) if isinstance(b["body"], list) else b["body"]
        fm = (
            f"---\nname: {b['name']}\npriority: {b['priority']}\n"
            f"task_types: [{', '.join(b['task_types'])}]\ndomain: {b['domain']}\n"
            f"source: {b['source']}\nlicense: {b.get('license', '自有')}\n"
            f"applies_to: {b['applies_to']}\ninvalid_when: {b['invalid_when']}\n---\n\n"
            f"# {b['domain']}：{b['name']}\n\n{body}\n"
        )
        path.write_text(fm, encoding="utf-8")
        written += 1
    print(f"written: {written}, skipped(existing): {skipped or 'none'}")
    print(f"total blocks now: {len(list(out_dir.glob('*.md')))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

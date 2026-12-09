"""Writer / Reviser：按环节类型产出结构化草稿。

两条路：
  - **stage-agent**（real 模式）：15 个文本环节各自有提示词文件与输出契约，
    走 `StageAgent` 真调模型，产出必然满足 Pydantic 契约。
  - **mock**：结构真实、正文占位，绝不联网、不花钱（离线回归用）。

降级是显式的：真模型产出不合契约且修复失败时，回退到 mock 结构并在 `_meta` 里
写 `degraded` 与失败原因。**绝不静默降级**——静默降级会让人以为在花钱跑真数据，
其实在跑假数据，这个坑一期已经踩过一次。
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any, Dict, List

from agents.mock_payloads import mock_payload
from agents.deterministic import STEPS as DETERMINISTIC_STEPS
from agents.deterministic import build as build_deterministic
from agents.imagegen import STEPS as IMAGE_STEPS
from agents.imagegen import build as build_images
from agents.imagegen import enabled as images_enabled
from agents.videogen import STEPS as VIDEO_STEPS
from agents.videogen import build as build_videos
from agents.videogen import enabled as videos_enabled
from agents.editor import STEPS as EDIT_STEPS
from agents.editor import build as build_edit
from agents.audiogen import STEPS as AUDIO_STEPS
from agents.audiogen import build as build_audio
from agents.audiogen import enabled as audio_enabled
from agents.stage_agent import ContractViolation, PromptLibrary, StageAgent
from judges.rules import _clauses
from providers.llm import LlmError, LlmProvider

STAGE_TITLES = {
    "market": "市场分析",
    "story": "故事开发",
    "board": "分镜资产",
    "media": "媒体生成",
}

# 上游产物塞进提示词时的单份上限（字符）。超了就截断——
# 上游一份 25 镜的分镜稿能到 6000 字，五份叠起来会把上下文占满，反而把要改的地方挤掉。
UPSTREAM_CHAR_CAP = 4000

_REV_SUFFIX = re.compile(r"\.r(\d+)\.json$")


def canonical_fp(payload: Any) -> str:
    """规范化 JSON 指纹：键排序、无多余空白、UTF-8，sha256。与控制面口径一致。"""
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class MockWriter:
    """结构真实、内容占位；real 模式下 15 个文本环节走分环节 Agent。

    第 0 轮故意留一个可被机判抓到的缺陷（仅 mock 模式），
    用来演示「初审 → 打回 → 修订 → 通过」闭环。接真模型时不再制造缺陷——
    那会白烧一次调用，而且真判据本来就会挑真问题。
    """

    def __init__(self, llm: LlmProvider | None = None, out_dir: str | Path | None = None,
                 library: PromptLibrary | None = None) -> None:
        self.llm = llm or LlmProvider()
        self.out_dir = Path(out_dir) if out_dir else None
        self.agent = StageAgent(self.llm, library) if self.llm.real else None

    def _try_agent(self, step_key: str, variables: Dict[str, str], rules_text: str,
                   human_comment: str, run_no: str) -> tuple[Dict[str, Any] | None, Dict[str, Any]]:
        """走分环节 Agent。返回 (payload 或 None, 降级信息)。"""
        if not self.agent or not self.agent.supports(step_key):
            return None, {}
        try:
            upstream_run_no = (variables or {}).get("upstreamRunNo", "")
            payload = self.agent.run(
                step_key, variables, rules_text, human_comment,
                extra_context=self._upstream_text(step_key, run_no, upstream_run_no),
            )
            return payload, {}
        except ContractViolation as e:
            return None, {"reason": "contract_violation", "detail": e.errors[:5],
                          "rawHead": e.raw[:400]}
        except LlmError as e:
            # 余额不足、key 失效这类问题不该降级成 mock 假装成功，继续往上抛，
            # 让控制面看到真实失败原因。
            if e.kind in ("INSUFFICIENT_BALANCE", "INVALID_KEY"):
                raise
            return None, {"reason": f"llm_{e.kind.lower()}", "detail": [e.message]}

    def _upstream_text(self, step_key: str, run_no: str, upstream_run_no: str = "") -> str:
        """按提示词里声明的 depends 把上游产物读出来，拼成一段上下文。

        先在本运行的产物目录里找，找不到再去上游阶段的运行目录找——
        一个 run 只跑一个阶段，BOARD 要读的角色/场景/道具都在 STORY 那次运行里。
        控制面通过 variables.upstreamRunNo 把上游运行号带下来。
        """
        if not self.out_dir or not run_no:
            return ""
        try:
            spec = self.agent.library.load(step_key) if self.agent else None
        except Exception:
            return ""
        if not spec or not spec.depends:
            return ""

        run_dir = self.out_dir / run_no
        up_dir = self.out_dir / upstream_run_no if upstream_run_no else None
        chunks: List[str] = []
        for dep in spec.depends:
            path = self._latest_artifact(run_dir, dep)
            origin = ""
            if not path and up_dir is not None:
                path = self._latest_artifact(up_dir, dep)
                origin = f"（来自上游阶段运行 {upstream_run_no}）"
            if not path:
                chunks.append(f"### {dep}\n（上游产物缺失：该环节可能仍在等待人工确认）")
                continue
            text = path.read_text(encoding="utf-8")
            if len(text) > UPSTREAM_CHAR_CAP:
                text = text[:UPSTREAM_CHAR_CAP] + "\n…（已截断）"
            chunks.append(f"### {dep}{origin}\n```json\n{text}\n```")
        return "\n\n".join(chunks)

    @staticmethod
    def _latest_artifact(run_dir: Path, step_key: str) -> Path | None:
        """同一环节取最大 revision 的产物——修订后的版本才是有效上游。"""
        if not run_dir.is_dir():
            return None
        best: tuple[int, Path] | None = None
        for p in run_dir.glob(f"{step_key}.r*.json"):
            m = _REV_SUFFIX.search(p.name)
            if not m:
                continue
            rev = int(m.group(1))
            if best is None or rev > best[0]:
                best = (rev, p)
        return best[1] if best else None

    def write(self, stage: str, task_type: str, revision_no: int, rules_text: str,
              human_comment: str, variables: Dict[str, str] | None = None,
              run_no: str = "") -> Dict[str, Any]:
        variables = variables or {}

        # 配音：默认只出清单（deterministic 分支会接住），打开 real 才真合成
        if task_type in AUDIO_STEPS and audio_enabled():
            payload = build_audio(task_type, self.out_dir, run_no, revision_no, variables)
            payload["_meta"] = {
                "stage": stage, "stepKey": task_type, "revisionNo": revision_no,
                "engine": "dreamina-tts", "rulesApplied": 0,
                "humanComment": human_comment or "", "llmModel": "none",
                "provider": payload.get("provider"), "model": payload.get("model"),
                "estimatedCredits": payload.get("estimatedCredits"),
            }
            return payload

        # 确定性环节：算出来的，不调模型。以前它们落到通用占位（一律返回分镜镜头），
        # 产物结构完全不对，下游读不懂。
        if task_type in DETERMINISTIC_STEPS:
            payload = build_deterministic(
                task_type, self.out_dir, run_no,
                variables.get("upstreamRunNo", ""), variables,
            )
            payload["_meta"] = {
                "stage": stage,
                "stepKey": task_type,
                "revisionNo": revision_no,
                "engine": "deterministic",
                "rulesApplied": rules_text.count("## ") if rules_text else 0,
                "humanComment": human_comment or "",
                "llmModel": "none",
            }
            return payload

        # 出图环节：走真 provider（即梦 CLI）。开关没打开就完全不碰网络，落到下面的占位。
        # 失败时直接抛错让环节 FAILED：出图花钱，静默降级会让人以为图已经出了。
        if task_type in IMAGE_STEPS and images_enabled():
            payload = build_images(task_type, self.out_dir, run_no, revision_no, variables)
            payload["_meta"] = {
                "stage": stage,
                "stepKey": task_type,
                "revisionNo": revision_no,
                "engine": "dreamina-canvas",
                "rulesApplied": rules_text.count("## ") if rules_text else 0,
                "humanComment": human_comment or "",
                "llmModel": "none",
                "provider": payload.get("provider"),
                "model": payload.get("model"),
                "estimatedCredits": payload.get("estimatedCredits"),
            }
            return payload

        # 出片环节：同上，开关没开就落到占位，绝不因为忘关开关就烧钱
        if task_type in VIDEO_STEPS and videos_enabled():
            payload = build_videos(task_type, self.out_dir, run_no, revision_no, variables)
            payload["_meta"] = {
                "stage": stage, "stepKey": task_type, "revisionNo": revision_no,
                "engine": "dreamina-canvas", "rulesApplied": 0,
                "humanComment": human_comment or "", "llmModel": "none",
                "provider": payload.get("provider"), "model": payload.get("model"),
                "estimatedCredits": payload.get("estimatedCredits"),
            }
            return payload

        # 合成环节：本地 ffmpeg，不花钱，所以没有开关，有片段就合
        if task_type in EDIT_STEPS:
            payload = build_edit(task_type, self.out_dir, run_no, revision_no, variables)
            payload["_meta"] = {
                "stage": stage, "stepKey": task_type, "revisionNo": revision_no,
                "engine": "ffmpeg-local", "rulesApplied": 0,
                "humanComment": human_comment or "", "llmModel": "none",
                "estimatedCredits": 0,
            }
            return payload

        payload, degrade = self._try_agent(task_type, variables, rules_text, human_comment, run_no)
        engine = "stage-agent"
        if payload is None:
            payload = self._mock_payload(task_type, revision_no)
            engine = "mock" if not self.llm.real else "mock(degraded)"

        payload["_meta"] = {
            "stage": stage,
            "stepKey": task_type,
            "revisionNo": revision_no,
            "engine": engine,
            "rulesApplied": rules_text.count("## ") if rules_text else 0,
            "humanComment": human_comment or "",
            "llmModel": self.llm.model_for("generate") if self.llm.real else "mock",
        }
        if degrade:
            # 降级必须在产物里留痕：谁这一轮是假数据，一眼能看出来。
            payload["_meta"]["degraded"] = degrade
        return payload

    def _mock_payload(self, task_type: str, revision_no: int) -> Dict[str, Any]:
        """mock 产物。

        15 个文本环节直接取 `mock_payloads` 里的合规样例——拆环节后每环节一套契约，
        随手捏结构会被自己的判据打回，离线回归就失效了。
        其余环节（定妆图、媒体）没有契约，仍走下面的结构化占位。
        """
        base = mock_payload(task_type, revision_no, inject=not self.llm.real)
        if base is not None:
            return base
        builder = {
            "market": self._market,
            "story": self._story,
            "board": self._board,
            "media": self._media,
        }.get(task_type.split(".")[0], self._generic)
        return builder(task_type, revision_no)

    def revise(self, stage: str, task_type: str, revision_no: int, draft: Dict[str, Any],
               failures: str, human_comment: str) -> Dict[str, Any]:
        """定向修订：只改被判据打回的部分，其余原样保留。

        分镜环节走真修订：把原分镜和判据问题交给 `board.revise` 提示词，
        只接受被打回镜号的新版本，其余镜头一律不动。
        """
        if stage == "board" and task_type == "board.storyboard":
            fixed = self._revise_storyboard(draft, revision_no, failures, human_comment)
            if fixed is not None:
                return fixed

        fixed = dict(draft)
        fixed["_meta"] = dict(draft.get("_meta") or {})
        fixed["_meta"]["revisionNo"] = revision_no
        fixed["_meta"]["revisedFrom"] = failures
        if human_comment:
            fixed["_meta"]["humanComment"] = human_comment

        if stage == "board" and isinstance(draft.get("shots"), list):
            for s in fixed["shots"]:
                if not (3.0 <= float(s.get("durationSec") or 0) <= 15.0):
                    s["durationSec"] = 4.0
                acts = _clauses(s)
                if len(acts) > 1:
                    s["action"] = acts[0].strip()
                if s.get("cameraMove") not in (None, "", "固定") and not s.get("cameraReason"):
                    s["cameraReason"] = "跟随主角视线，交代空间关系"
        elif stage == "story" and isinstance(draft.get("episodes"), list):
            for i, e in enumerate(fixed["episodes"]):
                if not e.get("turn"):
                    e["turn"] = f"第 {i + 1} 集补入转折：人物立场反转"
        elif stage == "market" and isinstance(draft.get("comparables"), list):
            while len(fixed["comparables"]) < 2:
                fixed["comparables"].append({"title": f"对标 {chr(65 + len(fixed['comparables']))}",
                                             "platform": "抖音", "heatLevel": "STABLE",
                                             "why": "同画风、不同设定", "gap": "节奏偏慢"})
        return fixed

    def _revise_storyboard(self, draft: Dict[str, Any], revision_no: int,
                           failures: str, human_comment: str) -> Dict[str, Any] | None:
        """真修订。模型没跑通就返回 None，让调用方走确定性修补兜底。"""
        if not self.agent or not self.agent.supports("board.revise"):
            return None
        shots = draft.get("shots")
        if not isinstance(shots, list) or not shots:
            return None

        bad_nos = [s.get("no") for s in shots
                   if not (3.0 <= float(s.get("durationSec") or 0) <= 15.0)
                   or len(_clauses(s)) > 1
                   or (s.get("cameraMove") not in (None, "", "固定") and not s.get("cameraReason"))]
        if not bad_nos:
            return None

        comment = f"判据打回的问题：{failures}"
        if human_comment:
            comment += f"\n人工意见：{human_comment}"
        try:
            payload = self.agent.run(
                "board.revise",
                {"episodeNo": str(draft.get("episodeNo") or 1)},
                "", comment,
                extra_context="### 原分镜\n```json\n"
                              + json.dumps(draft, ensure_ascii=False)[:UPSTREAM_CHAR_CAP]
                              + "\n```",
            )
        except (ContractViolation, LlmError):
            return None

        patches = {int(s["no"]): s for s in payload.get("shots", [])}
        if not patches:
            return None
        merged = [patches.get(int(s.get("no") or 0), s) for s in shots]
        fixed = dict(draft)
        fixed["shots"] = merged
        fixed["_reviseNotes"] = payload.get("notes", [])
        fixed["_meta"] = dict(draft.get("_meta") or {})
        fixed["_meta"]["revisionNo"] = revision_no
        fixed["_meta"]["revisedFrom"] = failures
        fixed["_meta"]["revisedShots"] = sorted(patches)
        fixed["_meta"]["engine"] = "stage-agent"
        if human_comment:
            fixed["_meta"]["humanComment"] = human_comment
        return fixed

    # ---- 各阶段占位结构（非 15 个文本环节时使用）----

    def _market(self, task_type: str, rev: int) -> Dict[str, Any]:
        return {
            "summary": f"{STAGE_TITLES['market']}·{task_type} 占位结论",
            "comparables": [
                {"title": "对标 A", "platform": "抖音", "heatLevel": "HOT",
                 "why": "同类题材头部", "gap": "后期崩坏"},
                {"title": "对标 B", "platform": "红果", "heatLevel": "RISING",
                 "why": "同画风、不同设定", "gap": "节奏偏慢"},
            ],
            "audience": {"ageBand": "18-30", "gender": "女", "tierCity": "二三线",
                         "consumptionHabit": "通勤刷完一集"},
            "positioning": "竖屏 3 分钟漫剧，单集 12-16 镜",
        }

    def _story(self, task_type: str, rev: int) -> Dict[str, Any]:
        return {
            "logline": "占位一句话故事",
            "episodes": [
                {"no": 1, "title": "开局钩子", "summary": "占位", "turn": "主角身份反转", "hook": "门开了"},
                {"no": 2, "title": "冲突升级", "summary": "占位",
                 "turn": "反派动机揭晓", "hook": "刀落下了"},
            ],
            "characters": [
                {"name": "主角", "anchor": "@CHR-01", "role": "主角",
                 "look": "黑发、风衣、右眉有疤", "ageBand": "20 出头", "locked": ["右眉有疤"]},
                {"name": "反派", "anchor": "@CHR-02", "role": "对手",
                 "look": "银发、旧西装", "ageBand": "40 上下", "locked": ["银发"]},
            ],
        }

    def _board(self, task_type: str, rev: int) -> Dict[str, Any]:
        """分镜资产阶段有两种产物：定妆图（人物外观）与分镜稿。"""
        if task_type == "board.refimage":
            return self._refimage(rev)
        return self._board_shots(rev)

    def _refimage(self, rev: int) -> Dict[str, Any]:
        """定妆图：每个角色正/侧/背三视图 + 外观锚点。

        mock 下图片地址是 mock:// 占位，前端据此画占位块；第三期换成真实图片地址即可。
        第 0 轮故意让反派缺背面图，用来演示「用户打回 → 重出 → 再确认」。
        """
        base = "mock://image/board.refimage"
        hero = {"FRONT": f"{base}/CHR-01/front",
                "SIDE": f"{base}/CHR-01/side",
                "BACK": f"{base}/CHR-01/back"}
        villain = {"FRONT": f"{base}/CHR-02/front",
                   "SIDE": f"{base}/CHR-02/side"}
        if rev >= 1:
            villain["BACK"] = f"{base}/CHR-02/back"
        return {
            "revisionNo": rev,
            "styleNote": "厚涂质感，冷色环境光，竖屏 9:16，单集统一画风",
            "characters": [
                {
                    "anchor": "@CHR-01",
                    "name": "林晚",
                    "role": "主角",
                    "look": "黑发齐肩、旧灰色卫衣、左手腕一道旧疤，眼神偏钝",
                    "ageBand": "20 出头",
                    "locked": ["发型", "左手腕疤痕", "卫衣款式"],
                    "views": hero,
                },
                {
                    "anchor": "@CHR-02",
                    "name": "老陈",
                    "role": "店长",
                    "look": "花白短发、深色围裙、常年戴白手套，左手小指略弯",
                    "ageBand": "50 上下",
                    "locked": ["发型", "手套", "小指弯折"],
                    "views": villain,
                },
            ],
        }

    def _board_shots(self, rev: int) -> Dict[str, Any]:
        shots = [
            {"no": 1, "size": "MEDIUM", "durationSec": 4.0, "action": "主角推门进店",
             "cameraMove": "固定", "cameraReason": "", "anchor": "@SCN-01"},
            {"no": 2, "size": "CLOSE UP", "durationSec": 4.0, "action": "眼神扫过货架",
             "cameraMove": "推", "cameraReason": "跟着视线把货架带进画内", "anchor": "@SCN-01"},
            {"no": 3, "size": "WIDE", "durationSec": 5.0, "action": "全景交代空间",
             "cameraMove": "固定", "cameraReason": "", "anchor": "@SCN-01"},
        ]
        return {
            "episodeNo": 1,
            "shots": shots,
            "characters": [
                {"name": "主角", "anchor": "@CHR-01"},
                {"name": "反派", "anchor": "@CHR-02"},
            ],
        }

    def _media(self, task_type: str, rev: int) -> Dict[str, Any]:
        return {
            "episodeNo": 1,
            "estimateCredit": 180,
            "budgetCredit": 600,
            "clips": [{"shotNo": 1, "provider": "mock", "durationSec": 4.0, "credit": 30}],
        }

    def _generic(self, task_type: str, rev: int) -> Dict[str, Any]:
        return {"summary": f"{task_type} 占位产物", "revisionNo": rev}


def write_artifact(out_dir: Path, run_no: str, step_key: str, revision_no: int,
                   payload: Dict[str, Any]) -> Path:
    """产物落文件，不落库：Python 侧不抢 SQLite 写锁，库里只存引用。"""
    target = out_dir / run_no
    target.mkdir(parents=True, exist_ok=True)
    path = target / f"{step_key}.r{revision_no}.json"
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path

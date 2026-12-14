"""分环节 Agent 与输出契约的回归测试。

跑法（不联网、不花钱）：
    .venv/Scripts/python.exe -m unittest discover -s backend/python/tests -v
或：
    .venv/Scripts/python.exe backend/python/tests/test_contracts.py

它守四条底线：
  1. 15 份黄金样例必须全部过契约——否则说明契约写得太严，真模型也会被打回。
  2. 枚举外的值必须被拒。
  3. 多出来的字段必须被拒（extra=forbid 真生效）。
  4. 两次都不合规必须抛 ContractViolation，不许假装成功。

另外顺手断言判据不误伤合规样例——判据和契约走两套逻辑，
契约过了判据打回，等于白写。
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

PY_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PY_ROOT))
sys.path.insert(0, str(PY_ROOT / "agent_runtime"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from agents.contracts import CONTRACTS  # noqa: E402
from agents.stage_agent import ContractViolation, PromptLibrary, StageAgent  # noqa: E402
from judges.rules import run_all  # noqa: E402
from providers.llm import LlmError, LlmProvider, LlmReply  # noqa: E402
from samples import SAMPLES  # noqa: E402


class TestLlmConfiguration(unittest.TestCase):
    def test_real_mode_requires_api_key(self):
        with patch.dict(os.environ, {"LLM_MODE": "real", "DEEPSEEK_API_KEY": ""}):
            with self.assertRaises(LlmError):
                LlmProvider()


class FakeLlm:
    """按剧本逐条吐预设回复的假模型。"""

    def __init__(self, replies: list[str]) -> None:
        self.replies = list(replies)
        self.calls: list[dict] = []

    @property
    def real(self) -> bool:
        return True

    def model_for(self, purpose: str) -> str:
        return "fake-model"

    def complete(self, system: str, user: str, max_tokens: int = 1024,
                 purpose: str = "generate", temperature: float = 0.7,
                 json_mode: bool = False) -> LlmReply:
        self.calls.append({"jsonMode": json_mode, "temperature": temperature, "user": user})
        text = self.replies.pop(0) if self.replies else "{}"
        return LlmReply(text=text, tokens_in=100, tokens_out=50,
                        model="fake-model", finish_reason="stop")


def _agent(replies: list[str]) -> StageAgent:
    return StageAgent(FakeLlm(replies), PromptLibrary())


def _json(payload: dict) -> str:
    return json.dumps(payload, ensure_ascii=False)


class TestSamplesPassContracts(unittest.TestCase):
    """黄金样例必须全部通过。这条红了只有两种可能：契约改严了，或样例过期了。"""

    def test_every_step_has_sample(self):
        self.assertEqual(set(SAMPLES), set(CONTRACTS),
                         "样例与契约的环节集合不一致")

    def test_all_samples_validate(self):
        for step, payload in SAMPLES.items():
            with self.subTest(step=step):
                out = _agent([_json(payload)]).run(step, {})
                self.assertEqual(out["_llm"]["contract"], CONTRACTS[step].__name__)
                self.assertFalse(out["_llm"].get("repaired"),
                                 f"{step} 一次就没过，说明契约或样例有问题")

    def test_judges_do_not_reject_golden_samples(self):
        """契约过了但 BLOCK 判据打回，说明两套规则对不上，必须当场发现。

        WARN 级不在此列：黄金样例是最小化样例，规模/风格类 WARN 打回它
        等于把最小样当真实产物要求。BLOCK 只挂结构与外键类判据。
        """
        for step, payload in SAMPLES.items():
            with self.subTest(step=step):
                stage = step.split(".")[0]
                results = run_all(stage, payload, step)
                failed = [r for r in results
                          if not r.passed and getattr(r, "severity", "BLOCK") == "BLOCK"]
                self.assertFalse(failed,
                                 f"{step} 合规样例被 BLOCK 判据打回："
                                 + "；".join(f"{r.rule_id}:{r.message}" for r in failed))


class TestContractRejects(unittest.TestCase):
    def test_enum_outside_vocab_rejected(self):
        bad = dict(SAMPLES["market.topic"])
        bad["subgenre"] = "我自创的题材"
        with self.assertRaises(ContractViolation) as ctx:
            _agent([_json(bad), _json(bad)]).run("market.topic", {})
        joined = " ".join(ctx.exception.errors)
        self.assertIn("subgenre", joined)

    def test_extra_field_rejected(self):
        bad = dict(SAMPLES["story.premise"])
        bad["confidence"] = 0.9  # 模型最爱自作主张加的字段
        with self.assertRaises(ContractViolation) as ctx:
            _agent([_json(bad), _json(bad)]).run("story.premise", {})
        self.assertIn("confiden", " ".join(ctx.exception.errors).lower()
                      + " " + str(ctx.exception.errors))

    def test_duration_boundary_rejected(self):
        bad = json.loads(_json(SAMPLES["board.storyboard"]))
        bad["shots"][0]["durationSec"] = 2.0  # 低于 3 秒下限
        with self.assertRaises(ContractViolation):
            _agent([_json(bad), _json(bad)]).run("board.storyboard", {})

    def test_non_json_rejected(self):
        with self.assertRaises(ContractViolation) as ctx:
            _agent(["我觉得这个选题很棒，建议立刻立项。", "还是不行"]).run("market.topic", {})
        self.assertTrue(any("JSON" in e for e in ctx.exception.errors))


class TestRepairLoop(unittest.TestCase):
    def test_second_attempt_fixes_and_marks_repaired(self):
        bad = dict(SAMPLES["market.topic"])
        bad["subgenre"] = "悬疑"   # 词表里没有
        llm = FakeLlm([_json(bad), _json(SAMPLES["market.topic"])])
        out = StageAgent(llm, PromptLibrary()).run("market.topic", {})

        self.assertTrue(out["_llm"]["repaired"])
        self.assertEqual(out["_llm"]["attempts"], 2)
        self.assertTrue(out["_llm"]["firstErrors"])
        self.assertEqual(len(llm.calls), 2)
        # 修复那一轮必须降温、必须把错误回灌给模型
        self.assertEqual(llm.calls[1]["temperature"], 0.2)
        self.assertIn("不符合要求", llm.calls[1]["user"])
        self.assertIn("subgenre", llm.calls[1]["user"])

    def test_json_mode_requested_on_every_call(self):
        llm = FakeLlm([_json(SAMPLES["market.topic"])])
        StageAgent(llm, PromptLibrary()).run("market.topic", {})
        self.assertTrue(llm.calls[0]["jsonMode"], "没开 json_mode，解析失败率会高很多")

    def test_fenced_json_accepted(self):
        fenced = "```json\n" + _json(SAMPLES["market.trend"]) + "\n```"
        out = _agent([fenced]).run("market.trend", {})
        self.assertFalse(out["_llm"].get("repaired"), "围栏应当就地剥掉，不该花一次重试")

    def test_leading_chatter_accepted(self):
        noisy = "好的，下面是结果：\n" + _json(SAMPLES["market.trend"])
        out = _agent([noisy]).run("market.trend", {})
        self.assertFalse(out["_llm"].get("repaired"))

    def test_two_json_objects_takes_first(self):
        """模型连吐两个 JSON 时只取第一个——拼起来会报 Extra data。"""
        doubled = _json(SAMPLES["story.world"]) + "\n\n" + _json(SAMPLES["story.world"])
        out = _agent([doubled]).run("story.world", {})
        self.assertFalse(out["_llm"].get("repaired"))
        self.assertIn("rules", out)


class TestPromptLibrary(unittest.TestCase):
    def test_every_contract_has_prompt(self):
        """提示词与契约必须一一对应。

        以前这里写死 15，新增环节时只会得到「16 != 15」这种没信息量的红。
        改成和 CONTRACTS 对表：少一个提示词就是「契约有、提示词没有」，
        多一个就是「提示词有、契约没有」，一眼知道该补哪边。
        """
        lib = PromptLibrary()
        steps = set(lib.steps())
        contracts = set(CONTRACTS)
        self.assertEqual(steps, contracts,
                         f"只有提示词没有契约：{sorted(steps - contracts)}；"
                         f"只有契约没有提示词：{sorted(contracts - steps)}")

    def test_meta_is_not_written_by_model(self):
        """_meta 属于运行时，不该出现在契约里——出现了就说明字段设计串了。"""
        for step, model in CONTRACTS.items():
            with self.subTest(step=step):
                self.assertNotIn("_meta", model.model_fields)

    def test_depends_point_to_known_steps(self):
        lib = PromptLibrary()
        for step in lib.steps():
            spec = lib.load(step)
            for dep in spec.depends:
                self.assertIn(dep, CONTRACTS, f"{step} 依赖了未知环节 {dep}")

    def test_missing_prompt_raises(self):
        with self.assertRaises(FileNotFoundError):
            PromptLibrary().load("market.nonexistent")


if __name__ == "__main__":
    unittest.main(verbosity=2)


class TestStoryboardSpec(unittest.TestCase):
    """P2-4 分镜规格引擎：修得过的不进修订回环。"""

    def _shot(self, no, size="中景", dur=5.0, action="他抬头看钟", move="固定", reason="", anchor="@SCN-01"):
        return {"no": no, "size": size, "durationSec": dur, "action": action,
                "cameraMove": move, "cameraReason": reason, "anchor": anchor}

    def test_duration_clamped(self):
        from board.spec import enforce_storyboard_spec
        payload = {"shots": [self._shot(1, dur=1.0), self._shot(2, dur=20.0)]}
        out, fixes = enforce_storyboard_spec(payload)
        self.assertEqual(out["shots"][0]["durationSec"], 3.0)
        self.assertEqual(out["shots"][1]["durationSec"], 15.0)
        self.assertTrue(any("夹紧到 3.0s" in f for f in fixes))
        self.assertTrue(any("夹紧到 15.0s" in f for f in fixes))

    def test_multi_action_trimmed(self):
        from board.spec import enforce_storyboard_spec
        payload = {"shots": [self._shot(1, action="他推门；他坐下；他叹气")]}
        out, fixes = enforce_storyboard_spec(payload)
        self.assertEqual(out["shots"][0]["action"], "他推门")
        self.assertTrue(any("一镜多动作" in f for f in fixes))

    def test_camera_without_reason_downgraded(self):
        from board.spec import enforce_storyboard_spec
        payload = {"shots": [self._shot(1, move="推", reason="")]}
        out, fixes = enforce_storyboard_spec(payload)
        self.assertEqual(out["shots"][0]["cameraMove"], "固定")

    def test_size_run_broken(self):
        from board.spec import enforce_storyboard_spec
        payload = {"shots": [self._shot(i, size="特写") for i in range(1, 5)]}
        out, _ = enforce_storyboard_spec(payload)
        sizes = [s["size"] for s in out["shots"]]
        runs, run = [], 1
        for i in range(1, len(sizes)):
            run = run + 1 if sizes[i] == sizes[i - 1] else 1
            runs.append(run)
        self.assertTrue(max(runs) < 3, f"同景别连跑未打断：{sizes}")

    def test_camera_ratio_budget(self):
        from board.spec import enforce_storyboard_spec
        shots = [self._shot(1, move="推", reason="强调反应") for _ in range(6)]
        shots += [self._shot(i) for i in range(7, 13)]
        out, fixes = enforce_storyboard_spec(payload := {"shots": shots})
        moving = [s for s in out["shots"] if s["cameraMove"] not in ("", "固定")]
        self.assertLessEqual(len(moving) / len(out["shots"]), 0.34)

    def test_empty_payload_safe(self):
        from board.spec import enforce_storyboard_spec
        out, fixes = enforce_storyboard_spec({})
        self.assertEqual(out, {})
        self.assertEqual(fixes, [])

    def test_fixes_recorded_in_payload(self):
        from board.spec import enforce_storyboard_spec
        payload = {"shots": [self._shot(1, dur=1.0)]}
        out, _ = enforce_storyboard_spec(payload)
        self.assertIn("_specFixes", out)


class TestSemanticReview(unittest.TestCase):
    """P2-3 语义评审：评审器挂了不阻塞生产。"""

    def _fake_llm(self, text=None, real=True, raise_exc=None):
        class Fake:
            pass
        f = Fake()
        f.real = real
        if raise_exc:
            def complete(*a, **k):
                raise raise_exc
        else:
            def complete(*a, **k):
                from providers.llm import LlmReply
                return LlmReply(text=text or "", tokens_in=10, tokens_out=20, model="m", purpose="judge")
        f.complete = complete
        return f

    GOOD = ('{"verdict": "warn", "score": 82, "problems": ['
            '{"aspect": "节奏", "quote": "第三集开头", "issue": "入题慢", "suggestion": "前置冲突"}],'
            ' "summary": "整体成立，入题偏慢"}')

    def test_review_parses_good_json(self):
        from judges.semantic import review_payload, render_review_note
        llm = self._fake_llm(text=self.GOOD)
        review = review_payload("story.script", {"scenes": []}, llm)
        self.assertIsNotNone(review)
        self.assertEqual(review["verdict"], "warn")
        note = render_review_note(review, True)
        self.assertNotIn("不通过", note)

    def test_fail_triggers_rework(self):
        from judges.semantic import render_review_note
        note = render_review_note({"verdict": "fail", "score": 55, "summary": "断裂",
                                   "problems": [{"aspect": "逻辑", "quote": "", "issue": "因果断裂", "suggestion": "补铺垫"}]},
                                  True)
        self.assertIn("不通过", note)

    def test_reviewer_failure_returns_none(self):
        from judges.semantic import review_payload
        llm = self._fake_llm(raise_exc=RuntimeError("boom"))
        self.assertIsNone(review_payload("story.script", {"scenes": []}, llm))

    def test_mock_mode_skips(self):
        from judges.semantic import review_payload
        llm = self._fake_llm(real=False)
        self.assertIsNone(review_payload("story.script", {}, llm))

    def test_non_text_step_skips(self):
        from judges.semantic import review_payload
        llm = self._fake_llm(text=self.GOOD)
        self.assertIsNone(review_payload("board.storyboard", {}, llm))

    def test_garbage_json_returns_none(self):
        from judges.semantic import review_payload
        llm = self._fake_llm(text="这不是JSON")
        self.assertIsNone(review_payload("story.script", {}, llm))

    def test_semantic_steps_covered(self):
        from judges.semantic import SEMANTIC_STEPS
        for step in ("story.premise", "story.outline", "story.episodes", "story.script", "story.characters"):
            self.assertIn(step, SEMANTIC_STEPS)


"""出片/合成环节的离线测试：只测纯函数与本地文件，不联网、不花积分。"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "agent_runtime"))

from agents import deterministic, editor, imagegen, videogen  # noqa: E402


class TestDurationClamp(unittest.TestCase):
    """模型只有 5/10 两档，任何分镜时长都要落到这两档，否则提交必失败。"""

    def test_clamp(self):
        cases = [(3.0, 5), (4.0, 5), (5.0, 5), (7.5, 5), (8.0, 10), (12.0, 10), (15.0, 10)]
        for seconds, want in cases:
            self.assertEqual(videogen.clamp_duration(seconds), want, f"{seconds}s")


class TestShotPrompt(unittest.TestCase):
    SHOT = {"no": 3, "size": "MEDIUM CLOSE UP", "durationSec": 4.0,
            "action": "她把伞收拢靠在墙边", "cameraMove": "推",
            "cameraReason": "把视线带向门", "anchor": "@SCN-01"}
    CAST = [{"name": "林晚", "anchor": "@CHR-01", "look": "黑发齐肩，旧灰卫衣"}]

    def test_video_prompt_carries_size_move_and_action(self):
        text = videogen.shot_prompt(self.SHOT, "便利店", self.CAST, "真人写实")
        self.assertIn("中近景", text)
        self.assertIn("镜头缓慢推近", text)
        self.assertIn("她把伞收拢靠在墙边", text)
        self.assertIn("便利店", text)
        self.assertIn("林晚", text)

    def test_no_negative_phrases(self):
        """否定句会把崩坏召回，规范里明令不写。"""
        text = videogen.shot_prompt(self.SHOT, "", self.CAST, "真人写实")
        for bad in ("不要崩坏", "不要变形", "无畸形"):
            self.assertNotIn(bad, text)

    def test_firstframe_prompt(self):
        text = imagegen._firstframe_prompt(self.SHOT, "便利店", self.CAST, "厚涂质感")
        self.assertIn("中近景", text)
        self.assertIn("她把伞收拢靠在墙边", text)
        self.assertIn("这一刻", text)


class TestVoiceoverPlan(unittest.TestCase):
    """配音清单只列条目与预算，不假装音轨已经合成。"""

    def test_reads_story_run_when_upstream_is_board(self):
        with tempfile.TemporaryDirectory() as tmp:
            story = Path(tmp) / "R-STORY"
            story.mkdir()
            (story / "story.script.r0.json").write_text(json.dumps({
                "scenes": [{"no": 1, "beats": [
                    {"characterAnchor": "@CHR-01", "dialogue": "你好。"},
                ]}],
            }, ensure_ascii=False), encoding="utf-8")
            (story / "story.characters.r0.json").write_text(json.dumps({
                "characters": [{"anchor": "@CHR-01", "name": "林晚"}],
            }, ensure_ascii=False), encoding="utf-8")
            result = deterministic.media_audio(
                Path(tmp), "R-MEDIA", "R-BOARD", {"storyRunNo": "R-STORY"})
            self.assertEqual(result["voiceoverItems"][0]["speaker"], "林晚")

    def test_items_from_script_beats(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "R-T"
            run.mkdir(parents=True)
            (run / "story.script.r0.json").write_text(json.dumps({
                "episodeNo": 1,
                "scenes": [{"no": 1, "sceneAnchor": "@SCN-01", "beats": [
                    {"characterAnchor": "@CHR-01", "action": "推门", "dialogue": "还差四十七。"},
                    {"characterAnchor": "@CHR-01", "action": "低头", "dialogue": ""},
                ]}],
            }, ensure_ascii=False), encoding="utf-8")
            (run / "story.characters.r0.json").write_text(json.dumps({
                "characters": [{"anchor": "@CHR-01", "name": "林晚"}],
            }, ensure_ascii=False), encoding="utf-8")

            out = deterministic.media_audio(Path(tmp), "R-T", "", {})
            self.assertEqual(out["itemCount"], 1, "空台词不该进清单")
            item = out["voiceoverItems"][0]
            self.assertEqual(item["speaker"], "林晚")
            self.assertEqual(item["status"], "待配音")
            self.assertEqual(out["tts"], "not-wired")
            self.assertGreater(item["estSec"], 0)


class TestIdentityHonesty(unittest.TestCase):
    """比对能力有限就必须说清是什么比对，不能冒充人脸识别。"""

    def test_missing_render_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "R-T").mkdir()
            with self.assertRaises(deterministic.MissingUpstream):
                deterministic.media_identity(Path(tmp), "R-T", "", {})

    def test_declares_check_kind_and_missing_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "R-T"
            (run / "shots").mkdir(parents=True)
            (run / "media.render.r0.json").write_text(json.dumps({
                "clips": [{"shotNo": 1, "url": "/artifacts/R-T/shots/S01.mp4", "durationSec": 5.0}],
            }, ensure_ascii=False), encoding="utf-8")

            out = deterministic.media_identity(Path(tmp), "R-T", "", {})
            self.assertEqual(out["identityCheck"], "dhash-frame", "必须声明用的是 dHash 而非人脸识别")
            self.assertEqual(out["missing"], [1], "文件不存在要如实报出来")
            self.assertEqual(out["drifted"], [], "算不出指纹时不能凭空给漂移")


class TestDhash(unittest.TestCase):
    """dHash 是纯本地计算：用真实定妆图验证它能算出指纹且同图距离为 0。"""

    SAMPLE = Path("E:/AIGC漫剧自动化/.artifacts/R-IMG-HTTP/cast/@CHR-01_FRONT.png")

    def test_same_image_distance_zero(self):
        if not self.SAMPLE.exists():
            self.skipTest("样本图不存在（离线环境）")
        a = deterministic._first_frame_dhash(self.SAMPLE)
        self.assertIsNotNone(a, "ffmpeg 可用时应算出指纹")
        self.assertEqual(deterministic._hamming(a, a), 0)

    def test_hamming_counts_bits(self):
        self.assertEqual(deterministic._hamming(0b1010, 0b0011), 2)


class TestRefImageViews(unittest.TestCase):
    """三视图顺序：正面必须排第一，侧/背要拿它当参考图。"""

    def test_front_first_even_if_env_lists_back_first(self):
        old = __import__("os").environ.get("JIMENG_REFIMAGE_VIEWS")
        try:
            __import__("os").environ["JIMENG_REFIMAGE_VIEWS"] = "BACK,FRONT,SIDE"
            self.assertEqual(imagegen._cfg()["views"], ["FRONT", "BACK", "SIDE"])
        finally:
            if old is None:
                __import__("os").environ.pop("JIMENG_REFIMAGE_VIEWS", None)
            else:
                __import__("os").environ["JIMENG_REFIMAGE_VIEWS"] = old

    def test_invalid_view_falls_back_to_front(self):
        old = __import__("os").environ.get("JIMENG_REFIMAGE_VIEWS")
        try:
            __import__("os").environ["JIMENG_REFIMAGE_VIEWS"] = "UP,SIDE"
            self.assertEqual(imagegen._cfg()["views"], ["SIDE"])
        finally:
            if old is None:
                __import__("os").environ.pop("JIMENG_REFIMAGE_VIEWS", None)
            else:
                __import__("os").environ["JIMENG_REFIMAGE_VIEWS"] = old


class TestEditorInputs(unittest.TestCase):
    def test_no_clips_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            Path(tmp, "R-T").mkdir()
            with self.assertRaises(deterministic.MissingUpstream):
                editor.build("media.edit", Path(tmp), "R-T", 0, {})

    def test_missing_file_named_in_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            run = Path(tmp) / "R-T"
            run.mkdir(parents=True)
            (run / "media.render.r0.json").write_text(json.dumps({
                "clips": [{"shotNo": 1, "url": "/artifacts/R-T/shots/S01.mp4", "durationSec": 5.0}],
            }, ensure_ascii=False), encoding="utf-8")
            with self.assertRaises(RuntimeError) as ctx:
                editor.build("media.edit", Path(tmp), "R-T", 0, {})
            self.assertIn("S01.mp4", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()

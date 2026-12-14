"""字幕时间轴与人脸比对：这两块最容易「看着有、其实空」，用测试钉住边界。"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent_runtime"))

from agents import facecheck, subtitles
from judges.rules import rule_compose_ok, rule_identity_honest


class TestSubtitleTimeline(unittest.TestCase):
    CLIPS = [{"shotNo": 1, "durationSec": 5.0}, {"shotNo": 2, "durationSec": 5.0}]
    LINES = [{"text": "这个过期了。", "speaker": "周素芬"},
             {"text": "换一个。", "speaker": "陈砚"},
             {"text": "小票呢？", "speaker": "罗庆"}]

    def test_cues_never_cross_shot_boundary(self):
        cues = subtitles.build_cues(self.CLIPS, self.LINES)
        self.assertTrue(cues)
        for c in cues:
            win = next((w for w in subtitles.windows(self.CLIPS)
                        if w["shotNo"] == c["shotNo"]), None)
            self.assertIsNotNone(win)
            # 字幕不能跨镜头：跨过去观众根本读不到
            self.assertGreaterEqual(c["start"], win["start"] - 0.001)
            self.assertLessEqual(c["end"], win["end"] + 0.001)

    def test_cues_do_not_overlap(self):
        cues = subtitles.build_cues(self.CLIPS, self.LINES)
        for a, b in zip(cues, cues[1:]):
            self.assertLessEqual(a["end"], b["start"] + 0.05, "字幕时间不能重叠")

    def test_no_lines_no_cues(self):
        self.assertEqual(subtitles.build_cues(self.CLIPS, []), [])
        self.assertEqual(subtitles.build_cues([], self.LINES), [])

    def test_missing_ffmpeg_returns_subtitle_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            subtitle = Path(tmp) / "episode.srt"
            subtitle.write_text("字幕", encoding="utf-8")
            with patch.object(subtitles.subprocess, "run", side_effect=FileNotFoundError("ffmpeg")):
                result = subtitles.apply(Path(tmp) / "episode.mp4", subtitle, "soft")
        self.assertFalse(result["ok"])
        self.assertIn("ffmpeg", result["error"])

    def test_consecutive_short_shots_do_not_drop_next_line(self):
        clips = [{"shotNo": 1, "durationSec": 0.2},
                 {"shotNo": 2, "durationSec": 0.2},
                 {"shotNo": 3, "durationSec": 2.0}]
        cues = subtitles.build_cues(clips, [{"text": "你好。"}])
        self.assertEqual(len(cues), 1)
        self.assertEqual(cues[0]["shotNo"], 3)

    def test_overflow_lines_are_dropped_not_stretched(self):
        """台词远多于片长时，宁可少排也不把所有台词硬塞进最后几秒。"""
        many = [{"text": "这是一句话。"} for _ in range(30)]
        cues = subtitles.build_cues(self.CLIPS, many)
        self.assertLess(len(cues), 30)
        self.assertLessEqual(cues[-1]["end"], 10.001)

    def test_long_line_is_split(self):
        parts = subtitles.split_line("他说这句话很长很长很长很长很长很长很长，后面还有一句。")
        self.assertGreater(len(parts), 1)
        for p in parts:
            self.assertLessEqual(len(p), subtitles.MAX_CHARS)

    def test_srt_is_well_formed(self):
        cues = subtitles.build_cues(self.CLIPS, self.LINES)
        with tempfile.TemporaryDirectory() as tmp:
            p = subtitles.write_srt(cues, Path(tmp) / "E01.srt")
            body = p.read_text(encoding="utf-8")
        self.assertIn("-->", body)
        self.assertIn("这个过期了。", body)
        self.assertRegex(body, r"00:00:0\d,\d{3} --> 00:00:0\d,\d{3}")


class TestFaceDistance(unittest.TestCase):
    def _face(self, vec):
        import numpy as np
        return {"found": True, "_hog": np.array(vec, dtype="float32"),
                "bits": 1, "hist": [0.0] * 64}

    def test_same_face_is_zero(self):
        a = self._face([0.1, 0.2, 0.3])
        self.assertEqual(facecheck.distance(a, dict(a)), 0.0)

    def test_orthogonal_faces_are_far(self):
        a = self._face([1.0, 0.0])
        b = self._face([0.0, 1.0])
        self.assertAlmostEqual(facecheck.distance(a, b), 1.0, places=3)

    def test_missing_face_gives_no_distance(self):
        self.assertIsNone(facecheck.distance({"found": False}, {"found": False}))

    def test_unreadable_file_is_not_found(self):
        got = facecheck.analyze(Path("/nonexistent/clip.mp4"))
        self.assertFalse(got["found"])
        self.assertIn("reason", got)


class TestThresholdPerBackend(unittest.TestCase):
    """SFace 和 HOG 的数值不在一个尺度上，阈值必须分开，否则必然误判。"""

    def test_sface_and_hog_use_different_thresholds(self):
        self.assertNotEqual(facecheck.threshold_for("yunet-sface"),
                            facecheck.threshold_for("cv2-haar"))
        self.assertGreater(facecheck.threshold_for("yunet-sface"),
                           facecheck.threshold_for("cv2-haar"),
                           "SFace 的余弦距离尺度比 HOG 宽松，阈值必须更大")

    def test_unknown_backend_falls_back_to_dhash(self):
        self.assertEqual(facecheck.threshold_for("none"), facecheck.DEFAULT_THRESHOLD["dhash"])


class TestHonestyRules(unittest.TestCase):
    def test_face_region_without_backend_fails(self):
        r = rule_identity_honest({"identityCheck": "face-region", "maxDistance": 0.32,
                                  "items": [{"shotNo": 1}], "drifted": []})
        self.assertFalse(r.passed, "声明人脸比对却没有后端，必须打回")

    def test_face_region_drift_must_exist_in_items(self):
        r = rule_identity_honest({"identityCheck": "face-region", "backend": "cv2-haar",
                                  "maxDistance": 0.32, "items": [{"shotNo": 1}],
                                  "drifted": [9]})
        self.assertFalse(r.passed)

    def test_face_region_ok(self):
        r = rule_identity_honest({"identityCheck": "face-region", "backend": "cv2-haar",
                                  "maxDistance": 0.32, "items": [{"shotNo": 1}],
                                  "drifted": [], "faceMissing": []})
        self.assertTrue(r.passed)

    def test_compose_claiming_subtitles_but_empty_fails(self):
        r = rule_compose_ok({"clipCount": 1, "url": "/artifacts/R/x/episode/E01.mp4",
                             "durationSec": 15.0, "subtitles": "soft",
                             "subtitleCues": 0, "subtitlePath": "/artifacts/R/x/episode/E01.srt"})
        self.assertFalse(r.passed, "写了 soft 却零条字幕，是在假装有字幕")

    def test_compose_with_real_subtitles_ok(self):
        r = rule_compose_ok({"clipCount": 1, "url": "/artifacts/R/x/episode/E01.mp4",
                             "durationSec": 15.0, "subtitles": "burn", "subtitleCues": 13,
                             "subtitlePath": "/artifacts/R/x/episode/E01.srt",
                             "subtitleError": ""})
        self.assertTrue(r.passed)


if __name__ == "__main__":
    unittest.main()

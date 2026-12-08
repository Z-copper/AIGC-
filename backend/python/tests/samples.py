"""契约测试用的黄金样例，来源是正式资产。

样例本体在 `agent_runtime/agents/mock_payloads.py`——mock 引擎用的也是它。
放在正式包里而不是这里，是为了让「mock 产物」和「测试基线」是同一份数据：
两处各存一份，早晚会漂移，然后就出现「测试绿但离线跑不出通过」这种怪事。
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent_runtime"))

from agents.mock_payloads import MOCK_PAYLOADS as SAMPLES  # noqa: E402,F401

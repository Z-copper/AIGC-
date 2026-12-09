# -*- coding: utf-8 -*-
"""联网搜索 Provider 抽象（第三期接真搜索的预留口）。

现状：SEARCH_PROVIDER=none（默认），不联网，选题拆解凭模型对市面的知识做题材映射。
以后接真搜索：拿到 Tavily 或博查（Bocha）的 key，实现对应 Provider，
把 SEARCH_PROVIDER 环境变量切过去即可，调用方（market.topic 等环节）不用改。

用法（预留示例）：
    from providers.search import get_search_provider
    provider = get_search_provider()
    if provider is not None:
        hits = provider.search("赛博修仙 竖屏漫剧 对标", top_k=5)
"""
from __future__ import annotations

import os
from typing import Optional, Protocol


class WebSearchHit(dict):
    """单条搜索结果：title / url / snippet。dict 子类，直接 JSON 可序列化。"""


class WebSearchProvider(Protocol):
    """搜索 Provider 协议。实现必须是无状态、可重复调用的。"""

    def search(self, query: str, top_k: int = 5) -> list[WebSearchHit]:
        """返回最多 top_k 条结果；失败抛异常，由调用方决定降级。"""
        ...


class NullProvider:
    """占位实现：永远返回空。SEARCH_PROVIDER=none 时使用。"""

    def search(self, query: str, top_k: int = 5) -> list[WebSearchHit]:
        return []


def get_search_provider() -> Optional[WebSearchProvider]:
    """按 SEARCH_PROVIDER 环境变量返回搜索实现；none/未设置返回 None。

    - none：不联网（当前默认，凭模型知识对标）
    - tavily：TODO 第三期，需要 TAVILY_API_KEY
    - bocha：TODO 第三期，需要 BOCHA_API_KEY
    """
    name = os.environ.get("SEARCH_PROVIDER", "none").strip().lower()
    if name in ("", "none"):
        return None
    if name == "tavily":
        raise NotImplementedError("Tavily 搜索第三期接入：实现后删除本行")
    if name == "bocha":
        raise NotImplementedError("博查搜索第三期接入：实现后删除本行")
    raise ValueError(f"未知 SEARCH_PROVIDER：{name}（可选 none/tavily/bocha）")

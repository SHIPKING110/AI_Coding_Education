"""关键词字典服务（阶段 1.1 交付物）。

提供三处能力：
1. Tag 标注：把文本映射到子系统标签（fee/attendance/schedule/...），供 chunk metadata 使用；
2. Query 改写：缩写 ↔ 全称展开、口语化表述回退到标准术语；
3. 分词器自定义词典：把标准术语注入 jieba，避免「课时包」「家长会PPT」等被拆碎。

设计原则（遵循 RAG 构建方法论）：
- 字典是全局共享资源、只增不删；
- 纯函数、无 IO 副作用（加载后缓存于内存），便于单测与离线重算；
- jieba 为可选依赖：未安装时退化为纯函数改写，不影响主链路。
"""

from __future__ import annotations

import json
import threading
from functools import lru_cache
from pathlib import Path

_DICT_PATH = Path(__file__).resolve().parents[2] / "data" / "keyword_dict.json"

_lock = threading.Lock()
_jieba_loaded = False


@lru_cache(maxsize=1)
def load_dict() -> dict:
    """加载并缓存字典（进程内只读一次）。返回 {"tags": {...}, "entries": [...]}。"""
    with _DICT_PATH.open(encoding="utf-8") as f:
        return json.load(f)


def _norm(text: str) -> str:
    return (text or "").strip().lower()


def standard_terms() -> list[str]:
    """所有标准术语（供 jieba 词典 / 关键词索引使用）。"""
    return [e["standard_term"] for e in load_dict().get("entries", []) if e.get("standard_term")]


def ensure_jieba_userdict() -> bool:
    """把标准术语 + 全称 + 口语化表述注入 jieba 用户词典（幂等，仅注入一次）。

    返回 True 表示 jieba 可用且已注入；False 表示未安装 jieba（调用方自行降级）。
    """
    global _jieba_loaded
    if _jieba_loaded:
        return True
    with _lock:
        if _jieba_loaded:
            return True
        try:
            import jieba  # type: ignore
        except Exception:
            return False
        words: set[str] = set()
        for e in load_dict().get("entries", []):
            if e.get("standard_term"):
                words.add(e["standard_term"])
            if e.get("full_form"):
                words.add(e["full_form"])
            for c in e.get("colloquial") or []:
                if c:
                    words.add(c)
        for w in words:
            # 仅注入 >=2 字的词，单字无需词典（避免污染分词）
            if len(w) >= 2:
                jieba.add_word(w, freq=20000)
        _jieba_loaded = True
        return True


def _index() -> dict[str, dict]:
    """构建「任意表述 -> 字典条目」反向索引（标准术语/全称/缩写/口语化）。"""
    idx: dict[str, dict] = {}
    for e in load_dict().get("entries", []):
        for key in (e.get("standard_term"), e.get("full_form"), e.get("abbreviation")):
            if key:
                idx[_norm(key)] = e
        for c in e.get("colloquial") or []:
            if c:
                idx.setdefault(_norm(c), e)
    return idx


@lru_cache(maxsize=1)
def _reverse_index() -> dict[str, dict]:
    return _index()


def expand_query(text: str) -> str:
    """Query 改写：命中字典条目时追加标准术语，提升词法召回。

    例：「课时包咋续费」→ 命中「续费」条目，追加「续费 续费订阅」，
    使口语化表述也能命中标准术语。返回「原文 + 命中的标准术语（去重）」。
    """
    if not text:
        return text
    low = _norm(text)
    hits: list[str] = []
    for key, entry in _reverse_index().items():
        if key and key in low:
            std = entry.get("standard_term")
            if std and std not in hits:
                hits.append(std)
    if not hits:
        return text
    extra = " ".join(h for h in hits if _norm(h) not in low)
    return f"{text} {extra}".strip() if extra else text


def tags_of(text: str) -> list[str]:
    """返回文本命中的子系统标签（去重、保持顺序）。用于 chunk metadata 的 tag 标注。"""
    if not text:
        return []
    low = _norm(text)
    out: list[str] = []
    for key, entry in _reverse_index().items():
        if key and key in low:
            tag = entry.get("tag")
            if tag and tag not in out:
                out.append(tag)
    return out


def get_entry(term: str) -> dict | None:
    """按任意表述取字典条目（标准/全称/缩写/口语化均可）。"""
    return _reverse_index().get(_norm(term))


__all__ = [
    "load_dict",
    "standard_terms",
    "ensure_jieba_userdict",
    "expand_query",
    "tags_of",
    "get_entry",
]

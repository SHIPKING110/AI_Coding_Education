"""检索配置契约测试：diversity 默认关闭、route override 生效、父块开关。"""

from contextlib import ExitStack
from unittest.mock import patch

from app.crud import knowledge
from app.services import rag, rag_settings, rag_trace


def test_sanitize_diversity_defaults_off():
    cfg = rag_settings.sanitize({})
    assert cfg["diversity_min_docs"] == 0
    assert cfg["diversity_score_ratio"] == 0.0
    assert cfg["parent_chunk_size"] == 0


def test_sanitize_diversity_clamps():
    cfg = rag_settings.sanitize({"diversity_min_docs": 99, "diversity_score_ratio": 9})
    assert cfg["diversity_min_docs"] == 10
    assert cfg["diversity_score_ratio"] == 1.0


def test_select_topk_respects_cap_without_diversity():
    cands = [
        {"doc_id": "A", "rerank_score": 0.9},
        {"doc_id": "A", "rerank_score": 0.8},
        {"doc_id": "B", "rerank_score": 0.7},
    ]
    out = rag._select_topk_diverse(cands, top_k=2, per_doc_cap=1, diversity_min_docs=0)
    assert [c["doc_id"] for c in out] == ["A", "B"]


def test_parent_chunk_size_toggle_default_off():
    cfg = rag_settings.sanitize({"parent_chunk_size": 0})
    assert cfg["parent_chunk_size"] == 0
    cfg = rag_settings.sanitize({"parent_chunk_size": 1024})
    assert cfg["parent_chunk_size"] == 1024


class _Collection:
    def query(self, **kwargs):
        return {
            "documents": [["A1", "A2", "B1", "C1"]],
            "metadatas": [[
                {"doc_id": doc, "title": doc, "parent_text": f"parent-{text}"}
                for doc, text in (("A", "A1"), ("A", "A2"), ("B", "B1"), ("C", "C1"))
            ]],
            "distances": [[0.1, 0.2, 0.3, 0.4]],
        }


def _retrieve_with_config(cfg, route_key="parent_service"):
    with ExitStack() as stack:
        stack.enter_context(patch.object(rag_settings, "get_config", return_value=cfg))
        stack.enter_context(patch.object(rag_trace, "current_trace", return_value=None))
        stack.enter_context(patch.object(rag, "get_collection", return_value=_Collection()))
        stack.enter_context(patch.object(rag, "embed_texts", return_value=[[1.0]]))
        stack.enter_context(patch.object(knowledge, "usable_doc_ids", return_value={"A", "B", "C"}))
        stack.enter_context(patch.object(rag, "_record_query"))
        return rag.retrieve(
            "policy", db=object(), owner_id="owner", route_key=route_key,
            parent_mode=True, rerank=False, multi_query=False, record_trace=False,
        )


def test_retrieve_applies_route_topk_and_doc_cap():
    cfg = rag_settings.sanitize({
        "top_k": 2, "per_doc_cap": 2, "min_similarity": 0,
        "route_overrides": {"parent_service": {"top_k": 3, "per_doc_cap": 1}},
    })
    hits = _retrieve_with_config(cfg)
    assert [hit["doc_id"] for hit in hits] == ["A", "B", "C"]
    assert [hit["doc_id"] for hit in _retrieve_with_config(cfg, "other")] == ["A", "A"]


def test_retrieve_parent_text_respects_config_even_when_metadata_remains():
    cfg = rag_settings.sanitize({
        "top_k": 2, "per_doc_cap": 1, "min_similarity": 0,
        "parent_chunk_size": 0,
    })
    hits = _retrieve_with_config(cfg)
    assert [hit["text"] for hit in hits] == ["A1", "B1"]
    assert all("child_text" not in hit for hit in hits)
    cfg["parent_chunk_size"] = 1024
    hits = _retrieve_with_config(cfg)
    assert [hit["text"] for hit in hits] == ["parent-A1", "parent-B1"]
    assert [hit["child_text"] for hit in hits] == ["A1", "B1"]

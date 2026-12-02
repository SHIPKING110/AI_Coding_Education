"""检索配置契约测试：diversity 默认关闭、route override 生效、父块开关。"""

from app.services import rag, rag_settings


def test_sanitize_diversity_defaults_off():
    cfg = rag_settings.sanitize({})
    assert cfg["diversity_min_docs"] == 0
    assert cfg["diversity_score_ratio"] == 0.0
    assert cfg["parent_chunk_size"] == 0


def test_sanitize_diversity_clamps():
    cfg = rag_settings.sanitize({"diversity_min_docs": 99, "diversity_score_ratio": 9})
    assert cfg["diversity_min_docs"] == 10
    assert cfg["diversity_score_ratio"] == 1.0


def test_select_topk_respects_route_overrides():
    cands = [
        {"doc_id": "A", "rerank_score": 0.9},
        {"doc_id": "A", "rerank_score": 0.8},
        {"doc_id": "B", "rerank_score": 0.7},
    ]
    # 模拟 route_overrides: top_k=2, per_doc_cap=1
    out = rag._select_topk_diverse(cands, top_k=2, per_doc_cap=1, diversity_min_docs=0)
    assert [c["doc_id"] for c in out] == ["A", "B"]


def test_parent_chunk_size_toggle_default_off():
    cfg = rag_settings.sanitize({"parent_chunk_size": 0})
    assert cfg["parent_chunk_size"] == 0
    cfg = rag_settings.sanitize({"parent_chunk_size": 1024})
    assert cfg["parent_chunk_size"] == 1024

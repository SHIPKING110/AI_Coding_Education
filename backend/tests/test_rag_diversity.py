"""文档级多样性选择单测：diversity_min_docs=0 必须与旧逻辑一致。"""

from app.services.rag import _select_topk_diverse


def _c(doc_id: str, score: float, label: str | None = None) -> dict:
    return {"doc_id": doc_id, "rerank_score": score, "text": label or doc_id}


def test_no_diversity_matches_legacy_cap():
    cands = [
        _c("A", 0.9, "A1"), _c("A", 0.8, "A2"),
        _c("B", 0.7, "B1"), _c("B", 0.6, "B2"),
        _c("C", 0.5, "C1"), _c("C", 0.4, "C2"),
    ]
    out = _select_topk_diverse(cands, top_k=5, per_doc_cap=2, diversity_min_docs=0)
    assert [c["text"] for c in out] == ["A1", "A2", "B1", "B2", "C1"]


def test_diversity_floor_forces_distinct_docs_first():
    cands = [
        _c("A", 0.9, "A1"), _c("A", 0.8, "A2"),
        _c("B", 0.7, "B1"), _c("B", 0.6, "B2"),
        _c("C", 0.5, "C1"), _c("C", 0.4, "C2"),
    ]
    out = _select_topk_diverse(cands, top_k=5, per_doc_cap=2, diversity_min_docs=3)
    texts = [c["text"] for c in out]
    assert texts[:3] == ["A1", "B1", "C1"]
    assert len({c["doc_id"] for c in out}) == 3
    assert len(out) == 5


def test_score_ratio_blocks_weak_doc():
    cands = [
        _c("A", 1.0, "A1"), _c("A", 0.9, "A2"),
        _c("B", 0.85, "B1"), _c("B", 0.8, "B2"),
        _c("C", 0.2, "C1"),
    ]
    out = _select_topk_diverse(
        cands, top_k=4, per_doc_cap=2, diversity_min_docs=3, score_ratio=0.5,
    )
    texts = [c["text"] for c in out]
    assert "C1" not in texts
    assert len(texts) == 4


def test_cap_one_never_repeats_doc():
    cands = [_c("A", 0.9, "A1"), _c("A", 0.8, "A2"), _c("B", 0.7, "B1")]
    out = _select_topk_diverse(cands, top_k=5, per_doc_cap=1, diversity_min_docs=0)
    assert [c["text"] for c in out] == ["A1", "B1"]

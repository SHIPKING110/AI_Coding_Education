"""可答判定口径单测：显式 answerability 必须优先于残留 relevant。"""

from types import SimpleNamespace

from app.services.rag_evaluation import _case_kind, case_is_answerable


def _case(**kw):
    base = {"query": "q", "relevant": None, "answerability": None,
            "source": "", "notes": "", "gt_answer": "", "query_type": ""}
    base.update(kw)
    return SimpleNamespace(**base)


def test_declared_unanswerable_wins_even_with_relevant():
    # 声明不可答、但历史数据残留 relevant：必须判为不可答，不进可答分母
    c = _case(answerability="unanswerable", relevant=["child_code规章制度"])
    assert _case_kind(c) == "unanswerable"
    assert case_is_answerable(c) is False


def test_declared_answerable_with_relevant():
    c = _case(answerability="answerable", relevant=["child_code规章制度"])
    assert _case_kind(c) == "answerable"
    assert case_is_answerable(c) is True


def test_declared_answerable_without_relevant_is_unlabeled():
    c = _case(answerability="answerable", relevant=[])
    assert _case_kind(c) == "unlabeled"
    assert case_is_answerable(c) is False


def test_legacy_relevant_without_declaration_is_answerable():
    c = _case(relevant=["C2 收费与资金监管合规说明"])
    assert _case_kind(c) == "answerable"
    assert case_is_answerable(c) is True


def test_legacy_notes_infer_unanswerable():
    c = _case(relevant=[], notes="不可答：业务知识库无此内容")
    assert _case_kind(c) == "unanswerable"
    assert case_is_answerable(c) is False

import json
import sys

sys.path[:0] = ["/srv/app", "/srv/app/tests"]

import test_rag_case_kind as case_kind  # noqa: E402
import test_rag_diversity as diversity  # noqa: E402
import test_rag_retrieve_contract as contract  # noqa: E402

n = 0
for mod in (contract, diversity, case_kind):
    for name in sorted(dir(mod)):
        if name.startswith("test_") and callable(getattr(mod, name)):
            getattr(mod, name)()
            n += 1
print("TESTS_OK", n)

from app.core.database import SessionLocal  # noqa: E402
from app.services import rag_settings  # noqa: E402

db = SessionLocal()
try:
    cfg = rag_settings.get_config(db, force=True)
    ro = cfg.get("route_overrides") or {}
    print("CONFIG", json.dumps({
        "parent_chunk_size": cfg.get("parent_chunk_size"),
        "top_k": cfg.get("top_k"),
        "diversity_min_docs": cfg.get("diversity_min_docs"),
        "parent_service": ro.get("parent_service"),
    }, ensure_ascii=False))
finally:
    db.close()

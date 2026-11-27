from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("REELDISTILL_DATA_DIR", ROOT / "data"))
UPLOAD_DIR = DATA_DIR / "uploads"
RESULT_DIR = DATA_DIR / "results"
COLLECTION_DIR = DATA_DIR / "collections"
STATIC_DIR = Path(__file__).resolve().parent / "static"

for d in (UPLOAD_DIR, RESULT_DIR, COLLECTION_DIR):
    d.mkdir(parents=True, exist_ok=True)

# "auto" = use the builtin real analyzer when its dependencies are present,
# otherwise fall back to the mock. Set REELDISTILL_ANALYZER to force one.
DEFAULT_ANALYZER = os.getenv("REELDISTILL_ANALYZER", "auto")
MAX_UPLOAD_MB = int(os.getenv("REELDISTILL_MAX_UPLOAD_MB", "500"))
LLM_BASE_URL = os.getenv("REELDISTILL_LLM_BASE_URL", "")
LLM_API_KEY = os.getenv("REELDISTILL_LLM_API_KEY", "")
LLM_MODEL = os.getenv("REELDISTILL_LLM_MODEL", "qwen2.5:7b")

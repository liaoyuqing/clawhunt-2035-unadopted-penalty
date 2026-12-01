"""pytest 共享配置：把 src 与 tests 加进导入路径。"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for extra in (ROOT / "src", ROOT / "tests"):
    entry = str(extra)
    if entry not in sys.path:
        sys.path.insert(0, entry)
"""pytest 共享 fixture / path 注入 — 让 tests 能 import scripts/mindmap_gen.py。"""
import sys
from pathlib import Path

# scripts 目录加入 sys.path，使 `import mindmap_gen` 可用
_SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
if str(_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS))

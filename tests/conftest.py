# -*- coding: utf-8 -*-
"""pytest 夹具/路径初始化：保证从仓库根运行 `pytest tests` 时可导入框架模块。"""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

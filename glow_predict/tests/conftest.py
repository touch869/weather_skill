"""pytest 共享 fixtures。"""

import sys
from pathlib import Path
import pytest

# 将工程根目录加入 sys.path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


@pytest.fixture
def project_root():
    return PROJECT_ROOT


@pytest.fixture
def config():
    from config import Config
    return Config(PROJECT_ROOT / "config.yaml")

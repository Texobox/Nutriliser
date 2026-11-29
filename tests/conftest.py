from pathlib import Path

import pytest

from nutriliser.pipeline import load_workspace

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def ws():
    return load_workspace(ROOT / "examples", ROOT / "examples" / "packs" / "demo")

import os
from pathlib import Path

import pytest

CAP_READY = (Path(__file__).resolve().parent.parent / "cap" / "node_modules" / ".bin" / "cds-serve").exists()


def pytest_collection_modifyitems(config, items):
    if CAP_READY:
        return
    if os.environ.get("APA_REQUIRE_CAP"):
        raise pytest.UsageError("APA_REQUIRE_CAP is set but cap/node_modules is missing (run npm ci in cap/)")
    skip = pytest.mark.skip(reason="CAP service not installed (npm ci in cap/)")
    for item in items:
        if "cap" in item.keywords:
            item.add_marker(skip)


def pytest_configure(config):
    config.addinivalue_line("markers", "cap: needs the CAP service (cap/node_modules)")

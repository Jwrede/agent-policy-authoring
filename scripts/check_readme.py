"""Fail if the results block in README.md differs from `apa report`."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from apa.report import report  # noqa: E402

s = (Path(__file__).resolve().parent.parent / "README.md").read_text()
m = re.search(r"<!-- results:start -->\n(.*?)\n<!-- results:end -->", s, flags=re.S)
if not m or m.group(1) != report():
    print("README results block differs from `apa report`; run scripts/update_readme.py")
    sys.exit(1)
print("README results block matches")

"""Replace the block between the results markers in README.md with `apa report`."""
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))
from apa.report import report  # noqa: E402

p = Path(__file__).resolve().parent.parent / "README.md"
s = p.read_text()
s = re.sub(r"(<!-- results:start -->\n).*?(\n<!-- results:end -->)", lambda m: m.group(1) + report() + m.group(2), s, flags=re.S)
p.write_text(s)

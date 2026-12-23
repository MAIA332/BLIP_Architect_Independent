"""Package plugin-owned documentation in the portable release."""

import json
import sys
from pathlib import Path

root = Path(__file__).resolve().parent
path = root / "manifest.json"
manifest = json.loads(path.read_text(encoding="utf8"))
manual = (root / "docs/QUALIDADE-4.md").read_text(encoding="utf8")
if "--check" in sys.argv:
    if manifest.get("documentation") != manual:
        raise SystemExit("Execute python sync_guide.py")
else:
    manifest["documentation"] = manual
    path.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf8"
    )

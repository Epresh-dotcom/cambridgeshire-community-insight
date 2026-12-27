"""Bundle the portfolio into a single zip (code, docs, processed data and outputs; raw downloads excluded)."""
import shutil
import sys
import zipfile
from pathlib import Path

import config as C

NAME = "Cambridgeshire-Community-Insight-Portfolio"
EXCLUDE_DIRS = {"__pycache__", ".pytest_cache", "raw", "dist", "site", ".venv", ".git", ".pbi"}


def build(dest_dir=C.ROOT / "dist"):
    dest_dir.mkdir(exist_ok=True)
    out = dest_dir / f"{NAME}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(C.ROOT.rglob("*")):
            rel = path.relative_to(C.ROOT)
            if path.is_dir() or EXCLUDE_DIRS & set(rel.parts):
                continue
            zf.write(path, Path(NAME) / rel)
    return out


def main(copy_to=None):
    print("Packaging portfolio")
    out = build()
    print(f"  {out.name} ({out.stat().st_size / 1e6:.1f} MB)")
    if copy_to:
        target = Path(copy_to) / out.name
        shutil.copy2(out, target)
        print(f"  copied to {target}")
    return out


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)

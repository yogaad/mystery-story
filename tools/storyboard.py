"""Storyboard sheets without rendering video (see mha/sheet.py).
Run: python3 tools/storyboard.py <project_id> [out_dir]
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from mha import sheet  # noqa: E402

if __name__ == "__main__":
    pages, missing = sheet.build(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else os.path.join(ROOT, "projects", sys.argv[1], "storyboard"))
    print("\n".join(pages), "missing:", missing or "-")

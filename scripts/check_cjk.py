"""Check CJK characters in Git-visible files, text-based PDFs and Git commit metadata."""

import re
from pathlib import Path
import subprocess

from pypdf import PdfReader


ROOT = Path(__file__).resolve().parents[1]
CJK = re.compile(
    "[\u1100-\u11ff\u2e80-\u2fdf\u2ff0-\u31ff\u3200-\u33ff"
    "\u3400-\u4dbf\u4e00-\u9fff\ua960-\ua97f\uac00-\ud7ff"
    "\uf900-\ufaff\uff65-\uffdc"
    "\U00016fe0-\U00016fff\U0001aff0-\U0001b2ff"
    "\U00020000-\U0002fa1f\U00030000-\U0003347f]"
)


def _file_text(path):
    if path.suffix.lower() != ".pdf":
        return path.read_text(encoding="utf-8")
    pdf = PdfReader(path)
    return "\n".join(
        str(value)
        for value in (
            *(pdf.metadata or {}).values(),
            *(page.extract_text() for page in pdf.pages),
            *(ref.get_object().get("/A", {}).get("/URI", "")
              for page in pdf.pages for ref in page.get("/Annots", [])),
        )
    )


def _git_visible_paths():
    raw = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"], cwd=ROOT,
    )
    return sorted(set(raw.decode("utf-8").split("\0")) - {""})


def main():
    checked = 0
    count = 0
    for name in _git_visible_paths():
        path = ROOT / name
        if not path.is_file():
            continue
        matches = len(CJK.findall(name)) + len(CJK.findall(_file_text(path)))
        if matches:
            print(f"{name}: {matches} CJK characters")
        count += matches
        checked += 1
    history = subprocess.check_output(
        ["git", "log", "--all", "--format=%an%n%ae%n%cn%n%ce%n%B"], cwd=ROOT,
        encoding="utf-8",
    )
    history_count = len(CJK.findall(history))
    print(f"CJK characters: {count} across {checked} files, {history_count} in Git commit metadata")
    return int(count + history_count != 0)


if __name__ == "__main__":
    raise SystemExit(main())

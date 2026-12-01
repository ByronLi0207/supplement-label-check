from pathlib import Path
import subprocess
import sys


DEMO = Path(__file__).resolve().parents[1] / "examples" / "run_demo.py"


def run_demo(destination, *flags):
    return subprocess.run(
        [sys.executable, str(DEMO), "--output-dir", str(destination), *flags],
        capture_output=True, text=True,
    )


def test_demo_requires_permission_to_replace_any_existing_report(tmp_path):
    existing = tmp_path / "us-gaps.pdf"
    existing.write_bytes(b"keep this report")

    run = run_demo(tmp_path)

    assert run.returncode != 0
    assert "--overwrite" in run.stderr
    assert existing.read_bytes() == b"keep this report"
    assert list(tmp_path.iterdir()) == [existing]


def test_demo_can_explicitly_regenerate_existing_reports(tmp_path):
    assert run_demo(tmp_path).returncode == 0
    existing = tmp_path / "ca-complete.md"
    existing.write_text("previous report", encoding="utf-8")

    run = run_demo(tmp_path, "--overwrite")

    assert run.returncode == 0, run.stderr
    assert existing.read_text(encoding="utf-8").startswith("# Supplement label gap report")
    assert len(list(tmp_path.glob("*.md"))) == len(list(tmp_path.glob("*.pdf"))) == 4

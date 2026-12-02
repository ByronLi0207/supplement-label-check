from pathlib import Path
import shutil
import subprocess
import sys

from PIL import Image, PngImagePlugin
import pytest


SCANNER = Path(__file__).resolve().parents[1] / "scripts" / "check_cjk.py"


def git(repo, *args):
    return subprocess.run(
        ["git", "-C", str(repo), *args], check=True, capture_output=True, text=True,
    )


def commit(repo, message, *, author="Publication Fixture", email="noreply@example.com"):
    git(repo, "add", "-A")
    git(repo, "-c", f"user.name={author}", "-c", f"user.email={email}",
        "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-m", message)


def run_scan(repo):
    scanner = repo / "scripts" / SCANNER.name
    scanner.parent.mkdir()
    shutil.copyfile(SCANNER, scanner)
    return subprocess.run([sys.executable, str(scanner)], capture_output=True, text=True)


def test_scan_finds_cjk_in_content_removed_from_the_working_tree(tmp_path):
    git(tmp_path, "init", "-q")
    old_file = tmp_path / "old.txt"
    old_file.write_text(chr(0x4E00), encoding="utf-8")
    commit(tmp_path, "Add old fixture")
    old_file.unlink()
    commit(tmp_path, "Remove old fixture")

    run = run_scan(tmp_path)

    assert run.returncode == 1
    assert "History" in run.stdout and "old.txt" in run.stdout
    assert "1 CJK" in run.stdout


def test_scan_reports_historical_privacy_patterns_without_echoing_values(tmp_path):
    git(tmp_path, "init", "-q")
    old_file = tmp_path / "old.txt"
    local_path = "/" + "Users" + "/fixture/private.txt"
    fake_token = "ghp_" + "A" * 36
    old_file.write_text(f"{local_path}\n{fake_token}\n", encoding="utf-8")
    commit(tmp_path, "Add synthetic privacy fixture")
    old_file.unlink()
    commit(tmp_path, "Remove synthetic privacy fixture")

    run = run_scan(tmp_path)

    assert run.returncode == 1
    assert "History" in run.stdout and "old.txt" in run.stdout
    assert "2 privacy patterns" in run.stdout
    assert local_path not in run.stdout and fake_token not in run.stdout


def test_scan_explains_unsupported_binary_content(tmp_path):
    git(tmp_path, "init", "-q")
    (tmp_path / "unhandled.bin").write_bytes(b"\x00\xff")

    run = run_scan(tmp_path)

    assert run.returncode == 1
    assert "unhandled.bin" in run.stdout and "unsupported file content" in run.stdout.lower()
    assert "Traceback" not in run.stderr


def portfolio_cover(repo):
    path = repo / "docs" / "portfolio" / "cover.png"
    path.parent.mkdir(parents=True)
    return path


def test_publication_scan_accepts_portfolio_png_in_the_tree_index_and_history(tmp_path):
    git(tmp_path, "init", "-q")
    Image.new("RGB", (1600, 1200)).save(portfolio_cover(tmp_path))
    commit(tmp_path, "Add portfolio fixture")

    run = run_scan(tmp_path)

    assert run.returncode == 0, run.stdout + run.stderr


def test_publication_scan_reads_compressed_portfolio_png_text(tmp_path):
    git(tmp_path, "init", "-q")
    token = "ghp_" + "A" * 36
    metadata = PngImagePlugin.PngInfo()
    metadata.add_itxt("Description", f"{chr(0x4E00)} {token}", zip=True)
    Image.new("RGB", (1600, 1200)).save(portfolio_cover(tmp_path), pnginfo=metadata)

    run = run_scan(tmp_path)

    assert run.returncode == 1
    assert "Working tree docs/portfolio/cover.png: 1 CJK characters, 1 privacy patterns" in run.stdout
    assert token not in run.stdout


def test_publication_scan_rejects_trailing_bytes_after_portfolio_png(tmp_path):
    git(tmp_path, "init", "-q")
    cover = portfolio_cover(tmp_path)
    Image.new("RGB", (1600, 1200)).save(cover)
    with cover.open("ab") as stream:
        stream.write(b"trailing payload")

    run = run_scan(tmp_path)

    assert run.returncode == 1
    assert "docs/portfolio/cover.png: unsupported file content" in run.stdout


def test_publication_scan_rejects_png_outside_the_portfolio_cover_path(tmp_path):
    git(tmp_path, "init", "-q")
    Image.new("RGB", (1600, 1200)).save(tmp_path / "other.png")

    run = run_scan(tmp_path)

    assert run.returncode == 1
    assert "other.png: unsupported file content" in run.stdout


def test_scan_checks_index_blob_while_working_tree_is_clean(tmp_path):
    git(tmp_path, "init", "-q")
    token = "xoxb-" + "12345678-" + "A" * 28
    staging = tmp_path / "staging.txt"
    staging.write_text(token, encoding="utf-8")
    git(tmp_path, "add", "staging.txt")
    staging.write_text("Safe working copy.", encoding="utf-8")

    run = run_scan(tmp_path)

    assert run.returncode == 1
    assert "Index staging.txt:" in run.stdout and "1 privacy patterns" in run.stdout
    assert "Working tree staging.txt:" not in run.stdout
    assert token not in run.stdout


def test_publication_scan_allows_reserved_contact_examples(tmp_path):
    git(tmp_path, "init", "-q")
    contacts = tmp_path / "contacts.txt"
    contacts.write_text(
        "Email: reviewer@sample.example\n"
        "Email: noreply@example.com\n"
        "Mobile: (202) 555-0188\n"
        "Personal phone: +44 20 7946 0123\n"
        "Home address: {{ADDRESS}}\n",
        encoding="utf-8",
    )

    run = run_scan(tmp_path)

    assert run.returncode == 0, run.stdout + run.stderr


@pytest.mark.parametrize("local_part", ["fixture-user", "12345+fixture-user"])
def test_publication_scan_allows_github_noreply_in_commit_email_fields(tmp_path, local_part):
    git(tmp_path, "init", "-q")
    address = local_part + "@" + "users.noreply.github.com"
    commit(tmp_path, "Add publication fixture", email=address)

    run = run_scan(tmp_path)

    assert run.returncode == 0, run.stdout + run.stderr


def test_publication_scan_checks_github_noreply_outside_commit_email_fields(tmp_path):
    git(tmp_path, "init", "-q")
    address = "12345+fixture-user" + "@" + "users.noreply.github.com"
    (tmp_path / "notes.txt").write_text(f"Email: {address}\n", encoding="utf-8")
    commit(tmp_path, f"Add fixture from {address}", author=address, email=address)

    run = run_scan(tmp_path)

    assert run.returncode == 1
    assert "Working tree notes.txt: 0 CJK characters, 1 privacy patterns" in run.stdout
    assert "3 in commit metadata" in run.stdout
    assert address not in run.stdout


def test_publication_scan_rejects_lookalike_noreply_commit_email(tmp_path):
    git(tmp_path, "init", "-q")
    address = "12345+fixture-user" + "@" + "users.noreply.github.com.invalid-extra"
    commit(tmp_path, "Add publication fixture", email=address)

    run = run_scan(tmp_path)

    assert run.returncode == 1
    assert "2 in commit metadata" in run.stdout
    assert address not in run.stdout


def test_publication_scan_detects_contact_fields_and_additional_paths(tmp_path):
    git(tmp_path, "init", "-q")
    contacts = tmp_path / "notes.txt"
    private_email = "reviewer@" + "sample.private-contact.invalid-extra"
    private_phone = "(202) " + "555-" + "0200"
    private_address = "123 " + "Synthetic Road"
    local_path = "/" + "private/var/folders" + "/synthetic/file"
    contacts.write_text(
        f"Email: {private_email}\nPersonal phone: {private_phone}\n"
        f"Home address: {private_address}\nSaved at {local_path}\n",
        encoding="utf-8",
    )

    run = run_scan(tmp_path)

    assert run.returncode == 1
    assert "Working tree notes.txt:" in run.stdout and "4 privacy patterns" in run.stdout
    for value in (private_email, private_phone, private_address, local_path):
        assert value not in run.stdout

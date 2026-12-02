"""Check publication patterns in working files, index blobs, and reachable history."""

from dataclasses import dataclass
from io import BytesIO
import os
from pathlib import Path
import re
from struct import unpack_from
import subprocess

from PIL import Image
from pypdf import PdfReader
from pypdf.errors import PdfReadError


ROOT = Path(__file__).resolve().parents[1]
PORTFOLIO_COVER = "docs/portfolio/cover.png"
PNG_TEXT_CHUNKS = (b"tEXt", b"zTXt", b"iTXt")
PNG_END = b"\x00\x00\x00\x00IEND\xae\x42\x60\x82"
CJK = re.compile(
    "[\u1100-\u11ff\u2e80-\u2fdf\u2ff0-\u31ff\u3200-\u33ff"
    "\u3400-\u4dbf\u4e00-\u9fff\ua960-\ua97f\uac00-\ud7ff"
    "\uf900-\ufaff\uff65-\uffdc"
    "\U00016fe0-\U00016fff\U0001aff0-\U0001b2ff"
    "\U00020000-\U0002fa1f\U00030000-\U0003347f]"
)
PRIVACY = re.compile(
    r"(?i:(?:/Users/|/home/|/root/|/Volumes/|/(?:private/)?var/folders/|"
    r"\b[A-Za-z]:[\\/]+(?:Users|Documents and Settings)[\\/]+|"
    r"\\{2}[\w.-]+\\+Users\\+)[\w.-]+)"
    r"|\b(?:gh[pousr]_[A-Za-z0-9]{24,}|github_pat_[A-Za-z0-9_]{30,})\b"
    r"|\b(?:AKIA|ASIA)[A-Z0-9]{16}\b"
    r"|\bAIza[A-Za-z0-9_-]{35}\b"
    r"|\bxox[aboprs]-[0-9]{8,}-[A-Za-z0-9-]{16,}\b"
    r"|\bsk-(?:proj-|svcacct-)[A-Za-z0-9_-]{24,}\b"
    r"|-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----"
)
DOMAIN_LABEL = r"[A-Z0-9](?:[A-Z0-9-]*[A-Z0-9])?"
EMAIL = re.compile(
    rf"(?<![\w@])[A-Z0-9.!#$%&'*+/=?^_{{}}~-]+@(?P<domain>{DOMAIN_LABEL}(?:\.{DOMAIN_LABEL})+)"
    r"(?![A-Z0-9-])",
    re.IGNORECASE,
)
EXAMPLE_DOMAINS = ("example", "example.com", "example.net", "example.org", "invalid", "localhost", "test")
GITHUB_NOREPLY = re.compile(
    r"(?:[0-9]+\+)?[A-Z0-9]+(?:-[A-Z0-9]+)*@users\.noreply\.github\.com", re.IGNORECASE | re.ASCII,
)
PRIVATE_PHONE = re.compile(
    r"^[ \t]*(?:(?:personal|private|home)[ \t]+(?:phone|telephone|mobile|cell)|mobile|cell)"
    r"(?:[ \t]+(?:number|no\.?))?[ \t]*:[ \t]*(?P<number>\+?\(?[0-9][0-9 .()+-]{6,}[0-9])",
    re.IGNORECASE | re.MULTILINE,
)
PRIVATE_ADDRESS = re.compile(
    r"^[ \t]*(?:personal|private|home)[ \t]+(?:mailing[ \t]+)?address[ \t]*:[ \t]*[0-9]+[ \t]+\w+",
    re.IGNORECASE | re.MULTILINE,
)


def _reserved_email(domain):
    domain = domain.lower()
    return any(domain == allowed or domain.endswith("." + allowed) for allowed in EXAMPLE_DOMAINS)


def _reserved_phone(number):
    digits = re.sub(r"[^0-9]", "", number)
    if len(digits) == 11 and digits.startswith("1"):
        digits = digits[1:]
    return (
        re.fullmatch(r"[2-9][0-9]{2}55501[0-9]{2}", digits) is not None
        or re.fullmatch(r"(?:0|44)2079460[0-9]{3}", digits) is not None
    )


def _privacy_hits(text):
    return (
        len(PRIVACY.findall(text))
        + sum(not _reserved_email(match["domain"]) for match in EMAIL.finditer(text))
        + sum(not _reserved_phone(match["number"]) for match in PRIVATE_PHONE.finditer(text))
        + len(PRIVATE_ADDRESS.findall(text))
    )


def _file_text(contents, *, is_pdf):
    if not is_pdf:
        text = contents.decode("utf-8")
        if "\0" in text:
            raise ValueError("NUL in text")
        return text
    pdf = PdfReader(BytesIO(contents), strict=True)
    return "\n".join(
        str(value)
        for value in (
            *(pdf.metadata or {}).values(),
            *(page.extract_text() for page in pdf.pages),
            *(ref.get_object().get("/A", {}).get("/URI", "")
              for page in pdf.pages for ref in page.get("/Annots", [])),
        )
    )


def _cover_text(contents):
    with Image.open(BytesIO(contents), formats=("PNG",)) as image:
        if image.size != (1600, 1200):
            raise ValueError("Unexpected portfolio cover dimensions")
        image.verify()

    # Permit Chrome's image chunks and the PNG text formats that Pillow can scan.
    # Reject opaque chunks and anything after the end marker.
    offset = 8
    text_chunks = 0
    while offset < len(contents) - len(PNG_END):
        length, kind = unpack_from(">I4s", contents, offset)
        if kind in PNG_TEXT_CHUNKS:
            text_chunks += 1
        elif kind not in (b"IHDR", b"IDAT"):
            raise ValueError("Unsupported PNG chunk")
        offset += length + 12
    if contents[offset:] != PNG_END:
        raise ValueError("Invalid PNG end marker")

    with Image.open(BytesIO(contents), formats=("PNG",)) as image:
        image.load()
        if len(image.text) != text_chunks:
            raise ValueError("Unreadable or duplicate PNG text metadata")
        return "\n".join(
            field for key, value in image.text.items()
            for field in (key, value, getattr(value, "lang", ""), getattr(value, "tkey", ""))
        )


@dataclass
class Scan:
    origin: str
    files: int = 0
    cjk: int = 0
    privacy: int = 0
    unreadable: int = 0

    def check(self, name, contents, *, is_symlink=False):
        self.files += 1
        name_privacy = _privacy_hits(name)
        safe_name = "[redacted path]" if name_privacy else name
        try:
            if name == PORTFOLIO_COVER:
                if is_symlink:
                    raise ValueError("The portfolio cover must be an image file")
                text = _cover_text(contents)
            else:
                is_pdf = name.lower().endswith(".pdf") and not is_symlink
                text = _file_text(contents, is_pdf=is_pdf)
        except (ValueError, PdfReadError, OSError, SyntaxError, Image.DecompressionBombError):
            print(
                f"{self.origin} {safe_name}: unsupported file content. Expected UTF-8 text, a readable PDF, "
                "or the 1600 x 1200 portfolio cover PNG at its designated path."
            )
            self.unreadable += 1
            text = ""
        cjk = len(CJK.findall(name)) + len(CJK.findall(text))
        privacy = name_privacy + _privacy_hits(text)
        self.cjk += cjk
        self.privacy += privacy
        if cjk or privacy:
            print(f"{self.origin} {safe_name}: {cjk} CJK characters, {privacy} privacy patterns")


def _git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def _git_visible_paths():
    raw = _git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    return sorted(set(raw.decode("utf-8").split("\0")) - {""})


def _scan_working_tree():
    scan = Scan("Working tree")
    for name in _git_visible_paths():
        path = ROOT / name
        if path.is_symlink():
            scan.check(name, os.fsencode(os.readlink(path)), is_symlink=True)
        elif path.is_file():
            scan.check(name, path.read_bytes())
    return scan


def _scan_index():
    scan = Scan("Index")
    for entry in _git("ls-files", "--stage", "-z").decode("utf-8").split("\0"):
        if not entry:
            continue
        metadata, name = entry.split("\t", 1)
        mode, blob, _stage = metadata.split()
        if mode != "160000":
            scan.check(name, _git("cat-file", "blob", blob), is_symlink=mode == "120000")
    return scan


def _scan_history():
    scan = Scan("History")
    scanned = set()
    for commit in _git("rev-list", "--all").decode("ascii").splitlines():
        entries = _git("ls-tree", "-r", "-z", commit).decode("utf-8").split("\0")
        for entry in entries:
            if not entry:
                continue
            metadata, name = entry.split("\t", 1)
            mode, kind, blob = metadata.split()
            key = (name, blob, mode)
            if kind == "blob" and key not in scanned:
                scanned.add(key)
                scan.check(name, _git("cat-file", "blob", blob), is_symlink=mode == "120000")
    return scan


def _commit_metadata():
    raw = _git("log", "--all", "-z", "--format=%an%x00%ae%x00%cn%x00%ce%x00%B").decode("utf-8")
    # Git emits five NUL-delimited fields in this order for each commit.
    return "\n".join(
        field for index, field in enumerate(raw.split("\0"))
        if index % 5 not in (1, 3) or not GITHUB_NOREPLY.fullmatch(field)
    )


def main():
    working = _scan_working_tree()
    index = _scan_index()
    history = _scan_history()
    metadata = _commit_metadata()
    metadata_cjk = len(CJK.findall(metadata))
    metadata_privacy = _privacy_hits(metadata)
    unreadable = working.unreadable + index.unreadable + history.unreadable
    print(
        f"CJK characters: {working.cjk} across {working.files} working files, {index.cjk} across {index.files} index blobs, "
        f"{history.cjk} across {history.files} reachable file versions, {metadata_cjk} in commit metadata"
    )
    print(
        f"Privacy patterns: {working.privacy} in working files, {index.privacy} in index blobs, "
        f"{history.privacy} in reachable file versions, "
        f"{metadata_privacy} in commit metadata. Unsupported file versions: {unreadable}."
    )
    matches = sum(scan.cjk + scan.privacy for scan in (working, index, history))
    return int(bool(matches or metadata_cjk or metadata_privacy or unreadable))


if __name__ == "__main__":
    raise SystemExit(main())

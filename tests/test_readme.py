from pathlib import Path


def test_readme_installs_from_github_in_a_virtual_environment():
    readme = Path(__file__).resolve().parents[1] / "README.md"
    install = readme.read_text(encoding="utf-8").split("## Install\n", 1)[1].split("\n## ", 1)[0]

    assert (
        "```sh\n"
        "python3 -m venv .venv\n"
        "source .venv/bin/activate\n"
        "pip install git+https://github.com/"
    ) in install

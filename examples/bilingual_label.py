"""Write a fictional Canadian transcript with bilingual headings."""

import argparse
from pathlib import Path


def transcript(precolon_space: str = "\u202f") -> str:
    return (
        "Front panel / Panneau avant:\n"
        "Demonstration Vitamin C\n"
        "60 capsules\n"
        "Panneau arri\u00e8re | Back panel:\n"
        f"Ingr\u00e9dients m\u00e9dicinaux / Medicinal ingredients{precolon_space}:\n"
        "Vitamin C\n"
        "100 mg per capsule\n"
        "Left panel / Panneau gauche:\n"
        f"Directions | Mode d'emploi{precolon_space}:\n"
        "Use 1\n"
        "capsule daily.\n"
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="path for the new UTF-8 transcript")
    path = parser.parse_args().output
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as output:
            output.write(transcript().encode("utf-8"))
    except OSError as error:
        parser.exit(2, f"Error: {error}\n")


if __name__ == "__main__":
    main()

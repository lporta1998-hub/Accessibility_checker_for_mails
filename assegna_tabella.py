import re
from pathlib import Path

ROLE = "presentation"
BASE_DIR = Path(__file__).resolve().parent
TABLE_TAG = re.compile(r"<table\b([^>]*)>", re.IGNORECASE)
HAS_ROLE = re.compile(r"(?<![\w:-])role\s*=", re.IGNORECASE)


def process(path: Path) -> str:
    with path.open("r", encoding="utf-8", newline="") as f:
        content = f.read()

    stats = {"aggiornate": 0, "già presenti": 0}

    def replace(match):
        attrs = match.group(1)
        if HAS_ROLE.search(attrs):
            stats["già presenti"] += 1
            return match.group(0)
        stats["aggiornate"] += 1
        return f'<table role="{ROLE}"{attrs}>'

    new_content = TABLE_TAG.sub(replace, content)

    total = stats["aggiornate"] + stats["già presenti"]
    if total == 0:
        return "nessun <table>"

    if stats["aggiornate"]:
        with path.open("w", encoding="utf-8", newline="") as f:
            f.write(new_content)
        return "aggiornato"

    return "role già presente"

def main():
    files = sorted(
        p for p in BASE_DIR.iterdir()
        if p.is_file() and p.suffix.lower() in (".html", ".htm")
    )

    counts = {}
    for path in files:
        try:
            result = process(path)
        except UnicodeDecodeError:
            result = "errore encoding (non UTF-8)"
        counts[result] = counts.get(result, 0) + 1
        print(f"{path.name}: {result}")

    print(f"\nFile trovati: {len(files)}")
    for k, v in counts.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
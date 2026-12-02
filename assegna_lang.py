import re
from pathlib import Path

LANG = "it"
BASE_DIR = Path(__file__).resolve().parent
HTML_TAG = re.compile(r"<html\b([^>]*)>", re.IGNORECASE)
HAS_LANG = re.compile(r"(?<![\w:-])lang\s*=", re.IGNORECASE)


def process(path: Path) -> str:
    with path.open("r", encoding="utf-8", newline="") as f:
        content = f.read()

    match = HTML_TAG.search(content)
    if not match:
        return "nessun <html>"

    attrs = match.group(1)
    if HAS_LANG.search(attrs):
        return "lang già presente"

    new_tag = f'<html lang="{LANG}"{attrs}>'
    content = content[:match.start()] + new_tag + content[match.end():]

    with path.open("w", encoding="utf-8", newline="") as f:
        f.write(content)
    return "aggiornato"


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
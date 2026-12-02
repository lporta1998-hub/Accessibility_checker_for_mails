import re
from pathlib import Path

TITLE = "<title>TITOLO</title>"
BASE_DIR = Path(__file__).resolve().parent
STYLE_TAG = re.compile(r"<style\b", re.IGNORECASE)
HAS_TITLE = re.compile(r"<title\b", re.IGNORECASE)
EMPTY_TITLE = re.compile(r"<title\b[^>]*>\s*</title\s*>", re.IGNORECASE)


def process(path: Path) -> str:
    with path.open("r", encoding="utf-8", newline="") as f:
        content = f.read()

    empty = EMPTY_TITLE.search(content)
    if empty:
        content = content[:empty.start()] + TITLE + content[empty.end():]
        with path.open("w", encoding="utf-8", newline="") as f:
            f.write(content)
        return "title vuoto aggiornato"

    if HAS_TITLE.search(content):
        return "title già presente"

    match = STYLE_TAG.search(content)
    if not match:
        return "nessun <style>"

    content = content[:match.start()] + TITLE + content[match.start():]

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
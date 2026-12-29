"""Verification for Steps 3-4: load every source in the manifest and show the result."""
import argparse

from app.ingestion.loaders import load_manifest, load_source
from app.logging_config import setup_logging


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", help="file name to inspect in detail")
    parser.add_argument("--headings", action="store_true",
                        help="list every section path with its length (no text)")
    parser.add_argument("--grep", help="only preview sections whose heading contains this text")
    parser.add_argument("--limit", type=int, default=5, help="how many sections to preview")
    args = parser.parse_args()
    setup_logging()

    detail = None
    print(f"{'file':<48} {'sections':>8} {'chars':>8} {'avg':>6} {'max':>6}")
    for entry in load_manifest():
        try:
            sections = load_source(entry)
        except (FileNotFoundError, ValueError) as exc:
            print(f"{entry.file_name:<48} SKIPPED: {exc}")
            continue
        lengths = [len(s.text) for s in sections]
        total = sum(lengths)
        print(f"{entry.file_name:<48} {len(sections):>8} {total:>8} "
              f"{total // max(len(lengths), 1):>6} {max(lengths, default=0):>6}")
        if entry.file_name == args.file:
            detail = sections

    if detail is None:
        return
    shown = 0
    for i, s in enumerate(detail):
        heading = s.metadata.section or "(no heading)"
        if args.headings:
            print(f"[{i:>3}] {len(s.text):>5}  {heading}")
            continue
        if args.grep and args.grep.lower() not in heading.lower():
            continue
        print(f"\n--- [{i}] page={s.metadata.page} section={heading}")
        print(s.text[:600])
        shown += 1
        if shown >= args.limit:
            break


if __name__ == "__main__":
    main()
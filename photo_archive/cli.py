import argparse
import sys
from pathlib import Path

from .core import find_pairs, process_pair


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="OCR paired JPG photos and rename them using accession metadata."
    )
    parser.add_argument("-i", "--input", required=True, type=Path,
                        help="Directory to scan recursively")
    parser.add_argument("-n", "--dry-run", action="store_true",
                        help="Report planned renames without changing files")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        pairs, unmatched_backs = find_pairs(args.input)
    except (NotADirectoryError, PermissionError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if unmatched_backs:
        for path in unmatched_backs:
            print(f"SKIPPED unmatched back: {path}")

    if not pairs:
        print("No front/_001 JPG pairs found.")
        return 0

    succeeded = 0
    for pair in pairs:
        try:
            result = process_pair(pair, dry_run=args.dry_run)
        except Exception as exc:
            print(f"SKIPPED {pair.front} + {pair.back}: OCR unavailable: {exc}",
                  file=sys.stderr)
            return 1

        if result.renamed:
            suffix = " (dry run)" if args.dry_run else ""
            print(
                f"RENAMED{suffix}: {pair.front.name} -> "
                f"{result.term}_{result.number}_a.jpg"
            )
            print(
                f"RENAMED{suffix}: {pair.back.name} -> "
                f"{result.term}_{result.number}_b.jpg"
            )
            if result.text_path is not None:
                text_suffix = " (would be created)" if args.dry_run else ""
                print(f"TEXT FILE{text_suffix}: {result.text_path}")
            if result.front_dates:
                print(f"DATES front: {', '.join(result.front_dates)}")
            if result.back_dates:
                print(f"DATES back: {', '.join(result.back_dates)}")
            succeeded += 1
        else:
            print(
                f"SKIPPED {pair.front.name} + {pair.back.name}: {result.reason}",
                file=sys.stderr,
            )

    print(f"{succeeded} pair(s) {'would be' if args.dry_run else ''}renamed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

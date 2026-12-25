import re
from dataclasses import dataclass
from pathlib import Path

import cmudict
from PIL import Image
import pytesseract


IMAGE_SUFFIXES = {".jpg", ".jpeg"}
PAIR_SUFFIX = "_001"
ENGLISH_WORDS = frozenset(word.lower() for word in cmudict.words())
DATE_RE = re.compile(
    r"(?<!\d)"
    r"(?:"
    r"\d{1,4}[/-]\d{1,2}[/-]\d{1,4}"
    r"|(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|"
    r"Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|Nov(?:ember)?|"
    r"Dec(?:ember)?)\s+\d{1,2},?\s+\d{2,4}"
    r"|"
    r"\d{1,2}\s+(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|"
    r"Jun(?:e)?|Jul(?:y)?|Aug(?:ust)?|Sep(?:tember)?|Oct(?:ober)?|"
    r"Nov(?:ember)?|Dec(?:ember)?)\s+\d{2,4}"
    r")"
    r"(?!\d)",
    re.IGNORECASE,
)
ACCESSION_RE = re.compile(
    r"(?<![A-Za-z0-9])([A-Za-z][A-Za-z0-9]*(?:[ _-]+[A-Za-z][A-Za-z0-9]*)*)"
    r"\s+([0-9OQILSBM)]{5})(?![A-Za-z0-9])"
)
JOINED_ACCESSION_RE = re.compile(
    r"(?<![A-Za-z0-9])([A-Za-z]+)([0-9OQILSBM)]{5})(?![A-Za-z0-9])"
)


@dataclass(frozen=True)
class Pair:
    front: Path
    back: Path


@dataclass(frozen=True)
class Result:
    pair: Pair
    term: str | None = None
    number: str | None = None
    reason: str | None = None
    front_text: tuple[str, ...] = ()
    back_text: tuple[str, ...] = ()
    accession_candidates: tuple[tuple[str, str], ...] = ()
    accession_ocr: tuple[str, ...] = ()
    front_dates: tuple[str, ...] = ()
    back_dates: tuple[str, ...] = ()
    text_path: Path | None = None

    @property
    def renamed(self) -> bool:
        return self.term is not None and self.reason is None


def find_pairs(directory: Path) -> tuple[list[Pair], list[Path]]:
    """Find front/_001 back pairs recursively and report unmatched _001 backs."""
    if not directory.is_dir():
        raise NotADirectoryError(f"Input directory does not exist: {directory}")

    images = sorted(
        (
            path
            for path in directory.rglob("*")
            if path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES
        ),
        key=str,
    )
    fronts_by_name: dict[tuple[Path, str], list[Path]] = {}
    for path in images:
        if not path.stem.upper().endswith(PAIR_SUFFIX):
            key = (path.parent, path.stem.casefold())
            fronts_by_name.setdefault(key, []).append(path)

    pairs: list[Pair] = []
    unmatched_backs: list[Path] = []
    for back in images:
        if not back.stem.upper().endswith(PAIR_SUFFIX):
            continue
        front_stem = back.stem[:-len(PAIR_SUFFIX)]
        candidates = fronts_by_name.get((back.parent, front_stem.casefold()), [])
        if len(candidates) == 1:
            pairs.append(Pair(front=candidates[0], back=back))
        else:
            unmatched_backs.append(back)
    return pairs, unmatched_backs


def ocr_image(path: Path) -> list[str]:
    with Image.open(path) as image:
        text = pytesseract.image_to_string(image, lang="eng", config="--psm 11")
    return list(dict.fromkeys(line.strip() for line in text.splitlines() if line.strip()))


def ocr_accession(path: Path) -> list[str]:
    with Image.open(path) as source:
        image = source.convert("L")
        bounds = image.point(lambda pixel: 255 if pixel < 120 else 0).getbbox()
        if bounds is None:
            return []

        left, top, right, bottom = bounds
        padding = max(20, int(max(right - left, bottom - top) * 0.05))
        crop = image.crop((
            max(0, left - padding),
            max(0, top - padding),
            min(image.width, right + padding),
            min(image.height, bottom + padding),
        ))
        crop = crop.resize((crop.width * 3, crop.height * 3))

    lines: list[str] = []
    for psm in (7, 8, 13):
        text = pytesseract.image_to_string(
            crop,
            lang="eng",
            config=(
                f"--psm {psm} "
                "-c tessedit_char_whitelist=ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
            ),
        )
        lines.extend(line.strip() for line in text.splitlines() if line.strip())
    return list(dict.fromkeys(lines))


def accession_matches(line: str) -> list[re.Match[str]]:
    return [
        *ACCESSION_RE.finditer(line),
        *JOINED_ACCESSION_RE.finditer(line),
    ]


def normalize_number(value: str) -> str:
    return value.translate(str.maketrans({
        "O": "0",
        "Q": "0",
        "I": "1",
        "L": "1",
        "S": "5",
        "B": "8",
        "M": "1",
        ")": "1",
    }))


def find_accessions(lines: list[str]) -> set[tuple[str, str]]:
    matches: set[tuple[str, str]] = set()
    for line in lines:
        clean = re.sub(r"\s+", " ", line).strip()
        for match in accession_matches(clean):
            term = re.sub(r"[ _-]+", " ", match.group(1)).strip().upper()
            term = term.translate(str.maketrans({
                "0": "O",
                "1": "I",
                "5": "S",
                "8": "B",
                "9": "O",
            }))
            number = normalize_number(match.group(2))
            if int(number) >= 10001:
                matches.add((term, number))
    return matches


def remove_accession_text(lines: list[str]) -> list[str]:
    remaining: list[str] = []
    for line in lines:
        clean_line = line
        for match in reversed(accession_matches(line)):
            if int(normalize_number(match.group(2))) >= 10001:
                clean_line = (
                    clean_line[:match.start()] + clean_line[match.end():]
                )
        clean_line = re.sub(r"\s+", " ", clean_line).strip(" \t,;:-")
        if clean_line and clean_line not in remaining:
            remaining.append(clean_line)
    return remaining


def contains_english_word(line: str) -> bool:
    words = re.findall(r"[A-Za-z]+", line)
    return any(word.lower() in ENGLISH_WORDS for word in words)


def filter_meaningful_text(lines: list[str]) -> list[str]:
    return [
        line
        for line in remove_accession_text(lines)
        if DATE_RE.search(line) or contains_english_word(line)
    ]


def format_non_accession_text(
    front_lines: list[str],
    back_lines: list[str],
) -> str | None:
    sections = []
    for label, lines in (
        ("Front", filter_meaningful_text(front_lines)),
        ("Back", filter_meaningful_text(back_lines)),
    ):
        if lines:
            sections.append(f"{label}:\n" + "\n".join(lines))
    content = "\n\n".join(sections)
    return content + "\n" if content else None


def extract_accession(lines: list[str]) -> tuple[str, str] | None:
    matches = find_accessions(lines)
    if len(matches) == 1:
        return next(iter(matches))
    return None


def find_dates(lines: list[str]) -> tuple[str, ...]:
    dates: set[str] = set()
    for line in lines:
        dates.update(match.group(0).strip() for match in DATE_RE.finditer(line))
    return tuple(sorted(dates))


def format_ocr_details(
    front_lines: list[str],
    back_lines: list[str],
    candidates: set[tuple[str, str]],
    accession_ocr: list[str] | None = None,
) -> str:
    candidate_text = (
        ", ".join(f"{term} {number}" for term, number in sorted(candidates))
        if candidates
        else "none"
    )
    def line_count(lines: list[str]) -> str:
        count = len(lines)
        return f"{count} line" if count == 1 else f"{count} lines"

    def preview(lines: list[str]) -> str:
        if not lines:
            return "(no text)"
        shown = " | ".join(lines[:12])
        if len(lines) > 12:
            shown += f" | ... ({len(lines) - 12} more lines)"
        return shown

    front_text = preview(front_lines)
    back_text = preview(back_lines)
    details = (
        f"No unambiguous accession term and number found; "
        f"candidates: {candidate_text}. "
        f"Front OCR ({line_count(front_lines)}): {front_text}. "
        f"Back OCR ({line_count(back_lines)}): {back_text}"
    )
    if accession_ocr:
        details += f". Label-focused OCR: {' | '.join(accession_ocr)}"
    return details


def unique_destination(directory: Path, desired_name: str) -> Path:
    destination = directory / desired_name
    return destination if not destination.exists() else destination


def process_pair(pair: Pair, dry_run: bool = False) -> Result:
    try:
        front_lines = ocr_image(pair.front)
        back_lines = ocr_image(pair.back)
        accession_ocr = ocr_accession(pair.back)
    except pytesseract.TesseractNotFoundError:
        raise
    except Exception as exc:
        return Result(pair=pair, reason=f"OCR failed: {exc}")

    focused_candidates = find_accessions(accession_ocr)
    accession_lines = accession_ocr if focused_candidates else back_lines
    candidates = find_accessions(accession_lines)
    accession = extract_accession(accession_lines)
    if accession is None:
        return Result(
            pair=pair,
            reason=format_ocr_details(
                front_lines, back_lines, candidates, accession_ocr
            ),
            front_text=tuple(front_lines),
            back_text=tuple(back_lines),
            accession_candidates=tuple(sorted(candidates)),
            accession_ocr=tuple(accession_ocr),
            front_dates=find_dates(front_lines),
            back_dates=find_dates(back_lines),
        )

    term, number = accession
    base = pair.front.parent
    front_name = f"{term}_{number}_a.jpg"
    back_name = f"{term}_{number}_b.jpg"
    text_name = f"{term} {number}.txt"
    text_content = format_non_accession_text(front_lines, back_lines)
    front_destination = unique_destination(base, front_name)
    back_destination = unique_destination(base, back_name)
    text_destination = unique_destination(base, text_name)

    existing_destination = next(
        (destination for destination in (
            front_destination,
            back_destination,
            *([text_destination] if text_content is not None else []),
        ) if destination.exists()),
        None,
    )
    if existing_destination:
        return Result(
            pair=pair,
            term=term,
            number=number,
            reason=f"Destination already exists: {existing_destination}",
            front_text=tuple(front_lines),
            back_text=tuple(back_lines),
            accession_candidates=tuple(sorted(candidates)),
            accession_ocr=tuple(accession_ocr),
            front_dates=find_dates(front_lines),
            back_dates=find_dates(back_lines),
        )

    if not dry_run:
        if text_content is not None:
            text_destination.write_text(text_content, encoding="utf-8")
        pair.front.rename(front_destination)
        pair.back.rename(back_destination)
    return Result(
        pair=pair,
        term=term,
        number=number,
        front_text=tuple(front_lines),
        back_text=tuple(back_lines),
        accession_candidates=tuple(sorted(candidates)),
        accession_ocr=tuple(accession_ocr),
        front_dates=find_dates(front_lines),
        back_dates=find_dates(back_lines),
        text_path=text_destination if text_content is not None else None,
    )

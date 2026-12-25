from pathlib import Path

from photo_archive.core import (
    Pair,
    extract_accession,
    find_pairs,
    find_dates,
    format_non_accession_text,
    format_ocr_details,
)


def test_extract_accession():
    assert extract_accession(["LAVEZZO 10005"]) == ("LAVEZZO", "10005")
    assert extract_accession(["MALAWI", "10800"]) is None


def test_extract_accession_normalizes_term_and_rejects_small_number():
    assert extract_accession(["lavezzo family 10005"]) == (
        "LAVEZZO FAMILY",
        "10005",
    )
    assert extract_accession(["LAVEZZO 10000"]) is None


def test_extract_accession_corrects_common_term_ocr_errors():
    assert extract_accession(["LAVEZZ9 10003"]) == ("LAVEZZO", "10003")


def test_extract_accession_handles_joined_text_and_ocr_digit_confusions():
    assert extract_accession(["LAVEZZO10002"]) == ("LAVEZZO", "10002")
    assert extract_accession(["LAVEZZO 1000)"]) == ("LAVEZZO", "10001")
    assert extract_accession(["LAVEZZO710002"]) is None


def test_format_ocr_details_reports_candidates_and_both_sides():
    details = format_ocr_details(
        ["A damaged front"],
        ["LAVEZZO 10005", "MALAWI 10800"],
        {("LAVEZZO", "10005"), ("MALAWI", "10800")},
    )

    assert "candidates: LAVEZZO 10005, MALAWI 10800" in details
    assert "Front OCR (1 line): A damaged front" in details
    assert "Back OCR (2 lines): LAVEZZO 10005 | MALAWI 10800" in details


def test_find_dates_without_affecting_accession_text():
    assert find_dates(["Photo taken 2026-12-20", "December 20, 2026"]) == (
        "2026-12-20",
        "December 20, 2026",
    )


def test_format_non_accession_text_removes_accession_but_keeps_other_text():
    assert format_non_accession_text(
        ["Taken 2026-12-20", "LAVEZZO 10005"],
        ["LAVEZZO 10005 - family reunion"],
    ) == (
        "Front:\nTaken 2026-12-20\n\n"
        "Back:\nfamily reunion\n"
    )


def test_format_non_accession_text_filters_noise_and_omits_empty_file():
    assert format_non_accession_text(
        ["LAVEZZO 10005", "xqzv 1234", "2026-12-20"],
        ["??? 67890"],
    ) == "Front:\n2026-12-20\n"
    assert format_non_accession_text(
        ["LAVEZZO 10005", "xqzv 1234"],
        ["??? 67890"],
    ) is None


def test_process_pair_creates_companion_text_file(tmp_path: Path, monkeypatch):
    import photo_archive.core as core

    front = tmp_path / "front.jpg"
    back = tmp_path / "back.jpg"
    front.touch()
    back.touch()
    monkeypatch.setattr(
        core,
        "ocr_image",
        lambda path: (
            ["Taken 2026-12-20"]
            if path == front
            else ["AVEZZO 10005", "Family reunion"]
        ),
    )
    monkeypatch.setattr(core, "ocr_accession", lambda path: ["LAVEZZO10005"])

    result = core.process_pair(Pair(front=front, back=back))

    assert result.renamed
    assert (tmp_path / "LAVEZZO_10005_a.jpg").exists()
    assert (tmp_path / "LAVEZZO_10005_b.jpg").exists()
    assert (tmp_path / "LAVEZZO 10005.txt").read_text(encoding="utf-8") == (
        "Front:\nTaken 2026-12-20\n\nBack:\nFamily reunion\n"
    )


def test_processes_last_pair_and_moves_both_originals(tmp_path: Path, monkeypatch):
    import photo_archive.core as core

    pairs = []
    for index in range(2):
        stem = f"scan-{index}"
        front = tmp_path / f"{stem}.jpg"
        back = tmp_path / f"{stem}_001.jpg"
        front.touch()
        back.touch()
        pairs.append(Pair(front=front, back=back))

    accession_by_back = {
        pair.back: f"LAVEZZO 1000{index + 5}"
        for index, pair in enumerate(pairs)
    }
    monkeypatch.setattr(core, "ocr_image", lambda path: [])
    monkeypatch.setattr(
        core,
        "ocr_accession",
        lambda path: [accession_by_back[path]],
    )

    results = [core.process_pair(pair) for pair in pairs]

    assert all(result.renamed for result in results)
    assert all(not pair.front.exists() and not pair.back.exists() for pair in pairs)
    assert (tmp_path / "LAVEZZO_10005_a.jpg").exists()
    assert (tmp_path / "LAVEZZO_10005_b.jpg").exists()
    assert (tmp_path / "LAVEZZO_10006_a.jpg").exists()
    assert (tmp_path / "LAVEZZO_10006_b.jpg").exists()


def test_process_pair_does_not_create_empty_text_file(tmp_path: Path, monkeypatch):
    import photo_archive.core as core

    front = tmp_path / "front.jpg"
    back = tmp_path / "back.jpg"
    front.touch()
    back.touch()
    monkeypatch.setattr(core, "ocr_image", lambda path: ["xqzv 1234", "???"])
    monkeypatch.setattr(core, "ocr_accession", lambda path: ["LAVEZZO10005"])

    result = core.process_pair(Pair(front=front, back=back))

    assert result.renamed
    assert result.text_path is None
    assert not (tmp_path / "LAVEZZO 10005.txt").exists()


def test_find_pairs_recursively(tmp_path: Path):
    front = tmp_path / "nested" / "PhotoArchive2026-12-20_154743.jpg"
    back = tmp_path / "nested" / "PhotoArchive2026-12-20_154743_001.jpg"
    front.parent.mkdir()
    front.touch()
    back.touch()

    pairs, unmatched = find_pairs(tmp_path)

    assert len(pairs) == 1
    assert pairs[0].front == front
    assert pairs[0].back == back
    assert unmatched == []


def test_finds_back_first_pair_with_numeric_final_stem(tmp_path: Path):
    front = tmp_path / "PhotoArchive2026-12-20_1547582.jpg"
    back = tmp_path / "PhotoArchive2026-12-20_1547582_001.jpg"
    front.touch()
    back.touch()

    pairs, unmatched = find_pairs(tmp_path)

    assert pairs == [Pair(front=front, back=back)]
    assert unmatched == []

"""F-83: which words of Tesseract's table are redacted."""
import pytest

from screenshot import sensitive


def tsv(*lines, gap=8):
    """A word table as Tesseract writes it: 10 px per character, 20 px high, `gap` between words."""
    rows = ["1\t1\t0\t0\t0\t0\t0\t0\t900\t900\t-1\t"]  # level 1: the page, no word
    for n, line in enumerate(lines, 1):
        left = 0
        for k, word in enumerate(line.split(), 1):
            rows.append(f"5\t1\t1\t1\t{n}\t{k}\t{left}\t{n * 40}\t{len(word) * 10}\t20\t90\t{word}")
            left += len(word) * 10 + gap
    return "\n".join(rows)


@pytest.mark.parametrize("value", [
    "max.mustermann@example.com", "max .mustermann@example.com", "info@beispiel. de", "erika_muster-frau@mail.example.org",
    "info©beispiel.de", "DE89 3704 0044 0532 0130 00", "DE89370400440532013000", "GB29 NWBK 6016 1331 9268 19",
    "DE00 1234 5678 9012 3456 78",  # wrong checksum: proposed too
    "+49 40 123456-78", "040 / 1234567", "(0171) 2345678", "0049 89 9876543", "+49 (0)30 5556677"])
def test_a_value_is_covered_as_a_whole_and_the_words_around_it_are_not(value):
    line = f"Kontakt: {value} aktiv"
    [(left, top, right, bottom)] = sensitive.find(tsv(line))
    width = sum(len(w) * 10 for w in value.split()) + 8 * (len(value.split()) - 1)
    assert (left, top, right, bottom) == (88, 40, 88 + width, 60)  # after "Kontakt:" and a gap


@pytest.mark.parametrize("text", [
    "23.12.2026 14:05", "2026-12-23 08:15:30", "05.03.26 bis 07.03.26", "Rechnung 2026-00815", "1.234.567,89 EUR",
    "Version 1.12.2", "192.168.10.25", "Größe 1920 x 1080", "© 2026 Beispiel GmbH", "Kunde 100234"])
def test_dates_amounts_and_the_like_stay(text):
    assert sensitive.find(tsv(text)) == []


def test_several_lines_give_several_areas_and_a_column_gap_ends_a_value():
    assert len(sensitive.find(tsv("a@example.com", "nothing", "040 1234567"))) == 2
    assert sensitive.find(tsv("040 123 4567", gap=8)) and not sensitive.find(tsv("040 123 4567", gap=60))
    assert sensitive.find("") == []

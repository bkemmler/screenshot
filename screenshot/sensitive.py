"""F-83: find e-mail addresses, IBANs and phone numbers in Tesseract's word table.

Rather too much than too little: a false hit costs one click, a missed one gives data away. The
patterns therefore allow for what the recognition gets wrong (spaces, 0/O, 1/l), and an IBAN
counts without its checksum.
shortcut: each line is searched on its own, a value wrapped onto the next line is only found in
parts or not at all; join neighbouring lines if users report such cases.
"""
import re

DATE = r"(?:\d{1,2}[./-]\d{1,2}[./-](?:\d{4}|\d\d)|\d{4}[./-]\d{1,2}[./-]\d{1,2})(?!\d)"
PATTERNS = [
    # e-mail; the @ is sometimes read as © or ®, and "max.muster" as "max .muster"
    re.compile(r"(?:[\w+-]+(?: \.|\. ))*[^\s@©®]+ ?[@©®] ?[^\s@©®]+(?: ?\. ?|,)[A-Za-z]{2,}"),
    # IBAN: country, check digits, 11 to 30 more characters in any grouping, mostly digits
    re.compile(r"(?<![A-Za-z0-9])[A-Z]{2} ?[0-9OolISB]{2}(?=(?:[ A-Z]*[0-9]){8})(?: ?[A-Z0-9ol]){11,30}"),
    # phone: +49 ..., 0049 ..., 040 ..., (040) ...; at least 7 digits; no date
    re.compile(rf"(?<![\w.,:/-])(?!{DATE})(?:\+ ?\(?\d|\(\+?\d|0)(?:[ ()/.\u2013-]{{0,3}}\d){{6,17}}(?![\d:])"),
]


def words(tsv):
    """The recognised words by line: [[(text, left, top, right, bottom), ...], ...]."""
    lines = {}
    for row in tsv.splitlines():
        cells = row.split("\t")
        if len(cells) == 12 and cells[0] == "5" and cells[11].strip():
            left, top, width, height = map(int, cells[6:10])
            lines.setdefault(tuple(cells[1:5]), []).append((cells[11].strip(), left, top, left + width, top + height))
    return list(lines.values())


def find(tsv):
    """The areas (left, top, right, bottom) to redact, whole words, in pixels of the image read."""
    areas = []
    for line in words(tsv):
        text, spans = "", []
        for i, word in enumerate(line):
            if i:  # a wide gap is a column of a table: no value goes across it
                wide = word[1] - line[i - 1][3] > 2 * max(word[4] - word[2], line[i - 1][4] - line[i - 1][2])
                text += "\n" if wide else " "
            spans.append((len(text), len(text) + len(word[0]), word))
            text += word[0]
        for pattern in PATTERNS:
            for m in pattern.finditer(text):
                hit = [w for start, end, w in spans if start < m.end() and end > m.start()]
                areas.append((min(w[1] for w in hit), min(w[2] for w in hit),
                              max(w[3] for w in hit), max(w[4] for w in hit)))
    # an IBAN's digits can also look like a phone number: one area is enough
    return [a for i, a in enumerate(areas) if not any(
        b[0] <= a[0] and b[1] <= a[1] and b[2] >= a[2] and b[3] >= a[3] and (b != a or j < i)
        for j, b in enumerate(areas) if j != i)]

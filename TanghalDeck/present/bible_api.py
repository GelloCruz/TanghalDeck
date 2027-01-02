"""Online Bible versions: the user gives a version name and an API key.

"ESV" uses api.esv.org; any other name is looked up in API.Bible (rest.api.bible).
Chapters are fetched when asked for and kept in memory only; only the name and key are saved.
"""
import json, re, urllib.error, urllib.parse, urllib.request

USFM = ("GEN EXO LEV NUM DEU JOS JDG RUT 1SA 2SA 1KI 2KI 1CH 2CH EZR NEH EST JOB PSA PRO ECC SNG ISA JER LAM "
        "EZK DAN HOS JOL AMO OBA JON MIC NAM HAB ZEP HAG ZEC MAL MAT MRK LUK JHN ACT ROM 1CO 2CO GAL EPH PHP "
        "COL 1TH 2TH 1TI 2TI TIT PHM HEB JAS 1PE 2PE 1JN 2JN 3JN JUD REV").split()
ONE_CHAPTER = (30, 56, 62, 63, 64)


def _get(url, headers):
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=10) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            raise ValueError("The API key was rejected, or it has no access to this version.") from e
        raise ValueError(f"The Bible server returned error {e.code}.") from e
    except (OSError, ValueError) as e:
        raise ValueError("Could not reach the Bible server. Check your internet connection.") from e


def connect(name, key):
    """Check the name and key; return the entry to save."""
    if name.upper() == "ESV":
        _get("https://api.esv.org/v3/passage/text/?q=John+3:16", {"Authorization": f"Token {key}"})
        return {"key": key, "id": ""}
    found = _get("https://rest.api.bible/v1/bibles", {"api-key": key}).get("data", [])
    want = name.casefold()
    for b in found:
        if want in (str(b.get(f, "")).casefold() for f in ("abbreviation", "abbreviationLocal", "name", "id")):
            return {"key": key, "id": b["id"]}
    have = ", ".join(sorted({b.get("abbreviation", "") for b in found})[:40])
    raise ValueError(f"'{name}' is not available for this key.\n\nAvailable: {have or 'none'}")


def empty_books():
    return [[[] for _ in range(150)] for _ in range(66)]


def chapter(entry, book, ch, book_name):
    """Verses of one chapter (book and ch are 0-based); '' marks a missing number."""
    if entry["id"]:
        url = (f"https://rest.api.bible/v1/bibles/{entry['id']}/chapters/{USFM[book]}.{ch + 1}"
               "?content-type=text&include-verse-numbers=true&include-titles=false&include-notes=false")
        text = _get(url, {"api-key": entry["key"]})["data"]["content"]
    else:
        q = book_name if book in ONE_CHAPTER else f"{book_name} {ch + 1}"
        query = urllib.parse.urlencode({"q": q, "include-passage-references": "false",
            "include-footnotes": "false", "include-headings": "false", "include-short-copyright": "false"})
        text = "".join(_get(f"https://api.esv.org/v3/passage/text/?{query}",
                            {"Authorization": f"Token {entry['key']}"})["passages"])
    parts = re.split(r"\[(\d+)\]", text)
    verses = []
    for number, body in zip(parts[1::2], parts[2::2]):
        n = int(number)
        verses += [""] * (n - len(verses))
        verses[n - 1] = " ".join(body.split())
    return verses

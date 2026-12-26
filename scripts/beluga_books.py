"""Beluga's private library: the picture books kept in STATE/library on this Mac."""
import difflib
import json
import os
import re
import unicodedata

STATE = os.environ.get("BELUGA_STATE") or os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "memory")
LIBRARY = os.path.join(STATE, "library")
FILLER = {"the", "a", "an", "and", "book", "of", "with", "pip", "posy", "story"}


def books():
    try:
        with open(os.path.join(LIBRARY, "books.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def plain(s):
    s = unicodedata.normalize("NFKC", s or "").lower().replace("’", "'").replace("'s", "")
    return re.sub(r"[^a-z0-9\u3400-\u9fff]+", " ", s).strip()


def sounds(text):
    """The Chinese in it, one syllable each: '圣诞树' -> ['sheng', 'dan', 'shu']."""
    from Foundation import NSString
    out = []
    for c in re.findall(r"[\u3400-\u9fff]", text):
        latin = NSString.stringWithString_(c).stringByApplyingTransform_reverse_("Any-Latin; Latin-ASCII", False)
        out.append(re.sub(r"[^a-z]", "", str(latin or "").lower()))
    return out


def by_sound(title):
    """Speech recognition writes a title with other characters that sound alike (夏雪天 for 下雪天). (how alike, the book that sounds most like it), or
    (0, None) when none stands out."""
    one = lambda a, b: 1.0 if a == b else 0.5 * difflib.SequenceMatcher(None, a, b).ratio()           # the same syllable says far more than a similar one
    like = lambda a, b: sum(one(x, y) for x, y in zip(a, b)) / max(len(a), len(b))
    said, series = sounds(title), ["bo", "xi", "he", "pi", "pu"]
    for i in range(len(said) - 4):                                   # "Pip and Posy" itself says nothing about which one
        if like(said[i:i + 5], series) > 0.7:
            said = said[:i] + said[i + 5:]
            break
    if len(said) < 2:
        return 0, None
    scored = []
    for b in books():
        own = sounds(plain(b["title"]).replace("波西和皮普", ""))
        if len(own) < 2:
            continue
        best = max(like(said[i:i + len(own)], own) for i in range(max(1, len(said) - len(own) + 1)))
        scored.append((best, b))
    scored.sort(key=lambda x: -x[0])
    if not scored or scored[0][0] < 0.4 or (len(scored) > 1 and scored[0][0] - scored[1][0] < 0.1):
        return 0, None
    return scored[0]


def find(title):
    """The one book the words name, or None when nothing (or more than one book) fits."""
    want = plain(title)
    words = set(re.findall(r"[a-z0-9]+", want)) - FILLER
    chinese = "".join(re.findall(r"[\u3400-\u9fff]+", want)).replace("波西和皮普", "").replace("皮普和波西", "")
    scored = []
    for b in books():
        names = plain(b["title"]) + " " + plain(b["titleEn"])
        own = plain(b["title"]).replace("波西和皮普", "").strip()
        theirs = set(re.findall(r"[a-z0-9]+", names)) - FILLER
        score = 0.0
        if want and want in (plain(b["title"]), plain(b["titleEn"])):
            score = 3
        elif chinese and own and re.search(r"[\u3400-\u9fff]", own) and (own in chinese or chinese in own):
            score = 2
        elif words:
            score = len(words & theirs) / float(len(words))
        scored.append((score, b))
    scored.sort(key=lambda x: -x[0])
    if not scored or scored[0][0] < 0.5 or (len(scored) > 1 and scored[1][0] == scored[0][0]):
        alike, book = by_sound(title)
        return book if alike >= 0.6 else None
    return scored[0][1]


def perhaps(title):
    """For a title that fits nothing: the one that sounds a little like it, to decide about, not to open."""
    book = by_sound(title)[1]
    return book["title"] if book else ""


def titles():
    return ["%s (%s)" % (b["titleEn"], b["title"]) if b["titleEn"] != b["title"] else b["title"] for b in books()]

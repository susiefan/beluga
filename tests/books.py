"""Finding a book by what speech recognition makes of its title. Uses the books on this Mac, if there are any; nothing opens or plays.

  <Beluga's python> tests/books.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("BELUGA_STATE", os.path.expanduser("~/Library/Application Support/Beluga"))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
import beluga_books as L  # noqa: E402

MADE_UP = [{"id": str(i), "title": zh, "titleEn": en, "pages": []} for i, (zh, en) in enumerate((
    ("波西和皮普：新朋友", "Pip and Posy: The New Friend"), ("波西和皮普：小蜗牛", "Pip and Posy: The Little Snail"), ("波西和皮普：下雪天", "Pip and Posy: The Snowy Day"),
    ("波西和皮普：大怪兽", "Pip and Posy: The Scary Monster"), ("波西和皮普：最心爱的玩具", "Pip and Posy: The Favourite Toy"), ("波西和皮普：尿裤子", "Pip and Posy: The Little Puddle"),
    ("波西和皮普：滑板车", "Pip and Posy: The Super Scooter"), ("波西和皮普：圣诞树", "Pip and Posy: The Christmas Tree"), ("波西和皮普：生日快乐！", "Pip and Posy: Happy Birthday"),
    ("波西和皮普：大搜索", "Pip and Posy: The Big Search"), ("ABCs of Economics", "ABCs of Economics")))]
L.books = lambda: MADE_UP
CASES = [("圣诞树", "圣诞树"), ("下雨天", "下雪天"), ("薄熙和皮谱 圣诞树", "圣诞树"), ("波西和皮普 生日快乐", "生日快乐"), ("升日快乐", "生日快乐"), ("小窝牛", "小蜗牛"),
         ("夏雪天", "下雪天"), ("大怪手", "大怪兽"), ("华板车", "滑板车"), ("尿库子", "尿裤子"), ("最新爱的玩具", "最心爱的玩具"), ("大搜所", "大搜索"), ("新朋有", "新朋友"), ("The Snowy Day", "下雪天"),
         ("abcs of economics", "ABCs"), ("波西和皮普", None), ("薄熙和皮谱", None), ("三只小猪", None), ("恐龙", None), ("小兔子", None), ("现在数", None), ("随便一本", None)]
bad = 0
for said, want in CASES:
    got = L.find(said)
    ok = (got is None) if want is None else bool(got) and want in got["title"]
    bad += not ok
    print("PASS" if ok else "FAIL", said, "->", got and got["title"], flush=True)
for said, want in (("现在数", "圣诞树"), ("波西和皮肤 现在数", "圣诞树"), ("恐龙", ""), ("The Moon", "")):
    ok = L.perhaps(said).endswith(want) and bool(L.perhaps(said)) == bool(want)
    bad += not ok
    CASES.append(said)
    print("PASS" if ok else "FAIL", "perhaps", said, "->", L.perhaps(said))
print("%d of %d right" % (len(CASES) - bad, len(CASES)))
sys.exit(bool(bad))

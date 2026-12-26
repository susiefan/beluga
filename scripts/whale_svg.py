"""The whale as one SVG file, taken from the panel's own drawing (app/index.html), so there is only ever one whale.

  python3 scripts/whale_svg.py beluga.svg            with its soft shadow, on a transparent background
  python3 scripts/whale_svg.py icon.svg --icon       on the rounded blue square of the app icon
"""
import os
import re
import sys

PAGE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "index.html")


def layers():
    """(definitions, [tail, body, eye]): the three drawings that lie on top of each other in the panel."""
    with open(PAGE, encoding="utf-8") as f:
        page = f.read()
    hero = page[page.index('<div class="whale-wrap">'):page.index('<section class="copy"')]
    parts = re.findall(r'<svg class="whale[^"]*" viewBox="0 0 150 122">(.*?)</svg>', hero, re.S)
    if len(parts) != 3:
        raise SystemExit("The whale in app/index.html has changed: expected its tail, body and eye.")
    defs = re.search(r"<defs>.*?</defs>", parts[1], re.S).group(0)
    return defs, [re.sub(r"<defs>.*?</defs>", "", p, flags=re.S).strip() for p in parts]


def svg(icon=False):
    defs, (tail, body, eye) = layers()
    whale = '<g id="tail">%s</g>\n<g id="body">%s</g>\n<g id="eye">%s</g>' % (tail, body, eye)
    if not icon:
        return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="-12 -20 174 174" width="1044" height="1044" role="img" aria-label="Beluga">\n<title>Beluga</title>\n'
                "%s\n%s\n</svg>\n" % (defs, whale))
    sea = ('<linearGradient id="sea" x1="0" y1="0" x2=".7" y2="1"><stop stop-color="#cfe9ff"/><stop offset=".5" stop-color="#8fb6fb"/><stop offset="1" stop-color="#8a83ee"/></linearGradient>')
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 1024" width="1024" height="1024" role="img" aria-label="Beluga">\n<title>Beluga</title>\n'
            '%s\n<rect x="100" y="100" width="824" height="824" rx="185" fill="url(#sea)"/>\n<g transform="translate(135 203) scale(4.95)">\n%s\n</g>\n</svg>\n'
            % (defs.replace("</defs>", sea + "</defs>"), whale))


if __name__ == "__main__":
    with open(sys.argv[1], "w", encoding="utf-8") as out:
        out.write(svg("--icon" in sys.argv))

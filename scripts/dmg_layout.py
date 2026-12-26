"""Writes the .DS_Store that tells Finder how to show the disk image: a small pale-blue window with Beluga on the left and Applications on the right.
Finder itself would have to be remote-controlled for this, with windows opening on the screen of whoever builds it; the format is small enough to write.

  python3 scripts/dmg_layout.py <folder> name=x,y [name=x,y ...]

The file is a "buddy" archive (blocks at power-of-two sizes) that holds one B-tree page with a few records, sorted by file name and then by kind.
"""
import os
import plistlib
import struct
import sys

WINDOW = (560, 380)


def records(places):
    window = plistlib.dumps({"ShowStatusBar": False, "ShowToolbar": False, "ShowTabView": False, "ShowPathbar": False, "ShowSidebar": False, "ContainerShowSidebar": False,
                             "WindowBounds": "{{240, 200}, {%d, %d}}" % WINDOW}, fmt=plistlib.FMT_BINARY)
    icons = plistlib.dumps({"viewOptionsVersion": 1, "backgroundType": 1, "backgroundColorRed": 0.90, "backgroundColorGreen": 0.95, "backgroundColorBlue": 1.0, "gridOffsetX": 0.0,
                            "gridOffsetY": 0.0, "gridSpacing": 100.0, "arrangeBy": "none", "showIconPreview": True, "showItemInfo": False, "labelOnBottom": True, "textSize": 13.0,
                            "iconSize": 112.0, "scrollPositionX": 0.0, "scrollPositionY": 0.0}, fmt=plistlib.FMT_BINARY)
    blob = lambda data: b"blob" + struct.pack(">I", len(data)) + data
    out = [(".", b"bwsp", blob(window)), (".", b"icvp", blob(icons)), (".", b"vSrn", b"long" + struct.pack(">I", 1))]
    out += [(name, b"Iloc", blob(struct.pack(">II", x, y) + b"\xff" * 6 + b"\x00\x00")) for name, (x, y) in places.items()]
    return sorted(out, key=lambda r: (r[0].lower(), r[1]))


def store(rows):
    page = struct.pack(">II", 0, len(rows))
    for name, kind, value in rows:
        page += struct.pack(">I", len(name.encode("utf-16-be")) // 2) + name.encode("utf-16-be") + kind + value
    if len(page) > 4096:
        raise ValueError("too much for one page")
    tree = struct.pack(">IIIII", 2, 0, len(rows), 1, 0x1000)              # its page is block 2, no levels, one page
    # Blocks start at these offsets (after the first 4 bytes); the low five bits of an address say how big it is, as a power of two.
    root_at, tree_at, page_at = 0x800, 0x20, 0x1000
    where = [root_at | 11, tree_at | 5, page_at | 12]
    root = struct.pack(">II", len(where), 0) + b"".join(struct.pack(">I", a) for a in where) + b"\x00\x00\x00\x00" * (256 - len(where))
    root += struct.pack(">I", 1) + b"\x04DSDB" + struct.pack(">I", 1)
    used = [(0, 32), (tree_at, 32), (root_at, 2048), (page_at, 4096)]
    free = {k: [] for k in range(32)}

    def split(at, power):                                                  # what isn't used is listed as free, in the biggest blocks that fit
        size = 1 << power
        if not any(a < at + size and at < a + n for a, n in used):
            free[power].append(at)
        elif power > 5 and (at, size) not in used:
            split(at, power - 1)
            split(at + size // 2, power - 1)
    split(0, 31)
    for k in range(32):
        root += struct.pack(">I", len(free[k])) + b"".join(struct.pack(">I", a) for a in free[k])
    body = bytearray(page_at + 4096)
    body[0:32] = b"Bud1" + struct.pack(">III", root_at, 2048, root_at) + bytes.fromhex("0000100c0000008700002000" + "00000000")
    for at, data in ((tree_at, tree), (root_at, root), (page_at, page)):
        body[at:at + len(data)] = data
    return struct.pack(">I", 1) + bytes(body)


def read(data):
    """The records of such a file, to check it."""
    body = data[4:]
    assert data[:4] == b"\x00\x00\x00\x01" and body[:4] == b"Bud1"
    root_at, size = struct.unpack(">II", body[4:12])
    root = body[root_at:root_at + size]
    count = struct.unpack(">I", root[:4])[0]
    where = [struct.unpack(">I", root[8 + 4 * i:12 + 4 * i])[0] for i in range(count)]
    toc = 8 + 1024
    assert struct.unpack(">I", root[toc:toc + 4])[0] == 1 and root[toc + 4:toc + 9] == b"\x04DSDB"
    tree = where[struct.unpack(">I", root[toc + 9:toc + 13])[0]]
    page_no = struct.unpack(">I", body[tree & ~31:(tree & ~31) + 4])[0]
    at = where[page_no] & ~31
    _, n = struct.unpack(">II", body[at:at + 8])
    at, out = at + 8, []
    for _ in range(n):
        chars = struct.unpack(">I", body[at:at + 4])[0]
        name = body[at + 4:at + 4 + 2 * chars].decode("utf-16-be")
        at += 4 + 2 * chars
        kind, form = body[at:at + 4], body[at + 4:at + 8]
        at += 8
        size = 4 if form == b"long" else struct.unpack(">I", body[at:at + 4])[0]
        at += 0 if form == b"long" else 4
        out.append((name, kind.decode(), body[at:at + size]))
        at += size
    return out


if __name__ == "__main__":
    folder, places = sys.argv[1], {}
    for one in sys.argv[2:]:
        name, _, at = one.rpartition("=")
        places[name] = tuple(int(v) for v in at.split(","))
    with open(os.path.join(folder, ".DS_Store"), "wb") as f:
        f.write(store(records(places)))

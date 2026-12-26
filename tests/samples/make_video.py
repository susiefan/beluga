"""A one-minute cartoon film for the QuickTime task: ten people, one scene each. The man in sunglasses is in two scenes:
small and at the edge at 0:18-0:24, and large and facing you at 0:42-0:48.   <Beluga's python> tests/samples/make_video.py OUT.mov"""
import sys

import AppKit as A
import av
import numpy as np

W, H, FPS = 960, 540, 12
SCENES = [  # sky, (x, y, size, skin, hair, shirt, extras)
    ((.7, .87, .98), (480, 250, 1.0, (.95, .78, .62), (.35, .2, .1), (.85, .25, .3), "long")),
    ((.98, .85, .7), (330, 240, 1.1, (.55, .37, .25), (.1, .08, .07), (.2, .55, .4), "beard")),
    ((.8, .92, .8), (620, 250, 1.0, (.98, .83, .7), (.9, .75, .3), (.95, .75, .2), "long hat")),
    ((.75, .88, .97), (840, 180, .45, (.85, .65, .48), (.12, .1, .1), (.2, .35, .8), "shades")),
    ((.9, .82, .95), (430, 250, 1.1, (.8, .6, .45), (.75, .75, .75), (.45, .3, .6), "glasses")),
    ((.97, .9, .75), (560, 245, 1.0, (.96, .8, .68), (.6, .25, .1), (.2, .7, .75), "long")),
    ((.72, .9, .93), (380, 240, 1.2, (.5, .34, .24), (.08, .06, .06), (.95, .5, .2), "hat")),
    ((.7, .87, .98), (480, 260, 1.5, (.85, .65, .48), (.12, .1, .1), (.2, .35, .8), "shades")),
    ((.85, .95, .85), (640, 240, 1.0, (.97, .82, .72), (.95, .95, .95), (.6, .6, .65), "beard glasses")),
    ((.98, .8, .75), (470, 245, 1.1, (.72, .52, .38), (.2, .12, .08), (.9, .4, .6), "long")),
]


def fill(color, path):
    A.NSColor.colorWithSRGBRed_green_blue_alpha_(*color, 1).set()
    path.fill()


def oval(x, y, w, h):
    return A.NSBezierPath.bezierPathWithOvalInRect_(((x - w / 2, y - h / 2), (w, h)))


def box(x, y, w, h, r=0):
    return A.NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(((x, y), (w, h)), r, r)


def person(x, y, s, skin, hair, shirt, extras, t):
    y += 6 * s * np.sin(t * 4)
    if "long" in extras:
        fill(hair, box(x - 78 * s, y - 80 * s, 156 * s, 170 * s, 60 * s))
    fill(shirt, box(x - 110 * s, y - 330 * s, 220 * s, 240 * s, 50 * s))
    fill(skin, box(x - 22 * s, y - 110 * s, 44 * s, 60 * s))
    fill(hair, oval(x, y + 25 * s, 150 * s, 150 * s))
    fill(skin, oval(x, y, 130 * s, 160 * s))
    fill((.95, .95, .95), oval(x - 28 * s, y + 12 * s, 26 * s, 18 * s))
    fill((.95, .95, .95), oval(x + 28 * s, y + 12 * s, 26 * s, 18 * s))
    for side in (-28, 28):
        fill((.1, .1, .1), oval(x + side * s, y + 12 * s, 10 * s, 12 * s))
    if "beard" in extras:
        fill(hair, oval(x, y - 55 * s, 100 * s, 70 * s))
    fill((.75, .25, .25), oval(x, y - 42 * s, 44 * s, 14 * s))
    if "hat" in extras:
        fill((.8, .2, .2), box(x - 105 * s, y + 55 * s, 210 * s, 16 * s, 8 * s))
        fill((.8, .2, .2), box(x - 60 * s, y + 60 * s, 120 * s, 60 * s, 20 * s))
    if "shades" in extras:
        for side in (-30, 30):
            fill((.03, .03, .05), box(x + side * s - 27 * s, y - 6 * s, 54 * s, 36 * s, 14 * s))
        fill((.03, .03, .05), box(x - 66 * s, y + 16 * s, 132 * s, 8 * s))
    elif "glasses" in extras:
        A.NSColor.blackColor().set()
        for side in (-30, 30):
            ring = oval(x + side * s, y + 12 * s, 48 * s, 40 * s)
            ring.setLineWidth_(5 * s)
            ring.stroke()


out = av.open(sys.argv[1], "w")
stream = out.add_stream("h264", rate=FPS)
stream.width, stream.height, stream.pix_fmt = W, H, "yuv420p"
for n in range(60 * FPS):
    t = n / FPS
    sky, who = SCENES[int(t // 6)]
    rep = A.NSBitmapImageRep.alloc().initWithBitmapDataPlanes_pixelsWide_pixelsHigh_bitsPerSample_samplesPerPixel_hasAlpha_isPlanar_colorSpaceName_bytesPerRow_bitsPerPixel_(
        None, W, H, 8, 4, True, False, A.NSDeviceRGBColorSpace, W * 4, 32)
    A.NSGraphicsContext.saveGraphicsState()
    A.NSGraphicsContext.setCurrentContext_(A.NSGraphicsContext.graphicsContextWithBitmapImageRep_(rep))
    fill(sky, box(0, 0, W, H))
    fill((.93, .86, .66), box(0, 0, W, 130))
    person(*who, t)
    A.NSGraphicsContext.restoreGraphicsState()
    rgb = np.frombuffer(rep.bitmapData(), np.uint8)[:W * H * 4].reshape(H, W, 4)[:, :, :3]
    for packet in stream.encode(av.VideoFrame.from_ndarray(np.ascontiguousarray(rgb), format="rgb24")):
        out.mux(packet)
for packet in stream.encode():
    out.mux(packet)
out.close()

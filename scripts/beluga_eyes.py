"""Reads the words in pictures with macOS's own text recognition, on this Mac. Nothing is sent or saved.

stdin: for each picture, one line with its size in bytes, then the JPEG. stdout: one JSON list of lines per picture.
"""
import json
import os
import sys

import Foundation
import objc

MENU_BAR = 0.965     # above this is the clock and the menus, the same on every picture


def load():
    names = {}
    objc.loadBundle("Vision", names, bundle_path="/System/Library/Frameworks/Vision.framework")
    return names["VNImageRequestHandler"], names["VNRecognizeTextRequest"]


def read(data, handler, request):
    ask = request.alloc().init()
    ask.setRecognitionLanguages_(["zh-Hans", "en-US"])
    ask.setUsesLanguageCorrection_(True)
    look = handler.alloc().initWithData_options_(Foundation.NSData.dataWithBytes_length_(data, len(data)), {})
    look.performRequests_error_([ask], None)
    lines = []
    for seen in ask.results() or []:
        best = seen.topCandidates_(1)
        if not best or best[0].confidence() < 0.5 or seen.boundingBox().origin.y > MENU_BAR:
            continue
        line = " ".join(str(best[0].string()).split())
        if sum(c.isalnum() for c in line) >= 2:
            lines.append(line)
    return lines


if __name__ == "__main__":
    os.nice(10)                                             # listening to you comes first
    tools = load()
    while True:
        size = sys.stdin.buffer.readline().strip()
        if not size:
            break
        data = sys.stdin.buffer.read(int(size))
        with objc.autorelease_pool():
            try:
                found = read(data, *tools)
            except Exception:
                found = []
        print(json.dumps(found, ensure_ascii=False), flush=True)

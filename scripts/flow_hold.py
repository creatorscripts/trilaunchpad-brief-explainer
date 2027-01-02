#!/usr/bin/env python3
"""TWO-SECOND RULE for every FlowStory video (blog reels, race briefs): something visible changes at least every 2 s,
every 1.7 s in the opening. Calm stories (illness, injury, grief): 3 s. Adds camera moves (looks) on spoken words; on a photo
with words behind the person the words leave and the camera goes in (clearAt).
usage: flow_hold.py props.json     (prepare_flow.py imports hold())"""
import json, sys

WHEN = ("titleAt", "plateAt", "punchAt", "text2At", "pipFrom", "pipTo", "splitAt", "leftAt", "rightAt", "topAt", "topPlateAt", "bottomAt", "bottomPlateAt", "sendAt", "replyAt", "clearAt")
SHOWS = {"titleAt": ("title", "value", "place", "text"), "plateAt": ("plate", "country", "unit"), "topPlateAt": ("topPlate",), "bottomPlateAt": ("bottomPlate",), "leftAt": ("leftTag",), "rightAt": ("rightTag",)}


def hold(S, total, calm=False):
    N, pops = len(S), []
    def longest(i):
        sc, a, b = S[i], S[i]["s"], S[i + 1]["s"] if i + 1 < N else total
        t = [sc[k] for k in WHEN if isinstance(sc.get(k), (int, float)) and any(sc.get(x) not in (None, "") for x in SHOWS.get(k, (k,)))] + [x["at"] for x in sc.get("items", []) + sc.get("looks", [])]
        t = [a] + sorted(x for x in t if a + 0.3 < x < b - 0.3) + [b]
        return max((y - x, x) for x, y in zip(t, t[1:]))
    for i, sc in enumerate(S):
        cut, photo = sc.get("cut"), sc["type"] == "photo"
        for _ in range(6):
            most = 3.0 if calm else 1.7 if sc["s"] < 4.5 else 2.0; gap, a = longest(i)
            if gap <= most + 0.15: break
            want = a + min(most, gap / 2); near = [w[1] for w in sc.get("words", []) if a + 0.8 <= w[1] <= a + gap - 0.6]
            at = round(min(near, key=lambda x: abs(x - want)), 2) if near else round(a + gap / 2, 2)
            words_done = max(sc.get("plateAt", 0) if sc.get("plate") else 0, sc.get("titleAt", 0))
            if photo and cut and not sc.get("hook") and "clearAt" not in sc and at - words_done > 1.1: sc["clearAt"] = at; pops.append(at); continue
            sc["looks"] = sorted(sc.get("looks", []) + [dict(at=at, z=1)], key=lambda x: x["at"])
        zs = ((1.1, 1.38, 1.18, 1.45) if "punchAt" in sc else (1.34, 1.1, 1.38, 1.18)) if photo and not cut else (1.0, 1.1) if photo and "punchAt" in sc else (1.07, 1.0)
        for k, x in enumerate(sc.get("looks", [])): x["z"] = zs[k % len(zs)]
    w = max(longest(i) + (i,) for i in range(N)); print(f"longest hold: {w[0]:.1f}s in shot {w[2] + 1}"); return pops


if __name__ == "__main__":
    P = json.load(open(sys.argv[1])); hold(P["scenes"], P["total"]); json.dump(P, open(sys.argv[1], "w"), ensure_ascii=False)

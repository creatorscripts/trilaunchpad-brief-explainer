#!/usr/bin/env python3
"""Visual change rate of a render: new on-screen elements/scenes per second.
Frames sampled 6x/s at 90x160 grey; the top 74% of the frame (above the presenter strip) is cut
into a 3x6 grid; a change = a run of samples where any cell's mean difference to the previous
sample is above 10 (so a pill or icon popping in counts, not only full scene cuts).
usage: change_rate.py video.mp4   -> prints the rate, e.g. 0.27"""
import sys
import cv2
import numpy as np

cap = cv2.VideoCapture(sys.argv[1])
fps = cap.get(cv2.CAP_PROP_FPS) or 30
n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
step = max(1, round(fps / 6))
prev, ev, on, i = None, 0, False, 0
while cap.grab():
    if i % step == 0:
        _, fr = cap.retrieve()
        g = cv2.cvtColor(cv2.resize(fr, (90, 160)), cv2.COLOR_BGR2GRAY)[:118].astype(np.int16)
        if prev is not None:
            d = np.abs(g - prev)[:114, :90].reshape(6, 19, 3, 30).mean(axis=(1, 3)).max()
            if d > 10 and not on:
                ev, on = ev + 1, True
            elif d <= 10:
                on = False
        prev = g
    i += 1
print(f"{ev / max(n / fps, 1):.2f}")

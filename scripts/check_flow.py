#!/usr/bin/env python3
"""Gate before a Flow render may be published. Exit 1 = use the old style instead.
usage: check_flow.py video.mp4 expected_seconds"""
import json, re, subprocess, sys
f, want = sys.argv[1], float(sys.argv[2])
j = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height", "-of", "json", f]))
d = float(j["format"]["duration"]); v = next((s for s in j["streams"] if s["codec_type"] == "video"), {}); bad = []
if (v.get("width"), v.get("height")) != (1080, 1920): bad.append(f"size {v.get('width')}x{v.get('height')}")
if not any(s["codec_type"] == "audio" for s in j["streams"]): bad.append("no sound track")
if abs(d - want) > 1.5: bad.append(f"length {d:.1f}s, expected {want:.1f}s")
log = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", f, "-vf", "scale=270:-2,blackdetect=d=0.7,freezedetect=n=0.0005:d=3", "-af", "ebur128=framelog=quiet", "-f", "null", "-"], capture_output=True, text=True).stderr
if "black_start" in log: bad.append("black stretch")
if "freeze_start" in log: bad.append("frozen stretch")
m = re.findall(r"I:\s+(-?[\d.]+|-inf|nan) LUFS", log)
if not m or m[-1] in ("-inf", "nan") or not -18 < float(m[-1]) < -11: bad.append(f"loudness {m[-1:] }")
print("FLOW CHECK", "FAILED: " + "; ".join(bad) if bad else f"ok, {d:.1f}s, {m[-1]} LUFS")
sys.exit(bool(bad))

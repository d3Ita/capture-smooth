"""Builds the demo media for the site and README from a recording made with record_demo.py, through the app's real
pipeline: the same engine (NVIDIA Frame Generation, or RIFE), HUD protection, sharpening, and the display shader with
its picture effects (present.py), rendered off-screen.

    python tools/render_demo.py --raw demo_raw --out docs/media [--start 3] [--seconds 12]

Writes (1080p unless said):
  full_30fps.mp4 / full_120fps.mp4  the same moment, the console's picture and Capture Smooth x4
  split_120fps.mp4                  left half console, right half Capture Smooth
  compare_60fps.mp4                 side by side, x2, visible on any screen
  compare_slowmo.mp4                side by side at 1/4 speed, x4 (what 120 fps shows, slowed down)
  effects_off.jpg / effects_on.jpg  one frame without and with the picture effects
  strip_0..4.jpg, og.jpg, *_poster.jpg
Needs imageio-ffmpeg (pip install imageio-ffmpeg) for H.264 that browsers play.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
import torch
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from check_present import Renderer  # noqa: E402
from engines import CudaEngine, VfgEngine, vfg_available  # noqa: E402
from present import FX_DEFAULTS  # noqa: E402

GAME_FPS = 30
MULT = 4  # 30 -> 120 fps
SHOWN = GAME_FPS * MULT
OUT_W, OUT_H = 1920, 1080
GREEN = (118, 185, 0)


def ffmpeg_exe():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


class Video:
    def __init__(self, path, w, h, fps, crf=19, poster=None):
        self.poster = poster
        self.first = None
        self.p = subprocess.Popen(
            [ffmpeg_exe(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}",
             "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "slow", "-crf", str(crf),
             "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)], stdin=subprocess.PIPE)

    def write(self, rgb):
        if self.first is None:
            self.first = rgb.copy()
        self.p.stdin.write(np.ascontiguousarray(rgb).tobytes())

    def close(self):
        self.p.stdin.close()
        self.p.wait()
        if self.poster is not None and self.first is not None:
            Image.fromarray(self.first).save(self.poster, quality=88)


def font(size):
    for f in ("bahnschrift.ttf", "segoeuib.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(f, size)
        except OSError:
            continue
    return ImageFont.load_default()


def tag(rgb, text, sub="", right=False, accent=False):
    """A label in the style of the app: dark box, green edge for Capture Smooth."""
    im = Image.fromarray(rgb)
    d = ImageDraw.Draw(im, "RGBA")
    f1, f2 = font(38), font(22)
    w1, w2 = d.textlength(text, font=f1), d.textlength(sub, font=f2) if sub else 0
    bw, bh = int(max(w1, w2)) + 44, 62 + (32 if sub else 0)
    x0 = im.width - bw - 24 if right else 24
    d.rectangle((x0, 24, x0 + bw, 24 + bh), fill=(0, 0, 0, 190))
    edge = x0 + bw - 4 if right else x0
    d.rectangle((edge, 24, edge + 4, 24 + bh), fill=GREEN + (255,) if accent else (150, 150, 150, 255))
    d.text((x0 + 22, 32), text, font=f1, fill=(GREEN if accent else (255, 255, 255)))
    if sub:
        d.text((x0 + 22, 80), sub, font=f2, fill=(200, 200, 200))
    return np.asarray(im)


class Pipeline:
    """The app's engine on recorded frames, and the display shader (with its effects) to 1080p."""

    def __init__(self, files, raw, size, fx=None):
        self.files, self.raw = files, raw
        w, h = size
        self.size = size
        if vfg_available():
            self.eng = VfgEngine((w, h), (w, h), "moyenne")
            self.name = "NVIDIA Frame Generation"
        else:
            self.eng = CudaEngine((w, h), (w, h), 0.5)
            self.name = "RIFE 4.6"
        self.eng.warmup()
        self.eng.thread_init()
        self.eng.set_options(0.3, True)  # default sharpness, HUD protection on
        self.fx = dict(FX_DEFAULTS) if fx is None else fx
        self.r = Renderer()
        self.cache = {}
        self.pair = None

    def frame_rgb(self, i):
        bgr = cv2.imread(str(self.raw / self.files[min(i, len(self.files) - 1)]["file"]))
        return bgr[:, :, ::-1].copy()

    def up(self, i):
        if i not in self.cache:
            if len(self.cache) > 4:
                self.cache.pop(next(iter(self.cache)))
            self.cache[i] = self.eng.upload(cv2.cvtColor(self.frame_rgb(i), cv2.COLOR_RGB2BGR))
        return self.cache[i]

    def show(self, rgb):
        """Display shader: sharp scaling + effects, 1440p -> 1080p."""
        return self.r.render(rgb, self.fx, view=(OUT_W, OUT_H))

    def smooth(self, i, t):
        """Frame at time t in [0, 1) between game frames i and i+1, as the app shows it."""
        if t == 0 or i + 1 >= len(self.files):
            return self.show(self.eng.real(self.up(i))[:, :, :3])
        if self.pair != i:
            self.eng.set_pair(self.up(i), self.up(i + 1))
            self.pair = i
        return self.show(self.eng.interp(t)[:, :, :3])

    def original(self, i):
        """The console's own picture (B key): no processing, scaled to 1080p."""
        return cv2.resize(self.frame_rgb(i), (OUT_W, OUT_H), interpolation=cv2.INTER_AREA)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", default=str(ROOT / "demo_raw"))
    ap.add_argument("--out", default=str(ROOT / "docs" / "media"))
    ap.add_argument("--start", type=float, default=0, help="start in the recording (seconds)")
    ap.add_argument("--seconds", type=float, default=12)
    ap.add_argument("--crf", type=int, default=24, help="quality of the 1080p videos (lower is better and bigger)")
    ap.add_argument("--strip", type=int, default=-1, help="game frame that starts the strip (default: a fast one)")
    ap.add_argument("--slow-seconds", type=float, default=3)
    ap.add_argument("--only", nargs="*", default=[], help="full split side slow images (default: all)")
    args = ap.parse_args()
    raw, out = Path(args.raw), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    meta = json.loads((raw / "frames.json").read_text())
    first = int(args.start * GAME_FPS)
    files = meta["frames"][first:first + int(args.seconds * GAME_FPS) + 2]
    size = tuple(meta.get("size", (2560, 1440)))
    print(f"{len(files)} images réelles, moteur en préparation…", flush=True)
    p = Pipeline(files, raw, size)
    print(f"Moteur : {p.name}", flush=True)
    want = set(args.only) or {"full", "split", "side", "slow", "images"}
    n = min(int(args.seconds * GAME_FPS), len(files) - 1)

    if "full" in want:
        v30 = Video(out / "full_30fps.mp4", OUT_W, OUT_H, 30, crf=args.crf, poster=out / "full_poster.jpg")
        vx = Video(out / f"full_{SHOWN}fps.mp4", OUT_W, OUT_H, SHOWN, crf=args.crf)
        for i in range(n):
            v30.write(p.original(i))
            for k in range(MULT):
                vx.write(p.smooth(i, k / MULT))
        v30.close(); vx.close()
        print(f"full_30fps.mp4, full_{SHOWN}fps.mp4", flush=True)
    if "split" in want:
        v = Video(out / f"split_{SHOWN}fps.mp4", OUT_W, OUT_H, SHOWN, crf=args.crf, poster=out / f"split_{SHOWN}fps_poster.jpg")
        for i in range(n):
            o = p.original(i)
            for k in range(MULT):
                f = p.smooth(i, k / MULT)
                f[:, :OUT_W // 2] = o[:, :OUT_W // 2]
                f[:, OUT_W // 2 - 1:OUT_W // 2 + 2] = GREEN
                f = tag(f, "CONSOLE", "30 fps")
                v.write(tag(f, "CAPTURE SMOOTH", f"{SHOWN} fps", right=True, accent=True))
        v.close()
        print(f"split_{SHOWN}fps.mp4", flush=True)
    if "side" in want:
        w2, h2 = 958, 540
        v = Video(out / "compare_60fps.mp4", 1920, h2, 60, poster=out / "compare_60fps_poster.jpg")
        for i in range(n):
            o = cv2.resize(p.original(i), (w2, h2), interpolation=cv2.INTER_AREA)
            o = tag(o, "CONSOLE", "30 fps")
            for k in range(2):
                s = cv2.resize(p.smooth(i, k / 2), (w2, h2), interpolation=cv2.INTER_AREA)
                bar = np.full((h2, 4, 3), GREEN, np.uint8)
                v.write(np.hstack([o, bar, tag(s, "CAPTURE SMOOTH", "60 fps", accent=True)]))
        v.close()
        print("compare_60fps.mp4", flush=True)
    if "slow" in want:
        w2, h2 = 958, 540
        v = Video(out / "compare_slowmo.mp4", 1920, h2, SHOWN // 4, poster=out / "compare_slowmo_poster.jpg")
        for i in range(min(int(args.slow_seconds * GAME_FPS), len(files) - 2)):
            o = tag(cv2.resize(p.original(i), (w2, h2), interpolation=cv2.INTER_AREA), "CONSOLE", "30 fps, ralenti ×4")
            for k in range(MULT):
                s = cv2.resize(p.smooth(i, k / MULT), (w2, h2), interpolation=cv2.INTER_AREA)
                bar = np.full((h2, 4, 3), GREEN, np.uint8)
                v.write(np.hstack([o, bar, tag(s, "CAPTURE SMOOTH", f"{SHOWN} fps, ralenti ×4", accent=True)]))
        v.close()
        print("compare_slowmo.mp4", flush=True)
    if "images" in want:
        images(p, out, n, args.strip)
    for f in sorted(out.iterdir()):
        print(f"  {f.name}: {f.stat().st_size / 1e6:.1f} Mo")


def images(p, out, n, strip=-1):
    # The pair of real frames with the most motion (not a cut): its in-betweens, for the strip.
    small = [cv2.resize(p.frame_rgb(i), (320, 180), interpolation=cv2.INTER_AREA).astype(np.float32) for i in range(n)]
    diffs = np.array([np.abs(small[i + 1] - small[i]).mean() for i in range(n - 1)])
    order = np.argsort(diffs)
    i = strip if strip >= 0 else int(order[int(len(order) * 0.9)])
    print(f"frise : image {i}", flush=True)
    for k in range(MULT + 1):
        f = p.smooth(i, k / MULT) if k < MULT else p.smooth(i + 1, 0)
        Image.fromarray(cv2.resize(f, (960, 540), interpolation=cv2.INTER_AREA)).save(out / f"strip_{k}.jpg", quality=88)
    # Effects before / after, on the frame with the most detail in the middle of the recording.
    j = n // 2
    real = p.eng.real(p.up(j))[:, :, :3]
    Image.fromarray(p.r.render(real, None, view=(OUT_W, OUT_H))).save(out / "effects_off.jpg", quality=92)
    Image.fromarray(p.r.render(real, p.fx, view=(OUT_W, OUT_H))).save(out / "effects_on.jpg", quality=92)
    og = cv2.resize(p.smooth(j, 0), (1200, 675), interpolation=cv2.INTER_AREA)[22:652].astype(np.float32)
    shade = np.linspace(0.9, 0.1, 1200, dtype=np.float32)[None, :, None]
    og = Image.fromarray((og * (1 - shade) + np.array([0, 0, 0], np.float32) * shade).astype(np.uint8))
    d = ImageDraw.Draw(og)
    d.text((64, 190), "CAPTURE SMOOTH", font=font(86), fill=(255, 255, 255))
    d.text((66, 300), "30 fps console games at 120 fps", font=font(46), fill=GREEN)
    d.text((68, 366), "Free AI frame generation for your capture card", font=font(30), fill=(210, 210, 210))
    og.save(out / "og.jpg", quality=90)
    print("strip_0..4.jpg, effects_off/on.jpg, og.jpg", flush=True)


if __name__ == "__main__":
    main()

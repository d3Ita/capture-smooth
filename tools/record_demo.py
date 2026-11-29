"""Records gameplay from the capture card for the demo videos: raw NV12 read (as the app does), BT.709 colours,
only the real game frames (repeated ones dropped), saved as JPEGs with their capture time.

    python tools/record_demo.py --seconds 40 --out demo_raw [--countdown 5]

Only record a scene you are happy to publish. The recording stays local (demo_raw/ is not committed).
"""
import argparse
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import av
import cv2
import numpy as np
import torch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from devices import best_capture, video_devices  # noqa: E402
from engines import CudaEngine, YuvFrame  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=40)
    ap.add_argument("--out", default=str(ROOT / "demo_raw"))
    ap.add_argument("--size", default="2560x1440")
    ap.add_argument("--countdown", type=float, default=0, help="seconds before recording starts")
    args = ap.parse_args()
    w, h = (int(v) for v in args.size.split("x"))
    best = best_capture(video_devices())
    if best is None:
        sys.exit("Aucun boîtier trouvé.")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.jpg"):
        old.unlink()
    for s in range(int(args.countdown), 0, -1):
        print(f"  début dans {s}…", flush=True)
        time.sleep(1)

    eng = CudaEngine((w, h), (w, h), 0.5, rife=False)  # only for its copy test and colour conversion
    eng.thread_init()
    cap = av.open(f"video={best[1]}", format="dshow",
                  options={"video_size": f"{w}x{h}", "framerate": "60", "pixel_format": "nv12", "rtbufsize": "60M"})
    print(f"Enregistrement de {best[1]} pendant {args.seconds:.0f} s : joue et bouge !", flush=True)
    pool = ThreadPoolExecutor(8)
    frames, total, prev, t0 = [], 0, None, time.perf_counter()
    for pkt in cap.demux(cap.streams.video[0]):
        if pkt.size != w * h * 3 // 2:
            continue
        total += 1
        t = time.perf_counter() - t0
        if t > args.seconds:
            break
        x = eng.upload(YuvFrame(np.frombuffer(pkt, np.uint8), "nv12", w, h, True, False))
        if prev is not None and eng.is_dup(prev, x):
            continue
        prev = x
        rgb = (x[0, :, :h, :w].float().permute(1, 2, 0).clamp(0, 1) * 255 + 0.5).byte().cpu().numpy()
        path = out / f"{len(frames):05d}.jpg"
        pool.submit(cv2.imwrite, str(path), rgb[:, :, ::-1], [cv2.IMWRITE_JPEG_QUALITY, 96])
        frames.append({"file": path.name, "t": round(t, 5)})
    pool.shutdown()
    cap.close()
    torch.cuda.synchronize()
    (out / "frames.json").write_text(json.dumps({"size": [w, h], "frames": frames}))
    print(f"{len(frames)} images réelles ({len(frames) / args.seconds:.1f} par seconde) sur {total} reçues, dans {out}")


if __name__ == "__main__":
    main()

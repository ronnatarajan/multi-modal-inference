"""Build the audio-level test sets (proposal §4.6): data/test100 with the clip audio at 0, -6, +6, -12 and +12 dB.

For each level this writes data/test100_audio_<level>/ laid out like data/test100 (vibe_task.jsonl,
video_ids.txt, videos/), so the runners work unchanged:  bash scripts/start.sh --data data/test100_audio_m6db

- Video: copied untouched (-c:v copy), so every frame is bit-for-bit the original.
- Audio: decoded, scaled by the gain, and re-encoded as MP3 at the source's sample rate, channels and bitrate.
  The 0 dB set goes through the same decode + re-encode with no gain: it is the control, so the three sets
  differ only in volume (compare -6 and +6 with 0 dB, not with the raw files).
- No clip clips: the loudest test100 clip peaks at -14.3 dBFS, so even +12 dB stays below 0 dBFS (checked below).

The re-encoded clips (~120 MB per level) are not in git; rerun this to rebuild them. It also writes
data/test100_audio/loudness.csv (peak and RMS level of every clip at every level, in dBFS) and
data/test100_audio/checksums.txt (md5 of every generated clip), so everyone can check they got the same files.

Run from the repo root, with vibe/ in place (uses the ffmpeg that setup.sh puts in .venv/bin):
    python3 data/test100_audio/make_audio.py
"""
import csv
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import av
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "data" / "test100"
HERE = ROOT / "data" / "test100_audio"
LEVELS = {"0db": 0.0, "m6db": -6.0, "p6db": 6.0, "m12db": -12.0, "p12db": 12.0}
FFMPEG = ROOT / ".venv" / "bin" / "ffmpeg"


def audio_samples(path):
    """All audio samples of a clip, as floats in [-1, 1] (all channels together)."""
    with av.open(str(path)) as container:
        frames = [f.to_ndarray().reshape(-1) for f in container.decode(container.streams.audio[0])]
    return np.concatenate(frames).astype(np.float64)


def levels_dbfs(path):
    s = audio_samples(path)
    peak = 20 * np.log10(max(np.abs(s).max(), 1e-12))
    rms = 20 * np.log10(max(np.sqrt(np.mean(s ** 2)), 1e-12))
    return peak, rms


def source_audio(path):
    with av.open(str(path)) as container:
        a = container.streams.audio[0]
        return a.rate, a.channels, a.bit_rate or 128000


def video_digest(path):
    """md5 of the video stream's packets, to check the video was copied untouched."""
    h = hashlib.md5()
    with av.open(str(path)) as container:
        for packet in container.demux(container.streams.video[0]):
            if packet.size:
                h.update(bytes(packet))
    return h.hexdigest()


def main():
    if not FFMPEG.exists():
        sys.exit(f"No ffmpeg at {FFMPEG}. Run: bash scripts/setup.sh")
    videos = [line.strip() for line in open(SRC / "video_ids.txt") if line.strip()]
    rows, checksums = [], []
    for name, gain in LEVELS.items():
        out = ROOT / "data" / f"test100_audio_{name}"
        (out / "videos").mkdir(parents=True, exist_ok=True)
        shutil.copyfile(SRC / "vibe_task.jsonl", out / "vibe_task.jsonl")
        shutil.copyfile(SRC / "video_ids.txt", out / "video_ids.txt")
        for i, v in enumerate(videos, 1):
            src, dst = ROOT / "vibe" / "videos" / v, out / "videos" / v
            rate, channels, bitrate = source_audio(src)
            subprocess.run([str(FFMPEG), "-v", "error", "-y", "-i", str(src),
                            "-map", "0:v:0", "-map", "0:a:0", "-c:v", "copy",
                            "-af", f"volume={gain}dB", "-c:a", "libmp3lame", "-b:a", str(bitrate),
                            "-ar", str(rate), "-ac", str(channels), "-map_metadata", "0",
                            "-fflags", "+bitexact", "-flags:a", "+bitexact", str(dst)], check=True)
            peak, rms = levels_dbfs(dst)
            rows.append({"level": name, "gain_db": gain, "video": v, "peak_dbfs": round(peak, 2),
                         "rms_dbfs": round(rms, 2)})
            checksums.append(f"{hashlib.md5(dst.read_bytes()).hexdigest()}  test100_audio_{name}/videos/{v}")
            if i % 25 == 0:
                print(f"  {name}: {i}/{len(videos)} clips", flush=True)

    for v in videos:  # original (raw) levels too, for reference
        peak, rms = levels_dbfs(ROOT / "vibe" / "videos" / v)
        rows.append({"level": "original", "gain_db": "", "video": v, "peak_dbfs": round(peak, 2),
                     "rms_dbfs": round(rms, 2)})
    with open(HERE / "loudness.csv", "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["level", "gain_db", "video", "peak_dbfs", "rms_dbfs"])
        writer.writeheader()
        writer.writerows(rows)
    (HERE / "checksums.txt").write_text("\n".join(checksums) + "\n")

    # Checks: video untouched, gain as intended, nothing clipped.
    for v in videos[:5]:
        original = video_digest(ROOT / "vibe" / "videos" / v)
        for name in LEVELS:
            assert video_digest(ROOT / "data" / f"test100_audio_{name}" / "videos" / v) == original, (name, v)
    print(f"video streams identical to the originals (checked 5 clips x {len(LEVELS)} levels)")
    by = {name: {r["video"]: r for r in rows if r["level"] == name} for name in [*LEVELS, "original"]}
    for name in LEVELS:
        rms = np.array([by[name][v]["rms_dbfs"] for v in videos])
        peak = np.array([by[name][v]["peak_dbfs"] for v in videos])
        shift = np.array([by[name][v]["rms_dbfs"] - by["0db"][v]["rms_dbfs"] for v in videos])
        print(f"{name:5}  RMS median {np.median(rms):6.1f} dBFS  peak max {peak.max():6.1f} dBFS  "
              f"vs 0 dB: {shift.mean():+.2f} dB (range {shift.min():+.2f} to {shift.max():+.2f})  "
              f"clipped clips: {(peak >= -0.01).sum()}")


if __name__ == "__main__":
    main()

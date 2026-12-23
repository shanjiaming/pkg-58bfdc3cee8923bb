"""Offline media and Blender verification. Use Python 3.10+, Blender 5.3.1, ffmpeg/ffprobe."""

from pathlib import Path
import json
import os
from subprocess import check_output
from fractions import Fraction
import struct

root = Path(__file__).resolve().parents[1]
views = root / "previews"


def inspect_blend():
    env = os.environ.copy()
    env.pop("ORRA_OUTPUT", None)
    env["ORRA_MODE"] = "source"
    exe = env.get("BLENDER", "blender")
    text = check_output(
        [
            exe,
            "--background",
            "--factory-startup",
            "--disable-autoexec",
            "-t",
            "4",
            root / "orra.blend",
            "--python-exit-code",
            "1",
            "--python",
            root / "verify" / "mechanism.py",
        ],
        env=env,
        text=True,
        timeout=115,
    )
    actual = json.loads(
        next(
            row.partition("=")[2]
            for row in text.splitlines()
            if row.startswith("ORRA_AUDIT=")
        )
    )
    source = json.loads((root / "verify/source.json").read_text())
    for k in (
        "mode",
        "frames",
        "span_mm",
        "vents",
        "receivers",
        "display",
        "objects",
        "modifiers",
        "children",
    ):
        assert actual[k] == source[k], (k, actual[k])
    assert abs(actual["margin_fraction"] - source["margin_fraction"]) < 0.001
    print(
        "Live editor checks passed",
        actual["frames"],
        "frames,",
        actual["children"],
        "linked parts",
    )


def pixels(path):
    return check_output(
        [
            "ffmpeg",
            "-nostdin",
            "-v",
            "error",
            "-i",
            path,
            "-vf",
            "scale=160:100:flags=area,format=rgb24",
            "-threads",
            "1",
            "-f",
            "rawvideo",
            "-",
        ],
        timeout=60,
    )


def diff(a, b):
    assert len(a) == len(b)
    return sum(abs(x - y) for x, y in zip(a, b)) / len(a)


def inspect_video():
    for name in ["closed", "swing", "dish", "straight", "knobs"]:
        data = (views / (name + ".png")).read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n" and struct.unpack(
            ">II", data[16:24]
        ) == (1600, 1000)
        assert len(pixels(views / (name + ".png"))) == 48000
    movie = views / "review.mp4"
    info = json.loads(
        check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-of",
                "json",
                "-show_entries",
                "stream=width,height,codec_name,codec_type,nb_frames,r_frame_rate,duration:frame=pts_time",
                movie,
            ],
            timeout=45,
        )
    )
    (stream,) = info["streams"]
    assert stream["codec_type"] == "video" and stream["codec_name"] == "h264"
    assert [stream[k] for k in ("width", "height")] == [1280, 800]
    assert Fraction(stream["r_frame_rate"]) == 24 and stream["nb_frames"] == "120"
    assert abs(float(stream["duration"]) - 5) < 0.001
    assert len(info["frames"]) == 120
    for i, f in enumerate(info["frames"]):
        assert abs(float(f["pts_time"]) - i / 24) < 0.000002
    frames = pixels(movie)
    assert len(frames) == 48000 * 120
    steps = [frames[j : j + 48000] for j in range(0, len(frames), 48000)]
    assert all(max(buf) - min(buf) > 130 for buf in steps)
    a = diff(steps[0], pixels(views / "closed.png"))
    b = diff(steps[-1], pixels(views / "swing.png"))
    between = diff(steps[0], steps[-1])
    assert max(a, b) < 8 and between > 18
    print(
        "5 PNG, H.264 at 24 fps, 120 timestamps, 1 video stream. Thumbnail RGB MAE",
        [round(x, 3) for x in [a, b, between]],
    )


if __name__ == "__main__":
    inspect_blend()
    inspect_video()

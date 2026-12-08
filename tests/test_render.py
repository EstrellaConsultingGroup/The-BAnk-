"""Rendering tests. Each builds tiny clips with ffmpeg's built-in test sources, so no real footage
or network is needed. Skipped when ffmpeg is not installed."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from pipeline import episode, ledger, vertical
from pipeline.config import cfg
from pipeline.media import find_payoff, letterboxed, probe

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")


# ------------------------------------------------------------------ helpers
def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def make_clip(path: Path, video: str, audio: str | None = None, dur: float = 4) -> Path:
    """`video`/`audio` are lavfi source graphs, e.g. "color=c=gray:s=1920x1080:r=30"."""
    args = ["-f", "lavfi", "-t", dur, "-i", video]
    if audio:
        args += ["-f", "lavfi", "-t", dur, "-i", audio]
    ff(*args, "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
       *(["-c:a", "aac", "-shortest"] if audio else []), path)
    return path


def frame(video: Path, t: float) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
                          "-f", "image2pipe", "-vcodec", "png", "-"], capture_output=True, check=True).stdout
    import io
    return np.asarray(Image.open(io.BytesIO(raw)).convert("RGB")).astype(int)


def white(px: np.ndarray) -> int:
    return int(((px[..., 0] > 220) & (px[..., 1] > 220) & (px[..., 2] > 220)).sum())


def audio_info(video: Path) -> dict:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                          "stream=sample_rate,channels", "-of", "json", str(video)], capture_output=True, text=True).stdout
    return json.loads(out)["streams"][0]


def loudness(video: Path) -> float:
    out = subprocess.run(["ffmpeg", "-nostats", "-i", str(video), "-af", "ebur128", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", out)[-1])


@pytest.fixture
def temp_ledger(tmp_path, monkeypatch):
    monkeypatch.setattr(ledger, "ITEMS", tmp_path / "items.json")
    monkeypatch.setattr(ledger, "STATE", tmp_path)
    monkeypatch.setattr(ledger, "STATUS_MD", tmp_path / "STATUS.md")
    monkeypatch.setattr(ledger, "RULES_MD", tmp_path / "RULES.md")
    return tmp_path


GRAY = "color=c=gray:s={}:r=30"
TONE = "sine=f=440:sample_rate=44100"


# ------------------------------------------------------------------ episode
def test_label_with_special_characters_is_drawn(tmp_path):
    clip = make_clip(tmp_path / "c.mp4", GRAY.format("1920x1080"), TONE, dur=2)
    seg = episode._segment({"file": str(clip), "label": "100% insane: it's, ok", "streamer": "who",
                            "source": "twitch"}, 0, tmp_path)
    px = frame(seg, 1.0)
    label_band = px[1080 - 215:1080 - 130, :1200]  # label sits above the handle box
    assert white(label_band) > 2000, "label was not drawn"


def test_episode_render_end_to_end(tmp_path, temp_ledger):
    clips = [
        make_clip(tmp_path / "a.mp4", GRAY.format("1920x1080"), TONE, dur=4),
        make_clip(tmp_path / "b.mp4", "testsrc=s=1280x720:r=60", None, dur=3),        # 720p, no audio
        make_clip(tmp_path / "c.mp4", GRAY.format("1080x1920"), TONE, dur=3),       # vertical source
    ]
    d = tmp_path / "ep-test"
    d.mkdir()
    plan = {"id": "ep-test", "title_candidates": [], "thumbnail": "", "clips": [
        {"file": str(f), "url": f"https://clips.example/{f.stem}", "source": "twitch", "streamer": f"s_{f.stem}",
         "streamer_url": f"https://twitch.tv/s_{f.stem}", "label": f"clip {f.stem}", "vph": 1} for f in clips]}
    (d / "plan.json").write_text(json.dumps(plan))

    m = episode.render(d / "plan.json")
    out = Path(m["file"])
    assert out.is_absolute() and out.exists()
    info = probe(out)
    assert (info["w"], info["h"]) == tuple(cfg()["episode"]["resolution"]) and info["audio"]
    assert abs(info["duration"] - 10) < 0.6
    a = audio_info(out)
    assert a["sample_rate"] == "48000" and a["channels"] == 2
    assert abs(loudness(out) - cfg()["episode"]["loudness_lufs"]) < 1.5
    assert m["chapters"][0][0] == "0:00"
    for c in plan["clips"]:
        assert c["url"] in m["description"] and c["streamer_url"] in m["description"]


# ------------------------------------------------------------------ verticals
@pytest.fixture
def vert_env(tmp_path, temp_ledger, monkeypatch):
    monkeypatch.setattr(vertical, "OUT", tmp_path / "out")
    monkeypatch.setattr(vertical, "streamers", lambda: {
        "cam": {"permission": "written", "facecam": {"x": 0.0, "y": 0.0, "w": 0.25, "h": 0.28}},
        "nocam": {"permission": "campaign"}})
    words = [{"start": 0.2 + i * 0.4, "end": 0.5 + i * 0.4, "word": w} for i, w in enumerate(["WAIT", "WHAT", "NO", "WAY"])]
    monkeypatch.setattr(vertical, "transcribe_words", lambda *_: words)
    return tmp_path


def _row(f: Path, who: str) -> dict:
    return {"file": str(f), "url": f"https://clips.example/{f.stem}", "source": "twitch", "streamer": who,
            "title": "test clip", "clip_id": f.stem}


def test_vertical_facecam_layout_and_safe_zones(vert_env):
    # red facecam box in the top-left quarter of a blue 1080p frame
    src = make_clip(vert_env / "cam.mp4", "color=c=blue:s=1920x1080:r=30[b];color=c=red:s=480x302:r=30[f];[b][f]overlay=0:0",
                    TONE, dur=3)
    m = vertical.render(_row(src, "cam"))
    out = Path(m["file"])
    vw, vh = cfg()["vertical"]["size"]
    info = probe(out)
    assert (info["w"], info["h"]) == (vw, vh)
    assert info["duration"] <= cfg()["vertical"]["max_duration_s"]
    assert m["captions"] == "ok"
    px = frame(out, 0.7)  # a caption word is on screen
    assert px[100, vw // 2][0] > 180 and px[100, vw // 2][2] < 80, "facecam (red) should be on top"
    assert px[vh - 100, vw // 2][2] > 180, "gameplay (blue) should be below"
    v = cfg()["vertical"]
    assert white(px[:, vw - v["safe_right_px"]:]) == 0, "text under the right-side buttons"
    assert white(px[vh - v["safe_bottom_px"]:, :]) == 0, "text in the bottom safe zone"
    assert white(px[: v["safe_top_px"], :]) == 0, "text in the top safe zone"
    assert white(px) > 1000, "caption / handle missing"


def test_vertical_source_keeps_its_aspect_ratio():
    vw, vh = cfg()["vertical"]["size"]
    g, _ = vertical.layout_filter(1080, 1920, None)
    assert f"scale={vw}:{vh}," in g.split("[fga]")[2]            # 9:16 in, 9:16 out, not squashed
    g, _ = vertical.layout_filter(1920, 1080, None)
    assert f"scale={vw}:{int(vw * 3 / 4) // 2 * 2}," in g.split("[fga]")[2]  # 16:9 -> 4:3 centre crop


def test_payoff_first(vert_env):
    # red for 5s, then green; the loud burst (the "reaction") is at 6-9s
    src = make_clip(vert_env / "p.mp4", "color=c=red:s=1920x1080:r=30:d=5[a];color=c=green:s=1920x1080:r=30:d=7[b];[a][b]concat",
                    "sine=f=440:sample_rate=44100,volume='if(between(t,6,9),1,0.03)':eval=frame", dur=12)
    assert 5.0 <= find_payoff(src) <= 8.0
    m = vertical.render(_row(src, "nocam"))
    first = frame(Path(m["file"]), 0.0)
    r, g, _ = first[960, 540]
    assert g > 100 and r < 80, "first frame should already be the payoff"


def test_missing_captions_are_flagged(vert_env, monkeypatch):
    monkeypatch.setattr(vertical, "transcribe_words", lambda *_: None)  # Whisper could not run
    src = make_clip(vert_env / "n.mp4", GRAY.format("1920x1080"), TONE, dur=2)
    m = vertical.render(_row(src, "nocam"))
    assert m["captions"].startswith("missing")
    assert audio_info(Path(m["file"]))["sample_rate"] == "48000"


def test_letterbox_detection(tmp_path):
    bars = make_clip(tmp_path / "lb.mp4", "testsrc2=s=1920x800:r=30,pad=1920:1080:0:140", None, dur=6)
    full = make_clip(tmp_path / "ff.mp4", "testsrc2=s=1920x1080:r=30", None, dur=6)
    assert letterboxed(bars) and not letterboxed(full)

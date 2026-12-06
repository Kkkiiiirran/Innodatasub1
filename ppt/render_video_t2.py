"""Turn ppt/video/PipingFlow_Video.pptx + script.json into an MP4 with narration.

    python ppt/render_video_t2.py [--voice en-IN-NeerjaExpressiveNeural] [--rate +4%] [--audio-only]

Steps: text-to-speech per beat (edge-tts) -> timeline -> PowerPoint entrance animations timed to each beat ->
PowerPoint CreateVideo (silent, 1080p) -> ffmpeg mux of the narration track.
Output: ppt/video/PipingFlow_Walkthrough.mp4, ppt/video/chapters.json
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import re
import subprocess
import time
import wave
from pathlib import Path

import edge_tts
import imageio_ffmpeg
import win32com.client

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "ppt" / "video"
AUD = OUT / "audio"
FF = imageio_ffmpeg.get_ffmpeg_exe()
SR = 24000
LEAD, PAUSE, TAIL = 0.3, 0.2, 0.8
CFG = {
    2: dict(src="PipingFlow_Video.pptx", script="script.json", wav="narration.wav", chapters="chapters.json",
            mp4="PipingFlow_Walkthrough.mp4",
            labels={"hook": "The hook", "idea": "The idea", "routes": "Three routes must agree", "twins": "Twin drawings",
                    "selftest": "We attack our own checker", "results": "Results"}),
    1: dict(src="Track1_Video.pptx", script="script_t1.json", wav="narration_t1.wav", chapters="chapters_t1.json",
            mp4="Track1_Walkthrough.mp4",
            labels={"hook": "One in five worked", "check": "The official check", "pipeline": "One command, six stages",
                    "example": "One task, start to finish", "mutation": "Planted bugs", "limits": "Honest gaps"}),
}
STEP = 0.55          # seconds between shapes of one beat that are named b<beat>s<k>_...


async def _tts(text, voice, rate, path):
    await edge_tts.Communicate(text, voice, rate=rate).save(str(path))


def speak(text, voice, rate):
    AUD.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(f"{voice}|{rate}|{text}".encode()).hexdigest()[:12]
    mp3, wav = AUD / f"{key}.mp3", AUD / f"{key}.wav"
    if not wav.exists():
        for attempt in range(3):
            try:
                asyncio.run(_tts(text, voice, rate, mp3))
                break
            except Exception as e:  # network hiccup
                print("tts retry", attempt, e)
                time.sleep(2)
        subprocess.run([FF, "-y", "-loglevel", "error", "-i", str(mp3), "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", str(wav)], check=True)
    with wave.open(str(wav)) as w:
        return wav, w.getnframes() / w.getframerate()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", default="en-IN-NeerjaExpressiveNeural")
    ap.add_argument("--rate", default="+20%")
    ap.add_argument("--audio-only", action="store_true")
    ap.add_argument("--res", type=int, default=1080)
    ap.add_argument("--track", type=int, default=2, choices=[1, 2])
    a = ap.parse_args()
    cfg = CFG[a.track]
    LABELS = cfg["labels"]

    script = json.loads((OUT / cfg["script"]).read_text(encoding="utf-8"))
    master = bytearray()
    t = 0.0
    plan = []                                   # per scene: start, duration, {beat: offset}
    sil = lambda sec: bytes(int(sec * SR) * 2)
    for sc in script:
        start, cur, offs = t, LEAD, {}
        buf = bytearray(sil(LEAD))
        for b in sc["beats"]:
            wav, dur = speak(b["say"], a.voice, a.rate)
            offs[b["n"]] = cur
            with wave.open(str(wav)) as w:
                buf += w.readframes(w.getnframes())
            buf += sil(PAUSE)
            cur += dur + PAUSE
        buf += sil(TAIL - PAUSE if TAIL > PAUSE else 0)
        dur_sc = len(buf) / 2 / SR
        master += buf
        plan.append({"id": sc["id"], "start": t, "dur": dur_sc, "offs": offs})
        t += dur_sc
    wav_path = OUT / cfg["wav"]
    with wave.open(str(wav_path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(bytes(master))
    print(f"narration: {t:.1f}s ({t / 60:.2f} min), {len(plan)} scenes")

    ch = [[f"{int(p['start']) // 60}:{int(p['start']) % 60:02d}", LABELS[p["id"]]] for p in plan if p["id"] in LABELS]
    (OUT / cfg["chapters"]).write_text(json.dumps(ch), encoding="utf-8")
    if a.audio_only:
        return

    # ---------------- PowerPoint: animations + silent video
    src = OUT / cfg["src"]
    anim = OUT / cfg["src"].replace(".pptx", "_anim.pptx")
    silent = OUT / f"silent_t{a.track}.mp4"
    silent.unlink(missing_ok=True)
    app = win32com.client.Dispatch("PowerPoint.Application")
    pres = app.Presentations.Open(str(src), False, False, False)
    try:
        for slide, p in zip(pres.Slides, plan):
            st = slide.SlideShowTransition
            st.EntryEffect = 0
            st.AdvanceOnClick = False
            st.AdvanceOnTime = True
            st.AdvanceTime = round(p["dur"], 2)
            seq = slide.TimeLine.MainSequence
            for shp in slide.Shapes:
                m = re.match(r"b(\d+)(?:s(\d+))?_", shp.name)
                if not m:
                    continue
                n = int(m.group(1))
                if n not in p["offs"]:
                    continue
                eff = seq.AddEffect(shp, 10, 0, 2)          # fade, with previous
                eff.Timing.TriggerDelayTime = max(0.0, p["offs"][n] - 0.12 + STEP * int(m.group(2) or 0))
                eff.Timing.Duration = 0.55
        pres.SaveCopyAs(str(anim))
        pres.CreateVideo(str(silent), True, 5, a.res, 30, 85)
        t0 = time.time()
        while True:
            stt = pres.CreateVideoStatus
            if stt == 3:
                break
            if stt == 4:
                raise RuntimeError("PowerPoint video export failed")
            if time.time() - t0 > 1800:
                raise RuntimeError("video export timed out")
            time.sleep(3)
    finally:
        pres.Close()
        app.Quit()
    time.sleep(2)
    out = OUT / cfg["mp4"]
    subprocess.run([FF, "-y", "-loglevel", "error", "-i", str(silent), "-i", str(wav_path), "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
                    "-movflags", "+faststart", "-shortest", str(out)], check=True)
    print("wrote", out, f"{out.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()



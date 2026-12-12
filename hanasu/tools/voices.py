#!/usr/bin/env python3
"""Make Hanasu's bundled audio: every line from spokenLines() in core.js, spoken by Open JTalk.

Plain audio files play reliably in an iPhone home-screen app, where the browser's own speech often stays silent.
Needs: pip install pyopenjtalk numpy, ffmpeg, and the HTS voices "Mei" and "Takumi" (CC BY 3.0, Nagoya Institute
of Technology, from the MMDAgent_Example-1.8 zip on sourceforge.net/projects/mmdagent) unpacked in VOICE_DIR.

    VOICE_DIR=/path/to/MMDAgent_Example-1.8/Voice python3 hanasu/tools/voices.py

Writes hanasu/snd/<key>-<voice>.m4a and hanasu/snd/index.json; only missing clips are made.
"""
import hashlib, json, os, subprocess, sys

import numpy as np
import pyopenjtalk
from pyopenjtalk.htsengine import HTSEngine

HERE = os.path.dirname(os.path.abspath(__file__))
APP = os.path.dirname(HERE)
OUT = os.path.join(APP, "snd")
VOICE_DIR = os.environ.get("VOICE_DIR", "")
# order matters: clip file names use these positions, so only ever append
VOICES = ["mei/mei_normal", "takumi/takumi_normal", "mei/mei_happy", "takumi/takumi_happy", "mei/mei_bashful"]
STAFF = 1  # the café staff (a man in the photo)


def lines():
    js = "import {spokenLines} from './core.js'; console.log(JSON.stringify(spokenLines()))"
    return json.loads(subprocess.run(["node", "--input-type=module", "-e", js], cwd=APP, check=True,
                                     capture_output=True, text=True).stdout)


def main():
    if not os.path.isdir(VOICE_DIR):
        sys.exit("set VOICE_DIR to the MMDAgent Voice folder")
    os.makedirs(OUT, exist_ok=True)
    engines = {}
    clips = {}
    made = 0
    for item in lines():
        text = item["text"]
        key = hashlib.sha1(text.encode()).hexdigest()[:10]
        which = list(range(len(VOICES))) if item["set"] == "all" else [STAFF]
        clips[text] = [key, which]
        labels = None
        for v in which:
            path = os.path.join(OUT, f"{key}-{v}.m4a")
            if os.path.exists(path):
                continue
            if labels is None:
                labels = pyopenjtalk.extract_fullcontext(text)
            if v not in engines:
                engines[v] = HTSEngine(os.path.join(VOICE_DIR, VOICES[v] + ".htsvoice").encode())
            e = engines[v]
            e.set_speed(0.95)
            x = e.synthesize(labels)
            e.refresh()
            x = x / max(1.0, np.abs(x).max()) * 0.9 * 32767 if np.abs(x).max() > 0 else x
            pcm = x.astype(np.int16).tobytes()
            sr = e.get_sampling_frequency()
            subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "s16le", "-ar", str(sr), "-ac", "1", "-i", "-",
                            "-af", "silenceremove=start_periods=1:start_threshold=-50dB,apad=pad_dur=0.15",
                            "-ar", "24000", "-c:a", "aac", "-b:a", "40k", "-movflags", "+faststart", path],
                           input=pcm, check=True)
            made += 1
    with open(os.path.join(OUT, "index.json"), "w", encoding="utf-8") as f:
        json.dump({"voices": VOICES, "clips": clips}, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{len(clips)} lines, {made} new clips")


if __name__ == "__main__":
    main()

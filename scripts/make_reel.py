"""Render one "Guess it!" Reel (1080x1920, 10 s, with music and sound effects) starring Pip & Pop.

The story, built to be watched to the end and rewatched:
  0.0 s  hook: "Can you guess it in Spanish?" and the picture pops in
  1.2 s  Pip makes a silly guess ("a woof-burger?")
  3.0 s  buzzer and a big NOPE! stamp
  3.6 s  3, 2, 1 countdown: "Say it before Pop does!"
  6.0 s  Pop reveals the real word with confetti and a ding
  7.0 s  a playful tip, then the product band ("Link in bio")
Everything is CSS animation, rendered frame by frame with Playwright, then muxed with ffmpeg.
The music is synthesised here (original, no licence needed).
Usage: python scripts/make_reel.py <entry-id> [...]   (entries from reels/bank.json)
Outputs instagram/reels/<id>.mp4 and instagram/reels/<id>-cover.jpg.
"""
import html
import json
import os
import random
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "reels" / "assets"
OUT = ROOT / "instagram" / "reels"
FPS, SECONDS, RATE = 30, 10, 44100

PACK = {
    "first-50-words-es": "First 50 Words Spanish flashcards",
    "first-50-words-he": "First 50 Words Hebrew flashcards",
    "christmas-pack-es": "Spanish Christmas Fun Pack",
    "christmas-pack-fr": "French Christmas Fun Pack",
    "valentines-pack-es": "Spanish Valentine's Fun Pack",
    "valentines-pack-fr": "French Valentine's Fun Pack",
    "valentine-cards-es": "Spanish Valentine Cards",
    "purim-pack": "Purim Fun Pack",
    "hanukkah-pack": "Hanukkah Fun Pack",
}
THEMES = [  # background, hook colour, text colour, band colour
    ("var(--navy)", "var(--gold)", "#fff", "var(--coral)"),
    ("var(--sky-soft)", "var(--coral)", "var(--navy)", "var(--navy)"),
    ("#FDEBD3", "var(--coral)", "var(--navy)", "var(--navy)"),
]
HOOKS = ["Can you guess it in %s?", "Quick! Say it in %s!", "Do you know this in %s?", "Beat Pop! Say it in %s"]
EVENTS = {"card": 0.3, "pip": 1.2, "nope": 3.0, "ticks": (3.6, 4.4, 5.2), "reveal": 6.0, "tip": 7.1, "band": 7.7}

CSS = """
html, body { width: 1080px; height: 1920px; overflow: hidden; margin: 0; }
body { background: %(bg)s; font-family: "Fredoka", sans-serif; position: relative; }
.he { font-family: "Fredoka"; direction: rtl; unicode-bidi: isolate; }
.quiz { position: absolute; top: 120px; left: 0; right: 0; text-align: center; font-size: 44px; font-weight: 600; letter-spacing: 3px;
        color: %(fg)s; opacity: .85; animation: drop .5s both; }
.hook { position: absolute; top: 180px; left: 60px; right: 60px; text-align: center; font-size: %(hsize)dpx; font-weight: 700; color: %(hook)s;
        line-height: 1.05; text-wrap: balance; animation: drop .6s .1s cubic-bezier(.3,1.5,.6,1) both, nudge 1.2s 1s ease-in-out 2; }
.card { position: absolute; top: 400px; left: 300px; width: 480px; height: 480px; background: #fff; border-radius: 56px;
        box-shadow: 0 28px 60px rgba(20,25,50,.25); display: flex; align-items: center; justify-content: center;
        animation: pop .7s .3s cubic-bezier(.3,1.6,.5,1) both, jump .5s 6.0s ease-out both; }
.card svg { width: 320px; height: 320px; animation: wiggle 1.4s 1s ease-in-out infinite; }
.qm { position: absolute; top: 360px; right: 230px; font-size: 150px; font-weight: 700; color: var(--coral); transform: rotate(14deg);
      animation: pop .5s .9s cubic-bezier(.3,1.6,.5,1) both, out .3s 5.8s both; }
.b { position: absolute; width: 470px; min-height: 230px; box-sizing: border-box; padding: 26px 24px 30px; border: 6px solid var(--navy);
     border-radius: 46px; text-align: center; display: flex; flex-direction: column; justify-content: center; }
.b small { display: block; font-size: 36px; font-weight: 500; color: var(--navy); opacity: .8; }
.b strong { display: block; font-weight: 700; color: var(--navy); line-height: 1.08; margin-top: 6px; }
.b em { display: block; font-style: normal; font-family: "Rubik"; font-size: 34px; color: var(--navy); margin-top: 8px; }
.pip { left: 40px; top: 940px; background: var(--gold); animation: inL .6s 1.2s cubic-bezier(.3,1.5,.6,1) both, shake .5s 3.0s both; }
.pip strong { font-size: %(gsize)dpx; }
.pop { right: 40px; top: 940px; background: var(--sky); animation: inR .6s 6.0s cubic-bezier(.3,1.5,.6,1) both; }
.pop strong { font-size: %(wsize)dpx; animation: beat .45s 6.6s ease-in-out 3; }
.nope { position: absolute; left: 130px; top: 1190px; padding: 2px 34px; border: 12px solid #E5483B; color: #E5483B; border-radius: 30px;
        font-size: 88px; font-weight: 700; background: rgba(255,255,255,.92); transform: rotate(-10deg);
        animation: stamp .35s 3.0s cubic-bezier(.2,1.4,.5,1) both, gone .3s 6.8s both; }
.count { position: absolute; right: 135px; top: 950px; width: 260px; height: 260px; border-radius: 50%%; background: #fff;
         border: 10px solid var(--coral); display: flex; align-items: center; justify-content: center; font-size: 170px; font-weight: 700;
         color: var(--coral); opacity: 0; }
.c3 { animation: tick .8s 3.6s both; } .c2 { animation: tick .8s 4.4s both; } .c1 { animation: tick .8s 5.2s both; }
.say { position: absolute; top: 1310px; left: 0; right: 0; text-align: center; font-size: 54px; font-weight: 600; color: %(fg)s;
       animation: flash 2.5s 3.5s both; }
.mascot { position: absolute; left: 40px; top: 1280px; width: 330px; animation: bounce .7s ease-in-out infinite alternate, fadein .4s 7.1s both; }
.tip { position: absolute; top: 1290px; left: 400px; right: 50px; text-wrap: balance; font-size: 50px; font-weight: 600; color: %(fg)s;
       line-height: 1.2; animation: fade .6s 7.1s ease-out both; }
.band { position: absolute; left: 50px; right: 50px; top: 1580px; min-height: 120px; background: %(band)s; border-radius: 60px; padding: 0 30px;
        display: flex; align-items: center; justify-content: center; gap: 24px; animation: up .6s 7.7s cubic-bezier(.3,1.4,.6,1) both; }
.cta { background: var(--cream); color: var(--navy); border-radius: 99px; padding: 12px 28px; font-size: 36px; font-weight: 600; text-align: center; }
.brand { color: #fff; font-size: 34px; font-weight: 600; white-space: nowrap; }
.cf { position: absolute; left: 530px; top: 640px; width: 22px; height: 34px; border-radius: 6px; opacity: 0;
      animation: burst 1.6s 6.0s cubic-bezier(.15,.7,.4,1) both; }
@keyframes drop { from { opacity: 0; transform: translateY(-70px); } }
@keyframes nudge { 50%% { transform: scale(1.06); } }
@keyframes pop { from { transform: scale(0); } }
@keyframes out { to { opacity: 0; transform: scale(0) rotate(14deg); } }
@keyframes jump { 40%% { transform: scale(1.12); } }
@keyframes wiggle { 0%%, 100%% { transform: rotate(-5deg); } 50%% { transform: rotate(5deg); } }
@keyframes inL { from { opacity: 0; transform: translateX(-560px) rotate(-20deg); } to { transform: rotate(-3deg); } }
@keyframes inR { from { opacity: 0; transform: translateX(560px) rotate(20deg); } to { transform: rotate(3deg); } }
@keyframes shake { 0%%, 100%% { transform: rotate(-3deg); } 20%% { transform: translateX(-22px) rotate(-6deg); }
                   40%% { transform: translateX(20px) rotate(1deg); } 60%% { transform: translateX(-14px) rotate(-5deg); } 80%% { transform: translateX(8px) rotate(-2deg); } }
@keyframes stamp { from { opacity: 0; transform: scale(3) rotate(-10deg); } to { opacity: 1; transform: scale(1) rotate(-10deg); } }
@keyframes gone { to { opacity: 0; transform: scale(.6) rotate(-10deg); } }
@keyframes tick { 0%% { opacity: 0; transform: scale(.3); } 20%% { opacity: 1; transform: scale(1.1); } 35%% { transform: scale(1); }
                  85%% { opacity: 1; } 100%% { opacity: 0; transform: scale(.9); } }
@keyframes flash { 0%% { opacity: 0; transform: translateY(20px); } 10%%, 90%% { opacity: 1; transform: none; } 100%% { opacity: 0; } }
@keyframes beat { 50%% { transform: scale(1.12); } }
@keyframes bounce { from { transform: translateY(0) rotate(-2deg); } to { transform: translateY(-30px) rotate(2deg); } }
@keyframes fadein { from { opacity: 0; } }
@keyframes fade { from { opacity: 0; transform: translateY(30px); } }
@keyframes up { from { opacity: 0; transform: translateY(200px); } }
@keyframes burst { 0%% { opacity: 1; transform: translate(0, 0) rotate(0); }
                   100%% { opacity: 0; transform: translate(var(--x), var(--y)) rotate(var(--r)); } }
"""


def is_rtl(text):
    return any("\u0590" <= ch <= "\u05FF" for ch in text)


def esc(text):
    t = html.escape(text)
    return f'<span class="he">{t}</span>' if is_rtl(text) else t


def confetti(rng):
    colors = ["var(--gold)", "var(--coral)", "var(--sky)", "#4FAE5C", "#fff", "#B98AE0"]
    out = []
    for _ in range(46):
        x, y, r = rng.randint(-520, 520), rng.randint(-560, 700), rng.randint(-720, 720)
        out.append(f'<i class="cf" style="--x:{x}px;--y:{y}px;--r:{r}deg;background:{rng.choice(colors)}"></i>')
    return "".join(out)


def reel_html(e, symbols):
    rng = random.Random(e["id"])
    bg, hook_c, fg, band = rng.choice(THEMES)
    hook = rng.choice(HOOKS) % e["lang"]
    prod = symbols[e["product"]]
    sym = prod["symbols"][e["symbol"]]
    longest = len(e["other"])
    wsize = 92 if longest <= 7 else 76 if longest <= 11 else 62 if longest <= 15 else 50
    gsize = 60 if len(e["guess"]) <= 14 else 50 if len(e["guess"]) <= 22 else 42
    style = CSS % dict(bg=bg, hook=hook_c, fg=fg, band=band, wsize=wsize, gsize=gsize, hsize=96 if len(hook) <= 26 else 84)
    pack = PACK[e["product"]]
    css_href = (ASSETS / "brand.css").as_uri()
    mascot = (ASSETS / "pip-pop.svg").as_uri()
    return f"""<!doctype html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="{css_href}"><style>{prod['root']}{style}</style></head><body>
<div class="quiz">PIP &amp; POP QUIZ</div>
<div class="hook">{html.escape(hook)}</div>
<div class="card"><svg viewBox="{sym['viewBox']}"><g style="stroke:var(--line);stroke-width:2.6px;stroke-linejoin:round;stroke-linecap:round">{sym['body']}</g></svg></div>
<div class="qm">?</div>
<div class="b pip"><small>Pip guesses</small><strong>{html.escape(e['guess'])}?</strong></div>
<div class="nope">NOPE!</div>
<div class="count c3">3</div><div class="count c2">2</div><div class="count c1">1</div>
<div class="say">Say it before Pop does!</div>
<div class="b pop"><small>Pop says</small><strong>{esc(e['other'])}</strong><em>{html.escape(e['say'])}</em></div>
{confetti(rng)}
<img class="mascot" src="{mascot}">
<div class="tip">{esc(e['tip'])}</div>
<div class="band"><span class="cta">{html.escape(pack)}</span><span class="brand">Link in bio</span></div>
</body></html>"""


def soundtrack(path, seed):
    """Bouncy marimba loop (C major, 120 bpm) plus a pop, buzzer, three ticks and a ding chord on the story beats."""
    a = np.zeros(SECONDS * RATE)
    rng = np.random.default_rng(seed)

    def put(seg, start):
        i = int(start * RATE); seg = seg[: len(a) - i]; a[i:i + len(seg)] += seg

    def tone(freq, dur, vol, decay=6.0, bright=0.35):
        t = np.arange(int(dur * RATE)) / RATE
        return vol * (np.sin(2 * np.pi * freq * t) + bright * np.sin(2 * np.pi * freq * 4 * t) * np.exp(-t * 18)) * np.exp(-t * decay)

    scale = [261.63, 293.66, 329.63, 392.0, 440.0, 523.25]
    bass = [130.81, 174.61, 196.0, 130.81]
    melody = [rng.choice(scale) for _ in range(8)]
    for k in range(int(SECONDS / 0.5)):
        quiet = 0.55 if 2.9 <= k * 0.5 < 6.0 else 1.0   # music ducks under the buzzer and countdown
        put(tone(melody[k % 8] if k % 4 != 3 else scale[-1], 0.45, 0.16 * quiet), k * 0.5)
        if k % 2 == 0: put(tone(bass[(k // 4) % 4], 0.9, 0.14 * quiet), k * 0.5)
    t = np.arange(int(0.12 * RATE)) / RATE
    chirp = 0.35 * np.sin(2 * np.pi * (900 - 3500 * t) * t) * np.exp(-t * 30)
    for s in (EVENTS["card"], EVENTS["pip"], EVENTS["tip"], EVENTS["band"]): put(chirp, s)
    t = np.arange(int(0.45 * RATE)) / RATE   # buzzer: low square wave
    put(0.22 * np.sign(np.sin(2 * np.pi * 140 * t)) * np.minimum(1, (0.45 - t) * 12), EVENTS["nope"])
    for s in EVENTS["ticks"]: put(tone(1568, 0.12, 0.3, decay=40, bright=0), s)
    for i, f in enumerate((523.25, 659.25, 783.99, 1046.5)):   # ding: rising C major arpeggio
        put(tone(f, 1.2, 0.2, decay=3, bright=0.5), EVENTS["reveal"] + i * 0.06)
    fade = np.ones_like(a); f = int(0.7 * RATE); fade[-f:] = np.linspace(1, 0, f)
    pcm = np.int16(np.clip(a * fade, -1, 1) * 32767 * 0.85)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(pcm.tobytes())


def render(page, e, symbols, tmp):
    src = Path(tmp) / f"{e['id']}.html"
    src.write_text(reel_html(e, symbols), encoding="utf-8")
    page.goto(src.as_uri())
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(300)
    frames = Path(tmp) / e["id"]; frames.mkdir()
    for f in range(FPS * SECONDS):
        page.evaluate("t => document.getAnimations().forEach(a => { a.pause(); a.currentTime = t; })", f * 1000 / FPS)
        page.screenshot(path=str(frames / f"{f:04d}.jpg"), type="jpeg", quality=90)
    audio = Path(tmp) / f"{e['id']}.wav"
    soundtrack(audio, seed=sum(map(ord, e["id"])))
    OUT.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", str(frames / "%04d.jpg"), "-i", str(audio),
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-profile:v", "high", "-crf", "21", "-r", str(FPS),
                    "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-shortest", "-movflags", "+faststart",
                    str(OUT / f"{e['id']}.mp4")], check=True)
    # cover: the reveal moment, so the grid shows the word
    (OUT / f"{e['id']}-cover.jpg").write_bytes((frames / f"{int(FPS * 8.5):04d}.jpg").read_bytes())


def render_all(entries):
    from playwright.sync_api import sync_playwright
    symbols = json.loads((ASSETS / "symbols.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROMIUM") or None)
        page = browser.new_page(viewport={"width": 1080, "height": 1920})
        for e in entries:
            render(page, e, symbols, tmp)
            print("reel", e["id"])
        browser.close()


if __name__ == "__main__":
    bank = {e["id"]: e for e in json.loads((ROOT / "reels" / "bank.json").read_text(encoding="utf-8"))["entries"]}
    render_all([bank[i] for i in sys.argv[1:]])

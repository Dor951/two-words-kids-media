"""Reels autopilot: keep the Instagram schedule filled with one Reel a day, with no manual step.

For each of the next --days days that has nothing scheduled, it picks the next unused entry
from reels/bank.json (seasonal entries inside their since/until window first, then evergreen
words, alternating languages), renders it with make_reel.py, writes a caption and appends it to
instagram/schedule.json at 17:00 UTC. Used entries are logged in reels/used.json.
The instagram-post workflow then publishes it as usual.
Stop it any time by setting "autopilot": false in reels/bank.json; skip one Reel by adding "hold" to it in the schedule.
Usage: python scripts/reels_autopilot.py [--days 7] [--dry-run]
"""
import argparse
import datetime
import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCHEDULE = ROOT / "instagram" / "schedule.json"
BANK = ROOT / "reels" / "bank.json"
USED = ROOT / "reels" / "used.json"
POST_TIME = "17:00"

OPENERS = ["Pip & Pop quiz time! 🧠", "Can your kid beat the countdown? ⏱️", "Guess it before Pop does! 👀",
           "Poor Pip. Can you do better? 😅"]
PITCH = {
    "first-50-words-es": "Our First 50 Words Spanish flashcards have 50 picture cards with easy pronunciation on every card. Print at home in minutes.",
    "first-50-words-he": "Our First 50 Words Hebrew flashcards have 50 picture cards with nikud and easy pronunciation on every card. Print at home in minutes.",
    "christmas-pack-es": "Last-minute Christmas fun: our Spanish Christmas Fun Pack is an instant download. Print it tonight.",
    "christmas-pack-fr": "Last-minute Christmas fun: our French Christmas Fun Pack is an instant download. Print it tonight.",
    "valentines-pack-es": "Our Spanish Valentine's Day Fun Pack has counting, word cards, bingo and a card to color. Print at home.",
    "valentines-pack-fr": "Our French Valentine's Day Fun Pack has counting, word cards, bingo and a card to color. Print at home.",
    "valentine-cards-es": "Our Spanish Valentine Cards are 24 bilingual cards to print, sign and share with the class.",
    "purim-pack": "Our Purim Fun Pack (Hebrew and English) has word cards, games and mishloach manot tags. Print at home.",
    "hanukkah-pack": "Our Hanukkah Fun Pack (Hebrew and English) is an instant download. Print it tonight.",
}
TAGS = {
    "Spanish": "#spanishforkids #learnspanish #bilingualkids #raisingbilingualkids #spanishfortoddlers #kidsprintables #homeschoolspanish #duallanguage",
    "Hebrew": "#hebrewforkids #learnhebrew #jewishkids #bilingualkids #hebrewschool #jewishparenting #kidsprintables #ivrit",
    "French": "#frenchforkids #learnfrench #bilingualkids #raisingbilingualkids #frenchimmersion #kidsprintables #homeschoolfrench #fle",
}


def load(path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def save(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def caption(e):
    rng = random.Random(e["id"] + "caption")
    return (f"{rng.choice(OPENERS)}\n\n"
            f"Pip guessed {e['guess']}. Nope! 😂 In {e['lang']} it's {e['other']} ({e['say']}).\n\n"
            f"{e['tip']}\n\n"
            f"Did your little one beat Pop? Comment 🏆 if yes, or 🙈 if you were as wrong as Pip!\n\n"
            f"{PITCH[e['product']]} Link in bio.\n\n"
            f"{TAGS[e['lang']]} #pipandpop #twowordskids")


def in_window(e, day):
    return e.get("since", "0000") <= day <= e.get("until", "9999")


def pick(entries, used, day, last):
    free = [e for e in entries if e["id"] not in used and in_window(e, day)]
    seasonal = [e for e in free if "until" in e or "since" in e]
    evergreen = [e for e in free if e not in seasonal]
    urgent = [e for e in seasonal if e.get("until", "9999") <= (datetime.date.fromisoformat(day) + datetime.timedelta(days=len(seasonal))).isoformat()]
    if urgent: return urgent[0]   # a holiday is about to end and its words would go unused
    if seasonal and (not last or last.get("kind") != "seasonal"): return seasonal[0]
    if evergreen:
        other = [e for e in evergreen if not last or e["lang"] != last.get("lang")]
        return (other or evergreen)[0]
    return seasonal[0] if seasonal else None


def plan(days, today):
    bank = load(BANK, {"entries": []})
    if bank.get("autopilot") is False: print("autopilot is off in reels/bank.json"); return [], None
    sched = load(SCHEDULE, {"posts": []})
    used = load(USED, [])
    taken = {p["date"] for p in sched["posts"] if not p.get("hold")}
    used_ids = {u["id"] for u in used}
    last = used[-1] if used else None
    picks = []
    for k in range(days):
        day = (today + datetime.timedelta(days=k)).isoformat()
        if day in taken: continue
        e = pick(bank["entries"], used_ids, day, last)
        if not e: print("bank is empty for", day); break
        used_ids.add(e["id"])
        last = {"id": e["id"], "lang": e["lang"], "kind": "seasonal" if ("until" in e or "since" in e) else "evergreen", "date": day}
        picks.append((day, e, last))
    return picks, (sched, used)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    now = datetime.datetime.now(datetime.timezone.utc)
    # today's slot is only worth filling if there is still time to render and post it
    today = now.date() if now.hour < 15 else now.date() + datetime.timedelta(days=1)
    picks, state = plan(args.days, today)
    for day, e, _ in picks: print(day, e["id"], "|", e["lang"], e["other"])
    if args.dry_run or not picks: return
    from make_reel import render_all
    render_all([e for _, e, _ in picks])
    sched, used = state
    for day, e, rec in picks:
        sched["posts"].append({"id": f"reel-{e['id']}", "type": "reel", "date": day, "time_utc": POST_TIME,
                               "video": f"instagram/reels/{e['id']}.mp4", "cover": f"instagram/reels/{e['id']}-cover.jpg",
                               "caption": caption(e), "autopilot": True})
        used.append(rec)
    sched["posts"].sort(key=lambda p: (p["date"], p.get("time_utc", POST_TIME)))
    save(SCHEDULE, sched)
    save(USED, used)
    print("scheduled", len(picks), "reels")


if __name__ == "__main__":
    main()

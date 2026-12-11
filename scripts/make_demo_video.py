#!/usr/bin/env python3
"""Build a silent, captioned demo video from the real local run.

Inputs : e2e_output.txt (from scripts/e2e_local.sh), demo/shots/*.png (from CAPTURE=1), test_output.txt
Outputs: demo/slides/*.png, demo/hearthboard_demo.mp4, demo/hearthboard_demo.srt
Env    : REPO_URL, REALM_PATH (shown on the last slide; placeholders until Mohamed approves a repo and a deploy)
No voice, no face. Needs Pillow and ffmpeg.
"""
import os, re, subprocess, sys
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "demo")
SL = os.path.join(DEMO, "slides")
os.makedirs(SL, exist_ok=True)
W, H = 1280, 720
BG, FG, ACC, DIM = (18, 22, 28), (230, 235, 240), (88, 196, 140), (140, 150, 160)
SANS = "/usr/share/fonts/truetype/sand-box/google/Geist/Geist-VariableFont_wght.ttf"
MONO = "/usr/share/fonts/truetype/sand-box/google/Geist Mono/GeistMono-VariableFont_wght.ttf"
if not os.path.exists(MONO):
    MONO = "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"
if not os.path.exists(SANS):
    SANS = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
def F(p, s): return ImageFont.truetype(p, s)

REPO_URL = os.environ.get("REPO_URL", "[repo url, added at submission]")
REALM_PATH = os.environ.get("REALM_PATH", "[testnet realm path, added at submission]")

def wrap(draw, text, font, maxw):
    words, lines, cur = text.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=font) <= maxw: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines

def caption_bar(img, text):
    d = ImageDraw.Draw(img)
    f = F(SANS, 30)
    lines = wrap(d, text, f, W - 120)
    h = 28 + 42 * len(lines)
    d.rectangle([0, H - h, W, H], fill=(0, 0, 0))
    y = H - h + 14
    for l in lines:
        d.text((60, y), l, font=f, fill=(255, 255, 255)); y += 42

def slide_title(name, title, sub, caption):
    img = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(img)
    d.text((80, 200), title, font=F(SANS, 78), fill=FG)
    d.text((80, 310), sub, font=F(SANS, 36), fill=ACC)
    caption_bar(img, caption); img.save(f"{SL}/{name}.png")

def slide_bullets(name, title, bullets, caption):
    img = Image.new("RGB", (W, H), BG); d = ImageDraw.Draw(img)
    d.text((80, 70), title, font=F(SANS, 54), fill=ACC)
    y = 170
    for b in bullets:
        for i, l in enumerate(wrap(d, b, F(SANS, 38), W - 220)):
            d.text((80 if i else 80, y), ("-  " if i == 0 else "   ") + l, font=F(SANS, 38), fill=FG); y += 52
        y += 14
    caption_bar(img, caption); img.save(f"{SL}/{name}.png")

def slide_terminal(name, lines, caption, title="local gnodev + gnokey"):
    img = Image.new("RGB", (W, H), (12, 14, 18)); d = ImageDraw.Draw(img)
    d.rectangle([0, 0, W, 44], fill=(32, 36, 44)); d.text((20, 9), title, font=F(SANS, 22), fill=DIM)
    f = F(MONO, 22); y = 62
    for l in lines:
        col = FG
        if l.startswith("$"): col = ACC
        elif "ABORT" in l: col = (240, 130, 110)
        elif "-> OK" in l or "check OK" in l: col = (130, 210, 150)
        elif l.strip().startswith("balances"): col = (240, 200, 110)
        for i, part in enumerate(wrap(d, l, f, W - 60)):
            d.text((24, y), part, font=f, fill=col); y += 29
    caption_bar(img, caption); img.save(f"{SL}/{name}.png")

def slide_shot(name, shot, caption):
    src = Image.open(os.path.join(DEMO, "shots", shot)).convert("RGB")
    scale = min(W / src.width, (H - 100) / src.height)
    src = src.resize((int(src.width * scale), int(src.height * scale)))
    img = Image.new("RGB", (W, H), (245, 245, 245)); img.paste(src, ((W - src.width) // 2, 0))
    caption_bar(img, caption); img.save(f"{SL}/{name}.png")

# ---- parse real transcript into steps
steps = []  # (scenario, cmd, result)
scen = ""
cmd = None
for line in open(os.path.join(ROOT, "e2e_output.txt")).read().splitlines():
    if line.startswith("===="): scen = line.strip("= ").strip()
    elif line.startswith("$ gnokey maketx call"):
        m = re.search(r"-func (\w+) (.*) \[as (\w+)\]", line)
        fn, rest, who = m.group(1), m.group(2), m.group(3)
        rest = rest.replace("\\ ", " ").replace("\\,", ",")
        rest = re.sub(r"g1[a-z0-9]{38}", lambda x: x.group(0)[:7] + "...", rest)
        cmd = f"$ {who}: {fn} {rest}".strip()
    elif cmd and line.strip().startswith("->"):
        steps.append((scen, cmd, line.strip())); cmd = None
def pick(prefix, funcs=None, n=99):
    out = []
    for s, c, r in steps:
        if s.startswith(prefix) and (funcs is None or any(f" {f} " in c + " " for f in funcs)):
            out += [c[:118], "   " + r[:110]]
    return out[: n * 2]

slides = []  # (png name, seconds, caption)
slide_title("01", "Hearthboard", "an escrow bounty board for Gno.land",
            "Hearthboard: a bounty board where the realm itself holds the money until the work is accepted.")
slides.append(("01", 6, "Hearthboard: a bounty board where the realm itself holds the money until the work is accepted."))
slide_bullets("02", "The problem and the fix",
    ["Small bounties are paid on trust: posters vanish, workers vanish.",
     "Post locks GNOT in the realm. Approve pays the worker. Cancel refunds the poster.",
     "Reject with a reason, Finalize after a silent poster, optional arbiter for disputes."],
    "Escrow rules live in the realm, so neither side has to trust the other.")
slides.append(("02", 8, "Escrow rules live in the realm, so neither side has to trust the other."))
a = pick("Scenario A", n=8)
slide_terminal("03", a, "Post with 5 GNOT escrowed. The poster cannot claim, a stranger cannot submit, the worker cannot approve.")
slides.append(("03", 11, "Post locks 5 GNOT. The poster cannot claim, a stranger cannot submit, the worker cannot approve."))
slide_shot("04", "01_board.png", "The board in gnoweb: tags, status, reward and deadline, newest first, paginated.")
slides.append(("04", 6, "The board in gnoweb: tags, status, reward and deadline, newest first, paginated."))
slide_shot("05", "02_filter_docs.png", "Filter by tag or status through plain links. No frontend needed.")
slides.append(("05", 5, "Filter by tag or status through plain links. No frontend needed."))
slide_shot("06", "03_bounty_paid.png", "Every bounty has a page with its full history and the next valid steps.")
slides.append(("06", 6, "Every bounty has a page with its full history and the next valid steps."))
b = pick("Scenario B", n=6)
slide_terminal("07", b, "Reject with a reason: the worker fixes and resubmits, then the poster approves.")
slides.append(("07", 8, "Reject with a reason: the worker fixes and resubmits, then the poster approves."))
dsp = pick("Scenario C", n=8)
slide_terminal("08", dsp, "Refunds: cancel an unclaimed bounty, or after a missed deadline. A second cancel is refused.")
slides.append(("08", 9, "Refunds: cancel an unclaimed bounty, or after a missed deadline. A second cancel is refused."))
dd = pick("Scenario D", n=8)
slide_terminal("09", dd, "Disputes freeze the escrow. Only the named arbiter can rule, once.")
slides.append(("09", 9, "Disputes freeze the escrow. Only the named arbiter can rule, once."))
slide_shot("10", "05_worker_profile.png", "Reputation lives on chain: completed jobs, GNOT earned, rejections, abandoned claims.")
slides.append(("10", 6, "Reputation lives on chain: completed jobs, GNOT earned, rejections, abandoned claims."))
tl = ["$ gno test -v ."]
tp = os.path.join(ROOT, "test_output.txt")
if os.path.exists(tp):
    tl += [l.split(" (")[0] for l in open(tp).read().splitlines() if l.startswith("--- PASS") or l.startswith("ok")][:19]
slide_terminal("11", tl, "Tests cover permissions, deadlines, disputes and an accounting invariant checked after every step.", "gno test")
slides.append(("11", 8, "Tests cover permissions, deadlines, disputes and an accounting invariant checked after every step."))
slide_title("12", "Hearthboard", REPO_URL, "Open source. Built for Gno.land. Thanks for watching.")
_img = Image.open(f"{SL}/12.png"); ImageDraw.Draw(_img).text((80, 370), REALM_PATH, font=F(SANS, 36), fill=ACC); _img.save(f"{SL}/12.png")
slides.append(("12", 5, "Open source. Built for Gno.land. Thanks for watching."))

# ---- video + srt
lst = os.path.join(SL, "concat.txt")
with open(lst, "w") as f:
    for n, sec, _ in slides:
        f.write(f"file '{n}.png'\nduration {sec}\n")
    f.write(f"file '{slides[-1][0]}.png'\n")
out = os.path.join(DEMO, "hearthboard_demo.mp4")
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                "-vf", "fps=10,format=yuv420p", "-movflags", "+faststart", out], check=True)
def ts(t):
    h, m, s = int(t // 3600), int(t % 3600 // 60), t % 60
    return f"{h:02d}:{m:02d}:{int(s):02d},{int((s % 1) * 1000):03d}"
t = 0.0
with open(os.path.join(DEMO, "hearthboard_demo.srt"), "w") as f:
    for i, (n, sec, cap) in enumerate(slides, 1):
        f.write(f"{i}\n{ts(t)} --> {ts(t + sec)}\n{cap}\n\n"); t += sec
print("video seconds:", t, "->", out)

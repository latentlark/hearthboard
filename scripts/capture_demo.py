#!/usr/bin/env python3
"""Take screenshots of the local gnoweb pages (localhost only).
usage: capture_demo.py BASE_URL OUT_DIR POSTER_ADDR WORKER_ADDR
"""
import os, sys
from playwright.sync_api import sync_playwright

base, out, poster, worker = sys.argv[1:5]
os.makedirs(out, exist_ok=True)
R = "/r/g1mfz697cv7jsysms42gfgklsrjrgszj0x3wx52y/hearthboard"
pages = [
    ("01_board", R),
    ("02_filter_docs", R + "?tag=docs"),
    ("02b_open_only", R + "?status=open"),
    ("03b_bounty_in_progress", R + ":7"),
    ("03_bounty_paid", R + ":1"),
    ("04_bounty_refunded_after_dispute", R + ":5"),
    ("05_worker_profile", R + ":profile/" + worker),
    ("06_tags", R + ":tags"),
    ("07_about", R + ":about"),
]
with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome", headless=True)
    pg = b.new_page(viewport={"width": 1280, "height": 860})
    for name, path in pages:
        pg.goto(base + path, wait_until="networkidle")
        pg.screenshot(path=os.path.join(out, name + ".png"))
        print("  saved", name, pg.title())
    b.close()

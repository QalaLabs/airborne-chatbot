"""Playwright check: no horizontal overflow at common mobile widths. Usage: python tests/eval/mobile_overflow.py http://localhost:8000"""
import sys

from playwright.sync_api import sync_playwright

url = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
bad = []
with sync_playwright() as p:
    b = p.chromium.launch()
    for w, h in [(375, 667), (390, 844), (412, 915)]:
        pg = b.new_page(viewport={"width": w, "height": h})
        pg.goto(url); pg.wait_for_timeout(800)
        pg.click(".airborne-launcher"); pg.wait_for_timeout(500)
        over = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        win = pg.evaluate("(()=>{const r=document.querySelector('.airborne-widget-window').getBoundingClientRect();return r.right-innerWidth})()")
        print(w, "page overflow px:", over, "widget overflow px:", win)
        if over > 0 or win > 0: bad.append(w)
    b.close()
sys.exit(1 if bad else 0)

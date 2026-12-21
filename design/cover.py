"""Purpose: photograph cover.html into docs/cover.png for the README.

Usage: python design/cover.py
Needs Playwright and internet for the title font.
"""
import re
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parent/"docs"/"cover.png"


def main():
   """Purpose: draw the cover with the dragon of bloo.html."""
   script = re.search(r"<script>(.*)</script>",
                      (HERE/"bloo.html").read_text(encoding="utf-8"), re.S)
   with sync_playwright() as tool:
      browser = tool.chromium.launch(channel="msedge")
      page = browser.new_page(viewport={"width": 1600, "height": 800})
      page.goto((HERE/"cover.html").as_uri(), wait_until="networkidle")
      page.add_script_tag(content=script[1])
      page.evaluate("draw()")
      page.evaluate("document.fonts.ready")
      page.wait_for_timeout(500)
      page.screenshot(path=str(OUTPUT))
      browser.close()
   print(f"{OUTPUT.stat().st_size//1024} KB")


if __name__ == "__main__":
   main()

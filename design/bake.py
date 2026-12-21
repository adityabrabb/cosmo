"""Purpose: turn the drawings in bloo.html into handsfree/bloo.npz.

Usage: python design/bake.py
Only needed after changing a drawing. Needs Playwright, Pillow and internet
for the title font; the app itself needs none of them.
"""
import io
from pathlib import Path

import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
OUTPUT = HERE.parent/"handsfree"/"bloo.npz"


def main():
   """Purpose: photograph every frame at twice its size."""
   frames = {}
   with sync_playwright() as tool:
      browser = tool.chromium.launch(channel="msedge")
      page = browser.new_page(viewport={"width": 940, "height": 384})
      page.goto((HERE/"bloo.html").as_uri(), wait_until="networkidle")
      page.evaluate("""document.fonts.load('28px "Lilita One"')""")
      for name in page.evaluate("names"):
         page.evaluate("name => show(name)", name)
         picture = Image.open(io.BytesIO(
            page.screenshot(omit_background=True))).convert("RGBA")
         bubble = name.startswith("chip_")
         height, width = (140, 428) if bubble else (384, 420)
         frames[name] = np.asarray(picture)[:height, :width]
      # end for each frame
      browser.close()
   np.savez_compressed(OUTPUT, **frames)
   print(f"{len(frames)} frames, {OUTPUT.stat().st_size//1024} KB")


if __name__ == "__main__":
   main()

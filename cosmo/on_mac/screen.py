"""Purpose: tell how sharp the Mac's main screen is."""
from AppKit import NSScreen


def sharp_scale() -> float:
   """Purpose: return how many pixels one point has; 2 on a Retina screen."""
   screens = NSScreen.screens()
   return screens[0].backingScaleFactor() if screens else 1.0

"""Purpose: wait, then restart the Mac or shut it down.

Usage: python power.py SECONDS "restart" | "shut down"
system.py starts it on its own, because Cosmo may have ended by then, and
stops it again if the user changes their mind.
"""
import subprocess
import sys
import time

ORDERS = {how: f'tell application "System Events" to {how}'
          for how in ("restart", "shut down")}

if __name__ == "__main__":
   order = ORDERS[sys.argv[2]]
   time.sleep(int(sys.argv[1]))
   subprocess.run(["osascript", "-e", order])

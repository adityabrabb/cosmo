"""Purpose: control settings and power, and ask before it matters."""
import shutil
import time

import constants as C
from approval import require_yes
from here import part

system = part("system")
POWER = {"lock": "Lock the PC?", "sleep": "Put the PC to sleep?",
         "restart": "Restart the PC? Unsaved work will be lost.",
         "shutdown": "Shut the PC down? Unsaved work will be lost."}


def show_desktop() -> str:
   """Purpose: hide or bring back every window."""
   part("desktop").show_desktop()
   return "Toggled the desktop"


def take_screenshot() -> str:
   """Purpose: save a picture of the screen for the user."""
   return f"Saved to {system.take_screenshot()}"


def set_mute(muted: bool) -> str:
   """Purpose: turn the speakers' sound off or on, whatever it was.
   The mute key only toggles, so "unmute" could silence the PC.
   """
   before = system.set_mute(muted)
   state = "muted" if muted else "on"
   return f"The sound {'was already' if before == muted else 'is'} {state}"


def open_settings(page: str) -> str:
   """Purpose: open one page of the system's settings."""
   system.open_settings(C.SETTINGS_PAGES[page])
   return f"Opened {page} settings"


def set_brightness(percent: int) -> str:
   """Purpose: set the built-in screen's brightness."""
   level = max(5, min(int(percent), 100))
   system.set_brightness(level)
   return f"Brightness is {level} percent"


def pc_status() -> str:
   """Purpose: report time, battery and free space."""
   percent, plugged = system.battery()
   source = "plugged in" if plugged else "on battery"
   battery = "none" if percent is None else f"{percent} percent, {source}"
   free = shutil.disk_usage(system.disk()).free
   return (f"Time: {time.strftime('%A %d %B %Y, %H:%M')}\n"
           f"Battery: {battery}\nFree disk space: {free/1e9:.0f} GB")


def power(action: str) -> str:
   """Purpose: lock, sleep, restart or shut down after a yes."""
   if action == "cancel":
      system.cancel_shut_down()
      return "Cancelled any restart or shutdown"
   require_yes(POWER[action])
   if action == "lock":
      system.lock()
      return "Locked"
   if action == "sleep":
      system.sleep()
      return "Slept"
   system.shut_down(action == "restart", C.SHUTDOWN_SECONDS)
   return (f"Happens in {C.SHUTDOWN_SECONDS} seconds. The user can say "
           "cancel the shutdown")


def force_quit(window, title: str) -> str:
   """Purpose: end a frozen app after a yes."""
   def allowed(program: str):
      """Purpose: refuse what must keep running, and ask about the rest."""
      if not program or program.lower() in C.PROTECTED_PROGRAMS:
         raise ValueError(f"{program or 'that program'} must keep running")
      require_yes(f"Force {title} to close? Unsaved work will be lost.")
   return f"Ended {system.end_program(window, allowed)}"

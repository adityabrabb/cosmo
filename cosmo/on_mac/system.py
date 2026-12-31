"""Purpose: apps, files, sound, screen and power on a Mac.

AppleScript is used only for fixed sentences and numbers, never for
anything the user or the agent wrote.
"""
import ctypes
import os
import re
import signal
import sys
import time
from pathlib import Path

from AppKit import NSEvent, NSEventTypeSystemDefined
from Foundation import NSURL, NSFileManager
from Quartz import (CGEventPost, CGMainDisplayID,
                    CGPreflightScreenCaptureAccess,
                    CGRequestScreenCaptureAccess, kCGHIDEventTap)

import constants as C
from on_mac import desktop
from unix import launch, quiet

APP_FOLDERS = (Path.home()/"Applications", Path("/Applications"),
               Path("/System/Applications"))
FINDER = "/System/Library/CoreServices/Finder.app"
PRIVATE = "/System/Library/PrivateFrameworks"
# ----- The keys above the numbers, as the keyboard driver counts them
MEDIA = {"play_pause": 16, "next": 17, "previous": 18}
KEY_DOWN, KEY_UP = 0xa, 0xb
MEDIA_KEY = 8                # what macOS calls an event from such a key
VOLUME_STEP = 2              # percent, as on Windows
# ----- A Mac's volume runs evenly in decibels, down to about this
QUIETEST_DB = -63.5
TIMER = Path(__file__).with_name("power.py")


# ----- Apps
def installed_apps() -> dict:
   """Purpose: map the name of each app to its place."""
   found = {"Finder": FINDER}
   for folder in APP_FOLDERS:
      for app in sorted([*folder.glob("*.app"), *folder.glob("*/*.app")]):
         found.setdefault(app.stem, str(app))
   return found


def start_app(app: str):
   """Purpose: start an app of installed_apps."""
   launch("open", "-a", app)


def find_browsers() -> dict:
   """Purpose: map each installed browser to its app."""
   found = {"default": ""}
   for name, (app, _) in C.BROWSERS.items():
      if any((folder/f"{app}.app").exists() for folder in APP_FOLDERS):
         found[name] = app
   return found


def open_url(url: str, browser: str):
   """Purpose: open a checked address, in the default browser if empty."""
   launch("open", *(["-a", browser] if browser else []), url)


def end_program(window, allowed) -> str:
   """Purpose: end the program of a window; allowed(its name) may object."""
   program = desktop.class_of(window)
   number = desktop.process_of(window)
   allowed(program)
   os.kill(number, signal.SIGKILL)
   return program


# ----- Files
def open_path(path: Path):
   """Purpose: open a folder or a document in its app."""
   launch("open", str(path))


def trash(path: Path):
   """Purpose: put one item in the Trash."""
   done, _, error = (
      NSFileManager.defaultManager()
      .trashItemAtURL_resultingItemURL_error_(
         NSURL.fileURLWithPath_(str(path)), None, None))
   if not done or os.path.lexists(path):
      reason = error.localizedDescription() if error else "it is still there"
      raise OSError(f"it could not be put in the Trash: {reason}")


def disk() -> str:
   """Purpose: name the disk whose free space matters."""
   return str(Path.home())


def take_screenshot() -> str:
   """Purpose: save the screen as a PNG file; tell where."""
   if not CGPreflightScreenCaptureAccess():
      CGRequestScreenCaptureAccess()
      raise OSError("the user must turn on Cosmo in System Settings, Privacy "
                    "and Security, Screen Recording")
   folder = Path.home()/"Pictures"/"Screenshots"
   folder.mkdir(parents=True, exist_ok=True)
   path = folder/time.strftime("Screenshot %Y-%m-%d %H-%M-%S.png")
   if quiet("screencapture", "-x", str(path)).returncode or (
         not path.exists()):
      raise OSError("macOS did not save the screenshot")
   return "Pictures, Screenshots"


# ----- Sound
def script(sentence: str) -> str:
   """Purpose: run one line of AppleScript and return its answer."""
   done = quiet("osascript", "-e", sentence)
   if done.returncode:
      raise OSError(f"macOS refused: {done.stderr.strip()}")
   return done.stdout.strip()


def volume() -> int:
   """Purpose: return the volume in percent.
   A screen's own speakers have none that the Mac can change.
   """
   level = script("output volume of (get volume settings)")
   if not level.isdigit():
      raise OSError("this speaker's volume cannot be changed from the Mac")
   return int(level)


def media_key(action: str, times: int):
   """Purpose: control the music player, or change the volume."""
   if action in MEDIA:
      for _ in range(times):
         press(MEDIA[action])
      return
   step = VOLUME_STEP*times*(1 if action == "volume_up" else -1)
   script(f"set volume output volume {max(0, min(volume() + step, 100))}")


def press(key: int):
   """Purpose: press one of the keys above the numbers."""
   for state in (KEY_DOWN, KEY_UP):
      event = getattr(NSEvent, "otherEventWithType_location_modifierFlags_"
                      "timestamp_windowNumber_context_subtype_data1_data2_")(
         NSEventTypeSystemDefined, (0, 0), state << 8, 0, 0, None, MEDIA_KEY,
         key << 16 | state << 8, -1)
      CGEventPost(kCGHIDEventTap, event.CGEvent())


def set_mute(muted: bool) -> bool:
   """Purpose: turn the sound off or on; return whether it was off."""
   before = script("output muted of (get volume settings)") == "true"
   script(f"set volume output muted {'true' if muted else 'false'}")
   return before


def volume_level() -> float:
   """Purpose: return the speakers' volume in decibels; 0 is full."""
   return QUIETEST_DB*(1 - volume()/100)


# ----- Settings and power
def open_settings(page: str):
   """Purpose: open one page of the system's settings."""
   launch("open", page)


def set_brightness(percent: int):
   """Purpose: set the built-in screen's brightness."""
   try:
      services = ctypes.CDLL(f"{PRIVATE}/DisplayServices.framework/"
                             "DisplayServices")
      refused = services.DisplayServicesSetBrightness(
         ctypes.c_uint32(CGMainDisplayID()), ctypes.c_float(percent/100))
   except (OSError, AttributeError):
      refused = True         # Apple may take this away; it is not official
   if refused:
      raise OSError("this screen's brightness cannot be changed")


def battery() -> tuple:
   """Purpose: return (percent, plugged in), or (None, True) without one."""
   told = quiet("pmset", "-g", "batt").stdout
   found = re.search(r"(\d+)%", told)
   return int(found[1]) if found else None, "Battery Power" not in told


def lock():
   """Purpose: lock the screen."""
   try:
      ctypes.CDLL(f"{PRIVATE}/login.framework/login").SACLockScreenImmediate()
   except (OSError, AttributeError) as error:
      raise OSError("macOS has no lock screen for programs") from error


def sleep():
   """Purpose: put the Mac to sleep."""
   if quiet("pmset", "sleepnow").returncode:
      raise OSError("this Mac refused to sleep")


def shut_down(restart: bool, seconds: int):
   """Purpose: restart or shut down after a delay."""
   cancel_shut_down()
   # ----- macOS asks once whether Cosmo may do this: now, while the user
   # ----- is there, and not when the time is up
   script('tell application "System Events" to get name')
   launch(sys.executable, str(TIMER), str(seconds),
          "restart" if restart else "shut down")


def cancel_shut_down():
   """Purpose: stop a restart or shutdown that is still waiting."""
   quiet("pkill", "-f", re.escape(str(TIMER)))

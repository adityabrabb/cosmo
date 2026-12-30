"""Purpose: control windows, settings and power."""
import ctypes
import os
import shutil
import subprocess
import time
from ctypes import wintypes

import com
import constants as C
from approval import require_yes

user32 = ctypes.WinDLL("user32")
KEY_UP = 2
KEY_WIN = 0x5B
KEY_D = 0x44
KEY_PRINT = 0x2C
SHOW = {"maximize": 3, "minimize": 6, "restore": 9}
WORK_AREA = 0x0030
POWER = {"lock": "Lock the PC?", "sleep": "Put the PC to sleep?",
         "restart": "Restart the PC? Unsaved work will be lost.",
         "shutdown": "Shut the PC down? Unsaved work will be lost."}


class PowerStatus(ctypes.Structure):
   """Purpose: match Windows' SYSTEM_POWER_STATUS."""

   _fields_ = [("plugged", ctypes.c_ubyte), ("flag", ctypes.c_ubyte),
               ("percent", ctypes.c_ubyte), ("saver", ctypes.c_ubyte),
               ("left", wintypes.DWORD), ("full", wintypes.DWORD)]


def tap(*keys: int):
   """Purpose: press keys together and release them."""
   for key in keys:
      user32.keybd_event(key, 0, 0, 0)
   for key in reversed(keys):
      user32.keybd_event(key, 0, KEY_UP, 0)


def quiet(*command: str) -> subprocess.CompletedProcess:
   """Purpose: run a fixed Windows command without a console window."""
   return subprocess.run(command, capture_output=True, text=True,
                         stdin=subprocess.DEVNULL,
                         creationflags=subprocess.CREATE_NO_WINDOW)


def place(window, how: str):
   """Purpose: resize or snap one window."""
   handle = wintypes.HWND(window)
   if how in SHOW:
      user32.ShowWindow(handle, SHOW[how])
      return
   area = wintypes.RECT()
   user32.SystemParametersInfoW(WORK_AREA, 0, ctypes.byref(area), 0)
   half = (area.right - area.left)//2
   left = area.left + (half if how == "right" else 0)
   user32.ShowWindow(handle, SHOW["restore"])
   user32.MoveWindow(handle, left, area.top, half,
                     area.bottom - area.top, True)


def show_desktop() -> str:
   """Purpose: hide or bring back every window."""
   tap(KEY_WIN, KEY_D)
   return "Toggled the desktop"


def take_screenshot() -> str:
   """Purpose: save the screen as Win+Print Screen does."""
   tap(KEY_WIN, KEY_PRINT)
   return "Saved to Pictures, Screenshots"


def with_volume(work):
   """Purpose: run work(volume control) for the current speakers."""
   com.start()
   devices = com.create("BCDE0395-E52F-467C-8E3D-C4579291692E",
                        "A95664D2-9614-4F35-A746-DE8DB63617E6")
   speakers, volume = ctypes.c_void_p(), ctypes.c_void_p()
   # ----- Named, because Windows reads it after this line has ended
   wanted = com.identity("5CDF2C82-841E-4546-9722-0CF74078229A")
   try:
      com.call(devices, 4, ctypes.c_int(0), ctypes.c_int(1),
               com.pointer(speakers))
      com.call(speakers, 3, com.pointer(wanted), ctypes.c_int(1),
               ctypes.c_void_p(), com.pointer(volume))
      return work(volume)
   finally:
      com.release(volume, speakers, devices)


def set_mute(muted: bool) -> str:
   """Purpose: turn the speakers' sound off or on, whatever it was.
   The mute key only toggles, so "unmute" could silence the PC.
   """
   before = wintypes.BOOL()

   def work(volume):
      com.call(volume, 15, com.pointer(before))
      com.call(volume, 14, wintypes.BOOL(muted), ctypes.c_void_p())
   with_volume(work)
   state = "muted" if muted else "on"
   return f"The sound {'was already' if bool(before) == muted else 'is'} " \
          f"{state}"


def volume_level() -> float:
   """Purpose: return the speakers' volume in decibels; 0 is full."""
   level = ctypes.c_float()
   with_volume(lambda volume: com.call(volume, 8, com.pointer(level)))
   return level.value


def open_settings(page: str) -> str:
   """Purpose: open one page of Windows Settings."""
   os.startfile(f"ms-settings:{C.SETTINGS_PAGES[page]}")
   return f"Opened {page} settings"


def set_brightness(percent: int) -> str:
   """Purpose: set the built-in screen's brightness."""
   level = max(5, min(int(percent), 100))
   done = quiet(
      "powershell", "-NoProfile", "-Command",
      "$ErrorActionPreference='Stop';Get-CimInstance -Namespace root/WMI "
      "-ClassName WmiMonitorBrightnessMethods | Invoke-CimMethod "
      "-MethodName WmiSetBrightness -Arguments "
      f"@{{Timeout=[uint32]0;Brightness=[byte]{level}}}")
   if done.returncode:
      raise OSError("this screen's brightness cannot be changed")
   return f"Brightness is {level} percent"


def pc_status() -> str:
   """Purpose: report time, battery and free space."""
   state = PowerStatus()
   ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(state))
   if state.percent > 100:
      battery = "none"
   else:
      source = "plugged in" if state.plugged == 1 else "on battery"
      battery = f"{state.percent} percent, {source}"
   free = shutil.disk_usage(os.environ["SystemDrive"] + "\\").free
   return (f"Time: {time.strftime('%A %d %B %Y, %H:%M')}\n"
           f"Battery: {battery}\nFree disk space: {free/1e9:.0f} GB")


def power(action: str) -> str:
   """Purpose: lock, sleep, restart or shut down after a yes."""
   if action == "cancel":
      quiet("shutdown", "/a")
      return "Cancelled any restart or shutdown"
   require_yes(POWER[action])
   if action == "lock":
      user32.LockWorkStation()
      return "Locked"
   if action == "sleep":
      ctypes.windll.powrprof.SetSuspendState(0, 0, 0)
      return "Slept"
   flag = "/r" if action == "restart" else "/s"
   if quiet("shutdown", flag, "/t", str(C.SHUTDOWN_SECONDS)).returncode:
      raise OSError(f"Windows refused to {action}")
   return (f"Happens in {C.SHUTDOWN_SECONDS} seconds. The user can say "
           "cancel the shutdown")


def force_quit(window, title: str) -> str:
   """Purpose: end a frozen app after a yes."""
   number = wintypes.DWORD()
   user32.GetWindowThreadProcessId(wintypes.HWND(window),
                                   ctypes.byref(number))
   listed = quiet("tasklist", "/FI", f"PID eq {number.value}", "/FO",
                  "CSV", "/NH").stdout
   program = listed.split('"')[1] if '"' in listed else ""
   if not program or program.lower() in C.PROTECTED_PROGRAMS:
      raise ValueError(f"{program or 'that program'} must keep running")
   require_yes(f"Force {title} to close? Unsaved work will be lost.")
   if quiet("taskkill", "/F", "/PID", str(number.value)).returncode:
      raise OSError("Windows would not end it")
   return f"Ended {program}"

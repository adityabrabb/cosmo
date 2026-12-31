"""Purpose: apps, files, sound, screen and power on Windows."""
import ctypes
import json
import os
import subprocess
import winreg
from ctypes import wintypes
from pathlib import Path

import constants as C
from on_windows import com
from on_windows.desktop import process_of, tap, user32
from on_windows.process import quiet

APP_PATHS = r"Software\Microsoft\Windows\CurrentVersion\App Paths"
FO_DELETE = 3
# ----- Allow undo, no dialogs, but still warn if undo is impossible
RECYCLE_FLAGS = 0x0040 | 0x0010 | 0x0004 | 0x0400 | 0x4000


class PowerStatus(ctypes.Structure):
   """Purpose: match Windows' SYSTEM_POWER_STATUS."""

   _fields_ = [("plugged", ctypes.c_ubyte), ("flag", ctypes.c_ubyte),
               ("percent", ctypes.c_ubyte), ("saver", ctypes.c_ubyte),
               ("left", wintypes.DWORD), ("full", wintypes.DWORD)]


class FileOperation(ctypes.Structure):
   """Purpose: match Windows' SHFILEOPSTRUCTW."""

   _fields_ = [("window", wintypes.HWND), ("action", wintypes.UINT),
               ("source", wintypes.LPCWSTR), ("target", wintypes.LPCWSTR),
               ("flags", ctypes.c_ushort), ("aborted", wintypes.BOOL),
               ("names", ctypes.c_void_p), ("title", wintypes.LPCWSTR)]


# ----- Apps
def installed_apps() -> dict:
   """Purpose: map the Start menu's names to ids, through PowerShell."""
   script = ("[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
             "Get-StartApps | ConvertTo-Json -Compress")
   done = subprocess.run(
      ["powershell", "-NoProfile", "-Command", script],
      capture_output=True, stdin=subprocess.DEVNULL,
      creationflags=subprocess.CREATE_NO_WINDOW)
   return {a["Name"]: a["AppID"] for a in json.loads(done.stdout)}


def start_app(app: str):
   """Purpose: start an app of installed_apps by its id."""
   os.startfile(f"shell:AppsFolder\\{app}")


def find_browsers() -> dict:
   """Purpose: map each installed browser to its program."""
   found = {"default": None}
   for name, (file, _) in C.BROWSERS.items():
      for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
         try:
            path = winreg.QueryValue(root, rf"{APP_PATHS}\{file}")
         except OSError:
            continue
         found.setdefault(name, path.strip('"'))
   # end for each browser
   return found


def open_url(url: str, browser: str):
   """Purpose: open a checked address, in the default browser if empty."""
   if browser:
      subprocess.Popen([browser, url], stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
   else:
      os.startfile(url)


def end_program(window, allowed) -> str:
   """Purpose: end the program of a window; allowed(its name) may object."""
   number = process_of(window)
   listed = quiet("tasklist", "/FI", f"PID eq {number}", "/FO", "CSV",
                  "/NH").stdout
   program = listed.split('"')[1] if '"' in listed else ""
   allowed(program)
   if quiet("taskkill", "/F", "/PID", str(number)).returncode:
      raise OSError("Windows would not end it")
   return program


# ----- Files
def open_path(path: Path):
   """Purpose: open a folder in Explorer or a document in its app."""
   if path.is_dir():
      subprocess.Popen(["explorer.exe", str(path)])
   else:
      os.startfile(path)


def trash(path: Path):
   """Purpose: put one item in the Recycle Bin."""
   task = FileOperation(None, FO_DELETE, f"{path}\0", None, RECYCLE_FLAGS)
   code = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(task))
   if code or task.aborted or path.exists():
      raise OSError(f"Windows could not recycle it (code {code})")


def disk() -> str:
   """Purpose: name the disk whose free space matters."""
   return os.environ["SystemDrive"] + "\\"


def take_screenshot() -> str:
   """Purpose: save the screen as Win+Print Screen does; tell where."""
   tap("windows", "print")
   return "Pictures, Screenshots"


# ----- Sound
def media_key(action: str, times: int):
   """Purpose: press a media or volume key."""
   for _ in range(times):
      tap(action)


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


def set_mute(muted: bool) -> bool:
   """Purpose: turn the sound off or on; return whether it was off."""
   before = wintypes.BOOL()

   def work(volume):
      com.call(volume, 15, com.pointer(before))
      com.call(volume, 14, wintypes.BOOL(muted), ctypes.c_void_p())
   with_volume(work)
   return bool(before)


def volume_level() -> float:
   """Purpose: return the speakers' volume in decibels; 0 is full."""
   level = ctypes.c_float()
   with_volume(lambda volume: com.call(volume, 8, com.pointer(level)))
   return level.value


# ----- Settings and power
def open_settings(page: str):
   """Purpose: open one page of Windows Settings."""
   os.startfile(f"ms-settings:{page}")


def set_brightness(percent: int):
   """Purpose: set the built-in screen's brightness."""
   done = quiet(
      "powershell", "-NoProfile", "-Command",
      "$ErrorActionPreference='Stop';Get-CimInstance -Namespace root/WMI "
      "-ClassName WmiMonitorBrightnessMethods | Invoke-CimMethod "
      "-MethodName WmiSetBrightness -Arguments "
      f"@{{Timeout=[uint32]0;Brightness=[byte]{percent}}}")
   if done.returncode:
      raise OSError("this screen's brightness cannot be changed")


def battery() -> tuple:
   """Purpose: return (percent, plugged in), or (None, True) without one."""
   state = PowerStatus()
   ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(state))
   if state.percent > 100:
      return None, True
   return state.percent, state.plugged == 1


def lock():
   """Purpose: lock the screen."""
   user32.LockWorkStation()


def sleep():
   """Purpose: put the PC to sleep."""
   ctypes.windll.powrprof.SetSuspendState(0, 0, 0)


def shut_down(restart: bool, seconds: int):
   """Purpose: restart or shut down after a delay."""
   flag, action = ("/r", "restart") if restart else ("/s", "shut down")
   if quiet("shutdown", flag, "/t", str(seconds)).returncode:
      raise OSError(f"Windows refused to {action}")


def cancel_shut_down():
   """Purpose: stop a restart or shutdown that is still waiting."""
   quiet("shutdown", "/a")

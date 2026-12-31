"""Purpose: apps, files, sound, screen and power on Linux.

These go through the programs and services that nearly every desktop has:
xdg-open, gio, pactl and systemd.
"""
import ctypes
import os
import re
import shutil
import time
import zlib
from pathlib import Path

import constants as C
from on_linux import desktop, entries, x11
from unix import launch, quiet

SUPPLY = Path("/sys/class/power_supply")
LIGHTS = Path("/sys/class/backlight")
SPEAKERS = "@DEFAULT_SINK@"
VOLUME_STEP = 2              # percent, as on Windows
PLAYERS = "org.mpris.MediaPlayer2"
PRESSES = {"play_pause": "PlayPause", "next": "Next",
           "previous": "Previous"}
TIMER = "cosmo-power"        # systemd's name for a planned shutdown
IMAGE = 2                    # X's number for "whole pixels"
SHOTS = (("spectacle", "-b", "-n", "-f", "-o"), ("gnome-screenshot", "-f"),
         ("grim",))
installed_apps = entries.installed


# ----- Apps
def start_app(app: str):
   """Purpose: start an app of installed_apps by its .desktop file."""
   launch(*entries.command(app))


def find_browsers() -> dict:
   """Purpose: map each installed browser to its program."""
   found = {"default": ""}
   for name, (file, _) in C.BROWSERS.items():
      path = (shutil.which(file) or shutil.which(f"{file}-stable")
              or shutil.which(f"{file}-browser"))
      if path:
         found[name] = path
   return found


def open_url(url: str, browser: str):
   """Purpose: open a checked address, in the default browser if empty."""
   launch(browser or "xdg-open", url)


def end_program(window, allowed) -> str:
   """Purpose: end the program of a window; allowed(its name) may object.
   X11 cuts it off. A process number would be wrong for a Flatpak app.
   """
   program = desktop.class_of(window)
   allowed(program)
   with x11.display() as opened:
      x11.xlib.XKillClient(opened, window)
   return program


# ----- Files
def open_path(path: Path):
   """Purpose: open a folder or a document in its app."""
   launch("xdg-open", str(path))


def trash(path: Path):
   """Purpose: put one item in the Trash."""
   done = quiet("gio", "trash", str(path))
   if done.returncode or os.path.lexists(path):
      raise OSError(f"it could not be put in the Trash: {done.stderr.strip()}")


def disk() -> str:
   """Purpose: name the disk whose free space matters."""
   return str(Path.home())


def take_screenshot() -> str:
   """Purpose: save the screen as a PNG file; tell where."""
   folder = Path.home()/"Pictures"/"Screenshots"
   folder.mkdir(parents=True, exist_ok=True)
   path = folder/time.strftime("Screenshot %Y-%m-%d %H-%M-%S.png")
   if desktop.can_see():
      path.write_bytes(png(*pixels()))
      return "Pictures, Screenshots"
   for command in SHOTS:
      if not quiet(*command, str(path)).returncode and path.exists():
         return "Pictures, Screenshots"
   raise OSError("this desktop does not let programs take screenshots")


def pixels() -> tuple:
   """Purpose: return (width, height, red-green-blue bytes) of the screen."""
   with x11.lock:
      opened, top = x11.connection(), x11.root()
      screen = x11.xlib.XDefaultScreen(opened)
      width = x11.xlib.XDisplayWidth(opened, screen)
      height = x11.xlib.XDisplayHeight(opened, screen)
      picture = x11.xlib.XGetImage(opened, top, 0, 0, width, height,
                                   x11.ALL_PLANES, IMAGE)
      if not picture:
         raise OSError("X11 gave no picture of the screen")
      try:
         found = picture.contents
         if found.bits_per_pixel != 32:
            raise OSError("this screen has too few colours")
         data = ctypes.string_at(found.data, found.bytes_per_line*height)
         stride = found.bytes_per_line
      finally:
         x11.xlib.XDestroyImage(picture)
   rows = b"".join(data[y*stride:y*stride + width*4] for y in range(height))
   colours = bytearray(width*height*3)
   for to, start in enumerate((2, 1, 0)):    # they come as blue, green, red
      colours[to::3] = rows[start::4]
   return width, height, bytes(colours)


def png(width: int, height: int, colours: bytes) -> bytes:
   """Purpose: write a picture as a PNG file."""
   def part(kind: bytes, data: bytes) -> bytes:
      """Purpose: wrap one part with its length and checksum."""
      return (len(data).to_bytes(4, "big") + kind + data
              + zlib.crc32(kind + data).to_bytes(4, "big"))
   row = width*3
   lines = b"".join(b"\0" + colours[y*row:(y + 1)*row]
                    for y in range(height))
   size = width.to_bytes(4, "big") + height.to_bytes(4, "big")
   return (b"\x89PNG\r\n\x1a\n" + part(b"IHDR", size + b"\x08\x02\0\0\0")
           + part(b"IDAT", zlib.compress(lines, 6)) + part(b"IEND", b""))


# ----- Sound
def pactl(*words: str) -> str:
   """Purpose: ask the sound server; raises if it does not answer."""
   done = quiet("pactl", *words)
   if done.returncode:
      raise OSError(f"the sound cannot be changed: {done.stderr.strip()}")
   return done.stdout


def media_key(action: str, times: int):
   """Purpose: control the music player, or change the volume."""
   if action in PRESSES:
      for _ in range(times):
         press_player(PRESSES[action])
      return
   step = VOLUME_STEP*times*(1 if action == "volume_up" else -1)
   now = int(re.search(r"(\d+)%", pactl("get-sink-volume", SPEAKERS))[1])
   # ----- Above 100 percent it distorts; leave it if the user went there
   level = max(0, min(now + step, max(now, 100)))
   pactl("set-sink-volume", SPEAKERS, f"{level}%")


def press_player(button: str):
   """Purpose: press a button of the player that is playing, else of the
   first one.
   """
   listed = quiet("busctl", "--user", "--no-legend", "--no-pager",
                  "--acquired", "list")
   # ----- playerctld only passes orders on to the others
   players = [line.split()[0] for line in listed.stdout.splitlines()
              if line.startswith(f"{PLAYERS}.")
              and not line.startswith(f"{PLAYERS}.playerctld")]
   if not players:
      raise OSError("no music or video player is open")
   where = "/org/mpris/MediaPlayer2", f"{PLAYERS}.Player"
   playing = [name for name in players if "Playing" in quiet(
      "busctl", "--user", "get-property", name, *where,
      "PlaybackStatus").stdout]
   done = quiet("busctl", "--user", "call", (playing or players)[0], *where,
                button)
   if done.returncode:
      raise OSError(f"the player refused: {done.stderr.strip()}")


def set_mute(muted: bool) -> bool:
   """Purpose: turn the sound off or on; return whether it was off."""
   before = "yes" in pactl("get-sink-mute", SPEAKERS)
   pactl("set-sink-mute", SPEAKERS, str(int(muted)))
   return before


def volume_level() -> float:
   """Purpose: return the speakers' volume in decibels; 0 is full."""
   found = re.search(r"(-?[\d.]+|-inf) dB",
                     pactl("get-sink-volume", SPEAKERS))
   if not found:
      raise OSError("the volume is unknown")
   return float(found[1])


# ----- Settings and power
def open_settings(page: tuple):
   """Purpose: open one page of the desktop's own settings."""
   gnome, kde, xfce, cinnamon = page
   here = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
   for part, command in (
         ("kde", ["systemsettings", *filter(None, [kde])]),
         ("xfce", [xfce]),
         ("cinnamon", ["cinnamon-settings", *filter(None, [cinnamon])]),
         ("", ["gnome-control-center", *filter(None, [gnome])])):
      if part in here:
         break
   if not shutil.which(command[0]):
      raise OSError(f"this desktop has no {command[0]}")
   launch(*command)


def set_brightness(percent: int):
   """Purpose: set the built-in screen's brightness."""
   light = next(iter(sorted(LIGHTS.glob("*"))), None)
   if not light:
      raise OSError("this screen's brightness cannot be changed")
   most = int((light/"max_brightness").read_text())
   # ----- systemd may write there, for whoever sits at the computer
   done = quiet("busctl", "call", "org.freedesktop.login1",
                "/org/freedesktop/login1/session/auto",
                "org.freedesktop.login1.Session", "SetBrightness", "ssu",
                "backlight", light.name, str(most*percent//100))
   if done.returncode:
      raise OSError(f"the brightness was refused: {done.stderr.strip()}")


def battery() -> tuple:
   """Purpose: return (percent, plugged in), or (None, True) without one."""
   for supply in sorted(SUPPLY.glob("BAT*")):
      state = (supply/"status").read_text().strip()
      return int((supply/"capacity").read_text()), state != "Discharging"
   return None, True


def lock():
   """Purpose: lock the screen."""
   if (quiet("xdg-screensaver", "lock").returncode
         and quiet("loginctl", "lock-session").returncode):
      raise OSError("this desktop has no lock screen")


def sleep():
   """Purpose: put the PC to sleep."""
   if quiet("systemctl", "suspend").returncode:
      raise OSError("this PC refused to sleep")


def shut_down(restart: bool, seconds: int):
   """Purpose: restart or shut down after a delay.
   systemd waits, because this program may have ended by then.
   """
   cancel_shut_down()
   done = quiet("systemd-run", "--user", f"--unit={TIMER}",
                f"--on-active={seconds}", "--timer-property=AccuracySec=1s",
                "systemctl", "reboot" if restart else "poweroff")
   if done.returncode:
      raise OSError(f"it was refused: {done.stderr.strip()}")


def cancel_shut_down():
   """Purpose: stop a restart or shutdown that is still waiting."""
   quiet("systemctl", "--user", "stop", f"{TIMER}.timer")

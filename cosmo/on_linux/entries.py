"""Purpose: read the .desktop files, in which Linux keeps its apps."""
import os
import shlex
from pathlib import Path

HOME_DATA = Path.home()/".local"/"share"
USUAL = "/usr/local/share:/usr/share"
# ----- Flatpak and Snap, in case the session does not name them
MORE = (HOME_DATA/"flatpak"/"exports"/"share",
        Path("/var/lib/flatpak/exports/share"),
        Path("/var/lib/snapd/desktop"))


def folders() -> list:
   """Purpose: list the places for apps, the user's own first."""
   shared = os.environ.get("XDG_DATA_DIRS") or USUAL
   places = [Path(os.environ.get("XDG_DATA_HOME") or HOME_DATA),
             *(Path(place) for place in shared.split(":") if place), *MORE]
   return [place/"applications" for place in dict.fromkeys(places)]


def read(path) -> dict:
   """Purpose: return the main section of one .desktop file."""
   facts, inside = {}, False
   with open(path, encoding="utf-8", errors="replace") as file:
      for line in file:
         line = line.strip()
         if line.startswith("["):
            inside = line == "[Desktop Entry]"
         elif inside and "=" in line and not line.startswith("#"):
            key, _, value = line.partition("=")
            facts.setdefault(key.strip(), value.strip())
   return facts


def is_app(facts: dict) -> bool:
   """Purpose: tell whether the user would see this in the app menu."""
   here = set(os.environ.get("XDG_CURRENT_DESKTOP", "").split(":"))
   only = set(filter(None, facts.get("OnlyShowIn", "").split(";")))
   hidden = any(facts.get(key) == "true"
                for key in ("NoDisplay", "Hidden", "Terminal"))
   return (facts.get("Type") == "Application" and bool(facts.get("Name"))
           and bool(facts.get("Exec")) and not hidden
           and (not only or bool(only & here)))


def installed() -> dict:
   """Purpose: map the name of each app to its .desktop file."""
   found, seen = {}, set()
   for folder in folders():
      for path in sorted(folder.rglob("*.desktop")):
         name = str(path.relative_to(folder))
         if name in seen:
            continue               # the user's own file replaces this one
         seen.add(name)
         try:
            facts = read(path)
         except OSError:
            continue               # a link to an app that is gone
         if is_app(facts):
            found.setdefault(facts["Name"], str(path))
   # end for each folder
   return found


def command(path: str) -> list:
   """Purpose: return what starts an app, without the places for files."""
   parts = shlex.split(read(path)["Exec"])
   return [part.replace("%%", "%") for part in parts
           if not (len(part) == 2 and part[0] == "%" and part[1] != "%")]

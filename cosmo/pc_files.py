"""Purpose: find, open and organise the user's own files."""
import ctypes
import os
import shutil
import subprocess
import time
from ctypes import wintypes
from pathlib import Path

import constants as C
from approval import require_yes

FO_DELETE = 3
# ----- Allow undo, no dialogs, but still warn if undo is impossible
RECYCLE_FLAGS = 0x0040 | 0x0010 | 0x0004 | 0x0400 | 0x4000


class FileOperation(ctypes.Structure):
   """Purpose: match Windows' SHFILEOPSTRUCTW."""

   _fields_ = [("window", wintypes.HWND), ("action", wintypes.UINT),
               ("source", wintypes.LPCWSTR), ("target", wintypes.LPCWSTR),
               ("flags", ctypes.c_ushort), ("aborted", wintypes.BOOL),
               ("names", ctypes.c_void_p), ("title", wintypes.LPCWSTR)]


def in_home(path: str) -> Path:
   """Purpose: turn a path into a safe one inside the home folder."""
   home = Path.home()
   full = home/path
   # ----- Even a look at \\server\\share would sign in there, so first
   # ----- compare the path as text
   if not Path(os.path.abspath(full)).is_relative_to(home):
      raise ValueError(f"only the user's own folders are allowed: {path}")
   if not full.exists() and (home/"OneDrive"/path).exists():
      full = home/"OneDrive"/path
   full = full.resolve()
   if not full.is_relative_to(home):
      raise ValueError(f"only the user's own folders are allowed: {path}")
   parts = full.relative_to(home).parts
   if any(":" in part for part in parts):
      raise ValueError("a name cannot contain a colon")
   if any(p.startswith(".") for p in parts) or "AppData" in parts[:1]:
      raise ValueError("hidden and program folders are off limits")
   return full


def existing(path: str) -> Path:
   """Purpose: like in_home, but the item must exist."""
   full = in_home(path)
   if not full.exists():
      raise ValueError(f"nothing is at {path}; try find_files")
   return full


def own_item(path: str) -> Path:
   """Purpose: like existing, but refuse the main folders themselves."""
   full = existing(path)
   if full == Path.home() or full.parent == Path.home() and full.is_dir():
      raise ValueError("the main folders of the home folder stay put")
   if full.parent.name == "OneDrive" and full.name in C.MAIN_FOLDERS:
      raise ValueError("the main folders of OneDrive stay put")
   return changeable(full)


def changeable(full: Path) -> Path:
   """Purpose: refuse places whose files run without being opened."""
   inside = {part.lower() for part in full.parts}
   if (full.is_relative_to(C.PROJECT_DIR)
         or C.PROJECT_DIR.is_relative_to(full)
         or inside & {name.lower() for name in C.SELF_RUNNING_FOLDERS}):
      raise ValueError("programs load files from there, so the user must "
                       "change it")
   return full


def shown(path: Path) -> str:
   """Purpose: name an item the way it should be read aloud."""
   kind = "folder " if path.is_dir() else "file "
   return f"{kind}{path.name}, in {path.parent.name}"


def find_files(words: str) -> str:
   """Purpose: list files and folders whose names contain every word."""
   wanted = words.lower().split()
   # ----- "banana folder" means a folder called banana
   wanted = [w for w in wanted if w not in ("file", "folder")] or wanted
   if not wanted:
      raise ValueError("give at least one word")
   main = [f for f in C.MAIN_FOLDERS if [f.lower()] == wanted]
   if main:
      return f"{main[0]} is a main folder; open_item opens it"
   deadline = time.monotonic() + C.FIND_SECONDS
   found = []
   note = ""
   for folder, folders, files in os.walk(Path.home()):
      folders[:] = [f for f in folders if not f.startswith((".", "$"))
                    and f not in C.SKIPPED_FOLDERS]
      # ----- The usual places first, in case time runs out
      folders.sort(key=lambda f: f not in C.MAIN_FOLDERS)
      for name in folders + files:
         if all(w in name.lower() for w in wanted):
            path = Path(folder)/name
            try:
               found.append((path.stat().st_mtime, path))
            except OSError:
               continue
      if time.monotonic() > deadline:
         note = "\n(Stopped early: there are too many folders to check all)"
         break
   # end for each folder
   newest = sorted(found, reverse=True)[:C.FIND_LIMIT]
   if len(found) > len(newest):
      note = f"\n({len(found)} found; these are the newest){note}"
   lines = [f"{path.relative_to(Path.home())} "
            f"({time.strftime('%d %b %Y', time.localtime(changed))})"
            for changed, path in newest]
   return ("\n".join(lines) or "Nothing found") + note


def open_item(path: str) -> str:
   """Purpose: open a folder in Explorer or a document in its app."""
   full = existing(path)
   if full.is_dir():
      subprocess.Popen(["explorer.exe", str(full)])
   elif full.suffix.lower() in C.OPENABLE:
      os.startfile(full)
   else:
      raise ValueError(f"{full.suffix or 'such'} files could run code, so "
                       "the user must open this one")
   return f"Opened {shown(full)}"


def new_folder(path: str) -> str:
   """Purpose: create a folder."""
   full = in_home(path)
   full.mkdir(parents=True, exist_ok=False)
   return f"Created {shown(full)}"


def move_item(path: str, to: str) -> str:
   """Purpose: move or rename one item after a yes; never overwrite."""
   source = own_item(path)
   target = in_home(to)
   if target.is_dir():
      target = target/source.name
   if target.exists():
      raise ValueError(f"{to} already exists")
   if not target.parent.is_dir():
      raise ValueError("the destination folder does not exist")
   changeable(target)
   if (C.RUNNABLE.search(target.name)
         and target.suffix.lower() != source.suffix.lower()):
      raise ValueError("that new name would turn it into a program")
   if target.parent == source.parent:
      require_yes(f"Rename the {shown(source)}, to {target.name}?")
   else:
      require_yes(f"Move the {shown(source)}, to {target.parent.name}, "
                  f"as {target.name}?")
   shutil.move(source, target)
   return f"Now at {target.relative_to(Path.home())}"


def recycle_item(path: str) -> str:
   """Purpose: put one item in the Recycle Bin after a yes."""
   full = own_item(path)
   count = ""
   if full.is_dir():
      number = sum(len(files) for _, _, files in os.walk(full))
      count = f" It holds {number} file{'' if number == 1 else 's'}."
   require_yes(f"{count.strip()} Move the {shown(full)}, to the Recycle "
               "Bin?".strip())
   task = FileOperation(None, FO_DELETE, f"{full}\0", None, RECYCLE_FLAGS)
   code = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(task))
   if code or task.aborted or full.exists():
      raise OSError(f"Windows could not recycle it (code {code})")
   return f"{full.name} is in the Recycle Bin and can be restored"

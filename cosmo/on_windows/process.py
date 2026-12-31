"""Purpose: start and end programs on Windows, and use little memory."""
import ctypes
import os
import subprocess
from ctypes import wintypes
from pathlib import Path

import constants as C
from lean import calm

# ----- For subprocess: no console window
HIDDEN = {"creationflags": subprocess.CREATE_NO_WINDOW}
TIMED_OUT = 0x102
INFORMATION = 0x40


def quiet(*command: str) -> subprocess.CompletedProcess:
   """Purpose: run a fixed Windows command without a console window."""
   return subprocess.run(command, capture_output=True, text=True,
                         stdin=subprocess.DEVNULL, **HIDDEN)


def end_tree(process):
   """Purpose: end a process this app started, and its children."""
   if process and process.poll() is None:
      quiet("taskkill", "/T", "/F", "/PID", str(process.pid))
      process.wait()


def is_running(name: str) -> bool:
   """Purpose: tell whether a program with this file name is open."""
   return name in quiet("tasklist", "/FI", f"IMAGENAME eq {name}").stdout


def only_one() -> bool:
   """Purpose: tell whether no other Cosmo is open, and claim the place.
   One that is just closing gets a few seconds to finish.
   """
   kernel32 = ctypes.WinDLL("kernel32")
   kernel32.CreateMutexW.restype = ctypes.c_void_p
   kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
   place = kernel32.CreateMutexW(None, False, "Local\\CosmoVoice")
   return kernel32.WaitForSingleObject(place, C.CLOSING_MS) != TIMED_OUT


def tell(text: str):
   """Purpose: show a message until the user closes it."""
   ctypes.windll.user32.MessageBoxW(None, text, "Cosmo", INFORMATION)


def add_gpu_libraries(package: Path):
   """Purpose: let Whisper find one NVIDIA package installed by pip.
   Side effect: extends this process's library path.
   """
   folder = package/"bin"
   if folder.is_dir():
      os.add_dll_directory(str(folder))
      os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"


def calm_gpu():
   """Purpose: let the processor sleep while the graphics card works."""
   try:
      calm(ctypes.WinDLL("nvcuda"))
   except (OSError, AttributeError):
      pass                      # no NVIDIA card, or an old driver


def release_memory():
   """Purpose: give back the memory that only loading the models needed.
   Windows returns any page that is used again at once. Of about 820 MB,
   some 120 MB come back.
   """
   kernel32 = ctypes.WinDLL("kernel32")
   kernel32.GetCurrentProcess.restype = wintypes.HANDLE
   kernel32.K32EmptyWorkingSet.argtypes = [wintypes.HANDLE]
   kernel32.K32EmptyWorkingSet(kernel32.GetCurrentProcess())

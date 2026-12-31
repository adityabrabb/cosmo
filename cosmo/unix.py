"""Purpose: start and end programs the way Linux and the Mac both do."""
import fcntl
import os
import signal
import subprocess
import time

import constants as C

# ----- For subprocess: a group of its own, so that all of it can be ended
HIDDEN = {"start_new_session": True}
place = None                 # held open for as long as this app runs


def quiet(*command: str) -> subprocess.CompletedProcess:
   """Purpose: run a fixed command and keep what it prints, in English.
   One that is not installed counts as failed.
   """
   try:
      return subprocess.run(command, capture_output=True, text=True,
                            stdin=subprocess.DEVNULL,
                            env={**os.environ, "LC_ALL": "C.UTF-8"})
   except FileNotFoundError as error:
      return subprocess.CompletedProcess(command, 127, "", str(error))


def launch(*command: str):
   """Purpose: start a program that lives on after this app."""
   subprocess.Popen(command, stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    **HIDDEN)


def end_tree(process):
   """Purpose: end a process this app started, and its children."""
   if process and process.poll() is None:
      try:
         os.killpg(process.pid, signal.SIGKILL)
      except ProcessLookupError:
         pass                # it has just ended
      process.wait()


def is_running(name: str) -> bool:
   """Purpose: tell whether a program with this file name is open."""
   return quiet("pgrep", "-x", name).returncode == 0


def only_one() -> bool:
   """Purpose: tell whether no other Cosmo is open, and claim the place.
   One that is just closing gets a few seconds to finish.
   """
   global place
   place = open(C.RUNTIME_DIR/"running", "w")
   deadline = time.monotonic() + C.CLOSING_MS/1000
   while True:
      try:
         fcntl.flock(place, fcntl.LOCK_EX | fcntl.LOCK_NB)
         return True
      except BlockingIOError:
         if time.monotonic() > deadline:
            return False
         time.sleep(0.1)


def tell(text: str):
   """Purpose: show a message until the user closes it."""
   import tkinter
   from tkinter import messagebox
   root = tkinter.Tk()
   root.withdraw()
   messagebox.showinfo("Cosmo", text)
   root.destroy()

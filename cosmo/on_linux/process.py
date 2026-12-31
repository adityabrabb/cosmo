"""Purpose: start and end programs on Linux, and use little memory."""
import ctypes
from pathlib import Path

from lean import calm
from unix import HIDDEN, end_tree, is_running, only_one, tell

__all__ = ["HIDDEN", "add_gpu_libraries", "calm_gpu", "end_tree",
           "is_running", "only_one", "release_memory", "tell"]


def add_gpu_libraries(package: Path):
   """Purpose: let Whisper find one NVIDIA package installed by pip.
   A library that is loaded already is found by its name alone.
   """
   for library in sorted((package/"lib").glob("*.so.*")):
      ctypes.CDLL(str(library), ctypes.RTLD_GLOBAL)


def calm_gpu():
   """Purpose: let the processor sleep while the graphics card works."""
   try:
      calm(ctypes.CDLL("libcuda.so.1"))
   except (OSError, AttributeError):
      pass                      # no NVIDIA card, or an old driver


def release_memory():
   """Purpose: give back the memory that only loading the models needed."""
   try:
      ctypes.CDLL("libc.so.6").malloc_trim(0)
   except (OSError, AttributeError):
      pass                      # not GNU's C library

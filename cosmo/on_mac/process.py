"""Purpose: start and end programs on a Mac, and use little memory."""
import ctypes
from pathlib import Path

from unix import HIDDEN, end_tree, is_running, only_one, tell

__all__ = ["HIDDEN", "add_gpu_libraries", "calm_gpu", "end_tree",
           "is_running", "only_one", "release_memory", "tell"]


def add_gpu_libraries(package: Path):
   """Purpose: nothing; NVIDIA makes no libraries for Macs."""


def calm_gpu():
   """Purpose: nothing; Whisper runs on the processor here."""


def release_memory():
   """Purpose: give back the memory that only loading the models needed."""
   ctypes.CDLL(None).malloc_zone_pressure_relief(None, ctypes.c_size_t(0))

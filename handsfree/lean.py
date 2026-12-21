"""Purpose: use little memory and processor time.

Import this before NumPy, which reads its setting when it loads.
"""
import ctypes
import os
from ctypes import wintypes

# ----- NumPy sets memory aside for every thread it might use, 350 MB here,
# ----- and this app only does small sums with it
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
SLEEP_WHILE_WAITING = 4


def calm_gpu():
   """Purpose: let the processor sleep while the graphics card works.
   Otherwise it spins at full speed until the card is done. This must come
   before anything uses the card.
   """
   try:
      driver = ctypes.WinDLL("nvcuda")
      card = ctypes.c_int()
      if not driver.cuInit(0) and not driver.cuDeviceGet(
            ctypes.byref(card), 0):
         driver.cuDevicePrimaryCtxSetFlags_v2(card, SLEEP_WHILE_WAITING)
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

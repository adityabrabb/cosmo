"""Purpose: use little memory and processor time.

Import this before NumPy, which reads its setting when it loads.
"""
import ctypes
import os

# ----- NumPy sets memory aside for every thread it might use, 350 MB here,
# ----- and this app only does small sums with it
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
SLEEP_WHILE_WAITING = 4


def calm(driver):
   """Purpose: let the processor sleep while an NVIDIA card works.
   Otherwise it spins at full speed until the card is done. This must come
   before anything uses the card.
   """
   card = ctypes.c_int()
   if not driver.cuInit(0) and not driver.cuDeviceGet(ctypes.byref(card), 0):
      driver.cuDevicePrimaryCtxSetFlags_v2(card, SLEEP_WHILE_WAITING)

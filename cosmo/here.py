"""Purpose: find the parts that are made for this computer's system.

on_windows, on_linux and on_mac hold the same modules, with the same
functions in them. Everything else, and every safety rule, is shared.

names     what programs, folders and settings are called there
desktop   windows and keys
controls  buttons and boxes by their names
system    apps, files, volume, brightness and power
process   programs this app starts, and memory
picture   see-through windows (needs NumPy)
sound     microphone and speaker (needs NumPy)
"""
import importlib
import sys

SYSTEM = {"win32": "windows", "darwin": "mac"}.get(sys.platform, "linux")


def part(name: str):
   """Purpose: return one of the modules above for this system."""
   return importlib.import_module(f"on_{SYSTEM}.{name}")

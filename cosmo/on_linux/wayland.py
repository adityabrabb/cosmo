"""Purpose: talk to a Wayland desktop itself, for what has no library.

Every message is the number of an object, a method with the message's size,
and the inputs, all in pieces of four bytes.
"""
import itertools
import os
import socket
import struct
from pathlib import Path

DISPLAY, REGISTRY = 1, 2     # the first object is always there
SYNC, GET_REGISTRY, BIND = 0, 1, 0
ERROR, GLOBAL, DONE = 0, 0, 0    # what the desktop tells us
ANSWER_SECONDS = 3
MOST = 4096                  # bytes read at a time


def text(value: str) -> bytes:
   """Purpose: write a text the way Wayland takes it."""
   data = value.encode() + b"\0"
   return struct.pack("=I", len(data)) + data + b"\0"*(-len(data) % 4)


def read_text(data: bytes) -> str:
   """Purpose: read a text that begins here."""
   size, = struct.unpack_from("=I", data)
   return data[4:4 + size - 1].decode(errors="replace")


class Connection:
   """Purpose: hold one connection and what the desktop offers on it."""

   def __init__(self):
      """Purpose: connect and ask for everything there is."""
      self.numbers = itertools.count(REGISTRY)
      self.offers = {}       # name: (number, version)
      self.rest = b""
      name = os.environ.get("WAYLAND_DISPLAY", "wayland-0")
      self.socket = socket.socket(socket.AF_UNIX)
      self.socket.settimeout(ANSWER_SECONDS)
      self.socket.connect(str(Path(os.environ.get("XDG_RUNTIME_DIR", "/"),
                                   name)))
      self.send(DISPLAY, GET_REGISTRY, next(self.numbers))
      self.wait()

   def send(self, thing: int, method: int, *inputs, file=None):
      """Purpose: call a method; inputs are numbers or finished bytes."""
      data = b"".join(each if isinstance(each, bytes)
                      else struct.pack("=I", each & 0xffffffff)
                      for each in inputs)
      data = struct.pack("=II", thing, len(data) + 8 << 16 | method) + data
      if file is None:
         self.socket.sendall(data)
      else:
         socket.send_fds(self.socket, [data], [file])

   def make(self, thing: int, method: int, *inputs) -> int:
      """Purpose: call a method that makes an object; return its number."""
      number = next(self.numbers)
      self.send(thing, method, *inputs, number)
      return number

   def bind(self, name: str) -> int:
      """Purpose: take one of the desktop's offers, in its first version."""
      if name not in self.offers:
         raise OSError(f"this desktop has no {name}")
      number = next(self.numbers)
      self.send(REGISTRY, BIND, self.offers[name], text(name), 1, number)
      return number

   def wait(self):
      """Purpose: wait until the desktop has done all that was asked."""
      done = self.make(DISPLAY, SYNC)
      while not self._read(done):
         pass

   def _read(self, done: int) -> bool:
      """Purpose: take what has arrived; tell if that one is among it."""
      data = self.socket.recv(MOST)
      if not data:
         raise OSError("the desktop ended the connection")
      self.rest += data
      found = False
      while len(self.rest) >= 8:
         thing, what = struct.unpack_from("=II", self.rest)
         size, event = what >> 16, what & 0xffff
         if len(self.rest) < size:
            break
         body, self.rest = self.rest[8:size], self.rest[size:]
         if (thing, event) == (DISPLAY, ERROR):
            raise OSError(f"the desktop refused: {read_text(body[8:])}")
         if (thing, event) == (REGISTRY, GLOBAL):
            self.offers[read_text(body[4:])] = struct.unpack_from(
               "=I", body)[0]
         found |= (thing, event) == (done, DONE)
      return found

   def close(self):
      """Purpose: end the connection, and with it all its objects."""
      self.socket.close()

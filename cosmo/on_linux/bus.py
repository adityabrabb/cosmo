"""Purpose: ask other programs over D-Bus, through which Linux's programs
talk to each other, without an extra package.
"""
import ctypes
import json
import queue
import threading
from ctypes import (CFUNCTYPE, byref, c_char, c_char_p, c_double, c_int,
                    c_int64, c_size_t, c_uint, c_uint64, c_void_p)

gio = ctypes.CDLL("libgio-2.0.so.0")
glib = ctypes.CDLL("libglib-2.0.so.0")
gobject = ctypes.CDLL("libgobject-2.0.so.0")
SESSION = 2                  # the bus of the signed-in user
CALL_SECONDS = 5
# ----- Called for each message: connection, message, incoming, unused
FILTER = CFUNCTYPE(c_void_p, c_void_p, c_void_p, c_int, c_void_p)

for library, name, result, inputs in (
      (gio, "g_bus_get_sync", c_void_p, [c_int, c_void_p, c_void_p]),
      (gio, "g_dbus_connection_get_unique_name", c_char_p, [c_void_p]),
      (gio, "g_dbus_connection_call_sync", c_void_p,
       [c_void_p, c_char_p, c_char_p, c_char_p, c_char_p, c_void_p, c_void_p,
        c_int, c_int, c_void_p, c_void_p]),
      (gio, "g_dbus_connection_add_filter", c_uint,
       [c_void_p, FILTER, c_void_p, c_void_p]),
      (gio, "g_dbus_message_get_member", c_char_p, [c_void_p]),
      (gio, "g_dbus_message_get_path", c_char_p, [c_void_p]),
      (gio, "g_dbus_message_get_body", c_void_p, [c_void_p]),
      (glib, "g_variant_parse", c_void_p,
       [c_void_p, c_char_p, c_void_p, c_void_p, c_void_p]),
      (glib, "g_variant_classify", c_char, [c_void_p]),
      (glib, "g_variant_n_children", c_size_t, [c_void_p]),
      (glib, "g_variant_get_child_value", c_void_p, [c_void_p, c_size_t]),
      (glib, "g_variant_get_string", c_char_p, [c_void_p, c_void_p]),
      (glib, "g_variant_get_boolean", c_int, [c_void_p]),
      (glib, "g_variant_get_int32", c_int, [c_void_p]),
      (glib, "g_variant_get_uint32", c_uint, [c_void_p]),
      (glib, "g_variant_get_int64", c_int64, [c_void_p]),
      (glib, "g_variant_get_uint64", c_uint64, [c_void_p]),
      (glib, "g_variant_get_double", c_double, [c_void_p]),
      (glib, "g_variant_unref", None, [c_void_p]),
      (glib, "g_free", None, [c_void_p]),
      (gobject, "g_object_unref", None, [c_void_p]),
      (glib, "g_error_free", None, [c_void_p])):
   function = getattr(library, name)
   function.restype, function.argtypes = result, inputs

READ = {b"b": lambda data: bool(glib.g_variant_get_boolean(data)),
        b"i": glib.g_variant_get_int32, b"u": glib.g_variant_get_uint32,
        b"x": glib.g_variant_get_int64, b"t": glib.g_variant_get_uint64,
        b"d": glib.g_variant_get_double}
TEXTS = (b"s", b"o", b"g")
PAIR, WRAPPED = b"{", b"v"


class Error(ctypes.Structure):
   """Purpose: match GLib's GError."""

   _fields_ = [("domain", c_uint), ("code", c_int), ("message", c_char_p)]


lock = threading.Lock()
waiting = {}                 # (path, member): where its values go
_connection = None


def connection():
   """Purpose: return the connection to the user's bus; raises if none."""
   global _connection
   with lock:
      if not _connection:
         error = c_void_p()
         _connection = gio.g_bus_get_sync(SESSION, None, byref(error))
         check(error)
         gio.g_dbus_connection_add_filter(_connection, sort, None, None)
   return _connection


def check(error: c_void_p):
   """Purpose: raise what GLib reports, if anything."""
   if error:
      text = Error.from_address(error.value).message or b""
      glib.g_error_free(error)
      raise OSError(text.decode(errors="replace"))


def own_name() -> str:
   """Purpose: return the name by which others can answer this program."""
   return gio.g_dbus_connection_get_unique_name(connection()).decode()


def quote(text: str) -> str:
   """Purpose: write a text as call takes it."""
   return json.dumps(text, ensure_ascii=False)


def value(data):
   """Purpose: turn one of GLib's variants into what Python has for it."""
   kind = glib.g_variant_classify(data)
   if kind in READ:
      return READ[kind](data)
   if kind in TEXTS:
      return glib.g_variant_get_string(data, None).decode(errors="replace")
   parts = []
   for i in range(glib.g_variant_n_children(data)):
      child = glib.g_variant_get_child_value(data, i)
      parts.append((glib.g_variant_classify(child), value(child)))
      glib.g_variant_unref(child)
   if kind == WRAPPED:
      return parts[0][1]
   if parts and parts[0][0] == PAIR:
      return dict(part for _, part in parts)
   return [part for _, part in parts]


def call(name: str, path: str, method: str, *inputs: str,
         seconds: float = CALL_SECONDS) -> list:
   """Purpose: call "interface.Method" of a program; return its answers.
   The inputs are in GLib's way to write them: 'uint32 5', quote("text").
   Raises OSError if that program is not there or refuses.
   """
   interface, _, member = method.rpartition(".")
   error = c_void_p()
   data = None
   if inputs:
      # ----- As in Python, a single one needs a comma behind it
      text = f"({', '.join(inputs)}{',' if len(inputs) == 1 else ''})"
      data = glib.g_variant_parse(None, text.encode(), None, None,
                                  byref(error))
      check(error)
   answer = gio.g_dbus_connection_call_sync(
      connection(), name.encode(), path.encode(), interface.encode(),
      member.encode(), data, None, 0, round(seconds*1000), None,
      byref(error))
   check(error)
   try:
      return value(answer)
   finally:
      glib.g_variant_unref(answer)


@FILTER
def sort(_, message, incoming, unused):
   """Purpose: pass on the values of a message that somebody waits for.
   This runs in GLib's own thread.
   """
   if incoming and waiting:
      path = gio.g_dbus_message_get_path(message) or b""
      member = gio.g_dbus_message_get_member(message) or b""
      place = waiting.get((path.decode(), member.decode()))
      if place:
         body = gio.g_dbus_message_get_body(message)
         place.put(value(body) if body else [])
   return message


class Answer:
   """Purpose: wait for a message that comes later, such as a signal."""

   def __init__(self, path: str, member: str):
      self.key = (path, member)
      self.place = queue.Queue()

   def __enter__(self):
      connection()
      waiting[self.key] = self.place
      return self

   def __exit__(self, *_):
      del waiting[self.key]

   def get(self, seconds: float) -> list:
      """Purpose: return its values; raises queue.Empty if none came."""
      return self.place.get(timeout=seconds)

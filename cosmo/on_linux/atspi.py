"""Purpose: call AT-SPI, through which Linux's screen readers learn what is
in a window, without an extra package.

An "accessible" is one thing on the screen: an app, a window, a button.
Whoever is handed one must give it back with release.
"""
import contextlib
import ctypes
import threading
from ctypes import POINTER, byref, c_char_p, c_int, c_uint, c_void_p

import constants as C
from unix import quiet

library = ctypes.CDLL("libatspi.so.0")
glib = ctypes.CDLL("libglib-2.0.so.0")
gobject = ctypes.CDLL("libgobject-2.0.so.0")
MOST_EVENTS = 5000           # news from programs, read before each look
# ----- States a thing can be in, by AT-SPI's numbers
ACTIVE, CHECKED, EDITABLE, ENABLED = 1, 4, 7, 8
FOCUSABLE, FOCUSED, PRESSED = 11, 12, 20
SELECTED, SENSITIVE, SHOWING = 23, 24, 25
ALL = 1                      # every state asked for must be there
IN_TREE_ORDER = 1
LABELLED_BY = 2
ON_SCREEN, IN_WINDOW = 0, 1  # where places are counted from
ANYWHERE = 6                 # scroll until it is visible, no matter where
OBJECT = "\ufffc"            # stands for a thing in the middle of a text


class Rect(ctypes.Structure):
   """Purpose: match AtspiRect."""

   _fields_ = [("left", c_int), ("top", c_int), ("width", c_int),
               ("height", c_int)]


class Array(ctypes.Structure):
   """Purpose: match GLib's GArray of pointers."""

   _fields_ = [("data", POINTER(c_void_p)), ("length", c_uint)]


class Error(ctypes.Structure):
   """Purpose: match GLib's GError."""

   _fields_ = [("domain", c_uint), ("code", c_int), ("message", c_char_p)]


# ----- name: (result, inputs). ASKS also take a place for an error.
THING, NUMBER = c_void_p, c_int
ASKS = {
   "accessible_get_child_count": (NUMBER, [THING]),
   "accessible_get_child_at_index": (THING, [THING, NUMBER]),
   "accessible_get_index_in_parent": (NUMBER, [THING]),
   "accessible_get_parent": (THING, [THING]),
   "accessible_get_name": (THING, [THING]),
   "accessible_get_description": (THING, [THING]),
   "accessible_get_role": (NUMBER, [THING]),
   "accessible_get_toolkit_name": (THING, [THING]),
   "accessible_get_toolkit_version": (THING, [THING]),
   "accessible_get_process_id": (c_uint, [THING]),
   "accessible_get_relation_set": (POINTER(Array), [THING]),
   "action_get_n_actions": (NUMBER, [THING]),
   "action_get_action_name": (THING, [THING, NUMBER]),
   "action_do_action": (NUMBER, [THING, NUMBER]),
   "component_get_extents": (POINTER(Rect), [THING, NUMBER]),
   "component_grab_focus": (NUMBER, [THING]),
   "component_scroll_to": (NUMBER, [THING, NUMBER]),
   "selection_select_child": (NUMBER, [THING, NUMBER]),
   "text_get_character_count": (NUMBER, [THING]),
   "text_get_text": (THING, [THING, NUMBER, NUMBER]),
   "collection_get_matches": (POINTER(Array), [THING, THING, NUMBER, NUMBER,
                                               NUMBER]),
}
TELLS = {
   "init": (NUMBER, []),
   "set_timeout": (None, [NUMBER, NUMBER]),
   "get_desktop": (THING, [NUMBER]),
   "accessible_get_state_set": (THING, [THING]),
   "state_set_contains": (NUMBER, [THING, NUMBER]),
   "state_set_new": (THING, [THING]),
   "state_set_add": (None, [THING, NUMBER]),
   "relation_get_relation_type": (NUMBER, [THING]),
   "relation_get_n_targets": (NUMBER, [THING]),
   "relation_get_target": (THING, [THING, NUMBER]),
   "match_rule_new": (THING, [THING, NUMBER, THING, NUMBER, THING, NUMBER,
                              THING, NUMBER, NUMBER]),
   **{f"accessible_get_{part}_iface": (THING, [THING]) for part in (
      "action", "component", "selection", "text", "collection")},
}
for table, more in ((ASKS, [c_void_p]), (TELLS, [])):
   for name, (result, inputs) in table.items():
      function = getattr(library, f"atspi_{name}")
      function.restype, function.argtypes = result, inputs + more
gobject.g_object_unref.argtypes = [c_void_p]
glib.g_free.argtypes = [c_void_p]
glib.g_error_free.argtypes = [c_void_p]
glib.g_array_free.argtypes = [c_void_p, c_int]
glib.g_main_context_iteration.argtypes = [c_void_p, c_int]

lock = threading.RLock()     # the library serves one thread at a time
ready = False


@contextlib.contextmanager
def talking():
   """Purpose: use the library, up to date with what programs reported."""
   global ready
   with lock:
      if not ready:
         # ----- Qt programs and Firefox take part only after this
         quiet("busctl", "--user", "set-property", "org.a11y.Bus",
               "/org/a11y/bus", "org.a11y.Status", "IsEnabled", "b", "true")
         if tell("init") > 1:
            raise OSError("this desktop has no accessibility service")
         tell("set_timeout", C.ANSWER_MS, C.ANSWER_MS)
         ready = True
      for _ in range(MOST_EVENTS):
         if not glib.g_main_context_iteration(None, 0):
            break
      yield


def tell(name: str, *inputs):
   """Purpose: call a function that cannot fail."""
   return getattr(library, f"atspi_{name}")(*inputs)


def ask(name: str, *inputs):
   """Purpose: call a function that asks a program; raises if it fails."""
   error = c_void_p()
   result = getattr(library, f"atspi_{name}")(*inputs, byref(error))
   if error:
      text = Error.from_address(error.value).message or b""
      glib.g_error_free(error)
      raise OSError(text.decode(errors="replace"))
   return result


def release(*things):
   """Purpose: give accessibles back; an empty one is skipped."""
   for thing in things:
      if thing:
         gobject.g_object_unref(thing)


def words(name: str, *inputs) -> str:
   """Purpose: call a function that returns text."""
   address = ask(name, *inputs)
   if not address:
      return ""
   text = ctypes.string_at(address).decode(errors="replace")
   glib.g_free(address)
   return text


@contextlib.contextmanager
def side(thing, part: str):
   """Purpose: use one side of a thing, such as "text"; None if it lacks it.
   """
   found = tell(f"accessible_get_{part}_iface", thing)
   try:
      yield found
   finally:
      release(found)


def children(thing):
   """Purpose: yield what is inside a thing; the caller releases each."""
   for i in range(ask("accessible_get_child_count", thing)):
      child = ask("accessible_get_child_at_index", thing, i)
      if child:
         yield child


def states(thing) -> set:
   """Purpose: return the states above that a thing is in."""
   found = tell("accessible_get_state_set", thing)
   if not found:
      return set()
   try:
      return {state for state in (
         ACTIVE, CHECKED, EDITABLE, ENABLED, FOCUSABLE, FOCUSED, PRESSED,
         SELECTED, SENSITIVE, SHOWING)
         if tell("state_set_contains", found, state)}
   finally:
      release(found)


def take(array) -> list:
   """Purpose: empty and free one of GLib's arrays of pointers."""
   if not array:
      return []
   found = [array.contents.data[i] for i in range(array.contents.length)]
   glib.g_array_free(array, 1)
   return found


def label_of(thing) -> str:
   """Purpose: return the name of the label that belongs to a text box."""
   name = ""
   for relation in take(ask("accessible_get_relation_set", thing)):
      if (tell("relation_get_relation_type", relation) == LABELLED_BY
            and tell("relation_get_n_targets", relation)):
         label = tell("relation_get_target", relation, 0)
         name = name or words("accessible_get_name", label)
         release(label)
      release(relation)
   return name


def contents(thing, most=-1, depth=0):
   """Purpose: return a thing's text, or None if it has none to give.
   Text in paragraphs, as in a web page's message box, is put together.
   """
   with side(thing, "text") as text:
      if not text:
         return None
      count = ask("text_get_character_count", text)
      shown = words("text_get_text", text, 0,
                    count if most < 0 else min(count, most))
   if OBJECT not in shown or depth > 5:
      return shown.replace(OBJECT, "")
   inside = []
   for child in children(thing):
      try:
         inside.append(contents(child, most, depth + 1) or "")
      finally:
         release(child)
   pieces = shown.split(OBJECT)
   inside += [""]*len(pieces)
   return "\n".join(filter(None, (
      part for pair in zip(pieces, inside) for part in pair)))


def focused(window):
   """Purpose: return the thing in a window that has the keyboard."""
   return look_for_focus(window) or search(window)


def look_for_focus(window):
   """Purpose: let the program find what has the keyboard, if it can."""
   with side(window, "collection") as collection:
      if not collection:
         return None
      wanted = tell("state_set_new", None)
      tell("state_set_add", wanted, FOCUSED)
      rule = tell("match_rule_new", wanted, ALL, None, ALL, None, ALL, None,
                  ALL, 0)
      try:
         found = take(ask("collection_get_matches", collection, rule,
                          IN_TREE_ORDER, 0, 0))
      finally:
         release(rule, wanted)
   # ----- The innermost comes last: a box in a page, not the page
   release(*found[:-1])
   return found[-1] if found else None


def search(thing, depth=0):
   """Purpose: find what has the keyboard by looking everywhere."""
   for child in children(thing):
      try:
         now = states(child)
      except OSError:
         now = set()
      found = search(child, depth + 1) if SHOWING in now and depth < 40 else (
         None)
      if found or FOCUSED in now:
         if found:
            release(child)
         return found or child
      release(child)
   return None

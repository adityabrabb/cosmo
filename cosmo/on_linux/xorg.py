"""Purpose: see and move the windows of X11 desktops.

The window managers agreed on a set of messages for this, whose names
begin with _NET.
"""
import constants as C
from on_linux import x11
from on_linux.x11 import look_up, tell_manager

REMOVE, ADD = 0, 1
# ----- Which of left, top, width and height are given, and by a pager
PLACE_AND_SIZE = 0b1111 << 8 | x11.FROM_PAGER << 12
NORMAL, DIALOG = "_NET_WM_WINDOW_TYPE_NORMAL", "_NET_WM_WINDOW_TYPE_DIALOG"


def need():
   """Purpose: raise with the reason if windows cannot be used here."""
   x11.connection()


def front():
   """Purpose: return the window the user is working in, or None."""
   found = look_up(x11.root(), "_NET_ACTIVE_WINDOW")
   return found[0] or None if found else None


def title_of(window) -> str:
   """Purpose: return a window's title."""
   title = window and (look_up(window, "_NET_WM_NAME")
                       or look_up(window, "WM_NAME"))
   return title.decode(errors="replace") if title else ""


def classes(window) -> list:
   """Purpose: return the two names a program gives its window."""
   found = window and look_up(window, "WM_CLASS")
   return found.decode(errors="replace").lower().split("\0")[:2] if (
      found) else []


def process_of(window) -> int:
   """Purpose: return the number of a window's program, or 0."""
   return (look_up(window, "_NET_WM_PID") or [0])[0]


def areas(window) -> list:
   """Purpose: return left, top, width and height of a window as the user
   sees it, and of all that its program draws, such as its shadow.
   """
   left, top, width, height = whole = x11.place_of(window)
   shadow = look_up(window, "_GTK_FRAME_EXTENTS") or [0, 0, 0, 0]
   return [[left + shadow[0], top + shadow[2],
            width - shadow[0] - shadow[1], height - shadow[2] - shadow[3]],
           whole]


def end(window):
   """Purpose: cut a window's program off. To end it by its number would be
   wrong for a Flatpak app.
   """
   with x11.display() as opened:
      x11.xlib.XKillClient(opened, window)


def windows() -> dict:
   """Purpose: map every open window to its title, the front one first."""
   top = x11.root()
   listed = (look_up(top, "_NET_CLIENT_LIST_STACKING")
             or look_up(top, "_NET_CLIENT_LIST") or [])
   normal, dialog = x11.atom(NORMAL), x11.atom(DIALOG)
   skipped = x11.atom("_NET_WM_STATE_SKIP_TASKBAR")
   found = {}
   for window in reversed(listed):
      title = title_of(window)
      kinds = look_up(window, "_NET_WM_WINDOW_TYPE") or [normal]
      state = look_up(window, "_NET_WM_STATE") or []
      # ----- Not panels and docks, nor what its program keeps to itself
      real = dialog in kinds or normal in kinds and skipped not in state
      if title and title not in C.HIDDEN_WINDOWS and real:
         found[window] = title
   return found


def to_front(window):
   """Purpose: ask for a window to be brought to the front."""
   tell_manager(window, "_NET_ACTIVE_WINDOW", x11.FROM_PAGER, 0, 0)


def ask_to_close(window):
   """Purpose: do what the X button of a window does."""
   tell_manager(window, "_NET_CLOSE_WINDOW", 0, x11.FROM_PAGER)


def fill_screen(window, how: int):
   """Purpose: maximize a window (ADD), or end that (REMOVE)."""
   tell_manager(window, "_NET_WM_STATE", how,
                x11.atom("_NET_WM_STATE_MAXIMIZED_VERT"),
                x11.atom("_NET_WM_STATE_MAXIMIZED_HORZ"), x11.FROM_PAGER)


def place(window, how: str):
   """Purpose: resize or snap one window."""
   if how == "minimize":
      with x11.display() as opened:
         x11.xlib.XIconifyWindow(opened, window,
                                 x11.xlib.XDefaultScreen(opened))
      return
   to_front(window)            # a minimized window comes back first
   fill_screen(window, ADD if how == "maximize" else REMOVE)
   if how not in ("left", "right"):
      return
   # ----- The first four numbers are for the first workspace
   left, top, width, height = look_up(x11.root(), "_NET_WORKAREA")[:4]
   edges = look_up(window, "_NET_FRAME_EXTENTS") or [0, 0, 0, 0]
   half = width//2
   tell_manager(window, "_NET_MOVERESIZE_WINDOW", PLACE_AND_SIZE,
                left + (half if how == "right" else 0), top,
                half - edges[0] - edges[1], height - edges[2] - edges[3])


def show_desktop():
   """Purpose: hide or bring back every window."""
   now = look_up(x11.root(), "_NET_SHOWING_DESKTOP") or [0]
   tell_manager(x11.root(), "_NET_SHOWING_DESKTOP", int(not now[0]))

"""Purpose: read and use the controls of a window by their names, through
AT-SPI, the interface that Linux's screen readers use.
"""
import time

import constants as C
from control import (BUTTON, CHECKBOX, DOCUMENT, DROPDOWN, FIELD, ITEM, LINK,
                     MENU_ITEM, OPTION, TAB, TEXT, UNKNOWN)
from control import Control as AnyControl
from on_linux import atspi, desktop
from on_linux.atspi import (ACTIVE, CHECKED, EDITABLE, ENABLED, FOCUSABLE,
                            FOCUSED, PRESSED, SELECTED, SENSITIVE, SHOWING,
                            ask, children, release, side, states, talking,
                            words)

# ----- What things are, by AT-SPI's numbers
CHECK_BOX, CHECK_MENU_ITEM, RADIO_BUTTON, RADIO_MENU_ITEM = 7, 8, 44, 45
TOGGLE_BUTTON, SWITCH, PASSWORD, TERMINAL = 62, 130, 40, 60
PAGE_TAB, MENU, POPUP_MENU, WINDOW, TEXT_BOX = 37, 33, 41, 69, 61
KINDS = {CHECK_BOX: CHECKBOX, CHECK_MENU_ITEM: MENU_ITEM, 10: "column",
         11: DROPDOWN, 26: ITEM, 27: "image", 29: TEXT, 32: ITEM,
         MENU: MENU_ITEM, 35: MENU_ITEM, PAGE_TAB: TAB, PASSWORD: FIELD,
         43: BUTTON, RADIO_BUTTON: OPTION, RADIO_MENU_ITEM: OPTION,
         51: "slider", 52: "number box", 56: ITEM, 57: "column",
         TERMINAL: DOCUMENT, TEXT_BOX: FIELD, TOGGLE_BUTTON: CHECKBOX,
         77: FIELD, 79: FIELD, 83: TEXT, 73: TEXT, 88: LINK, 91: ITEM,
         116: TEXT, 129: BUTTON, SWITCH: CHECKBOX}
TICKED = {CHECK_BOX, CHECK_MENU_ITEM, TOGGLE_BUTTON, SWITCH}
CLICKABLE = {BUTTON, CHECKBOX, DROPDOWN, LINK, ITEM, MENU_ITEM, OPTION, TAB}
# ----- What programs call a normal click, the best first
CLICKS = ("click", "press", "activate", "jump", "open", "toggle", "select",
          "check", "uncheck")
NAMELESS = "unnamed box"     # as many editors are
FOCUS_SECONDS = 0.5
FLOATING = {MENU, POPUP_MENU, WINDOW}   # not inside what opened them
ADDRESS_BARS = ("address and search bar", "enter address", "address bar")


class Control(AnyControl):
   """Purpose: hold one control and what AT-SPI says about it."""

   def __init__(self, thing, now: set, blocks: bool, measure):
      """Purpose: read what there is to know about one thing.
      blocks: its program stops answering while a dialog it opened after
      an action is there. measure: returns the place of a thing.
      """
      self.thing, self.measure = thing, measure
      self.blocks = blocks and SHOWING in now
      self.role = ask("accessible_get_role", thing)
      self.name = name_of(thing, self.role)
      self.kind = kind_of(self.role, now)
      self.enabled = bool(now & {ENABLED, SENSITIVE})
      self.password = self.role == PASSWORD
      self.field = self.kind == FIELD
      if self.field and not self.password:
         self.value = atspi.contents(thing, C.NAME_SHOWN) or ""
      if self.role in TICKED:
         self.state = "on" if now & {CHECKED, PRESSED} else "off"
      elif now & {SELECTED, CHECKED}:
         self.state = "selected"
      self.usable = self.enabled and (
         self.field or self.kind in CLICKABLE or self._acts())

   def _acts(self) -> bool:
      """Purpose: tell whether something without a known kind reacts."""
      if self.kind != UNKNOWN or not self.name:
         return False
      with side(self.thing, "action") as action:
         return bool(action)

   def press(self):
      """Purpose: do what a click on this control would do."""
      with talking():
         if self.field:
            self.focus()
            return
         if (self.blocks and self.kind in (BUTTON, MENU_ITEM)
               and self._by_hand()):
            return
         with side(self.thing, "action") as action:
            count = ask("action_get_n_actions", action) if action else 0
            if count:
               names = [words("action_get_action_name", action, i).lower()
                        for i in range(count)]
               best = next((names.index(click) for click in CLICKS
                            if click in names), 0)
               ask("action_do_action", action, best)
               return
         if not (self._pick() or self._by_mouse()):
            raise RuntimeError("it cannot be clicked by name")

   def _by_hand(self) -> bool:
      """Purpose: press it as the user would; tell if that was possible."""
      if desktop.ON_WAYLAND:
         # ----- A button takes a key, which leaves the mouse alone
         return self.kind == BUTTON and self._by_key()
      return self._by_mouse()

   def _by_key(self) -> bool:
      """Purpose: press a button with Space, once it has the keyboard."""
      if not self._grab():
         return False
      deadline = time.monotonic() + FOCUS_SECONDS
      while FOCUSED not in states(self.thing):
         if time.monotonic() > deadline:
            return False
         time.sleep(0.02)
      desktop.tap("space")
      return True

   def _by_mouse(self) -> bool:
      """Purpose: click its middle, if the user could do that too."""
      found = self.measure(self.thing)
      if not found or min(found[2:]) <= 0:
         return False
      left, top = found[0] + found[2]//2, found[1] + found[3]//2
      if not in_sight(self.thing, left, top, self.measure):
         return False
      desktop.click_at(left, top)
      return True

   def _pick(self) -> bool:
      """Purpose: choose a tab or an item, which its parent does."""
      parent = ask("accessible_get_parent", self.thing)
      try:
         with side(parent, "selection") as selection:
            return bool(selection and ask(
               "selection_select_child", selection,
               ask("accessible_get_index_in_parent", self.thing)))
      finally:
         release(parent)

   def _grab(self) -> bool:
      """Purpose: ask its program to give it the keyboard."""
      with side(self.thing, "component") as place:
         try:
            return bool(place and ask("component_grab_focus", place))
         except OSError:
            return False       # GTK 4 does not do this

   def focus(self):
      """Purpose: let the keyboard go to this control."""
      with talking():
         if not (self._grab() or self._by_mouse()):
            raise RuntimeError("it does not take the keyboard")

   def scroll(self):
      """Purpose: bring it into view; raises if it does not scroll."""
      with talking(), side(self.thing, "component") as place:
         if not place or not ask("component_scroll_to", place,
                                 atspi.ANYWHERE):
            raise RuntimeError("it does not scroll")

   def select_all(self):
      """Purpose: select the text of this box, which has the keyboard."""
      desktop.select_all()

   def box(self):
      """Purpose: return its place on the screen, or None."""
      try:
         with talking():
            found = self.measure(self.thing)
      except OSError:
         return None
      if not found:
         return None
      left, top, width, height = found
      return left, top, left + width, top + height

   def name_now(self) -> str:
      """Purpose: ask for the name again, in case it has changed."""
      with talking():
         return name_of(self.thing, self.role)


def name_of(thing, role: int) -> str:
   """Purpose: return what a user would call a thing."""
   name = words("accessible_get_name", thing)
   if not name and KINDS.get(role) == TEXT:
      name = atspi.contents(thing) or ""
   if not name:
      name = atspi.label_of(thing) or words("accessible_get_description",
                                            thing)
   if not name and KINDS.get(role) == FIELD:
      name = NAMELESS
   return " ".join(name.split())


def kind_of(role: int, now: set) -> str:
   """Purpose: name the kind of a thing the way the agent knows it."""
   if role == TEXT_BOX and EDITABLE not in now:
      return TEXT
   if role not in KINDS and {EDITABLE, FOCUSABLE} <= now:
      return FIELD                   # a message box on a web page
   return KINDS.get(role, UNKNOWN)


def extents(thing, kind: int):
   """Purpose: return left, top, width and height of a thing, or None."""
   with side(thing, "component") as place:
      found = place and ask("component_get_extents", place, kind)
      if not found:
         return None
      box = found.contents
      edges = box.left, box.top, box.width, box.height
      atspi.glib.g_free(found)
   return edges


def on_screen(thing):
   """Purpose: measure a thing where programs know their windows' places."""
   return extents(thing, atspi.ON_SCREEN)


def in_sight(thing, left: int, top: int, measure) -> bool:
   """Purpose: tell whether a place in a thing is not scrolled away, so
   that everything around the thing has this place too.
   """
   inner = held(thing)
   while inner and ask("accessible_get_role", inner) not in FLOATING:
      outer = ask("accessible_get_parent", inner)
      release(inner)
      inner = outer
      found = inner and measure(inner)
      if found and not (0 <= left - found[0] < found[2]
                        and 0 <= top - found[1] < found[3]):
         release(inner)
         return False
   release(inner)
   return True


def measure_in(window, frame):
   """Purpose: return what measures things in a window whose program knows
   only places in the window, as on Wayland and with GTK 4. Some count its
   shadow and some do not, which the shape tells; and some count in points
   that are several pixels wide, which the size tells.
   """
   own = extents(frame, atspi.IN_WINDOW)
   areas = [area for area in desktop.manager.areas(window) if area]
   if not areas or not own or min(own[2:]) <= 0:
      return lambda thing: None
   left, top, width, _ = min(areas, key=lambda area: abs(
      area[2]/own[2] - area[3]/own[3]))
   scale = width/own[2]

   def measure(thing):
      """Purpose: turn a thing's place in the window into one on screen."""
      found = extents(thing, atspi.IN_WINDOW)
      return found and (round(left + (found[0] - own[0])*scale),
                        round(top + (found[1] - own[1])*scale),
                        round(found[2]*scale), round(found[3]*scale))
   return measure


class Reader:
   """Purpose: fetch the controls of a window and its open menus."""

   def __init__(self):
      self.controls = []

   def read(self, window, everything: bool):
      """Purpose: fill in the controls; everything adds the hidden ones."""
      self.deadline = time.monotonic() + C.ANSWER_MS/1000
      with talking():
         app, frame = find(window)
         version = gtk(app) if app else 0
         self.blocks = version == 3
         self.measure = (
            measure_in(window, frame)
            if frame and (desktop.ON_WAYLAND or version == 4) else on_screen)
         try:
            for menu in menus(app) if app else ():
               try:
                  self._walk(menu, everything)
               finally:
                  release(menu)
            if frame:
               self._walk(frame, everything)
         finally:
            release(frame, app)

   def close(self):
      """Purpose: hand every control back."""
      with atspi.lock:
         release(*(control.thing for control in self.controls))
      self.controls = []

   def _walk(self, thing, everything: bool):
      """Purpose: fetch everything inside a thing, in reading order."""
      for child in children(thing):
         control = None
         try:
            if (len(self.controls) >= C.MOST_CONTROLS
                  or time.monotonic() > self.deadline):
               return
            now = states(child)
            if SHOWING not in now and not everything:
               continue
            control = Control(child, now, self.blocks, self.measure)
            self.controls.append(control)
            self._walk(child, everything)
         except OSError:
            pass             # it has just gone
         finally:
            if not control:
               release(child)


def find(window) -> tuple:
   """Purpose: find the app and the window that belong to a window.
   AT-SPI does not know the desktop's numbers, so the title, the program and
   which window is active must tell. Returns (None, None) if it takes no
   part.
   """
   title = desktop.title_of(window)
   number = desktop.manager.process_of(window)
   in_front = window == desktop.front()
   best, app_found, found = 1, None, None
   everyone = atspi.tell("get_desktop", 0)
   for app in children(everyone):
      try:
         same_app = ask("accessible_get_process_id", app) == number
         for frame in children(app):
            points = (2*(words("accessible_get_name", frame) == title)
                      + (in_front and ACTIVE in states(frame)))
            # ----- GNOME draws the title bars of X11 programs itself, as
            # ----- windows with the same title, so the program counts most
            if points and same_app:
               points += 4
            if points > best:
               release(found, app_found)
               best, app_found, found = points, held(app), frame
            else:
               release(frame)
      except OSError:
         pass                # this program hangs or has just ended
      finally:
         release(app)
   release(everyone)
   return app_found, found


def gtk(app) -> int:
   """Purpose: return which GTK an app was made with, or 0."""
   if words("accessible_get_toolkit_name", app).lower() != "gtk":
      return 0
   version = words("accessible_get_toolkit_version", app).split(".")[0]
   return int(version) if version.isdigit() else 0


def held(thing):
   """Purpose: keep a thing for longer; it must be released once more."""
   atspi.gobject.g_object_ref.argtypes = [atspi.c_void_p]
   atspi.gobject.g_object_ref(thing)
   return thing


def menus(app) -> list:
   """Purpose: find open menus and lists that float above a window."""
   found = []
   for each in children(app):
      if (ask("accessible_get_role", each) in FLOATING
            and SHOWING in states(each)):
         found.append(each)
      else:
         release(each)
   return found


def tab_names(window) -> list:
   """Purpose: name the tabs of any window, also one that is not in front."""
   reader = Reader()
   try:
      reader.read(window, True)
      return [control.name for control in reader.controls
              if control.role == PAGE_TAB and control.name][:C.MOST_TABS]
   except OSError:
      return []              # the window closed, or takes no part
   finally:
      reader.close()


class Box:
   """Purpose: describe what has the keyboard right now."""

   def __init__(self):
      self.kind = UNKNOWN
      self.name = ""
      self.label = ""
      self.password = False
      self.text = None       # None means it cannot be read
      window = desktop.front()
      if not window:
         return
      app = frame = thing = None
      with talking():
         try:
            app, frame = find(window)
            thing = frame and atspi.focused(frame)
            if thing:
               self._describe(thing)
         except OSError:
            pass             # the window closed or does not take part
         finally:
            release(thing, frame, app)

   def _describe(self, thing):
      """Purpose: read the box."""
      role = ask("accessible_get_role", thing)
      self.kind = kind_of(role, states(thing) - {FOCUSED})
      self.label = name_of(thing, role)
      self.password = role == PASSWORD
      if role == TERMINAL:
         self.name = "terminal"
      elif any(bar in self.label.lower() for bar in ADDRESS_BARS):
         self.name = "urlbar"
      self.text = None if self.password else atspi.contents(thing)

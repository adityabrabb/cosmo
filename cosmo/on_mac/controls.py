"""Purpose: read and use the controls of a window by their names, through
Accessibility, the interface that VoiceOver uses.
"""
import time

import constants as C
from control import (BUTTON, CHECKBOX, DOCUMENT, DROPDOWN, FIELD, ITEM, LINK,
                     MENU_ITEM, OPTION, TAB, TEXT, UNKNOWN)
from control import Control as AnyControl
from on_mac import ax, desktop
from on_mac.keys import click_at
from on_mac.screen import sharp_scale

KINDS = {"AXButton": BUTTON, "AXCheckBox": CHECKBOX, "AXCell": UNKNOWN,
         "AXColumn": UNKNOWN, "AXComboBox": FIELD, "AXHeading": TEXT,
         "AXImage": "image", "AXIncrementor": "number box", "AXLink": LINK,
         "AXDisclosureTriangle": CHECKBOX, "AXMenuBarItem": MENU_ITEM,
         "AXMenuButton": BUTTON, "AXMenuItem": MENU_ITEM,
         "AXPopUpButton": DROPDOWN, "AXRadioButton": OPTION, "AXRow": ITEM,
         "AXSlider": "slider", "AXStaticText": TEXT, "AXTextArea": FIELD,
         "AXTextField": FIELD}
# ----- These say more than the role does
FINER = {"AXTabButton": TAB, "AXSwitch": CHECKBOX, "AXToggle": CHECKBOX}
CLICKABLE = {BUTTON, CHECKBOX, DROPDOWN, LINK, ITEM, MENU_ITEM, OPTION, TAB}
CLICKS = ("AXPress", "AXPick", "AXConfirm", "AXOpen")
SECRET = "AXSecureTextField"
FACTS = ("AXRole", "AXSubrole", "AXTitle", "AXDescription", "AXValue",
         "AXEnabled", "AXSelected", "AXPosition", "AXSize", "AXTitleUIElement",
         "AXPlaceholderValue", "AXChildren")
# ----- What makes browsers, and apps made with one, name their controls
WAKERS = ("AXManualAccessibility", "AXEnhancedUserInterface")
WINDOW_MENU, MENU, SCROLLER = "AXMenuBar", "AXMenu", "AXScrollArea"
LONG_LISTS = {"AXTable", "AXOutline"}
NAMELESS = "unnamed box"     # as many editors are
ADDRESS_BARS = ("address and search bar", "enter address", "address bar",
                "smart search field")
MOST_LETTERS = 20000         # of a text; a terminal keeps far more


class Control(AnyControl):
   """Purpose: hold one control and what its program says about it."""

   def __init__(self, thing, known: dict):
      """Purpose: read what there is to know about one thing."""
      self.thing = thing
      self.class_name = known["AXRole"] or ""
      self.kind = kind_of(thing, known)
      self.name = name_of(known, self.kind)
      self.enabled = known["AXEnabled"] is not False
      self.password = known["AXSubrole"] == SECRET
      self.field = self.kind == FIELD
      value = known["AXValue"]
      if self.field and not self.password and isinstance(value, str):
         self.value = value[:C.NAME_SHOWN]
      if self.kind == CHECKBOX:
         self.state = "on" if value else "off"
      elif known["AXSelected"] or self.kind in (OPTION, TAB) and value:
         self.state = "selected"
      self.usable = self.enabled and (
         self.field or self.kind in CLICKABLE
         or self.kind == UNKNOWN and bool(self.name)
         and CLICKS[0] in ax.actions(thing))

   def press(self):
      """Purpose: do what a click on this control would do."""
      if self.field:
         self.focus()
         return
      able = ax.actions(self.thing)
      click = next((click for click in CLICKS if click in able), None)
      if click and ax.act(self.thing, click):
         return
      if ax.put(self.thing, "AXSelected", True):
         return              # an item of a list
      found = place_of(self.thing)
      if not found or found[0] >= found[2] or found[1] >= found[3]:
         raise RuntimeError("it cannot be clicked by name")
      left, top, right, bottom = found
      click_at((left + right)/2, (top + bottom)/2)

   def focus(self):
      """Purpose: let the keyboard go to this control."""
      ax.put(self.thing, "AXFocused", True)

   def scroll(self):
      """Purpose: bring it into view; raises if it does not scroll."""
      if not ax.act(self.thing, "AXScrollToVisible"):
         raise RuntimeError("it does not scroll")

   def select_all(self):
      """Purpose: select the text of this box, which has the keyboard."""
      desktop.select_all()

   def box(self):
      """Purpose: return its place on the screen in pixels, or None."""
      found = place_of(self.thing)
      scale = sharp_scale()
      return found and tuple(round(edge*scale) for edge in found)

   def name_now(self) -> str:
      """Purpose: ask for the name again, in case it has changed."""
      return name_of(read(self.thing), self.kind)


def read(thing) -> dict:
   """Purpose: return everything worth knowing about a thing."""
   return dict(zip(FACTS, ax.facts(thing, FACTS)))


def place_of(thing):
   """Purpose: return left, top, right and bottom, or None."""
   return ax.frame(*ax.facts(thing, ("AXPosition", "AXSize")))


def kind_of(thing, known: dict) -> str:
   """Purpose: name the kind of a thing the way the agent knows it."""
   kind = FINER.get(known["AXSubrole"]) or KINDS.get(known["AXRole"], UNKNOWN)
   if kind == FIELD and not (ax.can_put(thing, "AXValue")
                             or ax.can_put(thing, "AXSelectedText")):
      return DOCUMENT if known["AXRole"] == "AXTextArea" else TEXT
   return kind


def name_of(known: dict, kind: str) -> str:
   """Purpose: return what a user would call a thing."""
   label = known["AXTitleUIElement"]
   value = known["AXValue"]
   names = (known["AXTitle"], known["AXDescription"],
            value if kind in (TEXT, DROPDOWN) else None,
            (ax.fact(label, "AXValue") or ax.fact(label, "AXTitle"))
            if label else None,
            known["AXPlaceholderValue"], NAMELESS if kind == FIELD else None)
   name = next((n for n in names if isinstance(n, str) and n.strip()), "")
   return " ".join(name[:MOST_LETTERS].split())


def overlap(one, other):
   """Purpose: return the part that two places share, or None."""
   left, top = max(one[0], other[0]), max(one[1], other[1])
   right, bottom = min(one[2], other[2]), min(one[3], other[3])
   return (left, top, right, bottom) if left < right and top < bottom else (
      None)


class Reader:
   """Purpose: fetch the controls of a window and its open menus."""

   def __init__(self):
      self.controls = []

   def read(self, window, everything: bool):
      """Purpose: fill in the controls; everything adds the hidden ones."""
      self.deadline = time.monotonic() + C.ANSWER_MS/1000
      self.everything = everything
      thing = desktop.element(window)
      if not thing:
         return              # it has closed
      app = ax.as_app(desktop.process_of(window))
      if desktop.class_of(window).startswith(C.SLEEPY_WINDOWS):
         for waker in WAKERS:
            if not ax.fact(app, waker):
               ax.put(app, waker, True)
      bar = ax.fact(app, WINDOW_MENU)
      titles = list(ax.fact(bar, "AXChildren") or ()) if bar else []
      for title in titles:
         if ax.fact(title, "AXSelected"):
            self._walk(ax.fact(title, "AXChildren"), None)
      for menu in ax.fact(app, "AXChildren") or ():
         if ax.fact(menu, "AXRole") == MENU:
            self._walk(ax.fact(menu, "AXChildren"), None)
      self._walk(ax.fact(thing, "AXChildren"), place_of(thing))
      # ----- The menu bar comes last: it is always there
      self.controls += [Control(title, read(title)) for title in titles]

   def close(self):
      """Purpose: forget the controls."""
      self.controls = []

   def _walk(self, things, seen):
      """Purpose: fetch things and all that is in them, in reading order.
      seen: the part of the screen they show in, or None for all of it.
      """
      for child in things or ():
         if (len(self.controls) >= C.MOST_CONTROLS
               or time.monotonic() > self.deadline):
            return
         known = read(child)
         if known["AXRole"] is None:
            continue         # it has just gone
         where = ax.frame(known["AXPosition"], known["AXSize"])
         solid = where and where[0] < where[2] and where[1] < where[3]
         shared = overlap(where, seen) if solid and seen else seen
         if solid and seen and not shared and not self.everything:
            continue         # scrolled out of sight
         control = Control(child, known)
         at = len(self.controls)
         self.controls.append(control)
         inside = known["AXChildren"]
         if known["AXRole"] in LONG_LISTS and not self.everything:
            inside = ax.fact(child, "AXVisibleRows") or inside
         self._walk(inside, shared if known["AXRole"] == SCROLLER else seen)
         if control.kind == ITEM and not control.name:
            # ----- A row is called what its first words say
            control.name = next((c.name for c in self.controls[at + 1:]
                                 if c.name), "")
      # end for each child


def tab_names(window) -> list:
   """Purpose: name the tabs of any window, also one that is not in front."""
   reader = Reader()
   try:
      reader.read(window, True)
      return [control.name for control in reader.controls
              if control.kind == TAB and control.name][:C.MOST_TABS]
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
      thing = window and ax.fact(ax.as_app(desktop.process_of(window)),
                                 "AXFocusedUIElement")
      if not thing:
         return
      known = read(thing)
      self.kind = kind_of(thing, known)
      self.label = name_of(known, self.kind)
      self.password = known["AXSubrole"] == SECRET
      if desktop.class_of(window) in C.TERMINALS:
         self.name = "terminal"
      elif any(bar in self.label.lower() for bar in ADDRESS_BARS):
         self.name = "urlbar"
      value = known["AXValue"]
      if isinstance(value, str) and not self.password:
         self.text = value[-MOST_LETTERS:]

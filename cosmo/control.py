"""Purpose: describe one button, box or other control of a window.

Each system fills this in from what it tells screen readers.
"""
import constants as C

FIELD, DOCUMENT, DROPDOWN = "text box", "document", "dropdown"
BUTTON, CHECKBOX, MENU_ITEM = "button", "checkbox", "menu item"
LINK, ITEM, OPTION, TAB, TEXT = "link", "item", "option", "tab", "text"
UNKNOWN = "control"          # nothing worth telling the agent
COMMANDS = {BUTTON, CHECKBOX, MENU_ITEM}


class Control:
   """Purpose: hold one control. The systems add what can be done to it:
   press, focus, scroll, select_all, box (left, top, right, bottom or None)
   and name_now.
   """

   name = ""
   kind = UNKNOWN
   class_name = ""           # the program's own name for this kind
   value = ""
   state = ""                # "on", "off" or "selected"
   enabled = True
   password = False
   field = False             # text can be typed into it
   usable = False            # it can be clicked

   def __str__(self):
      """Purpose: describe the control in one line for the agent."""
      line = f"{self.kind}: {self.name[:C.NAME_SHOWN]}"
      if self.password:
         return line + " (password)"
      if (self.kind in (FIELD, DROPDOWN) and self.value
            and self.value != self.name):
         line += f" = {self.value[:C.NAME_SHOWN]!r}"
      if self.state:
         line += f" ({self.state})"
      return line if self.enabled else line + " (greyed out)"

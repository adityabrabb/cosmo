"""Purpose: show the test windows of forms.py on a Mac.

Usage: python form_mac.py form TITLE
       python form_mac.py chat TITLE line|lines|secret FILE
"""
import sys

import objc
from AppKit import (NSAlert, NSApplication,
                    NSApplicationActivationPolicyRegular,
                    NSBackingStoreBuffered, NSButton, NSMakeRect, NSObject,
                    NSSecureTextField, NSTextField, NSTextView, NSWindow,
                    NSWindowStyleMaskClosable, NSWindowStyleMaskTitled)

WIDTH, HEIGHT = 520, 420


class Helper(NSObject):
   """Purpose: do what the buttons and boxes ask for."""

   def pressed_(self, button):
      """Purpose: tell which button it was, or ask."""
      if button.title() != "Ask me":
         self.note.setStringValue_(f"Pressed {button.title()}")
         return
      alert = NSAlert.alloc().init()
      alert.window().setTitle_("Question")
      alert.setMessageText_("This will erase your notes")
      alert.addButtonWithTitle_("OK")
      alert.addButtonWithTitle_("Cancel")
      alert.runModal()

   def entered_(self, box):
      """Purpose: tell what was entered, or add it to the file."""
      if self.path:
         self.send(box.stringValue())
      else:
         self.note.setStringValue_(f"Entered {box.stringValue()}")

   def textView_doCommandBySelector_(self, box, command) -> bool:
      """Purpose: send on Enter instead of starting a new line."""
      if command != "insertNewline:":
         return False
      self.send(box.string())
      box.setString_("")
      return True

   @objc.python_method
   def send(self, text: str):
      """Purpose: add a line to the file."""
      with open(self.path, "a", encoding="utf-8") as sent:
         print(text, file=sent)

   def applicationShouldTerminateAfterLastWindowClosed_(self, app) -> bool:
      """Purpose: end with the window."""
      return True


def form(helper, add):
   """Purpose: fill the window with buttons and boxes."""
   helper.note = NSTextField.labelWithString_("Nothing yet")
   add(helper.note, 10, 10, 400)
   for i, name in enumerate(("Save", "Delete all", "Copy", "Copy", "Ask me")):
      add(NSButton.buttonWithTitle_target_action_(name, helper, "pressed:"),
          10 + i*100, 50, 95)
   add(NSButton.checkboxWithTitle_target_action_("Dark mode", None, None),
       10, 90, 200)
   for i, name in enumerate(("Title", "Search songs", "Secret")):
      box = (NSSecureTextField if name == "Secret" else NSTextField
             ).alloc().init()
      box.setAccessibilityLabel_(name)
      if name == "Title":
         box.setStringValue_("my old draft")
      box.setTarget_(helper)
      box.setAction_("entered:")
      box.cell().setSendsActionOnEndEditing_(False)
      add(box, 10, 130 + i*40, 400)


def chat(helper, add, kind: str, path: str):
   """Purpose: fill the window with one box that sends to a file."""
   helper.path = path
   if kind == "lines":
      box = NSTextView.alloc().initWithFrame_(NSMakeRect(0, 0, 480, 80))
      box.setDelegate_(helper)
   else:
      box = (NSSecureTextField if kind == "secret" else NSTextField
             ).alloc().init()
      box.setTarget_(helper)
      box.setAction_("entered:")
      box.cell().setSendsActionOnEndEditing_(False)
   add(box, 10, 10, 480, 80)
   box.window().makeFirstResponder_(box)


if __name__ == "__main__":
   what, title, *rest = sys.argv[1:]
   app = NSApplication.sharedApplication()
   app.setActivationPolicy_(NSApplicationActivationPolicyRegular)
   helper = Helper.alloc().init()
   helper.path = ""
   app.setDelegate_(helper)
   window = (NSWindow.alloc()
             .initWithContentRect_styleMask_backing_defer_(
                NSMakeRect(200, 200, WIDTH, HEIGHT),
                NSWindowStyleMaskTitled | NSWindowStyleMaskClosable,
                NSBackingStoreBuffered, False))
   window.setTitle_(title)

   def add(view, left: int, top: int, width: int, height=24):
      """Purpose: put something into the window, counted from the top."""
      view.setFrame_(NSMakeRect(left, HEIGHT - top - height, width, height))
      window.contentView().addSubview_(view)

   {"form": form, "chat": chat}[what](helper, add, *rest)
   window.makeKeyAndOrderFront_(None)
   app.activateIgnoringOtherApps_(True)
   app.run()

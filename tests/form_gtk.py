"""Purpose: show the test windows of forms.py on Linux.

Usage: python3 form_gtk.py form TITLE
       python3 form_gtk.py chat TITLE line|lines|secret FILE
"""
import sys

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402


def form(title: str, window, panel):
   """Purpose: fill the window with buttons and boxes."""
   note = Gtk.Label(label="Nothing yet")
   panel.add(note)

   def pressed(button):
      """Purpose: tell which button it was, or ask."""
      if button.get_label() != "Ask me":
         note.set_text(f"Pressed {button.get_label()}")
         return
      dialog = Gtk.MessageDialog(
         transient_for=window, modal=True, title="Question",
         buttons=Gtk.ButtonsType.OK_CANCEL, text="This will erase your notes")
      dialog.run()
      dialog.destroy()

   row = Gtk.Box()
   panel.add(row)
   for name in ("Save", "Delete all", "Copy", "Copy", "Ask me"):
      button = Gtk.Button(label=name)
      button.connect("clicked", pressed)
      row.add(button)
   panel.add(Gtk.CheckButton(label="Dark mode"))
   for name in ("Title", "Search songs", "Secret"):
      box = Gtk.Entry(visibility=name != "Secret",
                      text="my old draft" if name == "Title" else "")
      box.get_accessible().set_name(name)
      box.connect("activate",
                  lambda box: note.set_text(f"Entered {box.get_text()}"))
      panel.add(box)


def chat(title: str, window, panel, kind: str, path: str):
   """Purpose: fill the window with one box that sends to a file."""
   def send(box, text: str):
      """Purpose: add a line to the file."""
      with open(path, "a", encoding="utf-8") as sent:
         print(text, file=sent)

   if kind == "lines":
      box = Gtk.TextView(wrap_mode=Gtk.WrapMode.WORD)
      words = box.get_buffer()

      def key(_, event) -> bool:
         """Purpose: send on Enter instead of starting a new line."""
         if event.keyval != Gdk.KEY_Return:
            return False
         send(box, words.get_text(*words.get_bounds(), True))
         words.set_text("")
         return True
      box.connect("key-press-event", key)
   else:
      box = Gtk.Entry(visibility=kind != "secret")
      box.connect("activate", lambda box: send(box, box.get_text()))
   box.set_size_request(480, 80)
   panel.add(box)


if __name__ == "__main__":
   what, title, *rest = sys.argv[1:]
   window = Gtk.Window(title=title)
   window.connect("destroy", Gtk.main_quit)
   panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
   window.add(panel)
   {"form": form, "chat": chat}[what](title, window, panel, *rest)
   window.show_all()
   Gtk.main()

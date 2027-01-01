"""Purpose: see and move KDE's windows on Wayland.

KDE's window manager runs small scripts that are handed to it, and a script
can send its answer over D-Bus.
"""
import itertools
import json
import os
import queue
import signal
import threading

import constants as C
from on_linux import bus

KWIN = "org.kde.KWin"
SCRIPTING = "org.kde.kwin.Scripting"
PATH = "/cosmo"
SCRIPT_SECONDS = 3
LENT_SECONDS = 1.5
numbers = itertools.count(1)
# ----- Plasma 6 has new names for some of this
SCRIPT = """
const six = typeof workspace.windowList === 'function';
const active = six ? workspace.activeWindow : workspace.activeClient;
const all = (six ? workspace.stackingOrder : workspace.clientList())
   .filter(each => each.dialog || each.normalWindow && !each.skipTaskbar)
   .reverse().sort((one, two) => (two === active) - (one === active));
const wanted = all.find(each => String(each.internalId) === %(window)s);
const how = %(how)s;
function toFront() {
   wanted.minimized = false;
   if (six) workspace.activeWindow = wanted;
   else workspace.activeClient = wanted;
}
function list() {
   return all.map(each => {
      const inside = each.bufferGeometry;    // without KDE's title bar
      return {id: String(each.internalId), title: String(each.caption),
         front: each === active, process: each.pid,
         names: [String(each.resourceName), String(each.resourceClass),
            String(each.desktopFileName || '')],
         corner: [Math.round(inside.x), Math.round(inside.y)],
         frame: [each.x, each.y, each.x + each.width,
            each.y + each.height].map(Math.round)};
   });
}
function place() {
   if (how === 'minimize') { wanted.minimized = true; return; }
   toFront();
   const whole = how === 'maximize';
   wanted.setMaximize(whole, whole);
   if (how !== 'left' && how !== 'right') return;
   const area = workspace.clientArea(KWin.MaximizeArea, wanted);
   const half = Math.floor(area.width/2);
   wanted.frameGeometry = {x: area.x + (how === 'right' ? half : 0),
      y: area.y, width: half, height: area.height};
}
function pointer() {
   const size = workspace.virtualScreenSize;
   return [workspace.cursorPos.x, workspace.cursorPos.y, size.width,
      size.height].map(Math.round);
}
const jobs = {list: list, pointer: pointer, place: place,
   toFront: toFront, close: () => wanted.closeWindow(),
   desktop: () => workspace.slotToggleShowDesktop()};
let answer;
try {
   answer = {done: jobs[%(job)s]()};
} catch (error) {
   answer = {error: wanted ? String(error) : 'that window is closed'};
}
callDBus(%(asker)s, '%(path)s', 'cosmo.Answer', %(name)s,
   JSON.stringify(answer));
"""


def run(job: str, window: str = "", how: str = ""):
   """Purpose: let KDE do one of the jobs above; return its answer."""
   name = f"cosmo{next(numbers)}"
   file = C.RUNTIME_DIR/f"{bus.own_name()[1:]}.js"
   facts = {"job": job, "window": window, "how": how, "name": name,
            "asker": bus.own_name()}
   file.write_text(SCRIPT % {
      **{key: json.dumps(fact) for key, fact in facts.items()},
      "path": PATH}, encoding="utf-8")
   try:
      with bus.Answer(PATH, name) as answer:
         number = bus.call(KWIN, "/Scripting", f"{SCRIPTING}.loadScript",
                           bus.quote(str(file)), bus.quote(name))[0]
         try:
            start(number)
            found = json.loads(answer.get(SCRIPT_SECONDS)[0])
         finally:
            bus.call(KWIN, "/Scripting", f"{SCRIPTING}.unloadScript",
                     bus.quote(name))
   except queue.Empty:
      raise OSError("KDE did not answer") from None
   finally:
      file.unlink(missing_ok=True)
   if "error" in found:
      raise OSError(found["error"])
   return found.get("done")


def start(number: int):
   """Purpose: run a loaded script, which Plasma 5 keeps elsewhere."""
   try:
      bus.call(KWIN, f"/Scripting/Script{number}", "org.kde.kwin.Script.run")
   except OSError:
      bus.call(KWIN, f"/{number}", "org.kde.kwin.Script.run")


def need():
   """Purpose: raise with the reason if windows cannot be used here."""
   run("list")


def fact(window, name: str, otherwise):
   """Purpose: return one fact about a window, if it is still open."""
   return next((each[name] for each in run("list") if each["id"] == window),
               otherwise)


def front():
   """Purpose: return the window the user is working in, or None."""
   return next((each["id"] for each in run("list") if each["front"]), None)


def windows() -> dict:
   """Purpose: map every open window to its title, the front one first."""
   return {each["id"]: each["title"] for each in run("list")}


def title_of(window) -> str:
   """Purpose: return a window's title."""
   return fact(window, "title", "")


def classes(window) -> list:
   """Purpose: return the names a program gives its window."""
   return [name.lower() for name in fact(window, "names", []) if name]


def process_of(window) -> int:
   """Purpose: return the number of a window's program, or 0."""
   return fact(window, "process", 0)


def corner(window) -> tuple:
   """Purpose: return where a window begins; programs cannot know that."""
   return tuple(fact(window, "corner", [0, 0]))


def frame(window) -> tuple:
   """Purpose: return left, top, right and bottom of a window."""
   return tuple(fact(window, "frame", [0, 0, 0, 0]))


def pointer() -> tuple:
   """Purpose: return where the mouse is, and the screen's size."""
   return tuple(run("pointer"))


def to_front(window):
   """Purpose: ask for a window to be brought to the front."""
   run("toFront", window)


def ask_to_close(window):
   """Purpose: do what the X button of a window does."""
   run("close", window)


def end(window):
   """Purpose: end a window's program by force."""
   os.kill(process_of(window), signal.SIGKILL)


def place(window, how: str):
   """Purpose: resize or snap one window."""
   run("place", window, how)


def lend(text: str):
   """Purpose: put a text on the clipboard for a moment."""
   klipper = ("org.kde.klipper", "/klipper", "org.kde.klipper.klipper.{}")
   def clipboard(method: str, *inputs: str) -> list:
      """Purpose: ask KDE's clipboard program."""
      return bus.call(*klipper[:2], klipper[2].format(method), *inputs)

   def give_back():
      """Purpose: undo it, unless the user has copied something else."""
      if clipboard("getClipboardContents")[0] == text:
         clipboard("setClipboardContents", bus.quote(old))

   old = clipboard("getClipboardContents")[0]
   clipboard("setClipboardContents", bus.quote(text))
   threading.Timer(LENT_SECONDS, give_back).start()


def show_desktop():
   """Purpose: hide or bring back every window."""
   run("desktop")

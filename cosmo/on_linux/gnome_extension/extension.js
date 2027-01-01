// Purpose: let Cosmo list, switch, move and close GNOME's windows, and lend
// him the clipboard for a moment. Wayland gives programs no other way. This
// cannot type or click, and tells nobody what is in a window or on the
// clipboard; GNOME itself asks the user before Cosmo may type.
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import Meta from 'gi://Meta';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from
   'resource:///org/gnome/shell/extensions/extension.js';

const PATH = '/io/github/adityabrabb/cosmo/Windows';
const LENT_MS = 1500;
const PLACE = St.ClipboardType.CLIPBOARD;
const KINDS = ['image/png', 'text/plain;charset=utf-8', 'UTF8_STRING',
   'text/plain'];
const METHODS = `<node>
   <interface name="io.github.adityabrabb.cosmo.Windows">
      <method name="List"><arg type="s" direction="out"/></method>
      <method name="Front"><arg type="t" direction="in"/></method>
      <method name="Close"><arg type="t" direction="in"/></method>
      <method name="End"><arg type="t" direction="in"/></method>
      <method name="Place">
         <arg type="t" direction="in"/><arg type="s" direction="in"/>
      </method>
      <method name="Pointer"><arg type="(iiii)" direction="out"/></method>
      <method name="ShowDesktop"/>
      <method name="Lend"><arg type="s" direction="in"/></method>
   </interface>
</node>`;

// Purpose: tell whether a window is about to appear. It will then come to
// the front, which would undo a switch to another window.
function isComing(window) {
   const here = global.workspace_manager.get_active_workspace();
   return !window.minimized && window.located_on_workspace(here)
      && !window.get_compositor_private()?.visible;
}

// Purpose: list the windows a user would count, the last used one first.
function windows() {
   const all = global.display.get_tab_list(Meta.TabList.NORMAL_ALL, null)
      .filter(window => !isComing(window));
   const front = global.display.focus_window;
   if (front && !all.includes(front) && !front.is_override_redirect())
      all.push(front);
   return all;
}

// Purpose: find a window again; it may have closed.
function find(id) {
   const window = windows().find(each => each.get_id() === Number(id));
   if (!window)
      throw new Error('that window is closed');
   return window;
}

// Purpose: bring a window to the front. GNOME ignores old requests, and only
// the display knows the time here, outside of any click.
function toFront(window) {
   Main.activateWindow(window, global.display.get_current_time_roundtrip());
}

// Purpose: fill the screen with a window, or end that. GNOME 49 changed it.
function fill(window, whole) {
   const both = 'set_maximize_flags' in window
      ? [] : [Meta.MaximizeFlags.BOTH];
   if (whole)
      window.maximize(...both);
   else
      window.unmaximize(...both);
}

// Purpose: put a text on the clipboard, and what was there back soon after.
class Lender {
   constructor() {
      this._clipboard = St.Clipboard.get_default();
      this._timer = 0;          // runs while something is lent
   }

   lend(text) {
      if (this._timer) {
         // ----- What was there before the first text is still kept
         this._put(text);
         return;
      }
      const there = this._clipboard.get_mimetypes(PLACE);
      this._kind = KINDS.find(each => there.includes(each));
      this._old = null;
      if (this._kind) {
         this._clipboard.get_content(PLACE, this._kind, (_, old) => {
            // ----- GNOME frees "old" after this, so keep a copy. Giving
            // ----- freed memory back would freeze the whole desktop
            this._old = old?.get_size() ? new GLib.Bytes(old.toArray())
               : null;
            this._put(text);
         });
      } else {
         this._put(text);
      }
   }

   _put(text) {
      this._clipboard.set_text(PLACE, text);
      this.stop();
      this._timer = GLib.timeout_add(GLib.PRIORITY_DEFAULT, LENT_MS, () => {
         this._timer = 0;
         this._giveBack(text);
         return GLib.SOURCE_REMOVE;
      });
   }

   _giveBack(text) {
      // ----- Unless the user has copied something else meanwhile
      this._clipboard.get_text(PLACE, (_, now) => {
         if (now !== text)
            return;
         if (this._old)
            this._clipboard.set_content(PLACE, this._kind, this._old);
         else
            this._clipboard.set_text(PLACE, '');
      });
   }

   stop() {
      if (this._timer)
         GLib.source_remove(this._timer);
      this._timer = 0;
   }
}

class Windows {
   constructor() {
      this.lender = new Lender();
   }

   Lend(text) {
      this.lender.lend(text);
   }

   List() {
      const front = global.display.focus_window;
      return JSON.stringify(windows().map(window => {
         const frame = window.get_frame_rect();
         const whole = window.get_buffer_rect();
         return {
            id: window.get_id(), title: window.get_title() ?? '',
            front: window === front, process: window.get_pid(),
            names: [window.get_wm_class_instance() ?? '',
               window.get_wm_class() ?? '',
               window.get_gtk_application_id() ?? ''],
            frame: [frame.x, frame.y, frame.width, frame.height],
            whole: [whole.x, whole.y, whole.width, whole.height],
         };
      }));
   }

   Front(id) {
      toFront(find(id));
   }

   Close(id) {
      find(id).delete(global.display.get_current_time_roundtrip());
   }

   End(id) {
      find(id).kill();
   }

   Place(id, how) {
      const window = find(id);
      if (how === 'minimize') {
         window.minimize();
         return;
      }
      toFront(window);
      fill(window, how === 'maximize');
      if (how !== 'left' && how !== 'right')
         return;
      const area = window.get_work_area_current_monitor();
      const half = Math.floor(area.width / 2);
      window.move_resize_frame(true, area.x + (how === 'right' ? half : 0),
         area.y, half, area.height);
   }

   // Purpose: tell where the mouse is, and how large the screen is.
   Pointer() {
      const [x, y] = global.get_pointer();
      return [x, y, global.stage.width, global.stage.height];
   }

   ShowDesktop() {
      const space = global.workspace_manager.get_active_workspace();
      const shown = windows().filter(window => !window.minimized
         && window.located_on_workspace(space));
      if (shown.length) {
         this._hidden = shown.map(window => window.get_id());
         shown.forEach(window => window.minimize());
      } else {
         const back = windows().filter(
            window => this._hidden?.includes(window.get_id())).reverse();
         back.forEach(window => window.unminimize());
         // ----- The one used last comes to the front, as it was before
         if (back.length)
            toFront(back.at(-1));
      }
   }
}

export default class CosmoWindows extends Extension {
   enable() {
      this._windows = new Windows();
      this._offer = Gio.DBusExportedObject.wrapJSObject(METHODS,
         this._windows);
      this._offer.export(Gio.DBus.session, PATH);
   }

   disable() {
      this._offer.unexport();
      this._windows.lender.stop();
      this._offer = this._windows = null;
   }
}

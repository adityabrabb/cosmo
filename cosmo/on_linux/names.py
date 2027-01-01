"""Purpose: what things are called on Linux.

Programs go by the class of their windows in small letters. desktop.py
calls every terminal "terminal", because there are so many.
"""
import os
import re

SYSTEM_NAME = "Linux"
COMPUTER = "Linux PC"
TRASH = "Trash"
DESKDIVE = "deskdive"
# ----- DeskDive cannot click on Wayland, and asks at every start to look
OWN_EYES = bool(os.environ.get("WAYLAND_DISPLAY"))

DESKTOPS = {"gnome-shell", "plasmashell", "kwin_x11", "xfce4-panel",
            "xfdesktop", "xfwm4", "cinnamon", "nemo-desktop", "mate-panel",
            "marco", "budgie-panel", "lxqt-panel", "openbox", "polybar"}
# ----- They ask for passwords
GUARDS = {"polkit-gnome-authentication-agent-1",
          "polkit-kde-authentication-agent-1", "lxqt-policykit-agent",
          "lxpolkit", "mate-polkit", "gcr-prompter", "kwalletd5",
          "kwalletd6", "pinentry", "pinentry-gtk-2", "pinentry-gnome3",
          "pinentry-qt", "ksshaskpass", "ssh-askpass", "light-locker",
          "kscreenlocker_greet", "xscreensaver",
          "hyprpolkitagent", "swaylock", "hyprlock"}
# ----- They ask for permissions; some also choose files
PORTALS = {"xdg-desktop-portal", "xdg-desktop-portal-gnome",
           "xdg-desktop-portal-gtk", "xdg-desktop-portal-kde",
           "xdg-desktop-portal-hyprland", "hyprland-share-picker",
           "org.freedesktop.impl.portal.desktop.kde",
           "org.freedesktop.impl.portal.desktop.gnome",
           "org.freedesktop.impl.portal.desktop.gtk"}
# ----- What they change is hard to undo
TOOLS = {"gnome-system-monitor", "org.gnome.systemmonitor", "ksysguard",
         "systemmonitor", "plasma-systemmonitor", "xfce4-taskmanager",
         "mate-system-monitor", "gparted", "gpartedbin", "gnome-disks",
         "org.gnome.diskutility", "partitionmanager", "dconf-editor",
         "ca.desrt.dconf-editor", "synaptic", "gdebi-gtk", "pamac-manager",
         "gnome-software", "org.gnome.software", "plasma-discover",
         "discover", "mintinstall", "mintupdate", "update-manager",
         "software-properties-gtk", "snap-store", "octopi"}
FILE_MANAGERS = {"nautilus", "org.gnome.nautilus", "dolphin", "thunar",
                 "nemo", "caja", "pcmanfm", "pcmanfm-qt", "io.elementary.files",
                 "spacefm", "krusader", "doublecmd"}
LAUNCHERS = {"krunner", "rofi", "ulauncher", "albert", "synapse", "dmenu",
             "xfce4-appfinder", "kupfer"}
SETTINGS = {"gnome-control-center", "org.gnome.settings", "systemsettings",
            "systemsettings5", "xfce4-settings-manager", "gnome-tweaks",
            "org.gnome.tweaks", "cinnamon-settings", "cinnamon-settings.py",
            "mate-control-center", "lxqt-config"}

PROTECTED_PROGRAMS = DESKTOPS | GUARDS

# ----- Files
MAIN_FOLDERS = ("Desktop", "Documents", "Downloads", "Music", "Pictures",
                "Public", "Templates", "Videos")
PROGRAM_FOLDERS = {"snap"}
NOT_IN_NAMES = ""
# ----- Files that run when opened, and folders whose files run by themselves
RUNNABLE = re.compile(
   r"\.(sh|bash|zsh|fish|desktop|run|bin|appimage|py|pyw|pl|rb|js|jar|so|"
   r"deb|rpm|snap|flatpak|flatpakref|service|exe|msi)$", re.I)
SELF_RUNNING_FOLDERS = {"bin", "sbin"}
# ----- Page -> its name in GNOME, KDE, XFCE and Cinnamon. The first two and
# ----- the last have one settings program; XFCE has one for each page.
SETTINGS_PAGES = {
   "home": ("", "", "xfce4-settings-manager", ""),
   "bluetooth": ("bluetooth", "kcm_bluetooth", "blueman-manager", ""),
   "wifi": ("wifi", "kcm_networkmanagement", "nm-connection-editor",
            "network"),
   "display": ("display", "kcm_kscreen", "xfce4-display-settings",
               "display"),
   "sound": ("sound", "kcm_pulseaudio", "pavucontrol", "sound"),
   "battery": ("power", "kcm_powerdevilprofilesconfig",
               "xfce4-power-manager-settings", "power"),
   "notifications": ("notifications", "kcm_notifications",
                     "xfce4-notifyd-config", "notifications"),
   "background": ("background", "kcm_wallpaper", "xfdesktop-settings",
                  "backgrounds"),
   "mouse": ("mouse", "kcm_mouse", "xfce4-mouse-settings", "mouse"),
   "keyboard": ("keyboard", "kcm_keyboard", "xfce4-keyboard-settings",
                "keyboard"),
   "printers": ("printers", "kcm_printer_manager", "system-config-printer",
                "")}

# ----- Windows, by their class
TERMINAL_WINDOW = "terminal"
IS_TERMINAL = re.compile(
   r"term|konsole|console|kitty|alacritty|ghostty|ptyxis|"
   r"tilix|guake|tilda|yakuake|urxvt|rxvt|^st$|^st-|^foot|tabby|^hyper$|"
   r"^warp|contour|blackbox|^rio$|^wave$", re.I)
_CHROMES = ("google-chrome", "chromium", "brave", "microsoft-edge", "vivaldi",
            "opera", "com.google.chrome", "org.chromium.chromium",
            "com.brave.browser", "com.microsoft.edge")
_FOXES = ("firefox", "navigator", "librewolf", "zen", "org.mozilla")
# ----- Closing one of these can end many tabs or a running program
TABBED_WINDOWS = FILE_MANAGERS | {
   TERMINAL_WINDOW, *_CHROMES, *_FOXES, "chromium-browser", "brave-browser",
   "firefox_firefox", "firefox-esr", "org.mozilla.firefox", "code",
   "vscodium", "cursor", "gedit", "org.gnome.gedit", "org.gnome.texteditor",
   "gnome-text-editor", "kate", "xed", "mousepad", "pluma"}
# ----- Browsers, and the many apps made with one, name nothing until asked
SLEEPY_WINDOWS = (*_CHROMES, *_FOXES, "code", "vscodium", "cursor", "slack",
                  "discord", "spotify", "teams", "signal", "obsidian",
                  "claude", "whatsapp", "telegram")
HIDDEN_WINDOWS = {"Cosmo"}

TERMINALS = {TERMINAL_WINDOW}
# ----- Enter starts programs or changes the system in these
NO_MESSAGES = (DESKTOPS | GUARDS | TOOLS | FILE_MANAGERS | LAUNCHERS
               | SETTINGS)
NEVER_CLICK = GUARDS | {"deskdive"}
ASK_EVERY_CLICK = TOOLS | PORTALS
# ----- A program or script, as named in a search result or a download list
RISKY_FILE = re.compile(
   r"\.(sh|run|appimage|desktop|deb|rpm|jar|flatpakref|exe|msi)\b", re.I)

# ----- Browser -> (program, end of its window title)
BROWSERS = {"chrome": ("google-chrome", " - Google Chrome"),
            "chromium": ("chromium", " - Chromium"),
            "edge": ("microsoft-edge", "Edge"),
            "firefox": ("firefox", "Mozilla Firefox"),
            "brave": ("brave-browser", " - Brave")}
_SANS = "Inter,Cantarell,Ubuntu,Noto Sans,sans-serif"
BUBBLE_FONTS = ((_SANS, 12, 600), (_SANS, 10, 600))

# ----- own_voice.py leaves far-off chatter as soft as it is, so what remains
# ----- needs no second look at how close it is
CLEAN_SPEECH_RMS, NEAR_RMS, ECHO_MARGIN = 150, 0, 0

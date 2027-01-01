"""Purpose: what things are called on a Mac.

Programs go by their bundle identifiers in small letters, which are the
same in every language. desktop.py calls every terminal "terminal".
"""
import re

SYSTEM_NAME = "macOS"
COMPUTER = "Mac"
TRASH = "Trash"
DESKDIVE = "deskdive"
OWN_EYES = False             # DeskDive sees and clicks here

_CHROMES = ("com.google.chrome", "org.chromium.chromium", "com.brave.browser",
            "com.microsoft.edgemac", "com.vivaldi.vivaldi",
            "com.operasoftware.opera", "company.thebrowser.browser")
_FOXES = ("org.mozilla.firefox", "org.mozilla.librewolf", "app.zen-browser")
_EDITORS = ("com.microsoft.vscode", "com.vscodium", "com.todesktop",
            "com.exafunction.windsurf")
FILE_MANAGERS = {"com.apple.finder"}
SETTINGS = {"com.apple.systempreferences"}
LAUNCHERS = {"com.apple.spotlight", "com.apple.launchpad.launcher",
             "com.runningwithcrayons.alfred", "com.raycast.macos"}
DESKTOPS = {"com.apple.finder", "com.apple.dock", "com.apple.systemuiserver",
            "com.apple.controlcenter", "com.apple.windowmanager",
            "com.apple.notificationcenterui"}
# ----- They ask for passwords and permissions
GUARDS = {"com.apple.loginwindow", "com.apple.securityagent",
          "com.apple.usernotificationcenter", "com.apple.coreservices.uiagent",
          "com.apple.localauthentication.uiagent",
          "com.apple.universalaccessauthwarn"}
# ----- What they change is hard to undo
TOOLS = {"com.apple.activitymonitor", "com.apple.diskutility",
         "com.apple.keychainaccess", "com.apple.passwords",
         "com.apple.appstore", "com.apple.installer",
         "com.apple.migrateassistant", "com.apple.scripteditor2",
         "com.apple.automator", "com.apple.shortcuts",
         "com.apple.directoryutility"}

PROTECTED_PROGRAMS = DESKTOPS | GUARDS

# ----- Files
MAIN_FOLDERS = ("Desktop", "Documents", "Downloads", "Movies", "Music",
                "Pictures", "Public")
PROGRAM_FOLDERS = {"Library"}
NOT_IN_NAMES = ":"
# ----- Files that run when opened, and folders whose files run by themselves
RUNNABLE = re.compile(
   r"\.(app|command|tool|sh|bash|zsh|fish|terminal|workflow|action|scpt|"
   r"scptd|applescript|shortcut|py|pyw|pl|rb|js|jar|pkg|mpkg|dmg|iso|"
   r"prefpane|saver|plugin|mobileconfig|inetloc|fileloc|webloc|plist|"
   r"dylib|kext|exe|msi)$", re.I)
SELF_RUNNING_FOLDERS = {"bin", "Applications"}
_PANE = "x-apple.systempreferences:"
SETTINGS_PAGES = {
   "home": _PANE,
   "bluetooth": f"{_PANE}com.apple.BluetoothSettings",
   "wifi": f"{_PANE}com.apple.wifi-settings-extension",
   "display": f"{_PANE}com.apple.Displays-Settings.extension",
   "sound": f"{_PANE}com.apple.Sound-Settings.extension",
   "battery": f"{_PANE}com.apple.Battery-Settings.extension",
   "notifications": f"{_PANE}com.apple.Notifications-Settings.extension",
   "background": f"{_PANE}com.apple.Wallpaper-Settings.extension",
   "mouse": f"{_PANE}com.apple.Mouse-Settings.extension",
   "keyboard": f"{_PANE}com.apple.Keyboard-Settings.extension",
   "printers": f"{_PANE}com.apple.Print-Scan-Settings.extension"}

# ----- Windows, by their program
TERMINAL_WINDOW = "terminal"
IS_TERMINAL = re.compile(
   r"^com\.apple\.terminal$|iterm|kitty|alacritty|ghostty|wezterm|"
   r"^co\.zeit\.hyper$|^dev\.warp|tabby|^org\.contourterminal|"
   r"waveterm|^com\.raphaelamorim\.rio$", re.I)
# ----- Closing one of these can end many tabs or a running program
TABBED_WINDOWS = FILE_MANAGERS | {
   TERMINAL_WINDOW, *_CHROMES, *_FOXES, *_EDITORS, "com.apple.safari",
   "com.apple.dt.xcode"}
# ----- Browsers, and the many apps made with one, name nothing until asked
SLEEPY_WINDOWS = (*_CHROMES, *_FOXES, *_EDITORS, "com.tinyspeck.slackmacgap",
                  "com.hnc.discord", "com.spotify.client",
                  "com.microsoft.teams", "org.whispersystems.signal",
                  "md.obsidian", "com.anthropic.claude", "com.openai")
HIDDEN_WINDOWS = {"Cosmo"}

TERMINALS = {TERMINAL_WINDOW}
# ----- Enter starts programs or changes the system in these
NO_MESSAGES = (DESKTOPS | GUARDS | TOOLS | FILE_MANAGERS | LAUNCHERS
               | SETTINGS)
NEVER_CLICK = GUARDS | {"deskdive"}
ASK_EVERY_CLICK = TOOLS
# ----- A program or script, as named in a search result or a download list
RISKY_FILE = re.compile(
   r"\.(app|command|sh|pkg|mpkg|dmg|scpt|workflow|jar|mobileconfig|exe)\b",
   re.I)

# ----- Browser -> (app, end of its window title)
BROWSERS = {"safari": ("Safari", "Safari"),
            "chrome": ("Google Chrome", "Google Chrome"),
            "edge": ("Microsoft Edge", "Edge"),
            "firefox": ("Firefox", "Firefox"),
            "brave": ("Brave Browser", "Brave Browser")}
BUBBLE_FONTS = (("", 12, 600), ("", 10, 600))      # "" is the system's own

# ----- own_voice.py leaves far-off chatter as soft as it is, so what remains
# ----- needs no second look at how close it is
CLEAN_SPEECH_RMS, NEAR_RMS, ECHO_MARGIN = 150, 0, 0

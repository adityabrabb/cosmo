"""Purpose: what things are called on Windows."""
import re

SYSTEM_NAME = "Windows"
COMPUTER = "Windows PC"
TRASH = "Recycle Bin"
DESKDIVE = "deskdive.exe"
OWN_EYES = False             # DeskDive sees and clicks here

# ----- Programs that must keep running
PROTECTED_PROGRAMS = {"explorer.exe", "dwm.exe", "csrss.exe",
                      "winlogon.exe", "lsass.exe", "services.exe",
                      "wininit.exe", "svchost.exe", "smss.exe",
                      "sihost.exe", "fontdrvhost.exe"}

# ----- Files
MAIN_FOLDERS = ("Desktop", "Documents", "Downloads", "Music", "OneDrive",
                "Pictures", "Videos")
PROGRAM_FOLDERS = {"AppData"}
NOT_IN_NAMES = ":"           # opens a hidden stream of the file
# ----- Files that run when opened, and folders whose files run by themselves
RUNNABLE = re.compile(
   r"\.(exe|com|bat|cmd|ps1|psm1|vbs|vbe|jse?|wsf|hta|msi|msix|appx|scr|pif|"
   r"lnk|url|reg|cpl|dll|jar|pyw?)$", re.I)
SELF_RUNNING_FOLDERS = {"WindowsPowerShell", "PowerShell"}
SETTINGS_PAGES = {
   "home": "", "bluetooth": "bluetooth", "wifi": "network-wifi",
   "display": "display", "sound": "sound", "battery": "batterysaver",
   "apps": "appsfeatures", "updates": "windowsupdate",
   "storage": "storagesense", "notifications": "notifications",
   "background": "personalization-background", "mouse": "mousetouchpad",
   "keyboard": "easeofaccess-keyboard", "printers": "printers"}

# ----- Windows, by their class
TERMINAL_WINDOW = "CASCADIA_HOSTING_WINDOW_CLASS"
# ----- Closing one of these can end many tabs or a running program.
# ----- Chrome's kind is shared by apps made with it, such as VS Code.
TABBED_WINDOWS = {TERMINAL_WINDOW, "ConsoleWindowClass", "Chrome_WidgetWin_1",
                  "MozillaWindowClass", "CabinetWClass", "Notepad"}
# ----- Browsers, and the many apps made with one, name nothing until asked
SLEEPY_WINDOWS = ("Chrome", "Mozilla", "WinUIDesktop", "ApplicationFrame")
HIDDEN_WINDOWS = {"Cosmo", "Program Manager",
                  "Windows Input Experience"}

# ----- Programs, by their file
TERMINALS = {"windowsterminal.exe", "conhost.exe", "openconsole.exe",
             "cmd.exe", "powershell.exe", "pwsh.exe", "mintty.exe",
             "wezterm-gui.exe", "alacritty.exe"}
# ----- Enter starts programs or changes the system in these
NO_MESSAGES = {"explorer.exe", "searchhost.exe", "searchapp.exe",
               "startmenuexperiencehost.exe", "taskmgr.exe", "regedit.exe",
               "mmc.exe", "powershell_ise.exe", "consent.exe",
               "credentialuibroker.exe", "systemsettings.exe",
               "setuphost.exe", "msiexec.exe"}
NEVER_CLICK = {"deskdive.exe", "consent.exe", "credentialuibroker.exe",
               "lockapp.exe", "logonui.exe", "python.exe", "pythonw.exe"}
ASK_EVERY_CLICK = {"regedit.exe", "mmc.exe", "msiexec.exe", "taskmgr.exe",
                   "setuphost.exe", "sechealthui.exe"}
# ----- A program or script, as named in a search result or a download list
RISKY_FILE = re.compile(
   r"\.(exe|bat|cmd|ps1|vbs|vbe|jse|wsf|hta|msi|scr|pif|lnk|url|reg)\b",
   re.I)

# ----- Browser -> (program, end of its window title)
BROWSERS = {"chrome": ("chrome.exe", " - Google Chrome"),
            "edge": ("msedge.exe", "Edge"),
            "firefox": ("firefox.exe", "Mozilla Firefox"),
            "brave": ("brave.exe", " - Brave")}
BUBBLE_FONTS = (("Segoe UI Semibold", 12, 600), ("Segoe UI", 10, 600))

# ----- Without our voice, the microphone also makes far-off chatter loud
CLEAN_SPEECH_RMS, NEAR_RMS, ECHO_MARGIN = 400, 450, 5.0

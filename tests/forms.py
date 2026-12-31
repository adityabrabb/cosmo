"""Purpose: open small real windows for the tests to read and click.

Windows makes them with PowerShell, Linux with GTK (form_gtk.py) and the
Mac with AppKit (form_mac.py). All three look and behave alike.
"""
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).parent
# ----- Buttons that tell what was pressed, and boxes that tell what was
# ----- entered
FORM = """
Add-Type -AssemblyName System.Windows.Forms
$form = New-Object Windows.Forms.Form -Property @{Text='%s'; Width=520
   Height=420}
$panel = New-Object Windows.Forms.FlowLayoutPanel -Property @{Dock='Fill'}
$form.Controls.Add($panel)
$note = New-Object Windows.Forms.Label -Property @{Text='Nothing yet'
   Width=400}
$panel.Controls.Add($note)
foreach ($name in 'Save','Delete all','Copy','Copy','Ask me') {
   $b = New-Object Windows.Forms.Button -Property @{Text=$name; Width=90}
   if ($name -eq 'Ask me') {
      $b.Add_Click({ [void][Windows.Forms.MessageBox]::Show($form,
         'This will erase your notes', 'Question', 'OKCancel') })
   } else { $b.Add_Click({ $note.Text = 'Pressed ' + $this.Text }) }
   $panel.Controls.Add($b) }
$tick = New-Object Windows.Forms.CheckBox -Property @{Text='Dark mode'}
$panel.Controls.Add($tick)
foreach ($name in 'Title','Search songs','Secret') {
   $box = New-Object Windows.Forms.TextBox -Property @{Width=400
      AccessibleName=$name}
   if ($name -eq 'Title') { $box.Text = 'my old draft' }
   if ($name -eq 'Secret') { $box.UseSystemPasswordChar = $true }
   $box.Add_KeyDown({ if ($_.KeyCode -eq 'Return') {
      $note.Text = 'Entered ' + $this.Text; $_.SuppressKeyPress = $true } })
   $panel.Controls.Add($box) }
[void]$form.ShowDialog()
"""
# ----- A text box whose Enter key "sends" by adding a line to a file
CHAT = """
Add-Type -AssemblyName System.Windows.Forms
$form = New-Object Windows.Forms.Form -Property @{Text='%s'; Width=500}
$box = New-Object Windows.Forms.TextBox -Property @{Dock='Top'; %s}
$box.Add_KeyDown({ if ($_.KeyCode -eq 'Return') {
   Add-Content -Encoding UTF8 -LiteralPath '%s' -Value $box.Text
   $box.Text = ''; $_.SuppressKeyPress = $true } })
$form.Controls.Add($box); [void]$form.ShowDialog()
"""
OPTIONS = {"line": "", "lines": "Multiline=$true; Height=80",
           "secret": "UseSystemPasswordChar=$true"}


def form(title: str) -> subprocess.Popen:
   """Purpose: open the window with buttons and boxes."""
   return show(FORM % title, "form", title)


def chat(title: str, kind: str, sent: Path) -> subprocess.Popen:
   """Purpose: open a pretend chat; what it sends is added to a file."""
   return show(CHAT % (title, OPTIONS[kind], sent), "chat", title, kind,
               str(sent))


def show(script: str, *words: str) -> subprocess.Popen:
   """Purpose: open a window the way this system does."""
   if sys.platform == "win32":
      return subprocess.Popen(
         ["powershell", "-NoProfile", "-STA", "-Command", script],
         creationflags=subprocess.CREATE_NO_WINDOW)
   # ----- GTK comes with Linux's own Python, not with this one
   command = ([sys.executable, HERE/"form_mac.py"]
              if sys.platform == "darwin"
              else ["/usr/bin/python3", HERE/"form_gtk.py"])
   return subprocess.Popen([*command, *words])

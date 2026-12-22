<# Purpose: set up Cosmo. Everything goes inside this folder, apart
   from the desktop shortcut and the speech model's shared cache.

   -NoGpu       skip the NVIDIA speech libraries (about 1.3 GB)
   -NoShortcut  do not create the desktop shortcut
   -Python      use this Python as it is, without a new environment
#>
param([switch]$NoGpu, [switch]$NoShortcut, [string]$Python)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = $PSScriptRoot

# ----- DeskDive is pinned, and its download is checked before use
$version = 'v0.4.1'
$file = 'deskdive-x86_64-pc-windows-msvc.zip'
$sha256 = '17aafd418e6fd279a26078e4aff93f73de8f506dd3487e52297969a61e2df9fa'

function Invoke-Checked {
   # Purpose: run a program and stop the install if it fails.
   $program, $rest = $args
   & $program @rest
   if ($LASTEXITCODE -ne 0) { throw "Failed: $args" }
}

function Find-Python {
   # Purpose: return the path of a 64-bit Python 3.11 or newer. The speech
   # packages exist for Intel and AMD only; ARM PCs can run that version.
   # (No quotes in this line: Windows PowerShell would drop them.)
   $test = 'import sys, sysconfig; print(sysconfig.get_platform()); ' +
      'print(sys.version_info >= (3, 11)); print(sys.executable)'
   foreach ($try in @('python'), @('py', '-3')) {
      if (-not (Get-Command $try[0] -ErrorAction SilentlyContinue)) {
         continue
      }
      $options = @($try | Select-Object -Skip 1)
      $kind, $new, $found = & $try[0] @options -c $test
      if ($LASTEXITCODE -eq 0 -and $kind -eq 'win-amd64' -and
            $new -eq 'True') { return $found }
   }
   throw 'Install Python 3.11 or newer, "Windows installer (64-bit)", ' +
      'from python.org first. Tick "Add python.exe to PATH".'
}

# ----- Python packages
if (-not $Python) {
   $Python = "$root\.venv\Scripts\python.exe"
   if (-not (Test-Path $Python)) {
      Invoke-Checked (Find-Python) -m venv "$root\.venv"
   }
   $pip = '-m', 'pip', 'install', '--disable-pip-version-check', '-q'
   Write-Host 'Installing Python packages...'
   Invoke-Checked $Python @pip -r "$root\requirements.txt"
   $nvidia = Get-Command nvidia-smi -ErrorAction SilentlyContinue
   if ($nvidia -and -not $NoGpu) {
      Write-Host 'NVIDIA GPU found, installing its libraries (about 1.3 GB)...'
      $loud = $pip | Where-Object { $_ -ne '-q' }
      Invoke-Checked $Python @loud -r "$root\requirements-gpu.txt"
   }
}

# ----- DeskDive: lets the agent see the screen, click and type
$deskdive = "$root\.runtime\deskdive"
if (-not (Test-Path "$deskdive\deskdive.exe")) {
   Write-Host "Downloading DeskDive $version..."
   $zip = "$root\.runtime\$file"
   New-Item -ItemType Directory -Force "$root\.runtime" | Out-Null
   $url = 'https://github.com/lymvista/DeskDive/releases/download'
   Invoke-WebRequest "$url/$version/$file" -OutFile $zip -UseBasicParsing
   if ((Get-FileHash $zip -Algorithm SHA256).Hash -ne $sha256) {
      Remove-Item $zip
      throw 'The DeskDive download does not match its known checksum.'
   }
   $unpacked = "$root\.runtime\unpacked"
   Expand-Archive $zip $unpacked -Force
   $exe = Get-ChildItem $unpacked -Recurse -Filter deskdive.exe |
      Select-Object -First 1
   Move-Item $exe.DirectoryName $deskdive
   Remove-Item $zip
   if (Test-Path $unpacked) { Remove-Item $unpacked -Recurse }
}

# ----- Desktop shortcut without a console window
if (-not $NoShortcut) {
   $name = (Split-Path $Python -Leaf) -replace '^python', 'pythonw'
   $desktop = [Environment]::GetFolderPath('Desktop')
   $shell = New-Object -ComObject WScript.Shell
   $link = $shell.CreateShortcut("$desktop\Cosmo.lnk")
   $link.TargetPath = Join-Path (Split-Path $Python) $name
   $link.Arguments = "`"$root\handsfree\app.py`""
   $link.WorkingDirectory = $root
   $link.IconLocation = "$root\handsfree\bloo.ico"
   $link.Save()
   Write-Host 'Created the desktop shortcut "Cosmo".'
}

$agents = 'claude', 'codex', 'opencode' |
   Where-Object { Get-Command $_ -ErrorAction SilentlyContinue }
if ($agents) { Write-Host "Agents found: $($agents -join ', ')" }
else { Write-Host 'No agent found yet. See the README for the choices.' }
Write-Host 'Done. The first start downloads the speech model and the voice (0.6 to 1.6 GB).'

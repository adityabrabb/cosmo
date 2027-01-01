#!/bin/bash
# Purpose: set up Cosmo on Linux or a Mac. Everything goes inside this
# folder, apart from the app's icon, the speech model's shared cache and, in
# GNOME, a small extension.
#
#   --no-gpu    skip the NVIDIA speech libraries (about 1.3 GB)
#   --no-icon   do not add Cosmo to your apps
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
root=$PWD
system=$(uname -s)-$(uname -m)
gpu=yes icon=yes
for option in "$@"; do
   case $option in
      --no-gpu) gpu=no ;;
      --no-icon) icon=no ;;
      *) sed -n '2,7s/^# \{0,1\}//p' "$0"; exit 2 ;;
   esac
done

stop() {
   # Purpose: say why it cannot go on, and end.
   printf '%s\n' "$@" >&2
   exit 1
}

# ----- DeskDive is pinned, and its download is checked before use
version=v0.4.1
case $system in
   Linux-x86_64) target=x86_64-unknown-linux-gnu
      sha256=e4ee68918f1ed86cec87a62f3a5f2a192a8b5a0521c01ecdfff219a7a7921633 ;;
   Linux-aarch64) target=aarch64-unknown-linux-gnu
      sha256=e53839cca419d195a6786e9c94ca76111413f28c63df96d8bc0191f2b11924f9 ;;
   Darwin-arm64) target=aarch64-apple-darwin
      sha256=ac26897444fafcc3293e45ff486a774e16a71e9b2b8cd2c8c7f46e4036376ee3 ;;
   Darwin-x86_64) stop 'Cosmo needs a Mac with an Apple chip: its speech' \
      'packages no longer exist for Intel Macs.' ;;
   *) stop "Cosmo does not run on $system. Windows has install.ps1." ;;
esac

find_python() {
   # Purpose: print the path of a Python 3.11 or newer that has tkinter.
   local try
   for try in python3.13 python3.12 python3.11 python3; do
      if "$try" -c 'import sys, tkinter, ensurepip
sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then
         command -v "$try"
         return
      fi
   done
   return 1
}

missing_libraries() {
   # Purpose: name what Linux lacks, one per line.
   "$1" - <<'END'
import ctypes, shutil
for name in ("libX11.so.6", "libXext.so.6", "libXtst.so.6", "libcairo.so.2",
             "libpangocairo-1.0.so.0", "libatspi.so.0",
             "libpulse-simple.so.0"):
   try:
      ctypes.CDLL(name)
   except OSError:
      print(name)
for name in ("pactl", "xdg-open", "gio", "curl"):
   if not shutil.which(name):
      print(name)
END
}

packages='Install what is missing first:
  Ubuntu, Debian, Mint:  sudo apt install python3-tk python3-venv curl \
     xdg-utils pulseaudio-utils libpulse0 libatspi2.0-0 libxtst6 \
     libpangocairo-1.0-0 libglib2.0-bin
  Fedora:  sudo dnf install python3-tkinter curl xdg-utils pulseaudio-utils \
     pulseaudio-libs at-spi2-core libXtst pango glib2
  Arch:  sudo pacman -S --needed python tk curl xdg-utils libpulse \
     at-spi2-core libxtst pango glib2'
[[ $system == Darwin* ]] && packages='Install Python 3.11 or newer from
python.org first, or with: brew install python@3.13 python-tk@3.13'

python=$(find_python) ||
   stop 'No Python 3.11 or newer with tkinter was found.' "$packages"
if [[ $system == Linux* ]]; then
   missing=$(missing_libraries "$python")
   # ----- Sway and Hyprland leave screenshots to this program
   if [[ -n ${SWAYSOCK:-}${HYPRLAND_INSTANCE_SIGNATURE:-} ]] &&
         ! command -v grim >/dev/null; then
      missing+=${missing:+$'\n'}'grim (the package has the same name)'
   fi
   [[ -z $missing ]] || stop "Missing:" "$missing" "$packages"
fi

# ----- Python packages
[[ -x .venv/bin/python ]] || "$python" -m venv .venv
pip=(.venv/bin/python -m pip install --disable-pip-version-check)
echo 'Installing Python packages...'
"${pip[@]}" -q -r requirements.txt
if [[ $gpu == yes && $system == Linux-x86_64 ]] &&
      command -v nvidia-smi >/dev/null; then
   echo 'NVIDIA GPU found, installing its libraries (about 1.3 GB)...'
   "${pip[@]}" -r requirements-gpu.txt
fi

# ----- DeskDive: lets the agent see the screen, click and type
if [[ ! -x .runtime/deskdive/deskdive ]]; then
   echo "Downloading DeskDive $version..."
   file=deskdive-$target.tar.gz
   mkdir -p .runtime
   curl -fsSL -o ".runtime/$file" \
      "https://github.com/lymvista/DeskDive/releases/download/$version/$file"
   if command -v sha256sum >/dev/null; then sum=(sha256sum)
   else sum=(shasum -a 256); fi
   found=$("${sum[@]}" ".runtime/$file" | cut -d' ' -f1)
   if [[ $found != "$sha256" ]]; then
      rm ".runtime/$file"
      stop 'The DeskDive download does not match its known checksum.'
   fi
   unpacked=$(mktemp -d .runtime/unpacked.XXXXXX)
   tar -xzf ".runtime/$file" -C "$unpacked"
   program=$(find "$unpacked" -type f -name deskdive | head -n 1)
   [[ -n $program ]] || stop 'The DeskDive download holds no program.'
   mkdir -p .runtime/deskdive
   mv "$(dirname "$program")"/* .runtime/deskdive/
   chmod +x .runtime/deskdive/deskdive
   rm -r "$unpacked" ".runtime/$file"
fi

# ----- An icon to start it with. An app started that way does not know
# ----- the terminal's PATH, where the agents are, so it is written down.
if [[ $icon == yes && $system == Linux* ]]; then
   apps=${XDG_DATA_HOME:-$HOME/.local/share}/applications
   mkdir -p "$apps"
   cat >"$apps/cosmo.desktop" <<END
[Desktop Entry]
Type=Application
Name=Cosmo
Comment=Control this PC by voice
Exec=env "PATH=$PATH" "$root/.venv/bin/python" "$root/cosmo/app.py"
Icon=$root/cosmo/bloo.png
Categories=Utility;Accessibility;
END
   echo 'Added "Cosmo" to your apps.'
elif [[ $icon == yes ]]; then
   app=$HOME/Applications/Cosmo.app
   mkdir -p "$app/Contents/MacOS" "$app/Contents/Resources"
   cat >"$app/Contents/Info.plist" <<'END'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
   "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
   <key>CFBundleIdentifier</key><string>io.github.adityabrabb.cosmo</string>
   <key>CFBundleName</key><string>Cosmo</string>
   <key>CFBundleExecutable</key><string>Cosmo</string>
   <key>CFBundleIconFile</key><string>bloo</string>
   <key>CFBundlePackageType</key><string>APPL</string>
   <key>LSUIElement</key><true/>
   <key>NSMicrophoneUsageDescription</key>
   <string>Cosmo listens for what you ask. It stays on this Mac.</string>
   <key>NSAppleEventsUsageDescription</key>
   <string>Cosmo can restart or shut down this Mac when you say so.</string>
</dict></plist>
END
   # ----- macOS takes an app that is a script for an Intel one
   printf '#!/bin/bash\nexport PATH=%q\nexec arch -%s %q %q\n' "$PATH" \
      "$(uname -m)" "$root/.venv/bin/python" "$root/cosmo/app.py" \
      >"$app/Contents/MacOS/Cosmo"
   chmod +x "$app/Contents/MacOS/Cosmo"
   sips -s format icns cosmo/bloo.png \
      --out "$app/Contents/Resources/bloo.icns" >/dev/null || true
   codesign --force --sign - "$app"
   echo 'Added "Cosmo" to the Applications folder in your home folder.'
fi

# ----- On Wayland, only an extension of GNOME can see and move windows.
# ----- GNOME looks for new ones when the user signs in.
if [[ $system == Linux* && :${XDG_CURRENT_DESKTOP:-}: == *:GNOME:* ]]; then
   extension=cosmo-windows@adityabrabb.github.io
   folder=${XDG_DATA_HOME:-$HOME/.local/share}/gnome-shell/extensions
   mkdir -p "$folder/$extension"
   cp cosmo/on_linux/gnome_extension/* "$folder/$extension/"
   enabled=$(gsettings get org.gnome.shell enabled-extensions)
   if [[ $enabled != *"'$extension'"* ]]; then
      enabled=${enabled#@as }
      [[ $enabled == '[]' ]] && enabled='[' || enabled="${enabled%]}, "
      gsettings set org.gnome.shell enabled-extensions \
         "$enabled'$extension']"
   fi
   if [[ ${XDG_SESSION_TYPE:-} == wayland ]]; then
      echo 'Added "Cosmo'"'"'s windows" to your GNOME extensions. Sign out' \
         'and in again once, so that Cosmo can use your windows.'
   fi
fi

agents=
for name in claude codex opencode; do
   command -v "$name" >/dev/null && agents+=" $name"
done
if [[ -n $agents ]]; then echo "Agents found:$agents"
else echo 'No agent found yet. See the README for the choices.'; fi
echo 'Done. The first start downloads the speech model and the voice' \
   '(0.6 to 1.6 GB).'

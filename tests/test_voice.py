"""Purpose: test the whole app with synthesised speech, no human needed.

Usage: python tests/test_voice.py [claude | codex | opencode] [model]
Leave the mouse and keyboard alone while it runs. It uses your agent's
quota, opens Calculator and one browser tab, and changes the volume.
"""
import re
import subprocess
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent/"cosmo"))
import constants as C
C.VOICE_VOLUME = 0.0         # speak silently, at normal speed
# ----- The AI chosen by voice would win over the one to test
C.AGENT_FILE = Path(tempfile.mkdtemp())/"agent.txt"
if len(sys.argv) > 1:
   C.AGENT = sys.argv[1]
   C.MODEL = sys.argv[2] if len(sys.argv) > 2 else ""
from app import App
from quick_tools import windows
from speech import Microphone

READ_DISPLAY = (
   "Add-Type -AssemblyName UIAutomationClient,UIAutomationTypes;"
   "$a=[Windows.Automation.AutomationElement];"
   "$c=New-Object Windows.Automation.PropertyCondition("
   "$a::AutomationIdProperty,'CalculatorResults');"
   "$e=$a::RootElement.FindFirst('Descendants',$c);"
   "if($e){$e.Current.Name}")
WAIT_SECONDS = 150
failures = []


def powershell(script: str) -> str:
   """Purpose: run a PowerShell line and return its output."""
   return subprocess.run(["powershell", "-NoProfile", "-Command", script],
                         capture_output=True, text=True).stdout.strip()


def spoken(text: str, folder: str) -> np.ndarray:
   """Purpose: make 16 kHz speech audio for a sentence."""
   path = Path(folder)/"say.wav"
   powershell(
      "Add-Type -AssemblyName System.Speech;"
      "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
      "$s.SelectVoice('Microsoft Zira Desktop');"
      "$f=New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo("
      "16000,'Sixteen','Mono');"
      f"$s.SetOutputToWaveFile('{path}',$f);$s.Speak('{text}');"
      "$s.Dispose()")
   with wave.open(str(path)) as file:
      return np.frombuffer(file.readframes(file.getnframes()), np.int16)


def check(name: str, passed: bool, detail=""):
   """Purpose: print and record one result."""
   print(f"{'PASS' if passed else 'FAIL'}  {name}  {detail}", flush=True)
   if not passed:
      failures.append(name)


def wait_log(pattern: str, start: int) -> str:
   """Purpose: wait until new log text matches; return it or ''."""
   deadline = time.monotonic() + WAIT_SECONDS
   while time.monotonic() < deadline:
      text = C.LOG_FILE.read_text(encoding="utf-8")[start:]
      if re.search(pattern, text) or "Traceback" in text:
         return text
      time.sleep(0.1)
   return ""


def drive(app: App, clips: dict):
   """Purpose: play each sentence into the app and check the outcome."""
   size = round(C.SAMPLE_RATE*C.BLOCK_SECONDS)

   def play(key: str):
      pad = np.zeros(round(C.SAMPLE_RATE*1.5), np.int16)
      audio = np.concatenate([clips[key], pad])
      for i in range(0, len(audio) - size + 1, size):
         app.microphone.blocks.put((audio[i:i + size], None, 0.0))

   def turn(key: str) -> str:
      start = len(C.LOG_FILE.read_text(encoding="utf-8"))
      play(key)
      text = wait_log(r"reply after .*\n", start)
      while app.speaking or app.agent.busy.is_set():
         time.sleep(0.1)
      return text

   try:
      check("app starts", "ready" in wait_log("ready", 0))
      turn("task")
      shown = powershell(READ_DISPLAY)
      check("spoken task: 25 x 4", shown.endswith(" 100"), shown)
      turn("follow")
      shown = powershell(READ_DISPLAY)
      check("follow-up remembers: x 3", shown.endswith(" 300"), shown)
      text = turn("chatter")
      check("room chatter ignored",
            "'IGNORE" in text and "desktop_" not in text)
      text = turn("search")
      check("web search needs no Confirm",
            "open_web" in text and "desktop_" not in text
            and "jazz piano" in " ".join(windows().values()).lower())
      text = turn("volume")
      check("volume in one step", text.count("  media ") == 1
            and "desktop_" not in text)
      app.agent.blocked = True
      text = turn("memory")
      check("recovers after a pause and still remembers",
            "300" in text.split("reply after")[-1])
      app.agent.context = C.MAX_CONTEXT_TOKENS + 1
      text = turn("memory")
      check("a fresh start still remembers",
            "fresh start" in text and "300" in text.split("reply after")[-1])
      start = len(C.LOG_FILE.read_text(encoding="utf-8"))
      play("long")
      wait_log(r"desktop_act|  click", start)
      begun = time.monotonic()
      play("stop")
      text = wait_log(r"reply after .*\n", start)
      check("'stop' cancels a running job", "Okay, stopped" in text,
            f"{time.monotonic() - begun:.1f}s")
   finally:
      while app.speaking:
         time.sleep(0.1)
      app.close()


if __name__ == "__main__":
   real = Microphone()
   real.start()
   block, *_ = real.blocks.get(timeout=5)
   real.stop()
   check("real microphone opens", len(block) == 800)
   with tempfile.TemporaryDirectory() as folder:
      clips = {k: spoken(v, folder) for k, v in {
         "task": "Open the calculator app and work out 25 times 4.",
         "follow": "Now multiply that result by 3.",
         "chatter": "Yeah so I told him we would meet her after dinner "
                    "and she was really happy about it.",
         "search": "Open the browser and search for jazz piano lessons.",
         "volume": "Turn the volume up a little.",
         "memory": "What was the last result you got in the calculator?",
         "long": "In the calculator, use the mouse to add up every number "
                 "from 1 to 20, one at a time.",
         "stop": "Stop."}.items()}
   app = App()
   app.microphone.start = lambda: None
   threading.Thread(target=drive, args=(app, clips), daemon=True).start()
   app.run()
   print("\n" + C.LOG_FILE.read_text(encoding="utf-8"))
   print("FAILURES:", failures or "none")
   sys.exit(bool(failures))

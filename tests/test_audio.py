"""Purpose: check, in silence, that every voice makes clean audio.

Usage: python tests/test_audio.py
Compares the streamed online voice with a trusted decoder. Plays nothing.
"""
import io
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent.parent/"handsfree"))
import constants as C
import voice

TEXT = "I found your downloads folder. Want me to open the newest file?"
failures = 0


def check(name: str, passed: bool, detail=""):
   """Purpose: print and count one result."""
   global failures
   failures += not passed
   print(f"{'PASS' if passed else 'FAIL'}  {name}  {detail}")


def sound(audio: np.ndarray) -> tuple:
   """Purpose: return peak, loudness and the share of energy above 5 kHz.
   Speech has little energy up there; noise and clipping have a lot.
   """
   power = np.abs(np.fft.rfft(audio))**2
   pitch = np.fft.rfftfreq(len(audio), 1/C.VOICE_RATE)
   return (float(np.abs(audio).max()), float(np.sqrt(np.mean(audio**2))),
           float(power[pitch > 5000].sum()/power.sum()))


def clean(audio: np.ndarray) -> bool:
   """Purpose: tell whether audio looks like speech at a sane level."""
   peak, loudness, hiss = sound(audio)
   return 0.1 < peak <= 1.0 and 0.01 < loudness < 0.3 and hiss < 0.1


def trusted(name: str) -> np.ndarray:
   """Purpose: decode the same speech with faster-whisper's decoder."""
   import edge_tts
   from faster_whisper.audio import decode_audio
   rate = f"{round((C.VOICE_SPEED - 1)*100):+d}%"
   speech = edge_tts.Communicate(TEXT, name, rate=rate).stream_sync()
   data = b"".join(p["data"] for p in speech if p["type"] == "audio")
   return decode_audio(io.BytesIO(data), sampling_rate=C.VOICE_RATE)


def main() -> int:
   """Purpose: check one online and one offline voice."""
   name = C.VOICES["ava"][1]
   try:
      ours = np.concatenate(list(voice.buffered(
         voice.online_audio(TEXT, name))))
      theirs = trusted(name)
   except Exception as error:
      print(f"SKIP  online voice unreachable: {error}")
   else:
      check("online voice is clean", clean(ours), sound(ours))
      same = min(len(ours), len(theirs))
      match = np.corrcoef(ours[:same], theirs[:same])[0, 1]
      check("online voice matches a trusted decoder", match > 0.95,
            f"{match:.3f}")
   kokoro = voice.load_kokoro(print)
   for key in ("heart", "george"):
      audio = np.concatenate(list(voice.offline_audio(
         kokoro, TEXT, C.VOICES[key][1])))
      check(f"offline voice {key} is clean", clean(audio), sound(audio))
   check("the broken signal would be caught",
         not clean(np.clip(audio*32768, -1, 1)))
   return failures


if __name__ == "__main__":
   sys.exit(bool(main()))

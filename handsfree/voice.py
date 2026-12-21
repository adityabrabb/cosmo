"""Purpose: speak replies in a natural voice that can be interrupted."""
import hashlib
import queue
import re
import threading
import time
import urllib.request

import numpy as np

import constants as C

STEP = round(C.VOICE_RATE*0.05)        # play 50 ms at a time


class Speaker:
   """Purpose: speak queued lines on a background thread."""

   def __init__(self, log):
      self.log = log
      self.lines = queue.Queue()
      self.cancelled = threading.Event()
      self.playing = threading.Event()   # cleared while on hold
      self.playing.set()
      self.pending = 0
      self.lock = threading.Lock()
      self.said = ""
      self.ended = 0.0
      self.kokoro = None
      self.voice = saved_voice()
      threading.Thread(target=self._run, daemon=True).start()

   # ----- What the app calls
   @property
   def speaking(self) -> bool:
      """Purpose: tell whether anything is being or will be spoken."""
      return self.pending > 0

   def say(self, text: str):
      """Purpose: queue a line and return at once."""
      with self.lock:
         self.pending += 1
      self.lines.put(text)

   def hush(self):
      """Purpose: stop speaking now and drop what was queued."""
      with self.lock:
         if self.pending:
            self.cancelled.set()
      self.playing.set()

   def hold(self):
      """Purpose: pause while the user may be speaking."""
      self.playing.clear()

   def resume(self):
      """Purpose: carry on after a false alarm."""
      self.playing.set()

   def finish(self, seconds: float):
      """Purpose: wait until everything has been spoken, up to a limit."""
      deadline = time.monotonic() + seconds
      while self.speaking and time.monotonic() < deadline:
         time.sleep(0.05)

   def is_echo(self, words: list, strict: bool) -> bool:
      """Purpose: tell whether the microphone heard this voice.
      Short answers such as "yes" only count as echo when this microphone
      is known to pick the speaker up (strict).
      """
      recent = self.speaking or time.monotonic() - self.ended < 2
      if not recent or not words or (len(words) < 4 and not strict):
         return False
      spoken = set(re.findall("[a-z]+", self.said.lower()))
      return sum(w in spoken for w in words) >= 0.75*len(words)

   def use(self, name: str) -> bool:
      """Purpose: switch voice and remember it for the next start."""
      if name.lower() not in C.VOICES:
         return False
      self.voice = name.lower()
      C.VOICE_FILE.write_text(self.voice, encoding="utf-8")
      return True

   # ----- The speaking thread
   def _run(self):
      """Purpose: speak lines one after the other, for ever."""
      try:
         self.kokoro = load_kokoro(self.log)
      except Exception as error:
         self.log(f"no voice: {error}")
      while True:
         text = self.lines.get()
         try:
            if not self.cancelled.is_set():
               self.said = text
               self._speak(text)
         except Exception as error:
            self.log(f"could not speak: {type(error).__name__} {error}")
         with self.lock:
            self.pending -= 1
            self.ended = time.monotonic()
            if not self.pending:
               self.cancelled.clear()
      # end for ever

   def _speak(self, text: str):
      """Purpose: play one line."""
      if self.kokoro and not self.cancelled.is_set():
         self._play(ahead(speech(self.kokoro, text, C.VOICES[self.voice]),
                          self.cancelled))

   def _play(self, chunks):
      """Purpose: play audio as it arrives; stop or hold on request."""
      import sounddevice
      audio = next(chunks, None)
      if audio is None:
         return
      with sounddevice.OutputStream(samplerate=C.VOICE_RATE, channels=1,
                                    dtype="float32") as output:
         while audio is not None:
            for start in range(0, len(audio), STEP):
               while not self.playing.wait(0.05):
                  if self.cancelled.is_set():
                     break
               if self.cancelled.is_set():
                  output.abort()
                  return
               # ----- Never louder than full scale, whatever arrives
               step = np.clip(audio[start:start + STEP], -1, 1)
               output.write(step.reshape(-1, 1)*C.VOICE_VOLUME)
            # end for each step
            audio = next(chunks, None)
         # end while audio arrives


def saved_voice() -> str:
   """Purpose: return the voice last chosen by speech or in the config."""
   name = C.VOICE
   if C.VOICE_FILE.exists():
      name = C.VOICE_FILE.read_text(encoding="utf-8").strip()
   return name if name in C.VOICES else C.DEFAULT_VOICE


def pieces(text: str) -> list:
   """Purpose: cut text where a speaker would pause.
   Sound starts once the first piece is ready, so that one is kept short.
   """
   found = []
   for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
      part = ""
      for clause in re.split(r"(?<=[,;:])\s+", sentence):
         part = f"{part} {clause}".strip()
         if len(part) >= C.PIECE_LETTERS:
            found.append(part)
            part = ""
      if part:
         found.append(part)
   # end for each sentence
   return found


def speech(kokoro, text: str, name: str):
   """Purpose: yield the audio of each piece as it is made."""
   accent = "en-gb" if name.startswith("b") else "en-us"
   for piece in pieces(text):
      audio = kokoro.create(piece, voice=name, speed=C.VOICE_SPEED,
                            lang=accent)[0].astype(np.float32)
      # ----- Some voices exceed full scale, which would crackle
      yield audio/max(1.0, float(np.abs(audio).max()))


def ahead(chunks, cancelled):
   """Purpose: make the next piece while this one plays, so no gaps."""
   ready = queue.Queue()

   def make():
      try:
         for audio in chunks:
            if cancelled.is_set():
               break
            ready.put(audio)
      finally:
         ready.put(None)

   threading.Thread(target=make, daemon=True).start()
   audio = ready.get()
   while audio is not None:
      yield audio
      audio = ready.get()


def load_kokoro(log):
   """Purpose: open the offline voice; download it if it is missing."""
   from kokoro_onnx import Kokoro
   C.KOKORO_DIR.mkdir(parents=True, exist_ok=True)
   for name, digest in C.KOKORO_FILES.items():
      path = C.KOKORO_DIR/name
      if path.exists():
         continue
      log(f"downloading {name}")
      part = path.with_suffix(".part")
      urllib.request.urlretrieve(f"{C.KOKORO_URL}/{name}", part)
      with open(part, "rb") as file:
         matches = hashlib.file_digest(file, "sha256").hexdigest() == digest
      if not matches:
         part.unlink()
         raise RuntimeError(f"{name} does not match its checksum")
      part.rename(path)
   # end for each file
   kokoro = Kokoro(*(str(C.KOKORO_DIR/name) for name in C.KOKORO_FILES))
   # ----- The first use is slow, so do it before it matters
   kokoro.create("Ready.", voice=C.VOICES[C.DEFAULT_VOICE])
   return kokoro

"""Purpose: speak replies in a natural voice that can be interrupted."""
import hashlib
import json
import queue
import re
import shutil
import threading
import time
import urllib.request

import numpy as np

import constants as C
from pc_system import volume_level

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
      self.sounding = threading.Lock()   # held while sound goes out
      self.problem = ""            # why nothing can be heard
      self.said = ""
      self.ended = 0.0
      self.sounded = 0.0           # when sound last went out
      self.gain = 1.0
      self.leaks = False           # loud enough for the mic to hear
      self.clean = False           # but Windows removes it there
      self.voice = saved_voice()   # the voice wanted
      self.loaded = ""             # the voice in memory
      self.engine = None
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
      if (self.clean or not recent or not words
            or (len(words) < 4 and not strict)):
         return False
      spoken = set(re.findall("[a-z]+", self.said.lower()))
      return sum(w in spoken for w in words) >= 0.75*len(words)

   def echo_level(self) -> float:
      """Purpose: how loud this voice may be in the microphone now."""
      recent = time.monotonic() - self.sounded < C.ECHO_SECONDS
      return C.ECHO_RMS if self.leaks and recent else 0.0

   def _limit(self):
      """Purpose: keep loud speakers from leaking into the microphone."""
      try:
         level = volume_level()
      except OSError:
         level = 0.0             # unknown, so expect the loudest
      self.gain = C.VOICE_VOLUME*10**(min(0.0, C.VOICE_MAX_DB - level)/20)
      self.leaks = level > C.ECHO_FROM_DB and self.gain > 0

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
      self._load()
      while True:
         text = self.lines.get()
         try:
            if not self.cancelled.is_set():
               self.said = text
               self._speak(text)
         except Exception as error:
            self.log(f"could not speak: {type(error).__name__} {error}")
            self.problem = "I can't find a speaker to talk through"
         with self.lock:
            self.pending -= 1
            self.ended = time.monotonic()
            if not self.pending:
               self.cancelled.clear()
      # end for ever

   def _load(self):
      """Purpose: load the wanted voice; keep the old one if that fails."""
      if self.loaded == self.voice:
         return
      try:
         self.engine = load_voice(self.voice, self.log)
         self.loaded = self.voice
      except Exception as error:
         self.log(f"cannot use voice {self.voice}: {error}")
         self.voice = self.loaded or self.voice
      if not self.engine:
         self.problem = "I couldn't download my voice, so I'm silent"

   def _speak(self, text: str):
      """Purpose: play one line."""
      self._load()
      if self.engine and not self.cancelled.is_set():
         begun = time.monotonic()
         self._limit()
         with self.sounding:
            self._play(speech(self.engine, text))
         self.problem = ""
         how = "was cut off" if self.cancelled.is_set() else "spoke"
         self.log(f"{how} after {time.monotonic() - begun:.1f}s")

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
               output.write(step.reshape(-1, 1)*np.float32(self.gain))
               self.sounded = time.monotonic()
            # end for each step
            audio = next(chunks, None)
         # end while audio arrives


def saved_voice() -> str:
   """Purpose: return the voice last chosen by speech or in the config."""
   name = C.VOICE
   if C.VOICE_FILE.exists():
      name = C.VOICE_FILE.read_text(encoding="utf-8").strip()
   return name if name in C.VOICES else C.DEFAULT_VOICE


def speech(engine, text: str):
   """Purpose: yield the audio of each clause as it is made.
   The first clause is ready much sooner than a whole long sentence.
   """
   from piper_tts import SynthesisConfig
   settings = SynthesisConfig(length_scale=1/C.VOICE_SPEED)
   for part in clauses(text):
      for chunk in engine.synthesize(part, settings):
         yield chunk.audio_float_array


def clauses(text: str) -> list:
   """Purpose: split long text at commas, where a speaker pauses anyway."""
   parts = [""]
   for piece in re.split(r"(?<=[,;:.!?])\s+", text.strip()):
      if len(parts[-1]) >= C.CLAUSE_LETTERS and len(piece) >= 12:
         parts.append(piece)
      else:
         parts[-1] = f"{parts[-1]} {piece}".strip()
   return [part for part in parts if part]


def load_voice(name: str, log):
   """Purpose: open a voice; download it first if it is missing."""
   from onnxruntime import InferenceSession, SessionOptions
   from piper_tts import PiperVoice
   from piper_tts.config import PiperConfig
   C.VOICE_DIR.mkdir(parents=True, exist_ok=True)
   folder, digest = C.VOICES[name]
   language, person = folder.split("/")
   file = f"{language}-{person}-medium.onnx"
   # ----- The model comes last: if it is there, its settings are too
   for wanted in (f"{file}.json", file):
      path = C.VOICE_DIR/wanted
      if path.exists():
         continue
      log(f"downloading {wanted}")
      part = path.with_suffix(".part")
      with urllib.request.urlopen(
            f"{C.VOICE_URL}/{folder}/medium/{wanted}",
            timeout=C.DOWNLOAD_SECONDS) as source, part.open("wb") as copy:
         shutil.copyfileobj(source, copy)
      if wanted == file and file_digest(part) != digest:
         part.unlink()
         raise RuntimeError(f"{wanted} does not match its checksum")
      part.replace(path)
   # end for each file
   # ----- By default the engine keeps all memory it ever used, 250 MB more
   # ----- after a few replies, and its idle threads keep the processor busy
   lean = SessionOptions()
   lean.enable_cpu_mem_arena = lean.enable_mem_pattern = False
   lean.intra_op_num_threads = C.VOICE_THREADS
   lean.add_session_config_entry("session.intra_op.allow_spinning", "0")
   details = (C.VOICE_DIR/f"{file}.json").read_text(encoding="utf-8")
   engine = PiperVoice(
      config=PiperConfig.from_dict(json.loads(details)),
      session=InferenceSession(str(C.VOICE_DIR/file), lean,
                               providers=["CPUExecutionProvider"]))
   if engine.config.sample_rate != C.VOICE_RATE:
      raise RuntimeError(f"{name} has an unexpected sample rate")
   # ----- The first use is slow, so do it before it matters
   list(speech(engine, "Ready."))
   return engine


def file_digest(path) -> str:
   """Purpose: return a file's SHA-256 checksum."""
   with open(path, "rb") as file:
      return hashlib.file_digest(file, "sha256").hexdigest()

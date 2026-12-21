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


class NoSound(Exception):
   """Purpose: the online voice gave nothing before its time limit."""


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
      self.loading = threading.Lock()
      self.said = ""
      self.ended = 0.0
      self.online_after = 0.0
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
      # ----- The offline voice needs memory, so it loads only if used
      if C.VOICES[self.voice][0] == "offline":
         self._offline()
      else:
         # ----- Loaded now, or the first reply would wait for them
         import av, edge_tts   # noqa: E401, F401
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
      """Purpose: play one line, falling back to the offline voice."""
      engine, name = C.VOICES[self.voice]
      if engine == "online" and time.monotonic() >= self.online_after:
         try:
            self._play(buffered(online_audio(text, name, self._get_ready)))
            return
         except NoSound as error:
            # ----- Do not make the user wait for it again right away
            self.online_after = time.monotonic() + C.VOICE_RETRY_SECONDS
            self.log(f"online voice failed, using offline: {error}")
      if engine == "online":
         name = C.VOICES[C.OFFLINE_VOICE][1]
      kokoro = self._offline()
      if kokoro and not self.cancelled.is_set():
         self._play(offline_audio(kokoro, text, name))

   def _get_ready(self):
      """Purpose: load the offline voice while the online one is slow."""
      threading.Thread(target=self._offline, daemon=True).start()

   def _offline(self):
      """Purpose: return the offline voice, loading it the first time."""
      with self.loading:
         if not self.kokoro:
            try:
               self.kokoro = load_kokoro(self.log)
            except Exception as error:
               self.log(f"offline voice unavailable: {error}")
         return self.kokoro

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
   return name if name in C.VOICES else C.OFFLINE_VOICE


def offline_audio(kokoro, text: str, name: str):
   """Purpose: yield audio made on this computer, one sentence at a time."""
   accent = "en-gb" if name.startswith("b") else "en-us"
   for sentence in re.split(r"(?<=[.!?])\s+", text.strip()):
      if sentence:
         yield kokoro.create(sentence, voice=name, speed=C.VOICE_SPEED,
                             lang=accent)[0]


def online_audio(text: str, name: str, on_slow=lambda: None):
   """Purpose: yield audio from Microsoft's voice service as it streams.
   Now and then a connection hangs. A second one then races it, and the
   first to answer is used. Raises NoSound if neither does in time.
   """
   import av
   data = queue.Queue()
   fetch_speech(text, name, data, 1)
   decoder = av.CodecContext.create("mp3", "r")
   begun = time.monotonic()
   tries = 1
   winner = 0
   while True:
      wait = C.VOICE_WAIT_SECONDS
      if not winner:
         limit = C.VOICE_HEDGE_SECONDS if tries == 1 else wait
         wait = max(0.0, begun + limit - time.monotonic())
      try:
         source, part = data.get(timeout=wait)
      except queue.Empty:
         source, part = winner, TimeoutError("no answer in time")
      if winner and source != winner:
         continue
      if isinstance(part, bytes):
         winner = source
         for packet in decoder.parse(part):
            for frame in decoder.decode(packet):
               yield to_float(frame.to_ndarray()[0])
      elif winner:
         return
      elif tries == 1:
         tries = 2
         on_slow()
         fetch_speech(text, name, data, 2)
      else:
         raise NoSound(f"{type(part).__name__}: {str(part)[:80]}")
   # end while audio arrives


def fetch_speech(text: str, name: str, data: queue.Queue, source: int):
   """Purpose: stream speech into a queue from a background thread.
   Puts (source, bytes) for audio, then (source, None) or an exception.
   """
   import edge_tts

   def fetch():
      try:
         rate = f"{round((C.VOICE_SPEED - 1)*100):+d}%"
         speech = edge_tts.Communicate(text, name, rate=rate)
         for part in speech.stream_sync():
            if part["type"] == "audio":
               data.put((source, part["data"]))
         data.put((source, None))
      except Exception as error:
         data.put((source, error))

   threading.Thread(target=fetch, daemon=True).start()


def to_float(audio: np.ndarray) -> np.ndarray:
   """Purpose: scale samples to the -1 to 1 range that playback expects."""
   if np.issubdtype(audio.dtype, np.integer):
      return audio.astype(np.float32)/(np.iinfo(audio.dtype).max + 1)
   return audio.astype(np.float32)


def buffered(chunks):
   """Purpose: hold back the start, so a slow network does not stutter."""
   held = []
   for audio in chunks:
      held.append(audio)
      if sum(map(len, held)) >= C.VOICE_BUFFER_SECONDS*C.VOICE_RATE:
         break
   if held:
      yield np.concatenate(held)
   yield from chunks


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
   kokoro.create("Ready.", voice=C.VOICES[C.OFFLINE_VOICE][1])
   return kokoro

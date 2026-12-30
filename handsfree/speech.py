"""Purpose: hear the user: microphone, speech to text, key phrases."""
import collections
import difflib
import os
import queue
import re
import threading
from pathlib import Path

import numpy as np

import constants as C
from echo import loudness


class Segmenter:
   """Purpose: cut a stream of audio blocks into whole sentences."""

   def __init__(self):
      blocks = round(C.PREROLL_SECONDS/C.BLOCK_SECONDS)
      self.recent = collections.deque(maxlen=blocks)
      self.levels = collections.deque(
         maxlen=round(C.ROOM_SECONDS/C.BLOCK_SECONDS))
      self.loud = 0.0            # the last block
      self.room = 0.0            # its usual loudness
      self.noisy = False         # a video, music or other people
      self.last_voiced = 0.0     # how much speech the last sentence had
      self.reset()

   def reset(self):
      """Purpose: forget any half-heard sentence."""
      self.recent.clear()
      self.active = []
      self.voiced = 0.0
      self.silence = 0.0
      self.patience = 0.0        # longer or shorter wait for the end

   def trust_room(self):
      """Purpose: judge the room anew, because the user is the one talking."""
      self.levels.clear()
      self.noisy = False

   def push(self, block: np.ndarray, echo: float = 0.0, loud=None,
            missed: int = 0):
      """Purpose: add one block; return a finished sentence or None.
      Sound below the echo level may be our own voice, so it is no speech.
      If the loudness of the user alone is known, that counts instead;
      missed blocks were speech too, though that shows only now.
      """
      ours = bool(echo)
      if loud is None:
         loud = loudness(block)
      else:
         echo = 0.0
      self.loud = loud
      # ----- Our own voice must not make the room seem noisy
      if not ours:
         self.levels.append(loud)
      if len(self.levels) == self.levels.maxlen:
         levels = np.array(self.levels)
         self.room = float(np.percentile(levels, C.ROOM_PERCENTILE))
         self.noisy = np.mean(levels >= C.SPEECH_RMS) >= C.NOISY_SHARE
      limit = max(C.SPEECH_RMS, echo, min(
         self.room*C.ABOVE_ROOM, C.MAX_SPEECH_RMS))
      if self.active and not self.noisy:
         limit *= C.QUIETER      # the end of a sentence is often soft
      is_speech = loud >= limit
      if not self.active:
         self.recent.append(block)
         if not is_speech:
            return None
         # ----- Start from the pre-roll so the first sound is not cut
         self.active = list(self.recent)
         self.voiced = missed*C.BLOCK_SECONDS
      else:
         self.active.append(block)

      if is_speech:
         self.voiced += C.BLOCK_SECONDS
         self.silence = 0.0
      else:
         self.silence += C.BLOCK_SECONDS

      limit = C.NOISY_SPEECH_SECONDS if self.noisy else C.MAX_SPEECH_SECONDS
      too_long = len(self.active)*C.BLOCK_SECONDS >= limit
      # ----- Never end before the look at the words in this pause
      wait = max(C.END_SILENCE_SECONDS + self.patience,
                 C.PEEK_SILENCE_SECONDS + C.BLOCK_SECONDS)
      if self.silence < wait and not too_long:
         return None
      audio = np.concatenate(self.active)
      was_speech = self.voiced >= C.MIN_VOICED_SECONDS
      self.last_voiced = self.voiced
      self.reset()
      return audio if was_speech else None

   def peek(self):
      """Purpose: return the words so far, once in each brief pause.
      Transcribing them now hides the time that takes behind the rest of
      the pause, and lets "stop" and "yes" act at once.
      """
      # ----- Other people's long talk is not worth the work
      if self.noisy and self.voiced > C.PEEK_VOICED_SECONDS:
         return None
      # ----- True for exactly one block of each pause
      pause = round(self.silence/C.BLOCK_SECONDS)
      just_paused = pause == round(C.PEEK_SILENCE_SECONDS/C.BLOCK_SECONDS)
      if (self.active and just_paused
            and self.voiced >= C.MIN_VOICED_SECONDS):
         return np.concatenate(self.active)
      return None


class Microphone:
   """Purpose: stream the Windows default microphone into a queue."""

   def __init__(self):
      self.blocks = queue.Queue()     # (block, the same without our voice)
      self.clean = collections.deque(maxlen=3)
      self.stream = None
      self.second = None

   def start(self):
      """Purpose: open the microphone. Side effect: starts recording."""
      import sounddevice
      self.clean.clear()
      self.stream = self._open(self._add)
      self.stream.start()
      try:
         self.second = self._open(
            lambda data, *_: self.clean.append(data[:, 0].copy()),
            C.SPEECH_CATEGORY)
         self.second.start()
      except (AttributeError, sounddevice.PortAudioError):
         self.second = None        # interrupting then takes a louder voice

   def _add(self, data, *_):
      """Purpose: queue a block, and the same moment without our voice."""
      try:
         clean = self.clean.popleft()
      except IndexError:
         clean = None
      self.blocks.put((data[:, 0].copy(), clean))

   def _open(self, callback, category=0):
      """Purpose: prepare a stream from the default microphone.
      In the speech category Windows removes what the speakers play.
      """
      import sounddevice
      settings = sounddevice.WasapiSettings(auto_convert=True)
      settings._streaminfo.streamCategory = category
      api = next(a for a in sounddevice.query_hostapis()
                 if "WASAPI" in a["name"])
      if api["default_input_device"] < 0:
         raise OSError("Windows has no microphone")
      return sounddevice.InputStream(
         samplerate=C.SAMPLE_RATE, channels=1, dtype="int16",
         blocksize=round(C.SAMPLE_RATE*C.BLOCK_SECONDS),
         device=api["default_input_device"], extra_settings=settings,
         callback=callback)

   def stop(self):
      """Purpose: release the microphone."""
      second, self.second = self.second, None
      if second:
         second.close()
      if self.stream:
         self.stream.close()
         self.stream = None

   def restart(self) -> bool:
      """Purpose: open the microphone Windows has now; tell if it worked.
      Nothing may be playing: the list of devices is made anew.
      """
      import sounddevice
      try:
         self.stop()
      except sounddevice.PortAudioError:
         self.stream = None        # it was unplugged
      try:
         sounddevice._terminate()
         sounddevice._initialize()
         self.start()
      except (OSError, StopIteration, sounddevice.PortAudioError):
         return False
      return True


class Transcriber:
   """Purpose: turn audio into text on this computer with Whisper."""

   def __init__(self, log=lambda text: None, news=lambda text: None):
      self.log = log
      self.unsure = ""           # what the last audio may have said
      add_cuda_folders()
      from ctranslate2 import get_cuda_device_count
      from faster_whisper import WhisperModel
      self.model = None
      for device, precision, size in C.WHISPER_CHOICES:
         if device == "cuda" and not get_cuda_device_count():
            continue             # do not download the large model for nothing
         try:
            self.model = open_model(WhisperModel, size, device, precision,
                                    news)
            # ----- A missing GPU library only shows up on first use, and
            # ----- the silence filter would skip that use, so it is off
            parts, _ = self.model.transcribe(
               np.zeros(C.SAMPLE_RATE, dtype=np.float32),
               language=C.LANGUAGE, vad_filter=False)
            list(parts)
            self.name = f"{size} on {device}"
            return
         except Exception as error:
            last_error = error
      # end for each Whisper choice
      raise RuntimeError(f"Speech to text failed: {last_error}")

   def text(self, audio: np.ndarray, hint=None, talking=False) -> str:
      """Purpose: return the words in the audio, or an empty string.
      Whisper turns noise into words too, so doubtful ones are dropped. A
      hint makes one word easier to hear, but noise more so as well.
      While talking with the user, clear words count despite some doubt.
      """
      samples = audio.astype(np.float32)/32768.0
      parts, _ = self.model.transcribe(
         samples, language=C.LANGUAGE, beam_size=1, vad_filter=True,
         condition_on_previous_text=False, hotwords=hint)
      kept = []
      self.unsure = ""
      called = False
      for part in parts:
         words = part.text.strip()
         limit = C.TALK_NO_SPEECH if talking else C.MAX_NO_SPEECH
         if is_stop(words):
            limit = C.MAX_DOUBT_STOP
         elif talking and part.avg_logprob >= C.TALK_CONFIDENCE:
            limit = 1.0
         # ----- Being called counts however noisy it is, and so does the
         # ----- request that follows. A lone name must be clear, though:
         # ----- far-off chatter can sound like one
         called = called or (len(words.split()) > 1 and
                             after_name(words, bool(hint)) is not None)
         if called:
            kept.append(words)
            continue
         sure = C.MIN_CONFIDENCE
         if after_name(words) == "":
            limit, sure = C.MAX_DOUBT_STOP, C.NAME_CONFIDENCE
         if (part.no_speech_prob > limit
               or part.avg_logprob < sure
               or plain(words) in C.INVENTED):
            self.log(f"not clear speech: {words!r} (doubt "
                     f"{part.no_speech_prob:.2f}, "
                     f"confidence {part.avg_logprob:.2f})")
            if plain(words) not in C.INVENTED:
               self.unsure = f"{self.unsure} {words}".strip()
         else:
            kept.append(words)
      return " ".join(kept)


def open_model(model_class, size: str, device: str, precision: str, news):
   """Purpose: open a stored model without internet; else download it."""
   try:
      return model_class(size, device=device, compute_type=precision,
                         local_files_only=True)
   except FileNotFoundError:
      pass
   done = threading.Event()
   threading.Thread(target=report_download, daemon=True,
                    args=(size, done, news)).start()
   try:
      return model_class(size, device=device, compute_type=precision)
   finally:
      done.set()


def model_folder(size: str) -> Path:
   """Purpose: name the folder where a speech model is stored."""
   from huggingface_hub.constants import HF_HUB_CACHE
   return Path(HF_HUB_CACHE)/f"models--Systran--faster-whisper-{size}"


def has_model() -> bool:
   """Purpose: tell whether any speech model is on this PC."""
   return any(any(model_folder(size).glob("snapshots/*/model.bin"))
              for _, _, size in C.WHISPER_CHOICES)


def report_download(size: str, done, news):
   """Purpose: say every second how much of a model has arrived."""
   while True:
      total = 0
      for path in model_folder(size).glob("blobs/*"):
         try:
            total += path.stat().st_size
         except OSError:
            pass                   # it was just renamed
      news("First start: getting my ears, "
           f"{min(total >> 20, C.MODEL_MB[size])} of {C.MODEL_MB[size]} MB")
      if done.wait(1):
         return


def add_cuda_folders():
   """Purpose: let Whisper find the GPU libraries installed by pip.
   Side effect: extends this process's library path.
   """
   try:
      import nvidia
   except ImportError:
      return
   for root in nvidia.__path__:
      for name in ("cublas", "cudnn"):
         folder = Path(root)/name/"bin"
         if folder.is_dir():
            os.add_dll_directory(str(folder))
            os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"
   # end for each nvidia folder


def is_stop(text: str) -> bool:
   """Purpose: tell whether the user only said a stop word."""
   return plain(text) in C.STOP_WORDS


def is_yes(text: str) -> bool:
   """Purpose: tell whether the user clearly agreed, and only that."""
   return plain(text) in C.YES_WORDS


def is_no(text: str) -> bool:
   """Purpose: tell whether the user refused."""
   return is_stop(text) or (plain(text) + " ").startswith(
      tuple(f"{word} " for word in C.NO_WORDS))


def is_quit(text: str) -> bool:
   """Purpose: tell whether the user told the assistant itself to close."""
   return bool(C.QUIT_PHRASE.fullmatch(plain(text)))


def is_standby(text: str) -> bool:
   """Purpose: tell whether the user wants it to stay out of this."""
   words = plain(text)
   if not C.STANDBY_PHRASE.fullmatch(words):
      return False
   # ----- "I was talking to you" means the opposite
   return "talking" not in words and "speaking" not in words or bool(
      re.search(r"\b(not|wasnt|werent)\b", words))


def wanted_agent(text: str):
   """Purpose: return the agent the user wants to switch to.
   Returns "" if they want another without naming a known one, and None if
   this is about something else, such as "work on my homework".
   """
   found = C.AGENT_PHRASE.fullmatch(plain(text))
   if not found:
      return None
   heard = found["run"] or found["to"]
   for name, (_, spellings) in C.AGENT_NAMES.items():
      if heard in spellings:
         return name
   return "" if found["change"] else None


def wanted_model(text: str) -> str:
   """Purpose: return the Claude model the user wants, or nothing.
   "Haiku" means the newest one; "Haiku 4.5" is that very version.
   """
   words = re.sub("['\u2019]", "", text.lower())
   words = re.sub(r"[^a-z0-9]", " ", words).split()
   words = [C.DIGITS.get(word, word) for word in words if word != "point"]
   found = C.MODEL_PHRASE.fullmatch(" ".join(words))
   if not found:
      return ""
   name = next(name for name in C.MODEL_SPELLINGS if found[name])
   if not found["major"]:
      return name
   return "-".join(filter(None, ("claude", name, found["major"],
                                 found["minor"])))


def after_name(text: str, anywhere=False):
   """Purpose: return what follows the assistant's name.
   Returns None if it was not called: the name must open the sentence, or
   end it after a comma, so that "this is for Cosmo" does not count.
   With anywhere, it may also be in the middle, mixed into a video.
   """
   words = text.split()
   # ----- "...and that is it. Hey Cosmo, open Chrome", over a video
   for i in range(len(words) - 1, 0, -1):
      if like_name(words[i]) and (
            anywhere and i < len(words) - 1
            or plain(words[i - 1]) in C.GREETINGS):
         return " ".join(words[i + 1:])
   greeting = 0
   while greeting < len(words) and plain(words[greeting]) in C.GREETINGS:
      greeting += 1
   if greeting < len(words) and like_name(words[greeting]):
      return " ".join(words[greeting + 1:])
   if words and like_name(words[-1]):
      rest = " ".join(words[:-1])
      # ----- "Stop Cosmo" is a call too, comma or not
      if rest.endswith(",") or any(phrase(rest) for phrase in (
            is_stop, is_yes, is_no, is_quit, is_standby)) or (
               wanted_agent(rest) is not None or wanted_model(rest)):
         return rest.rstrip(" ,")
   return None


def like_name(word: str) -> bool:
   """Purpose: tell whether a word is the name, allowing for spelling."""
   return difflib.SequenceMatcher(
      None, plain(word), plain(C.NAME)).ratio() >= C.NAME_LIKENESS


def is_unfinished(text: str) -> bool:
   """Purpose: tell whether a sentence stops where more must follow."""
   words = plain(text).split()
   return bool(words) and (words[-1] in C.UNFINISHED_WORDS
                           or len(words) == 1 and words[0] in C.LONE_VERBS
                           or text.rstrip().endswith((",", "...", "-")))


def is_finished(text: str) -> bool:
   """Purpose: tell whether this sounds like a whole sentence."""
   return (len(text.split()) >= C.FINISHED_WORDS
           and text.rstrip().endswith((".", "?", "!"))
           and not is_unfinished(text))


def is_nod(text: str) -> bool:
   """Purpose: tell whether the user only showed that they listen."""
   return plain(text) in C.NODS


def is_correction(text: str) -> bool:
   """Purpose: tell whether the user is changing their last request."""
   return (plain(text) + " ").startswith(
      tuple(f"{word} " for word in C.CORRECTIONS))


def plain(text: str) -> str:
   """Purpose: keep only lower-case letters and single spaces."""
   text = re.sub("['\u2019]", "", text.lower())
   return " ".join(re.sub(r"[^a-z ]", " ", text).split())

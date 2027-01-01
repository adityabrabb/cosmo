"""Purpose: open the microphone and the speaker that the Mac uses now."""
import threading

import objc
import sounddevice

import constants as C
from own_voice import Cleaner, player

ERRORS = (OSError, sounddevice.PortAudioError)
AUDIO = "soun"               # Apple's name for this kind of permission
REFUSED = (1, 2)             # by a parent or an office, or by the user
_kit = {}
objc.loadBundle("AVFoundation", _kit, bundle_path=(
   "/System/Library/Frameworks/AVFoundation.framework"))


class Microphone:
   """Purpose: hand over each block, and the same without what we play."""

   def __init__(self, add):
      self.add = add
      self.cleaner = Cleaner()
      self.lock = threading.Lock()
      self.wanted = False
      self.stream = sounddevice.InputStream(
         samplerate=C.SAMPLE_RATE, channels=1, dtype="int16",
         blocksize=round(C.SAMPLE_RATE*C.BLOCK_SECONDS),
         callback=self._hear, finished_callback=self._ended)

   def start(self):
      """Purpose: begin to record."""
      self.stream.start()
      self.wanted = True

   def _hear(self, data, count, when, status):
      """Purpose: hand over a block; its memory is used again."""
      plain = data[:, 0].copy()
      age = self.stream.time - when.inputBufferAdcTime
      self.add(plain, self.cleaner.clean(plain, age))

   def _ended(self):
      """Purpose: go on if the Mac has ended the recording.
      It does so now and then when a sound begins to play. This runs inside
      the stream, which cannot be started from here.
      """
      if self.wanted:
         threading.Thread(target=self._go_on, daemon=True).start()

   def _go_on(self):
      """Purpose: start the same stream again."""
      with self.lock:
         if not self.wanted or self.stream.active:
            return
         self.wanted = False       # to stop it ends it once more
         try:
            self.stream.stop()
            self.stream.start()
            self.wanted = True
         except ERRORS:
            pass                   # unplugged; the app looks for another

   def close(self):
      """Purpose: release the microphone."""
      with self.lock:
         self.wanted = False
         self.stream.close()


def microphone(add) -> Microphone:
   """Purpose: prepare the default microphone.
   It calls add with each block, and the same without what this app plays.
   macOS hands over silence, without an error, if the user said no to it.
   """
   allowed = _kit["AVCaptureDevice"].authorizationStatusForMediaType_(AUDIO)
   if allowed in REFUSED:
      raise OSError("the microphone is off for Cosmo in System Settings, "
                    "Privacy and Security, Microphone")
   return Microphone(add)


class Speaker(sounddevice.OutputStream):
   """Purpose: play sound, and keep note of it for the cleaner."""

   def write(self, samples):
      """Purpose: play samples; waits while enough are in line."""
      return super().write(player.add(samples))

   def abort(self):
      """Purpose: fall silent at once; start goes on."""
      super().abort()
      player.silence()


def speaker() -> Speaker:
   """Purpose: prepare a stream to the default speaker."""
   return Speaker(samplerate=C.VOICE_RATE, channels=1, dtype="float32")


def look_again():
   """Purpose: make the list of devices anew; nothing may be playing."""
   sounddevice._terminate()
   sounddevice._initialize()

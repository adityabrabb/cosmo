"""Purpose: open the microphone and the speaker that the Mac uses now."""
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


def microphone(callback, clean=False):
   """Purpose: prepare a stream from the default microphone.
   A clean one is without what this app plays.
   macOS hands over silence, without an error, if the user said no to it.
   """
   allowed = _kit["AVCaptureDevice"].authorizationStatusForMediaType_(AUDIO)
   if allowed in REFUSED:
      raise OSError("the microphone is off for Cosmo in System Settings, "
                    "Privacy and Security, Microphone")
   if clean:
      cleaner, plain = Cleaner(), callback

      def callback(data, *_):
         """Purpose: clean a block before handing it over."""
         plain(cleaner.clean(data).reshape(-1, 1))
   return sounddevice.InputStream(
      samplerate=C.SAMPLE_RATE, channels=1, dtype="int16",
      blocksize=round(C.SAMPLE_RATE*C.BLOCK_SECONDS), callback=callback)


class Speaker(sounddevice.OutputStream):
   """Purpose: play sound, and keep note of it for the cleaner."""

   def write(self, samples):
      """Purpose: play samples; waits while enough are in line."""
      player.add(samples)
      return super().write(samples)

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

"""Purpose: open the microphone and the speaker that the Mac uses now."""
import objc
import sounddevice

import constants as C

ERRORS = (OSError, sounddevice.PortAudioError)
AUDIO = "soun"               # Apple's name for this kind of permission
REFUSED = (1, 2)             # by a parent or an office, or by the user
_kit = {}
objc.loadBundle("AVFoundation", _kit, bundle_path=(
   "/System/Library/Frameworks/AVFoundation.framework"))


def microphone(callback, clean=False):
   """Purpose: prepare a stream from the default microphone.
   macOS hands over silence, without an error, if the user said no to it.
   """
   if clean:
      raise OSError("the Mac version cannot take its voice out yet")
   allowed = _kit["AVCaptureDevice"].authorizationStatusForMediaType_(AUDIO)
   if allowed in REFUSED:
      raise OSError("the microphone is off for Cosmo in System Settings, "
                    "Privacy and Security, Microphone")
   return sounddevice.InputStream(
      samplerate=C.SAMPLE_RATE, channels=1, dtype="int16",
      blocksize=round(C.SAMPLE_RATE*C.BLOCK_SECONDS), callback=callback)


def speaker():
   """Purpose: prepare a stream to the default speaker."""
   return sounddevice.OutputStream(
      samplerate=C.VOICE_RATE, channels=1, dtype="float32")


def look_again():
   """Purpose: make the list of devices anew; nothing may be playing."""
   sounddevice._terminate()
   sounddevice._initialize()

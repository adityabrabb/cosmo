"""Purpose: hear the user over our own voice."""
import collections

import numpy as np

import constants as C


class EchoGate:
   """Purpose: choose what to listen to while this assistant speaks.
   The microphone comes a second time, without what this app plays; see the
   sound modules. That version also makes far-off chatter loud, so the plain
   one decides whether somebody close to the computer is speaking.
   """

   def __init__(self):
      self.recent = collections.deque(maxlen=C.NEAR_BLOCKS)
      self.proof = collections.deque(maxlen=C.PROOF_BLOCKS)
      self.spoken = collections.deque(maxlen=C.CLOSE_BLOCKS)
      self.close = 0             # blocks for which they still count as close
      self.missed = 0            # blocks of speech before that was known
      self.echo = 0.0            # usual energy of our voice in the plain one

   @property
   def works(self) -> bool:
      """Purpose: tell whether our voice is really gone there."""
      return (len(self.proof) >= C.PROOF_NEEDED
              and sum(self.proof) >= C.PROOF_SHARE*len(self.proof))

   def pick(self, plain: np.ndarray, clean, sounding: bool):
      """Purpose: return the block to use and how loud the user is in it.
      The loudness is None if the plain block is used as it is.
      """
      self.missed = 0
      if not sounding or clean is None:
         self.recent.clear()
         self.spoken.clear()
         self.close = 0
         return plain, None
      energy, rest = loudness(plain)**2, loudness(clean)
      self.recent.append(energy)
      # ----- Our voice reached the plain one; is the other one silent?
      only_us = energy >= C.SPEECH_RMS**2 and rest < C.CLEAN_SILENCE_RMS
      if energy >= C.SPEECH_RMS**2:
         self.proof.append(only_us)
      if rest < C.CLEAN_SILENCE_RMS:
         self.echo += C.ECHO_LEARNING*(energy - self.echo)
      if not self.works and not only_us:
         return plain, None
      speech = rest >= C.CLEAN_SPEECH_RMS
      near = np.mean(self.recent) - C.ECHO_MARGIN*self.echo
      if speech and near >= C.NEAR_RMS**2:
         if not self.close:
            self.missed = sum(self.spoken)
         self.close = C.CLOSE_BLOCKS
      elif self.close:
         self.close -= 1
      self.spoken.append(speech)
      return clean, rest if speech and self.close else 0.0


def loudness(block: np.ndarray) -> float:
   """Purpose: return the RMS level of a block."""
   return float(np.sqrt(np.mean(block.astype(np.float64)**2)))

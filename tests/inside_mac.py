# Purpose: run the whole-app test and look at what the cleaner got.
import sys, os, time, runpy, atexit, numpy as np
sys.path[:0] = ["cosmo", "tests"]
import settings, test_whole as T, own_voice, constants as C, here
from echo import loudness
pairs, writes = [], []
old = own_voice.Cleaner.clean
ages = []; lates = []
def clean(self, block, age=None):
   ages.append((age or 0)*1000); ex = (time.monotonic() - (age or 0))*1000 - self.next/16; lates.append(ex)
   was = self.next; out = old(self, block, age); first = self.next - len(block)
   pairs.append((time.monotonic(), block.ravel().copy(), own_voice.player.between(first, len(block)), out.ravel().copy(), first - was, id(self)))
   return out
own_voice.Cleaner.clean = clean
add = own_voice.Player.add; quiet = own_voice.Player.silence
def note(self, samples):
   now = time.monotonic(); gap = now - self.ends; made = add(self, samples); writes.append((now, len(samples)/C.VOICE_RATE, gap)); return made
own_voice.Player.add = note
import on_mac.sound as M
go = M.Microphone._go_on
def told(self): print("microphone ended by itself at", round(time.monotonic()-pairs[0][0], 2), flush=True); go(self); print("  active again:", self.stream.active, flush=True)
M.Microphone._go_on = told
code = T.main()
own_t0 = T.C.LOG_FILE.read_text().splitlines()
t0 = pairs[0][0]
mic = np.concatenate([p[1] for p in pairs]).astype(float); ref = np.concatenate([p[2] for p in pairs]).astype(float)*32767
print("ages ms", [round(a) for a in ages[::25]][:40]); print("late ms", [round(a) for a in lates[1::12]][:80]); print("code", code, "resets", [(round(p[0]-t0, 2), p[4]/16) for p in pairs[1:] if p[4]])
print("restarts of playing (time, gap ms):", [(round(w[0]-t0, 2), round(w[2]*1000)) for w in writes if w[2] > 0])
late = [w for w in writes if -.02 < w[2] <= 0]; print("close calls", len(late))
np.savez("inside%s.npz" % sys.argv[1] + "", mic=mic, ref=ref, out=np.concatenate([p[3] for p in pairs]), at=np.array([p[0]-t0 for p in pairs]), writes=np.array([(w[0]-t0, w[1], w[2]) for w in writes]), who=np.array([p[5] for p in pairs]))
sys.stdout.flush(); os._exit(0)

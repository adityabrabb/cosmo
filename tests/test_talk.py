"""Purpose: check that talking with Cosmo feels like a conversation.

Usage: python tests/test_talk.py [claude | codex | opencode | local] [model]
It speaks silently, takes about three minutes and uses your agent's quota.
"""
import re
import sys
import tempfile
import threading
import time
from pathlib import Path

from test_voice import C, App, check, failures, wait_log
from test_odd_requests import Session, spoken
from test_live import LONG, log_size, until

SPEECH = {
   "nod": "Yeah.",
   "chatter": "Yeah so I told him we would meet her after dinner and she "
              "was really happy about it.",
   "story": f"Hey {C.NAME}, tell me a long story about a brave turtle.",
   "cut": "What is the name of the turtle?",
   "on": "Nice. Carry on with the story.",
   "day": "I had a really bad day today.",
   "more": "First I missed the bus, so I had to walk to college in the rain, "
           "and then my laptop died in the middle of my presentation, so I "
           "had to explain the whole project without a single slide.",
   "end": "And when I finally came home my brother had eaten all of the "
          "biryani that I was looking forward to since the morning, and he "
          "did not even say sorry to me.",
}


def drive(app: App, clips: dict):
   """Purpose: hold one conversation and judge how it went."""
   session = Session(app, clips)

   def reply_to(key: str) -> tuple:
      """Purpose: say something; return the log and the wait for sound."""
      start = log_size()
      session.play(clips[key])
      until(app.microphone.blocks.empty, 10)
      wait_log("heard:", start)
      begun = time.monotonic()
      sound = until(lambda: app.speaker.sounded > begun, 20)
      return wait_log(r"reply after .*\n", start), sound

   try:
      check("app starts", "ready" in wait_log("ready", 0))
      text, _ = reply_to("chatter")
      check("other people's talk is ignored", "'IGNORE" in text)

      app.speaker.say(LONG, True)
      until(lambda: app.speaker.heard, 5)
      start = log_size()
      session.play(clips["nod"])
      text = wait_log("just a nod|cut off|spoke after", start)
      check("'yeah' does not silence it", "just a nod" in text
            and app.speaking, text)
      app.speaker.hush()
      until(lambda: not app.speaking, 3)
      app.speaker.take_cut_off()

      text, sound = reply_to("story")
      check("a long answer starts quickly", 0 <= sound < 4, f"{sound:.1f}s")
      check("...and is still being told", app.speaking)
      time.sleep(3)
      text, sound = reply_to("cut")
      check("a question over the story is answered",
            "he had said" in text and "'IGNORE" not in text, f"{sound:.1f}s")
      until(lambda: not app.speaking and not app.agent.busy.is_set(), 40)
      text, _ = reply_to("on")
      check("the story goes on", len(text.split("reply after")[-1]) > 80)
      app.speaker.hush()
      until(lambda: not app.speaking, 3)
      text, sound = reply_to("day")
      check("small talk gets an answer", "'IGNORE" not in text,
            f"{sound:.1f}s")
      until(lambda: not app.speaking, 20)
      for key in ("more", "end"):
         text, _ = reply_to(key)
         until(lambda: not app.speaking, 20)
      check("a long talk is no noise", app.in_chat and
            "'IGNORE" not in text)

      app.chatted = app.speaker.ended = -C.CHAT_SECONDS
      check("quiet ends the conversation", not app.in_chat)
   finally:
      app.close()


if __name__ == "__main__":
   with tempfile.TemporaryDirectory() as folder:
      clips = {key: spoken(text.replace("'", "''"), "David", 0,
                           Path(folder)/f"{key}.wav")
               for key, text in SPEECH.items()}
   app = App()
   app.microphone.start = lambda: None
   threading.Thread(target=drive, args=(app, clips), daemon=True).start()
   app.run()
   print("\n" + re.sub(r"\n(?=\n)", "",
                       C.LOG_FILE.read_text(encoding="utf-8")))
   print("FAILURES:", failures or "none")
   sys.exit(bool(failures))

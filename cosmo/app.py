"""Purpose: hands-free voice control: listen, let an AI agent act, answer.

Three threads share the work. _listen never stops hearing, even while the
agent works or the voice speaks. _work runs one request at a time. _tick
handles approvals, spoken progress and the pill.
"""
import ctypes
import os
import queue
import threading
import time
import traceback

import lean                     # before NumPy
import numpy as np

import approval
import constants as C
from agent_base import deskdive_running, is_ignore, online
from agent_claude import model_name
from agents import (choices, choose_agent, installed, make_agent,
                    obstacle, save_agent)
from desk import Desk
from echo import EchoGate
from pill import Pill
from speech import (Microphone, Segmenter, Transcriber, after_name,
                    has_model, is_correction, is_finished, is_no, is_nod,
                    is_quit, is_standby,
                    is_stop, is_unfinished, is_yes, plain, wanted_agent,
                    wanted_model)
from voice import Speaker

TIMED_OUT = 0x102
INFORMATION = 0x40


class App:
   """Purpose: connect the microphone, the agent, the voice and the pill."""

   def __init__(self):
      self.log_file = open(C.LOG_FILE, "w", encoding="utf-8", buffering=1)
      self.started = time.monotonic()
      self.closing = threading.Event()
      self.ready = False
      self.muted = False
      self.standby = False      # waiting for its name
      self.noisy = False        # a video or people are talking
      self.called = False       # by name, so it owes an answer
      self.chatting = False     # his name began a conversation
      self.chatted = 0.0        # when he last took part in it
      self.fillers = 0          # how many were said
      self.filled = True        # nothing to bridge now
      self.expected = False     # the user is surely waiting for an answer
      self.answered = False     # he answered in a conversation just now
      self.hearing = False
      self.echoes = 0           # times this mic heard our own voice
      self.requests = queue.Queue()
      self.current = ""         # the request being worked on
      self.begun = self.took = 0.0      # when it began; how long the last took
      self.replaced = False     # the user has corrected that request
      self.asking = {}          # the approval question now open
      self.last_reply = ""
      self.told = ""            # the last progress of this request
      self.talked = -C.TALK_SECONDS     # when the user was last heard
      self.shown = None
      self.microphone = Microphone()
      self.mic_problem = ""     # why nothing can be heard
      self.mic_seen = 0.0       # when it last sent sound
      self.mic_works = False    # it has sent more than pure silence
      self.agent = None
      self.next_agent = ""      # the one the user wants to switch to
      self.next_model = ""      # and its model, for Claude only
      self.switching = False
      self.speaker = None
      self.desk = Desk()
      self.half = ("", 0.0)     # an unclear first half, and when it was said
      self.pill = Pill(self.toggle_mute, self.close, self.agent_menu)

   def log(self, text: str):
      """Purpose: write one timed line to the log of this run."""
      self.log_file.write(f"{time.monotonic() - self.started:7.1f} {text}\n")

   @property
   def speaking(self) -> bool:
      """Purpose: tell whether the assistant is talking."""
      return bool(self.speaker and self.speaker.speaking)

   @property
   def talking(self) -> bool:
      """Purpose: tell whether a conversation with the user is going on."""
      if self.standby or self.noisy:
         return False
      last = max(self.talked, self.speaker.ended)
      return (self.speaking or self.agent.busy.is_set()
              or time.monotonic() - last < C.TALK_SECONDS)

   @property
   def in_chat(self) -> bool:
      """Purpose: tell whether the user is in a conversation with him.
      People nearby cannot keep it going; only his own answers do.
      """
      if self.chatting and not (self.speaking or self.agent.busy.is_set()):
         last = max(self.chatted, self.speaker.ended)
         self.chatting = time.monotonic() - last < C.CHAT_SECONDS
      return self.chatting and not self.standby and not self.noisy

   def toggle_mute(self):
      """Purpose: turn listening off or on."""
      self.muted = not self.muted

   def agent_menu(self) -> list:
      """Purpose: list (name, in use, action) for the menu on the pill."""
      return [(C.AGENT_NAMES[name][0], name == self.agent.NAME,
               lambda name=name: self.change_agent(name))
              for name in installed()] if self.ready else []

   def change_agent(self, name: str, model: str = ""):
      """Purpose: switch once the running request is done."""
      self.next_agent, self.next_model = name, model
      self.requests.put("")     # wakes the worker

   def close(self):
      """Purpose: quit and release the mic, the agent and DeskDive."""
      self.closing.set()
      self.requests.put(None)
      self._answer(False)
      if self.agent:
         self.agent.interrupt()
      self.pill.show("close")

   def quit(self):
      """Purpose: say goodbye, then close."""
      self.log("asked to quit")
      self._cancel()
      self.speaker.hush()
      self.speaker.say("Goodbye.")
      self.speaker.finish(C.GOODBYE_SECONDS)
      self.close()

   def run(self):
      """Purpose: show the pill until the user closes it."""
      approval.clear()
      self._thread(self._listen)
      self.pill.root.mainloop()
      self.closing.set()
      self.microphone.stop()
      if self.speaker:
         self.speaker.hush()
      if self.agent:
         self.agent.stop()
      approval.clear()
      self.log("closed")

   def _thread(self, work):
      """Purpose: run work in the background and show its failures."""
      def guard():
         try:
            work()
         except Exception as error:
            self.log(traceback.format_exc())
            self.ready = False
            self.pill.show("error", str(error))
      threading.Thread(target=guard, daemon=True).start()

   # ----- Listening
   def _listen(self):
      """Purpose: start everything, then react to speech at any time."""
      if C.SETTINGS_PROBLEM:
         raise RuntimeError(C.SETTINGS_PROBLEM)
      if not has_model() and not online():
         raise RuntimeError("My first start needs the internet")
      if deskdive_running():
         raise RuntimeError("Close the other DeskDive window, then reopen")
      self.agent = choose_agent(self.log, self._speak, self._speak_part)
      self.agent.start()
      self.desk.start()
      self.speaker = Speaker(self.log)
      lean.calm_gpu()
      # ----- While he waits for his name, not even a fragment is written down
      transcriber = Transcriber(
         lambda text: self.standby or self.log(text),
         lambda text: self.pill.show("starting", text))
      self.log(f"speech to text: {transcriber.name}")
      if not self.microphone.restart():
         self.mic_problem = "I can't find a microphone"
      self.mic_seen = self.mic_opened = time.monotonic()
      self._thread(self._work)
      self._thread(self._tick)
      lean.release_memory()
      self.ready = True
      self.log("ready")
      segmenter = Segmenter()
      gate = EchoGate()
      noise = False
      held = wary = False       # paused now; paused for nothing before
      guess = ()                # (speech so far, hint, words, unsure ones)
      while not self.closing.is_set():
         try:
            block, without_us = self.microphone.blocks.get(timeout=0.5)
         except queue.Empty:
            self._find_microphone()
            continue
         self._check_sound(block)
         if self.muted:
            segmenter.reset()
            self.hearing = False
            self.speaker.resume()
            continue
         if self.answered:
            # ----- Much talk is no noise if it is talk with him
            self.answered = False
            segmenter.trust_room()
         echo = self.speaker.echo_level()
         block, loud = gate.pick(block, without_us, echo > 0)
         clean = self.speaker.clean = gate.works
         audio = segmenter.push(block, echo, loud, gate.missed)
         self.hearing = bool(segmenter.active)
         self.pill.level = segmenter.loud/C.BUDDY_FULL_RMS
         # ----- Fall silent as soon as the user starts to talk. If the mic
         # ----- turns out to hear us, wait for the words instead.
         if not segmenter.active:
            noise = False
         self.noisy = segmenter.noisy
         enough = C.CLEAN_BARGE_IN_SECONDS if clean else C.BARGE_IN_SECONDS
         if (segmenter.voiced >= enough and not noise and not self.noisy
             and (clean or self.echoes < 2) and not wary
             and self.speaking):
            self.speaker.hold()
            held = True
         if (self.speaking and not noise
             and segmenter.voiced >= C.NOISE_CHECK_SECONDS):
            text = transcriber.text(np.concatenate(segmenter.active),
                                    talking=True)
            if text and self._interrupts(text):
               self._hush()
            else:
               # ----- A fan or its own voice must not keep it silent
               noise = True
               self.speaker.resume()
         hint = C.NAME if self.standby or self.noisy else None
         early = segmenter.peek()
         if early is not None:
            guess = (segmenter.voiced, hint,
                     *self._words(transcriber, early, hint))
            whole = is_finished(guess[2]) or self.desk.command(
               after_name(guess[2]) or guess[2])
            segmenter.patience = (
               C.UNFINISHED_SECONDS*is_unfinished(guess[2] or guess[3])
               - C.FINISHED_SECONDS*bool(whole))
            if (not self.standby and segmenter.voiced <= C.PEEK_VOICED_SECONDS
                  and self._urgent(guess[2])):
               segmenter.reset()
               guess = ()
               held = False
         if audio is not None:
            # ----- Nothing was said since the pause began: it is known
            if guess[:2] == (segmenter.last_voiced, hint):
               self._heard(self._joined(*guess[2:]))
            else:
               self._heard(self._joined(
                  *self._words(transcriber, audio, hint)))
            guess = ()
         if not segmenter.active:
            self.speaker.resume()
            # ----- Pausing again and again for its own echo sounds broken;
            # ----- from here only words interrupt this reply
            wary = (wary or held) and self.speaking
            held = False
      # end while open

   def _words(self, transcriber, audio, hint) -> tuple:
      """Purpose: return (the words in this audio, those that were unclear).
      "Open" with an unknown name is heard once more, with names like it.
      """
      talking = self.talking
      words = transcriber.text(audio, hint, talking)
      unsure = transcriber.unsure if talking else ""
      name = after_name(words)
      near = [] if hint else self.desk.near(name or words)
      if near:
         again = transcriber.text(audio, ", ".join([C.NAME, *near]), talking)
         called = after_name(again)
         # ----- Only a real name makes the second hearing the better one
         if ((called is None) == (name is None)
               and self.desk.command(called or again)):
            self.log(f"  heard again: {words!r}")
            words = again
      return words, unsure

   def _joined(self, words: str, unsure: str) -> str:
      """Purpose: put an unclear first half before the rest of a sentence.
      "Close the..." alone is too doubtful to act on, but not to keep.
      """
      now = time.monotonic()
      if not words:
         if is_unfinished(unsure):
            self.half = (unsure, now)
         return ""
      (half, said), self.half = self.half, ("", 0.0)
      if (not half or now - said > C.HALF_SECONDS
            or self._is_key_phrase(words) or after_name(words) is not None):
         return words
      self.log(f"  first half: {half!r}")
      return f"{half.rstrip(' .,-')} {words}"

   def _find_microphone(self):
      """Purpose: after an unplugged microphone, use the one there is."""
      now = time.monotonic()
      if (now - self.mic_seen < C.MIC_GONE_SECONDS
            or not self.speaker.sounding.acquire(blocking=False)):
         return
      try:
         found = self.microphone.restart()
      finally:
         self.speaker.sounding.release()
      self.mic_seen = self.mic_opened = time.monotonic()
      self.mic_works = False
      if found:
         self.log("opened the microphone again")
      self.mic_problem = "" if found else "I can't find a microphone"

   def _check_sound(self, block):
      """Purpose: notice a microphone that Windows keeps silent.
      Even a quiet room has some hiss; a blocked microphone has none.
      """
      self.mic_seen = time.monotonic()
      if self.mic_works:
         return
      if block.any():
         self.mic_works = True
         self.mic_problem = ""
      elif self.mic_seen - self.mic_opened > C.MIC_SILENT_SECONDS:
         self.mic_problem = "I hear nothing. Is the microphone allowed?"

   def _is_key_phrase(self, text: str) -> bool:
      """Purpose: spot phrases that are complete and always for us."""
      answer = is_yes(text) or plain(text) == "no"
      return is_stop(text) or is_quit(text) or bool(self.asking) and answer

   def _is_nod(self, text: str) -> bool:
      """Purpose: tell whether the user only agrees while he speaks.
      After a question of his, the same words are an answer.
      """
      return (is_nod(text) and self.speaking and not self.asking
              and not self.speaker.is_asking())

   def _hush(self):
      """Purpose: fall silent, and stay so for the rest of this reply.
      What the agent says after its next step is news, so that is spoken.
      """
      if self.agent.busy.is_set():
         self.agent.quiet = self.speaking or self.agent.delivered
      self.speaker.hush()

   def _interrupts(self, text: str) -> bool:
      """Purpose: tell whether these words should silence the reply.
      Over a video or a crowd, only its name or a key phrase does.
      """
      if (after_name(text, self.noisy) is not None
            or self._is_key_phrase(text)):
         return True
      if self._is_nod(text):
         return False
      return not self.noisy and not self.speaker.is_echo(
         plain(text).split(), True)

   def _urgent(self, text: str) -> bool:
      """Purpose: act on a key phrase without waiting for more words."""
      known = (self._is_key_phrase(after_name(text, self.noisy) or text)
               or self._is_nod(text))
      if known:
         self._heard(text)
      return known

   def _heard(self, text: str):
      """Purpose: send one sentence to where it matters right now."""
      if self.standby:
         text = self._if_called(text)
      if not text:
         return
      self.log(f"heard: {text!r}")
      self.talked = time.monotonic()
      # ----- Our questions end in "yes or no", so a lone "yes" is never
      # ----- taken for an echo of them
      if (not self._is_key_phrase(text) and self.speaker.is_echo(
            plain(text).split(), self.echoes > 0)):
         self.echoes += 1
         self.log("  that was my own voice")
         return
      if self._is_nod(text):
         self.log("  just a nod")
         return
      if self._interrupts(text):
         self._hush()
      called = after_name(text, self.noisy)
      # ----- The agent gets every word: "change the look of Cosmo and..."
      # ----- is about the name, not a call
      request = C.CALLED + text if called and self.noisy else text
      if called or not self.noisy:
         approval.note_heard(text)
      text = called or text      # "Cosmo, stop" means "stop"
      self.called = bool(called)
      if called is not None:
         self.chatting = True
         self.chatted = time.monotonic()
      if self.in_chat:
         request = C.CHATTING + request
      if self.asking and (is_yes(text) or is_no(text)):
         self._answer(is_yes(text))
      elif is_quit(text):
         self.quit()
      elif is_standby(text):
         self._cancel()
         self.standby = True
         self.chatting = False
         self.log("  standing by")
         self.speaker.say(f"Okay. Say {C.NAME} when you need me.")
      elif wanted_model(text):
         self.change_agent("claude", wanted_model(text))
      elif wanted_agent(text) is not None:
         if wanted_agent(text):
            self.change_agent(wanted_agent(text))
         else:
            self.speaker.say(f"I can run on {choices()}. Say, run on, and "
                             "the one you want.")
      elif called == "":
         self.speaker.say("Yes?")
      elif is_stop(text):
         self._cancel()
      elif not self.agent.busy.is_set():
         self.requests.put(self._cut_off() + request)
      elif is_correction(text):
         # ----- "Open the... no wait" arrives as two sentences
         self.replaced = True
         self._cancel()
         mark = C.CHATTING if self.in_chat else ""
         self.requests.put(
            f"{mark}(I just cancelled my request "
            f"{C.MARKS.sub('', self.current)!r}. Do only what I say next.) "
            f"{text}")
      else:
         request = self._cut_off() + request
         if self.agent.steer(request):
            self.log("  passed on mid-job")
         elif self.noisy and called is None:
            # ----- A video talks faster than an agent answers, and a call
            # ----- by name would wait behind all of it
            self.log("  not kept: busy, and the room is noisy")
         else:
            # ----- What waits may be the noise from before it was known
            waiting = self._take_waiting() if self.noisy else []
            for text in (request, *waiting):
               self.requests.put(text)

   def _cut_off(self) -> str:
      """Purpose: tell the agent how much of its last reply was heard."""
      heard = self.speaker.take_cut_off()
      if heard is None:
         return ""
      last = " ".join(heard.split()[-C.HEARD_WORDS:])
      self.log(f"  he had said: ...{last}")
      return C.CUT_OFF.format(heard=last) if last else C.CUT_OFF_EARLY

   def _if_called(self, text: str) -> str:
      """Purpose: on standby, react to the name and to nothing else.
      What was said is not logged or passed on.
      """
      rest = after_name(text, self.noisy)
      if rest is None or is_standby(text):
         return ""
      self.standby = False
      self.log("called by name")
      return text

   def _take_waiting(self) -> list:
      """Purpose: empty the queue and return what was in it."""
      waiting = []
      try:
         while True:
            waiting.append(self.requests.get_nowait())
      except queue.Empty:
         return waiting

   def _cancel(self):
      """Purpose: stop the running request and drop waiting ones."""
      self._take_waiting()
      if self.next_agent:
         self.requests.put("")  # that switch is still wanted
      self._answer(False)
      self.agent.interrupt()

   def _answer(self, yes: bool):
      """Purpose: give the open approval question the user's answer."""
      if self.asking:
         self.log(f"  approval: {'yes' if yes else 'no'}")
         self.filled = True        # "On it" would sound wrong after a no
         approval.write(approval.ANSWER,
                        {"id": self.asking["id"], "yes": yes})

   # ----- Working
   def _work(self):
      """Purpose: run requests one at a time and speak the replies."""
      while True:
         text = self.requests.get()
         if text is None or self.closing.is_set():
            return
         if self.next_agent:
            try:
               self._switch()
            except Exception:
               self.log(traceback.format_exc())
               self.speaker.say("Something went wrong with that switch.")
         if not text:
            continue
         self.current = text
         self.replaced = False
         self.told = ""
         self.begun = begun = time.monotonic()
         self.filled = False
         self.expected = self.in_chat or self.called
         if self.expected:
            self.speaker.prepare()
         if C.CHATTING in text and self._at_once(C.MARKS.sub("", text)):
            continue
         model = self.agent.chosen_model
         try:
            reply = self.agent.ask(text, self._about())
         except Exception:
            # ----- One failure must not end all answers
            self.log(traceback.format_exc())
            reply = "Something went wrong. Please say that again."
         if model != self.agent.chosen_model:
            # ----- It went back, because the new one needs paid credits
            save_agent(self.agent, self.agent.chosen_model)
         self.took = time.monotonic() - begun
         if self.closing.is_set():
            return
         self._requested()
         if self.replaced:
            self.log("cancelled for a correction")
            continue
         if self.agent.delivered or reply == self.told:
            self.called = False    # it was already said
         else:
            self._speak(reply)
         # ----- Logged last, so a reader finds everything in place
         self.log(f"reply after {time.monotonic() - begun:.1f}s: {reply!r}")
         try:
            self.agent.refresh()
         except Exception:
            self.log(traceback.format_exc())
      # end while open

   def _at_once(self, text: str) -> bool:
      """Purpose: do a plain command without the agent.
      Returns False if the agent should look at it after all.
      """
      command = self.desk.command(after_name(text) or text)
      if not command:
         return False
      try:
         reply = self.desk.run(*command)
      except Exception as error:
         self.log(f"  not at once: {error}")
         return False
      if not reply:
         return False
      self.took = time.monotonic() - self.begun
      self.agent.did(text, reply)
      self._speak(reply)
      self.log(f"  at once: {' '.join(command).strip()}")
      self.log(f"reply after {self.took:.1f}s: {reply!r}")
      return True

   def _about(self) -> str:
      """Purpose: tell the agent what is open; it can do without."""
      if not self.agent.SEES_WINDOWS:
         return ""
      try:
         return self.desk.about()
      except Exception as error:
         self.log(f"cannot list the windows: {error}")
         return ""

   def _switch(self):
      """Purpose: let another agent answer, or keep the present one."""
      name, self.next_agent = self.next_agent, ""
      model, self.next_model = self.next_model, ""
      if model and name == self.agent.NAME:
         self._set_model(model)
         return
      spoken = C.AGENT_NAMES[name][0]
      old = self.agent
      problem = (f"I'm already running on {spoken}." if name == old.NAME
                 else obstacle(name))
      if problem:
         self.speaker.say(problem)
         return
      self.switching = True
      try:
         new = make_agent(name, self.log, self._speak, self._speak_part)
         new.recent = old.recent
         # ----- A small model does better without the older exchanges
         new.notes = "" if name == "local" else new.history()
         old.stop()             # only one agent may hold DeskDive
         try:
            new.start()
         except Exception as error:
            self.log(f"could not switch to {name}: {error}")
            new.stop()
            old.start()
            self.speaker.say(f"{spoken} did not start, so I'm staying on "
                             f"{C.AGENT_NAMES[old.NAME][0]}.")
            return
         self.agent = new
         self.took = 0.0
         if self.closing.is_set():
            new.stop()
            return
         self.log(f"agent: {name}")
         if model:
            self._set_model(model)
            return
         save_agent(new, "")
         self.last_reply = f"Now running on {spoken}."
         self.speaker.say(self.last_reply)
      finally:
         self.switching = False

   def _set_model(self, wanted: str):
      """Purpose: change the model of Claude and say so."""
      model = self.agent.set_model(wanted)
      if model:
         save_agent(self.agent, model)
         self.took = 0.0
         self.log(f"model: {model}")
         self.last_reply = f"Now running on {model_name(model)}."
      else:
         self.last_reply = (f"I can't get {model_name(wanted)}, so I'm "
                            "staying on "
                            f"{model_name(self.agent.chosen_model)}.")
      self.speaker.say(self.last_reply)

   def _speak(self, reply: str):
      """Purpose: say a reply unless the speech was not for us."""
      if is_ignore(reply) and self.called:
         reply = "Sorry, I didn't catch that."
         self.log("  called, but not understood")
      self.called = False
      if not is_ignore(reply):
         self._speak_part(reply, True)

   def _speak_part(self, part: str, first: bool):
      """Purpose: say the next words of a reply that is still arriving."""
      self.filled = True
      self.answered = self.in_chat
      self.chatted = time.monotonic()
      self.last_reply = part if first else f"{self.last_reply} {part}"
      self.speaker.say(part, True, first)

   def _bridge(self):
      """Purpose: say a word when an answer or a silent job takes long.
      Only a job, or a conversation, shows that the speech was for him.
      """
      took = time.monotonic() - self.begun
      job = self.agent.calls > 0
      if (self.filled or self.speaking or self.asking or self.hearing
            or not (job or self.expected)
            or took < (C.PROGRESS_FIRST_SECONDS if job
                       else C.FILLER_SECONDS)):
         return
      self.filled = True
      filler = C.JOB_FILLER
      if not job:
         filler = C.FILLERS[self.fillers % len(C.FILLERS)]
         self.fillers += 1
      self.log(f"filler: {filler!r}")
      self.speaker.say(filler)

   def _requested(self):
      """Purpose: do what the agent asked of the app itself."""
      wanted = approval.read(approval.REQUEST)
      approval.remove(approval.REQUEST)
      if "voice" in wanted and self.speaker.use(wanted["voice"]):
         self.log(f"voice: {wanted['voice']}")
      if wanted.get("agent"):
         self.change_agent(wanted["agent"], wanted.get("model", ""))
      if wanted.get("quit"):
         self._thread(self.quit)

   # ----- Keeping the user informed
   def _tick(self):
      """Purpose: five times a second, look after approvals and progress."""
      quiet_since = 0.0
      busy_since = 0.0
      while not self.closing.is_set():
         time.sleep(0.2)
         now = time.monotonic()
         self._look_for_question()
         if not self.agent.busy.is_set():
            busy_since = 0.0
            self._show()
            continue
         if not busy_since:
            busy_since = quiet_since = now
         self._bridge()
         if self.speaking or self.asking or self.hearing:
            quiet_since = now
         elif now - busy_since > C.PROGRESS_FIRST_SECONDS:
            news = self.agent.progress.strip()
            if news and news != self.told and not is_ignore(news):
               self.told = news
               self.log(f"progress: {news!r}")
               if not self.agent.STREAMS:     # else it was said at once
                  self._speak_part(news, True)
            elif now - quiet_since > C.PROGRESS_SILENCE_SECONDS:
               self.log("progress: still working")
               self.speaker.say("Still working on it.")
         # end if there may be news
         self._show()
      # end while open

   def _look_for_question(self):
      """Purpose: read a tool's approval question aloud."""
      question = approval.read(approval.QUESTION)
      if question.get("id") != self.asking.get("id"):
         self.asking = question
         if question:
            self.log(f"asking: {question['text']!r}")
            self.speaker.say(f"{question['text']} Say yes or no.")

   def _tag(self) -> str:
      """Purpose: say how he is running: which AI, and how fast."""
      name = self.agent.label
      if self.muted:
         return "MIC OFF"
      if self.standby:
         return "NOTHING SENT"
      if self.agent.busy.is_set():
         return f"{name}  {time.monotonic() - self.begun:.0f} s..."
      return f"{name}  {self.took:.1f} s" if self.took else name

   def _show(self):
      """Purpose: put the most important fact on the pill."""
      busy = self.agent.busy.is_set()
      if self.asking:
         state = ("approve", self.asking["text"])
      elif self.muted:
         state = ("muted", "Click me to unmute")
      elif self.mic_problem or self.speaker.problem and not busy:
         state = ("error", self.mic_problem or self.speaker.problem)
      elif self.standby and not self.speaking:
         state = ("standby", f"Say {C.NAME} to wake me")
      elif self.hearing:
         state = ("hearing", "Go on, I'm listening")
      elif self.switching:
         state = ("thinking", "Switching to another AI")
      elif busy:
         state = ("thinking", self.agent.progress
                  or C.NOTES.sub("", self.current))
      elif self.speaking:
         state = ("speaking", self.last_reply)
      else:
         state = ("listening", self.last_reply or "Just talk")
      state += (self._tag(),)
      if self.ready and state != self.shown:
         self.shown = state
         self.pill.show(*state)


def only_one() -> bool:
   """Purpose: tell whether no other Cosmo is open, and claim the place.
   One that is just closing gets a few seconds to finish.
   """
   kernel32 = ctypes.WinDLL("kernel32")
   kernel32.CreateMutexW.restype = ctypes.c_void_p
   kernel32.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint]
   place = kernel32.CreateMutexW(None, False, "Local\\CosmoVoice")
   return kernel32.WaitForSingleObject(place, C.CLOSING_MS) != TIMED_OUT


if __name__ == "__main__":
   if not only_one():
      ctypes.windll.user32.MessageBoxW(
         None, "Cosmo is already running. Look for the little dragon.",
         "Cosmo", INFORMATION)
      os._exit(0)
   App().run()
   # ----- Everything is closed by now. A normal exit can hang or crash in
   # ----- the speech libraries if they were busy, so end at once.
   os._exit(0)

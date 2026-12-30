"""Purpose: let a tool ask the user, and only the user, for a yes.

The tool server writes a question file and waits. The voice app reads the
question aloud and writes the answer it hears. The agent takes no part, so
it does not approve its own actions.
"""
import difflib
import json
import re
import time
import uuid

import constants as C

QUESTION = C.CONTROL_DIR/"question.json"
ANSWER = C.CONTROL_DIR/"answer.json"
REQUEST = C.CONTROL_DIR/"request.json"
HEARD = C.CONTROL_DIR/"heard.json"
MARK = C.CONTROL_DIR/"mark.json"      # where to draw a ring


def patiently(action):
   """Purpose: repeat a file action while the other side reads the file."""
   for _ in range(50):
      try:
         return action()
      except PermissionError:
         time.sleep(0.01)
   return action()


def write(path, content: dict):
   """Purpose: write a file so that readers never see half of it."""
   part = path.with_suffix(f".{uuid.uuid4().hex}")
   part.write_text(json.dumps(content), encoding="utf-8")
   patiently(lambda: part.replace(path))


def remove(path):
   """Purpose: delete a file if it is there."""
   patiently(lambda: path.unlink(missing_ok=True))


def read(path) -> dict:
   """Purpose: read a file; an absent or busy one counts as empty."""
   try:
      return json.loads(path.read_text(encoding="utf-8"))
   except (OSError, ValueError):
      return {}


def clear():
   """Purpose: forget anything left over from an earlier run."""
   for path in (QUESTION, ANSWER, REQUEST, HEARD):
      remove(path)


def note_heard(text: str):
   """Purpose: keep the user's latest words for was_said."""
   lines = [line for line in read(HEARD).get("lines", [])
            if time.time() - line["at"] < C.SAID_SECONDS]
   lines.append({"at": time.time(), "text": text})
   write(HEARD, {"lines": lines[-C.SAID_LINES:]})


def was_said(message: str) -> bool:
   """Purpose: tell whether the user spoke this message, word for word.
   Small differences pass; words the agent made up do not.
   """
   def split(text: str) -> list:
      return re.findall(r"\w+", text.lower().replace("'", ""))
   wanted = split(message)
   short = len(wanted) <= C.SHORT_MESSAGE
   lines = [split(line["text"]) for line in read(HEARD).get("lines", [])
            if time.time() - line["at"] < C.SAID_SECONDS]
   # ----- A pause may have cut the message in two
   for said in lines + [a + b for a, b in zip(lines, lines[1:])]:
      if short:
         if dictated(wanted, said):
            return True
         continue
      blocks = [b for b in difflib.SequenceMatcher(
         None, wanted, said, autojunk=False).get_matching_blocks() if b.size]
      if not blocks:
         continue
      found = sum(block.size for block in blocks)
      spread = blocks[-1].b + blocks[-1].size - blocks[0].b
      if (found >= C.SAID_SHARE*len(wanted)
            and spread <= len(wanted)/C.SAID_SHARE + 1):
         return True
   # end for each thing said
   return False


def dictated(wanted: list, said: list) -> bool:
   """Purpose: tell whether a word or two were meant as the message.
   "Reply okay" is; "don't send it yet" does not dictate "send".
   """
   if said == wanted:
      return True
   for i in range(len(said) - len(wanted) + 1):
      before = set(said[:i])
      if (said[i:i + len(wanted)] == wanted and before & C.DICTATING
            and not before & C.REFUSALS):
         return True
   return False


def require_yes(question: str):
   """Purpose: wait for a spoken yes; raise if it does not come."""
   number = uuid.uuid4().hex
   remove(ANSWER)
   write(QUESTION, {"id": number, "text": question})
   deadline = time.monotonic() + C.APPROVAL_SECONDS
   try:
      while time.monotonic() < deadline:
         answer = read(ANSWER)
         if answer.get("id") == number:
            if answer.get("yes") is True:
               return
            # ----- Asked for once more, the same thing is a new request
            raise PermissionError(f"{C.REFUSED}; do not try again unless "
                                  "they ask for it again")
         time.sleep(0.1)
      # end while waiting
      raise PermissionError("the user did not answer, so nothing was done")
   finally:
      remove(QUESTION)

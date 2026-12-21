"""Purpose: let a tool ask the user, and only the user, for a yes.

The tool server writes a question file and waits. The voice app reads the
question aloud and writes the answer it hears. The agent takes no part, so
it does not approve its own actions.
"""
import json
import time
import uuid

import constants as C

QUESTION = C.CONTROL_DIR/"question.json"
ANSWER = C.CONTROL_DIR/"answer.json"
REQUEST = C.CONTROL_DIR/"request.json"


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
   for path in (QUESTION, ANSWER, REQUEST):
      remove(path)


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
            raise PermissionError(f"{C.REFUSED}; do not try again")
         time.sleep(0.1)
      # end while waiting
      raise PermissionError("the user did not answer, so nothing was done")
   finally:
      remove(QUESTION)

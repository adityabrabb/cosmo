"""Purpose: read config.toml and say plainly what is wrong with it."""
import re
import tomllib

NUMBER = (int, float)
KINDS = {"agent": str, "model": str, "local_model": str,
         "custom_command": list, "browser": str, "name": str, "voice": str,
         "voice_speed": NUMBER, "voice_volume": NUMBER, "highlights": bool,
         "language": str, "pause_seconds": NUMBER, "max_doubt": NUMBER,
         "echo_threshold": NUMBER, "mic_threshold": NUMBER}
WANTED = {str: 'in "quotes"', NUMBER: "a number",
          bool: "true or false", list: "a [list]"}


def load(path) -> tuple:
   """Purpose: return the settings, and a short problem or nothing.
   Nothing is guessed after a problem: falling back to the defaults could
   send speech to another AI than the one the user chose.
   """
   if not path.exists():
      return {}, ""
   raw = path.read_bytes()
   # ----- Windows' own tools may save a mark or two bytes per letter
   wide = raw[:2] in (b"\xff\xfe", b"\xfe\xff")
   try:
      values = tomllib.loads(raw.decode("utf-16" if wide else "utf-8-sig"))
   except ValueError as error:
      return {}, f"config.toml: {error}"
   for key, value in values.items():
      kind = KINDS.get(key)
      if not kind:
         return {}, f"config.toml has an unknown setting: {key}"
      if (not isinstance(value, kind)
            or isinstance(value, bool) and kind is not bool):
         return {}, f"config.toml: {key} must be {WANTED[kind]}"
   # end for each setting
   # ----- Speech is compared word by word in these letters, so he would
   # ----- never hear any other name and could not be woken up
   if not re.fullmatch("[A-Za-z]+", values.get("name", "Cosmo").strip()):
      return {}, "config.toml: name must be one word in the letters a to z"
   return values, ""

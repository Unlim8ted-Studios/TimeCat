import time, os, sys

if os.name == "nt":
    import ctypes
    import msvcrt
else:
    import select
    import termios
    import tty


class KeyboardInput:

    def __init__(self):
        self.is_windows = os.name == "nt"
        self.held_keys = {}
        self.pressed_keys = set()
        self.movement_key = None
        self.shift_held = False
        self.initial_timeout = 0.65
        self.repeat_timeout = 0.18
        self._input_buffer = ""
        self._escape_deadline = 0

        if self.is_windows:
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            self._key_state = user32.GetAsyncKeyState
            self._key_state.argtypes = [ctypes.c_int]
            self._key_state.restype = ctypes.c_short
        else:
            self.file_descriptor = sys.stdin.fileno()
            self.original_settings = termios.tcgetattr(self.file_descriptor)  # type: ignore
            tty.setcbreak(self.file_descriptor)  # type: ignore

    def _read_characters(self):
        """Yields decoded characters available in the input buffer."""
        if self.is_windows:
            while msvcrt.kbhit():
                character = msvcrt.getwch()
                # Ignore special/function key prefixes (arrows, F-keys) and consume their second byte
                if character in ("\x00", "\xe0"):
                    if msvcrt.kbhit():
                        msvcrt.getwch()
                    continue
                yield character
        else:
            while select.select([self.file_descriptor], [], [], 0)[0]:  # type: ignore
                data = os.read(self.file_descriptor, 4096)
                if not data:
                    break
                yield from data.decode(errors="ignore")

    def update(self):
        if self.is_windows:
            self._update_windows()
            return

        self.pressed_keys.clear()
        now = time.monotonic()

        for character in self._read_keys():
            key = "space" if character == " " else character.lower()
            fresh = self.held_keys.get(key, 0) < now
            if fresh:
                self.pressed_keys.add(key)

            if key in ("a", "d"):
                self.shift_held = character.isupper()
                # The most recently received direction wins.
                if self.movement_key != key:
                    self.held_keys.pop("d" if key == "a" else "a", None)
                    self.movement_key = key
                self.held_keys[key] = now + (
                    self.initial_timeout if fresh else self.repeat_timeout
                )
            else:
                self.held_keys[key] = now + 0.15
                # Terminal auto-repeat may switch to the action key.
                # Bridge its initial repeat delay without cancelling movement.
                if (
                    fresh
                    and self.movement_key
                    and self.held_keys.get(self.movement_key, 0) >= now
                ):
                    self.held_keys[self.movement_key] = max(
                        self.held_keys[self.movement_key], now + self.initial_timeout
                    )

        self.held_keys = {
            key: expiration_time
            for key, expiration_time in self.held_keys.items()
            if expiration_time >= now
        }
        if self.movement_key not in self.held_keys:
            self.movement_key = None

    def _update_windows(self):
        # Poll physical keys independently; terminal repeat only reports one key.
        bindings = {
            "a": 0x41,
            "d": 0x44,
            "w": 0x57,
            "s": 0x53,
            "space": 0x20,
            "x": 0x58,
            "r": 0x52,
            "f": 0x46,
            "q": 0x51,
            "j": 0x4A,
            "e": 0x45,
            "l": 0x4C,
            "left": 0x25,
            "up": 0x26,
            "right": 0x27,
            "down": 0x28,
            "enter": 0x0D,
            "escape": 0x1B,
        }
        held_keys = {
            key
            for key, virtual_key in bindings.items()
            if self._key_state(virtual_key) & 0x8000
        }
        self.pressed_keys = held_keys.difference(self.held_keys)
        self.held_keys = dict.fromkeys(held_keys, True)
        self.shift_held = bool(self._key_state(0x10) & 0x8000)  # Shift

        # Discard typed repeats so they cannot accumulate while we poll key state.
        for _ in self._read_characters():
            pass

    def _read_keys(self):
        """Decode Unix arrow sequences, including sequences split across reads."""
        sequences = {
            "\x1b[A": "up",
            "\x1b[B": "down",
            "\x1b[C": "right",
            "\x1b[D": "left",
            "\x1bOA": "up",
            "\x1bOB": "down",
            "\x1bOC": "right",
            "\x1bOD": "left",
        }
        self._input_buffer += "".join(self._read_characters())
        while self._input_buffer:
            if self._input_buffer.startswith("\x1b"):
                match = next(
                    (
                        sequence
                        for sequence in sequences
                        if self._input_buffer.startswith(sequence)
                    ),
                    None,
                )
                if match:
                    self._input_buffer = self._input_buffer[len(match) :]
                    self._escape_deadline = 0
                    yield sequences[match]
                    continue
                if any(
                    sequence.startswith(self._input_buffer) for sequence in sequences
                ):
                    now = time.monotonic()
                    if not self._escape_deadline:
                        self._escape_deadline = now + 0.04
                    if now < self._escape_deadline:
                        return
                self._input_buffer = self._input_buffer[1:]
                self._escape_deadline = 0
                yield "escape"
            else:
                character = self._input_buffer[0]
                self._input_buffer = self._input_buffer[1:]
                yield "enter" if character in ("\r", "\n") else character

    def down(self, key):
        return key in self.held_keys

    def just_pressed(self, key):
        return key in self.pressed_keys

    def close(self):
        if self.is_windows:
            while msvcrt.kbhit():
                msvcrt.getwch()
        else:
            termios.tcflush(self.file_descriptor, termios.TCIFLUSH)  # type: ignore
            termios.tcsetattr(  # type: ignore
                self.file_descriptor, termios.TCSADRAIN, self.original_settings  # type: ignore
            )

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

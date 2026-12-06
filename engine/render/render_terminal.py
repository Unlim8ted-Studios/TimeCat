"""Terminal presentation; shared geometry lives in engine.render.render."""
import sys
import time

class TerminalOutput:
    """Write only changed complete rows, with periodic full refreshes as repair."""
    def __init__(self, stream=None):
        import re
        self.stream=stream if stream is not None else sys.stdout
        self.row_pattern=re.compile(r"\x1b\[(\d+);1f")
        self.previous={}
        self.last_full=0
        self.force_full=True
        self.console_state=None
        self._enable_vt()

    def _enable_vt(self):
        import os
        if os.name!="nt" or self.stream is not sys.stdout or not self.stream.isatty():return
        import ctypes
        from ctypes import wintypes
        kernel=ctypes.WinDLL("kernel32",use_last_error=True)
        kernel.GetStdHandle.argtypes=[wintypes.DWORD]
        kernel.GetStdHandle.restype=wintypes.HANDLE
        kernel.GetConsoleMode.argtypes=[wintypes.HANDLE,ctypes.POINTER(wintypes.DWORD)]
        kernel.SetConsoleMode.argtypes=[wintypes.HANDLE,wintypes.DWORD]
        handle=kernel.GetStdHandle(-11 & 0xffffffff)
        mode=wintypes.DWORD()
        if kernel.GetConsoleMode(handle,ctypes.byref(mode)):
            if kernel.SetConsoleMode(handle,mode.value|0x0004|0x0008) or kernel.SetConsoleMode(handle,mode.value|0x0004):
                self.console_state=(kernel,handle,mode.value)

    def invalidate(self):
        self.force_full=True
        self.previous={}

    def write(self,frame):
        prefix="\x1b[?2026h\x1b[?7l\x1b[H"
        suffix="\x1b[0m\x1b[?7h\x1b[?2026l"
        if not frame.startswith(prefix) or not frame.endswith(suffix):
            self.stream.write(frame);self.stream.flush();self.invalidate();return
        payload=frame[len(prefix):-len(suffix)]
        matches=list(self.row_pattern.finditer(payload))
        now=time.monotonic()
        full=self.force_full or now-self.last_full>=1.5
        rows={}
        output=["\x1b[?2026h\x1b[?7l"]
        for index,match in enumerate(matches):
            row=int(match.group(1))
            text=payload[match.end():matches[index+1].start() if index+1<len(matches) else len(payload)]
            rows[row]=text
            if full or self.previous.get(row)!=text:
                output.append(f"\x1b[{row};1f\x1b[0m"+text)
        output.append(suffix)
        if len(output)>2:
            self.stream.write("".join(output))
            self.stream.flush()
        self.previous=rows
        self.force_full=False
        if full:self.last_full=now

    def close(self):
        if self.console_state is not None:
            kernel,handle,mode=self.console_state
            kernel.SetConsoleMode(handle,mode)
            self.console_state=None

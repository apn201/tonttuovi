# Line protocol (spec 5.1). Reads ASCII lines from the Echo (ESP-NOW radio, or
# UART1 when wired) and from the USB REPL stdin (tools/door_cli.py), non-blocking.
# Replies go to all of them.

import sys
import config

try:
    import select
    _poll = select.poll()
    _poll.register(sys.stdin, select.POLLIN)
except Exception:  # no select on this build: USB commands off, UART still works
    _poll = None


class Link:
    def __init__(self, uart, radio=None):
        self.uart = uart
        self.radio = radio
        self._ubuf = bytearray()
        self._sbuf = ""
        self._overlong_u = False
        self._overlong_s = False

    def send(self, line):
        if self.uart:
            try:
                self.uart.write(line + "\n")
            except Exception:
                pass
        if self.radio:
            self.radio.send(line)
        print(line)

    def poll(self):
        """Return a list of (source, line). source is 'uart', 'radio' or 'usb'.
        An overlong line comes back as (source, None) so the caller can ERR it."""
        out = []
        if self.radio:
            out += [("radio", s) for s in self.radio.poll()]
        if self.uart:
            n = self.uart.any()
            if n:
                data = self.uart.read(n) or b""
                for b in data:
                    if b == 10:  # \n
                        if self._overlong_u:
                            out.append(("uart", None))
                        else:
                            try:
                                out.append(("uart", self._ubuf.decode().strip()))
                            except Exception:
                                out.append(("uart", None))
                        self._ubuf = bytearray()
                        self._overlong_u = False
                    elif b != 13:
                        if len(self._ubuf) >= config.LINE_MAX:
                            self._overlong_u = True
                        else:
                            self._ubuf.append(b)
        if _poll:
            # Read at most a line's worth per tick so the loop never stalls.
            for _ in range(config.LINE_MAX + 2):
                if not _poll.poll(0):
                    break
                c = sys.stdin.read(1)
                if not c:
                    break
                if c == "\n" or c == "\r":
                    if self._overlong_s:
                        out.append(("usb", None))
                    elif self._sbuf.strip():
                        out.append(("usb", self._sbuf.strip()))
                    self._sbuf = ""
                    self._overlong_s = False
                elif len(self._sbuf) >= config.LINE_MAX:
                    self._overlong_s = True
                else:
                    self._sbuf += c
        return [o for o in out if o[1] is None or o[1]]

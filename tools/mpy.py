#!/usr/bin/env python3
"""Minimal MicroPython raw-REPL helper (no dependencies).

Usage:
  mpy.py exec "<code>"        run code on the board, print output
  mpy.py run <file.py>         run a local file on the board
  mpy.py put <local> [remote]  copy a file to the board's filesystem
  mpy.py ls                    list files on the board
  mpy.py reset                 soft reset
"""
import os, sys, time, termios, select

PORT = os.environ.get("MPY_PORT", "/dev/ttyACM0")


class Board:
    def __init__(self, port=PORT):
        self.buf = b""
        self.fd = os.open(port, os.O_RDWR | os.O_NOCTTY | os.O_NONBLOCK)
        a = termios.tcgetattr(self.fd)
        a[0] = a[1] = 0
        a[3] &= ~(termios.ECHO | termios.ICANON | termios.ISIG)
        termios.tcsetattr(self.fd, termios.TCSANOW, a)

    def close(self):
        os.close(self.fd)

    def write(self, b):
        while b:
            try:
                n = os.write(self.fd, b)
                b = b[n:]
            except BlockingIOError:
                select.select([], [self.fd], [], 0.1)

    def read_until(self, end, timeout=10.0):
        deadline = time.time() + timeout
        while end not in self.buf:
            if time.time() > deadline:
                raise TimeoutError(self.buf)
            r, _, _ = select.select([self.fd], [], [], 0.1)
            if r:
                try:
                    self.buf += os.read(self.fd, 4096)
                except BlockingIOError:
                    pass
        i = self.buf.index(end) + len(end)
        out, self.buf = self.buf[:i], self.buf[i:]
        return out

    def enter_raw(self):
        self.write(b"\r\x03\x03")
        time.sleep(0.1)
        self.drain()
        self.write(b"\x01")
        self.read_until(b"raw REPL; CTRL-B to exit\r\n>")
        # Soft reset so code from a previous run (e.g. main.py) isn't still
        # loaded; main.py doesn't auto-run after a raw-REPL soft reset.
        self.write(b"\x04")
        self.read_until(b"soft reboot\r\n")
        self.read_until(b"raw REPL; CTRL-B to exit\r\n>")

    def exit_raw(self):
        self.write(b"\x02")

    def drain(self):
        while select.select([self.fd], [], [], 0.05)[0]:
            try:
                os.read(self.fd, 4096)
            except BlockingIOError:
                break
        self.buf = b""

    def exec(self, code, timeout=30.0, stream=True):
        if isinstance(code, str):
            code = code.encode()
        for i in range(0, len(code), 256):
            self.write(code[i:i + 256])
            time.sleep(0.01)
        self.write(b"\x04")
        self.read_until(b"OK", timeout=5)
        out = self.read_until(b"\x04", timeout)[:-1]
        err = self.read_until(b"\x04", timeout)[:-1]
        self.read_until(b">", 2)
        return out.decode(errors="replace"), err.decode(errors="replace")

    def put(self, local, remote):
        data = open(local, "rb").read()
        self.exec("f=open(%r,'wb');w=f.write" % remote)
        for i in range(0, len(data), 128):
            out, err = self.exec("w(%r)" % data[i:i + 128])
            if err:
                raise RuntimeError(err)
        self.exec("f.close()")


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    cmd, args = sys.argv[1], sys.argv[2:]
    b = Board()
    try:
        if cmd == "reset":
            b.write(b"\r\x03\x03\x04")
            return 0
        b.enter_raw()
        if cmd == "exec":
            out, err = b.exec(args[0], timeout=float(os.environ.get("MPY_TIMEOUT", 30)))
        elif cmd == "run":
            out, err = b.exec(open(args[0]).read(), timeout=float(os.environ.get("MPY_TIMEOUT", 30)))
        elif cmd == "put":
            remote = args[1] if len(args) > 1 else os.path.basename(args[0])
            b.put(args[0], remote)
            out, err = "put %s -> %s\n" % (args[0], remote), ""
        elif cmd == "ls":
            out, err = b.exec("import os\nfor n in os.listdir():print(n, os.stat(n)[6])")
        else:
            print("unknown command", cmd)
            return 1
        sys.stdout.write(out)
        if err:
            sys.stderr.write(err)
            return 1
        return 0
    finally:
        try:
            b.exit_raw()
        except Exception:
            pass
        b.close()


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Record the board's USB console to a file without interrupting it.
Usage: serial_log.py <outfile> <seconds>"""
import os, sys, time, termios, select
out, secs = sys.argv[1], float(sys.argv[2])
fd = os.open(os.environ.get("MPY_PORT", "/dev/ttyACM0"), os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
a = termios.tcgetattr(fd); a[3] &= ~(termios.ECHO | termios.ICANON); termios.tcsetattr(fd, termios.TCSANOW, a)
end = time.time() + secs
with open(out, "ab", buffering=0) as f:
    while time.time() < end:
        if select.select([fd], [], [], 0.5)[0]:
            try:
                f.write(os.read(fd, 4096))
            except BlockingIOError:
                pass

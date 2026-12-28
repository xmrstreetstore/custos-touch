# Microchip SEC1210 smart card reader on a UART (CCID over serial), port of libccid 1.7.1
# src/ccid_serial.c for the single-slot "SEC1210URT" variant:
#   - 115200 baud, 8 data bits, no parity, 2 stop bits (CS8 | CSTOPB)
#   - every CCID message is framed as SYNC(0x03) ACK(0x06) <message> LRC (xor of all bytes before)
#   - the reader answers with the same framing; SYNC NAK(0x15) LRC asks for the command again
#   - card insertion/removal arrives unsolicited as 0x50 <0x02 absent | 0x03 present>
#   - bytes >= 0x80 between frames are T=0 "time requests" (keep waiting)
# CCID messages (USB CCID spec rev 1.1): 10-byte header + data.
import time

from machine import UART, Pin

SYNC = 0x03
ACK = 0x06
NAK = 0x15
NOTIFY_SLOT_CHANGE = 0x50

# PC_to_RDR message types and the RDR_to_PC answers they expect
ICC_POWER_ON = 0x62       # -> 0x80 DataBlock (ATR)
ICC_POWER_OFF = 0x63      # -> 0x81 SlotStatus
GET_SLOT_STATUS = 0x65    # -> 0x81
SET_PARAMETERS = 0x61     # -> 0x82 Parameters
ESCAPE = 0x6B             # -> 0x83 Escape
XFR_BLOCK = 0x6F          # -> 0x80

ICC_ACTIVE, ICC_INACTIVE, ICC_ABSENT = 0, 1, 2


class ReaderError(Exception):
    pass


class NoCardError(ReaderError):
    pass


class SEC1210:
    def __init__(self, uart=0, tx=32, rx=33, baudrate=115200, trace=False):
        self.u = UART(uart, baudrate=baudrate, bits=8, parity=None, stop=2,
                      tx=Pin(tx), rx=Pin(rx), timeout=0, rxbuf=1024)
        self.seq = 0
        self.trace = trace
        self.card_events = []     # 0x02 / 0x03 from NotifySlotChange, newest last

    # -- framing ----------------------------------------------------------------------
    def _read(self, n, deadline):
        out = bytearray()
        while len(out) < n:
            b = self.u.read(n - len(out))
            if b:
                out += b
            elif time.ticks_diff(deadline, time.ticks_ms()) <= 0:
                raise ReaderError("no answer from the reader")
            else:
                time.sleep_ms(1)
        return out

    def _send(self, msg):
        f = bytearray(2 + len(msg) + 1)
        f[0] = SYNC
        f[1] = ACK
        f[2:2 + len(msg)] = msg
        lrc = 0
        for c in f[:-1]:
            lrc ^= c
        f[-1] = lrc
        if self.trace:
            print("->", bytes(f).hex())
        self.u.write(f)

    def _receive(self, timeout_ms):
        """One CCID message from the reader, or None for a NAK (send the command again)."""
        deadline = time.ticks_add(time.ticks_ms(), timeout_ms)
        while True:
            c = self._read(1, deadline)[0]
            if c == NOTIFY_SLOT_CHANGE:
                self.card_events.append(self._read(1, deadline)[0])
                continue
            if c >= 0x80:          # time request: the card is still working
                continue
            if c != SYNC:
                if self.trace:
                    print("<- stray %02x" % c)
                continue
            c = self._read(1, deadline)[0]
            if c == NAK:
                self._read(1, deadline)          # LRC (0x16)
                if self.trace:
                    print("<- NAK")
                return None
            if c != ACK:
                continue
            msg = self._read(5, deadline)
            n = msg[1] | (msg[2] << 8) | (msg[3] << 16) | (msg[4] << 24)
            if n > 1024:
                raise ReaderError("bad frame length %d" % n)
            msg += self._read(5 + n, deadline)
            lrc = self._read(1, deadline)[0] ^ SYNC ^ ACK
            for b in msg:
                lrc ^= b
            if self.trace:
                print("<-", bytes(msg).hex())
            if lrc:
                raise ReaderError("bad checksum from the reader")
            return msg

    def command(self, mtype, data=b"", params=b"\x00\x00\x00", timeout_ms=5000):
        """Send one CCID command; returns the reader's answer message (header + data)."""
        seq = self.seq
        self.seq = (seq + 1) & 0xFF
        n = len(data)
        msg = bytearray(10 + n)
        msg[0] = mtype
        msg[1] = n & 0xFF
        msg[2] = (n >> 8) & 0xFF
        msg[3] = (n >> 16) & 0xFF
        msg[4] = n >> 24
        msg[5] = 0                 # slot
        msg[6] = seq
        msg[7:10] = params
        msg[10:] = data
        for _attempt in range(3):
            self._send(msg)
            while True:
                r = self._receive(timeout_ms)
                if r is None:
                    break                          # NAK: send again
                if r[6] != seq:
                    continue                       # answer to an earlier command
                if (r[7] >> 6) == 2:
                    continue                       # time extension: wait for the real answer
                return r
        raise ReaderError("the reader kept refusing the command")

    @staticmethod
    def icc_status(r):
        return r[7] & 0x03

    @staticmethod
    def failed(r):
        return (r[7] >> 6) == 1

    # -- reader / card operations ----------------------------------------------------------
    def probe(self):
        """libccid's "is a SEC1210 connected" check: escape command 0x06 (answer unknown but present)."""
        r = self.command(ESCAPE, b"\x06", timeout_ms=2000)
        return bytes(r[10:])

    def slot_status(self, timeout_ms=1000):
        return self.icc_status(self.command(GET_SLOT_STATUS, timeout_ms=timeout_ms))

    def power_on(self):
        """Power the card; returns its ATR. Like libccid CmdPowerOn for a reader without automatic
        voltage selection (the SEC1210 answers bPowerSelect 0 with error FB): 5 V, then 1.8 V, 3 V."""
        err = 0
        for voltage in (1, 3, 2):
            r = self.command(ICC_POWER_ON, params=bytes((voltage, 0, 0)), timeout_ms=10000)
            if self.icc_status(r) == ICC_ABSENT:
                raise NoCardError("no card in the reader")
            if not self.failed(r) and r[0] == 0x80:
                return bytes(r[10:])
            err = r[8]
        raise ReaderError("card power-on failed (error %02x)" % err)

    def power_off(self):
        try:
            self.command(ICC_POWER_OFF)
        except ReaderError:
            pass

    def set_parameters(self, protocol, data):
        r = self.command(SET_PARAMETERS, bytes(data), params=bytes((protocol, 0, 0)))
        if self.failed(r):
            raise ReaderError("SetParameters refused (error %02x)" % r[8])
        return bytes(r[10:])

    def xfr_block(self, data, bwi=0, timeout_ms=20000):
        r = self.command(XFR_BLOCK, bytes(data), params=bytes((bwi, 0, 0)), timeout_ms=timeout_ms)
        if self.icc_status(r) == ICC_ABSENT:
            raise NoCardError("the card was removed")
        if self.failed(r):
            raise ReaderError("card transfer failed (error %02x)" % r[8])
        return bytes(r[10:])

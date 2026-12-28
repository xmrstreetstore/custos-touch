# Card transmission protocol on top of a TPDU-level reader (the SEC1210 passes raw T=1 blocks /
# T=0 TPDUs): ATR parsing, T=1 block protocol (ISO 7816-3 section 11) and T=0 APDU mapping.
from sk.sec1210 import ReaderError


class ATR:
    def __init__(self, atr):
        self.raw = bytes(atr)
        if len(atr) < 2:
            raise ReaderError("ATR too short")
        y = atr[1] >> 4
        i = 2
        level = 1
        self.ta, self.tb, self.tc, self.td = {}, {}, {}, {}
        self.protocols = []
        while True:
            if y & 1:
                self.ta[level] = atr[i]
                i += 1
            if y & 2:
                self.tb[level] = atr[i]
                i += 1
            if y & 4:
                self.tc[level] = atr[i]
                i += 1
            if y & 8:
                d = atr[i]
                i += 1
                self.td[level] = d
                if (d & 0x0F) not in self.protocols:
                    self.protocols.append(d & 0x0F)
                y = d >> 4
                level += 1
            else:
                break
        if not self.protocols:
            self.protocols = [0]

    def protocol(self):
        """The protocol the card uses without PPS: TA2 (specific mode) or the first one offered."""
        if 2 in self.ta:
            return self.ta[2] & 0x0F
        return self.protocols[0]

    def t1_byte(self, kind):
        """First TA/TB/TC (kind 'a'/'b'/'c') of a T=1 interface level (i >= 3), or None."""
        table = {"a": self.ta, "b": self.tb, "c": self.tc}[kind]
        for level in sorted(self.td):
            if (self.td[level] & 0x0F) == 1 and level + 1 >= 3 and (level + 1) in table:
                return table[level + 1]
        return None


class T1:
    """ISO 7816-3 T=1 with LRC: chaining both ways, WTX, simple retransmission."""

    def __init__(self, reader, atr):
        self.r = reader
        self.ns = 0              # our send sequence number
        self.nr = 0              # card's next expected I-block number
        self.ifsc = atr.t1_byte("a") or 32
        tc = atr.t1_byte("c")
        if tc and tc & 1:
            raise ReaderError("card wants CRC for T=1 (not supported)")
        tb = atr.t1_byte("b")
        # CCID T=1 parameters: bmFindexDindex, bmTCCKST1 (0x10 = T=1, LRC, direct), bGuardTimeT1,
        # bWaitingIntegerT1 (BWI/CWI), bClockStop, bIFSC, bNadValue. Default Fi/Di (no speed change).
        self.r.set_parameters(1, bytes((0x11, 0x10, atr.tc.get(1, 0), tb if tb is not None else 0x4D,
                                        0, self.ifsc, 0)))

    @staticmethod
    def _block(pcb, inf=b""):
        b = bytearray(3 + len(inf) + 1)
        b[1] = pcb
        b[2] = len(inf)
        b[3:3 + len(inf)] = inf
        lrc = 0
        for c in b[:-1]:
            lrc ^= c
        b[-1] = lrc
        return b

    def _xfer(self, blk):
        bwi = 0
        for _ in range(40):                      # card setup makes keys and may ask for time often
            r = self.r.xfr_block(blk, bwi)
            if len(r) < 4 or len(r) != r[2] + 4:
                raise ReaderError("bad T=1 block from the card")
            lrc = 0
            for c in r:
                lrc ^= c
            if lrc:
                raise ReaderError("bad T=1 checksum from the card")
            pcb = r[1]
            if pcb == 0xC3:                      # S(WTX request): the card needs more time
                bwi = r[3]
                blk = self._block(0xE3, r[3:4])
                continue
            return r
        raise ReaderError("card kept asking for more time")

    def set_ifsd(self, n=254):
        r = self._xfer(self._block(0xC1, bytes((n,))))
        if r[1] != 0xE1:
            raise ReaderError("card refused S(IFS)")

    def transceive(self, apdu):
        apdu = bytes(apdu)
        off = 0
        while True:
            chunk = apdu[off:off + self.ifsc]
            more = off + len(chunk) < len(apdu)
            blk = self._block((self.ns << 6) | (0x20 if more else 0), chunk)
            r = None
            for _try in range(3):
                r = self._xfer(blk)
                pcb = r[1]
                if pcb & 0xC0 == 0x80 and ((pcb >> 4) & 1) == self.ns and not more:
                    continue                     # R-block asking for this block again
                if more and pcb & 0xC0 == 0x80 and ((pcb >> 4) & 1) == self.ns:
                    continue
                break
            self.ns ^= 1
            if more:
                if r[1] & 0xC0 != 0x80:
                    raise ReaderError("card broke T=1 chaining")
                off += len(chunk)
                continue
            break
        out = bytearray()
        while True:
            pcb = r[1]
            if pcb & 0x80:
                raise ReaderError("unexpected T=1 block %02x" % pcb)
            out += r[3:3 + r[2]]
            self.nr ^= 1
            if not pcb & 0x20:
                return bytes(out)
            r = self._xfer(self._block(0x80 | (self.nr << 4)))


class T0:
    """T=0 over a TPDU reader: Le stripped from case 4, 61xx -> GET RESPONSE, 6Cxx -> resend."""

    def __init__(self, reader, atr):
        self.r = reader

    def transceive(self, apdu):
        apdu = bytes(apdu)
        if len(apdu) == 4:
            cmd = apdu + b"\x00"
        elif len(apdu) > 5 and len(apdu) == 6 + apdu[4]:
            cmd = apdu[:-1]
        else:
            cmd = apdu
        r = self.r.xfr_block(cmd)
        out = bytearray()
        while True:
            if len(r) < 2:
                raise ReaderError("short T=0 answer")
            sw1, sw2 = r[-2], r[-1]
            if sw1 == 0x6C:
                r = self.r.xfr_block(cmd[:4] + bytes((sw2,)))
                continue
            out += r[:-2]
            if sw1 == 0x61:
                r = self.r.xfr_block(bytes((0x00, 0xC0, 0x00, 0x00, sw2)))
                continue
            return bytes(out) + bytes((sw1, sw2))


def connect(reader):
    """Power the card and return (transport, ATR)."""
    atr = ATR(reader.power_on())
    if atr.protocol() == 1:
        t = T1(reader, atr)
        try:
            t.set_ifsd(254)
        except ReaderError:
            pass
        return t, atr
    return T0(reader, atr), atr

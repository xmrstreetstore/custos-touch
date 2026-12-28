# rp2350: DecodeQRStatus on its own, so screens can use it without importing the whole
# decode_qr module (and its urtypes/embit dependencies).


class DecodeQRStatus:
    """
        Used in DecodeQR to communicate status of adding qr frame/segment
    """
    PART_COMPLETE = 1
    PART_EXISTING = 2
    COMPLETE = 3
    FALSE = 4
    INVALID = 5

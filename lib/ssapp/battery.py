# Battery / USB state from the AXP2101 PMIC (I2C1, address 0x34, the touch panel's bus).
#   reg 0x00 bit 5: VBUS (USB) good, bit 3: battery present
#   reg 0x01 bits 6:5: 01 = charging, 10 = discharging
#   reg 0xA4: fuel gauge state of charge, 0-100 %
ADDR = 0x34


def read():
    """dict(present, percent, charging, usb), or None when there's no PMIC (host tests)."""
    try:
        from seedsigner.hardware.buttons import HardwareButtons
        i2c = HardwareButtons.get_instance().panel.i2c
        st0, st1 = i2c.readfrom_mem(ADDR, 0x00, 2)
        present = bool(st0 & 0x08)
        pct = min(100, i2c.readfrom_mem(ADDR, 0xA4, 1)[0]) if present else None
    except (AttributeError, OSError):
        return None
    return {"present": present, "percent": pct, "charging": ((st1 >> 5) & 3) == 1, "usb": bool(st0 & 0x20)}


def power_off():
    """Full power off: the AXP2101 switches off every supply (3V3 is its DCDC1), RAM included; only its RTC supply stays
    on (about 40 uA from the battery, datasheet). The PWR button or plugging in USB turns the board on again.
    Doesn't return when it works; returns False if the board is still running."""
    import time
    try:
        from seedsigner.hardware.buttons import HardwareButtons
        i2c = HardwareButtons.get_instance().panel.i2c
        # a low IRQ line can turn the chip on again: no interrupts (nothing uses them), clear the pending ones
        i2c.writeto_mem(ADDR, 0x40, b"\x00\x00\x00")
        i2c.writeto_mem(ADDR, 0x48, b"\xff\xff\xff")
        i2c.writeto_mem(ADDR, 0x10, bytes((i2c.readfrom_mem(ADDR, 0x10, 1)[0] | 0x01,)))   # soft PWROFF
        time.sleep(2)
    except (AttributeError, OSError):
        pass
    return False


def draw_icon(draw, right, cy, state, color="#FCFCFC", low_color="#FF1B0A"):
    """Battery icon (26x13 + nub) with its right edge at `right`, centred on `cy`.
    Fill = charge level; a lightning bolt when charging or running from USB alone."""
    w, h = 24, 13
    x0, y0 = right - w - 3, cy - h // 2
    draw.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=3, outline=color, width=2)
    draw.rectangle((x0 + w + 1, cy - 3, x0 + w + 3, cy + 3), fill=color)
    pct = state["percent"] if state and state["present"] else None
    if pct is not None:
        fw = max(1, (w - 5) * pct // 100)
        draw.rectangle((x0 + 3, y0 + 3, x0 + 3 + fw, y0 + h - 3), fill=low_color if pct < 15 else color)
    if state is None or pct is None or state["charging"]:
        # lightning bolt: light on an empty battery, dark over the charge fill
        bx = x0 + w // 2
        bolt = [(bx + 2, y0 + 1), (bx - 4, cy + 1), (bx, cy + 1), (bx - 2, y0 + h - 1), (bx + 4, cy - 1), (bx, cy - 1)]
        draw.polygon(bolt, fill=color if pct is None else "#000000")

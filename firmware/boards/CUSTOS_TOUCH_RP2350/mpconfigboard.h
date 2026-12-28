#define MICROPY_HW_BOARD_NAME "Waveshare RP2350-Touch-LCD-3.5"
#define PICO_FLASH_SIZE_BYTES (16 * 1024 * 1024)

#define MICROPY_HW_PSRAM_CS_PIN (0)
#define MICROPY_HW_ENABLE_PSRAM (0)

// Board debug UART (per Waveshare's pico-sdk board header)
#define MICROPY_HW_UART0_TX     (46)
#define MICROPY_HW_UART0_RX     (45)
#define MICROPY_HW_UART0_CTS    (-1)
#define MICROPY_HW_UART0_RTS    (-1)

// Replaced by firmware/cmodules/bitcoin_crypto (adds sha512, ripemd160, pbkdf2_hmac, hmac)
#define MICROPY_PY_HASHLIB (0)

// Double-precision floats: the UR fountain decoder (foundation-ur-py) picks
// fragments with 64-bit float maths and must match the reference encoder bit for bit.
#define MICROPY_FLOAT_IMPL (MICROPY_FLOAT_IMPL_DOUBLE)

// SeedSigner UI port: re match span()/groups() (used by lib/compat/re_compat.py)
#define MICROPY_PY_RE_MATCH_SPAN_START_END (1)
#define MICROPY_PY_RE_MATCH_GROUPS (1)

# Make-based build (MicroPython unix port, for host-side UI tests). Mirrors micropython.cmake.
BTC_MOD_DIR := $(USERMOD_DIR)
SRC_USERMOD_C += $(BTC_MOD_DIR)/modhashlib.c $(BTC_MOD_DIR)/modhmac.c
SRC_USERMOD_LIB_C += $(BTC_MOD_DIR)/crypto/sha2.c $(BTC_MOD_DIR)/crypto/ripemd160.c $(BTC_MOD_DIR)/crypto/hmac.c \
    $(BTC_MOD_DIR)/crypto/pbkdf2.c $(BTC_MOD_DIR)/crypto/memzero.c
CFLAGS_USERMOD += -I$(BTC_MOD_DIR) -Wno-array-parameter

# Make-based build (MicroPython unix port, for host-side UI tests). Mirrors micropython.cmake.
SECP_MOD_DIR := $(USERMOD_DIR)
SECP_DIR := $(abspath $(SECP_MOD_DIR)/../../../deps/secp256k1)
SRC_USERMOD_C += $(SECP_MOD_DIR)/modsecp256k1.c
SRC_USERMOD_LIB_C += $(SECP_DIR)/src/secp256k1.c $(SECP_DIR)/src/precomputed_ecmult.c $(SECP_DIR)/src/precomputed_ecmult_gen.c
CFLAGS_USERMOD += -I$(SECP_DIR)/include -DECMULT_WINDOW_SIZE=8 -DCOMB_BLOCKS=11 -DCOMB_TEETH=6 -DENABLE_MODULE_RECOVERY=1 \
    -DENABLE_MODULE_EXTRAKEYS=1 -DENABLE_MODULE_SCHNORRSIG=1 -DENABLE_MODULE_ECDH=1 -DUSE_EXTERNAL_DEFAULT_CALLBACKS=1 \
    -Wno-unused-function

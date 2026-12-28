# libsecp256k1 (Bitcoin Core) + MicroPython binding.
set(SECP256K1_DIR ${CMAKE_CURRENT_LIST_DIR}/../../../deps/secp256k1)

set(SECP256K1_LIB_SOURCES
    ${SECP256K1_DIR}/src/secp256k1.c
    ${SECP256K1_DIR}/src/precomputed_ecmult.c
    ${SECP256K1_DIR}/src/precomputed_ecmult_gen.c
)

add_library(usermod_secp256k1 INTERFACE)
target_sources(usermod_secp256k1 INTERFACE
    ${CMAKE_CURRENT_LIST_DIR}/modsecp256k1.c
    ${SECP256K1_LIB_SOURCES}
)
target_include_directories(usermod_secp256k1 INTERFACE ${SECP256K1_DIR}/include)

# Library build options (apply only to libsecp256k1's own sources):
#  - small precomputed tables to fit flash: ~8KB verify table, 22KB signing table
#  - error callbacks provided by modsecp256k1.c (raise Python exceptions)
set_source_files_properties(${SECP256K1_LIB_SOURCES} PROPERTIES
    COMPILE_DEFINITIONS "ECMULT_WINDOW_SIZE=8;COMB_BLOCKS=11;COMB_TEETH=6;ENABLE_MODULE_RECOVERY=1;ENABLE_MODULE_EXTRAKEYS=1;ENABLE_MODULE_SCHNORRSIG=1;ENABLE_MODULE_ECDH=1;USE_EXTERNAL_DEFAULT_CALLBACKS=1"
    COMPILE_OPTIONS "-Wno-unused-function;-Wno-error"
)

target_link_libraries(usermod INTERFACE usermod_secp256k1)

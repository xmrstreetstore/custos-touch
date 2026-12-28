add_library(usermod_bitcoin_crypto INTERFACE)

target_sources(usermod_bitcoin_crypto INTERFACE
    ${CMAKE_CURRENT_LIST_DIR}/modhashlib.c
    ${CMAKE_CURRENT_LIST_DIR}/modhmac.c
    ${CMAKE_CURRENT_LIST_DIR}/crypto/sha2.c
    ${CMAKE_CURRENT_LIST_DIR}/crypto/ripemd160.c
    ${CMAKE_CURRENT_LIST_DIR}/crypto/hmac.c
    ${CMAKE_CURRENT_LIST_DIR}/crypto/pbkdf2.c
    ${CMAKE_CURRENT_LIST_DIR}/crypto/memzero.c
)

target_include_directories(usermod_bitcoin_crypto INTERFACE
    ${CMAKE_CURRENT_LIST_DIR}
)

target_link_libraries(usermod INTERFACE usermod_bitcoin_crypto)

# trezor-crypto's sha2.c declares fixed-size array params in the header but []
# in the definitions; harmless, but GCC 13 flags it and the build uses -Werror.
set_source_files_properties(${CMAKE_CURRENT_LIST_DIR}/crypto/sha2.c
    PROPERTIES COMPILE_OPTIONS "-Wno-array-parameter")

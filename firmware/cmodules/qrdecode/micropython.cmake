# quirc QR decoder (ISC) + MicroPython binding.
set(QUIRC_DIR ${CMAKE_CURRENT_LIST_DIR}/../../../deps/quirc)

set(QUIRC_SOURCES
    ${QUIRC_DIR}/quirc.c
    ${QUIRC_DIR}/identify.c
    ${QUIRC_DIR}/decode.c
    ${QUIRC_DIR}/version_db.c
)

add_library(usermod_qrdecode INTERFACE)
target_sources(usermod_qrdecode INTERFACE ${CMAKE_CURRENT_LIST_DIR}/modqrdecode.c ${QUIRC_SOURCES})
target_include_directories(usermod_qrdecode INTERFACE ${QUIRC_DIR})

# quirc allocates from the MicroPython GC heap via quirc_mp_alloc.h
set_source_files_properties(${QUIRC_SOURCES} PROPERTIES
    COMPILE_OPTIONS "-O2;-include;${CMAKE_CURRENT_LIST_DIR}/quirc_mp_alloc.h;-Wno-error;-Wno-unused-function"
    # The RP2350 FPU is single precision; quirc defaults to (software) double
    COMPILE_DEFINITIONS "QUIRC_FLOAT_TYPE=float;QUIRC_USE_TGMATH"
)

# ZBar's QR code reader (LGPL-2.1, deps/zbar/SOURCE.txt for the local changes). Its config.h
# (zbar/ here) enables only QR and maps malloc & co. to the per-frame arena (zbar/zbar_arena.c).
set(ZBAR_DIR ${CMAKE_CURRENT_LIST_DIR}/../../../deps/zbar)
set(ZBAR_SOURCES
    ${ZBAR_DIR}/zbar/img_scanner.c
    ${ZBAR_DIR}/zbar/scanner.c
    ${ZBAR_DIR}/zbar/decoder.c
    ${ZBAR_DIR}/zbar/decoder/qr_finder.c
    ${ZBAR_DIR}/zbar/image.c
    ${ZBAR_DIR}/zbar/symbol.c
    ${ZBAR_DIR}/zbar/refcnt.c
    ${ZBAR_DIR}/zbar/error.c
    ${ZBAR_DIR}/zbar/config.c
    ${ZBAR_DIR}/zbar/qrcode/bch15_5.c
    ${ZBAR_DIR}/zbar/qrcode/binarize.c
    ${ZBAR_DIR}/zbar/qrcode/isaac.c
    ${ZBAR_DIR}/zbar/qrcode/qrdec.c
    ${ZBAR_DIR}/zbar/qrcode/qrdectxt.c
    ${ZBAR_DIR}/zbar/qrcode/rs.c
    ${ZBAR_DIR}/zbar/qrcode/util.c
)
target_sources(usermod_qrdecode INTERFACE ${ZBAR_SOURCES} ${CMAKE_CURRENT_LIST_DIR}/zbar/zbar_arena.c)
# zbar/ (config.h) and deps/zbar/zbar are global so MicroPython's qstr scan can preprocess ZBar too
target_include_directories(usermod_qrdecode INTERFACE ${CMAKE_CURRENT_LIST_DIR} ${CMAKE_CURRENT_LIST_DIR}/zbar ${ZBAR_DIR}/include ${ZBAR_DIR}/zbar)
set_source_files_properties(${ZBAR_SOURCES} PROPERTIES
    COMPILE_OPTIONS "-O2;-include;${CMAKE_CURRENT_LIST_DIR}/zbar/config.h;-I${CMAKE_CURRENT_LIST_DIR}/zbar;-I${ZBAR_DIR}/zbar;-Wno-error;-w"
    COMPILE_DEFINITIONS "NDEBUG"
)

target_link_libraries(usermod INTERFACE usermod_qrdecode)

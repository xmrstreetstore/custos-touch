# Entry point passed as USER_C_MODULES; pulls in each module.
include(${CMAKE_CURRENT_LIST_DIR}/bitcoin_crypto/micropython.cmake)
include(${CMAKE_CURRENT_LIST_DIR}/secp256k1/micropython.cmake)
include(${CMAKE_CURRENT_LIST_DIR}/qrdecode/micropython.cmake)
include(${CMAKE_CURRENT_LIST_DIR}/gfx/micropython.cmake)

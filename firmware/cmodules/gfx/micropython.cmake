add_library(usermod_gfx INTERFACE)
target_sources(usermod_gfx INTERFACE ${CMAKE_CURRENT_LIST_DIR}/modgfx.c)
target_link_libraries(usermod INTERFACE usermod_gfx)

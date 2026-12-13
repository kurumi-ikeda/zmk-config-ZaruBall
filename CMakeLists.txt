if(CONFIG_ZMK_ZARUBALL_HOST_LAYOUT)
  target_sources(app PRIVATE ${CMAKE_CURRENT_SOURCE_DIR}/src/host_layout.c)
endif()

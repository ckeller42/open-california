# ESP-only SD log glue (R_FW_SD_LOG): card power + mount + the SD task over cali_core's portable
# sdlog.c. With the board package (CONFIG_CALI_DISPLAY), and in the QEMU probe image without it: there
# no card, the flash log alone (R_FW_FLASH_LOG, test_qemu_flog.py). Never built by firmware/host.
set(srcs "")
if(CONFIG_CALI_DISPLAY OR CONFIG_CALI_QEMU_PROBE)
    set(srcs "sdcard_esp.c")
endif()
idf_component_register(SRCS ${srcs}
                       INCLUDE_DIRS "include"
                       PRIV_REQUIRES cali_core platform fatfs sdmmc esp_driver_sdspi freertos
                                    joltwallet__littlefs esp_partition)
if(srcs)
    include(${CMAKE_CURRENT_LIST_DIR}/../../cmake/cali_strict.cmake)
endif()

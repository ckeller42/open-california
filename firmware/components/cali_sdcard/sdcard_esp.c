/* sdcard_esp.c — microSD power, mount and the SD task behind cali_sdlog (R_FW_SD_LOG).
 * Contract: include/cali_sdcard_esp.h; the record format, rolling and seq recovery are cali_core's
 * sdlog.c (host-tested). Everything here runs on the SD task, except cali_sdcard_esp_start and put
 * (owner task).
 *
 * The card shares SPI3_HOST with the LCD (the board package's bus, set up by bsp_display_start —
 * never initialised again here), so card init, writes, fsync and unmount hold bsp_display_lock: no
 * LVGL flush runs between them. No BSP_ERROR_CHECK-wrapped helper (bsp_sdcard_mount and friends
 * abort on a missing card = a boot loop): esp_vfs_fat_sdspi_mount directly, format_if_mount_failed
 * false (a card that is not FAT is the owner's to format, never ours).
 *
 * Unmount (a write/fsync error, i.e. the card was pulled) logs "gpio: conflict found for GPIO[4]"
 * from IDF's own sdspi_host_remove_device: it re-configures its CS pin (GPIO4, still reserved as an
 * output by its own sdspi_host_init_device) as an input, which gpio_config flags. It is a warning
 * only (esp_driver_gpio "we just give a warning"), the same on the remount; nothing else owns GPIO4
 * on the CoreS3 (BSP_SD_SPI_CS).
 *
 * The flash log (R_FW_FLASH_LOG): LittleFS on the `log` partition at /flog, the store while no card
 * is usable (card first). Internal flash, not the SPI bus: no display lock for it. No partition (an
 * older table): flash state none, the card log as before. A failed mount formats once at boot.
 *
 * The QEMU tier (CONFIG_CALI_DISPLAY=n, CONFIG_CALI_QEMU_PROBE): no board package, so no card, no
 * display lock and no PSRAM. The card stays absent and the flash log is the store: the same SD task,
 * so test_qemu_flog.py runs this file's flash path on the real image. */
#include "cali_sdcard_esp.h"

#include <inttypes.h>

#if CONFIG_CALI_DISPLAY
#include "bsp/esp-bsp.h"
#else
#define bsp_display_lock(t) ((void)(t))
#define bsp_display_unlock() ((void)0)
#endif
#include "driver/sdspi_host.h"
#include "esp_heap_caps.h"
#include "esp_littlefs.h"
#include "esp_partition.h"
#include "esp_vfs_fat.h"
#include "freertos/FreeRTOS.h"
#include "freertos/idf_additions.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "sdmmc_cmd.h"

#include "cali_diag.h"
#include "cali_platform.h"
#include "cali_sdlog.h"

#define MOUNT_POINT "/sdcard"
#define LOG_DIR MOUNT_POINT "/log"
#define FLOG_MOUNT "/flog"
#define FLOG_DIR FLOG_MOUNT "/log"
#define FLOG_LABEL "log"
#define QUEUE_LEN 64                    /* ~16 KB of PSRAM: minutes of notifies, a whole snapshot burst */
#define RETRY_MS (5u * 60u * 1000u)     /* no card-detect pin: try again every 5 min */
#define SYNC_MS 10000u                  /* fflush + fsync: a power cut loses <= 10 s */
#define FULL_PCT 90                     /* above: delete the oldest segment */
#define BATCH 32                        /* records per display-lock hold */
#define TASK_STACK 8192
#if CONFIG_SPIRAM
#define PAGE_BYTES (400u * 1024u)       /* /api/log: 2000 records of <= ~190 B, in PSRAM */
#define BUF_CAPS MALLOC_CAP_SPIRAM
#else
#define PAGE_BYTES (16u * 1024u)        /* the QEMU image: no PSRAM, a short page in internal RAM */
#define BUF_CAPS MALLOC_CAP_INTERNAL
#endif
#define WAIT_MS 200                     /* queue wait: how soon a requested /api/log page is read */

static QueueHandle_t s_q;
static sdmmc_card_t *s_card;
static int s_powered;
static int s_last_state = -1;   /* log each state change once, not every 5-min retry */
static uint64_t s_next_try;     /* the next mount attempt while unmounted */
static uint64_t s_last_fail;    /* uptime of the last write/fsync failure (0 = none) */
static enum { STORE_NONE, STORE_SD, STORE_FLASH } s_store;   /* the store cali_sdlog has open */
static const esp_partition_t *s_flog_part;   /* the `log` partition (NULL: an older table) */
static int s_flog_mounted;
static int s_flog_last = -1;    /* like s_last_state, for the flog: lines */

static int put(const cali_sdlog_rec_t *r) { return xQueueSend(s_q, r, 0) == pdTRUE ? 0 : -1; }

static void set_state(int st) {
    uint64_t total = 0, freeb = 0;
    if (st == CALI_SD_OK && esp_vfs_fat_info(MOUNT_POINT, &total, &freeb) != ESP_OK) st = CALI_SD_ERROR;
    cali_sdlog_card(st, (uint32_t)(total >> 20), (uint32_t)(freeb >> 20));
    if (st != s_last_state) {
        static const char *const NAME[] = {"absent", "error", "ok"};
        cali_log("sd: %s (%" PRIu32 " of %" PRIu32 " MB free)", NAME[st], (uint32_t)(freeb >> 20),
                 (uint32_t)(total >> 20));
        s_last_state = st;
    }
}

static esp_err_t flog_info(uint64_t *total, uint64_t *freeb) {
    size_t t = 0, used = 0;
    esp_err_t e = esp_littlefs_info(FLOG_LABEL, &t, &used);
    *total = t;
    *freeb = t - used;
    return e;
}

/* Above FULL_PCT used: drop the oldest segments of the open store (never the open one). Card: display
 * lock held. */
static void prune(void) {
    uint64_t total = 0, freeb = 0;
    while ((s_store == STORE_FLASH ? flog_info(&total, &freeb) : esp_vfs_fat_info(MOUNT_POINT, &total, &freeb)) ==
               ESP_OK &&
           total && (total - freeb) * 100 > total * FULL_PCT && cali_sdlog_delete_oldest() == 0) {
    }
}

/* device.flog from the mount and the open store; one log line per state change. */
static void flog_report(void) {
    uint64_t total = 0, freeb = 0;
    int st = !s_flog_part ? CALI_FLOG_NONE
             : !s_flog_mounted ? CALI_FLOG_ERROR
             : s_store == STORE_FLASH ? CALI_FLOG_OK : CALI_FLOG_IDLE;
    if (st >= CALI_FLOG_IDLE) (void)flog_info(&total, &freeb);
    cali_sdlog_flash(st, (uint32_t)(total >> 10), (uint32_t)(freeb >> 10));
    if (st != s_flog_last) {
        static const char *const NAME[] = {"none", "error", "idle", "ok"};
        cali_log("flog: %s (%" PRIu32 " of %" PRIu32 " KB free)", NAME[st], (uint32_t)(freeb >> 10),
                 (uint32_t)(total >> 10));
        s_flog_last = st;
    }
}

/* Mount LittleFS on the `log` partition. Only at boot: no partition = none for good, and a failed
 * mount formats the partition once. A retry (after an error) never formats. */
static void flog_mount(int boot) {
    if (boot) {
        s_flog_part = esp_partition_find_first(ESP_PARTITION_TYPE_DATA, ESP_PARTITION_SUBTYPE_DATA_LITTLEFS, FLOG_LABEL);
        if (!s_flog_part) {
            cali_log("flog: none (no log partition)");
            s_flog_last = CALI_FLOG_NONE;
            cali_sdlog_flash(CALI_FLOG_NONE, 0, 0);
            return;
        }
    }
    const esp_vfs_littlefs_conf_t c = {.base_path = FLOG_MOUNT, .partition_label = FLOG_LABEL,
                                       .format_if_mount_failed = false, .dont_mount = false};
    esp_err_t e = esp_vfs_littlefs_register(&c);
    if (e == ESP_FAIL && boot) {   /* ESP_FAIL: lfs_mount itself failed; no memory etc. never formats */
        cali_log("flog: mount: %s, formatting", esp_err_to_name(e));
        e = esp_littlefs_format(FLOG_LABEL);
        if (e == ESP_OK) e = esp_vfs_littlefs_register(&c);
    }
    if (e != ESP_OK && boot) cali_log("flog: mount: %s", esp_err_to_name(e));   /* a retry stays quiet */
    s_flog_mounted = e == ESP_OK;
}

static void unmount(void) {
    if (s_store == STORE_SD) {
        cali_sdlog_close();
        s_store = STORE_NONE;
    }
    if (s_card) (void)esp_vfs_fat_sdcard_unmount(MOUNT_POINT, s_card);   /* the GPIO[4] warning: above */
    s_card = NULL;
}

/* Mount only; select_store opens the log. Display lock held. */
static void mount(void) {
#if !CONFIG_CALI_DISPLAY
    (void)s_powered;
    set_state(CALI_SD_ABSENT);   /* the QEMU tier: no board, no card */
#else
    esp_err_t e;
    if (!s_powered) {   /* AW9523 P0.4 + AXP2101 ALDO4 3.3 V; idempotent, so once is enough */
        e = bsp_feature_enable(BSP_FEATURE_SD, true);
        if (e != ESP_OK) cali_log("sd: power: %s", esp_err_to_name(e));
        s_powered = 1;
    }
    sdmmc_host_t host = SDSPI_HOST_DEFAULT();
    host.slot = BSP_SDSPI_HOST;
    sdspi_device_config_t slot = SDSPI_DEVICE_CONFIG_DEFAULT();
    slot.gpio_cs = BSP_SD_SPI_CS;
    slot.host_id = BSP_SDSPI_HOST;
    const esp_vfs_fat_sdmmc_mount_config_t mc = {
        .format_if_mount_failed = false, .max_files = 2, .allocation_unit_size = 16 * 1024};
    e = esp_vfs_fat_sdspi_mount(MOUNT_POINT, &host, &slot, &mc, &s_card);
    if (e != ESP_OK) {
        s_card = NULL;
        /* ESP_FAIL: a card answered but holds no usable FAT; anything else: no card (timeouts) */
        if (s_last_state != (e == ESP_FAIL ? CALI_SD_ERROR : CALI_SD_ABSENT)) cali_log("sd: mount: %s", esp_err_to_name(e));
        set_state(e == ESP_FAIL ? CALI_SD_ERROR : CALI_SD_ABSENT);
    }
#endif
}

/* The card's log is to be the open store: open it (seq floor: cali_sdlog_open), prune, room check. */
static void card_open(void) {
    bsp_display_lock(0);
    if (cali_sdlog_open(LOG_DIR) != 0) {
        unmount();
        set_state(CALI_SD_ERROR);
        bsp_display_unlock();
        return;
    }
    s_store = STORE_SD;
    prune();
    uint64_t total = 0, freeb = 0;   /* still full after pruning (not our files): no room to log */
    if (esp_vfs_fat_info(MOUNT_POINT, &total, &freeb) == ESP_OK && freeb < (uint64_t)CALI_SDLOG_SEGMENT_BYTES) {
        cali_log("sd: card full (not by the log), not logging");
        unmount();
        set_state(CALI_SD_ERROR);
    } else {
        set_state(CALI_SD_OK);
    }
    bsp_display_unlock();
}

/* Card first: the card when mounted, else the flash log, else nothing. cali_sdlog_open() only when the
 * store changes (a card retry while the flash log is open leaves it open). Not with the display lock
 * held: the flash part runs without it. */
static void select_store(void) {
    if (s_card && s_store != STORE_SD) {
        if (s_store == STORE_FLASH) cali_sdlog_close();
        s_store = STORE_NONE;
        card_open();   /* fails: unmounted, falls through to the flash log */
    }
    if (!s_card && s_flog_mounted && s_store != STORE_FLASH) {
        if (cali_sdlog_open(FLOG_DIR) == 0) {
            s_store = STORE_FLASH;
            prune();
        } else {
            if (s_flog_last != CALI_FLOG_ERROR) cali_log("flog: open failed");   /* once per fault, not every retry */
            (void)esp_vfs_littlefs_unregister(FLOG_LABEL);
            s_flog_mounted = 0;   /* retried with the card, every RETRY_MS */
        }
    }
    flog_report();
}

/* A write or fsync failed: the card was pulled or broke. Remount at once (that sets the state:
 * absent for a pulled card) — but a second failure within RETRY_MS (a card that mounts but cannot
 * be written) is an error and waits out RETRY_MS, never a remount storm under the display lock.
 * The caller then calls select_store (outside the lock): the remounted card, else the flash log.
 * The flash log: closed and unmounted, remounted (never formatted) on the retry cadence. */
static void io_failed(const char *what) {
    uint64_t now = cali_uptime_ms();
    if (s_store == STORE_FLASH) {   /* never a format here: close, remount on the retry cadence */
        if (s_flog_last != CALI_FLOG_ERROR) cali_log("flog: %s failed", what);   /* once per fault */
        cali_sdlog_close();
        s_store = STORE_NONE;
        (void)esp_vfs_littlefs_unregister(FLOG_LABEL);
        s_flog_mounted = 0;
        s_next_try = now + RETRY_MS;
        return;
    }
    int again = s_last_fail && now - s_last_fail < RETRY_MS;
    cali_log("sd: %s failed%s", what, again ? " again, retry in 5 min" : ", remounting");
    s_last_fail = now;
    s_next_try = now + RETRY_MS;
    unmount();
    if (again) set_state(CALI_SD_ERROR);
    else mount();
    cali_diag_evt("sd", "\"err\":\"%s\",\"again\":%s", what, again ? "true" : "false");   /* lands if remounted */
}

/* Card I/O holds the display lock (shared SPI bus); flash I/O never does. */
static void lock(int card) {
    if (card) bsp_display_lock(0);   /* 0 = wait: the card's I/O must not interleave an LCD flush */
}
static void unlock(int card) {
    if (card) bsp_display_unlock();
}

static void sd_task(void *arg) {
    (void)arg;
    uint64_t last_sync = 0;
    int dirty = 0;
    cali_sdlog_rec_t r;
    flog_mount(1);
    for (;;) {
        uint64_t now = cali_uptime_ms();
        int flog_retry = s_flog_part && !s_flog_mounted;
        if ((!s_card || flog_retry) && now >= s_next_try) {
            s_next_try = now + RETRY_MS;
            if (!s_card) {
                lock(1);
                mount();
                unlock(1);
            }
            if (flog_retry) flog_mount(0);
            select_store();
        }
        int card = s_store == STORE_SD;
        if (s_store != STORE_NONE && cali_sdlog_page_pending()) {   /* GET /api/log: a page the owner task asked for */
            /* ponytail: on the card the page read holds the display lock for up to ~1 s every 5 min */
            lock(card);
            cali_sdlog_page_serve();
            unlock(card);
        }
        int got = xQueueReceive(s_q, &r, pdMS_TO_TICKS(WAIT_MS)) == pdTRUE;
        if (got && s_store != STORE_NONE) {
            int failed = 0;
            lock(card);
            for (int n = 0; got && n < BATCH; n++) {
                int rc = cali_sdlog_write(&r);
                if (rc < 0) {
                    io_failed("write");
                    failed = 1;   /* the store is closed (a remounted card is not open yet) */
                    break;
                }
                if (rc == 1) {   /* a new segment: room check, fresh free space */
                    prune();
                    if (card) set_state(CALI_SD_OK);
                    else flog_report();
                }
                dirty = 1;
                got = n + 1 < BATCH && xQueueReceive(s_q, &r, 0) == pdTRUE;
            }
            unlock(card);
            if (failed) select_store();   /* the remounted card, or the flash log at once */
        }
        now = cali_uptime_ms();
        card = s_store == STORE_SD;
        if (dirty && s_store != STORE_NONE && now - last_sync >= SYNC_MS) {
            lock(card);
            int failed = cali_sdlog_sync() != 0;
            if (failed) io_failed("fsync");
            unlock(card);
            if (failed) select_store();
            last_sync = now;
            dirty = 0;
        }
    }
}

void cali_sdcard_esp_start(void) {
    /* BUF_CAPS (PSRAM; internal RAM in QEMU): 256 B records (a text record's body); only tasks touch it,
     * never with the cache off */
    s_q = xQueueCreateWithCaps(QUEUE_LEN, sizeof(cali_sdlog_rec_t), BUF_CAPS);
    if (!s_q || xTaskCreate(sd_task, "cali_sd", TASK_STACK, NULL, 3, NULL) != pdPASS) {
        cali_log("sd: no SD task (out of memory)");   /* cali_sdlog stays uninitialised: nothing queued */
        return;
    }
    cali_sdlog_init(put);
    char *page = heap_caps_malloc(PAGE_BYTES, BUF_CAPS);
    if (page) cali_sdlog_page_buffer(page, PAGE_BYTES);   /* none: /api/log answers 503 */
    else cali_log("sd: no memory for the /api/log page buffer (%u B)", (unsigned)PAGE_BYTES);
}

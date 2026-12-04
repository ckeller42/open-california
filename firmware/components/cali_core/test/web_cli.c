/* web_cli.c — line-protocol driver for tests/firmware/test_web_handlers.py ONLY; not part of the ESP
 * build. Links web.c + http_core.c + captive_dns.c (for cali_captive_is_probe) + json.c + snapshot.c
 * + ota.c + time.c + auto_camper.c + auto_camper_run.c (never ticked here) + pi_wake.c + ble_exp.c +
 * ble_exp_run.c + thermostat.c + thermostat_run.c + csrc/codec.c, and fakes everything else web.c reaches: a scripted cali_net socket, the session's
 * frames, the runner state, a transport (has_bond/identity), an in-memory kv store, the clock, the
 * log, cali_fw_version ("test"), the WiFi runtime (cali_wifi_run.h) and the control sequencer
 * (cali_ctl_submit).
 *
 * The session holds two frames: cooler (Installed=1, Level=3; "flip" toggles Level 3 <-> 4) and roof
 * (Position=1, Installed=1).
 *
 * stdin, one line each:
 *   req <text>       one connection sending <text> (escapes \r \n \0 \\) as one fragment; polls the
 *                    core every 10 ms until it closes the connection, then prints
 *                    "RESP <n>\n<the n response bytes>\n"
 *   rpc <json>       cali_hub_rpc(<json>) with a pump that advances the clock 10 ms and runs the ctldone countdown;
 *                    prints "RPC <res>" (the rest of the line, as is: no escapes)
 *   rpc0 <json>      the same with a NULL pump; prints the bare answer
 *   rpcs <json>      cali_hub_rpc_start, then per driver tick (clock +10 ms, the ctldone countdown) one
 *                    cali_hub_rpc_poll; prints "RPCS <ticks it stayed pending> <res>"
 *   rpcbegin <json>  cali_hub_rpc_start only (the request stays pending across later lines); prints
 *                    "RPCB <1 answered|0 pending>"; "rpcpoll" then re-asks it at the current clock, and after each pump
 *                    again, until it answers ("RPCS <pumps> <res>")
 *   sendmax <n>      tcp_send takes at most <n> bytes per poll (default unlimited)
 *   flip             toggle the cooler frame's Level 3 <-> 4
 *   flipping 0|1     1: flip after every poll while a response is being sent
 *   nofn             the session holds no frames
 *   wifi <state> [ssid|- ip|- rssi]   the fake WiFi runtime's SM state (unprovisioned, setup_ap,
 *                    connecting, online, retrying, setup_ap_retrying) + station ssid/ip/rssi
 *   joined 0|1       the SM state's joined_once
 *   ap <ssid> <rssi> <secure>   append one scan result; "apclear" empties the list
 *   lastfail none|<reason>   what cali_wifi_run_last_fail() answers (NULL for none)
 *   reverted 0|1     what cali_wifi_run_reverted() answers
 *   pair <name>      the runner's state, by PAIR_STATE_NAMES name
 *   attempts <n>     the runner state's attempts; "pairerr <name>" its error (PAIR_ERR_NAMES)
 *   ctlbusy 0|1      what cali_ctl_busy() answers (a control command is pending)
 *   bond 0|1         has_bond() (identity() = C0:FF:EE:CA:11:F0 while 1)
 *   active 0|1       cali_session_active()
 *   linkup 0|1       cali_session_link_up() (defaults to 0: set both when a test wants "up")
 *   ready 0|1        cali_session_ready() (commands accepted; default 0)
 *   rest 0|1         cali_session_rest() (power-save rest; default 0)
 *   restnext <ms>    cali_session_rest_next_ms() (default -1 = none; "restnext -1" for none again)
 *   redial 0|1       cali_session_redial() (a planned redial for a viewer; default 0)
 *   viewerends 0|1   1: cali_session_viewer() ends the rest (as the session does for a viewer with input)
 *                    cali_session_input(now) prints "INPUT <now>" (POST /api/ble active, GET /)
 *   waterheld 0|1    cali_session_water_held() (fn.water is the held last-plausible frame)
 *   watergood <ms>   cali_session_water_good_ms() (baseline adopted at; 0 = not this boot)
 *   stamp <ms>       cali_session_last_update_ms()
 *   now <ms>         cali_uptime_ms()
 *   kv <key>         print "KV <value>" or "KV <missing>"; "kvx <key>" the same in hex ("KVX <hex>")
 *   kvfail 0|1       cali_kv_set fails
 *   kvfailafter <n>  the next <n> cali_kv_set calls succeed, every later one fails (-1: off)
 *   kvhex <key> <hex>   store <hex> bytes under <key> (e.g. a stale auto-camper debt)
 *   acinit           cali_ac_init (the toggle + debt from the kv store, as at boot)
 *   thinit           cali_thermo_run_init (the thermostat switch + settings from the kv store, as at boot)
 *   thtick           cali_thermo_run_tick(the clock): one step when due (no 1702 frame here, so no heater)
 *   pwinit           cali_pw_init (the Pi-wake toggle from the kv store, as at boot)
 *   ign <-1|0|1>     cali_pw_step(<ignition>, the clock): the Pi wake's edge rule (R_FW_PI_WAKE)
 *   ntp <epoch_ms>   SNTP synced at this (fixed) wall clock: cali_time_ts answers it (R_FW_BLE_EXP)
 *   unitclock <hex>  cali_time_on_vehicle(<the 1004 frame>): the unit's clock, without SNTP
 *   loracmd          a held LoRa command (airheater power on) in the port's queue (lora_port_none.c)
 *   bxtick           cali_ble_exp_tick(the clock): one step of the BLE experiment
 *   bxinit           cali_ble_exp_init (the idle policy from the kv store, as at boot: R_FW_BLE_IDLE)
 *   pwtick           cali_pw_tick(the clock): ends a pulse that is due (the session is never ready here,
 *                    so its step sees the ignition unknown)
 *   energy <hex>     the session also holds this energy frame (the Pi halt's battery guard, R_FW_PI_HALT)
 *   battlow <sw> <w2> <lvl> <pct>   print "BATTLOW <cali_pw_batt_low(...)>"
 *   phhalt           cali_ph_halt("manual") -> "PHHALT <rc>"
 *   sdcard           the SD log's card "ok" + a queue that prints each queued text record as
 *                    "SDTEXT <its cali_sdlog_format line>" (seq 1, boot 0) (R_UX_TELEMETRY)
 *   ctl <rc> [reason…]   what cali_ctl_submit answers (default pending): pending refused elsewhere bad
 *                    none busy notready; the rest of the line is *reason (NULL when absent)
 *   ctldone <rc> <polls> [reason…]   rc = ok failed timeout refused: the done callback of the last
 *                    accepted command fires <polls> polls into the next request, with the reason
 *                    (NULL when absent)
 *   sdlog <dir> <cap>   the SD side: cali_sdlog_open(dir), card "ok", a <cap>-byte /api/log page buffer;
 *                    every poll of a request then also runs cali_sdlog_page_serve (the SD task)
 *   sensinit         cali_sensors_init() again (the sensor records as the kv store holds them now)
 *   sensadv <addr> <addr_type> <rssi> <name> <mfg hex>   a CALI_TEV_ADV into cali_sensors_on_adv at the
 *                    clock (sensors.c is real; cali_sensors_init runs at start, an empty kv store)
 *   otainit          cali_ota_init with fake ops (default: none, so /api/ota answers 503); their
 *                    wake prints "CALL ota_wake", the rest are never reached (ota.c runs on the OTA
 *                    task, tests/firmware/test_ota.py)
 *   otapending       cali_ota_verify_begin(1, …): the running image awaits its verdict (rollback allowed)
 *   otanoprev        the fake's can_rollback answers 0 (no previous slot)
 * The Pi wake line prints "CALL gpio9 low" / "CALL gpio9 released"; the halt line "CALL gpio8 …".
 * The runner's actions print "CALL pair_start", "CALL pair_passkey <6 digits>", "CALL pair_cancel",
 * "CALL pair_forget". Calls into the fake WiFi runtime print "CALL set_creds [<ssid>] [<psk>]", "CALL forget",
 * "CALL scan_auto"; cali_ctl_submit prints "CALL submit [<fn>] [<what>] [<value>]" (+ " t=<local_now>"
 * when one is given); cali_log prints
 * "LOG <text>". cali_web_init's result goes to stderr as "init=<rc>".
 */
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "cali_auto_camper.h"
#include "cali_control.h"
#include "cali_hub.h"
#include "cali_ota.h"
#include "cali_pi_wake.h"
#include "cali_ble_exp.h"
#include "cali_time.h"
#include "cali_lora.h"
#include "cali_lora_setup.h"
#include "cali_platform.h"
#include "cali_sdlog.h"
#include "cali_runner.h"
#include "cali_sensors.h"
#include "cali_session.h"
#include "cali_thermostat.h"
#include "cali_web.h"
#include "cali_wifi_run.h"
#include "codec_chars.h"
#include "pairing_consts.h"

#define LFD 3
#define CFD 7
#define LINE_MAX 8192
#define OUT_MAX (114688 + 4096)   /* a WEB_APP_GZ_MAX bundle + its response head */
#define N_OF(a) (sizeof (a) / sizeof *(a))

/* ---- the scripted socket ---- */
static char s_req[LINE_MAX];
static size_t s_req_len, s_req_off;
static int s_pending, s_open;
static long s_send_max = -1;
static size_t s_sent_poll;
static char s_out[OUT_MAX];
static size_t s_out_len;

static int f_listen(uint16_t port) { (void)port; return LFD; }
static int f_accept(int lfd) {
    if (lfd != LFD || !s_pending) return -1;
    s_pending = 0;
    s_open = 1;
    return CFD;
}
static int f_recv(int fd, void *buf, size_t n) {
    if (fd != CFD) return -2;
    if (s_req_off == s_req_len) return -1;
    size_t k = s_req_len - s_req_off;
    if (k > n) k = n;
    memcpy(buf, s_req + s_req_off, k);
    s_req_off += k;
    return (int)k;
}
static int f_send(int fd, const void *buf, size_t n) {
    if (fd != CFD) return -2;
    if (s_send_max >= 0 && s_sent_poll + n > (size_t)s_send_max) n = (size_t)s_send_max - s_sent_poll;
    if (n == 0) return -1;
    if (s_out_len + n > OUT_MAX) return -2;
    memcpy(s_out + s_out_len, buf, n);
    s_out_len += n;
    s_sent_poll += n;
    return (int)n;
}
static void f_close(int fd) { if (fd == CFD) s_open = 0; }

static const cali_net_t fake_net = {
    .tcp_listen = f_listen, .tcp_accept = f_accept, .tcp_recv = f_recv, .tcp_send = f_send,
    .tcp_close = f_close,
};

/* ---- the fake session ---- */
static uint8_t s_cooler[6] = {0x08, 0x03, 0, 0, 0, 0};   /* Installed=1 (bit 4), Level=3 (bits 12-15) */
static const uint8_t s_roof[5] = {0x12, 0, 0, 0, 0};     /* Position=1 (bits 0-3), Installed=1 (bit 6) */
static uint8_t s_energy[32];   /* an energy state frame: 22 bytes */
static size_t s_energy_len;
static int s_nofn, s_active, s_linkup, s_water_held;
static uint64_t s_stamp, s_now = 1000, s_water_good;

int cali_session_frame(size_t i, const uint8_t **frame, size_t *len) {
    if (s_nofn || i >= CODEC_NCHARS) return 0;
    if (strcmp(CODEC_CHARS[i].function, "cooler") == 0) {
        *frame = s_cooler;
        *len = sizeof s_cooler;
        return 1;
    }
    if (s_energy_len && strcmp(CODEC_CHARS[i].function, "energy") == 0) {
        *frame = s_energy;
        *len = s_energy_len;
        return 1;
    }
    if (strcmp(CODEC_CHARS[i].function, "roof") == 0) {
        *frame = s_roof;
        *len = sizeof s_roof;
        return 1;
    }
    return 0;
}
int cali_session_active(void) { return s_active; }
int cali_session_link_up(void) { return s_linkup; }
uint64_t cali_session_last_update_ms(void) { return s_stamp; }
static int s_ready, s_rest;
static int64_t s_rest_next = -1;
int cali_session_ready(void) { return s_ready; }
int cali_session_rest(void) { return s_rest; }
int cali_session_held(void) { return 0; }   /* ble_exp_run.c: the thermostat never holds here */
void cali_session_hold(int on) { (void)on; }   /* thermostat_run.c */
void cali_session_connect_now(void) {}          /* thermostat_run.c: an AUTO request */
uint64_t cali_session_frame_ms(size_t i) { (void)i; return 0; }   /* thermostat_run.c: no 1702 frame here */
int64_t cali_session_rest_next_ms(void) { return s_rest_next; }
static int s_redial, s_viewer_ends;
int cali_session_redial(void) { return s_redial; }
void cali_session_viewer(uint64_t now_ms) {
    (void)now_ms;
    if (s_viewer_ends) s_rest = 0;
}
void cali_session_input(uint64_t now_ms) { printf("INPUT %llu\n", (unsigned long long)now_ms); }
int cali_session_connect(void) {
    printf("CALL session_connect\n");
    return 0;
}
static unsigned s_rest_poll = 30;   /* the session's own default (CALI_SESSION_REST_POLL_DEFAULT_MIN) */
void cali_session_set_rest_poll(unsigned min) {
    printf("CALL session_set_rest_poll %u\n", min);
    s_rest_poll = min;
}
unsigned cali_session_rest_poll_min(void) { return s_rest_poll; }
int cali_session_frame_live(size_t i, const uint8_t **frame, size_t *len) { return cali_session_frame(i, frame, len); }
int cali_session_water_held(void) { return s_water_held; }
uint64_t cali_session_water_good_ms(void) { return s_water_good; }
int cali_session_light_cfg(int live, codec_kv_t out[CALI_LCFG_N]) { (void)live; (void)out; return 0; }

/* the BLE link modes (/api/ble, device.ble) */
static int s_ble_mode, s_probing;
void (*cali_runner_on_unit_adv)(uint64_t now_ms);   /* runner.c's hook (not linked); ble_exp_run.c sets it */
int cali_session_mode(void) { return s_ble_mode; }
int cali_session_probing(void) { return s_probing; }
const char *cali_session_mode_name(int m) {
    static const char *const N[] = {"hold", "quiet", "off"};
    return m >= 0 && m <= 2 ? N[m] : "?";
}
int cali_session_set_mode(int m, const char *why) {
    printf("CALL session_set_mode %s %s\n", cali_session_mode_name(m), why);
    s_ble_mode = m;
    return 0;
}
void cali_session_set_warm_ms(uint32_t ms) { printf("CALL session_set_warm_ms %u\n", (unsigned)ms); }
int cali_session_probe(void) {
    printf("CALL session_probe\n");
    if (s_probing) return -1;
    s_probing = 1;
    return 0;
}

/* ---- the fake runner + transport ---- */
static cali_pair_state_t s_pair;
const cali_pair_state_t *cali_runner_state(void) { return &s_pair; }
void cali_runner_start(void) { printf("CALL pair_start\n"); }
void cali_runner_passkey(uint32_t pk) { printf("CALL pair_passkey %06lu\n", (unsigned long)pk); }
void cali_runner_cancel(void) { printf("CALL pair_cancel\n"); }
void cali_runner_forget(void) { printf("CALL pair_forget\n"); }

static int s_bond;
static int f_has_bond(void) { return s_bond; }
static const char *f_identity(void) { return s_bond ? "C0:FF:EE:CA:11:F0" : NULL; }
static const cali_transport_t fake_t = {.has_bond = f_has_bond, .identity = f_identity};

/* ---- the fake platform ---- */
#define KV_N 64   /* a whole settings backup (24 keys) + the board's own keys */
static struct { char key[CALI_KV_KEY_MAX + 1]; char val[1024]; size_t len; int used; } s_kv[KV_N];   /* val: the sens_list blob */
static int s_kvfail, s_kvok_left = -1;

int cali_kv_set(const char *key, const void *buf, size_t len) {
    if (s_kvok_left == 0) return -1;
    if (s_kvok_left > 0) s_kvok_left--;
    if (s_kvfail || strlen(key) > CALI_KV_KEY_MAX || len > sizeof s_kv[0].val) return -1;
    size_t i, free_i = KV_N;
    for (i = 0; i < KV_N; i++) {
        if (s_kv[i].used && strcmp(s_kv[i].key, key) == 0) break;
        if (!s_kv[i].used && free_i == KV_N) free_i = i;
    }
    if (i == KV_N) i = free_i;
    if (i == KV_N) return -1;
    strcpy(s_kv[i].key, key);
    memcpy(s_kv[i].val, buf, len);
    s_kv[i].len = len;
    s_kv[i].used = 1;
    return 0;
}
int cali_kv_get(const char *key, void *buf, size_t *len) {
    for (size_t i = 0; i < KV_N; i++) {
        if (!s_kv[i].used || strcmp(s_kv[i].key, key) != 0) continue;
        if (s_kv[i].len > *len) return CALI_KV_CORRUPT;
        memcpy(buf, s_kv[i].val, s_kv[i].len);
        *len = s_kv[i].len;
        return CALI_KV_OK;
    }
    return CALI_KV_MISSING;
}
int cali_kv_erase(const char *key) {
    for (size_t i = 0; i < KV_N; i++)
        if (s_kv[i].used && strcmp(s_kv[i].key, key) == 0) s_kv[i].used = 0;
    return 0;
}
int cali_mac(uint8_t mac[6]) {   /* the host fake MAC 02:00:00:00:C0:FE */
    static const uint8_t M[6] = {0x02, 0, 0, 0, 0xC0, 0xFE};
    memcpy(mac, M, 6);
    return 0;
}
/* the bond store's shape for the settings backup: 3 sec slots of 40 bytes, 8 cccd slots of 8 ("devaddr <12 hex>"
 * sets the board's own address, default AA:BB:CC:DD:EE:FF; "devaddr none": unknown) */
static uint8_t s_dev[6] = {0xAA, 0xBB, 0xCC, 0xDD, 0xEE, 0xFF};
static int s_dev_known = 1;
/* the slot after `prefix` as ble_store_kv.c parses it: decimal digits, no leading zero, nothing after; else -1 */
static int bond_slot_of(const char *key, const char *prefix) {
    size_t pl = strlen(prefix);
    const char *p = key + pl;
    char *end;
    if (strncmp(key, prefix, pl) != 0 || *p < '0' || *p > '9' || (p[0] == '0' && p[1])) return -1;
    long n = strtol(p, &end, 10);
    return *end || n > 99 ? -1 : (int)n;
}
size_t cali_bond_rec_size(const char *key) {
    int n = bond_slot_of(key, "sec_our_") >= 0 ? bond_slot_of(key, "sec_our_") : bond_slot_of(key, "sec_peer_");
    if (n >= 0) return n < 3 ? 40 : 0;
    n = bond_slot_of(key, "cccd_");
    return n >= 0 && n < 8 ? 8 : 0;
}
int cali_ble_own_addr(uint8_t out[6]) {
    if (!s_dev_known) return -1;
    memcpy(out, s_dev, 6);
    return 0;
}
void cali_random(void *buf, size_t len) { memset(buf, 7, len); }   /* a fixed byte: the hotspot password is 14 of one letter */
uint64_t cali_uptime_ms(void) { return s_now; }
/* web.c's weak cali_restart, plus the clock it ran at ("RESTART <ms>") */
void cali_restart(void) {
    cali_log("web: restart (none on this build)");
    printf("RESTART %llu\n", (unsigned long long)s_now);
}
static int64_t s_epoch_ms;   /* "ntp": the SNTP wall clock (fixed) */
static int64_t fake_epoch(void) { return s_epoch_ms; }
const char *cali_fw_version(void) { return "test"; }
void cali_pi_wake_line(int low) { printf("CALL gpio9 %s\n", low ? "low" : "released"); }
void cali_pi_halt_line(int low) { printf("CALL gpio8 %s\n", low ? "low" : "released"); }
int cali_pm_dfs(int on, char *pm, size_t cap) {   /* no PM, as the host: device.display.dfs / pm null */
    (void)pm;
    (void)cap;
    if (on >= 0) printf("CALL pm_dfs %d\n", on);
    return CALI_PM_NONE;
}
void cali_log(const char *fmt, ...) {
    va_list ap;
    va_start(ap, fmt);
    printf("LOG ");
    vprintf(fmt, ap);
    printf("\n");
    va_end(ap);
}

/* ---- the SD log's queue (sdcard) ---- */
static int put_rec(const cali_sdlog_rec_t *r) {
    char line[CALI_SDLOG_LINE_MAX];
    int n = r->ev == CALI_SDLOG_TEXT ? cali_sdlog_format(line, sizeof line, 1, 0, r) : -1;
    if (n < 0) return 0;
    printf("SDTEXT %.*s\n", n > 0 ? n - 1 : 0, line);   /* without its '\n' */
    return 0;
}

/* ---- the fake WiFi runtime ---- */
static cali_wifi_state_t s_wifi;
static char s_ssid[NET_SSID_MAX + 1];
static int s_has_ssid, s_rssi;
static uint32_t s_ip;
static cali_net_ap_t s_aps[NET_SCAN_MAX];
static int s_naps;
static char s_lastfail[64];   /* as long as the line tokens: no truncation */
static int s_reverted;

const cali_wifi_state_t *cali_wifi_run_state(void) { return &s_wifi; }
const char *cali_wifi_run_ssid(void) { return s_has_ssid ? s_ssid : NULL; }
uint32_t cali_wifi_run_ip(void) { return s_ip; }
int cali_wifi_run_rssi(void) { return s_rssi; }
int cali_wifi_run_scan_list(const cali_net_ap_t **out) {
    *out = s_aps;
    return s_naps;
}
const char *cali_wifi_run_last_fail(void) { return s_lastfail[0] ? s_lastfail : NULL; }
int cali_wifi_run_reverted(void) { return s_reverted; }
void cali_wifi_run_set_creds(const char *ssid, const char *psk) { printf("CALL set_creds [%s] [%s]\n", ssid, psk); }
void cali_wifi_run_forget(void) { printf("CALL forget\n"); }
void cali_wifi_run_scan_auto(void) { printf("CALL scan_auto\n"); }

/* ---- the fake control sequencer ---- */
static int s_ctl_rc = CALI_CTL_PENDING, s_done_rc = CALI_CTL_OK, s_done_after;
static char s_ctl_reason[160], s_done_reason[160];
static cali_ctl_done_t s_ctl_done;
static int s_ctl_busy;
int cali_ctl_busy(void) { return s_ctl_busy; }

int cali_ctl_submit(const char *fn, const char *what, const char *value, int64_t local_now,
                    cali_ctl_done_t done, const char **reason, const char *src) {
    (void)src;
    if (local_now >= 0) printf("CALL submit [%s] [%s] [%s] t=%lld\n", fn, what, value, (long long)local_now);
    else printf("CALL submit [%s] [%s] [%s]\n", fn, what, value);
    *reason = s_ctl_reason[0] ? s_ctl_reason : NULL;
    if (s_ctl_rc == CALI_CTL_PENDING) s_ctl_done = done;
    return s_ctl_rc;
}

static int rc_named(const char *s) {
    static const struct { const char *name; int rc; } T[] = {
        {"pending", CALI_CTL_PENDING}, {"refused", CALI_CTL_REFUSED}, {"elsewhere", CALI_CTL_ELSEWHERE},
        {"bad", CALI_CTL_BAD_VALUE}, {"none", CALI_CTL_NONE}, {"busy", CALI_CTL_BUSY},
        {"notready", CALI_CTL_NOT_READY}, {"ok", CALI_CTL_OK}, {"failed", CALI_CTL_FAILED},
        {"timeout", CALI_CTL_TIMEOUT}, {"unconfirmed", CALI_CTL_UNCONFIRMED}};
    for (size_t i = 0; i < N_OF(T); i++)
        if (strcmp(T[i].name, s) == 0) return T[i].rc;
    return -1;
}

/* ---- OTA (ota.c is real; only the OTA task's I/O is faked) ---- */
static void ota_wake(void) { printf("CALL ota_wake\n"); }
static void ota_rollback(void) { printf("CALL ota_rollback\n"); }
static int s_ota_noprev;
static int ota_can_rollback(void) { return !s_ota_noprev; }
static const cali_ota_ops_t fake_ota = {.wake = ota_wake, .rollback = ota_rollback, .can_rollback = ota_can_rollback};

static const char *const WIFI_NAMES[] = {"unprovisioned", "setup_ap", "connecting", "online", "retrying",
                                         "setup_ap_retrying"};

static size_t unescape(const char *s, char *out, size_t cap) {
    size_t n = 0;
    for (; *s && *s != '\n' && n < cap; s++) {
        if (*s == '\\' && s[1]) {
            s++;
            out[n++] = *s == 'r' ? '\r' : *s == 'n' ? '\n' : *s == '0' ? '\0' : *s;
        } else {
            out[n++] = *s;
        }
    }
    return n;
}

static void flip(void) { s_cooler[1] = s_cooler[1] == 0x03 ? 0x04 : 0x03; }

static int s_flipping;

/* one poll's worth of the sequencer: the ctldone countdown */
static void ctl_tick(void) {
    if (s_done_after > 0 && --s_done_after == 0 && s_ctl_done) {
        cali_ctl_done_t d = s_ctl_done;
        s_ctl_done = NULL;
        d(s_done_rc, s_done_reason[0] ? s_done_reason : NULL);
    }
}

static int rpc_pump(void) {
    s_now += 10;
    ctl_tick();
    return 0;
}

static void request(const char *text) {
    s_req_len = unescape(text, s_req, sizeof s_req);
    s_req_off = 0;
    s_out_len = 0;
    s_pending = 1;
    for (int polls = 0; polls < 100000; polls++) {
        s_sent_poll = 0;
        s_now += 10;
        cali_web_poll(s_now);
        cali_sdlog_page_serve();   /* the SD task's side of /api/log (a no-op unless requested) */
        ctl_tick();
        if (!s_pending && !s_open) break;
        if (s_flipping) flip();
    }
    printf("RESP %lu\n", (unsigned long)s_out_len);
    fwrite(s_out, 1, s_out_len, stdout);
    printf("\n");
}

static uint32_t parse_ip(const char *s) {
    unsigned a, b, c, d;
    if (sscanf(s, "%u.%u.%u.%u", &a, &b, &c, &d) != 4) return 0;
    return (a << 24) | (b << 16) | (c << 8) | d;
}

int main(void) {
    static char line[LINE_MAX];
    setvbuf(stdout, NULL, _IOFBF, 1 << 16);
    fprintf(stderr, "init=%d\n", cali_web_init(&fake_net, &fake_t, NET_HTTP_PORT));
    cali_sensors_init();
    while (fgets(line, sizeof line, stdin)) {
        char w[64] = "", a1[64] = "", a2[64] = "", a3[64] = "", a4[64] = "";
        long v;
        unsigned long long ms;
        if (strncmp(line, "req ", 4) == 0) {
            request(line + 4);
            continue;
        }
        line[strcspn(line, "\n")] = 0;
        int n = sscanf(line, "%63s %63s %63s %63s %63s", w, a1, a2, a3, a4);
        if (n < 1) continue;
        v = strtol(a1, NULL, 10);
        if (strcmp(w, "rpc0") == 0) {   /* the same without a pump */
            static char res0[256];
            (void)cali_hub_rpc(line + 5, res0, sizeof res0, NULL);
            printf("%s\n", res0);
        }
        else if (strcmp(w, "rpcbegin") == 0 || strcmp(w, "rpcpoll") == 0) {
            static char res[OUT_MAX];
            static cali_hub_rpc_t r;
            int ticks = 0;
            if (w[3] == 'b') {
                printf("RPCB %d\n", cali_hub_rpc_start(&r, line + 9, res, sizeof res));
                continue;
            }
            while (!cali_hub_rpc_poll(&r, res, sizeof res)) {   /* the first re-ask at the current clock */
                rpc_pump();
                ticks++;
            }
            printf("RPCS %d %s\n", ticks, res);
        }
        else if (strcmp(w, "rpcs") == 0) {
            static char res[OUT_MAX];
            cali_hub_rpc_t r;
            int ticks = 0;
            for (int done = cali_hub_rpc_start(&r, line + 5, res, sizeof res); !done; ticks++) {
                rpc_pump();
                done = cali_hub_rpc_poll(&r, res, sizeof res);
            }
            printf("RPCS %d %s\n", ticks, res);
        }
        else if (strcmp(w, "rpc") == 0) {
            static char res[OUT_MAX];
            line[strcspn(line, "\n")] = 0;
            (void)cali_hub_rpc(line + 4, res, sizeof res, rpc_pump);
            printf("RPC %s\n", res);
        }
        else if (strcmp(w, "sendmax") == 0) s_send_max = v;
        else if (strcmp(w, "flip") == 0) flip();
        else if (strcmp(w, "flipping") == 0) s_flipping = (int)v;
        else if (strcmp(w, "nofn") == 0) s_nofn = 1;
        else if (strcmp(w, "otainit") == 0) cali_ota_init(&fake_ota);
        else if (strcmp(w, "otanoprev") == 0) s_ota_noprev = 1;
        else if (strcmp(w, "otapending") == 0) cali_ota_verify_begin(1, 0, 60000, 900000, 2400000, 300000);
        else if (strcmp(w, "sensinit") == 0) cali_sensors_init();   /* a reboot of the sensor list: reads the kv store */
        else if (strcmp(w, "sensadv") == 0) {
            char hex[128] = "";
            uint8_t mfg[62];
            size_t len = 0;
            cali_tevent_t e;
            memset(&e, 0, sizeof e);
            (void)sscanf(line, "%*s %*s %*s %*s %*s %127s", hex);   /* the 6th token: past a1..a4 */
            while (len < sizeof mfg && hex[2 * len] && sscanf(hex + 2 * len, "%2hhx", &mfg[len]) == 1) len++;
            e.ev = CALI_TEV_ADV;
            snprintf(e.addr, sizeof e.addr, "%.17s", a1);
            e.status = (int)strtol(a2, NULL, 10);
            e.rssi = (int8_t)strtol(a3, NULL, 10);
            snprintf(e.name, sizeof e.name, "%.23s", a4);
            e.data = mfg;
            e.len = len;
            cali_sensors_on_adv(&e, s_now);
        }
        else if (strcmp(w, "sdlog") == 0) {
            static char pagebuf[OUT_MAX], dir[256];
            unsigned long cap = 0;
            if (sscanf(line + 6, "%255s %lu", dir, &cap) != 2) cap = 0;
            printf("SDLOG %d\n", cali_sdlog_open(dir));
            cali_sdlog_card(CALI_SD_OK, 100, 50);
            cali_sdlog_page_buffer(pagebuf, cap < sizeof pagebuf ? (size_t)cap : sizeof pagebuf);
        }
        else if (strcmp(w, "joined") == 0) s_wifi.joined_once = (uint8_t)v;
        else if (strcmp(w, "bond") == 0) s_bond = (int)v;
        else if (strcmp(w, "active") == 0) s_active = (int)v;
        else if (strcmp(w, "linkup") == 0) s_linkup = (int)v;
        else if (strcmp(w, "ready") == 0) s_ready = (int)v;
        else if (strcmp(w, "rest") == 0) s_rest = (int)v;
        else if (strcmp(w, "restnext") == 0) s_rest_next = (int64_t)v;
        else if (strcmp(w, "redial") == 0) s_redial = (int)v;
        else if (strcmp(w, "viewerends") == 0) s_viewer_ends = (int)v;
        else if (strcmp(w, "waterheld") == 0) s_water_held = (int)v;
        else if (strcmp(w, "kvfail") == 0) s_kvfail = (int)v;
        else if (strcmp(w, "kvfailafter") == 0) s_kvok_left = (int)v;
        else if (strcmp(w, "ctlbusy") == 0) s_ctl_busy = (int)v;
        else if (strcmp(w, "acinit") == 0) cali_ac_init();
        else if (strcmp(w, "thinit") == 0) cali_thermo_run_init();
        else if (strcmp(w, "thtick") == 0) cali_thermo_run_tick(s_now);
        else if (strcmp(w, "pwinit") == 0) cali_pw_init();
        else if (strcmp(w, "ign") == 0) cali_pw_step((int)v, s_now);
        else if (strcmp(w, "pwtick") == 0) cali_pw_tick(s_now);
        else if (strcmp(w, "bxtick") == 0) cali_ble_exp_tick(s_now);
        else if (strcmp(w, "bxinit") == 0) cali_ble_exp_init();
        else if (strcmp(w, "ntp") == 0 && sscanf(a1, "%llu", &ms) == 1) {
            s_epoch_ms = (int64_t)ms;
            cali_time_source(fake_epoch);
            cali_time_synced();
        }
        else if (strcmp(w, "loracmd") == 0) cali_lora_port_cmd_post("airheater", "power", "on");
        else if (strcmp(w, "unitclock") == 0) {
            uint8_t f[16];
            size_t n = 0;
            for (const char *h = a1; h[0] && h[1] && n < sizeof f; h += 2) {
                char b[3] = {h[0], h[1], 0};
                f[n++] = (uint8_t)strtoul(b, NULL, 16);
            }
            cali_time_on_vehicle(f, n);
        }
        else if (strcmp(w, "phhalt") == 0) printf("PHHALT %d\n", cali_ph_halt("manual"));
        else if (strcmp(w, "battlow") == 0)
            printf("BATTLOW %d\n", cali_pw_batt_low(v, strtol(a2, NULL, 10), strtol(a3, NULL, 10), (int)strtol(a4, NULL, 10)));
        else if (strcmp(w, "energy") == 0) {
            s_energy_len = 0;
            while (s_energy_len < sizeof s_energy && a1[2 * s_energy_len] &&
                   sscanf(a1 + 2 * s_energy_len, "%2hhx", &s_energy[s_energy_len]) == 1)
                s_energy_len++;
        }
        else if (strcmp(w, "sdcard") == 0) {
            cali_sdlog_card(CALI_SD_OK, 100, 50);
            cali_sdlog_init(put_rec);
        }
        else if (strcmp(w, "kvhex") == 0) {
            static char hex[2049];   /* the 3rd token whole: a2 holds only 63 chars (sens_list is 657 bytes) */
            unsigned char b[1024];
            size_t k = 0;
            memset(hex, 0, sizeof hex);   /* an odd-length token must not decode the previous token's digits */
            (void)sscanf(line, "%*s %*s %2048s", hex);
            while (k < sizeof b && hex[2 * k] && sscanf(hex + 2 * k, "%2hhx", &b[k]) == 1) k++;
            (void)cali_kv_set(a1, b, k);
        }
        else if (strcmp(w, "kvbig") == 0) {   /* kvbig <key> <hex up to CALI_LORA_XFER_MAX bytes> */
            static char big[2 * CALI_LORA_XFER_MAX + 2];
            static unsigned char bb[CALI_LORA_XFER_MAX];
            size_t k = 0;
            if (sscanf(line, "%*s %*s %640s", big) == 1)
                while (k < sizeof bb && big[2 * k] && sscanf(big + 2 * k, "%2hhx", &bb[k]) == 1) k++;
            (void)cali_kv_set(a1, bb, k);
        }
        else if (strcmp(w, "loracon") == 0) {   /* console "lora <args>" */
            (void)cali_lora_console(strchr(line, ' ') ? strchr(line, ' ') + 1 : "");
        }
        else if (strcmp(w, "attempts") == 0) s_pair.attempts = (uint8_t)v;
        else if (strcmp(w, "pairerr") == 0) {
            size_t i;
            for (i = 0; i < N_OF(PAIR_ERR_NAMES) && !(PAIR_ERR_NAMES[i] && strcmp(PAIR_ERR_NAMES[i], a1) == 0); i++) {}
            if (i == N_OF(PAIR_ERR_NAMES)) { printf("UNKNOWN pairerr %s\n", a1); continue; }
            s_pair.error = (uint8_t)i;
        }
        else if (strcmp(w, "apclear") == 0) s_naps = 0;
        else if (strcmp(w, "reverted") == 0)
            s_reverted = atoi(a1);
        else if (strcmp(w, "lastfail") == 0)
            snprintf(s_lastfail, sizeof s_lastfail, "%s", strcmp(a1, "none") == 0 ? "" : a1);
        else if (strcmp(w, "stamp") == 0 && sscanf(a1, "%llu", &ms) == 1) s_stamp = ms;
        else if (strcmp(w, "now") == 0 && sscanf(a1, "%llu", &ms) == 1) s_now = ms;
        else if (strcmp(w, "watergood") == 0 && sscanf(a1, "%llu", &ms) == 1) s_water_good = ms;
        else if (strcmp(w, "ap") == 0 && s_naps < NET_SCAN_MAX) {
            snprintf(s_aps[s_naps].ssid, sizeof s_aps[s_naps].ssid, "%.*s", NET_SSID_MAX, a1);
            s_aps[s_naps].rssi = (int)strtol(a2, NULL, 10);
            s_aps[s_naps].secure = (int)strtol(a3, NULL, 10);
            s_naps++;
        } else if (strcmp(w, "wifi") == 0) {
            size_t i;
            for (i = 0; i < N_OF(WIFI_NAMES) && strcmp(WIFI_NAMES[i], a1) != 0; i++) {}
            if (i == N_OF(WIFI_NAMES)) { printf("UNKNOWN wifi %s\n", a1); continue; }
            s_wifi.st = (uint8_t)i;
            s_has_ssid = n >= 3 && strcmp(a2, "-") != 0;
            snprintf(s_ssid, sizeof s_ssid, "%.*s", NET_SSID_MAX, s_has_ssid ? a2 : "");
            s_ip = n >= 4 ? parse_ip(a3) : 0;
            s_rssi = n >= 5 ? (int)strtol(a4, NULL, 10) : 0;
        } else if (strcmp(w, "pair") == 0) {
            size_t i;
            for (i = 0; i < N_OF(PAIR_STATE_NAMES) && !(PAIR_STATE_NAMES[i] && strcmp(PAIR_STATE_NAMES[i], a1) == 0); i++) {}
            if (i == N_OF(PAIR_STATE_NAMES)) { printf("UNKNOWN pair %s\n", a1); continue; }
            s_pair.st = (uint8_t)i;
        } else if (strcmp(w, "ctl") == 0) {
            const char *rest = strchr(line + 4, ' ');
            if ((s_ctl_rc = rc_named(a1)) < 0) { printf("UNKNOWN ctl %s\n", a1); continue; }
            snprintf(s_ctl_reason, sizeof s_ctl_reason, "%s", rest ? rest + 1 : "");
        } else if (strcmp(w, "ctldone") == 0) {
            if ((s_done_rc = rc_named(a1)) < 0) { printf("UNKNOWN ctldone %s\n", a1); continue; }
            s_done_after = (int)strtol(a2, NULL, 10);
            {   /* ctldone <rc> <polls> [reason…]: the rest of the line after the polls */
                int off = 0;
                (void)sscanf(line, "%*s %*s %*s %n", &off);
                snprintf(s_done_reason, sizeof s_done_reason, "%s", off ? line + off : "");
            }
        } else if (strcmp(w, "devaddr") == 0) {
            s_dev_known = strcmp(a1, "none") != 0;
            for (int i = 0; s_dev_known && i < 6; i++) (void)sscanf(a1 + 2 * i, "%2hhx", &s_dev[i]);
        } else if (strcmp(w, "kvx") == 0) {   /* kvx <key>: "KVX <hex>" or "KVX <missing>" (binary values) */
            unsigned char buf[1024];
            size_t len = sizeof buf;
            if (cali_kv_get(a1, buf, &len) != CALI_KV_OK) { printf("KVX <missing>\n"); continue; }
            printf("KVX ");
            for (size_t i = 0; i < len; i++) printf("%02x", buf[i]);
            printf("\n");
        } else if (strcmp(w, "kv") == 0) {
            char buf[512];
            size_t len = sizeof buf;
            if (cali_kv_get(a1, buf, &len) == CALI_KV_OK) printf("KV %.*s\n", (int)len, buf);
            else printf("KV <missing>\n");
        } else {
            printf("UNKNOWN %s\n", w);
        }
    }
    fflush(stdout);
    return 0;
}

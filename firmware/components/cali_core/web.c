/* web.c — the firmware's HTTP endpoints, the web UI bundle and the /device recovery page (#154). Contract: include/cali_web.h.
 * Proven by tests/firmware/test_web_handlers.py (test/web_cli.c).
 */
#include "cali_web.h"

#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "cali_ap_identity.h"
#include "cali_auto_camper.h"
#include "cali_battery.h"
#include "cali_ble_exp.h"
#include "cali_captive.h"
#include "cali_control.h"
#include "cali_display_model.h"
#include "cali_json.h"
#include "cali_ota.h"
#include "cali_pi_wake.h"
#include "cali_platform.h"
#include "cali_runner.h"
#include "cali_sdlog.h"
#include "cali_energy.h"
#include "cali_hub.h"
#include "cali_lora.h"
#include "cali_lora_setup.h"   /* cali_wipe */
#include "cali_sensors.h"
#include "cali_session.h"
#include "cali_time.h"
#include "cali_snapshot.h"
#include "cali_status.h"
#include "cali_thermostat.h"
#include "cali_wifi_run.h"
#include "cali_wifi_sm.h"
#include "pairing_consts.h"
#include "strings_gen.h"   /* WEB_INDEX_HTML: the /device recovery page (index_gen.html), generated */
#include "app_bundle_gen.h"   /* WEB_APP_HTML_GZ: the calictl web UI bundle (satellite UI), generated */
#include "pwa_assets_gen.h"   /* PWA_ASSETS: the manifest + icons the bundle links (home screen), generated */

/* The JSON response buffer; a test build may shrink it (-DCALI_WEB_JSON_MAX=64) to force overflow. */
#ifndef CALI_WEB_JSON_MAX
#define CALI_WEB_JSON_MAX NET_JSON_MAX
#endif

#define N_OF(a) (sizeof (a) / sizeof *(a))
#define JSON_TYPE "application/json"
#define PROBE_TARGET "http://" NET_AP_ADDR "/"

static const cali_transport_t *s_t;
/* Response bodies: the core is single-connection and never calls the handler again before it closed
 * the connection, so one static buffer per kind outlives every response that points into it. */
static char s_json[CALI_WEB_JSON_MAX];

static const char OK_BODY[] = "{\"ok\":true}";
static const char ERR_JSON[] = "{\"ok\":false,\"error\":\"json\"}";
static const char ERR_SSID[] = "{\"ok\":false,\"error\":\"ssid\"}";
static const char ERR_PSK[] = "{\"ok\":false,\"error\":\"psk\"}";
static const char ERR_STORE[] = "{\"ok\":false,\"error\":\"store\"}";
static const char ERR_PM[] = "{\"ok\":false,\"error\":\"pm\"}";   /* #346 knob: DFS did not apply */
static const char ERR_METHOD[] = "{\"ok\":false,\"error\":\"method\"}";
static const char ERR_BAD_JSON[] = "{\"ok\":false,\"error\":\"bad_json\"}";
static const char ERR_MISSING[] = "{\"ok\":false,\"error\":\"missing_function_or_what\"}";
static const char ERR_CONFIRM[] = "{\"ok\":false,\"error\":\"confirm_required\"}";
static const char ERR_SETUP_MODE[] = "{\"ok\":false,\"error\":\"setup_mode\"}";
static const char ERR_BAD_VALUE[] = "{\"ok\":false,\"error\":\"bad_value\"}";
static const char ERR_BAD_ACTION[] = "{\"ok\":false,\"error\":\"bad_action\"}";
static const char ERR_STALE_REV[] = "{\"ok\":false,\"error\":\"stale_rev\"}";   /* /api/thermostat */
static const char ERR_UNKNOWN_SENSOR[] = "{\"ok\":false,\"error\":\"unknown_sensor\"}";
static const char ERR_BUSY[] = "{\"ok\":false,\"error\":\"busy\"}";
static const char ERR_NOT_PAIRED[] = "{\"ok\":false,\"error\":\"not_paired\"}";   /* /api/ble connect */
static const char ERR_NO_TIME[] = "{\"ok\":false,\"error\":\"no_time\"}";   /* /api/ble: no wall clock */
static const char ERR_OTA_UNAVAILABLE[] = "{\"ok\":false,\"error\":\"ota_unavailable\"}";
static const char ERR_OTA_CONFIRMED[] = "{\"ok\":false,\"error\":\"confirmed\"}";
static const char ERR_OTA_NO_PREVIOUS[] = "{\"ok\":false,\"error\":\"no_previous\"}";
static const char OK_ROLLBACK[] = "{\"ok\":true,\"rollback\":\"rebooting\"}";
static const char ERR_DISABLED[] = "{\"ok\":false,\"error\":\"disabled\"}";   /* /api/sensors, /api/lora, flag off */
static const char OVERFLOW_BODY[] = "response too large";
/* /api/pairing errors: calictl's own bodies (web.py), no "ok" member */
static const char ERR_P_BAD_JSON[] = "{\"error\":\"bad_json\"}";
static const char ERR_P_BAD_ACTION[] = "{\"error\":\"bad_action\"}";
static const char ERR_P_CONFIRM[] = "{\"error\":\"confirm_required\"}";
static const char ERR_P_BAD_PASSKEY[] = "{\"error\":\"bad_passkey\"}";
static const char ERR_P_BUSY[] = "{\"error\":\"busy\"}";
/* /api/ux errors: calictl's own bodies (web.py), no "ok" member */
static const char ERR_UX_BAD[] = "{\"error\":\"bad_ux\"}";
static const char ERR_UX_TOO_LARGE[] = "{\"error\":\"too_large\"}";

/* See cali_web.h / cali_wifi_run.h for the mapping and why a setup-flow join reports "off". */
static int wifi_mode(void) { return cali_wifi_mode(cali_wifi_run_state()); }

#define HTML_TYPE "text/html; charset=utf-8"
#define NO_CACHE "no-cache"   /* HTML + manifest: always revalidate (a 304 when unchanged), so an OTA shows at once */

/* "Send usage data" (R_UX_TELEMETRY): NVS ux_on, default on, read once */
static int s_ux = -1;
static int ux_on(void) {
    if (s_ux < 0) {
        uint8_t b = 1;
        size_t n = 1;
        s_ux = cali_kv_get(CALI_UX_ON_KEY, &b, &n) == CALI_KV_OK && n == 1 ? b != 0 : 1;
    }
    return s_ux;
}

/* R_FW_EXPERIMENTAL: one NVS byte gates everything in the sensor track; the stable paths never read it. */
static int s_exp = -1;
int cali_exp_sensors(void) {
    if (s_exp < 0) {
        uint8_t b = 0;
        size_t n = 1;
        s_exp = cali_kv_get(CALI_EXP_SENSORS_KEY, &b, &n) == CALI_KV_OK && n == 1 ? b != 0 : 0;
    }
    return s_exp;
}

int cali_exp_sensors_set(int on) {
    uint8_t b = (uint8_t)(on != 0);
    if (cali_kv_set(CALI_EXP_SENSORS_KEY, &b, 1) != 0) return -1;
    s_exp = b;
    cali_log("exp: sensors %s", b ? "on" : "off");
    return 0;
}

static void set_body(cali_http_resp_t *resp, int status, const char *type, const char *body, size_t len) {
    resp->status = status;
    resp->content_type = type;
    resp->body = body;
    resp->body_len = len;
}

/* A static asset baked into the image: 200 + body, the given Cache-Control, and a strong ETag — the
 * FNV-1a 64 of the exact bytes served, so it changes with them on any build (dirty ones included),
 * and a matching If-None-Match gets a body-less 304 from the core. Hashed per request (~65 KB at
 * most, ~1 ms on the ESP); the tag lives in a static buffer: one connection, valid until its close.
 * ponytail: rehashed per request, memoize per asset if it ever shows in a profile. */
static void set_static(cali_http_resp_t *resp, const char *type, const unsigned char *body, size_t len,
                       const char *cache_control) {
    static char etag[19];   /* "\"" + 16 hex + "\"" + NUL */
    unsigned long long h = 0xcbf29ce484222325ull;
    for (size_t i = 0; i < len; i++) h = (h ^ body[i]) * 0x100000001b3ull;
    snprintf(etag, sizeof etag, "\"%016llx\"", h);
    set_body(resp, 200, type, (const char *)body, len);
    resp->cache_control = cache_control;
    resp->etag = etag;
}

#define SET_CONST(resp, status, body) set_body((resp), (status), JSON_TYPE, (body), sizeof (body) - 1)

/* The "mode","ssid","ip","rssi" members shared by /api/state's device.wifi and /api/wifi. */
static void wifi_members(cali_json_t *j, const cali_status_t *st) {
    cali_json_key(j, "mode");
    cali_json_str(j, cali_wifi_mode_name(st->wifi_mode));
    cali_json_key(j, "ssid");
    if (st->ssid[0]) cali_json_str(j, st->ssid); else cali_json_null(j);
    cali_json_key(j, "ip");
    if (st->ip) {
        char a[16];
        cali_status_ip_str(st->ip, a);
        cali_json_str(j, a);
    } else {
        cali_json_null(j);
    }
    cali_json_key(j, "rssi");
    if (st->rssi) cali_json_int(j, st->rssi); else cali_json_null(j);
}

/* Closes j into s_json as the response, or answers 500 + logs on overflow. */
static void finish_json(cali_json_t *j, cali_http_resp_t *resp) {
    int n = cali_json_end(j);
    if (n < 0) {
        cali_log("http: overflow");
        set_body(resp, 500, "text/plain", OVERFLOW_BODY, sizeof OVERFLOW_BODY - 1);
        return;
    }
    set_body(resp, 200, JSON_TYPE, s_json, (size_t)n);
    resp->cache_control = "no-store";   /* live state: never a cached copy, no validator */
}

/* The plain /api/state members that tick on their own (ages, countdowns, uptime, the jitter of the
 * WiFi RSSI and the CoreS3 battery), left out of its ETag (R_FW_STATE_ETAG) so an unchanged state answers 304; the page counts
 * them on from its own clock. Scalar values only. Same set as calictl/web.py STATE_TICKING
 * (tests/test_state_etag_parity.py). */
static const char *const STATE_TICKING[] = {"uptime_ms", "last_snap_age_ms", "rest_next_s", "halt_last_s",
                                            "halt_in_s", "last_s", "age_s", "water_held_age_ms",
                                            "remaining_ms", "rssi", "mv", "pct", "runtime_min"};

static int ticking(const char *key, size_t n) {
    for (size_t i = 0; i < sizeof STATE_TICKING / sizeof *STATE_TICKING; i++)
        if (strlen(STATE_TICKING[i]) == n && memcmp(STATE_TICKING[i], key, n) == 0) return 1;
    return 0;
}

/* A weak ETag W/"<16 hex>" of body (cali_json's compact output): FNV-1a 64 over every byte except a
 * ticking member's value (a "key": whose key is in STATE_TICKING drops the scalar up to its , or }). */
static void state_etag(const char *b, size_t n, char out[24]) {
    uint64_t h = 1469598103934665603ull;
    size_t i = 0, key = 0;
    int in_str = 0;
    while (i < n) {
        char c = b[i];
        if (in_str) {
            if (c == '\\') { h = (h ^ (uint8_t)c) * 1099511628211ull; c = b[++i]; }
            else if (c == '"') in_str = 0;
        } else if (c == '"') {
            in_str = 1;
            key = i + 1;
        } else if (c == ':' && i > key && b[i - 1] == '"' && ticking(b + key, i - 1 - key)) {
            h = (h ^ (uint8_t)c) * 1099511628211ull;
            while (++i < n && b[i] != ',' && b[i] != '}') {}
            continue;
        }
        h = (h ^ (uint8_t)c) * 1099511628211ull;
        i++;
    }
    snprintf(out, 24, "W/\"%016llx\"", (unsigned long long)h);
}

__attribute__((weak)) void cali_res_stats(cali_res_t *r) {
    r->heap_free_kb = r->heap_min_kb = r->psram_free_kb = r->cpu_pct = -1;
}

static void res_member(cali_json_t *j, const char *key, int v) {
    cali_json_key(j, key);
    if (v >= 0) cali_json_int(j, v); else cali_json_null(j);
}

static void res_json(cali_json_t *j) {
    cali_res_t r;
    cali_res_stats(&r);
    cali_json_obj_begin(j);
    res_member(j, "heap_free_kb", r.heap_free_kb);
    res_member(j, "heap_min_kb", r.heap_min_kb);
    res_member(j, "psram_free_kb", r.psram_free_kb);
    res_member(j, "cpu_pct", r.cpu_pct);
    cali_json_obj_end(j);
}

/* ---- the remote hub (cali_hub.h): device.hub and GET|POST /api/hub ---- */

static int hub_cfg(cali_hub_cfg_t *c) { return cali_hub_cfg_load(c) == 0; }

/* "configured","online","last_pub_s" (seconds since the last state publish, null = none yet),
 * "error" ("key": the data key cannot be stored, retried every 30 s; else null) */
static void hub_status_members(cali_json_t *j, int configured) {
    cali_hub_status_t st;
    cali_hub_status(&st);
    cali_json_key(j, "configured");
    cali_json_bool(j, configured);
    cali_json_key(j, "online");
    cali_json_bool(j, st.online);
    cali_json_key(j, "last_pub_s");
    if (st.last_pub_s) cali_json_int(j, (long long)(cali_uptime_ms() / 1000u - st.last_pub_s));
    else cali_json_null(j);
    cali_json_key(j, "error");
    if (st.key_error) cali_json_str(j, "key");
    else cali_json_null(j);
}

/* device.hub: the status, "reason" (why it is not connected, null: connected or not known; ruling R45) and
 * "app_url" (the remote app, the owner's own or the project's, also before a config: ruling R35) */
static void hub_status_json(cali_json_t *j) {
    static const char *const WHY[] = {NULL, "dns", "tls", "auth", "unreachable"};
    char app[CALI_HUB_APP_URL_MAX];
    cali_hub_cfg_t c;
    cali_hub_status_t st;
    cali_json_obj_begin(j);
    hub_status_members(j, hub_cfg(&c));
    cali_hub_status(&st);
    cali_json_key(j, "reason");
    if (st.reason > 0 && st.reason < (int)N_OF(WHY)) cali_json_str(j, WHY[st.reason]);
    else cali_json_null(j);
    cali_json_key(j, "app_url");
    (void)cali_hub_app_url(app);
    cali_json_str(j, app);
    cali_json_obj_end(j);
    cali_wipe(&c, sizeof c);
}

static void api_state(const cali_http_req_t *req, cali_http_resp_t *resp) {
    cali_json_t j;
    cali_status_t st;
    /* a viewer: the experiment holds (R_FW_BLE_EXP) and the redial stays (R_FW_BLE_VIEWER_KEEP); before the
     * status, so this same reply already reports a rest it ended. "?seen=1": the page's own poll after a
     * load, a return to the page or a user action = input too. "?hub=1": the hub's 30 s state publish
     * (hub_esp.c) is nobody looking: no mark, or the BLE link would never rest. */
    if (!strstr(req->query, "hub=1")) {
        cali_ble_exp_activity(cali_uptime_ms());
        if (strstr(req->query, "seen=1")) cali_session_input(cali_uptime_ms());
        else cali_session_viewer(cali_uptime_ms());
    }
    cali_status_get(&st, s_t, cali_uptime_ms());
    /* "?diag=1": also the diagnostics the page never shows (R_FW_STATE_DIAG); left out by default, so
     * the 2 s poll carries only what the page shows */
    int diag = strstr(req->query, "diag=1") != NULL;

    cali_json_begin(&j, s_json, sizeof s_json);
    if (strstr(req->query, "hub=1")) {
        /* the hub publish (rulings R25/R26): its wall clock, so the app can judge the sealed state's age, and the
         * last accepted LoRa command counter (one per data key), so a phone sends max(its own, this) + 1. SNTP time
         * only: the unit clock can be hours off, and the app keeps the newest hub_t it saw */
        int64_t now_ms;
        uint8_t ctr[2];
        size_t cl = sizeof ctr;
        cali_json_key(&j, "hub_t");
        if (cali_time_ts(&now_ms) == CALI_TSRC_NTP) cali_json_int(&j, (long long)now_ms);
        else cali_json_null(&j);
        cali_json_key(&j, "lora_ctr");
        if (cali_kv_get(CALI_LORA_CMD_CTR_KEY, ctr, &cl) == CALI_KV_OK && cl == sizeof ctr) cali_json_int(&j, ctr[0] << 8 | ctr[1]);
        else cali_json_null(&j);
    }
    if (diag) {
        cali_json_key(&j, "t");
        cali_json_int(&j, (long long)st.uptime_ms);
    }
    cali_json_key(&j, "fn");
    cali_json_obj_begin(&j);
    cali_snapshot_fn(&j);
    cali_json_obj_end(&j);
    cali_json_key(&j, "device");
    cali_json_obj_begin(&j);

    cali_json_key(&j, "pairing");
    cali_json_obj_begin(&j);
    cali_json_key(&j, "state");
    cali_json_str(&j, (size_t)st.pair_state < N_OF(PAIR_STATE_NAMES) && PAIR_STATE_NAMES[st.pair_state]
                          ? PAIR_STATE_NAMES[st.pair_state]
                          : "unknown");
    cali_json_key(&j, "address");
    if (st.address[0]) cali_json_str(&j, st.address); else cali_json_null(&j);
    cali_json_obj_end(&j);

    cali_json_key(&j, "link");
    cali_json_obj_begin(&j);
    cali_json_key(&j, "up");
    cali_json_bool(&j, st.link_up);
    cali_json_key(&j, "ready");
    cali_json_bool(&j, st.link_ready);
    cali_json_key(&j, "rest");   /* power-save rest: no reconnect until Connect / a command (R_FW_BLE_REST) */
    cali_json_bool(&j, st.link_rest);
    cali_json_key(&j, "redial");   /* a planned redial after the power-save hang-up (R_FW_BLE_VIEWER_KEEP) */
    cali_json_bool(&j, st.link_redial);
    cali_json_key(&j, "rest_next_s");
    if (st.rest_next_ms >= 0) cali_json_int(&j, (long long)((st.rest_next_ms + 999) / 1000)); else cali_json_null(&j);
    cali_json_key(&j, "last_snap_age_ms");
    if (st.snap_age_ms >= 0) cali_json_int(&j, (long long)st.snap_age_ms); else cali_json_null(&j);
    cali_json_obj_end(&j);

    cali_json_key(&j, "wifi");
    cali_json_obj_begin(&j);
    wifi_members(&j, &st);
    cali_json_key(&j, "ap_ssid");   /* the setup hotspot's name while it runs; never its password */
    if (st.ap_ssid[0]) cali_json_str(&j, st.ap_ssid); else cali_json_null(&j);
    cali_json_obj_end(&j);

    cali_json_key(&j, "setup");   /* a first-time setup begun on the hotspot and not done (CALI_SETUP_QR_KEY) */
    cali_json_obj_begin(&j);
    cali_json_key(&j, "pending");
    cali_json_bool(&j, st.setup_pending);
    cali_json_obj_end(&j);

    cali_json_key(&j, "control");   /* POST /api/command is accepted: station mode only (ruling B) */
    cali_json_obj_begin(&j);
    cali_json_key(&j, "writes");
    cali_json_bool(&j, st.wifi_mode == CALI_WIFI_MODE_STATION);
    cali_json_obj_end(&j);

    cali_json_key(&j, "uptime_ms");
    cali_json_int(&j, (long long)st.uptime_ms);
    cali_json_key(&j, "fw");
    cali_json_str(&j, st.fw);
    cali_json_key(&j, "ota");   /* POST /api/ota's progress (R_FW_OTA) */
    cali_ota_json(&j);
    cali_json_key(&j, "time");   /* the SD log's clock (R_FW_TIME) */
    cali_time_json(&j, diag);
    cali_json_key(&j, "sd");   /* the SD log (R_FW_SD_LOG) */
    cali_sdlog_json(&j, diag);
    cali_json_key(&j, "flog");   /* the flash log, no card (R_FW_FLASH_LOG) */
    cali_sdlog_flog_json(&j);
    if (diag) {
        cali_json_key(&j, "res");
        res_json(&j);
    }
    cali_json_key(&j, "battery");   /* the CoreS3's own battery (R_FW_BATTERY) */
    cali_battery_json(&j);
    cali_json_key(&j, "auto_camper");   /* restore camping after park (R_FW_AUTO_CAMPER) */
    cali_ac_json(&j);
    if (cali_thermo_has_ref()) {   /* the cabin thermostat, once a reference thermometer is selected (R_FW_THERMOSTAT_API) */
        cali_json_key(&j, "thermostat");
        cali_thermo_brief_json(&j);
    }
    cali_json_key(&j, "pi_wake");   /* wake the halted Pi over GPIO9 (R_FW_PI_WAKE) */
    cali_pw_json(&j);
    cali_json_key(&j, "ble");   /* the BLE link mode + the night experiment (R_FW_BLE_MODE, R_FW_BLE_EXP) */
    cali_ble_exp_json(&j, diag);
    cali_json_key(&j, "display");   /* screen state + settings (R_FW_DISPLAY_WAKE) */
    cali_display_json(&j, diag);
    cali_json_key(&j, "ux");   /* the web UI's usage beacons (R_UX_TELEMETRY) */
    cali_json_obj_begin(&j);
    cali_json_key(&j, "enabled");
    cali_json_bool(&j, ux_on());
    cali_json_obj_end(&j);
    cali_json_key(&j, "experimental");   /* the sensor track and LoRa switches (R_FW_EXPERIMENTAL, R_FW_LORA) */
    cali_json_obj_begin(&j);
    cali_json_key(&j, "sensors");
    cali_json_bool(&j, cali_exp_sensors());
    cali_json_key(&j, "lora");
    cali_json_bool(&j, cali_exp_lora());
    cali_json_obj_end(&j);
    cali_json_key(&j, "energy");   /* Wh since boot + the house load (R_FW_ENERGY_COUNTERS) */
    cali_energy_json(&j);
    cali_json_key(&j, "hub");   /* the remote hub's MQTT client (cali_hub.h) */
    hub_status_json(&j);
    if (cali_exp_lora()) {   /* the LoRa link (R_FW_LORA): absent while the switch is off */
        cali_json_key(&j, "lora");
        cali_lora_json(&j);
    }
    cali_json_key(&j, "water_held");   /* fn.water is the held last-plausible reading, not the parked latch */
    cali_json_bool(&j, cali_session_water_held());
    uint64_t wg = cali_session_water_good_ms();   /* adopted on this boot; NVS restore has no time */
    if (cali_session_water_held() && wg) {
        cali_json_key(&j, "water_held_age_ms");   /* age of the held measurement (UI: "measured 2 h ago") */
        cali_json_int(&j, (long long)(st.uptime_ms >= wg ? st.uptime_ms - wg : 0));
    }
    cali_json_obj_end(&j);
    if (cali_exp_sensors()) {   /* external sensors (R_FW_SENSORS): absent while the flag is off */
        cali_json_key(&j, "ext");
        cali_json_obj_begin(&j);
        cali_sensors_state_json(&j, st.uptime_ms);
        cali_json_obj_end(&j);
    }
    finish_json(&j, resp);
    static char etag[24];
    if (!diag && resp->status == 200) {   /* the core answers a matching If-None-Match 304 */
        state_etag(resp->body, resp->body_len, etag);
        resp->etag = etag;
    }
}

static void api_wifi_get(cali_http_resp_t *resp) {
    cali_json_t j;
    const cali_net_ap_t *aps = NULL;
    int n = cali_wifi_run_scan_list(&aps);
    cali_status_t st;

    cali_status_get(&st, s_t, cali_uptime_ms());
    cali_json_begin(&j, s_json, sizeof s_json);
    wifi_members(&j, &st);
    cali_json_key(&j, "last_error");
    if (st.last_fail[0]) cali_json_str(&j, st.last_fail); else cali_json_null(&j);
    cali_json_key(&j, "reverted");
    cali_json_bool(&j, cali_wifi_run_reverted() != 0);
    cali_json_key(&j, "scan");
    cali_json_arr_begin(&j);
    for (int i = 0; aps && i < n && i < NET_SCAN_MAX; i++) {
        cali_json_obj_begin(&j);
        cali_json_key(&j, "ssid");
        cali_json_str(&j, aps[i].ssid);
        cali_json_key(&j, "rssi");
        cali_json_int(&j, aps[i].rssi);
        cali_json_key(&j, "secure");
        cali_json_bool(&j, aps[i].secure != 0);
        cali_json_obj_end(&j);
    }
    cali_json_arr_end(&j);
    finish_json(&j, resp);
    /* the list above is the last SCAN_DONE; a fresh one for a later GET — at most one per
     * NET_SCAN_MIN_INTERVAL_MS (the page GETs twice on load, and each scan takes the radio off the
     * hotspot's/station's channel), held back while a BLE pairing flow is active (the coex gate,
     * ruling R15). Over the setup hotspot and online (G1: Change network… lists networks); never
     * while a join runs (CONNECTING/RETRYING: a scan would disturb it). */
    if (st.wifi_mode == CALI_WIFI_MODE_SETUP || st.wifi_state == WIFI_ONLINE) cali_wifi_run_scan_auto();
}

/* ---- the POST-body parser: one flat JSON object of known keys (parse_obj) ---- */

typedef struct {
    const char *p, *end;
} cursor_t;

static void skip_ws(cursor_t *c) {
    while (c->p < c->end && (*c->p == ' ' || *c->p == '\t' || *c->p == '\r' || *c->p == '\n')) c->p++;
}

static int expect(cursor_t *c, char ch) {
    skip_ws(c);
    if (c->p == c->end || *c->p != ch) return -1;
    c->p++;
    return 0;
}

/* A quoted string with only \" and \\ escapes and no byte < 0x20 (NUL included). Copies at most
 * cap - 1 decoded bytes into out (NUL-terminated); *len = the whole decoded length, which may exceed
 * cap - 1 (the caller rejects it by length, not as malformed). 0 ok, -1 malformed. */
static int parse_str(cursor_t *c, char *out, size_t cap, size_t *len) {
    size_t n = 0;
    if (expect(c, '"') != 0) return -1;
    for (;;) {
        if (c->p == c->end) return -1;
        unsigned char ch = (unsigned char)*c->p++;
        if (ch == '"') break;
        if (ch < 0x20) return -1;
        if (ch == '\\') {
            if (c->p == c->end || (*c->p != '"' && *c->p != '\\')) return -1;
            ch = (unsigned char)*c->p++;
        }
        if (n + 1 < cap) out[n] = (char)ch;
        n++;
    }
    out[n + 1 < cap ? n : cap - 1] = '\0';
    *len = n;
    return 0;
}

static int index_of(const char *s, const char *const *set, size_t n) {
    for (size_t i = 0; i < n; i++)
        if (strcmp(s, set[i]) == 0) return (int)i;
    return -1;
}

/* parses keys[i]'s value at c into ctx: 0 ok, nonzero malformed */
typedef int (*field_fn)(cursor_t *c, int i, void *ctx);

/* One object {"key":value,...} whose keys are all in keys[0..n) (n <= 30), each at most once; field
 * parses each value. The keys seen (bit i = keys[i]; {} = 0), or -1 not that shape. Every POST body
 * goes through here: each handler keeps only its values and its own rules on which keys it needs. */
static int parse_obj(cursor_t *c, const char *const *keys, size_t n, field_fn field, void *ctx) {
    int seen = 0;
    if (expect(c, '{') != 0) return -1;
    if (expect(c, '}') == 0) return 0;
    for (;;) {
        char key[24];   /* the longest key (night_confirm_ms) fits; a longer one is unknown */
        size_t klen;
        int i;
        if (parse_str(c, key, sizeof key, &klen) != 0 || klen >= sizeof key || expect(c, ':') != 0) return -1;
        if ((i = index_of(key, keys, n)) < 0 || (seen & 1 << i) || field(c, i, ctx) != 0) return -1;
        seen |= 1 << i;
        if (expect(c, ',') == 0) continue;
        return expect(c, '}') == 0 ? seen : -1;
    }
}

/* parse_obj over the whole body: nothing but whitespace may follow the object */
static int parse_body(const char *body, size_t body_len, const char *const *keys, size_t n, field_fn field,
                      void *ctx) {
    cursor_t c = {body, body + body_len};
    int seen = parse_obj(&c, keys, n, field, ctx);
    skip_ws(&c);
    return c.p == c.end ? seen : -1;
}

typedef struct {
    char *ssid, *psk;
    size_t *ssid_len, *psk_len;
} creds_t;

static int creds_field(cursor_t *c, int i, void *ctx) {
    creds_t *k = ctx;
    return i == 0 ? parse_str(c, k->ssid, NET_SSID_MAX + 1, k->ssid_len)
                  : parse_str(c, k->psk, NET_PSK_MAX + 1, k->psk_len);
}

/* 0 ok (ssid/psk filled, lengths set), -1 not exactly {"ssid":"…","psk":"…"} in either order. */
static int parse_creds(const char *body, size_t body_len, char *ssid, size_t *ssid_len, char *psk,
                       size_t *psk_len) {
    static const char *const KEYS[] = {"ssid", "psk"};
    creds_t k = {ssid, psk, ssid_len, psk_len};
    return parse_body(body, body_len, KEYS, N_OF(KEYS), creds_field, &k) == 3 ? 0 : -1;
}

static void api_wifi_post(const cali_http_req_t *req, cali_http_resp_t *resp) {
    int from_hotspot = wifi_mode() == CALI_WIFI_MODE_SETUP;
    static char ssid[NET_SSID_MAX + 1], psk[NET_PSK_MAX + 1];
    size_t ssid_len = 0, psk_len = 0;
    if (parse_creds(req->body, req->body_len, ssid, &ssid_len, psk, &psk_len) != 0) {
        SET_CONST(resp, 400, ERR_JSON);
    } else if (ssid_len < 1 || ssid_len > NET_SSID_MAX) {
        SET_CONST(resp, 400, ERR_SSID);
    } else if (psk_len < NET_PSK_MIN || psk_len > NET_PSK_MAX) {
        SET_CONST(resp, 400, ERR_PSK);
    } else if (cali_kv_set(CALI_WIFI_KEY_SSID, ssid, ssid_len) != 0 ||
               cali_kv_set(CALI_WIFI_KEY_PSK, psk, psk_len) != 0) {
        cali_log("http: storing wifi credentials failed");
        SET_CONST(resp, 500, ERR_STORE);
    } else {
        if (from_hotspot) {   /* the wizard follows only a setup begun on the hotspot (a failed mark is not fatal) */
            if (cali_setup_pending_set(1) != 0) cali_log("http: marking setup pending failed");
        }
        cali_wifi_run_set_creds(ssid, psk);
        SET_CONST(resp, 200, OK_BODY);
    }
    memset(psk, 0, sizeof psk);
}

/* ---- POST /api/command: {"function","what","value","confirm","local_now"} (any order, each at most once) ---- */

typedef struct {
    char fn[24], what[32], value[CALI_CTL_VALUE_MAX];
    int confirm;
    int has_local_now, local_now_bad;   /* given (not null); given but no clock (-> 400 bad_value) */
    long long local_now;
} cmd_t;

static int parse_bool(cursor_t *c, int *out) {
    skip_ws(c);
    if (c->end - c->p >= 4 && memcmp(c->p, "true", 4) == 0) { c->p += 4; *out = 1; return 0; }
    if (c->end - c->p >= 5 && memcmp(c->p, "false", 5) == 0) { c->p += 5; *out = 0; return 0; }
    return -1;
}

/* An unsigned integer 0..65535 (digits only, no leading zero): 0 ok, -1 anything else. */
static int parse_uint(cursor_t *c, unsigned *out) {
    const char *p0;
    unsigned long v = 0;
    skip_ws(c);
    p0 = c->p;
    while (c->p < c->end && *c->p >= '0' && *c->p <= '9') {
        v = v * 10 + (unsigned long)(*c->p++ - '0');
        if (v > 65535) return -1;
    }
    if (c->p == p0 || (*p0 == '0' && c->p - p0 > 1)) return -1;
    *out = (unsigned)v;
    return 0;
}

/* value: a string (decoded), an integer -?(0|[1-9][0-9]*) passed on as its text, or null (-> "");
 * -1 for anything else — true/false, an object/array, a fraction or exponent (its '.'/'e' is then
 * neither ',' nor '}' for the caller) — and for a value of CALI_CTL_VALUE_MAX bytes or more. */
static int parse_value(cursor_t *c, char *out, size_t cap) {
    size_t n = 0, len;
    skip_ws(c);
    if (c->p < c->end && *c->p == '"') return parse_str(c, out, cap, &len) == 0 && len < cap ? 0 : -1;
    if (c->end - c->p >= 4 && memcmp(c->p, "null", 4) == 0) {
        c->p += 4;
        out[0] = 0;
        return 0;
    }
    if (c->p < c->end && *c->p == '-') out[n++] = *c->p++;
    if (c->p == c->end || *c->p < '0' || *c->p > '9') return -1;
    if (*c->p == '0' && c->p + 1 < c->end && c->p[1] >= '0' && c->p[1] <= '9') return -1;
    while (c->p < c->end && *c->p >= '0' && *c->p <= '9') {
        if (n + 1 >= cap) return -1;
        out[n++] = *c->p++;
    }
    out[n] = 0;
    return 0;
}

#define LOCAL_NOW_MIN 1767225600LL   /* 2026-01-01T00:00Z: an earlier browser clock is wrong */

static int skip_digits(cursor_t *c) {   /* 0 if at least one digit was skipped, else -1 */
    const char *p0 = c->p;
    while (c->p < c->end && *c->p >= '0' && *c->p <= '9') c->p++;
    return c->p > p0 ? 0 : -1;
}

/* local_now: the page's wall clock read as UTC (s), the wake-up builder's only clock (spec 2026-10-07,
 * ruling R1: no skew check). null = absent (the builder refuses with the clock reason). An integer
 * >= LOCAL_NOW_MIN is the clock, read saturated at LLONG_MAX (past the 32-bit Timestamp the builder
 * answers BAD -> 400 bad_value, never a frame). Any other JSON scalar — a string, a fraction or
 * exponent, true/false, an earlier integer — sets local_now_bad. -1 malformed. */
static int parse_local_now(cursor_t *c, cmd_t *cmd) {
    long long v = 0;
    int neg = 0, integer = 1, bool_v;
    skip_ws(c);
    if (c->end - c->p >= 4 && memcmp(c->p, "null", 4) == 0) {
        c->p += 4;
        return 0;
    }
    cmd->has_local_now = 1;
    cmd->local_now_bad = 1;
    if (c->p < c->end && *c->p == '"') {
        char s[2];
        size_t len;
        return parse_str(c, s, sizeof s, &len);
    }
    if (parse_bool(c, &bool_v) == 0) return 0;
    if (c->p < c->end && *c->p == '-') {
        neg = 1;
        c->p++;
    }
    if (c->p == c->end || *c->p < '0' || *c->p > '9') return -1;
    if (*c->p == '0' && c->p + 1 < c->end && c->p[1] >= '0' && c->p[1] <= '9') return -1;
    while (c->p < c->end && *c->p >= '0' && *c->p <= '9') {
        int d = *c->p++ - '0';
        v = v > (LLONG_MAX - d) / 10 ? LLONG_MAX : v * 10 + d;
    }
    if (c->p < c->end && *c->p == '.') {
        c->p++;
        integer = 0;
        if (skip_digits(c) != 0) return -1;
    }
    if (c->p < c->end && (*c->p == 'e' || *c->p == 'E')) {
        c->p++;
        integer = 0;
        if (c->p < c->end && (*c->p == '+' || *c->p == '-')) c->p++;
        if (skip_digits(c) != 0) return -1;
    }
    cmd->local_now = v;
    cmd->local_now_bad = !integer || neg || v < LOCAL_NOW_MIN;
    return 0;
}

static int command_field(cursor_t *c, int i, void *ctx) {
    cmd_t *cmd = ctx;
    size_t vlen;
    switch (i) {
    case 0: return parse_str(c, cmd->fn, sizeof cmd->fn, &vlen) != 0 || vlen >= sizeof cmd->fn;
    case 1: return parse_str(c, cmd->what, sizeof cmd->what, &vlen) != 0 || vlen >= sizeof cmd->what;
    case 2: return parse_value(c, cmd->value, sizeof cmd->value);
    case 3: return parse_bool(c, &cmd->confirm);
    default: return parse_local_now(c, cmd);
    }
}

/* 0 ok, -1 not one object of the five known keys (each at most once; an over-long function, what
 * or value is malformed too — calictl would answer "unknown function"/CommandError, both a 4xx). */
static int parse_command(const char *body, size_t body_len, cmd_t *cmd) {
    static const char *const KEYS[] = {"function", "what", "value", "confirm", "local_now"};
    memset(cmd, 0, sizeof *cmd);
    return parse_body(body, body_len, KEYS, N_OF(KEYS), command_field, cmd) < 0 ? -1 : 0;
}

/* The one command the single-connection core can have open: its function (echoed in the answer)
 * and CALI_CTL_PENDING while the sequencer runs it, then the done callback's result. */
static char s_cmd_fn[24];
static int s_cmd = CALI_CTL_OK;
static const char *s_cmd_reason;   /* the done callback's refusal text (static), else NULL */
/* Ruling R19: the slot is held from the submit until its requester's resume collected the answer (two
 * channels resume against it: HTTP and the hub RPC). A requester that never resumes holds it at most
 * CALI_HUB_RPC_PENDING_MS after the submit (the longer of the two channels' waits). The hub's t0 is taken just
 * before its submit and both sides compare elapsed >= CALI_HUB_RPC_PENDING_MS (ruling R24), so the slot is never
 * free while the hub may still resume. */
static int s_cmd_held;
static uint64_t s_cmd_at;

static void cmd_done(int result, const char *reason) {
    s_cmd = result;
    s_cmd_reason = reason;
}

/* calictl's /api/command answers (serve.ServeBackend.command / web.py), plus the ESP's own codes:
 * applied is never true (no readback check), a refusal is calictl's {"applied":false,"refused":…}. */
static void cmd_answer(cali_http_resp_t *resp, int rc, const char *reason) {
    cali_json_t j;
    const char *err = NULL;
    int status = 200;
    switch (rc) {
    case CALI_CTL_OK: case CALI_CTL_REFUSED: case CALI_CTL_ELSEWHERE: case CALI_CTL_UNCONFIRMED: break;
    case CALI_CTL_BAD_VALUE: status = 400; err = "bad_value"; break;
    case CALI_CTL_NONE: status = 400; err = "unknown_control"; break;
    case CALI_CTL_BUSY: status = 409; err = "busy"; break;
    case CALI_CTL_NOT_READY: status = 503; err = "not_connected"; break;
    case CALI_CTL_TIMEOUT: status = 504; err = "write_timeout"; break;
    default: status = 502; err = "write_failed"; break;   /* FAILED (and PENDING: a bug) */
    }
    cali_json_begin(&j, s_json, sizeof s_json);
    cali_json_key(&j, "ok");
    cali_json_bool(&j, err == NULL);
    if (err) {
        cali_json_key(&j, "error");
        cali_json_str(&j, err);
    } else {
        cali_json_key(&j, "applied");
        if (reason) cali_json_bool(&j, 0); else cali_json_null(&j);
        if (reason) {
            cali_json_key(&j, "refused");
            cali_json_str(&j, reason);
        }
        cali_json_key(&j, "state");
        cali_json_null(&j);
        cali_json_key(&j, "error");
        cali_json_null(&j);
        cali_json_key(&j, "function");
        cali_json_str(&j, s_cmd_fn);
        if (rc == CALI_CTL_UNCONFIRMED) {   /* sent, its ACK lost to a link drop (#264) */
            cali_json_key(&j, "unconfirmed");
            cali_json_bool(&j, 1);
        }
    }
    finish_json(&j, resp);   /* 200, or 500 on overflow */
    if (resp->status == 200) resp->status = status;
}

static int api_command(const cali_http_req_t *req, cali_http_resp_t *resp) {
    static cmd_t cmd;   /* static: the 8 KB host-task stack */
    const char *reason = NULL;
    int rc;
    if (req->resume) {   /* the core re-asks while we wait for the sequencer */
        if (s_cmd == CALI_CTL_PENDING) return CALI_HTTP_PENDING;
        cmd_answer(resp, s_cmd, s_cmd_reason);
        s_cmd_held = 0;   /* collected */
        return 1;
    }
    if (strcmp(req->method, "POST") != 0) {
        SET_CONST(resp, 405, ERR_METHOD);
    } else if (wifi_mode() != CALI_WIFI_MODE_STATION) {   /* never over the setup hotspot (ruling B) */
        SET_CONST(resp, 403, ERR_SETUP_MODE);
    } else if (s_cmd == CALI_CTL_PENDING ||
               (s_cmd_held && cali_uptime_ms() - s_cmd_at < CALI_HUB_RPC_PENDING_MS)) {
        /* rulings R18/R19: one slot for two channels (HTTP and the hub RPC): a second command never
         * touches s_cmd/s_cmd_fn/s_cmd_reason before the first requester collected its own result */
        SET_CONST(resp, 409, ERR_BUSY);
    } else if (parse_command(req->body, req->body_len, &cmd) != 0) {
        SET_CONST(resp, 400, ERR_BAD_JSON);
    } else if (!cmd.fn[0] || !cmd.what[0]) {
        SET_CONST(resp, 400, ERR_MISSING);
    } else if ((strcmp(cmd.fn, "airheater") == 0 || strcmp(cmd.fn, "roof") == 0) && !cmd.confirm) {
        SET_CONST(resp, 400, ERR_CONFIRM);   /* web.py CONFIRM_REQUIRED */
    } else if (cmd.local_now_bad) {
        SET_CONST(resp, 400, ERR_BAD_VALUE);
    } else {
        snprintf(s_cmd_fn, sizeof s_cmd_fn, "%s", cmd.fn);
        s_cmd = CALI_CTL_PENDING;
        s_cmd_reason = NULL;
        rc = cali_ctl_submit(cmd.fn, cmd.what, cmd.value, cmd.has_local_now ? (int64_t)cmd.local_now : -1,
                             cmd_done, &reason, "web");
        if (rc == CALI_CTL_PENDING) {
            s_cmd_held = 1, s_cmd_at = cali_uptime_ms();
            cali_lora_cmds_drop("a newer WiFi command runs");   /* a held LoRa command must not undo it later */
            return CALI_HTTP_PENDING;
        }
        s_cmd = rc;
        cmd_answer(resp, rc, reason);
    }
    return 1;
}

/* ---- /api/pairing: calictl's wizard endpoint (web.py + serve.pairing_command) ---- */

typedef struct {
    char action[12], value[8];
    size_t action_len, value_len;
    int value_str, confirm;
} pair_req_t;

static int pairing_field(cursor_t *c, int i, void *ctx) {
    pair_req_t *r = ctx;
    char other[CALI_CTL_VALUE_MAX];
    if (i == 0) return parse_str(c, r->action, sizeof r->action, &r->action_len);
    if (i == 2) return parse_bool(c, &r->confirm);
    skip_ws(c);
    r->value_str = c->p < c->end && *c->p == '"';
    return r->value_str ? parse_str(c, r->value, sizeof r->value, &r->value_len) : parse_value(c, other, sizeof other);
}

/* 0 ok, -1 not one object of the keys action (string), value (string, integer or null), confirm
 * (bool), each at most once. */
static int parse_pairing(const char *body, size_t body_len, pair_req_t *r) {
    static const char *const KEYS[] = {"action", "value", "confirm"};
    memset(r, 0, sizeof *r);
    return parse_body(body, body_len, KEYS, N_OF(KEYS), pairing_field, r) < 0 ? -1 : 0;
}

/* calictl's pairing_snapshot(): the console's STATE members + radio_busy (always false here: no
 * co-resident BLE scanner on the ESP). */
static void pairing_snapshot(cali_http_resp_t *resp) {
    cali_json_t j;
    cali_json_begin(&j, s_json, sizeof s_json);
    cali_snapshot_pairing(&j, cali_runner_state(), cali_snapshot_pair_address(s_t));
    cali_json_key(&j, "radio_busy");
    cali_json_bool(&j, 0);
    finish_json(&j, resp);
}

static int is_action(const pair_req_t *r, const char *name) {
    return r->action_len < sizeof r->action && strcmp(r->action, name) == 0;
}

/* In every WiFi mode (connection management, not a control write). web.py's checks in its order;
 * then the runner call the console's pair / passkey N / forget (and cancel) make, and the
 * post-action snapshot. start/reset need the single link: 409 busy while a control command runs. */
static void api_pairing(const cali_http_req_t *req, cali_http_resp_t *resp) {
    static pair_req_t r;
    int start, passkey, cancel, reset;
    if (strcmp(req->method, "GET") == 0) {
        pairing_snapshot(resp);
        return;
    }
    if (strcmp(req->method, "POST") != 0) {
        SET_CONST(resp, 405, ERR_METHOD);
        return;
    }
    if (parse_pairing(req->body, req->body_len, &r) != 0) {
        SET_CONST(resp, 400, ERR_P_BAD_JSON);
        return;
    }
    start = is_action(&r, "start");
    passkey = is_action(&r, "passkey");
    cancel = is_action(&r, "cancel");
    reset = is_action(&r, "reset");
    if (!start && !passkey && !cancel && !reset) {
        SET_CONST(resp, 400, ERR_P_BAD_ACTION);
    } else if (reset && !r.confirm) {
        SET_CONST(resp, 400, ERR_P_CONFIRM);
    } else if (passkey && !(r.value_str && r.value_len == 6 && strspn(r.value, "0123456789") == 6)) {
        SET_CONST(resp, 400, ERR_P_BAD_PASSKEY);
    } else if ((start || reset) && cali_ctl_busy()) {
        SET_CONST(resp, 409, ERR_P_BUSY);
    } else {
        if (start) cali_runner_start();
        else if (passkey) cali_runner_passkey((uint32_t)strtoul(r.value, NULL, 10));
        else if (cancel) {   /* only a running flow: a stale cancel never drops a bonded link */
            uint8_t st = cali_runner_state()->st;
            if (st == PAIR_SCANNING || st == PAIR_CONNECTING || st == PAIR_PAIRING ||
                st == PAIR_WAITING_PASSKEY || st == PAIR_VERIFYING)
                cali_runner_cancel();
        }
        else cali_runner_forget();
        pairing_snapshot(resp);
    }
}

typedef struct {
    char v[8];
    size_t len;   /* the whole decoded length (may exceed sizeof v - 1) */
} chan_t;

static int channel_field(cursor_t *c, int i, void *ctx) {
    chan_t *ch = ctx;
    (void)i;
    return parse_str(c, ch->v, sizeof ch->v, &ch->len);
}

/* the one-key {"<key>":<bool>} bodies: the bool into *(int *)ctx */
static int bool_field(cursor_t *c, int i, void *ctx) {
    (void)i;
    return parse_bool(c, ctx);
}

static const char *const K_CHANNEL[] = {"channel"}, *const K_ENABLED[] = {"enabled"};
/* POST /api/experimental: exactly one of the switches per body (R_FW_EXPERIMENTAL, R_FW_LORA) */
static const char *const K_EXPERIMENTAL[] = {"sensors", "lora"};
static int exp_field(cursor_t *c, int i, void *ctx) { return parse_bool(c, &((int *)ctx)[i]); }

/* ---- POST /api/ota {"action":"check"|"install"|"rollback"} | {"channel":"stable"|"latest"} (R_FW_OTA):
 * station mode only, like /api/command — except rollback: 200 {"ok":true,"rollback":"rebooting"} and
 * the previous slot about 1 s later; 409 "confirmed" on a confirmed image (nothing to go back from),
 * 409 "no_previous" when no other slot holds an image to go back to.
 * rollback works over the setup hotspot too: a new image that breaks the station WiFi falls back to
 * the hotspot (WIFI_SETUP_AP_RETRYING after NET_SETUP_AFTER_MS), and going back to the previous,
 * known-good image is less than POST /api/wifi already allows there. The channel is stored at once (the next check uses it), even on a
 * build without OTA I/O; it never starts the OTA task. ---- */
static void api_ota(const cali_http_req_t *req, cali_http_resp_t *resp) {
    static pair_req_t r;   /* the same {"action":…} shape as /api/pairing */
    chan_t ch;
    int rc;
    if (strcmp(req->method, "POST") != 0) {
        SET_CONST(resp, 405, ERR_METHOD);
    } else if (parse_pairing(req->body, req->body_len, &r) == 0 && is_action(&r, "rollback")) {   /* any mode */
        rc = cali_ota_rollback();
        if (rc == -1) SET_CONST(resp, 503, ERR_OTA_UNAVAILABLE);
        else if (rc == -3) SET_CONST(resp, 409, ERR_OTA_CONFIRMED);
        else if (rc == -4) SET_CONST(resp, 409, ERR_OTA_NO_PREVIOUS);
        else if (rc == -2) SET_CONST(resp, 409, ERR_BUSY);
        else SET_CONST(resp, 200, OK_ROLLBACK);
    } else if (wifi_mode() != CALI_WIFI_MODE_STATION) {   /* never over the setup hotspot */
        SET_CONST(resp, 403, ERR_SETUP_MODE);
    } else if (parse_body(req->body, req->body_len, K_CHANNEL, 1, channel_field, &ch) == 1) {   /* {"channel":"<s>"} */
        int latest = ch.len == 6 && strcmp(ch.v, "latest") == 0;
        if (!latest && !(ch.len == 6 && strcmp(ch.v, "stable") == 0)) SET_CONST(resp, 400, ERR_BAD_VALUE);
        else if (cali_ota_set_channel(latest) != 0) SET_CONST(resp, 500, ERR_STORE);
        else SET_CONST(resp, 200, OK_BODY);   /* the choice: /api/state device.ota.channel */
    } else if (parse_pairing(req->body, req->body_len, &r) != 0) {
        SET_CONST(resp, 400, ERR_BAD_JSON);
    } else if (!is_action(&r, "check") && !is_action(&r, "install")) {
        SET_CONST(resp, 400, ERR_BAD_ACTION);
    } else if ((rc = cali_ota_request(is_action(&r, "install"))) == -1) {
        SET_CONST(resp, 503, ERR_OTA_UNAVAILABLE);
    } else if (rc == -2) {
        SET_CONST(resp, 409, ERR_BUSY);
    } else {
        SET_CONST(resp, 200, OK_BODY);   /* progress: /api/state device.ota */
    }
}

/* ---- POST /api/auto_camper {"enabled":<bool>} (R_FW_AUTO_CAMPER, serve's endpoint): station mode only ---- */
static void api_auto_camper(const cali_http_req_t *req, cali_http_resp_t *resp) {
    int on;
    if (strcmp(req->method, "POST") != 0) {
        SET_CONST(resp, 405, ERR_METHOD);
    } else if (wifi_mode() != CALI_WIFI_MODE_STATION) {
        SET_CONST(resp, 403, ERR_SETUP_MODE);
    } else if (parse_body(req->body, req->body_len, K_ENABLED, 1, bool_field, &on) != 1) {
        SET_CONST(resp, 400, ERR_BAD_JSON);
    } else if (cali_ac_set_enabled(on) != 0) {
        SET_CONST(resp, 500, ERR_STORE);
    } else if (on) {
        SET_CONST(resp, 200, "{\"ok\":true,\"auto_camper\":true}");
    } else {
        SET_CONST(resp, 200, "{\"ok\":true,\"auto_camper\":false}");
    }
}

/* ---- GET/POST /api/thermostat (R_FW_THERMOSTAT_API): the body keys are the bits of cali_thermo_patch_t.has,
 * in this order. POST: station mode only. ---- */
static const char *const K_THERMO[] = {"enabled", "mode", "target", "runtime_min", "ref", "backup",
                                       "out", "outside_on", "cfg", "rev", "confirm", "night"};

/* A signed integer -?(0|[1-9][0-9]*), clamped to +-2^62 (the value check refuses it); a fraction or
 * exponent leaves its '.'/'e' behind, which the object parser then rejects. 0 ok, -1 not an integer. */
static int parse_i64(cursor_t *c, int64_t *out) {
    int neg;
    int64_t v = 0;
    const char *p0;
    skip_ws(c);
    neg = c->p < c->end && *c->p == '-';
    if (neg) c->p++;
    p0 = c->p;
    while (c->p < c->end && *c->p >= '0' && *c->p <= '9') {
        if (v < ((int64_t)1 << 62) / 10) v = v * 10 + (*c->p - '0');
        else v = (int64_t)1 << 62;
        c->p++;
    }
    if (c->p == p0 || (*p0 == '0' && c->p - p0 > 1)) return -1;
    *out = neg ? -v : v;
    return 0;
}

/* an alias: a string or null (= ""); an empty or longer text becomes "!", which names no sensor */
static int parse_alias(cursor_t *c, char out[CALI_THERMO_ALIAS_LEN]) {
    char tmp[CALI_THERMO_ALIAS_LEN];
    size_t len;
    skip_ws(c);
    if (c->end - c->p >= 4 && memcmp(c->p, "null", 4) == 0) {
        c->p += 4;
        out[0] = 0;
        return 0;
    }
    if (parse_str(c, tmp, sizeof tmp, &len) != 0) return -1;
    snprintf(out, CALI_THERMO_ALIAS_LEN, "%s", len == 0 || len >= sizeof tmp ? "!" : tmp);
    return 0;
}

static int thermo_cfg_field(cursor_t *c, int i, void *ctx) {
    return parse_i64(c, &((cali_thermo_patch_t *)ctx)->cfg[i]);
}

static int thermo_field(cursor_t *c, int i, void *ctx) {
    cali_thermo_patch_t *p = ctx;
    size_t len;
    int seen;
    switch (i) {
    case 0: return parse_bool(c, &p->enabled);
    case 1:
        if (parse_str(c, p->mode, sizeof p->mode, &len) != 0) return -1;
        if (len >= sizeof p->mode) snprintf(p->mode, sizeof p->mode, "?");
        return 0;
    case 2: return parse_i64(c, &p->target);
    case 3: return parse_i64(c, &p->runtime_min);
    case 4: return parse_alias(c, p->ref);
    case 5: return parse_alias(c, p->backup);
    case 6: return parse_alias(c, p->out);
    case 7: return parse_bool(c, &p->outside_on);
    case 8:
        seen = parse_obj(c, cali_thermo_cfg_keys, CALI_THERMO_CFG_N, thermo_cfg_field, p);
        p->cfg_has = (unsigned)seen;
        return seen < 0 ? -1 : 0;
    case 9: return parse_i64(c, &p->rev);
    case 10: return parse_bool(c, &p->confirm);
    default: return parse_bool(c, &p->night);
    }
}

static void api_thermostat(const cali_http_req_t *req, cali_http_resp_t *resp) {
    static cali_thermo_patch_t p;
    int seen, rc = 0;
    cali_json_t j;
    if (strcmp(req->method, "POST") == 0) {
        if (wifi_mode() != CALI_WIFI_MODE_STATION) {
            SET_CONST(resp, 403, ERR_SETUP_MODE);
            return;
        }
        memset(&p, 0, sizeof p);
        seen = parse_body(req->body, req->body_len, K_THERMO, N_OF(K_THERMO), thermo_field, &p);
        if (seen < 0) {
            SET_CONST(resp, 400, ERR_BAD_JSON);
            return;
        }
        p.has = (unsigned)seen;
        rc = cali_thermo_apply(&p);
    } else if (strcmp(req->method, "GET") != 0) {
        SET_CONST(resp, 405, ERR_METHOD);
        return;
    }
    switch (rc) {
    case 0: break;
    case CALI_THERMO_E_STALE: SET_CONST(resp, 409, ERR_STALE_REV); return;
    case CALI_THERMO_E_VALUE: SET_CONST(resp, 400, ERR_BAD_VALUE); return;
    case CALI_THERMO_E_SENSOR: SET_CONST(resp, 400, ERR_UNKNOWN_SENSOR); return;
    case CALI_THERMO_E_CONFIRM: SET_CONST(resp, 400, ERR_CONFIRM); return;
    default: SET_CONST(resp, 500, ERR_STORE); return;
    }
    cali_json_begin(&j, s_json, sizeof s_json);
    cali_thermo_api_json(&j);
    finish_json(&j, resp);
}

/* ---- POST /api/pi_wake {} or no body (R_FW_PI_WAKE): one manual wake pulse, station mode only ---- */
static void api_pi_wake(const cali_http_req_t *req, cali_http_resp_t *resp) {
    cursor_t c = {req->body, req->body + req->body_len};
    int empty = (skip_ws(&c), c.p == c.end);
    if (strcmp(req->method, "POST") != 0) {
        SET_CONST(resp, 405, ERR_METHOD);
    } else if (wifi_mode() != CALI_WIFI_MODE_STATION) {
        SET_CONST(resp, 403, ERR_SETUP_MODE);
    } else if (!empty && (expect(&c, '{') != 0 || expect(&c, '}') != 0 || (skip_ws(&c), c.p != c.end))) {
        SET_CONST(resp, 400, ERR_BAD_JSON);
    } else if (cali_pw_wake("manual") != 0) {
        SET_CONST(resp, 409, ERR_BUSY);
    } else {
        SET_CONST(resp, 200, OK_BODY);
    }
}

/* ---- POST /api/pi_halt {} or no body (R_FW_PI_HALT): one manual halt pulse, station mode only ---- */
static void api_pi_halt(const cali_http_req_t *req, cali_http_resp_t *resp) {
    cursor_t c = {req->body, req->body + req->body_len};
    int empty = (skip_ws(&c), c.p == c.end);
    if (strcmp(req->method, "POST") != 0) {
        SET_CONST(resp, 405, ERR_METHOD);
    } else if (wifi_mode() != CALI_WIFI_MODE_STATION) {
        SET_CONST(resp, 403, ERR_SETUP_MODE);
    } else if (!empty && (expect(&c, '{') != 0 || expect(&c, '}') != 0 || (skip_ws(&c), c.p != c.end))) {
        SET_CONST(resp, 400, ERR_BAD_JSON);
    } else if (cali_ph_halt("manual") != 0) {
        SET_CONST(resp, 409, ERR_BUSY);
    } else {
        SET_CONST(resp, 200, OK_BODY);
    }
}

/* ---- GET /api/ble = device.ble; POST /api/ble (R_FW_BLE_MODE, R_FW_BLE_EXP), station mode only:
 * {"mode":"hold|quiet|off"}, {"probe":true}, {"exp_min":1..720,"from"?:0..23,"to"?:0..23} (window
 * default 22-06), {"exp_min":0} (stop), {"idle_min":0..60} (the idle policy, stored: R_FW_BLE_IDLE),
 * {"warm_ms":0..5000} (the read pass's heartbeat warm-up, not stored: R_FW_BLE_WARM),
 * {"rest_poll_min":0..240} (the power-save rest's read interval, stored: R_FW_BLE_REST),
 * {"connect":true} (out of rest, reconnect now after the cooldown; 409 not_paired without a bond),
 * {"active":true} (user input on the page: the viewer keep's idle cap, R_FW_BLE_VIEWER_KEEP) —
 * keys combinable, each at most once; answers device.ble ---- */
typedef struct {
    unsigned num[10];   /* by key index; from/to default 22/6 */
    int mode, probe, conn, active;   /* mode -1 absent, -2 not a mode (bad_value) */
} ble_req_t;

static int ble_field(cursor_t *c, int i, void *ctx) {
    ble_req_t *b = ctx;
    if (i == 0) {
        char val[8];
        size_t vlen;
        if (parse_str(c, val, sizeof val, &vlen) != 0) return -1;
        b->mode = vlen >= sizeof val ? -2
                  : strcmp(val, "hold") == 0  ? CALI_BLE_HOLD
                  : strcmp(val, "quiet") == 0 ? CALI_BLE_QUIET
                  : strcmp(val, "off") == 0   ? CALI_BLE_OFF
                                              : -2;
        return 0;
    }
    return i == 1 ? parse_bool(c, &b->probe) : i == 8 ? parse_bool(c, &b->conn) : i == 9 ? parse_bool(c, &b->active)
                                                                                         : parse_uint(c, &b->num[i]);
}

static void api_ble(const cali_http_req_t *req, cali_http_resp_t *resp) {
    if (strcmp(req->method, "GET") != 0) {
        static const char *const KEYS[10] = {"mode", "probe", "exp_min", "from", "to", "idle_min", "warm_ms",
                                             "rest_poll_min", "connect", "active"};
        ble_req_t b = {{0, 0, 0, 22, 6, 0, 0, 0, 0, 0}, -1, 0, 0, 0};
        unsigned *num = b.num;
        int seen, mode, probe, conn, active;
        if (strcmp(req->method, "POST") != 0) { SET_CONST(resp, 405, ERR_METHOD); return; }
        if (wifi_mode() != CALI_WIFI_MODE_STATION) { SET_CONST(resp, 403, ERR_SETUP_MODE); return; }
        seen = parse_body(req->body, req->body_len, KEYS, 10, ble_field, &b);
        if (seen < 0 || !(seen & 999)) { SET_CONST(resp, 400, ERR_BAD_JSON); return; }
        mode = b.mode, probe = b.probe, conn = b.conn, active = b.active;
        if (mode == -2 || num[2] > 720 || num[3] > 23 || num[4] > 23 || num[5] > CALI_BI_MAX_MIN || num[6] > 5000 ||
            num[7] > CALI_SESSION_REST_POLL_MAX_MIN) {
            SET_CONST(resp, 400, ERR_BAD_VALUE);
            return;
        }
        /* cali_session_probe's own refusal, checked first: a 409 changes nothing */
        if (probe && (!cali_session_active() || cali_session_probing())) { SET_CONST(resp, 409, ERR_BUSY); return; }
        if (conn && !(s_t && s_t->has_bond && s_t->has_bond())) { SET_CONST(resp, 409, ERR_NOT_PAIRED); return; }
        if ((seen & 4) && num[2] == 0) cali_ble_exp_stop();
        else if ((seen & 4) && cali_ble_exp_start(num[2], (int)num[3], (int)num[4]) != 0) {
            SET_CONST(resp, 409, ERR_NO_TIME);   /* the args are checked above: only the clock is left */
            return;
        }
        if ((seen & 32) && cali_ble_idle_set(num[5]) != 0) { SET_CONST(resp, 500, ERR_STORE); return; }
        if ((seen & 128) && cali_ble_rest_set(num[7]) != 0) { SET_CONST(resp, 500, ERR_STORE); return; }
        if (seen & 64) cali_session_set_warm_ms(num[6]);   /* the warm-up measurement knob, not stored (R_FW_BLE_WARM) */
        if (mode >= 0) (void)cali_session_set_mode(mode, "api");
        if (probe) (void)cali_session_probe();
        if (conn) (void)cali_session_connect();
        if (active) cali_session_input(cali_uptime_ms());
    }
    cali_json_t j;
    cali_json_begin(&j, s_json, sizeof s_json);   /* the top level is device.ble's object */
    cali_ble_exp_fields(&j, 1);
    finish_json(&j, resp);
}

/* {"enabled"?:<bool>,"halt_after_min"?:0..1440,"halt_soc_pct"?:0..100}, at least one, each once:
 * *on / *min / *soc = the value or -1 when absent. 0 ok, -1 bad JSON, -2 a number out of range. */
typedef struct {
    int v[3], range;   /* enabled, halt_after_min, halt_soc_pct (clamped); range: one was past its max */
} pi_set_t;

static int pi_setting_field(cursor_t *c, int i, void *ctx) {
    static const unsigned MAX[3] = {1, CALI_PH_MIN_MAX, 100};
    pi_set_t *s = ctx;
    int b;
    unsigned v;
    if ((i == 0 ? parse_bool(c, &b) : parse_uint(c, &v)) != 0) return -1;
    if (i == 0) v = (unsigned)b;
    if (v > MAX[i]) s->range = 1;
    s->v[i] = (int)(v > MAX[i] ? MAX[i] : v);
    return 0;
}

static int parse_pi_setting(const char *body, size_t body_len, int *on, int *min, int *soc) {
    static const char *const KEYS[3] = {"enabled", "halt_after_min", "halt_soc_pct"};
    pi_set_t s = {{-1, -1, -1}, 0};
    int seen = parse_body(body, body_len, KEYS, 3, pi_setting_field, &s);
    *on = s.v[0];
    *min = s.v[1];
    *soc = s.v[2];
    if (seen <= 0) return -1;
    return s.range ? -2 : 0;
}

/* ---- POST /api/pi_wake_setting (R_FW_PI_WAKE, R_FW_PI_HALT): wake on ignition, the halt timer and
 * battery guard; station mode only ---- */
static void api_pi_wake_setting(const cali_http_req_t *req, cali_http_resp_t *resp) {
    int on, min, soc, rc;
    if (strcmp(req->method, "POST") != 0) {
        SET_CONST(resp, 405, ERR_METHOD);
    } else if (wifi_mode() != CALI_WIFI_MODE_STATION) {
        SET_CONST(resp, 403, ERR_SETUP_MODE);
    } else if ((rc = parse_pi_setting(req->body, req->body_len, &on, &min, &soc)) == -1) {
        SET_CONST(resp, 400, ERR_BAD_JSON);
    } else if (rc != 0) {
        SET_CONST(resp, 400, ERR_BAD_VALUE);
    } else if ((on >= 0 && cali_pw_set_enabled(on) != 0) || (min >= 0 && cali_ph_set_min((unsigned)min) != 0) ||
               (soc >= 0 && cali_ph_set_soc((unsigned)soc) != 0)) {
        SET_CONST(resp, 500, ERR_STORE);
    } else {
        static char b[96];   /* the response points into it until the connection closes */
        int n = snprintf(b, sizeof b, "{\"ok\":true,\"pi_wake\":%s,\"halt_after_min\":%d,\"halt_soc_pct\":%d}",
                         cali_pw_enabled() ? "true" : "false", cali_ph_min(), cali_ph_soc());
        set_body(resp, 200, JSON_TYPE, b, (size_t)n);
    }
}

/* ---- POST /api/display {"auto"?,"prox_wake"?,"min"?,"max"?,"offset"?,"motion_wake"?,"dfs"?} (R_FW_DISPLAY_WAKE): station mode only ---- */

static int parse_pct(cursor_t *c, int *out, int sign) {   /* [-]1-3 digits; a 4th is then bad JSON */
    const char *s;
    int v = 0, neg = 0;
    skip_ws(c);
    if (sign && c->p < c->end && *c->p == '-') { neg = 1; c->p++; }
    for (s = c->p; c->p < c->end && c->p - s < 3 && *c->p >= '0' && *c->p <= '9'; c->p++) v = v * 10 + (*c->p - '0');
    if (v > 127) v = 127;   /* out of every range (bad_value), and still fits the int8 offset */
    *out = neg ? -v : v;
    return c->p == s ? -1 : 0;
}

/* Merges the given members into *d; "dfs" (a bool, not a setting) into *dfs (-1 when absent);
 * *only_dfs = the body held nothing but "dfs" (then there is no setting to store).
 * 0 ok, -1 not an object of those keys (each at most once). */
typedef struct {
    cali_display_cfg_t *d;
    int dfs;
} disp_req_t;

static int display_field(cursor_t *c, int i, void *ctx) {
    disp_req_t *r = ctx;
    cali_display_cfg_t *d = r->d;
    uint8_t *dst[6] = {&d->auto_on, &d->prox_wake, &d->min_pct, &d->max_pct, (uint8_t *)&d->offset, &d->motion_wake};
    int v;
    if ((i < 2 || i >= 5 ? parse_bool(c, &v) : parse_pct(c, &v, i == 4)) != 0) return -1;
    if (i == 6) r->dfs = v;
    else *dst[i] = (uint8_t)(int8_t)v;
    return 0;
}

static int parse_display(const char *body, size_t body_len, cali_display_cfg_t *d, int *dfs, int *only_dfs) {
    static const char *const KEYS[7] = {"auto", "prox_wake", "min", "max", "offset", "motion_wake", "dfs"};
    disp_req_t r = {d, -1};
    int seen = parse_body(body, body_len, KEYS, 7, display_field, &r);
    *dfs = r.dfs;
    *only_dfs = seen == 1 << 6;
    return seen < 0 ? -1 : 0;
}

static void api_display(const cali_http_req_t *req, cali_http_resp_t *resp) {
    cali_display_cfg_t d = *cali_display_cfg();
    int rc, dfs = -1, only_dfs = 0, pm;
    if (strcmp(req->method, "POST") != 0) {
        SET_CONST(resp, 405, ERR_METHOD);
    } else if (wifi_mode() != CALI_WIFI_MODE_STATION) {
        SET_CONST(resp, 403, ERR_SETUP_MODE);
    } else if (parse_display(req->body, req->body_len, &d, &dfs, &only_dfs) != 0) {
        SET_CONST(resp, 400, ERR_BAD_JSON);
    } else if ((rc = only_dfs ? 0 : cali_display_cfg_set(&d)) == -1) {   /* dfs alone: nothing to store */
        SET_CONST(resp, 400, ERR_BAD_VALUE);
    } else if (rc != 0) {
        SET_CONST(resp, 500, ERR_STORE);
    } else if (dfs >= 0 && (pm = cali_pm_dfs(dfs, NULL, 0)) != CALI_PM_NONE && pm != dfs) {
        /* ponytail: #346 debug knob — DFS on/off at runtime, not persisted (a boot = sdkconfig);
         * device.display.dfs / pm show the live result (null where there is no PM). Drop with #346. */
        SET_CONST(resp, 500, ERR_PM);   /* PM exists but the config did not take (or cannot be read) */
    } else {
        SET_CONST(resp, 200, OK_BODY);   /* the new settings: /api/state device.display */
    }
}

/* "since=<u32>&max=<u32>" (either order, each optional, nothing else): 0 ok, -1 malformed. */
static int parse_log_query(const char *q, uint32_t *since, uint32_t *max) {
    *since = 0;
    *max = 0;
    while (*q) {
        uint32_t *dst = strncmp(q, "since=", 6) == 0 ? since : strncmp(q, "max=", 4) == 0 ? max : NULL;
        unsigned long long v = 0;
        if (!dst) return -1;
        q = strchr(q, '=') + 1;
        if (*q < '0' || *q > '9') return -1;
        for (; *q >= '0' && *q <= '9'; q++)
            if ((v = v * 10 + (unsigned)(*q - '0')) > UINT32_MAX) return -1;
        *dst = (uint32_t)v;
        if (*q == '&') q++;
        else if (*q) return -1;
    }
    return 0;
}

/* ---- GET /api/log?since=&max= (R_FW_LOG_API): one page of the SD log, read by the SD task ---- */
static int api_log(const cali_http_req_t *req, cali_http_resp_t *resp) {
    static const char ERR_NO_CARD[] = "{\"ok\":false,\"error\":\"no_card\"}";
    static const char ERR_SD_READ[] = "{\"ok\":false,\"error\":\"sd_read\"}";
    const char *body;
    size_t len;
    uint32_t since, max;
    int rc;
    if (!req->resume) {
        if (strcmp(req->method, "GET") != 0) {
            SET_CONST(resp, 405, ERR_METHOD);
        } else if (parse_log_query(req->query, &since, &max) != 0) {
            SET_CONST(resp, 400, ERR_BAD_VALUE);
        } else if ((rc = cali_sdlog_page_request(since, max)) == -1) {
            SET_CONST(resp, 503, ERR_NO_CARD);
        } else if (rc == -2) {
            SET_CONST(resp, 409, ERR_BUSY);
        } else {
            return CALI_HTTP_PENDING;
        }
        return 1;
    }
    rc = cali_sdlog_page_result(&body, &len);
    if (rc == 0) return CALI_HTTP_PENDING;
    if (rc < 0) SET_CONST(resp, 503, ERR_SD_READ);
    else set_body(resp, 200, "application/x-ndjson", body, len);
    return 1;
}

/* ---- POST /api/ux: the web UI's usage beacon (R_UX_TELEMETRY), calictl's web.ux_batch rules ----
 * {"sid":<8-32 hex>,"ua_class":ios|android|mac|other,"standalone":<bool>,"origin":lan|busnet|buspi,
 *  "events":[1..16 of {"type":view|control|timing|error, + exactly that type's keys}]} (any member
 * order): ids [a-z0-9_.-]{1,32}, timings integers 0..600000, msg 1..200 printable ASCII, a control's optional value 1..32 printable ASCII. Parsed
 * twice: a first pass validates the whole body (and fills the header), the second writes one SD
 * record per event — a bad beacon never leaves half its events on the card. */
#define UX_EVENTS_MAX 16
#define UX_MSG_MAX 200
#define UX_INT_MAX 600000L
#define UX_VALUE_MAX 32
enum { UX_SCREEN = 1, UX_FN = 2, UX_CONTROL = 4, UX_TTFB = 8, UX_DCL = 16, UX_TILES = 32, UX_MSG = 64, UX_TYPE = 128,
       UX_VALUE = 256 };   /* UX_VALUE: optional, a control event's value (printable ASCII 1..UX_VALUE_MAX) */
static const char *const UX_KEYS[] = {"screen", "fn", "control", "ttfb", "dcl", "tiles", "msg", "type", "value"};
static const char *const UX_TYPES[] = {"view", "control", "timing", "error"};
static const unsigned UX_NEEDS[] = {UX_SCREEN, UX_FN | UX_CONTROL, UX_TTFB | UX_DCL | UX_TILES, UX_MSG};
static const char *const UX_UA[] = {"ios", "android", "mac", "other"};
static const char *const UX_ORIGIN[] = {"lan", "busnet", "buspi"};

typedef struct {
    char sid[33];
    int ua, origin, standalone;
} ux_hdr_t;

/* a string member value that is one of set: its index, else -1 */
static int parse_enum(cursor_t *c, const char *const *set, size_t n) {
    char v[16];
    size_t len;
    if (parse_str(c, v, sizeof v, &len) != 0 || len >= sizeof v) return -1;
    return index_of(v, set, n);
}

static int ux_chars(const char *s, size_t len, size_t max, int id) {
    if (len < 1 || len > max) return -1;
    for (size_t i = 0; i < len; i++) {
        unsigned char ch = (unsigned char)s[i];
        if (id ? !((ch >= 'a' && ch <= 'z') || (ch >= '0' && ch <= '9') || ch == '_' || ch == '.' || ch == '-')
               : (ch < 0x20 || ch > 0x7e))
            return -1;
    }
    return 0;
}

/* an unsigned JSON integer 0..UX_INT_MAX (no sign, fraction, exponent or leading zero) */
static int parse_ux_int(cursor_t *c, long *out) {
    long v = 0;
    skip_ws(c);
    if (c->p == c->end || *c->p < '0' || *c->p > '9') return -1;
    if (*c->p == '0' && c->p + 1 < c->end && c->p[1] >= '0' && c->p[1] <= '9') return -1;
    while (c->p < c->end && *c->p >= '0' && *c->p <= '9') {
        v = v * 10 + (*c->p++ - '0');
        if (v > UX_INT_MAX) return -1;
    }
    if (c->p < c->end && (*c->p == '.' || *c->p == 'e' || *c->p == 'E')) return -1;
    *out = v;
    return 0;
}

typedef struct {
    char id[3][33], msg[UX_MSG_MAX + 1], value[UX_VALUE_MAX + 1];
    long num[3];
    int type;
} ux_ev_t;

static int ux_event_field(cursor_t *c, int k, void *ctx) {
    ux_ev_t *e = ctx;
    size_t len;
    if (k <= 2)   /* screen / fn / control */
        return parse_str(c, e->id[k], sizeof e->id[k], &len) != 0 || ux_chars(e->id[k], len, 32, 1) != 0;
    if (k <= 5) return parse_ux_int(c, &e->num[k - 3]);   /* ttfb / dcl / tiles */
    if (k == 6) return parse_str(c, e->msg, sizeof e->msg, &len) != 0 || ux_chars(e->msg, len, UX_MSG_MAX, 0) != 0;
    if (k == 7) return (e->type = parse_enum(c, UX_TYPES, N_OF(UX_TYPES))) < 0;
    return parse_str(c, e->value, sizeof e->value, &len) != 0 || ux_chars(e->value, len, UX_VALUE_MAX, 0) != 0;
}

/* One event object. emit: write its SD record (h complete). 0 ok, -1 not the shape. */
static int ux_event(cursor_t *c, const ux_hdr_t *h, int emit) {
    ux_ev_t e = {.type = -1};
    char *msg = e.msg, *value = e.value;
    int sn = parse_obj(c, UX_KEYS, N_OF(UX_KEYS), ux_event_field, &e), type = e.type;
    unsigned seen = (unsigned)sn;
    if (sn < 0) return -1;
    if (type < 0 || ((seen & UX_VALUE) && type != 1)) return -1;   /* a value is only a control's, and optional */
    if ((seen & ~UX_VALUE) != (UX_TYPE | UX_NEEDS[type])) return -1;
    if (emit) {
        /* the members without braces, < CALI_SDLOG_DATA_MAX (cali_sdlog_text): an error's msg is cut
         * (8 bytes a try) until the record fits — the SD record keeps ~150 of its 200 chars at worst */
        char buf[CALI_SDLOG_DATA_MAX + 1];
        size_t cut = strlen(msg);
        int n;
        for (;;) {
            cali_json_t j;
            msg[cut] = '\0';
            cali_json_begin(&j, buf, sizeof buf);
            cali_json_key(&j, "ev");
            cali_json_str(&j, "ux");
            cali_json_key(&j, "sid");
            cali_json_str(&j, h->sid);
            cali_json_key(&j, "ua_class");
            cali_json_str(&j, UX_UA[h->ua]);
            cali_json_key(&j, "standalone");
            cali_json_bool(&j, h->standalone);
            cali_json_key(&j, "origin");
            cali_json_str(&j, UX_ORIGIN[h->origin]);
            cali_json_key(&j, "type");
            cali_json_str(&j, UX_TYPES[type]);
            for (int k = 0; k <= 6; k++) {
                if (!(seen & (1u << k))) continue;
                cali_json_key(&j, UX_KEYS[k]);
                if (k <= 2) cali_json_str(&j, e.id[k]);
                else if (k <= 5) cali_json_int(&j, e.num[k - 3]);
                else cali_json_str(&j, msg);
            }
            if (seen & UX_VALUE) {
                cali_json_key(&j, "value");
                cali_json_str(&j, value);
            }
            n = cali_json_end(&j);   /* "{…}": the body is buf+1 up to the '}' */
            if ((n > 0 && (size_t)n - 2 < CALI_SDLOG_DATA_MAX) || cut == 0) break;
            cut = cut > 8 ? cut - 8 : 0;
        }
        if (n > 2 && (size_t)n - 2 < CALI_SDLOG_DATA_MAX) {
            buf[n - 1] = '\0';
            (void)cali_sdlog_text(buf + 1);   /* no card / queue full: not logged (counted) */
        }
    }
    return 0;
}

typedef struct {
    ux_hdr_t *h;
    int emit;
} ux_ctx_t;

static int ux_field(cursor_t *c, int k, void *ctx) {
    ux_hdr_t *h = ((ux_ctx_t *)ctx)->h;
    size_t len;
    if (k == 0) {
        if (parse_str(c, h->sid, sizeof h->sid, &len) != 0 || len < 8 || len > 32) return -1;
        for (size_t i = 0; i < len; i++)
            if (!((h->sid[i] >= '0' && h->sid[i] <= '9') || (h->sid[i] >= 'a' && h->sid[i] <= 'f'))) return -1;
        return 0;
    }
    if (k == 1) return (h->ua = parse_enum(c, UX_UA, N_OF(UX_UA))) < 0;
    if (k == 2) return parse_bool(c, &h->standalone);
    if (k == 3) return (h->origin = parse_enum(c, UX_ORIGIN, N_OF(UX_ORIGIN))) < 0;
    if (expect(c, '[') != 0) return -1;   /* events */
    for (int n = 1;; n++) {
        if (n > UX_EVENTS_MAX || ux_event(c, h, ((ux_ctx_t *)ctx)->emit) != 0) return -1;
        if (expect(c, ',') != 0) break;
    }
    return expect(c, ']');
}

/* The whole beacon; emit: write each event's record. 0 ok, -1 not the shape. */
static int ux_parse(const char *body, size_t body_len, ux_hdr_t *h, int emit) {
    static const char *const KEYS[] = {"sid", "ua_class", "standalone", "origin", "events"};
    ux_ctx_t x = {h, emit};
    return parse_body(body, body_len, KEYS, N_OF(KEYS), ux_field, &x) == 31 ? 0 : -1;
}

static void api_ux(const cali_http_req_t *req, cali_http_resp_t *resp) {
    ux_hdr_t h;
    if (strcmp(req->method, "POST") != 0) {
        SET_CONST(resp, 405, ERR_METHOD);
    } else if (wifi_mode() != CALI_WIFI_MODE_STATION) {
        SET_CONST(resp, 403, ERR_SETUP_MODE);
    } else if (req->body_len > CALI_UX_BODY_MAX) {   /* the core 413s most of these already */
        SET_CONST(resp, 413, ERR_UX_TOO_LARGE);
    } else if (!ux_on()) {
        set_body(resp, 204, NULL, NULL, 0);   /* switched off (Satellite settings): nothing recorded */
    } else if (ux_parse(req->body, req->body_len, &h, 0) != 0) {
        SET_CONST(resp, 400, ERR_UX_BAD);
    } else {
        (void)ux_parse(req->body, req->body_len, &h, 1);
        set_body(resp, 204, NULL, NULL, 0);
    }
}

/* ---- POST /api/ux_setting {"enabled":<bool>}: the Satellite settings "Send usage data" switch, station only ---- */
static void api_ux_setting(const cali_http_req_t *req, cali_http_resp_t *resp) {
    int on;
    if (strcmp(req->method, "POST") != 0) {
        SET_CONST(resp, 405, ERR_METHOD);
    } else if (wifi_mode() != CALI_WIFI_MODE_STATION) {
        SET_CONST(resp, 403, ERR_SETUP_MODE);
    } else if (parse_body(req->body, req->body_len, K_ENABLED, 1, bool_field, &on) != 1) {
        SET_CONST(resp, 400, ERR_BAD_JSON);
    } else {
        uint8_t b = (uint8_t)on;
        if (cali_kv_set(CALI_UX_ON_KEY, &b, 1) != 0) {
            SET_CONST(resp, 500, ERR_STORE);
            return;
        }
        s_ux = on;
        cali_log("ux: usage data %s", on ? "on" : "off");
        if (on) SET_CONST(resp, 200, "{\"ok\":true,\"ux\":true}");
        else SET_CONST(resp, 200, "{\"ok\":true,\"ux\":false}");
    }
}

/* ---- POST /api/setup {"done":true}: ends the first-time setup, in any WiFi mode ---- */
static const char *const K_DONE[] = {"done"};
static void api_setup_post(const cali_http_req_t *req, cali_http_resp_t *resp) {
    int done = 0;
    if (parse_body(req->body, req->body_len, K_DONE, 1, bool_field, &done) != 1 || !done) {
        SET_CONST(resp, 400, ERR_BAD_JSON);
    } else if (cali_setup_pending_set(0) != 0) {
        SET_CONST(resp, 500, ERR_STORE);
    } else {
        SET_CONST(resp, 200, OK_BODY);
    }
}

/* ---- POST /api/experimental {"sensors":<bool>}: the Satellite settings sensor-track switch, station only ---- */
static void api_experimental(const cali_http_req_t *req, cali_http_resp_t *resp) {
    int v[2] = {0, 0}, seen = -1;
    if (strcmp(req->method, "POST") != 0) {
        SET_CONST(resp, 405, ERR_METHOD);
    } else if (wifi_mode() != CALI_WIFI_MODE_STATION) {
        SET_CONST(resp, 403, ERR_SETUP_MODE);
    } else if ((seen = parse_body(req->body, req->body_len, K_EXPERIMENTAL, 2, exp_field, v)) != 1 && seen != 2) {
        SET_CONST(resp, 400, ERR_BAD_JSON);
    } else if ((seen == 1 ? cali_exp_sensors_set(v[0]) : cali_exp_lora_set(v[1])) != 0) {
        SET_CONST(resp, 500, ERR_STORE);
    } else if (seen == 1) {
        if (v[0]) SET_CONST(resp, 200, "{\"ok\":true,\"sensors\":true}");
        else SET_CONST(resp, 200, "{\"ok\":true,\"sensors\":false}");
    } else if (v[1]) {
        SET_CONST(resp, 200, "{\"ok\":true,\"lora\":true}");
    } else {
        SET_CONST(resp, 200, "{\"ok\":true,\"lora\":false}");
    }
}

/* ---- POST /api/lora {"forget":true,"confirm":true}: the Satellite settings LoRa box's "Forget LoRa"
 * (R_FW_LORA_SETUP): station only, 404 while exp_lora is off. No other body: keys arrive by QR/downlink. ---- */
static const char *const K_LORA[] = {"forget", "confirm"};
static void api_lora(const cali_http_req_t *req, cali_http_resp_t *resp) {
    int v[2] = {0, 0}, seen;
    if (strcmp(req->method, "POST") != 0) {
        SET_CONST(resp, 405, ERR_METHOD);
    } else if (wifi_mode() != CALI_WIFI_MODE_STATION) {
        SET_CONST(resp, 403, ERR_SETUP_MODE);
    } else if (!cali_exp_lora()) {
        SET_CONST(resp, 404, ERR_DISABLED);
    } else if ((seen = parse_body(req->body, req->body_len, K_LORA, 2, exp_field, v)) < 0 || !(seen & 1) || !v[0]) {
        SET_CONST(resp, 400, ERR_BAD_JSON);   /* "forget" is required and true */
    } else if (!(seen & 2) || !v[1]) {
        SET_CONST(resp, 400, ERR_CONFIRM);
    } else if (cali_lora_forget() != 0) {
        SET_CONST(resp, 500, ERR_STORE);
    } else {
        SET_CONST(resp, 200, OK_BODY);
    }
}

/* ---- GET|POST /api/hub: the Satellite settings Hub card. GET in every mode, never the two passwords;
 * POST station only: {"url","van","user","app_user"} required, "pass"/"app_pass" optional (left out: the
 * stored one stays, the card cannot show it). Every field fits cali_hub_cfg_t and holds no '*' (the hub
 * QR's separator); url is the broker's wss:// URL (the ESP and the app both connect to it); van is one
 * MQTT topic level: [A-Za-z0-9_-] only. "app_url" optional: the owner's own remote app (KV hub_app_url), "" = the
 * project's, left out = as stored; GET gives "" for the project's (R_FW_HUB_APP_URL). ---- */
static const char *const K_HUB[] = {"url", "van", "user", "pass", "app_user", "app_pass", "app_url"};
enum { H_URL, H_VAN, H_USER, H_PASS, H_APP_USER, H_APP_PASS, H_N, H_APP_URL = H_N };   /* H_N: the cali_hub_cfg_t fields */

typedef struct {
    cali_hub_cfg_t c;
    size_t len[H_N];   /* the whole decoded lengths */
    char app_url[CALI_HUB_APP_URL_MAX];
    size_t app_url_len;
} hub_req_t;

static char *hub_slot(cali_hub_cfg_t *c, int i, size_t *cap) {
    char *const f[H_N] = {c->url, c->van, c->user, c->pass, c->app_user, c->app_pass};
    const size_t n[H_N] = {sizeof c->url, sizeof c->van, sizeof c->user, sizeof c->pass, sizeof c->app_user,
                           sizeof c->app_pass};
    *cap = n[i];
    return f[i];
}

static int hub_field(cursor_t *c, int i, void *ctx) {
    hub_req_t *r = ctx;
    size_t cap;
    if (i == H_APP_URL) return parse_str(c, r->app_url, sizeof r->app_url, &r->app_url_len);
    char *dst = hub_slot(&r->c, i, &cap);
    return parse_str(c, dst, cap, &r->len[i]);
}

static int hub_valid(hub_req_t *r) {
    for (int i = 0; i < H_N; i++) {
        size_t cap;
        const char *v = hub_slot(&r->c, i, &cap);
        if (r->len[i] < 1 || r->len[i] >= cap || strchr(v, '*')) return 0;
    }
    for (const char *p = r->c.van; *p; p++)
        if (!((*p >= 'a' && *p <= 'z') || (*p >= 'A' && *p <= 'Z') || (*p >= '0' && *p <= '9') || *p == '_' || *p == '-'))
            return 0;
    return strncmp(r->c.url, "wss://", 6) == 0;
}

/* A hub_cfg blob from a settings backup: the same rules as POST /api/hub (hub_valid), each field NUL-terminated
 * inside its slot. The backup's restore check (BACKUP_KEYS). */
static int hub_cfg_blob_ok(const void *raw, size_t n) {
    static hub_req_t r;   /* static, like api_hub's: holds the passwords, wiped before return */
    int ok;
    if (n != sizeof r.c) return 0;
    memcpy(&r.c, raw, sizeof r.c);
    for (int i = 0; i < H_N; i++) {
        size_t cap;
        const char *v = hub_slot(&r.c, i, &cap);
        const char *z = memchr(v, 0, cap);
        r.len[i] = z ? (size_t)(z - v) : cap;   /* cap: no NUL, hub_valid refuses it */
    }
    ok = hub_valid(&r);
    cali_wipe(&r, sizeof r);
    return ok;
}

static int secret_route_ok(const cali_http_req_t *req, cali_http_resp_t *resp);

static void api_hub(const cali_http_req_t *req, cali_http_resp_t *resp) {
    static hub_req_t r;   /* static: the host task stack; holds the passwords, wiped before return */
    static cali_hub_cfg_t old;
    int seen;
    if (strcmp(req->method, "GET") == 0) {
        cali_json_t j;
        int have = hub_cfg(&old);
        cali_json_begin(&j, s_json, sizeof s_json);
        cali_json_key(&j, "van");
        cali_json_str(&j, old.van);
        cali_json_key(&j, "url");
        cali_json_str(&j, old.url);
        cali_json_key(&j, "user");
        cali_json_str(&j, old.user);
        cali_json_key(&j, "app_user");
        cali_json_str(&j, old.app_user);
        cali_json_key(&j, "app_url");
        cali_json_str(&j, cali_hub_app_url(r.app_url) ? r.app_url : "");
        hub_status_members(&j, have);
        cali_wipe(&old, sizeof old);
        finish_json(&j, resp);
        return;
    }
    if (strcmp(req->method, "POST") != 0) {
        SET_CONST(resp, 405, ERR_METHOD);
        return;
    }
    if (secret_route_ok(req, resp) != 0) return;   /* it says where the van's login goes and which app a phone opens */
    if (wifi_mode() != CALI_WIFI_MODE_STATION) {
        SET_CONST(resp, 403, ERR_SETUP_MODE);
        return;
    }
    memset(&r, 0, sizeof r);
    seen = parse_body(req->body, req->body_len, K_HUB, N_OF(K_HUB), hub_field, &r);
    if (seen < 0 || (seen & (1 << H_URL | 1 << H_VAN | 1 << H_USER | 1 << H_APP_USER)) !=
                        (1 << H_URL | 1 << H_VAN | 1 << H_USER | 1 << H_APP_USER)) {
        SET_CONST(resp, 400, ERR_BAD_JSON);
    } else {
        (void)hub_cfg(&old);   /* missing: all zero, so a left-out password is empty and rejected */
        if (!(seen & 1 << H_PASS)) memcpy(r.c.pass, old.pass, sizeof r.c.pass), r.len[H_PASS] = strlen(old.pass);
        if (!(seen & 1 << H_APP_PASS))
            memcpy(r.c.app_pass, old.app_pass, sizeof r.c.app_pass), r.len[H_APP_PASS] = strlen(old.app_pass);
        if (!hub_valid(&r) || (r.app_url_len && !cali_hub_app_url_ok(r.app_url, r.app_url_len))) {
            SET_CONST(resp, 400, ERR_BAD_VALUE);
        } else if (((seen & 1 << H_APP_URL) && cali_hub_app_url_save(r.app_url) != 0) || cali_hub_cfg_save(&r.c) != 0) {
            /* hub_cfg last: a failed save never leaves a stored config that the running client does not have */
            SET_CONST(resp, 500, ERR_STORE);
        } else {
            cali_hub_cfg_changed();
            SET_CONST(resp, 200, OK_BODY);
        }
    }
    cali_wipe(&r, sizeof r);
    cali_wipe(&old, sizeof old);
}

/* ---- POST /api/hub_key {"new_key":true}: the Hub card's New data key (ruling R42). Station only (403 setup_mode);
 * 409 no_hub without a hub config; 500 store when the key cannot be made; every phone then scans the new hub QR. */
static int hub_key_field(cursor_t *c, int i, void *ctx) {
    (void)i;
    return parse_bool(c, (int *)ctx);
}

static void api_hub_key(const cali_http_req_t *req, cali_http_resp_t *resp) {
    static const char *const NAMES[] = {"new_key"};
    static const char ERR_NO_HUB[] = "{\"ok\":false,\"error\":\"no_hub\"}";
    cali_hub_cfg_t c;
    int yes = 0, have;
    if (strcmp(req->method, "POST") != 0) {
        SET_CONST(resp, 405, ERR_METHOD);
        return;
    }
    if (wifi_mode() != CALI_WIFI_MODE_STATION) {
        SET_CONST(resp, 403, ERR_SETUP_MODE);
        return;
    }
    if (parse_body(req->body, req->body_len, NAMES, 1, hub_key_field, &yes) != 1 || !yes) {
        SET_CONST(resp, 400, ERR_BAD_JSON);
        return;
    }
    have = hub_cfg(&c);
    cali_wipe(&c, sizeof c);
    if (!have) SET_CONST(resp, 409, ERR_NO_HUB);
    else if (cali_hub_new_key() != 0) SET_CONST(resp, 500, ERR_STORE);
    else SET_CONST(resp, 200, OK_BODY);
}

/* ---- the secret-bearing POSTs (/api/hub, /api/hub_app, /api/backup, /api/restore): more than the trusted-LAN stance ----
 * A JSON Content-Type: a cross-site page can send that only after a CORS preflight, which the board never
 * answers (no CSRF with a "simple" text/plain POST). A Host of the board's own kind (an IPv4 literal, one label,
 * *.local, *.ts.net for the tailnet proxy, or none): a page on a rebound DNS name sends its own name (no DNS rebinding). */

static int ieq_n(const char *a, const char *b, size_t n) {   /* a[0..n) == b[0..n), ASCII case-insensitive */
    for (size_t i = 0; i < n; i++) {
        char x = a[i] >= 'A' && a[i] <= 'Z' ? (char)(a[i] + 32) : a[i];
        if (x != b[i]) return 0;
    }
    return 1;
}

static int host_ok(const char *h) {
    size_t n, dots = 0, i;
    if (!h) return 1;   /* HTTP/1.0 or a proxy that drops it: no name a rebinding page could own */
    n = strcspn(h, ": \t");
    for (i = 0; i < n && ((h[i] >= '0' && h[i] <= '9') || h[i] == '.'); i++) dots += h[i] == '.';
    if (i == n && n >= 7 && dots == 3) return 1;   /* an IPv4 literal */
    if (n > 0 && memchr(h, '.', n) == NULL) return 1;   /* one label (busnet, calictl-esp): not in public DNS */
    return (n > 6 && ieq_n(h + n - 6, ".local", 6)) || (n > 7 && ieq_n(h + n - 7, ".ts.net", 7));
}

/* 0 the request may go on; else resp is the 415 content_type or 403 host answer */
static int secret_route_ok(const cali_http_req_t *req, cali_http_resp_t *resp) {
    static const char ERR_CT[] = "{\"ok\":false,\"error\":\"content_type\"}";
    static const char ERR_HOST[] = "{\"ok\":false,\"error\":\"host\"}";
    const char *ct = req->content_type;
    if (!ct || strlen(ct) < 16 || !ieq_n(ct, "application/json", 16) || (ct[16] && ct[16] != ';' && ct[16] != ' ')) {
        SET_CONST(resp, 415, ERR_CT);
        return -1;
    }
    if (!host_ok(req->host)) {
        SET_CONST(resp, 403, ERR_HOST);
        return -1;
    }
    return 0;
}

/* ---- POST /api/hub_app {"confirm":true}: the remote app's file oc-app/1 = the van's hub QR text (cali_hub_qr, the
 * display's "The van's code"), so a phone imports it instead of scanning. Station only (403 setup_mode), a POST:
 * over the hub 403 local_only (ruling R21); 409 no_hub when no QR text can be made. ---- */
static void api_hub_app(const cali_http_req_t *req, cali_http_resp_t *resp) {
    static const char *const NAMES[] = {"confirm"};
    static const char ERR_NO_HUB[] = "{\"ok\":false,\"error\":\"no_hub\"}";
    static char code[256];   /* OCH1 + the cali_hub_cfg_t fields + 32 hex: at most ~240 */
    int yes = 0, seen;
    cali_json_t j;
    if (strcmp(req->method, "POST") != 0) {
        SET_CONST(resp, 405, ERR_METHOD);
        return;
    }
    if (secret_route_ok(req, resp) != 0) return;
    if (wifi_mode() != CALI_WIFI_MODE_STATION) {
        SET_CONST(resp, 403, ERR_SETUP_MODE);
        return;
    }
    seen = parse_body(req->body, req->body_len, NAMES, 1, bool_field, &yes);
    if (seen < 0) SET_CONST(resp, 400, ERR_BAD_JSON);
    else if (!yes) SET_CONST(resp, 400, ERR_CONFIRM);
    else if (cali_hub_qr(code, sizeof code) == 0) SET_CONST(resp, 409, ERR_NO_HUB);
    else {
        cali_json_begin(&j, s_json, sizeof s_json);
        cali_json_key(&j, "format");
        cali_json_str(&j, "oc-app/1");
        cali_json_key(&j, "code");
        cali_json_str(&j, code);
        finish_json(&j, resp);
    }
    cali_wipe(code, sizeof code);
}

/* ---- POST /api/backup {"confirm":true} and POST /api/restore (R_FW_SETTINGS_BACKUP): the settings of one board
 * onto a new one. The backup holds the allow-listed kv keys present, each value as base64; restore takes that
 * JSON only on a fresh board (a first-time setup pending, or no WiFi stored), checks everything before it
 * writes anything, then restarts. Never over the hub: POST writes there are 403 local_only (ruling R21). ---- */

#define BACKUP_FORMAT "oc-backup/1"
#define BACKUP_VAL_MAX 768   /* the largest value (sens_list, 657 B; sens_names 496 B) fits */
#define BACKUP_B64_MAX (BACKUP_VAL_MAX / 3 * 4)

typedef struct {
    const char *key;
    uint16_t min, max;                      /* the value's length in bytes */
    int lo, hi;                             /* a 1- or 2-byte value's range (2: little-endian; lo < 0: signed) */
    int (*ok)(const void *raw, size_t n);   /* a record's own loader check, or NULL */
} backup_key_t;

#define FLAG(k) {k, 1, 1, 0, 1, NULL}
/* The allow-list (docs/firmware.md "Settings backup"); the bond (sec_*, cccd_*) comes on top, restored only
 * onto the same board (BOND_PREFIX). Not in it, on purpose: ap_psk (per board), the LoRa keys (lora_*: keyed to
 * the module's DevEUI), and runtime state (setup_qr, wifi_ok, boot_count, water_good, th_auto, ac_state, kvprobe). */
static const backup_key_t BACKUP_KEYS[] = {
    {CALI_WIFI_KEY_SSID, 1, NET_SSID_MAX, 0, 0, NULL},
    {CALI_WIFI_KEY_PSK, NET_PSK_MIN, NET_PSK_MAX, 0, 0, NULL},
    {CALI_HUB_CFG_KEY, sizeof(cali_hub_cfg_t), sizeof(cali_hub_cfg_t), 0, 0, hub_cfg_blob_ok},
    {CALI_HUB_APP_URL_KEY, 9, CALI_HUB_APP_URL_MAX - 1, 0, 0, cali_hub_app_url_ok},
    {CALI_HUB_KEY_KEY, 16, 16, 0, 0, NULL},
    {CALI_LORA_CMD_CTR_KEY, 2, 2, 0, 0xffff, NULL},
    {"sens_list", 1, BACKUP_VAL_MAX, 0, 0, cali_sensors_restore_ok},
    {"sens_names", 1, BACKUP_VAL_MAX, 0, 0, cali_sensors_names_ok},
    {CALI_THERMO_CFG_KEY, 1, BACKUP_VAL_MAX, 0, 0, cali_thermo_blob_ok},
    FLAG(CALI_THERMO_ON_KEY),
    FLAG(CALI_PW_ON_KEY),
    {CALI_PH_MIN_KEY, 2, 2, 0, CALI_PH_MIN_MAX, NULL},
    {CALI_PH_SOC_KEY, 1, 1, 0, 100, NULL},
    FLAG(CALI_EXP_SENSORS_KEY),
    FLAG(CALI_EXP_LORA_KEY),
    FLAG(CALI_UX_ON_KEY),
    {CALI_BI_KEY, 1, 1, 0, CALI_BI_MAX_MIN, NULL},
    {CALI_BR_KEY, 1, 1, 0, CALI_SESSION_REST_POLL_MAX_MIN, NULL},
    FLAG("disp_auto"),
    FLAG("disp_prox"),
    {"disp_min", 1, 1, 1, 50, NULL},
    {"disp_max", 1, 1, 20, 100, NULL},
    {"disp_off", 1, 1, -50, 50, NULL},
    FLAG("disp_motion"),
    FLAG(CALI_AC_ON_KEY),
    FLAG(CALI_OTA_CHANNEL_KEY),
};
#undef FLAG

static const char B64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

/* n bytes as padded base64 into out (room for 4 * ((n + 2) / 3) + 1 chars), NUL-terminated */
static void b64_enc(const uint8_t *in, size_t n, char *out) {
    size_t o = 0;
    for (size_t i = 0; i < n; i += 3) {
        uint32_t v = (uint32_t)in[i] << 16 | (i + 1 < n ? (uint32_t)in[i + 1] << 8 : 0) | (i + 2 < n ? in[i + 2] : 0);
        out[o++] = B64[v >> 18 & 63];
        out[o++] = B64[v >> 12 & 63];
        out[o++] = i + 1 < n ? B64[v >> 6 & 63] : '=';
        out[o++] = i + 2 < n ? B64[v & 63] : '=';
    }
    out[o] = 0;
}

/* padded base64 (no NUL inside) into out: the byte count, or -1 malformed or more than cap bytes */
static int b64_dec(const char *in, size_t len, uint8_t *out, size_t cap) {
    size_t o = 0;
    if (len % 4) return -1;
    for (size_t i = 0; i < len; i += 4) {
        uint32_t v = 0;
        int pad = 0;
        for (int k = 0; k < 4; k++) {
            const char *p = in[i + k] ? strchr(B64, in[i + k]) : NULL;
            if (in[i + k] == '=' && k >= 2 && i + 4 == len) pad++;   /* only at the end: "x===" never decodes */
            else if (!p || pad) return -1;
            v = v << 6 | (pad ? 0 : (uint32_t)(p - B64));
        }
        if (o + 3 - (size_t)pad > cap) return -1;
        out[o++] = (uint8_t)(v >> 16);
        if (pad < 2) out[o++] = (uint8_t)(v >> 8);
        if (pad < 1) out[o++] = (uint8_t)v;
    }
    return (int)o;
}

static int backup_value_ok(const backup_key_t *k, const uint8_t *b, size_t n) {
    int v;
    if (n < k->min || n > k->max) return 0;
    if (k->ok) return k->ok(b, n);
    if (k->max > 2) return 1;
    v = n == 2 ? b[0] | b[1] << 8 : k->lo < 0 ? (int8_t)b[0] : b[0];
    return v >= k->lo && v <= k->hi;
}

static uint8_t s_bk_raw[BACKUP_VAL_MAX];
static char s_bk_b64[BACKUP_B64_MAX + 1];
static uint64_t s_restart_at, s_restart_by;   /* the restart after a restore: due (moved on while the core
                                                * sends), and the latest (a busy core never delays it more); 0 none */

/* Restart the chip. Weak: the ESP app overrides it; the host build and the tests only log. */
__attribute__((weak)) void cali_restart(void) { cali_log("web: restart (none on this build)"); }

/* The BLE layer's bond records and own address (ble_store_kv.c, ble_nimble.c). Weak: a build without NimBLE
 * has no bond, so no bond key is ever backed up or restored there. */
__attribute__((weak)) size_t cali_bond_rec_size(const char *key) {
    (void)key;
    return 0;
}
__attribute__((weak)) int cali_ble_own_addr(uint8_t out[6]) {
    (void)out;
    return -1;
}

/* The bond's slot keys (ble_store_kv.c): "<prefix><n>", n < 32 */
static const char *const BOND_PREFIX[] = {"sec_our_", "sec_peer_", "cccd_"};
#define BOND_SLOTS 32

/* key -> its bond table (0..2) and slot, when cali_bond_rec_size takes it; else -1 */
static int bond_slot(const char *key, int *slot) {
    for (int t = 0; t < (int)N_OF(BOND_PREFIX); t++) {
        size_t pl = strlen(BOND_PREFIX[t]);
        if (strncmp(key, BOND_PREFIX[t], pl) != 0 || cali_bond_rec_size(key) == 0) continue;
        *slot = atoi(key + pl);
        return *slot >= 0 && *slot < BOND_SLOTS ? t : -1;
    }
    return -1;
}

/* this board's own BLE address as 12 lower-case hex digits (MSB first) into out[13]; 0, or -1 unknown */
static int own_dev(char out[13]) {
    uint8_t a[6];
    if (cali_ble_own_addr(a) != 0) return -1;
    for (int i = 0; i < 6; i++) snprintf(out + 2 * i, 3, "%02x", a[i]);
    return 0;
}

/* one stored key as "<key>":"<base64>" into j: 0 (also when missing or empty), -1 unreadable */
static int backup_put(cali_json_t *j, const char *key) {
    size_t n = sizeof s_bk_raw;
    int rc = cali_kv_get(key, s_bk_raw, &n);
    if (rc == CALI_KV_MISSING || (rc == CALI_KV_OK && n == 0)) return 0;   /* an empty bond slot is a free one */
    if (rc != CALI_KV_OK) return -1;
    b64_enc(s_bk_raw, n, s_bk_b64);
    cali_json_key(j, key);
    cali_json_str(j, s_bk_b64);
    return 0;
}

static void api_backup(const cali_http_req_t *req, cali_http_resp_t *resp) {
    static const char *const NAMES[] = {"confirm"};
    int yes = 0, seen, bad = 0;
    char fw[9], dev[13];
    cali_json_t j;
    if (strcmp(req->method, "POST") != 0) {   /* never a GET: every GET under /api/ passes the hub (ruling R21) */
        SET_CONST(resp, 405, ERR_METHOD);
        return;
    }
    if (secret_route_ok(req, resp) != 0) return;
    if (wifi_mode() != CALI_WIFI_MODE_STATION) {
        SET_CONST(resp, 403, ERR_SETUP_MODE);
        return;
    }
    seen = parse_body(req->body, req->body_len, NAMES, 1, bool_field, &yes);
    if (seen < 0) {
        SET_CONST(resp, 400, ERR_BAD_JSON);
        return;
    }
    if (!yes) {
        SET_CONST(resp, 400, ERR_CONFIRM);
        return;
    }
    snprintf(fw, sizeof fw, "%.8s", cali_fw_version());
    cali_json_begin(&j, s_json, sizeof s_json);
    cali_json_key(&j, "format");
    cali_json_str(&j, BACKUP_FORMAT);
    cali_json_key(&j, "fw");
    cali_json_str(&j, fw);
    if (own_dev(dev) == 0) {   /* the bond restores only onto this board (it is keyed to this address) */
        cali_json_key(&j, "dev");
        cali_json_str(&j, dev);
    }
    cali_json_key(&j, "kv");
    cali_json_obj_begin(&j);
    for (size_t i = 0; i < N_OF(BACKUP_KEYS) && !bad; i++) bad = backup_put(&j, BACKUP_KEYS[i].key);
    for (size_t t = 0; t < N_OF(BOND_PREFIX) && !bad; t++)
        for (int n = 0; n < BOND_SLOTS && !bad; n++) {
            char key[CALI_KV_KEY_MAX + 1];
            snprintf(key, sizeof key, "%s%d", BOND_PREFIX[t], n);
            if (cali_bond_rec_size(key)) bad = backup_put(&j, key);
        }
    if (bad) {
        cali_wipe(s_bk_raw, sizeof s_bk_raw);
        cali_wipe(s_bk_b64, sizeof s_bk_b64);
        cali_wipe(s_json, sizeof s_json);
        SET_CONST(resp, 500, ERR_STORE);
        return;
    }
    cali_json_obj_end(&j);
    cali_wipe(s_bk_raw, sizeof s_bk_raw);
    cali_wipe(s_bk_b64, sizeof s_bk_b64);
    cali_log("backup: settings exported");
    finish_json(&j, resp);
}

typedef struct {
    int write, bad, store;   /* the pass writes; a value did not check; a write failed */
    int same;                /* pass 1: "dev" is this board, the bond keys are written too */
    uint32_t seen;           /* bit i = BACKUP_KEYS[i] */
    uint32_t bond[3];        /* bit n = BOND_PREFIX[t] slot n */
    int disp_min, disp_max;  /* the file's values, -1 absent: checked as the pair the display loads */
    char fmt[16], dev[16];
} restore_t;

/* the "kv" object {"<key>":"<base64>",...}: 0 that shape (r->bad: a key or value does not check), -1 not */
static int restore_kv(cursor_t *c, restore_t *r) {
    if (expect(c, '{') != 0) return -1;
    if (expect(c, '}') == 0) return 0;
    for (;;) {
        char key[CALI_KV_KEY_MAX + 1];
        size_t klen, vlen;
        int k = -1, n = -1;
        if (parse_str(c, key, sizeof key, &klen) != 0 || expect(c, ':') != 0 ||
            parse_str(c, s_bk_b64, sizeof s_bk_b64, &vlen) != 0)
            return -1;
        int slot = 0, t = klen < sizeof key ? bond_slot(key, &slot) : -1;
        for (size_t i = 0; klen < sizeof key && i < N_OF(BACKUP_KEYS); i++)
            if (strcmp(key, BACKUP_KEYS[i].key) == 0) k = (int)i;
        if (t >= 0) {   /* a bond record: this build's size, each slot once; written only onto the same board */
            if ((r->bond[t] >> slot & 1) || vlen >= sizeof s_bk_b64 ||
                (n = b64_dec(s_bk_b64, vlen, s_bk_raw, sizeof s_bk_raw)) < 0 || (size_t)n != cali_bond_rec_size(key))
                r->bad = 1;
            else {
                r->bond[t] |= 1u << slot;
                if (r->write && r->same && cali_kv_set(key, s_bk_raw, (size_t)n) != 0) r->store = 1;
            }
        } else if (k < 0 || (r->seen >> k & 1) || vlen >= sizeof s_bk_b64 ||
            (n = b64_dec(s_bk_b64, vlen, s_bk_raw, sizeof s_bk_raw)) < 0 ||
            !backup_value_ok(&BACKUP_KEYS[k], s_bk_raw, (size_t)n)) {
            r->bad = 1;
        } else {
            r->seen |= 1u << k;
            if (strcmp(key, "disp_min") == 0) r->disp_min = s_bk_raw[0];
            if (strcmp(key, "disp_max") == 0) r->disp_max = s_bk_raw[0];
            if (r->write && cali_kv_set(BACKUP_KEYS[k].key, s_bk_raw, (size_t)n) != 0) r->store = 1;
        }
        if (expect(c, ',') == 0) continue;
        return expect(c, '}');
    }
}

static int restore_field(cursor_t *c, int i, void *ctx) {
    restore_t *r = ctx;
    char fw[16];
    size_t len;
    if (i == 0) return parse_str(c, r->fmt, sizeof r->fmt, &len);
    if (i == 1) return parse_str(c, fw, sizeof fw, &len);   /* the exporting build: informative only */
    if (i == 3) return parse_str(c, r->dev, sizeof r->dev, &len);
    return restore_kv(c, r);
}

static void bond_name(cali_json_t *j, int t, int n) {
    char key[CALI_KV_KEY_MAX + 1];
    snprintf(key, sizeof key, "%s%d", BOND_PREFIX[t], n);
    cali_json_str(j, key);
}

/* disp_min below disp_max, as display_cfg.c loads them: a value the file leaves out is this board's stored one
 * (else the default). 1 the pair loads, 0 the display would fall back to every default. */
static int restore_disp_ok(const restore_t *r) {
    cali_display_cfg_t c = CALI_DISPLAY_CFG_DEFAULT;
    uint8_t b;
    size_t n = 1;
    if (cali_kv_get("disp_min", &b, &n) == CALI_KV_OK && n == 1) c.min_pct = b;
    n = 1;
    if (cali_kv_get("disp_max", &b, &n) == CALI_KV_OK && n == 1) c.max_pct = b;
    if (r->disp_min >= 0) c.min_pct = (uint8_t)r->disp_min;
    if (r->disp_max >= 0) c.max_pct = (uint8_t)r->disp_max;
    return c.min_pct < c.max_pct;
}

/* A fresh board: a first-time setup is pending, or no WiFi was ever stored (a new board on its hotspot). */
static int fresh(void) {
    char ssid[NET_SSID_MAX];
    size_t n = sizeof ssid;
    return cali_setup_pending() || cali_kv_get(CALI_WIFI_KEY_SSID, ssid, &n) == CALI_KV_MISSING;
}

static void api_restore(const cali_http_req_t *req, cali_http_resp_t *resp) {
    static const char *const NAMES[] = {"format", "fw", "kv", "dev"};
    static const char ERR_NOT_FRESH[] = "{\"ok\":false,\"error\":\"not_fresh\"}";
    restore_t r;
    int seen, pass, same = 0;
    char dev[13];
    cali_json_t j;
    if (strcmp(req->method, "POST") != 0) {
        SET_CONST(resp, 405, ERR_METHOD);
        return;
    }
    if (secret_route_ok(req, resp) != 0) return;
    if (!fresh()) {
        SET_CONST(resp, 409, ERR_NOT_FRESH);
        return;
    }
    if (wifi_mode() == CALI_WIFI_MODE_OFF) {   /* a join runs: its failure would clear the restored WiFi */
        SET_CONST(resp, 409, ERR_BUSY);
        return;
    }
    for (pass = 0; pass < 2; pass++) {   /* 0 checks everything, 1 writes: nothing is written unless all is valid */
        if (pass == 1 && cali_setup_pending_set(1) != 0) {   /* a failed write below stays retryable (fresh) */
            SET_CONST(resp, 500, ERR_STORE);
            break;
        }
        memset(&r, 0, sizeof r);
        r.disp_min = r.disp_max = -1;
        r.write = pass;
        r.same = same;
        seen = parse_body(req->body, req->body_len, NAMES, N_OF(NAMES), restore_field, &r);
        if (seen < 0 || (seen & 5) != 5) {
            SET_CONST(resp, 400, ERR_BAD_JSON);
            break;
        }
        if (strcmp(r.fmt, BACKUP_FORMAT) != 0 || r.bad || !r.seen || !restore_disp_ok(&r)) {
            SET_CONST(resp, 400, ERR_BAD_VALUE);
            break;
        }
        same = own_dev(dev) == 0 && strlen(r.dev) == 12 && ieq_n(r.dev, dev, 12) == 1;   /* dev[] is lower case */
    }
    cali_wipe(s_bk_raw, sizeof s_bk_raw);
    cali_wipe(s_bk_b64, sizeof s_bk_b64);
    if (pass < 2) return;
    /* the WiFi of the backup joined on the old board: trusted (CALI_WIFI_KEY_OK), so a join that fails at the
     * bench retries instead of dropping it; then the setup is done, as POST /api/setup does */
    /* a backup of an open network has no wifi_psk (backup_put leaves out the empty value): store it empty, as
     * POST /api/wifi does (the boot reads both keys), and over one typed earlier in this wizard */
    if (r.store || ((r.seen & 3) == 1 && cali_kv_set(CALI_WIFI_KEY_PSK, "", 0) != 0) ||
        ((r.seen & 1) && cali_kv_set(CALI_WIFI_KEY_OK, "1", 1) != 0) || cali_setup_pending_set(0) != 0) {
        cali_log("backup: restore not fully stored");
        SET_CONST(resp, 500, ERR_STORE);
        return;
    }
    cali_json_begin(&j, s_json, sizeof s_json);
    cali_json_key(&j, "ok");
    cali_json_bool(&j, 1);
    cali_json_key(&j, "restored");
    cali_json_arr_begin(&j);
    for (size_t i = 0; i < N_OF(BACKUP_KEYS); i++)
        if (r.seen >> i & 1) cali_json_str(&j, BACKUP_KEYS[i].key);
    for (int t = 0; same && t < (int)N_OF(BOND_PREFIX); t++)
        for (int n = 0; n < BOND_SLOTS; n++)
            if (r.bond[t] >> n & 1) bond_name(&j, t, n);
    cali_json_arr_end(&j);
    if (!same && (r.bond[0] | r.bond[1] | r.bond[2])) {   /* another board's bond: skipped, never an error */
        cali_json_key(&j, "skipped");
        cali_json_arr_begin(&j);
        for (int t = 0; t < (int)N_OF(BOND_PREFIX); t++)
            for (int n = 0; n < BOND_SLOTS; n++)
                if (r.bond[t] >> n & 1) bond_name(&j, t, n);
        cali_json_arr_end(&j);
    }
    cali_json_key(&j, "bond");
    cali_json_str(&j, !(r.bond[0] | r.bond[1] | r.bond[2]) ? "none" : same ? "restored" : "other_device");
    cali_json_key(&j, "reboot");
    cali_json_bool(&j, 1);
    cali_log("backup: settings restored, restarting");
    s_restart_at = cali_uptime_ms() + 1000;   /* 1 s after the answer is fully sent (cali_web_poll), */
    s_restart_by = s_restart_at + 9000;       /* and 10 s at most */
    finish_json(&j, resp);
}

/* ---- GET|POST /api/sensors: the Satellite settings Sensors box (R_FW_SENSORS), every mode, 404 while the flag is off ---- */

enum { S_ADD = 1, S_REMOVE = 2, S_ID = 4, S_ALIAS = 8, S_KEY = 16, S_NAME = 32 };

typedef struct {
    unsigned id;
    char alias[17], key[33], name[CALI_SENS_NAME_MAX + 1];
    size_t alias_len, key_len, name_len;   /* the whole decoded lengths */
} sens_req_t;

static int sensors_field(cursor_t *c, int i, void *ctx) {
    sens_req_t *r = ctx;
    return (1 << i) == S_ALIAS ? parse_str(c, r->alias, sizeof r->alias, &r->alias_len)
           : (1 << i) == S_KEY ? parse_str(c, r->key, sizeof r->key, &r->key_len)
           : (1 << i) == S_NAME ? parse_str(c, r->name, sizeof r->name, &r->name_len)
                                : parse_uint(c, &r->id);
}

/* {"add":<id>,"alias"?,"key"?,"name"?} | {"remove":<id>} | {"id":<id>,"alias"?,"name"?} (one of the two at
 * least), any order, each key once: the keys present (S_*), or -1 not that shape. */
static int sensors_parse(const char *body, size_t body_len, sens_req_t *r) {
    static const char *const NAMES[] = {"add", "remove", "id", "alias", "key", "name"};
    int seen = parse_body(body, body_len, NAMES, N_OF(NAMES), sensors_field, r);
    if (seen < 0) return -1;
    if (seen & S_ADD) return (seen & (S_REMOVE | S_ID)) ? -1 : seen;
    if (seen == S_REMOVE) return seen;
    return (seen & ~(S_ALIAS | S_NAME)) == S_ID && seen != S_ID ? seen : -1;
}

static void api_sensors(const cali_http_req_t *req, cali_http_resp_t *resp) {
    static const char *const ERRS[] = {   /* -CALI_SENS_E_* - 1 */
        "{\"ok\":false,\"error\":\"bad_alias\"}", "{\"ok\":false,\"error\":\"bad_key\"}",
        "{\"ok\":false,\"error\":\"key_mismatch\"}", "{\"ok\":false,\"error\":\"unknown_id\"}",
        "{\"ok\":false,\"error\":\"full\"}"};
    static const char ERR_NAME[] = "{\"ok\":false,\"error\":\"bad_name\"}";
    sens_req_t r = {0};
    int keys, rc;
    if (!cali_exp_sensors()) {
        SET_CONST(resp, 404, ERR_DISABLED);
        return;
    }
    if (strcmp(req->method, "GET") == 0) {
        cali_sensors_kick();   /* the box is open: a fresh window soon */
    } else if (strcmp(req->method, "POST") != 0) {
        SET_CONST(resp, 405, ERR_METHOD);
        return;
    } else {
        keys = sensors_parse(req->body, req->body_len, &r);
        if (keys < 0) rc = 1;   /* bad_json */
        else if ((keys & S_ALIAS) && r.alias_len > 16) rc = CALI_SENS_E_ALIAS;
        else if ((keys & S_KEY) && r.key_len > 32) rc = CALI_SENS_E_KEY;
        /* checked before anything changes: a cut copy (name_len past the buffer) is refused, never stored */
        else if ((keys & S_NAME) && (r.name_len > CALI_SENS_NAME_MAX || cali_sensors_name_ok(r.name) != 0)) rc = CALI_SENS_E_NAME;
        else if (keys & S_ADD) rc = cali_sensors_add((uint16_t)r.id, keys & S_ALIAS ? r.alias : NULL, keys & S_KEY ? r.key : NULL,
                                                     keys & S_NAME ? r.name : NULL, cali_uptime_ms());
        else if (keys & S_REMOVE) rc = cali_sensors_remove((uint16_t)r.id);
        else {   /* the alias, then the name (checked above: only a failed write is left) */
            rc = keys & S_ALIAS ? cali_sensors_rename((uint16_t)r.id, r.alias) : 0;
            if (rc == 0 && (keys & S_NAME)) rc = cali_sensors_set_name((uint16_t)r.id, r.name);
        }
        memset(r.key, 0, sizeof r.key);   /* no key copy left on the stack */
        if (rc == 1) {
            SET_CONST(resp, 400, ERR_BAD_JSON);
            return;
        }
        if (rc == CALI_SENS_E_NAME) {
            SET_CONST(resp, 400, ERR_NAME);
            return;
        }
        if (rc < 0 && -rc - 1 < (int)N_OF(ERRS)) {
            set_body(resp, 400, JSON_TYPE, ERRS[-rc - 1], strlen(ERRS[-rc - 1]));
            return;
        }
        if (rc < 0) {   /* CALI_SENS_E_STORE, or any code the table lacks: never a 200 */
            SET_CONST(resp, 500, ERR_STORE);
            return;
        }
    }
    cali_json_t j;
    cali_json_begin(&j, s_json, sizeof s_json);
    cali_sensors_api_json(&j, cali_uptime_ms());
    finish_json(&j, resp);
}

int cali_web_handle(const cali_http_req_t *req, cali_http_resp_t *resp, void *ctx) {
    int get = strcmp(req->method, "GET") == 0;
    (void)ctx;
    if (strcmp(req->path, "/api/command") == 0) return api_command(req, resp);
    if (strcmp(req->path, "/api/log") == 0) return api_log(req, resp);
    /* the calictl web UI (R_FW_SHARED_UI) in every mode: over the setup hotspot it opens on the setup wizard
     * by itself; /app = the same (the manifest's start_url, old links) */
    if (get && (strcmp(req->path, "/") == 0 || strcmp(req->path, "/app") == 0)) {
        cali_ble_exp_activity(cali_uptime_ms());   /* a viewer opens the page: reconnect now (R_FW_BLE_IDLE) */
        cali_session_input(cali_uptime_ms());      /* opening the page is input (R_FW_BLE_VIEWER_KEEP) */
        set_static(resp, HTML_TYPE, WEB_APP_HTML_GZ, WEB_APP_HTML_GZ_LEN, NO_CACHE);
        resp->content_encoding = "gzip";
        return 1;
    }
    for (size_t i = 0; get && i < N_OF(PWA_ASSETS); i++) {   /* "Add to Home Screen", in every mode */
        if (strcmp(req->path, PWA_ASSETS[i].path) == 0) {
            /* the manifest + sw.js revalidate every load like the page (an OTA shows at once); an
             * icon is fresh a day (a reflash shows by tomorrow), then a cheap 304 — never immutable:
             * its URL never changes */
            set_static(resp, PWA_ASSETS[i].type, PWA_ASSETS[i].body, PWA_ASSETS[i].len,
                       strncmp(PWA_ASSETS[i].type, "image/", 6) == 0 ? "max-age=86400" : NO_CACHE);
            return 1;
        }
    }
    if (strcmp(req->path, "/api/pairing") == 0) {
        api_pairing(req, resp);
        return 1;
    }
    if (strcmp(req->path, "/api/ota") == 0) {
        api_ota(req, resp);
        return 1;
    }
    if (strcmp(req->path, "/api/auto_camper") == 0) {
        api_auto_camper(req, resp);
        return 1;
    }
    if (strcmp(req->path, "/api/thermostat") == 0) {
        api_thermostat(req, resp);
        return 1;
    }
    if (strcmp(req->path, "/api/pi_wake") == 0) {
        api_pi_wake(req, resp);
        return 1;
    }
    if (strcmp(req->path, "/api/pi_halt") == 0) {
        api_pi_halt(req, resp);
        return 1;
    }
    if (strcmp(req->path, "/api/ble") == 0) {
        api_ble(req, resp);
        return 1;
    }
    if (strcmp(req->path, "/api/pi_wake_setting") == 0) {
        api_pi_wake_setting(req, resp);
        return 1;
    }
    if (strcmp(req->path, "/api/display") == 0) {
        api_display(req, resp);
        return 1;
    }
    if (strcmp(req->path, "/api/ux") == 0) {
        api_ux(req, resp);
        return 1;
    }
    if (strcmp(req->path, "/api/ux_setting") == 0) {
        api_ux_setting(req, resp);
        return 1;
    }
    if (strcmp(req->path, "/api/experimental") == 0) {
        api_experimental(req, resp);
        return 1;
    }
    if (strcmp(req->path, "/api/sensors") == 0) {
        api_sensors(req, resp);
        return 1;
    }
    if (strcmp(req->path, "/api/lora") == 0) {
        api_lora(req, resp);
        return 1;
    }
    if (strcmp(req->path, "/api/hub") == 0) {
        api_hub(req, resp);
        return 1;
    }
    if (strcmp(req->path, "/api/hub_key") == 0) {
        api_hub_key(req, resp);
        return 1;
    }
    if (strcmp(req->path, "/api/hub_app") == 0) {
        api_hub_app(req, resp);
        return 1;
    }
    if (strcmp(req->path, "/api/backup") == 0) {
        api_backup(req, resp);
        return 1;
    }
    if (strcmp(req->path, "/api/restore") == 0) {
        api_restore(req, resp);
        return 1;
    }
    if (get && strcmp(req->path, "/device") == 0) {    /* the WiFi recovery page, in every mode */
        set_static(resp, HTML_TYPE, WEB_INDEX_HTML, WEB_INDEX_HTML_LEN, NO_CACHE);
        return 1;
    }
    if (strcmp(req->path, "/api/state") == 0) {
        if (get) api_state(req, resp);
        else SET_CONST(resp, 405, ERR_METHOD);
        return 1;
    }
    if (strcmp(req->path, "/api/setup") == 0) {
        if (strcmp(req->method, "POST") == 0) api_setup_post(req, resp);
        else SET_CONST(resp, 405, ERR_METHOD);
        return 1;
    }
    if (strcmp(req->path, "/api/wifi") == 0) {
        if (get) {
            api_wifi_get(resp);
        } else if (strcmp(req->method, "POST") == 0) {
            api_wifi_post(req, resp);
        } else if (strcmp(req->method, "DELETE") == 0) {
            cali_wifi_run_forget();
            SET_CONST(resp, 200, OK_BODY);
        } else {
            SET_CONST(resp, 405, ERR_METHOD);
        }
        return 1;
    }
    if (wifi_mode() == CALI_WIFI_MODE_SETUP) {
        /* captive portal: an OS probe gets the absolute setup address (its Host is some probe domain),
         * so the OS's captive sheet opens the UI (the setup wizard); anything else goes home */
        resp->status = 302;
        resp->location = cali_captive_is_probe(req->path) ? PROBE_TARGET : "/";
        return 1;
    }
    return 0;
}

int cali_web_init(const cali_net_t *net, const cali_transport_t *t, uint16_t port) {
    s_t = t;
    return cali_http_init(net, port, cali_web_handle, NULL);
}

void cali_web_poll(uint64_t now_ms) {
    cali_http_poll(now_ms);
    if (s_restart_at && cali_http_busy() && now_ms < s_restart_by) {   /* still sending: 1 s after its last byte */
        s_restart_at = now_ms + 1000;
    } else if (s_restart_at && (now_ms >= s_restart_at || now_ms >= s_restart_by)) {
        s_restart_at = 0;
        cali_restart();
    }
}

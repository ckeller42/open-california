/* wifi_run.c — the WiFi runtime (#154): feeds cali_net events and ticks into the pure WiFi SM
 * (wifi_sm.c) and runs the actions it returns on cali_net, the captive DNS and the kv store.
 * Contract: include/cali_wifi_run.h. Proven by tests/firmware/test_session_fake.py (a fake cali_net,
 * next to the BLE session) and tests/firmware/test_web_e2e.py (host_main --http, net_host.c's fake
 * WiFi).
 *
 * C99, no malloc, no ESP-IDF/POSIX headers. Everything runs on the one task that runs the tick; the
 * net sink is called only from the platform's poll on that task (cali_net.h), so feeding the SM from
 * it never re-enters a step: an action's outcome arrives as an event on a later poll.
 */
#include "cali_wifi_run.h"

#include <string.h>

#include "cali_ap_identity.h"
#include "cali_captive.h"
#include "cali_diag.h"
#include "cali_platform.h"
#include "cali_runner.h"
#include "pairing_consts.h"

#define RSSI_EVERY_MS 1000u

static struct {
    const cali_net_t *net;           /* NULL = WiFi off (not initialised) */
    cali_wifi_state_t sm;
    char ssid[NET_SSID_MAX + 1];     /* the station credentials (a copy: callers zero theirs) */
    char psk[NET_PSK_MAX + 1];
    int have_creds;
    /* G2: the joined creds a replacement (WEV_CREDS_REPLACE) left; WACT_RESTORE_PREV puts them back.
     * RAM only: a reboot mid-replacement boots the new, unjoined creds as a setup-flow join (as before
     * G2) — the window is one join (<= the platform's join timeout), and the PSK is not kept in flash twice. */
    char prev_ssid[NET_SSID_MAX + 1];
    char prev_psk[NET_PSK_MAX + 1];
    int have_prev;
    int reverted;                    /* the last replacement failed and the previous network is back */
    int creds_ok;                    /* the creds joined (kv CALI_WIFI_KEY_OK says so, or GOT_IP did) */
    uint32_t ip;                     /* while ONLINE */
    int rssi;
    uint64_t rssi_at;                /* last sta_rssi() refresh on a tick; 0 = due at the next tick */
    cali_net_ap_t scan[NET_SCAN_MAX];
    int nscan;
    int scan_in_flight;              /* net->scan() started, its SCAN_DONE not seen yet */
    int scan_wanted;                 /* held back by the BLE-pairing gate: start on a later tick */
    int scanned;                     /* a scan started since init (scan_at is valid) */
    uint64_t scan_at;                /* when the last scan started (the tick's clock) */
    uint64_t now;                    /* the last tick's now_ms */
    int join_failed;                 /* a STA_START that could not start: FAILED(OTHER) next tick */
    int ap_running;                  /* ap_start() succeeded and no WACT_AP_STOP since */
    char ap_ssid[NET_SSID_MAX + 1];  /* the hotspot's name, set when it starts (the "up" log line) */
    uint32_t last_fail;              /* the last WACT_LOG_REASON's reason; NONE after CREDS_SET/GOT_IP */
    uint32_t last_ip;                /* the previous lease (wifi_up's ip_changed; the address is never logged) */
    uint64_t up_at;                  /* now of the last GOT_IP (wifi_down's dur_ms) */
} W;

/* The stored creds have not joined yet (CALI_WIFI_KEY_OK "0"). */
static void mark_unjoined(void) {
    W.creds_ok = 0;
    (void)cali_kv_set(CALI_WIFI_KEY_OK, "0", 1);
}

static void wipe_creds(void) {
    memset(W.ssid, 0, sizeof W.ssid);
    memset(W.psk, 0, sizeof W.psk);
    W.have_creds = 0;
}

static void wipe_prev(void) {
    memset(W.prev_ssid, 0, sizeof W.prev_ssid);
    memset(W.prev_psk, 0, sizeof W.prev_psk);
    W.have_prev = 0;
}

static int creds_ok_len(size_t ssid_len, size_t psk_len) {
    return ssid_len >= 1 && ssid_len <= NET_SSID_MAX && (!psk_len || (psk_len >= NET_PSK_MIN && psk_len <= NET_PSK_MAX));
}

/* 0 ok: ssid 1..NET_SSID_MAX, psk empty (open) or NET_PSK_MIN..NET_PSK_MAX, both copied. */
static int copy_creds(const char *ssid, size_t ssid_len, const char *psk, size_t psk_len) {
    if (!creds_ok_len(ssid_len, psk_len)) return -1;
    wipe_creds();
    memcpy(W.ssid, ssid, ssid_len);
    memcpy(W.psk, psk, psk_len);
    W.have_creds = 1;
    return 0;
}

static void start_scan(void) {
    if (W.scan_in_flight) return;          /* one at a time: its SCAN_DONE brings the list */
    if (cali_runner_in_flow()) {            /* R15: never while BLE pairs; the tick retries */
        W.scan_wanted = 1;
        return;
    }
    W.scan_wanted = 0;
    if (W.net->scan() == 0) {
        W.scan_in_flight = 1;
        W.scanned = 1;
        W.scan_at = W.now;
    }
}

static const char *reason_name(uint32_t r) {
    switch (r) {
    case CALI_NET_REASON_NOT_FOUND: return "not_found";
    case CALI_NET_REASON_AUTH: return "auth";
    default: return "other";
    }
}

static void run_action(const cali_wifi_action_t *a) {
    switch (a->act) {
    case WACT_AP_START:
        /* Idempotent: a forget/replace while the hotspot already runs (the SM emits AP_START on every
         * CREDS_FORGET) keeps it — no second ap_start, DNS re-bind or "setup hotspot up". A start
         * that failed is retried by the next AP_START. */
        if (!W.ap_running) {
            char psk[NET_PSK_MAX + 1];   /* never logged; wiped after the call */
            int idrc = cali_ap_identity(W.ap_ssid, psk);
            if (idrc == CALI_AP_UNSTORED) cali_log("wifi: setup hotspot password not stored");
            if (idrc < 0) cali_log("wifi: setup hotspot identity unavailable");
            else if (W.net->ap_start(W.ap_ssid, psk) != 0) cali_log("wifi: setup hotspot failed to start");
            else W.ap_running = 1;
            memset(psk, 0, sizeof psk);
            if (cali_captive_dns_start(W.net, NET_AP_ADDR_U32) != 0) cali_log("wifi: captive DNS unavailable");
        }
        start_scan();                      /* the setup page lists networks from the first GET */
        break;
    case WACT_AP_STOP:
        W.ap_running = 0;
        W.net->ap_stop();
        cali_captive_dns_stop();
        cali_log("wifi: setup hotspot closed");
        break;
    case WACT_STA_START:
        if (!W.have_creds) {
            W.join_failed = 1;
            break;
        }
        cali_log("wifi: joining %s", W.ssid);
        if (W.net->sta_start(W.ssid, W.psk) != 0) W.join_failed = 1;
        break;
    case WACT_STA_STOP:
        W.net->sta_stop();
        W.ip = 0;
        W.rssi = 0;
        break;
    case WACT_MDNS:
        W.net->mdns_announce(NET_HOSTNAME, NET_HTTP_PORT);
        break;
    case WACT_CLEAR_CREDS: {
        /* both erases always run; a missing key is not an error (cali_kv_erase) */
        int ok = cali_kv_erase(CALI_WIFI_KEY_SSID) == 0;
        ok = cali_kv_erase(CALI_WIFI_KEY_PSK) == 0 && ok;
        mark_unjoined();
        wipe_creds();
        cali_log(ok ? "wifi: credentials cleared" : "wifi: credential erase failed");
        break;
    }
    case WACT_RESTORE_PREV: {
        /* the replacement failed: the joined creds come back, in RAM and in the kv store (web.c /
         * the console stored the replacement there), still "joined" — the SM retries them */
        int ok;
        if (!W.have_prev) break;   /* never: CREDS_REPLACE is fed only with a fallback stashed */
        (void)copy_creds(W.prev_ssid, strlen(W.prev_ssid), W.prev_psk, strlen(W.prev_psk));
        wipe_prev();
        ok = cali_kv_set(CALI_WIFI_KEY_SSID, W.ssid, strlen(W.ssid)) == 0;
        ok = cali_kv_set(CALI_WIFI_KEY_PSK, W.psk, strlen(W.psk)) == 0 && ok;
        ok = cali_kv_set(CALI_WIFI_KEY_OK, "1", 1) == 0 && ok;
        W.creds_ok = 1;
        W.reverted = 1;
        cali_log("wifi: replacement failed, back to %s", W.ssid);
        if (!ok) cali_log("wifi: storing the restored credentials failed");
        break;
    }
    case WACT_LOG_REASON:
        W.last_fail = a->arg ? a->arg : CALI_NET_REASON_OTHER;   /* the page shows why (R23) */
        cali_log("wifi: failed %s", reason_name(a->arg));
        cali_diag_evt("net", "\"err\":\"join\",\"reason\":\"%s\"", reason_name(a->arg));
        break;
    default:
        break;
    }
}

/* One SM step; `skip` = an action kind not to run (-1: run all). */
static void feed_skip(uint8_t ev, uint64_t arg, int skip) {
    cali_wifi_action_t acts[WIFI_MAX_ACTIONS];
    int n = cali_wifi_step(&W.sm, ev, arg, acts);
    for (int i = 0; i < n; i++)
        if (acts[i].act != skip) run_action(&acts[i]);
}

static void feed(uint8_t ev, uint64_t arg) { feed_skip(ev, arg, -1); }

static void on_net(const cali_net_event_t *e, void *ctx) {
    (void)ctx;
    switch (e->ev) {
    case CALI_NET_EV_STA_GOT_IP:
        feed(WEV_GOT_IP, 0);
        if (W.sm.st == WIFI_ONLINE) {
            if (!W.creds_ok && cali_kv_set(CALI_WIFI_KEY_OK, "1", 1) == 0) W.creds_ok = 1;   /* once, not per rejoin */
            wipe_prev();                   /* joined: a replacement succeeded, or the fallback is back */
            if (!W.reverted) W.last_fail = CALI_NET_REASON_NONE;   /* reverted: the page says why */
            W.ip = e->ip;
            W.rssi = W.net->sta_rssi();
            W.rssi_at = 0;
            cali_diag_evt("wifi_up", "\"rssi\":%d,\"ip_changed\":%s", W.rssi, W.last_ip && W.last_ip != e->ip ? "true" : "false");
            W.last_ip = e->ip;
            W.up_at = W.now;
            cali_log("wifi: online %u.%u.%u.%u", (unsigned)(e->ip >> 24), (unsigned)(e->ip >> 16 & 0xffu),
                     (unsigned)(e->ip >> 8 & 0xffu), (unsigned)(e->ip & 0xffu));
        }
        break;
    case CALI_NET_EV_STA_LOST: {
        if (W.sm.st == WIFI_ONLINE) {    /* logged before the SM's STA_STOP runs */
            cali_diag_evt("wifi_down", "\"reason\":\"lost\",\"rssi\":%d,\"dur_ms\":%llu", W.rssi,
                          (unsigned long long)(W.now - W.up_at));
            W.ip = 0;
            W.rssi = 0;
            cali_log("wifi: lost");
        }
        feed(WEV_LOST, 0);
        break;
    }
    case CALI_NET_EV_STA_FAILED:
        feed(WEV_FAILED, (uint64_t)e->reason);
        break;
    case CALI_NET_EV_AP_STARTED:
        feed(WEV_AP_STARTED, 0);
        cali_log("wifi: setup hotspot up (%s)", W.ap_ssid);
        break;
    case CALI_NET_EV_SCAN_DONE: {
        int n = e->scan && e->nscan > 0 ? e->nscan : 0;
        W.scan_in_flight = 0;
        if (e->nscan < 0) break;           /* refused/aborted/timed out: keep the last good list */
        if (n > NET_SCAN_MAX) n = NET_SCAN_MAX;
        /* one entry per SSID, the strongest (mesh/multi-AP networks repeat it, #273 M9) */
        W.nscan = 0;
        for (int i = 0; i < n; i++) {
            cali_net_ap_t ap = e->scan[i];
            int j = 0;
            ap.ssid[NET_SSID_MAX] = '\0';
            while (j < W.nscan && strcmp(W.scan[j].ssid, ap.ssid) != 0) j++;
            if (j == W.nscan) W.scan[W.nscan++] = ap;
            else if (ap.rssi > W.scan[j].rssi) W.scan[j] = ap;
        }
        break;
    }
    case CALI_NET_EV_AP_STOPPED:
        /* the hotspot is down (asked for, or the platform lost it): the next WACT_AP_START must
         * really start it again, not trust the idempotence bookkeeping */
        W.ap_running = 0;
        break;
    default:
        break;
    }
}

/* A new attempt: the previous attempt's failure reason and revert no longer apply. */
static void new_attempt(void) {
    W.last_fail = CALI_NET_REASON_NONE;
    W.reverted = 0;
}

static void feed_creds_set(void) {
    new_attempt();
    wipe_prev();
    feed(WEV_CREDS_SET, 0);
}

void cali_wifi_run_init(const cali_net_t *net) {
    memset(&W, 0, sizeof W);
    W.net = net;
    if (net) net->set_sink(on_net, NULL);
}

void cali_wifi_run_boot(void) {
    char ssid[NET_SSID_MAX + 1], psk[NET_PSK_MAX + 1];
    size_t ssid_len = sizeof ssid - 1, psk_len = sizeof psk - 1;
    char joined = '1';
    size_t joined_len = 1;
    int ok;
    if (!W.net) return;
    ok = cali_kv_get(CALI_WIFI_KEY_SSID, ssid, &ssid_len) == CALI_KV_OK && cali_kv_get(CALI_WIFI_KEY_PSK, psk, &psk_len) == CALI_KV_OK &&
         copy_creds(ssid, ssid_len, psk, psk_len) == 0;
    memset(psk, 0, sizeof psk);
    if (cali_kv_get(CALI_WIFI_KEY_OK, &joined, &joined_len) != CALI_KV_OK) joined = '1';   /* missing: legacy, trusted */
    W.creds_ok = ok && joined == '1';
    if (ok && !W.creds_ok) {   /* never joined (saved, then a power cut): the setup flow's join */
        feed(WEV_BOOT_NO_CREDS, 0);
        feed_creds_set();
        return;
    }
    feed(ok ? WEV_BOOT_WITH_CREDS : WEV_BOOT_NO_CREDS, 0);
}

void cali_wifi_run_tick(uint64_t now_ms) {
    if (!W.net) return;
    W.now = now_ms;
    if (W.join_failed) {                   /* a join that never started fails like a real one */
        W.join_failed = 0;
        feed(WEV_FAILED, CALI_NET_REASON_OTHER);
    }
    feed(WEV_TICK, now_ms);
    if (W.scan_wanted && !cali_runner_in_flow()) start_scan();
    if (W.sm.st == WIFI_ONLINE && (W.rssi_at == 0 || now_ms - W.rssi_at >= RSSI_EVERY_MS)) {
        W.rssi = W.net->sta_rssi();
        W.rssi_at = now_ms;
    }
}

void cali_wifi_run_set_creds(const char *ssid, const char *psk) {
    uint8_t st = W.sm.st;
    if (!W.net || !ssid || !psk) return;
    /* The same network again while it joins or is joined (the setup page's retry of a POST whose
     * answer got lost — the first one arrived): keep that join, never restart it. */
    if (W.have_creds && (st == WIFI_CONNECTING || st == WIFI_ONLINE) && strcmp(ssid, W.ssid) == 0 &&
        strcmp(psk, W.psk) == 0)
        return;
    if (!creds_ok_len(strlen(ssid), strlen(psk))) return;
    /* G2: replacing creds that joined (joined_once 1) keeps them as the fallback; replacing a
     * replacement (WIFI_REPLACING) keeps the fallback it already has. */
    if (W.have_creds && W.sm.joined_once == 1 &&
        (st == WIFI_CONNECTING || st == WIFI_ONLINE || st == WIFI_RETRYING || st == WIFI_SETUP_AP_RETRYING)) {
        memcpy(W.prev_ssid, W.ssid, sizeof W.prev_ssid);
        memcpy(W.prev_psk, W.psk, sizeof W.prev_psk);
        W.have_prev = 1;
    }
    (void)copy_creds(ssid, strlen(ssid), psk, strlen(psk));
    /* ponytail: the caller stored the creds a moment before this; a power cut in between keeps the
     * previous flag. Writing "0" before the creds (in web.c/console.c) closes it if it ever matters. */
    mark_unjoined();
    if (st == WIFI_SETUP_AP || (st == WIFI_SETUP_AP_RETRYING && !W.have_prev)) {   /* #598: a reopened hotspot with a saved network replaces */
        feed_creds_set();
    } else if (W.have_prev && W.sm.joined_once) {
        /* a joined station gets new creds: station down, hotspot up, join them; a failure restores
         * the previous creds (WACT_RESTORE_PREV) instead of clearing them */
        cali_log("wifi: credentials replaced, reconnecting");
        W.ip = 0;
        W.rssi = 0;
        new_attempt();
        feed(WEV_CREDS_REPLACE, 0);
    } else if (st != WIFI_UNPROVISIONED) {
        /* Online, retrying or mid-join: the SM takes new creds only in setup. Go there the way a
         * forget does — station down, hotspot up — but keep the new creds (the caller stored them;
         * no WACT_CLEAR_CREDS), then join them as typed-in-setup creds (a failure clears them and
         * stays in setup, like any setup-flow typo). */
        cali_log("wifi: credentials replaced, reconnecting");
        W.ip = 0;
        W.rssi = 0;
        feed_skip(WEV_CREDS_FORGET, 0, WACT_CLEAR_CREDS);
        feed_creds_set();
    }
}

void cali_wifi_run_forget(void) {
    if (!W.net) return;
    W.ip = 0;
    W.rssi = 0;
    W.reverted = 0;
    wipe_prev();
    feed(WEV_CREDS_FORGET, 0);
}

const cali_wifi_state_t *cali_wifi_run_state(void) { return &W.sm; }

void cali_wifi_run_scan(void) {
    if (W.net) start_scan();
}

void cali_wifi_run_scan_auto(void) {
    if (W.net && (!W.scanned || W.now - W.scan_at >= NET_SCAN_MIN_INTERVAL_MS)) start_scan();
}

const char *cali_wifi_run_ssid(void) { return W.have_creds ? W.ssid : NULL; }

int cali_wifi_run_reverted(void) { return W.reverted; }

uint32_t cali_wifi_run_ip(void) { return W.sm.st == WIFI_ONLINE ? W.ip : 0; }

int cali_wifi_run_rssi(void) { return W.sm.st == WIFI_ONLINE ? W.rssi : 0; }

const char *cali_wifi_run_last_fail(void) {
    return W.last_fail == CALI_NET_REASON_NONE ? NULL : reason_name(W.last_fail);
}

int cali_wifi_run_scan_list(const cali_net_ap_t **out) {
    if (out) *out = W.scan;
    return W.nscan;
}

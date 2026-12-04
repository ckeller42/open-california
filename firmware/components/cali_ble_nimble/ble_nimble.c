/* ble_nimble.c — cali_transport_t on NimBLE (#154): the Linux host build and ESP-IDF.
 *
 * The GAP/SM sequence is the proven spike's (firmware/host/spike_main.c): active scan matching the
 * advertised name, ble_gap_connect, ble_gap_security_initiate, BLE_GAP_EVENT_PASSKEY_ACTION
 * (INPUT) -> ble_sm_inject_io, BLE_GAP_EVENT_ENC_CHANGE, ble_gattc_read. Contract:
 * cali_core/include/cali_transport.h; init order: cali_ble_nimble.h.
 *
 * GATT: every read/write/subscribe/discovery is queued and run one at a time (ATT allows one
 * outstanding request per bearer). discover() walks ble_gattc_disc_all_chrs over the full handle
 * range and builds char_short -> (handles, properties); the short id is bytes 12-13 of the
 * little-endian 128-bit UUID, accepted only when the other 14 bytes equal CODEC_UUID_FMT's base.
 * connect_bonded() re-encrypts by itself once connected (ble_gap_security_initiate with the stored
 * LTK: ENC_OK / ENC_FAIL, never a passkey). Every heartbeat and control-write completion is reported
 * (HEARTBEAT / WRITTEN); a control write passes the allow-list (cali_ctl_write_ok) first.
 * A read/heartbeat of a char not yet in the table (e.g. the 1004 verify read right after pairing)
 * first looks it up with ble_gattc_disc_chrs_by_uuid.
 * GATT cache (R_FW_GATT_CACHE): a discovered table (char handles, properties, and each CCCD once a
 * subscribe found it) is kept in RAM for the peer it came from (the link's identity address,
 * ble_addr_cmp). A later discover() on a link to the same peer still runs the MTU exchange, then
 * takes the table from the cache instead of ble_gattc_disc_all_chrs, and a subscribe with a known
 * CCCD writes it without the descriptor search. Never in NVS: each boot discovers afresh. Dropped
 * (the next discover() walks the table again; the failing op is reported as before) on: an ATT
 * Invalid Handle / Attribute Not Found from any op, a notification/indication on a handle not in a
 * complete table (e.g. Service Changed), pair()/remove_bond()/any deleted bond, a different peer.
 * disconnect() during a connect cancels it; until that cancel's CONNECT event arrives a scan is
 * deferred (NimBLE refuses it) and a link that completed anyway is dropped. A connect while our own
 * dropped link still holds NimBLE's one connection slot (its DISCONNECT not yet in) waits for that
 * drop, then starts (#381). A GATT op that fails
 * ENOTCONN (the link is going down) is not reported: the queue is dropped and DISCONNECTED follows.
 * scan_window() (R_FW_SENSORS) runs a passive ble_gap_disc of its own: refused while the runner's
 * scan or a connect is under way, cancelled by either (a connect, start_scan), and its reports with
 * manufacturer data go out as CALI_TEV_ADV instead of matching the unit's name.
 */
/* CALI_TEST_LATE_IO_CAP: a host-only regression build (make cali-host-jw) that reproduces the
 * 2026-09-26 calictl bug — the passkey IO capability arrives only once pairing is already under
 * way, so SMP negotiates Just Works and the unit refuses it. tests/firmware/test_host_e2e.py
 * proves the fake unit catches that. Never in a device build. */
#if defined(CALI_TEST_LATE_IO_CAP) && defined(ESP_PLATFORM)
#error "CALI_TEST_LATE_IO_CAP is a host test build only"
#endif

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "psa/crypto.h"

#include "host/ble_hs.h"
#include "host/ble_store.h"
#include "host/ble_uuid.h"

#include "cali_ble_nimble.h"
#include "cali_control.h"
#include "cali_diag.h"
#include "cali_platform.h"
#include "cali_sensors.h"
#include "cali_transport.h"
#include "cali_web.h"
#include "codec.h"
#include "codec_chars.h"

#define MAX_CHRS 40
#define CONNECT_TIMEOUT_MS 10000

struct chr {
    uint16_t short_id, def_handle, val_handle, end_handle; /* end_handle 0 = unknown */
    uint8_t props;
    uint16_t cccd;                          /* 0 = unknown (OP_SUB finds it) */
};

enum { OP_DISC, OP_READ, OP_WRITE_HB, OP_SUB, OP_WRITE };
struct op {
    uint8_t kind;
    uint16_t short_id;
    uint32_t counter;
    uint8_t len;                            /* OP_WRITE: the control frame */
    uint8_t data[CODEC_FRAME_MAX];
};
#define OPQ 48

static cali_tsink_t s_sink;
static void *s_sink_ctx;
static void (*s_on_sync)(void);
static uint8_t s_own_addr_type = BLE_OWN_ADDR_PUBLIC;
static uint8_t s_base[16];                  /* CODEC_UUID_FMT base, little-endian, short = 0 */

static char s_name[32];
static int s_scanning, s_found;
static ble_addr_t s_found_addr;
static int s_connecting, s_connect_cancelled;
static int s_scan_deferred;                 /* start_scan() while our connect cancel is in flight */
static uint16_t s_dying_conn = BLE_HS_CONN_HANDLE_NONE;   /* a link we terminated, until its DISCONNECT */
static int s_connect_deferred;              /* connect_to() waits for s_dying_conn's drop (#381) */
static ble_addr_t s_deferred_addr;
static int s_deferred_enc;
static int s_window;                        /* a passive scan window is open (sensors, R_FW_SENSORS):
                                               DISC reports go out as CALI_TEV_ADV */
static int s_encrypt_on_connect;            /* connect_bonded(): re-encrypt once the link is up */
static int s_probing;                       /* pair(): re-encrypting with the stored bond (the probe) */
static ble_addr_t s_probe_peer;             /* ... whose identity the bond is stored under */
static uint16_t s_conn = BLE_HS_CONN_HANDLE_NONE;
static int s_dying;                         /* a GATT op failed ENOTCONN: DISCONNECT is on its way */
static uintptr_t s_gen;                     /* bumped per link: stale GATT callbacks are dropped */

static struct chr s_chrs[MAX_CHRS];
static int s_nchrs, s_disc_done;
static struct op s_ops[OPQ];
static uint64_t s_op_t0;                    /* uptime the running op started (cali_diag_ble) */
static unsigned s_ophead, s_oplen;
static int s_op_busy;
static uint16_t s_cccd;                     /* OP_SUB: the CCCD handle found so far */
/* R_FW_GATT_CACHE: the last complete table, for s_cache_peer; RAM only (a reboot discovers afresh) */
static struct chr s_cache[MAX_CHRS];
static int s_ncache, s_cache_valid;
static ble_addr_t s_cache_peer;
static int s_dsc_past;                      /* OP_SUB: walked past the char (a declaration seen) */

static uint8_t s_buf[512];
static char s_identity[18];

static int gap_cb(struct ble_gap_event *ev, void *arg);
static void op_kick(void);
static void scan_deferred(void);
static void connect_deferred(void);

/* ---- helpers ------------------------------------------------------------------------------- */

static void emit(cali_tev_t ev, int status, uint16_t short_id, const uint8_t *data, size_t len,
                 const ble_addr_t *addr) {
    cali_tevent_t e;
    memset(&e, 0, sizeof e);
    e.ev = ev;
    e.status = status;
    e.char_short = short_id;
    e.data = data;
    e.len = len;
    if (addr) {
        snprintf(e.addr, sizeof e.addr, "%02X:%02X:%02X:%02X:%02X:%02X", addr->val[5], addr->val[4],
                 addr->val[3], addr->val[2], addr->val[1], addr->val[0]);
    }
    if (s_sink) s_sink(&e, s_sink_ctx);
}

/* "0000xxxx-6c77-..." -> 16 bytes little-endian (the string is big-endian, NimBLE stores LE). */
static int uuid_le_from_str(const char *s, uint8_t le[16]) {
    uint8_t be[16] = {0};
    int n = 0;
    for (const char *p = s; *p && n < 32; p++) {
        int v;
        if (*p == '-') continue;
        if (*p >= '0' && *p <= '9') v = *p - '0';
        else if (*p >= 'a' && *p <= 'f') v = *p - 'a' + 10;
        else if (*p >= 'A' && *p <= 'F') v = *p - 'A' + 10;
        else return -1;
        if (n % 2 == 0) be[n / 2] = (uint8_t)(v << 4);
        else be[n / 2] |= (uint8_t)v;
        n++;
    }
    if (n != 32) return -1;
    for (int i = 0; i < 16; i++) le[i] = be[15 - i];
    return 0;
}

static void uuid_for_short(uint16_t short_id, ble_uuid128_t *out) {
    out->u.type = BLE_UUID_TYPE_128;
    memcpy(out->value, s_base, 16);
    out->value[12] = (uint8_t)(short_id & 0xff);
    out->value[13] = (uint8_t)(short_id >> 8);
}

/* The short id of one of the unit's 128-bit UUIDs, or -1 for any other UUID. */
static int short_of(const ble_uuid_any_t *u) {
    if (u->u.type != BLE_UUID_TYPE_128) return -1;
    for (int i = 0; i < 16; i++) {
        if (i != 12 && i != 13 && u->u128.value[i] != s_base[i]) return -1;
    }
    return (u->u128.value[13] << 8) | u->u128.value[12];
}

static struct chr *find_short(uint16_t short_id) {
    for (int i = 0; i < s_nchrs; i++) {
        if (s_chrs[i].short_id == short_id) return &s_chrs[i];
    }
    return NULL;
}

static struct chr *find_val(uint16_t val_handle) {
    for (int i = 0; i < s_nchrs; i++) {
        if (s_chrs[i].val_handle == val_handle) return &s_chrs[i];
    }
    return NULL;
}

static void add_chr(const struct ble_gatt_chr *c, uint16_t short_id) {
    struct chr *x = find_short(short_id);
    if (!x) {
        if (s_nchrs >= MAX_CHRS) {
            cali_log("ble: char table full, %04x dropped", short_id);
            return;
        }
        x = &s_chrs[s_nchrs++];
    }
    x->short_id = short_id;
    x->def_handle = c->def_handle;
    x->val_handle = c->val_handle;
    x->end_handle = 0;
    x->props = c->properties;
    x->cccd = 0;
}

/* ---- GATT cache (R_FW_GATT_CACHE) ---------------------------------------------------------- */

static void cache_drop(const char *why) {
    if (s_cache_valid) cali_log("ble: GATT cache dropped (%s)", why);
    s_cache_valid = 0;
}

/* Every bond deletion goes through here: a forgotten or re-paired peer is discovered afresh. */
static int forget_peer(const ble_addr_t *peer) {
    cache_drop("bond deleted");
    return ble_store_util_delete_peer(peer);
}

static int link_peer(ble_addr_t *out) {
    struct ble_gap_conn_desc desc;
    if (ble_gap_conn_find(s_conn, &desc) != 0) return -1;
    *out = desc.peer_id_addr;
    return 0;
}

static void cache_store(void) {
    if (s_nchrs == 0 || link_peer(&s_cache_peer) != 0) return;
    memcpy(s_cache, s_chrs, sizeof s_chrs);
    s_ncache = s_nchrs;
    s_cache_valid = 1;
}

/* The table from the cache when it is this link's peer's; 1 if taken. */
static int cache_take(void) {
    ble_addr_t peer;
    if (!s_cache_valid) return 0;
    if (link_peer(&peer) != 0) return 0;
    if (ble_addr_cmp(&peer, &s_cache_peer) != 0) {
        cache_drop("another peer");
        return 0;
    }
    memcpy(s_chrs, s_cache, sizeof s_chrs);
    s_nchrs = s_ncache;
    s_disc_done = 1;
    cali_log("ble: GATT table from cache (%d chars)", s_nchrs);
    return 1;
}

static uint16_t om_copy(struct os_mbuf *om) {
    uint16_t len = OS_MBUF_PKTLEN(om);
    if (len > sizeof s_buf) len = sizeof s_buf;
    os_mbuf_copydata(om, 0, len, s_buf);
    return len;
}

static void link_reset(void) {
    s_conn = BLE_HS_CONN_HANDLE_NONE;
    s_probing = 0;
    s_dying = 0;
    s_gen++;
    s_ophead = s_oplen = 0;
    s_op_busy = 0;
    s_nchrs = 0;
    s_disc_done = 0;
}

/* ---- GATT operation queue ------------------------------------------------------------------ */

static int op_push(uint8_t kind, uint16_t short_id, uint32_t counter, const uint8_t *data, size_t len) {
    if (s_conn == BLE_HS_CONN_HANDLE_NONE || s_dying) return BLE_HS_ENOTCONN;
    if (s_oplen >= OPQ) return BLE_HS_ENOMEM;
    if (len > CODEC_FRAME_MAX) return BLE_HS_EINVAL;
    struct op *o = &s_ops[(s_ophead + s_oplen) % OPQ];
    o->kind = kind;
    o->short_id = short_id;
    o->counter = counter;
    o->len = (uint8_t)len;
    if (len) memcpy(o->data, data, len);
    s_oplen++;
    op_kick();
    return 0;
}

/* An operation ended with `status` (0 = ok). Pops it first (the sink may call back into the
 * transport, e.g. disconnect() clears the queue), reports what the contract promises, then runs
 * the next one. */
static void op_finish(int status, const uint8_t *data, size_t len) {
    if (status == BLE_HS_ENOTCONN) {
        /* The link is going down: NimBLE fails the outstanding GATT procedure before it reports
         * the disconnect. Reporting that failure would make the session issue its next request on
         * the dying link — a GATT procedure NimBLE keeps for the connection handle, which the next
         * link reuses, stalling its ATT queue until the 30 s ATT timeout. Drop the whole queue
         * silently instead; DISCONNECTED (still reported: s_conn is kept) tells the caller. */
        s_dying = 1;
        s_gen++;
        s_ophead = s_oplen = 0;
        s_op_busy = 0;
        return;
    }
    struct op o = s_ops[s_ophead];
    if (status == BLE_HS_ATT_ERR(BLE_ATT_ERR_INVALID_HANDLE) || status == BLE_HS_ATT_ERR(BLE_ATT_ERR_ATTR_NOT_FOUND)) {
        cali_log("ble: ATT error 0x%02x on %04x (stale handles?)", (unsigned)(status - BLE_HS_ERR_ATT_BASE), o.short_id);
        cache_drop("ATT handle error");
    }
    s_ophead = (s_ophead + 1) % OPQ;
    s_oplen--;
    s_op_busy = 0;
    if (status == 0) {   /* disc (MTU + characteristics, char 0000) and sub: where a reconnect's time goes */
        static const char *const OP_NAME[] = {"disc", "read", "hb", "sub", "write"};   /* enum order */
        uint64_t now = cali_uptime_ms();
        cali_diag_ble(o.kind == OP_WRITE_HB ? CODEC_CHAR_HEARTBEAT : o.short_id, OP_NAME[o.kind],
                      (uint32_t)(now - s_op_t0), now);
    }
    switch (o.kind) {
    case OP_DISC: emit(CALI_TEV_DISCOVERED, status, 0, NULL, 0, NULL); break;
    case OP_READ: emit(CALI_TEV_READ, status, o.short_id, status ? NULL : data, status ? 0 : len, NULL); break;
    case OP_WRITE_HB:
        if (status) cali_log("ble: heartbeat write failed %d", status);
        emit(CALI_TEV_HEARTBEAT, status, CODEC_CHAR_HEARTBEAT, NULL, 0, NULL);
        break;
    case OP_SUB:
        if (status) cali_log("ble: subscribe %04x failed %d", o.short_id, status);
        break;
    case OP_WRITE:
        if (status) cali_log("ble: write %04x failed %d", o.short_id, status);
        emit(CALI_TEV_WRITTEN, status, o.short_id, NULL, 0, NULL);
        break;
    default: break;
    }
    op_kick();
}

static int on_read(uint16_t conn, const struct ble_gatt_error *err, struct ble_gatt_attr *attr, void *arg) {
    (void)conn;
    if ((uintptr_t)arg != s_gen) return 0;
    if (err->status == 0 && attr) {
        uint16_t len = om_copy(attr->om);
        op_finish(0, s_buf, len);
    } else {
        op_finish(err->status ? err->status : BLE_HS_EUNKNOWN, NULL, 0);
    }
    return 0;
}

static int on_written(uint16_t conn, const struct ble_gatt_error *err, struct ble_gatt_attr *attr, void *arg) {
    (void)conn; (void)attr;
    if ((uintptr_t)arg != s_gen) return 0;
    op_finish(err->status, NULL, 0);
    return 0;
}

/* Issue the op's ATT request on a known char. Returns 0 if started. */
static int op_issue(struct op *o, struct chr *c) {
    void *gen = (void *)s_gen;
    if (o->kind == OP_READ) return ble_gattc_read(s_conn, c->val_handle, on_read, gen);
    if (o->kind == OP_WRITE) return ble_gattc_write_flat(s_conn, c->val_handle, o->data, o->len, on_written, gen);
    /* OP_WRITE_HB: 4-byte big-endian counter, with response (as calictl.device's heartbeat) */
    uint8_t v[4] = {(uint8_t)(o->counter >> 24), (uint8_t)(o->counter >> 16),
                    (uint8_t)(o->counter >> 8), (uint8_t)o->counter};
    return ble_gattc_write_flat(s_conn, c->val_handle, v, sizeof v, on_written, gen);
}

static int on_lookup(uint16_t conn, const struct ble_gatt_error *err, const struct ble_gatt_chr *chr, void *arg) {
    (void)conn;
    if ((uintptr_t)arg != s_gen) return 0;
    struct op *o = &s_ops[s_ophead];
    if (err->status == 0) {
        add_chr(chr, o->short_id);
        return 0;
    }
    if (err->status != BLE_HS_EDONE) {
        op_finish(err->status, NULL, 0);
        return 0;
    }
    struct chr *c = find_short(o->short_id);
    int rc = c ? op_issue(o, c) : BLE_HS_ENOENT;
    if (rc != 0) op_finish(rc, NULL, 0);
    return 0;
}

static int on_disc_chr(uint16_t conn, const struct ble_gatt_error *err, const struct ble_gatt_chr *chr, void *arg) {
    (void)conn;
    if ((uintptr_t)arg != s_gen) return 0;
    if (err->status == 0) {
        int sh = short_of(&chr->uuid);
        if (sh >= 0) add_chr(chr, (uint16_t)sh);
        return 0;
    }
    if (err->status != BLE_HS_EDONE) {
        op_finish(err->status, NULL, 0);
        return 0;
    }
    /* A char's descriptors end before the next declaration of ours (else 0xffff); a foreign
     * declaration in between is caught by on_dsc, which stops at the first declaration UUID. */
    for (int i = 0; i < s_nchrs; i++) {
        uint16_t end = 0xffff;
        for (int j = 0; j < s_nchrs; j++) {
            if (s_chrs[j].def_handle > s_chrs[i].val_handle && s_chrs[j].def_handle - 1 < end)
                end = (uint16_t)(s_chrs[j].def_handle - 1);
        }
        s_chrs[i].end_handle = end;
    }
    s_disc_done = 1;
    cache_store();
    op_finish(0, NULL, 0);
    return 0;
}

static int cccd_enable(uint16_t cccd) {
    static const uint8_t enable[2] = {0x01, 0x00};           /* notifications on */
    return ble_gattc_write_flat(s_conn, cccd, enable, sizeof enable, on_written, (void *)s_gen);
}

static int on_dsc(uint16_t conn, const struct ble_gatt_error *err, uint16_t chr_val_handle,
                  const struct ble_gatt_dsc *dsc, void *arg) {
    (void)conn; (void)chr_val_handle;
    if ((uintptr_t)arg != s_gen) return 0;
    if (err->status == 0) {
        uint16_t u16 = dsc->uuid.u.type == BLE_UUID_TYPE_16 ? dsc->uuid.u16.value : 0;
        if (u16 == BLE_ATT_UUID_PRIMARY_SERVICE || u16 == BLE_ATT_UUID_SECONDARY_SERVICE ||
            u16 == BLE_ATT_UUID_CHARACTERISTIC)
            s_dsc_past = 1;
        else if (!s_dsc_past && !s_cccd && u16 == BLE_GATT_DSC_CLT_CFG_UUID16)
            s_cccd = dsc->handle;
        return 0;
    }
    if (err->status != BLE_HS_EDONE) {
        op_finish(err->status, NULL, 0);
        return 0;
    }
    if (!s_cccd) {
        op_finish(BLE_HS_ENOENT, NULL, 0);
        return 0;
    }
    struct chr *c = find_short(s_ops[s_ophead].short_id);
    if (c) {
        c->cccd = s_cccd;
        if (s_cache_valid) memcpy(s_cache, s_chrs, sizeof s_chrs);   /* valid = this link's peer's */
    }
    int rc = cccd_enable(s_cccd);
    if (rc != 0) op_finish(rc, NULL, 0);
    return 0;
}

/* OP_DISC, step 1: the ATT MTU exchange (as BlueZ does for calictl on connect). Without it the
 * link keeps the 23-byte default and a notification carries only 20 bytes — energy's 22-byte
 * frame would arrive truncated. A refused/failed exchange is logged, never fatal: discovery runs
 * either way (reads still return up to MTU-1 bytes). */
/* OP_DISC, step 2: the table from the cache (the op ends here, ok) or ble_gattc_disc_all_chrs. */
static int disc_start(void *gen) {
    if (cache_take()) {
        op_finish(0, NULL, 0);
        return 0;
    }
    return ble_gattc_disc_all_chrs(s_conn, 1, 0xffff, on_disc_chr, gen);
}

static int on_mtu(uint16_t conn, const struct ble_gatt_error *err, uint16_t mtu, void *arg) {
    (void)conn; (void)mtu;
    if ((uintptr_t)arg != s_gen) return 0;
    if (err->status == BLE_HS_ENOTCONN) {
        op_finish(err->status, NULL, 0);
        return 0;
    }
    if (err->status != 0) cali_log("ble: MTU exchange failed %d", err->status);
    int rc = disc_start(arg);
    if (rc != 0) op_finish(rc, NULL, 0);
    return 0;
}

static int op_begin(struct op *o) {
    void *gen = (void *)s_gen;
    struct chr *c;
    int rc;
    switch (o->kind) {
    case OP_DISC:
        s_nchrs = 0;
        s_disc_done = 0;
        rc = ble_gattc_exchange_mtu(s_conn, on_mtu, gen);
        if (rc == 0) return 0;                          /* on_mtu starts the discovery */
        if (rc != BLE_HS_EALREADY) cali_log("ble: MTU exchange not started %d", rc);
        return disc_start(gen);
    case OP_READ:
    case OP_WRITE_HB:
    case OP_WRITE:
        c = find_short(o->short_id);
        if (c) return op_issue(o, c);
        if (s_disc_done) return BLE_HS_ENOENT;
        {
            ble_uuid128_t u;
            uuid_for_short(o->short_id, &u);
            return ble_gattc_disc_chrs_by_uuid(s_conn, 1, 0xffff, &u.u, on_lookup, gen);
        }
    case OP_SUB:
        c = find_short(o->short_id);
        if (c && c->cccd) return cccd_enable(c->cccd);             /* R_FW_GATT_CACHE: known CCCD */
        if (!c || !c->end_handle) return BLE_HS_ENOENT;
        if (c->end_handle <= c->val_handle) return BLE_HS_ENOENT;   /* no descriptors */
        s_cccd = 0;
        s_dsc_past = 0;
        return ble_gattc_disc_all_dscs(s_conn, c->val_handle, c->end_handle, on_dsc, gen);
    default:
        return BLE_HS_EINVAL;
    }
}

static void op_kick(void) {
    if (s_op_busy || !s_oplen) return;
    s_op_t0 = cali_uptime_ms();
    s_op_busy = 1;                       /* before op_begin: a cached discovery finishes inside it */
    int rc = op_begin(&s_ops[s_ophead]);
    if (rc != 0) op_finish(rc, NULL, 0);   /* reports the failure, pops, and kicks the next */
}

/* ---- GAP ----------------------------------------------------------------------------------- */

static int name_matches(const struct ble_gap_disc_desc *d) {
    struct ble_hs_adv_fields f;
    size_t n = strlen(s_name);
    if (ble_hs_adv_parse_fields(&f, d->data, d->length_data) != 0) return 0;
    return f.name != NULL && f.name_len == n && memcmp(f.name, s_name, n) == 0;
}

/* A NimBLE status for the log: the raw HCI code (0x06) for an HCI error, else the host code. */
static unsigned log_code(int status) {
    return status >= BLE_HS_ERR_HCI_BASE && status < BLE_HS_ERR_HCI_BASE + 0x100
               ? (unsigned)(status - BLE_HS_ERR_HCI_BASE) : (unsigned)status;
}

/* An authentication-class HCI status/reason: the peer rejected our stored key (proof of a stale bond). */
static int auth_failure(int status) {
    return status == BLE_HS_HCI_ERR(BLE_ERR_AUTH_FAIL) || status == BLE_HS_HCI_ERR(BLE_ERR_PINKEY_MISSING);
}

static int first_bond(ble_addr_t *out);
static int is_peer(const ble_addr_t *a, const ble_addr_t *peer);

/* A window's report: the unit's own advert -> CALI_TEV_UNIT_ADV (no payload); else one with
 * manufacturer data -> CALI_TEV_ADV (rssi + name: not emit()'s shape). The unit = the selected bond
 * only (first_bond: what identity() reports and connect_bonded targets), never another stored bond — a
 * pairing that failed verification can leave one behind (no keep_only_bond), and its adverts would be
 * a false sighting. */
static void adv_event(const struct ble_gap_disc_desc *d) {
    struct ble_hs_adv_fields f;
    cali_tevent_t e;
    ble_addr_t id;
    if (first_bond(&id) == 0 && is_peer(&d->addr, &id)) {   /* R_FW_BLE_EXP: no address leaves here */
        emit(CALI_TEV_UNIT_ADV, 0, 0, NULL, 0, NULL);
        return;
    }
    if (ble_hs_adv_parse_fields(&f, d->data, d->length_data) != 0 || f.mfg_data == NULL || f.mfg_data_len < 2) return;
    memset(&e, 0, sizeof e);
    e.ev = CALI_TEV_ADV;
    e.status = d->addr.type;
    e.data = f.mfg_data;
    e.len = f.mfg_data_len;
    e.rssi = d->rssi;
    snprintf(e.addr, sizeof e.addr, "%02X:%02X:%02X:%02X:%02X:%02X", d->addr.val[5], d->addr.val[4],
             d->addr.val[3], d->addr.val[2], d->addr.val[1], d->addr.val[0]);
    if (f.name) {
        size_t n = f.name_len < sizeof e.name - 1 ? f.name_len : sizeof e.name - 1;
        memcpy(e.name, f.name, n);
    }
    if (s_sink) s_sink(&e, s_sink_ctx);
}

static int gap_cb(struct ble_gap_event *ev, void *arg) {
    (void)arg;
    switch (ev->type) {
    case BLE_GAP_EVENT_DISC:
        if (s_window) {
            adv_event(&ev->disc);
            return 0;
        }
        if (s_scanning && !s_found && name_matches(&ev->disc)) {
            s_found = 1;
            s_found_addr = ev->disc.addr;
            emit(CALI_TEV_FOUND, 0, 0, NULL, 0, &s_found_addr);
        }
        return 0;
    case BLE_GAP_EVENT_DISC_COMPLETE:
        s_scanning = 0;
        s_window = 0;
        return 0;
    case BLE_GAP_EVENT_CONNECT:
        s_connecting = 0;
        if (ev->connect.status == 0 && s_connect_cancelled) {
            /* Connected before our cancel landed: nobody wants this link (disconnect() already
             * reported it gone) — end it, then run the scan that waited for the cancel. */
            s_connect_cancelled = 0;
            s_dying_conn = ev->connect.conn_handle;
            ble_gap_terminate(ev->connect.conn_handle, BLE_ERR_REM_USER_CONN_TERM);
            scan_deferred();
        } else if (ev->connect.status == 0) {
            link_reset();
            s_conn = ev->connect.conn_handle;
            emit(CALI_TEV_CONNECTED, 0, 0, NULL, 0, NULL);
            if (s_encrypt_on_connect && s_conn == ev->connect.conn_handle) {
                /* With the peer's LTK stored this starts the encryption procedure, no pairing. */
                s_encrypt_on_connect = 0;
                int rc = ble_gap_security_initiate(s_conn);
                if (rc != 0) emit(CALI_TEV_ENC_FAIL, rc, 0, NULL, 0, NULL);
            }
        } else if (s_connect_cancelled) {
            s_connect_cancelled = 0;                        /* our own disconnect(): silent */
            scan_deferred();
        } else {
            cali_log("ble: connect failed (0x%02x)", log_code(ev->connect.status));
            emit(CALI_TEV_CONNECT_FAIL, ev->connect.status, 0, NULL, 0, NULL);
        }
        return 0;
    case BLE_GAP_EVENT_DISCONNECT:
        if (ev->disconnect.conn.conn_handle == s_dying_conn) {    /* our own drop: the slot is free */
            s_dying_conn = BLE_HS_CONN_HANDLE_NONE;
            connect_deferred();
            return 0;
        }
        if (ev->disconnect.conn.conn_handle != s_conn) return 0;  /* a link we already dropped */
        cali_log("ble: link dropped (0x%02x)", log_code(ev->disconnect.reason));
        if (s_probing && auth_failure(ev->disconnect.reason)) {
            cali_log("pair: the stored bond is stale (link dropped, reason 0x%02x): dropping it",
                     log_code(ev->disconnect.reason));
            (void)forget_peer(&s_probe_peer);   /* the retry pairs afresh */
        }
        link_reset();
        emit(CALI_TEV_DISCONNECTED, ev->disconnect.reason, 0, NULL, 0, NULL);
        return 0;
    case BLE_GAP_EVENT_TERM_FAILURE:
        /* The controller refused our terminate: the link stays and so does its slot. Give up the
         * wait and fail the deferred connect (its retry scans again) rather than hang on a
         * DISCONNECT that never comes (review, #383). */
        if (ev->term_failure.conn_handle != s_dying_conn) return 0;
        cali_log("ble: terminate failed (0x%02x)", log_code(ev->term_failure.status));
        s_dying_conn = BLE_HS_CONN_HANDLE_NONE;
        if (s_connect_deferred) {
            s_connect_deferred = 0;
            s_connecting = 0;
            emit(CALI_TEV_CONNECT_FAIL, ev->term_failure.status, 0, NULL, 0, NULL);
        }
        return 0;
    case BLE_GAP_EVENT_PASSKEY_ACTION:
        if (ev->passkey.conn_handle != s_conn) return 0;
        s_probing = 0;   /* an SMP pairing runs: its ENC_CHANGE is the pairing's, not the probe's */
        if (ev->passkey.params.action == BLE_SM_IOACT_INPUT) {
            emit(CALI_TEV_PASSKEY_REQ, 0, 0, NULL, 0, NULL);
        } else {
            /* KEYBOARD_ONLY never expects another method: end the link, the runner retries */
            cali_log("ble: unexpected passkey action %d", ev->passkey.params.action);
            ble_gap_terminate(s_conn, BLE_ERR_AUTH_FAIL);
        }
        return 0;
    case BLE_GAP_EVENT_ENC_CHANGE:
        if (ev->enc_change.conn_handle != s_conn) return 0;
        if (s_probing && ev->enc_change.status == BLE_HS_ENOTCONN)
            return 0;   /* the link dropped mid-probe: its DISCONNECT reason decides (stale or not) */
        if (s_probing) {
            s_probing = 0;
            if (ev->enc_change.status == 0) {
                cali_log("pair: the stored bond works, keeping it");   /* no SMP: VERIFY next */
            } else if (auth_failure(ev->enc_change.status)) {
                cali_log("pair: the stored bond is stale (0x%02x): dropping it, pairing afresh",
                         log_code(ev->enc_change.status));
                int rc = forget_peer(&s_probe_peer);
                if (rc == 0) rc = ble_gap_security_initiate(s_conn);   /* now a fresh SMP pairing */
                if (rc != 0) emit(CALI_TEV_ENC_FAIL, rc, 0, NULL, 0, NULL);
                return 0;
            } else {
                cali_log("pair: bond probe failed (0x%02x), no proof of a stale key: bond kept",
                         log_code(ev->enc_change.status));
            }
        }
        if (ev->enc_change.status == 0) emit(CALI_TEV_ENC_OK, 0, 0, NULL, 0, NULL);
        else emit(CALI_TEV_ENC_FAIL, ev->enc_change.status, 0, NULL, 0, NULL);
        return 0;
    case BLE_GAP_EVENT_NOTIFY_RX: {
        if (ev->notify_rx.conn_handle != s_conn) return 0;
        struct chr *c = find_val(ev->notify_rx.attr_handle);
        if (!c) {
            if (s_disc_done && s_cache_valid) {   /* e.g. Service Changed: the layout may have moved */
                cali_log("ble: notification on unknown handle 0x%04x", ev->notify_rx.attr_handle);
                cache_drop("unknown handle notified");
            }
            return 0;
        }
        uint16_t len = om_copy(ev->notify_rx.om);
        emit(CALI_TEV_NOTIFY, 0, c->short_id, s_buf, len, NULL);
        return 0;
    }
    case BLE_GAP_EVENT_REPEAT_PAIRING: {
        /* A stale bond on our side (the unit forgot us): drop it and pair afresh. */
        struct ble_gap_conn_desc desc;
        s_probing = 0;
        if (ble_gap_conn_find(ev->repeat_pairing.conn_handle, &desc) == 0)
            forget_peer(&desc.peer_id_addr);
        return BLE_GAP_REPEAT_PAIRING_RETRY;
    }
    default:
        return 0;
    }
}

/* ---- the transport ------------------------------------------------------------------------- */

static void t_set_sink(cali_tsink_t sink, void *ctx) {
    s_sink = sink;
    s_sink_ctx = ctx;
}

static int scan_now(void) {
    struct ble_gap_disc_params p;
    memset(&p, 0, sizeof p);
    p.passive = 0;                  /* active: the name may be in the scan response */
    p.filter_duplicates = 1;
    if (s_scanning || s_window) ble_gap_disc_cancel();   /* the runner's scan wins over a window */
    s_window = 0;
    int rc = ble_gap_disc(s_own_addr_type, BLE_HS_FOREVER, &p, gap_cb, NULL);
    s_scanning = rc == 0;
    return rc;
}

/* The scan start_scan() deferred, now that the connect it waited for has ended. */
static void scan_deferred(void) {
    if (!s_scan_deferred) return;
    s_scan_deferred = 0;
    int rc = scan_now();
    if (rc != 0) cali_log("ble: deferred scan failed %d", rc);
}

static int t_disconnect(void);

static int t_start_scan(const char *name) {
    snprintf(s_name, sizeof s_name, "%s", name);
    s_found = 0;
    /* NimBLE refuses a scan (BLE_HS_EBUSY) while a connect is open — the session's pending
     * connect_bonded when the unit is out of reach (the runner starts the scan before its state
     * callback stops the session; watch item 10, board 2026-10-08): cancel it first. The cancel is
     * asynchronous, so the scan waits for its completion (also after forget during a reconnect,
     * then pair at once). */
    if (s_connecting) {
        s_encrypt_on_connect = 0;
        (void)t_disconnect();
    }
    if (s_connect_cancelled) {
        s_scan_deferred = 1;
        return 0;
    }
    return scan_now();
}

static int t_stop_scan(void) {
    s_scan_deferred = 0;
    if (!s_scanning) return 0;
    s_scanning = 0;
    int rc = ble_gap_disc_cancel();
    return rc == BLE_HS_EALREADY ? 0 : rc;
}

/* encrypt: re-encrypt with the stored bond once connected (connect_bonded). */
static int connect_to(const ble_addr_t *addr, int encrypt) {
    if (s_conn != BLE_HS_CONN_HANDLE_NONE || s_connecting) return BLE_HS_EALREADY;
    if (s_connect_cancelled) return BLE_HS_EBUSY;   /* our cancel has not landed yet */
    if (s_dying_conn != BLE_HS_CONN_HANDLE_NONE) {
        /* #381: our terminate is asynchronous and the link keeps NimBLE's one connection slot
         * until its DISCONNECT (else BLE_HS_ENOMEM); the unit re-advertises at once, so a re-pair
         * on a live session lands here. Report a connect in flight; DISCONNECT starts it. */
        cali_log("ble: connect waits for our drop to complete");
        s_deferred_addr = *addr;
        s_deferred_enc = encrypt;
        s_connect_deferred = 1;
        s_connecting = 1;
        return 0;
    }
    if (s_window) {                                 /* NimBLE refuses a connect while discovering: */
        ble_gap_disc_cancel();                      /* the unit's link wins over a sensor window */
        s_window = 0;
    }
    s_encrypt_on_connect = encrypt;
    int rc = ble_gap_connect(s_own_addr_type, addr, CONNECT_TIMEOUT_MS, NULL, gap_cb, NULL);
    s_connecting = rc == 0;
    if (rc != 0) cali_log("ble: connect refused (%d)", rc);
    return rc;
}

/* The connect connect_to() deferred, now that our dropped link freed the slot. */
static void connect_deferred(void) {
    if (!s_connect_deferred) return;
    s_connect_deferred = 0;
    s_connecting = 0;
    int rc = connect_to(&s_deferred_addr, s_deferred_enc);
    if (rc != 0) emit(CALI_TEV_CONNECT_FAIL, rc, 0, NULL, 0, NULL);
}

static int first_bond(ble_addr_t *out) {
    ble_addr_t peers[MYNEWT_VAL(BLE_STORE_MAX_BONDS)];
    int n = 0;
    int rc = ble_store_util_bonded_peers(peers, &n, MYNEWT_VAL(BLE_STORE_MAX_BONDS));
    if (rc != 0) return rc;
    if (n == 0) return BLE_HS_ENOENT;
    *out = peers[0];
    return 0;
}

/* One AES-128 block, e(key, in) -> out (key MSB first), through PSA crypto (Mbed TLS 3.6 on the
 * host, 4.x in ESP-IDF v6): rpa_matches' ah() and the Victron decoders' CTR keystream
 * (cali_sensors_set_aes). The key is imported per call and destroyed. 0 ok, -1 (the first failure
 * logged, not one per advert). */
static int aes128_ecb(const uint8_t key[16], const uint8_t in[16], uint8_t out[16]) {
    static int logged;
    psa_key_attributes_t at = PSA_KEY_ATTRIBUTES_INIT;
    psa_key_id_t id;
    size_t olen = 0;
    psa_status_t st;
    const char *what = "psa_crypto_init";
    if ((st = psa_crypto_init()) == PSA_SUCCESS) {
        psa_set_key_usage_flags(&at, PSA_KEY_USAGE_ENCRYPT);
        psa_set_key_algorithm(&at, PSA_ALG_ECB_NO_PADDING);
        psa_set_key_type(&at, PSA_KEY_TYPE_AES);
        psa_set_key_bits(&at, 128);
        what = "psa_import_key";
        if ((st = psa_import_key(&at, key, 16, &id)) == PSA_SUCCESS) {
            what = "psa_cipher_encrypt";
            st = psa_cipher_encrypt(id, PSA_ALG_ECB_NO_PADDING, in, 16, out, 16, &olen);
            (void)psa_destroy_key(id);
            if (st == PSA_SUCCESS && olen == 16) return 0;
        }
    }
    if (!logged) cali_log("aes: %s failed %d", what, (int)st);
    logged = 1;
    return -1;
}

/* Whether resolvable private address a was made with irk (as stored: LSB first): the Core spec's
 * ah(k, r) = e(k, 0^104 || prand) mod 2^24 == hash (Vol 3 Part H 2.2.2), e = AES-128 MSB first.
 * An AES failure: the found unit is treated as unbonded. */
static int rpa_matches(const uint8_t irk[16], const ble_addr_t *a) {
    uint8_t key[16], in[16] = {0}, out[16];
    if (a->type != BLE_ADDR_RANDOM || (a->val[5] & 0xc0) != 0x40) return 0;   /* not an RPA */
    for (int i = 0; i < 16; i++) key[i] = irk[15 - i];
    in[13] = a->val[5];
    in[14] = a->val[4];
    in[15] = a->val[3];
    if (aes128_ecb(key, in, out) != 0) return 0;
    return out[13] == a->val[2] && out[14] == a->val[1] && out[15] == a->val[0];
}

/* Address a is the bonded peer `peer` (stored identity): by identity (a controller that resolved the
 * RPA in the scan reports the identity typed 2/3 = PUBLIC_ID/RANDOM_ID, while the bond is stored typed
 * 0/1: compared type-agnostically) or by its RPA resolving with that bond's IRK. */
static int is_peer(const ble_addr_t *a, const ble_addr_t *peer) {
    struct ble_store_key_sec key;
    struct ble_store_value_sec val;
    ble_addr_t found = *a;
    if (found.type == BLE_ADDR_PUBLIC_ID) found.type = BLE_ADDR_PUBLIC;
    else if (found.type == BLE_ADDR_RANDOM_ID) found.type = BLE_ADDR_RANDOM;
    if (ble_addr_cmp(peer, &found) == 0) return 1;
    memset(&key, 0, sizeof key);
    key.peer_addr = *peer;
    return ble_store_read_peer_sec(&key, &val) == 0 && val.irk_present && rpa_matches(val.irk, a);
}

/* The found unit is one a bond is for: its identity in *id. Matched against EVERY stored bond (is_peer).
 * A unit no bond is for (issue #255: a second camper) is paired as before. */
static int is_bonded(const ble_addr_t *a, ble_addr_t *id) {
    ble_addr_t peers[MYNEWT_VAL(BLE_STORE_MAX_BONDS)];
    int n = 0;
    if (ble_store_util_bonded_peers(peers, &n, MYNEWT_VAL(BLE_STORE_MAX_BONDS)) != 0) return 0;
    for (int i = 0; i < n; i++) {
        if (is_peer(a, &peers[i])) {
            *id = peers[i];
            return 1;
        }
    }
    return 0;
}

/* With a bond for the found unit, connect by its identity (the controller resolves the RPA through
 * the bond's IRK, as for connect_bonded) so pair() can probe the stored bond on that link. */
static int t_connect_found(void) {
    ble_addr_t id;
    if (!s_found) return BLE_HS_ENOENT;
    if (is_bonded(&s_found_addr, &id)) {
        cali_log("pair: the unit found is our bonded peer, connecting by its identity");
        return connect_to(&id, 0);
    }
    return connect_to(&s_found_addr, 0);
}

/* The stored identity address; NimBLE resolves the unit's rotating RPA through the bond's IRK. */
static int t_connect_bonded(void) {
    ble_addr_t id;
    int rc = first_bond(&id);
    if (rc == 0) rc = connect_to(&id, 1);
    if (rc == 0) cali_log("ble: connect_bonded started");   /* a reconnect attempt is pending */
    return rc;
}

/* Probe before replace (calictl #201, pairing_bluez.connect/_probe_bond). With a bond stored for
 * the connected peer, pair() first re-encrypts with it (ble_gap_security_initiate uses the stored
 * LTK): a bond that works is KEPT — ENC_OK, no SMP, the runner verifies the auth char next — so
 * starting the wizard never destroys a working bond (e.g. the unit not on "Gerät verbinden"). Only
 * proof of a stale bond drops it: an auth-class failure (HCI 0x05 Authentication Failure / 0x06
 * PIN or Key Missing) as the encryption result -> delete it and pair afresh on the same link, or
 * as the reason the unit dropped the link -> delete it, the runner's retry pairs afresh. Any other
 * failure (a lost link, a timeout) keeps the bond. Without a stored bond: a fresh SMP pairing. The
 * reconnect-by-bond path (connect_bonded + the session) never calls pair(). */
static int t_pair(void) {
    struct ble_gap_conn_desc desc;
    struct ble_store_key_sec key;
    struct ble_store_value_sec val;
    if (s_conn == BLE_HS_CONN_HANDLE_NONE) return BLE_HS_ENOTCONN;
    cache_drop("pairing");
    s_probing = 0;
    if (ble_gap_conn_find(s_conn, &desc) == 0) {
        memset(&key, 0, sizeof key);
        key.peer_addr = desc.peer_id_addr;
        if (ble_store_read_peer_sec(&key, &val) == 0) {
            cali_log("pair: probing the stored bond");
            s_probing = 1;
            s_probe_peer = desc.peer_id_addr;
            int rc = ble_gap_security_initiate(s_conn);   /* re-encrypt: no pairing request */
            if (rc != 0) s_probing = 0;
            return rc;
        }
    }
#ifdef CALI_TEST_LATE_IO_CAP
    /* NimBLE copies sm_io_cap/sm_mitm into the Pairing Request inside security_initiate, so the
     * "late" capability is installed right after it: this attempt pairs as NoInputNoOutput (Just
     * Works). Reverted first, so every retry repeats the bug as calictl's did. */
    ble_hs_cfg.sm_io_cap = BLE_HS_IO_NO_INPUT_OUTPUT;
    ble_hs_cfg.sm_mitm = 0;
    int rc = ble_gap_security_initiate(s_conn);
    ble_hs_cfg.sm_io_cap = BLE_HS_IO_KEYBOARD_ONLY;
    ble_hs_cfg.sm_mitm = 1;
    return rc;
#else
    return ble_gap_security_initiate(s_conn);
#endif
}

static int t_inject_passkey(uint32_t pk) {
    struct ble_sm_io io;
    memset(&io, 0, sizeof io);
    io.action = BLE_SM_IOACT_INPUT;
    io.passkey = pk;
    return ble_sm_inject_io(s_conn, &io);
}

static int t_discover(void) { return op_push(OP_DISC, 0, 0, NULL, 0); }

static int t_read(uint16_t short_id) { return op_push(OP_READ, short_id, 0, NULL, 0); }

static int t_subscribe(uint16_t short_id) {
    struct chr *c = find_short(short_id);
    if (s_disc_done && (!c || !(c->props & (BLE_GATT_CHR_PROP_NOTIFY | BLE_GATT_CHR_PROP_INDICATE))))
        return BLE_HS_ENOTSUP;      /* after discovery: not a char of the unit that notifies */
    return op_push(OP_SUB, short_id, 0, NULL, 0);
}

static int t_write_heartbeat(uint32_t counter) {
    return op_push(OP_WRITE_HB, CODEC_CHAR_HEARTBEAT, counter, NULL, 0);
}

/* The only control-frame write: the allow-list (cali_ctl_write_ok) is checked here, for every caller
 * (control_run.c checks it too: defence in depth). */
static int t_write(uint16_t short_id, const uint8_t *data, size_t len) {
    if (!cali_ctl_write_ok(short_id, len)) {
        cali_log("ble: write %04x/%u refused: not on the control allow-list", short_id, (unsigned)len);
        return BLE_HS_EINVAL;
    }
    return op_push(OP_WRITE, short_id, 0, data, len);
}

static int t_disconnect(void) {
    if (s_connect_deferred) {       /* nothing started in NimBLE yet: just forget it */
        s_connect_deferred = 0;
        s_connecting = 0;
        return 0;
    }
    if (s_connecting) {
        s_connecting = 0;
        int rc = ble_gap_conn_cancel();
        /* A CONNECT event still follows while NimBLE's connect procedure is open: the cancel's
         * completion, or — when the controller had already connected and refused the cancel —
         * the new link, which gap_cb then drops. */
        s_connect_cancelled = ble_gap_conn_active();
        return rc == BLE_HS_EALREADY || s_connect_cancelled ? 0 : rc;
    }
    if (s_conn == BLE_HS_CONN_HANDLE_NONE) return 0;
    uint16_t h = s_conn;
    link_reset();                   /* our own drop: its DISCONNECT event is not reported */
    s_dying_conn = h;               /* ... but frees the connection slot (connect_to waits) */
    int rc = ble_gap_terminate(h, BLE_ERR_REM_USER_CONN_TERM);
    if (rc != 0 && rc != BLE_HS_EALREADY) s_dying_conn = BLE_HS_CONN_HANDLE_NONE;   /* no DISCONNECT follows */
    return rc == BLE_HS_ENOTCONN ? 0 : rc;
}

static int t_remove_bond(void) {
    cache_drop("bond removed");
    t_disconnect();
    ble_addr_t id;
    int rc;
    while ((rc = first_bond(&id)) == 0) {
        rc = forget_peer(&id);
        if (rc != 0) {
            cali_log("ble: remove bond failed %d", rc);   /* the runner's RESETTING times out */
            return rc;
        }
    }
    return rc == BLE_HS_ENOENT ? 0 : rc;
}

static int t_has_bond(void) {
    ble_addr_t id;
    return first_bond(&id) == 0;
}

/* The ESP serves ONE unit (#255): identity() and connect_bonded() take the first stored bond, so a
 * bond kept for an earlier unit would win. The runner calls this once a pairing is VERIFIED (its
 * PERSIST_BOND, the auth char read on the encrypted link) — every pair path (console, web wizard);
 * a failed or aborted pairing never gets here, so the old bond survives it. */
static int t_keep_only_bond(void) {
    struct ble_gap_conn_desc desc;
    ble_addr_t peers[MYNEWT_VAL(BLE_STORE_MAX_BONDS)];
    int n = 0, rc;
    if (s_conn == BLE_HS_CONN_HANDLE_NONE || ble_gap_conn_find(s_conn, &desc) != 0) return BLE_HS_ENOTCONN;
    if ((rc = ble_store_util_bonded_peers(peers, &n, MYNEWT_VAL(BLE_STORE_MAX_BONDS))) != 0) return rc;
    for (int i = 0; i < n; i++) {
        if (ble_addr_cmp(&peers[i], &desc.peer_id_addr) == 0) continue;
        rc = ble_store_util_delete_peer(&peers[i]);
        cali_log("ble: dropped the bond of another unit (%d)", rc);
    }
    return 0;
}

static const char *t_identity(void) {
    ble_addr_t id;
    if (first_bond(&id) != 0) return NULL;
    snprintf(s_identity, sizeof s_identity, "%02X:%02X:%02X:%02X:%02X:%02X", id.val[5], id.val[4],
             id.val[3], id.val[2], id.val[1], id.val[0]);
    return s_identity;
}

/* R_FW_SENSORS: a passive window of ms; -1 while the runner's scan or a connect owns the radio. */
static int t_scan_window(uint32_t ms) {
    if (s_scanning || s_connecting || s_connect_cancelled || s_window) return -1;
    struct ble_gap_disc_params p;
    memset(&p, 0, sizeof p);
    p.passive = 1;
    p.filter_duplicates = 1;
    int rc = ble_gap_disc(s_own_addr_type, (int32_t)ms, &p, gap_cb, NULL);
    s_window = rc == 0;
    return rc == 0 ? 0 : -1;
}

static const cali_transport_t TRANSPORT = {
    t_set_sink, t_start_scan, t_stop_scan, t_connect_found, t_connect_bonded, t_pair,
    t_inject_passkey, t_discover, t_read, t_subscribe, t_write_heartbeat, t_disconnect,
    t_remove_bond, t_has_bond, t_identity, t_write, t_keep_only_bond, t_scan_window,
};

const cali_transport_t *cali_ble_nimble_transport(void) { return &TRANSPORT; }

int cali_ble_nimble_rssi(void) {
    int8_t rssi = 0;
    if (s_conn == BLE_HS_CONN_HANDLE_NONE || ble_gap_conn_rssi(s_conn, &rssi) != 0 || rssi == 127) return 0;
    return rssi;
}

/* ---- init ---------------------------------------------------------------------------------- */

static void on_sync(void) {
    (void)cali_ble_store_ensure();            /* esp-nimble may have swapped in its RAM store */
    if (ble_hs_id_infer_auto(0, &s_own_addr_type) != 0) s_own_addr_type = BLE_OWN_ADDR_PUBLIC;
    if (s_on_sync) s_on_sync();
}

static void on_reset(int reason) {
    cali_log("ble: host reset %d", reason);
    s_scanning = s_connecting = s_window = 0;
    s_connect_cancelled = s_scan_deferred = s_connect_deferred = 0;
    s_dying_conn = BLE_HS_CONN_HANDLE_NONE;
    link_reset();
}

void cali_ble_nimble_init(void (*sync_cb)(void)) {
    char base[40];
    snprintf(base, sizeof base, CODEC_UUID_FMT, 0);
    uuid_le_from_str(base, s_base);           /* a fixed generated format: cannot fail */
    s_on_sync = sync_cb;

    ble_hs_cfg.sync_cb = on_sync;
    ble_hs_cfg.reset_cb = on_reset;
    /* Pairing: LE Secure Connections passkey entry — the unit displays, we type (KEYBOARD_ONLY +
     * MITM), bonded. Set before the host syncs, i.e. before any link exists: SMP reads these when
     * it answers/sends the first Pairing Request, and a link opened with other values pairs Just
     * Works, which the unit refuses (the 2026-09-26 calictl bug). */
#ifdef CALI_TEST_LATE_IO_CAP
    ble_hs_cfg.sm_io_cap = BLE_HS_IO_NO_INPUT_OUTPUT;   /* the bug: set only in t_pair(), too late */
    ble_hs_cfg.sm_mitm = 0;
#else
    ble_hs_cfg.sm_io_cap = BLE_HS_IO_KEYBOARD_ONLY;
    ble_hs_cfg.sm_mitm = 1;
#endif
    ble_hs_cfg.sm_bonding = 1;
    ble_hs_cfg.sm_sc = 1;
    ble_hs_cfg.sm_our_key_dist = BLE_SM_PAIR_KEY_DIST_ENC | BLE_SM_PAIR_KEY_DIST_ID;
    ble_hs_cfg.sm_their_key_dist = BLE_SM_PAIR_KEY_DIST_ENC | BLE_SM_PAIR_KEY_DIST_ID;
    ble_hs_cfg.store_status_cb = ble_store_util_status_rr;

    cali_ble_store_init();                    /* persistent bonds (not RAM-only ble_store_config) */
    cali_sensors_set_aes(aes128_ecb);         /* the Victron decoders' keystream */
}

/* The settings backup's "dev" (R_FW_SETTINGS_BACKUP): the address this chip pairs with (the type
 * ble_hs_id_infer_auto chose: the public one on the ESP32-S3), most significant byte first; -1 before sync.
 * ble_hs_synced() first: with no controller (nimble_port_init never ran: QEMU, a board whose radio fails) the
 * host mutex ble_hs_id_copy_addr takes does not exist, and POST /api/backup panicked (test_qemu_web.py). */
int cali_ble_own_addr(uint8_t out[6]) {
    uint8_t a[6];
    if (!ble_hs_synced()) return -1;
    if (ble_hs_id_copy_addr(s_own_addr_type == BLE_OWN_ADDR_RANDOM ? BLE_ADDR_RANDOM : BLE_ADDR_PUBLIC, a, NULL) != 0)
        return -1;
    for (int i = 0; i < 6; i++) out[i] = a[5 - i];
    return 0;
}

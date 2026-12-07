/* saturn_link.h — reconnecting TCP link for satree PATCH sync (2026-12-02), roadmap 4
 * Windows/Winsock, header-only, no CUDA dependency (receiver applies through a callback).
 * Wire = bench/saturn_sync_proc frames (u32 type, u32 len, payload), so rx there stays compatible:
 *   1 HELLO(24)   6 SETUP{cell_bytes,N}(8)   2 PATCH -> ack{rc,cells,us}(12)   4 BYE
 *
 * Recovery rule (the whole design): PATCH is idempotent (receiver regenerates from seed), and the
 * sender keeps a per-cell seed map (N*9 B). After ANY transport failure it reconnects with backoff,
 * re-handshakes and RESYNCS every cell from the map (a few KB on the wire). So: no sequence numbers,
 * no epochs, no pending queue — what the receiver applied before the break no longer matters.
 *
 * Failure classes:  IO (timeout/reset/close) -> reconnect+resync;  REJECT (handshake/setup mismatch)
 * and PROTO (receiver refused a patch) -> fatal, retrying cannot help;  retries exhausted -> SL_E_DOWN.
 * Once down, sl_patch returns SL_E_DOWN at once (never blocks the caller) until sl_revive().
 * Single sender per receiver: a new connection preempts the old session (half-open recovery).
 * Build: link -lws2_32.
 */
#ifndef SATURN_LINK_H
#define SATURN_LINK_H
#ifndef _WIN32_WINNT
#define _WIN32_WINNT 0x0600          /* inet_pton on older mingw headers */
#endif
#include <winsock2.h>
#include <ws2tcpip.h>
#include <stdio.h>
#include "satree_remote.h"

enum { SL_OK = 0, SL_E_DOWN = -20, SL_E_PROTO = -21, SL_E_REJECT = -22, SL_E_IO = -23 };
#define SL_BUF (SR_HDR_BYTES + ST_N * 8 + 64)

/* ---- framing ---- */
static inline int sl_send_all(SOCKET s, const void *p, uint32_t n) {
    const char *c = (const char *)p;
    while (n) { int k = send(s, c, (int)n, 0); if (k <= 0) return -1; c += k; n -= (uint32_t)k; }
    return 0;
}
static inline int sl_recv_all(SOCKET s, void *p, uint32_t n) {
    char *c = (char *)p;
    while (n) { int k = recv(s, c, (int)n, 0); if (k <= 0) return -1; c += k; n -= (uint32_t)k; }
    return 0;
}
static inline int sl_send_msg(SOCKET s, uint32_t type, const void *p, uint32_t len) {
    uint8_t h[8]; sr_put32(h, type); sr_put32(h + 4, len);
    return (sl_send_all(s, h, 8) || (len && sl_send_all(s, p, len))) ? -1 : 0;
}
static inline int sl_recv_msg(SOCKET s, uint32_t *type, uint8_t *buf, uint32_t cap, uint32_t *len) {
    uint8_t h[8];
    if (sl_recv_all(s, h, 8)) return -1;
    *type = sr_get32(h); *len = sr_get32(h + 4);
    if (*len > cap) return -1;
    return *len ? sl_recv_all(s, buf, *len) : 0;
}
static inline void sl_hello_ser(const SrHello *h, uint8_t *b) {
    sr_put32(b, h->magic); sr_put32(b + 4, h->ver); sr_put32(b + 8, h->n); sr_put32(b + 12, h->w);
    sr_put32(b + 16, (uint32_t)h->probe); sr_put32(b + 20, (uint32_t)(h->probe >> 32));
}
static inline void sl_hello_de(const uint8_t *b, SrHello *h) {
    h->magic = sr_get32(b); h->ver = sr_get32(b + 4); h->n = sr_get32(b + 8); h->w = sr_get32(b + 12);
    h->probe = sr_get32(b + 16) | ((uint64_t)sr_get32(b + 20) << 32);
}

/* ================= sender ================= */
typedef struct {
    char     host[64];
    int      port;
    uint32_t cell_bytes;
    SOCKET   s;                                 /* INVALID_SOCKET = not connected */
    uint32_t timeout_ms, max_tries, backoff_ms, backoff_max_ms;
    int      down;                              /* sticky until sl_revive */
    uint64_t seed_of[ST_N]; uint8_t set[ST_N];  /* truth for resync */
    uint64_t n_patch, n_conn, n_resync, n_fail;
    uint8_t  wire[SL_BUF];
} SlTx;

static inline void sl_tx_init(SlTx *l, const char *host, int port, uint32_t cell_bytes) {
    WSADATA w; WSAStartup(MAKEWORD(2, 2), &w);
    memset(l, 0, sizeof *l);
    strncpy(l->host, host, sizeof l->host - 1); l->port = port; l->cell_bytes = cell_bytes;
    l->s = INVALID_SOCKET;
    l->timeout_ms = 2000; l->max_tries = 6; l->backoff_ms = 100; l->backoff_max_ms = 1600;
}
static inline void sl_drop(SlTx *l) {
    if (l->s != INVALID_SOCKET) { closesocket(l->s); l->s = INVALID_SOCKET; }
}

/* one connect attempt: non-blocking connect with timeout, then HELLO + SETUP */
static inline int sl_connect_once(SlTx *l) {
    SOCKET s = socket(AF_INET, SOCK_STREAM, 0);
    if (s == INVALID_SOCKET) return SL_E_IO;
    DWORD to = l->timeout_ms; int one = 1; u_long nb = 1;
    setsockopt(s, SOL_SOCKET, SO_RCVTIMEO, (const char *)&to, sizeof to);
    setsockopt(s, SOL_SOCKET, SO_SNDTIMEO, (const char *)&to, sizeof to);
    setsockopt(s, IPPROTO_TCP, TCP_NODELAY, (const char *)&one, sizeof one);
    struct sockaddr_in a; memset(&a, 0, sizeof a);
    a.sin_family = AF_INET; a.sin_port = htons((u_short)l->port);
    if (inet_pton(AF_INET, l->host, &a.sin_addr) != 1) { closesocket(s); return SL_E_REJECT; }

    ioctlsocket(s, FIONBIO, &nb);
    int r = connect(s, (struct sockaddr *)&a, sizeof a);
    if (r && WSAGetLastError() == WSAEWOULDBLOCK) {
        fd_set wf, ef; struct timeval tv;
        FD_ZERO(&wf); FD_ZERO(&ef); FD_SET(s, &wf); FD_SET(s, &ef);
        tv.tv_sec = (long)(l->timeout_ms / 1000); tv.tv_usec = (long)(l->timeout_ms % 1000) * 1000;
        r = (select(0, NULL, &wf, &ef, &tv) > 0 && FD_ISSET(s, &wf) && !FD_ISSET(s, &ef)) ? 0 : -1;
    }
    if (r) goto io;
    nb = 0; ioctlsocket(s, FIONBIO, &nb);

    uint8_t b[64]; uint32_t t, n; SrHello mine, peer;
    sr_hello_make(&mine, ST_N); sl_hello_ser(&mine, b);
    if (sl_send_msg(s, 1, b, 24) || sl_recv_msg(s, &t, b, sizeof b, &n) || t != 1 || n != 24) goto io;
    sl_hello_de(b, &peer);
    if (sr_hello_check(&peer, ST_N)) { closesocket(s); return SL_E_REJECT; }
    sr_put32(b, l->cell_bytes); sr_put32(b + 4, ST_N);
    if (sl_send_msg(s, 6, b, 8) || sl_recv_msg(s, &t, b, sizeof b, &n) || t != 6 || n != 4) goto io;
    if (sr_get32(b)) { closesocket(s); return SL_E_REJECT; }
    l->s = s; return SL_OK;
io: closesocket(s); return SL_E_IO;
}

static inline int sl_send_patch_raw(SlTx *l, uint64_t seed, const StRange *r, uint32_t nr) {
    int wl = sr_patch_encode(l->wire, sizeof l->wire, ST_N, seed, r, nr);
    if (wl < 0) return SL_E_PROTO;
    uint8_t b[64]; uint32_t t, n, want = 0;
    if (sl_send_msg(l->s, 2, l->wire, (uint32_t)wl) || sl_recv_msg(l->s, &t, b, sizeof b, &n) || t != 2 || n != 12)
        return SL_E_IO;
    for (uint32_t i = 0; i < nr; i++) want += r[i].len;
    return (sr_get32(b) == 0 && sr_get32(b + 4) == want) ? SL_OK : SL_E_PROTO;
}

/* send every known cell, grouped by seed (one patch per distinct seed) */
static inline int sl_resync(SlTx *l) {
    uint8_t done[ST_N]; StRange rg[ST_N];
    memset(done, 0, sizeof done);
    for (uint32_t i = 0; i < ST_N; i++) {
        if (!l->set[i] || done[i]) continue;
        uint64_t s = l->seed_of[i]; uint32_t nr = 0;
        for (uint32_t a = i; a < ST_N;) {
            if (l->set[a] && !done[a] && l->seed_of[a] == s) {
                uint32_t e = a;
                while (e < ST_N && l->set[e] && !done[e] && l->seed_of[e] == s) done[e++] = 1;
                rg[nr].start = a; rg[nr].len = e - a; nr++; a = e;
            } else a++;
        }
        int rc = sl_send_patch_raw(l, s, rg, nr);
        if (rc) return rc;
    }
    l->n_resync++;
    return SL_OK;
}

static inline int sl_fatal(SlTx *l, int rc) {
    l->down = 1; l->n_fail++;
    fprintf(stderr, "[saturn_link] DOWN rc=%d (%s:%d) — call sl_revive\n", rc, l->host, l->port);
    return rc;
}

/* (re)connect with exponential backoff, then resync */
static inline int sl_ensure(SlTx *l) {
    uint32_t wait = l->backoff_ms;
    for (uint32_t k = 0; k < l->max_tries; k++) {
        int rc = sl_connect_once(l);
        if (rc == SL_OK) {
            rc = sl_resync(l);
            if (rc == SL_OK) { l->n_conn++; return SL_OK; }
            sl_drop(l);
        }
        if (rc == SL_E_REJECT || rc == SL_E_PROTO) return sl_fatal(l, rc);
        if (k + 1 < l->max_tries) {
            Sleep(wait); wait = wait * 2 > l->backoff_max_ms ? l->backoff_max_ms : wait * 2;
        }
    }
    return sl_fatal(l, SL_E_DOWN);
}

/* Call AFTER mutating your own table with (seed, ranges). Records the seed map first, so even a
 * failed send is repaired by the next successful resync. */
static inline int sl_patch(SlTx *l, uint64_t seed, const StRange *r, uint32_t nr) {
    for (uint32_t i = 0; i < nr; i++)
        for (uint32_t a = r[i].start; a < r[i].start + r[i].len && a < ST_N; a++) { l->seed_of[a] = seed; l->set[a] = 1; }
    if (l->down) return SL_E_DOWN;
    if (l->s == INVALID_SOCKET) return sl_ensure(l);          /* resync already includes this patch */
    int rc = sl_send_patch_raw(l, seed, r, nr);
    if (rc == SL_OK) { l->n_patch++; return SL_OK; }
    if (rc == SL_E_IO) { sl_drop(l); return sl_ensure(l); }
    return sl_fatal(l, rc);
}
static inline int sl_revive(SlTx *l) { sl_drop(l); l->down = 0; return sl_ensure(l); }
static inline void sl_close(SlTx *l) {
    if (l->s != INVALID_SOCKET) { sl_send_msg(l->s, 4, NULL, 0); sl_drop(l); }
}

/* ================= receiver ================= */
/* apply a patch to the caller's table; return cells written or <0. Table lives with the caller,
 * so it survives reconnects. */
typedef int64_t (*SlApply)(void *ctx, uint64_t seed, const StRange *r, uint32_t nr);
typedef struct { uint64_t sessions, patches, bad; } SlRxStats;

static inline void sl_session(SOCKET c, SOCKET ls, uint32_t cell_bytes, SlApply ap, void *ctx,
                              volatile int *stop, SlRxStats *st) {
    uint8_t buf[SL_BUF]; StRange rr[ST_N]; uint32_t t, n; int hello_ok = 0, setup_ok = 0;
    while (!*stop) {
        fd_set f; struct timeval tv = { 0, 100000 };
        FD_ZERO(&f); FD_SET(c, &f); FD_SET(ls, &f);
        int r = select(0, &f, NULL, NULL, &tv);
        if (r < 0) return;
        if (r == 0) continue;
        if (FD_ISSET(ls, &f)) return;                         /* new sender waiting: old session is dead */
        if (sl_recv_msg(c, &t, buf, sizeof buf, &n)) return;

        if (t == 1 && n == 24) {
            SrHello peer, mine; sl_hello_de(buf, &peer); sr_hello_make(&mine, ST_N);
            hello_ok = sr_hello_check(&peer, ST_N) == SR_OK;
            uint8_t b[24]; sl_hello_ser(&mine, b); sl_send_msg(c, 1, b, 24);
            if (!hello_ok) { st->bad++; return; }
        } else if (t == 6 && n == 8 && hello_ok) {
            setup_ok = sr_get32(buf) == cell_bytes && sr_get32(buf + 4) == ST_N;
            uint8_t b[4]; sr_put32(b, setup_ok ? 0 : 1); sl_send_msg(c, 6, b, 4);
            if (!setup_ok) { st->bad++; return; }
        } else if (t == 2 && setup_ok) {
            uint64_t seed = 0; uint32_t nr = 0; int64_t cells = 0;
            int rc = sr_patch_decode(buf, n, ST_N, &seed, rr, ST_N, &nr);
            if (rc == SR_OK) { cells = ap(ctx, seed, rr, nr); if (cells < 0) rc = SR_E_ARG; }
            uint8_t b[12]; sr_put32(b, (uint32_t)rc); sr_put32(b + 4, (uint32_t)(cells < 0 ? 0 : cells)); sr_put32(b + 8, 0);
            sl_send_msg(c, 2, b, 12); st->patches++;
        } else if (t == 4) return;
        else { st->bad++; return; }
    }
}

/* serve sessions one at a time until *stop != 0; returns SL_OK or SL_E_IO if the port can't be bound */
static inline int sl_serve(int port, uint32_t cell_bytes, SlApply ap, void *ctx, volatile int *stop, SlRxStats *st) {
    WSADATA w; WSAStartup(MAKEWORD(2, 2), &w);
    SOCKET ls = socket(AF_INET, SOCK_STREAM, 0); int one = 1;
    struct sockaddr_in a; memset(&a, 0, sizeof a);
    a.sin_family = AF_INET; a.sin_port = htons((u_short)port); a.sin_addr.s_addr = INADDR_ANY;
    setsockopt(ls, SOL_SOCKET, SO_REUSEADDR, (const char *)&one, sizeof one);
    if (ls == INVALID_SOCKET || bind(ls, (struct sockaddr *)&a, sizeof a) || listen(ls, 1)) {
        if (ls != INVALID_SOCKET) closesocket(ls);
        return SL_E_IO;
    }
    while (!*stop) {
        fd_set f; struct timeval tv = { 0, 100000 };
        FD_ZERO(&f); FD_SET(ls, &f);
        if (select(0, &f, NULL, NULL, &tv) <= 0) continue;
        SOCKET c = accept(ls, NULL, NULL);
        if (c == INVALID_SOCKET) continue;
        DWORD to = 5000;                                       /* a stalled mid-frame peer can't hang us */
        setsockopt(c, SOL_SOCKET, SO_RCVTIMEO, (const char *)&to, sizeof to);
        setsockopt(c, IPPROTO_TCP, TCP_NODELAY, (const char *)&one, sizeof one);
        st->sessions++;
        sl_session(c, ls, cell_bytes, ap, ctx, stop, st);
        closesocket(c);
    }
    closesocket(ls);
    return SL_OK;
}
#endif

// saturn_sync_proc.cu - sender and receiver as two SEPARATE processes talking over TCP (127.0.0.1 or LAN).
//   rx <dev> <port> <cell_bytes>          receiver: owns a full table in its VRAM, serves one session
//   tx <dev> <port> <cell_bytes> [host]   sender:   owns a full table, mutates cells, ships patches
// Messages (frame = u32 type, u32 len, payload):
//   1 HELLO  {magic,ver,N,W,probe}  2 PATCH  (sr_patch wire: seed+ranges, receiver regenerates)
//   5 RAW    (same header + the cell bytes, receiver copies; the no-regeneration baseline)
//   6 SETUP  {cell_bytes,N}         3 VERIFY (per-cell hashes of sender's table; test aid)   4 BYE
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <vector>
#include <algorithm>
#include <chrono>
#include <winsock2.h>
#include <ws2tcpip.h>
#include "../core/saturn_regen.cuh"

static double now_ms() {
    using namespace std::chrono;
    return duration<double, std::milli>(steady_clock::now().time_since_epoch()).count();
}
__global__ void cell_hash(const uint8_t *base, size_t S, unsigned long long *H) {
    uint32_t c = blockIdx.x;
    const uint32_t *w = (const uint32_t *)(base + (size_t)c * S);
    unsigned long long h = 0;
    for (size_t i = threadIdx.x; i < S / 4; i += blockDim.x) h ^= sr_mix(((unsigned long long)w[i] << 32) ^ i);
    __shared__ unsigned long long sh;
    if (!threadIdx.x) sh = 0;
    __syncthreads(); atomicXor(&sh, h); __syncthreads();
    if (!threadIdx.x) H[c] = sh;
}
static bool table_hash(SaAssist *a, std::vector<unsigned long long> &out) {
    int prev; cudaGetDevice(&prev); cudaSetDevice(a->dev);
    unsigned long long *d; out.resize(ST_N);
    bool ok = cudaMalloc((void **)&d, ST_N * 8) == cudaSuccess;
    if (ok) { cell_hash<<<ST_N, 256>>>(a->d_base, a->slot_sz, d); ok = cudaDeviceSynchronize() == cudaSuccess && cudaMemcpy(out.data(), d, ST_N * 8, cudaMemcpyDeviceToHost) == cudaSuccess; cudaFree(d); }
    cudaSetDevice(prev); return ok;
}

// ---- framing ----
static bool send_all(SOCKET s, const void *p, size_t n) { const char *c = (const char *)p; while (n) { int k = send(s, c, (int)(n > (1u << 24) ? (1u << 24) : n), 0); if (k <= 0) return false; c += k; n -= k; } return true; }
static bool recv_all(SOCKET s, void *p, size_t n) { char *c = (char *)p; while (n) { int k = recv(s, c, (int)(n > (1u << 24) ? (1u << 24) : n), 0); if (k <= 0) return false; c += k; n -= k; } return true; }
static bool send_msg(SOCKET s, uint32_t type, const void *p, uint32_t len) { uint8_t h[8]; sr_put32(h, type); sr_put32(h + 4, len); return send_all(s, h, 8) && (!len || send_all(s, p, len)); }
static bool recv_msg(SOCKET s, uint32_t *type, std::vector<uint8_t> &buf, uint32_t maxlen) {
    uint8_t h[8]; if (!recv_all(s, h, 8)) return false;
    *type = sr_get32(h); uint32_t len = sr_get32(h + 4);
    if (len > maxlen) return false;
    buf.resize(len); return !len || recv_all(s, buf.data(), len);
}
static void hello_ser(const SrHello *h, uint8_t *b) { sr_put32(b, h->magic); sr_put32(b + 4, h->ver); sr_put32(b + 8, h->n); sr_put32(b + 12, h->w); sr_put32(b + 16, (uint32_t)h->probe); sr_put32(b + 20, (uint32_t)(h->probe >> 32)); }
static void hello_de(const uint8_t *b, SrHello *h) { h->magic = sr_get32(b); h->ver = sr_get32(b + 4); h->n = sr_get32(b + 8); h->w = sr_get32(b + 12); h->probe = sr_get32(b + 16) | ((uint64_t)sr_get32(b + 20) << 32); }
static uint32_t diff(const std::vector<unsigned long long> &x, const std::vector<unsigned long long> &y) { uint32_t n = 0; for (uint32_t i = 0; i < ST_N; i++) n += x[i] != y[i]; return n; }

static int run_rx(int dev, int port, size_t S) {
    SaAssist B; SaRegen RB; SOCKET ls = socket(AF_INET, SOCK_STREAM, 0);
    if (sa_init(&B, dev, (size_t)ST_N * S, S, 0) != SA_OK || B.n_slots < ST_N || sa_regen_init(&RB, &B) != SA_OK) { printf("[rx] table does not fit\n"); return 1; }
    sockaddr_in a = {}; a.sin_family = AF_INET; a.sin_port = htons((u_short)port); a.sin_addr.s_addr = INADDR_ANY;
    int one = 1; setsockopt(ls, SOL_SOCKET, SO_REUSEADDR, (const char *)&one, sizeof one);
    if (bind(ls, (sockaddr *)&a, sizeof a) || listen(ls, 1)) { printf("[rx] bind/listen failed\n"); return 1; }
    printf("[rx] pid %lu dev%d cell %zu B, listening on %d\n", GetCurrentProcessId(), dev, S, port); fflush(stdout);
    SOCKET c = accept(ls, NULL, NULL); setsockopt(c, IPPROTO_TCP, TCP_NODELAY, (const char *)&one, sizeof one);
    std::vector<uint8_t> buf; uint32_t type; bool hello_ok = false, setup_ok = false;
    static StRange rr[ST_N];
    while (recv_msg(c, &type, buf, 1u << 30)) {
        if (type == 1 && buf.size() == 24) {
            SrHello peer, mine; hello_de(buf.data(), &peer); sr_hello_make(&mine, ST_N);
            int rc = sr_hello_check(&peer, ST_N); hello_ok = rc == SR_OK;
            uint8_t b[24]; hello_ser(&mine, b); send_msg(c, 1, b, 24); printf("[rx] hello check = %d\n", rc);
            if (!hello_ok) break;
        } else if (type == 6 && buf.size() == 8 && hello_ok) {
            uint32_t cb = sr_get32(buf.data()), n = sr_get32(buf.data() + 4);
            setup_ok = cb == S && n == ST_N; uint8_t b[4]; sr_put32(b, setup_ok ? 0 : 1); send_msg(c, 6, b, 4);
            printf("[rx] setup cell_bytes=%u n=%u -> %s\n", cb, n, setup_ok ? "ok" : "REJECTED");
            if (!setup_ok) break;
        } else if ((type == 2 || type == 5) && setup_ok) {
            uint64_t seed; uint32_t nr = 0; int rc = SR_E_SIZE; int64_t cells = 0; double t0 = now_ms();
            if (buf.size() >= SR_HDR_BYTES) {
                uint32_t hl = SR_HDR_BYTES + sr_get32(buf.data() + 16) * 8;
                if (sr_get32(buf.data() + 16) <= SR_MAX_RANGES && hl <= buf.size()) {
                    rc = sr_patch_decode(buf.data(), hl, ST_N, &seed, rr, ST_N, &nr);
                    if (rc == SR_OK && type == 2 && hl == buf.size()) cells = sa_regen_ranges(&B, &RB, seed, rr, nr);
                    else if (rc == SR_OK && type == 5) {
                        size_t off = hl; cells = 0;
                        for (uint32_t i = 0; i < nr && cells >= 0; i++) {
                            size_t n = (size_t)rr[i].len * S;
                            cudaSetDevice(B.dev); if (off + n > buf.size() || cudaMemcpy(B.d_base + (size_t)rr[i].start * S, buf.data() + off, n, cudaMemcpyHostToDevice) != cudaSuccess) { cells = -1; break; }
                            off += n; cells += rr[i].len;
                        }
                        if (cells >= 0 && off != buf.size()) cells = -1;
                    } else if (rc == SR_OK) cells = -1;
                }
            }
            if (cells < 0 && rc == SR_OK) rc = SR_E_ARG;
            uint8_t b[12]; sr_put32(b, (uint32_t)rc); sr_put32(b + 4, (uint32_t)(cells < 0 ? 0 : cells)); sr_put32(b + 8, (uint32_t)((now_ms() - t0) * 1000));
            send_msg(c, type, b, 12);
        } else if (type == 3 && buf.size() == ST_N * 8 && setup_ok) {
            std::vector<unsigned long long> mine, peer(ST_N); memcpy(peer.data(), buf.data(), ST_N * 8); table_hash(&B, mine);
            uint8_t b[4]; sr_put32(b, diff(mine, peer)); send_msg(c, 3, b, 4);
        } else if (type == 4) { printf("[rx] bye\n"); break; }
        else { printf("[rx] bad message type %u len %zu, closing\n", type, buf.size()); break; }
    }
    closesocket(c); closesocket(ls); sa_regen_free(&RB); sa_free(&B); return 0;
}

static uint64_t rs = 7;
static uint32_t rnd() { rs = sr_mix(rs); return (uint32_t)(rs >> 32); }

static bool ack(SOCKET s, uint32_t want_type, uint32_t *rc, uint32_t *cells, uint32_t *us) {
    std::vector<uint8_t> b; uint32_t t; if (!recv_msg(s, &t, b, 64) || t != want_type || b.size() != 12) return false;
    *rc = sr_get32(b.data()); *cells = sr_get32(b.data() + 4); *us = sr_get32(b.data() + 8); return true;
}
static bool verify(SOCKET s, SaAssist *A, uint32_t *bad) {
    std::vector<unsigned long long> h; table_hash(A, h);
    if (!send_msg(s, 3, h.data(), ST_N * 8)) return false;
    std::vector<uint8_t> b; uint32_t t; if (!recv_msg(s, &t, b, 16) || t != 3 || b.size() != 4) return false;
    *bad = sr_get32(b.data()); return true;
}

static int run_tx(int dev, int port, size_t S, const char *host) {
    SaAssist A; SaRegen RA;
    if (sa_init(&A, dev, (size_t)ST_N * S, S, 0) != SA_OK || A.n_slots < ST_N || sa_regen_init(&RA, &A) != SA_OK) { printf("[tx] table does not fit\n"); return 1; }
    SOCKET s = INVALID_SOCKET; sockaddr_in a = {}; a.sin_family = AF_INET; a.sin_port = htons((u_short)port); inet_pton(AF_INET, host, &a.sin_addr);
    for (int i = 0; i < 100; i++) { s = socket(AF_INET, SOCK_STREAM, 0); if (!connect(s, (sockaddr *)&a, sizeof a)) break; closesocket(s); s = INVALID_SOCKET; Sleep(200); }
    if (s == INVALID_SOCKET) { printf("[tx] cannot connect\n"); return 1; }
    int one = 1; setsockopt(s, IPPROTO_TCP, TCP_NODELAY, (const char *)&one, sizeof one);
    printf("[tx] pid %lu dev%d cell %zu B -> %s:%d\n", GetCurrentProcessId(), dev, S, host, port);

    SrHello mine, peer; sr_hello_make(&mine, ST_N); uint8_t hb[24]; hello_ser(&mine, hb);
    std::vector<uint8_t> buf; uint32_t t;
    if (!send_msg(s, 1, hb, 24) || !recv_msg(s, &t, buf, 64) || t != 1 || buf.size() != 24) { printf("[tx] hello failed\n"); return 1; }
    hello_de(buf.data(), &peer); printf("[tx] handshake: sender accepts receiver = %d\n", sr_hello_check(&peer, ST_N));
    uint8_t su[8]; sr_put32(su, (uint32_t)S); sr_put32(su + 4, ST_N);
    if (!send_msg(s, 6, su, 8) || !recv_msg(s, &t, buf, 16) || t != 6 || sr_get32(buf.data()) != 0) { printf("[tx] setup rejected\n"); return 1; }

    static StRange rg[ST_N]; static uint8_t wire[SR_HDR_BYTES + ST_N * 8]; uint32_t rc, cells, us, bad;
    StRange all = {0, ST_N}; uint64_t s0 = 5000 + S;
    sa_regen_ranges(&A, &RA, s0, &all, 1);                       // each side builds the initial table itself
    int wl = sr_patch_encode(wire, sizeof wire, ST_N, s0, &all, 1);
    double t0 = now_ms(); send_msg(s, 2, wire, wl); ack(s, 2, &rc, &cells, &us);
    verify(s, &A, &bad);
    printf("[tx] initial sync: %u cells in %.1f ms (wire %d B), full-table differing cells %u / %u\n", cells, now_ms() - t0, wl, bad, ST_N);

    printf("  %6s %7s %7s %9s | %-34s | %-34s\n", "dirty", "ranges", "wire B", "payload", "REGEN patch (round trip)", "RAW copy (D2H + TCP + H2D)");
    uint32_t ks[] = {16, 277, 1152};
    for (uint32_t K : ks) {
        StDirty d; st_dirty_init(&d, ST_N);
        uint32_t blk = K / 4, bs = rnd() % (ST_N - blk);
        for (uint32_t x = bs; x < bs + blk; x++) st_mark(&d, x);
        while (d.count < K) st_mark(&d, rnd() % ST_N);
        uint32_t nr = st_ranges(&d, rg, ST_N);
        // --- regenerate path ---
        uint64_t s1 = s0 + 1 + K;
        sa_regen_ranges(&A, &RA, s1, rg, nr);                     // sender mutates its own table
        wl = sr_patch_encode(wire, sizeof wire, ST_N, s1, rg, nr);
        t0 = now_ms(); send_msg(s, 2, wire, wl); bool ok1 = ack(s, 2, &rc, &cells, &us); double tr = now_ms() - t0;
        uint32_t bad1 = 0; verify(s, &A, &bad1);
        char col1[80]; snprintf(col1, 80, "%8.3f ms (rx apply %.3f) bad=%u%s", tr, us / 1000.0, bad1, ok1 && rc == 0 && cells == K ? "" : " ERR");
        // --- raw copy path (new content so the copy is meaningful) ---
        char col2[80] = "skipped (payload > 320 MB)";
        size_t bytes = (size_t)K * S;
        if (bytes <= ((size_t)320 << 20)) {
            uint64_t s2 = s1 + 100000;
            sa_regen_ranges(&A, &RA, s2, rg, nr);
            std::vector<uint8_t> msg(SR_HDR_BYTES + nr * 8 + bytes);
            t0 = now_ms();
            sr_patch_encode(msg.data(), (uint32_t)msg.size(), ST_N, s2, rg, nr);
            size_t off = SR_HDR_BYTES + nr * 8;
            for (uint32_t i = 0; i < nr; i++) { size_t n = (size_t)rg[i].len * S; cudaSetDevice(A.dev); if (cudaMemcpy(msg.data() + off, A.d_base + (size_t)rg[i].start * S, n, cudaMemcpyDeviceToHost) != cudaSuccess) { printf("[tx] D2H failed\n"); return 1; } off += n; }
            send_msg(s, 5, msg.data(), (uint32_t)msg.size()); bool ok2 = ack(s, 5, &rc, &cells, &us); double tw = now_ms() - t0;
            uint32_t bad2 = 0; verify(s, &A, &bad2);
            snprintf(col2, 80, "%8.1f ms (rx apply %.1f) bad=%u%s", tw, us / 1000.0, bad2, ok2 && rc == 0 && cells == K ? "" : " ERR");
        }
        printf("  %6u %7u %7d %6.1f MB | %-34s | %-34s\n", K, nr, wl, bytes / 1048576.0, col1, col2);
    }
    send_msg(s, 4, NULL, 0); closesocket(s); sa_regen_free(&RA); sa_free(&A); return 0;
}

int main(int argc, char **argv) {
    if (argc < 5) { printf("usage: rx <dev> <port> <cell_bytes> | tx <dev> <port> <cell_bytes> [host]\n"); return 1; }
    WSADATA w; WSAStartup(MAKEWORD(2, 2), &w);
    int dev = atoi(argv[2]), port = atoi(argv[3]); size_t S = (size_t)atoll(argv[4]);
    if (S % 16 || !S) { printf("cell_bytes must be a multiple of 16\n"); return 1; }
    return !strcmp(argv[1], "rx") ? run_rx(dev, port, S) : run_tx(dev, port, S, argc > 5 ? argv[5] : "127.0.0.1");
}

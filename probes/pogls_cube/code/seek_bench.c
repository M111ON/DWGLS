// Seek benchmark 4x4x4 (64 cells): เทียบค่า address function ที่มากับคีย์ 54 หน้า
//   row-major | morton | hilbert3D (พอร์ตจาก seek.py ที่ verify แล้ว) | hilbert LUT 64
//   + decode คีย์ LetterCube 123 bit -> cell
// working set เล็ก (4,096 รายการ) วนซ้ำ -> วัดต้นทุนฟังก์ชัน ไม่ใช่วัด memory bandwidth
// build: gcc -O2 -o seek_bench seek_bench.c
#include <stdint.h>
#include <stdio.h>
#include <time.h>
#include <stdlib.h>

static inline uint32_t hilbert3(uint32_t x, uint32_t y, uint32_t z) {
    uint32_t X[3] = {x, y, z};
    uint32_t M = 2, Q = M;                      // b = 2 bits ต่อแกน
    while (Q > 1) {
        uint32_t P = Q - 1;
        for (int i = 0; i < 3; i++) {
            if (X[i] & Q) X[0] ^= P;
            else { uint32_t t = (X[0] ^ X[i]) & P; X[0] ^= t; X[i] ^= t; }
        }
        Q >>= 1;
    }
    for (int i = 1; i < 3; i++) X[i] ^= X[i - 1];
    uint32_t t = 0; Q = M;
    while (Q > 1) { if (X[2] & Q) t ^= Q - 1; Q >>= 1; }
    for (int i = 0; i < 3; i++) X[i] ^= t;
    uint32_t idx = 0;
    for (int bit = 1; bit >= 0; bit--)
        for (int i = 0; i < 3; i++) idx = (idx << 1) | ((X[i] >> bit) & 1);
    return idx;
}
static inline uint32_t morton(uint32_t x, uint32_t y, uint32_t z) {
    uint32_t r = 0;
    for (int b = 0; b < 2; b++) r |= ((x >> b) & 1) << (3 * b) | ((y >> b) & 1) << (3 * b + 1) | ((z >> b) & 1) << (3 * b + 2);
    return r;
}
static inline uint32_t rowmajor(uint32_t x, uint32_t y, uint32_t z) { return z * 16 + y * 4 + x; }

static uint8_t HLUT[64];                        // row-major -> hilbert
static uint8_t table[64];

// คีย์: 12 การ์ด x 4 bit + 15 letter x 5 bit = 123 bit ใน k0 (63 bit) + k1 (60 bit)
static inline uint32_t key_cell(uint64_t k0, uint64_t k1) {
    uint32_t cm = 0;
    for (int i = 0; i < 12; i++) cm |= 1u << ((k0 >> (4 * i)) & 0xF);
    uint32_t lm = 0;
    for (int i = 0; i < 3; i++) lm |= 1u << ((k0 >> (48 + 5 * i)) & 0x1F);
    for (int i = 0; i < 12; i++) lm |= 1u << ((k1 >> (5 * i)) & 0x1F);
    if (__builtin_popcount(cm) != 12 || __builtin_popcount(lm) != 15) return 0xFFFFFFFFu;  // ตรวจไม่ผ่าน
    uint32_t missing = (~cm) & 0x1FFF;
    uint32_t c = __builtin_ctz(missing);
    return hilbert3(c & 3, (c >> 2) & 3, (c >> 4) & 3);
}

static double now(void) { return (double)clock() / CLOCKS_PER_SEC; }
#define M 4096
#define REP 4096

int main(void) {
    static uint32_t xs[M], ys[M], zs[M];
    static uint64_t k0s[M], k1s[M];
    srand(12345);
    for (int i = 0; i < M; i++) { xs[i] = rand() & 3; ys[i] = rand() & 3; zs[i] = rand() & 3; }
    for (int i = 0; i < M; i++) {                                  // คีย์ที่ถูกต้องจริง
        int deck[13]; for (int j = 0; j < 13; j++) deck[j] = j;
        for (int j = 0; j < 12; j++) { int r = j + rand() % (13 - j); int t = deck[j]; deck[j] = deck[r]; deck[r] = t; }
        int ls[26]; for (int j = 0; j < 26; j++) ls[j] = j;
        for (int j = 0; j < 15; j++) { int r = j + rand() % (26 - j); int t = ls[j]; ls[j] = ls[r]; ls[r] = t; }
        uint64_t k0 = 0, k1 = 0;
        for (int j = 0; j < 12; j++) k0 |= (uint64_t)deck[j] << (4 * j);
        for (int j = 0; j < 3; j++) k0 |= (uint64_t)ls[j] << (48 + 5 * j);
        for (int j = 0; j < 12; j++) k1 |= (uint64_t)ls[3 + j] << (5 * j);
        k0s[i] = k0; k1s[i] = k1;
    }
    for (int i = 0; i < 64; i++) table[i] = (uint8_t)i;
    for (int x = 0; x < 4; x++) for (int y = 0; y < 4; y++) for (int z = 0; z < 4; z++) HLUT[rowmajor(x, y, z)] = (uint8_t)hilbert3(x, y, z);
    int seen[64] = {0}; for (int i = 0; i < 64; i++) seen[HLUT[i]]++;
    int ok = 1; for (int i = 0; i < 64; i++) ok &= seen[i] == 1;
    printf("hilbert LUT bijective: %s\n", ok ? "yes" : "NO");
    uint32_t good = 0; for (int i = 0; i < M; i++) good += key_cell(k0s[i], k1s[i]) != 0xFFFFFFFFu;
    printf("key decode valid: %u/%u\n", good, M);

    volatile uint64_t sink = 0;
    double t0, dt;
    t0 = now(); { uint64_t s = 0; for (int r = 0; r < REP; r++) for (int i = 0; i < M; i++) s += rowmajor(xs[i], ys[i], zs[i]); sink = s; } dt = now() - t0;
    printf("row-major        %6.3f ns/op\n", 1e9 * dt / (REP * (double)M));
    t0 = now(); { uint64_t s = 0; for (int r = 0; r < REP; r++) for (int i = 0; i < M; i++) s += morton(xs[i], ys[i], zs[i]); sink = s; } dt = now() - t0;
    printf("morton           %6.3f ns/op\n", 1e9 * dt / (REP * (double)M));
    t0 = now(); { uint64_t s = 0; for (int r = 0; r < REP; r++) for (int i = 0; i < M; i++) s += hilbert3(xs[i], ys[i], zs[i]); sink = s; } dt = now() - t0;
    printf("hilbert3 formula %6.3f ns/op\n", 1e9 * dt / (REP * (double)M));
    t0 = now(); { uint64_t s = 0; for (int r = 0; r < REP; r++) for (int i = 0; i < M; i++) s += HLUT[rowmajor(xs[i], ys[i], zs[i])]; sink = s; } dt = now() - t0;
    printf("hilbert LUT      %6.3f ns/op\n", 1e9 * dt / (REP * (double)M));
    t0 = now(); { uint64_t s = 0; for (int r = 0; r < REP; r++) for (int i = 0; i < M; i++) s += key_cell(k0s[i], k1s[i]); sink = s; } dt = now() - t0;
    printf("key decode+seek  %6.3f ns/key\n", 1e9 * dt / (REP * (double)M));
    uint8_t perm[64]; for (int i = 0; i < 64; i++) perm[i] = (uint8_t)((i * 37 + 11) & 63);
    uint32_t p = 0; t0 = now(); for (uint32_t i = 0; i < (1u << 24); i++) { p = perm[p]; }
    dt = now() - t0; sink = p;
    printf("dependent chain  %6.3f ns/step (L1 latency)\n", 1e9 * dt / (1u << 24));
    (void)sink;
    return 0;
}

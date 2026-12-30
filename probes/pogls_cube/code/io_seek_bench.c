// วัด I/O seek จริงกับไฟล์ stream บนดิสก์: mmap แล้ว decode ตามลำดับต่างๆ
// ทุกลำดับ decode จำนวนก้อนเท่ากัน (n) เพื่อเทียบเวลาได้ตรง
//   seq        เรียงตามไฟล์
//   rand1      สุ่มทีละก้อน
//   rand8      สุ่มแบบกลุ่ม 8 ก้อนติดกัน (แบบ row-mode ในไฟล์)
//   hilbert1   เรียงแบบ Hilbert ภายในกลุ่ม 64 ก้อน
//   hilbert8   8 ก้อนติดกันตามลำดับ Hilbert (กระจายในไฟล์)
// 2 รอบ: warm (page cache) และ cold (EmptyWorkingSet บังคับ fault จากดิสก์)
// build: gcc -O2 -o io_seek_bench io_seek_bench.c -lpsapi
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <windows.h>
#include <psapi.h>

static uint8_t *stream; static uint32_t nb, nval; static uint32_t *offs; static uint8_t L[256];
static int count_[33], firstcode[33], firstsymbol[33], symbols[256], maxlen;
static uint64_t badsym, stream_bytes;
static int64_t firstbad = -1;

static inline uint64_t peek64(uint64_t bitpos) {
    uint64_t b = bitpos >> 3, lo = 0, hi = 0; int sh = (int)(bitpos & 7);
    size_t avail = stream_bytes > b ? (size_t)(stream_bytes - b) : 0;
    memcpy(&lo, stream + b, avail < 8 ? avail : 8);        // กันอ่านเกินปลาย mapping
    if (!sh) return lo;
    if (avail > 8) memcpy(&hi, stream + b + 8, (avail - 8) < 8 ? (avail - 8) : 8);
    return (lo >> sh) | (hi << (64 - sh));
}
static inline int decode_sym(uint64_t *pos, uint64_t low) {  // อ่านจากบิตสูงลงมา = ลำดับเดินหน้าใน stream
    int code = 0, l = 0;
    while (l <= maxlen && *pos >= low) {
        code = (code << 1) | (int)(peek64(*pos) & 1);
        (*pos)--;
        l++;
        if (count_[l] && code - firstcode[l] < count_[l]) return symbols[firstsymbol[l] + code - firstcode[l]];
    }
    return -1;
}
static inline uint64_t decode_block(uint32_t b) {
    uint64_t start = offs[b], ln = offs[b + 1] - start, nbexp = ln - 512;
    uint64_t pos = start + nbexp + 511, acc = 0;
    for (int i = 0; i < 64; i++) {
        int sym = decode_sym(&pos, start + 512);
        if (sym < 0) { badsym++; if (firstbad < 0) { firstbad = b; printf("      fail b=%u i=%d pos=%llu low=%llu\n", b, i, (unsigned long long)pos, (unsigned long long)(start + 512)); } sym = 0; }
        acc += (uint64_t)sym + (peek64(start + 8 * i) & 0xFF);
    }
    return acc;
}
static inline uint32_t hilbert3(uint32_t x, uint32_t y, uint32_t z) {
    uint32_t X[3] = {x, y, z}, M = 2, Q = M;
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
    for (int bit = 1; bit >= 0; bit--) for (int i = 0; i < 3; i++) idx = (idx << 1) | ((X[i] >> bit) & 1);
    return idx;
}
static double qpc(void) { LARGE_INTEGER t; QueryPerformanceCounter(&t); return (double)t.QuadPart; }
static double freq;
static uint32_t *perm;
static volatile uint64_t sink;
static void report_bad(void) { if (badsym) { printf("    [badsym=%llu firstbad=%lld]\n", (unsigned long long)badsym, (long long)firstbad); badsym = 0; firstbad = -1; } }

static double run_touch(const char *kind, uint32_t n) {     // แตะ 1 ไบต์/ก้อน = วัด page fault อย่างเดียว ไม่รวม decode
    uint64_t acc = 0;
    double t0 = qpc();
    if (!strcmp(kind, "seq")) {
        for (uint32_t i = 0; i < n; i++) acc += stream[offs[i % nb] >> 3];
    } else if (!strcmp(kind, "rand1")) {
        for (uint32_t i = 0; i < n; i++) acc += stream[offs[perm[i % nb]] >> 3];
    } else if (!strcmp(kind, "rand8")) {
        for (uint32_t i = 0; i < n; i += 8) { uint32_t g = (perm[i % nb] / 8) * 8; for (int j = 0; j < 8; j++) acc += stream[offs[g + j] >> 3]; }
    } else if (!strcmp(kind, "hilbert1")) {
        for (uint32_t i = 0; i < n; i++) { uint32_t c = i & 63; acc += stream[offs[(i >> 6) * 64 + hilbert3(c & 3, (c >> 2) & 3, (c >> 4) & 3)] >> 3]; }
    } else {
        for (uint32_t i = 0; i < n; i += 8) for (int j = 0; j < 8; j++) { uint32_t c = i & 63, cc = c + j; acc += stream[offs[(i >> 6) * 64 + hilbert3(cc & 3, (cc >> 2) & 3, (cc >> 4) & 3)] >> 3]; }
    }
    double dt = (qpc() - t0) / freq;
    sink = acc;
    return dt;
}

static double run(const char *kind, uint32_t n) {
    uint64_t acc = 0;
    double t0 = qpc();
    if (!strcmp(kind, "seq")) {
        for (uint32_t i = 0; i < n; i++) acc += decode_block(i % nb);
    } else if (!strcmp(kind, "rand1")) {
        for (uint32_t i = 0; i < n; i++) acc += decode_block(perm[i % nb]);
    } else if (!strcmp(kind, "rand8")) {
        for (uint32_t i = 0; i < n; i += 8) { uint32_t g = (perm[i % nb] / 8) * 8; for (int j = 0; j < 8; j++) acc += decode_block(g + j); }
    } else if (!strcmp(kind, "hilbert1")) {
        for (uint32_t i = 0; i < n; i++) { uint32_t c = i & 63; acc += decode_block((i >> 6) * 64 + hilbert3(c & 3, (c >> 2) & 3, (c >> 4) & 3)); }
    } else { // hilbert8: 8 ก้อนติดกันตามลำดับ Hilbert
        for (uint32_t i = 0; i < n; i += 8) for (int j = 0; j < 8; j++) { uint32_t c = i & 63; uint32_t cc = c + j; acc += decode_block((i >> 6) * 64 + hilbert3(cc & 3, (cc >> 2) & 3, (cc >> 4) & 3)); }
    }
    double dt = (qpc() - t0) / freq;
    sink = acc;
    report_bad();
    return dt;
}

int main(void) {
    FILE *f = fopen("ioseek.bin", "rb"); if (!f) { puts("no ioseek.bin"); return 1; }
    char mg[4]; fread(mg, 1, 4, f); fread(&nb, 4, 1, f); fread(&nval, 4, 1, f); fread(L, 1, 256, f);
    offs = malloc(4 * (nb + 1)); fread(offs, 4, nb + 1, f);
    fclose(f);
    HANDLE h = CreateFileA("ioseek.bin", GENERIC_READ, FILE_SHARE_READ, NULL, OPEN_EXISTING, 0, NULL);
    HANDLE hm = CreateFileMappingA(h, NULL, PAGE_READONLY, 0, 0, NULL);
    uint8_t *view = (uint8_t *)MapViewOfFile(hm, FILE_MAP_READ, 0, 0, 0);
    if (!view) { puts("map failed"); return 1; }
    stream = view + 268 + 4 * (uint64_t)(nb + 1);        // ข้าม header ไปที่ต้น stream
    stream_bytes = GetFileSize(h, NULL) - (268 + 4 * (uint64_t)(nb + 1));   // ส่วน stream หลัง header
    for (int s = 0; s < 256; s++) count_[L[s]]++;
    int code = 0, k = 0;
    for (int l = 1; l <= 32; l++) { firstcode[l] = code; firstsymbol[l] = k; code = (code + count_[l]) << 1; k += count_[l]; if (count_[l]) maxlen = l; }
    k = 0; for (int l = 1; l <= 32; l++) for (int s = 0; s < 256; s++) if (L[s] == l) symbols[k++] = s;
    LARGE_INTEGER q; QueryPerformanceFrequency(&q); freq = (double)q.QuadPart;

    perm = malloc(4 * nb);
    srand(7); for (uint32_t i = 0; i < nb; i++) perm[i] = i;
    for (uint32_t i = nb - 1; i > 0; i--) { uint32_t j = (uint32_t)rand() % (i + 1); uint32_t t = perm[i]; perm[i] = perm[j]; perm[j] = t; }

    uint32_t n = nb;                                    // ทุกลำดับ decode n ก้อนเท่ากัน
    const char *kinds[5] = {"seq", "rand1", "rand8", "hilbert1", "hilbert8"};
    for (int pass = 0; pass < 2; pass++) {
        printf("\n== %s ==\n", pass ? "cold (EmptyWorkingSet -> อ่านจากดิสก์)" : "warm (page cache)");
        printf("  -- decode เต็ม --\n");
        for (int o = 0; o < 5; o++) {
            if (pass == 1) EmptyWorkingSet(GetCurrentProcess());
            double dt = run(kinds[o], n);
            printf("  %-9s %8.1f ns/ก้อน  (%8.2f ms ทั้งหมด)\n", kinds[o], dt / n * 1e9, dt * 1e3);
        }
        printf("  -- แตะ 1 ไบต์/ก้อน (I/O อย่างเดียว) --\n");
        for (int o = 0; o < 5; o++) {
            if (pass == 1) EmptyWorkingSet(GetCurrentProcess());
            double dt = run_touch(kinds[o], n);
            printf("  %-9s %8.1f ns/ก้อน  (%8.2f ms ทั้งหมด)\n", kinds[o], dt / n * 1e9, dt * 1e3);
        }
    }
    return 0;
}

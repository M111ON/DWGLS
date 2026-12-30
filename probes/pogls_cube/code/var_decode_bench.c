// S2 decoder ใน C: block = 512 sign+mantissa | Huffman exp จริง | คีย์ 123 | scratch 120
// อ่าน stream.bin ที่ var_stream_gen.py สร้าง, ตรวจ bit-exact กับ raw.bin, แล้ววัด throughput
// build: gcc -O2 -o var_decode_bench var_decode_bench.c
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static uint8_t *stream; static uint32_t nb, nval; static uint32_t *offs; static uint8_t L[256];
static uint16_t *raw;
static int count_[33], firstcode[33], firstsymbol[33], symbols[256], maxlen;

static inline int getbit(uint64_t pos) { return (stream[pos >> 3] >> (pos & 7)) & 1; }
static inline uint64_t peek64(uint64_t bitpos) {      // 8 ไบต์ที่ตำแหน่ง bit ใดๆ (ไม่ต้อง align)
    uint64_t b = bitpos >> 3, lo, hi; int sh = (int)(bitpos & 7);
    memcpy(&lo, stream + b, 8);
    if (!sh) return lo;
    memcpy(&hi, stream + b + 8, 8);
    return (lo >> sh) | (hi << (64 - sh));
}
static inline uint64_t getbits(uint64_t pos, int n) {      // LSB-first field
    uint64_t v = 0;
    for (int i = 0; i < n; i++) v |= (uint64_t)getbit(pos + i) << i;
    return v;
}
static inline int decode_sym(uint64_t *pos, uint64_t low) {
    int code = 0, l = 0;
    while (*pos >= low && *pos < (1ULL << 62)) {
        // อ่านจากบนลงล่าง: pos วิ่งถอยหลัง
        code = (code << 1) | getbit((*pos)--);
        l++;
        if (l <= maxlen && count_[l] && code - firstcode[l] < count_[l]) return symbols[firstsymbol[l] + code - firstcode[l]];
    }
    return -1;
}

int main(void) {
    FILE *f = fopen("stream.bin", "rb"); if (!f) { puts("no stream.bin"); return 1; }
    char mg[4]; fread(mg, 1, 4, f); fread(&nb, 4, 1, f); fread(&nval, 4, 1, f); fread(L, 1, 256, f);
    uint32_t ngroups; fread(&ngroups, 4, 1, f);
    uint64_t *gk0 = malloc(8 * ngroups), *gk1 = malloc(8 * ngroups);
    for (uint32_t g = 0; g < ngroups; g++) { fread(&gk0[g], 8, 1, f); fread(&gk1[g], 8, 1, f); }
    offs = malloc(4 * (nb + 1)); fread(offs, 4, nb + 1, f);
    long hdr = ftell(f); fseek(f, 0, SEEK_END); long sz = ftell(f) - hdr; fseek(f, hdr, SEEK_SET);
    stream = calloc(sz + 16, 1); fread(stream, 1, sz, f); fclose(f);
    raw = malloc(2 * nval); f = fopen("raw.bin", "rb"); fread(raw, 2, nval, f); fclose(f);
    for (int s = 0; s < 256; s++) count_[L[s]]++;
    int code = 0, k = 0;
    for (int l = 1; l <= 32; l++) { firstcode[l] = code; firstsymbol[l] = k; code = (code + count_[l]) << 1; k += count_[l]; if (count_[l]) maxlen = l; }
    k = 0; for (int l = 1; l <= 32; l++) for (int s = 0; s < 256; s++) if (L[s] == l) symbols[k++] = s;

    // ตรวจ bit-exact + เก็บ checksum
    uint64_t bad = 0, chk = 0, keybad = 0, nscr = 0;
    for (uint32_t g = 0; g < ngroups; g++) {
        uint32_t cm = 0, lm = 0;
        for (int i = 0; i < 12; i++) cm |= 1u << ((gk0[g] >> (4 * i)) & 0xF);
        for (int i = 0; i < 3; i++) lm |= 1u << ((gk0[g] >> (48 + 5 * i)) & 0x1F);
        for (int i = 0; i < 12; i++) lm |= 1u << ((gk1[g] >> (5 * i)) & 0x1F);
        if (__builtin_popcount(cm) != 12 || __builtin_popcount(lm) != 15) keybad++;
    }
    for (uint32_t b = 0; b < nb; b++) {
        uint64_t start = offs[b], end = offs[b + 1], ln = end - start;
        uint32_t mask = (uint32_t)getbits(start + 512, 15); int occ = __builtin_popcount(mask);
        uint64_t nbexp = ln - 527 - 8 * occ;
        uint64_t pos = start + 527 + nbexp - 1;
        for (int i = 0; i < 64; i++) {
            int sym = decode_sym(&pos, start + 527);
            uint8_t by = (uint8_t)peek64(start + 8 * i);
            uint16_t v = (uint16_t)(((by >> 7) << 15) | (sym << 7) | (by & 0x7F));
            if (v != raw[(uint64_t)b * 64 + i]) bad++;
            chk += v;
        }
        nscr += occ;
    }
    printf("bit-exact: %s (%llu ผิด) | key groups valid %u/%u | scratch slots เฉลี่ย %.2f/15 | checksum %llx\n", bad ? "NO" : "yes", (unsigned long long)bad, ngroups - (uint32_t)keybad, ngroups, (double)nscr / nb, (unsigned long long)chk);

    // throughput: decode ซ้ำ R รอบ ไม่ตรวจ
    int R = 30; clock_t t0 = clock(); uint64_t acc = 0;
    for (int r = 0; r < R; r++)
        for (uint32_t b = 0; b < nb; b++) {
            uint64_t start = offs[b], ln = offs[b + 1] - start;
            int occ = __builtin_popcount((uint32_t)getbits(start + 512, 15));
            uint64_t nbexp = ln - 527 - 8 * occ, pos = start + 527 + nbexp - 1;
            for (int i = 0; i < 64; i++) {
                int sym = decode_sym(&pos, start + 527);
                acc += (uint64_t)sym + (uint8_t)peek64(start + 8 * i);
            }
        }
    double dt = (double)(clock() - t0) / CLOCKS_PER_SEC;
    double vals = (double)R * nb * 64;
    printf("decode: %.1f M ค่า/s | %.1f MB/s output bf16 | (%d รอบ, checksum %llx)\n", vals / dt / 1e6, vals * 2 / dt / 1e6, R, (unsigned long long)acc);
    free(stream); free(offs); free(raw);
    return 0;
}

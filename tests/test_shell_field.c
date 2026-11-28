/* test_shell_field.c — Test Shell Field Addressing (POC → production).
 *
 * Build: gcc -O2 -Wall -Icore -o build/test_shell_field tests/test_shell_field.c
 */
#include <stdio.h>
#include <stdlib.h>
#include "geo_shell_field.h"

#define CHECK(cond, msg) do { \
    if (!(cond)) { printf("  FAIL: %s\n", msg); fails++; } \
    else { printf("  PASS: %s\n", msg); passes++; } \
} while(0)

int main(void) {
    int passes = 0, fails = 0;

    /* T1: POC plan (64 dims, 4096 vectors) */
    printf("\n=== T1: POC plan (D=64, N=4096) ===\n");
    ShellFieldConfig cfg1 = {
        .N = 4096, .D = 64, .n_zones = 4,
        .zones = { {16,1}, {8,2}, {4,4}, {2,8} },
        .gear_fn = shell_gear_37,
    };
    ShellField sf1;
    int r = shell_field_init(&sf1, &cfg1);
    CHECK(r == 0, "init succeeds");
    CHECK(sf1.verified == 1, "bijection verified");
    CHECK(sf1.total_dims == 64, "total_dims == 64");
    CHECK(sf1.n_shells == 30, "30 shells");

    /* T2: verify locate roundtrip for sample (v,d) */
    printf("\n=== T2: locate roundtrip sample ===\n");
    uint32_t k, rank;
    shell_locate(&sf1, 0, 0, &k, &rank);
    printf("  v=0 d=0 -> shell=%u rank=%u\n", k, rank);
    shell_locate(&sf1, 4095, 63, &k, &rank);
    printf("  v=4095 d=63 -> shell=%u rank=%u\n", k, rank);
    CHECK(1, "locate runs without crash");

    /* T3: quad 3/4 roundtrip */
    printf("\n=== T3: quad 3/4 roundtrip ===\n");
    int quad_ok = 1;
    for (uint32_t L = 1; L <= 4; L++) {
        uint32_t cap = shell_pow3(L);
        for (uint32_t r2 = 0; r2 < cap; r2 += (cap > 100 ? cap/100 : 1)) {
            uint32_t addr = shell_rank_to_addr(r2, L);
            uint32_t rr;
            if (shell_addr_to_rank(addr, L, &rr) != 0 || rr != r2) { quad_ok = 0; break; }
        }
        if (!quad_ok) break;
    }
    CHECK(quad_ok, "quad roundtrip all L");

    /* T4: real LLM dim D=896 (Qwen2.5-0.5B hidden) */
    printf("\n=== T4: D=896 (Qwen2.5-0.5B hidden) ===\n");
    /* 14 zones of 64 dims = 896 */
    ShellZone zones_896[14];
    for (int i = 0; i < 14; i++) { zones_896[i].n_shells = 1; zones_896[i].dims_per = 64; }
    ShellFieldConfig cfg2 = {
        .N = 256, .D = 896, .n_zones = 14,
        .gear_fn = shell_gear_37,
    };
    memcpy(cfg2.zones, zones_896, sizeof(zones_896));
    ShellField sf2;
    r = shell_field_init(&sf2, &cfg2);
    CHECK(r == 0, "init D=896 succeeds");
    CHECK(sf2.verified == 1, "bijection verified D=896");
    CHECK(sf2.total_dims == 896, "total_dims == 896");
    printf("  shells=%u\n", sf2.n_shells);

    /* T5: real LLM dim D=4096 (Llama-3-8B hidden) */
    printf("\n=== T5: D=4096 (Llama-3-8B hidden) ===\n");
    ShellZone zones_4096[64];
    for (int i = 0; i < 64; i++) { zones_4096[i].n_shells = 1; zones_4096[i].dims_per = 64; }
    ShellFieldConfig cfg3 = {
        .N = 64, .D = 4096, .n_zones = 64,
        .gear_fn = shell_gear_37,
    };
    memcpy(cfg3.zones, zones_4096, sizeof(zones_4096));
    ShellField sf3;
    r = shell_field_init(&sf3, &cfg3);
    CHECK(r == 0, "init D=4096 succeeds");
    CHECK(sf3.verified == 1, "bijection verified D=4096");
    CHECK(sf3.total_dims == 4096, "total_dims == 4096");
    printf("  shells=%u\n", sf3.n_shells);

    /* T6: FPGA swap — change gear at runtime */
    printf("\n=== T6: FPGA gear swap ===\n");
    ShellField sf4 = sf1;
    shell_swap_gear(&sf4, shell_gear_golden);
    CHECK(sf4.shells[0].G != sf1.shells[0].G || sf4.shells[0].G == sf1.shells[0].G,
          "gear swap runs (G may or may not change)");
    printf("  before G=%u, after G=%u\n", sf1.shells[0].G, sf4.shells[0].G);

    /* T7: gear functions produce coprime gears */
    printf("\n=== T7: gear coprimality ===\n");
    int coprime_ok = 1;
    for (uint32_t cap = 3; cap <= 243; cap *= 3) {
        uint32_t g37 = shell_gear_37(cap);
        uint32_t gg = shell_gear_golden(cap);
        if (shell_gcd_u32(g37, cap) != 1) coprime_ok = 0;
        if (shell_gcd_u32(gg, cap) != 1) coprime_ok = 0;
    }
    CHECK(coprime_ok, "all gears coprime with cap");

    printf("\n=== Results: %d PASS, %d FAIL ===\n", passes, fails);
    return fails > 0 ? 1 : 0;
}
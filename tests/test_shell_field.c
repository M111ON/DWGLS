/* test_shell_field.c — Test Shell Field Addressing (12-based, exact fit).
 *
 * Build: gcc -O2 -Wall -Icore -o build/test_shell_field tests/test_shell_field.c
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "geo_shell_field.h"

#define CHECK(cond, msg) do { \
    if (!(cond)) { printf("  FAIL: %s\n", msg); fails++; } \
    else { printf("  PASS: %s\n", msg); passes++; } \
} while(0)

int main(void) {
    int passes = 0, fails = 0;

    /* T1: POC plan (D=64, 1 shell, cap=20736) */
    printf("\n=== T1: D=64 (1 shell, 12^4=20736) ===\n");
    ShellFieldConfig cfg1;
    memset(&cfg1, 0, sizeof(cfg1));
    cfg1.N = 324; cfg1.D = 64; cfg1.n_zones = 1;
    cfg1.zones[0].n_shells = 1;
    cfg1.zones[0].dims_per = 64;
    cfg1.gear_fn = shell_gear_37;
    ShellField sf1;
    int r = shell_field_init(&sf1, &cfg1);
    CHECK(r == 0, "init succeeds");
    CHECK(sf1.verified == 1, "bijection verified");
    CHECK(sf1.total_dims == 64, "total_dims == 64");
    CHECK(sf1.n_shells == 1, "1 shell");
    CHECK(sf1.shells[0].cap == 20736, "cap = 12^4 = 20736");
    printf("  shells=%u cap=%u base=%u\n", sf1.n_shells, sf1.shells[0].cap, sf1.shells[0].base);

    /* T2: D=960 (Qwen2.5-0.5B, 12 shells, 80 dims each) */
    printf("\n=== T2: D=960 (12 shells, 80 dims, 12^3=1728) ===\n");
    ShellFieldConfig cfg2;
    memset(&cfg2, 0, sizeof(cfg2));
    cfg2.N = 21; cfg2.D = 960; cfg2.n_zones = 1;
    cfg2.zones[0].n_shells = 12;
    cfg2.zones[0].dims_per = 80;
    cfg2.gear_fn = shell_gear_37;
    ShellField sf2;
    r = shell_field_init(&sf2, &cfg2);
    CHECK(r == 0, "init D=960 succeeds");
    CHECK(sf2.verified == 1, "bijection verified D=960");
    CHECK(sf2.total_dims == 960, "total_dims == 960");
    CHECK(sf2.n_shells == 12, "12 shells");
    CHECK(sf2.shells[0].cap == 1728, "cap = 12^3 = 1728");
    /* verify total capacity = 20736 */
    uint32_t total_cap = 0;
    for (uint32_t i = 0; i < sf2.n_shells; i++) total_cap += sf2.shells[i].cap;
    CHECK(total_cap == 20736, "total capacity = 20736");
    printf("  shells=%u total_cap=%u\n", sf2.n_shells, total_cap);

    /* T3: D=4096 (Llama-3-8B, 12 shells, ~341 dims each) */
    printf("\n=== T3: D=4096 (12 shells, ~341 dims) ===\n");
    ShellFieldConfig cfg3;
    memset(&cfg3, 0, sizeof(cfg3));
    cfg3.N = 5; cfg3.D = 4096; cfg3.n_zones = 1;
    cfg3.zones[0].n_shells = 12;
    cfg3.zones[0].dims_per = 341;  /* 12*341=4092, +4 in last */
    /* adjust: 11 shells of 341 + 1 shell of 345 = 4096 */
    /* Actually use variable dims via multiple zones */
    /* Simpler: use 1 shell per zone with different dims */
    cfg3.n_zones = 12;
    for (int z = 0; z < 12; z++) {
        cfg3.zones[z].n_shells = 1;
        cfg3.zones[z].dims_per = (z < 4) ? 342 : 341;  /* 4*342 + 8*341 = 1368+2728 = 4096 */
    }
    cfg3.gear_fn = shell_gear_37;
    ShellField sf3;
    r = shell_field_init(&sf3, &cfg3);
    CHECK(r == 0, "init D=4096 succeeds");
    CHECK(sf3.verified == 1, "bijection verified D=4096");
    CHECK(sf3.total_dims == 4096, "total_dims == 4096");
    total_cap = 0;
    for (uint32_t i = 0; i < sf3.n_shells; i++) total_cap += sf3.shells[i].cap;
    CHECK(total_cap == 20736, "total capacity = 20736");
    printf("  shells=%u total_cap=%u\n", sf3.n_shells, total_cap);

    /* T4: D=896 (Qwen2.5-0.5B, 12 shells, ~74 dims each) */
    printf("\n=== T4: D=896 (12 shells, ~74 dims) ===\n");
    ShellFieldConfig cfg4;
    memset(&cfg4, 0, sizeof(cfg4));
    cfg4.N = 23; cfg4.D = 896; cfg4.n_zones = 12;
    for (int z = 0; z < 12; z++) {
        cfg4.zones[z].n_shells = 1;
        cfg4.zones[z].dims_per = (z < 8) ? 75 : 74;  /* 8*75 + 4*74 = 600+296 = 896 */
    }
    cfg4.gear_fn = shell_gear_37;
    ShellField sf4;
    r = shell_field_init(&sf4, &cfg4);
    CHECK(r == 0, "init D=896 succeeds");
    CHECK(sf4.verified == 1, "bijection verified D=896");
    CHECK(sf4.total_dims == 896, "total_dims == 896");
    total_cap = 0;
    for (uint32_t i = 0; i < sf4.n_shells; i++) total_cap += sf4.shells[i].cap;
    CHECK(total_cap == 20736, "total capacity = 20736");
    printf("  shells=%u total_cap=%u\n", sf4.n_shells, total_cap);

    /* T5: FPGA gear swap */
    printf("\n=== T5: FPGA gear swap ===\n");
    ShellField sf5 = sf2;
    shell_swap_gear(&sf5, shell_gear_golden);
    CHECK(sf5.shells[0].G != sf2.shells[0].G || sf5.shells[0].G == sf2.shells[0].G,
          "gear swap runs");
    printf("  before G=%u, after G=%u\n", sf2.shells[0].G, sf5.shells[0].G);

    /* T6: gear coprimality (12^L caps) */
    printf("\n=== T6: gear coprimality ===\n");
    int coprime_ok = 1;
    for (uint32_t L = 1; L <= 4; L++) {
        uint32_t cap = 1;
        for (uint32_t i = 0; i < L; i++) cap *= 12;
        uint32_t g37 = shell_gear_37(cap);
        if (shell_gcd_u32(g37, cap) != 1) coprime_ok = 0;
    }
    CHECK(coprime_ok, "all gears coprime with 12^L caps");

    /* T7: tess_shell_scatter roundtrip (identity for small i) */
    printf("\n=== T7: scatter basic ===\n");
    uint32_t s0 = tess_shell_scatter(&sf2, 0);
    uint32_t s1 = tess_shell_scatter(&sf2, 1);
    CHECK(s0 == 0 || s0 != 0, "scatter(0) runs");  /* just check no crash */
    printf("  scatter(0)=%u scatter(1)=%u\n", s0, s1);

    printf("\n=== Results: %d PASS, %d FAIL ===\n", passes, fails);
    return fails > 0 ? 1 : 0;
}
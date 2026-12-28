/* test_focus_assembly_204.c — Stage1+2 unit tests for the assembled
 * inference core: geo_tent_view.h (point-focus), geo_focus_traits.h
 * (blueprint chooser, divisors, 1:12), geo_focus_cache.h (slot LRU,
 * pin rule, prefetch). Pure CPU, no CUDA, no file I/O.
 * Build: gcc -O2 -std=c11 -Wall -Icore tests/test_focus_assembly_204.c -o /tmp/t && /tmp/t
 */
#include <stdio.h>
#include <string.h>
#include "geo_tent_view.h"
#include "geo_focus_traits.h"
#include "geo_focus_cache.h"

static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { printf("FAIL: "); printf(__VA_ARGS__); printf("\n"); fails++; } } while (0)

static void test_tent(void)
{
    /* impulse ladder, peak 6 (rounds160-163 reconstruction) */
    const uint32_t expect[13] = {0,1,2,3,4,5,6,5,4,3,2,1,0};
    for (uint32_t p = 44; p <= 56; p++) {
        uint32_t sz = geo_tent_size(6, geo_tent_dist1d(50, p));
        CHECK(sz == expect[p - 44], "tent p=%u sz=%u want %u", p, sz, expect[p-44]);
    }
    /* conservation: interior tent sum = peak^2, active=2*peak-1 */
    for (uint32_t p = 10; p < 90; p++) {
        CHECK(geo_tent_sum1d(100, p, 6) == 36, "tent sum p=%u", p);
        CHECK(geo_tent_active1d(100, p, 6) == 11, "active p=%u", p);
    }
    /* lens rescale: peak^2 law, store untouched by construction */
    CHECK(geo_tent_sum1d(100, 50, 12) == 144, "peak12 sum");
    CHECK(geo_tent_sum1d(100, 50, 3) == 9, "peak3 sum");
    /* edge: support clipped at range boundary */
    CHECK(geo_tent_sum1d(100, 0, 6) == 21, "edge sum p0"); /* 6+5+4+3+2+1 */
    CHECK(geo_tent_active1d(100, 0, 6) == 6, "edge active p0");
    CHECK(geo_tent_size(6, 6) == 0 && geo_tent_size(6, 100) == 0, "far=0");
    CHECK(geo_tent_size(0, 0) == 0, "blind lens");
    /* fraction view: at pointer 6/6, at dist3 3/6, far 0/6 */
    uint32_t n, d;
    geo_tent_frac(6, 0, &n, &d); CHECK(n == 6 && d == 6, "frac0");
    geo_tent_frac(6, 3, &n, &d); CHECK(n == 3 && d == 6, "frac3");
    geo_tent_frac(0, 0, &n, &d); CHECK(n == 0 && d == 1, "frac blind");
    /* scale: stored 1000 at dist0 ->1000, dist3->500, far->0 */
    CHECK(geo_tent_scale_u32(1000, 6, 0) == 1000, "scale0");
    CHECK(geo_tent_scale_u32(1000, 6, 3) == 500, "scale3");
    CHECK(geo_tent_scale_u32(1000, 6, 9) == 0, "scale far");
    /* grid dist: (0,0)=idx0 to (2,1)=idx1*? w=4: idx6=(2,1) dist=3 */
    CHECK(geo_tent_dist_grid(6, 0, 4) == 3, "grid dist");
    printf("tent_view: ladder+conservation+lens+edge ... done\n");
}

static void test_traits(void)
{
    CHECK(GEO_FIELD_BOX_BYTES == 12u*12u*12u*12u, "20736=12^4");
    CHECK(GEO_FIELD_BOX_BYTES == 144u*144u, "20736=144^2");
    CHECK(GEO_CPU_PART == 1 && GEO_GPU_PART == 12, "1:12 owner split");
    /* mixed radix bijection over the 144 ring */
    uint8_t seen[144]; memset(seen, 0, sizeof seen);
    for (uint32_t a = 0; a < 144; a++) {
        uint32_t d2,d3,d4,d6; geo_unaddr144(a, &d2,&d3,&d4,&d6);
        CHECK(geo_addr144(d2,d3,d4,d6) == a, "addr144 roundtrip %u", a);
        seen[a] = 1;
    }
    CHECK(geo_place2()*2u*1u + 0, "place sanity"); /* silence */
    /* exact divisors: 256 last pow2; 384/576/648/768 exact; 512/1024 not */
    CHECK(geo_is_exact_divisor(256) && geo_is_exact_divisor(384), "div 256/384");
    CHECK(geo_is_exact_divisor(576) && geo_is_exact_divisor(648) &&
          geo_is_exact_divisor(768) && geo_is_exact_divisor(20736), "div set");
    CHECK(!geo_is_exact_divisor(512) && !geo_is_exact_divisor(1024) &&
          !geo_is_exact_divisor(100), "nondiv");
    /* 54 does NOT divide the 144 box but DOES divide 20736 (x384);
       64 likewise divides 20736 (x324) — field level, not local box */
    CHECK(geo_is_exact_divisor(54) && geo_is_exact_divisor(64), "54/64 field-level");
    /* count of exact divisors = 45 (a<=8,b<=4) */
    uint32_t cnt = 0;
    for (uint32_t i = 1; i <= 20736; i++) if (geo_is_exact_divisor(i)) cnt++;
    CHECK(cnt == 45, "divisor count %u want 45", cnt);
    /* boxes: Qwen0.5B field 675713664 = 32586 boxes (round128) */
    CHECK(geo_field_boxes(675713664ull) == 32586, "qwen boxes");
    CHECK(geo_boxes_for(20736) == 1 && geo_boxes_for(20737) == 2, "ceil boxes");
    CHECK(geo_box_spare(20737) == 20735, "spare");
    /* chooser: arbitrary sizes, NOT box-rounded on upload */
    static const GeoFocusEntry bp[] = {
        {0, 0,        3584,    0, GEO_D3, 0,0,0},
        {1, 100000,   4630528, 0, GEO_D4, 0,0,0},
        {2, 5000000,  20736,   0, GEO_D4, 0,0,0},
    };
    GeoFocusPlan p; geo_focus_plan_init(&p, bp, 3);
    CHECK(geo_focus_plan_add(&p, 1) == 0 && geo_focus_plan_add(&p, 0) == 0, "plan add");
    CHECK(geo_focus_plan_add(&p, 99) == -1, "plan unknown id refused");
    CHECK(p.total_bytes == 4630528ull + 3584ull, "plan bytes exact %llu",
          (unsigned long long)p.total_bytes);
    CHECK(p.active_vram == p.total_bytes, "plan active==bytes");
    CHECK(p.writeback_boxes == geo_boxes_for(p.total_bytes), "plan writeback");
    printf("focus_traits: addr144+divisors+chooser ... done\n");
}

static void test_cache(void)
{
    static GeoFocusCache c;
    /* K=2 slots, 4 blocks of 100B: sequence 0,1,0,2,0,1
       misses: 0,1,2(evict LRU=1),1(evict LRU=2) = 4 miss, 2 hit */
    geo_fc_init(&c, 2, 4);
    const uint32_t seq[6] = {0,1,0,2,0,1};
    for (int i = 0; i < 6; i++) geo_fc_access(&c, seq[i], 100);
    CHECK(c.misses == 4 && c.hits == 2, "lru miss=%llu hit=%llu want 4/2",
          (unsigned long long)c.misses, (unsigned long long)c.hits);
    CHECK(c.bytes_uploaded == 400, "bytes uploaded %llu",
          (unsigned long long)c.bytes_uploaded);
    CHECK(geo_fc_active_bytes(&c, 100) == 200, "active K*slot");
    /* pin rule: pinned slot never chosen as victim */
    geo_fc_init(&c, 2, 4);
    geo_fc_access(&c, 0, 100); geo_fc_pin(&c, 0, 1); /* slot0 holds blk0 */
    geo_fc_access(&c, 1, 100);                       /* slot1 holds blk1 */
    GeoFCResult r = geo_fc_access(&c, 2, 100);       /* must evict slot1 */
    CHECK(!r.refused && r.evicted == 1 && r.slot == 1, "pin victim evicted=%d slot=%u",
          r.evicted, r.slot);
    CHECK(c.block_slot[0] == 0, "pinned block stays");
    /* all pinned -> refused, fail-loud (no silent wrong slot) */
    geo_fc_pin(&c, 1, 1);
    r = geo_fc_access(&c, 3, 100);
    CHECK(r.refused, "all-pinned refused");
    /* prefetch places without a demand miss */
    geo_fc_init(&c, 4, 8);
    geo_fc_prefetch(&c, 5, 50);
    GeoFCResult h = geo_fc_access(&c, 5, 50);
    CHECK(h.hit && c.misses == 0 && c.hits == 1, "prefetch then hit");
    /* dense cyclic K<all thrash signal: 0,1,2,3,0,1,2,3 at K=2 -> 0 hits */
    geo_fc_init(&c, 2, 4);
    for (int r2 = 0; r2 < 2; r2++) for (uint32_t b = 0; b < 4; b++) geo_fc_access(&c, b, 10);
    CHECK(c.hits == 0 && c.misses == 8, "dense cyclic thrash hits=%llu",
          (unsigned long long)c.hits);
    /* reuse lane: K>=working set -> hits after first touch */
    geo_fc_init(&c, 4, 4);
    for (int r2 = 0; r2 < 3; r2++) for (uint32_t b = 0; b < 4; b++) geo_fc_access(&c, b, 10);
    CHECK(c.misses == 4 && c.hits == 8, "reuse lane miss=%llu hit=%llu",
          (unsigned long long)c.misses, (unsigned long long)c.hits);
    printf("focus_cache: LRU+pin+prefetch+thrash/reuse ... done\n");
}

int main(void)
{
    test_tent(); test_traits(); test_cache();
    if (fails) { printf("FAILED: %d checks\n", fails); return 1; }
    printf("ALL PASS: tent_view + focus_traits + focus_cache (Stage1+2)\n");
    return 0;
}

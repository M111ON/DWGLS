/* test_bub_hyper_request.c — leaf-only request reconstructs the full line.
 * Sender packages {last leaf + hyper entry} (16B); a separate "destination"
 * store receives only those bytes, hyper_jump gates it, bottom-up rebuilds
 * the whole path. Wrong-box leaf must be refused (-2).
 * BUILD: gcc -O2 -Wall -Icore tests/test_bub_hyper_request.c -o /tmp/bhr
 */
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include "bub_hyper_request.h"

int main(void) {
    const uint32_t D = 3;
    uint8_t L1[BUB_TOTAL_MAX]; memset(L1, 0, sizeof(L1));
    const uint8_t p1[] = {0, 1, 2}, p2[] = {0, 1, 3}, p3[] = {2, 0, 1};
    bub_from_path(p1, 3, L1); bub_from_path(p2, 3, L1); bub_from_path(p3, 3, L1);
    if (!bub_valid_L(L1, D)) { printf("SETUP invalid L\n"); return 1; }

    uint8_t M1[BUB_TOTAL_MAX]; bub_derive(L1, D, M1);

    /* leaf of p2={0,1,3}: depth2 index from first digits = 0*4+1 = 1,
     * last digit 3 is carried as the leaf nibble (1<<3=8) — geo_bub law */
    BubRequest req_local;
    if (bub_req_make(L1, D, 2, 1, 5u, &req_local) != 0) { printf("T0 make failed\n"); return 1; }
    printf("request: %zu bytes, gate pos=%u -> box(tower)=%u\n",
           sizeof(BubRequest), bub_req_gate(&req_local), bub_req_box(&req_local));

    /* cross-device style: only the request bytes travel */
    uint8_t wire[sizeof(BubRequest)]; memcpy(wire, &req_local, sizeof(wire));
    BubRequest req_remote; memcpy(&req_remote, wire, sizeof(req_remote));

    uint8_t L2[BUB_TOTAL_MAX]; memcpy(L2, L1, sizeof(L1)); /* destination store */
    uint8_t M2[BUB_TOTAL_MAX]; uint8_t path[BUB_MAXD + 1];
    int rc = bub_req_reconstruct(&req_remote, L2, D, M2, path);
    printf("T1 reconstruct rc=%d (0=ok)\n", rc);
    if (rc != 0) return 1;
    int same = memcmp(M1, M2, bub_off(D + 1u)) == 0; /* rows 0..D written region */
    printf("T1 full-line identical: %s (valid_M=%d, nz=%u)\n",
           same ? "YES" : "NO", bub_valid_M(M2, D), bub_nz(M2, D));
    printf("T1 path leaf->root nibbles: %u %u %u (expect 8 2 5)\n", path[0], path[1], path[2]);
    if (!same || path[0] != 8u || path[1] != 2u || path[2] != 5u) return 1;

    /* wrong box: tamper destination leaf value -> must refuse, no garbage */
    L2[bub_off(2) + 1] = 1u; /* leaf says child0, request says child3 */
    rc = bub_req_reconstruct(&req_remote, L2, D, M2, path);
    printf("T2 wrong-box rc=%d (expect -2)\n", rc);
    if (rc != -2) return 1;

    /* non-leaf cannot be packaged */
    BubRequest bad;
    rc = bub_req_make(L1, D, 1, 1, 5u, &bad); /* internal node, L=0 there */
    printf("T3 internal-node make rc=%d (expect -1)\n", rc);
    if (rc != -1) return 1;

    /* 8 views: clone the store 8x; corrupt leaf in some views */
    static uint8_t views[BUB_REQ_VIEWS][BUB_TOTAL_MAX];
    const uint8_t *vp[BUB_REQ_VIEWS];
    for (uint32_t v = 0; v < BUB_REQ_VIEWS; v++) { memcpy(views[v], L1, sizeof(L1)); vp[v] = views[v]; }
    int vok = -1;
    for (uint32_t v = 0; v < 3; v++) views[v][bub_off(2) + 1] = 1u; /* 3 views wrong */
    rc = bub_req_reconstruct_views(&req_remote, vp, D, M2, path, &vok);
    printf("T4 3-of-8 wrong: rc=%d views_ok=%d (expect 0 / 5)\n", rc, vok);
    if (rc != 0 || vok != 5 || memcmp(M1, M2, bub_off(D + 1u)) != 0) return 1;
    views[3][bub_off(2) + 1] = 1u; /* now 4 of 8 wrong */
    rc = bub_req_reconstruct_views(&req_remote, vp, D, M2, path, &vok);
    printf("T5 4-of-8 wrong: rc=%d views_ok=%d (expect -3 / 4)\n", rc, vok);
    if (rc != -3 || vok != 4) return 1;

    /* quorum is a RULE: 4 correct views pass at quorum=4, rejected at 9 */
    rc = bub_req_reconstruct_views_q(&req_remote, vp, D, M2, path, &vok, 4u);
    printf("T6 quorum=4 with 4 correct: rc=%d views_ok=%d (expect 0 / 4)\n", rc, vok);
    if (rc != 0 || vok != 4) return 1;
    rc = bub_req_reconstruct_views_q(&req_remote, vp, D, M2, path, &vok, 9u);
    printf("T7 quorum=9 (invalid): rc=%d (expect -1)\n", rc);
    if (rc != -1) return 1;

    printf("ALL PASS\n");
    return 0;
}

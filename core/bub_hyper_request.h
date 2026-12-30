/* bub_hyper_request.h — request package: few codes carry the whole line.
 *
 * PRINCIPLE (owner 2026-12-31): a request arrives as a few codes — the LAST
 * leaf (its address + value) and a hyper_jump entry position. The
 * destination holds bottom-up (geo_bub.h): leaf rows only, M derived upward,
 * never stored. hyper_jump grabs the request at its entry gate, mirrors it
 * to the destination tower gate, and bottom-up translates the whole weight
 * line immediately — because a child always knows its parent
 * (parent = idx>>2, child# = idx&3, pure arithmetic, no stored pointer).
 * Same request struct crosses any device boundary: the destination reads
 * the codes and knows which box to open.
 *
 * The leaf VALUE is unique per node (one-hot nibble, geo_bub law), so
 * reconstruct re-derives M at the destination store and checks the leaf
 * nibble matches before accepting the box (-2 = wrong store/box).
 *
 * BUILD: header-only, depends on geo_bub.h + geo_hyper_jump.h (both stdint).
 */
#ifndef BUB_HYPER_REQUEST_H
#define BUB_HYPER_REQUEST_H

#include <stdint.h>
#include <string.h>
#include "geo_bub.h"
#include "geo_hyper_jump.h"

typedef struct {
    uint32_t leaf_d;      /* depth of the last (leaf) node              */
    uint32_t leaf_i;      /* index of the leaf within its row           */
    uint32_t entry_pos;   /* hyper_jump entry position (0..143 field)   */
    uint8_t  leaf_nibble; /* the leaf's own value (one-hot) — the seed  */
} BubRequest;             /* 16 bytes: everything the line hangs on     */

/* sender side: package a request from a leaf of store L (depths 0..D).
 * 0=ok, -1=not a leaf (empty / not one-hot / out of range) */
static inline int bub_req_make(const uint8_t *L, uint32_t D, uint32_t d,
                               uint32_t i, uint32_t entry_pos, BubRequest *req) {
    if (!L || !req || d > D || i >= bub_cells(d)) return -1;
    uint8_t nib = L[bub_off(d) + i];
    if (nib == 0u || bub_hot_index(nib) == 0xFFu) return -1;
    req->leaf_d = d;
    req->leaf_i = i;
    req->entry_pos = entry_pos;
    req->leaf_nibble = nib;
    return 0;
}

/* hyper_jump grabs the request: entry gate -> destination tower gate
 * (next tower + mirrored local, the hj3 entry/exit rule). */
static inline uint32_t bub_req_gate(const BubRequest *req) {
    return hj3_jump(req->entry_pos);
}

/* which box at the destination the gate lands on */
static inline uint32_t bub_req_box(const BubRequest *req) {
    return hj3_tower(bub_req_gate(req));
}

/* destination side: bottom-up reconstruct the whole line from the local
 * leaf store, then walk leaf -> root (child knows parent: idx>>2) filling
 * path_out[0..leaf_d] with the M nibbles bottom-to-top.
 * 0=ok, -1=bad request, -2=leaf mismatch (wrong box/store — refuse) */
static inline int bub_req_reconstruct(const BubRequest *req, const uint8_t *L_dest,
                                      uint32_t D, uint8_t *M_out, uint8_t *path_out) {
    if (!req || !L_dest || !M_out || !path_out) return -1;
    if (req->leaf_d > D || req->leaf_i >= bub_cells(req->leaf_d)) return -1;
    if (req->leaf_nibble == 0u || bub_hot_index(req->leaf_nibble) == 0xFFu) return -1;
    (void)bub_req_gate(req); /* grabbed at the gate before the box opens */
    bub_derive(L_dest, D, M_out);
    if (M_out[bub_off(req->leaf_d) + req->leaf_i] != req->leaf_nibble) return -2;
    uint32_t idx = req->leaf_i;
    for (uint32_t lvl = req->leaf_d + 1u; lvl-- > 0u; ) {
        path_out[req->leaf_d - lvl] = M_out[bub_off(lvl) + idx];
        idx >>= 2u; /* parent */
    }
    return 0;
}

#endif /* BUB_HYPER_REQUEST_H */

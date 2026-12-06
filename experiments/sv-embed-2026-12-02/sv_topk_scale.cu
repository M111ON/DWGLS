// sv_topk_scale.cu — GPU brute-force top-k latency vs N (Saturn resident fp16 store).
//
// Fills N synthetic unit vectors DIRECTLY in VRAM (sv_fill_synth — no log, no embedder)
// and times sv_topk. This isolates the scan cost from embedding, answering "how does
// top-k scale" without embedding N documents. Same store/path as sv_text_test.cu.
//
// Build: build_scale.bat   (nvcc, sm_61)   Run: out\sv_topk_scale.exe [dev]
#include <cstdio>
#include <cmath>
#include <algorithm>
#include <chrono>
#include "saturn_topk.cuh"

static double ms(std::chrono::steady_clock::time_point a) {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - a).count();
}

int main(int argc, char **argv) {
    int dev = argc > 1 ? atoi(argv[1]) : 1;
    SaAssist A; SaVec V;
    if (sa_init(&A, dev, 0, (size_t)1 << 20, 0) != SA_OK) { printf("sa_init failed (dev %d)\n", dev); return 1; }
    if (sv_init(&V, &A, 768) != SA_OK) { printf("sv_init failed\n"); sa_free(&A); return 1; }
    printf("dev=%d slots=%u slot_sz=%zu vpc=%u cap=%u vbytes=%zu\n",
           dev, A.n_slots, A.slot_sz, V.vpc, V.cap, V.vbytes);

    float q[768];
    for (int i = 0; i < 768; i++) q[i] = sinf((float)i * 0.1234f) + 0.0007f * (float)(i % 37);

    uint32_t Ns[] = {1000u, 10000u, 100000u, 250000u, 500000u, 1000000u, 1500000u, 2000000u, 3000000u};
    const int R = 11;
    printf("        N   fill_ms   topk_ms(median)   hits  top1\n");
    for (unsigned t = 0; t < sizeof(Ns) / sizeof(Ns[0]); t++) {
        uint32_t N = Ns[t];
        if (N > V.cap) { printf("  %8u   (skip: > cap)\n", N); continue; }
        auto f0 = std::chrono::steady_clock::now();
        if (sv_fill_synth(&V, 0x51EDULL, N) != SA_OK) { printf("  %8u   fill failed\n", N); break; }
        double fill = ms(f0);
        double best[R]; int hits = 0; uint64_t k1 = 0;
        for (int r = 0; r < R; r++) {
            uint64_t ks[3]; float sc[3];
            auto t0 = std::chrono::steady_clock::now();
            int h = sv_topk(&V, q, 3, ks, sc);
            best[r] = ms(t0);
            if (h > 0) { hits = h; k1 = ks[0]; }
        }
        std::sort(best, best + R);
        printf("  %8u  %8.1f   %12.3f   %d   %llu\n", N, fill, best[R / 2], hits, (unsigned long long)k1);
    }
    sv_free(&V); sa_free(&A);
    return 0;
}
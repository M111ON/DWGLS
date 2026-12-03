// sv_text_test.cu — end to end: text -> nomic (Vulkan dll) -> log + VRAM store (CUDA) -> text query -> top-k
// usage: sv_text_test.exe [store_dev=1]
#include <chrono>
#include "sv_text.h"

#define DIM 768
#define LOG "sv_text_test.svl"   // relative to cwd (out\)
static double ms_since(std::chrono::steady_clock::time_point a) {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - a).count();
}
struct Doc { uint64_t key; const char *text; };
struct Qry { const char *text; uint64_t want; };

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IONBF, 0);   // ผ่านท่อแล้วต้องได้บรรทัดสด (sv_text_job.py อ่านต่อ)
    int dev = argc > 1 ? atoi(argv[1]) : 1;
    static const Doc docs[] = {
        {1, "GPU brute force vector search is memory bound, so top-k needs no ANN index"},
        {2, "สูตรต้มยำกุ้งน้ำข้น ใส่ข่า ตะไคร้ ใบมะกรูด"},
        {3, "An append-only log on SSD is the source of truth for crash recovery"},
        {4, "ราคาทองคำวันนี้ปรับตัวสูงขึ้น"},
        {5, "Pascal GPUs have no peer-to-peer access over PCIe x1"},
        {6, "Thai green curry with coconut milk and sweet basil"},
    };
    static const Qry qs[] = {
        {"vector search on GPU", 1}, {"ต้มยำกุ้ง", 2}, {"crash recovery log", 3}, {"ราคาทอง", 4}, {"P2P between graphics cards", 5},
    };
    int bad = 0;
    remove(LOG);
    SaAssist A; SaVec V; SvText T;
    if (sa_init(&A, dev, 0, (size_t)1 << 20, 0) != SA_OK) { printf("sa_init failed (dev %d)\n", dev); return 1; }
    if (sv_init(&V, &A, DIM) != SA_OK) { printf("sv_init failed\n"); return 1; }
    if (sv_open_log(&V, LOG) != 0) { printf("sv_open_log failed\n"); return 1; }
    auto t0 = std::chrono::steady_clock::now();
    if (svt_open(&T, DIM) != SA_OK) { printf("svt_open failed (dll / dim / init)\n"); return 1; }
    printf("embed init (load+warm): %.0f ms\n", ms_since(t0));

    for (const Doc &d : docs) if (svt_add(&T, &V, d.key, d.text) != SA_OK) { printf("add %llu failed\n", (unsigned long long)d.key); bad++; }
    sv_flush(&V);
    printf("store n=%u\n", V.n);

    for (const Qry &q : qs) {
        uint64_t keys[3]; float sc[3];
        auto t1 = std::chrono::steady_clock::now();
        float qv[SV_DIM_MAX];
        if (T.query(q.text, qv)) { printf("embed failed\n"); bad++; continue; }
        double ms_e = ms_since(t1); auto t2 = std::chrono::steady_clock::now();
        int h = sv_topk(&V, qv, 3, keys, sc);
        double ms = ms_e + ms_since(t2); printf("   split: embed %.1f ms, topk %.1f ms\n", ms_e, ms_since(t2));
        bool ok = h > 0 && keys[0] == q.want; bad += !ok;
        printf("%s  q=\"%s\"  top1=%llu (%.4f) top2=%llu (%.4f)  %.1f ms\n", ok ? "OK  " : "MISS", q.text,
               h > 0 ? (unsigned long long)keys[0] : 0ULL, h > 0 ? sc[0] : 0.f,
               h > 1 ? (unsigned long long)keys[1] : 0ULL, h > 1 ? sc[1] : 0.f, ms);
    }
    {   // exact text must score ~1 (fp16 store) and rank first
        uint64_t keys[1]; float sc[1];
        int h = svt_query(&T, &V, docs[1].text, 1, keys, sc);
        bool ok = h == 1 && keys[0] == 2 && sc[0] > 0.99f; bad += !ok;
        printf("%s  exact-doc query: key=%llu score=%.5f\n", ok ? "OK  " : "FAIL", (unsigned long long)keys[0], sc[0]);
    }
    svt_close(&T); sv_free(&V); sa_free(&A);
    printf(bad ? "RESULT: %d problem(s)\n" : "RESULT: all pass\n", bad);
    return bad ? 2 : 0;
}

// gpu_p2p_bench.cu - what does it cost to land bytes in the spare card's VRAM, by route?
// routes: host pageable -> dst, host pinned -> dst, src VRAM -> dst VRAM (cudaMemcpyPeer), dst -> src
// usage: gpu_p2p_bench.exe [src=0] [dst=1]
#include <cstdio>
#include <cstdlib>
#include <vector>
#include <algorithm>
#include <chrono>
#include <cuda_runtime.h>

static double now_ms() {
    using namespace std::chrono;
    return duration<double, std::milli>(steady_clock::now().time_since_epoch()).count();
}
static double med(std::vector<double> v) { std::sort(v.begin(), v.end()); return v[v.size() / 2]; }
#define OK(x) do { cudaError_t e_ = (x); if (e_) { printf("CUDA error %s at line %d: %s\n", #x, __LINE__, cudaGetErrorString(e_)); return 1; } } while (0)

int main(int argc, char **argv) {
    int src = argc > 1 ? atoi(argv[1]) : 0, dst = argc > 2 ? atoi(argv[2]) : 1;
    int n = 0; cudaGetDeviceCount(&n);
    if (src >= n || dst >= n || src == dst) { printf("bad devices\n"); return 1; }
    int a = 0, b = 0;
    cudaDeviceCanAccessPeer(&a, src, dst); cudaDeviceCanAccessPeer(&b, dst, src);
    printf("canAccessPeer %d->%d: %d | %d->%d: %d\n", src, dst, a, dst, src, b);
    int perf = 0; cudaDeviceGetP2PAttribute(&perf, cudaDevP2PAttrPerformanceRank, src, dst);
    printf("p2p performance rank (src,dst): %d\n", perf);

    size_t sizes[] = {(size_t)1 << 20, (size_t)16 << 20, (size_t)128 << 20};
    printf("%9s | %18s | %18s | %18s | %18s\n", "size", "host pageable->dst", "host pinned->dst", "src->dst (Peer)", "dst->src (Peer)");
    for (size_t S : sizes) {
        void *ds, *dd; uint8_t *pg = (uint8_t *)malloc(S), *pin = NULL;
        for (size_t i = 0; i < S; i += 4096) pg[i] = (uint8_t)i;
        OK(cudaHostAlloc((void **)&pin, S, cudaHostAllocDefault)); memcpy(pin, pg, S);
        OK(cudaSetDevice(src)); OK(cudaMalloc(&ds, S));
        OK(cudaSetDevice(dst)); OK(cudaMalloc(&dd, S));
        cudaSetDevice(dst); cudaMemcpy(dd, pin, S, cudaMemcpyHostToDevice);        // warmup
        cudaMemcpyPeer(dd, dst, ds, src, S); cudaDeviceSynchronize();
        std::vector<double> t1, t2, t3, t4;
        for (int i = 0; i < 5; i++) {
            cudaSetDevice(dst);
            double t0 = now_ms(); cudaMemcpy(dd, pg, S, cudaMemcpyHostToDevice); cudaDeviceSynchronize(); t1.push_back(now_ms() - t0);
            t0 = now_ms(); cudaMemcpy(dd, pin, S, cudaMemcpyHostToDevice); cudaDeviceSynchronize(); t2.push_back(now_ms() - t0);
            t0 = now_ms(); cudaMemcpyPeer(dd, dst, ds, src, S); cudaSetDevice(src); cudaDeviceSynchronize(); cudaSetDevice(dst); cudaDeviceSynchronize(); t3.push_back(now_ms() - t0);
            t0 = now_ms(); cudaMemcpyPeer(ds, src, dd, dst, S); cudaSetDevice(src); cudaDeviceSynchronize(); cudaSetDevice(dst); cudaDeviceSynchronize(); t4.push_back(now_ms() - t0);
        }
        double m[4] = {med(t1), med(t2), med(t3), med(t4)};
        double mb = S / 1048576.0;
        printf("%6.0f MB |", mb);
        for (int k = 0; k < 4; k++) printf(" %7.1f ms %5.0f MB/s |", m[k], mb / (m[k] / 1000));
        printf("\n");
        cudaSetDevice(src); cudaFree(ds); cudaSetDevice(dst); cudaFree(dd); cudaFreeHost(pin); free(pg);
    }
    return 0;
}

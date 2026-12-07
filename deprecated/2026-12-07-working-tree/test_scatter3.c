#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "geo_shell_field.h"
int main() {
    ShellFieldConfig cfg;
    memset(&cfg, 0, sizeof(cfg));
    cfg.N = 21;
    cfg.D = 960;
    cfg.n_zones = 1;
    cfg.zones[0].n_shells = 12;
    cfg.zones[0].dims_per = 80;
    cfg.gear_fn = shell_gear_37;
    ShellField sf;
    shell_field_init(&sf, &cfg);
    printf("verified=%d total_dims=%u n_shells=%u\n", sf.verified, sf.total_dims, sf.n_shells);
    printf("scatter(160) = %u\n", tess_shell_scatter(&sf, 160));
    printf("shells[0].base=%u cap=%u g=%u first_dim=%u\n", sf.shells[0].base, sf.shells[0].cap, sf.shells[0].g, sf.shells[0].first_dim);
    printf("shells[2].base=%u cap=%u g=%u first_dim=%u\n", sf.shells[2].base, sf.shells[2].cap, sf.shells[2].g, sf.shells[2].first_dim);
    return 0;
}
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
    printf("scatter(9545) = %u\n", tess_shell_scatter(&sf, 9545));
    return 0;
}
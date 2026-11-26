/* Thin C wrapper over CFE's BMI, so Rust can drive the real C model the way bmi-driver does
 * (initialize from a .ini, set_value for parameters and inputs, update, get_value). */
#include <stdlib.h>
#include "bmi.h"
#include "bmi_cfe.h"
#include <stdarg.h>
#include <string.h>

/* CFE sources are compiled with -Dprintf=cref_printf: count, don't print. */
static long gw_warnings = 0, other_prints = 0;
int cref_printf(const char *fmt, ...) {
    if (strstr(fmt, "Groundwater flux larger than storage")) gw_warnings++;
    else other_prints++;
    return 0;
}
long cref_gw_warnings(void) { return gw_warnings; }
long cref_other_prints(void) { return other_prints; }

void *cref_new(const char *ini) {
    Bmi *m = (Bmi *)calloc(1, sizeof(Bmi));
    if (!m) return NULL;
    register_bmi_cfe(m);
    if (m->initialize(m, ini) != BMI_SUCCESS) {
        free(m);
        return NULL;
    }
    return m;
}

int cref_set(void *p, const char *name, double v) {
    Bmi *m = (Bmi *)p;
    return m->set_value(m, name, &v);
}

int cref_update(void *p) {
    Bmi *m = (Bmi *)p;
    return m->update(m);
}

int cref_get(void *p, const char *name, double *out) {
    Bmi *m = (Bmi *)p;
    return m->get_value(m, name, out);
}

void cref_free(void *p) {
    Bmi *m = (Bmi *)p;
    if (!m) return;
    m->finalize(m);
    free(m);
}

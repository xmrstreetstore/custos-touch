// Force-included into quirc's sources: allocate from the MicroPython GC heap
// (the C heap is tiny on rp2). Buffers stay alive because the Decoder object
// holds the quirc struct, which the GC scans for pointers to the rest.
#include <stddef.h>
#include <stdlib.h>  // declare the real ones first so the macros below only affect quirc
#include <string.h>
void *qd_malloc(size_t n);
void *qd_calloc(size_t n, size_t m);
void qd_free(void *p);
#define malloc(n) qd_malloc(n)
#define calloc(n, m) qd_calloc((n), (m))
#define free(p) qd_free(p)

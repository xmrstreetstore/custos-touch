/* rp2350-signer: per-frame bump allocator for ZBar. Every allocation of one decode comes from
   one block reserved at start-up and is dropped at once by zb_arena_reset(), so ZBar can't
   fragment the MicroPython heap. If a frame needs more than the block, the rest comes from
   zb_fallback_alloc() (the GC heap on the board). */
#ifndef ZBAR_ARENA_H
#define ZBAR_ARENA_H
#include <stddef.h>

void zb_arena_init(void *buf, size_t size);
void zb_arena_reset(void);
size_t zb_arena_peak(void);       /* highest use of the block since init */
size_t zb_arena_fallback(void);   /* bytes that went to the fallback since init */

void *zb_malloc(size_t n);
void *zb_calloc(size_t n, size_t m);
void *zb_realloc(void *p, size_t n);
void zb_free(void *p);

/* provided by the user of the arena */
void *zb_fallback_alloc(size_t n);
void zb_fallback_free(void *p);
#endif

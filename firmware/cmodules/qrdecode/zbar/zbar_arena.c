/* rp2350-signer: see zbar_arena.h. A small first-fit heap inside the arena block: ZBar frees and
   reallocates a lot within one frame (growing lists), so freed blocks are reused and merged
   with free neighbours. The whole heap is dropped by zb_arena_reset() after each frame. */
#include <stdint.h>
#include <string.h>
#include "zbar_arena.h"

typedef struct {
    size_t size;    /* payload bytes (multiple of 8) */
    size_t used;    /* 1 = allocated, 0 = free */
} blk_t;            /* 8 bytes on the RP2350, 16 on a 64-bit host */

#define HDR sizeof(blk_t)
#define ALIGN(n) (((n) + 7) & ~(size_t)7)

static uint8_t *base;
static size_t cap, top, peak, fallback_bytes;

void zb_arena_init(void *buf, size_t size) {
    base = (uint8_t *)buf;
    cap = size & ~(size_t)7;
    top = peak = fallback_bytes = 0;
}

void zb_arena_reset(void) {
    top = 0;
}

size_t zb_arena_peak(void) { return peak; }
size_t zb_arena_fallback(void) { return fallback_bytes; }

static int in_arena(const void *p) {
    return base && (const uint8_t *)p >= base && (const uint8_t *)p < base + cap;
}

static blk_t *next_blk(blk_t *b) {
    return (blk_t *)((uint8_t *)b + HDR + b->size);
}

static void *arena_alloc(size_t n) {
    blk_t *b = (blk_t *)base, *end = (blk_t *)(base + top);
    n = ALIGN(n ? n : 1);
    for (; b < end; b = next_blk(b)) {
        if (!b->used && b->size >= n) {
            if (b->size >= n + HDR + 16) {      /* split */
                blk_t *rest = (blk_t *)((uint8_t *)b + HDR + n);
                rest->size = b->size - n - HDR;
                rest->used = 0;
                b->size = n;
            }
            b->used = 1;
            return b + 1;
        }
    }
    if (top + HDR + n > cap) {
        return NULL;
    }
    b = (blk_t *)(base + top);
    b->size = n;
    b->used = 1;
    top += HDR + n;
    if (top > peak) {
        peak = top;
    }
    return b + 1;
}

static void arena_free(void *p) {
    blk_t *b = (blk_t *)p - 1, *end = (blk_t *)(base + top), *n;
    b->used = 0;
    for (n = next_blk(b); n < end && !n->used; n = next_blk(b)) {   /* merge free successors */
        b->size += HDR + n->size;
    }
    if (next_blk(b) >= end) {               /* last block: give it back to the bump area */
        top = (size_t)((uint8_t *)b - base);
    }
}

void *zb_malloc(size_t n) {
    void *p = base ? arena_alloc(n) : NULL;
    if (p == NULL) {
        size_t *h = (size_t *)zb_fallback_alloc(n + 8);
        if (h == NULL) {
            return NULL;
        }
        fallback_bytes += n + 8;
        h[0] = n;
        p = (uint8_t *)h + 8;
    }
    return p;
}

void *zb_calloc(size_t n, size_t m) {
    void *p = zb_malloc(n * m);
    if (p) {
        memset(p, 0, n * m);
    }
    return p;
}

void zb_free(void *p) {
    if (p == NULL) {
        return;
    }
    if (in_arena(p)) {
        arena_free(p);
    } else {
        zb_fallback_free((uint8_t *)p - 8);
    }
}

void *zb_realloc(void *p, size_t n) {
    size_t old;
    void *q;
    if (p == NULL) {
        return zb_malloc(n);
    }
    if (in_arena(p)) {
        blk_t *b = (blk_t *)p - 1, *end = (blk_t *)(base + top), *nx;
        size_t want = ALIGN(n ? n : 1);
        old = b->size;
        if (want <= b->size) {
            return p;
        }
        for (nx = next_blk(b); nx < end && !nx->used; nx = next_blk(b)) {   /* absorb free successors */
            b->size += HDR + nx->size;
        }
        if (want <= b->size) {
            return p;
        }
        if (next_blk(b) >= end && (size_t)((uint8_t *)p - base) + want <= cap) {   /* last block: grow */
            b->size = want;
            top = (size_t)((uint8_t *)p - base) + want;
            if (top > peak) {
                peak = top;
            }
            return p;
        }
    } else {
        old = *(size_t *)((uint8_t *)p - 8);
    }
    q = zb_malloc(n);
    if (q) {
        memcpy(q, p, old < n ? old : n);
        zb_free(p);
    }
    return q;
}

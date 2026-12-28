// Small byte-crunching helpers that are too slow in (viper) Python.
#include "py/obj.h"
#include "py/runtime.h"
#include <string.h>
#include <stdlib.h>

// gray565(src, src_offset, dst, n): convert n greyscale bytes from src[src_offset:]
// into big-endian RGB565 in dst (2*n bytes), ready to send to the display.
static mp_obj_t gfx_gray565(size_t n_args, const mp_obj_t *args) {
    mp_buffer_info_t src, dst;
    mp_get_buffer_raise(args[0], &src, MP_BUFFER_READ);
    mp_int_t off = mp_obj_get_int(args[1]);
    mp_get_buffer_raise(args[2], &dst, MP_BUFFER_WRITE);
    mp_int_t n = mp_obj_get_int(args[3]);
    if (off < 0 || n < 0 || (size_t)(off + n) > src.len || (size_t)(2 * n) > dst.len) {
        mp_raise_ValueError(MP_ERROR_TEXT("out of range"));
    }
    const uint8_t *s = (const uint8_t *)src.buf + off;
    uint8_t *d = dst.buf;
    for (mp_int_t i = 0; i < n; i++) {
        uint8_t g = s[i];
        uint16_t c = ((g & 0xF8) << 8) | ((g & 0xFC) << 3) | (g >> 3);
        d[2 * i] = c >> 8;
        d[2 * i + 1] = c & 0xFF;
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(gfx_gray565_obj, 4, 4, gfx_gray565);

// xor_into(target, source): target[i] ^= source[i] in place (same length).
// Replaces foundation-ur-py's per-byte Python loop used by the fountain decoder.
static mp_obj_t gfx_xor_into(mp_obj_t target_in, mp_obj_t source_in) {
    mp_buffer_info_t t, s;
    mp_get_buffer_raise(target_in, &t, MP_BUFFER_WRITE);
    mp_get_buffer_raise(source_in, &s, MP_BUFFER_READ);
    if (t.len != s.len) {
        mp_raise_ValueError(MP_ERROR_TEXT("length mismatch"));
    }
    uint8_t *d = t.buf;
    const uint8_t *src = s.buf;
    for (size_t i = 0; i < t.len; i++) {
        d[i] ^= src[i];
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_2(gfx_xor_into_obj, gfx_xor_into);


// ---- 8-bit palette canvas helpers (SeedSigner UI port) ----------------------
// Images are row-major uint8 palette indexes. Glyphs are 4-bit alpha, two pixels
// per byte (high nibble first), rows padded to whole bytes.

static inline void get_rw(mp_obj_t o, mp_buffer_info_t *b) { mp_get_buffer_raise(o, b, MP_BUFFER_WRITE); }
static inline void get_ro(mp_obj_t o, mp_buffer_info_t *b) { mp_get_buffer_raise(o, b, MP_BUFFER_READ); }

// glyph(dst, dw, dh, x, y, src, src_off, gw, gh, ramp16): blend a 4-bit glyph
// into dst; ramp16[a] is the palette index for alpha level a (a=0 leaves dst).
static mp_obj_t gfx_glyph(size_t n_args, const mp_obj_t *args) {
    mp_buffer_info_t dst, src, ramp;
    get_rw(args[0], &dst);
    mp_int_t dw = mp_obj_get_int(args[1]), dh = mp_obj_get_int(args[2]);
    mp_int_t x0 = mp_obj_get_int(args[3]), y0 = mp_obj_get_int(args[4]);
    get_ro(args[5], &src);
    mp_int_t off = mp_obj_get_int(args[6]);
    mp_int_t gw = mp_obj_get_int(args[7]), gh = mp_obj_get_int(args[8]);
    get_ro(args[9], &ramp);
    mp_int_t cw = n_args > 10 ? mp_obj_get_int(args[10]) : dw;  // clip width (dw = row stride)
    if (ramp.len < 16 || cw > dw || (dh > 0 && (dh - 1) * dw + cw > (mp_int_t)dst.len)) {
        mp_raise_ValueError(MP_ERROR_TEXT("bad args"));
    }
    mp_int_t stride = (gw + 1) >> 1;
    if (off < 0 || off + stride * gh > (mp_int_t)src.len) {
        mp_raise_ValueError(MP_ERROR_TEXT("glyph out of range"));
    }
    const uint8_t *s = (const uint8_t *)src.buf + off;
    const uint8_t *r = ramp.buf;
    uint8_t *d = dst.buf;
    for (mp_int_t gy = 0; gy < gh; gy++) {
        mp_int_t y = y0 + gy;
        if (y < 0 || y >= dh) continue;
        const uint8_t *row = s + gy * stride;
        uint8_t *drow = d + y * dw;
        for (mp_int_t gx = 0; gx < gw; gx++) {
            mp_int_t x = x0 + gx;
            if (x < 0 || x >= cw) continue;
            uint8_t a = row[gx >> 1];
            a = (gx & 1) ? (a & 0x0F) : (a >> 4);
            if (a) drow[x] = r[a];
        }
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(gfx_glyph_obj, 10, 11, gfx_glyph);

// pal565(src, src_off, dst, n, pal): palette indexes -> big-endian RGB565.
// pal is 512 bytes (256 big-endian RGB565 entries).
static mp_obj_t gfx_pal565(size_t n_args, const mp_obj_t *args) {
    mp_buffer_info_t src, dst, pal;
    get_ro(args[0], &src);
    mp_int_t off = mp_obj_get_int(args[1]);
    get_rw(args[2], &dst);
    mp_int_t n = mp_obj_get_int(args[3]);
    get_ro(args[4], &pal);
    if (off < 0 || n < 0 || (size_t)(off + n) > src.len || (size_t)(2 * n) > dst.len || pal.len < 512) {
        mp_raise_ValueError(MP_ERROR_TEXT("out of range"));
    }
    const uint8_t *s = (const uint8_t *)src.buf + off;
    const uint16_t *p = pal.buf;
    uint16_t *d = dst.buf;  // dst is word aligned (bytearray)
    for (mp_int_t i = 0; i < n; i++) d[i] = p[s[i]];
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(gfx_pal565_obj, 5, 5, gfx_pal565);

// rect565(src, sw, x, y, w, h, dst, pal): convert a w x h window of an sw-wide
// palette image to RGB565 (row by row into dst, which must hold w*h*2 bytes).
static mp_obj_t gfx_rect565(size_t n_args, const mp_obj_t *args) {
    mp_buffer_info_t src, dst, pal;
    get_ro(args[0], &src);
    mp_int_t sw = mp_obj_get_int(args[1]);
    mp_int_t x = mp_obj_get_int(args[2]), y = mp_obj_get_int(args[3]);
    mp_int_t w = mp_obj_get_int(args[4]), h = mp_obj_get_int(args[5]);
    get_rw(args[6], &dst);
    get_ro(args[7], &pal);
    if (x < 0 || y < 0 || w <= 0 || h <= 0 || x + w > sw || (y + h) * sw > (mp_int_t)src.len
        || (size_t)(w * h * 2) > dst.len || pal.len < 512) {
        mp_raise_ValueError(MP_ERROR_TEXT("out of range"));
    }
    const uint8_t *s = src.buf;
    const uint16_t *p = pal.buf;
    uint16_t *d = dst.buf;
    for (mp_int_t j = 0; j < h; j++) {
        const uint8_t *row = s + (y + j) * sw + x;
        for (mp_int_t i = 0; i < w; i++) *d++ = p[row[i]];
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(gfx_rect565_obj, 8, 8, gfx_rect565);

// paste(dst, dw, dh, x, y, src, sw, sh, key): copy src onto dst at (x, y),
// clipped; pixels equal to key (0..255) are skipped, key < 0 copies all.
static mp_obj_t gfx_paste(size_t n_args, const mp_obj_t *args) {
    mp_buffer_info_t dst, src;
    get_rw(args[0], &dst);
    mp_int_t dw = mp_obj_get_int(args[1]), dh = mp_obj_get_int(args[2]);
    mp_int_t x0 = mp_obj_get_int(args[3]), y0 = mp_obj_get_int(args[4]);
    get_ro(args[5], &src);
    mp_int_t sw = mp_obj_get_int(args[6]), sh = mp_obj_get_int(args[7]);
    mp_int_t key = mp_obj_get_int(args[8]);
    mp_int_t cw = n_args > 9 ? mp_obj_get_int(args[9]) : dw;  // clip width (dw = row stride)
    if (cw > dw || (dh > 0 && (dh - 1) * dw + cw > (mp_int_t)dst.len) || sw * sh > (mp_int_t)src.len) {
        mp_raise_ValueError(MP_ERROR_TEXT("bad size"));
    }
    const uint8_t *s = src.buf;
    uint8_t *d = dst.buf;
    mp_int_t xa = x0 < 0 ? -x0 : 0, xb = (x0 + sw > cw) ? cw - x0 : sw;
    if (xb <= xa) return mp_const_none;
    for (mp_int_t j = 0; j < sh; j++) {
        mp_int_t y = y0 + j;
        if (y < 0 || y >= dh) continue;
        const uint8_t *sr = s + j * sw;
        uint8_t *dr = d + y * dw + x0;
        if (key < 0) {
            memcpy(dr + xa, sr + xa, xb - xa);
        } else {
            for (mp_int_t i = xa; i < xb; i++) if (sr[i] != key) dr[i] = sr[i];
        }
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(gfx_paste_obj, 9, 10, gfx_paste);

// scale(dst, dw, dh, src, sw, sh): nearest-neighbour resize (PIL NEAREST rule).
static mp_obj_t gfx_scale(size_t n_args, const mp_obj_t *args) {
    mp_buffer_info_t dst, src;
    get_rw(args[0], &dst);
    mp_int_t dw = mp_obj_get_int(args[1]), dh = mp_obj_get_int(args[2]);
    get_ro(args[3], &src);
    mp_int_t sw = mp_obj_get_int(args[4]), sh = mp_obj_get_int(args[5]);
    if (dw <= 0 || dh <= 0 || dw * dh > (mp_int_t)dst.len || sw * sh > (mp_int_t)src.len) {
        mp_raise_ValueError(MP_ERROR_TEXT("bad size"));
    }
    const uint8_t *s = src.buf;
    uint8_t *d = dst.buf;
    for (mp_int_t j = 0; j < dh; j++) {
        const uint8_t *sr = s + ((2 * j + 1) * sh / (2 * dh)) * sw;
        for (mp_int_t i = 0; i < dw; i++) *d++ = sr[(2 * i + 1) * sw / (2 * dw)];
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(gfx_scale_obj, 6, 6, gfx_scale);

// fill(dst, dw, dh, x, y, w, h, idx): clipped solid rectangle.
static mp_obj_t gfx_fill(size_t n_args, const mp_obj_t *args) {
    mp_buffer_info_t dst;
    get_rw(args[0], &dst);
    mp_int_t dw = mp_obj_get_int(args[1]), dh = mp_obj_get_int(args[2]);
    mp_int_t x = mp_obj_get_int(args[3]), y = mp_obj_get_int(args[4]);
    mp_int_t w = mp_obj_get_int(args[5]), h = mp_obj_get_int(args[6]);
    uint8_t v = mp_obj_get_int(args[7]);
    mp_int_t cw = n_args > 8 ? mp_obj_get_int(args[8]) : dw;  // clip width (dw = row stride)
    if (cw > dw || (dh > 0 && (dh - 1) * dw + cw > (mp_int_t)dst.len)) mp_raise_ValueError(MP_ERROR_TEXT("bad size"));
    if (x < 0) { w += x; x = 0; }
    if (y < 0) { h += y; y = 0; }
    if (x + w > cw) w = cw - x;
    if (y + h > dh) h = dh - y;
    if (w <= 0 || h <= 0) return mp_const_none;
    uint8_t *d = dst.buf;
    for (mp_int_t j = 0; j < h; j++) memset(d + (y + j) * dw + x, v, w);
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(gfx_fill_obj, 8, 9, gfx_fill);

// spans(dst, dw, dh, x0, y0, tab, off, r0, r1, xa, xb, v, cw): fill rows r0..r1 of a span table
// (tab[off + 2r], tab[off + 2r + 1] = first/last x of row r relative to x0, 255 = empty row), each
// span clipped to xa..xb (relative). Draws the quarter-ellipse corners of rounded rectangles
// (PIL/ImageDraw.py: _corner_fill with the pre-computed Pillow ellipse table _ellipse.SPANS).
static mp_obj_t gfx_spans(size_t n_args, const mp_obj_t *args) {
    mp_buffer_info_t dst, tab;
    get_rw(args[0], &dst);
    mp_int_t dw = mp_obj_get_int(args[1]), dh = mp_obj_get_int(args[2]);
    mp_int_t x0 = mp_obj_get_int(args[3]), y0 = mp_obj_get_int(args[4]);
    get_ro(args[5], &tab);
    mp_int_t off = mp_obj_get_int(args[6]);
    mp_int_t r0 = mp_obj_get_int(args[7]), r1 = mp_obj_get_int(args[8]);
    mp_int_t xa = mp_obj_get_int(args[9]), xb = mp_obj_get_int(args[10]);
    uint8_t v = mp_obj_get_int(args[11]);
    mp_int_t cw = mp_obj_get_int(args[12]);
    if (cw > dw || (dh > 0 && (dh - 1) * dw + cw > (mp_int_t)dst.len) || off < 0 || r0 < 0
        || off + 2 * (r1 + 1) > (mp_int_t)tab.len) {
        mp_raise_ValueError(MP_ERROR_TEXT("bad args"));
    }
    const uint8_t *t = (const uint8_t *)tab.buf + off;
    uint8_t *d = dst.buf;
    for (mp_int_t r = r0; r <= r1; r++) {
        mp_int_t a = t[2 * r], b = t[2 * r + 1];
        if (a == 255) continue;
        if (a < xa) a = xa;
        if (b > xb) b = xb;
        mp_int_t y = y0 + r, xs = x0 + a, xe = x0 + b;
        if (y < 0 || y >= dh) continue;
        if (xs < 0) xs = 0;
        if (xe >= cw) xe = cw - 1;
        if (xe >= xs) memset(d + y * dw + xs, v, xe - xs + 1);
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(gfx_spans_obj, 13, 13, gfx_spans);

// ring(dst, dw, dh, x0, y0, tab, off, n, ioff, ni, width, quad, v, cw): outline of Pillow's circle in the
// n x n box at (x0, y0): pixels of the outer circle (span table at off) not inside the inner circle (ni x ni
// box at (x0 + width, y0 + width), table at ioff; ni < 1 = none), limited to a quadrant: 0 = 180..270 deg
// (top left), 1 = 270..360 (top right), 2 = 0..90 (bottom right), 3 = 90..180 (bottom left), -1 = all.
// Same pixels as PIL/ImageDraw.py _ring(): its atan2 angle test is a sign test against the box centre,
// with the centre pixel (angle 0) only in quadrants 1 and 2.
static mp_obj_t gfx_ring(size_t n_args, const mp_obj_t *args) {
    mp_buffer_info_t dst, tab;
    get_rw(args[0], &dst);
    mp_int_t dw = mp_obj_get_int(args[1]), dh = mp_obj_get_int(args[2]);
    mp_int_t x0 = mp_obj_get_int(args[3]), y0 = mp_obj_get_int(args[4]);
    get_ro(args[5], &tab);
    mp_int_t off = mp_obj_get_int(args[6]), n = mp_obj_get_int(args[7]);
    mp_int_t ioff = mp_obj_get_int(args[8]), ni = mp_obj_get_int(args[9]);
    mp_int_t width = mp_obj_get_int(args[10]), quad = mp_obj_get_int(args[11]);
    uint8_t v = mp_obj_get_int(args[12]);
    mp_int_t cw = mp_obj_get_int(args[13]);
    if (cw > dw || (dh > 0 && (dh - 1) * dw + cw > (mp_int_t)dst.len) || n < 1 || off < 0
        || off + 2 * n > (mp_int_t)tab.len || (ni >= 1 && (ioff < 0 || ioff + 2 * ni > (mp_int_t)tab.len))) {
        mp_raise_ValueError(MP_ERROR_TEXT("bad args"));
    }
    const uint8_t *t = tab.buf;
    uint8_t *d = dst.buf;
    mp_int_t c2x = 2 * x0 + n - 1, c2y = 2 * y0 + n - 1;   // doubled box centre
    for (mp_int_t r = 0; r < n; r++) {
        mp_int_t a = t[off + 2 * r], b = t[off + 2 * r + 1];
        if (a == 255) continue;
        mp_int_t y = y0 + r;
        if (y < 0 || y >= dh) continue;
        mp_int_t ia = 1, ib = 0;                            // inner span (absolute x), empty by default
        mp_int_t ri = r - width;
        if (ni >= 1 && ri >= 0 && ri < ni && t[ioff + 2 * ri] != 255) {
            ia = x0 + width + t[ioff + 2 * ri];
            ib = x0 + width + t[ioff + 2 * ri + 1];
        }
        mp_int_t dy2 = 2 * y - c2y;
        for (mp_int_t x = x0 + a; x <= x0 + b; x++) {
            if (x >= ia && x <= ib) continue;
            if (quad >= 0) {
                mp_int_t dx2 = 2 * x - c2x;
                int ok;
                switch (quad) {
                    case 0: ok = dx2 <= 0 && dy2 <= 0 && (dx2 || dy2); break;
                    case 1: ok = dx2 >= 0 && dy2 <= 0; break;
                    case 2: ok = dx2 >= 0 && dy2 >= 0; break;
                    default: ok = dx2 <= 0 && dy2 >= 0 && (dx2 || dy2); break;
                }
                if (!ok) continue;
            }
            if (x >= 0 && x < cw) d[y * dw + x] = v;
        }
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(gfx_ring_obj, 14, 14, gfx_ring);

// ---- rounded rectangles (PIL/ImageDraw.py rounded_rectangle, port of Pillow 10.3) -------------
// Corner circles use Pillow's ellipse span table (PIL/_ellipse.py SPANS: the n x n circle's rows
// start at byte n * (n - 1), 2 bytes per row: first/last x, 255 = empty).

static void rr_fill(uint8_t *d, mp_int_t dw, mp_int_t dh, mp_int_t cw, mp_int_t x, mp_int_t y, mp_int_t w, mp_int_t h, uint8_t v) {
    if (x < 0) { w += x; x = 0; }
    if (y < 0) { h += y; y = 0; }
    if (x + w > cw) w = cw - x;
    if (y + h > dh) h = dh - y;
    if (w <= 0 || h <= 0) return;
    for (mp_int_t j = 0; j < h; j++) memset(d + (y + j) * dw + x, v, w);
}

// rectangle(xy, fill=v) of ImageDraw: inclusive box, nothing if inverted
static void rr_box(uint8_t *d, mp_int_t dw, mp_int_t dh, mp_int_t cw, mp_int_t x0, mp_int_t y0, mp_int_t x1, mp_int_t y1, uint8_t v) {
    if (x1 < x0 || y1 < y0) return;
    rr_fill(d, dw, dh, cw, x0, y0, x1 - x0 + 1, y1 - y0 + 1, v);
}

// rrect(dst, dw, dh, cw, x0, y0, x1, y1, d, corners, fill, outline, width, tab): the non-degenerate case of
// rounded_rectangle (corner box d + 1 <= table size, not full_x/full_y). corners: bit 0..3 = top left, top
// right, bottom right, bottom left. fill/outline: palette index or -1 (none). Same operations, same order.
static mp_obj_t gfx_rrect(size_t n_args, const mp_obj_t *args) {
    mp_buffer_info_t dst, tab;
    get_rw(args[0], &dst);
    mp_int_t dw = mp_obj_get_int(args[1]), dh = mp_obj_get_int(args[2]), cw = mp_obj_get_int(args[3]);
    mp_int_t x0 = mp_obj_get_int(args[4]), y0 = mp_obj_get_int(args[5]);
    mp_int_t x1 = mp_obj_get_int(args[6]), y1 = mp_obj_get_int(args[7]);
    mp_int_t dd = mp_obj_get_int(args[8]), cm = mp_obj_get_int(args[9]);
    mp_int_t f = mp_obj_get_int(args[10]), o = mp_obj_get_int(args[11]), w = mp_obj_get_int(args[12]);
    get_ro(args[13], &tab);
    mp_int_t n = dd + 1, r = dd / 2;
    if (cw > dw || (dh > 0 && (dh - 1) * dw + cw > (mp_int_t)dst.len) || dd < 1 || (dd & 1)
        || n * (n - 1) + 2 * n > (mp_int_t)tab.len) {
        mp_raise_ValueError(MP_ERROR_TEXT("bad args"));
    }
    uint8_t *d = dst.buf;
    const uint8_t *t = tab.buf;
    const mp_int_t bx[4] = { x0, x1 - dd, x1 - dd, x0 }, by[4] = { y0, y0, y1 - dd, y1 - dd };
    int c0 = cm & 1, c1 = (cm >> 1) & 1, c2 = (cm >> 2) & 1, c3 = (cm >> 3) & 1;
    mp_int_t off = n * (n - 1);
    if (f >= 0) {
        for (int q = 0; q < 4; q++) {
            if (!((cm >> q) & 1)) continue;
            // _corner_fill: top corners rows 0..r, bottom r..d; left corners x <= r, right x >= r
            mp_int_t r0 = q < 2 ? 0 : r, r1 = q < 2 ? r : dd;
            mp_int_t xa = (q == 0 || q == 3) ? 0 : r, xb = (q == 0 || q == 3) ? r : dd;
            for (mp_int_t row = r0; row <= r1; row++) {
                mp_int_t a = t[off + 2 * row], b = t[off + 2 * row + 1];
                if (a == 255) continue;
                if (a < xa) a = xa;
                if (b > xb) b = xb;
                if (b >= a) rr_fill(d, dw, dh, cw, bx[q] + a, by[q] + row, b - a + 1, 1, f);
            }
        }
        rr_fill(d, dw, dh, cw, x0 + r + 1, y0, (x1 - r - 1) - (x0 + r + 1) + 1, y1 - y0 + 1, f);
        mp_int_t ly0 = y0 + (c0 ? r + 1 : 0), ly1 = y1 - (c3 ? r + 1 : 0);
        rr_fill(d, dw, dh, cw, x0, ly0, r + 1, ly1 - ly0 + 1, f);
        mp_int_t ry0 = y0 + (c1 ? r + 1 : 0), ry1 = y1 - (c2 ? r + 1 : 0);
        rr_fill(d, dw, dh, cw, x1 - r, ry0, r + 1, ry1 - ry0 + 1, f);
    }
    if (o >= 0 && o != f && w) {
        mp_int_t ni = n - 2 * w, ioff = ni >= 1 ? ni * (ni - 1) : 0;
        mp_int_t c2x, c2y;
        for (int q = 0; q < 4; q++) {
            if (!((cm >> q) & 1)) continue;
            // _ring(box, w, quadrant)
            c2x = 2 * bx[q] + n - 1;
            c2y = 2 * by[q] + n - 1;
            for (mp_int_t row = 0; row < n; row++) {
                mp_int_t a = t[off + 2 * row], b = t[off + 2 * row + 1];
                if (a == 255) continue;
                mp_int_t y = by[q] + row;
                if (y < 0 || y >= dh) continue;
                mp_int_t ia = 1, ib = 0, ri = row - w;
                if (ni >= 1 && ri >= 0 && ri < ni && t[ioff + 2 * ri] != 255) {
                    ia = bx[q] + w + t[ioff + 2 * ri];
                    ib = bx[q] + w + t[ioff + 2 * ri + 1];
                }
                mp_int_t dy2 = 2 * y - c2y;
                for (mp_int_t x = bx[q] + a; x <= bx[q] + b; x++) {
                    if (x >= ia && x <= ib) continue;
                    mp_int_t dx2 = 2 * x - c2x;
                    int ok;
                    switch (q) {
                        case 0: ok = dx2 <= 0 && dy2 <= 0 && (dx2 || dy2); break;
                        case 1: ok = dx2 >= 0 && dy2 <= 0; break;
                        case 2: ok = dx2 >= 0 && dy2 >= 0; break;
                        default: ok = dx2 <= 0 && dy2 >= 0 && (dx2 || dy2); break;
                    }
                    if (ok && x >= 0 && x < cw) d[y * dw + x] = o;
                }
            }
        }
        rr_box(d, dw, dh, cw, x0 + (c0 ? r + 1 : 0), y0, x1 - (c1 ? r + 1 : 0), y0 + w - 1, o);       // top
        rr_box(d, dw, dh, cw, x0 + (c3 ? r + 1 : 0), y1 - w + 1, x1 - (c2 ? r + 1 : 0), y1, o);       // bottom
        rr_box(d, dw, dh, cw, x0, y0 + (c0 ? r + 1 : 0), x0 + w - 1, y1 - (c3 ? r + 1 : 0), o);       // left
        rr_box(d, dw, dh, cw, x1 - w + 1, y0 + (c1 ? r + 1 : 0), x1, y1 - (c2 ? r + 1 : 0), o);       // right
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(gfx_rrect_obj, 14, 14, gfx_rrect);

// ---- text layout for PIL/ImageFont.py (fonts pre-rendered by tools/gen_fonts.py) ------------
// idx: 16-byte records sorted by code point: <I cp, I bmp offset, B w, B h, b x-offset, b y-offset,
// h advance (26.6), b, b>. kern: 6-byte records sorted by (a << 16 | b): <H a, H b, h kern (26.6)>.
// Same rules as FreeTypeFont._layout/_ink_bbox: pen in 26.6, glyph x = PIXEL(pen) (round to nearest),
// missing glyphs -> '?' (or nothing), kerning between the original code points.

static inline uint32_t rd32(const uint8_t *p) { return p[0] | (p[1] << 8) | (p[2] << 16) | ((uint32_t)p[3] << 24); }
static inline uint16_t rd16(const uint8_t *p) { return p[0] | (p[1] << 8); }

typedef struct { uint32_t off; int w, h, ox, oy, adv; } glyph_t;

static int font_find(const uint8_t *idx, size_t n, uint32_t cp, glyph_t *g) {
    size_t lo = 0, hi = n;
    while (lo < hi) {
        size_t mid = (lo + hi) >> 1;
        uint32_t c = rd32(idx + mid * 16);
        if (c == cp) {
            const uint8_t *r = idx + mid * 16;
            g->off = rd32(r + 4);
            g->w = r[8];
            g->h = r[9];
            g->ox = (int8_t)r[10];
            g->oy = (int8_t)r[11];
            g->adv = (int16_t)rd16(r + 12);
            return 1;
        }
        if (c < cp) lo = mid + 1; else hi = mid;
    }
    return 0;
}

static void font_glyph(const uint8_t *idx, size_t n, uint32_t cp, glyph_t *g) {
    if (font_find(idx, n, cp, g)) return;
    if (cp != 0x3F && font_find(idx, n, 0x3F, g)) return;
    memset(g, 0, sizeof(*g));
}

static int font_kern(const uint8_t *k, size_t nk, uint32_t a, uint32_t b) {
    uint32_t target = (a << 16) | b;
    size_t lo = 0, hi = nk;
    while (lo < hi) {
        size_t mid = (lo + hi) >> 1;
        const uint8_t *r = k + mid * 6;
        uint32_t c = ((uint32_t)rd16(r) << 16) | rd16(r + 2);
        if (c == target) return (int16_t)rd16(r + 4);
        if (c < target) lo = mid + 1; else hi = mid;
    }
    return 0;
}

// Next code point of a UTF-8 string (MicroPython strs are valid UTF-8).
static uint32_t utf8_next(const uint8_t **pp, const uint8_t *end) {
    const uint8_t *p = *pp;
    uint32_t c = *p++;
    int extra = c >= 0xF0 ? 3 : c >= 0xE0 ? 2 : c >= 0xC0 ? 1 : 0;
    if (extra) c &= 0x3F >> extra;
    while (extra-- && p < end) c = (c << 6) | (*p++ & 0x3F);
    *pp = p;
    return c;
}

#define PIXEL(v) (((v) + 32) >> 6)

typedef struct {
    const uint8_t *idx, *kern;
    size_t n, nk;
} font_t;

static void get_font(mp_obj_t idx_in, mp_obj_t kern_in, font_t *f) {
    mp_buffer_info_t idx, kern;
    get_ro(idx_in, &idx);
    get_ro(kern_in, &kern);
    f->idx = idx.buf;
    f->n = idx.len / 16;
    f->kern = kern.buf;
    f->nk = kern.len / 6;
}

// text_measure(idx, kern, text) -> (advance_26_6, l, t, r, b): ink box relative to the left baseline
// origin, as FreeTypeFont._ink_bbox (Pillow measures the width to max(ink, advance)).
static mp_obj_t gfx_text_measure(mp_obj_t idx_in, mp_obj_t kern_in, mp_obj_t text_in) {
    font_t f;
    get_font(idx_in, kern_in, &f);
    size_t len;
    const uint8_t *p = (const uint8_t *)mp_obj_str_get_data(text_in, &len), *end = p + len;
    int pen = 0, l = 1 << 30, t = 1 << 30, r = -(1 << 30), b = -(1 << 30), any = 0;
    uint32_t prev = 0;
    while (p < end) {
        uint32_t cp = utf8_next(&p, end);
        if (any && f.nk) pen += font_kern(f.kern, f.nk, prev, cp);
        glyph_t g;
        font_glyph(f.idx, f.n, cp, &g);
        if (g.w && g.h) {
            int gl = PIXEL(pen) + g.ox;
            if (gl < l) l = gl;
            if (gl + g.w > r) r = gl + g.w;
            if (g.oy < t) t = g.oy;
            if (g.oy + g.h > b) b = g.oy + g.h;
        }
        pen += g.adv;
        prev = cp;
        any = 1;
    }
    if (!any) {
        l = t = r = b = 0;
    } else {
        if (l > r) l = t = r = b = 0;
        if (l > 0) l = 0;
        if (r < PIXEL(pen)) r = PIXEL(pen);
    }
    mp_obj_t items[5] = { MP_OBJ_NEW_SMALL_INT(pen), MP_OBJ_NEW_SMALL_INT(l), MP_OBJ_NEW_SMALL_INT(t),
                          MP_OBJ_NEW_SMALL_INT(r), MP_OBJ_NEW_SMALL_INT(b) };
    return mp_obj_new_tuple(5, items);
}
static MP_DEFINE_CONST_FUN_OBJ_3(gfx_text_measure_obj, gfx_text_measure);

// text_draw(dst, dw, dh, cw, x, y, idx, kern, bmp, text, ramp16): draw text with its left baseline
// origin at (x, y), each glyph blended like glyph().
static mp_obj_t gfx_text_draw(size_t n_args, const mp_obj_t *args) {
    mp_buffer_info_t dst, bmp, ramp;
    get_rw(args[0], &dst);
    mp_int_t dw = mp_obj_get_int(args[1]), dh = mp_obj_get_int(args[2]), cw = mp_obj_get_int(args[3]);
    mp_int_t x0 = mp_obj_get_int(args[4]), y0 = mp_obj_get_int(args[5]);
    font_t f;
    get_font(args[6], args[7], &f);
    get_ro(args[8], &bmp);
    size_t len;
    const uint8_t *p = (const uint8_t *)mp_obj_str_get_data(args[9], &len), *end = p + len;
    get_ro(args[10], &ramp);
    if (ramp.len < 16 || cw > dw || (dh > 0 && (dh - 1) * dw + cw > (mp_int_t)dst.len)) {
        mp_raise_ValueError(MP_ERROR_TEXT("bad args"));
    }
    const uint8_t *rp = ramp.buf, *src = bmp.buf;
    uint8_t *d = dst.buf;
    int pen = 0, any = 0;
    uint32_t prev = 0;
    while (p < end) {
        uint32_t cp = utf8_next(&p, end);
        if (any && f.nk) pen += font_kern(f.kern, f.nk, prev, cp);
        glyph_t g;
        font_glyph(f.idx, f.n, cp, &g);
        if (g.w && g.h) {
            mp_int_t stride = (g.w + 1) >> 1;
            if (g.off + stride * g.h > bmp.len) mp_raise_ValueError(MP_ERROR_TEXT("glyph out of range"));
            mp_int_t gx0 = x0 + PIXEL(pen) + g.ox, gy0 = y0 + g.oy;
            for (mp_int_t gy = 0; gy < g.h; gy++) {
                mp_int_t y = gy0 + gy;
                if (y < 0 || y >= dh) continue;
                const uint8_t *row = src + g.off + gy * stride;
                uint8_t *drow = d + y * dw;
                for (mp_int_t gx = 0; gx < g.w; gx++) {
                    mp_int_t x = gx0 + gx;
                    if (x < 0 || x >= cw) continue;
                    uint8_t a = row[gx >> 1];
                    a = (gx & 1) ? (a & 0x0F) : (a >> 4);
                    if (a) drow[x] = rp[a];
                }
            }
        }
        pen += g.adv;
        prev = cp;
        any = 1;
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(gfx_text_draw_obj, 11, 11, gfx_text_draw);

// ---- QR encoder helpers (lib/qr.py) ------------------------------------------
// Modules are a flat n*n bytearray (1 = dark); func marks function-pattern modules.

static inline int qr_mask_bit(int m, int x, int y) {
    switch (m) {
        case 0: return (x + y) % 2 == 0;
        case 1: return y % 2 == 0;
        case 2: return x % 3 == 0;
        case 3: return (x + y) % 3 == 0;
        case 4: return (x / 3 + y / 2) % 2 == 0;
        case 5: return x * y % 2 + x * y % 3 == 0;
        case 6: return (x * y % 2 + x * y % 3) % 2 == 0;
        default: return ((x + y) % 2 + x * y % 3) % 2 == 0;
    }
}

// qr_mask(mod, func, n, m): XOR mask pattern m onto the non-function modules.
static mp_obj_t gfx_qr_mask(size_t n_args, const mp_obj_t *args) {
    mp_buffer_info_t mod, func;
    get_rw(args[0], &mod);
    get_ro(args[1], &func);
    mp_int_t n = mp_obj_get_int(args[2]), m = mp_obj_get_int(args[3]);
    if (n <= 0 || (size_t)(n * n) > mod.len || (size_t)(n * n) > func.len || m < 0 || m > 7) {
        mp_raise_ValueError(MP_ERROR_TEXT("bad args"));
    }
    uint8_t *d = mod.buf;
    const uint8_t *f = func.buf;
    for (mp_int_t y = 0; y < n; y++) {
        for (mp_int_t x = 0; x < n; x++) {
            mp_int_t i = y * n + x;
            if (!f[i] && qr_mask_bit(m, x, y)) d[i] ^= 1;
        }
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(gfx_qr_mask_obj, 4, 4, gfx_qr_mask);

static int qr_line_penalty(const uint8_t *mod, int n, int start, int step) {
    // Rule 1 (runs of 5+) and rule 3 (1:1:3:1:1 finder-like with 4 light modules)
    int p = 0, run = 1;
    for (int i = 1; i < n; i++) {
        if (mod[start + i * step] == mod[start + (i - 1) * step]) {
            run++;
        } else {
            if (run >= 5) p += run - 2;
            run = 1;
        }
    }
    if (run >= 5) p += run - 2;
    static const uint8_t pa[11] = {1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0};
    static const uint8_t pb[11] = {0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1};
    for (int k = 0; k + 11 <= n; k++) {
        int ma = 1, mb = 1;
        for (int j = 0; j < 11 && (ma || mb); j++) {
            uint8_t v = mod[start + (k + j) * step];
            if (v != pa[j]) ma = 0;
            if (v != pb[j]) mb = 0;
        }
        if (ma) p += 40;
        if (mb) p += 40;
    }
    return p;
}

// qr_penalty(mod, n) -> int: ISO 18004 mask penalty (same as lib/qr.py's penalty()).
static mp_obj_t gfx_qr_penalty(mp_obj_t mod_in, mp_obj_t n_in) {
    mp_buffer_info_t mod;
    get_ro(mod_in, &mod);
    mp_int_t n = mp_obj_get_int(n_in);
    if (n <= 0 || (size_t)(n * n) > mod.len) mp_raise_ValueError(MP_ERROR_TEXT("bad args"));
    const uint8_t *d = mod.buf;
    int p = 0;
    for (int i = 0; i < n; i++) {
        p += qr_line_penalty(d, n, i * n, 1);  // row
        p += qr_line_penalty(d, n, i, n);      // column
    }
    for (int y = 0; y < n - 1; y++) {
        for (int x = 0; x < n - 1; x++) {
            uint8_t c = d[y * n + x];
            if (c == d[y * n + x + 1] && c == d[(y + 1) * n + x] && c == d[(y + 1) * n + x + 1]) p += 3;
        }
    }
    int dark = 0;
    for (int i = 0; i < n * n; i++) dark += d[i];
    int total = n * n;
    int k = (abs(dark * 20 - total * 10) + total - 1) / total - 1;
    p += k * 10;
    return MP_OBJ_NEW_SMALL_INT(p);
}
static MP_DEFINE_CONST_FUN_OBJ_2(gfx_qr_penalty_obj, gfx_qr_penalty);

static const mp_rom_map_elem_t gfx_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_gfx) },
    { MP_ROM_QSTR(MP_QSTR_gray565), MP_ROM_PTR(&gfx_gray565_obj) },
    { MP_ROM_QSTR(MP_QSTR_xor_into), MP_ROM_PTR(&gfx_xor_into_obj) },
    { MP_ROM_QSTR(MP_QSTR_glyph), MP_ROM_PTR(&gfx_glyph_obj) },
    { MP_ROM_QSTR(MP_QSTR_pal565), MP_ROM_PTR(&gfx_pal565_obj) },
    { MP_ROM_QSTR(MP_QSTR_rect565), MP_ROM_PTR(&gfx_rect565_obj) },
    { MP_ROM_QSTR(MP_QSTR_paste), MP_ROM_PTR(&gfx_paste_obj) },
    { MP_ROM_QSTR(MP_QSTR_scale), MP_ROM_PTR(&gfx_scale_obj) },
    { MP_ROM_QSTR(MP_QSTR_fill), MP_ROM_PTR(&gfx_fill_obj) },
    { MP_ROM_QSTR(MP_QSTR_spans), MP_ROM_PTR(&gfx_spans_obj) },
    { MP_ROM_QSTR(MP_QSTR_ring), MP_ROM_PTR(&gfx_ring_obj) },
    { MP_ROM_QSTR(MP_QSTR_rrect), MP_ROM_PTR(&gfx_rrect_obj) },
    { MP_ROM_QSTR(MP_QSTR_text_measure), MP_ROM_PTR(&gfx_text_measure_obj) },
    { MP_ROM_QSTR(MP_QSTR_text_draw), MP_ROM_PTR(&gfx_text_draw_obj) },
    { MP_ROM_QSTR(MP_QSTR_qr_mask), MP_ROM_PTR(&gfx_qr_mask_obj) },
    { MP_ROM_QSTR(MP_QSTR_qr_penalty), MP_ROM_PTR(&gfx_qr_penalty_obj) },
};
static MP_DEFINE_CONST_DICT(gfx_globals, gfx_globals_table);

const mp_obj_module_t gfx_user_cmodule = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&gfx_globals,
};
MP_REGISTER_MODULE(MP_QSTR_gfx, gfx_user_cmodule);

// MicroPython binding for quirc (QR code recognition, ISC license).
//
//   d = qrdecode.Decoder(width, height)
//   buf = d.buffer()      # bytearray aliasing quirc's greyscale image buffer
//   ...capture a frame into buf...
//   d.decode()            # -> list of (payload: bytes, mirrored: bool)
//   d.mode()              # method for the next decode(): 0 = quirc/Otsu, 1 = quirc/adaptive, 2 = ZBar
//   d.release()           # drop ZBar's working memory (call when scanning stops)
//
// Three decoders, one per frame (each overwrites the image while thresholding, and there's no
// RAM for a copy): quirc with its global Otsu threshold (clean codes, screens), quirc with a
// local adaptive threshold (light-coloured finder patterns, bright/dark surroundings), and ZBar
// (deps/zbar, the decoder SeedSigner uses on the Pi; copes with printed grid lines and frames
// touching the finder patterns, as on SeedQR plates). decode() keeps the method that last worked
// and moves to the next after 2 failed frames, so whichever suits the code is found within a
// few frames and then used at full frame rate.
#include <string.h>

#include "py/obj.h"
#include "py/runtime.h"
#include "py/gc.h"

#include "quirc.h"
#include "zbar.h"
#include "zbar/zbar_arena.h"

#define NUM_MODES 3
#define MODE_ZBAR 2
#define ZBAR_ARENA_SIZE (40 * 1024)  // a SeedQR plate frame needs ~36 KB; overflow goes to the GC heap

void *qd_malloc(size_t n) {
    return gc_alloc(n, 0);
}

void *qd_calloc(size_t n, size_t m) {
    void *p = gc_alloc(n * m, 0);
    if (p) {
        memset(p, 0, n * m);
    }
    return p;
}

void qd_free(void *p) {
    if (p) {
        gc_free(p);
    }
}

typedef struct {
    mp_obj_base_t base;
    struct quirc *q;
    int w, h;
    // Work structs for decode() (~13KB), allocated once with the decoder: allocating
    // them per frame failed once the heap was fragmented (SeedSigner UI port).
    struct quirc_code *code;
    struct quirc_data *data;
    int mode;   // decoder for the next decode() (see the top of this file)
    int fails;  // consecutive frames without a decoded code
    int count;  // candidate codes found by the last decode() (diagnostics)
    void *zbar_arena;  // ZBar's working memory while scanning (GC block, kept alive by this object)
} decoder_obj_t;

static const mp_obj_type_t decoder_type;

static mp_obj_t decoder_make_new(const mp_obj_type_t *type, size_t n_args, size_t n_kw, const mp_obj_t *args) {
    mp_arg_check_num(n_args, n_kw, 2, 2, false);
    int w = mp_obj_get_int(args[0]);
    int h = mp_obj_get_int(args[1]);
    if (w < 21 || h < 21 || w > 1024 || h > 1024) {
        mp_raise_ValueError(MP_ERROR_TEXT("bad size"));
    }
    decoder_obj_t *o = mp_obj_malloc(decoder_obj_t, type);
    o->q = quirc_new();
    if (o->q == NULL || quirc_resize(o->q, w, h) < 0) {
        if (o->q) {
            quirc_destroy(o->q);
            o->q = NULL;
        }
        mp_raise_type(&mp_type_MemoryError);
    }
    o->w = w;
    o->h = h;
    o->code = m_new_obj(struct quirc_code);
    o->data = m_new_obj(struct quirc_data);
    o->mode = 0;
    o->fails = 0;
    o->count = 0;
    o->zbar_arena = NULL;
    return MP_OBJ_FROM_PTR(o);
}

static mp_obj_t decoder_buffer(mp_obj_t self_in) {
    decoder_obj_t *self = MP_OBJ_TO_PTR(self_in);
    uint8_t *img = quirc_begin(self->q, NULL, NULL);
    return mp_obj_new_bytearray_by_ref(self->w * self->h, img);
}
static MP_DEFINE_CONST_FUN_OBJ_1(decoder_buffer_obj, decoder_buffer);

extern int quirc_threshold_mode;

// ZBar's per-frame arena overflow (rare busy frames) goes to the GC heap. Pointers to these blocks
// live in the arena (a GC block reachable from the decoder) or on the C stack, so the GC keeps them.
void *zb_fallback_alloc(size_t n) {
    return gc_alloc(n, 0);
}

void zb_fallback_free(void *p) {
    gc_free(p);
}

// One frame with ZBar. Everything ZBar allocates (scanner, finder lists, the rolling row buffer of
// the in-place binarization, results) lives in the arena and is dropped at the end.
static mp_obj_t zbar_decode_frame(decoder_obj_t *self, uint8_t *img) {
    mp_obj_t result = mp_obj_new_list(0, NULL);
    if (self->zbar_arena == NULL) {
        self->zbar_arena = m_malloc_maybe(ZBAR_ARENA_SIZE);  // NULL: everything goes to the GC heap
    }
    zb_arena_init(self->zbar_arena, self->zbar_arena ? ZBAR_ARENA_SIZE : 0);
    zbar_image_scanner_t *sc = zbar_image_scanner_create();
    zbar_image_t *zi = zbar_image_create();
    self->count = 0;
    if (sc && zi) {
        zbar_image_scanner_set_config(sc, 0, ZBAR_CFG_ENABLE, 0);
        zbar_image_scanner_set_config(sc, ZBAR_QRCODE, ZBAR_CFG_ENABLE, 1);
        zbar_image_scanner_set_config(sc, ZBAR_QRCODE, ZBAR_CFG_BINARY, 1);
        zbar_image_set_format(zi, zbar_fourcc('Y', '8', '0', '0'));
        zbar_image_set_size(zi, self->w, self->h);
        zbar_image_set_data(zi, img, self->w * self->h, NULL);
        if (zbar_scan_image(sc, zi) > 0) {
            for (const zbar_symbol_t *sym = zbar_image_first_symbol(zi); sym; sym = zbar_symbol_next(sym)) {
                if (zbar_symbol_get_type(sym) != ZBAR_QRCODE) {
                    continue;
                }
                mp_obj_t t[2] = { mp_obj_new_bytes((const byte *)zbar_symbol_get_data(sym), zbar_symbol_get_data_length(sym)), mp_const_false };
                mp_obj_list_append(result, mp_obj_new_tuple(2, t));
                self->count++;
            }
        }
    }
    if (zi) {
        zbar_image_destroy(zi);
    }
    if (sc) {
        zbar_image_scanner_destroy(sc);
    }
    zb_arena_init(NULL, 0);
    return result;
}

static mp_obj_t decoder_decode(mp_obj_t self_in) {
    decoder_obj_t *self = MP_OBJ_TO_PTR(self_in);
    mp_obj_t result;
    if (self->mode == MODE_ZBAR) {
        result = zbar_decode_frame(self, quirc_begin(self->q, NULL, NULL));
        goto done;
    }
    quirc_threshold_mode = self->mode;
    quirc_end(self->q);
    int n = quirc_count(self->q);
    self->count = n;
    result = mp_obj_new_list(0, NULL);
    struct quirc_code *code = self->code;  // preallocated (see decoder_obj_t)
    struct quirc_data *data = self->data;
    for (int i = 0; i < n; i++) {
        quirc_extract(self->q, i, code);
        bool mirrored = false;
        quirc_decode_error_t err = quirc_decode(code, data);
        if (err == QUIRC_ERROR_DATA_ECC) {
            quirc_flip(code);
            err = quirc_decode(code, data);
            mirrored = true;
        }
        if (err == QUIRC_SUCCESS) {
            mp_obj_t t[2] = { mp_obj_new_bytes(data->payload, data->payload_len), mp_obj_new_bool(mirrored) };
            mp_obj_list_append(result, mp_obj_new_tuple(2, t));
        }
    }
done:;
    size_t found;
    mp_obj_t *items;
    mp_obj_list_get(result, &found, &items);
    if (found) {
        self->fails = 0;
    } else if (++self->fails >= 2) {
        self->mode = (self->mode + 1) % NUM_MODES;
        self->fails = 0;
    }
    return result;
}
static MP_DEFINE_CONST_FUN_OBJ_1(decoder_decode_obj, decoder_decode);

// Number of candidate QR grids (quirc) or decoded codes (ZBar) of the last decode() (diagnostics).
static mp_obj_t decoder_count(mp_obj_t self_in) {
    decoder_obj_t *self = MP_OBJ_TO_PTR(self_in);
    return MP_OBJ_NEW_SMALL_INT(self->count);
}

static mp_obj_t decoder_release(mp_obj_t self_in) {
    decoder_obj_t *self = MP_OBJ_TO_PTR(self_in);
    if (self->zbar_arena) {
        m_free(self->zbar_arena);
        self->zbar_arena = NULL;
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_1(decoder_release_obj, decoder_release);
static MP_DEFINE_CONST_FUN_OBJ_1(decoder_count_obj, decoder_count);

static mp_obj_t decoder_mode(mp_obj_t self_in) {
    decoder_obj_t *self = MP_OBJ_TO_PTR(self_in);
    return MP_OBJ_NEW_SMALL_INT(self->mode);
}
static MP_DEFINE_CONST_FUN_OBJ_1(decoder_mode_obj, decoder_mode);

static const mp_rom_map_elem_t decoder_locals_table[] = {
    { MP_ROM_QSTR(MP_QSTR_mode), MP_ROM_PTR(&decoder_mode_obj) },
    { MP_ROM_QSTR(MP_QSTR_release), MP_ROM_PTR(&decoder_release_obj) },
    { MP_ROM_QSTR(MP_QSTR_buffer), MP_ROM_PTR(&decoder_buffer_obj) },
    { MP_ROM_QSTR(MP_QSTR_decode), MP_ROM_PTR(&decoder_decode_obj) },
    { MP_ROM_QSTR(MP_QSTR_count), MP_ROM_PTR(&decoder_count_obj) },
};
static MP_DEFINE_CONST_DICT(decoder_locals_dict, decoder_locals_table);

static MP_DEFINE_CONST_OBJ_TYPE(decoder_type, MP_QSTR_Decoder, MP_TYPE_FLAG_NONE,
    make_new, decoder_make_new, locals_dict, &decoder_locals_dict);

static const mp_rom_map_elem_t qrdecode_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_qrdecode) },
    { MP_ROM_QSTR(MP_QSTR_Decoder), MP_ROM_PTR(&decoder_type) },
};
static MP_DEFINE_CONST_DICT(qrdecode_globals, qrdecode_globals_table);

const mp_obj_module_t qrdecode_user_cmodule = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&qrdecode_globals,
};
MP_REGISTER_MODULE(MP_QSTR_qrdecode, qrdecode_user_cmodule);

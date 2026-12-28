// Minimal CPython-compatible hmac module: hmac.new(key, msg=None, digestmod)
// with update(), digest(), copy(). Supports sha256 and sha512 (what embit uses).
#include <string.h>

#include "py/obj.h"
#include "py/runtime.h"

#include "crypto/hmac.h"
#include "crypto/memzero.h"

typedef struct {
    mp_obj_base_t base;
    bool is512;
    union {
        HMAC_SHA256_CTX s256;
        HMAC_SHA512_CTX s512;
    } ctx;
} hmac_obj_t;

static const mp_obj_type_t hmac_type;

static mp_obj_t hmac_update(mp_obj_t self_in, mp_obj_t arg) {
    hmac_obj_t *self = MP_OBJ_TO_PTR(self_in);
    mp_buffer_info_t b;
    mp_get_buffer_raise(arg, &b, MP_BUFFER_READ);
    if (self->is512) {
        hmac_sha512_Update(&self->ctx.s512, b.buf, b.len);
    } else {
        hmac_sha256_Update(&self->ctx.s256, b.buf, b.len);
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_2(hmac_update_obj, hmac_update);

static mp_obj_t hmac_digest(mp_obj_t self_in) {
    hmac_obj_t *self = MP_OBJ_TO_PTR(self_in);
    vstr_t v;
    if (self->is512) {
        HMAC_SHA512_CTX tmp = self->ctx.s512;  // finalise a copy, like CPython
        vstr_init_len(&v, SHA512_DIGEST_LENGTH);
        hmac_sha512_Final(&tmp, (uint8_t *)v.buf);
        memzero(&tmp, sizeof(tmp));
    } else {
        HMAC_SHA256_CTX tmp = self->ctx.s256;
        vstr_init_len(&v, SHA256_DIGEST_LENGTH);
        hmac_sha256_Final(&tmp, (uint8_t *)v.buf);
        memzero(&tmp, sizeof(tmp));
    }
    return mp_obj_new_bytes_from_vstr(&v);
}
static MP_DEFINE_CONST_FUN_OBJ_1(hmac_digest_obj, hmac_digest);

static mp_obj_t hmac_copy(mp_obj_t self_in) {
    hmac_obj_t *self = MP_OBJ_TO_PTR(self_in);
    hmac_obj_t *o = mp_obj_malloc(hmac_obj_t, &hmac_type);
    o->is512 = self->is512;
    o->ctx = self->ctx;
    return MP_OBJ_FROM_PTR(o);
}
static MP_DEFINE_CONST_FUN_OBJ_1(hmac_copy_obj, hmac_copy);

static void hmac_attr(mp_obj_t self_in, qstr attr, mp_obj_t *dest) {
    hmac_obj_t *self = MP_OBJ_TO_PTR(self_in);
    if (dest[0] != MP_OBJ_NULL) {
        return;  // read-only
    }
    if (attr == MP_QSTR_digest_size) {
        dest[0] = MP_OBJ_NEW_SMALL_INT(self->is512 ? SHA512_DIGEST_LENGTH : SHA256_DIGEST_LENGTH);
    } else if (attr == MP_QSTR_update) {
        dest[0] = MP_OBJ_FROM_PTR(&hmac_update_obj);
        dest[1] = self_in;
    } else if (attr == MP_QSTR_digest) {
        dest[0] = MP_OBJ_FROM_PTR(&hmac_digest_obj);
        dest[1] = self_in;
    } else if (attr == MP_QSTR_copy) {
        dest[0] = MP_OBJ_FROM_PTR(&hmac_copy_obj);
        dest[1] = self_in;
    }
}

static MP_DEFINE_CONST_OBJ_TYPE(hmac_type, MP_QSTR_HMAC, MP_TYPE_FLAG_NONE, attr, hmac_attr);

// hmac.new(key, msg=None, digestmod=None)
static mp_obj_t hmac_new(size_t n_args, const mp_obj_t *pos_args, mp_map_t *kw_args) {
    enum { ARG_key, ARG_msg, ARG_digestmod };
    static const mp_arg_t allowed[] = {
        { MP_QSTR_key, MP_ARG_REQUIRED | MP_ARG_OBJ, {.u_obj = MP_OBJ_NULL} },
        { MP_QSTR_msg, MP_ARG_OBJ, {.u_obj = mp_const_none} },
        { MP_QSTR_digestmod, MP_ARG_OBJ, {.u_obj = mp_const_none} },
    };
    mp_arg_val_t a[MP_ARRAY_SIZE(allowed)];
    mp_arg_parse_all(n_args, pos_args, kw_args, MP_ARRAY_SIZE(allowed), allowed, a);

    if (a[ARG_digestmod].u_obj == mp_const_none) {
        mp_raise_TypeError(MP_ERROR_TEXT("digestmod is required"));
    }
    const char *dm = mp_obj_str_get_str(a[ARG_digestmod].u_obj);
    hmac_obj_t *o = mp_obj_malloc(hmac_obj_t, &hmac_type);
    mp_buffer_info_t key;
    mp_get_buffer_raise(a[ARG_key].u_obj, &key, MP_BUFFER_READ);
    if (strcmp(dm, "sha512") == 0) {
        o->is512 = true;
        hmac_sha512_Init(&o->ctx.s512, key.buf, key.len);
    } else if (strcmp(dm, "sha256") == 0) {
        o->is512 = false;
        hmac_sha256_Init(&o->ctx.s256, key.buf, key.len);
    } else {
        mp_raise_ValueError(MP_ERROR_TEXT("unsupported digestmod"));
    }
    if (a[ARG_msg].u_obj != mp_const_none) {
        hmac_update(MP_OBJ_FROM_PTR(o), a[ARG_msg].u_obj);
    }
    return MP_OBJ_FROM_PTR(o);
}
static MP_DEFINE_CONST_FUN_OBJ_KW(hmac_new_obj, 1, hmac_new);

static const mp_rom_map_elem_t hmac_module_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_hmac) },
    { MP_ROM_QSTR(MP_QSTR_new), MP_ROM_PTR(&hmac_new_obj) },
};
static MP_DEFINE_CONST_DICT(hmac_module_globals, hmac_module_globals_table);

const mp_obj_module_t hmac_user_cmodule = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&hmac_module_globals,
};
MP_REGISTER_MODULE(MP_QSTR_hmac, hmac_user_cmodule);

// hashlib replacement with the hashes Bitcoin needs: sha1, sha256, sha512,
// ripemd160 and pbkdf2_hmac. Backed by trezor-crypto (crypto/), as in
// Specter DIY's uhashlib, rewritten for the current MicroPython API.
// The board config disables MicroPython's built-in hashlib (MICROPY_PY_HASHLIB=0).
#include <string.h>

#include "py/obj.h"
#include "py/runtime.h"

#include "crypto/sha2.h"
#include "crypto/ripemd160.h"
#include "crypto/pbkdf2.h"
#include "crypto/memzero.h"

// Defines a hash object type NAME with update(), digest(), copy().
// digest() finalises a copy of the state, so it can be called repeatedly and
// update() can continue afterwards, as in CPython.
#define DEFINE_HASH(NAME, CTX, INIT, UPDATE, FINAL, DLEN, BLEN)                        \
    typedef struct { mp_obj_base_t base; CTX ctx; } NAME##_obj_t;                       \
    static mp_obj_t NAME##_update(mp_obj_t self_in, mp_obj_t arg) {                    \
        NAME##_obj_t *self = MP_OBJ_TO_PTR(self_in);                                    \
        mp_buffer_info_t b;                                                             \
        mp_get_buffer_raise(arg, &b, MP_BUFFER_READ);                                   \
        UPDATE(&self->ctx, b.buf, b.len);                                               \
        return mp_const_none;                                                           \
    }                                                                                   \
    static MP_DEFINE_CONST_FUN_OBJ_2(NAME##_update_obj, NAME##_update);                 \
    static mp_obj_t NAME##_digest(mp_obj_t self_in) {                                  \
        NAME##_obj_t *self = MP_OBJ_TO_PTR(self_in);                                    \
        CTX tmp = self->ctx;                                                            \
        vstr_t v;                                                                       \
        vstr_init_len(&v, DLEN);                                                        \
        FINAL(&tmp, (uint8_t *)v.buf);                                                  \
        memzero(&tmp, sizeof(tmp));                                                     \
        return mp_obj_new_bytes_from_vstr(&v);                                          \
    }                                                                                   \
    static MP_DEFINE_CONST_FUN_OBJ_1(NAME##_digest_obj, NAME##_digest);                 \
    static mp_obj_t NAME##_copy(mp_obj_t self_in) {                                    \
        NAME##_obj_t *self = MP_OBJ_TO_PTR(self_in);                                    \
        NAME##_obj_t *o = mp_obj_malloc(NAME##_obj_t, self->base.type);                 \
        o->ctx = self->ctx;                                                             \
        return MP_OBJ_FROM_PTR(o);                                                      \
    }                                                                                   \
    static MP_DEFINE_CONST_FUN_OBJ_1(NAME##_copy_obj, NAME##_copy);                     \
    static mp_obj_t NAME##_make_new(const mp_obj_type_t *type, size_t n_args,          \
        size_t n_kw, const mp_obj_t *args) {                                            \
        mp_arg_check_num(n_args, n_kw, 0, 1, false);                                    \
        NAME##_obj_t *o = mp_obj_malloc(NAME##_obj_t, type);                            \
        INIT(&o->ctx);                                                                  \
        if (n_args == 1) {                                                              \
            NAME##_update(MP_OBJ_FROM_PTR(o), args[0]);                                 \
        }                                                                               \
        return MP_OBJ_FROM_PTR(o);                                                      \
    }                                                                                   \
    static const mp_rom_map_elem_t NAME##_locals_table[] = {                            \
        { MP_ROM_QSTR(MP_QSTR_update), MP_ROM_PTR(&NAME##_update_obj) },                \
        { MP_ROM_QSTR(MP_QSTR_digest), MP_ROM_PTR(&NAME##_digest_obj) },                \
        { MP_ROM_QSTR(MP_QSTR_copy), MP_ROM_PTR(&NAME##_copy_obj) },                    \
        { MP_ROM_QSTR(MP_QSTR_digest_size), MP_ROM_INT(DLEN) },                         \
        { MP_ROM_QSTR(MP_QSTR_block_size), MP_ROM_INT(BLEN) },                          \
    };                                                                                  \
    static MP_DEFINE_CONST_DICT(NAME##_locals_dict, NAME##_locals_table);               \
    MP_DEFINE_CONST_OBJ_TYPE(NAME##_type, MP_QSTR_##NAME, MP_TYPE_FLAG_NONE,            \
        make_new, NAME##_make_new, locals_dict, &NAME##_locals_dict);

DEFINE_HASH(sha1, SHA1_CTX, sha1_Init, sha1_Update, sha1_Final,
    SHA1_DIGEST_LENGTH, SHA1_BLOCK_LENGTH)
DEFINE_HASH(sha256, SHA256_CTX, sha256_Init, sha256_Update, sha256_Final,
    SHA256_DIGEST_LENGTH, SHA256_BLOCK_LENGTH)
DEFINE_HASH(sha512, SHA512_CTX, sha512_Init, sha512_Update, sha512_Final,
    SHA512_DIGEST_LENGTH, SHA512_BLOCK_LENGTH)
DEFINE_HASH(ripemd160, RIPEMD160_CTX, ripemd160_Init, ripemd160_Update, ripemd160_Final,
    RIPEMD160_DIGEST_LENGTH, RIPEMD160_BLOCK_LENGTH)

// hashlib.new(name, data=b"")
static mp_obj_t hashlib_new(size_t n_args, const mp_obj_t *args) {
    const char *name = mp_obj_str_get_str(args[0]);
    const mp_obj_type_t *type;
    if (strcmp(name, "sha256") == 0) {
        type = &sha256_type;
    } else if (strcmp(name, "sha512") == 0) {
        type = &sha512_type;
    } else if (strcmp(name, "ripemd160") == 0) {
        type = &ripemd160_type;
    } else if (strcmp(name, "sha1") == 0) {
        type = &sha1_type;
    } else {
        mp_raise_ValueError(MP_ERROR_TEXT("unsupported hash type"));
    }
    return MP_OBJ_TYPE_GET_SLOT(type, make_new)(type, n_args - 1, 0, args + 1);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(hashlib_new_obj, 1, 2, hashlib_new);

// hashlib.pbkdf2_hmac(hash_name, password, salt, iterations, dklen=None)
static mp_obj_t hashlib_pbkdf2_hmac(size_t n_args, const mp_obj_t *args) {
    const char *name = mp_obj_str_get_str(args[0]);
    mp_buffer_info_t pwd, salt;
    mp_get_buffer_raise(args[1], &pwd, MP_BUFFER_READ);
    mp_get_buffer_raise(args[2], &salt, MP_BUFFER_READ);
    mp_int_t iter = mp_obj_get_int(args[3]);
    if (iter < 1) {
        mp_raise_ValueError(MP_ERROR_TEXT("iterations must be >= 1"));
    }
    int is512;
    if (strcmp(name, "sha512") == 0) {
        is512 = 1;
    } else if (strcmp(name, "sha256") == 0) {
        is512 = 0;
    } else {
        mp_raise_ValueError(MP_ERROR_TEXT("unsupported hash type"));
    }
    mp_int_t len = is512 ? SHA512_DIGEST_LENGTH : SHA256_DIGEST_LENGTH;
    if (n_args > 4 && args[4] != mp_const_none) {
        len = mp_obj_get_int(args[4]);
    }
    if (len < 1 || len > 1024) {
        mp_raise_ValueError(MP_ERROR_TEXT("invalid dklen"));
    }
    vstr_t v;
    vstr_init_len(&v, len);
    if (is512) {
        pbkdf2_hmac_sha512(pwd.buf, pwd.len, salt.buf, salt.len, iter, (uint8_t *)v.buf, len);
    } else {
        pbkdf2_hmac_sha256(pwd.buf, pwd.len, salt.buf, salt.len, iter, (uint8_t *)v.buf, len);
    }
    return mp_obj_new_bytes_from_vstr(&v);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(hashlib_pbkdf2_hmac_obj, 4, 5, hashlib_pbkdf2_hmac);

static const mp_rom_map_elem_t hashlib_module_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_hashlib) },
    { MP_ROM_QSTR(MP_QSTR_new), MP_ROM_PTR(&hashlib_new_obj) },
    { MP_ROM_QSTR(MP_QSTR_sha1), MP_ROM_PTR(&sha1_type) },
    { MP_ROM_QSTR(MP_QSTR_sha256), MP_ROM_PTR(&sha256_type) },
    { MP_ROM_QSTR(MP_QSTR_sha512), MP_ROM_PTR(&sha512_type) },
    { MP_ROM_QSTR(MP_QSTR_ripemd160), MP_ROM_PTR(&ripemd160_type) },
    { MP_ROM_QSTR(MP_QSTR_pbkdf2_hmac), MP_ROM_PTR(&hashlib_pbkdf2_hmac_obj) },
};
static MP_DEFINE_CONST_DICT(hashlib_module_globals, hashlib_module_globals_table);

const mp_obj_module_t hashlib_user_cmodule = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&hashlib_module_globals,
};
MP_REGISTER_MODULE(MP_QSTR_hashlib, hashlib_user_cmodule);

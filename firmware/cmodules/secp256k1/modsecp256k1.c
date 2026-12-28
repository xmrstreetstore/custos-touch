// MicroPython `secp256k1` module: thin wrapper over Bitcoin Core's libsecp256k1,
// exposing the API embit expects (see embit/util/py_secp256k1.py, which
// mimics the original diybitcoinhardware/secp256k1-embedded binding).
//
// Opaque libsecp256k1 structs are passed to Python as bytes:
//   pubkey / xonly pubkey / ecdsa signature: 64 bytes
//   recoverable signature: 65 bytes, keypair: 96 bytes
#include <string.h>

#include "py/obj.h"
#include "py/runtime.h"
#include "py/objtuple.h"

#include "secp256k1.h"
#include "secp256k1_preallocated.h"
#include "secp256k1_extrakeys.h"
#include "secp256k1_schnorrsig.h"
#include "secp256k1_recovery.h"
#include "secp256k1_ecdh.h"

// ---------------------------------------------------------------------------
// Context: one statically allocated context, created on first use. Nothing in
// this module asks libsecp256k1 to allocate memory.

static uint8_t ctx_buf[512] __attribute__((aligned(16)));
static secp256k1_context *ctx = NULL;

static secp256k1_context *get_ctx(void) {
    if (ctx == NULL) {
        if (secp256k1_context_preallocated_size(SECP256K1_CONTEXT_NONE) > sizeof(ctx_buf)) {
            mp_raise_msg(&mp_type_RuntimeError, MP_ERROR_TEXT("secp256k1 context buffer too small"));
        }
        ctx = secp256k1_context_preallocated_create(ctx_buf, SECP256K1_CONTEXT_NONE);
    }
    return ctx;
}

// Built with USE_EXTERNAL_DEFAULT_CALLBACKS: turn libsecp256k1's illegal-argument
// and internal-error callbacks into Python exceptions instead of aborting.
void secp256k1_default_illegal_callback_fn(const char *str, void *data) {
    (void)data;
    mp_raise_msg_varg(&mp_type_ValueError, MP_ERROR_TEXT("secp256k1: %s"), str);
}

void secp256k1_default_error_callback_fn(const char *str, void *data) {
    (void)data;
    mp_raise_msg_varg(&mp_type_RuntimeError, MP_ERROR_TEXT("secp256k1: %s"), str);
}

// ---------------------------------------------------------------------------
// Helpers

static const uint8_t *buf_len(mp_obj_t o, size_t len, const char *what) {
    mp_buffer_info_t b;
    mp_get_buffer_raise(o, &b, MP_BUFFER_READ);
    if (b.len != len) {
        mp_raise_msg_varg(&mp_type_ValueError, MP_ERROR_TEXT("%s should be %d bytes long"), what, (int)len);
    }
    return b.buf;
}

static uint8_t *buf_len_rw(mp_obj_t o, size_t len, const char *what) {
    mp_buffer_info_t b;
    mp_get_buffer_raise(o, &b, MP_BUFFER_RW);
    if (b.len != len) {
        mp_raise_msg_varg(&mp_type_ValueError, MP_ERROR_TEXT("%s should be %d bytes long"), what, (int)len);
    }
    return b.buf;
}

static mp_obj_t new_bytes(const void *data, size_t len) {
    return mp_obj_new_bytes(data, len);
}

static void fail(const char *msg) {
    mp_raise_msg_varg(&mp_type_ValueError, MP_ERROR_TEXT("%s"), msg);
}

// Accept only None for embit's optional nonce_function / hashfn arguments.
static void require_none(size_t n_args, const mp_obj_t *args, size_t idx, const char *what) {
    if (n_args > idx && args[idx] != mp_const_none) {
        mp_raise_msg_varg(&mp_type_NotImplementedError, MP_ERROR_TEXT("custom %s not supported"), what);
    }
}

// ---------------------------------------------------------------------------
// Context

static mp_obj_t mod_context_randomize(size_t n_args, const mp_obj_t *args) {
    const uint8_t *seed = buf_len(args[0], 32, "Seed");
    if (!secp256k1_context_randomize(get_ctx(), seed)) {
        fail("Failed to randomize context");
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_context_randomize_obj, 1, 2, mod_context_randomize);

// ---------------------------------------------------------------------------
// Keys

static mp_obj_t mod_ec_seckey_verify(size_t n_args, const mp_obj_t *args) {
    const uint8_t *sec = buf_len(args[0], 32, "Secret");
    return mp_obj_new_bool(secp256k1_ec_seckey_verify(get_ctx(), sec));
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ec_seckey_verify_obj, 1, 2, mod_ec_seckey_verify);

static mp_obj_t mod_ec_pubkey_create(size_t n_args, const mp_obj_t *args) {
    const uint8_t *sec = buf_len(args[0], 32, "Private key");
    secp256k1_pubkey pub;
    if (!secp256k1_ec_pubkey_create(get_ctx(), &pub, sec)) {
        fail("Invalid private key");
    }
    return new_bytes(pub.data, 64);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ec_pubkey_create_obj, 1, 2, mod_ec_pubkey_create);

static mp_obj_t mod_ec_pubkey_parse(size_t n_args, const mp_obj_t *args) {
    mp_buffer_info_t b;
    mp_get_buffer_raise(args[0], &b, MP_BUFFER_READ);
    if (b.len != 33 && b.len != 65) {
        fail("Serialized pubkey should be 33 or 65 bytes long");
    }
    secp256k1_pubkey pub;
    if (!secp256k1_ec_pubkey_parse(get_ctx(), &pub, b.buf, b.len)) {
        fail("Failed parsing public key");
    }
    return new_bytes(pub.data, 64);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ec_pubkey_parse_obj, 1, 2, mod_ec_pubkey_parse);

static mp_obj_t mod_ec_pubkey_serialize(size_t n_args, const mp_obj_t *args) {
    secp256k1_pubkey pub;
    memcpy(pub.data, buf_len(args[0], 64, "Pubkey"), 64);
    mp_int_t flag = n_args > 1 ? mp_obj_get_int(args[1]) : SECP256K1_EC_COMPRESSED;
    if (flag != SECP256K1_EC_COMPRESSED && flag != SECP256K1_EC_UNCOMPRESSED) {
        fail("Invalid flag");
    }
    uint8_t out[65];
    size_t len = sizeof(out);
    if (!secp256k1_ec_pubkey_serialize(get_ctx(), out, &len, &pub, flag)) {
        fail("Failed to serialize pubkey");
    }
    return new_bytes(out, len);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ec_pubkey_serialize_obj, 1, 3, mod_ec_pubkey_serialize);

static mp_obj_t mod_ec_privkey_negate(size_t n_args, const mp_obj_t *args) {
    uint8_t sec[32];
    memcpy(sec, buf_len(args[0], 32, "Secret"), 32);
    if (!secp256k1_ec_seckey_negate(get_ctx(), sec)) {
        fail("Failed to negate secret");
    }
    mp_obj_t r = new_bytes(sec, 32);
    memset(sec, 0, sizeof(sec));
    return r;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ec_privkey_negate_obj, 1, 2, mod_ec_privkey_negate);

static mp_obj_t mod_ec_pubkey_negate(size_t n_args, const mp_obj_t *args) {
    secp256k1_pubkey pub;
    memcpy(pub.data, buf_len(args[0], 64, "Pubkey"), 64);
    if (!secp256k1_ec_pubkey_negate(get_ctx(), &pub)) {
        fail("Failed to negate pubkey");
    }
    return new_bytes(pub.data, 64);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ec_pubkey_negate_obj, 1, 2, mod_ec_pubkey_negate);

static mp_obj_t mod_ec_privkey_add(size_t n_args, const mp_obj_t *args) {
    uint8_t sec[32];
    memcpy(sec, buf_len(args[0], 32, "Secret"), 32);
    const uint8_t *tweak = buf_len(args[1], 32, "Tweak");
    if (!secp256k1_ec_seckey_tweak_add(get_ctx(), sec, tweak)) {
        memset(sec, 0, sizeof(sec));
        fail("Failed to tweak the secret");
    }
    mp_obj_t r = new_bytes(sec, 32);
    memset(sec, 0, sizeof(sec));
    return r;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ec_privkey_add_obj, 2, 3, mod_ec_privkey_add);

static mp_obj_t mod_ec_pubkey_add(size_t n_args, const mp_obj_t *args) {
    secp256k1_pubkey pub;
    memcpy(pub.data, buf_len(args[0], 64, "Public key"), 64);
    const uint8_t *tweak = buf_len(args[1], 32, "Tweak");
    if (!secp256k1_ec_pubkey_tweak_add(get_ctx(), &pub, tweak)) {
        fail("Failed to tweak the public key");
    }
    return new_bytes(pub.data, 64);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ec_pubkey_add_obj, 2, 3, mod_ec_pubkey_add);

// In-place variants (operate on a bytearray)
static mp_obj_t mod_ec_privkey_tweak_add(size_t n_args, const mp_obj_t *args) {
    uint8_t *sec = buf_len_rw(args[0], 32, "Secret");
    if (!secp256k1_ec_seckey_tweak_add(get_ctx(), sec, buf_len(args[1], 32, "Tweak"))) {
        fail("Failed to tweak the secret");
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ec_privkey_tweak_add_obj, 2, 3, mod_ec_privkey_tweak_add);

static mp_obj_t mod_ec_pubkey_tweak_add(size_t n_args, const mp_obj_t *args) {
    secp256k1_pubkey *pub = (secp256k1_pubkey *)buf_len_rw(args[0], 64, "Public key");
    if (!secp256k1_ec_pubkey_tweak_add(get_ctx(), pub, buf_len(args[1], 32, "Tweak"))) {
        fail("Failed to tweak the public key");
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ec_pubkey_tweak_add_obj, 2, 3, mod_ec_pubkey_tweak_add);

static mp_obj_t mod_ec_privkey_tweak_mul(size_t n_args, const mp_obj_t *args) {
    uint8_t *sec = buf_len_rw(args[0], 32, "Secret");
    if (!secp256k1_ec_seckey_tweak_mul(get_ctx(), sec, buf_len(args[1], 32, "Tweak"))) {
        fail("Failed to tweak the secret");
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ec_privkey_tweak_mul_obj, 2, 3, mod_ec_privkey_tweak_mul);

static mp_obj_t mod_ec_pubkey_tweak_mul(size_t n_args, const mp_obj_t *args) {
    secp256k1_pubkey *pub = (secp256k1_pubkey *)buf_len_rw(args[0], 64, "Public key");
    if (!secp256k1_ec_pubkey_tweak_mul(get_ctx(), pub, buf_len(args[1], 32, "Tweak"))) {
        fail("Failed to tweak the public key");
    }
    return mp_const_none;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ec_pubkey_tweak_mul_obj, 2, 3, mod_ec_pubkey_tweak_mul);

// ec_pubkey_combine(*pubkeys)
static mp_obj_t mod_ec_pubkey_combine(size_t n_args, const mp_obj_t *args) {
    if (n_args < 1 || n_args > 16) {
        fail("Expected 1 to 16 pubkeys");
    }
    secp256k1_pubkey keys[16];
    const secp256k1_pubkey *ptrs[16];
    for (size_t i = 0; i < n_args; i++) {
        memcpy(keys[i].data, buf_len(args[i], 64, "Pubkey"), 64);
        ptrs[i] = &keys[i];
    }
    secp256k1_pubkey out;
    if (!secp256k1_ec_pubkey_combine(get_ctx(), &out, ptrs, n_args)) {
        fail("Failed to combine pubkeys");
    }
    return new_bytes(out.data, 64);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR(mod_ec_pubkey_combine_obj, 1, mod_ec_pubkey_combine);

// ---------------------------------------------------------------------------
// ECDSA

static mp_obj_t mod_ecdsa_signature_parse_compact(size_t n_args, const mp_obj_t *args) {
    secp256k1_ecdsa_signature sig;
    if (!secp256k1_ecdsa_signature_parse_compact(get_ctx(), &sig, buf_len(args[0], 64, "Compact signature"))) {
        fail("Failed parsing compact signature");
    }
    return new_bytes(sig.data, 64);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ecdsa_signature_parse_compact_obj, 1, 2, mod_ecdsa_signature_parse_compact);

static mp_obj_t mod_ecdsa_signature_parse_der(size_t n_args, const mp_obj_t *args) {
    mp_buffer_info_t b;
    mp_get_buffer_raise(args[0], &b, MP_BUFFER_READ);
    secp256k1_ecdsa_signature sig;
    if (!secp256k1_ecdsa_signature_parse_der(get_ctx(), &sig, b.buf, b.len)) {
        fail("Failed parsing der signature");
    }
    return new_bytes(sig.data, 64);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ecdsa_signature_parse_der_obj, 1, 2, mod_ecdsa_signature_parse_der);

static mp_obj_t mod_ecdsa_signature_serialize_der(size_t n_args, const mp_obj_t *args) {
    secp256k1_ecdsa_signature sig;
    memcpy(sig.data, buf_len(args[0], 64, "Signature"), 64);
    uint8_t out[72];
    size_t len = sizeof(out);
    if (!secp256k1_ecdsa_signature_serialize_der(get_ctx(), out, &len, &sig)) {
        fail("Failed to serialize signature");
    }
    return new_bytes(out, len);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ecdsa_signature_serialize_der_obj, 1, 2, mod_ecdsa_signature_serialize_der);

static mp_obj_t mod_ecdsa_signature_serialize_compact(size_t n_args, const mp_obj_t *args) {
    secp256k1_ecdsa_signature sig;
    memcpy(sig.data, buf_len(args[0], 64, "Signature"), 64);
    uint8_t out[64];
    secp256k1_ecdsa_signature_serialize_compact(get_ctx(), out, &sig);
    return new_bytes(out, 64);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ecdsa_signature_serialize_compact_obj, 1, 2, mod_ecdsa_signature_serialize_compact);

static mp_obj_t mod_ecdsa_signature_normalize(size_t n_args, const mp_obj_t *args) {
    secp256k1_ecdsa_signature in, out;
    memcpy(in.data, buf_len(args[0], 64, "Signature"), 64);
    secp256k1_ecdsa_signature_normalize(get_ctx(), &out, &in);
    return new_bytes(out.data, 64);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ecdsa_signature_normalize_obj, 1, 2, mod_ecdsa_signature_normalize);

static mp_obj_t mod_ecdsa_verify(size_t n_args, const mp_obj_t *args) {
    secp256k1_ecdsa_signature sig;
    secp256k1_pubkey pub;
    memcpy(sig.data, buf_len(args[0], 64, "Signature"), 64);
    const uint8_t *msg = buf_len(args[1], 32, "Message");
    memcpy(pub.data, buf_len(args[2], 64, "Public key"), 64);
    return mp_obj_new_bool(secp256k1_ecdsa_verify(get_ctx(), &sig, msg, &pub));
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ecdsa_verify_obj, 3, 4, mod_ecdsa_verify);

// ecdsa_sign(msg, secret, nonce_function=None, extra_data=None)
// RFC6979 nonces; extra_data (32 bytes) is mixed in, which embit uses for low-R grinding.
static mp_obj_t mod_ecdsa_sign(size_t n_args, const mp_obj_t *args) {
    const uint8_t *msg = buf_len(args[0], 32, "Message");
    const uint8_t *sec = buf_len(args[1], 32, "Secret key");
    require_none(n_args, args, 2, "nonce_function");
    const uint8_t *extra = NULL;
    if (n_args > 3 && args[3] != mp_const_none) {
        extra = buf_len(args[3], 32, "Extra data");
    }
    secp256k1_ecdsa_signature sig;
    if (!secp256k1_ecdsa_sign(get_ctx(), &sig, msg, sec, secp256k1_nonce_function_rfc6979, extra)) {
        fail("Failed to sign");
    }
    return new_bytes(sig.data, 64);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ecdsa_sign_obj, 2, 5, mod_ecdsa_sign);

// ---------------------------------------------------------------------------
// Recoverable ECDSA

static mp_obj_t mod_ecdsa_sign_recoverable(size_t n_args, const mp_obj_t *args) {
    const uint8_t *msg = buf_len(args[0], 32, "Message");
    const uint8_t *sec = buf_len(args[1], 32, "Secret key");
    secp256k1_ecdsa_recoverable_signature sig;
    if (!secp256k1_ecdsa_sign_recoverable(get_ctx(), &sig, msg, sec, NULL, NULL)) {
        fail("Failed to sign");
    }
    return new_bytes(sig.data, 65);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ecdsa_sign_recoverable_obj, 2, 3, mod_ecdsa_sign_recoverable);

static mp_obj_t mod_ecdsa_recoverable_signature_serialize_compact(size_t n_args, const mp_obj_t *args) {
    secp256k1_ecdsa_recoverable_signature sig;
    memcpy(sig.data, buf_len(args[0], 65, "Recoverable signature"), 65);
    uint8_t out[64];
    int recid;
    secp256k1_ecdsa_recoverable_signature_serialize_compact(get_ctx(), out, &recid, &sig);
    mp_obj_t t[2] = { new_bytes(out, 64), MP_OBJ_NEW_SMALL_INT(recid) };
    return mp_obj_new_tuple(2, t);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ecdsa_recoverable_signature_serialize_compact_obj, 1, 2, mod_ecdsa_recoverable_signature_serialize_compact);

static mp_obj_t mod_ecdsa_recoverable_signature_parse_compact(size_t n_args, const mp_obj_t *args) {
    const uint8_t *compact = buf_len(args[0], 64, "Signature");
    mp_int_t recid = mp_obj_get_int(args[1]);
    if (recid < 0 || recid > 3) {
        fail("Failed parsing compact signature");
    }
    secp256k1_ecdsa_recoverable_signature sig;
    if (!secp256k1_ecdsa_recoverable_signature_parse_compact(get_ctx(), &sig, compact, recid)) {
        fail("Failed parsing compact signature");
    }
    return new_bytes(sig.data, 65);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ecdsa_recoverable_signature_parse_compact_obj, 2, 3, mod_ecdsa_recoverable_signature_parse_compact);

static mp_obj_t mod_ecdsa_recoverable_signature_convert(size_t n_args, const mp_obj_t *args) {
    secp256k1_ecdsa_recoverable_signature in;
    memcpy(in.data, buf_len(args[0], 65, "Recoverable signature"), 65);
    secp256k1_ecdsa_signature out;
    secp256k1_ecdsa_recoverable_signature_convert(get_ctx(), &out, &in);
    return new_bytes(out.data, 64);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ecdsa_recoverable_signature_convert_obj, 1, 2, mod_ecdsa_recoverable_signature_convert);

static mp_obj_t mod_ecdsa_recover(size_t n_args, const mp_obj_t *args) {
    secp256k1_ecdsa_recoverable_signature sig;
    memcpy(sig.data, buf_len(args[0], 65, "Recoverable signature"), 65);
    const uint8_t *msg = buf_len(args[1], 32, "Message");
    secp256k1_pubkey pub;
    if (!secp256k1_ecdsa_recover(get_ctx(), &pub, &sig, msg)) {
        fail("Failed to recover public key");
    }
    return new_bytes(pub.data, 64);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ecdsa_recover_obj, 2, 3, mod_ecdsa_recover);

// ---------------------------------------------------------------------------
// Schnorr / x-only (BIP340)

// Returns (xonly_pubkey, parity)
static mp_obj_t mod_xonly_pubkey_from_pubkey(size_t n_args, const mp_obj_t *args) {
    secp256k1_pubkey pub;
    memcpy(pub.data, buf_len(args[0], 64, "Pubkey"), 64);
    secp256k1_xonly_pubkey xonly;
    int parity;
    if (!secp256k1_xonly_pubkey_from_pubkey(get_ctx(), &xonly, &parity, &pub)) {
        fail("Failed to convert pubkey");
    }
    mp_obj_t t[2] = { new_bytes(xonly.data, 64), mp_obj_new_bool(parity) };
    return mp_obj_new_tuple(2, t);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_xonly_pubkey_from_pubkey_obj, 1, 2, mod_xonly_pubkey_from_pubkey);

static mp_obj_t mod_keypair_create(size_t n_args, const mp_obj_t *args) {
    secp256k1_keypair kp;
    if (!secp256k1_keypair_create(get_ctx(), &kp, buf_len(args[0], 32, "Secret"))) {
        fail("Failed to create keypair");
    }
    mp_obj_t r = new_bytes(kp.data, 96);
    memset(&kp, 0, sizeof(kp));
    return r;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_keypair_create_obj, 1, 2, mod_keypair_create);

// schnorrsig_sign(msg, secret_or_keypair, nonce_function=None, extra_data=None)
// extra_data is BIP340 auxiliary randomness (32 bytes); None signs without it.
static mp_obj_t mod_schnorrsig_sign(size_t n_args, const mp_obj_t *args) {
    const uint8_t *msg = buf_len(args[0], 32, "Message");
    mp_buffer_info_t kb;
    mp_get_buffer_raise(args[1], &kb, MP_BUFFER_READ);
    require_none(n_args, args, 2, "nonce_function");
    const uint8_t *aux = NULL;
    if (n_args > 3 && args[3] != mp_const_none) {
        aux = buf_len(args[3], 32, "Extra data");
    }
    secp256k1_keypair kp;
    if (kb.len == 32) {
        if (!secp256k1_keypair_create(get_ctx(), &kp, kb.buf)) {
            fail("Failed to create keypair");
        }
    } else if (kb.len == 96) {
        memcpy(kp.data, kb.buf, 96);
    } else {
        fail("Keypair should be 96 bytes long");
    }
    uint8_t sig[64];
    int ok = secp256k1_schnorrsig_sign32(get_ctx(), sig, msg, &kp, aux);
    memset(&kp, 0, sizeof(kp));
    if (!ok) {
        fail("Failed to sign");
    }
    return new_bytes(sig, 64);
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_schnorrsig_sign_obj, 2, 5, mod_schnorrsig_sign);

static mp_obj_t mod_schnorrsig_verify(size_t n_args, const mp_obj_t *args) {
    const uint8_t *sig = buf_len(args[0], 64, "Signature");
    const uint8_t *msg = buf_len(args[1], 32, "Message");
    secp256k1_xonly_pubkey pub;
    memcpy(pub.data, buf_len(args[2], 64, "Public key"), 64);
    return mp_obj_new_bool(secp256k1_schnorrsig_verify(get_ctx(), sig, msg, 32, &pub));
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_schnorrsig_verify_obj, 3, 4, mod_schnorrsig_verify);

// ---------------------------------------------------------------------------
// ECDH: ecdh(pubkey, secret, hashfn=None, data=None) -> sha256 of compressed point

static mp_obj_t mod_ecdh(size_t n_args, const mp_obj_t *args) {
    secp256k1_pubkey pub;
    memcpy(pub.data, buf_len(args[0], 64, "Pubkey"), 64);
    const uint8_t *sec = buf_len(args[1], 32, "Secret");
    require_none(n_args, args, 2, "hashfn");
    uint8_t out[32];
    if (!secp256k1_ecdh(get_ctx(), out, &pub, sec, NULL, NULL)) {
        fail("Failed to compute ECDH");
    }
    mp_obj_t r = new_bytes(out, 32);
    memset(out, 0, sizeof(out));
    return r;
}
static MP_DEFINE_CONST_FUN_OBJ_VAR_BETWEEN(mod_ecdh_obj, 2, 5, mod_ecdh);

// ---------------------------------------------------------------------------

static const mp_rom_map_elem_t secp256k1_module_globals_table[] = {
    { MP_ROM_QSTR(MP_QSTR___name__), MP_ROM_QSTR(MP_QSTR_secp256k1) },
    { MP_ROM_QSTR(MP_QSTR_EC_COMPRESSED), MP_ROM_INT(SECP256K1_EC_COMPRESSED) },
    { MP_ROM_QSTR(MP_QSTR_EC_UNCOMPRESSED), MP_ROM_INT(SECP256K1_EC_UNCOMPRESSED) },
    { MP_ROM_QSTR(MP_QSTR_context_randomize), MP_ROM_PTR(&mod_context_randomize_obj) },
    { MP_ROM_QSTR(MP_QSTR_ec_seckey_verify), MP_ROM_PTR(&mod_ec_seckey_verify_obj) },
    { MP_ROM_QSTR(MP_QSTR_ec_pubkey_create), MP_ROM_PTR(&mod_ec_pubkey_create_obj) },
    { MP_ROM_QSTR(MP_QSTR_ec_pubkey_parse), MP_ROM_PTR(&mod_ec_pubkey_parse_obj) },
    { MP_ROM_QSTR(MP_QSTR_ec_pubkey_serialize), MP_ROM_PTR(&mod_ec_pubkey_serialize_obj) },
    { MP_ROM_QSTR(MP_QSTR_ec_privkey_negate), MP_ROM_PTR(&mod_ec_privkey_negate_obj) },
    { MP_ROM_QSTR(MP_QSTR_ec_pubkey_negate), MP_ROM_PTR(&mod_ec_pubkey_negate_obj) },
    { MP_ROM_QSTR(MP_QSTR_ec_privkey_add), MP_ROM_PTR(&mod_ec_privkey_add_obj) },
    { MP_ROM_QSTR(MP_QSTR_ec_pubkey_add), MP_ROM_PTR(&mod_ec_pubkey_add_obj) },
    { MP_ROM_QSTR(MP_QSTR_ec_privkey_tweak_add), MP_ROM_PTR(&mod_ec_privkey_tweak_add_obj) },
    { MP_ROM_QSTR(MP_QSTR_ec_pubkey_tweak_add), MP_ROM_PTR(&mod_ec_pubkey_tweak_add_obj) },
    { MP_ROM_QSTR(MP_QSTR_ec_privkey_tweak_mul), MP_ROM_PTR(&mod_ec_privkey_tweak_mul_obj) },
    { MP_ROM_QSTR(MP_QSTR_ec_pubkey_tweak_mul), MP_ROM_PTR(&mod_ec_pubkey_tweak_mul_obj) },
    { MP_ROM_QSTR(MP_QSTR_ec_pubkey_combine), MP_ROM_PTR(&mod_ec_pubkey_combine_obj) },
    { MP_ROM_QSTR(MP_QSTR_ecdsa_signature_parse_compact), MP_ROM_PTR(&mod_ecdsa_signature_parse_compact_obj) },
    { MP_ROM_QSTR(MP_QSTR_ecdsa_signature_parse_der), MP_ROM_PTR(&mod_ecdsa_signature_parse_der_obj) },
    { MP_ROM_QSTR(MP_QSTR_ecdsa_signature_serialize_der), MP_ROM_PTR(&mod_ecdsa_signature_serialize_der_obj) },
    { MP_ROM_QSTR(MP_QSTR_ecdsa_signature_serialize_compact), MP_ROM_PTR(&mod_ecdsa_signature_serialize_compact_obj) },
    { MP_ROM_QSTR(MP_QSTR_ecdsa_signature_normalize), MP_ROM_PTR(&mod_ecdsa_signature_normalize_obj) },
    { MP_ROM_QSTR(MP_QSTR_ecdsa_verify), MP_ROM_PTR(&mod_ecdsa_verify_obj) },
    { MP_ROM_QSTR(MP_QSTR_ecdsa_sign), MP_ROM_PTR(&mod_ecdsa_sign_obj) },
    { MP_ROM_QSTR(MP_QSTR_ecdsa_sign_recoverable), MP_ROM_PTR(&mod_ecdsa_sign_recoverable_obj) },
    { MP_ROM_QSTR(MP_QSTR_ecdsa_recoverable_signature_serialize_compact), MP_ROM_PTR(&mod_ecdsa_recoverable_signature_serialize_compact_obj) },
    { MP_ROM_QSTR(MP_QSTR_ecdsa_recoverable_signature_parse_compact), MP_ROM_PTR(&mod_ecdsa_recoverable_signature_parse_compact_obj) },
    { MP_ROM_QSTR(MP_QSTR_ecdsa_recoverable_signature_convert), MP_ROM_PTR(&mod_ecdsa_recoverable_signature_convert_obj) },
    { MP_ROM_QSTR(MP_QSTR_ecdsa_recover), MP_ROM_PTR(&mod_ecdsa_recover_obj) },
    { MP_ROM_QSTR(MP_QSTR_xonly_pubkey_from_pubkey), MP_ROM_PTR(&mod_xonly_pubkey_from_pubkey_obj) },
    { MP_ROM_QSTR(MP_QSTR_keypair_create), MP_ROM_PTR(&mod_keypair_create_obj) },
    { MP_ROM_QSTR(MP_QSTR_schnorrsig_sign), MP_ROM_PTR(&mod_schnorrsig_sign_obj) },
    { MP_ROM_QSTR(MP_QSTR_schnorrsig_verify), MP_ROM_PTR(&mod_schnorrsig_verify_obj) },
    { MP_ROM_QSTR(MP_QSTR_ecdh), MP_ROM_PTR(&mod_ecdh_obj) },
};
static MP_DEFINE_CONST_DICT(secp256k1_module_globals, secp256k1_module_globals_table);

const mp_obj_module_t secp256k1_user_cmodule = {
    .base = { &mp_type_module },
    .globals = (mp_obj_dict_t *)&secp256k1_module_globals,
};
MP_REGISTER_MODULE(MP_QSTR_secp256k1, secp256k1_user_cmodule);

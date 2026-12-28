# PSBT review and signing: SeedSigner's psbt_views (select seed, overview, math,
# recipients, change, OP_RETURN, finalize, signed QR) on the earlier app's lean parser
# (change = outputs whose script we re-derive from our own key; anything else is shown
# as a recipient, so a forged change label can't hide an output).
# TEST USE ONLY - not reviewed for real funds.
import gc
from binascii import hexlify

from embit import script
from embit.psbt import PSBT, CompressMode
from embit.networks import NETWORKS
from seedsigner.gui.screens.screen import ButtonOption, WarningScreen, DireWarningScreen
from seedsigner.gui.components import SeedSignerIconConstants as Icons
from seedsigner.models.settings import SettingsConstants as SC
from ssapp import BACK, Home, forget, SHIELD

_HARD = 0x80000000


class PSBTReviewError(Exception):
    pass


def network_of(psbt):
    """Network from the coin type of our derivation paths; default mainnet."""
    for scope in list(psbt.inputs) + list(psbt.outputs):
        ders = list(scope.bip32_derivations.values())
        ders += [d for _, d in scope.taproot_bip32_derivations.values()]
        for der in ders:
            if len(der.derivation) >= 2:
                return NETWORKS["test"] if der.derivation[1] == _HARD + 1 else NETWORKS["main"]
    return NETWORKS["main"]


def has_matching_input_fingerprint(psbt, seed):
    fp = bytes.fromhex(seed.get_fingerprint())
    for inp in psbt.inputs:
        for der in inp.bip32_derivations.values():
            if der.fingerprint == fp:
                return True
        for _, der in inp.taproot_bip32_derivations.values():
            if der.fingerprint == fp:
                return True
    return False


def _path_str(derivation):
    return "m/" + "/".join(("%dh" % (i - _HARD)) if i >= _HARD else str(i) for i in derivation)


def _our_script(scope, root, fp):
    """(script, derivation) if scope belongs to our wallet, verified by deriving the key."""
    for pub, der in scope.bip32_derivations.items():
        if der.fingerprint != fp:
            continue
        key = root.derive(der.derivation)
        if key.get_public_key().sec() != pub.sec():
            raise PSBTReviewError("derivation path doesn't match its key")
        purpose = der.derivation[0] if der.derivation else 0
        if purpose == _HARD + 49:
            return script.p2sh(script.p2wpkh(key)), der.derivation
        return script.p2wpkh(key), der.derivation
    for pub, (_leafs, der) in scope.taproot_bip32_derivations.items():
        if der.fingerprint != fp:
            continue
        key = root.derive(der.derivation)
        if key.xonly() != pub.xonly():
            raise PSBTReviewError("derivation path doesn't match its key")
        return script.p2tr(key), der.derivation
    return None, None


class Summary:
    """The numbers SeedSigner's PSBTParser provides to the review screens."""

    def __init__(self, psbt, root):
        fp = root.my_fingerprint
        self.fingerprint = hexlify(fp).decode()
        net = network_of(psbt)
        self.net = net
        self.input_amount = 0
        ours = 0
        for i, inp in enumerate(psbt.inputs):
            try:
                utxo = psbt.utxo(i)
            except Exception:
                raise PSBTReviewError("input %d is missing its previous output" % i)
            self.input_amount += utxo.value
            mine, _ = _our_script(inp, root, fp)
            if mine is not None:
                if mine.data != utxo.script_pubkey.data:
                    raise PSBTReviewError("input %d script doesn't match our key" % i)
                ours += 1
        if ours == 0:
            raise PSBTReviewError("no inputs belong to this seed")
        self.num_inputs = len(psbt.inputs)
        self.destination_addresses, self.destination_amounts = [], []
        self.change_data = []   # dicts like PSBTParser.change_data
        self.op_return_data = None
        total_out = 0
        for out in psbt.outputs:
            total_out += out.value
            data = out.script_pubkey.data
            if data and data[0] == 0x6A:  # OP_RETURN
                self.op_return_data = _op_return_payload(data)
                continue
            addr = out.script_pubkey.address(net)
            mine, der = _our_script(out, root, fp)
            if mine is not None and mine.data == data:
                self.change_data.append({"address": addr, "amount": out.value,
                                         "fingerprint": [self.fingerprint], "derivation_path": [_path_str(der)]})
            else:
                self.destination_addresses.append(addr)
                self.destination_amounts.append(out.value)
        self.fee_amount = self.input_amount - total_out
        if self.fee_amount < 0:
            raise PSBTReviewError("outputs exceed inputs")
        self.spend_amount = sum(self.destination_amounts)
        self.change_amount = sum(c["amount"] for c in self.change_data)
        self.num_destinations = len(self.destination_addresses)
        self.num_change_outputs = len(self.change_data)


def _op_return_payload(data):
    # OP_RETURN <push>: skip the opcode and the push length byte(s)
    i = 1
    if i < len(data):
        op = data[i]
        if op == 0x4C:
            i += 2
        elif op == 0x4D:
            i += 3
        elif op <= 0x4B:
            i += 1
    return bytes(data[i:])


def review_and_sign(app, raw, seed=None):
    """ScanView -> PSBTSelectSeedView -> overview ... -> signed QR."""
    if SHIELD:
        from shsi import psbt as shield_psbt
        return shield_psbt.review_and_sign(app, raw, seed)
    from ssapp import seeds as SD
    psbt = PSBT.parse(raw)
    raw = None
    gc.collect()
    if seed is None or not has_matching_input_fingerprint(psbt, seed):
        seed = SD.select_seed(app, "Select Signer", psbt=psbt)
        if seed is None:
            return
    root = seed.root()
    try:
        s = Summary(psbt, root)
    except PSBTReviewError as e:
        app.error(title="Transaction Error", status_headline="Unsupported transaction", text=str(e))
    gc.collect()
    if not _review(app, s):
        return
    # PSBTFinalizeView
    from seedsigner.gui.screens.psbt_screens import PSBTFinalizeScreen
    if app.run_screen(PSBTFinalizeScreen, button_data=[ButtonOption("Approve transaction")]) == BACK:
        return review_and_sign(app, psbt.serialize(), seed)
    n = psbt.sign_with(root)
    root = None
    if n == 0:
        # PSBTSigningErrorView
        app.run_screen(WarningScreen, title="Transaction Error", status_icon_name=Icons.WARNING,
                       status_headline="Signing Failed", text="Signing with this seed did not add a valid signature.",
                       button_data=[ButtonOption("Select different seed")])
        raise Home()
    for inp in psbt.inputs:
        inp.clear_metadata(CompressMode.CLEAR_ALL)
    for out in psbt.outputs:
        out.clear_metadata(CompressMode.CLEAR_ALL)
    signed = psbt.serialize()
    psbt = None
    gc.collect()
    show_signed_qr(app, signed)
    raise Home()


def _review(app, s):
    """Overview -> (warnings) -> math -> recipients -> change -> OP_RETURN. Back steps
    through the pages; returns True to go on to the finalize screen."""
    from seedsigner.gui.screens import psbt_screens as P
    pages = ["overview", "math"] + [("send", i) for i in range(s.num_destinations)]
    pages += [("change", i) for i in range(s.num_change_outputs)]
    if s.op_return_data:
        pages.append("op_return")
    i = 0
    while i < len(pages):
        p = pages[i]
        if p == "overview":
            n_change = n_self = 0
            for c in s.change_data:
                if c["derivation_path"][0].split("/")[-2] == "1":
                    n_change += 1
                else:
                    n_self += 1
            r = app.run_screen(P.PSBTOverviewScreen, spend_amount=s.spend_amount, change_amount=s.change_amount,
                               fee_amount=s.fee_amount, num_inputs=s.num_inputs, num_self_transfer_outputs=n_self,
                               num_change_outputs=n_change, destination_addresses=s.destination_addresses,
                               has_op_return=s.op_return_data is not None)
            if r == BACK:
                return False
            if s.change_amount == 0:
                # PSBTNoChangeWarningView
                if app.run_screen(WarningScreen, status_headline="Full Spend!",
                                  text="This transaction spends its entire input value. No change is coming back to your wallet.",
                                  button_data=[ButtonOption("Continue")]) == BACK:
                    continue
        elif p == "math":
            r = app.run_screen(P.PSBTMathScreen, input_amount=s.input_amount, num_inputs=s.num_inputs,
                               spend_amount=s.spend_amount, num_recipients=s.num_destinations,
                               fee_amount=s.fee_amount, change_amount=s.change_amount)
        elif p == "op_return":
            r = app.run_screen(P.PSBTOpReturnScreen, title="OP_RETURN", button_data=[ButtonOption("Next")],
                               op_return_data=s.op_return_data)
        elif p[0] == "send":
            k = p[1]
            title = "Will Send"
            if s.num_destinations > 1:
                title += " (#{})".format(k + 1)
            button = ButtonOption("Next recipient") if k < s.num_destinations - 1 else ButtonOption("Next")
            r = app.run_screen(P.PSBTAddressDetailsScreen, title=title, button_data=[button],
                               address=s.destination_addresses[k], amount=s.destination_amounts[k])
        else:
            c = s.change_data[p[1]]
            derivation_path = c["derivation_path"][0]
            is_change = int(derivation_path.split("/")[-2]) == 1
            r = app.run_screen(P.PSBTChangeDetailsScreen, title="Your Change" if is_change else "Self-Transfer",
                               button_data=[ButtonOption("Next")], address=c["address"], amount=c["amount"],
                               is_multisig=False, fingerprint=s.fingerprint, derivation_path=derivation_path,
                               is_change_derivation_path=is_change,
                               derivation_path_addr_index=int(derivation_path.split("/")[-1]),
                               is_change_addr_verified=True)
        i += -1 if r == BACK else 1
        if i < 0:
            return False
    return True


class _Signed:
    """What SeedSigner's UrPsbtQrEncoder reads from its psbt argument."""
    def __init__(self, raw):
        self._raw = raw

    def serialize(self):
        return self._raw


def show_signed_qr(app, signed):
    """PSBTSignedQRDisplayView with SeedSigner's UrPsbtQrEncoder (loaded just for this)."""
    from seedsigner.gui.screens.screen import QRDisplayScreen
    from ssapp.scan import _speed_up_ur
    from seedsigner.models.encode_qr import UrPsbtQrEncoder
    try:
        enc = UrPsbtQrEncoder(psbt=_Signed(signed), qr_density=app.setting(SC.SETTING__QR_DENSITY))
        app.run_screen(QRDisplayScreen, qr_encoder=enc)
    finally:
        enc = UrPsbtQrEncoder = None
        forget("seedsigner.models.encode_qr", "urtypes", "seedsigner.helpers.ur2")

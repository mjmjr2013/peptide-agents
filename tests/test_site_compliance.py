"""
Research-use compliance on the website — 2026-11-29.

Jordan: "stronger kind of disclosures and compliance warnings that this is only for research
use. So when someone first lands on the page, there needs to be an attestation that they
need to check saying that's for research use only, and they also need to enter their date
of birth and confirm they're over 21 ... even a signature thing at the end of the checkout
as well. So we want all that to be very strong and buttoned up." And: the checkout should
"follow the same color scheme as the rest of the website".

These pin the pieces so a later edit cannot quietly drop one:
  * the entry gate (src/js/lib/gate.js) on every page but the policy pages: date of birth
    (21+), "I am 21", "research use only", terms; remembered 30 days;
  * the checkout's research use agreement: date of birth, five required statements, the
    shipping name typed as an e-signature and a drawn signature, all recorded on the order
    (card payload) and summarised in the WhatsApp hand-off;
  * the dark checkout and order pages; the footer's research-use block.

Run:  python3 -m pytest tests/test_site_compliance.py -q
"""
from __future__ import annotations

import re
from pathlib import Path

SITE = Path(__file__).resolve().parent.parent / "website"
GATE = (SITE / "src" / "js" / "lib" / "gate.js").read_text()
BOOT = (SITE / "src" / "js" / "lib" / "boot.js").read_text()
CHECKOUT = (SITE / "checkout" / "index.html").read_text()
CHECKOUT_JS = (SITE / "src" / "js" / "pages" / "checkout.js").read_text()
FOOTER = (SITE / "src" / "partials" / "footer.html").read_text()

ATTESTATIONS = ["att_age21", "att_ruo", "att_not_drug", "att_responsible", "att_terms"]


# ── the entry gate ───────────────────────────────────────────────────────────
def test_every_page_boots_the_gate():
    assert "import { initGate } from './gate.js';" in BOOT and "initGate();" in BOOT
    assert "import '../../styles/gate.css';" in BOOT


def test_the_gate_asks_for_a_21_plus_date_of_birth_and_three_confirmations():
    assert "export const MIN_AGE = 21;" in GATE
    assert "const REMEMBER_DAYS = 30;" in GATE
    for part in ('data-dob="m"', 'data-dob="d"', 'data-dob="y"'):
        assert part in GATE
    for key in ("age21", "ruo", "terms"):
        assert f"check('{key}'" in GATE
    assert "Research use only" in GATE and "not for human or animal use" in GATE
    assert "I don't meet these" in GATE and "Access restricted" in GATE
    # entering needs the date of birth AND every box
    assert "if (!dobOk || checks.some((c) => !c.checked)) return;" in GATE
    assert "ageOn(dt) >= MIN_AGE" in GATE


def test_only_the_policy_pages_skip_the_gate():
    """The terms have to be readable before they are agreed to; nothing else is open."""
    assert "const OPEN_PAGES = new Set(['legal']);" in GATE
    for page in ("terms.html", "privacy.html", "shipping.html", "refunds.html"):
        assert 'data-page="legal"' in (SITE / page).read_text(), page
    for page in ("index.html", "shop/index.html", "studio/index.html", "checkout/index.html"):
        assert 'data-page="legal"' not in (SITE / page).read_text(), page


# ── the checkout's research use agreement ────────────────────────────────────
def test_checkout_requires_dob_every_statement_and_both_signatures():
    for name in ("dob_m", "dob_d", "dob_y", *ATTESTATIONS, "sig_name"):
        assert re.search(rf'name="{name}"[^>]*\brequired\b', CHECKOUT), f"{name} must be required"
    assert "data-sig-pad" in CHECKOUT and "Research use agreement" in CHECKOUT
    assert 'name="ack"' not in CHECKOUT, "the old single checkbox is replaced by the agreement"
    # date of birth and the drawn signature are checked on submit, the name against shipping
    assert "if (!checkDob() && !first)" in CHECKOUT_JS and "if (!checkSig() && !first)" in CHECKOUT_JS
    assert "normName(v) === shippingName()" in CHECKOUT_JS


def test_the_agreement_is_recorded_with_the_order():
    for key in ("dob:", "age21:", "researchUseOnly:", "notDrugNotForHumanUse:", "qualifiedAndResponsible:",
                "terms:", "signatureName:", "signedAt:", "gateConfirmedAt:"):
        assert key in CHECKOUT_JS, key
    assert "acknowledged: { ...info.attestation, signatureImage: sig.toDataURL() }" in CHECKOUT_JS
    assert "Research use agreement: I am ${MIN_AGE}+" in CHECKOUT_JS and "E-signed by" in CHECKOUT_JS
    # statements and signature are never pre-filled from a previous visit
    assert "/^(att_|sig_)/.test(el.name)" in CHECKOUT_JS


# ── colours and disclosures ──────────────────────────────────────────────────
def test_checkout_and_order_pages_are_dark_like_the_rest():
    assert 'class="co-page is-dark-page"' in CHECKOUT and 'class="co dark" data-theme="dark"' in CHECKOUT
    order = (SITE / "order" / "index.html").read_text()
    assert 'class="is-dark-page"' in order and 'data-theme="dark"' in order
    assert "/img/mark-white.png" in (SITE / "src" / "partials" / "header-checkout.html").read_text()


def test_research_use_is_spelled_out_everywhere():
    assert "Research use only · 21+" in FOOTER
    for line in ("Buyers must be 21 or older", "Not for human or animal use of any kind",
                 "have not been evaluated or approved by the FDA"):
        assert line in FOOTER, line
    assert "For laboratory research use only." in CHECKOUT and "Buyers must be 21+" in CHECKOUT


def test_the_built_site_has_the_gate_and_the_agreement():
    built = "".join(p.read_text(encoding="utf-8") for p in (SITE / "public" / "assets").glob("*.js"))
    assert "Laboratory access" in built and "nl.gate.v1" in built
    built_checkout = (SITE / "public" / "checkout" / "index.html").read_text()
    assert "Research use agreement" in built_checkout and "data-sig-pad" in built_checkout

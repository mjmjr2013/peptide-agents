from __future__ import annotations
"""
White-label stickers — the customer's own label on the vials they buy from us.

THE RATE CARD (Jordan, 2026-11-29). One card for WhatsApp (Lily) and the website alike.
It replaces Daniel's 2026-08-17 card, which is kept below as CARD_2026_08_17 so the
move is on the record (tests/test_white_label.py pins both).

  * Labels WITH the peptides they go on: one label per vial bought, ten per kit. This is
    the deal we push. Since 2026-11-29 (later the same day) we do NOT apply them: the
    labels ship SEPARATELY, free, about 16 days after the proof, so the peptides are not
    held back (Jordan: "we want the peptides to get to them fast"). Applying them in-house
    waits until we have our own printer.
  * Labels ON THEIR OWN (Jordan, later the same day — he reversed "no label-only
    orders"): printed and shipped to the customer unapplied, for their own vials, at
    LABELS_ONLY_MULTIPLIER (2x) the card rate on the same tiers — $1.00 / $0.80 / $0.60 /
    $0.40 / $0.20 — with no minimum either. Shipping is the normal US flat rate
    (core/shipping.py: $15 standard / $30 overnight); they ship once printed.
  * No minimum, and no per-design pricing: product, strength, wording and QR code make
    no difference to the price.
  * ONE rate covers every label on the order, chosen by the order's TOTAL label count
    (applied and labels-only together), and that rate applies to all of them; labels
    bought on their own pay double it (volume pricing, as the old card did):
        1 - 500 labels      $0.50 each
        501 - 1,000         $0.40
        1,001 - 2,000       $0.30
        2,001 - 5,000       $0.20
        5,001 and up        $0.10   (no cap)
  * No repeat discount — the 2026-08-17 card's half-price reprints are gone.

Lily has ZERO discount authority on these numbers — she quotes the table and the CODE
computes the figure, the same way payment instructions are code-generated. Anything
below table rate is a human-approved deal that arrives as a promo code (see core.deals).
"""

LABELS_PER_KIT = 10

# (min labels on the order, max inclusive or None, rate per label)
TIERS: list[tuple[int, int | None, float]] = [
    (1, 500, 0.50),
    (501, 1000, 0.40),
    (1001, 2000, 0.30),
    (2001, 5000, 0.20),
    (5001, None, 0.10),
]

# Labels bought WITHOUT the peptides they go on cost this many times the card rate
# (Jordan, 2026-11-29: "Double" — $1.00 down to $0.20 on the same tiers). The tier is
# still set by every label on the order.
LABELS_ONLY_MULTIPLIER = 2

# How many stickers of each design the factory is asked to print, at least — its print
# run. Since 2026-11-29 customers are NOT charged for it (there is no customer minimum);
# it only sizes the label job emailed by core/factory.py.
FACTORY_MIN_PER_DESIGN = 100

# The superseded card, for the record: tier by stickers PER DESIGN (product + mg),
# minimum 100 per design, reprints of a design we hold at half price.
CARD_2026_08_17 = {
    "min_per_design": 100,
    "tiers": [(100, 249, 0.40), (250, 499, 0.32), (500, 999, 0.25), (1000, None, 0.20)],
    "repeat_multiplier": 0.5,
}


class WhiteLabelError(ValueError):
    """Raised when a request cannot be quoted (e.g. an order with no labels)."""


def labels_for_kits(kits: int) -> int:
    """Labels on `kits` kits: one per vial."""
    return int(kits) * LABELS_PER_KIT


def rate_for(total_labels: int) -> float:
    """Per-label rate for an order carrying `total_labels` labels in all."""
    n = int(total_labels)
    if n < 1:
        raise WhiteLabelError(f"a label order needs at least one label (got {n})")
    for low, high, rate in TIERS:
        if n >= low and (high is None or n <= high):
            return rate
    raise WhiteLabelError(f"no tier matches {n}")  # unreachable: last tier is open-ended


def label_fee(total_labels: int) -> float:
    """What an order pays for its labels: every label at the order's rate."""
    n = int(total_labels)
    return 0.0 if n == 0 else round(n * rate_for(n), 2)


def quote(total_labels: int) -> dict:
    """The label line of an order, from the TOTAL labels on it (every design together)."""
    n = int(total_labels)
    rate = rate_for(n)
    return {"labels": n, "rate": rate, "total": round(n * rate, 2)}


def labels_only_rate(total_labels: int) -> float:
    """Per-label rate for labels bought WITHOUT the peptides they go on, on an order
    carrying `total_labels` labels in all (applied and labels-only together)."""
    return round(rate_for(total_labels) * LABELS_ONLY_MULTIPLIER, 2)


def quote_order(applied_labels: int, labels_only: int = 0) -> dict:
    """Both kinds of label on one order: `applied_labels` go on vials bought from us
    (card rate; the labels ship separately, free), `labels_only` are printed and shipped on their own
    (double). ONE tier for the whole order, from every label on it."""
    a, b = int(applied_labels), int(labels_only)
    rate = rate_for(a + b)
    only = round(rate * LABELS_ONLY_MULTIPLIER, 2)
    return {"labels": a + b, "applied": a, "labels_only": b, "rate": rate,
            "labels_only_rate": only, "total": round(a * rate + b * only, 2)}


def table_text() -> str:
    """The rate card, for injecting into Lily's prompt so she can explain it verbatim.
    She must NEVER discount these numbers."""
    rows = []
    for low, high, rate in TIERS:
        band = (f"up to {high:,}" if low <= 1 else f"{low:,}-{high:,}" if high else f"{low:,} or more")
        rows.append(f"    {band} labels on the order: ${rate:.2f} per label")
    return (
        "WHITE LABEL (the customer's own label on the vials) — quote EXACTLY these rates, never discount:\n"
        f"  FOR VIALS THEY BUY FROM US — the best deal: one label per vial, {LABELS_PER_KIT} per kit, "
        f"and the labels ship free. There is NO minimum.\n"
        "  Every product, strength and design costs the same: ONE price per label for the whole\n"
        "  order, set by how many labels are on it, and that price applies to every label:\n"
        + "\n".join(rows) + "\n"
        "  For example, 510 labels on an order are $0.40 each. There is no reprint discount.\n"
        "  LABELS ON THEIR OWN (for the customer's own vials): we print them and ship them\n"
        "  unapplied, at DOUBLE the rate on the same tiers — "
        + " / ".join(f"${r * LABELS_ONLY_MULTIPLIER:.2f}" for _lo, _hi, r in TIERS)
        + " per label — also with NO minimum. Every label on the order counts toward the tier.\n"
        "  You do NOT state a total yourself — the system calculates and sends it."
    )


"""
Generates a price list image (PNG) for WhatsApp delivery.
2-column layout, light theme, maximum readability.
"""
from __future__ import annotations
from pathlib import Path

import os as _os
_STATIC = Path(__file__).parent.parent / "static"
_ICLOUD = Path.home() / "Library" / "Mobile Documents" / "com~apple~CloudDocs" / "Documents" / "Northline Group"

# On Railway (or any non-Mac env) save to static/; locally save to iCloud folder
if _os.environ.get("RAILWAY_ENVIRONMENT") or not (_ICLOUD.parent.exists()):
    OUTPUT_PATH    = _STATIC / "price_list.png"
    CN_OUTPUT_PATH = _STATIC / "price_list_cn.png"
    XLSX_PATH      = _STATIC / "price_list.xlsx"
    XLS_PATH       = _STATIC / "price_list.xls"
    PDF_PATH       = _STATIC / "price_list.pdf"
    US_XLSX_PATH   = _STATIC / "price_list_us.xlsx"
else:
    OUTPUT_PATH    = _ICLOUD / "price_list.png"
    CN_OUTPUT_PATH = _ICLOUD / "price_list_cn.png"
    XLSX_PATH      = _ICLOUD / "price_list.xlsx"
    XLS_PATH       = _ICLOUD / "price_list.xls"
    PDF_PATH       = _ICLOUD / "price_list.pdf"
    US_XLSX_PATH   = _ICLOUD / "price_list_us.xlsx"

# The stamp deliberately follows the SAME branch as the artifacts above. That is
# what makes the iCloud mistake detectable: regenerate on the Mac without
# RAILWAY_ENVIRONMENT and the stamp lands in iCloud beside the sheets nobody
# ships, while the tracked one in static/ stays old — and the test goes red.
# See regenerate_all() and HANDOFF §30a/§30b.
STAMP_PATH = XLSX_PATH.parent / "price_list.stamp.json"

_LAYOUT = [
    ("GLP-1 Peptides", [
        ("SM5",    "Semaglutide",           "5mg"),
        ("SM10",   "Semaglutide",           "10mg"),
        ("SM15",   "Semaglutide",           "15mg"),
        ("SM20",   "Semaglutide",           "20mg"),
        ("SM30",   "Semaglutide",           "30mg"),
        ("SM40",   "Semaglutide",           "40mg"),
        ("SM50",   "Semaglutide",           "50mg"),
        ("SM60",   "Semaglutide",           "60mg"),
        ("SM100",  "Semaglutide",           "100mg"),
        ("TR5",    "Tirzepatide",           "5mg"),
        ("TR10",   "Tirzepatide",           "10mg"),
        ("TR15",   "Tirzepatide",           "15mg"),
        ("TR20",   "Tirzepatide",           "20mg"),
        ("TR30",   "Tirzepatide",           "30mg"),
        ("TR40",   "Tirzepatide",           "40mg"),
        ("TR50",   "Tirzepatide",           "50mg"),
        ("TR60",   "Tirzepatide",           "60mg"),
        ("TR100",  "Tirzepatide",           "100mg"),
        ("TR120",  "Tirzepatide",           "120mg"),
        ("RT5",    "Retatrutide",           "5mg"),
        ("RT10",   "Retatrutide",           "10mg"),
        ("RT15",   "Retatrutide",           "15mg"),
        ("RT20",   "Retatrutide",           "20mg"),
        ("RT30",   "Retatrutide",           "30mg"),
        ("RT40",   "Retatrutide",           "40mg"),
        ("RT50",   "Retatrutide",           "50mg"),
        ("RT60",   "Retatrutide",           "60mg"),
        ("RT100",  "Retatrutide",           "100mg"),
        ("CGL5",   "Cagrilintide",          "5mg"),
        ("CGL10",  "Cagrilintide",          "10mg"),
        ("MDT5",   "Mazdutide",             "5mg"),
        ("MDT10",  "Mazdutide",             "10mg"),
        ("DUL5",   "Dulaglutide",           "5mg"),
        ("DUL10",  "Dulaglutide",           "10mg"),
        ("SUR2",   "Survodutide",           "2mg"),
        ("SUR5",   "Survodutide",           "5mg"),
        ("SUR10",  "Survodutide",           "10mg"),
        ("LGT5",   "Liraglutide",           "5mg"),
        ("LGT10",  "Liraglutide",           "10mg"),
        ("LGT20",  "Liraglutide",           "20mg"),
    ]),
    ("Healing & Recovery", [
        ("BC5",    "BPC-157",               "5mg"),
        ("BC10",   "BPC-157",               "10mg"),
        ("BT5",    "TB-500",                "5mg"),
        ("BT10",   "TB-500",                "10mg"),
        ("BB10",   "BPC+TB Blend",          "10mg"),
        ("BB20",   "BPC+TB Blend",          "20mg"),
        ("GLOW70", "BPC+TB+GHK Blend",      "70mg"),
        ("KLOW",   "BPC+TB+GHK+KPV",        "80mg"),
        ("CU50",   "GHK-Cu",                "50mg"),
        ("CU100",  "GHK-Cu",                "100mg"),
        ("KPV5",   "KPV",                   "5mg"),
        ("KPV10",  "KPV",                   "10mg"),
        ("P41",    "PT-141",                "10mg"),
        ("ML10",   "Melanotan II",          "10mg"),
        ("2AD",    "AOD-9604",              "2mg"),
        ("5AD",    "AOD-9604",              "5mg"),
        ("10AD",   "AOD-9604",              "10mg"),
        ("GND2",   "Gonadorelin",           "2mg"),
        ("AP2",    "Adipotide",             "2mg"),
        ("AP5",    "Adipotide",             "5mg"),
        ("RA10",   "Ara-290",               "10mg"),
        ("RA16",   "Ara-290",               "16mg"),
        ("NP810",  "Snap-8",                "10mg"),
        ("NP8100", "Snap-8",                "100mg"),
        ("LC216",  "Lipo-C",                "10ml"),
        ("MIC10",  "MIC (Lipo+B12)",        "10ml"),
        ("BAC10",  "Bacteriostatic Water",  "10ml"),
    ]),
    ("GH / Growth", [
        ("IP2",    "Ipamorelin",            "2mg"),
        ("IP5",    "Ipamorelin",            "5mg"),
        ("IP10",   "Ipamorelin",            "10mg"),
        ("CND2",   "CJC-1295 (no DAC)",     "2mg"),
        ("CND5",   "CJC-1295 (no DAC)",     "5mg"),
        ("CND10",  "CJC-1295 (no DAC)",     "10mg"),
        ("CD5",    "CJC-1295 (w/ DAC)",     "5mg"),
        ("CP10",   "CJC+Ipa Blend",         "10mg"),
        ("SMO5",   "Sermorelin",            "5mg"),
        ("SMO10",  "Sermorelin",            "10mg"),
        ("G25",    "GHRP-2",               "5mg"),
        ("G210",   "GHRP-2",               "10mg"),
        ("G65",    "GHRP-6",               "5mg"),
        ("G610",   "GHRP-6",               "10mg"),
        ("HX2",    "Hexarelin",             "2mg"),
        ("HX5",    "Hexarelin",             "5mg"),
        ("KS5",    "KissPeptin-10",         "5mg"),
        ("KS10",   "KissPeptin-10",         "10mg"),
        ("FM2",    "MGF",                   "2mg"),
        ("FMP2",   "PEG MGF",              "2mg"),
        ("H8",     "HGH 191AA",             "8iu"),
        ("H10",    "HGH 191AA",             "10iu"),
        ("H15",    "HGH 191AA",             "15iu"),
        ("G5K",    "HCG",                   "5000IU"),
        ("G10K",   "HCG",                   "10000IU"),
        ("IG1",    "IGF-1 LR3",             "1mg"),
        ("IGD",    "IGF-DES",               "2mg"),
        ("FN1",    "Follistatin",           "1mg"),
        ("AE1",    "ACE-031",               "1mg"),
        ("TY10",   "Thymalin",              "10mg"),
        ("TSM2",   "Tesamorelin",           "2mg"),
        ("TSM5",   "Tesamorelin",           "5mg"),
        ("TSM10",  "Tesamorelin",           "10mg"),
        ("TSM20",  "Tesamorelin",           "20mg"),
        ("ACTH5",  "ACTH",                  "5mg"),
        ("EP0",    "EPO",                   "3000IU"),
    ]),
    ("Cognitive & Wellness", [
        ("NJ100",  "NAD",                   "100mg"),
        ("NJ500",  "NAD",                   "500mg"),
        ("NJ1000", "NAD",                   "1000mg"),
        ("GTT4",   "Glutathione",           "400mg"),
        ("GTT",    "Glutathione",           "600mg"),
        ("GTT15",  "Glutathione",           "1500mg"),
        ("ET10",   "Epithalon",             "10mg"),
        ("ET50",   "Epithalon",             "50mg"),
        ("MS10",   "MOTS-c",                "10mg"),
        ("MS20",   "MOTS-c",                "20mg"),
        ("MS40",   "MOTS-c",                "40mg"),
        ("TA2",    "Thymosin Alpha-1",      "2mg"),
        ("TA5",    "Thymosin Alpha-1",      "5mg"),
        ("TA10",   "Thymosin Alpha-1",      "10mg"),
        ("5AM",    "5-Amino/MQ",            "5mg"),
        ("5AM10",  "5-Amino/MQ",            "10mg"),
        ("50AM",   "5-Amino/MQ",            "50mg"),
        ("SK5",    "Selank",                "5mg"),
        ("SK10",   "Selank",                "10mg"),
        ("XA5",    "Semax",                 "5mg"),
        ("XA10",   "Semax",                 "10mg"),
        ("DS2",    "DSIP",                  "2mg"),
        ("DS5",    "DSIP",                  "5mg"),
        ("DS10",   "DSIP",                  "10mg"),
        ("PI5",    "Pinealon",              "5mg"),
        ("PI10",   "Pinealon",              "10mg"),
        ("MEL10",  "Melatonin",             "10mg"),
        ("OT2",    "Oxytocin",              "2mg"),
        ("OT5",    "Oxytocin",              "5mg"),
        ("OT10",   "Oxytocin",              "10mg"),
        ("AR50",   "AICAR",                 "50mg"),
        ("2S10",   "SS-31",                 "10mg"),
        ("2S50",   "SS-31",                 "50mg"),
        ("ADA5",   "Admax",                 "5mg"),
        ("ADA10",  "Admax",                 "10mg"),
        ("F42",    "FOXO4-DRI",             "2mg"),
        ("F45",    "FOXO4-DRI",             "5mg"),
        ("F410",   "FOXO4-DRI",             "10mg"),
        ("CAR10",  "Cardiogen",             "10mg"),
        ("CAR20",  "Cardiogen",             "20mg"),
        ("CART10", "Cartalax",              "10mg"),
        ("CART20", "Cartalax",              "20mg"),
        ("CRY10",  "Crystagen",             "10mg"),
        ("CRY20",  "Crystagen",             "20mg"),
        ("HUM10",  "Humanin",               "10mg"),
        ("MAT10",  "Matrixyl",              "10mg"),
        ("PN5",    "PNC-27",                "5mg"),
        ("SLU5",   "SLU-PP-322",            "5mg"),
    ]),
]


# ── The price on the sheet IS the price in core/price_sheets.py ──────────────
# _LAYOUT above is presentation only: which SKUs appear, in what order, under
# which heading, spelled the way the customer reads them. The NUMBER comes from
# one place, so the sheet and the quote cannot drift apart — that drift is what
# HANDOFF §29 and §30b were both about. A SKU in the layout that price_sheets
# does not carry is dropped here rather than rendered at a stale price.
from core.price_sheets import ROWS as _PRICE_ROWS


def _with_prices(layout):
    out = []
    for _cat, _rows in layout:
        priced = [(sku, product, spec, f"${int(_PRICE_ROWS[sku][4])}")
                  for sku, product, spec in _rows if sku in _PRICE_ROWS]
        if priced:
            out.append((_cat, priced))
    return out


CATEGORIES = _with_prices(_LAYOUT)

LAYOUT_SKUS = {sku for _c, rows in _LAYOUT for sku, _p, _s in rows}
UNLISTED_SKUS = sorted(set(_PRICE_ROWS) - LAYOUT_SKUS)


# ── Single source of truth for customer-facing prices ────────────────────────
# The price-list image/spreadsheet above is what the customer actually sees, so
# the agent must quote from these exact whole-dollar numbers. Build a normalized
# lookup keyed by (product, dose) so pricing.py can resolve a quote to the same
# price shown on the sheet.
import re as _re


from core.aliases import canon as _canon_product, split_dose as _split_dose


def _norm_product(s: str) -> str:
    """Normalized product key for the price/SKU indexes.

    Routed through core.aliases.canon so a product spelled one way here and
    another way in core/pricing.py resolves to the same index entry. Before this,
    five products (GLOW70, KLOW, CD5, CP10, MIC10) had a name that worked for
    get_sku() but not get_list_price(), or vice versa — never both.
    """
    return _canon_product(s)


def _norm_dose(s: str) -> str:
    """Leading dose token, e.g. '10mg x10' -> '10mg', '3000IU' -> '3000iu'."""
    m = _re.search(r"\d+\.?\d*\s*(?:mg|ml|iu|mcg|g)", (s or "").lower())
    return _re.sub(r"\s+", "", m.group()) if m else _re.sub(r"[^a-z0-9]", "", (s or "").lower())


def _build_image_price_index() -> dict:
    idx: dict[tuple[str, str], float] = {}
    for _cat, _items in CATEGORIES:
        for _code, _product, _spec, _pstr in _items:
            try:
                price = float(_re.sub(r"[^0-9.]", "", _pstr))
            except ValueError:
                continue
            idx[(_norm_product(_product), _norm_dose(_spec))] = price
    return idx


_IMAGE_PRICE_INDEX = _build_image_price_index()


def get_image_price(product: str, spec: str = "") -> float | None:
    """The exact whole-dollar list price shown on the customer's price list, or
    None if this product/spec is not on the sheet."""
    return _IMAGE_PRICE_INDEX.get((_norm_product(product), _norm_dose(spec)))


def _build_sku_index() -> dict:
    idx: dict[tuple[str, str], str] = {}
    for _cat, _items in CATEGORIES:
        for _code, _product, _spec, _pstr in _items:
            idx[(_norm_product(_product), _norm_dose(_spec))] = _code
    return idx


_SKU_INDEX = _build_sku_index()


def get_sku(product: str, spec: str = "") -> str | None:
    """The catalog SKU (Cat. No.) for a product/spec, for the supplier order.

    A strength written inside the product name ("Retatrutide 10mg" — how the US sheet
    labels its rows, so how Lily writes them) is taken out of the name, and is the spec
    when none is given (HANDOFF §49). Before, such a line got no SKU at all."""
    name, dose_in_name = _split_dose(product)
    return _SKU_INDEX.get((_norm_product(name),
                           _norm_dose(spec if (spec or "").strip() else dose_in_name)))


def generate_price_list_image(lang: str = "en") -> Path:
    import matplotlib
    matplotlib.use("Agg")

    # ── Language / text setup ─────────────────────────────────────────────────
    if lang == "cn":
        import matplotlib as mpl
        mpl.rcParams["font.family"] = ["Songti SC", "PingFang HK",
                                       "Hiragino Sans GB", "Arial Unicode MS",
                                       "DejaVu Sans"]
        out_path   = CN_OUTPUT_PATH
        title_text = "北线集团 — 研究肽价格表  (NORTHLINE GROUP — RESEARCH PEPTIDE PRICE LIST)"
        sub_text   = "每套 (10瓶)  •  所有价格USD  •  批量优惠可谈  (Per Kit • All Prices USD • Volume Pricing Available)"
        footer_text = "所有产品仅供研究使用  •  最低订购: 1套  •  价格可能变动  (Research use only • Min order: 1 kit • Prices subject to change)"
        hdr_sku    = "SKU"
        hdr_prod   = "产品 (PRODUCT)"
        hdr_spec   = "规格 (SPEC)"
        hdr_price  = "价格/套 (PRICE/KIT)"
        cat_map    = {
            "GLP-1 Peptides":      "GLP-1 肽类  (GLP-1 Peptides)",
            "Healing & Recovery":  "愈合恢复  (Healing & Recovery)",
            "GH / Growth":         "生长激素  (GH / Growth)",
            "Cognitive & Wellness":"认知健康  (Cognitive & Wellness)",
        }
    else:
        out_path    = OUTPUT_PATH
        title_text  = "NORTHLINE GROUP  —  RESEARCH PEPTIDE PRICE LIST"
        sub_text    = "Per Kit (10 Vials)  •  All Prices USD  •  Volume Pricing Available"
        footer_text = "All products for research use only  •  Minimum order: 1 kit  •  Prices subject to change"
        hdr_sku   = "SKU"
        hdr_prod  = "PRODUCT"
        hdr_spec  = "SPEC"
        hdr_price = "PRICE / KIT"
        cat_map   = {}
    import matplotlib.pyplot as plt
    import matplotlib.patches as mpatches

    # ── Palette ──────────────────────────────────────────────────────────────
    BG          = "#FFFFFF"
    HEADER_BG   = "#2C3E50"
    CAT_BG      = "#BDC3C7"
    CAT_TEXT    = "#1C1C1E"
    BORDER      = "#D0D0D0"
    TEXT_MAIN   = "#1C1C1E"
    TEXT_DIM    = "#555555"
    PRICE_COLOR = "#1C1C1E"
    COL_HEAD    = "#FFFFFF"

    # Per-product color bands (light pastels, cycling through products)
    PRODUCT_COLORS = [
        "#FFF9C4",  # soft yellow
        "#C8E6C9",  # soft green
        "#BBDEFB",  # soft blue
        "#F8BBD0",  # soft pink
        "#FFE0B2",  # soft orange
        "#E1BEE7",  # soft purple
        "#B2EBF2",  # soft cyan
        "#DCEDC8",  # soft lime
        "#FFCCBC",  # soft deep orange
        "#CFD8DC",  # soft blue-grey
        "#F0F4C3",  # soft yellow-green
        "#D7CCC8",  # soft brown
        "#B3E5FC",  # light sky blue
        "#F9FBE7",  # cream
        "#FCE4EC",  # light rose
        "#E8F5E9",  # mint
    ]

    # ── Layout ───────────────────────────────────────────────────────────────
    col_gap = 0.04   # gap between 2 columns
    col_w   = (1.0 - col_gap) / 2
    pad     = 0.012

    # Split categories into 2 columns: left = GLP-1 + Healing, right = GH + Wellness
    left_cats  = CATEGORIES[:2]
    right_cats = CATEGORIES[2:]

    def col_rows(cats):
        return sum(len(r) for _, r in cats) + len(cats)

    n_left  = col_rows(left_cats)
    n_right = col_rows(right_cats)
    n_rows  = max(n_left, n_right)

    # Dynamic row/cat sizing so all content always fits in body_h
    # y_frac budget ≤ 1.0:  col_hdr + n_cats*(cat_h + gap) + n_data*row_h
    # With cat_h = 1.5*row_h and gap = 0.4*row_h:
    n_cats_max    = max(len(left_cats), len(right_cats))
    n_product_max = n_rows - n_cats_max
    coeff = 1.5 + n_cats_max * (1.5 + 0.4) + n_product_max
    row_h = min(0.022, 0.93 / coeff)
    cat_h = 1.5 * row_h
    gap   = 0.4 * row_h

    FW = 22
    FH = 2.8 + n_rows * 0.32

    fig = plt.figure(figsize=(FW, FH), facecolor=BG)
    ax  = fig.add_axes([0, 0, 1, 1])
    ax.set_facecolor(BG)
    ax.axis("off")
    ax.set_xlim(0, 1)

    # Reserve space: title at top, footer at bottom
    title_h  = 0.07
    footer_h = 0.035
    body_h   = 1.0 - title_h - footer_h

    def fy(raw_y):
        """Map raw_y (0=top of body … 1=bottom of body) to axes fraction."""
        return (1.0 - title_h) - raw_y * body_h

    # ── Title bar ────────────────────────────────────────────────────────────
    ax.add_patch(mpatches.FancyBboxPatch(
        (0, 1 - title_h), 1, title_h,
        boxstyle="square,pad=0", facecolor=HEADER_BG, edgecolor="none",
        transform=ax.transAxes, clip_on=False))
    ax.text(0.5, 1 - title_h / 2,
            title_text,
            fontsize=24, fontweight="bold", color="white",
            ha="center", va="center", transform=ax.transAxes)
    ax.text(0.5, 1 - title_h + 0.008,
            sub_text,
            fontsize=13, color="#AAAAAA",
            ha="center", va="bottom", transform=ax.transAxes)

    # ── Column header row ────────────────────────────────────────────────────
    def draw_col_headers(x0):
        # Column proportions: SKU(13%) | PRODUCT(39%) | SPEC(22%) | PRICE(26%)
        y0 = fy(0)
        ax.add_patch(plt.Rectangle(
            (x0, y0 - cat_h), col_w, cat_h,
            facecolor=HEADER_BG, edgecolor="none",
            transform=ax.transAxes, clip_on=False))
        ax.text(x0 + 0.006, y0 - cat_h / 2, hdr_sku,
                fontsize=11, fontweight="bold", color=COL_HEAD,
                va="center", transform=ax.transAxes)
        ax.text(x0 + col_w * 0.15, y0 - cat_h / 2, hdr_prod,
                fontsize=11, fontweight="bold", color=COL_HEAD,
                va="center", transform=ax.transAxes)
        ax.text(x0 + col_w * 0.54, y0 - cat_h / 2, hdr_spec,
                fontsize=11, fontweight="bold", color=COL_HEAD,
                va="center", transform=ax.transAxes)
        ax.text(x0 + col_w * 0.87, y0 - cat_h / 2, hdr_price,
                fontsize=11, fontweight="bold", color=COL_HEAD,
                ha="center", va="center", transform=ax.transAxes)

    draw_col_headers(0)
    draw_col_headers(col_w + col_gap)

    # ── Draw one column of categories ────────────────────────────────────────
    def draw_column(cats, x0):
        y_frac = cat_h  # start just below col headers
        color_idx = 0   # global product color counter

        for cat_name, rows in cats:
            y = fy(y_frac)

            # Category header
            ax.add_patch(plt.Rectangle(
                (x0, y - cat_h), col_w, cat_h,
                facecolor=CAT_BG, edgecolor=BORDER, linewidth=0.5,
                transform=ax.transAxes, clip_on=False))
            display_name = cat_map.get(cat_name, cat_name).upper()
            ax.text(x0 + 0.01, y - cat_h / 2, display_name,
                    fontsize=13, fontweight="bold", color=CAT_TEXT,
                    va="center", transform=ax.transAxes)
            y_frac += cat_h

            current_product = None
            row_color = PRODUCT_COLORS[color_idx % len(PRODUCT_COLORS)]

            for i, (sku, product, spec, price) in enumerate(rows):
                y = fy(y_frac)

                # New product = new color band
                if product != current_product:
                    current_product = product
                    color_idx += 1
                    row_color = PRODUCT_COLORS[color_idx % len(PRODUCT_COLORS)]

                # Row background
                ax.add_patch(plt.Rectangle(
                    (x0, y - row_h), col_w, row_h,
                    facecolor=row_color, edgecolor=BORDER, linewidth=0.3,
                    transform=ax.transAxes, clip_on=False))

                # SKU code
                ax.text(x0 + 0.006, y - row_h / 2, sku,
                        fontsize=11, fontweight="bold", color=TEXT_DIM,
                        va="center", transform=ax.transAxes)

                # Product name
                ax.text(x0 + col_w * 0.15, y - row_h / 2, product,
                        fontsize=12, color=TEXT_MAIN, fontweight="bold",
                        va="center", transform=ax.transAxes)

                # Spec
                ax.text(x0 + col_w * 0.54, y - row_h / 2, spec,
                        fontsize=12, color=TEXT_DIM,
                        va="center", transform=ax.transAxes)

                # Price
                ax.text(x0 + col_w * 0.87, y - row_h / 2, price,
                        fontsize=12, fontweight="bold", color=PRICE_COLOR,
                        ha="center", va="center", transform=ax.transAxes)

                y_frac += row_h

            y_frac += gap  # gap after each category

    draw_column(left_cats,  0)
    draw_column(right_cats, col_w + col_gap)

    # ── Footer ───────────────────────────────────────────────────────────────
    ax.text(0.5, footer_h / 2,
            footer_text,
            fontsize=11, color=TEXT_DIM, ha="center", va="center",
            transform=ax.transAxes)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=250, bbox_inches="tight",
                facecolor=BG, edgecolor="none")
    plt.close(fig)
    print(f"[PriceImage] Saved to {out_path}")
    return out_path


def generate_price_list_image_cn() -> Path:
    """Generate the Chinese/English bilingual price list image."""
    return generate_price_list_image(lang="cn")


def generate_price_list_pdf() -> Path:
    """Generate the bilingual price list as a PDF for WhatsApp delivery."""
    PDF_PATH.parent.mkdir(parents=True, exist_ok=True)
    generate_price_list_image(lang="cn")  # reuse CN render logic to a temp PNG, then save PDF
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.patches as mpatches

    BG = "#FFFFFF"; HEADER_BG = "#2C3E50"; CAT_BG = "#BDC3C7"
    CAT_TEXT = "#1C1C1E"; BORDER = "#D0D0D0"; TEXT_MAIN = "#1C1C1E"
    TEXT_DIM = "#555555"; PRICE_COLOR = "#1C1C1E"; COL_HEAD = "#FFFFFF"
    PRODUCT_COLORS = ["#FFF9C4","#C8E6C9","#BBDEFB","#F8BBD0","#FFE0B2",
                      "#E1BEE7","#B2EBF2","#DCEDC8","#FFCCBC","#CFD8DC",
                      "#F0F4C3","#D7CCC8","#B3E5FC","#F9FBE7","#FCE4EC","#E8F5E9"]
    CAT_LABELS = {"GLP-1 Peptides":"GLP-1 肽类  (GLP-1 Peptides)",
                  "Healing & Recovery":"愈合恢复  (Healing & Recovery)",
                  "GH / Growth":"生长激素  (GH / Growth)",
                  "Cognitive & Wellness":"认知健康  (Cognitive & Wellness)"}
    title_text = "NORTHLINE GROUP  —  RESEARCH PEPTIDE PRICE LIST"
    sub_text   = "北线集团 — 每套 (10瓶) · 所有价格USD · 批量优惠可谈  |  Per Kit (10 Vials) · All Prices USD"

    col_gap = 0.04; col_w = (1.0 - col_gap) / 2
    left_cats = CATEGORIES[:2]; right_cats = CATEGORIES[2:]
    def col_rows(cats): return sum(len(r) for _, r in cats) + len(cats)
    n_left = col_rows(left_cats); n_right = col_rows(right_cats)
    n_rows = max(n_left, n_right)
    n_cats_max = max(len(left_cats), len(right_cats))
    n_product_max = n_rows - n_cats_max
    coeff = 1.5 + n_cats_max * (1.5 + 0.4) + n_product_max
    row_h = min(0.022, 0.93 / coeff); cat_h = 1.5 * row_h; gap = 0.4 * row_h
    FW = 22; FH = 2.8 + n_rows * 0.32
    fig = plt.figure(figsize=(FW, FH), facecolor=BG)
    ax = fig.add_axes([0, 0, 1, 1]); ax.set_facecolor(BG); ax.axis("off"); ax.set_xlim(0, 1)
    title_h = 0.07; footer_h = 0.035; body_h = 1.0 - title_h - footer_h
    def fy(raw_y): return (1.0 - title_h) - raw_y * body_h
    ax.add_patch(mpatches.FancyBboxPatch((0, 1-title_h), 1, title_h, boxstyle="square,pad=0",
        facecolor=HEADER_BG, edgecolor="none", transform=ax.transAxes, clip_on=False))
    ax.text(0.5, 1-title_h/2, title_text, fontsize=24, fontweight="bold", color="white",
            ha="center", va="center", transform=ax.transAxes)
    ax.text(0.5, 1-title_h+0.008, sub_text, fontsize=13, color="#AAAAAA",
            ha="center", va="bottom", transform=ax.transAxes)
    def draw_col_headers(x0):
        y0 = fy(0)
        ax.add_patch(plt.Rectangle((x0, y0-cat_h), col_w, cat_h, facecolor=HEADER_BG,
            edgecolor="none", transform=ax.transAxes, clip_on=False))
        for txt, xf in [("SKU / 产品代码", 0.006), ("PRODUCT / 产品", col_w*0.15),
                        ("SPEC / 规格", col_w*0.54), ("PRICE/KIT / 价格", col_w*0.87)]:
            ax.text(x0+xf, y0-cat_h/2, txt, fontsize=11, fontweight="bold", color=COL_HEAD,
                    va="center", ha="center" if "PRICE" in txt else "left", transform=ax.transAxes)
    draw_col_headers(0); draw_col_headers(col_w + col_gap)
    def draw_column(cats, x0):
        y_frac = cat_h; color_idx = 0
        for cat_name, rows in cats:
            y = fy(y_frac)
            ax.add_patch(plt.Rectangle((x0, y-cat_h), col_w, cat_h, facecolor=CAT_BG,
                edgecolor=BORDER, linewidth=0.5, transform=ax.transAxes, clip_on=False))
            ax.text(x0+0.01, y-cat_h/2, CAT_LABELS.get(cat_name, cat_name).upper(),
                    fontsize=13, fontweight="bold", color=CAT_TEXT, va="center", transform=ax.transAxes)
            y_frac += cat_h; current_product = None
            row_color = PRODUCT_COLORS[color_idx % len(PRODUCT_COLORS)]
            for sku, product, spec, price in rows:
                y = fy(y_frac)
                if product != current_product:
                    current_product = product; color_idx += 1
                    row_color = PRODUCT_COLORS[color_idx % len(PRODUCT_COLORS)]
                ax.add_patch(plt.Rectangle((x0, y-row_h), col_w, row_h, facecolor=row_color,
                    edgecolor=BORDER, linewidth=0.3, transform=ax.transAxes, clip_on=False))
                ax.text(x0+0.006, y-row_h/2, sku, fontsize=11, fontweight="bold",
                        color=TEXT_DIM, va="center", transform=ax.transAxes)
                ax.text(x0+col_w*0.15, y-row_h/2, product, fontsize=12, color=TEXT_MAIN,
                        fontweight="bold", va="center", transform=ax.transAxes)
                ax.text(x0+col_w*0.54, y-row_h/2, spec, fontsize=12, color=TEXT_DIM,
                        va="center", transform=ax.transAxes)
                ax.text(x0+col_w*0.87, y-row_h/2, price, fontsize=12, fontweight="bold",
                        color=PRICE_COLOR, ha="center", va="center", transform=ax.transAxes)
                y_frac += row_h
            y_frac += gap
    draw_column(left_cats, 0); draw_column(right_cats, col_w + col_gap)
    ax.text(0.5, footer_h/2,
            "所有产品仅供研究使用 · 最低订购: 1套  |  Research use only · Min order: 1 kit",
            fontsize=11, color=TEXT_DIM, ha="center", va="center", transform=ax.transAxes)
    fig.savefig(PDF_PATH, dpi=150, bbox_inches="tight", facecolor=BG, edgecolor="none")
    plt.close(fig)
    print(f"[PriceImage] Saved PDF to {PDF_PATH}")
    return PDF_PATH


def generate_price_list_xlsx() -> Path:
    """Generate a bilingual xlsx price list for WhatsApp delivery."""
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    CAT_LABELS = {
        "GLP-1 Peptides":      "GLP-1 肽类  (GLP-1 Peptides)",
        "Healing & Recovery":  "愈合恢复  (Healing & Recovery)",
        "GH / Growth":         "生长激素  (GH / Growth)",
        "Cognitive & Wellness":"认知健康  (Cognitive & Wellness)",
    }
    PRODUCT_BANDS = [
        "FFF9C4", "C8E6C9", "BBDEFB", "F8BBD0", "FFE0B2",
        "E1BEE7", "B2EBF2", "DCEDC8", "FFCCBC", "CFD8DC",
        "F0F4C3", "D7CCC8", "B3E5FC", "F9FBE7", "FCE4EC", "E8F5E9",
    ]

    wb = Workbook()
    ws = wb.active
    ws.title = "Price List"

    thin = Side(style="thin", color="D0D0D0")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    # Title rows
    ws.merge_cells("A1:D1")
    t1 = ws["A1"]
    t1.value = "NORTHLINE GROUP  —  RESEARCH PEPTIDE PRICE LIST"
    t1.font = Font(bold=True, size=14, color="FFFFFF")
    t1.fill = PatternFill("solid", fgColor="2C3E50")
    t1.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 28

    ws.merge_cells("A2:D2")
    t2 = ws["A2"]
    t2.value = "北线集团 — 每套 (10瓶) · 所有价格USD · 批量优惠可谈  |  Per Kit (10 Vials) · All Prices USD · Volume Pricing Available"
    t2.font = Font(italic=True, size=10, color="555555")
    t2.alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[2].height = 18

    # Column headers
    headers = ["SKU  /  产品代码", "PRODUCT  /  产品", "SPEC  /  规格", "PRICE / KIT  /  价格/套"]
    row = 3
    for col, h in enumerate(headers, 1):
        cell = ws.cell(row=row, column=col, value=h)
        cell.font = Font(bold=True, size=10, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="2C3E50")
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border
    ws.row_dimensions[row].height = 20
    row += 1

    color_idx = 0
    for cat_name, items in CATEGORIES:
        # Category header
        ws.merge_cells(f"A{row}:D{row}")
        cat_cell = ws[f"A{row}"]
        cat_cell.value = CAT_LABELS.get(cat_name, cat_name).upper()
        cat_cell.font = Font(bold=True, size=11, color="1C1C1E")
        cat_cell.fill = PatternFill("solid", fgColor="BDC3C7")
        cat_cell.alignment = Alignment(horizontal="left", vertical="center", indent=1)
        cat_cell.border = border
        ws.row_dimensions[row].height = 18
        row += 1

        current_product = None
        band = PRODUCT_BANDS[color_idx % len(PRODUCT_BANDS)]

        for sku, product, spec, price in items:
            if product != current_product:
                current_product = product
                color_idx += 1
                band = PRODUCT_BANDS[color_idx % len(PRODUCT_BANDS)]

            fill = PatternFill("solid", fgColor=band.lstrip("#"))
            for col, val in enumerate([sku, product, spec, price], 1):
                cell = ws.cell(row=row, column=col, value=val)
                cell.fill = fill
                cell.border = border
                cell.alignment = Alignment(vertical="center", indent=1 if col < 4 else 0,
                                           horizontal="center" if col == 4 else "left")
                if col == 1:
                    cell.font = Font(bold=True, size=9, color="555555")
                elif col == 2:
                    cell.font = Font(bold=True, size=10)
                elif col == 4:
                    cell.font = Font(bold=True, size=10)
                else:
                    cell.font = Font(size=10)
            ws.row_dimensions[row].height = 16
            row += 1

    # Footer
    ws.merge_cells(f"A{row}:D{row}")
    f = ws[f"A{row}"]
    f.value = "所有产品仅供研究使用 · 最低订购: 1套 · 价格可能变动  |  Research use only · Min order: 1 kit · Prices subject to change"
    f.font = Font(italic=True, size=9, color="888888")
    f.alignment = Alignment(horizontal="center")
    ws.row_dimensions[row].height = 16

    # Column widths
    ws.column_dimensions["A"].width = 14
    ws.column_dimensions["B"].width = 26
    ws.column_dimensions["C"].width = 12
    ws.column_dimensions["D"].width = 16

    ws.freeze_panes = "A4"

    XLSX_PATH.parent.mkdir(parents=True, exist_ok=True)
    wb.save(XLSX_PATH)
    print(f"[PriceImage] Saved xlsx to {XLSX_PATH}")
    return XLSX_PATH


def generate_price_list_xls() -> Path:
    """Generate a bilingual XLS (Excel 97-2003) price list."""
    import xlwt

    CAT_LABELS = {
        "GLP-1 Peptides":      "GLP-1 肽类  (GLP-1 Peptides)",
        "Healing & Recovery":  "愈合恢复  (Healing & Recovery)",
        "GH / Growth":         "生长激素  (GH / Growth)",
        "Cognitive & Wellness":"认知健康  (Cognitive & Wellness)",
    }

    wb = xlwt.Workbook(encoding="utf-8")
    ws = wb.add_sheet("Price List")

    # Styles
    title_font = xlwt.Font(); title_font.bold = True; title_font.height = 280  # 14pt
    title_font.colour_index = xlwt.Style.colour_map["white"]
    title_pat = xlwt.Pattern(); title_pat.pattern = xlwt.Pattern.SOLID_PATTERN
    title_pat.pattern_fore_colour = xlwt.Style.colour_map["dark_blue"]
    title_style = xlwt.XFStyle(); title_style.font = title_font; title_style.pattern = title_pat
    title_align = xlwt.Alignment(); title_align.horz = xlwt.Alignment.HORZ_CENTER
    title_style.alignment = title_align

    hdr_font = xlwt.Font(); hdr_font.bold = True; hdr_font.height = 200
    hdr_font.colour_index = xlwt.Style.colour_map["white"]
    hdr_pat = xlwt.Pattern(); hdr_pat.pattern = xlwt.Pattern.SOLID_PATTERN
    hdr_pat.pattern_fore_colour = xlwt.Style.colour_map["dark_blue"]
    hdr_style = xlwt.XFStyle(); hdr_style.font = hdr_font; hdr_style.pattern = hdr_pat
    hdr_align = xlwt.Alignment(); hdr_align.horz = xlwt.Alignment.HORZ_CENTER
    hdr_style.alignment = hdr_align

    cat_font = xlwt.Font(); cat_font.bold = True; cat_font.height = 220
    cat_pat = xlwt.Pattern(); cat_pat.pattern = xlwt.Pattern.SOLID_PATTERN
    cat_pat.pattern_fore_colour = xlwt.Style.colour_map["grey25"]
    cat_style = xlwt.XFStyle(); cat_style.font = cat_font; cat_style.pattern = cat_pat

    prod_font = xlwt.Font(); prod_font.bold = True; prod_font.height = 200
    prod_style = xlwt.XFStyle(); prod_style.font = prod_font

    plain_style = xlwt.XFStyle()

    price_font = xlwt.Font(); price_font.bold = True; price_font.height = 200
    price_style = xlwt.XFStyle(); price_style.font = price_font
    price_align = xlwt.Alignment(); price_align.horz = xlwt.Alignment.HORZ_RIGHT
    price_style.alignment = price_align

    # Title row
    ws.write_merge(0, 0, 0, 3, "NORTHLINE GROUP — RESEARCH PEPTIDE PRICE LIST", title_style)
    ws.row(0).height = 520

    # Subtitle
    sub_style = xlwt.XFStyle()
    sub_font = xlwt.Font(); sub_font.italic = True; sub_font.height = 180
    sub_style.font = sub_font
    sub_align = xlwt.Alignment(); sub_align.horz = xlwt.Alignment.HORZ_CENTER
    sub_style.alignment = sub_align
    ws.write_merge(1, 1, 0, 3,
        "北线集团 — 每套 (10瓶) · 所有价格USD · 批量优惠可谈  |  Per Kit (10 Vials) · All Prices USD",
        sub_style)
    ws.row(1).height = 340

    # Column headers
    for col, h in enumerate(["SKU / 产品代码", "PRODUCT / 产品", "SPEC / 规格", "PRICE/KIT / 价格/套"]):
        ws.write(2, col, h, hdr_style)
    ws.row(2).height = 380

    row = 3
    for cat_name, items in CATEGORIES:
        ws.write_merge(row, row, 0, 3, CAT_LABELS.get(cat_name, cat_name).upper(), cat_style)
        ws.row(row).height = 340
        row += 1
        for sku, product, spec, price in items:
            ws.write(row, 0, sku, plain_style)
            ws.write(row, 1, product, prod_style)
            ws.write(row, 2, spec, plain_style)
            ws.write(row, 3, price, price_style)
            ws.row(row).height = 300
            row += 1

    # Footer
    footer_style = xlwt.XFStyle()
    footer_font = xlwt.Font(); footer_font.italic = True; footer_font.height = 160
    footer_style.font = footer_font
    ws.write_merge(row, row, 0, 3,
        "所有产品仅供研究使用 · 最低订购: 1套  |  Research use only · Min order: 1 kit",
        footer_style)

    # Column widths (units = 1/256th of char width)
    ws.col(0).width = 3500
    ws.col(1).width = 6500
    ws.col(2).width = 3000
    ws.col(3).width = 4000

    XLS_PATH.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(XLS_PATH))
    print(f"[PriceImage] Saved XLS to {XLS_PATH}")
    return XLS_PATH


# ── Regenerating the sheets customers actually receive ───────────────────────
# HANDOFF §30a: bac water went $12 -> $17 in core/pricing, but static/price_list
# .{xlsx,xls,pdf} are TRACKED IN GIT and main.py only rebuilds them `if not
# exists()`. On Railway they exist, so production would have gone on serving a
# $12 sheet while the agent quoted $17 — one number sent, another charged.
#
# Two things went wrong and both are addressed here. The regeneration ran on the
# Mac without RAILWAY_ENVIRONMENT, so it wrote to iCloud (Jordan's reference
# copies) and not to static/. And it ran only SOME of the generators, so the
# formats could drift apart. regenerate_all() does the whole set in one call and
# records what it did.

def price_fingerprint() -> str:
    """A hash of every (SKU, price) pair on the sheet.

    This is what a generated artifact is stamped with. It changes if and only if
    a customer-visible price changes, so a stamp that no longer matches means
    the committed sheets predate the current prices.
    """
    import hashlib
    payload = ";".join(f"{sku}={pstr}" for _cat, rows in CATEGORIES
                       for sku, _p, _s, pstr in sorted(rows))
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


STAMPED_ARTIFACTS = ["price_list.xlsx", "price_list.xls", "price_list.pdf"]


def _sha256(path: Path) -> str:
    import hashlib
    return hashlib.sha256(path.read_bytes()).hexdigest()[:16]


class CJKFontMissing(RuntimeError):
    """The Chinese font is not installed, so every CJK glyph would render as a
    hollow box. This is silent in matplotlib — it substitutes and carries on —
    and a price sheet full of tofu still opens fine, so nothing downstream would
    have caught it. Verified on 2026-08-31: a Linux container with no Songti SC
    produced a PDF whose entire Chinese footer was boxes."""


# The fonts the Chinese renderer ACTUALLY asks for, in order — this list must
# stay identical to the rcParams["font.family"] set in generate_price_list_image
# for lang="cn", minus the DejaVu Sans fallback at the end. DejaVu is what
# renders the tofu: it resolves on every machine and contains no CJK glyphs, so
# a guard that accepts it (or that accepts any CJK font the renderer will never
# ask for) passes while the output is still boxes. That is exactly what happened
# on 2026-08-31 — the container had a CJK font installed, the guard said fine,
# and the PDF came out full of empty squares.
CJK_FONTS = ["Songti SC", "PingFang HK", "Hiragino Sans GB", "Arial Unicode MS"]


def _assert_cjk_font_available() -> str:
    """The sheets are bilingual. Refuse to build them on a machine that cannot
    draw Chinese, rather than shipping a sheet of empty boxes to a buyer.

    Asks matplotlib to resolve each font the way the renderer will, with the
    default fallback DISABLED — otherwise findfont happily returns DejaVu and
    reports success.
    """
    from matplotlib import font_manager
    from matplotlib.font_manager import FontProperties
    for name in CJK_FONTS:
        try:
            font_manager.findfont(FontProperties(family=name),
                                  fallback_to_default=False)
            return name
        except Exception:
            continue
    raise CJKFontMissing(
        "none of the fonts the Chinese price sheet asks for are installed "
        f"({', '.join(CJK_FONTS)}). Building here would render every Chinese "
        "character as an empty box — matplotlib substitutes DejaVu Sans and says "
        "nothing. Build the sheets on Jordan's Mac.")


def verify_static_sheets() -> str:
    """Read the workbook in static/ and confirm it carries today's prices.

    Returns the fingerprint it verified. Raises if the committed sheet disagrees
    with CATEGORIES — which is precisely the §30a failure: code says $17, the
    file a customer downloads says $12.
    """
    import openpyxl
    import re as _re
    xlsx = _STATIC / "price_list.xlsx"
    if not xlsx.is_file():
        raise FileNotFoundError(f"{xlsx} is missing — main.py serves it directly")
    served: dict[str, float] = {}
    for row in openpyxl.load_workbook(xlsx).active.iter_rows(values_only=True):
        sku, _product, _spec, price = (list(row) + [None] * 4)[:4]
        if sku and isinstance(price, str) and price.strip().startswith("$"):
            served[str(sku).strip()] = float(_re.sub(r"[^0-9.]", "", price))
    expected = {sku: float(_re.sub(r"[^0-9.]", "", pstr))
                for _cat, rows in CATEGORIES for sku, _p, _s, pstr in rows}
    if served != expected:
        bad = {k: (served.get(k), expected.get(k))
               for k in set(served) | set(expected) if served.get(k) != expected.get(k)}
        raise ValueError(f"static/price_list.xlsx does not match the price sheet: {bad}")
    return price_fingerprint()


def stamp_static_sheets() -> dict:
    """Certify the committed sheets against today's prices, by content hash.

    The stamp records a sha256 of each binary, so restoring an older .xls or
    .pdf is detectable even though neither can be read back — .xls needs a
    library we do not depend on, and the PDF's numbers are drawn with a
    subsetted font that no text extractor recovers.
    """
    import json
    from datetime import datetime, timezone

    fingerprint = verify_static_sheets()
    stamp = {
        "fingerprint": fingerprint,
        "verified_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "artifacts": {name: _sha256(_STATIC / name) for name in STAMPED_ARTIFACTS},
    }
    (_STATIC / "price_list.stamp.json").write_text(
        json.dumps(stamp, indent=2, ensure_ascii=False) + "\n")
    print(f"[PriceImage] Stamped static/ sheets as {fingerprint}")
    return stamp


def regenerate_all() -> dict:
    """Rebuild every price-list artifact, then certify what landed in static/.

    ALWAYS use this rather than calling one generator by hand — the formats are
    generated separately and that is how they drift apart. To rebuild the files
    production serves, run it with RAILWAY_ENVIRONMENT=1 set, then commit
    `static/`:

        RAILWAY_ENVIRONMENT=1 python3 -c "from core.price_image import regenerate_all as r; r()"

    Without that variable the writes go to Jordan's iCloud reference copies and
    production keeps serving whatever is committed — the §30a near miss.
    """
    _assert_cjk_font_available()
    written = {
        "png_en": str(generate_price_list_image()),
        "png_cn": str(generate_price_list_image_cn()),
        "xlsx": str(generate_price_list_xlsx()),
        "xls": str(generate_price_list_xls()),
        "pdf": str(generate_price_list_pdf()),
        # The US warehouse sheet rides along here for the same reason as
        # everything else: formats generated separately are formats that drift.
        "us_xlsx": str(generate_price_list_us_xlsx()),
    }
    to_static = XLSX_PATH.parent.name == "static"
    if not to_static:
        print("[PriceImage] ⚠️  These went to iCloud, NOT to static/. Customers are "
              "served static/. Re-run with RAILWAY_ENVIRONMENT=1 and commit static/.")
        return {"artifacts": written, "to_static": False}
    stamp = stamp_static_sheets()
    stamp["artifacts_written"] = written
    stamp["to_static"] = True
    return stamp


if __name__ == "__main__":
    regenerate_all()
    print("Done.")


# ── The US warehouse sheet ───────────────────────────────────────────────────
# Deliberately NOT built with matplotlib and NOT bilingual. The China sheet is a
# rendered image/PDF in two languages because it goes to buyers who read Chinese
# and to a lab that checks it; the US sheet is 30 rows of English going to US
# buyers, so it is a plain workbook written with openpyxl. That also means it
# builds correctly anywhere — no font dependency, so it cannot repeat the tofu
# failure of HANDOFF §30d, and it can be regenerated off a Mac.

def generate_price_list_us_xlsx() -> Path:
    """Write the US warehouse price list to US_XLSX_PATH and return the path."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from core import pricing

    wb = Workbook()
    ws = wb.active
    ws.title = "US Warehouse"

    navy = "FF13294B"
    header_fill = PatternFill("solid", fgColor=navy)
    thin = Side(style="thin", color="FFD9D9D9")

    ws.merge_cells("A1:C1")
    ws["A1"] = "NORTHLINE GROUP — US WAREHOUSE"
    ws["A1"].font = Font(bold=True, size=16, color=navy)
    ws["A1"].alignment = Alignment(horizontal="center")

    ws.merge_cells("A2:C2")
    from core import shipping
    ws["A2"] = (f"US domestic stock  •  shipping ${shipping.US_STANDARD_USD} standard "
                f"({shipping.US_STANDARD_DAYS}) or ${shipping.US_OVERNIGHT_USD} overnight")
    ws["A2"].font = Font(size=11, italic=True)
    ws["A2"].alignment = Alignment(horizontal="center")

    for col, title in zip("ABC", ("Product", "Per vial", "Per kit (10 vials)")):
        c = ws[f"{col}4"]
        c.value = title
        c.font = Font(bold=True, color="FFFFFFFF")
        c.fill = header_fill
        c.alignment = Alignment(horizontal="center")

    row = 5
    for r in pricing.US_CATALOG:
        ws.cell(row, 1, r["sheet_label"])
        ws.cell(row, 2, r["vial_price"]).number_format = '"$"#,##0'
        ws.cell(row, 3, r["kit_price"]).number_format = '"$"#,##0'
        for col in range(1, 4):
            ws.cell(row, col).border = Border(bottom=thin)
        ws.cell(row, 2).alignment = Alignment(horizontal="right")
        ws.cell(row, 3).alignment = Alignment(horizontal="right")
        row += 1

    ws.merge_cells(f"A{row + 1}:C{row + 1}")
    note = ws[f"A{row + 1}"]
    note.value = ("One price at any quantity. Volume pricing is available on our "
                  "China warehouse list — ask us.")
    note.font = Font(size=10, italic=True)
    note.alignment = Alignment(horizontal="center")

    ws.column_dimensions["A"].width = 44
    ws.column_dimensions["B"].width = 14
    ws.column_dimensions["C"].width = 20
    ws.freeze_panes = "A5"

    US_XLSX_PATH.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(US_XLSX_PATH))
    return US_XLSX_PATH

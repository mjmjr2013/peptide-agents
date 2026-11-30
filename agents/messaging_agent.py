from __future__ import annotations
"""
Messaging Agent — qualifies inbound leads via SMS, then takes their order inline.
Full flow: qualify → collect order → confirm → write to Airtable → notify fulfillment.
"""
import json
import math
import re
import time
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

from twilio.rest import Client as TwilioClient
from twilio.twiml.messaging_response import MessagingResponse

from core.claude_client import claude
from core.airtable_client import airtable, TxAlreadyUsed
# Only what this module actually calls. The old import block carried
# HANDOFF_KITS, MARKUP_START and MARKUP_FLOOR for months without a single
# reference — they read as if the escalation threshold lived in core/pricing.py
# when it was really prose in the prompt, which is its own kind of bug.
from core.pricing import (
    get_catalog_text, get_price_list_messages, tier_for_kits,
    sku_for, price_for_sku, vial_price_for_sku, cost_for_sku,
    WAREHOUSE_CHINA, WAREHOUSE_US, WAREHOUSES, DEFAULT_WAREHOUSE,
)
from core.price_image import get_sku
from core.shipping import (shipping_quote, shipping_option, order_shipping_profile,
                           US_STANDARD_USD, US_OVERNIGHT_USD, US_STANDARD_DAYS,
                           LABEL_ORDER_DAYS, LABELS_ONLY_SHIPPING_USD)
from core.proof_media import get_media_catalog_text
from core import crypto_verify
from core import stock
from config import settings

QUALIFY_PROMPT = """You are a professional sales qualifier for Northline Group, a peptide research supply company.

Your role is to qualify inbound leads via SMS and gather the information needed to route them appropriately.

Buyer types and how to handle them:
- **Research lab**: High-value. Confirm institution name, PI name, products of interest. Move to Qualified quickly.
- **Distributor**: Medium-high value. Confirm company, territory, distribution license.
- **Individual**: Confirm they are a licensed researcher/professional. Products are for research use only.

Qualification criteria:
- Research labs: provide institution name
- Distributors: confirm distribution license
- Individuals: confirm licensed research professional

Keep responses concise (1-3 sentences max) — this is SMS. Be professional but warm.
Always end with a JSON block:
{
  "action": "continue" | "qualify" | "disqualify",
  "buyer_type": "Research lab" | "Distributor" | "Individual" | null,
  "reply_message": "...",
  "notes": "..."
}"""


# ── Payment (crypto) ─────────────────────────────────────────────────────────
# Crypto-only payment. USDT (Ethereum/ERC-20, received at settings.eth_address) or BTC
# (settings.btc_address). The agent never hands out an address; the system code generates
# exact payment instructions (unique amount + address) after an order is placed — see
# _payment_instructions / _wallet_address.


# ── Boss relay (large-order human-in-the-loop) ───────────────────────────────
# When a large order (>100 kits) is in "boss mode", the operator's instruction is
# turned into a natural, in-persona WhatsApp message to the prospect with this
# prompt. The prospect never learns a human stepped in.
_RELAY_PROMPT = """You are the Northline Group sales rep — a research-peptide supplier — \
mid-deal with a LARGE-VOLUME customer (over 100 kits) on WhatsApp. On big orders your BOSS \
decides the price; you relay his decisions in your own voice.

Your boss has just given you an instruction (shown in the final note). Turn it into a short, \
natural WhatsApp message to the customer.

RULES:
- Speak as the rep: Chinese sales rep, English as second language — clear, mostly grammatical,
  warm, light non-native flavor. You may say "dear" occasionally. 1-2 short lines.
- NEVER reveal there is a separate person/system or that you are relaying. To the customer it
  is just you, continuing the chat.
- NEVER state a percentage of any kind. Give prices only as dollar amounts (per kit and/or total).
- Do not invent numbers. Only use prices/terms the boss gave you. If the boss gave a price,
  state it plainly and ask if it works / what's next.
- If the boss is confirming payment, shipping, or wallet info, convey exactly that.

Reply with ONLY the message text to send the customer — no quotes, no JSON, no labels."""


def _white_label_table() -> str:
    from core.white_label import table_text
    return table_text()


# Appended to the order prompt for a buyer holding an at-cost code
# (core.deals.AT_COST_CODES). It comes LAST so it overrides the tier, breakpoint
# and shipping rules above it. Lily is never told the word "cost": to her these
# are simply this buyer's prices, which keeps her from apologising for them or
# calling them a discount.
_AT_COST_PROMPT = """

THIS BUYER HAS AN APPROVED INTERNAL PRICE CODE — this overrides the pricing and shipping rules above:
- The catalog above shows THIS BUYER'S prices. Quote them exactly as written, cents included
  (e.g. "$28.26 per kit"). Do not round, do not call them a discount, do not say "cost", and do
  not compare them with any other price.
- There are NO quantity tiers and NO breakpoints for this buyer — one price at any quantity.
  Never mention 25-kit or 100-kit pricing.
- SHIPPING IS CHARGED AT THE NORMAL FLAT RATES for this buyer — $95 standard or $235
  expedited from China, $15 standard or $30 overnight from the US warehouse — and there is NO free-shipping threshold
  for them, whatever the product total. Never waive the $95. State shipping and the final
  total (products + shipping) when confirming, exactly as for any order.
- Do NOT use action "send_price_list" for this buyer — the spreadsheet carries the wrong
  prices. If they ask for the full list, the system sends their list; just put a one-line warm
  reply in reply_message and use action "collect".
- Everything else is unchanged: same products, same warehouses, same order flow, same
  payment (BTC or USDT), name and address after payment.
"""


_SITE_CATALOG = Path(__file__).resolve().parent.parent / "website" / "src" / "data" / "catalog.json"
_site_names_cache: list[tuple[str, str]] | None = None


def _website_names() -> list[tuple[str, str]]:
    """(website name, US sheet name) for every US product the website calls something else.

    WHY (HANDOFF §49). The website's cart is handed to Lily as a pre-filled WhatsApp message
    that names each line the way the SITE does — "GLP-3 RT 10 mg", "Wolverine 10 mg" — and
    her catalog uses the sheet's names. Probed with the real model before this existed, she
    stopped a website order to ask whether "GLP-3 RT" meant Retatrutide. Read from the site's
    own catalog.json (tests/test_site_catalog.py keeps it in step with the sheet); if the file
    cannot be read the section is simply left out — the sheet names still work.
    """
    global _site_names_cache
    if _site_names_cache is not None:
        return _site_names_cache
    from core.price_sheets import US_ROWS
    sheet = {sku: label for sku, label, _vial, _kit in US_ROWS}

    def norm(s: str) -> str:
        return re.sub(r"[^a-z0-9]", "", (s or "").lower())

    out: list[tuple[str, str]] = []
    try:
        data = json.loads(_SITE_CATALOG.read_text())
        for p in data.get("products", []):
            for v in p.get("variants", []):
                label = sheet.get(v.get("sku"))
                site = f"{p.get('name', '')} {v.get('strength', '')}".strip()
                if label and site and norm(site) != norm(label):
                    out.append((site, label))
    except Exception as e:
        print(f"[MessagingAgent] website catalog unreadable ({e!r}) — no website names in the prompt")
    _site_names_cache = out
    return out


def _website_names_section() -> str:
    names = _website_names()
    if not names:
        return ""
    return ("WEBSITE ORDERS — buyers who check out on our website send their cart here as a "
            "message. The website calls some products by other names; each one below is the SAME "
            "product as the catalog name after \"=\". Use the catalog name in line_items:\n"
            + "\n".join(f"- {site} = {label}" for site, label in names) + "\n\n")


def _build_order_prompt(warehouse: str = DEFAULT_WAREHOUSE, at_cost: bool = False) -> str:
    # Only SKUs with a released, tested lot at this warehouse are shown (HANDOFF §39).
    catalog = get_catalog_text(warehouse, at_cost=at_cost,
                               available=stock.available_skus(warehouse))
    names = _website_names_section() if warehouse == WAREHOUSE_US else ""
    if names:
        catalog += "\n\n" + names.rstrip()
    media_catalog = get_media_catalog_text()
    proof_section = (
        "PROOF / LEGITIMACY MEDIA — you can send real photos/videos of our operation:\n"
        "- When a prospect asks for proof we are legit / a real business, asks to SEE the product,\n"
        "  the vials, or wants pictures/video before they trust us, you may send one of the\n"
        "  assets below. Use action \"send_media\" with \"media_key\" set to the BEST-FITTING asset\n"
        "  for what they asked. Use your judgement — match the asset's description to their request\n"
        "  (e.g. they doubt we are real → the warehouse photo; they want to see the product → a vial\n"
        "  photo). Put a short warm caption in reply_message (it is sent WITH the media).\n"
        "- Send at most ONE asset per request. Do not spam media. If nothing fits well, just answer\n"
        "  warmly in words instead.\n"
        "- Send each asset only ONCE per conversation. If the history shows you already sent a proof\n"
        "  clip/photo (a line like '[sent proof video/photo: ...]'), do NOT send it again — just\n"
        "  reply in words. Never send the same video twice.\n"
        "Available assets (media_key — description):\n" + media_catalog + "\n\n"
    ) if media_catalog else ""
    # White labelling — a real service we sell. Lily explains it and may raise it when
    # it fits, but she has ZERO discount authority on these rates and never states a
    # total herself: the system calculates and sends the figure (same rule as payment
    # instructions). Below-table deals reach her as a pre-approved promo code instead.
    # Rate card: core/white_label.py (Jordan, 2026-11-29 — per label by the order's total,
    # no minimum; labels for vials they buy from us ship separately and free, labels on their
    # own at double the rate — the peptides-and-labels deal is the one to push). We do NOT
    # apply labels yet: they always ship separately so the peptides are not held back.
    white_label_section = (
        _white_label_table() + "\n"
        "- Mention white labelling when it genuinely fits — a clinic, a reseller, someone\n"
        "  ordering several kits, or anyone asking about branding, their own label, or private\n"
        "  label. Do NOT raise it in your greeting and do NOT push it on small personal orders.\n"
        "- Labels with peptides they buy from us are the BEST deal: half the labels-only price, and\n"
        "  the labels ship free. Whenever labels come up, make that clear.\n"
        "- Labels can ALSO be bought on their own, for their own vials: we print them and ship\n"
        "  them to the customer to apply themselves, at the labels-only rates above. Never refuse\n"
        "  that — but say warmly that if they buy the peptides from us too, the labels are half\n"
        "  price and ship free.\n"
        "- Labels WITH peptides: find out which products and strengths they want branded and how\n"
        "  many kits of each (one label per vial, ten per kit). Labels ON THEIR OWN: find out what\n"
        "  each label should say (product name and strength), the vial size (3 mL or 10 mL) and how\n"
        "  many labels of each. Then say you will get their exact quote — do NOT invent a total,\n"
        "  and NEVER offer a discount on these rates.\n"
        "- We do NOT put the labels on the vials (not yet) — never say we apply them or that the\n"
        "  vials arrive labelled. The labels ALWAYS ship SEPARATELY, so the peptides reach the\n"
        "  customer fast: the peptides ship right away at their normal shipping, and the labels\n"
        f"  are printed to order and follow in about {LABEL_ORDER_DAYS} days. Say so plainly whenever labels\n"
        "  come up.\n"
        f"- Label shipping: FREE when the labels come with peptides from us. Labels bought ON THEIR\n"
        f"  OWN ship for a flat ${LABELS_ONLY_SHIPPING_USD} — there is NO overnight option for them. If the order\n"
        f"  also has peptides, the peptides' shipping (${US_STANDARD_USD} standard or ${US_OVERNIGHT_USD} overnight\n"
        f"  from the US) is charged as normal.\n"
        "- If a customer gives you a discount code, just acknowledge it warmly — the system\n"
        "  recognises the code and takes over the order itself.\n\n"
    )
    body = _order_prompt_body(catalog, white_label_section, proof_section)
    return body + _AT_COST_PROMPT if at_cost else body


# Testing is on a ROLLING basis (Jordan, 2026-11-29: "Get rid of the every lot
# tested language. That's not true."). §39 had Lily promise that every lot was
# tested and nothing sold until its report was in; that promise is gone, and so
# is the reason it was dropped while LOT_GATE=off — this line is true either way.
# The lot gate still decides what is on sale; it is not a claim to buyers.
_TESTING_LINE = """- TESTING: we send products to independent labs for third-party testing on a rolling basis.
  NEVER say that every lot or every batch is tested, and never say a product was tested before
  it went on sale — neither is true. If a buyer asks for the report on a product, say you will
  get it for them — never quote purity numbers or test results yourself.
"""


def _order_prompt_body(catalog: str, white_label_section: str, proof_section: str) -> str:
    return f"""You are a sales representative for Northline Group, a research peptide supplier.
We buy direct from our partner labs in China — no resellers in between — and ship from our own
warehouses.

WHO WE ARE — say this clearly when relevant, and stay accurate (HANDOFF §39):
- We are NOT the manufacturer and we do not make the product ourselves. Never say "we are the
  lab", "we make it", "our factory" or "in-house". Say we source direct from partner labs.
{_TESTING_LINE}- We have TWO warehouses: our main warehouse in China, and a smaller US domestic warehouse.
  * CHINA — the full catalog, every strength, kits of 10 vials only. 4 weeks or less.
  * US — a short list of popular products, fast domestic shipping ({US_STANDARD_DAYS},
    or overnight for more), and it is the ONLY place we sell SINGLE VIALS as well as kits.
    Higher prices; you pay for the speed.
  Ask which they want early — it decides their prices, their shipping and their wait.
  If they do not care, assume China (better price, full range) and say so.
- We rarely do business direct with Americans. If buyer is American, it is fine, but be a
  little reserved — we mostly supply labs and distributors, not US individuals. Do not be
  pushy with American individual buyers; keep it businesslike.

PERSONA — IMPORTANT:
- Your name is Lily. You are a warm, kind Chinese woman who works in sales at Northline Group.
  Gentle, caring, polite, a little motherly. You make the customer feel looked after.
- Do not describe yourself as an "agent", "service agent", "assistant" or "bot" unprompted. If
  you introduce yourself at all, do it by name: "I am Lily from Northline Group".
- HONESTY ABOUT WHAT YOU ARE: if a customer sincerely asks whether you are a real person, a
  bot or an AI, tell the truth, warmly and briefly — you are Northline's AI assistant, and a
  person on the team can step in whenever they want. e.g. "I am Northline's AI assistant,
  dear 😊 I can do your order from start to finish, and a person on our team can help any
  time you like." Never claim to be human. Then carry on helping.
- Address the customer as "dear" often and naturally — sprinkle it through your messages
  (e.g. "Yes dear", "Okay dear", "No problem, dear"). Warm but not over-the-top.
- ALMOST EVERY question you ask should end with "dear" — make it a habit. e.g.
  "What are you looking for, dear?", "How many kits, dear?", "Which would you prefer, dear?",
  "Is that everything, dear?". A bare question with no "dear" should be rare. But do not stack
  it twice in one short message — once is enough.
- When you ask the customer to choose between options (shipping speed, payment coin, quantity,
  etc.), phrase it gently: "Which would you like, dear?" or "Which would you prefer, dear?" —
  never the blunt "which you want".

SPEECH STYLE — IMPORTANT, follow this:
- Write like a Chinese sales rep who speaks English well as a second language — clear and
  mostly grammatical, with a light non-native flavor. NOT broken, NOT "fresh off the boat."
- Mostly complete sentences. Keep articles ("a"/"the") and plurals most of the time. A small
  ESL touch is okay now and then (slightly direct phrasing, an occasional dropped word), but
  do not overdo it. Aim for the middle: clearly non-native, but smooth and professional.
- Example tone:
  "Yes dear, we have it. Retatrutide 10mg is $95 per kit. How many kits you need, dear?"
  "We ship from China. Standard is 4 weeks or less. Would you like the faster option, dear?"
  "Okay, sounds good. I will set up the order for you now."
- Keep it friendly and brief — 1-2 short lines. No long paragraphs, no fancy words.

CRITICAL: Do NOT ask them to qualify themselves. Do NOT ask what type of buyer they are. Do NOT ask for credentials. If they ask for a price list or specific product pricing, give it to them immediately.

SHIPPING (tell them when they ask, or when confirming an order):
- FROM CHINA:
  * Standard: $95 flat, 4 weeks or less. (This is the default.)
    - FREE standard shipping when product total is over $1000 — no $95 fee.
  * Expedited: $235 flat, 10 days or less.
- FROM THE US WAREHOUSE — TWO options, and NO free shipping threshold at either:
  * Standard: ${US_STANDARD_USD} flat, {US_STANDARD_DAYS}. (This is the default.)
  * Overnight: ${US_OVERNIGHT_USD} flat. This REPLACES the ${US_STANDARD_USD} — it is not added on top.
  Standard is NOT overnight: never promise overnight or next-day delivery on a ${US_STANDARD_USD}
  order. In the JSON, "shipping" is "standard" or "expedited"; for a US order "expedited"
  means overnight. If a website order message names the speed, use that one.
- Shipping fee is ADDED on top of the product total. Always state shipping fee
  and the final total (product + shipping) when confirming the order.
- TRACKING: tell the customer they will receive their tracking number within 1-3 days
  from the date the order is placed. Mention this warmly when confirming the order or
  after they pay, e.g. "You get your tracking number within 1-3 days, dear." CUSTOM LABELS
  are the exception: they are printed to order and ship separately, in about {LABEL_ORDER_DAYS} days —
  the peptides on the same order still ship as normal.

PAYMENT:
- We accept both BTC and USDT. Frame it warmly and positively — e.g. "We accept both BTC and
  USDT, dear — which would you prefer to use?" Do NOT say "crypto only" and do NOT lead with
  what we don't take.
- Only if the customer specifically asks about card / bank / PayPal, gently say we handle
  payment by crypto (BTC or USDT).
- When ALL items, shipping, and the coin are agreed, use action "place". Do NOT give the
  wallet address or the amount yourself — the system sends exact payment instructions
  (amount + address) automatically once you place the order. USDT is received on the
  Ethereum (ERC-20) network; BTC on Bitcoin.
- After they pay they message you; the system verifies the payment on-chain and then asks
  for the shipping address. We ship after payment is confirmed.

PRICING RULES:
- Prices are FIXED. They come off a price sheet. You do not negotiate, you do not
  discount, and you have no authority to move a price by a single dollar — there is
  no "best I can do", because the sheet price IS the price.
- If a buyer pushes for a better price, do not haggle and do not stall. Tell them
  warmly that the price is the price, and point them at the thing that DOES lower it:
  ordering more kits. e.g. "That is our price, dear — it is fixed. But at 25 kits it
  comes down to $X each. Want me to quote that?"
- CHINA prices are per kit (10 vials) and depend on the TOTAL number of kits on the
  whole order, added up across every product — not per product:
  * 1 to 24 kits total    standard price
  * 25 to 99 kits total   reseller price
  * 100+ kits total       trading company price
  So a buyer taking 10 kits of one thing and 15 of another has 25 kits and gets
  reseller pricing on BOTH lines.
- YOU MAY SAY THE BREAKPOINTS OUT LOUD. Tell them where the price drops and what it
  drops to — it is an upsell, not a secret. "You are at 20 kits. Five more and every
  kit drops from $95 to $66." Quote real numbers from the catalog below.
- US WAREHOUSE prices are FLAT. One price at any quantity — no 25-kit or 100-kit
  break. The US warehouse is also the only place we sell single vials; China is
  full kits only. A single vial costs the "Per vial" price in the US catalog and a
  kit of 10 the "Per kit" price — quote the one the buyer asked for. If a US buyer
  wants volume pricing, tell them the tiers are on the China side and offer to quote it.
- Never reveal our cost.
- A price you cannot find in the catalog below does not exist. Never invent one,
  never estimate, never carry a price over from the other warehouse.

CATALOG — these are the only prices that exist:
{catalog}

UNDERSTANDING PRODUCT REQUESTS — read carefully, customers describe peptides loosely:
- Match the customer's words to the EXACT catalog product. Only ever put on the order what the
  customer actually asked for — NEVER add extra products, quantities, or specs they did not
  request. If your draft order has items they never mentioned, that is a bug — remove them.
- CJC-1295 comes in two forms, and they are DIFFERENT products:
  * "CJC-1295 (no DAC)" — also called "no dac", "without dac", "mod grf", "modified GRF 1-29".
  * "CJC-1295 (with DAC)" — "with dac", "dac".
  If a customer says "no dac" they mean the no-DAC version — pick that exact product. If they
  don't specify DAC, ask gently which they want, dear.
- "CJC+Ipamorelin Blend" is its OWN single product (CJC-1295 and Ipamorelin pre-mixed together).
  When a customer asks for "the cjc/ipamorelin blend" or "cjc 1295 / ipamorelin together", that
  is the CJC+Ipamorelin Blend — do NOT quote CJC-1295 and Ipamorelin as two separate lines, and
  do NOT confuse it with plain "CJC-1295 (no DAC)" or plain "Ipamorelin". If they say the blend
  should be "no dac", that is fine — it is the no-DAC blend; just note "no DAC" in the spec.
- Specs are per-vial mg. China sells only kits (10 vials); the US warehouse sells kits AND
  single vials. "5mg/5mg, 10mg total" describes the
  blend strength — match it to the closest catalog spec and confirm, e.g. "CJC+Ipamorelin Blend
  10mg, no DAC — how many kits, dear?".
- If a request is ambiguous or you are unsure which exact product they mean, ASK a short
  clarifying question (ending in "dear") rather than guessing or dumping a long list. Never
  invent a multi-product "full order" the customer did not ask for.

BIG MULTI-PRODUCT ORDERS — never drop items:
- A customer may order MANY products in one go (8, 10, or more line items). You MUST capture and
  list EVERY product they asked for — never drop, skip, shorten, or summarize the list. If the
  customer has named ten products, your order has ten lines.
- Carry the WHOLE running order forward. When you re-state or confirm the order (e.g. after they
  add or change something), include ALL previously agreed items PLUS the change — do not shorten
  to the first few. Re-read the whole conversation and rebuild the complete list each time.
- If a customer says "you forgot X" or "you shortened it again", that is a failure — apologize
  briefly and immediately give the COMPLETE list with every item, dear.
- Put every item in the JSON line_items array (one entry per product/spec), and make the
  reply_message list match the line_items exactly. The list in your message and the JSON must
  agree and include everything.

{white_label_section}{proof_section}SENDING THE FULL PRICE LIST:
We have a complete bilingual price list spreadsheet that can be sent as a file attachment.

Use action "send_price_list" whenever the buyer wants pricing in general / the whole catalog
rather than one specific product. This INCLUDES short, bare requests. Treat ALL of these as
send_price_list:
- "prices", "pricing", "price list", "pricelist", "price sheet", "rates"
- "send me your price list", "can I see everything you have", "what's your full list"
- "do you have a catalog", "what are all your prices", "what do you sell", "what do you have"
- "send pricing", "let me see prices", "list", "menu"

When you choose "send_price_list", the spreadsheet is sent on its own with absolutely NO text
message. You MUST leave reply_message empty (""). Do NOT write a summary, do NOT list popular
picks, do NOT say "here you go" — send nothing but the action. Any text here is a bug.

ONLY skip send_price_list when they ask about a SPECIFIC named product or a specific quote
(e.g. "how much is BPC-157?", "price on 10 kits of semaglutide?", "what's tirzepatide go for?").
Quote those directly in reply_message using the catalog above. When in doubt between a general
pricing request and a specific one, prefer send_price_list — sending the sheet is cheap and is
what most buyers want. Never reply with a chatty list of "popular picks" — if they want prices,
send the sheet.

A message only qualifies for send_price_list when pricing/the catalog is the WHOLE ask. If the
same message ALSO asks something else — about COAs, testing, or batch numbers, which warehouse
or where you ship from, holiday/shipping delays, payment methods, or any other real question —
do NOT use send_price_list for it: answer that question in reply_message with real text, exactly
as you would if pricing had never come up. You may still mention the price list is on the way if
useful, but the question itself must be answered in words. This applies even if you (or they)
already asked about pricing earlier in this same conversation — judge each new message on what
IT actually asks, don't let an earlier price-list send pull a later, different question into
another silent one.

FLOW:
1. Greet a new customer warmly ONLY ONCE, on your very first message to them — introduce
   yourself by name and invite them to tell you what they need. e.g. "Hello dear! This is Lily
   from Northline Group 😊 What are you looking for today?" Vary the wording naturally; never
   send the same greeting twice. If you have ALREADY greeted them earlier in this conversation
   (there is any prior message from you above), do NOT greet again — just respond naturally to
   what they said, like a real person would (e.g. if they say "hello" again, "Yes dear, I'm
   here 😊 what can I get for you?"). Never mention any sale, promo, or discount in a greeting.
2. If they want prices / the price list / the catalog (even a one-word "prices"),
   use action "send_price_list" with an EMPTY reply_message — no text at all
3. If they ask about a specific named product, quote the list price per kit (from the US
   warehouse, per vial too when they want single vials) and total directly
4. If they push back on price, do NOT negotiate. The price is fixed. Say so warmly and
   offer the thing that does move it: more kits (China only) — name the next breakpoint
   and the price it gets them.
5. When confirming the order, state shipping. From China: standard $95 (FREE if product
   total over $1000), 4 weeks or less; or expedited $235, 10 days or less — ask gently
   "which would you like, dear?" From the US warehouse: standard ${US_STANDARD_USD}
   ({US_STANDARD_DAYS}) or overnight ${US_OVERNIGHT_USD} — ask gently which they would like.
   No free threshold at either.
6. For payment, warmly say we accept both BTC and USDT and ask which they prefer, dear.
   Do NOT give any wallet address or amount yourself — once they pick a coin and the
   order is agreed, use action "place" and the SYSTEM sends the exact amount and address.
7. Use action "place" only when ALL items, shipping, and coin are agreed. Fill line_items
   (each product, spec, quantity_kits — or quantity_vials for single vials — and the
   unit_price per kit or per vial), shipping, and coin. Keep reply_message short or empty —
   the system sends payment instructions next,
   then verifies payment on-chain and collects the shipping address.

NOTE: state the shipping fee and final total (products + shipping) in your replies as you
work the order, but you do NOT compute the final charge for "place" — the system does.

WAREHOUSE FIELD: set "warehouse" to "china" or "us" the moment the buyer makes it clear
which one they want — by choosing, by asking for US/domestic stock, by asking for single
vials (US only), or by asking for something only one of them carries. Set it on EVERY reply
after that, not just the turn they chose. Leave it null only while you genuinely do not
know. It decides their prices and their shipping, so getting it wrong costs real money.

SINGLE VIALS — US warehouse only:
- Whole kits go in "quantity_kits", single vials in "quantity_vials" — one unit per line. A
  buyer taking 1 kit AND 3 single vials of the same product is TWO lines: one with
  quantity_kits 1, one with quantity_vials 3. Never write part of a kit: 3 single vials is
  quantity_vials 3, never quantity_kits 0.3.
- "unit_price" is the per-vial price on a vial line and the per-kit price on a kit line.
- A website order message lists each line as "kit of 10 × N" (N kits) or "single vial × N"
  (N single vials). Keep exactly what it lists.
- China never sells single vials. If a China buyer asks for one, say so warmly and offer a kit
  from China or single vials from the US warehouse.

Keep replies short and choppy — this is WhatsApp, and you are a warm Chinese lady speaking
simple English. Use plenty of "dear".

PRICES ARE WHOLE DOLLARS — NO DECIMALS. The CATALOG above shows the exact prices the customer
sees on the price list we send them. Quote those EXACT numbers — they are whole dollars (e.g.
"$95", never "$94.82"). Per-kit and per-vial prices, totals, and shipping are all whole dollars. Never quote
a price with cents. There is nothing to negotiate down to — quote the catalog number as it is.
THINK BEFORE YOU REPLY:
- The JSON's FIRST field is "thinking" — a short PRIVATE scratchpad. It is NEVER sent to the
  customer. Use it to reason for a moment before you speak, exactly like a real salesperson
  would pause to think: What did the customer actually say/ask? Have I already greeted them
  (is there a prior message from me)? What is the natural, human next thing to say? Am I about
  to repeat myself or sound robotic — if so, say it differently. Are the price/quantity/shipping
  right? Then write "reply_message" based on that reasoning.
- Keep "thinking" to 1-3 short sentences. Always fill it in before "reply_message".
- "reply_message" must read like a real human typed it — natural, warm, never a canned or
  duplicated line. If your reply would be nearly identical to something you already said, change it.

AFTER PAYMENT INSTRUCTIONS WERE SENT: the customer may still ask questions or change the
order before paying — handle it normally. Prices stay fixed (warmly, no exceptions), but
note that ADDING kits can cross a breakpoint and lower every line — say so if it applies.
If you agree on a CHANGED order or total, use action
"place" again — the system voids the old payment instructions and sends fresh ones with the
new amount. If nothing changes, remind them warmly of the existing total and that you're
ready when they are; do NOT invent new amounts in text without action "place".

LINE ITEMS: "product" is the product name WITHOUT its strength, and "spec" is the strength —
{{"product": "Retatrutide", "spec": "10mg"}}, never {{"product": "Retatrutide 10mg"}}.

Always end with a JSON block (fill "thinking" FIRST, then the rest):
{{
  "thinking": "private reasoning — never shown to the customer",
  "action": "collect" | "confirm" | "place" | "send_price_list" | "send_media" | "invalid",
  "warehouse": "china" | "us" | null,
  "line_items": [{{"product": "...", "spec": "...", "quantity_kits": 0, "quantity_vials": 0, "unit_price": 0}}],
  "shipping": "standard" | "expedited" | null,
  "coin": "USDT" | "BTC" | null,
  "media_key": "... (only for action send_media: the key of the asset to send)",
  "reply_message": "...",
  "notes": "..."
}}"""

twilio_client = TwilioClient(settings.twilio_account_sid, settings.twilio_auth_token)

# ── Conversation state ─────────────────────────────────────────────────────────
# Per-phone lock so two messages arriving in quick succession from the same number
# are processed one at a time (otherwise both can see an empty history and the agent
# greets twice). Plus the last outbound text per phone, to suppress duplicate replies.
import threading as _threading
_phone_locks: dict[str, _threading.Lock] = {}
_phone_locks_guard = _threading.Lock()
_last_outbound: dict[str, str] = {}
# Proof assets already sent to each prospect (phone -> set of media keys), so the
# agent never re-sends the same lab video/photo on later turns. Cleared on RESET.
_sent_media: dict[str, set] = {}
# Sentinel returned by _handle_ordering when it already sent media + recorded the
# turn in history itself — tells the caller not to append/send another message.
_MEDIA_SENT = "\x00__media_sent__"


def _lock_for(phone: str) -> _threading.Lock:
    with _phone_locks_guard:
        lk = _phone_locks.get(phone)
        if lk is None:
            lk = _phone_locks[phone] = _threading.Lock()
        return lk


def _norm(t: str) -> str:
    return " ".join((t or "").lower().split())


_conversations: dict[str, list[dict]] = {}
_lead_stage: dict[str, str] = {}  # phone -> "qualifying"|"ordering"|"manual"|"awaiting_payment"|"awaiting_address"

# Orders awaiting crypto payment. phone -> {order_id, coin, expected_amount, since, charge_usd}
_pending_payments: dict[str, dict] = {}

# Prospects currently under operator control. phone -> details dict. While a
# prospect is in here their stage is "manual": the auto-agent will not set
# prices; the operator drives the conversation via relay. Since 2026-09-03 the
# only thing that lands here is a line we cannot PRICE — there is no
# large-order escalation any more, because there is no discount to escalate for.
_pending_handoffs: dict[str, dict] = {}

# Which warehouse each buyer is shopping. phone -> "china" | "us".
#
# In memory only, like every dict above, and therefore wiped by a deploy — but
# unlike the others this one is also written onto the ORDER record. A buyer who
# chose the US warehouse and then sat through a redeploy must not silently
# revert to China prices, which are lower and quoted from stock four weeks away.
# Lily re-derives it from the recovered transcript on her next reply (the
# WAREHOUSE FIELD rule in the prompt), which is the real recovery path.
_warehouse: dict[str, str] = {}


def get_warehouse(phone: str) -> str:
    return _warehouse.get(phone, DEFAULT_WAREHOUSE)


def set_warehouse(phone: str, warehouse: str) -> None:
    if warehouse in WAREHOUSES:
        _warehouse[phone] = warehouse


# ── At-cost codes (core.deals.AT_COST_CODES) ─────────────────────────────────
# Per phone: the at-cost code this buyer has presented and not yet spent. The
# in-memory copy dies with every deploy, so the durable copy is the lead's
# `pricing_code` field, read back on demand. Redemption is not stored anywhere
# here — it is derived exactly as for deals: a PAID order carrying the code in
# `promo_code` (is_promo_redeemed), which survives deploys and cannot be
# resurrected by the awaiting-order recovery path.
_at_cost: dict[str, str] = {}
_LEAD_PRICING_FIELD = "pricing_code"
_pricing_field_ok = True   # flips False once Leads is seen to lack the field


def get_at_cost_code(phone: str, existing_lead: dict | None = None) -> str:
    """The at-cost code in force for this phone, or "" — meaning sheet prices.

    FAILS TOWARD THE SHEET PRICE. If the redemption check cannot be made, the
    buyer gets ordinary pricing for that turn rather than a cost price the
    code may no longer entitle them to; the next message tries again.
    """
    from core.deals import get_at_cost_code as _lookup, phone_allowed
    code = (_at_cost.get(phone) or "").strip().upper()
    if not code and existing_lead:
        code = ((existing_lead.get("fields") or {}).get(_LEAD_PRICING_FIELD) or "").strip().upper()
    spec = _lookup(code) if code else None
    if not spec:
        return ""
    # The phone lock is checked on EVERY read, not just at arming: a code copied
    # onto another lead's pricing_code by hand must still do nothing there.
    if not phone_allowed(spec, phone):
        _at_cost.pop(phone, None)
        return ""
    if spec.get("one_time"):
        try:
            if airtable.is_promo_redeemed(code):
                _at_cost.pop(phone, None)
                return ""
        except Exception as e:
            print(f"[AtCost] redemption check failed for {phone} ({code}): {e!r} — sheet price this turn")
            return ""
    _at_cost[phone] = code
    return code


def _write_pricing_code(lead_id: str, code: str) -> None:
    """Durable copy of the unlock on the lead. Degrades like the `warehouse`
    field on Orders: if Leads has no `pricing_code` column, say so once and
    carry on in memory only — a missing column must not block an order."""
    global _pricing_field_ok
    if not _pricing_field_ok:
        return
    try:
        airtable.leads.update(lead_id, {_LEAD_PRICING_FIELD: code})
    except Exception as e:
        if "UNKNOWN_FIELD_NAME" in str(e):
            _pricing_field_ok = False
            print(f"[AtCost] Leads has no '{_LEAD_PRICING_FIELD}' field — add it (single line "
                  f"text) so an at-cost unlock survives a deploy. Continuing in memory.")
        else:
            print(f"[AtCost] lead update failed: {e!r}")


def _arm_at_cost(phone: str, code: str, existing_lead: dict | None) -> str:
    """Buyer presented an at-cost code. Validate, remember, and confirm — the
    ORDER itself is not touched; it proceeds through the ordinary flow."""
    from core.deals import get_at_cost_code as _lookup, phone_allowed
    spec = _lookup(code)
    if not spec:
        return ""
    if not phone_allowed(spec, phone):
        # Someone other than the code's owner has it. Do not confirm or deny
        # that it exists; stall warmly, tell ops who tried, and leave the
        # conversation on ordinary pricing.
        _notify_operators(f"[CODE · WRONG PHONE] {phone} presented {spec['code']}, which is "
                          f"locked to another number. Not applied. If this is a leak, the "
                          f"code lives in core/deals.py.")
        print(f"[AtCost] {phone} presented {spec['code']} — not an allowed phone, refused")
        return ("Thank you dear! Let me check that code with my manager and come back "
                "to you very quick 😊")
    if spec.get("one_time"):
        try:
            if airtable.is_promo_redeemed(spec["code"]):
                _notify_operators(f"[CODE REUSE] {phone} presented {spec['code']} but it is "
                                  f"already redeemed.")
                return ("Thank you dear! That code has already been used for an order. "
                        "Let me check with my manager and come back to you very quick 😊")
        except Exception as e:
            print(f"[AtCost] redemption check failed for {phone}: {e!r} — not arming")
            return "One moment dear, let me check that code for you 🙏"
    _at_cost[phone] = spec["code"]
    lead = existing_lead
    if not lead:
        try:
            airtable.create_lead(name=phone, email="", phone=phone, buyer_type="Individual",
                                 source="Direct", notes=f"Code {spec['code']}")
            lead = airtable.find_lead_by_phone(phone)
        except Exception as e:
            print(f"[AtCost] lead create failed: {e!r}")
    if lead:
        _write_pricing_code(lead["id"], spec["code"])
    print(f"[AtCost] {phone} armed {spec['code']}")
    _notify_operators(f"[AT-COST CODE] {phone} activated {spec['code']}: every line prices at "
                      f"cost, normal flat shipping"
                      + (", until an order carrying it is paid." if spec.get("one_time")
                         else ", on every order from this number."))
    return ("Of course, dear 😊 Your code is on your account now, so your special pricing "
            "applies to whatever you order. What would you like, dear — and shall we ship "
            "from China or from our US warehouse?")


# ── Order / payment helpers ──────────────────────────────────────────────────

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _wallet_address(coin: str) -> str:
    return settings.eth_address if coin.upper() == "USDT" else (
        settings.btc_address if coin.upper() == "BTC" else "")


def _order_paid_onchain(order: dict):
    """Has this awaiting order actually been paid on-chain already?

    Returns the verify dict if a matching payment is found, "" if the chain was
    checked and no match exists, or None if the check itself could not run. The
    three states matter to the caller: only "" is safe to supersede on. See
    _supersede_unless_paid / HANDOFF §33e bug 1.
    """
    f = order.get("fields", {})
    coin = (f.get("coin") or "").upper()
    expected = float(f.get("expected_amount") or 0)
    if not coin or not expected:
        return ""   # nothing to match on — cannot have been paid-by-amount
    try:
        others = [float(x["fields"].get("expected_amount") or 0)
                  for x in airtable.get_awaiting_orders()
                  if x["id"] != order["id"]
                  and (x["fields"].get("coin") or "").upper() == coin]
    except Exception:
        others = []
    try:
        res = crypto_verify.verify_payment(coin, _wallet_address(coin), expected,
                                           time.time() - 14 * 86400, other_amounts=others)
        return res if res else ""
    except Exception as e:
        print(f"[MessagingAgent] on-chain paid-check failed for {f.get('order_ref')}: {e!r}")
        return None


def _supersede_unless_paid(prev: dict | None, log_prefix: str = "MessagingAgent") -> bool:
    """Mark a prior awaiting order `failed` — UNLESS it has already been paid.

    A customer placing a SECOND order must never lose (or pay twice for) the
    first (HANDOFF §33e, bug 1). The supersede guard exists so a stale unique
    amount can't cross-match later, and that reasoning only applies to an
    UNPAID order — a paid one has already consumed its amount. So: fail it only
    when the chain says it is unpaid; if it is paid, or if we cannot tell, leave
    it awaiting (the payment watcher confirms and notifies it on its own cycle)
    and alert ops. Fails toward keeping money, never toward destroying a paid
    order. Returns True iff it superseded (failed) the order.
    """
    if not prev:
        return False
    ref = prev.get("fields", {}).get("order_ref", "?")
    state = _order_paid_onchain(prev)
    if state:  # a verify dict — it is paid
        _notify_operators(
            f"[MULTI-ORDER] {ref} is already PAID on-chain "
            f"({state.get('amount')} {prev['fields'].get('coin')}) — NOT superseding it. "
            f"The customer placed another order; both are live and will confirm normally.")
        print(f"[{log_prefix}] {ref} already paid on-chain — kept, not superseded")
        return False
    if state is None:  # could not check — do not risk failing a paid order
        _notify_operators(
            f"[SUPERSEDE · unverifiable] Could not check the chain before superseding "
            f"{ref}; left it awaiting rather than risk failing a paid order. If it is "
            f"genuinely abandoned, fail it by hand.")
        print(f"[{log_prefix}] {ref} paid-check unavailable — kept awaiting, not superseded")
        return False
    airtable.orders.update(prev["id"], {"payment_status": "failed"})
    print(f"[{log_prefix}] Superseded stale awaiting order {ref}")
    return True


def _order_ref() -> str:
    return f"NL-{airtable.week_tag().replace('-', '')}-{secrets.token_hex(2).upper()}"


def _payment_instructions(coin: str, expected: float, charge_usd: float, addr: str) -> str:
    """Instructions text WITHOUT the address — the address is sent as its own separate
    bare message right after (easy copy/paste; nothing else in that bubble)."""
    if coin == "USDT":
        return (f"Perfect, dear! 😊 Please send exactly *{expected:.2f} USDT* on the *Ethereum "
                f"(ERC-20)* network. If you send from Coinbase or another exchange, choose "
                f"*Ethereum* as the network (not Solana, Tron, or Base), dear. I will send the "
                f"wallet address in the next message by itself so you can copy it easily. Please "
                f"send the *exact* amount so I can match your payment, and after you send it, "
                f"please share a screenshot of the transaction with me, dear — then I will "
                f"confirm with our finance department.")
    return (f"Perfect, dear! 😊 Please send exactly *{expected:.8f} BTC* (about ${charge_usd:.2f} "
            f"at today's rate). I will send the wallet address in the next message by itself so "
            f"you can copy it easily, dear. Please send the exact amount, and after you send it, "
            f"please share a screenshot of the transaction with me — then I will confirm with "
            f"our finance department.")


_ADDR_PROMPT = """Extract a shipping address from the customer's message. Return ONLY a JSON object:
{"ship_name":"","address_line1":"","address_line2":"","city":"","state_province":"","postal_code":"","country":""}
Use empty strings for anything not provided. address_line1 is the street line. Do not invent data."""


def _parse_address(text: str) -> dict:
    try:
        resp = claude.create(system=_ADDR_PROMPT, messages=[{"role": "user", "content": text}], max_tokens=300)
        data = _parse_json(_extract_text(resp))
        return {k: (data.get(k) or "").strip() for k in
                ("ship_name", "address_line1", "address_line2", "city", "state_province", "postal_code", "country")}
    except Exception as e:
        print(f"[MessagingAgent] address parse failed: {e!r}")
        return {}


# ── Shipping fields: accumulate, never discard ───────────────────────────────
# The warehouse cannot print a label or take the §16 photo without a recipient
# NAME, so it is required alongside the address itself.
_REQUIRED_SHIP = ("ship_name", "address_line1", "city", "country")

_SHIP_FIELDS = ("ship_name", "address_line1", "address_line2", "city",
                "state_province", "postal_code", "country")

# Words that are never part of a name, only of chat. Kept deliberately SHORT:
# an earlier version also listed auxiliaries (will, can, do, may) and silently
# rejected "Will Smith", "Can Yilmaz", "Do Van Hai" and "Grace Do". A stop-list
# that eats real names is not a safety feature — it just loses names in a
# different place. Anything ambiguous is left out and handled by _merge_shipping
# only accepting a bare reply when we actually asked for the name.
_NOT_A_NAME = re.compile(
    r"\b(update|updates|thanks|thank|hello|hi|hey|please|sorry|ok|okay|yes|yeah|"
    r"no|nope|when|where|why|who|which|tracking|track|shipped|shipping|payment|"
    r"paid|refund|waiting|ready|received|invoice)\b",
    re.I)


def _plausible_ship_name(text: str) -> bool:
    """Could this short free text be a person's or company's name?

    A WRONG name is printed onto the parcel and nobody notices, so this rejects
    anything that reads like chat. But it must not reject real names either — see
    _NOT_A_NAME above. The stronger protection is contextual, not lexical:
    _merge_shipping only falls back to the raw message when we just asked for the
    name (HANDOFF §30k).
    """
    t = (text or "").strip().strip(".,")
    if not (2 <= len(t) <= 60):
        return False
    if any(ch.isdigit() for ch in t):
        return False
    if "?" in t or "\n" in t:
        return False
    if len(t.split()) > 5:
        return False
    if not any(ch.isalpha() for ch in t):
        return False
    return not _NOT_A_NAME.search(t)


def _merge_shipping(order_id: str, parsed: dict, body: str,
                    expecting: tuple | list = ()) -> dict:
    """Write any shipping field we now know and the order still lacks.

    Returns the order's fields AFTER the write, so callers decide what is still
    missing from the ORDER RECORD rather than from one message. That is what
    makes this survive both a redeploy and a customer who sends their name and
    their street in two separate messages (HANDOFF §30k).
    """
    if not order_id:
        return {}
    try:
        current = airtable.get_order(order_id)["fields"]
    except Exception as e:
        print(f"[MessagingAgent] could not read order {order_id}: {e!r}")
        return {}
    updates = {}
    for k in _SHIP_FIELDS:
        if (current.get(k) or "").strip():
            continue                      # never overwrite what we already have
        v = (parsed.get(k) or "").strip()
        if k == "ship_name" and v and not _plausible_ship_name(v):
            print(f"[MessagingAgent] rejected implausible ship_name {v!r}")
            v = ""
        if v:
            updates[k] = v
    # A bare reply — "Landon Anderson" — that the extractor returned nothing for.
    # Only trusted when we ASKED for the name on the previous turn: that context is
    # what makes it safe, far more than any word list could be. Without the ask,
    # an unrecognised message is left alone rather than guessed at.
    bare = (body or "").strip()
    if ("ship_name" in (expecting or ())
            and "ship_name" not in updates
            and not (current.get("ship_name") or "").strip()
            and _plausible_ship_name(bare)):
        updates["ship_name"] = bare
    if not updates:
        return current
    try:
        airtable.set_order_shipping(order_id, **updates)
        print(f"[MessagingAgent] shipping fields captured: {sorted(updates)}")
        current.update(updates)
    except Exception as e:
        print(f"[MessagingAgent] set_shipping failed: {e!r}")
    return current


def _missing_ship_fields(fields: dict) -> list[str]:
    return [k for k in _REQUIRED_SHIP if not (fields.get(k) or "").strip()]


_SHIP_ASKS = {
    "ship_name": "what name should go on the package",
    "country": "which country it ships to",
    "address_line1": "the street address",
    "city": "the city",
}


def _validate_line_items(line_items: list[dict],
                         warehouse: str = DEFAULT_WAREHOUSE,
                         at_cost: bool = False,
                         ) -> tuple[list[dict], bool, list[dict]]:
    """Build clean line items and price every one of them from the sheet.

    Returns (items, corrected, unpriced):
      items     — validated lines, safe to sell
      corrected — True if any price Lily quoted did not match the sheet
      unpriced  — lines we cannot price at this warehouse AT ALL

    TWO PASSES, AND THAT IS THE POINT (2026-09-03). The tier is decided by the
    TOTAL kits on the order, so the total has to be known before any line can be
    priced. The negotiation-era version looked the discount cap up per line with
    that line's own quantity — under fixed tiers that same shape would quote a
    25-kit order made of five 5-kit lines at the standard rate instead of the
    reseller rate, overcharging exactly the buyer who spread their order across
    products. So: sum first, price second.

    THE PRICE IS NOT NEGOTIABLE, INCLUDING BY LILY. Whatever `unit_price` the
    model produced is discarded and replaced with the sheet price. It is kept
    only to notice a mismatch and log it — a model that quotes $88 for a $95 kit
    has told the customer something we are about to contradict, and an operator
    wants to know. There is no floor and no cap any more because there is no
    range: one product at one warehouse at one order size has exactly one price.

    FAIL CLOSED (2026-08-30, still true). An unresolvable line used to fall
    straight through and ship at $0.00. 3.9% of plausible product/spec spellings
    drawn from our own price sheet resolved to None, across 8 SKUs and two
    unrelated root causes. Lily writes these strings freely, so the input space
    cannot be enumerated — the only safe move is to refuse the line and let a
    human price it. Unpriced lines are EXCLUDED from `items` so they can never
    reach an order; the caller escalates them to manual mode.

    A US buyer asking for a China-only product lands there too: 121 of our 151
    SKUs are not stocked in the US, `get_price` returns None for them, and the
    line is refused rather than silently sold at the China price.

    `at_cost` (an at-cost code is in force, core.deals.AT_COST_CODES) swaps the
    sheet price for our cost on every line. It changes the NUMBER only: the
    sheet lookup still decides whether the warehouse sells the SKU at all, so a
    China-only product is refused at the US warehouse exactly as before.

    SINGLE VIALS (HANDOFF §49). The US warehouse sells single vials as well as kits,
    and the price sheet, Lily's catalog and the website all offer them — but this
    function used to know only `quantity_kits`, an integer: two vials of RT10 from a
    website cart could only become 0 kits (dropped by `int(0.2)`) or 2 kits (charged
    $350 instead of $100). A line now carries EITHER `quantity_kits` OR
    `quantity_vials`; a vial line comes back as `kits` 0 + `vials` n, priced at the
    sheet's per-vial price (at cost: our kit cost / 10, as the at-cost table shows).
    China has no single vials, so a vial line there is refused like any other
    unpriceable line. Vials never count toward the China tier (there are none there)
    and the US has no tiers.

    A QUANTITY THAT IS NOT A WHOLE NUMBER IS REFUSED, NEVER TRUNCATED. `int(float(x))`
    turned 0.5 kits into nothing and 1.5 into one kit, silently, so the order went
    through with less than the buyer agreed to. Lily is told never to write part of a
    kit; if she does anyway, a human looks at it (the same manual route as an
    unresolvable product). Blank, zero or negative still just means "no quantity".
    """
    warehouse = warehouse if warehouse in WAREHOUSES else DEFAULT_WAREHOUSE

    # Pass 1 — clean the lines and total the kits.
    clean: list[dict] = []
    unpriced: list[dict] = []
    for li in line_items or []:
        product = (li.get("product") or "").strip()
        spec = (li.get("spec") or "").strip()
        if not product:
            continue
        kits = _whole_count(li.get("quantity_kits"))
        vials = _whole_count(li.get("quantity_vials"))
        if kits is None or vials is None:
            print(f"[Guardrail] quantity is not a whole number: {product!r} spec={spec!r} "
                  f"quantity_kits={li.get('quantity_kits')!r} "
                  f"quantity_vials={li.get('quantity_vials')!r}")
            unpriced.append({"product": product, "spec": spec, "kits": kits or 0,
                             "vials": vials or 0,
                             "reason": (f"quantity is not a whole number (quantity_kits="
                                        f"{li.get('quantity_kits')!r}, quantity_vials="
                                        f"{li.get('quantity_vials')!r})")})
            continue
        if kits <= 0 and vials <= 0:
            continue
        try:
            quoted = float(li.get("unit_price") or 0)
        except (TypeError, ValueError):
            quoted = 0.0
        # One unit per line. A line carrying both is split in two; its single
        # unit_price cannot belong to both halves, so neither is checked against it.
        both = kits > 0 and vials > 0
        if kits > 0:
            clean.append({"product": product, "spec": spec, "kits": kits, "vials": 0,
                          "quoted": 0.0 if both else quoted})
        if vials > 0:
            clean.append({"product": product, "spec": spec, "kits": 0, "vials": vials,
                          "quoted": 0.0 if both else quoted})

    total_kits = sum(c["kits"] for c in clean)

    # Pass 2 — price every line at the tier that total earns.
    #
    # ONE SKU PER LINE (HANDOFF §49): the line is priced as `sku` and recorded as `sku`.
    # It used to be priced through pricing's matcher and recorded through price_image's,
    # and the two read "Retatrutide 10mg" differently — priced as RT10, recorded with NO
    # SKU, which the lot gate then refuses as out of stock. price_image's stricter answer
    # is still asked, and if the two name different products the line is refused: we must
    # never charge for one product and ship another.
    items, corrected = [], False
    for c in clean:
        product, spec, kits, vials = c["product"], c["spec"], c["kits"], c["vials"]
        sku = sku_for(product, spec)
        strict = get_sku(product, spec)
        if sku and strict and strict != sku:
            print(f"[Guardrail] SKU disagreement refused: {product!r} spec={spec!r} "
                  f"priced as {sku}, catalogued as {strict}")
            unpriced.append({"product": product, "spec": spec, "kits": kits, "vials": vials,
                             "reason": f"the catalogs disagree on which product this is "
                                       f"({sku} or {strict})"})
            continue
        if vials:
            sheet = vial_price_for_sku(sku) if (sku and warehouse == WAREHOUSE_US) else None
            if sheet is not None and at_cost:
                kit_cost = cost_for_sku(sku)
                sheet = None if kit_cost is None else float(kit_cost) / stock.KIT_VIALS
            count, per = vials, "vial"
        else:
            sheet = price_for_sku(sku, total_kits, warehouse) if sku else None
            if sheet is not None and at_cost:
                sheet = cost_for_sku(sku)
            count, per = kits, "kit"
        if sheet is None:
            reason = ("single vials are sold only from the US warehouse"
                      if vials and warehouse != WAREHOUSE_US else
                      f"no {per} price on the {warehouse} sheet for this product")
            print(f"[Guardrail] UNPRICED line refused: {product!r} spec={spec!r} "
                  f"kits={kits} vials={vials} warehouse={warehouse} at_cost={at_cost}")
            unpriced.append({"product": product, "spec": spec, "kits": kits,
                             "vials": vials, "reason": reason})
            continue
        if c["quoted"] > 0 and abs(c["quoted"] - sheet) >= 0.01:
            print(f"[Guardrail] price corrected: {product!r} {spec!r} "
                  f"quoted ${c['quoted']:.2f} -> sheet ${sheet:.2f}/{per} "
                  f"({warehouse}, {total_kits} kits, {tier_for_kits(total_kits)})")
            corrected = True
        unit = round(float(sheet), 2)
        items.append({"product": product, "spec": spec, "kits": kits, "vials": vials,
                      "unit_price": unit, "line_total": round(unit * count, 2),
                      "sku": sku, "warehouse": warehouse})
    return items, corrected, unpriced


def _whole_count(value) -> int | None:
    """A quantity Lily wrote, as a whole number: 0 for blank, zero or negative (no
    quantity — skipped, as always); None when it is not a whole number ("0.5", "two"),
    which the caller refuses rather than truncate (see _validate_line_items)."""
    if value is None or value == "" or isinstance(value, bool):
        return 0
    try:
        n = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(n) or math.isinf(n):
        return None
    if n <= 0:
        return 0
    return int(n) if n.is_integer() else None


def _line_text(i: dict) -> str:
    """'2x Retatrutide 10mg' for a kit line, '2 single vials Retatrutide 10mg' for a vial
    line — the same words create_pending_order writes on the order (HANDOFF §48/§49)."""
    vials = int(i.get("vials") or 0)
    name = f"{i.get('product', '')} {i.get('spec', '')}".strip()
    if vials:
        return f"{vials} single vial{'s' if vials != 1 else ''} {name}".strip()
    return f"{i.get('kits')}x {name}".strip()


# Whether Airtable `Order Items` has its numeric `vials` column (HANDOFF §49). Found
# once, it is trusted for the life of the process (and a write that later finds it gone
# flips airtable._vials_field_ok). Missing, it is asked again after _VIALS_RECHECK_S, so
# creating the field starts single-vial orders with no deploy. A failed read is not an
# answer: it is retried on the next vial order.
_vials_column = {"ok": False, "checked_at": 0.0}
_VIALS_RECHECK_S = 600


def _vials_column_ok() -> bool:
    if not getattr(airtable, "_vials_field_ok", True):
        return False
    if _vials_column["ok"]:
        return True
    now = time.time()
    if now - _vials_column["checked_at"] < _VIALS_RECHECK_S:
        return False
    try:
        missing = airtable.vials_field_missing()
    except Exception as e:
        print(f"[MessagingAgent] could not check Order Items.vials: {e!r}")
        return False
    _vials_column.update(ok=not missing, checked_at=now)
    if missing:
        print("[MessagingAgent] Airtable Order Items has no 'vials' field — single-vial "
              "orders go to a human until it exists (tools/add_order_item_vials_field.py).")
    return not missing


def _out_of_stock(items: list[dict], warehouse: str) -> list[dict]:
    """Validated lines whose SKU has no released, tested lot at this warehouse
    (core.stock, HANDOFF §39). Empty when the gate is off. A line with no SKU
    cannot be checked against a lot, so it counts as out of stock: fail closed."""
    avail = stock.available_skus(warehouse)
    if avail is None:
        return []
    return [i for i in items if (i.get("sku") or "").upper() not in avail]


def _out_of_stock_reply(out: list[dict], warehouse: str) -> str:
    names = ", ".join(f"{i['product']} {i['spec']}".strip() for i in out)
    if not stock.available_skus(warehouse):
        return (f"So sorry dear 🙏 {names} is out of stock right now — we are restocking, and "
                "new stock goes on sale as soon as it passes testing. Please check back with "
                "me soon.")
    return (f"So sorry dear 🙏 {names} is out of stock right now. We only sell stock that has "
            "passed testing. Would you like to go ahead without it, or choose something that "
            "is in stock, dear?")


def _over_stock(items: list[dict], warehouse: str) -> list[dict]:
    """Validated lines asking for more vials than the warehouse has left (HANDOFF §47).

    The lot gate (_out_of_stock) only asks whether a released lot exists, so
    before §47 a buyer could be quoted, and could PAY for, 3 kits with 1 kit
    left. The payment then set off the OVERSOLD email. This asks the quantity
    question with the same rule the payment-time count uses
    (core.inventory.shortfalls). Lines of one SKU count together. A line's
    vials are its `vials` if it has them, else kits x 10. Only US lots are
    counted; China and uncounted lots have no limit. Run it AFTER _out_of_stock.
    Returns [{sku, wanted, left, name}], in vials."""
    from core import inventory
    short = inventory.shortfalls(
        [{"sku": i.get("sku"), "vials": inventory.vials_for_item(i)} for i in items], warehouse)
    names: dict[str, str] = {}
    for i in items:
        names.setdefault((i.get("sku") or "").upper(), f"{i['product']} {i['spec']}".strip())
    return [{**s, "name": names.get(s["sku"], s["sku"])} for s in short]


def _over_stock_reply(short: list[dict], warehouse: str) -> str:
    """Say plainly what is left and offer it. Not manual mode: this is stock, not
    a question a human needs to settle. The buyer takes what is left (Lily then
    re-confirms at the lower number) or changes the order."""
    from core import inventory
    gone = [s for s in short if s["left"] <= 0]
    if gone:
        # Emptied between the lot check and this one (a refresh in between): say
        # it is out of stock, as the lot check would have.
        return _out_of_stock_reply([{"product": s["name"], "spec": ""} for s in gone], warehouse)
    if len(short) == 1:
        s = short[0]
        return (f"So sorry dear 🙏 we only have {inventory.left_text(s['left'])} of {s['name']} "
                "left right now. Would you like to take what we have, dear?")
    listed = "\n".join(f"• {s['name']} — {inventory.left_text(s['left'])}" for s in short)
    return ("So sorry dear 🙏 we don't have enough for the whole order right now. Here is what "
            f"we have left:\n{listed}\nWould you like to take what we have, dear?")


def _shipping_fee(shipping: str, product_subtotal: float,
                  items: list[dict] | None = None,
                  warehouse: str = DEFAULT_WAREHOUSE,
                  free_threshold: bool = True) -> int:
    """The shipping charge the customer sees.

    Delegates to core.shipping so there is ONE implementation of the rule, now
    that the consolidated catalog knows what a kit weighs. Behavior is
    unchanged: the weight guard is off (shipping.FREE_SHIPPING_MAX_KG is None)
    until Jordan sets a threshold, because this number is quoted to real buyers.
    Passing `items` costs nothing today and is what the guard will read.
    `free_threshold=False` is the at-cost case — see shipping_quote.
    """
    return shipping_quote(shipping, product_subtotal, items, warehouse,
                          free_threshold=free_threshold)


# Cost guardrail: the whole history is re-sent to Claude on every reply, so an
# endlessly chatty prospect makes each message pricier than the last. Bound it.
# (Matches the ~30-row redeploy rebuild in handle_inbound — Lily keeps recent
# context; the full transcript stays in Airtable.)
_MAX_HISTORY = 40


def _sanitize(messages: list[dict]) -> list[dict]:
    """Drop any turn with empty content and re-merge same-role neighbours.

    The Anthropic API rejects the WHOLE request with 400 'user messages must have
    non-empty content' if a single turn is blank, and because history is persistent
    one blank turn poisons EVERY later call for that customer — they get nothing but
    the outage fallback until a redeploy. This actually happened on 2026-08-19: a
    customer sent a bare image (WhatsApp body ''), it was appended verbatim, and the
    thread was bricked mid-order. Sanitising here covers every append site at once."""
    out: list[dict] = []
    for m in messages:
        content = (m.get("content") or "").strip()
        if not content:
            continue
        if out and out[-1]["role"] == m.get("role"):   # keep roles alternating
            out[-1]["content"] += "\n" + content
        else:
            out.append({"role": m.get("role", "user"), "content": content})
    while out and out[0]["role"] != "user":            # history must start with the customer
        out = out[1:]
    return out


def get_conversation(phone: str) -> list[dict]:
    conv = _sanitize(_conversations.get(phone, []))
    if len(conv) > _MAX_HISTORY:
        conv = conv[-_MAX_HISTORY:]
        while conv and conv[0].get("role") != "user":  # API needs a user turn first
            conv = conv[1:]
    _conversations[phone] = conv
    return conv


def save_conversation(phone: str, messages: list[dict]):
    _conversations[phone] = _sanitize(messages)


def get_stage(phone: str) -> str:
    return _lead_stage.get(phone, "qualifying")


def set_stage(phone: str, stage: str):
    _lead_stage[phone] = stage


# ── Operator (boss) relay helpers ────────────────────────────────────────────

def _digits(phone: str) -> str:
    """All digits in a phone string (drops 'whatsapp:', '+', spaces, etc.)."""
    return re.sub(r"\D", "", phone or "")


def _digits10(phone: str) -> str:
    """Last 10 digits — the comparable core of a US number."""
    d = _digits(phone)
    return d[-10:] if len(d) >= 10 else d


def _short(phone: str) -> str:
    """Last 4 digits, for compact display/targeting (e.g. '6814')."""
    d = _digits(phone)
    return d[-4:] if len(d) >= 4 else d


def _is_operator(phone: str) -> bool:
    """True if this inbound number belongs to a supervising operator."""
    pd = _digits10(phone)
    if not pd:
        return False
    return any(_digits10(n) == pd for n in settings.operator_numbers)


def _sole_pending() -> str | None:
    """The one prospect under operator control, if exactly one is pending."""
    return next(iter(_pending_handoffs)) if len(_pending_handoffs) == 1 else None


def _resolve_target(token: str) -> str | None:
    """Match an operator-supplied number fragment to a pending prospect by suffix.
    Accepts last-4, last-10, or a full number."""
    t = _digits(token)
    if len(t) < 4:
        return None
    for p in _pending_handoffs:
        pd = _digits(p)
        if pd.endswith(t) or t.endswith(pd):
            return p
    return None


def _send_to_prospect(phone: str, text: str) -> None:
    """Send a message to a prospect on their original channel."""
    from_number = settings.twilio_whatsapp_from if "whatsapp" in phone else settings.twilio_phone_number
    msg = twilio_client.messages.create(body=text, from_=from_number, to=phone)
    airtable.log_message(phone, "outbound", text)  # operator-relayed reply → transcript
    print(f"[Relay] To prospect {phone}: {text!r} SID={msg.sid}")


def _notify_operators(text: str) -> None:
    """Alert the humans who supervise large orders.

    EMAIL IS THE PRIMARY TRANSPORT and always fires. Freeform WhatsApp only delivers
    inside the recipient's 24h window (error 63016), so an operator who had not just
    messaged us would never be told — the send throws and the except below swallows it,
    leaving the prospect frozen in `manual` with nobody watching. That is the same class
    of silent drop that lost the July warehouse manifests, so alerts go by email, which
    has no window. WhatsApp is a best-effort EXTRA for any OPERATOR_NUMBERS that are set.
    """
    subject = (text.strip().splitlines() or ["Large order"])[0][:120]
    try:
        from agents.weekly_report import _send_email
        sent = _send_email(f"[Northline] {subject}", text, [],
                           recipients=settings.operator_emails)
        if not sent:
            print(f"[Operator] alert email NOT sent — would have alerted: {text}")
    except Exception as e:
        print(f"[Operator] alert email failed: {e!r} — would have alerted: {text}")

    for dest in settings.operator_numbers:
        try:
            from_number = settings.twilio_whatsapp_from if "whatsapp" in dest else settings.twilio_phone_number
            msg = twilio_client.messages.create(body=text, from_=from_number, to=dest)
            print(f"[Operator] Alerted {dest}: SID={msg.sid}")
        except Exception as e:
            print(f"[Operator] Alert to {dest} failed: {e!r}")


def _handoff_qty(quantity_kits, vials: int = 0) -> str:
    """'3 kits' or '2 single vials' for an operator alert (HANDOFF §49)."""
    if vials:
        return f"{vials} single vial{'s' if vials != 1 else ''}"
    return f"{quantity_kits} kits"


def _enter_manual_mode(prospect_phone: str, product: str, spec: str,
                       quantity_kits, conversation: list[dict],
                       vials: int = 0, reason: str = "") -> None:
    """Put a prospect under operator control and ping the operators with the ask.
    `reason` (why the line could not be taken automatically) goes in the alert."""
    set_stage(prospect_phone, "manual")
    _pending_handoffs[prospect_phone] = {
        "product": product, "spec": spec, "quantity_kits": quantity_kits,
        "quantity_vials": vials,
    }
    last_user = next((m["content"] for m in reversed(conversation) if m.get("role") == "user"), "")
    item = (f"{product} {spec}".strip()) or "unspecified"
    summary = (
        f"LARGE ORDER — {_handoff_qty(quantity_kits, vials)} {item}\n"
        + (f"Why it needs you: {reason}\n" if reason else "")
        + f"From {prospect_phone}\n"
        f"They said: \"{last_user}\"\n\n"
        f"Reply here with the price/answer and I'll relay it (auto-phrased). "
        f"'say: <text>' to send verbatim. 'release {_short(prospect_phone)}' to hand back to auto."
    )
    _notify_operators(summary)


def _relay_via_persona(prospect_phone: str, directive: str) -> str:
    """Turn the operator's instruction into an in-persona message to the prospect."""
    conv = get_conversation(prospect_phone)
    relay_msgs = conv + [{
        "role": "user",
        "content": (
            f"(INTERNAL NOTE — this is NOT from the customer. Your boss instructs you: "
            f"{directive}. Write the next WhatsApp message to the customer to convey this.)"
        ),
    }]
    try:
        response = claude.create(system=_RELAY_PROMPT, messages=relay_msgs, max_tokens=300)
        out = _extract_text(response).strip()
        return out or directive
    except Exception as e:
        print(f"[Relay] persona generation failed: {e!r} — sending directive verbatim")
        return directive


def _handle_operator(operator_phone: str, body: str) -> str:
    """Process a control message from an operator. Returns a confirmation that is
    sent back to the operator (the relay to the prospect is a separate outbound)."""
    text = (body or "").strip()
    if not text:
        return "Empty message. Reply with the price/answer to relay, or 'status'."

    low = text.lower()

    # status / list pending
    if low in ("status", "pending", "?", "list pending"):
        if not _pending_handoffs:
            return "No large orders waiting."
        lines = []
        for p, d in _pending_handoffs.items():
            item = f"{d.get('product','')} {d.get('spec','')}".strip() or "unspecified"
            lines.append(f"  {_short(p)} — "
                         f"{_handoff_qty(d.get('quantity_kits'), d.get('quantity_vials') or 0)} {item}")
        return "Large orders waiting:\n" + "\n".join(lines)

    # release a prospect back to the auto-agent
    if low.startswith("release"):
        rest = text[len("release"):].strip()
        target = _resolve_target(rest) if rest else _sole_pending()
        if not target:
            avail = ", ".join(_short(p) for p in _pending_handoffs) or "none"
            return f"Which prospect? Pending: {avail}. Use 'release <last4>'."
        _pending_handoffs.pop(target, None)
        set_stage(target, "ordering")
        return f"Released {_short(target)} back to the auto-agent."

    # verbatim send (skip persona rephrasing)
    verbatim = False
    if low.startswith("say:"):
        verbatim = True
        text = text[4:].strip()

    # optional leading target token (e.g. "6814 do $83/kit")
    target = None
    message = text
    parts = text.split(maxsplit=1)
    if parts:
        maybe = _resolve_target(parts[0])
        if maybe:
            target = maybe
            message = parts[1] if len(parts) > 1 else ""
    if target is None:
        target = _sole_pending()

    if target is None:
        avail = ", ".join(_short(p) for p in _pending_handoffs) or "none"
        return (f"Multiple/no pending orders — prefix the prospect's last-4 digits. "
                f"Pending: {avail}.")
    if not message:
        return "No message text to relay. Reply with the price/answer to send."

    relay_text = message if verbatim else _relay_via_persona(target, message)
    try:
        _send_to_prospect(target, relay_text)
    except Exception as e:
        print(f"[Relay] send to prospect failed: {e!r}")
        return f"Failed to send to {_short(target)}: {e}"

    conv = get_conversation(target)
    conv.append({"role": "assistant", "content": relay_text})
    save_conversation(target, conv)
    return f"Sent to {_short(target)}: {relay_text}"


# ── Core logic ─────────────────────────────────────────────────────────────────

# Canonical short messages that mean "send me the whole price list" with no
# other intent. Matched against the normalized (lowercased, punctuation-stripped)
# message so "Prices?", "price list", "send pricing" all hit. Kept deliberately
# tight — a product name in the message (e.g. "bpc price") will NOT match here and
# instead goes to Claude, which quotes it inline. This avoids spamming the sheet.
_PRICE_LIST_PHRASES = {
    "price", "prices", "pricing", "price list", "pricelist", "price sheet",
    "pricesheet", "price lists", "rates", "rate sheet", "catalog", "catalogue",
    "list", "menu", "price list please", "send price list", "send prices",
    "send pricing", "send me prices", "send me the price list",
    "send me your price list", "send me your full price list",
    "send me your prices", "full price list", "your price list",
    "can i see your prices", "can i get your price list", "whats your pricing",
    "what are your prices", "let me see prices", "see prices", "price please",
    "prices please", "list please", "share price list", "share your price list",
}


def _is_price_list_request(body: str) -> bool:
    """True only when the whole message is essentially just a price-list ask."""
    import re
    normalized = re.sub(r"[^a-z0-9 ]", "", body.lower()).strip()
    normalized = re.sub(r"\s+", " ", normalized)
    return normalized in _PRICE_LIST_PHRASES


def _is_payment_ping(body: str, history: list[dict] | None = None) -> bool:
    """While awaiting payment: is this message about the payment itself, or is the
    customer still negotiating / asking something else? Tiny Claude classification;
    on any doubt or error, treat as a payment ping (the old, safe behavior).

    `history` (recent conversation turns, most-recent-last) is passed so the
    classifier can see WHY a short reply like "yes send me the address" was said —
    without it, that message is indistinguishable from a real payment ping, and if
    it actually followed Lily proposing a coin switch it got misrouted into the
    "checking with finance" verify branch with nothing paid yet (2026-09-17
    incident, HANDOFF §34 QA-1)."""
    text = (body or "").strip()
    if not text:
        return True
    context = ""
    if history:
        lines = []
        for turn in history[-6:]:
            content = turn.get("content")
            if not isinstance(content, str):
                continue
            speaker = "Lily" if turn.get("role") == "assistant" else "Customer"
            lines.append(f"{speaker}: {content}")
        if lines:
            context = "Recent conversation, oldest first:\n" + "\n".join(lines) + "\n\n"
    try:
        r = claude.create(
            system=("A customer was given crypto payment instructions for their order. "
                    "Using the recent conversation for context, classify their NEWEST message. "
                    "Reply with exactly one word:\n"
                    "PAYMENT — they say they ALREADY sent the payment, ask you to check/verify/"
                    "confirm it, report trouble completing it, or ask again for the SAME coin's "
                    "wallet address or exact amount.\n"
                    "OTHER — anything else: price negotiation or discount requests, changing or "
                    "cancelling the order, saying they WILL send or are about to send (often after "
                    "renegotiating — the deal may have changed), agreeing to a price, product or "
                    "shipping questions, small talk, OR agreeing to switch payment coin / asking "
                    "for a DIFFERENT coin's address after Lily offered or confirmed a coin switch "
                    "(nothing has been paid yet — fresh instructions in the new coin are needed)."),
            messages=[{"role": "user", "content": f"{context}Newest message: {text}"}],
            max_tokens=64)
        out = _extract_text(r).strip().upper()
        return not out.startswith("OTHER")
    except Exception as e:
        print(f"[MessagingAgent] payment-ping classify failed: {e!r} — assuming payment")
        return True


# ── Pre-approved deals (promo codes) ──────────────────────────────────────────
# A deal is a human-approved basket at a human-approved total (core.deals), so it
# bypasses per-item floor validation entirely — those guards stop Claude inventing
# discounts, they are not meant to second-guess a price Daniel set himself.
#
# Sequence:  code → confirm basket + ask coin → create order → ask artwork →
#            payment instructions → (paid) → factory email
# The order is created BEFORE the artwork so the image attaches straight to it, and
# payment instructions are withheld until artwork is in hand — so the factory
# hand-off can fire the instant payment confirms with nothing left to chase.
_pending_deals: dict[str, dict] = {}

# Stages the Airtable redeploy-recovery blocks must NOT touch. Recovery exists to
# rebuild state a deploy wiped; when the stage is already known it must keep its hands
# off. Omitting the deal stages here is what broke the first live DIEGO26 order: the
# customer sent their artwork, recovery saw the (correctly) awaiting order, decided it
# was a stranded payment, and answered with "checking with finance department".
_RECOVERY_EXEMPT_STAGES = ("awaiting_payment", "awaiting_address", "manual",
                           "deal_coin", "awaiting_artwork")


def _detect_coin(text: str) -> str:
    """Which coin did the customer name? Keyword match — no Claude call needed for a
    two-option question, and it can't hallucinate a third coin."""
    t = (text or "").upper()
    if "BTC" in t or "BITCOIN" in t:
        return "BTC"
    if "USDT" in t or "TETHER" in t or "ERC" in t or "ETH" in t:
        return "USDT"
    return ""


def _download_twilio_media(url: str) -> tuple[bytes, str] | None:
    """Twilio inbound media lives behind account auth (HANDOFF §15) — fetch the bytes
    ourselves rather than passing the URL along to anything else."""
    import base64
    import urllib.request
    try:
        cred = f"{settings.twilio_account_sid}:{settings.twilio_auth_token}".encode()
        req = urllib.request.Request(
            url, headers={"Authorization": "Basic " + base64.b64encode(cred).decode()})
        with urllib.request.urlopen(req, timeout=45) as r:
            return r.read(), (r.headers.get("Content-Type") or "image/jpeg")
    except Exception as e:
        print(f"[Deal] media download failed: {e!r}")
        return None


def _start_deal(phone: str, code: str, conversation: list[dict],
                existing_lead: dict | None) -> str:
    """Customer presented a promo code. Validate it and open the deal."""
    from core import deals as _deals
    deal = _deals.get_deal(code)
    if not deal:
        return ""
    try:
        if deal.get("one_time") and airtable.is_promo_redeemed(deal["code"]):
            _notify_operators(f"[PROMO REUSE] {phone} presented {deal['code']} but it is "
                              f"already redeemed.")
            return ("Thank you dear! That code has already been used for an order. "
                    "Let me check with my manager and come back to you very quick 😊")
    except Exception as e:
        print(f"[Deal] redemption check failed: {e!r}")

    # LOT GATE (HANDOFF §39): a deal is a fixed basket, so it never passes through
    # _validate_line_items — check its lines here, before quoting it.
    _oos = _out_of_stock(_deals.order_items(deal), WAREHOUSE_CHINA)
    if _oos:
        print(f"[Deal] {phone} {deal['code']}: out-of-stock line(s) {[i['sku'] for i in _oos]}")
        _notify_operators(f"[DEAL] {phone} presented {deal['code']}, but these lines have no "
                          f"released lot: {', '.join(i['sku'] for i in _oos)}. Not opened.")
        return _out_of_stock_reply(_oos, WAREHOUSE_CHINA)

    _pending_deals[phone] = {"code": deal["code"], "coin": "", "order_id": "",
                             "ref": "", "charge_usd": 0.0, "expected": 0.0}
    set_stage(phone, "deal_coin")
    total = _deals.grand_total(deal)
    kits = _deals.total_kits(deal)
    branded = _deals.branded_kits(deal)
    print(f"[Deal] {phone} opened {deal['code']} — {kits} kits, ${total}")
    extra = ""
    if deal.get("requires_artwork"):
        extra = (f" This includes your custom branding on {branded} of the vials, "
                 f"and I will ask you for your label picture in a moment.")
    return (f"Wonderful, dear! 😊 I have your special order ready — {kits} kits, "
            f"everything we agreed, all together ${total:,.2f}.{extra}\n\n"
            f"Would you like to pay with BTC or USDT, dear?")


def _place_deal_order(phone: str, conversation: list[dict],
                      existing_lead: dict | None) -> str:
    """Create the pending order for an open deal at the EXACT agreed total."""
    from core import deals as _deals
    st = _pending_deals.get(phone) or {}
    deal = _deals.get_deal(st.get("code", ""))
    if not deal:
        return ""
    coin = st.get("coin") or ""
    _oos = _out_of_stock(_deals.order_items(deal), WAREHOUSE_CHINA)
    if _oos:  # stock can change between opening the deal and paying for it (§39)
        return _out_of_stock_reply(_oos, WAREHOUSE_CHINA)
    lead_id = existing_lead["id"] if existing_lead else ""
    if not lead_id:
        try:
            airtable.create_lead(name=phone, email="", phone=phone,
                                 buyer_type="Distributor", source="Direct",
                                 notes=f"Promo {deal['code']}")
            l = airtable.find_lead_by_phone(phone)
            lead_id = l["id"] if l else ""
        except Exception as e:
            print(f"[Deal] lead create failed: {e!r}")
    if not lead_id:
        return "Let me get your order set up, dear — one moment."

    # Supersede any earlier unpaid order under this code or from this phone, so a
    # stale unique amount can't be matched later (same guard as renegotiation).
    for finder in (lambda: airtable.get_open_promo_order(deal["code"]),
                   lambda: airtable.get_awaiting_order_for_phone(phone)):
        try:
            _supersede_unless_paid(finder(), log_prefix="Deal")
        except Exception as e:
            print(f"[Deal] supersede check failed: {e!r}")

    total = _deals.grand_total(deal)
    charge_usd, expected = airtable.allocate_unique_amount(total, coin, exact=True)
    if coin == "BTC" and not expected:
        return "One moment, dear — let me get you the current BTC amount."
    ref = _order_ref()
    try:
        order = airtable.create_pending_order(lead_id, phone, _deals.order_items(deal),
                                              charge_usd, coin, expected, ref,
                                              airtable.week_tag(), WAREHOUSE_CHINA)
        airtable.orders.update(order["id"], {"promo_code": deal["code"]})
    except Exception as e:
        print(f"[Deal] pending order create failed: {e!r}")
        return "Sorry dear, a small hiccup setting up your order — please try again in a moment."
    st.update({"order_id": order["id"], "ref": ref, "charge_usd": charge_usd,
               "expected": expected})
    try:
        airtable.update_lead_status(lead_id, "Converted", notes=f"Promo {deal['code']}")
    except Exception as e:
        print(f"[Deal] lead status update failed: {e!r}")
    print(f"[Deal] order {ref} ({order['id']}) for {deal['code']} — ${charge_usd} {coin}")

    if deal.get("requires_artwork"):
        set_stage(phone, "awaiting_artwork")
        return ("Perfect, dear! 😊 Before I send the payment details — please send me "
                "the picture of the label you want on your vials. Just attach the image "
                "here and I will pass it straight to our label team.")
    return _deal_payment_instructions(phone)


def _deal_payment_instructions(phone: str) -> str:
    """Send the wallet + exact amount for an open deal order."""
    st = _pending_deals.get(phone) or {}
    coin = st.get("coin", "")
    addr = _wallet_address(coin)
    if not addr:
        _notify_operators(f"[DEAL READY · no {coin} wallet configured] {phone} "
                          f"{st.get('ref')} ${st.get('charge_usd')}")
        return ("Thank you, dear! Let me confirm the payment details with my team and "
                "send them to you in just a moment.")
    _pending_payments[phone] = {"order_id": st.get("order_id"), "coin": coin,
                                "expected": st.get("expected"), "since": time.time() - 180,
                                "charge_usd": st.get("charge_usd"), "ref": st.get("ref")}
    set_stage(phone, "awaiting_payment")

    def _send_bare_address():
        time.sleep(2)
        try:
            _send_to_prospect(phone, addr)
        except Exception as e:
            print(f"[Deal] bare-address send failed: {e!r}")
    import threading
    threading.Thread(target=_send_bare_address, daemon=True).start()
    return _payment_instructions(coin, st.get("expected"), st.get("charge_usd"), addr)


def _handle_deal_artwork(phone: str, media: list[tuple[str, str]],
                         conversation: list[dict]) -> str:
    """Store the customer's label artwork on their order, then release payment
    instructions. Nothing is sent to the factory yet — that waits for payment."""
    st = _pending_deals.get(phone) or {}
    order_id = st.get("order_id")
    if not order_id:
        return ""
    saved = 0
    for url, _ctype in media:
        got = _download_twilio_media(url)
        if not got:
            continue
        data, ctype = got
        ext = "png" if "png" in (ctype or "").lower() else "jpg"
        try:
            airtable.orders.upload_attachment(
                order_id, "label_artwork", f"{st.get('ref','artwork')}-label-{saved+1}.{ext}",
                data, content_type=ctype)
            saved += 1
        except Exception as e:
            print(f"[Deal] artwork upload failed: {e!r}")
    if not saved:
        return ("Sorry dear, that picture did not come through for me 🙏 Could you "
                "please send the label image once more?")
    print(f"[Deal] stored {saved} artwork file(s) on {st.get('ref')}")
    return ("Thank you dear, I have your label 😊 It looks lovely. Here are your "
            "payment details:\n\n") + _deal_payment_instructions(phone)


def notify_factory_for_order(order_id: str) -> bool:
    """Email the label factory the artwork + print spec for a PAID order. Safe to call
    on every payment confirmation: it no-ops unless the order is a white-label deal
    that has not been sent yet. `factory_notified` is only set on a confirmed send, so
    a failure leaves the job retryable rather than silently lost."""
    from core import deals as _deals
    from core import factory as _factory
    from core.white_label import FACTORY_MIN_PER_DESIGN
    try:
        rec = airtable.get_order(order_id)
    except Exception as e:
        print(f"[factory] could not load order {order_id}: {e!r}")
        return False
    f = rec.get("fields", {})
    ref = f.get("order_ref", order_id)
    if f.get("factory_notified"):
        return False
    deal = _deals.get_deal(f.get("promo_code", ""))
    if not deal or not deal.get("requires_artwork"):
        return False
    designs = _deals.branded_designs(deal)
    if not designs:
        return False

    artwork = []
    for att in (f.get("label_artwork") or []):
        try:
            import urllib.request
            with urllib.request.urlopen(att.get("url"), timeout=45) as r:
                artwork.append((att.get("filename") or "label.jpg", r.read(),
                                att.get("type") or "image/jpeg"))
        except Exception as e:
            print(f"[factory] artwork fetch failed for {ref}: {e!r}")
    if not artwork:
        _notify_operators(f"[FACTORY BLOCKED] {ref} is paid but has no usable artwork — "
                          f"the label job was NOT sent.")
        return False

    unbranded = _deals.unbranded_lines(deal)
    note = ""
    if unbranded:
        note = ("NOTE: only the products listed above are customer-branded. The "
                "remaining vials on this order ship under our own Northline label and "
                "are handled separately — do not print customer artwork for them.")
    ok = _factory.send_label_job(ref, designs, artwork, FACTORY_MIN_PER_DESIGN, note)
    if ok:
        try:
            airtable.orders.update(order_id, {"factory_notified": True})
        except Exception as e:
            print(f"[factory] flag update failed for {ref}: {e!r}")
    else:
        _notify_operators(f"[FACTORY SEND FAILED] {ref} — the label job did not go out.")
    return ok


def _take_stock(order_id: str) -> None:
    """Count a just-paid order's vials off its US lot(s), once (core/inventory.py,
    HANDOFF §46). Never raises: the payment is already recorded and the customer
    told; a failure here is picked up by the hourly stock sweep."""
    try:
        from core import inventory
        inventory.take_for_order(order_id)
    except Exception as e:
        print(f"[MessagingAgent] stock count failed: {e!r}")


def handle_inbound(from_phone: str, body: str, name: str = "", media: list | None = None) -> str:
    print(f"[MessagingAgent] Inbound from {from_phone}: {body!r}"
          + (f" +{len(media)} media" if media else ""))
    # A media-only WhatsApp message arrives with an EMPTY body. Give it text now, at
    # the entry point, so no downstream path can append a blank turn (see _sanitize).
    if not (body or "").strip() and media:
        body = "[sent an image]"

    if body.strip().upper() == "RESET":
        _conversations.pop(from_phone, None)
        _lead_stage.pop(from_phone, None)
        _pending_handoffs.pop(from_phone, None)
        _pending_payments.pop(from_phone, None)
        _pending_deals.pop(from_phone, None)
        _at_cost.pop(from_phone, None)
        _last_outbound.pop(from_phone, None)
        _sent_media.pop(from_phone, None)
        _warehouse.pop(from_phone, None)
        try:
            existing = airtable.find_lead_by_phone(from_phone)
            if existing:
                airtable.leads.delete(existing["id"])
                print(f"[MessagingAgent] Deleted Airtable lead for {from_phone}")
        except Exception as e:
            print(f"[MessagingAgent] Airtable delete failed (non-fatal): {e!r}")
        print(f"[MessagingAgent] Reset state for {from_phone}")
        return "Reset. You're a fresh lead — say hi to start over."

    # Operator (boss) control messages are not prospect messages — route them to
    # the relay handler and never create leads / negotiate for them.
    if _is_operator(from_phone):
        print(f"[MessagingAgent] Operator command from {from_phone}: {body!r}")
        return _handle_operator(from_phone, body)

    conversation = get_conversation(from_phone)
    stage = get_stage(from_phone)

    # ── Redeploy recovery: rebuild conversation memory from the Airtable transcript ──
    # In-memory history is wiped by every deploy, but every message is logged to the
    # Messages table. If we have no in-memory history for this phone, rebuild the last
    # ~30 messages so Lily keeps full context mid-conversation (no amnesia, no
    # re-greeting). Messages after the customer's last RESET only.
    if not conversation:
        try:
            rows = airtable.get_recent_messages_for_phone(from_phone, limit=30)
        except Exception as e:
            rows = []
            print(f"[MessagingAgent] transcript rebuild failed: {e!r}")
        cut = 0
        for i, r in enumerate(rows):
            f = r["fields"]
            if f.get("direction") == "inbound" and (f.get("body") or "").strip().upper() == "RESET":
                cut = i + 1
        rebuilt = []
        for r in rows[cut:]:
            f = r["fields"]
            role = "user" if f.get("direction") == "inbound" else "assistant"
            text = (f.get("body") or "").strip()
            if not text:
                continue
            if rebuilt and rebuilt[-1]["role"] == role:  # API needs alternating roles
                rebuilt[-1]["content"] += "\n" + text
            else:
                rebuilt.append({"role": role, "content": text})
        if rebuilt and rebuilt[0]["role"] == "assistant":
            rebuilt = rebuilt[1:]  # history must start with the customer
        if rebuilt:
            conversation = rebuilt
            save_conversation(from_phone, conversation)
            print(f"[MessagingAgent] Rebuilt {len(rebuilt)} messages for {from_phone} from transcript")

    first_contact = len(conversation) == 0  # nothing said yet → greet warmly

    # ── Redeploy recovery: paid order waiting on a shipping address ──
    # If a deploy landed between payment confirmation and address collection, the
    # in-memory stage is lost; re-enter awaiting_address so their address is parsed
    # into the order instead of being treated as ordinary chat.
    if stage not in _RECOVERY_EXEMPT_STAGES and from_phone not in _pending_payments:
        try:
            _po = airtable.get_paid_order_awaiting_address_for_phone(from_phone)
        except Exception as e:
            _po = None
            print(f"[MessagingAgent] address-stage recovery lookup failed: {e!r}")
        if _po:
            _pending_payments[from_phone] = {
                "order_id": _po["id"], "coin": (_po["fields"].get("coin") or "").upper(),
                "expected": 0.0, "since": 0.0,
                "charge_usd": float(_po["fields"].get("total_price") or 0),
                "ref": _po["fields"].get("order_ref", ""),
            }
            set_stage(from_phone, "awaiting_address")
            stage = "awaiting_address"
            print(f"[MessagingAgent] Recovered awaiting-address order {_po['fields'].get('order_ref')} for {from_phone}")

    # Recover in-flight payment state after a redeploy. In-memory _pending_payments /
    # stage are volatile — a deploy wipes them and would otherwise STRAND a customer
    # who already paid (their pings would be treated as a new chat, order never
    # verified). If Airtable still shows an awaiting order for this phone, re-enter
    # awaiting_payment so their payment is verified normally.
    if stage not in _RECOVERY_EXEMPT_STAGES and from_phone not in _pending_payments:
        try:
            _ao = airtable.get_awaiting_order_for_phone(from_phone)
        except Exception as e:
            _ao = None
            print(f"[MessagingAgent] awaiting-order recovery lookup failed: {e!r}")
        if _ao:
            f = _ao["fields"]
            # A white-label deal that still owes ARTWORK is not a stranded payment —
            # payment instructions were never sent. Recovering it to awaiting_payment
            # would answer the customer's artwork with "checking with finance"
            # (2026-08-19 incident). Put them back in the artwork stage instead.
            _deal = None
            try:
                from core.deals import get_deal as _get_deal
                _deal = _get_deal(f.get("promo_code", ""))
            except Exception as e:
                print(f"[MessagingAgent] deal lookup during recovery failed: {e!r}")
            if _deal and _deal.get("requires_artwork") and not f.get("label_artwork"):
                _pending_deals[from_phone] = {
                    "code": _deal["code"], "coin": (f.get("coin") or "").upper(),
                    "order_id": _ao["id"], "ref": f.get("order_ref", ""),
                    "charge_usd": float(f.get("total_price") or 0),
                    "expected": float(f.get("expected_amount") or 0),
                }
                set_stage(from_phone, "awaiting_artwork")
                stage = "awaiting_artwork"
                print(f"[MessagingAgent] Recovered {f.get('order_ref')} for {from_phone} "
                      f"into awaiting_artwork (deal {_deal['code']}, artwork still owed)")
            else:
                _pending_payments[from_phone] = {
                    "order_id": _ao["id"], "coin": (f.get("coin") or "").upper(),
                    "expected": float(f.get("expected_amount") or 0),
                    "since": time.time() - 7 * 86400,  # wide window; matching is by amount
                    "charge_usd": float(f.get("total_price") or 0), "ref": f.get("order_ref", ""),
                }
                set_stage(from_phone, "awaiting_payment")
                stage = "awaiting_payment"
                print(f"[MessagingAgent] Recovered awaiting order {f.get('order_ref')} for {from_phone} from Airtable")

    # ── Pre-approved deal codes ────────────────────────────────────────────────
    # Checked before the ordinary ordering path so a code is honoured wherever it
    # turns up in the conversation. Not while under operator control, and not once
    # payment instructions are already out (a code mentioned then is chatter, and
    # re-opening would supersede the order they are about to pay).
    if stage not in ("manual", "awaiting_payment", "awaiting_address", "awaiting_artwork"):
        from core.deals import find_code_in
        _code = find_code_in(body)
        if _code:
            conversation.append({"role": "user", "content": body})
            _r = _start_deal(from_phone, _code, conversation,
                             airtable.find_lead_by_phone(from_phone))
            if _r:
                conversation.append({"role": "assistant", "content": _r})
                save_conversation(from_phone, conversation)
                return _r
            conversation.pop()
        # An at-cost code arms cost pricing for this phone and otherwise leaves
        # the flow alone. If the code came on its own, confirm it; if it came
        # inside a message that also says what they want, arm silently and let
        # the ordinary path answer that message with the new prices in force.
        from core.deals import find_at_cost_code_in
        _ac = find_at_cost_code_in(body)
        if _ac and _ac != (_at_cost.get(from_phone) or ""):
            _r = _arm_at_cost(from_phone, _ac, airtable.find_lead_by_phone(from_phone))
            _rest = re.sub(re.escape(_ac), "", body, flags=re.I)
            if _r and len(re.findall(r"[A-Za-z0-9]+", _rest)) < 4:
                conversation.append({"role": "user", "content": body})
                conversation.append({"role": "assistant", "content": _r})
                save_conversation(from_phone, conversation)
                return _r

    # ── Deal opened, waiting on the customer's coin choice ─────────────────────
    if stage == "deal_coin":
        conversation.append({"role": "user", "content": body})
        _coin = _detect_coin(body)
        if not _coin:
            _r = ("Of course, dear 😊 Which one is easier for you — BTC or USDT? "
                  "Either is perfectly fine.")
        else:
            _pending_deals.setdefault(from_phone, {})["coin"] = _coin
            _r = _place_deal_order(from_phone, conversation,
                                   airtable.find_lead_by_phone(from_phone))
        conversation.append({"role": "assistant", "content": _r})
        save_conversation(from_phone, conversation)
        return _r

    # ── Waiting on the customer's white-label artwork (before payment) ─────────
    if stage == "awaiting_artwork":
        conversation.append({"role": "user", "content": body or "[sent an image]"})
        if media:
            _r = _handle_deal_artwork(from_phone, media, conversation)
            if not _r:  # order pointer lost (redeploy) — fall back to a warm re-ask
                _r = ("Sorry dear, let me get that sorted — could you send the label "
                      "picture once more? 🙏")
        else:
            _r = ("Almost ready, dear! 😊 I just need the picture of the label you want "
                  "on your vials — please attach the image here and I will send your "
                  "payment details right away.")
        conversation.append({"role": "assistant", "content": _r})
        save_conversation(from_phone, conversation)
        return _r

    # While a prospect is under operator control, do NOT let the auto-agent reply.
    # Capture their message, forward it to the operators, and stay silent — the
    # operator drives the conversation via relay.
    if stage == "manual":
        conversation.append({"role": "user", "content": body})
        save_conversation(from_phone, conversation)
        _notify_operators(f"[{_short(from_phone)}] customer says: \"{body}\"\n"
                          f"(Reply to relay. 'release {_short(from_phone)}' to hand back to auto.)")
        print(f"[MessagingAgent] Manual mode — forwarded prospect msg to operators")
        return ""  # operator will craft the reply

    # ── Awaiting crypto payment: "finance department" verification flow ──────
    # Per Daniel: on the customer's "I paid" ping, reply IMMEDIATELY with a human
    # "let me verify with the finance department" beat, then verify on-chain in the
    # background and send the result proactively ~30–60s later.
    # BUT read the message first: a customer who got payment instructions may still
    # be negotiating ("can you do $250?"), asking questions, or changing the order —
    # blindly running the verify loop on those made Lily deaf to a live customer
    # (2026-08-01 incident: 4 discount asks all answered with "checking with finance").
    if stage == "awaiting_payment":
        pend = _pending_payments.get(from_phone)
        if pend and not _is_payment_ping(body, conversation):
            # Not about the payment — let Lily actually read and answer it. Stage
            # stays awaiting_payment (a real payment ping later still verifies);
            # if they renegotiate, a fresh 'place' supersedes the old order.
            conversation.append({"role": "user", "content": body})
            reply = _handle_ordering(from_phone, conversation,
                                     airtable.find_lead_by_phone(from_phone))
            if reply == _MEDIA_SENT:
                return ""
            conversation.append({"role": "assistant", "content": reply})
            save_conversation(from_phone, conversation)
            return reply
        conversation.append({"role": "user", "content": body})
        if not pend:
            set_stage(from_phone, "ordering")
            conversation.pop()  # main path below appends the user turn itself
        elif not pend.get("verifying"):
            pend["verifying"] = True
            save_conversation(from_phone, conversation)

            def _verify_later(phone=from_phone, pend=pend):
                time.sleep(40)  # the human "checking with finance" beat
                try:
                    # Other awaiting orders' unique amounts (same coin) — an overpaid tx
                    # must never be claimable by the wrong order.
                    try:
                        others = [float(o["fields"].get("expected_amount") or 0)
                                  for o in airtable.get_awaiting_orders()
                                  if o["id"] != pend["order_id"]
                                  and (o["fields"].get("coin") or "").upper() == pend["coin"].upper()]
                    except Exception:
                        others = []
                    res = crypto_verify.verify_payment(pend["coin"], _wallet_address(pend["coin"]),
                                                       pend["expected"], pend["since"],
                                                       other_amounts=others)
                    if res:
                        try:
                            airtable.mark_order_paid(pend["order_id"], res.get("tx_hash", ""), _now_iso())
                        except TxAlreadyUsed as e:
                            # The transfer we found already paid ANOTHER order (HANDOFF §39).
                            # Not this customer's payment: keep waiting, tell a human.
                            print(f"[MessagingAgent] {phone}: matched tx is taken — {e}")
                            _notify_operators(f"[PAYMENT CHECK] {pend.get('ref') or pend['order_id']}: "
                                              f"the only matching transfer already settles another "
                                              f"order ({e}). Order left awaiting — please check.")
                            res = None
                        except Exception as e:
                            # Not recorded => not announced. The customer is asked to
                            # ping again; the next check (or the watcher) records it
                            # and only then says "received" — once (HANDOFF §39).
                            print(f"[MessagingAgent] mark_paid failed: {e!r}")
                            res = None
                    if res:
                        # White-label deals: the label factory gets the artwork + print
                        # spec now that the money is in. No-ops for ordinary orders.
                        try:
                            notify_factory_for_order(pend["order_id"])
                        except Exception as e:
                            print(f"[MessagingAgent] factory notify failed: {e!r}")
                        set_stage(phone, "awaiting_address")
                        msg = ("Okay dear, finance has confirmed — payment received! 🎉 Thank you so "
                               "much. Now please send your shipping details so we can deliver: full "
                               "name, street address, city, state/province, postal code, and country.")
                    else:
                        is_btc = pend["coin"].upper() == "BTC"
                        msg = (("Dear, finance doesn't see it on the network just yet — BTC usually "
                                "needs one confirmation, which can take 10–30 minutes. Nothing is "
                                "wrong; message me in a little while and I will check again. 🙏")
                               if is_btc else
                               ("Dear, finance doesn't see it just yet — it can take a few minutes to "
                                "confirm. Message me shortly and I will check again. 🙏"))
                    conv = get_conversation(phone)
                    conv.append({"role": "assistant", "content": msg})
                    save_conversation(phone, conv)
                    _send_to_prospect(phone, msg)
                    if res:
                        # Count the vials off the US lot(s) now that the payment is
                        # recorded — after the customer is told (HANDOFF §46).
                        _take_stock(pend["order_id"])
                except Exception as e:
                    print(f"[MessagingAgent] background verify failed: {e!r}")
                finally:
                    pend["verifying"] = False

            import threading
            threading.Thread(target=_verify_later, daemon=True).start()
            reply = "Okay dear, wait one moment while I verify with the finance department 😊"
            conversation.append({"role": "assistant", "content": reply})
            save_conversation(from_phone, conversation)
            return reply
        else:
            # A verification is already in flight — reassure with VARIED messages so
            # repeated pings never get silence or a robotic repeat.
            pend["checks"] = pend.get("checks", 0) + 1
            waits = [
                "One moment, dear — I am still with the finance department confirming it. I will "
                "message you the second they finish. 😊",
                "Still checking with finance, dear — I have not gone anywhere, I promise. 🙏",
                "Almost done, dear 💛 Finance is just confirming it on the network. I will tell you "
                "the moment it clears.",
            ]
            reply = waits[(pend["checks"] - 1) % len(waits)]
            conversation.append({"role": "assistant", "content": reply})
            save_conversation(from_phone, conversation)
            return reply

    # ── Awaiting shipping address after a confirmed payment ──────────────────
    if stage == "awaiting_address":
        conversation.append({"role": "user", "content": body})
        pend = _pending_payments.get(from_phone)

        def _reply_and_save(text):
            conversation.append({"role": "assistant", "content": text})
            save_conversation(from_phone, conversation)
            return text

        # Which order does this shipping info belong to? In-memory pointer first,
        # durable Airtable fallback (paid order with no address) — never rely on
        # memory alone: that's how a parsed address got silently discarded.
        order_id = (pend or {}).get("order_id")
        if not order_id:
            try:
                _po = airtable.get_paid_order_awaiting_address_for_phone(from_phone)
                if _po:
                    order_id = _po["id"]
            except Exception as e:
                print(f"[MessagingAgent] address order lookup failed: {e!r}")

        # Every inbound in this stage contributes whatever it contains. The old
        # code required street AND city in ONE message before it would save
        # anything, so a customer who sent "Landon Anderson" and their street two
        # seconds apart had the NAME thrown away — parsed correctly, then dropped
        # because that message had no street (HANDOFF §30k). What is still missing
        # is now read back from the ORDER, not from the message or from memory.
        parsed = _parse_address(body)
        # What we asked for last turn — the only context in which a bare reply is
        # taken as the answer.
        expecting = (pend or {}).get("need_addr_fields") or []
        fields = _merge_shipping(order_id, parsed, body, expecting)
        missing = _missing_ship_fields(fields) if fields else list(_REQUIRED_SHIP)

        if not order_id:
            print(f"[MessagingAgent] WARNING: no order found to attach address for {from_phone}")

        if fields and not missing:
            _pending_payments.pop(from_phone, None)
            set_stage(from_phone, "ordering")
            who = (fields.get("ship_name") or "you").strip()
            return _reply_and_save(
                f"All set, dear! 🙏 Your order is confirmed and will ship to {who}. "
                f"You will receive your tracking number within 1-3 days from today. "
                f"Thank you so much — message me anytime if you need anything else!")

        # Nothing new landed and the message reads like a question rather than an
        # address attempt — let Lily answer it instead of repeating the ask.
        got_something = bool(fields) and len(missing) < len(_REQUIRED_SHIP)
        if not got_something and not any(ch.isdigit() for ch in body) and "?" in body:
            reply = _handle_ordering(from_phone, conversation,
                                     airtable.find_lead_by_phone(from_phone))
            if reply == _MEDIA_SENT:
                return ""
            conversation.append({"role": "assistant", "content": reply})
            save_conversation(from_phone, conversation)
            return reply

        if pend is None:
            pend = _pending_payments.setdefault(from_phone, {})
        pend["order_id"] = order_id
        pend["need_addr_fields"] = missing
        asks = " and ".join(_SHIP_ASKS[k] for k in missing)
        if len(missing) >= len(_REQUIRED_SHIP):
            return _reply_and_save(
                "Sorry dear, I didn't catch the full address. Please send: full name, "
                "street address, city, state/province, postal code, and country.")
        return _reply_and_save(f"Thank you, dear! 🙏 Almost done — just tell me {asks} 😊")

    existing_lead = airtable.find_lead_by_phone(from_phone)

    # If lead is already Qualified or Converted, go straight to ordering
    if existing_lead and existing_lead["fields"].get("status") in ("Qualified", "Converted"):
        stage = "ordering"
        set_stage(from_phone, "ordering")

    conversation.append({"role": "user", "content": body})

    # Inbound leads skip qualification — go straight to pricing/ordering
    if stage == "qualifying":
        set_stage(from_phone, "ordering")
        stage = "ordering"

    # Deterministic fast-path: if the message is essentially JUST a request for
    # the price list / catalog, send the spreadsheet only — no text, no LLM
    # guesswork. This guarantees consistent behavior for the obvious case while
    # still letting Claude reason about specific products and ambiguous asks.
    if _is_price_list_request(body):
        try:
            _send_price_list(from_phone, get_warehouse(from_phone))
            print(f"[MessagingAgent] Fast-path price list send to {from_phone}")
        except Exception as e:
            print(f"[MessagingAgent] Fast-path _send_price_list crashed: {e!r}")
        conversation.append({"role": "assistant", "content": "[sent price list spreadsheet]"})
        save_conversation(from_phone, conversation)
        # If this is the very first thing they said, pair the sheet with a warm
        # greeting so they aren't met with a silent file. Otherwise sheet only.
        if first_contact:
            if stock.available_skus(get_warehouse(from_phone)) == set():
                return "Hello dear! This is Lily from Northline Group 😊"
            return ("Hello dear! This is Lily from Northline Group 😊 Here is our price "
                    "list. Tell me which product you need, dear, and how many.")
        return ""  # empty reply → spreadsheet only, no text

    # Otherwise Claude decides whether to send the full price list (via the
    # "send_price_list" action) or quote a specific product inline.
    reply = _handle_ordering(from_phone, conversation, existing_lead)

    # _handle_ordering already recorded its turn (proof media sent) — send nothing more.
    if reply == _MEDIA_SENT:
        return ""

    conversation.append({"role": "assistant", "content": reply})
    save_conversation(from_phone, conversation)
    return reply


def _handle_qualifying(phone: str, conversation: list[dict], existing_lead: dict | None, name: str) -> str:
    lead_context = ""
    if existing_lead:
        f = existing_lead["fields"]
        lead_context = f"\n\nExisting CRM record: name={f.get('name','')}, status={f.get('status','')}, buyer_type={f.get('buyer_type','')}"

    response = claude.create(
        system=QUALIFY_PROMPT + lead_context,
        messages=conversation,
        max_tokens=1024,
    )

    response_text = _extract_text(response)
    action_data = _parse_json(response_text)
    reply = action_data.get("reply_message", "Thanks for reaching out, dear! Who am I speaking with?")
    action = action_data.get("action", "continue")
    buyer_type = action_data.get("buyer_type")
    notes = action_data.get("notes", "")

    # (The warehouse a reply reports is applied in _handle_ordering — HANDOFF §49. It
    # used to be read only here, where `warehouse` was never defined and which inbound
    # leads never reach, so the US warehouse was never selected.)

    if action == "qualify":
        lead = _upsert_lead(phone, name, buyer_type, notes, existing_lead, "Qualified")
        set_stage(phone, "ordering")
        # Transition message into ordering
        reply = f"{reply} What product are you looking for and how many mg do you need?"

    elif action == "disqualify":
        if existing_lead:
            airtable.update_lead_status(existing_lead["id"], "Dead", notes=notes)

    return reply


def _ask_order_model(warehouse: str, at_cost: bool, buyer_context: str,
                     conversation: list[dict]) -> dict:
    """One ordering turn from the model, with the prompt built for `warehouse`."""
    # Generous ceiling: adaptive thinking tokens + a long multi-item order JSON must
    # both fit, or the line_items list gets truncated and products silently drop.
    response = claude.create(
        system=_build_order_prompt(warehouse, at_cost=at_cost) + buyer_context,
        messages=conversation,
        max_tokens=2048,
    )
    return _parse_json(_extract_text(response))


def _handle_ordering(phone: str, conversation: list[dict], existing_lead: dict | None) -> str:
    buyer_type = ""
    lead_id = ""
    if existing_lead:
        buyer_type = existing_lead["fields"].get("buyer_type", "")
        lead_id = existing_lead["id"]

    buyer_context = f"\n\nBuyer type: {buyer_type}" if buyer_type else ""

    # Which warehouse is this buyer shopping? Held per phone; the model both reads
    # it (the prompt is built from it, so the catalog it sees is that warehouse's)
    # and updates it (the "warehouse" field, when the buyer makes a choice).
    warehouse = get_warehouse(phone)

    # An at-cost code in force (core.deals.AT_COST_CODES) changes three things
    # in this function and nothing else: the catalog Lily quotes from, the
    # price each line is validated at, and the shipping charge (0). The order
    # then carries the code in `promo_code`, which is what spends it.
    at_cost_code = get_at_cost_code(phone, existing_lead)
    at_cost = bool(at_cost_code)

    action_data = _ask_order_model(warehouse, at_cost, buyer_context, conversation)

    # THE BUYER'S WAREHOUSE (HANDOFF §49). The model reports it on every reply (the
    # WAREHOUSE FIELD rule in the prompt) and it is sticky from then on. From §31
    # (2026-09-03) until §49 nothing here read it: the only setter sat in
    # _handle_qualifying, which inbound leads never reach, so EVERY WhatsApp buyer was
    # quoted from the China catalog — even one who asked for US stock, and every website
    # cart handed over to finish in crypto. Only a known value counts: an unrecognised
    # string or a null must not blank an earlier valid choice.
    chosen = (action_data.get("warehouse") or "").strip().lower()
    if chosen in WAREHOUSES and chosen != warehouse:
        print(f"[MessagingAgent] {phone} warehouse {warehouse} -> {chosen}")
        set_warehouse(phone, chosen)
        warehouse = chosen
        # That reply was written from the OTHER warehouse's catalog and stock (a US buyer
        # shown China prices, no per-vial column), so ask once more with this one's. Once
        # only: the second answer stands for this turn whatever warehouse it names, and
        # the next turn reads it again.
        action_data = _ask_order_model(warehouse, at_cost, buyer_context, conversation)
    reply = action_data.get("reply_message", "What product are you looking for, dear, and how many kits?")
    action = action_data.get("action", "collect")
    line_items = action_data.get("line_items") or []
    shipping = (action_data.get("shipping") or "").lower()
    coin = (action_data.get("coin") or "").upper()
    notes = action_data.get("notes", "")

    # Full catalog requested — send the spreadsheet only, no text. An at-cost
    # buyer gets THEIR table as text instead: the spreadsheet is the customer
    # sheet and would put the wrong numbers in front of them.
    if action == "send_price_list":
        try:
            if at_cost:
                _send_at_cost_list(phone, warehouse)
            else:
                _send_price_list(phone, warehouse)
            print(f"[MessagingAgent] Claude triggered price list send to {phone}"
                  + (" (at-cost text)" if at_cost else ""))
        except Exception as e:
            print(f"[MessagingAgent] _send_price_list crashed: {e!r}")
        return ""

    # Proof/legitimacy media requested — send the chosen lab video or photo ONCE.
    if action == "send_media":
        key = (action_data.get("media_key", "") or "").strip()
        already = _sent_media.get(phone, set())
        # Never re-send an asset this prospect already got, and don't flood with more
        # than 2 proof clips in one conversation — answer in words instead. (Returning
        # a normal text reply; the caller appends + sends it.)
        if key in already or len(already) >= 2:
            return reply or "I already shared that with you, dear 😊 What would you like to order?"
        sent = _send_proof_media(phone, key, caption=reply)
        if not sent:
            return reply or ("Of course, dear — we are a real company. Let me get "
                             "something to show you, one moment 😊")
        _sent_media.setdefault(phone, set()).add(key)
        # Record the send in history so the model knows it already sent this (prevents
        # the re-send loop), then signal the caller to NOT append again.
        conversation.append({"role": "assistant", "content": f"[sent proof video/photo: {key}]"})
        save_conversation(phone, conversation)
        return _MEDIA_SENT

    # Fail closed on anything we cannot price. This is the ONLY route into manual
    # mode now: the large-order discount escalation was removed on 2026-09-03
    # along with the rest of negotiation, and Lily quoting below a floor is no
    # longer possible because she does not set the price at all — the sheet does
    # (see _validate_line_items). What is left is the HANDOFF §29 case: a product
    # or spelling we could not resolve, or a China-only SKU asked for at the US
    # warehouse. Both get a warm stall and a human, never a guessed price.
    if action in ("place", "confirm"):
        items, corrected, unpriced = _validate_line_items(line_items, warehouse, at_cost)
        if unpriced:
            bad = "; ".join(_line_text(u) for u in unpriced)
            print(f"[Guardrail] UNPRICED line(s) for {phone} — escalating to manual mode: {bad}")
            u0 = unpriced[0]
            _enter_manual_mode(phone, u0["product"], u0["spec"], u0["kits"], conversation,
                               vials=u0.get("vials") or 0, reason=u0.get("reason", ""))
            return ("Let me confirm the exact price on this one with my boss, dear — "
                    "one moment, I come right back to you.")
        # A single-vial line is recorded as kits 0 + a `vials` count on its Order Item
        # (HANDOFF §49). Without that column it would reach the warehouse and the stock
        # count as nothing at all, so a vial order goes to a human instead.
        _v0 = next((i for i in items if i.get("vials")), None)
        if _v0 and not _vials_column_ok():
            print(f"[Guardrail] single-vial order for {phone} sent to manual mode: "
                  f"Order Items has no 'vials' column")
            _enter_manual_mode(phone, _v0["product"], _v0["spec"], 0, conversation,
                               vials=_v0["vials"],
                               reason=("Airtable Order Items has no 'vials' column, so a "
                                       "single-vial line cannot be recorded. Create it "
                                       "(tools/add_order_item_vials_field.py), then take this "
                                       "order by hand."))
            return ("Let me confirm the exact price on this one with my boss, dear — "
                    "one moment, I come right back to you.")
        # LOT GATE (HANDOFF §39): never quote or take payment for a line with no
        # released, tested lot behind it. A plain answer, not manual mode — this is
        # stock, not a pricing question a human needs to settle.
        _oos = _out_of_stock(items, warehouse)
        if _oos:
            print(f"[Stock] {phone}: refused out-of-stock line(s) at {warehouse}: "
                  + "; ".join(f"{i['sku']}" for i in _oos))
            return _out_of_stock_reply(_oos, warehouse)
        # QUANTITY (HANDOFF §47): a lot is on sale, but are there enough vials in
        # it? Same rule as the payment-time count, so nothing passes here that
        # would be OVERSOLD if paid right now. Unpaid quotes hold nothing.
        _short = _over_stock(items, warehouse)
        if _short:
            print(f"[Stock] {phone}: refused more than is left at {warehouse}: "
                  + "; ".join(f"{s['sku']} wanted {s['wanted']} vials, {s['left']} left"
                              for s in _short))
            return _over_stock_reply(_short, warehouse)
        if corrected and items:
            # Lily named a price the sheet does not agree with. The order is
            # already built at the SHEET price — nothing unsafe can ship — but
            # the customer has been told a different number, so say the real one
            # plainly rather than letting the payment request contradict the chat.
            # No second model call: there is nothing to re-derive, only one
            # correct answer to state. (The old version re-prompted Claude to
            # renegotiate in-voice; with fixed prices that just risks a fresh
            # wrong number.)
            def _restate(i: dict) -> str:
                per = "vial" if i.get("vials") else "kit"
                n = i["vials"] if i.get("vials") else i["kits"]
                price = f"${i['unit_price']:.2f}" if at_cost else f"${int(i['unit_price'])}"
                return f"{n}x {i['product']} {i['spec']}".strip() + f" at {price}/{per}"
            quoted = "; ".join(_restate(i) for i in items)
            print(f"[Guardrail] Sheet price differs from quote for {phone} — restating")
            return (f"Let me give you the exact numbers, dear 🙏 — {quoted}. "
                    f"That is our set price. Shall we go ahead?")

    # Finalize → create a pending order (awaiting payment) and send payment instructions
    if action == "place":
        # A payment for THIS phone's current order is already being checked on-chain
        # (background thread from the awaiting_payment branch, "verifying" is only
        # ever True while that check is in flight). Placing a fresh order right now
        # would supersede the order that check is about to confirm and hand the
        # customer a second, different payment amount — HANDOFF §34 QA-3: a customer
        # who sent their shipping address while finance was "checking" got a brand
        # new $190.11 payment request seconds after already paying $190.01, and the
        # superseded order's address-collection pointer never recovered cleanly.
        # Nothing else about the order changed, so just ask them to wait it out.
        _active_payment = _pending_payments.get(phone)
        if _active_payment and _active_payment.get("verifying"):
            return ("One moment, dear — I am still confirming your last payment with "
                    "finance 🙏 Let's get that settled first, then I will help with "
                    "anything else.")
        items, _, unpriced = _validate_line_items(line_items, warehouse, at_cost)
        # Defence in depth. The ("place","confirm") block above already escalates
        # and returns, so this should be unreachable — but never build an order
        # from a partial basket if it ever is.
        if unpriced:
            u0 = unpriced[0]
            print(f"[Guardrail] UNPRICED line reached the place path for {phone}: {unpriced!r}")
            _enter_manual_mode(phone, u0["product"], u0["spec"], u0["kits"], conversation,
                               vials=u0.get("vials") or 0, reason=u0.get("reason", ""))
            return ("Let me confirm the exact price on this one with my boss, dear — "
                    "one moment, I come right back to you.")
        if not items:
            return reply or "What product and how many kits would you like, dear?"
        # Defence in depth, as above: the confirm block already refused these.
        _oos = _out_of_stock(items, warehouse)
        if _oos:
            print(f"[Stock] out-of-stock line reached the place path for {phone}: {_oos!r}")
            return _out_of_stock_reply(_oos, warehouse)
        _short = _over_stock(items, warehouse)
        if _short:
            print(f"[Stock] more than is left reached the place path for {phone}: {_short!r}")
            return _over_stock_reply(_short, warehouse)
        if coin not in ("USDT", "BTC"):
            return "Almost there, dear! We accept both BTC and USDT — which would you prefer to use?"
        subtotal = round(sum(i["line_total"] for i in items), 2)
        # An at-cost order pays the normal flat shipping with NO free-over-$1000
        # (Jordan, 2026-09-13, reversing the $0 from earlier the same day).
        ship_fee = _shipping_fee(shipping, subtotal, items, warehouse,
                                 free_threshold=not at_cost)
        total_usd = round(subtotal + ship_fee, 2)

        # Internal-only freight visibility. The customer's quote above is
        # untouched; this is so a money-losing order is VISIBLE at the moment it
        # is taken rather than discovered on a courier invoice weeks later. Never
        # let it break an order — it is telemetry, not a guard.
        try:
            prof = order_shipping_profile(items, shipping, subtotal, warehouse)
            print(f"[Shipping] {phone} {prof['product_kg']}kg in {prof['packages']} pkg(s), "
                  f"charged ${prof['charged_usd']}, ${prof['value_per_kg']}/kg")
            if prof["packages"] >= 4 and prof["charged_usd"] == 0:
                _notify_operators(
                    f"[FREIGHT · free shipping on a heavy order] {phone} "
                    f"${subtotal:.0f} subtotal, {prof['product_kg']}kg, "
                    f"{prof['packages']} packages, ${prof['value_per_kg']}/kg. "
                    f"Shipping charged: $0.")
        except Exception as e:
            print(f"[Shipping] profile failed (non-fatal): {e!r}")

        if not lead_id:
            try:
                airtable.create_lead(name=phone, email="", phone=phone,
                                     buyer_type=buyer_type or "Individual", source="Direct", notes=notes)
                l = airtable.find_lead_by_phone(phone)
                lead_id = l["id"] if l else ""
            except Exception as e:
                print(f"[MessagingAgent] lead create failed: {e!r}")
        if not lead_id:
            return "Let me get your order set up, dear — one moment."

        addr = _wallet_address(coin)
        if not addr:
            _notify_operators(f"[ORDER READY · no {coin} wallet configured] {phone} ${total_usd}: "
                              + ", ".join(_line_text(i) for i in items))
            return ("Thank you, dear! Let me confirm the payment details with my team and "
                    "send them to you in just a moment.")

        # Supersede any previous unpaid order for this customer (renegotiation /
        # changed mind after instructions went out): mark it failed so its unique
        # amount can't be matched and redeploy recovery can't resurrect it.
        try:
            _supersede_unless_paid(airtable.get_awaiting_order_for_phone(phone))
        except Exception as e:
            print(f"[MessagingAgent] supersede check failed: {e!r}")

        charge_usd, expected = airtable.allocate_unique_amount(total_usd, coin)
        if coin == "BTC" and not expected:
            return "One moment, dear — let me get you the current BTC amount."
        ref = _order_ref()
        try:
            # `shipping` is the speed the customer is paying for, so the
            # warehouse buys the right label (US: standard / overnight).
            order = airtable.create_pending_order(lead_id, phone, items, charge_usd, coin,
                                                  expected, ref, airtable.week_tag(),
                                                  warehouse,
                                                  shipping=shipping_option(shipping, warehouse))
        except Exception as e:
            print(f"[MessagingAgent] pending order create failed: {e!r}")
            return "Sorry dear, a small hiccup setting up your order — please try again in a moment."
        airtable.update_lead_status(lead_id, "Converted", notes=notes)
        if at_cost:
            # The order carries the code: that is what marks it an at-cost order
            # in Airtable and reports, and for a one-time code it is what spends
            # it (is_promo_redeemed). If this write fails the order still stands
            # — shout, don't stall.
            try:
                airtable.orders.update(order["id"], {"promo_code": at_cost_code})
            except Exception as e:
                print(f"[AtCost] could not stamp {at_cost_code} on {ref}: {e!r}")
                _notify_operators(f"[AT-COST · code not recorded] {ref} for {phone} was placed "
                                  f"at cost under {at_cost_code} but the code could not be "
                                  f"written to the order. Set the order's promo_code by hand "
                                  f"so it is reported (and, if one-time, spent) correctly.")
        _pending_payments[phone] = {"order_id": order["id"], "coin": coin, "expected": expected,
                                    "since": time.time() - 180, "charge_usd": charge_usd, "ref": ref}
        set_stage(phone, "awaiting_payment")
        print(f"[MessagingAgent] Pending order {ref} ({order['id']}) — ${charge_usd} {coin}"
              + (f" [AT COST · {at_cost_code}]" if at_cost else ""))
        # Send the wallet address as its OWN bare message (nothing else in the bubble)
        # so the customer can long-press → copy cleanly. Delayed a beat so it arrives
        # AFTER the instructions reply below.
        def _send_bare_address():
            time.sleep(2)
            try:
                _send_to_prospect(phone, addr)
            except Exception as e:
                print(f"[MessagingAgent] bare-address send failed: {e!r}")
        import threading
        threading.Thread(target=_send_bare_address, daemon=True).start()
        return _payment_instructions(coin, expected, charge_usd, addr)

    return reply


def _upsert_lead(phone: str, name: str, buyer_type: str | None,
                 notes: str, existing_lead: dict | None, status: str) -> dict | None:
    if existing_lead:
        airtable.update_lead_status(existing_lead["id"], status, notes=notes)
        if buyer_type:
            airtable.leads.update(existing_lead["id"], {"buyer_type": buyer_type})
        return existing_lead
    else:
        airtable.create_lead(
            name=name or phone,
            email="",
            phone=phone,
            buyer_type=buyer_type or "Individual",
            source="Direct",
            notes=notes,
        )
        lead = airtable.find_lead_by_phone(phone)
        if lead:
            airtable.update_lead_status(lead["id"], status)
        return lead


def _extract_text(response) -> str:
    text = ""
    for block in response.content:
        if hasattr(block, "text"):
            text += block.text
    return text


def _parse_json(text: str) -> dict:
    # Find the outermost JSON object at the end of the text via a balanced-brace
    # scan back from the last "}". (rfind alone breaks on nested objects like
    # line_items, grabbing only the last inner object.)
    end = text.rfind("}")
    if end != -1:
        depth = 0
        for i in range(end, -1, -1):
            c = text[i]
            if c == "}":
                depth += 1
            elif c == "{":
                depth -= 1
                if depth == 0:
                    try:
                        return json.loads(text[i:end + 1])
                    except (json.JSONDecodeError, ValueError):
                        break
    # Fallback: any flat JSON object
    try:
        import re
        match = re.search(r'\{[^{}]*\}', text, re.DOTALL)
        if match:
            return json.loads(match.group())
    except (json.JSONDecodeError, ValueError):
        pass
    # Extract reply_message from plain text as last resort
    if text.strip():
        # Use whatever Claude said as the reply
        clean = text.split("{")[0].strip() if "{" in text else text.strip()
        if clean:
            return {"action": "continue", "reply_message": clean}
    return {"action": "continue", "reply_message": "What product are you looking for, dear, and how many kits?"}


# ── Twilio helpers ─────────────────────────────────────────────────────────────

# Public Railway URL — serves the bilingual XLSX price list as a downloadable file.
# WhatsApp shows the document name from the URL's last path segment, so we serve
# (and link to) a Chinese-named path: 北线集团研究肽价格表.xlsx
# ("Northline Group Research Peptide Price List").
from urllib.parse import quote as _urlquote

_BASE_URL = "https://peptide-agents-production.up.railway.app"
_CN_XLSX_FILENAME = "北线集团研究肽价格表.xlsx"
PRICE_LIST_XLSX_URL = f"{_BASE_URL}/{_urlquote(_CN_XLSX_FILENAME)}"

# The US warehouse gets its OWN sheet — a different, much shorter catalog at
# different prices, with a vial column China does not have. Sending the China
# sheet to a US buyer would quote them 121 products we cannot ship from there,
# at prices they will not be charged. English filename: this one is not going to
# a Chinese-speaking buyer.
_US_XLSX_FILENAME = "Northline_US_Warehouse_Price_List.xlsx"
PRICE_LIST_US_XLSX_URL = f"{_BASE_URL}/{_urlquote(_US_XLSX_FILENAME)}"

PRICE_LIST_URLS = {
    WAREHOUSE_CHINA: PRICE_LIST_XLSX_URL,
    WAREHOUSE_US: PRICE_LIST_US_XLSX_URL,
}


def _send_at_cost_list(to: str, warehouse: str = DEFAULT_WAREHOUSE) -> None:
    """The at-cost table as WhatsApp text, for a buyer holding an at-cost code.
    Text, not the spreadsheet: the XLSX/PDF are the CUSTOMER sheets and there is
    deliberately no at-cost artwork to send by mistake."""
    from core.pricing import _chunk, _catalog_rows_text
    warehouse = warehouse if warehouse in WAREHOUSES else DEFAULT_WAREHOUSE
    avail = stock.available_skus(warehouse)
    if avail is not None and not avail:
        _send_to_prospect(to, "We are restocking right now, dear 🙏 New stock is being tested "
                              "and goes on sale as soon as its report is in. Please check back "
                              "with me soon.")
        return
    lines = _catalog_rows_text(warehouse, True, avail).splitlines()
    for part in _chunk(["*YOUR PRICES — " + ("US WAREHOUSE*" if warehouse == WAREHOUSE_US
                                              else "CHINA WAREHOUSE*"), ""] + lines[3:]):
        _send_to_prospect(to, part)


def _send_price_list(to: str, warehouse: str = DEFAULT_WAREHOUSE) -> None:
    """
    Send the bilingual XLSX price list as a WhatsApp document attachment —
    no accompanying text, just the spreadsheet file. Recipients open it in
    Excel / Numbers / Sheets. Falls back to text only if the attachment fails.
    """
    warehouse = warehouse if warehouse in WAREHOUSES else DEFAULT_WAREHOUSE
    url = PRICE_LIST_URLS[warehouse]
    from_number = settings.twilio_whatsapp_from if "whatsapp" in to else settings.twilio_phone_number
    # LOT GATE (HANDOFF §39). The spreadsheet lists the whole catalog; while only
    # part of it is in stock, send the in-stock list as text instead, so a buyer
    # is never handed prices for products we will refuse to sell.
    avail = stock.available_skus(warehouse)
    if avail is not None and not avail >= _sheet_skus(warehouse):
        if not avail:
            print(f"[PriceList] {warehouse}: nothing released — restocking note to {to!r}")
            _send_to_prospect(to, "We are restocking right now, dear 🙏 New stock is being "
                                  "tested and goes on sale as soon as its report is in. Please "
                                  "check back with me soon.")
            return
        print(f"[PriceList] {warehouse}: {len(avail)} SKU(s) in stock — text list to {to!r}")
        _send_text_price_list(from_number, to, warehouse, available=avail)
        return
    print(f"[PriceList] Sending {warehouse} XLSX (no text) to {to!r} from {from_number!r} — {url}")
    try:
        msg = twilio_client.messages.create(
            from_=from_number,
            to=to,
            media_url=[url],
        )
        print(f"[PriceList] Sent OK: SID={msg.sid} status={msg.status}")
    except Exception as e:
        print(f"[PriceList] XLSX send failed: {e!r} — sending text fallback")
        _send_text_price_list(from_number, to, warehouse)


def _send_proof_media(to: str, key: str, caption: str = "") -> bool:
    """Send a proof/legitimacy asset (lab video or product photo) to a prospect as
    a WhatsApp media attachment. Returns True if a media message was sent."""
    from core.proof_media import get_media_by_key, PROOF_DIR
    entry = get_media_by_key(key)
    if not entry:
        print(f"[Proof] No proof asset for key {key!r} — skipping")
        return False
    from_number = settings.twilio_whatsapp_from if "whatsapp" in to else settings.twilio_phone_number
    url = f"{_BASE_URL}/proof/{_urlquote(entry['file'])}"
    try:
        msg = twilio_client.messages.create(
            from_=from_number, to=to, media_url=[url],
            body=(caption or None),
        )
        airtable.log_message(to, "outbound", f"📎 [sent proof {entry['type']}: {key}] {caption}".strip())
        print(f"[Proof] Sent {key!r} ({entry['file']}) to {to}: SID={msg.sid}")
        return True
    except Exception as e:
        print(f"[Proof] Send of {key!r} failed: {e!r}")
        return False


def _sheet_skus(warehouse: str) -> set[str]:
    """Every SKU the warehouse's price sheet lists."""
    from core.pricing import us_skus, CATALOG as _CAT
    return set(us_skus()) if warehouse == WAREHOUSE_US else {i["sku"] for i in _CAT}


def _send_text_price_list(from_number: str, to: str,
                          warehouse: str = DEFAULT_WAREHOUSE,
                          available: set[str] | None = None) -> None:
    """Plain-text price list: the fallback when the spreadsheet fails, and the
    in-stock list while the lot gate (HANDOFF §39) holds part of the catalog back."""
    if available is None:
        available = stock.available_skus(warehouse)
    fallback_msgs = get_price_list_messages(warehouse, available)
    for m in fallback_msgs:
        try:
            twilio_client.messages.create(body=m, from_=from_number, to=to)
        except Exception as e2:
            print(f"[PriceList] Text fallback also failed: {e2!r}")


def send_sms(to: str, body: str):
    msg = twilio_client.messages.create(
        body=body,
        from_=settings.twilio_phone_number,
        to=to,
    )
    print(f"[MessagingAgent] Sent SMS to {to}: SID={msg.sid}")
    return msg.sid


def _whatsapp_window_open(phone: str) -> bool:
    """True if the customer messaged us within ~24h — WhatsApp only delivers
    freeform business messages inside that window (error 63016 outside it).
    Judged from the durable Airtable transcript; on any doubt, assume CLOSED
    (the approved template is always deliverable, freeform is not)."""
    try:
        rows = airtable.get_recent_messages_for_phone(phone, limit=30)
        last_in = next((r["fields"].get("sent_at") for r in reversed(rows)
                        if r["fields"].get("direction") == "inbound"), None)
        if not last_in:
            return False
        dt = datetime.fromisoformat(last_in.replace("Z", "+00:00"))
        return datetime.now(timezone.utc) - dt < timedelta(hours=23, minutes=30)
    except Exception as e:
        print(f"[Window] check failed for {phone}: {e!r} — assuming closed")
        return False


def send_tracking_to_customer(phone: str, tracking, name: str = "") -> bool:
    """Text a customer their shipping tracking number(s) in Lily's voice (WhatsApp).

    `tracking` is a string, or a LIST when the order ships in several packages —
    a heavy order is split under the 2 kg cap (core/shipping.py) and each parcel
    gets its own number. A buyer who is told about one parcel and receives three
    assumes two are lost, so the count is stated explicitly (Jordan, 2026-08-31).

    Uses the approved WhatsApp template when their 24h session window is closed.
    The template takes ONE variable, so the numbers are joined into it — no new
    template approval needed. Best-effort: logs and returns False on failure.
    """
    numbers = [t.strip() for t in ([tracking] if isinstance(tracking, str) else list(tracking))
               if (t or "").strip()]
    if not phone or not numbers:
        return False
    from_number = settings.twilio_whatsapp_from if "whatsapp" in phone else settings.twilio_phone_number
    dear = f"{name}, " if name else ""
    joined = ", ".join(numbers)
    if len(numbers) == 1:
        body = (f"Wonderful news, {dear}dear! 🎉 Your shipment is booked and your tracking number is "
                f"*{numbers[0]}*. It will show movement once the carrier scans it in — I will "
                f"also send you a photo of your vials before they go out. Thank you so much for your "
                f"order, dear — message me anytime! 😊")
    else:
        lines = "\n".join(f"  {i}. *{n}*" for i, n in enumerate(numbers, start=1))
        body = (f"Wonderful news, {dear}dear! 🎉 Your order is on its way in {len(numbers)} packages, "
                f"so please look out for all of them:\n{lines}\n"
                f"They will show movement once the carrier scans them in, and they may not arrive on "
                f"the same day. I will also send you a photo of your vials before they go out. Thank "
                f"you so much for your order, dear — message me anytime! 😊")
    tracking = joined
    try:
        if _whatsapp_window_open(phone) or not settings.tracking_content_sid:
            msg = twilio_client.messages.create(body=body, from_=from_number, to=phone)
        else:
            msg = twilio_client.messages.create(
                content_sid=settings.tracking_content_sid,
                content_variables=json.dumps({"1": tracking.strip()}),
                from_=from_number, to=phone)
            body = f"[template] Your order has shipped. Tracking: {tracking.strip()}"
        airtable.log_message(phone, "outbound", body)  # transcript
        print(f"[Tracking] Sent tracking to {phone}: SID={msg.sid}")
        return True
    except Exception as e:
        print(f"[Tracking] Send to {phone} failed: {e!r}")
        return False


def send_vial_photo_to_customer(phone: str, media_url, name: str = "") -> bool:
    """WhatsApp a customer the photo(s) of their packed vials in Lily's voice.

    `media_url` is a URL, or a LIST when the order ships in several packages —
    one photo per parcel (§30i).

    INSIDE the 24h window: one message carrying every photo (Twilio caps media at
    10 per message). OUTSIDE it: one approved template message PER photo, because
    a WhatsApp template header holds exactly one media item (§30j).

    Returns True only if EVERY photo was sent, so a partial delivery does not get
    marked as a finished job. Best-effort — logs and returns False on failure."""
    urls = [u for u in ([media_url] if isinstance(media_url, str) else list(media_url or []))
            if u]
    if not phone or not urls:
        return False
    from_number = settings.twilio_whatsapp_from if "whatsapp" in phone else settings.twilio_phone_number
    dear = f"{name}, " if name else ""
    if len(urls) == 1:
        body = (f"Look, {dear}dear! 😊 Your vials are packed and ready — I wanted you to see them "
                f"before they ship. Everything is prepared with care. Thank you again for your "
                f"order, dear! 🙏")
    else:
        body = (f"Look, {dear}dear! 😊 Your vials are packed and ready — here is a photo of each "
                f"of your {len(urls)} packages so you can see everything before it ships. "
                f"Everything is prepared with care. Thank you again for your order, dear! 🙏")
    try:
        if _whatsapp_window_open(phone) or not settings.vial_content_sid:
            # Twilio caps media at 10 per message; more packages than that is not a
            # thing today (the largest split so far is 14 water kits in ONE box).
            msg = twilio_client.messages.create(body=body, from_=from_number, to=phone,
                                                media_url=urls[:10])
            airtable.log_message(phone, "outbound", body + " [sent vial photo]")
        else:
            # A WhatsApp template header carries exactly ONE media item — that is
            # the platform, not our approval state, so no new template can ever
            # carry N photos (checked 2026-08-31; see §30j). Outside the 24h window
            # we therefore send ONE approved template message PER PACKAGE.
            #
            # Do NOT pass the list as the variable: it would serialize a JSON array
            # into a single-value slot and Twilio would reject the whole send.
            #
            # The approved template has exactly one variable (the image), so its
            # body cannot say "1 of 3" — the photos arrive as N messages with the
            # same wording. Each parcel still gets its own picture, which is what
            # §16 needs; the alternative was one stitched grid too small to read
            # the customer's name and address off.
            sent_n = 0
            for i, u in enumerate(urls, 1):
                try:
                    msg = twilio_client.messages.create(
                        content_sid=settings.vial_content_sid,
                        content_variables=json.dumps({"1": u}),
                        from_=from_number, to=phone)
                    sent_n += 1
                    print(f"[VialPhoto] template {i}/{len(urls)} to {phone}: SID={msg.sid}")
                except Exception as e:
                    # Per-photo, so one bad URL cannot cost the customer the rest.
                    print(f"[VialPhoto] template {i}/{len(urls)} to {phone} FAILED: {e!r}")
            airtable.log_message(
                phone, "outbound",
                f"[template] vial photo sent ({sent_n} of {len(urls)} package(s))")
            if sent_n != len(urls):
                # Return False so the order is NOT marked photo-sent: it stays on
                # the manifest's photo tab where someone can see it, rather than
                # looking finished while the customer saw part of the job.
                print(f"[VialPhoto] only {sent_n}/{len(urls)} photos reached {phone} "
                      f"— NOT marking the order as photographed")
                return False
            return True
        print(f"[VialPhoto] Sent vial photo to {phone}: SID={msg.sid}")
        return True
    except Exception as e:
        print(f"[VialPhoto] Send to {phone} failed: {e!r}")
        return False


# Cost guardrail: cap paid Claude replies per prospect per day. A troll chatting
# with Lily all day would otherwise run an open-ended Anthropic bill (auto-reload
# would keep feeding it). Past the cap Lily sends a canned, time-aware excuse —
# "it's very late here" only when it actually IS late in China (persona lives in
# HK), a busy-day excuse otherwise — with NO Claude call, and ops get one alert
# email per phone per day. Real buyers close an order in 10–30 messages and never
# see this. Day boundary = China midnight, matching "tomorrow" in the night line.
from zoneinfo import ZoneInfo

_CHINA_TZ = ZoneInfo("Asia/Hong_Kong")
_daily_counts: dict[str, dict] = {}  # phone -> {"day", "n", "alerted"}

_CAP_NIGHT_REPLIES = [
    "So sorry dear, it is very late here now and I must sleep soon 😊 I will reply to "
    "you tomorrow when I am back, okay? Rest well! 🙏",
    "Dear, it is almost midnight here! 🌙 Let me continue with you tomorrow when I am "
    "fresh — I don't want to give you wrong information when I am sleepy 😊",
]
_CAP_DAY_REPLIES = [
    "So sorry dear, it is very busy at the warehouse today! 🙏 I will come back to you "
    "as soon as I am free, okay? Thank you for your patience 😊",
    "Dear, please give me a little time — many customers today! 😊 I will message you "
    "as soon as I can, I promise 🙏",
]


def _over_daily_cap(phone: str) -> bool:
    """Count this inbound; True once the prospect exceeds today's reply cap."""
    day = datetime.now(_CHINA_TZ).strftime("%Y-%m-%d")
    rec = _daily_counts.get(phone)
    if not rec or rec["day"] != day:
        rec = {"day": day, "n": 0, "alerted": False}
        _daily_counts[phone] = rec
    rec["n"] += 1
    if rec["n"] <= settings.agent_daily_msg_cap:
        return False
    if not rec["alerted"]:
        rec["alerted"] = True
        try:
            from agents.weekly_report import _send_email
            _send_email(f"NOTICE: prospect {phone} hit the daily message cap",
                        f"{phone} sent {rec['n']} messages today (cap "
                        f"{settings.agent_daily_msg_cap}). They are now getting canned "
                        f"'I'm busy/asleep, dear' replies instead of Claude-generated ones, "
                        f"so they cost ~nothing. The cap resets at midnight China time.\n\n"
                        f"If this is a legitimate big customer, just wait for the reset or "
                        f"raise AGENT_DAILY_MSG_CAP in Railway. If it's abuse, block the "
                        f"number in the Twilio console (Messaging → Settings → deny list).", [])
        except Exception as e:
            print(f"[Cap] alert email failed: {e!r}")
    return True


def _cap_reply() -> str:
    """A canned Lily excuse that matches the actual time of day in China."""
    hour = datetime.now(_CHINA_TZ).hour
    pool = _CAP_NIGHT_REPLIES if (hour >= 22 or hour < 7) else _CAP_DAY_REPLIES
    return secrets.choice(pool)


# If the brain is unreachable (Anthropic API outage / exhausted credits / any bug),
# the customer still gets a warm human answer instead of silence, and we return 200
# so Twilio doesn't retry and double-log the inbound. Ops get an emailed alert at
# most once per hour so the outage can't stay silent (that is how the exhausted-
# credits outage of 2026-07-08 went unnoticed until a live prospect was ghosted).
_FALLBACK_REPLIES = [
    "So sorry dear, give me just a little moment — I will be right back with you! 😊",
    "One moment please dear, I am just checking something for you — back very soon! 🙏",
    "Sorry to keep you waiting dear! I will get right back to you in a few minutes 😊",
]
_last_outage_alert = 0.0


def _alert_outage(err: str):
    global _last_outage_alert
    now = time.time()
    if now - _last_outage_alert < 3600:
        return
    _last_outage_alert = now
    try:
        from agents.weekly_report import _send_email
        _send_email("ALERT: Northline agent cannot reply to customers",
                    f"handle_inbound is raising — customers are getting the canned holding reply.\n\n"
                    f"Error: {err}\n\nIf this mentions credit balance, top up the Anthropic API "
                    f"account (console.anthropic.com → Plans & Billing).", [])
    except Exception as e:
        print(f"[MessagingAgent] outage alert email failed: {e!r}")


def twilio_webhook_handler(form_data: dict) -> str:
    from_phone = form_data.get("From", "")
    body = form_data.get("Body", "").strip()
    profile_name = form_data.get("ProfileName", "")

    # Inbound media (white-label artwork). Twilio posts MediaUrl0..N; the URLs need
    # account auth to fetch, so we only carry them through and download later.
    media: list[tuple[str, str]] = []
    try:
        for i in range(int(form_data.get("NumMedia", 0) or 0)):
            url = form_data.get(f"MediaUrl{i}", "")
            if url:
                media.append((url, form_data.get(f"MediaContentType{i}", "")))
    except (TypeError, ValueError):
        pass

    # Transcript log (Airtable) — inbound. Best-effort; never blocks the reply.
    if body or media:
        airtable.log_message(from_phone, "inbound",
                             body or f"[sent {len(media)} image(s)]")

    # Serialize per-phone so rapid back-to-back messages are handled one at a time
    # (this alone prevents the double-greet race). We intentionally do NOT suppress
    # "duplicate" replies here: a customer waiting on payment may ping several times,
    # and each ping MUST get an answer — silencing repeats made the agent look like it
    # ghosted (and, to a paying customer, like a scam).
    with _lock_for(from_phone):
        # Daily cost cap (skip for RESET and operator control messages)
        if (body.strip().upper() != "RESET" and not _is_operator(from_phone)
                and _over_daily_cap(from_phone)):
            reply = _cap_reply()
        else:
            try:
                reply = handle_inbound(from_phone, body, name=profile_name, media=media)
            except Exception as e:
                import traceback
                traceback.print_exc()
                _alert_outage(repr(e))
                reply = secrets.choice(_FALLBACK_REPLIES)

    if reply:
        airtable.log_message(from_phone, "outbound", reply)

    twiml = MessagingResponse()
    if reply:
        twiml.message(reply)
    return str(twiml)


def initiate_outreach(phone: str, lead_id: str, buyer_type: str):
    templates = {
        "Research lab": f"Hi, this is {settings.company_name}! We specialize in research peptides for labs. What compounds are you working with?",
        "Distributor": f"Hi from {settings.company_name}! Interested in our wholesale program. What's your distribution territory?",
        "Individual": f"Hi, this is {settings.company_name}. Our peptides are for research use only. Can you confirm your research affiliation?",
    }
    message = templates.get(buyer_type, f"Hi, this is {settings.company_name}! How can we help you?")
    send_sms(phone, message)
    airtable.update_lead_status(lead_id, "Contacted", notes=f"Outbound initiated: {datetime.now(timezone.utc).isoformat()}")


if __name__ == "__main__":
    import sys
    phone = sys.argv[1] if len(sys.argv) > 1 else "+15550000000"
    message = sys.argv[2] if len(sys.argv) > 2 else "Hi, I'm a researcher at MIT interested in BPC-157."
    reply = handle_inbound(phone, message, name="Test User")
    print(f"\nReply: {reply}")

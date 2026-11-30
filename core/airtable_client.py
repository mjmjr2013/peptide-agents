from __future__ import annotations
from pyairtable import Api
from config import settings


class TxAlreadyUsed(Exception):
    """A transaction hash is already the payment of record on another order.
    Raised by `mark_order_paid` so one on-chain payment can never settle two
    orders (HANDOFF §39)."""


class AlreadyPaid(Exception):
    """An order already carries a real transaction hash. Raised instead of
    overwriting it — see `claim_warehouse_fee`."""


class AirtableClient:
    """Thin wrapper around pyairtable with table references."""

    TABLE_LEADS = "Leads"
    TABLE_ORDERS = "Orders"
    TABLE_ORDER_ITEMS = "Order Items"
    TABLE_LABS = "Labs"
    TABLE_CAMPAIGNS = "Campaigns"
    TABLE_MESSAGES = "Messages"
    TABLE_QA = "QA Issues"

    def __init__(self):
        self.api = Api(settings.airtable_api_key)
        self.base_id = settings.airtable_base_id

    def table(self, name: str):
        return self.api.table(self.base_id, name)

    @property
    def leads(self):
        return self.table(self.TABLE_LEADS)

    @property
    def orders(self):
        return self.table(self.TABLE_ORDERS)

    @property
    def labs(self):
        return self.table(self.TABLE_LABS)

    @property
    def campaigns(self):
        return self.table(self.TABLE_CAMPAIGNS)

    @property
    def order_items(self):
        return self.table(self.TABLE_ORDER_ITEMS)

    @property
    def messages(self):
        return self.table(self.TABLE_MESSAGES)

    @property
    def qa_issues(self):
        return self.table(self.TABLE_QA)

    # ── Messages (conversation transcript log) ──────────────────────────────

    def log_message(self, phone: str, direction: str, body: str,
                    lead_id: str | None = None) -> None:
        """Append one WhatsApp message to the Messages table so the team can read
        full prospect transcripts in Airtable. Best-effort: never raises into the
        message-handling path (a logging failure must not drop a customer reply)."""
        try:
            fields: dict = {
                "phone": (phone or "").replace("whatsapp:", ""),
                "direction": direction,
                "body": body or "",
                "sent_at": __import__("datetime").datetime.now(
                    __import__("datetime").timezone.utc).isoformat(),
            }
            if lead_id:
                fields["Lead"] = [lead_id]
            self.messages.create(fields)
        except Exception as e:
            print(f"[airtable] log_message failed: {e!r}")

    # ── QA Issues (the reviewer → fixer queue, HANDOFF §34) ─────────────────
    # One row per problem conversation the transcript reviewer flagged. The
    # reviewer (Railway) writes it; the fixer loop (Claude Code on the Mac,
    # tools/qa_loop.py) works it and writes the outcome back; the notifier
    # (Railway, hourly) emails Jordan on every status change. Airtable is the
    # only channel between the three — no other shared state.
    QA_OPEN_STATUSES = ("open", "in_progress", "pr_open", "needs_jordan", "deploy_failed")

    def find_open_qa_issue_for_phone(self, phone: str) -> dict | None:
        """The live row for this phone, if the reviewer already queued one that
        nobody has closed. Keeps one thread → one row across 6-hourly runs."""
        clauses = ",".join(f"{{status}}='{s}'" for s in self.QA_OPEN_STATUSES)
        rows = self.qa_issues.all(formula=f"AND({{phone}}='{phone}', OR({clauses}))")
        rows.sort(key=lambda r: r["fields"].get("flagged_at", ""), reverse=True)
        return rows[0] if rows else None

    def queue_qa_issue(self, phone: str, severity: str, summary: str, issues: list[dict],
                       transcript: str, suspected_cause: str = "",
                       now_iso: str | None = None) -> tuple[dict, bool]:
        """Create the row for a flagged thread, or refresh the open one for the
        same phone. Returns (record, created). `created` is False when an open
        row was updated instead — the caller uses that to send ONE alert email
        per problem, not one per reviewer pass."""
        import json
        from datetime import datetime, timezone
        now_iso = now_iso or datetime.now(timezone.utc).isoformat()
        existing = self.find_open_qa_issue_for_phone(phone)
        payload = {
            "severity": severity,
            "summary": (summary or "")[:5000],
            "issues": json.dumps(issues, ensure_ascii=False, indent=1)[:90000],
            "transcript": (transcript or "")[:90000],
            "suspected_cause": (suspected_cause or "")[:5000],
            "last_seen_at": now_iso,
        }
        if existing:
            payload["runs"] = int(existing["fields"].get("runs") or 1) + 1
            return self.qa_issues.update(existing["id"], payload), False
        payload.update({"phone": phone, "status": "open", "flagged_at": now_iso, "runs": 1})
        return self.qa_issues.create(payload), True

    def get_qa_issues(self, statuses: tuple[str, ...] | None = None) -> list[dict]:
        """Rows in the given statuses (default: every open one), oldest first."""
        statuses = statuses or self.QA_OPEN_STATUSES
        clauses = ",".join(f"{{status}}='{s}'" for s in statuses)
        rows = self.qa_issues.all(formula=f"OR({clauses})")
        rows.sort(key=lambda r: r["fields"].get("flagged_at", ""))
        return rows

    def get_qa_issues_to_notify(self) -> list[dict]:
        """Rows whose status moved since Jordan was last emailed about them."""
        rows = self.qa_issues.all(formula="{status}!={notified_status}")
        rows.sort(key=lambda r: r["fields"].get("flagged_at", ""))
        return rows

    def update_qa_issue(self, record_id: str, **fields) -> dict:
        return self.qa_issues.update(record_id, fields)


    # ── Leads ──────────────────────────────────────────────────────────────

    def create_lead(self, name: str, email: str, phone: str, buyer_type: str,
                    source: str, campaign_id: str | None = None, notes: str = "",
                    status: str = "New") -> dict:
        # `status`: the website chat's wholesale desk (agents/web_chat.py) creates its
        # leads already "Qualified" — one write, not a create plus an update.
        fields: dict = {
            "Name": name,
            "email": email,
            "phone": phone,
            "buyer_type": buyer_type,
            "source": source,
            "status": status,
            "notes": notes,
        }
        if campaign_id:
            fields["campaign_id"] = [campaign_id]
        return self.leads.create(fields)

    def update_lead_status(self, record_id: str, status: str, notes: str | None = None) -> dict:
        fields = {"status": status}
        if notes:
            fields["notes"] = notes
        return self.leads.update(record_id, fields)

    def get_lead(self, record_id: str) -> dict:
        return self.leads.get(record_id)

    def find_lead_by_phone(self, phone: str) -> dict | None:
        results = self.leads.all(formula=f"{{phone}}='{phone}'")
        return results[0] if results else None

    # ── Orders ─────────────────────────────────────────────────────────────

    def update_order(self, record_id: str, **fields) -> dict:
        """Write fields on one order. The payment watcher's `payment_flagged` write
        called this for months after §22 deleted it (2026-08-17): every write
        raised, was swallowed, and a near-miss payment was never actually flagged
        — so ops were re-emailed about it every watcher cycle. Restored in §39."""
        return self.orders.update(record_id, fields)

    def get_order(self, record_id: str) -> dict:
        return self.orders.get(record_id)

    # ── Fulfillment orders (multi-item, crypto-verified, weekly-batched) ─────

    @staticmethod
    def week_tag(dt=None) -> str:
        """Tag for the current Sun–Sat week, as the ending-Saturday date (report TZ)."""
        from datetime import datetime, timedelta
        try:
            from zoneinfo import ZoneInfo
            tz = ZoneInfo(settings.report_timezone)
        except Exception:
            tz = None
        now = dt or datetime.now(tz)
        offset = (5 - now.weekday()) % 7  # weekday: Mon=0..Sun=6; Sat=5
        return (now + timedelta(days=offset)).strftime("%Y-%m-%d")

    def allocate_unique_amount(self, base_usd: float, coin: str,
                               exact: bool = False) -> tuple[float, float]:
        """Return (usd_charge, expected_amount). usd_charge = an amount not currently in
        use among awaiting orders, so each payment maps to one order.
        expected_amount is in the coin's units (USDT≈USD; BTC via live rate).

        exact=False (normal negotiated orders, always whole dollars): append a unique
        cents tail. The dollar base is CEILED so a fractional base can never round the
        customer DOWN — int() used to truncate, which would have quoted $2693.01 on a
        $2693.50 order.
        exact=True (pre-approved fixed-price deals): honour the agreed total to the cent
        and only nudge upward on an actual collision — a price Daniel quoted the customer
        should be the price they are asked to send."""
        import math
        used = {round(float(o["fields"].get("total_price") or 0), 2)
                for o in self.get_awaiting_orders()}
        # Keep every concurrent awaiting charge ≥ $0.10 apart (not just distinct), so an
        # exact payer is always an UNAMBIGUOUS match even when two orders share a base price
        # (the matcher's exact tolerance is $0.05).
        def _clear(c: float) -> bool:
            return all(abs(c - u) >= 0.10 for u in used)
        charge = round(base_usd, 2)
        if exact:
            while not _clear(charge):
                charge = round(charge + 0.01, 2)
        else:
            base_dollars = float(math.ceil(charge))
            charge = round(base_dollars + 0.01, 2)
            for cents in range(1, 100):
                cand = round(base_dollars + cents / 100, 2)
                if _clear(cand):
                    charge = cand
                    break
        if coin.upper() == "BTC":
            from core.crypto_verify import usd_to_btc
            expected = usd_to_btc(charge) or 0.0
        else:
            expected = charge
        return charge, expected

    def create_pending_order(self, lead_id: str, ship_phone: str, items: list[dict],
                             total_usd: float, coin: str, expected_amount: float,
                             order_ref: str, week: str,
                             warehouse: str = "", shipping: str = "") -> dict:
        """items: [{product, spec, kits, line_total, sku}]. Creates the Order (awaiting
        payment) plus one Order Item row per product.

        `shipping` is the speed the customer paid for, in the warehouse's own word
        (core.shipping.shipping_option: US standard/overnight, China
        standard/expedited). It is what the manifest shows the crew, so an
        overnight order is not sent standard. Written to the Orders `shipping`
        field (single line text, added 2026-11-29 by
        tools/add_order_shipping_field.py) with the same fail-open rule as
        `warehouse` below.

        `warehouse` ("china"/"us") is written only if the Orders table HAS that
        field. Airtable rejects the whole create with 422 UNKNOWN_FIELD_NAME for
        an unknown key, so a field Jordan has not added yet would take down every
        order the moment this deploys. It is therefore attempted once, and on
        that specific failure retried without it — the order is worth more than
        the column. Add the field in Airtable and it starts populating with no
        code change; until then `_warehouse_field_ok` stays False after the first
        miss so we do not pay a failed request per order.
        """
        summary = ", ".join(self._line_summary(i) for i in items)
        fields = {
            "order_ref": order_ref,
            "lead_id": [lead_id],
            "product": summary,
            "total_price": total_usd,
            "coin": coin.upper(),
            "expected_amount": expected_amount,
            "payment_status": "awaiting",
            "fulfillment_status": "recorded",
            "week_tag": week,
            "ship_phone": ship_phone,
        }
        optional = {}
        if warehouse and self._warehouse_field_ok:
            optional["warehouse"] = warehouse
        if shipping and self._shipping_field_ok:
            optional["shipping"] = shipping
        order = None
        while optional and order is None:
            try:
                order = self.orders.create({**fields, **optional})
            except Exception as e:
                text = str(e)
                if "UNKNOWN_FIELD_NAME" not in text:
                    raise
                # Airtable names the unknown field; drop that one and try again.
                # If the message does not say, drop the newest column first
                # (shipping), so an old, working `warehouse` is not lost with it.
                named = [k for k in optional if f'"{k}"' in text] or [list(optional)[-1]]
                for k in named:
                    optional.pop(k)
                    setattr(self, f"_{k}_field_ok", False)
                    print(f"[Airtable] Orders has no '{k}' field — "
                          + ("add it to record which warehouse each order shipped from."
                             if k == "warehouse" else
                             "run tools/add_order_shipping_field.py so the manifest shows "
                             "each order's shipping speed.")
                          + " Continuing without it.")
        if order is None:
            order = self.orders.create(fields)
        for it in items:
            vials = int(it.get("vials") or 0)
            item_fields = {
                "item": f"{order_ref} · {it['product']} {it['spec']}".strip()
                        + (f" · {vials} single vial{'s' if vials != 1 else ''}" if vials else ""),
                "Order": [order["id"]],
                "product": it["product"],
                "spec": it.get("spec", ""),
                "kits": int(it["kits"]),
                "supplier_sku": it.get("sku") or "",
                "line_total": it.get("line_total") or 0,
            }
            if vials:
                item_fields["vials"] = vials
            self._create_order_item(item_fields, it.get("sku") or "", warehouse)
        return order

    @staticmethod
    def _line_summary(i: dict) -> str:
        vials = int(i.get("vials") or 0)
        if vials:
            return f"{vials} single vial{'s' if vials != 1 else ''} {i['product']} {i['spec']}".strip()
        return f"{int(i['kits'])}x {i['product']} {i['spec']}".strip()

    def _create_order_item(self, fields: dict, sku: str, warehouse: str) -> dict:
        """One Order Items row, with the released lot(s) it will be filled from.

        LOT TRACEABILITY (HANDOFF §39). `lot` records which released lot(s) of
        this SKU were on sale at this warehouse when the order was taken, so a
        lot found bad later can be traced to the orders it reached. Same
        fail-open rule as `warehouse` above: if the Order Items table has no
        `lot` field yet, the row is written without it — never lose the order.
        """
        lots = []
        if sku and self._lot_field_ok:
            try:
                from core import stock
                lots = stock.released_lots(sku, warehouse or "china")
            except Exception as e:
                print(f"[Airtable] lot lookup failed for {sku}: {e!r}")
        if lots and self._lot_field_ok:
            try:
                return self._create_item_row({**fields, "lot": ", ".join(lots)})
            except Exception as e:
                if "UNKNOWN_FIELD_NAME" not in str(e):
                    raise
                self._lot_field_ok = False
                print("[Airtable] Order Items has no 'lot' field — run "
                      "tools/create_lots_table.py. Continuing without it.")
        return self._create_item_row(fields)

    def _create_item_row(self, fields: dict) -> dict:
        """Create one Order Items row; a `vials` count (website single vials, §48) is
        dropped once, loudly, if the column does not exist — the line's text still says
        how many vials, and the order is never lost over a column."""
        if "vials" in fields and not self._vials_field_ok:
            fields = {k: v for k, v in fields.items() if k != "vials"}
        try:
            return self.order_items.create(fields)
        except Exception as e:
            text = str(e)
            if "vials" not in fields or "UNKNOWN_FIELD_NAME" not in text or "vials" not in text:
                raise
            self._vials_field_ok = False
            print("[Airtable] Order Items has no 'vials' field — run "
                  "tools/add_web_order_fields.py. Continuing without it (the item text "
                  "still names the vial count).")
            return self.order_items.create({k: v for k, v in fields.items() if k != "vials"})

    _lot_field_ok = True
    _vials_field_ok = True

    # Flipped False the first time Airtable says the column does not exist, so
    # the retry above happens once per process rather than once per order.
    _warehouse_field_ok = True
    _shipping_field_ok = True

    def tx_hash_used_elsewhere(self, tx_hash: str, order_id: str) -> str:
        """order_ref of ANOTHER order already settled by this transaction, or ""."""
        tx = (tx_hash or "").strip().lower()
        if not tx or not tx.isalnum():
            return ""                   # chain hashes are hex/alnum; anything else is not ours
        for o in self.orders.all(formula=f"LOWER({{tx_hash}})='{tx}'"):
            if o["id"] != order_id:
                return o["fields"].get("order_ref") or o["id"]
        return ""

    def mark_order_paid(self, order_id: str, tx_hash: str, paid_at_iso: str) -> dict:
        """Mark an order paid by an on-chain transaction.

        ONE PAYMENT, ONE ORDER (HANDOFF §39). Payments are matched by amount on a
        shared address, and after a redeploy the reactive path looks back 7 days,
        so the same transfer could otherwise be accepted for two orders with
        close amounts. A hash already recorded on another order is refused with
        TxAlreadyUsed; callers leave the order awaiting (and the watcher's loose
        scan flags a near miss for a human).
        """
        other = self.tx_hash_used_elsewhere(tx_hash, order_id)
        if other:
            print(f"[Airtable] REFUSED: tx {tx_hash[:20]}… already settles {other}")
            raise TxAlreadyUsed(f"tx already settles {other}")
        return self.orders.update(order_id, {
            "payment_status": "paid", "tx_hash": tx_hash, "paid_at": paid_at_iso,
        })

    def set_order_shipping(self, order_id: str, **addr) -> dict:
        allowed = {"ship_name", "address_line1", "address_line2", "city",
                   "state_province", "postal_code", "country"}
        return self.orders.update(order_id, {k: v for k, v in addr.items() if k in allowed and v})

    def get_awaiting_orders(self) -> list[dict]:
        return self.orders.all(formula="{payment_status}='awaiting'")

    def get_awaiting_order_for_phone(self, phone: str) -> dict | None:
        """The (most recent) awaiting-payment order for the customer at this phone.
        Used to rebuild in-flight payment state after a redeploy wipes memory."""
        lead = self.find_lead_by_phone(phone)
        if not lead:
            return None
        lid = lead["id"]
        matches = [o for o in self.get_awaiting_orders() if lid in (o["fields"].get("lead_id") or [])]
        matches.sort(key=self._newest_first, reverse=True)
        return matches[0] if matches else None

    @staticmethod
    def _newest_first(record: dict) -> str:
        """Sort key for "the most recent of these orders".

        `created_at` is in the Airtable schema but NOTHING EVER WRITES IT — the
        field is empty on every order, so the two sorts below were sorting on ""
        and returning whatever Airtable happened to list first rather than the
        newest. That matters here: both callers pick an order to recover payment
        state onto or to supersede, and picking the wrong one of a customer's two
        awaiting orders is the kind of mistake §5/§27 exist to prevent.

        Airtable stamps every record with `createdTime` at the top level, so it is
        always available and needs no schema change. `paid_at` wins where present
        because that is the business event.
        """
        f = record.get("fields", {})
        return f.get("created_at") or f.get("paid_at") or record.get("createdTime") or ""

    def get_paid_orders_for_week(self, week: str) -> list[dict]:
        return self.orders.all(formula=f"AND({{payment_status}}='paid',{{week_tag}}='{week}')")

    def get_unbulked_paid_orders(self) -> list[dict]:
        """Paid orders not yet rolled into a supplier bulk order (weekly cadence)."""
        return self.orders.all(formula="AND({payment_status}='paid',NOT({bulk_ordered}))")

    def get_unmanifested_paid_orders(self) -> list[dict]:
        """Paid orders not yet sent to the warehouse on a manifest (daily cadence)."""
        return self.orders.all(formula="AND({payment_status}='paid',NOT({manifested}))")

    def get_orders_needing_stickers(self) -> list[dict]:
        """Paid, non-legacy orders whose vial-label list has not yet gone to the
        sticker factory AND that have not shipped. The tracking-not-sent clause keeps
        the FIRST run from sweeping the whole back catalogue of already-shipped orders
        the way an unbounded flag would; `stickers_sent` then prevents re-sending
        across weekly runs (mirrors bulk_ordered / manifested)."""
        return self.orders.all(formula=(
            "AND({payment_status}='paid',NOT({legacy_warehouse}),"
            "NOT({tracking_sent}),NOT({stickers_sent}))"))

    # Orders flagged `legacy_warehouse` predate the Jason handoff and are being
    # finished by the previous rep off-system, so they stay off his manifest and
    # daily email. Pass include_legacy=True to see them anyway (see /manifest?legacy=1).
    _NOT_LEGACY = "NOT({legacy_warehouse})"

    def is_promo_redeemed(self, code: str) -> bool:
        """True if a one-time deal code has already been used up. Redemption is derived
        from Airtable rather than tracked in memory — a code counts as spent once an
        order carrying it reaches 'paid' — so it survives redeploys and can't be
        resurrected by the awaiting-order recovery path."""
        code = (code or "").strip().upper()
        if not code:
            return False
        rows = self.orders.all(
            formula=f"AND({{promo_code}}='{code}',{{payment_status}}='paid')")
        return bool(rows)

    def get_open_promo_order(self, code: str) -> dict | None:
        """An awaiting (unpaid) order already placed under this code, if any. Used to
        supersede a stale order when the customer re-places — same guard the
        renegotiation path uses so old unique amounts can't cross-match."""
        code = (code or "").strip().upper()
        rows = self.orders.all(
            formula=f"AND({{promo_code}}='{code}',{{payment_status}}='awaiting')")
        rows.sort(key=self._newest_first, reverse=True)
        return rows[0] if rows else None

    def get_orders_needing_tracking(self, include_legacy: bool = False) -> list[dict]:
        """Paid orders the warehouse still has to enter a tracking number for."""
        clauses = ["{payment_status}='paid'", "NOT({tracking_sent})"]
        if not include_legacy:
            clauses.append(self._NOT_LEGACY)
        return self.orders.all(formula=f"AND({','.join(clauses)})")

    # Fulfillment lifecycle: recorded → in_bulk_order → labeled → shipped.
    # Stages can interleave (tracking may precede the weekly bulk; the vial photo
    # may precede tracking), so status only ever advances — never regresses.
    _FULFILLMENT_RANK = {"recorded": 0, "in_bulk_order": 1, "labeled": 2, "shipped": 3}

    def _advance_fulfillment(self, order_id: str, new_status: str, extra: dict) -> dict:
        fields = dict(extra)
        try:
            cur = self.get_order(order_id)["fields"].get("fulfillment_status", "recorded")
            if self._FULFILLMENT_RANK.get(new_status, 0) > self._FULFILLMENT_RANK.get(cur, 0):
                fields["fulfillment_status"] = new_status
        except Exception:
            fields["fulfillment_status"] = new_status  # best effort
        return self.orders.update(order_id, fields)

    def set_order_tracking(self, order_id: str, tracking_number: str,
                           complete: bool = True) -> dict:
        """Record a tracking number → status 'labeled'. Per the business flow the
        warehouse creates the label FAST (possibly before inventory arrives) as a
        trust signal; actual dispatch is the vial-photo stage ('shipped').
        NOTE: fulfillment_status is a single-select — only pass existing options
        (Airtable rejects the whole update on an unknown option value).

        `complete=False` records progress on a MULTI-PACKAGE order without
        finishing it: the numbers so far are saved, but `tracking_sent` stays
        false so the order remains on the manifest and the customer is not told
        the shipment is booked. Defaults to True, so every existing caller and
        every single-parcel order behaves exactly as before."""
        value = (tracking_number or "").strip()
        if not complete:
            return self.orders.update(order_id, {"tracking_number": value})
        return self._advance_fulfillment(order_id, "labeled", {
            "tracking_number": value,
            "tracking_sent": True,
        })

    def get_orders_needing_fulfillment(self, include_legacy: bool = False) -> list[dict]:
        """Paid orders with warehouse work outstanding: tracking number not yet
        entered OR vial photo not yet sent. Drives the /manifest page + daily email."""
        clauses = ["{payment_status}='paid'",
                   "OR(NOT({tracking_sent}),NOT({vial_photo_sent}))"]
        if not include_legacy:
            clauses.append(self._NOT_LEGACY)
        return self.orders.all(formula=f"AND({','.join(clauses)})")

    def vials_field_missing(self) -> bool:
        """True if the Order Items table has no `vials` column (single vials, §48/§49).

        A READ of that one field on one record — an unknown field name 422s and names
        itself — never the schema API and never a probe by writing, for the reasons
        payout_fields_missing below gives. WhatsApp Lily asks before taking a single-vial
        order: written without the column, the line would be "0 kits" to everyone."""
        try:
            self.order_items.all(fields=["vials"], max_records=1)
        except Exception as e:
            text = str(e)
            if "UNKNOWN_FIELD_NAME" in text or "Unknown field name" in text:
                return True
            raise RuntimeError(f"could not check Order Items for vials: {e}") from e
        return False

    # ── Warehouse payouts (HANDOFF §32) ────────────────────────────────────
    # Four fields on Orders carry the whole payout ledger. They must be created
    # by hand in Airtable — the API cannot add fields — and until they exist the
    # nightly payout REFUSES TO RUN rather than degrading like the `warehouse`
    # field does (§31). Degrading there loses a label on a report; degrading here
    # loses the record of who has been paid, and the next night pays them again.
    #
    #   warehouse_fee_paid   checkbox          ← the claim; exactly-once lives here
    #   warehouse_fee_usd    number (2 dp)
    #   warehouse_boxes      number (integer)
    #   warehouse_fee_tx     single line text  ← 'pending' while in flight
    _PAYOUT_FIELDS = ("warehouse_fee_paid", "warehouse_fee_usd",
                      "warehouse_boxes", "warehouse_fee_tx")

    def payout_fields_missing(self) -> list[str]:
        """Which payout fields the Orders table does NOT have.

        Asks for exactly those fields on one record. Airtable 422s on an unknown
        field name, so an UNKNOWN_FIELD_NAME error names the missing one — a pure
        read that answers the question without touching a record.

        It deliberately does NOT use `orders.schema()` (that needs the
        `schema.bases:read` PAT scope, which this token may not have) and it does
        NOT probe by writing. An earlier draft wrote a null into a live order every
        night to test for a field; besides bumping Last-Modified and firing any
        record-updated automation, a null write to `warehouse_fee_paid` would
        UNTICK a claim another run had just made, and that order would then be paid
        a second time. A read cannot do that.
        """
        missing = []
        for name in self._PAYOUT_FIELDS:
            try:
                self.orders.all(fields=[name], max_records=1)
            except Exception as e:
                text = str(e)
                if "UNKNOWN_FIELD_NAME" in text or "Unknown field name" in text:
                    missing.append(name)
                else:
                    raise RuntimeError(
                        f"could not check the Orders table for {name}: {e}") from e
        return missing

    @staticmethod
    def _as_date(value) -> str:
        """Normalise anything Airtable might hand back to 'YYYY-MM-DD', or ''.

        `paid_at` is written as an ISO UTC datetime, `created_at` may be a date,
        and `createdTime` is always an ISO datetime — but a field can be retyped
        in the UI at any moment, and a lexical compare on whatever comes out is
        how a cutoff silently starts matching everything or nothing.
        """
        if not isinstance(value, str):
            return ""
        v = value.strip()[:10]
        try:
            from datetime import date
            date.fromisoformat(v)
        except ValueError:
            return ""
        return v

    @classmethod
    def parse_fee_cutoff(cls, since_iso: str) -> str:
        """Validate WAREHOUSE_FEE_START_DATE, or raise.

        A lexical compare against an unvalidated string is a live hazard, not a
        theoretical one: '2026-9-5' (no zero padding) sorts ABOVE every real
        timestamp and silently pays nobody forever, while '09/05/2026' sorts
        BELOW every real timestamp and sweeps in the entire back catalogue on the
        first run. Both look like a perfectly reasonable date to a human.
        """
        v = cls._as_date(since_iso or "")
        if not v:
            raise ValueError(
                f"WAREHOUSE_FEE_START_DATE must be YYYY-MM-DD (zero padded), "
                f"got {since_iso!r}")
        return v

    def get_orders_awaiting_warehouse_fee(self, since_iso: str = "") -> list[dict]:
        """Paid orders Jason has NOT yet been paid for.

        The selection is a state, not a date range: 'paid to the customer, and
        `warehouse_fee_paid` not ticked'. That is what makes the nightly job
        exactly-once and self-healing — a night that fails to run, or a Railway
        restart mid-batch, leaves the orders unticked and the next night picks
        them up. A date window would silently drop them.

        `since_iso` is the backfill cutoff (WAREHOUSE_FEE_START_DATE): orders paid
        before the feature existed were settled some other way and must not be
        swept into the first run. Note the timestamps are UTC while the cutoff is
        a plain date, so orders paid late on the evening BEFORE go-live (Denver)
        are already the next day in UTC and will be included. That is a handful of
        boxes once, in Jason's favour; the alternative is dropping real orders.
        """
        clauses = ["{payment_status}='paid'", "NOT({warehouse_fee_paid})", self._NOT_LEGACY]
        # PAYOUT_TRIGGER=shipped (HANDOFF §39): only once the customer has been
        # sent tracking. Default "paid" keeps §32's behaviour exactly.
        from config import settings as _s
        if getattr(_s, "payout_trigger", "paid") == "shipped":
            clauses.append("{tracking_sent}")
        rows = self.orders.all(formula=f"AND({','.join(clauses)})")
        if not since_iso:
            return rows
        cutoff = self.parse_fee_cutoff(since_iso)
        keep = []
        for r in rows:
            f = r["fields"]
            stamp = (self._as_date(f.get("paid_at")) or self._as_date(f.get("created_at"))
                     or self._as_date(r.get("createdTime")))
            # No usable timestamp at all => treat as older than the cutoff.
            # Fail toward not paying.
            if stamp and stamp >= cutoff:
                keep.append(r)
        return keep

    CLAIM_PREFIX = "claim:"

    def claim_warehouse_fee(self, order_id: str, boxes: int, usd: float,
                            run_token: str = "") -> dict:
        """Tick `warehouse_fee_paid` BEFORE the transfer is broadcast.

        The order matters and it is the single most important line in this
        feature. Claim-then-send can underpay Jason if the send fails (visible,
        recoverable, and `release_warehouse_fee` undoes it). Send-then-claim can
        pay him TWICE if the write fails after a successful broadcast, and a Tron
        transfer cannot be pulled back. Always fail toward not paying.

        `run_token` is written into `warehouse_fee_tx` as `claim:<token>`. Airtable
        has no compare-and-swap, so two runs racing (a Railway rolling deploy keeps
        the old container alive alongside the new one, and both run the scheduler)
        can both claim the same order. Stamping WHOSE claim it is lets the caller
        re-read afterwards and pay only the orders still carrying its own token —
        last writer wins, consistently, for both runs. See `verify_claims`.
        """
        # NEVER write over a real transaction hash. A second run claiming an order
        # that has already been paid would erase the only evidence of the first
        # payment — the double payment would delete its own audit trail. A record
        # that already carries a hash is finished; refuse and let the caller drop it.
        current = ""
        try:
            current = str(self.get_order(order_id)["fields"].get("warehouse_fee_tx") or "")
        except Exception as e:
            raise RuntimeError(f"could not read {order_id} before claiming it: {e}") from e
        if current and not current.startswith((self.CLAIM_PREFIX, "pending")):
            raise AlreadyPaid(
                f"{order_id} already carries transaction {current} — not re-claiming it")
        import time as _t
        stamp = f"{self.CLAIM_PREFIX}{int(_t.time())}:{run_token}" if run_token else "pending"
        return self.orders.update(order_id, {
            "warehouse_fee_paid": True,
            "warehouse_boxes": int(boxes),
            "warehouse_fee_usd": round(float(usd), 2),
            "warehouse_fee_tx": stamp,
        })

    def confirm_warehouse_fee(self, order_id: str, tx_hash: str) -> dict:
        """Replace 'pending' with the real transaction hash once it is on-chain."""
        return self.orders.update(order_id, {"warehouse_fee_tx": (tx_hash or "")[:255]})

    def verify_claims(self, order_ids: list[str], run_token: str) -> dict:
        """Split `order_ids` into {mine, lost, unreadable} by claim token.

        Called after a short settle delay and BEFORE the transfer, so that when two
        runs race, each pays only what it still owns and no order is paid twice.
        An order whose token was overwritten belongs to the other run: dropping it
        here means this run does not pay for it, which is the safe direction.

        A read failure is reported SEPARATELY rather than folded into `lost`: both
        mean "do not pay this now", but only one of them means another run has it.
        An Airtable 429 — very possible, since this fires N reads straight after N
        writes against a 5 req/s limit — would otherwise look like a lost race and
        silently underpay with nobody told.
        """
        mine, lost, unreadable = [], [], []
        for oid in order_ids:
            try:
                tx = str(self.get_order(oid)["fields"].get("warehouse_fee_tx") or "")
            except Exception as e:
                print(f"[airtable] verify_claims {oid} failed: {e}")
                unreadable.append(oid)
                continue
            (mine if tx.endswith(f":{run_token}") else lost).append(oid)
        return {"mine": mine, "lost": lost, "unreadable": unreadable}

    CLAIM_STALE_SECONDS = 3600

    def get_stuck_warehouse_claims(self, stale_seconds: int | None = None) -> list[dict]:
        """Orders marked paid whose transfer was never recorded.

        These are the SILENT failures: a container killed between the claim and the
        broadcast leaves an order ticked, unpaid, and invisible to every query —
        `warehouse_fee_paid` is true so it never comes round again. Nothing else in
        the system reads this state back, so the nightly job sweeps for it and says
        so out loud. Without this the designed-recoverable failure is a permanent
        loss that surfaces only when Jason complains.
        """
        import time as _t
        cutoff = _t.time() - (self.CLAIM_STALE_SECONDS if stale_seconds is None
                              else stale_seconds)
        rows = self.orders.all(formula="AND({warehouse_fee_paid},"
                                       "OR({warehouse_fee_tx}='',"
                                       "{warehouse_fee_tx}='pending'))")
        claims = self.orders.all(
            formula=f"AND({{warehouse_fee_paid}},"
                    f"LEFT({{warehouse_fee_tx}},{len(self.CLAIM_PREFIX)})="
                    f"'{self.CLAIM_PREFIX}')")
        seen = {r["id"] for r in rows}
        for r in claims:
            if r["id"] in seen:
                continue
            # AGE MATTERS, and getting this wrong pays twice. A claim marker on a
            # record may belong to a run that is alive RIGHT NOW, sitting in
            # `result.wait()` with the transfer already broadcast. Reporting that as
            # abandoned tells an operator to untick it, and the next run pays it
            # again — in exactly the concurrent-deploy case the token exists for.
            # Only a claim older than an hour can safely be called dead.
            try:
                claimed_at = float(str(r["fields"].get("warehouse_fee_tx", ""))
                                   .removeprefix(self.CLAIM_PREFIX).split(":")[0])
            except (ValueError, IndexError):
                claimed_at = 0.0        # unstamped legacy claim — treat as old
            if claimed_at <= cutoff:
                rows.append(r)
        return rows

    def release_warehouse_fee(self, order_id: str) -> dict:
        """Undo a claim after a send that definitely did NOT go out, so the order
        returns to the queue for the next night. Never called for an uncertain
        broadcast — see UncertainBroadcast in core/tron_payout.py."""
        return self.orders.update(order_id, {
            "warehouse_fee_paid": False,
            "warehouse_fee_tx": "",
            "warehouse_fee_usd": None,
            "warehouse_boxes": None,
        })

    def attach_vial_photo(self, order_id: str, content: bytes, filename: str,
                          content_type: str = "image/jpeg") -> str:
        """Upload a vial photo to the order's `vial_photo` attachment field (permanent
        record) and return the Airtable-hosted URL — public long enough for Twilio to
        fetch it as WhatsApp media (send immediately; the URLs expire after ~2h)."""
        resp = self.orders.upload_attachment(order_id, "vial_photo", filename, content,
                                             content_type=content_type)
        atts = next(iter(resp.get("fields", {}).values()), [])
        return atts[-1]["url"] if atts else ""

    def mark_vial_photo_sent(self, order_id: str) -> dict:
        """Vial photo sent = final step right before physical dispatch → 'shipped'."""
        return self._advance_fulfillment(order_id, "shipped", {"vial_photo_sent": True})

    def get_recent_messages_for_phone(self, phone: str, limit: int = 30) -> list[dict]:
        """Chronological transcript rows for one prospect (for conversation rebuild
        after a redeploy). phone may include the whatsapp: prefix; rows store it bare."""
        bare = (phone or "").replace("whatsapp:", "")
        try:
            rows = self.messages.all(formula=f"{{phone}}='{bare}'")
        except Exception as e:
            print(f"[airtable] transcript fetch failed for {bare}: {e}")
            return []
        rows.sort(key=lambda r: r["fields"].get("sent_at", ""))
        return rows[-limit:]

    # The warehouse cannot print a label or take the §16 photo without a NAME, so
    # a nameless order is just as unshippable as an addressless one.
    REQUIRED_SHIP_FIELDS = ("ship_name", "address_line1", "city", "country")

    def get_paid_order_awaiting_address_for_phone(self, phone: str) -> dict | None:
        """A paid, unshipped order for this customer that is still missing any
        required shipping field — we were mid address-collection when state was
        lost (redeploy recovery).

        This used to test `address_line1=''` only, so an order that had a street
        but NO name could not be recovered: after a deploy the customer's reply
        with their name was treated as ordinary chat and the name was lost
        (HANDOFF §30k). Already-shipped orders are excluded — otherwise a customer
        whose old order is missing a field would have their next message swallowed
        by address collection.
        """
        lead = self.find_lead_by_phone(phone)
        if not lead:
            return None
        candidates = []
        for o in self.orders.all(formula="{payment_status}='paid'"):
            f = o["fields"]
            if lead["id"] not in (f.get("lead_id") or []):
                continue
            if f.get("tracking_sent") or f.get("tracking_number"):
                continue                      # already gone out; do not reopen it
            if any(not (f.get(k) or "").strip() for k in self.REQUIRED_SHIP_FIELDS):
                candidates.append(o)
        candidates.sort(key=self._newest_first, reverse=True)
        return candidates[0] if candidates else None

    def get_lead_phone_for_order(self, order_record: dict) -> str:
        """The customer's WhatsApp/phone (from the linked Lead) to send tracking to."""
        ids = order_record["fields"].get("lead_id", [])
        if not ids:
            return ""
        try:
            return (self.get_lead(ids[0])["fields"].get("phone") or "").strip()
        except Exception:
            return ""

    def mark_bulk_ordered(self, order_ids: list[str]) -> None:
        for oid in order_ids:
            try:
                self._advance_fulfillment(oid, "in_bulk_order", {"bulk_ordered": True})
            except Exception as e:
                print(f"[airtable] mark_bulk_ordered {oid} failed: {e}")

    def mark_manifested(self, order_ids: list[str]) -> None:
        for oid in order_ids:
            try:
                self.orders.update(oid, {"manifested": True})
            except Exception as e:
                print(f"[airtable] mark_manifested {oid} failed: {e}")

    def mark_stickers_sent(self, order_ids: list[str]) -> None:
        for oid in order_ids:
            try:
                self.orders.update(oid, {"stickers_sent": True})
            except Exception as e:
                print(f"[airtable] mark_stickers_sent {oid} failed: {e}")

    def get_items_for_order(self, order_record: dict) -> list[dict]:
        ids = order_record["fields"].get("Order Items", [])
        out = []
        for rid in ids:
            try:
                out.append(self.order_items.get(rid))
            except Exception:
                pass
        return out

    # ── Labs ───────────────────────────────────────────────────────────────

    def get_active_labs(self) -> list[dict]:
        return self.labs.all(formula="{active}=1")

    def get_lab(self, record_id: str) -> dict:
        return self.labs.get(record_id)

    # ── Campaigns ──────────────────────────────────────────────────────────

    def create_campaign(self, meta_campaign_id: str, account_id: str,
                        creative_variant: str) -> dict:
        return self.campaigns.create({
            "meta_campaign_id": meta_campaign_id,
            "account_id": account_id,
            "status": "Active",
            "creative_variant": creative_variant,
            "appeal_status": "Not needed",
        })

    def update_campaign(self, record_id: str, **fields) -> dict:
        return self.campaigns.update(record_id, fields)

    def get_disapproved_campaigns(self) -> list[dict]:
        return self.campaigns.all(formula="{status}='Disapproved'")

    def get_active_campaigns(self) -> list[dict]:
        return self.campaigns.all(formula="{status}='Active'")


airtable = AirtableClient()

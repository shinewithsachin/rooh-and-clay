"""
Invoice numbering and PDF rendering.

Numbers are sequential per Indian financial year (April to March, IST), e.g. RC/26-27/00001.
They are drawn from invoice_counters inside the order transaction: the counter row stays
locked until the order commits, so concurrent checkouts can never share or skip a number
(a rolled-back order also rolls back its number).
"""

from datetime import UTC, datetime, timedelta, timezone
from functools import cache
from pathlib import Path

from fpdf import FPDF
from fpdf.enums import XPos, YPos
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from .models import InvoiceCounter, Order

IST = timezone(timedelta(hours=5, minutes=30), "IST")
PREFIX = "RC"
FONTS = Path(__file__).parent / "fonts"
LOGO = Path(__file__).parent / "data" / "invoice-logo.png"

INK = (43, 33, 27)
SOFT = (107, 90, 78)
CLAY = (181, 83, 47)
LINE = (226, 213, 195)
CREAM = (246, 240, 231)

STATUS_WORDS = {
    "placed": "Order placed",
    "confirmed": "Confirmed",
    "shipped": "Shipped",
    "delivered": "Delivered",
    "cancelled": "Cancelled",
}


# ---------- numbering ----------

def financial_year(moment: datetime) -> str:
    local = moment.astimezone(IST)
    start = local.year if local.month >= 4 else local.year - 1
    return f"{start % 100:02d}-{(start + 1) % 100:02d}"


async def next_invoice_number(session: AsyncSession, moment: datetime) -> str:
    fy = financial_year(moment)
    stmt = (
        insert(InvoiceCounter)
        .values(fy=fy, last_number=1)
        .on_conflict_do_update(index_elements=[InvoiceCounter.fy], set_={"last_number": InvoiceCounter.last_number + 1})
        .returning(InvoiceCounter.last_number)
    )
    number = (await session.execute(stmt)).scalar_one()
    return f"{PREFIX}/{fy}/{number:05d}"


async def ensure_invoice(session: AsyncSession, order: Order) -> None:
    """Orders created by an older server version may lack a number; issue one on first use."""
    if order.invoice_number:
        return
    now = datetime.now(UTC)
    order.invoice_number = await next_invoice_number(session, now)
    order.invoice_date = now
    await session.commit()


def invoice_filename(order: Order) -> str:
    return f"Rooh-and-Clay-Invoice-{(order.invoice_number or order.public_id).replace('/', '-')}.pdf"


# ---------- formatting ----------

def format_inr(paise: int) -> str:
    """Indian digit grouping: 123456789 paise -> ₹12,34,567.89 (paise shown only when non-zero)."""
    rupees, p = divmod(abs(paise), 100)
    digits = str(rupees)
    if len(digits) > 3:
        head, tail = digits[:-3], digits[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        digits = ",".join(groups) + "," + tail
    sign = "-" if paise < 0 else ""
    return f"{sign}₹{digits}" + (f".{p:02d}" if p else "")


_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten", "Eleven", "Twelve",
         "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _two(n: int) -> str:
    return _ONES[n] if n < 20 else _TENS[n // 10] + (f"-{_ONES[n % 10]}" if n % 10 else "")


def _three(n: int) -> str:
    hundreds, rest = divmod(n, 100)
    parts = [f"{_ONES[hundreds]} Hundred"] if hundreds else []
    if rest:
        parts.append(_two(rest))
    return " ".join(parts)


def number_in_words(n: int) -> str:
    """Indian numbering system: 12,34,567 -> Twelve Lakh Thirty-Four Thousand Five Hundred Sixty-Seven."""
    if n == 0:
        return "Zero"
    crore, n = divmod(n, 10_000_000)
    lakh, n = divmod(n, 100_000)
    thousand, n = divmod(n, 1000)
    parts = []
    if crore:
        parts.append(f"{number_in_words(crore)} Crore")
    if lakh:
        parts.append(f"{_two(lakh)} Lakh")
    if thousand:
        parts.append(f"{_two(thousand)} Thousand")
    if n:
        parts.append(_three(n))
    return " ".join(parts)


def amount_in_words(paise: int) -> str:
    rupees, p = divmod(paise, 100)
    words = f"Rupees {number_in_words(rupees)}"
    if p:
        words += f" and {number_in_words(p)} Paise"
    return words + " Only"


def format_date(moment: datetime | None) -> str:
    if moment is None:
        return ""
    local = moment.astimezone(IST)
    return f"{local.day} {local:%b %Y}"


# ---------- PDF ----------

@cache
def _font_files() -> dict[str, Path]:
    files = {
        ("Manrope", ""): FONTS / "Manrope-Regular.ttf",
        ("Manrope", "B"): FONTS / "Manrope-Bold.ttf",
        ("Fraunces", ""): FONTS / "Fraunces-SemiBold.ttf",
        ("Devanagari", ""): FONTS / "NotoSansDevanagari-Regular.ttf",
        ("Devanagari", "B"): FONTS / "NotoSansDevanagari-Bold.ttf",
        ("Symbols", ""): FONTS / "NotoSansSymbols2-Regular.ttf",
    }
    missing = [str(p) for p in files.values() if not p.exists()]
    if missing:
        raise RuntimeError(f"Invoice fonts missing: {missing}")
    return files


class InvoicePDF(FPDF):
    def __init__(self, footer_text: str) -> None:
        super().__init__(format="A4", unit="mm")
        self.footer_text = footer_text
        for (family, style), path in _font_files().items():
            self.add_font(family, style, str(path))
        # Hindi names/labels and symbols like ♥ fall back to fonts that contain them.
        self.set_fallback_fonts(["Devanagari", "Symbols"], exact_match=False)
        self.set_text_shaping(True)
        self.set_auto_page_break(True, margin=22)
        self.set_margins(16, 16, 16)
        self.set_title("Invoice")
        self.set_author("Rooh & Clay")
        self.set_creator("Rooh & Clay")

    def footer(self) -> None:
        self.set_y(-16)
        self.set_draw_color(*LINE)
        self.line(16, self.get_y() - 2, 194, self.get_y() - 2)
        self.set_font("Manrope", "", 7.5)
        self.set_text_color(*SOFT)
        self.cell(0, 4, self.footer_text, align="L")
        self.cell(0, 4, f"Page {self.page_no()} of {{nb}}", align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)


def _text(pdf: FPDF, size: float, style: str = "", color=INK, family: str = "Manrope") -> None:
    pdf.set_font(family, style, size)
    pdf.set_text_color(*color)


def _payment_label(order: Order) -> str:
    if order.payment_method == "upi":
        return "UPI (paid)" if order.paid_at else "UPI (awaiting payment)"
    return "Cash on delivery"


def render_invoice(order: Order, seller: dict, customer_email: str) -> bytes:
    pdf = InvoicePDF("This is a computer-generated invoice and does not need a signature.")
    pdf.alias_nb_pages()
    pdf.add_page()
    left, right, width = 16, 194, 178

    # Header: logo + business on the left, title and numbers on the right.
    top = pdf.get_y()
    if LOGO.exists():
        pdf.image(str(LOGO), x=left, y=top, h=12)
    pdf.set_xy(left, top + 15)
    _text(pdf, 9.5, "B")
    pdf.multi_cell(95, 5, seller.get("businessName") or "Rooh & Clay", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    _text(pdf, 8.5, color=SOFT)
    business_lines = [
        seller.get("legalName", ""),
        seller.get("addressLine1", ""),
        seller.get("addressLine2", ""),
        ", ".join(x for x in [seller.get("city", ""), seller.get("state", "")] if x) + (f" {seller['pincode']}" if seller.get("pincode") else ""),
        " · ".join(x for x in [seller.get("phone", ""), seller.get("email", "")] if x),
        seller.get("website", ""),
    ]
    for line in (line.strip() for line in business_lines):
        if line:
            pdf.multi_cell(95, 4.4, line, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    left_bottom = pdf.get_y()

    pdf.set_xy(120, top)
    _text(pdf, 22, family="Fraunces", color=CLAY)
    pdf.cell(74, 10, "Invoice", align="R", new_x=XPos.LEFT, new_y=YPos.NEXT)
    meta = [
        ("Invoice no.", order.invoice_number or "-"),
        ("Invoice date", format_date(order.invoice_date or order.created_at)),
        ("Order no.", order.public_id),
        ("Order date", format_date(order.created_at)),
        ("Payment", _payment_label(order)),
    ]
    pdf.ln(2)
    for label, value in meta:
        pdf.set_x(120)
        _text(pdf, 8.5, color=SOFT)
        pdf.cell(30, 5, label)
        _text(pdf, 8.5, "B")
        pdf.cell(44, 5, value, align="R", new_x=XPos.LEFT, new_y=YPos.NEXT)
    pdf.set_y(max(left_bottom, pdf.get_y()) + 6)

    # Status stamp for cancelled orders.
    if order.status == "cancelled":
        with pdf.local_context(fill_opacity=1):
            _text(pdf, 10, "B", color=(179, 38, 30))
            pdf.set_draw_color(179, 38, 30)
            pdf.cell(width, 9, "CANCELLED · this order was cancelled and nothing is payable", border=1, align="C",
                     new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        pdf.ln(4)

    # Bill to / ship to + amount to collect.
    pdf.set_draw_color(*LINE)
    pdf.line(left, pdf.get_y(), right, pdf.get_y())
    pdf.ln(4)
    block_top = pdf.get_y()
    _text(pdf, 7.5, "B", color=CLAY)
    pdf.cell(100, 5, "BILL TO / SHIP TO", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    _text(pdf, 10, "B")
    pdf.multi_cell(100, 5.2, order.ship_name, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    _text(pdf, 9)
    address = [
        order.ship_line1,
        order.ship_line2,
        f"{order.ship_city}, {order.ship_state} {order.ship_pincode}",
        f"Phone: {order.ship_phone}",
        customer_email,
    ]
    for line in (line.strip() for line in address):
        if line:
            pdf.multi_cell(100, 4.8, line, new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    after_address = pdf.get_y()

    collect = order.total_paise if order.status != "cancelled" else 0
    pdf.set_xy(124, block_top)
    pdf.set_fill_color(*CREAM)
    pdf.rect(124, block_top, 70, 24, style="F")
    pdf.set_xy(128, block_top + 3)
    _text(pdf, 7.5, "B", color=CLAY)
    amount_label = (
        "AMOUNT PAID" if order.paid_at
        else "AMOUNT TO COLLECT ON DELIVERY" if order.payment_method == "cod"
        else "AMOUNT DUE BY UPI"
    )
    pdf.cell(62, 5, amount_label, new_x=XPos.LEFT, new_y=YPos.NEXT)
    _text(pdf, 18, "B")
    pdf.cell(62, 9, format_inr(collect), new_x=XPos.LEFT, new_y=YPos.NEXT)
    _text(pdf, 7.5, color=SOFT)
    pdf.cell(62, 4, f"Place of supply: {order.ship_state}")
    pdf.set_y(max(after_address, block_top + 26) + 6)

    # Items.
    rows = []
    for i, item in enumerate(order.items, start=1):
        details = ""
        c = item.customization or {}
        if c:
            bits = [c.get("size"), c.get("scent"), c.get("waxColour")]
            details = " · ".join(b for b in bits if b)
            if c.get("label"):
                details += f' · Label: "{c["label"]}"'
            if c.get("giftWrap"):
                details += " · Gift wrapped"
        rows.append((str(i), item.name, details, str(item.quantity), format_inr(item.unit_price_paise),
                     format_inr(item.unit_price_paise * item.quantity)))

    col = {"no": 9, "item": 101, "qty": 14, "rate": 26, "amount": 28}
    pdf.set_fill_color(*CREAM)
    _text(pdf, 8, "B", color=SOFT)
    pdf.cell(col["no"], 8, "#", fill=True, align="C")
    pdf.cell(col["item"], 8, "Item", fill=True)
    pdf.cell(col["qty"], 8, "Qty", fill=True, align="C")
    pdf.cell(col["rate"], 8, "Unit price", fill=True, align="R")
    pdf.cell(col["amount"], 8, "Amount", fill=True, align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    for no, name, details, qty, rate, amount in rows:
        row_top = pdf.get_y()
        if row_top > 250:  # keep each row (and the totals below) off the page break
            pdf.add_page()
            row_top = pdf.get_y()
        pdf.set_xy(left + col["no"], row_top + 2)
        _text(pdf, 9.5, "B")
        pdf.multi_cell(col["item"] - 2, 5, name, new_x=XPos.LEFT, new_y=YPos.NEXT)
        if details:
            _text(pdf, 8, color=SOFT)
            pdf.multi_cell(col["item"] - 2, 4.3, details, new_x=XPos.LEFT, new_y=YPos.NEXT)
        row_bottom = pdf.get_y() + 2
        _text(pdf, 9.5)
        pdf.set_xy(left, row_top + 2)
        pdf.cell(col["no"], 5, no, align="C")
        pdf.set_xy(left + col["no"] + col["item"], row_top + 2)
        pdf.cell(col["qty"], 5, qty, align="C")
        pdf.cell(col["rate"], 5, rate, align="R")
        _text(pdf, 9.5, "B")
        pdf.cell(col["amount"], 5, amount, align="R")
        pdf.set_draw_color(*LINE)
        pdf.line(left, row_bottom, right, row_bottom)
        pdf.set_y(row_bottom)

    # Totals.
    pdf.ln(3)
    totals = [("Subtotal", format_inr(order.subtotal_paise))]
    if order.discount_paise:
        totals.append((f"Discount ({order.coupon_code})" if order.coupon_code else "Discount", format_inr(-order.discount_paise)))
    totals.append(("Shipping", "Free" if order.shipping_paise == 0 else format_inr(order.shipping_paise)))
    for label, value in totals:
        pdf.set_x(124)
        _text(pdf, 9, color=SOFT)
        pdf.cell(40, 6, label)
        _text(pdf, 9)
        pdf.cell(30, 6, value, align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.set_draw_color(*INK)
    pdf.line(124, pdf.get_y() + 1, right, pdf.get_y() + 1)
    pdf.ln(2.5)
    pdf.set_x(124)
    _text(pdf, 11, "B")
    pdf.cell(40, 8, "Total")
    pdf.cell(30, 8, format_inr(order.total_paise), align="R", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    pdf.ln(1)
    _text(pdf, 8.5, color=SOFT)
    pdf.multi_cell(width, 4.6, f"Amount in words: {amount_in_words(order.total_paise)}", align="R",
                   new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    # Notes from the customer (gift messages, delivery instructions) travel with the parcel.
    if order.notes:
        pdf.ln(5)
        _text(pdf, 7.5, "B", color=CLAY)
        pdf.cell(0, 5, "NOTE FROM THE CUSTOMER", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        _text(pdf, 9)
        pdf.multi_cell(width, 4.8, order.notes, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    note = (seller.get("invoiceNote") or "").strip()
    if note:
        pdf.ln(6)
        pdf.set_draw_color(*LINE)
        pdf.line(left, pdf.get_y(), right, pdf.get_y())
        pdf.ln(3)
        _text(pdf, 8.5, color=SOFT)
        pdf.multi_cell(width, 4.6, note, new_x=XPos.LMARGIN, new_y=YPos.NEXT)

    return bytes(pdf.output())

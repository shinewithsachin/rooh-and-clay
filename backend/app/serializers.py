"""Response shapes (camelCase JSON) for the storefront."""

from datetime import datetime

from .models import Order, Product

# Most of one product a customer can buy in a single order (also enforced at checkout).
MAX_PER_ORDER = 10


def epoch_ms(moment: datetime | None) -> int | None:
    return int(moment.timestamp() * 1000) if moment else None


def max_quantity(p: Product) -> int:
    """How many the customer may add: limited by stock and the per-order cap. Never reveals large stock."""
    return min(p.stock, MAX_PER_ORDER) if p.is_active else 0


def discount_percent(price_paise: int, mrp_paise: int | None) -> int:
    """Whole-number "% off" against the MRP (rounded down, so it never overstates the saving)."""
    if not mrp_paise or mrp_paise <= price_paise:
        return 0
    return (mrp_paise - price_paise) * 100 // mrp_paise


def product_out(p: Product, *, admin: bool = False, rating: dict | None = None) -> dict:
    data = {
        "id": p.id,
        "slug": p.slug,
        "name": p.name,
        "short": p.short,
        "description": p.description,
        "pricePaise": p.price_paise,
        "compareAtPaise": p.compare_at_paise,
        "discountPercent": discount_percent(p.price_paise, p.compare_at_paise),
        "inStock": p.stock > 0,
        "lowStock": 0 < p.stock <= 5,
        "maxQuantity": max_quantity(p),
        "material": p.material,
        "dimensions": p.dimensions,
        "care": p.care,
        "art": p.art,
        "palette": p.palette,
        "imageUrl": p.images[0] if p.images else None,
        "images": p.images,
        "badge": p.badge,
        "customizable": p.customizable,
        "featured": p.featured,
        "category": {"slug": p.category.slug, "name": p.category.name},
        # Average and count of published reviews, or None before the first review.
        "rating": rating,
    }
    if admin:
        data["stock"] = p.stock
        data["isActive"] = p.is_active
    return data


def order_out(o: Order) -> dict:
    return {
        "id": o.public_id,
        "status": o.status,
        "subtotalPaise": o.subtotal_paise,
        "shippingPaise": o.shipping_paise,
        "totalPaise": o.total_paise,
        "discountPaise": o.discount_paise,
        "couponCode": o.coupon_code,
        "paymentMethod": o.payment_method,
        "payment": {
            # cod: paid in cash on delivery. upi: "pending" until the shop confirms the money arrived.
            "status": "paid" if o.paid_at else ("cod" if o.payment_method == "cod" else "pending"),
            "paidAt": epoch_ms(o.paid_at),
            "reference": o.payment_ref,
        },
        "notes": o.notes,
        "shipping": {
            "name": o.ship_name,
            "phone": o.ship_phone,
            "line1": o.ship_line1,
            "line2": o.ship_line2,
            "city": o.ship_city,
            "state": o.ship_state,
            "pincode": o.ship_pincode,
        },
        "items": [
            {
                "productId": i.product_id,
                "name": i.name,
                "unitPricePaise": i.unit_price_paise,
                "quantity": i.quantity,
                "customization": i.customization,
            }
            for i in o.items
        ],
        "invoice": {"number": o.invoice_number, "date": epoch_ms(o.invoice_date)} if o.invoice_number else None,
        "events": [{"status": e.status, "at": epoch_ms(e.created_at), "by": e.actor} for e in o.events],
        "shipments": [
            {
                "courier": s.courier,
                "trackingNumber": s.tracking_number,
                "trackingUrl": s.tracking_url,
                "shippedAt": epoch_ms(s.shipped_at),
                "deliveredAt": epoch_ms(s.delivered_at),
            }
            for s in o.shipments
        ],
        "createdAt": epoch_ms(o.created_at),
        "updatedAt": epoch_ms(o.updated_at),
    }

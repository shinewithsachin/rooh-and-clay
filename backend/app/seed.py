"""Idempotent seed: three collections, 18 products and the first admin account. Run: python -m app.seed"""

import asyncio
import secrets

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert

from .config import settings
from .db import SessionLocal, engine
from .models import Category, Product, User
from .security import hash_password

CATEGORIES = [
    {
        "slug": "shila", "name": "Shila", "subtitle": "The Stone Atelier", "tagline": "Terrazzo calm, cast by hand",
        "description": "Trays, vessels and objects cast in Jesmonite, an eco-friendly mineral resin. Every piece is "
        "poured, demoulded and sanded by hand, so the speckle in yours is one of a kind.",
        "sort": 1,
    },
    {
        "slug": "lau", "name": "Lau", "subtitle": "The Candle Studio", "tagline": "Your flame, your fragrance",
        "description": "Hand-poured soy wax candles with cotton wicks. Choose the size, scent, wax colour and a "
        "personal label, and we pour it just for you.",
        "sort": 2,
    },
    {
        "slug": "mrittika", "name": "Mrittika", "subtitle": "The Earthen Kitchen",
        "tagline": "Slow food deserves honest clay",
        "description": "Traditional mitti cookware and tableware, wheel-thrown by potter families and fired in wood "
        "kilns. Naturally alkaline, unglazed and made to last for years.",
        "sort": 3,
    },
]


def P(category, slug, name, rupees, stock, **extra):  # noqa: N802
    return {"category": category, "slug": slug, "name": name, "price_paise": rupees * 100, "stock": stock, **extra}


PRODUCTS = [
    # Shila: Jesmonite
    P("shila", "chandrama-terrazzo-tray", "Chandrama Terrazzo Tray", 1450, 24,
      short="A moon-round catch-all tray flecked with terracotta chips",
      description="Hold rings, keys or your evening chai on this softly bevelled tray. Cast in Jesmonite with "
      "hand-cut terrazzo chips and sealed for everyday use.",
      material="Jesmonite AC100, mineral pigments", dimensions="22 cm diameter · 2 cm high",
      care="Wipe with a damp cloth. Not dishwasher safe.", art="tray",
      palette=["#efe6da", "#c46a45", "#5a6b55"], badge="Bestseller", featured=True),
    P("shila", "lahar-coaster-set", "Lahar Ripple Coasters · Set of 4", 1190, 40,
      short="Four rippled coasters in sand, sage, blush and stone",
      description="Inspired by wind on the Thar dunes. Each coaster carries a gentle ripple relief and a cork base "
      "that protects your table.",
      material="Jesmonite, cork backing", dimensions="10 cm each", care="Wipe clean. Avoid harsh cleaners.",
      art="coaster", palette=["#e7d8c4", "#a7b49a", "#e8b9ad"], featured=True),
    P("shila", "reti-incense-dish", "Reti Incense Dish", 690, 35,
      short="A low sandstone dish that catches every fleck of ash",
      description="Sized for dhoop sticks and cones alike, with a hidden holder in the centre. A small daily ritual "
      "made beautiful.",
      material="Jesmonite, sand aggregate", dimensions="12 cm diameter", care="Tip out ash, wipe with a dry cloth.",
      art="bowl", palette=["#d8c2a4", "#9c7a5b", "#4a3b30"]),
    P("shila", "mehrab-bookends", "Mehrab Arch Bookends · Pair", 2250, 12,
      short="Weighty arched bookends inspired by Mughal doorways",
      description="A pair of solid arches heavy enough to hold your favourite shelf in place. Finished in a "
      "speckled stone that feels cool to the touch.",
      material="Jesmonite, marble dust", dimensions="15 × 10 × 5 cm each", care="Dust regularly.",
      art="bookend", palette=["#ece4d8", "#b9a48a", "#2f2a26"], badge="New"),
    P("shila", "kali-bud-vase", "Kali Speckled Bud Vase", 1350, 18,
      short="A slim bud vase for one stem of rajnigandha",
      description="Waterproof-sealed inside and finished with a matte speckle outside. Looks just as good empty on "
      "a bookshelf.",
      material="Jesmonite, sealed interior", dimensions="18 cm high", care="Rinse inside; do not soak.",
      art="vase", palette=["#f1ebe2", "#d08a6a", "#3d3a37"], featured=True),
    P("shila", "kankar-trinket-bowl", "Kankar Pebble Trinket Bowl", 790, 4,
      short="A pebble-shaped bowl for jhumkas and odds and ends",
      description="Organic in shape and soft in hand. Every bowl is slightly different, like river pebbles.",
      material="Jesmonite", dimensions="11 × 9 cm", care="Wipe clean.",
      art="bowl", palette=["#e8dfd2", "#8e9b86", "#3b4a3f"]),
    # Lau: candles
    P("lau", "signature-lau-jar", "Signature Lau Jar · Make it Yours", 899, 200,
      short="Pick the size, scent, wax colour and label. We pour it for you.",
      description="Our most-loved candle, made to order. Clean-burning soy wax, a lead-free cotton wick and a "
      "reusable ribbed glass jar, finished with a hand-lettered label of your choice.",
      material="Soy wax, cotton wick, ribbed glass", dimensions="From 120 g",
      care="Trim the wick to 5 mm before every burn.",
      art="jar", palette=["#f3ead8", "#c46a45", "#2f2a26"], badge="Customise", customizable=True, featured=True),
    P("lau", "naam-monogram-candle", "Naam Monogram Gift Candle", 1099, 120,
      short="A gift candle with a name or initials on a kraft label",
      description="Made for weddings, housewarmings and Diwali hampers. Personalise the scent, colour and label, "
      "and add gift wrap.",
      material="Soy wax, cotton wick, frosted glass", dimensions="From 120 g",
      care="Burn for 2 to 3 hours at a time.",
      art="jar", palette=["#e8b9ad", "#a9744f", "#3b2a20"], badge="Gifting", customizable=True, featured=True),
    P("lau", "stambh-pillar-candle", "Stambh Pillar Candle", 749, 30,
      short="A tall, unscented pillar that burns slowly and evenly",
      description="Hand-poured in layers for a slow, even burn. Place it on a Shila tray for an instant centrepiece.",
      material="Soy-palm blend, cotton wick", dimensions="7.5 × 15 cm · 60 hr burn",
      care="Use on a heat-safe surface.", art="pillar", palette=["#f3ead8", "#e2a93b", "#5a4632"]),
    P("lau", "bulbula-cube-candle", "Bulbula Bubble Cube", 599, 45,
      short="The sculptural bubble candle everyone asks about",
      description="Part candle, part sculpture. Lightly scented with Masala Chai, so it is lovely even unlit.",
      material="Soy wax", dimensions="6 cm cube", care="Burn on a plate; keep away from drafts.",
      art="cube", palette=["#a7b49a", "#7d8c70", "#3b4a3f"], badge="Trending"),
    P("lau", "deepmala-diya-candles", "Deepmala Diya Candles · Set of 4", 549, 60,
      short="Terracotta diyas filled with fragrant soy wax",
      description="Clay diyas from our Mrittika potters, filled with mogra-scented soy wax. Refill them with wax or "
      "oil once the candle burns down.",
      material="Terracotta, soy wax", dimensions="7 cm diameter each", care="Wipe the diya and reuse it.",
      art="diya", palette=["#c46a45", "#f3ead8", "#7a3b22"], featured=True),
    P("lau", "jodi-ribbed-tapers", "Jodi Ribbed Tapers · Pair", 449, 3,
      short="A pair of ribbed dinner candles in muted tones",
      description="Slow-burning ribbed tapers for long dinners. They fit standard candle holders.",
      material="Soy-palm blend", dimensions="2.2 × 25 cm", care="Keep upright; trim the wick.",
      art="taper", palette=["#e8b9ad", "#a7b49a", "#3d3a37"]),
    # Mrittika: mitti cookware
    P("mrittika", "rasoi-handi", "Rasoi Clay Handi · 1.5 L", 1299, 20,
      short="A wheel-thrown handi for slow-cooked dal and biryani",
      description="Clay breathes as it cooks, keeping food moist and adding an earthy depth. Seasoned before it "
      "ships and ready for gas or chulha.",
      material="Natural red clay, unglazed", dimensions="1.5 litre",
      care="Soak in water before first use. Wash with ash or a mild soap-free scrub.",
      art="handi", palette=["#b3593a", "#7a3b22", "#2f1d14"], badge="Bestseller", featured=True),
    P("mrittika", "sheetal-matka", "Sheetal Matka with Tap · 5 L", 999, 15,
      short="Naturally chilled water, the way nani kept it",
      description="Evaporative cooling keeps water fresh and cool without electricity. Includes a brass-finish tap "
      "and a clay lid.",
      material="Red clay, brass-finish tap", dimensions="5 litre", care="Scrub inside weekly; refill daily.",
      art="matka", palette=["#c46a45", "#8a4a2f", "#3b2418"], featured=True),
    P("mrittika", "chai-kulhad-set", "Chai Kulhad · Set of 6", 449, 80,
      short="Proper kulhads for proper cutting chai",
      description="Thin-walled and lightly fired, just like at the station, but sturdy enough for daily use at home.",
      material="Terracotta", dimensions="120 ml each", care="Rinse with warm water.",
      art="kulhad", palette=["#c97a55", "#93533a", "#3b2418"]),
    P("mrittika", "mitti-tawa", "Mitti Roti Tawa", 699, 25,
      short="A clay tawa for soft, smoky phulkas",
      description="Heats gently and evenly, so rotis puff without scorching. A traditional kitchen staple, made again.",
      material="Red clay", dimensions="25 cm diameter", care="Heat slowly; avoid sudden cold water.",
      art="tawa", palette=["#a85738", "#6e3420", "#2a1810"]),
    P("mrittika", "dahi-handi", "Jamao Dahi Handi", 549, 2,
      short="Sets the thickest, creamiest homemade curd",
      description="Porous clay draws out extra whey overnight, leaving thick, sweet dahi. Comes with a fitted lid.",
      material="Red clay", dimensions="750 ml", care="Wash with hot water; dry in the sun.",
      art="handi", palette=["#d08a6a", "#9c5a3c", "#3b2418"]),
    P("mrittika", "parosa-serving-platter", "Parosa Serving Platter", 849, 16,
      short="A wide, low platter for thalis and festive spreads",
      description="Burnished by hand with a river stone for a soft sheen. Serve pakoras, fruit or a full thali in "
      "earthy style.",
      material="Burnished red clay", dimensions="30 cm diameter", care="Hand wash; dry fully before storing.",
      art="platter", palette=["#b86a4a", "#7a3b22", "#efe6da"], badge="New"),
]


async def seed(session_factory=SessionLocal, *, admin_email: str | None = None, admin_password: str | None = None) -> None:
    admin_email = (admin_email or settings.admin_email).lower()
    async with session_factory() as session:
        stmt = insert(Category).values(CATEGORIES)
        await session.execute(
            stmt.on_conflict_do_update(
                index_elements=[Category.slug],
                set_={c: stmt.excluded[c] for c in ("name", "subtitle", "tagline", "description", "sort")},
            )
        )
        ids = dict((await session.execute(select(Category.slug, Category.id))).all())
        defaults = {"badge": None, "customizable": False, "featured": False}
        rows = [
            {**defaults, **{k: v for k, v in p.items() if k != "category"}, "category_id": ids[p["category"]]}
            for p in PRODUCTS
        ]
        await session.execute(insert(Product).values(rows).on_conflict_do_nothing(index_elements=[Product.slug]))

        existing = (
            await session.execute(select(User.id).where(func.lower(User.email) == admin_email))
        ).scalar_one_or_none()
        generated = None
        if existing is None:
            password = admin_password or settings.admin_password
            if not password:
                password = generated = secrets.token_urlsafe(10) + "7k"
            session.add(
                User(email=admin_email, name=settings.admin_name, password_hash=await hash_password(password), role="admin")
            )
        await session.commit()

    print(f"Seeded {len(CATEGORIES)} collections and {len(PRODUCTS)} products.")
    if existing is None:
        print(f"Admin account created: {admin_email}")
        if generated:
            print(f"Generated admin password (save it now): {generated}")
    else:
        print(f"Admin account already exists: {admin_email}")


async def _main() -> None:
    await seed()
    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(_main())

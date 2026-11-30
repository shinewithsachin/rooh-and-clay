"""Search engines and link previews: robots.txt, sitemap.xml and absolute URLs in the page head."""

from html import escape

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .config import settings
from .models import Category, Product

PAGES = ["/", "/shop", "/about", "/privacy-policy", "/refund-policy"]


def robots_txt() -> str:
    return (
        "User-agent: *\n"
        "Disallow: /api/\nDisallow: /admin\nDisallow: /account\nDisallow: /checkout\nDisallow: /bag\n"
        "Disallow: /review/\nDisallow: /reset-password\n"
        f"\nSitemap: {settings.site}/sitemap.xml\n"
    )


async def sitemap_xml(session: AsyncSession) -> str:
    collections = (await session.execute(select(Category.slug).order_by(Category.sort))).scalars().all()
    products = (
        await session.execute(select(Product.slug, Product.updated_at).where(Product.is_active.is_(True)).order_by(Product.id))
    ).all()
    urls = [f"<url><loc>{escape(settings.site + path)}</loc></url>" for path in PAGES]
    urls += [f"<url><loc>{escape(f'{settings.site}/collections/{slug}')}</loc></url>" for slug in collections]
    urls += [
        f"<url><loc>{escape(f'{settings.site}/product/{slug}')}</loc><lastmod>{updated.date().isoformat()}</lastmod></url>"
        for slug, updated in products
    ]
    return '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(urls) + "\n</urlset>\n"


def with_site_url(index_html: str) -> str:
    """WhatsApp and Facebook previews ignore relative image paths, so make them absolute."""
    return index_html.replace('content="/brand/', f'content="{escape(settings.site)}/brand/')

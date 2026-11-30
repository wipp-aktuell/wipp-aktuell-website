#!/usr/bin/env python3
"""Build an independent static German local-news site; stdlib only."""
import json, re, html, shutil, pathlib, datetime, unicodedata
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo
ROOT=pathlib.Path(__file__).resolve().parent
DIST=ROOT/'dist'
ARTICLES=ROOT/'content'/'articles'
ADS = ROOT / 'content' / 'ads'
COMPANIES = ROOT / 'content' / 'companies'
MAIN_CATEGORIES = [
    'Stadtleben',
    'Blaulicht',
    'Verkehr',
    'Politik',
    'Wirtschaft',
    'Veranstaltungen',
    'Sport',
    'Stadtgeschichte'
]

MORE_CATEGORY_GROUPS = [
    ('Wipperfürth & Region', [
        'Wetter',
        'Natur & Umwelt',
        'Bildung & Schule',
        'Vereine & Ehrenamt',
        'Kultur',
        'Bergisches Land'
    ]),
    ('Leben & Ratgeber', [
        'Panorama',
        'Wissenschaft & Forschung',
        'Digitales & Technik',
        'Gesundheit',
        'Verbraucher & Finanzen',
        'Familie & Alltag',
        'Haus & Garten',
        'Freizeit & Reisen',
        'Essen & Trinken'
    ])
]
CATEGORIES = MAIN_CATEGORIES + [
    category
    for group_name, group_categories in MORE_CATEGORY_GROUPS
    for category in group_categories
]
SIDEBAR_AD_HTML = {
    'Sidebar-1': '',
    'Sidebar-2': '',
    'Sidebar-3': '',
}
BOTTOM_AD_HTML = {'content': ''}

def publication_date_iso(value):
    """Preserve date-only values; add Berlin timezone to local datetimes."""
    raw = str(value or '').strip()
    if not raw:
        return ''
    if re.fullmatch(r'\d{4}-\d{2}-\d{2}', raw):
        try:
            datetime.date.fromisoformat(raw)
        except ValueError:
            return ''
        return raw
    try:
        dt = datetime.datetime.fromisoformat(raw.replace('Z', '+00:00'))
    except ValueError:
        return ''
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=ZoneInfo('Europe/Berlin'))
    return dt.isoformat(timespec='minutes' if dt.second == 0 and dt.microsecond == 0 else 'seconds')
BREAKING_ARTICLES = []
INFO_ITEMS = []
def breaking_news_bar():
    if not BREAKING_ARTICLES:
        return ''

    items = []

    for article in BREAKING_ARTICLES:
        url = '/artikel/' + article['slug'] + '/'
        title = esc(article.get('title', ''))

        items.append(
            '<a class="breaking-news-link" href="'
            + esc(url) + '">'
            + title
            + '</a>'
        )

    ticker = (
        '<span class="breaking-news-separator" '
        'aria-hidden="true">·</span>'
    ).join(items)

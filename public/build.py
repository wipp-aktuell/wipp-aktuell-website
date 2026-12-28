#!/usr/bin/env python3
"""Build an independent static German local-news site; stdlib only."""
import json, re, html, shutil, pathlib, datetime, unicodedata
from urllib.parse import quote, urlsplit
from contextlib import nullcontext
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
        'Kirche & Religion',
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

        if article.get('is_advertisement') is True:
            title = 'Anzeige: ' + title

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

    first_url = (
        '/artikel/' + BREAKING_ARTICLES[0]['slug'] + '/'
    )

    return (
        '<div class="breaking-news" '
        'role="region" aria-label="Aktuelle Eilmeldungen">'
        '<div class="wrap breaking-news-inner">'
        '<a class="breaking-news-label" href="'
        + esc(first_url) + '">EILMELDUNG</a>'
        '<div class="breaking-news-window">'
        '<div class="breaking-news-track">'
        + ticker
        + '</div></div></div></div>'
    )



def format_ticker_text(text):
    # HTML-Zeichen sicher behandeln
    text = html.escape(str(text or '').strip())

    # Fett, kursiv und durchgestrichen
    text = re.sub(
        r'\*\*([^*\n]+)\*\*',
        r'<strong>\1</strong>',
        text
    )
    text = re.sub(
        r'(?<!\*)\*([^*\n]+)\*(?!\*)',
        r'<em>\1</em>',
        text
    )
    text = re.sub(
        r'~~([^~\n]+)~~',
        r'<del>\1</del>',
        text
    )

    # Laufleiste auf eine Zeile begrenzen
    text = re.sub(r'\s*\n+\s*', ' ', text)

    return text
def info_ticker_bar():
    if not INFO_ITEMS:
        return ''

    items = []

    for info in INFO_ITEMS:
        message = format_ticker_text(info.get('text'))
        target = str(info.get('url') or '').strip()

        # Nur interne Links oder gueltige Webadressen
        if target.startswith('/') and not target.startswith('//'):
            valid_url = (
                target if not any(
                    c.isspace() or c == '\\'
                    for c in target
                ) else ''
            )
        else:
            valid_url = safe_ad_url(target)

        if valid_url:
            items.append(
                '<a class="breaking-news-link" href="'
                + esc(valid_url)
                + '">'
                + message
                + '</a>'
            )
        else:
            items.append(
                '<span class="breaking-news-link">'
                + message
                + '</span>'
            )

    ticker = (
        '<span class="breaking-news-separator" '
        'aria-hidden="true">·</span>'
    ).join(items)

    return (
        '<div class="breaking-news info-news" '
        'role="region" aria-label="Aktuelle Hinweise">'
        '<div class="wrap breaking-news-inner">'
        '<span class="breaking-news-label">'
        + esc(str(INFO_ITEMS[0].get('label') or 'AKTUELL').strip())
        + '</span>'
        '<div class="breaking-news-window">'
        '<div class="breaking-news-track">'
        + ticker
        + '</div></div></div></div>'
    )
def info_ticker_bar():
    if not INFO_ITEMS:
        return ''

    items = []

    for info in INFO_ITEMS:
        message = esc(str(info.get('text') or '').strip())

        if message:
            items.append(
                '<span class="breaking-news-link">'
                + message
                + '</span>'
            )

    if not items:
        return ''

    ticker = (
        '<span class="breaking-news-separator" '
        'aria-hidden="true">·</span>'
    ).join(items)

    return (
        '<div class="breaking-news info-news" '
        'role="region" aria-label="Aktuelle Hinweise">'
        '<div class="wrap breaking-news-inner">'
        '<span class="breaking-news-label">'
        + esc(str(INFO_ITEMS[0].get('label') or 'AKTUELL').strip())
        + '</span>'
        '<div class="breaking-news-window">'
        '<div class="breaking-news-track">'
        + ticker
        + '</div></div></div></div>'
    )

def detect_article_modified(file, article):
    import subprocess

    def git(*args):
        return subprocess.check_output(
            ['git', *args],
            cwd=ROOT,
            stderr=subprocess.DEVNULL,
            timeout=10
        ).decode('utf-8')

    def content_signature(data):
        fields = (
            'title',
            'summary',
            'body',
            'cover',
            'image_alt',
            'image_credit',
            'sources',
            'source',
            'ai_usage',
            'is_advertisement'
        )

        return {
            field: data.get(field)
            for field in fields
        }

    try:
        if git(
            'rev-parse',
            '--is-shallow-repository'
        ).strip() != 'false':
            return ''

        published = publication_date_iso(
            article.get('date', '')
        )

        if not published:
            return ''

        timezone = ZoneInfo('Europe/Berlin')

        published_dt = datetime.datetime.fromisoformat(
            published
        )

        if published_dt.tzinfo is None:
            published_dt = published_dt.replace(
                tzinfo=timezone
            )

        path = file.relative_to(ROOT).as_posix()

        history = git(
            'log',
            '--first-parent',
            '--format=%H|%cI',
            'HEAD',
            '--',
            path
        ).strip().splitlines()

        if not history:
            return ''

        newer_hash, newer_date = history[0].split('|', 1)

        newer = json.loads(
            git('show', newer_hash + ':' + path)
        )

        if content_signature(newer) != content_signature(article):
            return ''

        for entry in history[1:]:
            older_hash, older_date = entry.split('|', 1)

            older = json.loads(
                git('show', older_hash + ':' + path)
            )

            if not older.get('published', False):
                break

            modified_dt = datetime.datetime.fromisoformat(
                newer_date
            ).astimezone(timezone)

            if modified_dt <= published_dt:
                break

            if modified_dt > datetime.datetime.now(timezone):
                return ''

            if len(published) == 10:
                if modified_dt.date() <= published_dt.date():
                    break

            if content_signature(newer) != content_signature(older):
                return modified_dt.isoformat(timespec='seconds')

            newer = older
            newer_date = older_date

    except Exception as error:
        print(
            'Artikel-Aenderungsdatum nicht ermittelbar:',
            file.name,
            error
        )

    return ''



GOOGLE_IMAGE_CACHE = {}


def create_google_article_images(article, prepared=None, image_hash=None):
    image_path = article.get('cover') or ''

    if not isinstance(image_path, str):
        return []

    if not image_path.startswith('/uploads/'):
        return []

    if '..' in image_path or '\\' in image_path:
        return []

    if image_path in GOOGLE_IMAGE_CACHE:
        return GOOGLE_IMAGE_CACHE[image_path]

    source = ROOT / 'public' / image_path.lstrip('/')

    if not source.is_file():
        return []

    images = []

    try:
        from PIL import Image, ImageOps
        import hashlib
        import math

        image_id = (image_hash or hashlib.sha256(
            source.read_bytes()
        ).hexdigest())[:32]

        folder = DIST / 'google-images'
        folder.mkdir(parents=True, exist_ok=True)

        with (Image.open(source) if prepared is None
              else nullcontext(prepared)) as original:
            if getattr(original, 'is_animated', False):
                return []

            if prepared is None:
                original = ImageOps.exif_transpose(original)

            if original.mode not in ('RGB', 'RGBA'):
                original = original.convert(
                    'RGBA' if 'transparency' in original.info else 'RGB'
                )

            for label, rw, rh in (
                ('16x9', 16, 9),
                ('4x3', 4, 3),
                ('1x1', 1, 1)
            ):
                scale = math.floor(min(
                    1200 / rw,
                    original.width / rw,
                    original.height / rh
                ))

                width = scale * rw
                height = scale * rh

                if width * height < 50000:
                    continue

                preview = ImageOps.fit(
                    original,
                    (width, height),
                    method=Image.Resampling.LANCZOS
                )

                filename = f'{image_id}-{label}.webp'
                target = folder / filename

                options = {
                    'quality': 88,
                    'method': 4
                }

                if original.info.get('icc_profile'):
                    options['icc_profile'] = original.info['icc_profile']

                preview.save(target, 'WEBP', **options)

                images.append(
                    'https://wipp-aktuell.de/google-images/'
                    + filename
                )

    except Exception as error:
        print('Google-Bildoptimierung fehlgeschlagen:', image_path, error)

    GOOGLE_IMAGE_CACHE[image_path] = images
    return images



def news_article_jsonld(article):
    url = 'https://wipp-aktuell.de/artikel/' + article['slug'] + '/'

    data = {
        '@context': 'https://schema.org',
        '@type': (
            'Article'
            if article.get('is_advertisement') is True
            else 'NewsArticle'
        ),
        '@id': url + '#article',
        'url': url,
        'mainEntityOfPage': {
            '@type': 'WebPage',
            '@id': url
        },
        'headline': article.get('title', ''),
        'description': article.get('summary', ''),
        'inLanguage': 'de-DE',
        'isAccessibleForFree': True,
        'articleSection': article_categories(article),
        'author': {
            '@type': 'Organization',
            '@id': 'https://wipp-aktuell.de/unsere-redaktion/#redaktion',
            'name': 'Redaktion Wipperfürth aktuell',
            'url': 'https://wipp-aktuell.de/unsere-redaktion/'
        },
        'publisher': {
            '@type': 'Organization',
            '@id': 'https://wipp-aktuell.de/#organization',
            'name': 'Wipperfürth aktuell',
            'url': 'https://wipp-aktuell.de/',
            'logo': {
                '@type': 'ImageObject',
                'url': (
                    'https://wipp-aktuell.de/'
                    'assets/logo-wipp-aktuell.jpg'
                )
            },
            'sameAs': [
                'https://www.instagram.com/wipp_aktuell/',
                'https://www.facebook.com/wippaktuell'
            ]
        }
    }
    if article.get('is_advertisement') is True:
        data.pop('author', None)
    published = publication_date_iso(
        article.get('date', '')
    )

    if published:
        data['datePublished'] = published

    if article.get('_modified'):
        data['dateModified'] = article['_modified']

    images = create_google_article_images(article)

    if images:
        data['image'] = images
    else:
        image = article.get('cover') or ''

        if (
            isinstance(image, str)
            and image.startswith('/uploads/')
            and '..' not in image
            and '\\' not in image
            and (ROOT / 'public' / image.lstrip('/')).is_file()
        ):
            data['image'] = [
                'https://wipp-aktuell.de' + image
            ]

    payload = json.dumps(data, ensure_ascii=False)
    payload = payload.replace('<', '\\u003c')

    return '<script type="application/ld+json">' + payload + '</script>'




def esc(s): return html.escape(str(s or ''),quote=True)
def safe_ad_url(value):
    value = str(value or '').strip()

    if not value:
        return ''

    try:
        parsed = urlsplit(value)

        if parsed.scheme not in ('https', 'http'):
            return ''

        if not parsed.hostname:
            return ''

        if parsed.username or parsed.password:
            return ''

        return value

    except ValueError:
        return ''
def slug(s):
    s=unicodedata.normalize('NFKD',str(s).lower()).replace('ß','ss')
    s=''.join(c for c in s if not unicodedata.combining(c))
    return re.sub(r'(^-|-$)','',re.sub(r'[^a-z0-9]+','-',s)) or 'artikel'
def prettydate(d):
    try:return datetime.date.fromisoformat(str(d)[:10]).strftime('%d.%m.%Y')
    except: return esc(d)
def article_publication_html(value):
    published = publication_date_iso(value)

    if not published:
        return ''

    if len(published) == 10:
        display_date = prettydate(published)
    else:
        dt = datetime.datetime.fromisoformat(published)
        dt = dt.astimezone(ZoneInfo('Europe/Berlin'))

        display_date = (
            dt.strftime('%d.%m.%Y')
            + ' um '
            + dt.strftime('%H:%M')
            + ' Uhr'
        )

    return (
        'Veröffentlicht am '
        '<time datetime="' + esc(published) + '">'
        + display_date
        + '</time>'
    )


def article_byline(a):
    publication = article_publication_html(
        a.get('date', '')
    )

    author = (
        '<div class="article-author">'
        'Von der <a href="/unsere-redaktion/">'
        'Redaktion Wipperfürth aktuell</a>'
        '</div>'
        if a.get('is_advertisement') is not True
        else ''
    )

    return (
        '<div class="article-byline">'
        + author
        + (
            '<div class="article-publication">'
            + publication
            + '</div>'
            if publication else ''
        )
        + '</div>'
    )


def youtube_video_html(line):
    from urllib.parse import parse_qs

    match = re.fullmatch(r'YouTube:\s*(.+)', line, re.IGNORECASE)
    if not match:
        return ''

    value = match.group(1).strip()
    link = re.fullmatch(r'<a\b[^>]*\bhref="([^"]+)"[^>]*>.*</a>', value)
    if link:
        value = link.group(1)

    try:
        url = urlsplit(html.unescape(value))
        if url.scheme not in ('http', 'https') or url.username or url.password:
            return ''

        host = url.hostname
        path = url.path.strip('/').split('/')
        video_id = ''

        if host == 'youtu.be' and len(path) == 1:
            video_id = path[0]
        elif host in ('youtube.com', 'www.youtube.com', 'm.youtube.com'):
            if path == ['watch']:
                video_id = parse_qs(url.query).get('v', [''])[0]
            elif len(path) == 2 and path[0] in ('shorts', 'live', 'embed'):
                video_id = path[1]

        if not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id):
            return ''
    except ValueError:
        return ''

    return (
        '<div class="youtube-embed">'
        '<div class="youtube-player">'
        '<div class="youtube-placeholder">'
        '<button type="button" class="button youtube-load" data-video-id="'
        + video_id + '">YouTube-Video laden</button>'
        '<p>Mit dem Laden des Videos willigen Sie in die Datenübermittlung an YouTube ein. Weitere Informationen in unserer <a href="/datenschutz/#youtube" target="_blank" rel="noopener noreferrer">Datenschutzerklärung</a>.</p>'
        '</div></div>'
        '<a href="https://www.youtube.com/watch?v=' + video_id
        + '" target="_blank" rel="noopener noreferrer">'
        'Video auf YouTube öffnen</a></div>'
    )
def md(text):
    # Render a restricted Markdown subset safely, without allowing raw HTML.
    text = text or ''

    # Zusaetzlichen Fettdruck aus H2- und H3-Ueberschriften entfernen
    def clean_heading(match):
        prefix = match.group(1)
        heading_text = match.group(2)
        heading_text = re.sub(
            r'\*\*(.+?)\*\*',
            r'\1',
            heading_text
        )
        return prefix + heading_text

    text = re.sub(
        r'^(#{2,3}[ \t]+)(.*)$',
        clean_heading,
        text,
        flags=re.MULTILINE
    )

    # Mehrfache HTML-Kodierung von Und-Zeichen korrigieren
    text = re.sub(r'&(?:amp;)+', '&', text)
    text = html.escape(text)
    text=re.sub(r'!\[([^]]*)\]\((/uploads/[\w./-]+)\)',lambda m:'<img loading="lazy" alt="'+esc(html.unescape(m[1]))+'" src="'+m[2]+'">',text)
    text=re.sub(r'\[([^]\n]+)\]\((mailto:[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,})\)',lambda m:'<a href="'+m[2]+'">'+m[1]+'</a>',text)
    text=re.sub(r'\[([^]]+)\]\((https?://[^\s)]+)\)',lambda m:'<a rel="noopener noreferrer" target="_blank" href="'+m[2]+'">'+m[1]+'</a>',text)
        # Links ohne https:// automatisch erkennen
    text = re.sub(
        r'\[([^\]\n]+)\]\(((?:[A-Za-z0-9-]+\.)+[A-Za-z]{2,}(?:/[^\s)"<]*)?)\)',
        lambda m: (
            '<a rel="noopener noreferrer" target="_blank" href="https://'
            + html.escape(m.group(2), quote=True)
            + '">'
            + m.group(1)
            + '</a>'
        ),
        text
    )
    text=re.sub(r'\*\*([^*\n]+)\*\*',r'<strong>\1</strong>',text)
    text=re.sub(r'(?<!\*)\*([^*\n]+)\*(?!\*)',r'<em>\1</em>',text)
    blocks = []
    paragraph = []
    list_items = []
    list_type = None

    def flush_paragraph():
        if paragraph:
            blocks.append(
                '<p>' + '<br>'.join(paragraph) + '</p>'
            )
            paragraph.clear()

    def flush_list():
        nonlocal list_type
        if list_items:
            blocks.append(
                '<' + list_type + '>'
                + ''.join(
                    '<li>' + item + '</li>'
                    for item in list_items
                )
                + '</' + list_type + '>'
            )
            list_items.clear()
        list_type = None

    lines = text.strip().splitlines()
    i = 0

    while i < len(lines):
        line = lines[i].strip()
        i += 1
        video_html = youtube_video_html(line)
        if video_html:
            flush_paragraph()
            flush_list()
            blocks.append(video_html)
            continue
        # Markdown-Tabellen erkennen
        if i < len(lines) and '|' in line:
            header_cells = [
                cell.strip()
                for cell in line.strip('|').split('|')
            ]
            separator_cells = [
                cell.strip()
                for cell in lines[i].strip().strip('|').split('|')
            ]

            is_table = (
                len(header_cells) >= 2
                and len(header_cells) == len(separator_cells)
                and all(
                    re.fullmatch(r':?-{3,}:?', cell)
                    for cell in separator_cells
                )
            )

            if is_table:
                flush_paragraph()
                flush_list()
                i += 1

                table_rows = [
                    '<thead><tr>'
                    + ''.join(
                        '<th scope="col">' + cell + '</th>'
                        for cell in header_cells
                    )
                    + '</tr></thead>'
                ]

                body_rows = []

                while i < len(lines):
                    row = lines[i].strip()

                    if not row or '|' not in row:
                        break

                    cells = [
                        cell.strip().replace(r'\.', '.')
                        for cell in row.strip('|').split('|')
                    ]

                    if len(cells) != len(header_cells):
                        break

                    body_rows.append(
                        '<tr>'
                        + ''.join(
                            '<td>' + cell + '</td>'
                            for cell in cells
                        )
                        + '</tr>'
                    )
                    i += 1

                if body_rows:
                    table_rows.append(
                        '<tbody>'
                        + ''.join(body_rows)
                        + '</tbody>'
                    )

                blocks.append(
                    '<div class="article-table-scroll">'
                    '<table>'
                    + ''.join(table_rows)
                    + '</table>'
                    '</div>'
                )
                continue

        if not line:
            flush_paragraph()
            flush_list()
            continue

        # Markdown-Ueberschriften
        heading = re.match(r'^(#{2,3})\s+(.+)$', line)

        if heading:
            flush_paragraph()
            flush_list()
            level = len(heading.group(1))
            blocks.append(
                '<h' + str(level) + '>'
                + heading.group(2)
                + '</h' + str(level) + '>'
            )
            continue

        # Ungeordnete Listen: -, * oder +
        bullet = re.match(r'^[-*+]\s+(.+)$', line)

        # Nummerierte Listen: 1. oder 1)
        numbered = re.match(r'^\d+[.)]\s+(.+)$', line)

        if bullet or numbered:
            flush_paragraph()
            new_type = 'ul' if bullet else 'ol'

            if list_type != new_type:
                flush_list()
                list_type = new_type

            list_items.append(
                (bullet or numbered).group(1)
            )
            continue

        # Normaler Absatztext
        flush_list()
        paragraph.append(line)

    flush_paragraph()
    flush_list()

    return '\n'.join(blocks)
def base(title,description,content,active='',canonical='',article=False,image=''):
    social_image = ''

    if (
        isinstance(image, str)
        and image.startswith(('/uploads/', '/social/'))
        and '..' not in image
        and '\\' not in image
    ):
        social_image = 'https://wipp-aktuell.de' + image

    social_tags = ''

    if canonical:
        social_tags += (
            '<meta property="og:url" content="https://wipp-aktuell.de'
            + esc(canonical) + '">'
        )

    if social_image:
        social_tags += (
            '<meta property="og:image" content="'
            + esc(social_image) + '">'
            '<meta name="twitter:image" content="'
            + esc(social_image) + '">'
        )
    if social_image.startswith('https://wipp-aktuell.de/social/'):
        social_tags += (
            '<meta property="og:image:type" content="image/jpeg">'
            '<meta property="og:image:width" content="1200">'
            '<meta property="og:image:height" content="630">'
            '<meta property="og:image:alt" content="'
            + esc(title) + '">'
        )


    social_tags += (
        '<meta name="twitter:card" content="summary_large_image">'
        '<meta property="og:site_name" content="Wipperfürth aktuell">'
    )
    # Bisherige Rubriken bleiben im Hauptmenue
    nav = ''.join(
        f'<a href="/rubrik/{slug(cat)}/" '
        f'class="{"active" if cat == active else ""}">'
        f'{esc(cat)}</a>'
        for cat in MAIN_CATEGORIES
    )

    # Zusaetzliche Rubriken im Dropdown "Mehr"
    more_groups_html = ''.join(
        '<section class="nav-more-group">'
        '<h3>' + esc(group_name) + '</h3>'
        + ''.join(
            '<a href="/rubrik/' + slug(category) + '/"'
            + (' class="active"' if category == active else '')
            + '>' + esc(category) + '</a>'
            for category in group_categories
        )
        + '</section>'
        for group_name, group_categories in MORE_CATEGORY_GROUPS
    )

    more_active = any(
        active in group_categories
        for group_name, group_categories in MORE_CATEGORY_GROUPS
    )

    more_menu = (
        '<details class="nav-more">'
        '<summary class="nav-more-toggle'
        + (' active' if more_active else '')
        + '" aria-label="Weitere Rubriken öffnen">'
        'Mehr <span aria-hidden="true">▾</span>'
        '</summary>'
        '<div class="nav-more-panel">'
        + more_groups_html
        + '</div></details>'
    )
    canonical_tag=f'<link rel="canonical" href="https://wipp-aktuell.de{esc(canonical)}">' if canonical else ''
    footer_ad = (
        BOTTOM_AD_HTML['content']
        if (
            canonical == '/'
            or canonical.startswith('/rubrik/')
            or canonical.startswith('/artikel/')
        )
        else ''
    )    
    
    return f'''<!doctype html><html lang="de">
<head>
<link rel="icon" type="image/jpeg" href="/assets/logo-wipp-aktuell.jpg?v=2">
<link rel="manifest" href="/manifest.webmanifest">
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>{esc(title) if title == 'Wipperfürth aktuell' else esc(title) + ' | Wipperfürth aktuell'}</title><meta name="description" content="{esc(description)}">{canonical_tag}<meta name="theme-color" content="#09243d"><meta property="og:title" content="{esc(title)}"><meta property="og:description" content="{esc(description)}"><meta property="og:type" content="{'article' if article else 'website'}">{social_tags}
<link rel="stylesheet" href="/assets/style.css?v=20261222-2"><script src="/assets/share.js?v=1" defer></script>
<link rel="stylesheet" href="/assets/christmas.css?v=5">
<link rel="stylesheet" href="/assets/youtube.css?v=2">
<script src="/assets/youtube.js?v=2" defer></script>
<script src="/assets/christmas.js?v=1" defer></script><script src="/assets/support-notice.js?v=1" defer></script></head><body><a class="skip-link" href="#hauptinhalt">Direkt zum Inhalt springen</a><div class="topline"><div class="wrap"><span>Dein Nachrichtenportal für die älteste Stadt des Bergischen Landes</span><div class="topline-social"><a href="https://www.instagram.com/wipp_aktuell/" target="_blank" rel="noopener noreferrer">Instagram: @wipp_aktuell ↗</a><a href="https://www.facebook.com/wippaktuell" target="_blank" rel="noopener noreferrer">Facebook: @wippaktuell ↗</a></div>{more_menu}</div></div>{breaking_news_bar()}<header class="masthead"><div class="wrap masthead-inner"><a href="/" aria-label="Wipperfürth aktuell Startseite">
<div class="brand-with-logo">
  <img class="site-logo" src="/assets/logo-wipp-aktuell.jpg" alt="Logo von Wipperfürth aktuell">
  <div class="brand-text">
    <div class="brand">Wipperfürth <strong>aktuell.</strong></div>
    <div class="brand-sub">Lokal. Unabhängig. Informiert.</div>
  </div>
</div>
</a><div class="weather-header"><span id="wipp-wetter" hidden aria-label="Wetter in Wipperfürth"></span></div></div></header>{info_ticker_bar()}<nav class="nav" aria-label="Rubriken"><div class="wrap nav-inner"><a href="/" class="{'active' if not active else ''}">
Startseite</a>{nav}<a href="/unternehmen/" class="{'active' if canonical.startswith('/unternehmen/') else ''}">Unternehmen</a>
<a href="/werbung/" class="{'active' if canonical == '/werbung/' else ''}">Werbung schalten</a>
</div><p class="nav-swipe-hint">← Weitere Rubriken durch Wischen entdecken →</p></nav><div id="hauptinhalt" tabindex="-1"></div>{content}{footer_ad}<footer class="footer"><div class="wrap footer-inner"><div><h3>Wipperfürth aktuell.</h3><p>Lokale Nachrichten und Geschichten aus Wipperfürth. Unabhängiges, nichtamtliches Nachrichtenangebot.</p></div><div><a href="/ueber-uns/">Über uns</a><a href="/unsere-redaktion/">Unsere Redaktion</a><a href="/kontakt/">Kontakt</a><a href="/impressum/">Impressum</a><a href="/datenschutz/">Datenschutz</a><a href="https://www.instagram.com/wipp_aktuell/" target="_blank" rel="noopener noreferrer">Instagram ↗</a><a href="https://www.facebook.com/wippaktuell" target="_blank" rel="noopener noreferrer">Facebook ↗</a></div></div></footer><script src="/assets/app.js?v=20261219-1



4." defer></script></body></html>'''
def write(path,txt):
    p=DIST/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(txt,encoding='utf-8')

def linkify_caption(text):
    """Webadressen in Bildunterschriften sicher verlinken."""
    text = str(text or '')

    pattern = re.compile(
        r'(?<![\w@])(?:https?://|www\.)[^\s<>"\']+',
        re.IGNORECASE
    )

    parts = []
    start = 0

    for match in pattern.finditer(text):
        parts.append(esc(text[start:match.start()]))

        found = match.group(0)
        url = found.rstrip('.,;:!?)]}')
        trailing = found[len(url):]

        href = (
            url if url.lower().startswith(('http://', 'https://'))
            else 'https://' + url
        )

        parts.append(
            '<a href="' + esc(href) + '" '
            'target="_blank" '
            'rel="noopener noreferrer">'
            + esc(url) + '</a>'
        )

        parts.append(esc(trailing))
        start = match.end()

    parts.append(esc(text[start:]))

    return ''.join(parts)
PREVIEW_CACHE = {}

def create_responsive_previews(image_path, prepared=None):
    """Erstellt automatisch optimierte WebP-Vorschaubilder."""
    from PIL import Image, ImageOps
    import hashlib

    if not isinstance(image_path, str):
        return []

    if not image_path.startswith('/uploads/'):
        return []

    if '..' in image_path or '\\' in image_path:
        return []

    if image_path in PREVIEW_CACHE:
        return PREVIEW_CACHE[image_path]

    source = ROOT / 'public' / image_path.lstrip('/')

    if not source.is_file():
        return []

    variants = []
    target_dir = DIST / 'previews'

    try:
        target_dir.mkdir(parents=True, exist_ok=True)

        image_id = hashlib.sha256(
            image_path.encode('utf-8')
        ).hexdigest()[:24]

        with (Image.open(source) if prepared is None
              else nullcontext(prepared)) as original:
            if getattr(original, 'is_animated', False):
                PREVIEW_CACHE[image_path] = []
                return []

            if prepared is None:
                original = ImageOps.exif_transpose(original)

            if original.mode not in ('RGB', 'RGBA'):
                original = original.convert(
                    'RGBA' if 'transparency' in original.info else 'RGB'
                )

            for width in sorted({
                min(size, original.width)
                for size in (320, 480, 960, 1600)
            }):
                height = max(
                    1,
                    round(original.height * width / original.width)
                )

                preview = original.resize(
                    (width, height),
                    Image.Resampling.LANCZOS
                )

                filename = f'{image_id}-{width}.webp'
                target = target_dir / filename

                preview.save(
                    target,
                    'WEBP',
                    quality=85,
                    method=4
                )

                variants.append(
                    ('/previews/' + filename, width)
                )

        PREVIEW_CACHE[image_path] = variants
        return variants

    except Exception as error:
        print('Bildoptimierung fehlgeschlagen:', image_path, error)
        PREVIEW_CACHE[image_path] = []
        return []    
def cover(a, show_credit=False, related=False):
    img = a.get('cover', '')

    if isinstance(img, str) and img.startswith('/uploads/') and '..' not in img:
        description = str(a.get('image_alt') or '').strip()
        alt = esc(description or a.get('title', ''))
        credit = str(a.get('image_credit') or '').strip()
        image_src = img
        responsive_attrs = ''

        if not a.get('is_company', False):
            variants = create_responsive_previews(img)

            if not show_credit:
                variants = [
                    (url, width)
                    for url, width in variants
                    if width <= 960
                ]

            if variants:
                image_src = variants[-1][0]

                srcset = ', '.join(
                    f'{url} {width}w'
                    for url, width in variants
                )

                if show_credit:
                    sizes = (
                        '(max-width: 620px) calc(100vw - 76px), '
                        '(max-width: 900px) calc(100vw - 136px), '
                        '700px'
                    )
                elif related:
                    sizes = '(max-width: 767px) 110px, 240px'
                else:
                    sizes = (
                        '(max-width: 620px) calc(100vw - 38px), '
                        '(max-width: 900px) 50vw, 390px'
                    )

                responsive_attrs = (
                    ' srcset="' + esc(srcset) + '"'
                    ' sizes="' + esc(sizes) + '"'
                )
        caption_html = ''

        if show_credit:
            if description:
                caption_html += (
                    '<div class="image-caption">'
                    + linkify_caption(description)
                    + '</div>'
                )

            if credit:
                caption_html += (
                    '<div class="image-credit">'
                    'Foto: ' + linkify_caption(credit) +
                    '</div>'
                )

        return (
            '<figure class="article-figure">'
            '<div class="cover"><img '
            + (
                'loading="eager" fetchpriority="high" '
                if show_credit else 'loading="lazy" '
            )
            + 'src="' + esc(image_src) + '"'
            + responsive_attrs
            + ' alt="' + alt + '"></div>'
            + (
                '<figcaption class="image-details">'
                + caption_html
                + '</figcaption>'
                if caption_html else ''
            )
            + '</figure>'
        )

    return '<div class="cover">Wipperfürth aktuell</div>'

def share_buttons(a):
    url = (
        'https://wipp-aktuell.de/artikel/'
        + a['slug'] + '/'
    )
    title = str(a.get('title') or 'Wipperfürth aktuell')

    whatsapp_url = (
        'https://api.whatsapp.com/send?text='
        + quote(title + '\n' + url)
    )
    facebook_url = (
        'https://www.facebook.com/sharer/sharer.php?u='
        + quote(url, safe='')
    )
    x_url = (
        'https://twitter.com/intent/tweet?text='
        + quote(title)
        + '&url=' + quote(url, safe='')
    )

    return (
        '<section class="article-share" aria-label="Artikel teilen">'
        '<h2>Diesen Artikel teilen</h2>'
        '<div class="article-share-buttons">'
        '<a class="share-button" href="' + esc(whatsapp_url) + '" '
        'target="_blank" rel="noopener noreferrer">'
        'WhatsApp</a>'
        '<a class="share-button" href="' + esc(facebook_url) + '" '
        'target="_blank" rel="noopener noreferrer">'
        'Facebook</a>'
        '<a class="share-button" href="' + esc(x_url) + '" '
        'target="_blank" rel="noopener noreferrer">'
        'X</a>'
        '<button type="button" class="share-button" '
        'data-share-action="copy" data-share-url="' + esc(url) + '">'
        'Link kopieren</button>'
        '<button type="button" class="share-button" '
        'data-share-action="native" data-share-url="' + esc(url) + '" '
        'data-share-title="' + esc(title) + '" hidden>'
        'Weitere teilen</button>'
        '</div>'
        '<p class="share-feedback" role="status" aria-live="polite"></p>'
        '</section>'
    )
def source_notice(a):
    sources = a.get('sources') or []

    if not isinstance(sources, list):
        sources = []

    sources = [
        str(source).strip()
        for source in sources
        if isinstance(source, str) and source.strip()
    ]

    # Alte Artikel mit einzelnem Quellenfeld unterstuetzen
    if not sources:
        old_source = a.get('source') or ''
        if isinstance(old_source, str) and old_source.strip():
            sources = [old_source.strip()]

    if not sources:
        return ''

    # Markdown-Links und ausgeschriebene Webadressen erkennen
    link_pattern = re.compile(
        r'\[([^\]\n]+)\]\((https?://[^\s)]+)\)'
        r'|(https?://[^\s<>"\']+)',
        re.IGNORECASE
    )

    def format_source(source):
        result = []
        position = 0

        for match in link_pattern.finditer(source):
            result.append(esc(source[position:match.start()]))

            if match.group(2):
                # Markdown: [Bezeichnung](https://beispiel.de)
                url = match.group(2)
                label = match.group(1)
                endzeichen = ''
            else:
                # Ausgeschriebene URL
                url = match.group(3)
                endzeichen = ''

                while url and url[-1] in '.,;:!?)]':
                    endzeichen = url[-1] + endzeichen
                    url = url[:-1]

                label = url

            if url:
                result.append(
                    '<a href="' + esc(url) + '" '
                    'target="_blank" '
                    'rel="noopener noreferrer">'
                    + esc(label) + '</a>'
                )

            result.append(esc(endzeichen))
            position = match.end()

        result.append(esc(source[position:]))
        return ''.join(result)

    items = ''.join(
        '<li>' + format_source(source) + '</li>'
        for source in sources
    )

    label = 'Quelle' if len(sources) == 1 else 'Quellen'

    return (
        '<details class="source-details">'
        '<summary class="source-details-toggle">'
        'Quellen und weiterführende Links ('
        + str(len(sources))
        + ')</summary>'
        '<ul class="source-notice-list">'
        + items
        + '</ul>'
        '</details>'
    )


def ai_notice(a, is_ad=False):
    usage = a.get('ai_usage', 'Keine KI')

    notices = {
        'KI-unterstützt, redaktionell geprüft':
            'Dieser Beitrag wurde mit Unterstützung künstlicher '
            'Intelligenz erstellt und vor der Veröffentlichung '
            'redaktionell geprüft. Die redaktionelle Verantwortung '
            'liegt bei Wipperfürth aktuell.',

        'KI-generiert, redaktionell geprüft':
            'Dieser Beitrag wurde mithilfe künstlicher Intelligenz '
            'generiert und vor der Veröffentlichung redaktionell '
            'geprüft. Die redaktionelle Verantwortung liegt bei '
            'Wipperfürth aktuell.',

        'KI-generiert, ohne redaktionelle Prüfung':
            'Dieser Beitrag wurde mithilfe künstlicher Intelligenz '
            'generiert und nicht redaktionell geprüft.'
    }

    notice = notices.get(usage, '')

    if not notice:
        return ''
    if is_ad or a.get('is_advertisement') is True:
        notice = notice.replace(
            ' Die redaktionelle Verantwortung liegt bei Wipperfürth aktuell.',
            ''
        )
        notice = notice.replace('Dieser Beitrag', 'Dieser Werbebeitrag', 1)

        if usage in (
            'KI-unterstützt, redaktionell geprüft',
            'KI-generiert, redaktionell geprüft'
        ):
            notice = notice.replace(
                'redaktionell geprüft.',
                'vom Auftraggeber geprüft und freigegeben.'
            )
    return (
        '<div class="ai-notice" role="note">'
        '<strong>Hinweis zur Erstellung</strong>'
        '<p>' + esc(notice) + '</p>'
        '</div>'
    )

def article_categories(a):
    selected = a.get('categories')

    # Auch ältere Artikel mit nur einer Rubrik unterstützen
    if not isinstance(selected, list) or not selected:
        selected = a.get('category') or 'Stadtleben'

    if isinstance(selected, str):
        selected = [selected]

    # Frühere Rubrikbezeichnungen berücksichtigen
    aliases = {
        'Deutschland': 'Panorama',
        'Weltgeschehen': 'Panorama'
    }

    selected = [
        aliases.get(category, category)
        for category in selected
    ]

    # Nur gültige Rubriken übernehmen
    categories = [
        category for category in CATEGORIES
        if category in selected
    ]

    return categories or ['Stadtleben']


def category_badges(a):
    categories = article_categories(a)

    text = ' · '.join(esc(category) for category in categories)

    advertisement = (
        '<span class="article-advertisement-label">Anzeige</span>'
        if a.get('is_advertisement') is True
        else ''
    )

    return (
        '<div class="category-pills">'
        + advertisement
        + '<span class="pill">'
        + text
        + '</span></div>'
    )


def card(a, related=False):
    is_company = a.get('is_company', False)

    if is_company:
        url = '/unternehmen/' + a['slug'] + '/'
        label = 'Anzeige · Unternehmensvorstellung'
        search_category = 'Unternehmen ' + a.get('category', '')
        meta_label = 'Unternehmen ansehen'
    else:
        url = '/artikel/' + a['slug'] + '/'
        label = ''
        search_category = ' '.join(article_categories(a))
        meta_label = 'weiterlesen'

    search_text = (
        a['title'] + ' ' +
        a.get('summary', '') + ' ' +
        search_category
    ).lower()

    raw_date = str(a.get('date') or '').strip()
    date_label = prettydate(raw_date) if raw_date else ''

    if raw_date and not is_company and len(raw_date) > 10:
        try:
            dt = datetime.datetime.fromisoformat(
                raw_date.replace('Z', '+00:00')
            )
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=ZoneInfo('Europe/Berlin'))
            dt = dt.astimezone(ZoneInfo('Europe/Berlin'))
            date_label = dt.strftime('%d.%m.%Y · %H:%M Uhr')
        except ValueError:
            pass

    date_html = date_label + ' · ' if date_label else ''

    return (
        '<a class="story" data-search="' + esc(search_text) +
        '" href="' + esc(url) + '">'
        + cover(a, related=related)
        + '<div class="story-body">'
        + (
            '<div class="category-pills">'
            '<span class="article-advertisement-label">Anzeige</span>'
            '<span class="pill">Unternehmen</span>'
            '</div>'
            if is_company else category_badges(a)
        )
        + '<h3>' + esc(a['title']).replace(
            'Sportstättennutzungsgebühren',
            'Sportstätten&shy;nutzungs&shy;gebühren'
        ) + '</h3>'
        + '<p>' + esc(a.get('summary', '')) + '</p>'
        + '<div class="meta">'
        + date_html + meta_label + ' →'
        + '</div></div></a>'
    )


def related_articles(current, articles):
    current_categories = set(article_categories(current))
    matches = []

    for candidate in articles:
        if candidate['slug'] == current['slug']:
            continue

        common = current_categories.intersection(
            article_categories(candidate)
        )

        if common:
            matches.append((len(common), candidate))

    matches.sort(
        key=lambda item: (
            item[0],
            str(item[1].get('date') or ''),
            item[1]['slug']
        ),
        reverse=True
    )

    selected = [
        candidate for score, candidate in matches[:3]
    ]

    if not selected:
        return ''

    return (
        '<section class="related-articles" '
        'aria-label="Weitere Artikel zum Thema">'
        '<h2>Weitere Artikel zum Thema</h2>'
        '<div class="related-articles-grid">'
        + ''.join(card(candidate, related=True) for candidate in selected)
        + '</div></section>'
    )



def render_news_with_ads(articles, ads=None):
    ads = ads or []
    parts = []
    ad_index = 0

    for index, article in enumerate(articles):
        parts.append(card(article))

        if (index + 1) % 4 == 0 and ad_index < len(ads):
            parts.append(render_ad(ads[ad_index]))
            ad_index += 1

    # Verbleibende Anzeigen auch bei wenigen Artikeln anzeigen
    while ad_index < len(ads):
        parts.append(render_ad(ads[ad_index]))
        ad_index += 1

    return ''.join(parts)


def event_calendar(full=False):
    import pyphen
    hyphenator = pyphen.Pyphen(lang='de_DE', left=3, right=3)
    folder = ROOT / 'content' / 'events'
    events = []
    today = datetime.date.today().isoformat()

    if folder.exists():
        for file in folder.glob('*.json'):
            try:
                event = json.loads(
                    file.read_text(encoding='utf-8')
                )

                date = str(event.get('date') or '')[:10]

                if (
                    event.get('published', False)
                    and date >= today
                    and event.get('title')
                ):
                    datetime.date.fromisoformat(date)
                    events.append(event)

            except (ValueError, OSError, TypeError):
                continue

    def event_time_sort_key(event):
        value = str(event.get('time') or '').strip().lower()
        match = re.match(
            r'^(?:ab\s+)?(\d{1,2})(?:[.:](\d{2}))?(?=\s|uhr\b|[-–—]|$)',
            value
        )
        if match:
            hour = int(match.group(1))
            minute = int(match.group(2) or 0)
            if 0 <= hour < 24 and 0 <= minute < 60:
                return hour * 60 + minute

        return 24 * 60

    events.sort(key=lambda e: (
        str(e.get('date') or '')[:10],
        event_time_sort_key(e)
    ))

    months = [
        'Jan', 'Feb', 'Mär', 'Apr',
        'Mai', 'Jun', 'Jul', 'Aug',
        'Sep', 'Okt', 'Nov', 'Dez'
    ]

    items = []

    for event in events:
        date = datetime.date.fromisoformat(
            str(event['date'])[:10]
        )

        day = date.strftime('%d')
        month = months[date.month - 1]

        hyphenation_exceptions = {
            'Jugendsinfonieorchester': 'Jugend\u00adsinfonie\u00adorchester',
            'Jugendsinfonieorchesters': 'Jugend\u00adsinfonie\u00adorchesters',
        }

        title = esc(re.sub(
            r'[^\W\d_]{10,}',
            lambda m: hyphenation_exceptions.get(
                m.group(0),
                hyphenator.inserted(m.group(0), hyphen='\u00ad')
            ),
            str(event['title'])
        ))
        location = esc(str(event.get('location') or ''))
        time = esc(str(event.get('time') or ''))

        details = ' · '.join(
            part for part in (time, location) if part
        )

        url = str(event.get('url') or '').strip()

        if url.startswith(('https://', 'http://')):
            title = (
                '<a href="' + esc(url) + '" '
                'target="_blank" '
                'rel="noopener noreferrer">'
                + title + '</a>'
            )

        items.append(
            '<div class="calendar-item">'
            '<div class="calendar-date">'
            '<strong>' + day + '</strong>'
            '<small>' + month + '</small>'
            '</div>'
            '<div class="calendar-details">'
            '<strong>' + title + '</strong>'
            + (
                '<small>' + details + '</small>'
                if details else ''
            )
            + '</div></div>'
        )


    if items:
        content = ''.join(items if full else items[:5])
    else:
        content = '<p>Derzeit sind keine Termine eingetragen.</p>'

    if full:
        return (
            '<section class="legal event-calendar">'
            '<h1>Veranstaltungskalender</h1>'
            '<p class="calendar-intro">Das ist los in Wipperfürth</p>'
            + content
            + '</section>'
        )

    content += (
        '<div class="calendar-expand">'
        '<a class="button" href="/veranstaltungskalender/">'
        'Alle Veranstaltungen anzeigen</a></div>'
    )


    return (
        '<section class="sidebox event-calendar">'
        '<h3>Veranstaltungen</h3>'
        '<p class="calendar-intro">'
        'Das ist los in Wipperfürth</p>'
        + content
        + '</section>'
    )





def sidebar():
    tags = ''.join(
        f'<a class="tag" href="/rubrik/{slug(c)}/">'
        f'{esc(c)}</a>'
        for c in MAIN_CATEGORIES
    )

    more_tags = ''.join(
        f'<a class="tag" href="/rubrik/{slug(c)}/">'
        f'{esc(c)}</a>'
        for c in CATEGORIES
        if c not in MAIN_CATEGORIES
    )

    more_count = len(CATEGORIES) - len(MAIN_CATEGORIES)

    return f'''<aside class="sidebar">
    {event_calendar()}
    {SIDEBAR_AD_HTML['Sidebar-1']}
    <section class="sidebox social-media-box">
      <h3>Auf Social Media</h3>

      <p>Weitere Meldungen, Eindrücke und Beiträge findest du
      auf unseren offiziellen Social-Media-Kanälen.</p>

      <div class="social-media-buttons">

        <a class="button social-media-button"
           href="https://www.instagram.com/wipp_aktuell/"
           target="_blank"
           rel="noopener noreferrer">

          <svg class="social-media-icon"
               viewBox="0 0 24 24"
               fill="none"
               stroke="currentColor"
               stroke-width="2"
               aria-hidden="true">
            <rect x="3" y="3" width="18" height="18" rx="5"/>
            <circle cx="12" cy="12" r="4"/>
            <circle cx="17.5" cy="6.5" r="1"
                    fill="currentColor" stroke="none"/>
          </svg>

          <span>Instagram öffnen ↗</span>
        </a>

        <a class="button social-media-button"
           href="https://www.facebook.com/wippaktuell"
           target="_blank"
           rel="noopener noreferrer">

          <svg class="social-media-icon"
               viewBox="0 0 24 24"
               fill="currentColor"
               aria-hidden="true">
            <path d="M14 21v-8h2.7l.4-3H14V8.1c0-.9.3-1.6 1.6-1.6H17V3.8c-.3 0-1.4-.1-2.6-.1C11.8 3.7 10 5.3 10 8v2H7.3v3H10v8z"/>
          </svg>

          <span>Facebook öffnen ↗</span>
        </a>

      </div>
    </section>
    {SIDEBAR_AD_HTML['Sidebar-2']}

    <section class="sidebox">
<h3>Unsere Rubriken</h3>

<div class="taglist">{tags}</div>

<details class="sidebar-more-categories">
  <summary>
    Weitere {more_count} Rubriken anzeigen
  </summary>
  <div class="taglist sidebar-more-taglist">
    {more_tags}
  </div>
</details>
    </section>
    {SIDEBAR_AD_HTML['Sidebar-3']}

    
<section class="hinweis-bildkachel">
  <a href="mailto:info@wipp-aktuell.de"
     aria-label="Neuigkeiten per E-Mail an Wipperfürth aktuell senden">
    <img
      src="/assets/hinweis-senden-neu.jpeg"
      alt="Schickt uns eure Neuigkeiten – Wipperfürth aktuell"
      loading="lazy">
  </a>
</section>


    </aside>'''
AD_IMAGE_CACHE = {}


def optimize_ad_image(image_path):
    if image_path in AD_IMAGE_CACHE:
        return AD_IMAGE_CACHE[image_path]

    result = image_path

    try:
        from PIL import Image, ImageOps
        from io import BytesIO
        import hashlib

        if (
            image_path.startswith('/uploads/')
            and '..' not in image_path
            and '\\' not in image_path
        ):
            source = ROOT / 'public' / image_path.lstrip('/')

            if source.is_file():
                raw = source.read_bytes()

                with Image.open(BytesIO(raw)) as original:
                    if (
                        original.format in ('PNG', 'JPEG', 'WEBP')
                        and not getattr(original, 'is_animated', False)
                        and original.mode in ('RGB', 'RGBA', 'P', 'L', 'LA')
                    ):
                        image = ImageOps.exif_transpose(original)
                        image = image.convert(
                            'RGBA' if (
                                'A' in image.getbands()
                                or 'transparency' in image.info
                            ) else 'RGB'
                        )

                        options = {
                            'lossless': True,
                            'quality': 90,
                            'method': 4,
                            'exact': True
                        }

                        if original.info.get('icc_profile'):
                            options['icc_profile'] = original.info['icc_profile']

                        buffer = BytesIO()
                        image.save(buffer, 'WEBP', **options)
                        optimized = buffer.getvalue()

                        if len(optimized) < len(raw):
                            name = hashlib.sha256(raw).hexdigest() + '.webp'
                            folder = DIST / 'placement-media'
                            folder.mkdir(parents=True, exist_ok=True)
                            (folder / name).write_bytes(optimized)
                            result = '/placement-media/' + name

    except Exception as error:
        print('Werbebild-Optimierung fehlgeschlagen:', image_path, error)

    AD_IMAGE_CACHE[image_path] = result
    return result



def render_ad(ad):
    company = esc(ad.get('company', ''))
    description = esc(ad.get('description', ''))
    image = ad.get('image') or ''
    image_alt = esc(ad.get('image_alt') or company)
    target = safe_ad_url(ad.get('target_url'))
    
    image_html = ''
    if (
        isinstance(image, str)
        and image.startswith('/uploads/')
        and '..' not in image
    ):
        optimized_image = optimize_ad_image(image)
        image_html = (
            '<img class="placement-image" loading="lazy" src="'
            + esc(optimized_image) + '" alt="' + image_alt + '">'
        )


    content = (
        '<div class="placement-full-image">'
        + image_html
        + '</div>'
        if image_html
        else (
            '<div class="placement-content">'
            '<div class="placement-text">'
            '<strong class="placement-company">' + company + '</strong>'
            + ('<p>' + description + '</p>' if description else '')
            + '</div></div>'
        )
    )


    if target:
        content = (
            '<a class="placement-link" href="' + esc(target)
            + '" target="_blank" rel="sponsored noopener noreferrer">'
            + content + '</a>'
        )

    return (
        '<aside class="local-placement" aria-label="Werbung">'
        '<div class="placement-label">Anzeige</div>'
        + content
        + '</aside>'
    )
def ad_is_active(ad, today):
    if not ad.get('active', False):
        return False

    start = str(ad.get('start_date') or '')[:10]
    end = str(ad.get('end_date') or '')[:10]

    if not start or not end:
        return False

    return start <= today <= end


def check_ad_bookings(ads):
    limits = {
        'Premium-Startseite': 1,
        'Standard-Startseite': 3,
        'Sidebar-1': 1,
        'Sidebar-2': 1,
        'Sidebar-3': 1,
        'Footer-Banner': 1,
    }

    bookings = {}

    
    for ad in ads:
        status = ad.get('booking_status', '')

        if status not in ('Reserviert', 'Bestätigt'):
            continue


        placement = ad.get('placement', '')
        category = ad.get('category', '')

        if placement == 'Rubrikensponsor':
            if not category:
                continue
            key = (placement, category)
            limit = 1
        elif placement in limits:
            key = (placement, '')
            limit = limits[placement]
        else:
            continue

        try:
            start = datetime.date.fromisoformat(
                str(ad.get('start_date', ''))[:10]
            )
            end = datetime.date.fromisoformat(
                str(ad.get('end_date', ''))[:10]
            )
        
        except (ValueError, TypeError):
            print(
                'WARNUNG: Ungueltiges Buchungsdatum:',
                ad.get('title')
            )
            continue


        if end < start:
            print('WARNUNG: Enddatum vor Startdatum:', ad.get('title'))
            continue

        bookings.setdefault(key, []).append(
            (start, end, ad.get('title', 'Ohne Namen'), limit)
        )

    for key, entries in bookings.items():
        events = []

        for start, end, title, limit in entries:
            events.append((start, 1, title))
            events.append((end + datetime.timedelta(days=1), -1, title))

        events.sort(key=lambda event: event[0])

        count = 0
        warned = False

        for date, change, title in events:
            count += change

            if count > entries[0][3] and not warned:
                print(
                    'WARNUNG: Werbeplatz ueberbucht:',
                    key,
                    'ab',
                    date.isoformat()
                )
                warned = True



def select_ads(ads, placement, today, category=None):
    selected = []

    for ad in ads:
        if not ad_is_active(ad, today):
            continue

        if ad.get('placement') != placement:
            continue

        if placement == 'Rubrikensponsor':
            if ad.get('category') != category:
                continue

        selected.append(ad)

    return sorted(
        selected,
        key=lambda ad: int(ad.get('priority') or 1)
    )


def listing(title,description,arr,home=False,premium_ad='',standard_ads=None):
    
    if home:
        hero = (
            '<div class="hero hero-startseite">'
            '<div class="wrap">'
            '<div class="eyebrow">Nachrichten für Wipperfürth</div>'
            '<h1>Was unsere Stadt bewegt.</h1>'
            '<p>Aktuelle Nachrichten, Hintergründe und Geschichten '
            'aus Wipperfürth – übersichtlich an einem Ort.</p>'
            '</div></div>'
        )
    else:
        hero_classes = {
            'Stadtleben': 'hero-stadtleben',
            'Blaulicht': 'hero-blaulicht',
            'Verkehr': 'hero-verkehr',
            'Politik': 'hero-politik',
            'Wirtschaft': 'hero-wirtschaft',
            'Veranstaltungen': 'hero-veranstaltungen',
            'Sport': 'hero-sport',
            'Stadtgeschichte': 'hero-stadtgeschichte',
        }
        hero_class = hero_classes.get(title, '')

        hero = (
            f'<div class="hero {hero_class}">'
            '<div class="wrap">'
            '<div class="eyebrow">Wipperfürth aktuell</div>'
            f'<h1>{esc(title)}</h1>'
            f'<p>{esc(description)}</p>'
            '</div></div>'
        )

    text = f'<div class="cards">{render_news_with_ads(arr, standard_ads)}</div>' if arr or standard_ads else '<div class="empty">In dieser Rubrik sind noch keine Artikel veröffentlicht.</div>' 
    return hero+premium_ad+f'''<main class="wrap layout"><section>
{text}
</section>{sidebar()}</main>'''
def create_news_sitemap(articles):
    # Nur Nachrichten aus den letzten 48 Stunden aufnehmen.
    now = datetime.datetime.now(ZoneInfo('Europe/Berlin'))
    cutoff = now - datetime.timedelta(days=2)
    entries = []

    for article in articles:
        if article.get('is_advertisement') is True:
            continue

        raw_date = str(article.get('date') or '').strip()
        try:
            published = datetime.datetime.fromisoformat(
                raw_date.replace('Z', '+00:00')
            )
        except ValueError:
            continue

        if published.tzinfo is None:
            published = published.replace(
                tzinfo=ZoneInfo('Europe/Berlin')
            )

        if not cutoff <= published <= now:
            continue

        # Keine Uhrzeit erfinden, wenn nur das Datum gespeichert ist.
        publication_date = publication_date_iso(raw_date)

        entries.append(
            '<url>'
            '<loc>https://wipp-aktuell.de/artikel/'
            + esc(article['slug']) + '/</loc>'
            '<news:news>'
            '<news:publication>'
            '<news:name>Wipperfürth aktuell</news:name>'
            '<news:language>de</news:language>'
            '</news:publication>'
            '<news:publication_date>' + esc(publication_date)
            + '</news:publication_date>'
            '<news:title>' + esc(article['title']) + '</news:title>'
            '</news:news>'
            '</url>'
        )

    return (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" '
        'xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">'
        + ''.join(entries)
        + '</urlset>'
    )
def create_social_preview(article, prepared=None):
    """Erstellt automatisch ein Social-Media-Vorschaubild."""

    from PIL import Image, ImageOps

    cover = article.get('cover') or ''

    if not isinstance(cover, str) or not cover.startswith('/uploads/'):
        return cover

    if '..' in cover or '\\' in cover:
        return ''

    source = ROOT / 'public' / cover.lstrip('/')

    if not source.is_file():
        print('Social-Vorschau: Bild nicht gefunden:', cover)
        return cover

    filename = article['slug'] + '.jpg'
    target_dir = DIST / 'social'
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / filename

    try:
        with (Image.open(source) if prepared is None
              else nullcontext(prepared)) as original:
            if prepared is None:
                original = ImageOps.exif_transpose(original)
            original = original.convert('RGB')

            # Ausschliesslich das Vorschaubild zuschneiden.
            # Das Bild im Artikel bleibt unveraendert.
            preview = ImageOps.fit(
                original,
                (1200, 630),
                method=Image.Resampling.LANCZOS
            )

            # Dateigroesse moeglichst klein halten.
            for quality in (82, 75, 68, 60):
                preview.save(
                    target,
                    'JPEG',
                    quality=quality,
                    optimize=True
                )

                if target.stat().st_size <= 300_000:
                    break

        return '/social/' + filename

    except (OSError, ValueError) as error:
        print('Social-Vorschau fehlgeschlagen:', error)
        return cover


def prepare_article_images_uncached(articles):
    from concurrent.futures import ThreadPoolExecutor
    from time import perf_counter
    import hashlib

    start = perf_counter()
    groups = {}
    seen = set()

    for article in articles:
        image_path = article.get('cover') or ''

        if not isinstance(image_path, str):
            continue

        if not image_path.startswith('/uploads/'):
            continue

        if '..' in image_path or '\\' in image_path:
            continue

        if image_path in seen:
            continue

        seen.add(image_path)

        source = ROOT / 'public' / image_path.lstrip('/')

        if not source.is_file():
            continue

        try:
            image_hash = hashlib.sha256(
                source.read_bytes()
            ).hexdigest()
        except OSError:
            continue

        groups.setdefault(image_hash, []).append(image_path)

    def prepare_group(paths):
        for image_path in paths:
            create_responsive_previews(image_path)
            create_google_article_images({
                'cover': image_path
            })

    print(
        'Parallele Bildverarbeitung gestartet:',
        len(seen),
        'Bildpfade',
        flush=True
    )

    try:
        with ThreadPoolExecutor(max_workers=4) as executor:
            list(executor.map(
                prepare_group,
                groups.values()
            ))
    except Exception as error:
        print(
            'Parallele Bildverarbeitung:',
            error
        )

    print(
        'Parallele Bildverarbeitung abgeschlossen:',
        round(perf_counter() - start, 2),
        'Sekunden',
        flush=True
    )


SOCIAL_PREVIEW_CACHE = {}


def prepare_article_images(articles):
    """Prepare all article image variants locally, without network requests."""
    from concurrent.futures import ThreadPoolExecutor
    from time import perf_counter
    from PIL import Image, ImageOps
    import hashlib

    start = perf_counter()
    SOCIAL_PREVIEW_CACHE.clear()
    by_path = {}
    groups = {}

    for article in articles:
        image_path = article.get('cover') or ''
        if not isinstance(image_path, str):
            continue
        if not image_path.startswith('/uploads/'):
            continue
        if '..' in image_path or '\\' in image_path:
            continue
        by_path.setdefault(image_path, []).append(article)

    for image_path, entries in by_path.items():
        source = ROOT / 'public' / image_path.lstrip('/')
        if not source.is_file():
            continue
        try:
            image_hash = hashlib.sha256(source.read_bytes()).hexdigest()
        except OSError:
            continue
        groups.setdefault(image_hash, []).append((image_path, source, entries))

    def prepare_group(group):
        image_hash, items = group
        # Equal source bytes share Google filenames; keep them in one worker.
        for image_path, source, entries in items:
            try:
                with Image.open(source) as original:
                    if getattr(original, 'is_animated', False):
                        # Leave existing first-frame and animation behavior intact.
                        continue
                    with ImageOps.exif_transpose(original) as prepared:
                        create_responsive_previews(image_path, prepared=prepared)
                        create_google_article_images(
                            entries[0], prepared=prepared, image_hash=image_hash
                        )
                        for article in entries:
                            SOCIAL_PREVIEW_CACHE[article['slug']] = (
                                create_social_preview(article, prepared=prepared)
                            )
            except Exception as error:
                print('Gemeinsame Bildverarbeitung fehlgeschlagen:',
                      image_path, error, flush=True)
                # Missing entries are generated by the normal functions later.

    print('Gemeinsame Bildverarbeitung gestartet:', len(by_path),
          'Bildpfade', flush=True)
    try:
        with ThreadPoolExecutor(max_workers=4) as executor:
            list(executor.map(prepare_group, groups.items()))
    except Exception as error:
        print('Gemeinsame Bildverarbeitung:', error, flush=True)
        prepare_article_images_uncached(articles)

    print('Gemeinsame Bildverarbeitung abgeschlossen:',
          round(perf_counter() - start, 2), 'Sekunden;',
          len(SOCIAL_PREVIEW_CACHE), 'Social-Vorschaubilder vorbereitet',
          flush=True)


def main():
    if DIST.exists():shutil.rmtree(DIST)
    shutil.copytree(ROOT/'assets',DIST/'assets')
    if (ROOT/'public').exists():shutil.copytree(ROOT/'public',DIST,dirs_exist_ok=True)
    articles=[];used=set()
    for file in ARTICLES.glob('*.json'):
        data=json.loads(file.read_text(encoding='utf-8'))
        if not data.get('published',False):continue
        if not data.get('title'):continue
        data['category']=data.get('category','Stadtleben')
        data['slug']=slug(file.stem)

        data['_modified'] = detect_article_modified(
            file,
            data
        )

        if data['slug'] in used:raise ValueError('Duplicate article slug: '+data['slug'])
        used.add(data['slug']);articles.append(data)
    articles.sort(key=lambda a:(str(a.get('date','')),a['slug']),reverse=True)

    prepare_article_images(articles)

    ads = []
    BREAKING_ARTICLES.clear()
    BREAKING_ARTICLES.extend(
        article for article in articles
        if article.get('breaking') is True
    )
    # Aktuelle Hinweise aus PagesCMS einlesen
    INFO_ITEMS.clear()
    info_folder = ROOT / 'content' / 'notifications'

    if info_folder.exists():
        for file in sorted(info_folder.glob('*.json')):
            try:
                info = json.loads(
                    file.read_text(encoding='utf-8')
                )
            except (ValueError, OSError):
                continue

            if not isinstance(info, dict):
                continue

            if (
                info.get('active') is True
                and str(info.get('text') or '').strip()
            ):
                INFO_ITEMS.append(info)
    if ADS.exists():
        for file in ADS.glob('*.json'):
            data = json.loads(
                file.read_text(encoding='utf-8')
            )
            ads.append(data)

    companies = []

    if COMPANIES.exists():
        for file in COMPANIES.glob('*.json'):
            data = json.loads(
                file.read_text(encoding='utf-8')
            )

            if not data.get('published', False):
                continue

            if not data.get('title'):
                continue

            data['slug'] = slug(file.stem)
            companies.append(data)

    # Unternehmensvorstellungen: neueste zuerst
    companies.sort(
        key=lambda company: (
            str(company.get('date') or ''),
            company['slug']
        ),
        reverse=True
    )

    print(f'Unternehmensvorstellungen eingelesen: {len(companies)}')


    print(f'Werbeanzeigen eingelesen: {len(ads)}')
    check_ad_bookings(ads)
    today = datetime.datetime.now(ZoneInfo('Europe/Berlin')).date().isoformat()
    for placement in ('Sidebar-1', 'Sidebar-2', 'Sidebar-3'):
        selected = select_ads(ads, placement, today)
        SIDEBAR_AD_HTML[placement] = (
            render_ad(selected[0]) if selected else ''
        )
    footer_ads = select_ads(ads, 'Footer-Banner', today)
    BOTTOM_AD_HTML['content'] = (
        render_ad(footer_ads[0]) if footer_ads else ''
    )
    premium_ads = select_ads(ads, 'Premium-Startseite', today)
    premium_html = render_ad(premium_ads[0]) if premium_ads else ''
    standard_ads = select_ads(ads, 'Standard-Startseite', today)[:3]
    
    # Nachrichten und Unternehmensvorstellungen
    # für die Startseite zusammenführen
    homepage_entries = [
        article for article in articles
        if article.get('show_on_home', True) is not False
    ]

    for company in companies:
        if company.get('show_on_home', True) is False:
            continue

        company_entry = dict(company)
        company_entry['is_company'] = True

        homepage_entries.append(company_entry)

    # Neueste Beiträge zuerst
    homepage_entries.sort(
        key=lambda entry: (
            str(entry.get('date') or ''),
            entry['slug']
        ),
        reverse=True
    )


    write(pathlib.Path('index.html'),base('Wipperfürth aktuell','Aktuelle Nachrichten, Stadtleben und Hintergründe aus Wipperfürth.',listing('Stadtleben','',homepage_entries,True,premium_ad=premium_html,standard_ads=standard_ads)
,canonical='/'))
    write(
        pathlib.Path('veranstaltungskalender') / 'index.html',
        base(
            'Veranstaltungskalender',
            'Alle bevorstehenden Veranstaltungen in Wipperfürth.',
            '<main class="wrap">' + event_calendar(full=True) + '</main>',
            canonical='/veranstaltungskalender/'
        )
    )
    RUBRIK_BESCHREIBUNGEN = {
        'Stadtleben': 'Was Wipperfürth bewegt – Menschen, Alltag und Geschichten aus unserer Stadt.',
        'Blaulicht': 'Polizei, Feuerwehr und Rettungsdienste – aktuelle Einsätze und Entwicklungen.',
        'Verkehr': 'Baustellen, Sperrungen und Mobilität – was auf unseren Straßen wichtig ist.',
        'Politik': 'Entscheidungen, Debatten und Hintergründe aus der Wipperfürther Kommunalpolitik.',
        'Wirtschaft': 'Unternehmen, Arbeitsplätze und wirtschaftliche Entwicklungen vor Ort.',
        'Veranstaltungen': 'Feste, Märkte, Kultur und Termine – das ist los in Wipperfürth.',
        'Sport': 'Vereine, Wettkämpfe und Erfolge – die Wipperfürther Sportwelt im Blick.',
        'Stadtgeschichte': 'Historische Orte, spannende Ereignisse und Geschichten aus vergangenen Zeiten.'
        }
    RUBRIK_BESCHREIBUNGEN.update({
        'Wetter': 'Wetterentwicklungen, Prognosen und Warnungen.',
        'Natur & Umwelt': 'Natur, Tierwelt, Klima und Umweltschutz.',
        'Bildung & Schule': 'Schulen, Ausbildung und Bildungsthemen.',
        'Vereine & Ehrenamt': 'Vereinsleben und freiwilliges Engagement.',
        'Kirche & Religion': 'Kirchliches Leben, Glauben, Religionsgemeinschaften und Gottesdienste in Wipperfürth.',
        'Kultur': 'Kunst, Musik, Theater und kulturelles Leben.',
        'Bergisches Land': 'Nachrichten und Geschichten aus der Region.',
        'Panorama': 'Nachrichten und Geschichten über Wipperfürth hinaus.',
        'Wissenschaft & Forschung': 'Wissenschaftliche Erkenntnisse und Forschung.',
        'Digitales & Technik': 'Digitalisierung, Internet, KI und Technik.',
        'Gesundheit': 'Medizin, Prävention und Gesundheitswissen.',
        'Verbraucher & Finanzen': 'Verbraucherrechte, Geld und Finanzen.',
        'Familie & Alltag': 'Familie, Erziehung und Alltagsthemen.',
        'Haus & Garten': 'Wohnen, Haushalt und Gartenpflege.',
        'Freizeit & Reisen': 'Freizeitideen, Reiseziele und Ausflüge.',
        'Essen & Trinken': 'Ernährung, Lebensmittel und Genuss.',
    })
    for cat in CATEGORIES:
        selected=[a for a in articles if cat in article_categories(a)]
        sponsor_ads = select_ads(ads, 'Rubrikensponsor', today, category=cat)
        sponsor_html = render_ad(sponsor_ads[0]) if sponsor_ads else ''
        write(pathlib.Path('rubrik')/slug(cat)/'index.html',base(cat,'Nachrichten und Informationen aus der Rubrik '+cat,
listing(
    cat,
    RUBRIK_BESCHREIBUNGEN.get(cat, 'Nachrichten aus Wipperfürth.'),
    selected,
    premium_ad=sponsor_html
)
,active=cat,canonical='/rubrik/'+slug(cat)+'/'))
    for a in articles:
        article=f'''<main class="wrap layout"><article class="article">{category_badges(a)}<h1>{esc(a['title'])}</h1>{article_byline(a)}<p class="article-lead">{esc(a.get('summary',''))}</p>
{cover(a, show_credit=True)}
<div class="article-content">{md(a.get('body',''))}</div>{source_notice(a)}{ai_notice(a)}{share_buttons(a)}{related_articles(a, articles)}<p><a class="button" href="/">← Zurück zur Startseite</a></p></article>{sidebar()}</main>'''
        
        article = article + news_article_jsonld(a)
        if a['slug'] in SOCIAL_PREVIEW_CACHE:
            social_preview = SOCIAL_PREVIEW_CACHE[a['slug']]
        else:
            social_preview = create_social_preview(a)

        write(
            pathlib.Path('artikel') / a['slug'] / 'index.html',
            base(
                a['title'],
                a.get('summary', ''),
                article,
                active=article_categories(a)[0],
                canonical='/artikel/' + a['slug'] + '/',
                article=True,
                image=social_preview
            )
        )
    
    for company in companies:
        company_title = esc(company.get('title', ''))
        company_name = esc(company.get('company', ''))
        company_category = esc(company.get('category', ''))
        company_summary = esc(company.get('summary', ''))
        company_body = md(company.get('body', ''))

        company_image = company.get('cover') or ''
        company_image_html = ''

        if (
            isinstance(company_image, str)
            and company_image.startswith('/uploads/')
            and '..' not in company_image
        ):
            image_alt = esc(
                company.get('image_alt') or company.get('title', '')
            )
            image_credit = esc(company.get('image_credit') or '')

            company_image_html = (
                '<figure class="article-figure">'
                '<img class="company-detail-image" loading="lazy" src="'
                + esc(company_image)
                + '" alt="' + image_alt + '">'
                + (
                    '<figcaption class="image-credit">Foto: '
                    + image_credit + '</figcaption>'
                    if image_credit else ''
                )
                + '</figure>'
            )

        company_url = safe_ad_url(company.get('website'))
        company_link = ''

        if company_url:
            company_link = (
                '<p><a class="button" href="' + esc(company_url)
                + '" target="_blank" rel="sponsored noopener noreferrer">'
                'Unternehmenswebsite besuchen</a></p>'
            )

        company_html = (
            '<main class="wrap layout">'
            '<article class="article company-detail">'
            '<div class="category-pills">'
            '<span class="article-advertisement-label">Anzeige</span>'
            '<span class="pill">Unternehmen</span>'
            '</div>'
            '<h1>' + company_title + '</h1>'
            '<p class="article-lead">' + company_summary + '</p>'
            + company_image_html
            + '<div class="article-content">'
            + company_body
            + company_link
            + '</div>'
            + ai_notice(company, is_ad=True)
            + '</article>'
            + sidebar()
            + '</main>'
        )

        write(
            pathlib.Path('unternehmen') / company['slug'] / 'index.html',
            base(
                company.get('title', ''),
                company.get('summary', ''),
                company_html,
                canonical='/unternehmen/' + company['slug'] + '/'
            )
        )
    # Oeffentliche Vorstellung der Redaktion
    redaktion_html = '''
    <main class="legal">

      <h1>Unsere Redaktion</h1>

      <p class="article-lead">
        Lokal. Unabhängig. Informiert.
        Wir berichten über das, was Wipperfürth bewegt.
      </p>

      <h2>Wer hinter Wipperfürth aktuell steht</h2>

      <p>
        Wipperfürth aktuell ist ein unabhängiges,
        nichtamtliches lokales Nachrichtenportal
        für Wipperfürth und die umliegende Region.
        Unser Angebot richtet sich an Menschen,
        die sich über das Geschehen vor Ort
        informieren möchten.
      </p>

      <h2>Redaktionelle Verantwortung</h2>

      <p>
        <strong>Christian Andres</strong><br>
        Redaktionell verantwortlich gemäß
        § 18 Abs. 2 Medienstaatsvertrag (MStV)
      </p>

      <p>
        Die Verantwortung für die Veröffentlichung
        unserer redaktionellen Inhalte liegt
        bei Wipperfürth aktuell. Die vollständigen
        Angaben zum Betreiber und zur redaktionellen
        Verantwortlichkeit finden Sie in unserem
        <a href="/impressum/">Impressum</a>.
      </p>

      <h2>Unser journalistisches Selbstverständnis</h2>

      <p>
        Unser Ziel ist eine verständliche,
        sachliche und nachvollziehbare
        Berichterstattung über lokale Ereignisse,
        kommunalpolitische Entwicklungen,
        gesellschaftliche Themen und das
        öffentliche Leben in Wipperfürth.
      </p>

      <p>
        Wir orientieren uns an journalistischen
        Grundsätzen wie Sorgfalt, Transparenz,
        Wahrhaftigkeit und der Unterscheidung
        zwischen redaktionellen Informationen
        und werblichen Inhalten.
      </p>

      <h2>Recherche und Informationsquellen</h2>

      <p>
        Grundlage unserer Berichterstattung können
        unter anderem öffentlich zugängliche
        Dokumente, kommunale Sitzungsunterlagen,
        behördliche Mitteilungen, Informationen
        von Vereinen und Institutionen sowie
        Hinweise aus der Bevölkerung sein.
      </p>

      <p>
        Wir streben eine eigenständige journalistische
        Aufbereitung der Informationen an.
        Soweit Quellen in unseren Beiträgen
        angegeben werden, sollen diese eine
        nachvollziehbare Einordnung der
        berichteten Inhalte ermöglichen.
      </p>

      <h2>Autorenangaben</h2>

      <p>
        Die Autorenangabe
        „Redaktion Wipperfürth aktuell“
        kennzeichnet Beiträge, die der Redaktion
        unseres Nachrichtenportals zugeordnet sind.
        Sie ist keine Aussage darüber, dass sämtliche
        Informationen durch persönliche Beobachtungen
        vor Ort gewonnen wurden.
      </p>

      <h2>Umgang mit künstlicher Intelligenz</h2>

      <p>
        Bei der Erstellung und Aufbereitung
        redaktioneller Inhalte können Werkzeuge
        künstlicher Intelligenz eingesetzt werden.
      </p>

      <p>
        Angaben zum jeweiligen KI-Einsatz und zum
        Stand der redaktionellen Prüfung erfolgen
        im Rahmen unserer vorgesehenen
        Kennzeichnung direkt am Beitrag.
        Die Verantwortung für veröffentlichte
        Inhalte verbleibt beim Herausgeber
        des Nachrichtenportals.
      </p>

      <h2>Trennung von Werbung und Redaktion</h2>

      <p>
        Wipperfürth aktuell bietet Unternehmen
        verschiedene Werbemöglichkeiten an.
        Werbeanzeigen, bezahlte
        Unternehmensvorstellungen und sonstige
        werbliche Beiträge werden entsprechend
        gekennzeichnet.
      </p>

      <p>
        Werbung soll für unsere Leserinnen und
        Leser eindeutig von redaktionellen
        Nachrichten unterscheidbar sein.
      </p>

      <h2>Korrekturen und Beschwerden</h2>

      <p>
        Trotz sorgfältiger Arbeit können
        Fehler entstehen. Hinweise auf mögliche
        sachliche Unrichtigkeiten nehmen wir
        entgegen und prüfen sie.
      </p>

      <p>
        Sollte eine Korrektur erforderlich sein,
        wird der betreffende Beitrag entsprechend
        angepasst.
      </p>

      <h2>Kontakt zur Redaktion</h2>

      <p>
        Sie haben einen Nachrichtenhinweis,
        eine Frage, eine Anregung oder einen
        Korrekturhinweis?
        Kontaktieren Sie uns gerne.
      </p>

      <p>
        E-Mail:
        <a href="mailto:info@wipp-aktuell.de">
          info@wipp-aktuell.de
        </a>
      </p>

      <p>
        <a class="button" href="/kontakt/">
          Zum Kontaktformular
        </a>
      </p>

      <h2>Weitere Informationen</h2>

      <ul>
        <li><a href="/ueber-uns/">Über uns</a></li>
        <li><a href="/impressum/">Impressum</a></li>
        <li><a href="/datenschutz/">Datenschutzerklärung</a></li>
      </ul>

    </main>
    '''

    redaktion_schema = {
        '@context': 'https://schema.org',
        '@type': 'ProfilePage',
        '@id': 'https://wipp-aktuell.de/unsere-redaktion/#webpage',
        'url': 'https://wipp-aktuell.de/unsere-redaktion/',
        'name': 'Unsere Redaktion',
        'mainEntity': {
            '@type': 'Organization',
            '@id': 'https://wipp-aktuell.de/unsere-redaktion/#redaktion',
            'name': 'Redaktion Wipperfürth aktuell',
            'url': 'https://wipp-aktuell.de/unsere-redaktion/',
            'parentOrganization': {
                '@type': 'Organization',
                '@id': 'https://wipp-aktuell.de/#organization',
                'name': 'Wipperfürth aktuell',
                'url': 'https://wipp-aktuell.de/'
            }
        }
    }

    redaktion_html += (
        '<script type="application/ld+json">'
        + json.dumps(
            redaktion_schema,
            ensure_ascii=False
        ).replace('<', '\\u003c')
        + '</script>'
    )

    write(
        pathlib.Path('unsere-redaktion') / 'index.html',
        base(
            'Unsere Redaktion',
            'Informationen über die Redaktion von '
            'Wipperfürth aktuell, ihre Verantwortung '
            'und journalistischen Grundsätze.',
            redaktion_html,
            canonical='/unsere-redaktion/'
        )
    )


    # Öffentliche Informationsseite über Wipperfürth aktuell
    ueber_uns_html = '''
    <main class="legal">
      <h1>Über Wipperfürth aktuell</h1>

      <p>
        <strong>Lokal. Unabhängig. Informiert.</strong>
      </p>

      <p>
        Wipperfürth aktuell ist ein unabhängiges, nichtamtliches
        Nachrichtenportal für Wipperfürth und die Umgebung.
        Unser Ziel ist es, über aktuelle Ereignisse,
        Entwicklungen und Themen zu informieren, die für
        die Menschen vor Ort von Bedeutung sind.
      </p>

      <h2>Unsere Themen</h2>

      <p>
        Wir berichten unter anderem über Stadtleben,
        Kommunalpolitik, Verkehr, Wirtschaft,
        Veranstaltungen, Sport, Vereine und Stadtgeschichte.
        Auch Meldungen von Polizei und Rettungsdiensten
        gehören zu unserem Nachrichtenangebot.
      </p>

      <h2>Quellen und redaktionelle Arbeit</h2>

      <p>
        Unsere Beiträge entstehen auf Grundlage
        unterschiedlicher Informationsquellen.
        Dazu können insbesondere Mitteilungen von Behörden,
        öffentlichen Einrichtungen, Vereinen,
        Unternehmen und Veranstaltern sowie öffentlich
        zugängliche Dokumente gehören.
      </p>

      <p>
        Wir legen Wert auf eine nachvollziehbare
        Quellenbasis und eine eigenständige journalistische
        Darstellung. Soweit Quellen in Beiträgen angegeben
        werden, können Leser die Herkunft der Informationen
        nachvollziehen.
      </p>

      <p>
        Trotz sorgfältiger Arbeit können Fehler auftreten.
        Hinweise auf mögliche Unrichtigkeiten nehmen
        wir entgegen und prüfen sie.
      </p>

      <h2>Umgang mit künstlicher Intelligenz</h2>

      <p>
        Bei der Erstellung von Inhalten können Werkzeuge
        der künstlichen Intelligenz eingesetzt werden.
        Der jeweilige KI-Einsatz wird, soweit vorgesehen,
        direkt am betreffenden Beitrag kenntlich gemacht.
        Dabei unterscheiden wir zwischen KI-unterstützten
        und KI-generierten Inhalten sowie dem angegebenen
        Stand der redaktionellen Prüfung.
      </p>

      <p>
        KI-generierte Symbolbilder werden als solche
        gekennzeichnet.
      </p>

      <h2>Werbung und redaktionelle Inhalte</h2>

      <p>
        Zur Finanzierung unseres Nachrichtenangebots
        bieten wir Werbemöglichkeiten für Unternehmen an.
        Bezahlte Unternehmensvorstellungen und sonstige
        Werbeinhalte werden als Anzeige gekennzeichnet.
        Sie sollen für Leser eindeutig von der
        redaktionellen Berichterstattung unterscheidbar sein.
      </p>

      <h2>Hinweise, Fragen und Korrekturen</h2>

      <p>
        Sie haben einen Hinweis auf ein wichtiges Ereignis,
        möchten auf einen möglichen Fehler aufmerksam machen
        oder eine Veranstaltung mitteilen?
      </p>

      <p>
        Schreiben Sie uns gerne an
        <a href="mailto:info@wipp-aktuell.de">
          info@wipp-aktuell.de
        </a>.
      </p>

      <h2>Verantwortung und Kontakt</h2>

      <p>
        Angaben zum Betreiber und zur redaktionell
        verantwortlichen Person finden Sie in unserem
        <a href="/impressum/">Impressum</a>.
        Informationen zum Umgang mit personenbezogenen Daten
        enthält unsere
        <a href="/datenschutz/">Datenschutzerklärung</a>.
      </p>
    </main>
    '''

    write(
        pathlib.Path('ueber-uns') / 'index.html',
        base(
            'Über uns',
            'Informationen über Wipperfürth aktuell, '
            'unsere Themen, Quellen und redaktionellen Grundsätze.',
            ueber_uns_html,
            canonical='/ueber-uns/'
        )
    )
    write(pathlib.Path('redaktion')/'index.html',base('Redaktion','Geschützter Redaktionszugang', '''<main class="legal"><h1>Redaktionsbereich</h1><p>Beiträge werden über Pages CMS geschrieben, bearbeitet und veröffentlicht. Der Login erfolgt sicher mit deinem GitHub-Konto.</p><p><a class="button" href="https://app.pagescms.org/" rel="noopener noreferrer" target="_blank">Zum Redaktionsbereich ↗</a></p><p><strong>Hinweis:</strong> Der Redaktionsbereich liegt bei Pages CMS und nicht auf dieser Website. Nur berechtigte GitHub-Konten können Inhalte bearbeiten.</p></main>''',canonical='/redaktion/'))
    
    company_cards = []

    for company in sorted(
        companies,
        key=lambda c: str(c.get('company') or '').strip().casefold()
        .replace('ä', 'a').replace('ö', 'o').replace('ü', 'u')
    ):
        title = esc(company.get('title', ''))
        name = esc(company.get('company', ''))
        category = esc(company.get('category', ''))
        summary = esc(company.get('summary', ''))
        url = '/unternehmen/' + company['slug'] + '/'

        image_html = ''
        image = company.get('cover') or ''

        if (
            isinstance(image, str)
            and image.startswith('/uploads/')
            and '..' not in image
        ):
            image_html = (
                '<img loading="lazy" src="' + esc(image)
                + '" alt="' + esc(company.get('image_alt') or title)
                + '">'
            )

        company_cards.append(
            '<a class="company-card" href="' + esc(url) + '">'
            '<div class="company-card-label">Anzeige</div>'
            + image_html
            + '<div class="company-card-content">'
            + '<small>' + category + '</small>'
            + '<h2>' + title + '</h2>'
            + '<strong>' + name + '</strong>'
            + '<p>' + summary + '</p>'
            + '</div></a>'
        )

    company_overview = (
        '<div class="hero hero-unternehmen"><div class="wrap">'
        '<div class="eyebrow">Wipperfürth aktuell</div>'
        '<h1>Unternehmen</h1>'
        '<p>Lokale Betriebe entdecken – ihre Angebote, Ideen und Geschichten kennenlernen.</p>'
        '</div></div>'
        '<main class="wrap">'
        '<section class="company-overview">'
        '<p class="article-lead">'

        'Bezahlte Unternehmensvorstellungen aus Wipperfürth '
        'und Umgebung. Alle Einträge sind Werbung.'
        '</p>'
        '<div class="company-grid">'
        + (
            ''.join(company_cards)
            if company_cards
            else '<p>Derzeit sind keine Unternehmensvorstellungen veröffentlicht.</p>'
        )
        + '</div></section></main>'
    )

    write(
        pathlib.Path('unternehmen') / 'index.html',
        base(
            'Unternehmen aus Wipperfürth',
            'Bezahlte Unternehmensvorstellungen aus Wipperfürth.',
            company_overview,
            canonical='/unternehmen/'
        )
    )


    
    # Werbeseite – die Beispiele sind fest hinterlegt und unabhängig von laufenden Buchungen.
    def werbeanfrage(formatname):
        betreff = quote('Werbeanfrage: ' + formatname, safe='')
        return 'mailto:info@wipp-aktuell.de?subject=' + betreff

    def werbebeispiel(key, titel, beschreibung, mobil=False):
        def ansicht(datei, geraet, klasse):
            url = '/mediadaten/' + datei + '.webp?v=20261228-2'
            return f'''
              <a class="wp-bild {klasse}" href="{url}" target="_blank"
                 rel="noopener" aria-label="{esc(titel)} – {geraet} in neuem Tab vergrößern">
                <img src="{url}" alt="{esc(beschreibung)}"
                     loading="lazy" decoding="async">
                <span aria-hidden="true">Vergrößern ↗</span>
              </a>'''

        desktop = ansicht(key, "Desktop-Ansicht" if mobil else "Beispiel", "wp-desktop")
        if not mobil:
            return f'<div class="wp-vorschau">{desktop}</div>'

        return f'''
          <div class="wp-vorschau wp-wechsel" role="group"
               aria-label="Ansicht für {esc(titel)} auswählen">
            <input id="{key}-pc" type="radio" name="ansicht-{key}" checked>
            <label for="{key}-pc">Desktop</label>
            <input id="{key}-mobil" type="radio" name="ansicht-{key}" class="wp-mobilwahl">
            <label for="{key}-mobil">Smartphone</label>
            {desktop}
            {ansicht(key + '-mobil', 'Smartphone-Ansicht', 'wp-mobil')}
          </div>'''

    def formatkarte(key, titel, text, masse, mobil=False):
        return f'''
          <article class="wp-karte">
            {werbebeispiel(key, titel, 'Musteranzeige einer Fotoschule. ' + text, mobil)}
            <div class="wp-inhalt">
              <h3>{esc(titel)}</h3>
              <p>{esc(text)}</p>
              <p class="wp-masse">Empfohlen · {esc(masse)}</p>
              <a class="wp-link" href="{werbeanfrage(titel)}"
                 aria-label="{esc(titel)} per E-Mail anfragen">Per E-Mail anfragen →</a>
            </div>
          </article>'''

    werbung_css = '''
.wp-portfolio{--ink:#112f46;--accent:#205d83;color:var(--ink);padding-block:30px 48px;line-height:1.55}
.wp-portfolio *{box-sizing:border-box}
.wp-portfolio .wp-einstieg,.wp-portfolio .wp-story{display:flex;align-items:center;justify-content:space-between;gap:24px;flex-wrap:wrap}
.wp-portfolio .wp-einstieg>div,.wp-portfolio .wp-story>div{flex:1 1 540px}
.wp-portfolio :is(h2,h3,p){margin:0 0 .65em}
.wp-portfolio .werbung-gruppe,.wp-portfolio .wp-breit,.wp-portfolio .wp-kontakt,.wp-portfolio .wp-story{margin:34px 0 0}
.wp-portfolio .company-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:20px;margin-top:18px}
.wp-portfolio .wp-karte{min-width:0;background:white;display:flex;flex-direction:column;border:1px solid #d5e0e7;border-radius:12px;overflow:hidden}
.wp-portfolio .wp-vorschau{background:#e8eff4;padding:14px;position:relative;text-align:center;min-width:0}
.wp-portfolio .wp-wechsel input{position:absolute;width:1px;height:1px;opacity:0}
.wp-portfolio .wp-wechsel label{display:inline-block;font-size:14px;font-weight:700;padding:7px 10px;margin-bottom:12px;border-radius:6px;cursor:pointer;color:var(--ink)}
.wp-portfolio .wp-wechsel input:checked+label{background:var(--accent);color:white}
.wp-portfolio .wp-wechsel input:focus-visible+label,.wp-portfolio .wp-bild:focus-visible{outline:3px solid #c06409;outline-offset:2px}
.wp-portfolio a.wp-bild{display:block;color:var(--accent);font-weight:bold;text-decoration:none;font-size:14px}
.wp-portfolio a.wp-bild img{display:block;width:100%;height:auto;max-height:360px;object-fit:contain;margin:0 auto 9px;border-radius:5px}
.wp-portfolio .wp-wechsel .wp-mobil,.wp-portfolio .wp-mobilwahl:checked~.wp-desktop{display:none}
.wp-portfolio .wp-mobilwahl:checked~.wp-mobil{display:block}
.wp-portfolio .wp-inhalt{padding:20px;display:flex;align-items:flex-start;flex-direction:column;flex:1;min-width:0}
.wp-portfolio .wp-masse{font-size:.92em;color:#455f72;margin-top:auto;padding-top:12px}
.wp-portfolio .wp-link{font-weight:bold;color:var(--accent)}
.wp-portfolio .wp-breit{display:grid;grid-template-columns:1.2fr 1fr;align-items:stretch}
.wp-portfolio .wp-breit .wp-vorschau{align-content:center}
.wp-portfolio .wp-breit .wp-inhalt{justify-content:center}
.wp-portfolio .wp-breit .wp-masse{margin-top:0}
.wp-portfolio .wp-story,.wp-portfolio .wp-kontakt{background:#e8eff4;border-radius:12px;padding:24px}
.wp-portfolio .button{max-width:100%;white-space:normal;overflow-wrap:anywhere}
.wp-portfolio .werbung-illustration-label{font-size:13px;font-weight:800;letter-spacing:.08em;color:var(--accent);margin-bottom:8px}
@media(max-width:940px){.wp-portfolio .company-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(max-width:720px){.wp-portfolio .company-grid,.wp-portfolio .wp-breit{grid-template-columns:minmax(0,1fr)}.wp-portfolio .wp-inhalt,.wp-portfolio .wp-story,.wp-portfolio .wp-kontakt{padding:16px}.wp-portfolio .wp-wechsel label{padding:7px}}
'''
    werbung_html = f'''
    <div class="hero hero-werbung wp-titel">
      <div class="wrap">
        <div class="eyebrow">Wipperfürth aktuell</div>
        <h1>Werbung schalten</h1>
        <p>Erreichen Sie Menschen in Wipperfürth und Umgebung auf unserer Website, auf Instagram und auf Facebook.</p>
      </div>
    </div>
    <main class="wrap wp-portfolio">
      <div class="wp-einstieg">
        <div>
          <h2>Wo erscheint Ihre Werbung?</h2>
          <p>Die Musteranzeigen einer fiktiven Fotoschule zeigen die Werbeplätze auf wipp-aktuell.de.
             Klicken Sie auf ein Bild, um es zu vergrößern.</p>
        </div>
        <a class="button" href="/downloads/werbeportfolio-wipperfuerth-aktuell.pdf?v=20261228"
           download="werbeportfolio-wipperfuerth-aktuell.pdf">Werbeportfolio als PDF herunterladen ↓</a>
      </div>

      <section class="werbung-gruppe">
        <h2>Startseite und Rubriken</h2>
        <div class="company-grid">
          {formatkarte('premium', 'Premium-Banner',
                       'Direkt unter dem Stadtbild auf der Startseite, über den neuesten Nachrichten. Ihr Banner nutzt die gesamte Inhaltsbreite.',
                       '1600 × 500 px', mobil=True)}
          {formatkarte('standard', 'Standard-Anzeige',
                       'Zwischen den Meldungen auf der Startseite. Am Computer erstreckt sich die Anzeige über beide Nachrichtenspalten.',
                       '1200 × 450 px', mobil=True)}
          {formatkarte('rubrik', 'Rubrikensponsoring',
                       'Unter dem Titelbild Ihrer Wunschrubrik und vor dem ersten Beitrag. Wählen Sie zum Beispiel Stadtleben, Sport oder Wirtschaft.',
                       '1600 × 500 px', mobil=True)}
        </div>
      </section>

      <section class="werbung-gruppe">
        <h2>Drei Plätze in der Seitenleiste</h2>
        <p class="wp-erklaerung">Jeder Platz ist einzeln buchbar. Auf der Startseite, in den Nachrichtenrubriken und in Artikeln
           stehen die drei Plätze rechts untereinander. Auf dem Smartphone folgen sie unterhalb des Hauptinhalts.</p>
        <div class="company-grid wp-seite">
          {formatkarte('sidebar-1', 'Sidebar 1',
                       'Unter dem Veranstaltungskalender und direkt vor dem Bereich „Auf Social Media“.', '600 × 500 px')}
          {formatkarte('sidebar-2', 'Sidebar 2',
                       'Unter den Links zu Instagram und Facebook, oberhalb von „Unsere Rubriken“.', '600 × 500 px')}
          {formatkarte('sidebar-3', 'Sidebar 3',
                       'Unter der Rubrikenübersicht, vor dem Hinweisfeld für Nachrichten an die Redaktion.', '600 × 500 px')}
        </div>
      </section>

      <section class="wp-breit wp-karte">
        {werbebeispiel('footer', 'Footer-Banner', 'Gutscheinmotiv über der Fußzeile der Startseite.', mobil=True)}
        <div class="wp-inhalt">
          <span class="werbung-illustration-label">AM SEITENENDE</span>
          <h2>Footer-Banner</h2>
          <p>Ihr Banner erscheint über die gesamte Inhaltsbreite direkt vor der dunkelblauen Fußzeile
             der Startseite, der Nachrichtenrubriken und der Artikelseiten.</p>
          <p>Die Seiten „Unternehmen“ und „Werbung schalten“ sowie Rechtstexte sind ausgenommen.</p>
          <p class="wp-masse">Empfohlen · 1600 × 500 px</p>
          <a class="button" href="{werbeanfrage('Footer-Banner')}">Footer-Banner anfragen</a>
        </div>
      </section>

      <section class="werbung-gruppe">
        <h2>Website und Social Media</h2>
        <article class="wp-breit wp-karte">
          {werbebeispiel('nachricht', 'Nachricht als Anzeige', 'Rechts neben einer lokalen Meldung steht die als Anzeige gekennzeichnete Vorschau zum Fotokurs.')}
          <div class="wp-inhalt">
            <span class="werbung-illustration-label">DAS KOMPLETTPAKET</span>
            <h3>Nachricht als Anzeige</h3>
            <p>Sie eröffnen ein Geschäft oder stellen ein neues Angebot vor?
               Ihre Nachricht erscheint als gekennzeichnete Anzeige auf mehreren Kanälen.</p>
            <ul>
              <li>Ein eigener Artikel mit Titelbild und Text auf wipp-aktuell.de</li>
              <li>Eine Vorschau mit Link zum Artikel auf der Startseite</li>
              <li>Je ein Beitrag auf Instagram und Facebook</li>
              <li>Eine ergänzende Instagram-Story</li>
            </ul>
            <p class="wp-masse">Empfohlenes Titelbild · 1200 × 675 px</p>
            <a class="button" href="{werbeanfrage('Nachricht als Anzeige')}">Nachricht als Anzeige anfragen</a>
          </div>
        </article>
        <article class="wp-story">
          <div>
            <span class="werbung-illustration-label">SEPARAT BUCHBAR</span>
            <h3>Reine Instagram-Story</h3>
            <p>Sie möchten kurzfristig auf eine Aktion oder freie Plätze aufmerksam machen?
               Buchen Sie eine einzelne Story auf
               <a href="https://www.instagram.com/wipp_aktuell/" target="_blank" rel="noopener noreferrer">@wipp_aktuell</a>.
               Ein Website-Artikel und Beiträge im Feed sind hier nicht enthalten.</p>
            <p class="wp-masse">Empfohlenes Hochformat · 1080 × 1920 px (9:16)</p>
          </div>
          <a class="button" href="{werbeanfrage('Reine Instagram-Story')}">Instagram-Story anfragen</a>
        </article>
      </section>

      <section class="wp-kontakt">
        <h2>Jetzt Werbeanfrage stellen</h2>
        <p>Schreiben Sie uns, für welches Format und welchen Zeitraum Sie sich interessieren.
           Wir prüfen die Verfügbarkeit und erstellen Ihnen ein individuelles Angebot.</p>
        <a class="button" href="{werbeanfrage('Wipperfürth aktuell')}">info@wipp-aktuell.de</a>
        <p class="wp-hinweis">Preise auf Anfrage. Bezahlte Inhalte kennzeichnen wir als Werbung.
           Die Redaktion entscheidet unabhängig über die Berichterstattung.</p>
      </section>
    </main>
    '''

    write(
        pathlib.Path('werbung') / 'index.html',
        base(
            'Werbung schalten',
            'Banner, Rubrikensponsoring, drei Sidebar-Plätze, Nachrichten als Anzeige und Instagram-Story bei Wipperfürth aktuell. Werbeportfolio als PDF.',
            werbung_html,
            canonical='/werbung/'
        ).replace('</head>', '<style>' + werbung_css + '</style></head>', 1)
    )
    # Kontaktseite
    kontakt_html = '''
    <main class="legal">
      <h1>Kontakt zu Wipperfürth aktuell</h1>
      <p>
        Sie haben eine Frage, einen Nachrichtenhinweis
        oder ein anderes Anliegen? Schreiben Sie uns
        gerne über das Kontaktformular.
      </p>

      <form class="contact-form"
            action="/api/kontakt"
            method="post"
            accept-charset="UTF-8">

        <label for="kontakt-name">Name (optional)</label>
        <input id="kontakt-name" name="name"
               type="text" maxlength="120"
               autocomplete="name">

        <label for="kontakt-email">E-Mail-Adresse *</label>
        <input id="kontakt-email" name="email"
               type="email" maxlength="254"
               autocomplete="email" required>

        <label for="kontakt-betreff">Betreff *</label>
        <input id="kontakt-betreff" name="betreff"
               type="text" maxlength="140" required>

        <label for="kontakt-nachricht">Nachricht *</label>
        <textarea id="kontakt-nachricht"
                  name="nachricht"
                  rows="7"
                  minlength="10"
                  maxlength="8000"
                  required></textarea>

        <div hidden aria-hidden="true">
          <label for="kontakt-website">Website</label>
          <input id="kontakt-website"
                 type="text" name="website"
                 tabindex="-1" autocomplete="off">
        </div>

        <div class="cf-turnstile"
             data-sitekey="0x4AAAAAAF8ypEWQlgRSg-9F">
        </div>

        <p class="contact-privacy">
          Ihre Angaben werden zur Bearbeitung Ihrer
          Anfrage verarbeitet. Informationen hierzu
          finden Sie in unserer
          <a href="/datenschutz/#kontaktformular">
            Datenschutzerklärung
          </a>.
        </p>

        <button type="submit" class="button">
          Nachricht senden
        </button>
      </form>

      <p>
        Alternativ erreichen Sie uns unter
        <a href="mailto:info@wipp-aktuell.de">info@wipp-aktuell.de</a>.
      </p>
    </main>

    <script
      src="https://challenges.cloudflare.com/turnstile/v0/api.js"
      async defer></script>
    '''

    write(
        pathlib.Path('kontakt') / 'index.html',
        base(
            'Kontakt',
            'Kontaktformular von Wipperfürth aktuell',
            kontakt_html,
            canonical='/kontakt/'
        )
    )

    # Bestaetigungsseite nach erfolgreichem Versand
    kontakt_success_html = '''
    <main class="legal">
      <h1>Vielen Dank für Ihre Nachricht!</h1>
      <p>
        Ihre Nachricht wurde zur Übermittlung
        angenommen.
      </p>
      <p>
        <a href="/">Zurück zur Startseite</a>
      </p>
    </main>
    '''

    write(
        pathlib.Path('kontakt') / 'gesendet' / 'index.html',
        base(
            'Nachricht gesendet',
            'Bestätigung der Kontaktanfrage',
            kontakt_success_html,
            canonical='/kontakt/gesendet/'
        )
    )



    impressum_html = '''
    <main class="legal">
      <h1>Impressum</h1>

      <h2>Angaben gemäß § 5 DDG</h2>
      <p style="line-height:1.4; margin:0 0 12px 0;">
        Unternehmensberatung Andres<br>
        Inhaber: Christian Andres<br>
        Einzelunternehmen<br>
        Neusser Str. 478<br>
        50733 Köln<br>
        Deutschland
      </p>

      <h2>Kontakt</h2>
      <p style="line-height:1.4; margin:0 0 12px 0;">
        E-Mail:
        <a href="mailto:info@wipp-aktuell.de">
          info@wipp-aktuell.de
        </a>
      </p>
            <p>
        Sie können uns auch über unser
        <a href="/kontakt/">Kontaktformular</a>
        eine Nachricht senden.
      </p>
      <h2>Geltungsbereich des Impressums</h2>

      <p>
        Dieses Impressum gilt für die Webseite
        <a href="https://wipp-aktuell.de/">wipp-aktuell.de</a>
        sowie für die zugehörigen offiziellen
        Social-Media-Auftritte von Wipperfürth aktuell:
      </p>

      <ul>
        <li>
          Instagram:
          <a href="https://www.instagram.com/wipp_aktuell/"
             target="_blank" rel="noopener noreferrer">
            @wipp_aktuell
          </a>
        </li>
        <li>
          Facebook:
          <a href="https://www.facebook.com/wippaktuell"
             target="_blank" rel="noopener noreferrer">
            Wipperfürth aktuell
          </a>
        </li>
      </ul>

      <p>
        Für alle genannten Angebote gelten die hier
        aufgeführten Angaben zum Diensteanbieter
        und zur redaktionellen Verantwortlichkeit.
      </p>

      <p>
        Informationen zur Verarbeitung personenbezogener
        Daten auf unserer Webseite und unseren
        Social-Media-Auftritten finden Sie in unserer
        <a href="/datenschutz/">Datenschutzerklärung</a>,
        insbesondere im
        <a href="/datenschutz/#social-media">
          Abschnitt zu Facebook und Instagram
        </a>.
      </p>
      <h2>Redaktionell verantwortlich gemäß § 18 Abs. 2 MStV</h2>
      <p style="line-height:1.4; margin:0 0 12px 0;">
        Christian Andres<br>
        Neusser Str. 478<br>
        50733 Köln<br>
        Deutschland
      </p>

      <h2>Verbraucherstreitbeilegung</h2>
      <p style="line-height:1.4; margin:0 0 12px 0;">
        Wir sind weder verpflichtet noch bereit,
        an Streitbeilegungsverfahren vor einer
        Verbraucherschlichtungsstelle teilzunehmen.
      </p>
    </main>
    '''

    write(
        pathlib.Path('impressum') / 'index.html',
        base(
            'Impressum',
            'Impressum von Wipperfürth aktuell',
            impressum_html,
            canonical='/impressum/'
        )
    )

    
    datenschutz_html = (ROOT / 'datenschutz.html').read_text(encoding='utf-8')
    write(
        pathlib.Path('datenschutz') / 'index.html',
        base(
            'Datenschutz',
            'Datenschutzerklärung von Wipperfürth aktuell',
            datenschutz_html,
            canonical='/datenschutz/'
        )
    )

    write(
        pathlib.Path('robots.txt'),
        'User-agent: *\n'
        'Allow: /\n'
        'Sitemap: https://wipp-aktuell.de/sitemap.xml\n'
        'Sitemap: https://wipp-aktuell.de/news-sitemap.xml\n'
    )
    links = (
        ['/', '/ueber-uns/', '/unsere-redaktion/', '/kontakt/', '/impressum/', '/datenschutz/', '/unternehmen/', '/werbung/']
        + [f'/rubrik/{slug(c)}/' for c in CATEGORIES]
        + [f'/artikel/{a["slug"]}/' for a in articles]
        + [f'/unternehmen/{c["slug"]}/' for c in companies]
    )

    article_lastmod = {
        f'/artikel/{a["slug"]}/': a['_modified']
        for a in articles
        if a.get('_modified')
    }

    sitemap_entries = []

    for p in links:
        lastmod = article_lastmod.get(p, '')

        sitemap_entries.append(
            '<url>'
            '<loc>https://wipp-aktuell.de' + esc(p) + '</loc>'
            + (
                '<lastmod>' + esc(lastmod) + '</lastmod>'
                if lastmod else ''
            )
            + '</url>'
        )

    write(
        pathlib.Path('sitemap.xml'),
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + ''.join(sitemap_entries)
        + '</urlset>'
    )

    print(
        'Artikel mit ermitteltem Aenderungsdatum:',
        len(article_lastmod)
    )

    write(pathlib.Path('news-sitemap.xml'), create_news_sitemap(articles))
    print(f'Built {len(articles)} posts, {len(links)} URLs in {DIST}')
if __name__=='__main__':main()

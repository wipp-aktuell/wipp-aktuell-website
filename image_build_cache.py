"""Best-effort reuse of public, already generated article images."""
import hashlib
import inspect
import json
import re
from concurrent.futures import ThreadPoolExecutor
from threading import Event, Lock
from time import perf_counter
from urllib.request import Request, urlopen

SITE = 'https://wipp-aktuell.de'
MANIFEST = 'image-build-cache-v1.json'
MAX_FILE = 8 * 1024 * 1024
MAX_MANIFEST = 8 * 1024 * 1024


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _download(path, limit):
    request = Request(SITE + path, headers={
        'User-Agent': 'Wipp-Image-Build/1.0',
        'Cache-Control': 'no-cache',
    })
    with urlopen(request, timeout=3) as response:
        data = response.read(limit + 1)
    if len(data) > limit:
        raise ValueError('Cache-Datei zu gross')
    return data


def prepare_cached_article_images(articles, root, dist, responsive, google,
                                  preview_cache, google_cache):
    from PIL import __version__, features

    started = perf_counter()
    groups = {}
    seen = set()
    for article in articles:
        path = article.get('cover') or ''
        if (not isinstance(path, str) or not path.startswith('/uploads/')
                or '..' in path or '\\' in path or path in seen):
            continue
        seen.add(path)
        source = root / 'public' / path.lstrip('/')
        try:
            digest = _hash(source.read_bytes())
        except OSError:
            continue
        groups.setdefault(digest, []).append(path)

    # Changes in the encoder or image-generation code invalidate old entries.
    recipe = _hash(('|'.join((__version__, str(features.version('webp')),
                              inspect.getsource(responsive),
                              inspect.getsource(google)))).encode('utf-8'))
    old = {}
    try:
        manifest = json.loads(_download('/' + MANIFEST, MAX_MANIFEST))
        if manifest.get('recipe') == recipe and isinstance(manifest.get('entries'), dict):
            old = manifest['entries']
    except Exception:
        pass

    entries = {}
    stats = {'hits': 0, 'generated': 0}
    lock = Lock()
    stop_remote = Event()
    failures = 0
    deadline = perf_counter() + 35

    def cache_key(path, digest):
        return _hash((path + '\0' + digest).encode('utf-8'))

    def file_paths(path, digest, previews, images):
        # Only the expected generated image names may be read or written.
        prefix = _hash(path.encode('utf-8'))[:24]
        if not isinstance(previews, list) or not 1 <= len(previews) <= 4:
            raise ValueError('Ungueltige Vorschau-Liste')
        paths = []
        widths = []
        for url, width in previews:
            if (type(width) is not int or not 1 <= width <= 1600
                    or url != f'/previews/{prefix}-{width}.webp'):
                raise ValueError('Ungueltiger Vorschau-Pfad')
            paths.append(url)
            widths.append(width)
        if widths != sorted(set(widths)):
            raise ValueError('Ungueltige Vorschau-Breiten')
        expected = [SITE + '/google-images/' + digest[:32] + '-' + label + '.webp'
                    for label in ('16x9', '4x3', '1x1')]
        if images != expected:
            raise ValueError('Google-Bilder unvollstaendig')
        return paths + [url[len(SITE):] for url in images]

    def restore(path, digest, entry):
        nonlocal failures
        if not entry or stop_remote.is_set() or perf_counter() >= deadline:
            return False
        try:
            previews, images, checksums = entry['previews'], entry['google'], entry['files']
            paths = file_paths(path, digest, previews, images)
            if set(checksums) != set(paths):
                return False
            for url in paths:
                expected = checksums[url]
                if not isinstance(expected, str) or not re.fullmatch(r'[0-9a-f]{64}', expected):
                    return False
                target = dist / url.lstrip('/')
                if target.is_file() and _hash(target.read_bytes()) == expected:
                    continue
                if stop_remote.is_set() or perf_counter() >= deadline:
                    return False
                data = _download(url, MAX_FILE)
                if _hash(data) != expected:
                    raise ValueError('Cache-Pruefsumme stimmt nicht')
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            preview_cache[path] = [(url, width) for url, width in previews]
            google_cache[path] = images
            return True
        except Exception:
            with lock:
                failures += 1
                if failures >= 3:
                    stop_remote.set()
            return False

    def record(path, digest, key):
        try:
            previews = preview_cache.get(path, [])
            images = google_cache.get(path, [])
            paths = file_paths(path, digest, previews, images)
            checksums = {}
            for url in paths:
                target = dist / url.lstrip('/')
                if target.stat().st_size > MAX_FILE:
                    return
                checksums[url] = _hash(target.read_bytes())
            with lock:
                entries[key] = {'previews': previews, 'google': images, 'files': checksums}
        except Exception:
            pass

    def prepare_group(group):
        digest, paths = group
        # Equal image contents stay in the same worker, avoiding competing writes.
        for path in paths:
            key = cache_key(path, digest)
            hit = restore(path, digest, old.get(key))
            if not hit:
                responsive(path)
                google({'cover': path})
            record(path, digest, key)
            with lock:
                stats['hits' if hit else 'generated'] += 1

    print('Bildcache: Verarbeitung gestartet:', len(seen), 'Bildpfade', flush=True)
    try:
        with ThreadPoolExecutor(max_workers=4) as executor:
            list(executor.map(prepare_group, groups.items()))
    except Exception as error:
        print('Bildcache: parallele Verarbeitung:', error, flush=True)

    try:
        data = json.dumps({'recipe': recipe, 'entries': entries},
                          ensure_ascii=True, separators=(',', ':'), sort_keys=True)
        if len(data.encode('utf-8')) <= MAX_MANIFEST:
            (dist / MANIFEST).write_text(data, encoding='utf-8')
    except Exception as error:
        print('Bildcache: Manifest nicht gespeichert:', error, flush=True)

    print('Bildcache: Wiederverwendet:', stats['hits'], flush=True)
    print('Bildcache: Neu verarbeitet:', stats['generated'], flush=True)
    print('Bildcache: Dauer:', round(perf_counter() - started, 2), 'Sekunden', flush=True)

"""Detecção e normalização de URLs de vídeo do catálogo público.

Recebe a URL crua salva em `estoque_touros.video_url` e devolve uma estrutura
estável (`kind`, `embed_url`, `thumb_url`, `external_url`) que o front-end
e o PDF consomem. Detecção via regex, sem chamadas externas.
"""

import re

_MAX_URL_LEN = 500

_RE_YOUTUBE = re.compile(
    r'^https?://(?:www\.|m\.)?'
    r'(?:youtube\.com/(?:watch\?(?:[^&]*&)*v=|shorts/|embed/)|youtu\.be/)'
    r'([A-Za-z0-9_-]{11})'
)

_RE_VIMEO = re.compile(
    r'^https?://(?:www\.)?vimeo\.com/(\d+)'
)

_RE_DIRECT_VIDEO = re.compile(
    r'^https?://[^?\s]+\.(?:mp4|webm|ogg|mov)(?:\?.*)?$',
    re.IGNORECASE,
)

_RE_GENERIC_URL = re.compile(r'^https?://[^\s]+$')


def _none():
    return {
        'kind': 'none',
        'embed_url': None,
        'thumb_url': None,
        'external_url': None,
    }


def normalize_video_url(url):
    """Detecta o tipo de uma URL de vídeo e devolve campos prontos pro front.

    Retorna sempre um dict com 4 chaves:
      kind: 'youtube' | 'vimeo' | 'video' | 'external' | 'none'
      embed_url, thumb_url, external_url: str | None
    """
    if not isinstance(url, str):
        return _none()
    url = url.strip()
    if not url or len(url) > _MAX_URL_LEN:
        return _none()

    m = _RE_YOUTUBE.match(url)
    if m:
        vid = m.group(1)
        return {
            'kind': 'youtube',
            'embed_url': f'https://www.youtube-nocookie.com/embed/{vid}',
            'thumb_url': f'https://img.youtube.com/vi/{vid}/hqdefault.jpg',
            'external_url': url,
        }

    m = _RE_VIMEO.match(url)
    if m:
        vid = m.group(1)
        return {
            'kind': 'vimeo',
            'embed_url': f'https://player.vimeo.com/video/{vid}',
            'thumb_url': None,
            'external_url': url,
        }

    if _RE_DIRECT_VIDEO.match(url):
        return {
            'kind': 'video',
            'embed_url': url,
            'thumb_url': None,
            'external_url': url,
        }

    if _RE_GENERIC_URL.match(url):
        return {
            'kind': 'external',
            'embed_url': None,
            'thumb_url': None,
            'external_url': url,
        }

    return _none()

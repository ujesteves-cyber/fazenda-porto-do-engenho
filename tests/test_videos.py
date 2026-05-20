from videos import normalize_video_url


def test_youtube_watch_url():
    r = normalize_video_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert r['kind'] == 'youtube'
    assert r['embed_url'] == 'https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ'
    assert r['thumb_url'] == 'https://img.youtube.com/vi/dQw4w9WgXcQ/hqdefault.jpg'
    assert r['external_url'] == 'https://www.youtube.com/watch?v=dQw4w9WgXcQ'


def test_youtube_short_url():
    r = normalize_video_url("https://youtu.be/dQw4w9WgXcQ")
    assert r['kind'] == 'youtube'
    assert r['embed_url'] == 'https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ'
    assert r['thumb_url'] == 'https://img.youtube.com/vi/dQw4w9WgXcQ/hqdefault.jpg'


def test_youtube_shorts_url():
    r = normalize_video_url("https://www.youtube.com/shorts/dQw4w9WgXcQ")
    assert r['kind'] == 'youtube'
    assert r['embed_url'] == 'https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ'


def test_youtube_with_extra_params():
    r = normalize_video_url(
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ&t=42s&list=PLAY"
    )
    assert r['kind'] == 'youtube'
    assert r['embed_url'] == 'https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ'


def test_vimeo_url():
    r = normalize_video_url("https://vimeo.com/123456789")
    assert r['kind'] == 'vimeo'
    assert r['embed_url'] == 'https://player.vimeo.com/video/123456789'
    assert r['thumb_url'] is None
    assert r['external_url'] == 'https://vimeo.com/123456789'

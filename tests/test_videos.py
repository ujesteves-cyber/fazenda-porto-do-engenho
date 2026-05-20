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


def test_direct_video_mp4():
    r = normalize_video_url("https://exemplo.com/touro.mp4")
    assert r['kind'] == 'video'
    assert r['embed_url'] == 'https://exemplo.com/touro.mp4'
    assert r['thumb_url'] is None
    assert r['external_url'] == 'https://exemplo.com/touro.mp4'


def test_direct_video_with_query():
    r = normalize_video_url("https://cdn.exemplo.com/v.mp4?token=xyz123")
    assert r['kind'] == 'video'
    assert r['embed_url'] == 'https://cdn.exemplo.com/v.mp4?token=xyz123'


def test_direct_video_webm():
    r = normalize_video_url("https://exemplo.com/v.webm")
    assert r['kind'] == 'video'


def test_external_url_drive():
    r = normalize_video_url("https://drive.google.com/file/d/abc/view")
    assert r['kind'] == 'external'
    assert r['embed_url'] is None
    assert r['thumb_url'] is None
    assert r['external_url'] == 'https://drive.google.com/file/d/abc/view'


def test_external_url_instagram():
    r = normalize_video_url("https://www.instagram.com/p/ABC/")
    assert r['kind'] == 'external'


def test_rejects_javascript_scheme():
    r = normalize_video_url("javascript:alert(1)")
    assert r['kind'] == 'none'


def test_rejects_data_scheme():
    r = normalize_video_url("data:text/html,<script>alert(1)</script>")
    assert r['kind'] == 'none'


def test_rejects_no_scheme():
    r = normalize_video_url("youtube.com/watch?v=ABC")
    assert r['kind'] == 'none'


def test_empty_string_is_none():
    assert normalize_video_url("").get('kind') == 'none'


def test_none_input_is_none():
    assert normalize_video_url(None).get('kind') == 'none'


def test_whitespace_only_is_none():
    assert normalize_video_url("   ").get('kind') == 'none'


def test_url_too_long_is_none():
    longa = "https://exemplo.com/" + "a" * 600
    assert normalize_video_url(longa).get('kind') == 'none'

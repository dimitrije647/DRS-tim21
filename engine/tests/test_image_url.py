"""Image references are checked locally without resolving or fetching hosts."""

import pytest

from app.utils.image_url import parse_image_url


@pytest.mark.parametrize("value", [
    "http://localhost:8080/a.jpg", "https://127.0.0.1:65535/", "https://[2001:db8::1]:443",
    "HTTPS://Example.COM/a%2Fb?name=fish%20photo&size=2#crop", "https://münchen.example/魚.jpg",
    "https://%65xample.org/p?q=a+b%25", "https://photos.example/".ljust(500, "a"),
    "https://" + "a" * 63 + ".example/a",
    "https://" + ("a" * 63 + ".") * 3 + "b" * 61 + "/a",
    "https://example.org./a", "https://faß.de/魚?name=東京#水",
    "https://münchen。example/👩\u200d🎣?q=a\u200cb#e\u0301",
])
def test_preserve_image_url(value):
    assert parse_image_url(f" \t{value}\n") == value


@pytest.mark.parametrize("value", [None, "", " \t\n "])
def test_empty_image_url(value):
    assert parse_image_url(value) is None


@pytest.mark.parametrize("value", [
    False, 42, [], {}, "https://photos.example/".ljust(501, "a"),
    "javascript:alert(1)", "data:image/png;base64,AA", "file:///image.jpg", "ftp://host/a",
    "/image.jpg", "//example.org/photo", "https:example.org", "https:///a", "https://:80",
    "https://bad..example", "https://-bad.example", "https://bad_.example", "https://%20.example",
    "https://999.0.0.1", "https://[::1", "https://[::1]suffix", "https://[bad]",
    "https://" + "a" * 64 + ".example/a",
    "https://" + ("a" * 63 + ".") * 3 + "b" * 62 + "/a",
    "https://127.1/a", "https://0x7f000001/a", "https://0127.0.0.1/a",
    "https://[fe80::1%25eth0]/a", "https://[v1.a]/a",
    "https://a%40example.org/a", "https://a%2Fb.example/a", "https://a%3Ab.example/a",
    "https://\u0301abc.com/a", "https://a.%CC%81abc.com/a",
    "https://a\u3002\u0301abc.com/a", "https://a\uff0e\u0301abc.com/a",
    "https://a%EF%BD%A1%CC%81abc.com/a", "https://a%2E\u093eabc.com/a",
    "https://a\u200cb.org/a", "https://a\u200db.org/a",
    "https://a%E2%80%8Cb.org/a", "https://a%E2%80%8Db.org/a",
    "http://host:", "http://host:0", "http://host:65536", "http://host:-1", "http://host:abc",
    "https://user:pass@example.org", "https://@example.org", "https://user@example.org",
    "https://ex\tample.org", "https://host/a b", "https://host/a\nb", "https://host/\x7f",
    "https://host/\x00", "https://host/\ud800", "https://host/a%2", "https://host/a%ZZ",
    "https:\\\\example.org\\a", "https://host\\other/a", "https://host/a\\b",
])
def test_invalid_image_url(value):
    with pytest.raises(ValueError):
        parse_image_url(value)

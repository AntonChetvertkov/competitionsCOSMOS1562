def test_privacy_page_without_contact(client, monkeypatch):
    monkeypatch.delenv("CONTACT_EMAIL", raising=False)
    res = client.get("/privacy")
    assert res.status_code == 200
    assert b"What we store" in res.data and b"mailto:" not in res.data


def test_privacy_and_contact_show_email(client, monkeypatch):
    monkeypatch.setenv("CONTACT_EMAIL", "team@example.org")
    for url in ("/privacy", "/contact"):
        res = client.get(url)
        assert res.status_code == 200
        assert b"mailto:team@example.org" in res.data

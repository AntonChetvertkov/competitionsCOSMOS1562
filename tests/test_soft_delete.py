import os
from datetime import timedelta

import pytest
from conftest import login_as, make_admin, make_contest, make_entry, make_request, make_user, post
from test_builder import png_bytes, upload

import builder
from models import Contest, Entry, db, utc_now


@pytest.fixture
def org(app, client):
    with app.app_context():
        uid = make_user("org@x.org")
        make_request(uid, "approved")
    login_as(client, uid)
    return uid


@pytest.fixture
def live(app, org):
    """A published contest with one entry from p@x.org."""
    with app.app_context():
        cid = make_contest(org)
        c = db.session.get(Contest, cid)
        c.status, c.invite_token = "published", "tok1"
        db.session.commit()
        pid = make_user("p@x.org")
        eid = make_entry(cid, pid)
        db.session.get(Entry, eid).join_code = "TEAM1"
        db.session.commit()
    return {"cid": cid, "pid": pid}


def deleted_at(app, cid):
    with app.app_context():
        return db.session.get(Contest, cid).deleted_at


def test_delete_with_entries_is_soft(app, client, live):
    cid = live["cid"]
    r = post(client, f"/organiser/contests/{cid}/delete")
    assert r.status_code == 302 and r.headers["Location"].endswith("/organiser")
    assert deleted_at(app, cid) is not None
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count(Entry.id))) == 1

    page = client.get("/organiser").get_data(as_text=True)
    assert "Recently deleted" in page and f"/organiser/contests/{cid}/restore" in page
    assert f"/organiser/contests/{cid}/edit" not in page
    for url in (f"/organiser/contests/{cid}/edit", f"/organiser/contests/{cid}/form",
                f"/organiser/contests/{cid}/responses", f"/organiser/contests/{cid}/responses.csv", f"/organiser/contests/{cid}/qr"):
        assert client.get(url).status_code == 404, url


def test_participant_stops_seeing_deleted(app, client, live):
    cid = live["cid"]
    post(client, f"/organiser/contests/{cid}/delete")
    login_as(client, live["pid"])
    assert "Contest One" not in client.get("/lms").get_data(as_text=True)
    for url in ("/join/tok1", "/team/TEAM1"):
        r = client.get(url)
        assert r.status_code == 404 and b"Competition deleted" in r.data


def test_restore_brings_everything_back(app, client, live):
    cid = live["cid"]
    post(client, f"/organiser/contests/{cid}/delete")
    r = post(client, f"/organiser/contests/{cid}/restore")
    assert r.status_code == 302 and r.headers["Location"].endswith("/organiser")
    assert deleted_at(app, cid) is None
    with app.app_context():
        c = db.session.get(Contest, cid)
        assert c.status == "published" and c.invite_token == "tok1"
    login_as(client, live["pid"])
    assert "Contest One" in client.get("/lms").get_data(as_text=True)
    assert client.get("/join/tok1").status_code == 200


def test_restore_rejects_open_redirect(app, client, live):
    cid = live["cid"]
    post(client, f"/organiser/contests/{cid}/delete")
    r = post(client, f"/organiser/contests/{cid}/restore", next="https://evil.example/")
    assert r.headers["Location"].endswith("/organiser")


def test_other_organiser_cannot_restore(app, client, live):
    cid = live["cid"]
    post(client, f"/organiser/contests/{cid}/delete")
    with app.app_context():
        other = make_user("other@x.org")
        make_request(other, "approved")
    login_as(client, other)
    assert post(client, f"/organiser/contests/{cid}/restore").status_code == 404
    assert deleted_at(app, cid) is not None


def test_admin_sees_and_restores(app, client, live):
    cid = live["cid"]
    post(client, f"/organiser/contests/{cid}/delete")
    with app.app_context():
        admin = make_admin()
    login_as(client, admin)
    page = client.get("/admin").get_data(as_text=True)
    assert "Contest One" in page and "org@x.org" in page
    r = post(client, f"/organiser/contests/{cid}/restore", next="/admin")
    assert r.headers["Location"].endswith("/admin")
    assert deleted_at(app, cid) is None


def test_days_left(app, live):
    with app.app_context():
        c = db.session.get(Contest, live["cid"])
        c.deleted_at = utc_now()
        assert c.days_left() == 10
        c.deleted_at = utc_now() - timedelta(days=9, hours=1)
        assert c.days_left() == 1
        c.deleted_at = utc_now() - timedelta(days=11)
        assert c.days_left() == 0


def test_purge_erases_only_old(app, client, live, org, tmp_path, monkeypatch):
    monkeypatch.setitem(app.config, "UPLOAD_DIR", str(tmp_path))
    cid = live["cid"]
    upload(client, cid, png_bytes())
    with app.app_context():
        fresh = make_contest(org, "c2", "Fresh")
        db.session.get(Contest, fresh).deleted_at = utc_now() - timedelta(days=3)
        db.session.get(Contest, cid).deleted_at = utc_now() - timedelta(days=10, minutes=1)
        db.session.commit()
    result = app.test_cli_runner().invoke(args=["purge-deleted"])
    assert result.exit_code == 0 and "Erased 1" in result.output
    with app.app_context():
        assert db.session.get(Contest, cid) is None
        assert db.session.get(Contest, fresh) is not None
        assert db.session.scalar(db.select(db.func.count(Entry.id))) == 0
    assert os.listdir(tmp_path / "covers") == []

import pytest
from conftest import login_as, make_contest, make_request, make_user
from models import Contest, db


@pytest.fixture
def org_contest(app, client):
    with app.app_context():
        uid = make_user("org@x.org")
        make_request(uid, "approved")
        cid = make_contest(uid)
    login_as(client, uid)
    return cid


def test_qr_redirects_for_draft(app, client, org_contest):
    res = client.get(f"/organiser/contests/{org_contest}/qr")
    assert res.status_code == 302 and res.location.endswith("/edit")


def test_qr_shows_invite_link(app, client, org_contest):
    pytest.importorskip("segno")
    with app.app_context():
        c = db.session.get(Contest, org_contest)
        c.status, c.invite_token = "published", "tok123"
        db.session.commit()
    res = client.get(f"/organiser/contests/{org_contest}/qr")
    assert res.status_code == 200
    assert b"<svg" in res.data and b"/join/tok123" in res.data


def test_qr_needs_owner(app, client, org_contest):
    with app.app_context():
        other = make_user("other@x.org")
        make_request(other, "approved")
    login_as(client, other)
    assert client.get(f"/organiser/contests/{org_contest}/qr").status_code == 404

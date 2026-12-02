def _make_record(client, headers, user_id, amount="100.50"):
    cat = client.post("/category", headers=headers, json={"name": "Food"}).json()
    return client.post(
        "/record",
        headers=headers,
        json={"user_id": user_id, "category_id": cat["id"], "amount": amount},
    )


def test_user_cannot_list_users(client, user_jwt_header):
    r = client.get("/users", headers=user_jwt_header)
    assert r.status_code == 403
    assert r.json()["error"] == "forbidden"


def test_user_cannot_create_global_category(client, user_jwt_header):
    r = client.post("/category/global", headers=user_jwt_header, json={"name": "Global"})
    assert r.status_code == 403
    assert r.json()["error"] == "forbidden"


def test_user_cannot_delete_user(client, make_user, headers_for):
    u1, u2 = make_user("u1"), make_user("u2")
    assert client.delete(f"/user/{u2.id}", headers=headers_for(u1)).status_code == 403


def test_user_cannot_change_roles(client, make_user, headers_for):
    u = make_user("u1")
    r = client.patch(f"/user/{u.id}/role", headers=headers_for(u), json={"role": "admin"})
    assert r.status_code == 403


def test_user_sees_only_own_profile(client, make_user, headers_for):
    u1, u2 = make_user("u1"), make_user("u2")
    assert client.get(f"/user/{u1.id}", headers=headers_for(u1)).status_code == 200
    assert client.get(f"/user/{u2.id}", headers=headers_for(u1)).status_code == 404


def test_user_own_record_flow(client, make_user, headers_for):
    u = make_user("u1")
    h = headers_for(u)
    r = _make_record(client, h, u.id)
    assert r.status_code == 201
    rid = r.json()["id"]
    assert client.get(f"/record/{rid}", headers=h).status_code == 200
    assert client.delete(f"/record/{rid}", headers=h).status_code == 204
    assert client.get(f"/record/{rid}", headers=h).status_code == 404


def test_user_cannot_see_foreign_record(client, make_user, headers_for):
    u1, u2 = make_user("u1"), make_user("u2")
    rid = _make_record(client, headers_for(u1), u1.id).json()["id"]
    assert client.get(f"/record/{rid}", headers=headers_for(u2)).status_code == 404
    assert client.delete(f"/record/{rid}", headers=headers_for(u2)).status_code == 404


def test_user_cannot_create_record_for_other(client, make_user, headers_for):
    u1, u2 = make_user("u1"), make_user("u2")
    r = _make_record(client, headers_for(u1), u2.id)
    assert r.status_code == 404


def test_user_cannot_filter_foreign_records(client, make_user, headers_for):
    u1, u2 = make_user("u1"), make_user("u2")
    r = client.get(f"/record?user_id={u2.id}", headers=headers_for(u1))
    assert r.status_code == 404


def test_user_sees_global_and_own_categories_only(client, make_user, headers_for, admin_jwt_header):
    u1, u2 = make_user("u1"), make_user("u2")
    client.post("/category/global", headers=admin_jwt_header, json={"name": "Global"})
    client.post("/category", headers=headers_for(u1), json={"name": "Mine"})
    client.post("/category", headers=headers_for(u2), json={"name": "Theirs"})
    names = {c["name"] for c in client.get("/category", headers=headers_for(u1)).json()}
    assert names == {"Global", "Mine"}


def test_auditor_can_list_users(client, auditor_jwt_header):
    assert client.get("/users", headers=auditor_jwt_header).status_code == 200


def test_auditor_can_view_any_user_and_record(client, make_user, headers_for):
    u, aud = make_user("u1"), make_user("aud", "auditor")
    rid = _make_record(client, headers_for(u), u.id).json()["id"]
    assert client.get(f"/user/{u.id}", headers=headers_for(aud)).status_code == 200
    assert client.get(f"/record/{rid}", headers=headers_for(aud)).status_code == 200
    r = client.get(f"/record?user_id={u.id}", headers=headers_for(aud))
    assert r.status_code == 200
    assert len(r.json()) == 1


def test_auditor_is_read_only(client, make_user, headers_for):
    u, aud = make_user("u1"), make_user("aud", "auditor")
    h = headers_for(aud)
    rid = _make_record(client, headers_for(u), u.id).json()["id"]

    assert client.post("/record", headers=h, json={"user_id": u.id, "category_id": 1, "amount": "1"}).status_code == 403
    assert client.delete(f"/record/{rid}", headers=h).status_code == 403
    assert client.post("/category", headers=h, json={"name": "X"}).status_code == 403
    assert client.post("/category/global", headers=h, json={"name": "X"}).status_code == 403
    assert client.delete(f"/user/{u.id}", headers=h).status_code == 403
    assert client.patch(f"/user/{u.id}/role", headers=h, json={"role": "admin"}).status_code == 403


def test_admin_manages_global_categories(client, admin_jwt_header):
    r = client.post("/category/global", headers=admin_jwt_header, json={"name": "Global"})
    assert r.status_code == 201
    cid = r.json()["id"]
    assert client.delete(f"/category/{cid}", headers=admin_jwt_header).status_code == 204


def test_admin_can_change_role(client, make_user, admin_jwt_header):
    u = make_user("u1")
    r = client.patch(f"/user/{u.id}/role", headers=admin_jwt_header, json={"role": "auditor"})
    assert r.status_code == 200
    assert r.json()["role"] == "auditor"


def test_admin_can_delete_user_and_any_record(client, make_user, headers_for, admin_jwt_header):
    u = make_user("u1")
    rid = _make_record(client, headers_for(u), u.id).json()["id"]
    assert client.delete(f"/record/{rid}", headers=admin_jwt_header).status_code == 204
    assert client.delete(f"/user/{u.id}", headers=admin_jwt_header).status_code == 204


def test_e2e_full_flow(client):
    reg = client.post("/register", json={"username": "eve", "password": "Passw0rd123"})
    assert reg.status_code == 201
    user_id = reg.json()["id"]

    login = client.post("/login", json={"username": "eve", "password": "Passw0rd123"})
    assert login.status_code == 200
    h = {"Authorization": f"Bearer {login.json()['access_token']}"}

    cat = client.post("/category", headers=h, json={"name": "Food"}).json()
    assert any(c["id"] == cat["id"] for c in client.get("/category", headers=h).json())

    rec = client.post(
        "/record", headers=h,
        json={"user_id": user_id, "category_id": cat["id"], "amount": "42.00"},
    )
    assert rec.status_code == 201

    filtered = client.get(f"/record?category_id={cat['id']}", headers=h)
    assert filtered.status_code == 200
    assert len(filtered.json()) == 1
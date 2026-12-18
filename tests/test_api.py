"""HTTP-тесты собственного локального стенда. Используют уникальные данные."""

import asyncio
import os
import secrets
from datetime import date
from io import BytesIO
from uuid import uuid4

import httpx
import pytest
from PIL import Image

from app.config import Settings

BASE = os.getenv("API_URL", "http://127.0.0.1:8000")
P = "/api/v1"


def bearer(token):
    return {"Authorization": "Bearer " + token}


def ok(r, status=200):
    assert r.status_code == status, (r.request.url.path, r.status_code, r.text[:350])
    return r.json() if status != 204 else None


def account():
    return dict(
        name="Читатель", email=uuid4().hex + "@example.com", password=secrets.token_urlsafe(16)
    )


def make_isbn():
    digits = "978" + str(secrets.randbelow(10**9)).zfill(9)
    check = (-sum(int(n) * (3 if i % 2 else 1) for i, n in enumerate(digits))) % 10
    return digits + str(check)


@pytest.fixture
async def api():
    async with httpx.AsyncClient(base_url=BASE, timeout=20, trust_env=False) as client:
        yield client


async def login(client, profile):
    data = {k: profile[k] for k in ("email", "password")}
    return ok(await client.post(P + "/auth/login", json=data))


@pytest.fixture
async def admin(api):
    cfg = Settings()
    creds = dict(email=cfg.admin_email, password=cfg.admin_password.get_secret_value())
    header = bearer((await login(api, creds))["access_token"])
    yield header
    await api.post(P + "/auth/logout", headers=header)


async def reader(api):
    data = account()
    user = ok(await api.post(P + "/auth/register", json=data), 201)
    return user["id"], bearer((await login(api, data))["access_token"])


@pytest.fixture
async def entry(api, admin):
    author = ok(await api.post(P + "/authors", json={"name": "Роальд Даль"}, headers=admin), 201)
    data = dict(title="Матильда", isbn=make_isbn(), author_id=author["id"], copies=1)
    book = ok(await api.post(P + "/books", json=data, headers=admin), 201)
    yield book["id"], data
    ok(await api.delete(f"{P}/books/{book['id']}", headers=admin), 204)
    ok(await api.delete(f"{P}/authors/{author['id']}", headers=admin), 204)


async def test_contract(api):
    assert "SwaggerUI" in (await api.get("/docs")).text
    paths = ok(await api.get("/openapi.json"))["paths"]
    for name in ("users", "authors", "books", "borrowings"):
        base = P + "/" + name
        assert {"post", "get"} <= paths[base].keys()
        assert {"get", "put", "delete"} <= paths[base + "/{" + name[:-1] + "_id}"].keys()


async def test_protection_and_cors(api):
    cfg = Settings()
    path = P + "/books"
    r = await api.get(path)
    assert ok(r, 401)["request_id"] == r.headers["x-request-id"]
    assert (
        ok(await api.get(path, headers=bearer("invalid")), 401)["error"]["code"] == "UNAUTHORIZED"
    )
    for origin, expected in [(cfg.cors_origins[0], 200), ("https://invalid.example", 400)]:
        response = await api.options(
            path, headers={"Origin": origin, "Access-Control-Request-Method": "POST"}
        )
        assert response.status_code == expected
        if expected == 400:
            assert response.json()["error"]["code"] == "CORS_REJECTED"
        assert ("access-control-allow-origin" in response.headers) == (expected == 200)


async def test_registration_and_rotation(api, admin):
    data = account()
    r = await api.post(P + "/auth/register", json={**data, "is_admin": True})
    assert r.status_code == 422 and data["password"] not in r.text
    user = ok(await api.post(P + "/auth/register", json=data), 201)
    assert not user["is_admin"] and "password_hash" not in user
    ok(await api.post(P + "/auth/register", json=data), 409)
    ok(await api.post(P + "/auth/login", json=dict(email=data["email"], password="bad")), 401)
    tokens = await login(api, data)
    h = bearer(tokens["access_token"])
    ok(await api.get(P + "/books", headers=bearer(tokens["refresh_token"])), 401)
    path = P + "/auth/refresh"
    ok(await api.post(path, json={"refresh_token": tokens["access_token"]}), 401)

    async def rotate():
        return await api.post(path, json={"refresh_token": tokens["refresh_token"]})

    responses = await asyncio.gather(rotate(), rotate())
    assert sorted(x.status_code for x in responses) == [200, 401]
    new = next(x.json() for x in responses if x.status_code == 200)
    ok(await api.get(P + "/books", headers=h), 401)
    updated = bearer(new["access_token"])
    ok(await api.get(P + "/books", headers=updated))
    ok(await api.post(P + "/auth/logout", headers=updated), 204)
    ok(await api.post(path, json={"refresh_token": new["refresh_token"]}), 401)
    ok(await api.get(P + "/books", headers=updated), 401)
    ok(await api.delete(f"{P}/users/{user['id']}", headers=admin), 204)


async def test_users(api, admin):
    data = account()
    user = ok(await api.post(P + "/users", json=data, headers=admin), 201)
    path = f"{P}/users/{user['id']}"
    h = bearer((await login(api, data))["access_token"])
    ok(await api.get(P + "/users", headers=h), 403)
    assert (
        ok(await api.get(P + "/users", params={"q": user["email"], "limit": 1}, headers=admin))[
            "total"
        ]
        == 1
    )
    assert ok(await api.get(path, headers=h)) == user
    ok(await api.put(path, json=dict(name="Мария", email=user["email"]), headers=h))
    assert ok(await api.get(path, headers=admin))["name"] == "Мария"
    ok(await api.delete(path, headers=h), 204)
    ok(await api.get(path, headers=admin), 404)
    ok(await api.get(path, headers=h), 401)


async def test_catalog(api, admin, entry):
    ident, data = entry
    path = f"{P}/books/{ident}"
    author = f"{P}/authors/{data['author_id']}"
    ok(await api.get(author, headers=admin))
    name = uuid4().hex
    ok(await api.put(author, json={"name": name}, headers=admin))
    assert ok(await api.get(P + "/authors?q=" + name, headers=admin))["total"] == 1
    ok(await api.delete(author, headers=admin), 409)
    ok(await api.post(P + "/books", headers=admin, json=data), 409)
    ok(await api.post(P + "/books", headers=admin, json={**data, "isbn": "9780140328722"}), 422)
    ok(await api.put(path, headers=admin, json={**data, "copies": 0}), 422)
    ok(await api.put(path, headers=admin, json={**data, "author_id": 2147483647}), 404)
    result = ok(await api.put(path, headers=admin, json={**data, "copies": 2}))
    assert result["available"] == 2
    params = dict(q=data["isbn"], author_id=data["author_id"], available=True, limit=1)
    page = ok(await api.get(P + "/books", params=params, headers=admin))
    assert page["items"] == [result] and page["total"] == 1
    assert (
        ok(await api.get(P + "/books", params={**params, "offset": 1}, headers=admin))["items"]
        == []
    )
    ok(await api.get(P + "/books?limit=101", headers=admin), 422)


async def test_last_copy_and_return(api, admin, entry):
    ident, data = entry
    people = await asyncio.gather(reader(api), reader(api))
    path = P + "/borrowings"
    book = f"{P}/books/{ident}"

    async def borrow(h):
        return await api.post(path, json={"book_id": ident}, headers=h)

    results = await asyncio.gather(*(borrow(h) for _, h in people))
    assert sorted(r.status_code for r in results) == [201, 409]
    winner = next(i for i, r in enumerate(results) if r.status_code == 201)
    uid, h = people[winner]
    other = people[1 - winner][1]
    row = results[winner].json()
    assert (
        date.fromisoformat(row["due_on"]) - date.fromisoformat(row["borrowed_on"])
    ).days == Settings().loan_days
    url = f"{path}/{row['id']}"
    assert ok(await borrow(h), 409)["error"]["code"] == "ALREADY_BORROWED"
    assert ok(await api.get(book, headers=h))["available"] == 0
    ok(await api.put(book, headers=h, json=data), 403)
    ok(await api.get(url, headers=other), 404)
    ok(await api.get(f"{P}/users/{uid}", headers=other), 403)
    ok(await api.get(f"{path}?user_id={uid}", headers=other), 403)
    assert ok(await api.get(path + "?status=active", headers=h))["items"] == [row]
    ok(await api.delete(url, headers=admin), 409)
    ok(await api.delete(book, headers=admin), 409)
    ok(await api.delete(f"{P}/users/{uid}", headers=admin), 409)
    update = {"status": "returned"}
    ok(await api.put(url, json=update, headers=other), 404)
    returned = ok(await api.put(url, json=update, headers=h))
    assert returned["returned_on"] and returned["fine_rub"] == 0
    assert ok(await api.put(url, json=update, headers=h)) == returned
    assert ok(await api.get(url, headers=h)) == returned
    assert ok(await api.get(book, headers=h))["available"] == 1
    ok(await api.delete(url, headers=admin), 204)
    ok(await api.get(url, headers=admin), 404)
    for uid, _ in people:
        ok(await api.delete(f"{P}/users/{uid}", headers=admin), 204)


async def test_scans(api, admin, entry):
    ident, _ = entry
    path = f"{P}/books/{ident}/scans/8"
    ok(await api.get(path, headers=admin), 404)

    async def send(blob):
        return await api.post(path, headers=admin, files={"file": ("test.png", blob, "image/png")})

    ok(await send(b"bad"), 422)
    ok(await send(b"x" * (5 * 1024 * 1024 + 1)), 413)
    for size in (10, 15):
        buf = BytesIO()
        Image.new("RGB", (size, size), "white").save(buf, "PNG")
        assert ok(await send(buf.getvalue()))["page"] == 8
        response = await api.get(path, headers=admin)
        assert response.headers["content-type"] == "image/jpeg"
        assert Image.open(BytesIO(response.content)).width == size
    ok(await api.delete(f"{P}/books/{ident}", headers=admin), 409)
    ok(await api.delete(path, headers=admin), 204)
    ok(await api.get(path, headers=admin), 404)


async def test_two_copies_and_stock_guard(api, admin, entry):
    ident, data = entry
    book = f"{P}/books/{ident}"
    ok(await api.put(book, headers=admin, json={**data, "copies": 2}))
    users = await asyncio.gather(reader(api), reader(api))
    issued = []
    for _, headers in users:
        row = ok(await api.post(P + "/borrowings", headers=headers, json={"book_id": ident}), 201)
        issued.append(f"{P}/borrowings/{row['id']}")
    assert (
        ok(await api.put(book, headers=admin, json=data), 409)["error"]["code"] == "COPIES_IN_USE"
    )
    assert ok(await api.get(book, headers=admin))["copies"] == 2
    for url, (uid, headers) in zip(issued, users, strict=True):
        ok(await api.put(url, headers=headers, json={"status": "returned"}))
        ok(await api.delete(url, headers=admin), 204)
        ok(await api.delete(f"{P}/users/{uid}", headers=admin), 204)
    assert ok(await api.get(book, headers=admin))["available"] == 2


async def test_unknown_route_and_bad_id(api, admin):
    for path, status in [("/missing", 404), ("/books/0", 422), ("/books/2147483648", 422)]:
        response = await api.get(P + path, headers=admin)
        body = ok(response, status)
        assert "code" in body["error"] and body["request_id"] == response.headers["x-request-id"]

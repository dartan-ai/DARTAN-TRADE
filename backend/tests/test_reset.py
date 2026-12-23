"""Contraseña olvidada: código de un solo uso creado en el equipo."""

import json
import time
from pathlib import Path

import pytest
from conftest import PASSWORD
from test_account import LOGIN, enable

from app.core import reset

NEW = "otra-clave-distinta-2"


@pytest.fixture
def path(settings):
    return Path(settings.reset_file)


async def test_reset_changes_the_password_once(client, path):
    old = client.cookies["dartan_session"]
    code = reset.create(path)
    assert code.replace("-", "") not in path.read_text()
    client.cookies.clear()
    body = {"reset_code": f" {code.lower()} ", "new": NEW}
    assert (await client.post("/api/auth/reset", json={**body, "new": "corta"})).status_code == 422
    r = await client.post("/api/auth/reset", json=body)
    assert r.status_code == 200 and r.json() == {"username": "owner"}
    assert (await client.get("/api/auth/me")).status_code == 200  # ya está dentro
    assert not path.exists() and (await client.post("/api/auth/reset", json=body)).status_code == 403
    client.cookies.clear()
    assert (await client.get("/api/auth/me", headers={"cookie": f"dartan_session={old}"})).status_code == 401
    assert (await client.post("/api/auth/login", json=LOGIN)).status_code == 401
    assert (await client.post("/api/auth/login", json={**LOGIN, "password": NEW})).status_code == 200


async def test_reset_needs_a_valid_code(client, path):
    client.cookies.clear()
    body = {"reset_code": "ABCD-EFGH", "new": NEW}
    assert (await client.post("/api/auth/reset", json=body)).status_code == 403  # nadie ha creado ninguno
    code = reset.create(path)
    saved = json.loads(path.read_text())
    path.write_text(json.dumps({**saved, "expires": time.time() - 1}))
    assert (await client.post("/api/auth/reset", json={**body, "reset_code": code})).status_code == 403
    code = reset.create(path)
    codes = [(await client.post("/api/auth/reset", json=body)).status_code for _ in range(4)]
    assert codes == [403, 403, 403, 429]
    assert (await client.post("/api/auth/reset", json={**body, "reset_code": code})).status_code == 429
    assert (await client.post("/api/auth/login", json=LOGIN)).status_code == 200


async def test_reset_respects_the_second_step(client, path):
    _, recovery = await enable(client)
    client.cookies.clear()
    body = {"reset_code": reset.create(path), "new": NEW}
    r = await client.post("/api/auth/reset", json=body)
    assert r.json()["code"] == "code_required" and path.exists()
    assert (await client.post("/api/auth/reset", json={**body, "code": recovery[0]})).status_code == 200
    client.cookies.clear()
    assert (await client.post("/api/auth/login", json={"username": "owner", "password": PASSWORD})).status_code == 401

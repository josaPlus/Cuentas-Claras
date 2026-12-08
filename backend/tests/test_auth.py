async def test_health_sin_db(client):
    r = await client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True}


async def test_login_correcto(client):
    r = await client.post(
        "/api/auth/login", json={"email": "CAJA@test.mx ", "password": "secreta123"}
    )
    assert r.status_code == 200
    assert r.json()["user"]["email"] == "caja@test.mx"
    assert "cc_session" in r.cookies

    r = await client.get("/api/auth/me")
    assert r.status_code == 200
    assert r.json()["user"]["name"]


async def test_login_incorrecto(client):
    r = await client.post("/api/auth/login", json={"email": "caja@test.mx", "password": "mal"})
    assert r.status_code == 401
    assert r.json()["detail"] == "Correo o contraseña incorrectos."


async def test_me_sin_sesion(client):
    r = await client.get("/api/auth/me")
    assert r.status_code == 401


async def test_logout(caja):
    r = await caja.post("/api/auth/logout")
    assert r.status_code == 200
    caja.cookies.clear()
    r = await caja.get("/api/auth/me")
    assert r.status_code == 401


async def test_api_desconocida_es_404(client):
    r = await client.get("/api/no-existe")
    assert r.status_code == 404

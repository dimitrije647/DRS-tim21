def test_unknown_route_returns_json_404(client):
    response = client.get("/api/does-not-exist")

    assert response.status_code == 404
    assert response.get_json()["error"]["code"] == "NOT_FOUND"


def test_wrong_method_returns_json_405(client):
    response = client.post("/api/health")

    assert response.status_code == 405
    assert response.get_json()["error"]["code"] == "METHOD_NOT_ALLOWED"


def test_unexpected_exception_returns_generic_500(app):
    @app.get("/api/test-crash")
    def crash():
        raise RuntimeError("secret internal detail")

    response = app.test_client().get("/api/test-crash")

    assert response.status_code == 500
    body = response.get_json()
    assert body["error"]["code"] == "INTERNAL_SERVER_ERROR"
    assert "secret internal detail" not in response.get_data(as_text=True)


def test_cors_allows_configured_client_origin(client):
    response = client.get("/api/health", headers={"Origin": "http://localhost:5173"})

    assert response.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"


def test_cors_rejects_unknown_origin(client):
    response = client.get("/api/health", headers={"Origin": "http://evil.example"})

    assert "Access-Control-Allow-Origin" not in response.headers

from app import create_app


def test_health_endpoint():
    flask_app = create_app()
    flask_app.config["TESTING"] = True
    client = flask_app.test_client()

    response = client.get("/health")

    assert response.status_code == 200
    assert response.get_json() == {"status": "ok", "service": "slotpulse"}
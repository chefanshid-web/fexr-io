from services.auth_service import create_refresh_token


def test_rotation_and_session_isolation(client, db_session, test_user):
    first, other = [create_refresh_token(db_session, test_user.id) for _ in range(2)]

    def post(route, token):
        return client.post("/api/v1/auth/" + route, json={"refresh_token": token})

    rotated = post("refresh", first).json()["refresh_token"]
    assert post("refresh", first).status_code == 401
    assert post("logout", rotated).status_code == 200
    assert post("refresh", rotated).status_code == 401
    assert post("refresh", other).status_code == 200

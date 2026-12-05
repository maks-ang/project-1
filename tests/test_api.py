import pytest
from app.model import Application
from unittest.mock import patch
from app.cache import redis_client, application_key
import redis


def test_create_application(client, application_payload, auth_headers):
    response = client.post("/applications", json=application_payload | {"customer_name": "   Max "},
                           headers=auth_headers)
    assert response.status_code == 201
    body = response.json()

    assert response.status_code == 201
    assert isinstance(body["id"], int) and body["id"] > 0
    assert body["customer_name"] == "Max"
    assert body["phone"] == "123"
    assert body["order_details"] == "test text for testing"


def test_get_applications(client, create_application, auth_headers):
    response = client.get(f"/applications/{create_application['id']}", headers=auth_headers)

    assert response.status_code == 200
    assert response.json() == {"id": create_application["id"], "customer_name": "Max", "phone": "123",
                               "order_details": "test text for testing", "status": "new"}


@pytest.mark.parametrize("change, loc", [
    ({"customer_name": "   "}, "customer_name"),
    ({"customer_name": "M" * 21}, "customer_name"),
    ({"email": "blabla"}, "email"),
])
def test_create_application_invalid(client, application_payload, change, loc, auth_headers):
    response = client.post("/applications", json=application_payload | change, headers=auth_headers)

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", loc]


def test_create_application_no_name(client, application_payload, auth_headers):
    del application_payload["customer_name"]
    response = client.post("/applications", json=application_payload, headers=auth_headers)

    assert response.status_code == 422
    assert response.json()["detail"][0]["type"] == "missing"


def test_create_application_too_long_name(client, application_payload, auth_headers):
    response = client.post("/applications", json=application_payload | {"customer_name": "M" * 21},
                           headers=auth_headers)

    assert response.json()["detail"][0]["type"] == "string_too_long"


def test_list_applications_no_match(client, create_application, auth_headers):
    response = client.get("/applications?status=done", headers=auth_headers)

    assert response.status_code == 200
    assert response.json() == []


def test_list_applications_default_order(client, three_apps, auth_headers):
    ids = [app["id"] for app in three_apps]
    response = client.get("/applications", headers=auth_headers)

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == ids


def test_applications_desc_order(client, three_apps, auth_headers):
    ids = [app["id"] for app in three_apps]
    response = client.get("/applications?order=desc", headers=auth_headers)

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == ids[::-1]


def test_applications_limit(client, three_apps, auth_headers):
    ids = [app["id"] for app in three_apps]
    response = client.get("/applications?limit=2", headers=auth_headers)

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == ids[:2]


def test_applications_filter_status(client, db_session, three_apps, auth_headers):
    db_session.get(Application, three_apps[1]["id"]).status = "done"
    db_session.flush()
    response = client.get("/applications?status=new", headers=auth_headers)

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [three_apps[0]["id"], three_apps[2]["id"]]


def test_applications_params(client, db_session, three_apps, auth_headers):
    db_session.get(Application, three_apps[1]["id"]).status = "done"
    db_session.flush()
    response = client.get("/applications", params={"status": "new", "order": "desc", "limit": 1}, headers=auth_headers)

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [three_apps[2]["id"]]


@pytest.mark.parametrize("limit", [1, 100])
def test_applications_check_limits(client, three_apps, limit, auth_headers):
    ids = [app["id"] for app in three_apps]
    response = client.get("/applications", params={"limit": limit}, headers=auth_headers)

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == ids[:limit]


def test_application_default_limit(client, application_payload, auth_headers):
    ids = [client.post("/applications", json=application_payload, headers=auth_headers).json()["id"] for _ in range(21)]
    response = client.get("/applications", headers=auth_headers)

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == ids[:20]


def test_application_filter_status_no_change(client, db_session, three_apps, auth_headers):
    ids = [app["id"] for app in three_apps]
    db_session.get(Application, ids[1]).status = "done"
    db_session.flush()

    response = client.get("/applications", params={"status": "new"}, headers=auth_headers)
    assert [item["id"] for item in response.json()] == [ids[0], ids[2]]

    all_response = client.get("/applications", headers=auth_headers)
    assert [item["id"] for item in all_response.json()] == ids


def test_application_filter_limit_no_change(client, three_apps, auth_headers):
    ids = [app["id"] for app in three_apps]

    response = client.get("/applications", params={"limit": 2}, headers=auth_headers)
    assert [item["id"] for item in response.json()] == ids[:2]

    all_response = client.get("/applications", headers=auth_headers)
    assert [item["id"] for item in all_response.json()] == ids


@pytest.mark.parametrize("current, new", [
    ("new", "processing"),
    ("processing", "done"),
    ("processing", "processing"),
])
def test_patch_status_ok(client, application_status, current, new, auth_headers):
    application = application_status(status=current)
    response = client.patch(f"/applications/{application.id}/status", json={"status": new}, headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["status"] == new
    assert response.json()["id"] == application.id
    assert client.get(f"/applications/{application.id}", headers=auth_headers).json()["status"] == new


def test_unauthorized_user(client):
    response = client.post("/applications")

    assert response.status_code == 401


def test_other_user(client, other_headers, application_status):
    application = application_status()
    response = client.get(f"/applications/{application.id}", headers=other_headers)
    assert response.status_code == 403


def test_get_application_cache_hit(client, db_session, create_application, auth_headers):
    application_id = create_application["id"]

    with patch.object(db_session, "get", wraps=db_session.get) as spy:
        client.get(f"/applications/{application_id}", headers=auth_headers)
        client.get(f"/applications/{application_id}", headers=auth_headers)
    models = [calls.args[0] for calls in spy.call_args_list]
    count = models.count(Application)

    assert count == 1


def test_patch_application_cache(client, db_session, create_application, auth_headers):
    application_id = create_application["id"]
    client.get(f"/applications/{application_id}", headers=auth_headers)
    client.patch(f"/applications/{application_id}/status", json={"status": "processing"}, headers=auth_headers)
    response = client.get(f"/applications/{application_id}", headers=auth_headers)

    assert response.json()["status"] == "processing"


def test_get_application_cache_403(client, db_session, create_application, auth_headers, other_headers):
    application_id = create_application["id"]
    client.get(f"/applications/{application_id}", headers=auth_headers)

    assert redis_client.get(application_key(application_id)) is not None

    response = client.get(f"/applications/{application_id}", headers=other_headers)

    assert response.status_code == 403


def test_ttl_cache_check(client, db_session, create_application, auth_headers):
    application_id = create_application["id"]
    client.get(f"/applications/{application_id}", headers=auth_headers)
    ttl = redis_client.ttl(application_key(application_id))

    assert 0 < ttl <= 60


def test_get_redis_error(client, db_session, create_application, auth_headers):
    application_id = create_application["id"]

    with patch.object(redis_client, "get", side_effect=redis.ConnectionError):
        response = client.get(f"/applications/{application_id}", headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["customer_name"] == create_application["customer_name"]


def test_ser_redis_error(client, db_session, create_application, auth_headers):
    application_id = create_application["id"]

    with patch.object(redis_client, "set", side_effect=redis.ConnectionError):
        response = client.get(f"/applications/{application_id}", headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["customer_name"] == create_application["customer_name"]
    assert redis_client.get(application_key(application_id)) is None


def test_patch_redis_error(client, db_session, create_application, auth_headers):
    application_id = create_application["id"]

    with patch.object(redis_client, "delete", side_effect=redis.ConnectionError):
        response = client.patch(f"/applications/{application_id}/status", json={"status": "processing"},
                                headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["status"] == "processing"
    assert db_session.get(Application, application_id).status == "processing"


def test_db_error(client, auth_headers, stop_db):
    response = client.get("/applications", headers=auth_headers)

    assert response.status_code == 503
    assert "password=secret123" not in response.text

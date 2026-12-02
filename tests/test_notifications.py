from sqlalchemy import select
from app.model import Notification
from app.services.notification_service import save_notification


def test_send_message(client, auth_headers, application_payload, stop_rabbitmq):
    response = client.post("/applications", json=application_payload, headers=auth_headers)

    assert response.status_code == 201
    assert len(stop_rabbitmq) == 1
    assert stop_rabbitmq[0][0] == response.json()["id"]
    assert stop_rabbitmq[0][1] == f"Заявка {response.json()["id"]} создана"


def test_duplicate_notification(db_session, create_application):
    application_id = create_application["id"]
    first_check = save_notification(session=db_session, application_id=application_id, text="test text",
                                    message_id="message_1")
    second_check = save_notification(session=db_session, application_id=application_id, text="test text",
                                     message_id="message_1")
    rows = db_session.scalars(select(Notification).where(Notification.application_id == application_id)).all()

    assert first_check is not None
    assert second_check is None
    assert len(rows) == 1

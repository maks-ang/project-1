import logging, json, time
from sqlalchemy.orm import Session
from sqlalchemy import select, func
from app.model import Outbox
from app.messaging.producer import publish_notification
from app.database import SessionLocal

logger = logging.getLogger(__name__)


def send_message(db: Session):
    rows = db.scalars(select(Outbox).where(Outbox.sent_at.is_(None)).order_by(Outbox.id)).all()
    sent = 0
    for row in rows:
        try:
            data = json.loads(row.payload)
            publish_notification(data["application_id"], data["text"], row.message_id)
        except Exception:
            logger.exception("сообщение не отправлено: %s", row.id)
            break
        row.sent_at = func.now()
        db.commit()
        sent += 1
    return sent


def main():
    while True:
        try:
            with SessionLocal() as db:
                count = send_message(db)
            if count:
                logger.info("отправлено: %s", count)
        except Exception:
            logger.exception("проход не удался")
        time.sleep(1)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    logging.getLogger("pika").setLevel(logging.WARNING)
    main()

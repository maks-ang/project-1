import json, time, pika
from app import config
from app.database import SessionLocal
from app.services.notification_service import save_notification

MAX_TRIES = 3


class TemporaryError(Exception):
    pass


def work(ch, method, properties, body):
    headers = properties.headers or {}
    tries = headers.get("tries", 0)
    message_id = properties.message_id
    print("количество попыток:", tries)
    try:
        data = json.loads(body)
        if data["text"] == "temp":
            raise TemporaryError()
        with SessionLocal() as session:
            notification_id = save_notification(session=session, application_id=data["application_id"],
                                                text=data["text"], message_id=message_id, )
            print("повторная доставка", method.redelivered)
            if notification_id is None:
                print("дубликат")
            else:
                print("сообщение обработано:", data["text"])
        time.sleep(10)
    except TemporaryError:
        if tries + 1 < MAX_TRIES:
            ch.basic_publish(exchange="", routing_key="applications", body=body,
                             properties=pika.BasicProperties(delivery_mode=pika.DeliveryMode.Persistent,
                                                             headers={"tries": tries + 1}, message_id=message_id))
            ch.basic_ack(delivery_tag=method.delivery_tag)
        else:
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
    except Exception as e:
        print(e, method.redelivered)
        ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)
    else:
        ch.basic_ack(delivery_tag=method.delivery_tag)


connection = pika.BlockingConnection(pika.ConnectionParameters(host=config.settings.rabbitmq_host))
channel = connection.channel()
channel.exchange_declare(exchange="trash", exchange_type="direct", durable=True)
channel.queue_declare(queue="applications.dead", durable=True)
channel.queue_bind(queue="applications.dead", exchange="trash", routing_key="applications")
channel.queue_declare(queue="applications", durable=True,
                      arguments={"x-dead-letter-exchange": "trash", "x-dead-letter-routing-key": "applications"})
channel.basic_qos(prefetch_count=1)
channel.basic_consume(queue="applications", on_message_callback=work)
channel.start_consuming()

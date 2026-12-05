import pika, json, uuid
from app import config


def publish_notification(application_id: int, text: str) -> None:
    connection = pika.BlockingConnection(
        pika.ConnectionParameters(host=config.settings.rabbitmq_host, socket_timeout=2, stack_timeout=3))
    channel = connection.channel()
    channel.queue_declare(queue="applications", durable=True,
                          arguments={"x-dead-letter-exchange": "trash", "x-dead-letter-routing-key": "applications"})
    channel.basic_publish(exchange="", routing_key="applications",
                          body=json.dumps({"application_id": application_id, "text": text}),
                          properties=pika.BasicProperties(delivery_mode=pika.DeliveryMode.Persistent,
                                                          message_id=str(uuid.uuid4())))
    connection.close()

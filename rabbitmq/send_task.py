import json, sys, pika, uuid

connection = pika.BlockingConnection(pika.ConnectionParameters(host='localhost'))
label = sys.argv[3] if len(sys.argv) > 3 else str(uuid.uuid4())
channel = connection.channel()
channel.queue_declare(queue="applications", durable=True,
                      arguments={"x-dead-letter-exchange": "trash", "x-dead-letter-routing-key": "applications"})
channel.basic_publish(exchange="", routing_key="applications",
                      body=json.dumps({"application_id": int(sys.argv[1]), "text": sys.argv[2]}),
                      properties=pika.BasicProperties(delivery_mode=pika.DeliveryMode.Persistent, message_id=label))
connection.close()

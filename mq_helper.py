import pika
import time
import json
import logging
import os

def get_rabbitmq_connection():
    # Tenta conectar ao RabbitMQ (útil ao subir via docker-compose)
    timeout = 30
    credentials = pika.PlainCredentials('admin', 'admin')
    while timeout > 0:
        try:
            connection = pika.BlockingConnection(pika.ConnectionParameters(host='rabbitmq', port=5672, credentials=credentials))
            return connection
        except Exception:
            time.sleep(2)
            timeout -= 2
    raise Exception("Falha ao conectar no RabbitMQ.")

def publish_event(exchange, routing_key, message):
    try:
        conn = get_rabbitmq_connection()
        channel = conn.channel()
        channel.exchange_declare(exchange=exchange, exchange_type='direct')
        channel.basic_publish(exchange=exchange, routing_key=routing_key, body=json.dumps(message))
        conn.close()
        return True
    except Exception as e:
        logging.error(f"Erro publicando {routing_key}: {e}")
        return False

def consume_events(queue_name, routing_key, callback, exchange='promo_exchange'):
    conn = get_rabbitmq_connection()
    channel = conn.channel()
    channel.exchange_declare(exchange=exchange, exchange_type='direct')
    channel.queue_declare(queue=queue_name)
    channel.queue_bind(exchange=exchange, queue=queue_name, routing_key=routing_key)

    def on_message(ch, method, properties, body):
        try:
            msg = json.loads(body)
            callback(msg)
            ch.basic_ack(delivery_tag=method.delivery_tag)
        except Exception as e:
            logging.error(f"Erro ao processar: {e}")
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)

    channel.basic_consume(queue=queue_name, on_message_callback=on_message)
    channel.start_consuming()

import logging
import requests
from mq_helper import consume_events, publish_event

logging.basicConfig(level=logging.INFO)

# Config Resend (simulado ou real)
RESEND_API_KEY = "re_123456789" # Pode ser deixado dummy para o trabalho

def enviar_email(para, assunto, mensagem):
    try:
        logging.info(f"Enviando e-mail para: {para} - Assunto: {assunto}")
        headers = {"Authorization": f"Bearer {RESEND_API_KEY}", "Content-Type": "application/json"}
        payload = {
            "from": "Acme <onboarding@resend.dev>",
            "to": [para],
            "subject": assunto,
            "html": f"<p>{mensagem}</p>"
        }
        # Descomente a linha abaixo para realizar a chamada real a API Resend
        # response = requests.post("https://api.resend.com/emails", json=payload, headers=headers)
        # logging.info(f"Resend HTTP Status: {response.status_code}")
    except Exception as e:
        logging.error(f"Erro ao enviar email: {e}")

def router_notificacao(msg):
    # Precisamos saber se e publicada ou destaque, entao vamos rotear baseado em uma logica basica
    # Porem consume_events nao nos da a routing_key diretamente no callback simplificado.
    # Mas como passamos a msg inteira, podemos olhar o conteudo.
    if 'destaque' in msg and msg.get('destaque') == False:
        pass # e um publicada que nao e destaque

# Vamos separar em duas filas e duas funcoes!
import pika
import json
from mq_helper import get_rabbitmq_connection

def notificacao_consumidor():
    conn = get_rabbitmq_connection()
    channel = conn.channel()
    channel.exchange_declare(exchange='promo_exchange', exchange_type='direct')
    
    queue_name = 'notificacao_queue'
    channel.queue_declare(queue=queue_name)
    channel.queue_bind(exchange='promo_exchange', queue=queue_name, routing_key='promocao.publicada')
    channel.queue_bind(exchange='promo_exchange', queue=queue_name, routing_key='promocao.destaque')

    def on_message(ch, method, properties, body):
        try:
            rk = method.routing_key
            msg = json.loads(body)
            
            if rk == 'promocao.publicada':
                nome = msg.get('nome')
                categoria = msg.get('categoria')
                email_loja = msg.get('loja_email')
                enviar_email(email_loja, "Promoção Aprovada", f"Sua promoção '{nome}' foi aprovada e publicada.")
                # Publicar promocao.categoria para o Gateway enviar SSE de categoria
                publish_event('promo_exchange', 'promocao.categoria', msg)
                
            elif rk == 'promocao.destaque':
                # No destaque, recebemos o ID. Ideal seria buscar no banquinho,
                # porem, para simplificar, enviamos email genérico com ID.
                # (Sendo perfeito, MS Promocao ou MS Ranking deveriam mandar o email_loja tbm,
                # para simplicidade total ignoramos o fetch e mandamos um email simulado).
                enviar_email("loja_dummy@email.com", "Hot Deal!", f"Sua promoção {msg.get('id')} virou Hot Deal!")
                
            ch.basic_ack(delivery_tag=method.delivery_tag)
        except Exception as e:
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)

    logging.info("MS Notificacao iniciado...")
    channel.basic_consume(queue=queue_name, on_message_callback=on_message)
    channel.start_consuming()

if __name__ == '__main__':
    notificacao_consumidor()

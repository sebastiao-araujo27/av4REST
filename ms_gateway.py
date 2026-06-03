from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from flask_sse import sse
import threading
import uuid
import json
from mq_helper import publish_event, get_rabbitmq_connection
import mq_helper

app = Flask(__name__)
CORS(app)
app.config["REDIS_URL"] = "redis://redis:6379"
app.register_blueprint(sse, url_prefix='/stream')

# Memória local no Gateway (já que não há DB central e ele fornece a REST API p/ consultas)
# Formato: { "promo_id": { ... dados da promo ... } }
promos_ativas = {}
# Interesses dos usuários (simples): user_id -> list of categories
user_interests = {}

@app.route('/')
def index():
    return send_from_directory('.', 'frontend.html')

@app.route('/promo', methods=['POST'])
def cadastra_promo():
    # Loja cadastra promoção (recebe dados + assinatura)
    data = request.json
    # Publica evento de promoção recebida p/ o MS Promocao
    publish_event('promo_exchange', 'promocao.recebida', data)
    return jsonify({"status": "recebida para processamento"}), 202

@app.route('/promo', methods=['GET'])
def lista_promos():
    return jsonify(list(promos_ativas.values())), 200

# Endpoint auxiliar apenas para o Trabalho: assina as requisições da Loja
@app.route('/sign', methods=['POST'])
def assinar_dados():
    from keys import sign_data
    assinatura = sign_data(request.json)
    return jsonify({"assinatura": assinatura}), 200

@app.route('/vote', methods=['POST'])
def votar():
    data = request.json
    publish_event('promo_exchange', 'promocao.voto', data)
    return jsonify({"status": "voto recebido"}), 202

@app.route('/interest/<user_id>', methods=['POST'])
def registrar_interesse(user_id):
    categoria = request.json.get('categoria')
    if user_id not in user_interests:
        user_interests[user_id] = []
    if categoria not in user_interests[user_id]:
        user_interests[user_id].append(categoria)
    return jsonify({"status": "interesse registrado", "interesses": user_interests[user_id]}), 200

@app.route('/interest/<user_id>', methods=['DELETE'])
def cancelar_interesse(user_id):
    categoria = request.json.get('categoria')
    if user_id in user_interests and categoria in user_interests[user_id]:
        user_interests[user_id].remove(categoria)
    return jsonify({"status": "interesse removido", "interesses": user_interests.get(user_id, [])}), 200

# ------- RabbitMQ Consumer Background Thread ------- 
def gateway_consumer():
    conn = get_rabbitmq_connection()
    channel = conn.channel()
    channel.exchange_declare(exchange='promo_exchange', exchange_type='direct')
    
    # Para receber published, destaque e categoria
    queue_name = 'gateway_queue'
    channel.queue_declare(queue=queue_name)
    channel.queue_bind(exchange='promo_exchange', queue=queue_name, routing_key='promocao.publicada')
    channel.queue_bind(exchange='promo_exchange', queue=queue_name, routing_key='promocao.destaque')
    channel.queue_bind(exchange='promo_exchange', queue=queue_name, routing_key='promocao.categoria')

    def on_message(ch, method, properties, body):
        try:
            msg = json.loads(body)
            rk = method.routing_key
            
            if rk == 'promocao.publicada':
                promo_id = msg.get('id')
                promos_ativas[promo_id] = msg
            
            elif rk == 'promocao.destaque':
                promo_id = msg.get('id')
                if promo_id in promos_ativas:
                    promos_ativas[promo_id]['destaque'] = True
                # Envia notificação SSE p/ todos (hot deals vão p/ todos)
                with app.app_context():
                    sse.publish(msg, type='hot_deal')
            
            elif rk == 'promocao.categoria':
                categoria = msg.get('categoria')
                # Filtra os usuários interessados e envia SSE (para simplificar, enviaremos com
                # um canal (channel) com o nome da categoria, que o frontend assina)
                with app.app_context():
                    sse.publish(msg, channel=categoria, type='nova_promo')

            ch.basic_ack(delivery_tag=method.delivery_tag)
        except Exception as e:
            ch.basic_nack(delivery_tag=method.delivery_tag, requeue=False)

    channel.basic_consume(queue=queue_name, on_message_callback=on_message)
    channel.start_consuming()

if __name__ == '__main__':
    threading.Thread(target=gateway_consumer, daemon=True).start()
    app.run(host='0.0.0.0', port=5000)

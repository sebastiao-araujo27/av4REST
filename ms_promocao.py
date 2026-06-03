import json
import uuid
import logging
from mq_helper import consume_events, publish_event
from keys import verify_signature

logging.basicConfig(level=logging.INFO)

def processar_promocao(msg):
    # O payload da loja tem "dados" e "assinatura"
    dados = msg.get('dados')
    assinatura = msg.get('assinatura')
    
    if not dados or not assinatura:
        logging.warning("Promocao rejeitada: Faltando dados ou assinatura.")
        return

    # Validar assinatura
    if verify_signature(dados, assinatura):
        logging.info(f"Assinatura VÁLIDA. Publicando promoção: {dados.get('nome')}")
        # Gerar ID e publicar promocao.publicada
        dados['id'] = str(uuid.uuid4())
        dados['score'] = 0
        dados['destaque'] = False
        publish_event('promo_exchange', 'promocao.publicada', dados)
    else:
        logging.warning("Promocao rejeitada: Assinatura INVÁLIDA.")

if __name__ == '__main__':
    logging.info("MS Promocao iniciado. Aguardando promocoes recebidas...")
    consume_events('promocao_recebida_queue', 'promocao.recebida', processar_promocao)

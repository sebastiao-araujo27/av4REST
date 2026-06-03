import logging
from mq_helper import consume_events, publish_event

logging.basicConfig(level=logging.INFO)

# Banco em memoria do score
scores = {}
HOT_DEAL_THRESHOLD = 3
hot_deals_identificados = set()

def processar_voto(msg):
    promo_id = msg.get('promo_id')
    voto = msg.get('voto') # +1 ou -1
    # Assumindo que a validacao de um suposto usuario seria aqui.
    # Mas como pediu codigo mais simples possivel, so valida existencia do ID
    if not promo_id:
        return
        
    scores[promo_id] = scores.get(promo_id, 0) + voto
    logging.info(f"Voto computado p/ {promo_id}. Score atual: {scores[promo_id]}")
    
    # Identifica hot deal
    if scores[promo_id] >= HOT_DEAL_THRESHOLD and promo_id not in hot_deals_identificados:
        hot_deals_identificados.add(promo_id)
        logging.info(f"HOT DEAL ALCANCADO p/ promo_id: {promo_id}")
        publish_event('promo_exchange', 'promocao.destaque', {"id": promo_id})

if __name__ == '__main__':
    logging.info("MS Ranking iniciado. Aguardando votos...")
    consume_events('ranking_voto_queue', 'promocao.voto', processar_voto)

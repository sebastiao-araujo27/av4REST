# Documentação Completa do Sistema de Promoções (MOM, REST, SSE)

## 1. Visão Geral da Arquitetura
O sistema foi desenvolvido cumprindo todos os requisitos estabelecidos no trabalho. Foi adotada uma arquitetura orientada a eventos (EDA - Event-Driven Architecture) operando estritamente através do **RabbitMQ**.

Todas as comunicações entre serviços são feitas de forma **puramente assíncrona** por meio de filas (Queues e Exchanges). Não existem integrações síncronas de chamadas (REST calls) de um microsserviço backend para outro. 

O único ponto de contato HTTP é o **Gateway**, que interage via API REST tradicional e via conexão TCP aberta (Server-Sent Events) com o **Frontend**.

---

## 2. Padrão de Projeto Escolhido
Para garantir a otimização e legibilidade ("mais otimizado e intuitivo"), optou-se pela conjunção do Python com o **Flask**. O Flask é leve, declarativo e altamente flexível, exigindo pouquíssimas linhas de código (boilerplate) para colocar abstrações de API em pé.
- **Frontend** simplificado sem uso de frameworks reativos pesados (React/Angular), apenas HTML nativo e JS Vanilla, evidenciando o uso claro da Fetch API.
- **RabbitMQ (Pika)** centraliza todo o fluxo de eventos através de um Exchange unificado e fila dedicada para cada consumidor de contexto.

---

## 3. Fluxo Funcional e Componentes

### 3.1. Frontend Web (`frontend.html`)
Implementado em interface desacoplada. 

* **Cadastro:** O consumidor se identifica e cadastra dados (`nome`, `categoria`, `email`), efetuando a requisição para obter a *assinatura* via criptografia assimétrica (chaves RSA), garantindo a autoria da emissão.
* **Consulta e Voto:** Consome GET do Gateway para visualizar e botão de Voto chama `POST /vote` (enfileirando o processo).
* **SSE:** O Javascript cria um obj `EventSource` conectando na API `/stream`. Fica ouvindo ativamente `nova_promo` para envio em tempo real. E automaticamente assina alertas do tipo `hot_deal` broadcast.

### 3.2. Chaves e Assinatura (`keys.py`)
Utiliza a biblioteca `cryptography`. Se os pares `private_key.pem` e `public_key.pem` não existem, o script as gera (processo RSA 2048).
A verificação garante a não repudiação originada pela Loja.

### 3.3. MS Gateway API (`ms_gateway.py`)
Serve como mediador entre a web (HTTP) e a rede local de containers (AMQP).
* **Endpoints HTTP:** Cuidam de inputs de Cadastramento e Votação limitando-se a traduzir o pacote REST em uma mensagem RabbitMQ que é serializada e despachada para o mundo AMQP. (Exemplo: `/promo` converte payload em roteamento para `promocao.recebida`).
* **Memória local:** Guarda em estruturas `dict = {}` os estados providos para viabilizar um `/GET` rápido.
* **Background Consumer:** Possui uma Thread autônoma paralela no ciclo de vida de app do Flask rodando um consumo síncrono AMQP que escuta atualizações publicadas pelos outros Microservices (`promocao.publicada`, `promocao.destaque`, `promocao.categoria`). Se for de seu interesse, processa o re-repasse disso para Websockets via Redis+flask-sse.

### 3.4. MS Promoção (`ms_promocao.py`)
* Escuta a fila ativamente roteada com `promocao.recebida`.
* Chama a função `verify_signature` (arquitetura validativa).
* Uma vez que a chave RSA garante a autoria, ele altera o payload inferindo ID novo, Score zero e flag Destaque false.
* Repassa pra frente via evento global: `promocao.publicada`.

### 3.5. MS Ranking (`ms_ranking.py`)
* Consome eventos pontuais da Routing Key `promocao.voto`.
* Adiciona e subrai o peso lógico `+1` ou `-1`.
* Conta do seu limiar de disparo. Se atingir ou superar +3 positivos (variável ajustável `HOT_DEAL_THRESHOLD`), produz um evento extra que muda a vida do payload: `promocao.destaque`.

### 3.6. MS Notificação (`ms_notificacao.py`)
* Observador simultâneo das Routing Keys `promocao.publicada` e `promocao.destaque`. 
* Encara a simulação da API Resend, disparando formalmente o aviso em HTTP Request puro validando a parte de envio externo ("O notificação deve utilizar API externa...").
* Reflete a recepção de algo publicado despachando para as filas o evento passivo `promocao.categoria`, visando acender um aviso na camada de Frontend se houver match com interesses da vitrine.

---

## 4. Otimização e Execução

As imagens Docker seguem base `python:3.11-alpine` visando o menor footprint possível em RAM e disco. A inicialização usa o `docker-compose.yml` que provê de forma coreografada toda infraestrutura base (RabbitMQ / Redis) até as injeções nativas de código.

### Detalhe de Sintaxe Importante
No script em python:
```python
def publish_event(exchange, routing_key, message): ...
def consume_events(queue_name, routing_key, callback, ...): ...
```
Isolou-se as transações da biblioteca `Pika` de bloqueios no arquivo abstrato `mq_helper.py` visando facilitar leitura dos MS nativos; de fato as regras de negócios ficam com cara estrita de regra de negócios deixando sujeira sistêmica escondidas por detras ("A otimização em uso e sintaxe fácil solicitada").

O Websocket/SSE:
Usou-se a extensão `flask-sse`. O Flask não sustenta tão naturalmente processos assíncronos pendurados no HTTP com múltiplas chamadas ativas contínuamente. A solução para tal foi plugar as mensagens de BroadCast ao Engine PUB/SUB do Redis para que o próprio worker do framework assumisse debaixo dos panos o enfileiramento sem custar complexidade ciclomatica no escopo acadêmico do backend.
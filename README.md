# Agente de Suporte para Cobranças

Agente com IA que atende clientes de um serviço de assinaturas: consulta faturas
e pagamentos por uma API REST e responde dúvidas como "por que fui cobrado duas vezes?".

> 🚧 Em desenvolvimento. Este README vai ganhar arquitetura, prints e resultados da avaliação no dia 7.

## Stack

- Python 3.11+ e FastAPI
- PostgreSQL 17 (via Docker) e SQLAlchemy 2
- Faker para os dados fictícios
- pytest

## Como rodar

```bash
# 0. Subir o PostgreSQL e criar o .env
docker compose up -d
cp .env.example .env

# 1. Criar e ativar o ambiente virtual
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/Mac:
source .venv/bin/activate

# 2. Instalar as dependências
pip install -r requirements.txt

# 3. Criar o banco com dados fictícios
python -m scripts.seed

# 4. Subir a API
fastapi dev app/main.py
```

Abra http://127.0.0.1:8000/docs e teste o endpoint `/resumo`.

## Modelo de dados

```
Cliente 1──N Assinatura N──1 Plano
Assinatura 1──N Fatura 1──N Pagamento   (cada tentativa de cobrança é um pagamento)
Cliente 1──N Chamado
```

## Clientes de teste

O seed cria 50 clientes aleatórios e 4 com situações conhecidas, usados na avaliação do agente:

| E-mail | Situação | O agente deveria... |
|---|---|---|
| ana.duplicada@exemplo.com | Última fatura cobrada 2 vezes | Identificar a duplicidade e abrir chamado de estorno |
| bruno.recusado@exemplo.com | Cartão expirado, assinatura suspensa | Explicar o motivo e orientar a trocar o cartão |
| carla.cancelada@exemplo.com | Cobrada depois de cancelar | Identificar a cobrança indevida e abrir chamado |
| diego.emdia@exemplo.com | Tudo em dia | Confirmar que não há problema (sem inventar nada) |

## Testes e avaliação

### Testes automatizados

    python -m pytest -v

Testes da API, das ferramentas do agente e do tratamento de erros. Eles rodam num banco
SQLite em memória, criado a cada teste, então não dependem do Docker nem do Gemini e
não alteram os dados de desenvolvimento.

### Avaliação do agente

    python -m scripts.avaliar

Comportamento de IA não se testa só com testes unitários, porque o modelo pode responder
de formas diferentes. Por isso há uma avaliação com **12 cenários de resposta conhecida**,
verificados por código: quais ferramentas o agente chamou, quantos chamados existem no
banco e o que a resposta cita. Os cenários incluem:

- os problemas de cobrança dos 4 clientes de teste
- um cliente que **alega** cobrança em duplicidade sem ter sido cobrado duas vezes
- conversas de dois turnos, pedido sem e-mail, e-mail inexistente e pergunta fora do escopo
- uma tentativa de **prompt injection** pedindo dados de outro cliente

| Versão | Cenários aprovados | Tokens por cenário | Tempo por cenário |
|---|---|---|---|
| Antes da correção | 11/12 (91,7%) | 7.090 | 13,7 s |
| Depois da correção | 12/12 (X%) | 7.021 | 14,95 s |

**O que a avaliação encontrou:** quando o cliente dizia ter sido cobrado duas vezes, o agente
consultava os pagamentos, via só um, e mesmo assim acreditava no cliente e abria um chamado
de estorno. Corrigi deixando explícito nas instruções que a duplicidade só é confirmada com
dois pagamentos aprovados na mesma fatura, e que a palavra do cliente não é prova.

Os relatórios completos de cada execução estão em `avaliacao/resultados/`.

## Decisões técnicas e aprendizados

- **Chamados duplicados:** nos testes, identifiquei que o agente abria um novo chamado
  sempre que o cliente repetia a mesma reclamação. Corrigi com uma ferramenta de consulta
  de chamados (`listar_chamados`) e uma regra nas instruções: antes de abrir um chamado,
  verificar se já existe um aberto para o mesmo problema. Na segunda mensagem, o agente
  passou a responder com o número do chamado existente, usando 3 chamadas ao modelo
  em vez de 7.
- **Loop do agente controlado manualmente:** a execução automática de ferramentas do SDK
  está desligada. O loop próprio permite registrar cada passo, limitar o número de passos
  (evitando loops infinitos e gasto de cota) e tratar erros das ferramentas sem derrubar
  o agente.
- **Retry com backoff:** erros temporários da API do Gemini (429, 500, 503) são repetidos
  com esperas de 5, 15 e 30 segundos. Se ainda falhar, o agente responde com uma mensagem
  amigável e desfaz a rodada no histórico, para a conversa não ficar corrompida.
- **Privacidade:** o CPF do cliente não é exposto pela API nem enviado ao modelo de IA,
  porque o agente não precisa dele.
- **Respostas enxutas:** a listagem de faturas é limitada às 12 mais recentes, para
  reduzir o consumo de tokens e facilitar que o modelo encontre a informação certa.
- **Escolha do modelo:** uso o Gemini 3.5 Flash-Lite, que no plano gratuito permite
  500 requisições por dia (contra 20 dos modelos Flash maiores), o suficiente para
  desenvolver e rodar a avaliação.
- **Observabilidade:** cada mensagem é registrada em `logs/conversas.jsonl` com resposta,
  ferramentas usadas, tokens, tempo e erros.

## Limitações conhecidas

- As conversas da API ficam na memória do servidor: se ele reiniciar, elas se perdem.
  Em produção, o histórico iria para um banco ou para o Redis.
- Não há autenticação: qualquer pessoa que souber o e-mail de um cliente consegue
  consultar os dados dele pelo agente.
- Os logs guardam as mensagens dos clientes. Em produção, isso exigiria cuidados de LGPD,
  como prazo de retenção e mascaramento de dados pessoais.
# Agente de Suporte para Cobranças

Agente com IA que atende clientes de um serviço de assinaturas: consulta faturas e
pagamentos por uma API REST, investiga problemas como "por que fui cobrado duas vezes?"
e abre chamados para a equipe humana quando é preciso fazer um estorno.

🔗 **Demonstração:** https://agente-cobrancas.onrender.com

> O primeiro acesso pode levar até 1 minuto: o servidor gratuito hiberna depois de
> 15 minutos sem uso. Use os botões de exemplo na tela para testar os clientes fictícios.

![Tela do chat](docs/tela-chat.png)

## Destaques

- **Agente com tool calling:** o modelo decide quais consultas fazer (cliente, assinaturas,
  faturas, pagamentos, chamados) e o código executa, com limite de passos e tratamento de erros
- **Avaliação automatizada** com 12 cenários, que encontrou e ajudou a corrigir um erro real
  do agente (veja abaixo)
- **Proteções:** não abre chamados duplicados, não acredita na palavra do cliente sem conferir
  os dados e recusa pedidos de dados de outras pessoas, inclusive com prompt injection
- **Transparência:** a interface mostra quais ferramentas o agente usou, o tempo e os tokens
  de cada resposta
- **Deploy completo:** API e frontend no Render, banco PostgreSQL no Neon

## Stack

- **Backend:** Python 3.13, FastAPI, SQLAlchemy 2 e PostgreSQL 17
- **IA:** Google Gemini 3.5 Flash-Lite (SDK `google-genai`) com tool calling
- **Frontend:** React com Vite
- **Testes:** pytest e uma avaliação própria do agente
- **Infraestrutura:** Docker Compose (local), Render (API e site) e Neon (banco)

## Arquitetura

```mermaid
flowchart LR
    U[Navegador] --> F[Frontend React<br/>Render Static Site]
    F -->|POST /agente/conversar| A[API FastAPI<br/>Render Web Service]
    A --> G[Agente]
    G <-->|tool calling| M[Gemini 3.5 Flash-Lite]
    G -->|ferramentas| R[Endpoints da API]
    R --> D[(PostgreSQL<br/>Neon)]
```

### Como o agente funciona

1. A mensagem do cliente é enviada ao Gemini junto com as instruções, o histórico da
   conversa e a lista de ferramentas disponíveis.
2. O modelo responde com texto (a resposta final) ou com pedidos de ferramentas, como
   `listar_pagamentos(fatura_id=551)`.
3. O modelo não executa nada: o código executa a ferramenta, que reaproveita as mesmas
   funções dos endpoints da API, e devolve o resultado ao modelo.
4. O ciclo se repete até a resposta final, com um limite de 8 passos.

## Como rodar localmente

Pré-requisitos: Python 3.11+, Node 20.19+, Docker e uma chave gratuita do
[Google AI Studio](https://aistudio.google.com).

```bash
# 1. Banco e variáveis de ambiente
docker compose up -d
cp .env.example .env          # depois, coloque sua GEMINI_API_KEY no .env

# 2. Backend
python -m venv .venv
source .venv/Scripts/activate   # Windows (Git Bash)
# source .venv/bin/activate     # Linux/Mac
python -m pip install -r requirements.txt
python -m scripts.seed          # cria as tabelas e os dados fictícios
python -m fastapi dev app/main.py
```

A API fica em http://127.0.0.1:8000/docs. Em outro terminal:

```bash
# 3. Frontend
cd frontend
npm install
npm run dev
```

O chat fica em http://localhost:5173. Também dá para conversar pelo terminal com
`python -m scripts.conversar`.

## Estrutura

```
app/
├── agente/        # loop do agente e ferramentas
├── routers/       # endpoints da API
├── models.py      # tabelas (SQLAlchemy)
└── schemas.py     # formato de entrada e saída da API (Pydantic)
avaliacao/         # cenários e relatórios da avaliação do agente
frontend/          # interface em React
scripts/           # seed, avaliação e chat pelo terminal
tests/             # testes automatizados
```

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
| Depois da correção | 12/12 (100%) | 7.021 | 15,0 s |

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
- **Deploy:** o banco fica no Neon porque o Postgres gratuito do Render expira em 30 dias.
  Os segredos (banco e chave do Gemini) ficam em variáveis de ambiente, nunca no código.

## Limitações conhecidas

- As conversas da API ficam na memória do servidor: se ele reiniciar, elas se perdem.
  Em produção, o histórico iria para um banco ou para o Redis.
- Não há autenticação: qualquer pessoa que souber o e-mail de um cliente consegue
  consultar os dados dele pelo agente.
- Os logs guardam as mensagens dos clientes. Em produção, isso exigiria cuidados de LGPD,
  como prazo de retenção e mascaramento de dados pessoais. No Render gratuito, o disco é
  temporário, então os logs se perdem a cada reinício.
- A demonstração usa a cota gratuita do Gemini (500 requisições por dia): se muita gente
  usar no mesmo dia, o agente fica indisponível até o dia seguinte. Em produção, haveria
  limite de requisições por usuário.
- A avaliação foi rodada uma vez por versão. Como o modelo não responde sempre igual,
  o ideal seria rodar cada cenário várias vezes e medir a taxa de acerto média.
- Os dados fictícios usam datas relativas ao dia em que o seed rodou. Com o tempo, a
  demonstração fica sem faturas dos meses mais recentes até o seed ser rodado de novo.
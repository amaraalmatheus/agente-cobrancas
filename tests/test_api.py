"""Testes dos endpoints da API."""


def test_health(client):
    resposta = client.get("/")
    assert resposta.status_code == 200
    assert resposta.json() == {"status": "ok"}


# --- Clientes ---------------------------------------------------------------

def test_busca_cliente_por_email(client):
    resposta = client.get("/clientes", params={"email": "ana@teste.com"})
    assert resposta.status_code == 200
    assert resposta.json()["nome"] == "Ana Teste"


def test_busca_cliente_ignora_maiusculas_e_espacos(client):
    resposta = client.get("/clientes", params={"email": "  ANA@Teste.com "})
    assert resposta.status_code == 200


def test_cpf_nao_e_exposto(client):
    resposta = client.get("/clientes", params={"email": "ana@teste.com"})
    assert "cpf" not in resposta.json()


def test_cliente_inexistente_retorna_404(client):
    resposta = client.get("/clientes", params={"email": "ninguem@teste.com"})
    assert resposta.status_code == 404
    assert resposta.json()["detail"] == "Cliente não encontrado"


def test_assinaturas_trazem_o_plano(client, dados):
    resposta = client.get(f"/clientes/{dados['cliente_id']}/assinaturas")
    assert resposta.status_code == 200
    assinaturas = resposta.json()
    assert len(assinaturas) == 1
    assert assinaturas[0]["plano"]["nome"] == "Padrão"
    assert assinaturas[0]["plano"]["preco_mensal"] == "39.90"


# --- Faturas ----------------------------------------------------------------

def test_faturas_vem_da_mais_recente_para_a_mais_antiga(client, dados):
    resposta = client.get(f"/assinaturas/{dados['assinatura_id']}/faturas")
    meses = [f["mes_referencia"] for f in resposta.json()]
    assert meses == ["2026-11-01", "2026-10-01", "2026-09-01"]


def test_faturas_filtradas_por_status(client, dados):
    resposta = client.get(
        f"/assinaturas/{dados['assinatura_id']}/faturas", params={"status": "vencida"}
    )
    faturas = resposta.json()
    assert len(faturas) == 1
    assert faturas[0]["id"] == dados["fatura_outubro"]


def test_faturas_respeitam_o_limite(client, dados):
    resposta = client.get(f"/assinaturas/{dados['assinatura_id']}/faturas", params={"limite": 2})
    assert len(resposta.json()) == 2


def test_limite_invalido_retorna_422(client, dados):
    resposta = client.get(f"/assinaturas/{dados['assinatura_id']}/faturas", params={"limite": 0})
    assert resposta.status_code == 422


def test_status_invalido_retorna_422(client, dados):
    resposta = client.get(
        f"/assinaturas/{dados['assinatura_id']}/faturas", params={"status": "inventado"}
    )
    assert resposta.status_code == 422


# --- Pagamentos -------------------------------------------------------------

def test_pagamentos_da_fatura_duplicada(client, dados):
    resposta = client.get(f"/faturas/{dados['fatura_novembro']}/pagamentos")
    assert resposta.status_code == 200
    pagamentos = resposta.json()
    assert len(pagamentos) == 2
    assert all(p["status"] == "aprovado" for p in pagamentos)


def test_pagamentos_vem_do_mais_antigo_para_o_mais_recente(client, dados):
    resposta = client.get(f"/faturas/{dados['fatura_novembro']}/pagamentos")
    horarios = [p["criado_em"] for p in resposta.json()]
    assert horarios == sorted(horarios)


def test_pagamento_recusado_traz_o_motivo(client, dados):
    resposta = client.get(f"/faturas/{dados['fatura_outubro']}/pagamentos")
    assert resposta.json()[0]["motivo_recusa"] == "Cartão expirado"


def test_pagamentos_de_fatura_inexistente_retorna_404(client):
    resposta = client.get("/faturas/99999/pagamentos")
    assert resposta.status_code == 404
    assert resposta.json()["detail"] == "Fatura não encontrada"


# --- Chamados ---------------------------------------------------------------

def test_abre_chamado(client, dados):
    resposta = client.post(
        "/chamados",
        json={
            "cliente_id": dados["cliente_id"],
            "assunto": "Cobrança em duplicidade",
            "descricao": "Dois pagamentos aprovados na fatura de novembro.",
        },
    )
    assert resposta.status_code == 201
    chamado = resposta.json()
    assert chamado["status"] == "aberto"
    assert chamado["id"] > 0


def test_chamado_com_descricao_curta_retorna_422(client, dados):
    resposta = client.post(
        "/chamados",
        json={"cliente_id": dados["cliente_id"], "assunto": "Teste", "descricao": "curto"},
    )
    assert resposta.status_code == 422


def test_chamado_de_cliente_inexistente_retorna_404(client):
    resposta = client.post(
        "/chamados",
        json={"cliente_id": 99999, "assunto": "Teste", "descricao": "Descrição longa o bastante."},
    )
    assert resposta.status_code == 404


def test_lista_chamados_do_mais_recente_para_o_mais_antigo(client, dados):
    client.post(
        "/chamados",
        json={
            "cliente_id": dados["cliente_id"],
            "assunto": "Novo problema",
            "descricao": "Um chamado aberto agora.",
        },
    )
    resposta = client.get("/chamados", params={"cliente_id": dados["cliente_id"]})
    chamados = resposta.json()
    assert [c["status"] for c in chamados] == ["aberto", "resolvido"]


def test_lista_chamados_filtrados_por_status(client, dados):
    resposta = client.get(
        "/chamados", params={"cliente_id": dados["cliente_id"], "status": "aberto"}
    )
    assert resposta.json() == []
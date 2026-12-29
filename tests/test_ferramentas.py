"""Testes das ferramentas do agente e do tratamento de erros, sem chamar o Gemini.

Testar a parte "determinística" (o nosso código) separada da parte "probabilística"
(o modelo) é uma prática importante: estes testes são rápidos, gratuitos e sempre
dão o mesmo resultado. O comportamento do modelo é medido na avaliação (avaliacao/).
"""

from app.agente import ferramentas
from app.agente.agente import Agente


# O fixture "client" também troca o banco das ferramentas pelo banco de teste.

def test_buscar_cliente_devolve_dados_sem_cpf(client):
    resultado = ferramentas.buscar_cliente("ana@teste.com")
    assert resultado["nome"] == "Ana Teste"
    assert "cpf" not in resultado


def test_buscar_cliente_inexistente_devolve_erro_em_vez_de_excecao(client):
    resultado = ferramentas.buscar_cliente("ninguem@teste.com")
    assert resultado == {"erro": "Cliente não encontrado"}


def test_listar_faturas_funciona_fora_do_fastapi(client, dados):
    # Garante que os parâmetros com Query() no endpoint são passados corretamente.
    resultado = ferramentas.listar_faturas(dados["assinatura_id"])
    assert len(resultado["faturas"]) == 3


def test_listar_pagamentos_mostra_a_duplicidade(client, dados):
    resultado = ferramentas.listar_pagamentos(dados["fatura_novembro"])
    aprovados = [p for p in resultado["pagamentos"] if p["status"] == "aprovado"]
    assert len(aprovados) == 2


def test_valores_e_datas_viram_texto(client, dados):
    # O resultado vai para o modelo como JSON: Decimal e date precisam virar texto.
    fatura = ferramentas.listar_faturas(dados["assinatura_id"])["faturas"][0]
    assert fatura["valor"] == "39.90"
    assert fatura["vencimento"] == "2026-11-10"


def test_abrir_chamado_aparece_em_listar_chamados(client, dados):
    novo = ferramentas.abrir_chamado(
        dados["cliente_id"], "Cobrança em duplicidade", "Pagamentos duplicados em novembro."
    )
    lista = ferramentas.listar_chamados(dados["cliente_id"])["chamados"]
    assert lista[0]["id"] == novo["id"]
    assert lista[0]["status"] == "aberto"


def test_abrir_chamado_invalido_devolve_erro(client, dados):
    resultado = ferramentas.abrir_chamado(dados["cliente_id"], "Oi", "curto")
    assert "erro" in resultado


# --- Tratamento de erros do agente ------------------------------------------

def agente_sem_gemini() -> Agente:
    """Cria o agente sem rodar o __init__, ou seja, sem conectar ao Gemini."""
    return Agente.__new__(Agente)


def test_ferramenta_inexistente_nao_derruba_o_agente():
    resultado = agente_sem_gemini()._executar("apagar_tudo", {})
    assert "não existe" in resultado["erro"]


def test_argumentos_errados_nao_derrubam_o_agente():
    resultado = agente_sem_gemini()._executar("buscar_cliente", {"nome": "Ana"})
    assert "erro" in resultado


def test_todas_as_ferramentas_tem_docstring():
    # A docstring é o que o modelo lê para decidir quando usar cada ferramenta.
    for funcao in ferramentas.FERRAMENTAS:
        assert funcao.__doc__ and len(funcao.__doc__) > 30, funcao.__name__
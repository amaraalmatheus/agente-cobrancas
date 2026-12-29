"""Configuração compartilhada dos testes (fixtures do pytest).

Os testes NÃO usam o PostgreSQL do Docker: cada teste roda num banco SQLite
em memória, criado do zero e com poucos dados escritos à mão. Assim:
  - os testes não apagam nem bagunçam os dados de desenvolvimento;
  - rodam em menos de um segundo, sem depender do Docker;
  - sabemos exatamente o que existe no banco, então o resultado esperado é conhecido.
"""

from datetime import date, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_db
from app.main import app
from app.models import (
    Assinatura,
    Chamado,
    Cliente,
    Fatura,
    Pagamento,
    Plano,
)


@pytest.fixture
def SessaoDeTeste():
    """Banco SQLite em memória, novo a cada teste."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,  # todas as conexões usam o mesmo banco em memória
    )
    Base.metadata.create_all(engine)
    yield sessionmaker(bind=engine, autoflush=False)
    engine.dispose()


@pytest.fixture
def dados(SessaoDeTeste):
    """Cria uma cliente com 3 faturas e devolve os ids, para os testes usarem.

    - setembro: paga normalmente (1 pagamento aprovado)
    - outubro:  vencida, com 1 pagamento recusado
    - novembro: paga, mas com 2 pagamentos aprovados (cobrança em duplicidade)
    """
    with SessaoDeTeste() as db:
        plano = Plano(nome="Padrão", descricao="2 telas", preco_mensal=Decimal("39.90"))
        cliente = Cliente(
            nome="Ana Teste",
            email="ana@teste.com",
            cpf="123.456.789-00",
            telefone="(11) 90000-0000",
            criado_em=datetime(2026, 8, 1, 10, 0),
        )
        assinatura = Assinatura(
            plano=plano,
            status="ativa",
            metodo_pagamento="cartao",
            data_inicio=date(2026, 9, 1),
        )
        cliente.assinaturas.append(assinatura)

        def fatura(mes: int, status: str) -> Fatura:
            return Fatura(
                mes_referencia=date(2026, mes, 1),
                valor=Decimal("39.90"),
                vencimento=date(2026, mes, 10),
                status=status,
            )

        def pagamento(status: str, quando: datetime, motivo: str | None = None) -> Pagamento:
            return Pagamento(
                valor=Decimal("39.90"),
                metodo="cartao",
                status=status,
                motivo_recusa=motivo,
                criado_em=quando,
            )

        setembro = fatura(9, "paga")
        setembro.pagamentos.append(pagamento("aprovado", datetime(2026, 9, 8, 9, 0)))

        outubro = fatura(10, "vencida")
        outubro.pagamentos.append(
            pagamento("recusado", datetime(2026, 10, 8, 9, 0), "Cartão expirado")
        )

        novembro = fatura(11, "paga")
        # Adicionados fora de ordem de propósito, para testar a ordenação por data.
        novembro.pagamentos.append(pagamento("aprovado", datetime(2026, 11, 8, 9, 3)))
        novembro.pagamentos.append(pagamento("aprovado", datetime(2026, 11, 8, 9, 0)))

        assinatura.faturas.extend([setembro, outubro, novembro])
        cliente.chamados.append(
            Chamado(
                assunto="Dúvida antiga",
                descricao="Chamado de exemplo já resolvido.",
                status="resolvido",
                criado_em=datetime(2026, 9, 20, 14, 0),
            )
        )

        db.add(cliente)
        db.commit()

        return {
            "cliente_id": cliente.id,
            "assinatura_id": assinatura.id,
            "fatura_setembro": setembro.id,
            "fatura_outubro": outubro.id,
            "fatura_novembro": novembro.id,
        }


@pytest.fixture
def client(SessaoDeTeste, dados, monkeypatch):
    """Cliente HTTP de teste: chama a API sem subir servidor, usando o banco de teste."""

    def get_db_de_teste():
        db = SessaoDeTeste()
        try:
            yield db
        finally:
            db.close()

    # Troca o banco real pelo de teste: nos endpoints...
    app.dependency_overrides[get_db] = get_db_de_teste
    # ...e nas ferramentas do agente, que abrem a sessão por conta própria.
    monkeypatch.setattr("app.agente.ferramentas.SessionLocal", SessaoDeTeste)

    with TestClient(app) as cliente_http:
        yield cliente_http

    app.dependency_overrides.clear()
"""API do agente de cobranças.

Rode com:
    python -m fastapi dev app/main.py

Depois abra http://127.0.0.1:8000/docs para testar pelo navegador.
"""
import os

from fastapi.middleware.cors import CORSMiddleware
from fastapi import Depends, FastAPI
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Assinatura, Chamado, Cliente, Fatura, Pagamento, Plano
from app.routers import agente, assinaturas, chamados, clientes, faturas

app = FastAPI(
    title="Agente de Cobranças",
    description="API de assinaturas e pagamentos usada por um agente de suporte com IA.",
    version="0.2.0",
)

# Endereços autorizados a chamar a API pelo navegador (o frontend).
# No deploy, o endereço do site publicado entra na variável CORS_ORIGINS.
origens_permitidas = os.getenv(
    "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=origens_permitidas,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(clientes.router)
app.include_router(assinaturas.router)
app.include_router(faturas.router)
app.include_router(chamados.router)
app.include_router(agente.router)


@app.get("/", tags=["sistema"])
def health():
    """Verifica se a API está no ar."""
    return {"status": "ok"}


@app.get("/resumo", tags=["sistema"])
def resumo(db: Session = Depends(get_db)):
    """Conta os registros de cada tabela e as faturas por status."""
    totais = {
        modelo.__tablename__: db.scalar(select(func.count()).select_from(modelo))
        for modelo in (Plano, Cliente, Assinatura, Fatura, Pagamento, Chamado)
    }
    faturas_por_status = dict(
        db.execute(
            select(Fatura.status, func.count()).group_by(Fatura.status).order_by(Fatura.status)
        ).all()
    )
    return {"totais": totais, "faturas_por_status": faturas_por_status}

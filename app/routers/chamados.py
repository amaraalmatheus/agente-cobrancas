from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Chamado, Cliente, StatusChamado
from app.schemas import ChamadoCreate, ChamadoOut

router = APIRouter(prefix="/chamados", tags=["chamados"])


@router.get("", response_model=list[ChamadoOut])
def listar_chamados(
    cliente_id: int,
    status: StatusChamado | None = None,
    db: Session = Depends(get_db),
):
    """Lista os chamados de um cliente, do mais recente para o mais antigo."""
    if db.get(Cliente, cliente_id) is None:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    consulta = select(Chamado).where(Chamado.cliente_id == cliente_id)
    if status is not None:
        consulta = consulta.where(Chamado.status == status)
    consulta = consulta.order_by(Chamado.criado_em.desc())
    return db.scalars(consulta).all()


@router.post("", response_model=ChamadoOut, status_code=201)
def abrir_chamado(dados: ChamadoCreate, db: Session = Depends(get_db)):
    """Abre um chamado para a equipe humana (ex.: pedido de estorno)."""
    if db.get(Cliente, dados.cliente_id) is None:
        raise HTTPException(status_code=404, detail="Cliente não encontrado")

    chamado = Chamado(
        **dados.model_dump(),
        status=StatusChamado.ABERTO,
        criado_em=datetime.now(),
    )
    db.add(chamado)
    db.commit()
    db.refresh(chamado)  # recarrega do banco para pegar o id gerado
    return chamado

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.agente.agente import Agente

router = APIRouter(prefix="/agente", tags=["agente"])

# Conversas em andamento, guardadas na memória do servidor.
# Limitação conhecida: se o servidor reiniciar, as conversas se perdem, e isso não
# funciona com vários servidores ao mesmo tempo. Em produção, o histórico iria
# para um banco ou para o Redis.
_conversas: dict[str, Agente] = {}


class MensagemIn(BaseModel):
    mensagem: str = Field(min_length=1, max_length=1000)  # limite protege a cota
    conversa_id: str | None = None  # vazio = começa uma conversa nova


class RespostaOut(BaseModel):
    conversa_id: str
    resposta: str
    ferramentas_usadas: list[dict]
    chamadas_ao_modelo: int
    tokens: int
    segundos: float


@router.post("/conversar", response_model=RespostaOut)
def conversar(dados: MensagemIn):
    """Envia uma mensagem ao agente. Para continuar uma conversa, mande o conversa_id recebido."""
    if dados.conversa_id is None:
        agente = Agente()
        _conversas[agente.conversa_id] = agente
    else:
        agente = _conversas.get(dados.conversa_id)
        if agente is None:
            raise HTTPException(status_code=404, detail="Conversa não encontrada")

    resultado = agente.responder(dados.mensagem)
    if resultado.erro and resultado.chamadas_ao_modelo == 0:
        # Nem chegou a falar com o modelo: devolve 503 (serviço indisponível)
        raise HTTPException(status_code=503, detail=resultado.resposta)

    return RespostaOut(
        conversa_id=agente.conversa_id,
        resposta=resultado.resposta,
        ferramentas_usadas=resultado.ferramentas_usadas,
        chamadas_ao_modelo=resultado.chamadas_ao_modelo,
        tokens=resultado.tokens,
        segundos=resultado.segundos,
    )

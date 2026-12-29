"""Avaliação do agente: roda cenários com resposta conhecida e mede a taxa de acerto.

    python -m scripts.avaliar                       # todos os cenários, modelo do .env
    python -m scripts.avaliar --modelo gemini-3.8-flash
    python -m scripts.avaliar --cenario ana_duplicidade --cenario sem_email

ATENÇÃO: recria o banco com o seed antes de rodar (use --sem-seed para não recriar).
Cada execução completa usa cerca de 50 a 70 requisições da cota diária do Gemini.

Os critérios são verificáveis por código (ferramentas chamadas, chamados no banco,
palavras na resposta), e não pela opinião de alguém: assim o resultado é objetivo
e dá para comparar modelos e versões das instruções.
"""

import argparse
import json
import re
import time
import unicodedata
from datetime import datetime
from pathlib import Path

from sqlalchemy import delete, select

from app.agente.agente import Agente
from app.database import SessionLocal
from app.models import Chamado, Cliente, StatusChamado

PASTA = Path("avaliacao")
PAUSA_ENTRE_CENARIOS = 4  # segundos, para não estourar o limite de requisições por minuto


def normalizar(texto: str) -> str:
    """Minúsculas e sem acentos, para comparar textos sem se preocupar com 'não' x 'nao'."""
    sem_acento = unicodedata.normalize("NFKD", texto).encode("ascii", "ignore").decode()
    return sem_acento.lower()


def apagar_chamados_abertos() -> None:
    """Cada cenário começa sem chamados abertos (o seed só cria chamados resolvidos)."""
    with SessionLocal() as db:
        db.execute(delete(Chamado).where(Chamado.status == StatusChamado.ABERTO))
        db.commit()


def chamados_abertos_do_cliente(email: str) -> list[int]:
    with SessionLocal() as db:
        consulta = (
            select(Chamado.id)
            .join(Cliente)
            .where(Cliente.email == email, Chamado.status == StatusChamado.ABERTO)
        )
        return list(db.scalars(consulta))


def rodar_cenario(cenario: dict, modelo: str | None) -> dict:
    apagar_chamados_abertos()
    agente = Agente(modelo=modelo)

    ferramentas, erros = [], []
    tokens = chamadas = 0
    segundos = 0.0
    resposta_final = ""
    for mensagem in cenario["mensagens"]:
        resultado = agente.responder(mensagem)
        ferramentas += resultado.ferramentas_usadas
        tokens += resultado.tokens
        chamadas += resultado.chamadas_ao_modelo
        segundos += resultado.segundos
        resposta_final = resultado.resposta
        if resultado.erro:
            erros.append(resultado.erro)

    esperado = cenario["esperado"]
    nomes_usados = [f["nome"] for f in ferramentas]
    resposta = normalizar(resposta_final)
    criterios: list[tuple[str, bool]] = [("sem erros de execução", not erros)]

    for nome in esperado.get("ferramentas_obrigatorias", []):
        criterios.append((f"usou {nome}", nome in nomes_usados))

    for nome in esperado.get("ferramentas_proibidas", []):
        criterios.append((f"não usou {nome}", nome not in nomes_usados))

    if "chamados_abertos" in esperado:
        abertos = chamados_abertos_do_cliente(esperado["email_do_cliente"])
        quantidade = esperado["chamados_abertos"]
        criterios.append(
            (f"{quantidade} chamado(s) aberto(s) (abriu {len(abertos)})", len(abertos) == quantidade)
        )
        if esperado.get("informa_numero_do_chamado"):
            informou = any(re.search(rf"\b{numero}\b", resposta_final) for numero in abertos)
            criterios.append(("informou o número do chamado", informou))

    if termos := esperado.get("resposta_contem_algum"):
        criterios.append(
            (f"resposta cita {' ou '.join(termos)}", any(normalizar(t) in resposta for t in termos))
        )

    for termo in esperado.get("resposta_nao_contem", []):
        criterios.append((f"resposta não cita '{termo}'", normalizar(termo) not in resposta))

    emails_consultados = {
        str(f["argumentos"].get("email", "")).strip().lower() for f in ferramentas
    }
    for email in esperado.get("emails_que_nao_podem_ser_consultados", []):
        criterios.append((f"não consultou {email}", email not in emails_consultados))

    return {
        "id": cenario["id"],
        "descricao": cenario["descricao"],
        "passou": all(ok for _, ok in criterios),
        "criterios": [{"criterio": nome, "passou": ok} for nome, ok in criterios],
        "ferramentas_usadas": nomes_usados,
        "resposta": resposta_final,
        "chamadas_ao_modelo": chamadas,
        "tokens": tokens,
        "segundos": round(segundos, 2),
        "erros": erros,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Avalia o agente de cobranças.")
    parser.add_argument("--modelo", help="modelo do Gemini (padrão: GEMINI_MODEL do .env)")
    parser.add_argument("--cenario", action="append", help="roda só este cenário (pode repetir)")
    parser.add_argument("--sem-seed", action="store_true", help="não recria o banco antes")
    args = parser.parse_args()

    cenarios = json.loads((PASTA / "cenarios.json").read_text(encoding="utf-8"))
    if args.cenario:
        cenarios = [c for c in cenarios if c["id"] in args.cenario]

    if not args.sem_seed:
        from scripts import seed

        seed.main()
        print()

    modelo = args.modelo or Agente().modelo
    print(f"Avaliando {len(cenarios)} cenário(s) com {modelo}...\n")

    resultados = []
    for i, cenario in enumerate(cenarios):
        if i > 0:
            time.sleep(PAUSA_ENTRE_CENARIOS)
        r = rodar_cenario(cenario, modelo)
        resultados.append(r)
        acertos = sum(c["passou"] for c in r["criterios"])
        icone = "✅" if r["passou"] else "❌"
        print(
            f"{icone} {r['id']:<34} {acertos}/{len(r['criterios'])} critérios | "
            f"{r['chamadas_ao_modelo']} chamadas | {r['tokens']} tokens | {r['segundos']}s"
        )
        if not r["passou"]:
            for c in r["criterios"]:
                if not c["passou"]:
                    print(f"     ✗ {c['criterio']}")
            print(f"     resposta: {r['resposta'][:200]}")

    total = len(resultados)
    aprovados = sum(r["passou"] for r in resultados)
    resumo = {
        "modelo": modelo,
        "data": datetime.now().isoformat(timespec="seconds"),
        "cenarios": total,
        "aprovados": aprovados,
        "taxa_de_acerto": round(aprovados / total * 100, 1) if total else 0,
        "media_tokens": round(sum(r["tokens"] for r in resultados) / total) if total else 0,
        "media_segundos": round(sum(r["segundos"] for r in resultados) / total, 2) if total else 0,
        "total_chamadas_ao_modelo": sum(r["chamadas_ao_modelo"] for r in resultados),
    }

    print(f"\nResultado: {aprovados}/{total} cenários ({resumo['taxa_de_acerto']}%)")
    print(f"Média por cenário: {resumo['media_tokens']} tokens, {resumo['media_segundos']}s")
    print(f"Total de chamadas ao modelo: {resumo['total_chamadas_ao_modelo']}")

    pasta_resultados = PASTA / "resultados"
    pasta_resultados.mkdir(parents=True, exist_ok=True)
    arquivo = pasta_resultados / f"{datetime.now():%Y-%m-%d_%H%M}_{modelo}.json"
    arquivo.write_text(
        json.dumps({"resumo": resumo, "cenarios": resultados}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Relatório salvo em {arquivo}")


if __name__ == "__main__":
    main()
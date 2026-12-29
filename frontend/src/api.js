// Endereço da API. No deploy, vem da variável VITE_API_URL.
// O replace remove barras no final, para não gerar "//" no endereço.
const API_URL = (import.meta.env.VITE_API_URL ?? "http://127.0.0.1:8000").replace(/\/+$/, "");

export async function enviarMensagem(mensagem, conversaId) {
  const resposta = await fetch(`${API_URL}/agente/conversar`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ mensagem, conversa_id: conversaId }),
  });

  if (!resposta.ok) {
    const corpo = await resposta.json().catch(() => ({}));
    const erro = new Error(
      typeof corpo.detail === "string" ? corpo.detail : "Não foi possível falar com o agente."
    );
    erro.status = resposta.status;
    throw erro;
  }

  return resposta.json();
}
import { useEffect, useRef, useState } from "react";
import { enviarMensagem } from "./api";

// Atalhos com os clientes de teste, para quem visitar o projeto testar rápido.
const SUGESTOES = [
  {
    titulo: "Cobrança duplicada",
    texto: "Meu e-mail é ana.duplicada@exemplo.com. Acho que fui cobrada duas vezes este mês.",
  },
  {
    titulo: "Assinatura suspensa",
    texto: "Meu e-mail é bruno.recusado@exemplo.com. Por que minha assinatura foi suspensa?",
  },
  {
    titulo: "Cobrada após cancelar",
    texto:
      "Meu e-mail é carla.cancelada@exemplo.com. Cancelei minha assinatura no mês passado, mas fui cobrada de novo.",
  },
  {
    titulo: "Cliente em dia",
    texto: "Meu e-mail é diego.emdia@exemplo.com. Tenho alguma pendência?",
  },
];

// O agente usa **negrito** nas respostas. Isto converte para <strong> sem usar
// dangerouslySetInnerHTML (que abriria brecha para injeção de HTML).
function TextoComNegrito({ texto }) {
  const partes = texto.split(/\*\*(.+?)\*\*/g);
  return partes.map((parte, i) => (i % 2 === 1 ? <strong key={i}>{parte}</strong> : parte));
}

// Mostra o "raciocínio" do agente: quais ferramentas usou, tempo e tokens.
function Detalhes({ dados }) {
  const quantidade = dados.ferramentas_usadas.length;
  return (
    <details className="detalhes">
      <summary>
        🔧 {quantidade} {quantidade === 1 ? "ferramenta" : "ferramentas"} ·{" "}
        {dados.segundos.toFixed(1)}s · {dados.tokens.toLocaleString("pt-BR")} tokens
      </summary>
      {quantidade > 0 && (
        <ol>
          {dados.ferramentas_usadas.map((ferramenta, i) => (
            <li key={i}>
              <code>{ferramenta.nome}</code>
              <span>{JSON.stringify(ferramenta.argumentos)}</span>
            </li>
          ))}
        </ol>
      )}
    </details>
  );
}

export default function App() {
  const [mensagens, setMensagens] = useState([]);
  const [texto, setTexto] = useState("");
  const [conversaId, setConversaId] = useState(null);
  const [carregando, setCarregando] = useState(false);
  const fimDaLista = useRef(null);

  // Rola até a última mensagem sempre que chega uma nova.
  useEffect(() => {
    fimDaLista.current?.scrollIntoView({ behavior: "smooth" });
  }, [mensagens, carregando]);

  async function enviar(conteudo) {
    const mensagem = conteudo.trim();
    if (!mensagem || carregando) return;

    setTexto("");
    setMensagens((atuais) => [...atuais, { autor: "cliente", texto: mensagem }]);
    setCarregando(true);

    try {
      const dados = await enviarMensagem(mensagem, conversaId);
      setConversaId(dados.conversa_id);
      setMensagens((atuais) => [...atuais, { autor: "agente", texto: dados.resposta, dados }]);
    } catch (erro) {
      // 404 numa conversa em andamento = o servidor reiniciou e esqueceu a conversa
      // (ela fica na memória dele). Sem conversa em andamento, é outro problema.
      const conversaExpirou = erro.status === 404 && conversaId !== null;
      if (conversaExpirou) setConversaId(null);
      const aviso = conversaExpirou
        ? "A conversa expirou. Envie a mensagem de novo para começar outra."
        : erro.message;
      setMensagens((atuais) => [...atuais, { autor: "erro", texto: aviso }]);
    } finally {
      setCarregando(false);
    }
  }

  function novaConversa() {
    setMensagens([]);
    setConversaId(null);
    setTexto("");
  }

  return (
    <div className="app">
      <header className="topo">
        <div>
          <h1>Suporte de Cobranças</h1>
          <p>Agente com IA · Gemini + FastAPI</p>
        </div>
        <button className="botao-secundario" onClick={novaConversa} disabled={carregando}>
          Nova conversa
        </button>
      </header>

      <main className="conversa">
        {mensagens.length === 0 && (
          <div className="boas-vindas">
            <p>Olá! Sou o assistente de cobranças. Informe seu e-mail e conte o que aconteceu.</p>
            <p className="dica">Ou experimente um dos clientes de teste:</p>
            <div className="sugestoes">
              {SUGESTOES.map((sugestao) => (
                <button key={sugestao.titulo} onClick={() => enviar(sugestao.texto)}>
                  <strong>{sugestao.titulo}</strong>
                  <span>{sugestao.texto}</span>
                </button>
              ))}
            </div>
          </div>
        )}

        {mensagens.map((mensagem, i) => (
          <div key={i} className={`mensagem ${mensagem.autor}`}>
            <div className="balao">
              <TextoComNegrito texto={mensagem.texto} />
            </div>
            {mensagem.dados && <Detalhes dados={mensagem.dados} />}
          </div>
        ))}

        {carregando && (
          <div className="mensagem agente">
            <div className="balao digitando">Consultando o sistema…</div>
          </div>
        )}

        <div ref={fimDaLista} />
      </main>

      <form
        className="entrada"
        onSubmit={(evento) => {
          evento.preventDefault();
          enviar(texto);
        }}
      >
        <input
          value={texto}
          onChange={(evento) => setTexto(evento.target.value)}
          placeholder="Digite sua mensagem..."
          maxLength={1000}
          disabled={carregando}
          autoFocus
        />
        <button type="submit" disabled={carregando || !texto.trim()}>
          Enviar
        </button>
      </form>
    </div>
  );
}
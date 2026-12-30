// Codex com resposta em tempo real: fala com a CLI original pelo protocolo oficial (codex app-server) e escreve os mesmos eventos do
// "codex exec --json", mais {"type":"fye.delta"} (texto parcial) e {"type":"fye.vivo"} (sinal de atividade).
// Sandbox, permissões e login vêm do mesmo config.toml. Se o protocolo não abrir, usa o "codex exec" de antes.
import { spawn } from "node:child_process";
import { createInterface } from "node:readline";
import { text } from "node:stream/consumers";
const [modelo = "", esforco = ""] = process.argv.slice(2), pedido = await text(process.stdin);
const diz = o => process.stdout.write(JSON.stringify(o) + "\n");
const sai = c => process.stdout.write("", () => process.exit(c));
function reserva(m) {
  console.error("app-server indisponível: " + m);
  const p = spawn("codex", ["exec", "--json", "--skip-git-repo-check", "-C", "/trabalho", ...(modelo ? ["-m", modelo] : []), "-"], { stdio: ["pipe", "inherit", "inherit"] });
  p.on("exit", c => process.exit(c ?? 1)); p.stdin.end(pedido);
}
const p = spawn("codex", ["app-server"], { stdio: ["pipe", "pipe", "inherit"] });
let n = 0, aberto = false, fim = false, uso = null, parcial = "", item = "", vivo = 0, saida = "";
const espera = new Map();
const manda = o => p.stdin.write(JSON.stringify(o) + "\n");
// A resposta completa pode incluir conta, plano, créditos e avisos de compra.
// Somente as janelas da cota Codex atravessam esta fronteira.
const vistas = new Set();
function janelas(s, inicial = false) {
  if (!s || (s.limitId && s.limitId !== "codex")) return;
  for (const slot of ["primary", "secondary"]) {
    const w = s[slot];
    if (!w || (inicial && vistas.has(slot))) continue;
    vistas.add(slot);
    diz({ type: "fye.janela", slot, minutos: w.windowDurationMins, usado: w.usedPercent, reset: w.resetsAt });
  }
}
const pede = (method, params) => new Promise((ok, no) => { espera.set(++n, [ok, no]); manda({ id: n, method, params }); });
const despeja = () => { if (parcial) { diz({ type: "fye.delta", item, text: parcial }); parcial = ""; } if (saida) { diz({ type: "fye.saida", text: saida.slice(-20000) }); saida = ""; } };
setInterval(despeja, 120).unref();
const TIPO = { agentMessage: i => ({ type: "agent_message", text: i.text }), commandExecution: i => ({ type: "command_execution", command: i.command, aggregated_output: (i.aggregatedOutput || "").slice(-20000), exit_code: i.exitCode, status: i.status }),
  fileChange: i => ({ type: "file_change", status: i.status, changes: (i.changes || []).map(c => ({ path: c.path, kind: c.kind?.type || c.kind })) }), reasoning: () => ({ type: "reasoning" }) };
function trata(method, d) {
  if (Date.now() - vivo > 3000) { vivo = Date.now(); diz({ type: "fye.vivo" }); }
  if (method === "item/agentMessage/delta") { if (d.itemId !== item) despeja(); item = d.itemId; parcial += d.delta; }
  else if (method === "item/commandExecution/outputDelta") saida = (saida + d.delta).slice(-40000);
  else if (method === "item/started" || method === "item/completed") {
    const f = TIPO[d.item.type]; if (!f) return;
    despeja(); diz({ type: method.replace("/", "."), item: { id: d.item.id, ...f(d.item) } });
  } else if (method === "thread/tokenUsage/updated" && d.tokenUsage?.total) {
    uso = d.tokenUsage.total;
    diz({ type: "fye.uso", input_tokens: uso.inputTokens, cached_input_tokens: uso.cachedInputTokens,
      output_tokens: uso.outputTokens, contexto: d.tokenUsage.last?.totalTokens, janela_contexto: d.tokenUsage.modelContextWindow });
  }
  else if (method === "account/rateLimits/updated") janelas(d.rateLimits);
  else if (method === "error") { if (d.willRetry) diz({ type: "error", message: d.error?.message || "falha temporária" }); }
  else if (method === "turn/completed") {
    despeja(); fim = true; const t = d.turn, falhou = t.status !== "completed";
    if (falhou) diz({ type: "turn.failed", error: { message: t.error?.message || "execução interrompida" } });
    else diz({ type: "turn.completed", usage: uso && { input_tokens: uso.inputTokens, cached_input_tokens: uso.cachedInputTokens, output_tokens: uso.outputTokens } });
    // fecha a entrada e dá tempo de a CLI gravar a sessão e o login renovado
    p.stdin.end(); setTimeout(() => p.kill(), 1500).unref(); p.on("exit", () => sai(falhou ? 1 : 0)); setTimeout(() => sai(falhou ? 1 : 0), 4000);
  }
}
createInterface({ input: p.stdout }).on("line", l => {
  let m; try { m = JSON.parse(l); } catch { return; }
  if (m.method && m.id !== undefined) return manda({ id: m.id, error: { code: -32601, message: "não permitido neste ambiente" } });   // nenhum pedido de permissão extra é aceito
  if (m.method) return trata(m.method, m.params || {});
  const e = espera.get(m.id); if (!e) return; espera.delete(m.id);
  m.error ? e[1](Error(m.error.message || "erro")) : e[0](m.result);
});
p.on("error", () => {}); p.stdin.on("error", () => {});
p.on("exit", c => { if (aberto && !fim) { diz({ type: "turn.failed", error: { message: `o Codex encerrou antes de responder (código ${c})` } }); sai(1); } for (const e of espera.values()) e[1](Error("encerrou")); espera.clear(); });
const prazo = setTimeout(() => { if (!aberto) { for (const e of espera.values()) e[1](Error("sem resposta em 25 s")); espera.clear(); p.kill("SIGKILL"); } }, 25000);
try {
  await pede("initialize", { clientInfo: { name: "fye_hub", title: "FYE HUB", version: "1" }, capabilities: null }); manda({ method: "initialized" });
  const r = await pede("thread/start", { cwd: "/trabalho", approvalPolicy: "never", ...(modelo ? { model: modelo } : {}) });
  aberto = true; clearTimeout(prazo); diz({ type: "thread.started", thread_id: r.thread.id, model: r.model });
  // Leitura opcional sem atrasar o turno ou repetir o pedido se a consulta falhar.
  if (process.env.FYE_SIMULA !== "1") pede("account/rateLimits/read", {}).then(x => {
    if (!fim) janelas(x.rateLimitsByLimitId?.codex ?? x.rateLimits, true);
  }).catch(() => {});
  pede("turn/start", { threadId: r.thread.id, input: [{ type: "text", text: pedido, text_elements: [] }], ...(esforco ? { effort: esforco } : {}) })
    .catch(e => { if (!fim) { fim = true; diz({ type: "turn.failed", error: { message: e.message } }); p.kill(); sai(1); } });
} catch (e) { clearTimeout(prazo); p.kill("SIGKILL"); reserva(e.message); }

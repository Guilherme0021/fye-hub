// Pontes 127.0.0.1:8787 (npm) e :8788 (túnel) -> sockets do gateway; depois executa o comando recebido como argumentos.
import net from "node:net";
import { spawn } from "node:child_process";
import { existsSync, mkdirSync, writeFileSync } from "node:fs";
const PORTAS = [["/run/gw/gw.sock", 8787], ["/run/gw/tunel.sock", 8788]].filter(([s]) => existsSync(s));
const cmd = process.argv.slice(2);
if (!cmd.length) { console.error("sem comando"); process.exit(64); }
if (process.env.npm_config_cache) mkdirSync(process.env.npm_config_cache, { recursive: true });  // precisa existir para o sandbox liberar a escrita
if (process.env.FYE_CODEX) {  // login de assinatura; os comandos do agente não podem ler o arquivo do login
  const sim = process.env.FYE_SIMULA === "1";
  writeFileSync(process.env.CODEX_HOME + "/config.toml", `${sim ? 'model_provider = "sim"' : ""}
approval_policy = "never"
web_search = "disabled"
forced_login_method = "chatgpt"
cli_auth_credentials_store = "file"
default_permissions = "fye"
[features]
apps = false
[permissions.fye]
extends = "${process.env.FYE_CODEX === "leitura" ? ":read-only" : ":workspace"}"
[permissions.fye.filesystem]
"/casa/.codex/auth.json" = "deny"
[permissions.fye.network]
enabled = true
[shell_environment_policy]
exclude = ["HTTPS_PROXY", "FYE_*"]
${sim ? `[model_providers.sim]
name = "sim"
base_url = "http://127.0.0.1:8787/sim/openai/v1"
requires_openai_auth = true
wire_api = "responses"` : ""}
`);
}
const roda = () => {
  const p = spawn(cmd[0], cmd.slice(1), { stdio: "inherit" });
  for (const s of ["SIGTERM", "SIGINT"]) process.on(s, () => p.kill(s));
  p.on("error", e => { console.error(e.message); process.exit(127); });
  p.on("exit", (c, s) => process.exit(s ? 143 : c));
};
let falta = PORTAS.length;
if (!falta) roda();
for (const [sock, porta] of PORTAS) net.createServer(c => {
  const u = net.connect(sock);
  c.on("error", () => u.destroy()); u.on("error", () => c.destroy());
  c.pipe(u); u.pipe(c);
}).listen(porta, "127.0.0.1", () => { if (!--falta) roda(); });

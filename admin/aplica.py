"""Acrescenta a seção FYE HUB ao painel. Uso: aplica.py <pasta app>. Pode ser repetido; não altera nada existente."""
import pathlib, shutil, sys
a, aqui = pathlib.Path(sys.argv[1]), pathlib.Path(__file__).parent
h, m = a / "templates/admin.html", a / "main.py"
s, p = h.read_text(), m.read_text()
def troca(t, ancora, novo):
    assert t.count(ancora) == 1, f"âncora não encontrada: {ancora[:60]}"
    return t.replace(ancora, novo)
if 'data-tab="fyehub"' not in s:
    s = troca(s, '<symbol id="ai-home"', '<symbol id="ai-flame" viewBox="0 0 24 24"><path d="M12 3c1 4 5 5 5 10a5 5 0 01-10 0c0-2 1-3 2-4 0 2 1 2 2 2 1-3-1-5 1-8z"/></symbol><symbol id="ai-home"')
    s = troca(s, '        <div class="side-foot">', '        <p class="side-label">Desenvolvimento</p>\n        <button class="v3-tab" type="button" data-tab="fyehub" role="tab"><svg><use href="#ai-flame"/></svg>FYE HUB</button>\n        <div class="side-foot">')
    nav = "".join(f'<button type="button" data-fh="{k}">{t}</button>' for k, t in (("visao", "Visão geral"), ("usuarios", "Usuários"), ("agentes", "Agentes"), ("projetos", "Projetos"), ("tarefas", "Tarefas em andamento"), ("historico", "Histórico"), ("consumo", "Uso e limites"), ("aprovacoes", "Aprovações"), ("config", "Configurações")))
    s = troca(s, '      <!-- FREE & INDICAÇÕES -->', f'      <!-- FYE HUB -->\n      <div data-pane="fyehub" class="v3-pane hidden">\n        <section class="panel v3-section">\n          <div class="section-head"><div><p class="eyebrow">DESENVOLVIMENTO COM IA</p><h2>FYE HUB</h2></div></div>\n          <div id="fhNav" class="fh-nav">{nav}</div>\n          <div id="fhBody"></div>\n        </section>\n      </div>\n\n      <!-- FREE & INDICAÇÕES -->')
    s = troca(s, '  <link rel="stylesheet" href="/static/css/admin-notify.css?v=1.0">', '  <link rel="stylesheet" href="/static/css/admin-notify.css?v=1.0">\n  <link rel="stylesheet" href="/static/css/admin-fyehub.css?v=2.0">')
    s = troca(s, '  <script src="/static/js/admin-drill.js?v=1.3"></script>', '  <script src="/static/js/admin-drill.js?v=1.3"></script>\n  <script src="/static/js/admin-fyehub.js?v=2.2"></script>')
    h.write_text(s)
else:   # atualização: rótulos e versão dos arquivos
    h.write_text(s.replace("admin-fyehub.css?v=1.0", "admin-fyehub.css?v=2.0").replace("admin-fyehub.js?v=1.0", "admin-fyehub.js?v=2.1").replace("admin-fyehub.js?v=2.0", "admin-fyehub.js?v=2.2").replace("admin-fyehub.js?v=2.1", "admin-fyehub.js?v=2.2").replace('data-fh="consumo">Consumo e limites', 'data-fh="consumo">Uso e limites'))
if "fyehub_admin" not in p:
    p = troca(p, "app.include_router(analytics_admin_router)", "app.include_router(analytics_admin_router)\n\nfrom app.fyehub_admin import router as fyehub_admin_router  # seção FYE HUB\napp.include_router(fyehub_admin_router)")
    m.write_text(p)
shutil.copy(aqui / "fyehub_admin.py", a / "fyehub_admin.py")
shutil.copy(aqui / "admin-fyehub.js", a / "static/js/"); shutil.copy(aqui / "admin-fyehub.css", a / "static/css/")
print("ok")

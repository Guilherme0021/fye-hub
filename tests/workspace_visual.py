"""Playwright, API e SSE reais em loopback, SQLite de teste sem broker nem provedores."""
import hashlib, os, socket, threading, time
from pathlib import Path
from playwright.sync_api import sync_playwright, expect
import uvicorn

# O Python 3.9 do Command Line Tools pode ser compilado sem OpenSSL scrypt.
# O teste substitui somente o primitivo dentro do processo temporário; produção
# e as validações de custo/algoritmo continuam usando o hashlib do servidor.
if not hasattr(hashlib, "scrypt"):
    hashlib.scrypt = lambda password, salt, n, r, p, maxmem, dklen: hashlib.pbkdf2_hmac(
        "sha256", password, salt, 100_000, dklen=dklen)

from workspace_api import main,db,ordens,senha,inicializa,pasta

out = Path(os.environ.get("CAPTURAS", pasta.name))
out.mkdir(exist_ok=True,parents=True)


def check(browser, width):
    page=browser.new_page(viewport=dict(width=width,height=880))
    page.set_default_timeout(6000)
    errors=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.on("response",lambda r: errors.append((r.url,r.status)) if r.status>=400 and not r.url.endswith("/eu") else None)
    try:
        page.goto(url,wait_until="domcontentloaded")
        page.fill("#login [name=usuario]","equipe1")
        page.fill("#login [name=senha]",senha)
        page.press("#login [name=senha]","Enter")
        expect(page.locator("#cmd")).to_be_visible()
        assert page.input_value("#sM")=="automatico"
        page.fill("#cmd","Como está o projeto?")
        with page.expect_response(lambda r:r.url.endswith("/tarefas") and r.request.method=="POST") as envio:
            page.press("#cmd","Enter")
        tid=envio.value.json()["id"]
        t=db.um("SELECT * FROM tarefas WHERE id=?",tid)
        expect(page).to_have_url(url+"/"+t["conversa_id"])
        page.wait_for_timeout(550)
        if width<=760:
            rects=page.evaluate("""() => ['#abre','.marca','#sM','#conta','#ativ'].map(s=>{
              const r=document.querySelector(s).getBoundingClientRect();return [s,r.left,r.right]
            })""")
            assert all(rects[i][2] <= rects[i+1][1]+1 for i in range(len(rects)-1)), rects
            assert all(left>=-1 and right<=width+1 for _,left,right in rects), rects
            if width<=360:
                brand=page.locator(".marca b")
                assert brand.evaluate("el=>el.scrollWidth<=el.clientWidth+1"), "Marca cortada no cabeçalho compacto"
        o=ordens.criar(t,"estudo","codex-1","analise","Analisar o projeto",[])
        ordens.gravar(o,"enviada",origem="fye",destino="codex-1")
        db.evento(tid,"teste","Verificação local "+tid,"codex-1")
        expect(page.locator("#tl")).to_contain_text(tid)
        expect(page.locator("#orquestra")).to_be_visible()
        page.screenshot(path=out/f"chat-{width}.png")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if width <=1080: page.click("#ativ")
        page.click('[data-w=ordens]')
        expect(page.locator("#wPainel")).to_contain_text("Análise")
        page.screenshot(path=out/f"ordens-{width}.png")
        page.click('[data-w=uso]')
        page.click('[data-w=estado]')
        page.click('[data-w=ias]')
        page.fill("#wBuscaTerm",tid)
        expect(page.locator("#tl")).to_contain_text(tid)
        page.fill("#wBuscaTerm","")
        page.fill("#wCmd","status")
        page.press("#wCmd","Enter")
        expect(page.locator("#tl")).to_contain_text("automatico")
        page.reload(wait_until="domcontentloaded")
        expect(page.locator("#cmd")).to_be_visible()
        expect(page.locator("#tl")).to_contain_text(tid)
        if width <=1080: page.click("#ativ")
        page.click('[data-w=ordens]')
        expect(page.locator("#wPainel")).to_contain_text("Análise")
        db.exe("DELETE FROM sessoes WHERE user_id=1")
        expect(page.locator("#login")).to_be_visible()
        assert not errors, errors
        print("OK chat, SSE, console, ordens, reload e revogação",width,flush=True)
    except Exception:
        print("erros",errors,flush=True)
        page.screenshot(path=out/f"falha-{width}.png")
        raise
    finally:
        page.close()


if __name__=="__main__":
    inicializa()
    sock=socket.socket()
    sock.bind(("127.0.0.1",0))
    url=f"http://127.0.0.1:{sock.getsockname()[1]}/fyehub/#chat"
    server=uvicorn.Server(uvicorn.Config(main.app,log_level="error"))
    th=threading.Thread(target=server.run,kwargs=dict(sockets=[sock]),daemon=True)
    th.start()
    try:
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=os.environ.get("NAVEGADOR"))
            for w in [1440,1024,768,390,320]:
                check(browser,w)
            browser.close()
    finally:
        server.should_exit=True
        th.join(4)

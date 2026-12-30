"""Mapa da agência com API local simulada. Execute python3 tests/agency_dynamic.py."""
from agency_ui import API, URL, expect, local, sync_playwright, urlsplit


def check(browser, width):
    page = browser.new_page(viewport={"width": width, "height": 844}, offline=True)
    page.set_default_timeout(3500)
    errors, posts = [], []
    page.on("pageerror", lambda error: errors.append(str(error)))

    old = dict(id=42, conversa_id=7, projeto_id="interno", agency=1, criado=1,
               fim=8, status="concluida", comando="Plano antigo", principal="motor")

    preview = "/fyehub/previa/local/abc/index.html"

    def route(r):
        path = urlsplit(r.request.url).path
        if path.endswith("/historico"):
            return r.fulfill(json=[old, dict(old, agency=0, comando="Chat comum")])
        if path.endswith("/conversas/7"):
            event = dict(id=1, tipo="agency", em=4,
                         texto='{"name":"Diretor Geral","state":"working","i":0}')
            detail = dict(old, eventos=[event])
            if width == 1440:
                detail["delivery"] = dict(files=[], status="Verificado", preview=preview)
            return r.fulfill(json={"tarefas": [detail]})
        if path.endswith("/eu"):
            motor = dict(id="motor", nome="Motor", status="disponivel")
            return r.fulfill(json=dict(API["eu"], agentes=[motor]))
        if path.endswith("/agency/self"):
            return r.fulfill(json={})
        if path.endswith("/anexos"):
            assert b'arquivo' in r.request.post_data_buffer
            return r.fulfill(json={"id": "abc", "nome": "teste.txt"})
        if path.endswith("/tarefas"):
            posts.append(r.request.post_data_json)
            return r.fulfill(json={"id": len(posts)})
        return local(r)

    page.route("**/*", route)
    page.goto(URL)
    canvas = page.locator(".field canvas")
    expect(page.locator("#mission .go")).to_have_text("Iniciar missão")
    page.evaluate("""() => {
      const art=window.AgencyArt, robot=art.robot, globe=art.globe;
      art.globe=(ctx,...args)=>{window.drawn=[];globe(ctx,...args)};
      art.robot=(ctx,...args)=>{
        if(ctx.canvas.closest('.field')){
          const {e,f}=ctx.getTransform();
          drawn.push([e/ctx.canvas.width,f/ctx.canvas.height]);
        }
        robot(ctx,...args);
      };
      window.Studio=(ui,o)=>{window.opts=o;return ()=>window.cleaned=true};
    }""")

    def verify(n):
        expect(canvas).to_have_attribute("data-agents", str(n))
        page.wait_for_function("""n=>window.drawn?.length===n &&
          drawn.every(([x,y])=>x>0&&x<1&&y>0&&y<1)&&
          new Set(drawn.map(String)).size===n""", arg=n)
        diagnostic = page.evaluate("""() => ({viewport:innerWidth,scroll:document.documentElement.scrollWidth,
          header:[...document.querySelector('#topo').children].map(el=>{const r=el.getBoundingClientRect();return {tag:el.tagName,id:el.id,left:Math.round(r.left),right:Math.round(r.right),width:Math.round(r.width),display:getComputedStyle(el).display,position:getComputedStyle(el).position}}),
          overflowing:[...document.querySelectorAll('body *')].map(el=>{const r=el.getBoundingClientRect();
            return {tag:el.tagName,id:el.id,cls:typeof el.className==='string'?el.className:'',left:Math.round(r.left),right:Math.round(r.right),width:Math.round(r.width)};
          }).filter(x=>x.width>0&&(x.left < -1 || x.right > innerWidth+1)).slice(0,20)})""")
        assert diagnostic["scroll"]<=diagnostic["viewport"]+1, diagnostic

    verify(0)
    cmd = page.locator("#mission input[name=command]")
    for n in (1, 2, 3, 5, 10):
        page.select_option("#countIVC", str(n))
        cmd.fill("Criar site")
        cmd.press("Enter")
        verify(n)
        data = posts[-1]
        assert data["projeto_id"] == "self" and data["agency_mode"] == "executar"
        assert len(data["agency"]) == n and all(isinstance(x, str) for x in data["agency"])
        assert data["agency"][0].startswith("Web Developer")
    page.locator("#team").press("Enter")
    page.locator(".member input:checked").first.press("Space")
    expect(page.locator(".member input:checked")).to_have_count(9)
    page.click("#closeSheet")
    page.set_input_files("#filesIVC", dict(name="teste.txt", mimeType="text/plain", buffer=b"ok"))
    expect(page.locator("#chipsIVC")).to_contain_text("teste.txt")
    cmd.fill("Criar vídeo")
    cmd.press("Enter")
    assert page.evaluate("opts.command==='Criar vídeo' && opts.attachments[0]==='abc' && opts.team.length===9")
    page.evaluate("opts.flow([{from:-1,to:0},{from:0,to:1}],[0,1])")
    verify(2)
    page.click("#studioIVC")
    assert page.evaluate("cleaned && !('command' in opts)")
    page.select_option("#runIVC", "planejar")
    cmd.press("Enter")
    verify(9)
    assert posts[-1]["anexos"] == ["abc"] and posts[-1]["agency_mode"] == "planejar"
    page.click("#historyIVC")
    expect(page.locator("[data-m]")).to_have_count(1)
    page.click("[data-m]")
    verify(1)
    if width == 1440:
        page.click("#resultIVC")
        expect(page.get_by_text("Abrir prévia")).to_have_attribute("href", preview)
        page.click("#closeSheet")
    else:
        expect(page.locator("#feed")).to_contain_text("Sem entrega confirmada")
    page.click("#exitIVC")
    verify(0)
    page.click("#demoIVC")
    verify(13)
    assert not errors, errors
    page.close()
    print("OK", width, "1 2 3 5 10, manual, Studio, planejamento e demo")


if __name__ == "__main__":
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        for width in (1440, 390):
            check(browser, width)
        page = browser.new_page(offline=True)
        page.set_default_timeout(3000)
        calls = []
        page.route("**/*", local)
        page.route("**/api/tarefas", lambda r: (calls.append(1), r.abort()))
        page.goto(URL)
        expect(page.locator("#retryIVC")).to_be_visible()
        page.evaluate("window.Studio=(ui,o)=>{window.opts=o;return ()=>{}}")
        page.click("#studioIVC")
        assert page.evaluate("!opts.motor && !opts.team.length && !('command' in opts)")
        cmd = page.locator("#mission input[name=command]")
        for command in ("Criar imagem", "Criar vídeo"):
            cmd.fill(command)
            cmd.press("Enter")
            assert page.evaluate("opts.command") == command
        cmd.fill("Criar site")
        cmd.press("Enter")
        assert not calls
        print("OK Studio sem motor e sem configuração")
        browser.close()

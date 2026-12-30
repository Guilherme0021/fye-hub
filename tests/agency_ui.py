"""Execute com python3 tests/agency_ui.py, sem servidor local."""
from pathlib import Path
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "hub/web"
OUT = ROOT / ".fotos"
URL = "https://hub.test/fyehub/#agency"
API = {
    "eu": dict(id=1, nome="Teste Local", usuario="teste", csrf="sintetico",
               projetos=[], agentes=[], perms={}, limites={}, consumo={}),
    "conversas": [], "terminal": [], "historico": [],
    "workspace": dict(mb=0, cota=0),
    "metricas": dict(agentes={}, total=None, tarefa=None),
    "estado": dict(online=True, fila=0, executando=0, cpu=None, ram=None, disco=None),
}


def local(route):
    url = urlsplit(route.request.url)
    if url.netloc != "hub.test" or route.request.method != "GET":
        return route.abort()
    path = unquote(url.path)
    if path == "/fyehub/api/eventos":
        return route.fulfill(content_type="text/event-stream", body="retry: 500\n\n")
    if path.startswith("/fyehub/api/"):
        key = path[len("/fyehub/api/"):]
        if key in API:
            return route.fulfill(json=API[key])
    if path == "/fyehub/":
        return route.fulfill(path=WEB / "index.html")
    if path.startswith("/fyehub/web/"):
        asset = (WEB / path[len("/fyehub/web/"):]).resolve()
        if WEB in asset.parents and asset.is_file():
            return route.fulfill(path=asset)
    return route.fulfill(status=404, body="Rota local ausente")


def layout(page):
    diagnostico = page.evaluate("""() => ({viewport:innerWidth, scroll:document.documentElement.scrollWidth,
      overflowing:[...document.querySelectorAll('body *')].map(el=>{const r=el.getBoundingClientRect();
        return {tag:el.tagName,id:el.id,cls:typeof el.className==='string'?el.className:'',left:Math.round(r.left),right:Math.round(r.right),width:Math.round(r.width),scroll:el.scrollWidth,client:el.clientWidth};
      }).filter(x=>x.width>0&&(x.left < -1 || x.right > innerWidth+1)).slice(0,20)})""")
    assert diagnostico["scroll"] <= diagnostico["viewport"] + 1, f"Rolagem lateral: {diagnostico}"
    for selector in ("#agency canvas", "#demoIVC", "#seekIVC", "#playIVC", "#listIVC"):
        item = page.locator(selector).first
        expect(item).to_be_visible()
        assert item.evaluate("""el => {
            const r = el.getBoundingClientRect();
            return r.left >= -1 && r.right <= innerWidth + 1;
        }"""), f"{selector} cortado"


# Observa o conteúdo da área, ignorando mudanças de rótulo nos controles.
VIEW = """() => {
    const root = document.querySelector('#agency');
    const nodes = [...root.querySelectorAll('*')].filter(el =>
        !el.closest('button') && el.getClientRects().length &&
        (el.matches('canvas,li,[role=list],tr') || /lista|list|rows/i.test(el.className)
         || [...el.childNodes].some(n => n.nodeType === 3 && n.textContent.trim())));
    return nodes.map(el => el.tagName + '.' + el.className).join('|');
}"""


def demo(page, name):
    page.set_default_timeout(6000)
    page.goto(URL)
    canvas = page.locator("#agency canvas").first
    expect(canvas).to_be_visible()
    page.locator("button#demoIVC").click()
    seek = page.locator("input#seekIVC[type=range]")
    expect(seek).to_be_visible()
    page.wait_for_function("v => document.querySelector('#seekIVC').valueAsNumber > v",
                           arg=float(seek.input_value()))
    page.locator("#playIVC").click()
    paused = seek.input_value()
    page.wait_for_timeout(1200)  # Detecta avanço mesmo com resolução de um segundo.
    expect(seek).to_have_value(paused, timeout=200)
    seek.fill("30")
    page.evaluate("document.fonts.ready.then(() => true)")
    page.wait_for_timeout(500)
    expect(seek).to_have_value("30")
    layout(page)
    assert canvas.evaluate("""c => {
        const sample = document.createElement('canvas');
        sample.width = sample.height = 64;
        const ctx = sample.getContext('2d');
        ctx.drawImage(c, 0, 0, 64, 64);
        return new Set(new Uint32Array(ctx.getImageData(0,0,64,64).data.buffer)).size > 1;
    }"""), "Canvas vazio"
    page.screenshot(path=OUT / f"agency-{name}.png")
    if name == "pc":
        seek.fill("0")
        page.select_option("#speed", "4")
        page.click("#playIVC")
        page.wait_for_function("document.querySelector('#seekIVC').valueAsNumber >= 78", timeout=50000)
        page.wait_for_timeout(500)
    before = page.evaluate(VIEW)
    toggle = page.locator("#listIVC")
    toggle.click()
    page.wait_for_function(f"prev => ({VIEW})() !== prev", arg=before)
    page.wait_for_timeout(600)
    assert page.evaluate(VIEW) != before, "Lista não alternou"
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    toggle.click()
    page.wait_for_function(f"prev => ({VIEW})() === prev", arg=before)
    expect(canvas).to_be_visible()


def main():
    OUT.mkdir(exist_ok=True)
    with sync_playwright() as pw, TemporaryDirectory() as tmp:
        browser = pw.chromium.launch()
        for name, width, height in (("pc", 1440, 900), ("mobile", 390, 844)):
            size = dict(width=width, height=height)
            options = dict(record_video_dir=tmp, record_video_size=size) if name == "pc" else {}
            context = browser.new_context(viewport=size, is_mobile=name == "mobile",
                                          has_touch=name == "mobile", service_workers="block",
                                          offline=True, **options)
            context.route("**/*", local)
            context.route("**/api/agency/self", lambda r: r.fulfill(json={}))
            page = context.new_page()
            errors = []
            page.on("pageerror", lambda exc: errors.append(str(exc)))
            page.on("response", lambda r: errors.append(urlsplit(r.url).path) if r.status >= 400 else None)
            try:
                demo(page, name)
                assert not errors, errors
            finally:
                context.close()
            if page.video:
                page.video.save_as(OUT / "agency.webm")
            print(f"OK agency {name}")
        browser.close()


if __name__ == "__main__":
    main()

"""Roteiro em cenas: divide um planejamento já escrito e confere o storyboard.json produzido pelos agentes. Só texto, sem rede e sem banco."""
import json
import re

MARCA = "[AI STUDIO]"
TOTAL = 300      # segundos por produção
CENAS = 60
TEXTOS = ("title", "character", "dialogue", "setting", "visual", "motion", "prompt")

# Categorias de vídeo. guide: instrução aos agentes; look: vai em inglês no prompt de cada plataforma; voice: interpretação da narração;
# narrated: ninguém fala em cena, a voz entra depois como narração.
ESTILOS = [dict(zip(("id", "name", "hint", "example", "duration", "clip", "narrated", "look", "voice", "guide"), x)) for x in (
    ("novela", "Novela", "Drama com personagens e falas", "Uma empregada descobre que herdou a mansão da patroa", 180, 6, False,
     "Brazilian telenovela drama, warm key light, shallow depth of field, expressive close-ups", "natural Brazilian telenovela acting",
     "mininovela brasileira: personagens fixos, conflito logo na primeira cena, diálogos emocionais curtos, reviravolta e gancho para o próximo capítulo."),
    ("dark", "Vídeo dark", "Narrado, sem mostrar rosto", "3 fatos sobre o fundo do mar que quase ninguém conhece", 60, 6, True,
     "Faceless narrated video, atmospheric B-roll, moody low-key lighting, no recognizable faces, nobody speaks on camera", "deep, calm and intriguing narrator",
     "canal dark: vídeo sem apresentador e sem rostos, só imagens de apoio e narração; gancho nos 3 primeiros segundos, ritmo rápido, uma ideia por cena e fechamento que convida a comentar."),
    ("terror", "Terror e suspense", "Tensão crescente e final forte", "O elevador parou em um andar que não existe", 60, 6, True,
     "Psychological horror, dark desaturated palette, heavy shadows, slow creeping camera, no gore", "low, tense, whispering narrator",
     "história de terror narrada: tensão crescente, medo pela sugestão e não por violência explícita, final surpreendente."),
    ("biblica", "História bíblica", "Passagens narradas com emoção", "Davi e Golias contado do ponto de vista de Davi", 90, 6, True,
     "Epic biblical era, ancient Middle East setting, golden hour light, historically plausible costumes", "warm, solemn storyteller",
     "história bíblica narrada: fiel à passagem, citando livro e capítulo no roteiro.md, com respeito e mensagem final."),
    ("documentario", "Documentário", "Fatos explicados com imagens", "Como o café chegou ao Brasil", 90, 6, True,
     "Documentary realism, natural light, steady camera, observational B-roll", "clear, credible documentary narrator",
     "minidocumentário narrado: ordem clara e só fatos que se possa sustentar; liste em revisao.md o que precisa ser conferido antes de publicar."),
    ("curiosidades", "Curiosidades", "Lista rápida que prende", "5 curiosidades sobre os gatos", 45, 5, True,
     "Vivid colorful B-roll, dynamic camera, bright high-contrast light", "energetic, upbeat narrator",
     "vídeo de curiosidades em lista: gancho imediato, um item por cena, o melhor por último; não invente dados e liste em revisao.md o que conferir."),
    ("motivacional", "Motivacional", "Mensagem de superação", "Quem recomeça não está atrasado", 45, 6, True,
     "Inspirational cinematic, sunrise backlight, slow motion, wide heroic framing", "firm, inspiring narrator",
     "vídeo motivacional narrado: frases curtas, da dificuldade à virada, sem promessa de resultado e sem atribuir frases a pessoas reais."),
    ("infantil", "Infantil", "Animação colorida e educativa", "Um dragãozinho com medo de voar", 60, 6, False,
     "Original colorful 3D animated family film look, soft rounded shapes, bright friendly light", "cheerful, gentle children's storyteller",
     "animação infantil: personagens originais, linguagem simples, nada assustador ou perigoso de imitar, pequena lição no fim."),
    ("comedia", "Comédia", "Situação do dia a dia com piada", "O estagiário que respondeu o grupo errado", 30, 6, False,
     "Bright sitcom lighting, comedic timing, exaggerated reactions", "light, playful comic delivery",
     "esquete de humor: situação reconhecível, escalada rápida e piada final forte, sem ridicularizar grupos de pessoas."),
    ("romance", "Romance", "História de amor curta", "Dois vizinhos que só se falam por bilhetes", 90, 6, False,
     "Romantic drama, soft diffused light, pastel tones, intimate framing", "tender, emotional acting",
     "romance curto entre adultos: encontro, obstáculo e desfecho emocionante, com diálogos naturais."),
    ("propaganda", "Propaganda", "Produto ou serviço em destaque", "Lançamento de um café gelado em lata", 30, 5, False,
     "Premium commercial, polished studio lighting, crisp product shots", "confident, friendly commercial voice",
     "anúncio: problema, produto, benefício e chamada para ação; use só o que o pedido informa, sem inventar preço, depoimento ou estatística."),
    ("tutorial", "Tutorial", "Passo a passo prático", "Como limpar tênis branco em casa", 60, 6, True,
     "Clean instructional video, top-down and close-up shots of hands, even bright light", "clear, friendly instructor",
     "tutorial narrado: resultado mostrado no início, um passo por cena na ordem certa e resumo no fim."))]


def estilo(i): return next((e for e in ESTILOS if e["id"] == i), None)


CENA = re.compile(r"^\s*#{0,6}\s*\**\s*cena\s*(\d+)\s*[—–:.-]*\s*(.*?)\s*\((\d+)\s*(?:s|seg)?\s*[–—-]\s*(\d+)\s*(?:s|seg\w*)\)\s*\**\s*$", re.I | re.M)
FALA = re.compile(r"^\s*\*\*\s*([^*\n:]{1,60}?)\s*(?:\(([^)]*)\))?\s*:?\s*\*\*\s*:?\s*[—–-]*\s*(.+)$")


def texto(v, n=1500):
    if v is None: return ""
    if isinstance(v, (list, tuple)): v = "\n".join(map(str, v))
    return "".join(c for c in str(v) if c in "\n\t" or ord(c) >= 32).strip()[:n]


def cena(d, **k):
    c = {t: texto(d.get(t), 160 if t in ("title", "character") else 4000 if t == "prompt" else 1000) for t in TEXTOS}
    seg = d.get("duration")
    if isinstance(seg, float) and seg.is_integer(): seg = int(seg)
    if type(seg) is not int or not 1 <= seg <= 120: raise ValueError("A duração de cada cena deve ser um número inteiro de 1 a 120 segundos.")
    def faixa(nome, padrao, teto):
        v = d.get(nome, padrao)
        try: v = float(padrao if v in (None, "") else v)
        except (TypeError, ValueError): raise ValueError(f"Valor inválido em {nome}.") from None
        if not 0 <= v <= teto: raise ValueError(f"{nome} deve ficar entre 0 e {teto}.")
        return v
    ajustes = {"trim": faixa("trim", 0, 60), "transition": "fade" if d.get("transition") == "fade" else "cut"}
    for n in ("original_volume", "voice_volume", "effects_volume"):   # vazio: o padrão da montagem
        if d.get(n) not in (None, ""): ajustes[n] = faixa(n, 1, 2)
    return {**c, "duration": seg, "mute": d.get("mute") is True, **ajustes, **k}


def personagens(lista):
    if not isinstance(lista, list): raise ValueError("characters deve ser uma lista.")
    r = []
    for p in lista[:20]:
        if not isinstance(p, dict): raise ValueError("Personagem inválido.")
        r.append({"name": texto(p.get("name"), 80), "description": texto(p.get("description"), 1200), "voice": texto(p.get("voice"), 400)})
    return r


def confere(bruto, total=None, visual=True):
    """Valida o storyboard.json. Levanta ValueError dizendo o que falta."""
    if isinstance(bruto, (bytes, str)):
        if len(bruto) > 600_000: raise ValueError("storyboard.json grande demais.")
        try: bruto = json.loads(bruto)
        except ValueError as e: raise ValueError("storyboard.json não é um JSON válido.") from e
    if not isinstance(bruto, dict) or not isinstance(bruto.get("scenes"), list): raise ValueError("storyboard.json precisa de title, characters e scenes.")
    if not 1 <= len(bruto["scenes"]) <= CENAS: raise ValueError(f"O storyboard deve ter de 1 a {CENAS} cenas.")
    cs = []
    for i, c in enumerate(bruto["scenes"], 1):
        if not isinstance(c, dict): raise ValueError(f"Cena {i} inválida.")
        try: cs.append(cena(c))
        except ValueError as e: raise ValueError(f"Cena {i}: {e}") from e
        if visual and len(cs[-1]["visual"]) < 10: raise ValueError(f"Cena {i} sem descrição visual.")
    soma = sum(c["duration"] for c in cs)
    if soma > TOTAL or (total and soma != total): raise ValueError(f"As cenas somam {soma} s; o esperado é {total or f'até {TOTAL}'} s.")
    return {"title": texto(bruto.get("title"), 120), "characters": personagens(bruto.get("characters") or []), "scenes": cs}


def reparte(total, n):
    """Divide segundos inteiros em n partes quase iguais."""
    return [total // n + (i < total % n) for i in range(n)]


def limpa(t): return re.sub(r"[*_`]+", "", t).strip(" \t—–-")


def titulo(textos):
    t = "\n".join(textos)
    aspas = re.search(r"(?:projeto|novela|título)[^\n]*?[—–:]\s*\**\s*([^\n*|]{4,80})", t, re.I)
    h1 = re.search(r"^#\s+([^\n]{4,80})$", t, re.M)
    r = h1.group(1) if h1 and "etapa" not in h1.group(1).lower() else aspas.group(1) if aspas else ""
    return re.sub(r"^[^\wÀ-ÿ]+", "", limpa(r))


def _elenco(textos, nomes):
    """Descrições que o próprio planejamento deu a cada personagem ("- **Clara:** ...", "- Clara com uniforme azul...")."""
    r = []
    for n in nomes:
        partes = []
        for linha in "\n".join(textos).splitlines():
            m = re.match(r"\s*[-+*]\s+\**\s*" + re.escape(n) + r"\b\s*:?\s*\**\s*:?\s*(.{8,300})$", linha, re.I)
            if m and limpa(m.group(1)) not in partes: partes.append(limpa(m.group(1)))
        r.append({"name": n, "description": " ".join(p.rstrip(".") + "." for p in partes), "voice": ""})
    return r


def _ambiente(textos, nomes):
    m = re.search(r"^#+[^\n]*identidade visual[^\n]*\n(.*?)(?=^#|\Z)", "\n".join(textos), re.I | re.M | re.S)
    if not m: return ""
    itens = [limpa(x) for x in re.findall(r"^\s*[-+*]\s+(.+)$", m.group(1), re.M)]
    return " ".join(x for x in itens if not re.match("|".join(map(re.escape, nomes)) or r"\Z", x, re.I) and not re.match(r"legenda", x, re.I))[:600]


def de_planejamento(textos, clipe, total=None):
    """Transforma o roteiro escrito pela agência em cenas curtas. Devolve None se não houver cenas com tempo marcado."""
    fonte = max(textos, key=lambda t: len(CENA.findall(t)) * 1000 + len(re.findall(r"^\s*\*\*[^*]+\*\*:?\s*[—–]", t, re.M)), default="")
    marcas = list(CENA.finditer(fonte))
    if not marcas: return None
    blocos, nomes = [], []
    for i, m in enumerate(marcas):
        corpo = fonte[m.end():marcas[i + 1].start() if i + 1 < len(marcas) else len(fonte)]
        corpo = re.split(r"^\s*(?:#|---)", corpo, maxsplit=1, flags=re.M)[0]
        batidas = []
        for linha in corpo.splitlines():
            linha = linha.strip()
            f = FALA.match(linha)
            if f:
                quem = f.group(1).strip().title()
                fora = bool(re.search(r"\boff\b|telefone|voz", f.group(2) or "", re.I)) or quem.lower().startswith("voz")
                if quem not in nomes and not quem.lower().startswith("voz"): nomes.append(quem)
                batidas.append(("fala", quem, limpa(f.group(3)), fora))
            elif linha.startswith(">"): batidas.append(("acao", "", "Texto em destaque na tela: " + limpa(linha[1:])))
            elif limpa(linha): batidas.append(("acao", "", limpa(linha)))
        blocos.append((limpa(m.group(2)) or f"Cena {m.group(1)}", int(m.group(3)), int(m.group(4)), batidas))
    if any(b <= a for _, a, b, _ in blocos): return None
    soma = sum(b - a for _, a, b, _ in blocos); alvo = total or soma
    # escala os blocos para a duração pedida, sem perder nem sobrar segundo
    corte, acum = [0], 0
    for _, a, b, _ in blocos:
        acum += b - a; corte.append(round(acum * alvo / soma))
    lugar = _ambiente(textos, nomes); cenas = []
    for (nome, _, _, batidas), a, b in zip(blocos, corte, corte[1:]):
        if b <= a: return None
        n = max(1, -(-(b - a) // clipe)); duras = reparte(b - a, n); peso = sum(len(x[2]) + 12 for x in batidas) or 1
        grupos, visto = [[] for _ in range(n)], 0
        for x in batidas:
            meio = visto + (len(x[2]) + 12) / 2; visto += len(x[2]) + 12
            grupos[min(n - 1, int(meio / peso * n))].append(x)
        ultima = ""
        for k, (g, d) in enumerate(zip(grupos, duras), 1):
            acoes = [x[2] for x in g if x[0] == "acao"]; falas = [(x[1], x[2]) for x in g if x[0] == "fala"]; quem = list(dict.fromkeys(q for q, _ in falas))
            citados = [q for q in nomes if q not in quem and re.search(r"\b" + re.escape(q) + r"\b", " ".join(acoes), re.I)]
            fora = list(dict.fromkeys(x[1] for x in g if x[0] == "fala" and x[3])); vistos = [q for q in quem if q not in fora]
            visual = " ".join(acoes) or (f"{nome}. {' e '.join(vistos)} em cena, falando com emoção." if vistos else f"{nome}. Reação de quem está em cena. {ultima}".strip())
            if fora: visual += f" Voz fora de quadro: {', '.join(fora)}, que não aparece."
            if acoes: ultima = acoes[-1]
            cenas.append(cena(dict(title=nome + (f" ({k}/{n})" if n > 1 else ""), duration=d, character=", ".join(quem + citados),
                                   dialogue="\n".join(f"{q}: {t}" if len(quem) > 1 or citados else t for q, t in falas), setting=lugar, visual=visual,
                                   motion="Close no rosto de quem fala, câmera se aproximando devagar." if falas else "Plano médio com movimento lento de câmera, acompanhando a ação.")))
    if len(cenas) > CENAS: return None
    return {"title": titulo(textos), "characters": _elenco(textos, nomes), "scenes": cenas}


def vazio(total, clipe):
    n = max(1, -(-total // clipe))
    return [cena({"duration": d}) for d in reparte(total, n)]


def pedido(titulo_, briefing, total, clipe, anterior="", categoria=""):
    """Tarefa que os agentes executam com escrita em um workspace isolado; a entrega é o storyboard.json validado."""
    e = estilo(categoria); jeito = ""
    if e:
        jeito = f"Categoria: {e['name']}. Formato: {e['guide']}\nEstilo visual, a seguir no prompt de todas as cenas: {e['look']}.\n"
        if e["narrated"]: jeito += "A voz é narração: em dialogue escreva só o texto narrado, sem nome na frente, e deixe character vazio quando ninguém aparecer. O prompt em inglês não deve ter ninguém falando.\n"
    r = f"""{MARCA} Prepare o roteiro e os prompts desta produção vertical 9:16 em português do Brasil. É só a preparação: não gere mídia e não diga que o vídeo está pronto.
Entrega obrigatória na raiz da pasta: storyboard.json, com exatamente este formato:
{{"title":"...","characters":[{{"name":"...","description":"aparência fixa: idade, rosto, cabelo, roupa","voice":"timbre, sotaque, emoção"}}],"scenes":[{{"duration":6,"title":"...","character":"Nome, Outro Nome","dialogue":"Nome: fala","setting":"...","visual":"...","motion":"...","prompt":"..."}}]}}
Regras: as durações são números inteiros e somam {total} segundos; nenhuma cena passa de {clipe} segundos; no máximo {CENAS} cenas; uma fala por linha, curta o bastante para caber no tempo; visual, cenário e movimento em português; prompt em inglês, cinematográfico, repetindo a descrição física de cada personagem presente, com as falas mantidas em português. Continuidade de roupa, cenário e luz entre as cenas.
Cada especialidade salva também o próprio documento (por exemplo roteiro.md, personagens.md, direcao.md, revisao.md) e ajusta o storyboard.json na parte que lhe cabe. O último confere se o JSON abre e se as durações somam {total}.
{jeito}Título: {titulo_ or 'a definir'}
Pedido:
{briefing[:6000]}"""
    if anterior: r += "\n\nPlanejamento já aprovado, para reaproveitar sem mudar a história:\n" + anterior[:11000]
    return r[:19500]


def total_pedido(comando):
    m = re.search(r"somam (\d+) segundos", comando); return int(m.group(1)) if m else None

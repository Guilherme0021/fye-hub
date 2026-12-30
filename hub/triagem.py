"""Separa conversa de trabalho. Errar aqui não quebra nada: na conversa o agente só lê e, se o pedido exigir alterações, devolve a marca e a tarefa segue o caminho completo."""
import re, unicodedata

MARCA = "PRECISA_EDITAR"
ACAO = re.compile(r"\b(cri|adicion|acrescent|inclu|alter|mud|troqu|troc|substitu|corrij|corrig|consert|arrum|remov|apag|delet|exclu|tir|implement|faz|faca|faça|coloqu|coloc|bot|ponh|atualiz|instal|ajust|refator|melhor|public|ger|escrev|execut|rod|test|otimiz|deix|mont|constru|desenvolv|integr|configur|renomei|renom|mov|copi|aument|diminu|centraliz|traduz|refa[cz]|revis|revert|desfa[cz]|aplic|prossig|continu|resolv|separ|transform|convert|redesenh|personaliz)(a|e|o|i|ar|er|ir|r|am|em|as|es|ue|ui|ia|ie|ga|gue|ca|que|za|uir|uza|ize|ga|la|lo|las|los|-\w+)?\b")
SAUDA = re.compile(r"(oi+|ola|opa|eai|e ai|hey|hi|hello|bom dia|boa tarde|boa noite|tudo bem|obrigad\w*|valeu|vlw|ok|blz|beleza|show|perfeito|legal|teste)\b")
PERGUNTA = re.compile(r"(o que|oque|qual|quais|quando|onde|quem|quanto\w*|por ?que|pq|como|existe|tem|sera|voce|vc|vcs|explique|explica|me explique|me diga|me fale|liste|mostre|resuma|descreva)\b")

# pedido que é só "publique o que está pronto": não precisa de agente
_O = r"(o|a|os|as|isso|tudo|ja|agora|entao|por favor|novamente|de novo|site|no|na|em|online|ar|producao|servidor|alteracao|alteracoes|mudancas?|pendentes?|versao|atual|e|pode|quero que|ok|sim|pra|para|mim|do|da|botao|telegram)"
SO_PUBLICA = re.compile(rf"({_O} )*(publi(car|que|ca|quem|cacao)|(faz|faca|fazer|execut\w+|rod\w+) (o |a )?(deploy|publicacao)|deploy|(coloc\w+|sub\w+|sob\w+|bot\w+)( isso| tudo)? (no ar|em producao|pra producao|para producao|online))( {_O})*")
CITA_PUBLICAR = re.compile(r"\b(public(ar|a|acao|ado)|publique|deploy|no ar|producao)\b")


def limpo(t): return " ".join(re.sub(r"[^\w\s]", " ", "".join(c for c in unicodedata.normalize("NFD", t.lower()) if not unicodedata.combining(c))).split())


def so_publicar(comando):
    return len(comando) <= 120 and not comando.strip().endswith("?") and bool(SO_PUBLICA.fullmatch(limpo(comando)))


def conversa(comando, modo="individual", anexos=False):
    t = "".join(c for c in unicodedata.normalize("NFD", comando.lower()) if not unicodedata.combining(c)).strip(" !.,\n\t")
    if modo != "individual" or anexos or len(t) > 400 or "\n\n" in t: return False
    if t.endswith("?"): return True
    if ACAO.search(SAUDA.sub("", t, count=1) if SAUDA.match(t) else t): return False
    return bool(SAUDA.match(t) or PERGUNTA.match(t) or len(t) <= 160)

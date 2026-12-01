#!/usr/bin/env python3
"""
Robô de coleta do site Cotações ES.

Busca preços do produtor no Espírito Santo (café conilon tipo 7, arábica rio,
pimenta-do-reino e cacau), bolsas (Londres e Nova York) e dólar, calcula a
média das fontes e grava precos.json e historico.json.

Regras:
- Entra na média só fonte com data dos últimos 7 dias e do padrão certo.
- Se uma fonte falhar, o valor anterior dela é mantido com a data antiga
  (assim ela sai da média sozinha depois de 7 dias).
- Preços que o robô não consegue ler podem ser digitados em manual.json.
- Nunca inventa número: se nada for lido, mantém o que já havia.

Só usa a biblioteca padrão do Python (não precisa instalar nada).
"""
import datetime as dt
import html
import json
import pathlib
import re
import statistics
import sys
import traceback
import urllib.request

RAIZ = pathlib.Path(__file__).resolve().parent
DADOS = RAIZ
ARQ_PRECOS = DADOS / "precos.json"
ARQ_HIST = DADOS / "historico.json"
ARQ_MANUAL = RAIZ / "manual.json"

FUSO = dt.timezone(dt.timedelta(hours=-3))  # horário de Brasília
HOJE = dt.datetime.now(FUSO).date()
DIAS_VALIDOS = 7
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/130.0 Safari/537.36")

# Contratos de bolsa acompanhados. Quando o mercado rolar para o próximo
# vencimento, troque aqui (nome, símbolo e mês) e o robô refaz a base sozinho.
BOLSAS = {
    "conilon": {"nome": "Robusta Londres (jan/27)", "unidade": "US$/t", "casas": 0,
                "yahoo": None, "na_mes": None, "ice": "Jan27"},
    "arabica": {"nome": "Arábica Nova York (mar/27)", "unidade": "¢/lb", "casas": 2,
                "yahoo": "KCH27.NYB", "na_mes": "Março/27"},
    "cacau": {"nome": "Cacau Nova York (mar/27)", "unidade": "US$/t", "casas": 0,
              "yahoo": "CCH27.NYB", "na_mes": None},
}

PRODUTOS = {
    "conilon": {"nome": "Café conilon tipo 7", "unidade": "sc", "unidadeCurta": "/saca",
                "praca": "Norte/Noroeste do ES", "faixa": (300, 3000)},
    "arabica": {"nome": "Café arábica bebida rio", "unidade": "sc", "unidadeCurta": "/saca",
                "praca": "Vitória", "faixa": (500, 4000)},
    "pimenta": {"nome": "Pimenta-do-reino", "unidade": "kg", "unidadeCurta": "/kg",
                "praca": "ES", "faixa": (5, 120)},
    "cacau": {"nome": "Cacau (amêndoa)", "unidade": "kg", "unidadeCurta": "/kg",
              "praca": "ES", "faixa": (5, 120)},
}

LOG = []


def log(msg):
    LOG.append(msg)
    print(msg, flush=True)


# ---------------------------------------------------------------- utilidades
def baixar(url, timeout=25):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        bruto = r.read()
        cs = r.headers.get_content_charset() or "utf-8"
    return bruto.decode(cs, errors="replace")


def texto(pagina):
    """HTML -> texto com '|' entre células e uma linha por linha de tabela."""
    s = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", pagina)
    s = re.sub(r"(?i)</t[dh]\s*>", " | ", s)
    s = re.sub(r"(?i)<br\s*/?>|</(tr|p|div|li|h\d|section|article)\s*>", "\n", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = html.unescape(s).replace("\xa0", " ")
    linhas = [re.sub(r"[ \t]+", " ", l).strip() for l in s.split("\n")]
    return "\n".join(l for l in linhas if l)


def plano(pagina):
    """HTML -> texto corrido numa linha só (para páginas em cartões)."""
    s = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", pagina)
    s = re.sub(r"(?s)<!--.*?-->", "", s)
    s = re.sub(r"<[^>]+>", " | ", s)
    s = html.unescape(s).replace("\xa0", " ")
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"(\|\s*)+", "| ", s)
    return s


def num_br(s):
    """'1.135,00' -> 1135.0 ; '835' -> 835.0"""
    s = s.strip().replace("R$", "").strip()
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    return float(s)


def num_en(s):
    """'5,400' ou '5,400.50' (formato inglês) -> 5400.0"""
    return float(s.replace(",", ""))


def data_de(s):
    """'30/11/26', '30/11/2026' ou '30/11' -> date"""
    m = re.match(r"(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?", s.strip())
    if not m:
        return None
    d, mth, a = int(m.group(1)), int(m.group(2)), m.group(3)
    if a:
        a = int(a)
        if a < 100:
            a += 2000
    else:
        a = HOJE.year
        if dt.date(a, mth, d) > HOJE + dt.timedelta(days=2):
            a -= 1
    try:
        return dt.date(a, mth, d)
    except ValueError:
        return None


def fmt_data(d):
    return d.strftime("%d/%m/%Y")


def dentro(v, faixa):
    return faixa[0] <= v <= faixa[1]


PRECO_RE = re.compile(r"(?<![\d,.])(\d{1,3}(?:\.\d{3})*,\d{2})(?![\d])")
DATA_RE = re.compile(r"(?<!\d)(\d{2}/\d{2}/\d{2,4})(?!\d)")


def linhas_com(txt, *palavras):
    return [l for l in txt.split("\n") if all(p.lower() in l.lower() for p in palavras)]


def preco_e_data_da_linha(linha, faixa):
    precos = [num_br(p) for p in PRECO_RE.findall(linha)]
    precos = [p for p in precos if dentro(p, faixa)]
    datas = [data_de(d) for d in DATA_RE.findall(linha)]
    datas = [d for d in datas if d]
    if not precos:
        return None, None
    return precos[0], (max(datas) if datas else None)


def fonte(produto, nome, obs, valor, data, ref=False, manual=False):
    f = {"produto": produto, "nome": nome, "obs": obs, "valor": round(float(valor), 2),
         "data": fmt_data(data) if isinstance(data, dt.date) else data}
    if ref:
        f["ref"] = True
    if manual:
        f["manual"] = True
    return f


# ------------------------------------------------------------------ fontes
def src_agrolink_conilon():
    t = texto(baixar("https://www.agrolink.com.br/cotacoes/cafe-conilon-tipo-7-sc-60kg"))
    achados = []
    for l in t.split("\n"):
        if "(ES)" in l or re.search(r"\bES\b", l):
            v, d = preco_e_data_da_linha(l, PRODUTOS["conilon"]["faixa"])
            if v and d:
                achados.append((d, v))
    if not achados:
        return []
    ult = max(d for d, _ in achados)
    vals = [v for d, v in achados if d == ult]
    return [fonte("conilon", "Agrolink", f"{len(vals)} praças do ES, tipo 7", statistics.median(vals), ult)]


def src_agrolink_es():
    t = plano(baixar("https://www.agrolink.com.br/cotacoes/es"))
    m = re.search(r"Caf[ée] Ar[áa]bica Rio Sc 60Kg[^R]{0,80}R\$\s*(\d{1,3}(?:\.\d{3})*,\d{2})\s*\|?\s*(\d{2}/\d{2})", t)
    if not m:
        return []
    return [fonte("arabica", "Agrolink", "Vitória, bebida rio", num_br(m.group(1)), data_de(m.group(2)))]


def src_agrolink_cacau():
    t = texto(baixar("https://www.agrolink.com.br/cotacoes/frutas/cacau"))
    out = []
    for cidade, ref in (("Linhares", False), ("Itamaraju", True), ("Eunápolis", True)):
        cand = []
        for l in linhas_com(t, "Cacau", cidade):
            v, d = preco_e_data_da_linha(l, (100, 1500))  # por arroba
            if v and d:
                cand.append((d, v))
        if cand:
            d, v = max(cand)
            obs = f"{cidade}, R$ {v:.2f}/arroba".replace(".", ",")
            if ref:
                obs += " (Bahia, fora do ES, só referência)"
            out.append(fonte("cacau", "Agrolink", obs, v / 15, d, ref=ref))
    return out


def src_na_conilon():
    t = texto(baixar("https://www.noticiasagricolas.com.br/cotacoes/cafe/cafe-conillon-disponivel-vitoria-es"))
    m = re.search(r"(?:Fechamento|Atualizado em):?\s*(\d{2}/\d{2}/\d{4})", t)
    d = data_de(m.group(1)) if m else None
    out = []
    if not d:
        return out
    for l in t.split("\n"):
        if re.search(r"Tipo 7/8", l) and "cccv" not in [x["nome"].lower() for x in out]:
            v, _ = preco_e_data_da_linha(l, PRODUTOS["conilon"]["faixa"])
            if v:
                out.append(fonte("conilon", "CCCV", "Vitória, tipo 7/8", v, d))
        elif re.search(r"\bTipo 7\b(?!/)", l) and "cooabriel" not in [x["nome"].lower() for x in out]:
            v, _ = preco_e_data_da_linha(l, PRODUTOS["conilon"]["faixa"])
            if v:
                out.append(fonte("conilon", "Cooabriel", "São Gabriel da Palha, tipo 7", v, d))
    return out


NA_CAFE = {"texto": None}


def na_cafe():
    if NA_CAFE["texto"] is None:
        NA_CAFE["texto"] = texto(baixar("https://www.noticiasagricolas.com.br/cotacoes/cafe"))
    return NA_CAFE["texto"]


def src_cepea():
    t = na_cafe()
    out = []
    for nome, prod, obs in (("Robusta", "conilon", "Indicador robusta, tipo 6 (padrão acima do tipo 7, só referência)"),
                            ("Arábica", "arabica", "Indicador arábica tipo 6 bebida dura, SP/MG (outro padrão, só referência)")):
        m = re.search(r"Indicador Caf[ée] " + nome + r".{0,400}?(\d{2}/\d{2}/\d{4})\s*\|\s*(\d{1,3}(?:\.\d{3})*,\d{2})", t, re.S)
        if m:
            out.append(fonte(prod, "Cepea/Esalq", obs, num_br(m.group(2)), data_de(m.group(1)), ref=True))
    return out


def src_na_cacau():
    t = texto(baixar("https://www.noticiasagricolas.com.br/cotacoes/cacau"))
    m = re.search(r"Atualizado em:?\s*(\d{2}/\d{2}/\d{4})", t)
    d = data_de(m.group(1)) if m else None
    out = []
    conv = t.split("Certificado")[0] if "Certificado" in t else t
    for l in conv.split("\n"):
        if re.match(r"\|?\s*ES\s*\|", l):
            v, _ = preco_e_data_da_linha(l, (300, 6000))  # por saca
            if v and d:
                vtxt = f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
                out.append(fonte("cacau", "Mercado do Cacau", f"ES convencional, R$ {vtxt}/saca", v / 60, d))
            break
    return out


def src_precodocacau():
    t = texto(baixar("https://precodocacau.com.br/cotacao/cacau-espirito-santo/"))
    m = re.search(r"cotado a\s*R\$\s*(\d{1,3}(?:\.\d{3})*,\d{2})\s*por saca.{0,120}?\((\d{2}/\d{2}/\d{4})\)", t, re.S)
    if not m:
        return []
    v = num_br(m.group(1))
    return [fonte("cacau", "Preço do Cacau", f"Espírito Santo, R$ {m.group(1)}/saca", v / 60, data_de(m.group(2)))]


def src_erasmo():
    t = plano(baixar("https://www.erasmoagro.com.br/cotacao"))
    out = []
    m = re.search(r"Erasmo Agro [ée] R\$\s*(\d{1,3},\d{2}) por kg, referente a (\d{2}/\d{2}/\d{4})", t)
    if not m:
        m = re.search(r"R\$\s*(\d{1,3},\d{2})\s*/?\s*kg.{0,200}?(\d{2}/\d{2}/\d{4})", t)
    if m:
        out.append(fonte("pimenta", "Painel do Produtor", "Média Vitória (via Erasmo Agro)", num_br(m.group(1)), data_de(m.group(2))))
    m = re.search(r"Cacau.{0,300}?R\$\s*(\d{1,3},\d{2})\s*\|?\s*Quilo\s*·?\s*(\d{2}/\d{2}/\d{4})", t)
    if m:
        out.append(fonte("cacau", "Erasmo Agro", "Cacau, R$/kg", num_br(m.group(1)), data_de(m.group(2))))
    return out


def src_campovivo(anterior):
    """Campo Vivo não mostra data: se o valor mudou, data = hoje; senão mantém a data anterior."""
    t = plano(baixar("https://campovivo.com.br/cotacoes/"))
    out = []
    for prod, padrao, nome, obs in (
        ("conilon", r"Conilon 7/8 \(CCCV\)[^R]{0,40}R\$\s*(\d{1,3}(?:\.\d{3})*,\d{2})", "CCCV", "Vitória, tipo 7/8 (via Campo Vivo)"),
        ("arabica", r"Ar[áa]bica bebida .rio.\s*\(CCCV\)[^R]{0,10}R\$\s*(\d{1,3}(?:\.\d{3})*,\d{2})", "CCCV (via Campo Vivo)", "Arábica bebida rio, Vitória"),
        ("pimenta", r"Pimenta-do-reino/kg[^R]{0,10}R\$\s*(\d{1,3},\d{2})", "Campo Vivo", "Pimenta-do-reino ES"),
    ):
        m = re.search(padrao, t)
        if not m:
            continue
        v = num_br(m.group(1))
        ant = anterior.get((prod, nome, obs))
        data = ant["data"] if ant and abs(ant["valor"] - v) < 0.005 else fmt_data(HOJE)
        out.append(fonte(prod, nome, obs, v, data))
    return out


def src_ipc():
    t = plano(baixar("https://www.ipcnet.org/"))
    m = re.search(r"Brazil Black\s*-?\s*Pepper ASTA 570\s*\|\s*(\d{1,2},\d{3})\s*\|\s*([+\-]?\d+(?:\.\d+)?)%", t)
    if not m:
        return None
    md = re.search(r"DAILY PRICES\s*\|?\s*(\d{2})-(\d{2})-(\d{4})", t)
    return {"valor": num_en(m.group(1)), "var": float(m.group(2)),
            "data": f"{md.group(1)}/{md.group(2)}" if md else HOJE.strftime("%d/%m")}


def dolar():
    try:
        b = bolsa_yahoo("BRL=X")
        return {"valor": round(b["valor"], 4), "var": b["var"], "fonte": "Yahoo Finance (USD/BRL)",
                "data": b["data"], "fechAnterior": round(b["fechAnterior"], 4)}
    except Exception as e:
        log(f"[aviso] dólar Yahoo falhou ({e}); tentando AwesomeAPI")
    j = json.loads(baixar("https://economia.awesomeapi.com.br/json/last/USD-BRL"))["USDBRL"]
    v = float(j["bid"])
    pct = float(j.get("pctChange") or 0)
    quando = dt.datetime.strptime(j["create_date"], "%Y-%m-%d %H:%M:%S")
    return {"valor": round(v, 4), "var": round(pct, 2), "fonte": "AwesomeAPI (comercial)",
            "data": quando.strftime("%d/%m %H:%M"), "fechAnterior": round(v / (1 + pct / 100), 4) if pct else v}


def bolsa_yahoo(simbolo):
    j = json.loads(baixar(f"https://query1.finance.yahoo.com/v8/finance/chart/{simbolo}?interval=1d&range=1d"))
    meta = j["chart"]["result"][0]["meta"]
    v = float(meta["regularMarketPrice"])
    prev = float(meta.get("chartPreviousClose") or meta.get("previousClose") or v)
    t = dt.datetime.fromtimestamp(meta.get("regularMarketTime", 0), FUSO)
    return {"valor": v, "fechAnterior": prev, "var": round((v / prev - 1) * 100, 2) if prev else 0,
            "data": t.strftime("%d/%m %H:%M")}


def bolsa_na(mes):
    """Fechamento do contrato na tabela do Notícias Agrícolas (Londres/NY)."""
    t = na_cafe()
    m = re.search(re.escape(mes) + r"\s*\|\s*(\d{1,3}(?:\.\d{3})*,\d{2})(?:\s*\|\s*\d{1,3}(?:\.\d{3})*,\d{2})?\s*\|\s*([+\-]\d+(?:,\d+)?)", t)
    if not m:
        return None
    v = num_br(m.group(1))
    pontos = num_br(m.group(2)) if "," in m.group(2) else float(m.group(2))
    prev = v - pontos
    return {"valor": v, "fechAnterior": prev, "var": round((v / prev - 1) * 100, 2) if prev else 0,
            "data": HOJE.strftime("%d/%m")}


def bolsa_ice(contrato):
    """Robusta Londres direto da bolsa ICE (dados com atraso de poucos minutos)."""
    url = "https://www.ice.com/marketdata/api/productguide/charting/contract-data?productId=15247&hubId=17451&mode=2"
    lista = json.loads(baixar(url))
    for c in lista:
        if c.get("marketStrip") == contrato and c.get("lastPrice"):
            v = float(c["lastPrice"])
            pct = float(c.get("change") or 0)
            quando = (c.get("lastTime") or "")[:10]
            hora = ""
            try:
                t = dt.datetime.strptime(c["lastTime"].replace(" GMT", ""), "%m/%d/%Y %I:%M %p").replace(tzinfo=dt.timezone.utc).astimezone(FUSO)
                hora = t.strftime("%d/%m %H:%M")
            except Exception:
                hora = HOJE.strftime("%d/%m")
            return {"valor": v, "fechAnterior": round(v / (1 + pct / 100), 2), "var": round(pct, 2), "data": hora}
    return None


def bolsa_cotacaodocafe():
    """Robusta Londres (fechamento) na página cotacaodocafe.com/cafe-na-bolsa/."""
    t = plano(baixar("https://cotacaodocafe.com/cafe-na-bolsa/"))
    m = re.search(r"Robusta Londres\s*\|?\s*US\$\s*(\d{1,2}\.\d{3})/t\s*\|?\s*([▲▼])\s*([+−\-]?\d+(?:,\d+)?)%", t)
    if not m:
        return None
    v = num_br(m.group(1).replace(".", ""))
    pct = num_br(m.group(3).replace("−", "-").replace("+", ""))
    pct = -abs(pct) if m.group(2) == "▼" else abs(pct)
    md = re.search(r"Fechamento de (\d{2}/\d{2})/\d{4}", t)
    return {"valor": v, "fechAnterior": round(v / (1 + pct / 100), 2), "var": round(pct, 2),
            "data": md.group(1) if md else HOJE.strftime("%d/%m")}


def em_reais(prod, valor, d):
    if prod == "arabica":
        return valor / 100 * 132.277 * d
    if prod == "conilon":
        return valor * 0.06 * d
    return valor / 1000 * d  # cacau e pimenta: US$/t -> R$/kg


# ------------------------------------------------------------------- main
def carregar(arq, padrao):
    try:
        return json.loads(arq.read_text(encoding="utf-8"))
    except Exception:
        return padrao


def tentar(nome, func, *args):
    try:
        r = func(*args)
        n = len(r) if isinstance(r, list) else (1 if r else 0)
        log(f"[ok]   {nome}: {n} valor(es)")
        return r
    except Exception as e:
        log(f"[erro] {nome}: {type(e).__name__}: {e}")
        return [] if func not in (src_ipc, dolar, bolsa_yahoo, bolsa_na, bolsa_cotacaodocafe, bolsa_ice) else None


def main():
    antigo = carregar(ARQ_PRECOS, {"produtos": []})
    hist = carregar(ARQ_HIST, [])
    manual = carregar(ARQ_MANUAL, {"fontes": []})
    ant_prod = {p["id"]: p for p in antigo.get("produtos", []) if isinstance(p, dict) and "id" in p}
    ant_fontes = {}
    for pid, p in ant_prod.items():
        for f in p.get("regional", {}).get("fontes", []):
            ant_fontes[(pid, f.get("nome"), f.get("obs"))] = f

    coletadas = []
    for nome, func, args in (
        ("Agrolink conilon", src_agrolink_conilon, ()),
        ("Agrolink ES (arábica rio)", src_agrolink_es, ()),
        ("Agrolink cacau", src_agrolink_cacau, ()),
        ("Notícias Agrícolas conilon (CCCV/Cooabriel)", src_na_conilon, ()),
        ("Cepea (referência)", src_cepea, ()),
        ("Notícias Agrícolas cacau (Mercado do Cacau)", src_na_cacau, ()),
        ("Preço do Cacau", src_precodocacau, ()),
        ("Erasmo Agro (pimenta Painel do Produtor, cacau)", src_erasmo, ()),
        ("Campo Vivo", src_campovivo, (ant_fontes,)),
    ):
        coletadas += tentar(nome, func, *args) or []

    for f in manual.get("fontes", []):
        try:
            if f.get("produto") in PRODUTOS and f.get("valor") and f.get("data"):
                coletadas.append(fonte(f["produto"], f["nome"], f.get("obs", ""), float(f["valor"]),
                                       data_de(f["data"]) or f["data"], manual=True))
        except Exception as e:
            log(f"[erro] manual.json: {e}")

    # dólar
    d_novo = tentar("Dólar", dolar)
    dol = d_novo or antigo.get("dolar") or {"valor": None}
    dv = dol.get("valor")

    produtos = []
    mudou = False
    for pid, cfg in PRODUTOS.items():
        velho = ant_prod.get(pid, {})
        vreg = velho.get("regional", {})
        # fontes desta rodada; o que falhou volta do arquivo anterior
        fs = {(f["nome"], f["obs"]): f for f in coletadas if f["produto"] == pid}
        nomes_frescos = {n for (n, _) in fs}
        for (p2, n2, o2), f in ant_fontes.items():
            if p2 != pid or f.get("manual") or n2 in nomes_frescos or (n2, o2) in fs:
                continue
            dd = data_de(str(f.get("data", "")))
            if dd and (HOJE - dd).days > 30:  # some da lista depois de 30 dias sem atualizar
                continue
            g = dict(f, produto=pid)
            if "referência" in (g.get("obs") or "") or "outro padrão" in (g.get("obs") or ""):
                g["ref"] = True
            fs[(n2, o2)] = g
        lista = []
        for f in fs.values():
            dd = data_de(str(f.get("data", "")))
            idade = (HOJE - dd).days if dd else 999
            ok = (not f.get("ref")) and idade <= DIAS_VALIDOS and dentro(f["valor"], cfg["faixa"])
            g = {k: v for k, v in f.items() if k != "produto"}
            g["usada"] = bool(ok)
            g["data"] = fmt_data(dd) if dd else f.get("data")
            lista.append(g)
        lista.sort(key=lambda g: (not g["usada"], g["nome"]))
        usadas = [g["valor"] for g in lista if g["usada"]]
        media = round(sum(usadas) / len(usadas), 2) if usadas else vreg.get("valor")
        if not usadas:
            log(f"[aviso] {pid}: nenhuma fonte recente; mantendo média anterior")

        # bolsa
        b_cfg = BOLSAS.get(pid)
        vb = velho.get("bolsa") or {}
        if b_cfg:
            b = None
            if b_cfg["yahoo"]:
                b = tentar(f"Bolsa {b_cfg['nome']} (Yahoo)", bolsa_yahoo, b_cfg["yahoo"])
            if not b and b_cfg.get("ice"):
                b = tentar(f"Bolsa {b_cfg['nome']} (ICE)", bolsa_ice, b_cfg["ice"])
            if not b and b_cfg.get("cotacaodocafe"):
                b = tentar(f"Bolsa {b_cfg['nome']} (cotacaodocafe.com)", bolsa_cotacaodocafe)
            if not b and b_cfg["na_mes"]:
                b = tentar(f"Bolsa {b_cfg['nome']} (Notícias Agrícolas)", bolsa_na, b_cfg["na_mes"])
            if b:
                bolsa = {"nome": b_cfg["nome"], "unidade": b_cfg["unidade"], "casas": b_cfg["casas"], **b}
            else:
                bolsa = dict(vb) if vb.get("nome") == b_cfg["nome"] else None
        else:  # pimenta: referência de exportação IPC
            b = tentar("IPC pimenta", src_ipc)
            if b:
                b["fechAnterior"] = b["valor"]  # IPC é diário; a base do estimado é o próprio valor publicado
            bolsa = ({"nome": "Exportação Brasil ASTA (IPC)", "unidade": "US$/t", "casas": 0, **b} if b
                     else (dict(vb) if vb else None))
        if bolsa and dv:
            bolsa["emReais"] = round(em_reais(pid, bolsa["valor"], dv), 2)

        # base do "preço estimado agora"
        ref = vreg.get("ref")
        media_mudou = media is not None and vreg.get("valor") is not None and abs(media - vreg["valor"]) > 0.004
        contrato_mudou = bool(bolsa and vb and bolsa.get("nome") != vb.get("nome"))
        if bolsa and dv and (ref is None or media_mudou or contrato_mudou):
            ref = {"bolsa": bolsa.get("fechAnterior") or bolsa["valor"],
                   "dolar": dol.get("fechAnterior") or dv, "quando": HOJE.strftime("%d/%m")}
        var = round((media / vreg["valor"] - 1) * 100, 2) if media_mudou else vreg.get("var")

        reg = {"valor": media, "var": var, "praca": cfg["praca"], "fontes": lista}
        if ref:
            reg["ref"] = ref
        if pid == "cacau" and media:
            reg["saca"] = round(media * 60, 2)
        item = {"id": pid, "nome": cfg["nome"], "unidade": cfg["unidade"], "unidadeCurta": cfg["unidadeCurta"],
                "regional": reg, "bolsa": bolsa}
        if pid == "pimenta":
            item["nota"] = "Pimenta não é negociada em bolsa. Referência: preço de exportação (IPC)."
        produtos.append(item)
        mudou |= media_mudou or bool(bolsa and vb and abs((bolsa.get("valor") or 0) - (vb.get("valor") or 0)) > 1e-9)

    if d_novo and antigo.get("dolar", {}).get("valor") != dv:
        mudou = True

    agora = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    novo = {"atualizadoEm": agora, "dolar": dol, "produtos": produtos, "log": LOG[-40:]}
    DADOS.mkdir(parents=True, exist_ok=True)
    ARQ_PRECOS.write_text(json.dumps(novo, ensure_ascii=False, indent=1), encoding="utf-8")

    if mudou or not hist:
        P = {p["id"]: p for p in produtos}
        ponto = {"t": agora, "dolar": dv}
        for pid in PRODUTOS:
            ponto[pid] = P[pid]["regional"]["valor"]
            if P[pid].get("bolsa"):
                ponto[pid + "Bolsa"] = P[pid]["bolsa"].get("emReais")
        hist.append(ponto)
        hist = hist[-3000:]
        ARQ_HIST.write_text(json.dumps(hist, ensure_ascii=False), encoding="utf-8")
        log("[ok]   histórico: novo ponto")
    else:
        log("[ok]   histórico: nada mudou")

    for p in produtos:
        r = p["regional"]
        n = sum(1 for f in r["fontes"] if f["usada"])
        log(f"       {p['nome']}: R$ {r['valor']} ({n} fontes)")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        traceback.print_exc()
        sys.exit(1)

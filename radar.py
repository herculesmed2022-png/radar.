#!/usr/bin/env python3
"""Radar de diretrizes: busca novidades e envia notificação pelo ntfy."""
import json, os, re, sys, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

TOPIC = os.environ.get("NTFY_TOPIC", "").strip()
SEEN = "seen.json"
MAX_PER_SOURCE = 4

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "radar-diretrizes/1.0"})
    with urllib.request.urlopen(req, timeout=40) as r:
        return r.read()

def gnews(q):
    url = "https://news.google.com/rss/search?" + urllib.parse.urlencode(
        {"q": q + " when:7d", "hl": "pt-BR", "gl": "BR", "ceid": "BR:pt-419"})
    return rss(url)

def rss(url):
    root = ET.fromstring(get(url))
    atom = "{http://www.w3.org/2005/Atom}"
    out = []
    for it in root.iter("item"):
        out.append((it.findtext("title", "").strip(), it.findtext("link", "").strip()))
    for it in root.iter(atom + "entry"):
        link = it.find(atom + "link")
        out.append((it.findtext(atom + "title", "").strip(),
                    link.get("href", "") if link is not None else ""))
    return out

def pubmed(term):
    base = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
    q = urllib.parse.urlencode({"db": "pubmed", "term": term, "reldate": 7,
        "datetype": "edat", "retmax": 20, "retmode": "json", "sort": "date"})
    ids = json.loads(get(base + "esearch.fcgi?" + q))["esearchresult"]["idlist"]
    if not ids:
        return []
    q = urllib.parse.urlencode({"db": "pubmed", "id": ",".join(ids), "retmode": "json"})
    res = json.loads(get(base + "esummary.fcgi?" + q))["result"]
    return [(res[i]["title"], f"https://pubmed.ncbi.nlm.nih.gov/{i}/") for i in ids if i in res]

GUIDE = "(guideline[pt] OR practice guideline[pt])"
SOURCES = {
    "Cirurgia (internacional)": lambda: pubmed(GUIDE + " AND (surgery OR surgical)"),
    "Diretrizes internacionais": lambda: pubmed(GUIDE),
    "Brasil: sociedades": lambda: gnews('"nova diretriz" (sociedade brasileira OR médicos)'),
    "Brasil: SUS/Conitec": lambda: gnews('"protocolo clínico" (Conitec OR "Ministério da Saúde")'),
    "Guideline Atlas": lambda: rss("https://eloco.github.io/guideline-atlas/feed.xml"),
}

def notify(title, body, link=""):
    data = {"topic": TOPIC, "title": title, "message": body}
    if link:
        data["click"] = link
    req = urllib.request.Request("https://ntfy.sh/", data=json.dumps(data).encode(),
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=40).read()

def main():
    if not TOPIC:
        sys.exit("Falta o secret NTFY_TOPIC")
    first = not os.path.exists(SEEN)
    seen = [] if first else json.load(open(SEEN))
    known, failed = set(seen), []
    if first:
        notify("Radar ligado", "Teste OK. Novidades chegam por aqui.")
    for name, fetch in SOURCES.items():
        try:
            new = [(t, l) for t, l in fetch() if l and l not in known]
            # no máximo MAX_PER_SOURCE por dia; o resto fica para a próxima execução
            for title, link in new[:1 if first else MAX_PER_SOURCE]:
                notify(name, re.sub(r"<[^>]+>", "", title)[:300], link)
                seen.append(link); known.add(link)
        except Exception as e:
            failed.append(name)
            print(f"ERRO {name}: {e}")
    json.dump(seen[-3000:], open(SEEN, "w"), indent=0)
    if failed:
        notify("Radar: fonte com falha", ", ".join(failed))

if __name__ == "__main__":
    main()

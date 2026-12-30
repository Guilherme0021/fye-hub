"""Pesquisas de catálogo oficiais, sem autenticação, redirecionamento ou modelos."""
import json
import urllib.parse
import urllib.request
from datetime import datetime, timezone, timedelta
from urllib.error import HTTPError


class FixedOrigin(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def fetch(url, params):
    req = urllib.request.Request(url+"?"+urllib.parse.urlencode(params),
                                 headers={"User-Agent": "FYE-HUB/1.0", "Accept": "application/json"})
    try:
        with urllib.request.build_opener(FixedOrigin).open(req, timeout=10) as r:
            return json.loads(r.read(3000000))
    except HTTPError as e:
        raise ValueError("Limite atingido" if e.code in (403, 429) else "Indisponível") from e


def search(source, query, country, days):
    now = datetime.now(timezone.utc)
    since = now - timedelta(days=days)
    if source == "apple" and country:
        rows = fetch("https://itunes.apple.com/search", dict(term=query, country=country,
                     entity="software", limit=100))["results"]
        fields = ("trackName", "trackViewUrl", "releaseDate")
        domain = "apps.apple.com"
        name = "App Store"
    elif source == "github" and not country:
        rows = fetch("https://api.github.com/search/repositories",
                     dict(q=query+" created:>="+since.date().isoformat(), sort="stars", per_page=40))["items"]
        fields = ("full_name", "html_url", "created_at")
        domain = "github.com"
        name = "GitHub Search"
    else:
        raise ValueError("Mercado incompatível")
    result = []
    for row in rows:
        title, url, stamp = [row.get(f) for f in fields]
        if not title or not url or not stamp or not url.startswith("https://"+domain+"/"):
            continue
        date = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
        if since <= date <= now:
            hit = dict(title=title[:200], url=url, platform=name, country=country, date=stamp)
            if source == "github" and type(row.get("stargazers_count")) is int:
                hit["stars"] = row["stargazers_count"]
            result.append(hit)
    return result

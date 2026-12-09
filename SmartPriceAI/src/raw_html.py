"""Public HTML only; no credentials, redirects, or anti-bot bypass."""
from urllib.parse import urlsplit
from urllib.request import Request, build_opener
from urllib.robotparser import RobotFileParser
from providers.http_clients import NoRedirect

AGENT="SmartPriceAI"
LIMIT=2_000_000

def read_html(url, *, allowed_hosts, opener=None):
    p=urlsplit(url)
    if p.scheme!="https" or p.hostname not in allowed_hosts or p.username or p.password or p.port not in (None,443):
        raise ValueError("Unapproved URL")
    opener=opener or build_opener(NoRedirect())
    def read(target, expected):
        with opener.open(Request(target,headers={"User-Agent":AGENT}),timeout=15) as response:
            if response.headers.get_content_type() not in expected:
                raise ValueError("Unexpected content type")
            raw=response.read(LIMIT+1)
            if len(raw)>LIMIT:
                raise ValueError("Response too large")
            return raw.decode(response.headers.get_content_charset() or "utf-8",errors="replace")
    robots=RobotFileParser()
    try:
        robots.parse(read("https://"+p.hostname+"/robots.txt",{"text/plain"}).splitlines())
    except OSError as exc:
        exc.probe_stage="robots"
        raise
    if not robots.can_fetch(AGENT,url):
        raise ValueError("Robots disallows access")
    try:
        return read(url,{"text/html","application/xhtml+xml"})
    except OSError as exc:
        exc.probe_stage="product"
        raise

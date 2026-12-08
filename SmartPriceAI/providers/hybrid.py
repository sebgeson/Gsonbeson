"""Opt-in direct retrieval; never bypass access denials."""
from urllib.parse import urlsplit
from urllib.request import Request, build_opener
from urllib.robotparser import RobotFileParser
from providers.http_clients import NoRedirect
from providers.structured import structured
from providers.extract import HOSTS

AGENT="SmartPriceAI"
def direct_html(url, allowed_hosts):
    p=urlsplit(url)
    if p.scheme!="https" or p.hostname not in allowed_hosts or p.hostname not in HOSTS or p.username or p.password or p.port not in (None,443):
        raise ValueError("Direct retrieval not authorized")
    opener=build_opener(NoRedirect())
    def read(target,limit):
        with opener.open(Request(target,headers={"User-Agent":AGENT}),timeout=15) as response:
            data=response.read(limit+1)
            if len(data)>limit:
                raise ValueError("Response too large")
            return data.decode("utf-8",errors="replace")
    robots=RobotFileParser()
    robots.parse(read("https://"+p.hostname+"/robots.txt",250000).splitlines())
    if not robots.can_fetch(AGENT,url) or robots.crawl_delay(AGENT) or robots.request_rate(AGENT):
        raise ValueError("Robots policy restricts retrieval")
    return read(url,5_000_000)

def collect_hybrid(fish, urls, product_id, *, allowed_hosts=(), direct=direct_html):
    urls=list(dict.fromkeys(urls))
    response=fish.fetch(urls)
    if not isinstance(response,dict) or not isinstance(response.get("results"),list):
        raise ValueError("Unexpected TinyFish response")
    rows,issues=[],[]
    # Any provider error blocks direct fallback for that URL.
    errors={e.get("url"):e.get("error","unknown") for e in response.get("errors",[])}
    for url in urls:
        if url in errors:
            issues.append((url,errors[url]))
            continue
        matches=[r for r in response["results"] if r.get("url")==url]
        if len(matches)!=1:
            issues.append((url,"missing_or_ambiguous_response"))
            continue
        result=matches[0]
        primary=structured([result],product_id)
        if primary:
            rows.extend(primary)
            continue
        if urlsplit(url).hostname not in allowed_hosts:
            issues.append((url,"no_verified_extraction"))
            continue
        try:
            html=direct(url,allowed_hosts)
            if any(marker in html.lower() for marker in ("captcha","access denied","verify you are human")):
                raise ValueError("Access challenge")
            candidate=structured([{**result,"html":html}],product_id)
            rows.extend(candidate)
            if not candidate:
                issues.append((url,"no_verified_extraction"))
        except (OSError,ValueError):
            issues.append((url,"direct_unavailable"))
    return {"rows":rows,"issues":issues}

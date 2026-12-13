"""Public job feeds. Every fetcher returns a list of plain dicts; one broken
feed never stops the others."""

import datetime
import email.utils
import html
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ElementTree

MAX_BYTES = 30_000_000
UA = "joblander/0.1"


def get_bytes(url, accept="application/json"):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": accept})
    with urllib.request.urlopen(req, timeout=40) as res:
        return res.read(MAX_BYTES)


def get_json(url):
    return json.loads(get_bytes(url))


def text(raw):
    """HTML to short plain text."""
    s = html.unescape(str(raw or ""))
    s = re.sub(r"<(br|/p|/li|/h\d|/div)[^>]*>", "\n", s, flags=re.I)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"\n\s*\n+", "\n", re.sub(r"[ \t]+", " ", s)).strip()[:6000]


def day(value):
    """ISO date from an ISO string or a unix timestamp; '' when unknown."""
    if isinstance(value, (int, float)):
        if value > 10**11:
            value /= 1000
        return datetime.datetime.fromtimestamp(value, datetime.UTC).date().isoformat()
    match = re.match(r"\d{4}-\d{2}-\d{2}", str(value or ""))
    return match.group(0) if match else ""


def job(source, uid, title, company, location, url, description, posted):
    url = str(url or "")
    title = text(title)
    if not url.startswith(("https://", "http://")) or not title:
        return None
    return {
        "id": f"{source}:{uid}",
        "source": source,
        "title": title[:200],
        "company": text(company)[:120],
        "location": text(location)[:160],
        "url": url,
        "description": text(description),
        "posted": day(posted),
    }


def remotive(_):
    data = get_json("https://remotive.com/api/remote-jobs?category=software-dev")
    return [
        job("remotive", j["id"], j["title"], j["company_name"], j.get("candidate_required_location"),
            j["url"], j.get("description"), j.get("publication_date"))
        for j in data["jobs"]
    ]


def remoteok(_):
    data = get_json("https://remoteok.com/api")
    return [
        job("remoteok", j["id"], j.get("position"), j.get("company"), j.get("location"),
            j.get("url"), j.get("description"), j.get("date"))
        for j in data
        if "id" in j
    ]


def arbeitnow(_):
    data = get_json("https://www.arbeitnow.com/api/job-board-api")
    return [
        job("arbeitnow", j["slug"], j["title"], j["company_name"],
            j.get("location", "") + (" (remote)" if j.get("remote") else ""),
            j["url"], j.get("description"), j.get("created_at"))
        for j in data["data"]
    ]


def jobicy(_):
    base = "https://jobicy.com/api/v2/remote-jobs?count=50&industry=dev"
    found = {j["id"]: j for url in (base, base + "&tag=junior") for j in get_json(url)["jobs"]}
    return [
        job("jobicy", j["id"], j["jobTitle"], j["companyName"], j.get("jobGeo"), j["url"],
            j.get("jobDescription"), j.get("pubDate"))
        for j in found.values()
    ]


def weworkremotely(_):
    feed = get_bytes("https://weworkremotely.com/categories/remote-programming-jobs.rss", "application/rss+xml")
    out = []
    for item in ElementTree.fromstring(feed).findall("./channel/item"):
        company, _, title = (item.findtext("title") or "").partition(": ")
        try:
            posted = email.utils.parsedate_to_datetime(item.findtext("pubDate")).date().isoformat()
        except (TypeError, ValueError):
            posted = ""
        out.append(job("weworkremotely", item.findtext("guid") or item.findtext("link"), title or company,
                       company if title else "", item.findtext("region"), item.findtext("link"),
                       item.findtext("description"), posted))
    return out


def himalayas(_):
    data = get_json("https://himalayas.app/jobs/api?limit=100")
    return [
        job("himalayas", j.get("guid") or j.get("applicationLink"), j["title"], j.get("companyName"),
            ", ".join(map(str, j.get("locationRestrictions") or [])) or "Worldwide",
            j.get("applicationLink"), j.get("description"), j.get("pubDate"))
        for j in data["jobs"]
    ]


def greenhouse(companies):
    out = []
    for c in companies:
        slug = urllib.parse.quote(c, safe="")
        data = get_json(f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true")
        out += [
            job("greenhouse", j["id"], j["title"], c, (j.get("location") or {}).get("name"),
                j["absolute_url"], j.get("content"), j.get("updated_at"))
            for j in data["jobs"]
        ]
    return out


def lever(companies):
    out = []
    for c in companies:
        slug = urllib.parse.quote(c, safe="")
        data = get_json(f"https://api.lever.co/v0/postings/{slug}?mode=json")
        out += [
            job("lever", j["id"], j["text"], c, (j.get("categories") or {}).get("location"),
                j["hostedUrl"], j.get("descriptionPlain"), j.get("createdAt"))
            for j in data
        ]
    return out


def ashby(companies):
    out = []
    for c in companies:
        slug = urllib.parse.quote(c, safe="")
        data = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
        out += [
            job("ashby", j["id"], j["title"], c,
                (j.get("location") or "") + (" (remote)" if j.get("isRemote") else ""),
                j["jobUrl"], j.get("descriptionPlain"), j.get("publishedAt"))
            for j in data["jobs"]
        ]
    return out


SENIOR_LEVELS = ("mid_senior_level", "director", "executive")


def smartrecruiters(companies, options=None):
    """Employers' own boards, optionally limited to one country. Descriptions are
    fetched later by describe(), only for offers worth scoring."""
    options = options or {}
    country = options.get("country", "")
    out = []
    for c in companies:
        slug = urllib.parse.quote(c, safe="")
        for offset in range(0, 500, 100):
            query = urllib.parse.urlencode({"limit": 100, "offset": offset, **({"country": country} if country else {})})
            data = get_json(f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?{query}")
            for j in data["content"]:
                if options.get("junior_only") and (j.get("experienceLevel") or {}).get("id") in SENIOR_LEVELS:
                    continue
                place = j.get("location") or {}
                out.append(job("smartrecruiters", f"{c}/{j['id']}", j["name"], (j.get("company") or {}).get("name") or c,
                               place.get("fullLocation") or place.get("city"),
                               f"https://jobs.smartrecruiters.com/{slug}/{urllib.parse.quote(str(j['id']), safe='')}",
                               "", j.get("releasedDate")))
            if offset + 100 >= data.get("totalFound", 0):
                break
    return out


def describe(item):
    """The description of an offer whose list did not include it."""
    if item["source"] != "smartrecruiters":
        return ""
    company, _, posting = item["id"].partition(":")[2].partition("/")
    quote = lambda part: urllib.parse.quote(part, safe="")
    data = get_json(f"https://api.smartrecruiters.com/v1/companies/{quote(company)}/postings/{quote(posting)}")
    sections = (data.get("jobAd") or {}).get("sections") or {}
    return text(" ".join((sections.get(k) or {}).get("text", "") for k in ("jobDescription", "qualifications")))


SOURCES = {f.__name__: f for f in (remotive, remoteok, arbeitnow, jobicy, himalayas, weworkremotely,
                                   greenhouse, lever, ashby, smartrecruiters)}


def fetch_all(config, log=print, options=None):
    jobs = []
    for name, settings in config.items():
        if not settings or name not in SOURCES:
            continue
        try:
            extra = (options,) if name == "smartrecruiters" else ()
            found = [j for j in SOURCES[name](settings, *extra) if j]
        except Exception as error:  # a feed changing shape must not stop the run
            log(f"source {name} failed: {type(error).__name__}: {error}")
            continue
        log(f"source {name}: {len(found)} jobs")
        jobs += found
    return jobs

"""Open the application in a visible browser and fill what is certain.

It never presses Submit. It only types your details on the offer's own site
or a known application system, never on whatever page you wander to."""

import re
import time
from urllib.parse import urlsplit

ATS = ("greenhouse.io", "lever.co", "ashbyhq.com", "workable.com", "recruitee.com",
       "smartrecruiters.com", "breezy.hr", "teamtailor.com", "personio.com", "personio.de")


def trusted(url, job_url):
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or not host:
        return False
    if host == (urlsplit(job_url).hostname or "").lower():
        return True
    return any(host == d or host.endswith("." + d) for d in ATS)


def fields(profile):
    first, _, last = profile["name"].partition(" ")
    link = lambda word: next((x for x in profile["links"] if word in x), "")
    return [
        (r"first[\s_-]*name|pr[ée]nom", first),
        (r"last[\s_-]*name|family name|surname", last),
        (r"full[\s_-]*name|^\s*name\b|your name", profile["name"]),
        (r"e-?mail", profile["email"]),
        (r"phone|mobile", profile["phone"]),
        (r"linkedin", link("linkedin")),
        (r"github", link("github")),
        (r"portfolio|website|personal site", profile.get("website", "")),
    ]


def fill_frame(frame, profile, pdf, cover):
    for pattern, value in [*fields(profile), (r"cover letter", cover)]:
        if not value:
            continue
        boxes = frame.get_by_label(re.compile(pattern, re.I))
        for i in range(boxes.count()):
            box = boxes.nth(i)
            try:
                if box.is_editable(timeout=300) and not box.input_value(timeout=300):
                    box.fill(value, timeout=1000)
            except Exception:
                pass  # not a text box (checkbox, custom widget): leave it to you
    uploads = frame.locator("input[type=file]")
    for i in range(uploads.count()):
        upload = uploads.nth(i)
        try:
            label = upload.evaluate(
                "e => [e.name, e.id, e.getAttribute('aria-label'), ...[...(e.labels || [])].map(l => l.textContent)].join(' ')"
            )
            if re.search(r"resume|\bcv\b|_cv", label, re.I) and not upload.evaluate("e => e.files.length"):
                upload.set_input_files(str(pdf))
        except Exception:
            pass


def open_and_fill(job, profile, pdf, cover, minutes=30):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=False)
        page = browser.new_page()
        page.goto(job["url"], timeout=60_000)
        end = time.time() + minutes * 60
        while time.time() < end and browser.is_connected() and browser.contexts and browser.contexts[0].pages:
            for tab in list(browser.contexts[0].pages):
                for frame in tab.frames:
                    if trusted(frame.url, job["url"]):
                        try:
                            fill_frame(frame, profile, pdf, cover)
                        except Exception:
                            pass  # page changed under us; next pass retries
            time.sleep(3)

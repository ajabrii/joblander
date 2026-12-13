import datetime
import base64
import http.client
import json
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from joblander import apply, auto, bot, builder, cv, llm, match, onboarding, sources, web
from joblander.config import load_config, load_env, load_json
from joblander.store import Store

PROFILE = load_json("profile.example.json")
CONFIG = load_json("config.example.json")


def job(**over):
    base = {"id": "x:1", "source": "x", "title": "Junior AI Engineer", "company": "Acme",
            "location": "Worldwide", "url": "https://acme.test/j/1", "description": "Build agents.",
            "posted": "2026-12-10"}
    return {**base, **over}


class FakeTelegram:
    chat_id = "42"

    def __init__(self):
        self.sent, self.files, self.calls = [], [], []

    def send(self, text, buttons=None):
        self.sent.append((text, buttons))

    def send_file(self, path, caption=""):
        self.files.append(path)

    def call(self, method, **params):
        self.calls.append(method)


class Sources(unittest.TestCase):
    def test_html_is_stripped_and_bad_links_dropped(self):
        j = sources.job("s", 1, "Dev &amp; Ops", "C", "L", "https://a.test", "<p>Hi<br>there</p>", 1_790_000_000)
        self.assertEqual((j["title"], j["description"]), ("Dev & Ops", "Hi\nthere"))
        self.assertRegex(j["posted"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertIsNone(sources.job("s", 1, "T", "C", "L", "javascript:alert(1)", "", ""))

    def test_one_broken_source_does_not_stop_the_run(self):
        original = dict(sources.SOURCES)
        sources.SOURCES.update(remotive=lambda _: 1 / 0, jobicy=lambda _: [job(), None])
        try:
            found = sources.fetch_all({"remotive": True, "jobicy": True, "lever": []}, log=lambda _: None)
        finally:
            sources.SOURCES.update(original)
        self.assertEqual(len(found), 1)


class Filtering(unittest.TestCase):
    today = datetime.date(2026, 12, 13)

    def keep(self, **over):
        return match.prefilter(job(**over), CONFIG, self.today)

    def test_seniority_age_and_whole_words(self):
        self.assertTrue(self.keep())
        self.assertFalse(self.keep(title="Senior Software Engineer"))
        self.assertFalse(self.keep(title="Email Campaign Specialist"))  # "ai" inside a word
        self.assertFalse(self.keep(posted="2026-10-01"))
        self.assertTrue(self.keep(posted=""))

    def test_scores_are_clamped_and_unknown_numbers_ignored(self):
        reply = {"scores": [{"n": 0, "score": 900, "reason": "r"}, {"n": 7, "score": 1, "reason": "r"},
                            {"n": 0, "score": 1, "reason": "again"}]}
        got = list(match.score([job()], PROFILE, CONFIG, lambda *a: reply))
        self.assertEqual([(s, r) for _, s, r in got], [(100, "r")])


class Storage(unittest.TestCase):
    def test_same_offer_from_two_boards_is_stored_once(self):
        store = Store(":memory:")
        self.assertEqual(store.add([job(), job(id="y:2", source="y", title="Junior AI engineer ")]), 1)
        with self.assertRaises(ValueError):
            store.set("x:1", url="https://evil.test")


class CV(unittest.TestCase):
    def test_only_profile_facts_survive_and_text_is_escaped(self):
        made = cv.assemble({"headline": "CEO", "summary": "<script>", "project_ids": ["nope", "openhud", "openhud"],
                            "skills": ["python", "Kubernetes"], "cover_letter": "c"}, PROFILE)
        self.assertEqual(made["headline"], PROFILE["headlines"][0])
        self.assertEqual([p["id"] for p in made["projects"]], ["openhud"])
        self.assertEqual(made["skills"], ["Python"])
        page = cv.render(made, PROFILE)
        self.assertIn("&lt;script&gt;", page)
        self.assertNotIn("<script>", page)

    def test_invented_numbers_are_flagged(self):
        self.assertEqual(cv.unknown_numbers("I have 9 years since 2025", PROFILE, job()), ["9"])


class Model(unittest.TestCase):
    def test_runs_without_tools_and_reads_the_json(self):
        seen = {}

        def runner(cmd, **kw):
            seen["cmd"] = cmd
            return subprocess.CompletedProcess(cmd, 0, json.dumps({"structured_output": {"a": 1}}), "")

        self.assertEqual(llm.ask("p", {}, runner=runner), {"a": 1})
        self.assertIn("--safe-mode", seen["cmd"])
        self.assertEqual(seen["cmd"][seen["cmd"].index("--tools") + 1], "")


class Chat(unittest.TestCase):
    def setUp(self):
        self.store, self.tg, self.spawned = Store(":memory:"), FakeTelegram(), []
        self.store.add([job()])
        self.bot = bot.Bot(self.store, self.tg, PROFILE, CONFIG, None, spawn=lambda *a, **k: self.spawned.append(a))

    def press(self, data, user=42):
        self.bot.handle({"callback_query": {"id": "q", "from": {"id": user}, "data": data,
                                            "message": {"chat": {"id": user}}}})

    def test_strangers_are_ignored(self):
        self.press("fill:1", user=666)
        self.assertEqual((self.spawned, self.tg.sent, self.tg.calls), ([], [], []))

    def test_owner_buttons_work_and_junk_is_ignored(self):
        self.press("skip:1")
        self.assertEqual(self.store.get("x:1")["status"], "skipped")
        self.press("fill:1; rm -rf /")
        self.assertEqual(self.spawned, [])

    def test_scan_then_notify_sends_each_match_once(self):
        ask = lambda *a: {"scores": [{"n": 0, "score": 80, "reason": "fits"}]}
        store = Store(":memory:")
        config = {**CONFIG, "max_age_days": 10_000}
        bot.scan(store, PROFILE, config, ask, fetch=lambda *a, **k: [job()])
        bot.notify(store, self.tg, config)
        bot.notify(store, self.tg, config)
        self.assertEqual(len(self.tg.sent), 1)


class Filling(unittest.TestCase):
    def test_details_are_only_typed_on_trusted_sites(self):
        url = "https://acme.test/jobs/1"
        self.assertTrue(apply.trusted("https://boards.greenhouse.io/acme", url))
        self.assertTrue(apply.trusted("https://acme.test/apply", url))
        for bad in ("http://acme.test/apply", "https://greenhouse.io.evil.test/x", "https://evil-lever.co/x"):
            self.assertFalse(apply.trusted(bad, url), bad)


class Dashboard(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        path = Path(self.tmp.name) / "jobs.db"
        self.store = Store(path)
        self.store.add([job()])
        self.store.set("x:1", score=80, status="match")
        self.spawned = []
        profile = Path(self.tmp.name) / "profile.json"
        profile.write_text(json.dumps(PROFILE))
        jobs = web.Jobs(lambda: Store(path), spawn=lambda *a, **k: self.spawned.append(a), folder=Path(self.tmp.name),
                        profile=profile, settings=Path(self.tmp.name) / "auto.json",
                        config=Path(self.tmp.name) / "config.json",
                        link=onboarding.Link(env=Path(self.tmp.name) / ".env"))
        self.profile = profile
        self.httpd = web.server(0, jobs)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.httpd.server_address[1]}"

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def request(self, path, body=None, **headers):
        req = urllib.request.Request(self.base + path, data=body and json.dumps(body).encode(), headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=5) as res:
                return res.status, res.read()
        except urllib.error.HTTPError as error:
            return error.code, error.read()

    def post(self, body, **headers):
        return self.request("/api/action", body, **{"Content-Type": "application/json", **headers})[0]

    def test_own_page_can_read_and_act(self):
        status, body = self.request("/api/data")
        self.assertEqual((status, json.loads(body)["stats"]["matches"]), (200, 1))
        self.assertEqual(self.post({"action": "skip", "ref": 1}), 200)
        self.assertEqual(self.store.get("x:1")["status"], "skipped")

    def test_auto_switch_and_profile_save(self):
        self.assertEqual(self.post({"action": "auto_on"}), 200)
        self.assertTrue(json.loads(self.request("/api/data")[1])["auto"]["enabled"])
        self.assertEqual(len(self.spawned), 1)
        headers = {"Content-Type": "application/json"}
        changed = {"profile": {**PROFILE, "name": "New Name"}}
        self.assertEqual(self.request("/api/profile", changed, **headers)[0], 200)
        self.assertEqual(json.loads(self.request("/api/profile")[1])["name"], "New Name")
        self.assertEqual(self.request("/api/profile", changed, Origin="https://evil.test", **headers)[0], 403)

    def test_new_install_needs_setup_before_it_acts(self):
        self.profile.unlink()
        self.assertTrue(json.loads(self.request("/api/data")[1])["setup"])
        self.assertEqual(self.post({"action": "scan"}), 400)
        self.assertEqual(json.loads(self.request("/api/profile")[1])["name"], "")
        self.assertFalse(json.loads(self.request("/api/setup")[1])["hasProfile"])
        self.assertEqual(self.spawned, [])

    def test_other_sites_and_junk_are_refused(self):
        skip = {"action": "skip", "ref": 1}
        self.assertEqual(self.post(skip, Origin="https://evil.test"), 403)
        self.assertEqual(self.post(skip, **{"Content-Type": "text/plain"}), 403)
        self.assertEqual(self.request("/api/data", Host="evil.test")[0], 403)
        self.assertEqual(self.post({"action": "cv", "ref": "1; ls"}), 400)
        self.assertEqual(self.post({"action": "fill", "ref": 1}), 400)  # no CV yet
        self.assertEqual(self.request("/api/cv/../../.env")[0], 404)
        self.assertEqual((self.spawned, self.store.get("x:1")["status"]), ([], "match"))


class Auto(unittest.TestCase):
    def test_only_strong_matches_within_the_daily_limit(self):
        store = Store(":memory:")
        store.add([job(), job(id="x:2", title="Two"), job(id="x:3", title="Three")])
        for ref, score in (("x:1", 70), ("x:2", 90), ("x:3", 80)):
            store.set(ref, score=score, status="match")
        with tempfile.TemporaryDirectory() as tmp:
            made = []

            def make(j, ref, *rest):
                made.append(j["id"])
                (Path(tmp) / str(ref)).mkdir()
                (Path(tmp) / str(ref) / "a.pdf").write_bytes(b"x")

            settings = {**auto.DEFAULTS, "cvs_per_day": 1}
            for _ in range(2):
                auto.prepare(store, PROFILE, CONFIG, None, settings, folder=Path(tmp), make=make)
            self.assertEqual(made, ["x:2"])

    def test_off_by_default_and_waits_between_rounds(self):
        self.assertFalse(auto.due(auto.DEFAULTS, CONFIG, now=10**9))
        on = {**auto.DEFAULTS, "enabled": True, "last_run": 10**9}
        self.assertFalse(auto.due(on, CONFIG, now=10**9 + 60))
        self.assertTrue(auto.due(on, CONFIG, now=10**9 + 10**6))


class Builder(unittest.TestCase):
    def test_bad_profiles_are_refused_and_saving_keeps_a_backup(self):
        for bad in (None, {}, {**PROFILE, "skills": []}, {**PROFILE, "skills": "C"}):
            with self.assertRaises(ValueError):
                builder.clean(bad)
        with tempfile.TemporaryDirectory() as tmp:
            path, backup = Path(tmp) / "p.json", Path(tmp) / "b.json"
            path.write_text("old")
            twin = {"name": "Openhud", "stack": "", "bullets": ["<b>"], "show": False}
            saved = builder.save({**PROFILE, "projects": [*PROFILE["projects"], twin]}, path, backup)
            self.assertEqual(backup.read_text(), "old")
            self.assertEqual(saved["projects"][-1]["id"], "openhud2")
            self.assertEqual(len(builder.general(saved)["projects"]), sum(p.get("show", True) for p in PROFILE["projects"]))
            self.assertNotIn("<img", builder.preview({**saved, "summary": "<img src=x>"}))


class Setup(unittest.TestCase):
    def form(self, **over):
        return {"wants": "Junior roles", "include_title": ["Engineer"], "exclude_title": ["senior"],
                "country": "MA", "min_score": 60, "junior_only": True,
                "sources": {"remotive": True, "smartrecruiters": ["Devoteam"]}, **over}

    def test_settings_are_validated_and_other_keys_kept(self):
        made = onboarding.clean_config(self.form(), {"score_per_scan": 7})
        self.assertEqual((made["country"], made["include_title"], made["score_per_scan"]), ("ma", ["engineer"], 7))
        for bad in (self.form(country="Morocco"), self.form(min_score="60"), self.form(wants=""),
                    self.form(sources={"ashby": ["../etc"]}), self.form(sources={})):
            with self.assertRaises(ValueError):
                onboarding.clean_config(bad, {})

    def test_telegram_is_saved_only_after_you_confirm(self):
        class Fake:
            def __init__(self, *a):
                pass

            def call(self, method):
                return {"username": "my_bot"}

            def updates(self, offset, wait=0):
                return [{"message": {"chat": {"type": "private", "id": 7, "username": "me"}}}]

            def send(self, text):
                pass

        with tempfile.TemporaryDirectory() as tmp:
            link = onboarding.Link(Fake, Path(tmp) / ".env")
            with self.assertRaises(ValueError):
                link.confirm()
            self.assertEqual(link.start("123456:" + "a" * 35), "my_bot")
            self.assertEqual(link.find(), "me")
            self.assertFalse(link.connected())
            link.confirm()
            self.assertEqual((Path(tmp) / ".env").stat().st_mode & 0o777, 0o600)

    def test_rss_and_company_boards_are_read(self):
        feed = (b"<rss><channel><item><title>Acme: Junior Dev</title><region>Anywhere</region>"
                b"<link>https://a.test/1</link><pubDate>Wed, 18 Nov 2026 00:12:31 +0000</pubDate></item></channel></rss>")
        listing = {"totalFound": 2, "content": [
            {"id": "1", "name": "Stage PFE", "experienceLevel": {"id": "internship"}, "location": {"fullLocation": "Rabat"}},
            {"id": "2", "name": "Lead", "experienceLevel": {"id": "director"}}]}
        saved = sources.get_bytes, sources.get_json
        sources.get_bytes, sources.get_json = lambda *a: feed, lambda url: listing
        try:
            rss = sources.weworkremotely(True)[0]
            found = sources.smartrecruiters(["Co"], {"country": "ma", "junior_only": True})
        finally:
            sources.get_bytes, sources.get_json = saved
        self.assertEqual((rss["company"], rss["title"], rss["posted"]), ("Acme", "Junior Dev", "2026-11-18"))
        self.assertEqual([(j["title"], j["id"]) for j in found], [("Stage PFE", "smartrecruiters:Co/1")])


class Password(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        here = Path(self.tmp.name)
        jobs = web.Jobs(store_factory=lambda: Store(here / "j.db"), profile=here / "p.json",
                        settings=here / "a.json", config=here / "c.json", password="correct horse")
        self.httpd = web.server(0, jobs)
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.tmp.cleanup()

    def status(self, password=None, **headers):
        if password:
            headers["Authorization"] = "Basic " + base64.b64encode(f"me:{password}".encode()).decode()
        link = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        link.request("GET", "/api/data", headers=headers)
        code = link.getresponse().status
        link.close()
        return code

    def test_only_the_password_gets_in(self):
        self.assertEqual(self.status(), 401)
        self.assertEqual(self.status("wrong password"), 401)
        self.assertEqual(self.status("correct horse"), 200)
        self.assertEqual(self.status("correct horse", Host="jobs.example.com"), 200)
        self.assertEqual(self.status("correct horse", Origin="https://evil.test"), 403)


class Env(unittest.TestCase):
    def test_env_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            path.write_text('# c\nTELEGRAM_CHAT_ID="7"\n')
            self.assertEqual(load_env(path)["TELEGRAM_CHAT_ID"], "7")


if __name__ == "__main__":
    unittest.main()

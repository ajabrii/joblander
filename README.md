<p align="center">
  <img src="docs/art/banner.gif" width="960" alt="JOBLANDER: a pixel lander sets down on its pad and reports a match scoring 92">
</p>

<p align="center">
  <a href="https://github.com/ajabrii/joblander/actions/workflows/test.yml"><img src="https://github.com/ajabrii/joblander/actions/workflows/test.yml/badge.svg" alt="tests"></a>
  <img src="https://img.shields.io/badge/license-MIT-ff91ac" alt="MIT license">
  <img src="https://img.shields.io/badge/self--hosted-docker-87003c" alt="self-hosted with Docker">
</p>

<p align="center"><b>A self-hosted agent that hunts for jobs while you sleep.</b><br>
It reads the job boards, scores each offer against your profile, pings you on Telegram,<br>
and writes a CV for the ones worth it. You press Submit.</p>

![The Matches page: offers with a score out of 100, the reason, and buttons to make a CV, view, mark applied or skip](docs/art/matches.png)

<sub>Screenshots use made-up companies and a made-up person.</sub>

## What it does

- **Watches** Remotive, Remote OK, Arbeitnow, Jobicy, Himalayas, We Work Remotely, and any company board on Greenhouse, Lever, Ashby or SmartRecruiters.
- **Filters** by the titles you want and do not want, then has Claude score what is left, with one line saying why.
- **Alerts** you on Telegram, with buttons to make a CV or skip.
- **Writes** a one page CV and a cover letter per offer, from your facts only, and warns you about any number it cannot find in your profile.
- **Never applies for you.** On your own computer it can fill the form; you check it and submit.

## Self-host it

You need Docker and a way to reach Claude: a Claude plan or an API key.

```sh
git clone https://github.com/ajabrii/joblander && cd joblander
cp .env.example .env
```

Fill in two lines of `.env`:

```sh
JOBLANDER_PASSWORD=pick-a-long-one
CLAUDE_CODE_OAUTH_TOKEN=...   # run `claude setup-token` and paste it, or set ANTHROPIC_API_KEY
```

Then:

```sh
docker compose up -d --build
```

Open **http://localhost:8765**, enter your password (any username), and the setup wizard takes it from there: your CV (type it, or paste an old one), the job you want, where to look, and Telegram.

From then on it scans every 3 hours, restarts with your machine, and keeps your data in a Docker volume.

```sh
docker compose logs -f                      # watch it work
git pull && docker compose up -d --build    # update
```

### Reach it from your phone

Telegram already does that. For the dashboard, the port is only open on the machine running it. Pick one:

| | |
|---|---|
| SSH tunnel | `ssh -L 8765:127.0.0.1:8765 you@server`, then open `localhost:8765` |
| Tailscale | `tailscale serve 8765` gives you a private HTTPS address |
| Your own domain | put a reverse proxy with HTTPS in front of port 8765 |

Do not publish port 8765 to the internet as it is: the password would travel unencrypted.

## Or run it on your computer

```sh
./start.sh
```

Needs Python 3.12+, Node 20+, Chrome or Chromium, and the `claude` CLI signed in. This is the way to get **Fill application**, which opens the form in your own browser. For an agent that stays on, use `.venv/bin/python -m joblander serve`, or install [`joblander.service`](joblander.service):

```sh
mkdir -p ~/.config/systemd/user && cp joblander.service ~/.config/systemd/user/
systemctl --user enable --now joblander
```

## How it works

```mermaid
flowchart LR
  A[Job boards] --> B[Title filter] --> C[Claude scores] --> D{Good enough?}
  D -- yes --> E[Telegram + dashboard]
  E --> F[Tailored CV and cover letter] --> G[You press Submit]
  D -- no --> H[Ruled out, still listed]
```

![The Pipeline page: offers flowing from each source through the filter and scoring to your matches](docs/art/pipeline.png)

![The My CV page: a form on the left and the CV as it will print on the right](docs/art/builder.png)

**Auto mode**, a switch on the Matches page, also writes CVs without being asked: for scores of 75 or more, up to 5 a day (`data/auto.json`).

## Safety

- Job posts are written by strangers. Claude reads them with **no tools, no plugins and no MCP servers**, so the worst a hostile post can do is skew its own score.
- The Telegram bot obeys your chat only.
- The dashboard refuses to open to other machines without a password, and ignores requests from other websites.
- Your profile, settings, tokens and offers stay on your machine and are ignored by git. What leaves it: your profile and the job post go to Claude, and your alerts and CVs go to you through Telegram.

## Not covered

LinkedIn, Indeed, Rekrute and emploi.ma are not read. Boards change their feeds; a source that breaks is logged and skipped.

## Change what it looks for

Run **Setup** again, or edit `config.json`. In Docker it lives in the volume next to your profile.

## Hack on it

```sh
python3 -m unittest discover -s tests     # no dependencies
cd dashboard && npm install && npm run build
```

The agent is plain Python in [`joblander/`](joblander). The dashboard is [OpenUI](https://www.openui.com), with its page in [`program.js`](dashboard/src/program.js) and components in [`library.jsx`](dashboard/src/library.jsx).

## Credits

- Dashboard design after [Nod](https://github.com/n8n-io/nod) (Apache 2.0, see [`dashboard/NOTICE`](dashboard/NOTICE)).
- Banner made with [pixelfx](https://github.com/patch-gg/pixelfx); its source is [`docs/art/banner.js`](docs/art/banner.js).

[MIT](LICENSE)

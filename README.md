# telegram-catchup

Summarizes the messages you actually have not read in one Telegram group, and
pushes the summary to your own Telegram bot chat — so it shows up as a
notification on your phone and reads the same on your PC.

It logs in as **you** (Telethon), because the Telegram bot API has no notion of
"unread": a bot cannot see your read marker and cannot see messages sent before
it joined. The bot here is only the delivery channel.

Reading the group never marks it read. Your blue unread line stays where it is.

## Setup

1. **Telegram API credentials** — sign in at https://my.telegram.org, open "API
   development tools", and note `api_id` and `api_hash`.
2. **A bot to deliver to** — message [@BotFather](https://t.me/BotFather), send
   `/newbot`, keep the token. Then open your new bot's chat and press **Start**
   once: a bot may not message anyone who has never started it.
3. **Your own chat id** — send any message to
   [@userinfobot](https://t.me/userinfobot); it replies with your numeric id.
4. **Install** (a virtualenv is recommended; on Debian-based systems a
   system-wide `pip install telethon` can fail to build its `pyaes`
   dependency):

   ```bash
   python3 -m venv .venv
   .venv/bin/pip install -e .
   ```

5. **First login** — run the dry run once and enter the code Telegram sends to
   your phone. The session is then stored and you are not asked again:

   ```bash
   .venv/bin/python -m catchup --dry-run
   ```

   `--dry-run` prints the summary instead of sending it, and does not advance
   the "already summarized" marker.

## Environment variables

| Variable | Required | Meaning |
|---|---|---|
| `TG_API_ID` | yes | from my.telegram.org |
| `TG_API_HASH` | yes | from my.telegram.org |
| `TG_GROUP` | yes | the group: `@publicname`, an invite-less username, or its numeric id |
| `TG_BOT_TOKEN` | yes (not for `--dry-run`) | from @BotFather |
| `TG_MY_CHAT_ID` | yes (not for `--dry-run`) | your own numeric chat id |
| `LLM_API_KEY` | yes | key for whichever endpoint you use |
| `LLM_STYLE` | no | `anthropic` (default) or `openai` |
| `LLM_BASE_URL` | no | defaults to the official endpoint for the style |
| `LLM_MODEL` | no | defaults to `claude-haiku-5-5` / `gpt-4o-mini` |

Any OpenAI-compatible endpoint works: set `LLM_STYLE=openai` and point
`LLM_BASE_URL` at it. For NVIDIA NIM / Nemotron:

```
LLM_STYLE=openai
LLM_BASE_URL=https://integrate.api.nvidia.com/v1
LLM_MODEL=nvidia/nemotron-3-super-120b-a12b
```

Copy the exact model id from the model's page on build.nvidia.com — the
catalog changes.

## Finding a private group's id

A private group has no `@username`. Print the id of every group you are in:

```bash
./run.sh --list-groups          # Windows: .\run.ps1 --list-groups
```

Each line is `id<TAB>N unread<TAB>name`. Put the id in `TG_GROUP` (group ids
are negative, e.g. `-1001234567890`). This needs only `TG_API_ID` and
`TG_API_HASH`, so you can run it before the rest of `.env` is filled.

State lives in `~/.local/state/telegram-catchup/` — the Telethon session and a
one-line `state.json` holding the last summarized message id.

## Running on a schedule

Hourly, via `crontab -e`:

```cron
0 * * * * cd /path/to/telegram-catchup && .venv/bin/python -m catchup >> /tmp/catchup.log 2>&1
```

Nothing unread, nothing new: it sends nothing. If the summary or the send
fails, the marker is not advanced, so the next run retries the same messages.

## What this is not

- Not a bot other people in the group can command. It is your account; nobody
  else sees it. Someone who wants the same thing runs their own copy with their
  own credentials.
- One group only, no database, no server.

## Warnings

- **The `.session` file is as good as your password.** It is a logged-in
  Telegram session. Keep it out of git (it is gitignored) and out of shared
  backups.
- **Group messages are sent to the LLM endpoint you configure.** Other people's
  words leave Telegram. Decide whether that is acceptable for your group.

## Verified behaviour

- `unread_count` for the configured group on a real account: _(fill in after
  the first run — see the design doc, which flags this as unverified)_

## One-command run

macOS / Linux:

```bash
cp .env.example .env   # fill in your values
./run.sh --dry-run     # print the summary, send nothing
./run.sh               # send it to your bot chat
```

Windows (PowerShell):

```powershell
Copy-Item .env.example .env   # fill in your values
.\run.ps1 --dry-run           # print the summary, send nothing
.\run.ps1                     # send it to your bot chat
```

If PowerShell refuses to run the script, allow local scripts once:
`Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

## Windows setup

```powershell
python -m venv .venv
.venv\Scripts\pip install -e .
```

For the hourly schedule, use Task Scheduler instead of cron: create a basic
task, repeat hourly, action `powershell.exe` with arguments
`-File C:\path\to\telegram-catchup\run.ps1`.

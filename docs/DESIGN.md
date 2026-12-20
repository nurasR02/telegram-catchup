# Telegram catch-up summarizer — design

Date: 2026-12-20
Status: approved by user

## Intent / why

User is in a Telegram group that moves fast. They want to come back and be
told what they missed, instead of scrolling. Delivery must be readable on
both phone and PC, and must not clutter Saved Messages.

## Key constraint (drove the whole design)

A Telegram **bot** cannot do this job:

- bots have no access to read state ("unread" does not exist in the bot API)
- bots cannot see messages sent before they joined the group
- in groups, privacy mode hides non-command messages unless disabled / admin

A **user-account client** (Telethon) can: it sees real `unread_count` and full
history. So the reader is a user client. The bot is kept only as a delivery
channel, because a bot DM is a separate chat that pushes a notification to the
phone.

## Approaches considered

1. **Pure bot, logs messages itself.** Bot joins, privacy off, stores every
   message; `/catchup` summarizes since last call. Works for a whole group and
   for other people. Rejected: "unread" would be fake (since-last-command, not
   the user's real read marker), and it cannot see any history before it joined.
2. **Telethon user client, output to Saved Messages.** Real unread. Readable
   everywhere. Rejected in favour of 3: Saved Messages gets cluttered and gives
   a weaker notification.
3. **Telethon user client reads, own bot DMs the summary.** CHOSEN. Real
   unread, clean separate chat, real push notification on the phone, and it
   removes the need for any phone-side trigger — the bot tells the user instead
   of the user asking.

## Goals

- Summarize messages the user has actually not read in one named group.
- Deliver to a private bot chat; readable on phone and PC, no app to install.
- Work with any LLM the user supplies a key for (Anthropic or any
  OpenAI-compatible endpoint via a base URL).
- Never mark the group as read — the user's blue unread line must stay put.
- Send nothing when there is nothing unread.
- Never summarize the same messages twice.

## Non-goals / anti-goals

- No shared bot other group members can command. (Technically impossible
  together with real unread; another person wanting this copies the script and
  supplies their own credentials.)
- No database, no server, no web UI, no daemon.
- No multi-group support in v1.
- Failure mode to avoid: duplicate or empty summaries spamming the bot chat.

## Design

One Python file, `catchup.py`, run by cron on the user's PC (hourly) or by hand.

Flow:

1. Telethon connects using a stored session file (login once, interactively).
2. Resolve the configured group; read its `unread_count`.
3. If 0, or if nothing newer than the stored last-summarized message id, exit
   silently.
4. Fetch those messages; format as `sender: text`.
5. Send to the LLM with a short summarize prompt.
6. POST the summary to `api.telegram.org/bot<token>/sendMessage` addressed to
   the user's own chat id.
7. Persist the newest summarized message id to a small local file.

`read_history` is never called, so the group stays unread in the user's client.

## Configuration (all environment variables)

`TG_API_ID`, `TG_API_HASH` (Telethon), `TG_BOT_TOKEN`, `TG_MY_CHAT_ID`,
`TG_GROUP`, LLM API key, optional LLM base URL and model.

One-time setup by the user: create a bot with @BotFather, press `/start` on it
once (a bot cannot message a user who has never started it), get api id/hash
from my.telegram.org.

## Decisions left to the builder

- Exact LLM client (plain HTTP vs a small SDK) and the summary prompt wording.
- Where the state file and session file live, and their permissions.
- How many messages to cap a single summary at.

## Known shortcuts / risks

- Requires the PC to be on at cron time; a missed hour is picked up by the next
  run. Moving the same file to an always-on host needs no code change.
- The Telethon session file is password-grade: it must be kept out of git and
  out of backups that others can read.
- Group messages are sent to whichever LLM endpoint is configured; other
  people's words leave Telegram.
- Unverified: exact `unread_count` behaviour on large or muted groups. To be
  checked during the build.

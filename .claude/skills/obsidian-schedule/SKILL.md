---
name: obsidian-schedule
description: Create or move a Google Calendar event - standalone, from a vault task, or via suggested time slots - and link it back to the task. Use when the user asks to create, move or plan a calendar event or appointment ("put it in my calendar", "set up a call", "move the meeting"). Requires the Google Calendar connector.
---

Execute `/obsidian-schedule $ARGUMENTS`:

This skill writes to Google Calendar through the Google Calendar connector (tools `list_events`, `create_event`, `update_event`, `suggest_time`, `list_calendars`, whatever their prefix). If those tools are not available, say that the Google Calendar connector is not enabled (`python3 scripts/setup.py add google-calendar` explains how) and stop.

Three modes, chosen from the shape of the first argument:

**Mode A - Standalone**: `/obsidian-schedule "<title>" <when> <duration>`
Example: `/obsidian-schedule "Sync with Acme" 2026-06-02 14:00 60min` - the meeting has no vault task yet.

**Mode B - From a task**: `/obsidian-schedule task:<path-or-fuzzy-title> <when> [duration]`
Example: `/obsidian-schedule task:wiki/tasks/Renew AWS cert.md 2026-06-02 14:00 30min` - the event is tied to an existing task, given as a path or a fuzzy title searched in `wiki/tasks/` and on the boards.

**Mode C - Suggest a time**: `/obsidian-schedule task:<path-or-fuzzy-title> suggest:<window> [duration]`
Example: `/obsidian-schedule task:onboarding call suggest:next-week 45min` - calls `suggest_time`, shows the proposed slots and waits for the user to pick one. Window: `today`, `tomorrow`, `week`, `next-week` or `YYYY-MM-DD..YYYY-MM-DD`.

Steps:

1. Take the timezone from `CRITICAL_FACTS.md`.
2. Parse the arguments into Mode A, B or C. If it is ambiguous, ask one clarifying question; never guess.
3. Mode B/C - find the task: read the path, or search `wiki/tasks/` and the boards in `wiki/boards/` (project tasks are checklist lines there) and confirm with the user. Extract title, description (body up to the first `##`), `related-people`, `due`, `related-projects`.
4. Attendee emails: for each `[[Person Name]]`, read `email:` in `wiki/people/Person Name.md`. If it is missing, ask whether to (a) proceed without that person, (b) get the email and update the person note, or (c) stop. Never invent or guess an email.
5. Build the event: `summary` from the task title or the quoted string; `description` from the task description plus `Vault task: <vault-relative path>` (Mode B/C); start and end in ISO 8601 with the timezone offset; the resolved attendees; default reminders unless asked otherwise; a Meet link only when the event is a call with people outside the user's domain or the task mentions a call or video.
6. Conflict check: `list_events` over the slot. If something overlaps, show it (title, time, attendee count) and ask: proceed anyway, pick another time, or stop. Default: never double-book.
7. Mode C: resolve the window, call `suggest_time` with duration and attendees, show up to 5 slots, wait for the choice, then go to steps 6 and 8.
8. Create the event with `create_event`; keep `id`, `htmlLink`, start, end, Meet link if any.
9. Mode B/C - link back to the task with Edit (never overwrite the file): add `Scheduled: <htmlLink> at <when>` at the end of the task body. If the task was already scheduled (it has a `Scheduled:` line with an event), it is a reschedule: use `update_event` on that event and replace the line, never leave an orphan event.
10. For each invited person whose note has no `last-interaction`, or an older one, set it to the event date.
11. Append to `Logs/YYYY-MM-DD.md`: `**HH:MM** - schedule | <mode> - "<title>" at <when> with <n> attendees`.
12. If today's daily note exists, add one line under `## Log`: event title, time and link.
13. Confirm in chat: title and time, attendees invited (and skipped for a missing email), event and Meet URLs, the task updated, and any person note that still needs an `email:`.

Never schedule over an existing event without explicit confirmation, never create a second event for an already scheduled task, never invite an email you had to guess.

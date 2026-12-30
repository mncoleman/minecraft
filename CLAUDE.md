# CLAUDE.md — minecraft

Private, browser-based Minecraft (Eaglercraft) server + web panel, live at
**minecraft.mncoleman.com**. The panel (`auth/`, a Bun + Hono service) handles
login, worlds, and feedback (every world is open to every player; there are no
friend lists or sharing since 2026-11-30); the game runs in a separate hardened
container. See `README.md` for the full architecture and `deploy/DEPLOY.md` for
the deploy/rollback runbook.

## ⚠️ Live means pushed (ALWAYS follow this)

Whatever is deployed to the box must be on `main` on GitHub. When you deploy
from a branch, merge it into `main` and push in the same piece of work — never
leave live code that exists only locally or on an unpushed branch. If a deploy
is rolled back, push the rollback too. Push with the personal `mncoleman` gh
account (`gh auth switch -u mncoleman`, then switch back).

Every panel deploy adds a version to the top of `auth/VERSION` (date plus that
day's deploy number, e.g. `2026.12.30.8`) with a plain-English line for each
change; players see those lines when they point at the version. Commit it with
the change and send it to the box. The command is in `deploy/DEPLOY.md`, "Deploy".

## Panel feedback → GitHub issues

The **Feedback** tab (`auth/src/feedback.ts`) lets any logged-in player send
general feedback, a feature request, or a bug report. Each submission:

1. is recorded in the `feedback` table,
2. DMs the owner on Telegram, and
3. **auto-creates a GitHub issue in this repo** labelled `panel-feedback` plus a
   kind label (`feedback` / `enhancement` / `bug`).

Players can see the status of everything they've sent under **Feedback → "Your
recent submissions"**, which reads each issue's live state + labels (cached ~60s)
and shows a status badge.

### ⚠️ Resolution labeling convention (ALWAYS follow this)

**When you close a `panel-feedback` issue, you MUST add exactly one resolution
label** so the submitter sees an accurate status in the panel:

| Add this label on close | Panel shows | Use when |
| --- | --- | --- |
| `complete` | **Completed** (green) | The request was done / shipped / fixed. |
| `could-not-fulfil` | **Couldn't do this** (muted) | It won't or can't be done. |

A `panel-feedback` issue closed **without** one of these labels shows a neutral
**"Closed"** in the panel — that's the signal you forgot to label it. Don't
leave panel-feedback issues closed-but-unlabeled.

While an item is being actively worked on, you may add an `in-progress` label to
an **open** issue; the panel then shows **In progress** instead of **Open**.

The panel matches these labels case-insensitively and also accepts common
synonyms, so the exact spelling is forgiving:

- **Completed:** `complete`, `completed`, `done`, `addressed`, `fixed`,
  `shipped`, `resolved`
- **Couldn't do this:** `could-not-fulfil`, `could-not-fulfill`, `cannot-fulfil`,
  `cant-do`, `wontfix`, `wont-fix`, `not-planned`, `declined` (closing the issue
  with GitHub's native "not planned" reason also maps here)
- **In progress:** `in-progress`, `wip`, `working-on-it`

The canonical two to use are **`complete`** and **`could-not-fulfil`** — they
exist as repo labels. The mapping lives in `statusFor()` in
`auth/src/feedback.ts`; keep this table and that function in sync.

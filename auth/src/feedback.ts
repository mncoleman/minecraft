// ── Feedback tab ─────────────────────────────────────────────────────────────
// A panel form where any logged-in user can send general feedback, request a
// feature, or report a bug. Each submission is:
//   1. recorded in the `feedback` table (audit + "your recent submissions"),
//   2. DM'd to the owner over Telegram (reuses the presence-notify bot), and
//   3. filed as a GitHub issue in the project repo (mncoleman/minecraft).
// Steps 2 and 3 are best-effort: a submission is never lost just because
// Telegram or GitHub is unreachable/unconfigured.

import type { Hono, Context } from "hono";
import { randomUUID } from "node:crypto";
import { db } from "./db.ts";
import { config } from "./config.ts";
import { currentSession, clientIp, rateLimited } from "./session.ts";
import { shell, esc, icon, pageHead, tiles, panel } from "./layout.ts";
import { notifyOwner, tgEsc } from "./telegram_notify.ts";
import { sendFeedbackReply } from "./mailer.ts";

const now = () => Math.floor(Date.now() / 1000);
const MAX_MSG = 4000;

// kind → human label, icon name, badge class, and the GitHub label we tag it with.
const KINDS = {
  general: { label: "General feedback", iconName: "message", badge: "badge", ghLabel: "feedback" },
  feature: { label: "Feature request", iconName: "sparkles", badge: "badge badge-owner", ghLabel: "enhancement" },
  bug: { label: "Bug report", iconName: "bug", badge: "badge badge-muted", ghLabel: "bug" },
} as const;
type Kind = keyof typeof KINDS;
function isKind(k: string): k is Kind {
  return k === "general" || k === "feature" || k === "bug";
}

interface FeedbackRow {
  id: string;
  user_id: string;
  username: string;
  kind: string;
  message: string;
  page: string | null;
  issue_number: number | null;
  issue_url: string | null;
  source: string;            // 'panel' (form/widget) | 'claude' (MCP tool)
  created_at: number;
}

interface ReplyRow { id: string; feedback_id: string; author: string; message: string; emailed: number; created_at: number }
const MAX_REPLY = 4000;

function allFeedback(limit = 200): FeedbackRow[] {
  return db.query("SELECT * FROM feedback ORDER BY created_at DESC LIMIT ?").all(limit) as FeedbackRow[];
}
function repliesFor(ids: string[]): Map<string, ReplyRow[]> {
  const map = new Map<string, ReplyRow[]>();
  if (!ids.length) return map;
  const rows = db.query(`SELECT * FROM feedback_replies WHERE feedback_id IN (${ids.map(() => "?").join(",")}) ORDER BY created_at`)
    .all(...ids) as ReplyRow[];
  for (const r of rows) (map.get(r.feedback_id) ?? map.set(r.feedback_id, []).get(r.feedback_id)!).push(r);
  return map;
}
const sourceBadge = (src: string) => src === "claude"
  ? `<span class="badge badge-owner" title="Sent by the player's Claude through the MCP connector">${icon("sparkles")} via Claude</span>`
  : `<span class="badge badge-muted" title="Sent from the panel form">${icon("message")} via panel</span>`;
const nl2br = (t: string) => esc(t).replace(/\n/g, "<br/>");
/** Replies come from the platform: who wrote one is stored, never shown. */
function repliesBlock(list: ReplyRow[] | undefined, admin = false): string {
  if (!list?.length) return "";
  return list.map((r) => `<div style="margin:.4rem 0 0 .2rem;padding:.4rem .6rem;border-left:3px solid var(--ok, #3a8f5f);background:rgba(58,143,95,.08);border-radius:4px">
      <div class="hint" style="margin-bottom:.15rem">${icon("message")} <b>Reply</b> · ${ymd(r.created_at)}${admin ? (r.emailed ? " · emailed" : " · not emailed") : ""}</div>
      <div style="word-break:break-word">${nl2br(r.message)}</div>
    </div>`).join("");
}

function recentForUser(userId: string, limit = 10): FeedbackRow[] {
  return db
    .query("SELECT * FROM feedback WHERE user_id = ? ORDER BY created_at DESC LIMIT ?")
    .all(userId, limit) as FeedbackRow[];
}

function ymd(ts: number): string {
  return new Date(ts * 1000).toISOString().slice(0, 10);
}

// ── GitHub issue creation ────────────────────────────────────────────────────
// POST to the Issues API. Best-effort: returns null (and logs) on any failure so
// the submission still records + notifies even if GitHub is down or unconfigured.
async function createGithubIssue(
  kind: Kind,
  title: string,
  body: string,
): Promise<{ number: number; url: string } | null> {
  if (!config.github.token) {
    console.warn("[feedback] GITHUB_ISSUES_TOKEN unset; skipping issue creation");
    return null;
  }
  // repo comes from trusted env, but guard the shape anyway (it goes into a URL).
  if (!/^[\w.-]+\/[\w.-]+$/.test(config.github.repo)) {
    console.error(`[feedback] invalid GITHUB_REPO "${config.github.repo}"; skipping issue creation`);
    return null;
  }
  try {
    const res = await fetch(`https://api.github.com/repos/${config.github.repo}/issues`, {
      method: "POST",
      headers: {
        Authorization: `Bearer ${config.github.token}`,
        Accept: "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": "application/json",
        "User-Agent": "mc-auth-feedback",
      },
      body: JSON.stringify({ title, body, labels: [KINDS[kind].ghLabel, "panel-feedback"] }),
      signal: AbortSignal.timeout(10000),
    });
    if (!res.ok) {
      console.error(`[feedback] GitHub issue create failed ${res.status}: ${await res.text()}`);
      return null;
    }
    const data = (await res.json()) as { number?: number; html_url?: string };
    if (typeof data.number !== "number" || !data.html_url) return null;
    console.log(`[feedback] filed issue #${data.number}: ${data.html_url}`);
    return { number: data.number, url: data.html_url };
  } catch (e: any) {
    console.error("[feedback] GitHub issue create error:", e?.message || e);
    return null;
  }
}

function issueTitle(kind: Kind, message: string): string {
  const firstLine = message.split("\n")[0].trim();
  const short = firstLine.length > 80 ? firstLine.slice(0, 79) + "…" : firstLine;
  return `[${KINDS[kind].label}] ${short || "(no summary)"}`;
}

function issueBody(o: { username: string; kind: Kind; message: string; page: string | null; viaClaude?: boolean }): string {
  return [
    `**Type:** ${KINDS[o.kind].label}`,
    `**From:** ${o.username}`,
    o.page ? `**Where:** ${o.page}` : null,
    "",
    "---",
    "",
    o.message,
    "",
    "---",
    o.viaClaude
      ? `_Filed by ${o.username}'s Claude through the panel's MCP feedback tool._`
      : "_Filed automatically from the Minecraft panel feedback form._",
  ]
    .filter((l) => l !== null)
    .join("\n");
}

// ── live issue status (for "your recent submissions") ────────────────────────
// Each submission's status is read from its GitHub issue: open vs closed, plus
// the resolution label we attach on close. The labeling convention lives in
// CLAUDE.md: when a panel-feedback issue is closed it MUST get `complete` (done)
// or `could-not-fulfil` (won't/can't do) so the submitter sees it here. One
// cached batch call (per-minute) covers everyone's recent submissions.
interface LiveIssue {
  state: string;
  stateReason: string | null;
  labels: string[];
}

const DONE_LABELS = ["complete", "completed", "done", "addressed", "fixed", "shipped", "resolved"];
const WONT_LABELS = ["could-not-fulfil", "could-not-fulfill", "cannot-fulfil", "cant-do", "wontfix", "wont-fix", "not-planned", "declined"];
const PROGRESS_LABELS = ["in-progress", "in progress", "wip", "working-on-it"];

let issueCache: { at: number; map: Map<number, LiveIssue> } | null = null;
const ISSUE_TTL_MS = 60_000;

// Page loads that arrive while a refresh is under way share it instead of
// each calling GitHub.
let issueInflight: Promise<Map<number, LiveIssue>> | null = null;

async function fetchIssueStatuses(): Promise<Map<number, LiveIssue>> {
  if (!config.github.token || !/^[\w.-]+\/[\w.-]+$/.test(config.github.repo)) return new Map<number, LiveIssue>();
  if (issueCache && Date.now() - issueCache.at < ISSUE_TTL_MS) return issueCache.map;
  const fresh = issueInflight ??= loadIssueStatuses().finally(() => { issueInflight = null; });
  return issueCache ? issueCache.map : fresh;             // show what we have; the refresh is there for the next look
}

async function loadIssueStatuses(): Promise<Map<number, LiveIssue>> {
  const empty = new Map<number, LiveIssue>();
  try {
    const res = await fetch(
      `https://api.github.com/repos/${config.github.repo}/issues?labels=panel-feedback&state=all&per_page=100`,
      {
        headers: {
          Authorization: `Bearer ${config.github.token}`,
          Accept: "application/vnd.github+json",
          "X-GitHub-Api-Version": "2022-11-28",
          "User-Agent": "mc-auth-feedback",
        },
        signal: AbortSignal.timeout(8000),
      },
    );
    if (!res.ok) {
      console.error(`[feedback] issue status fetch failed ${res.status}`);
      return issueCache?.map ?? empty; // serve stale on transient error
    }
    const arr = (await res.json()) as any[];
    const map = new Map<number, LiveIssue>();
    for (const it of arr) {
      if (typeof it?.number !== "number") continue;
      const labels = (Array.isArray(it.labels) ? it.labels : [])
        .map((l: any) => String(typeof l === "string" ? l : l?.name ?? "").toLowerCase())
        .filter(Boolean);
      map.set(it.number, { state: String(it.state || "open"), stateReason: it.state_reason ?? null, labels });
    }
    issueCache = { at: Date.now(), map };
    return map;
  } catch (e: any) {
    console.error("[feedback] issue status fetch error:", e?.message || e);
    return issueCache?.map ?? empty;
  }
}

interface Status {
  label: string;
  badge: string;
}
function statusFor(iss: LiveIssue | undefined): Status | null {
  if (!iss) return null;
  const has = (arr: string[]) => iss.labels.some((l) => arr.includes(l));
  if (iss.state === "open") {
    return has(PROGRESS_LABELS)
      ? { label: "In progress", badge: "badge badge-owner" }
      : { label: "Open", badge: "badge" };
  }
  // Closed: the resolution LABEL is the source of truth (CLAUDE.md convention).
  // GitHub's default close reason is "completed", so we don't trust it for "done"
  // — only the explicit label — but we do honor a "not_planned" close reason.
  if (has(DONE_LABELS)) return { label: "Completed", badge: "badge badge-ok" };
  if (has(WONT_LABELS) || iss.stateReason === "not_planned") return { label: "Couldn't do this", badge: "badge badge-muted" };
  return { label: "Closed", badge: "badge badge-member" };
}

// ── page ─────────────────────────────────────────────────────────────────────
function feedbackPage(
  me: { sub: string; username: string; admin: boolean },
  statuses: Map<number, LiveIssue>,
  presetKind?: string | null,
  msg?: string,
  err?: string,
): string {
  const kind: Kind = presetKind && isKind(presetKind) ? presetKind : "general";
  const recent = recentForUser(me.sub);
  const myReplies = repliesFor(recent.map((r) => r.id));

  const opt = (v: Kind) =>
    `<option value="${v}"${v === kind ? " selected" : ""}>${esc(KINDS[v].label)}</option>`;

  const recentBlock = recent.length
    ? `<div class="card">${recent
        .map((r) => {
          const k = isKind(r.kind) ? r.kind : "general";
          const preview = r.message.length > 90 ? r.message.slice(0, 89) + "…" : r.message;
          const st = r.issue_number != null ? statusFor(statuses.get(r.issue_number)) : null;
          const statusBadge = st ? `<span class="${st.badge}">${esc(st.label)}</span>` : "";
          const right = r.issue_url
            ? `<div style="display:flex;flex-direction:column;align-items:flex-end;gap:.3rem">
                 ${statusBadge}
                 <a class="pill" href="${esc(r.issue_url)}" target="_blank" rel="noopener">#${r.issue_number} ↗</a>
               </div>`
            : `<span class="hint">sent</span>`;
          return `<div class="row" style="justify-content:space-between;align-items:flex-start;margin:.4rem 0">
            <span style="flex:1;min-width:0">
              <span class="${KINDS[k].badge}">${icon(KINDS[k].iconName)} ${esc(KINDS[k].label)}</span>
              <span class="hint" style="margin-left:.4rem">${ymd(r.created_at)}</span>
              <div style="margin-top:.2rem;word-break:break-word">${esc(preview)}</div>
              ${repliesBlock(myReplies.get(r.id))}
            </span>
            <span style="flex:none;margin-left:.6rem">${right}</span>
          </div>`;
        })
        .join("")}</div>`
    : "";

  const labels = recent.map((r) => (r.issue_number != null ? statusFor(statuses.get(r.issue_number))?.label ?? "Open" : "Open"));
  const countOf = (l: string) => labels.filter((x) => x === l).length;
  const body = `
    ${pageHead({
      eyebrow: "Help",
      title: `${icon("message")} Feedback`,
      sub: "Send feedback, a feature request or a bug report. Requests and bugs are tracked on GitHub.",
    })}
    ${tiles([
      { k: "Sent", v: recent.length, f: "recent", icon: "message" },
      { k: "Open", v: countOf("Open"), icon: "inbox" },
      { k: "In progress", v: countOf("In progress"), tone: "26", icon: "activity" },
      { k: "Completed", v: countOf("Completed"), tone: "18", icon: "check" },
    ])}
    <div class="cols">
    <div>
    <h2>Send feedback</h2>
    <div class="card">
      <form method="post" action="/feedback">
        <label class="hint" style="display:block;margin-bottom:.3rem">What kind of feedback is this?</label>
        <div class="row" style="margin:0 0 .8rem">
          <select name="kind" style="flex:none;min-width:220px">
            ${opt("general")}${opt("feature")}${opt("bug")}
          </select>
        </div>

        <label class="hint" style="display:block;margin-bottom:.3rem">Tell us about it</label>
        <textarea name="message" required maxlength="${MAX_MSG}" placeholder="Describe your feedback, the feature you'd like, or what went wrong (and how to reproduce it)…" style="min-height:150px;font-family:inherit;font-size:1rem;resize:vertical"></textarea>

        <label class="hint" style="display:block;margin:.8rem 0 .3rem">Where in the game/panel was this? <span style="opacity:.7">(optional)</span></label>
        <input name="page" maxlength="200" placeholder="e.g. the Worlds tab, or in-game in my world" autocomplete="off" style="width:100%"/>

        <div class="row" style="margin:1rem 0 0;justify-content:flex-end">
          <button class="btn-primary" type="submit">Send feedback</button>
        </div>
      </form>
    </div>

    </div>
    <div>
    <h2>Your recent submissions</h2>
    ${recent.length ? `<p class="hint" style="margin:-.3rem 0 .6rem">The status updates on its own as we work through them. You'll see <b>Completed</b> or <b>Couldn't do this</b> once an item is wrapped up.</p>${recentBlock}` : '<div class="empty">Nothing sent yet. Your submissions and their status show up here.</div>'}
    </div>
    </div>
    ${me.admin ? adminBlock(statuses) : ""}
  `;
  return shell({ title: "Feedback", active: "feedback", username: me.username, admin: me.admin, body, msg, err });
}

// Admin only: every player's submissions, newest first, with a reply box.
function adminBlock(statuses: Map<number, LiveIssue>): string {
  const all = allFeedback();
  const replies = repliesFor(all.map((r) => r.id));
  const rows = all.map((r) => {
    const k = isKind(r.kind) ? r.kind : "general";
    const st = r.issue_number != null ? statusFor(statuses.get(r.issue_number)) ?? { label: "Open", badge: "badge" } : null;
    const n = replies.get(r.id)?.length ?? 0;
    return `<div class="card" id="fb-${esc(r.id)}" style="margin:.6rem 0">
      <div class="row" style="justify-content:space-between;align-items:flex-start;gap:.6rem;margin:0">
        <span style="flex:1;min-width:0">
          <b>${esc(r.username)}</b>
          <span class="${KINDS[k].badge}" style="margin-left:.3rem">${icon(KINDS[k].iconName)} ${esc(KINDS[k].label)}</span>
          ${sourceBadge(r.source)}
          <span class="hint" style="margin-left:.3rem">${ymd(r.created_at)}</span>
        </span>
        <span style="flex:none;display:flex;gap:.4rem;align-items:center">
          ${st ? `<span class="${st.badge}">${esc(st.label)}</span>` : ""}
          ${r.issue_url ? `<a class="pill" href="${esc(r.issue_url)}" target="_blank" rel="noopener">#${r.issue_number} ↗</a>` : ""}
        </span>
      </div>
      <div style="margin:.4rem 0 0;word-break:break-word">${nl2br(r.message)}</div>
      ${r.page ? `<div class="hint" style="margin-top:.2rem">Where: ${esc(r.page)}</div>` : ""}
      ${repliesBlock(replies.get(r.id), true)}
      <details style="margin-top:.5rem">
        <summary class="hint" style="cursor:pointer">${n ? "Reply again" : "Reply"}</summary>
        <form method="post" action="/feedback/${esc(r.id)}/reply" style="margin-top:.4rem">
          <textarea name="message" required maxlength="${MAX_REPLY}" placeholder="Your reply to ${esc(r.username)}. It's emailed to them and shown under their submission." style="min-height:90px;font-family:inherit;font-size:1rem;resize:vertical;width:100%"></textarea>
          <div class="row" style="margin:.5rem 0 0;justify-content:flex-end"><button class="btn-primary" type="submit">Send reply</button></div>
        </form>
      </details>
    </div>`;
  }).join("");
  const claude = all.filter((r) => r.source === "claude").length;
  return `<h2 style="margin-top:2rem">${icon("inbox")} All feedback <span class="badge badge-owner">admin</span></h2>
    <p class="hint" style="margin:-.3rem 0 .6rem">${all.length} submission${all.length === 1 ? "" : "s"} from every player · ${all.length - claude} via panel, ${claude} via Claude. Replies are emailed to the player and shown on their Feedback tab.</p>
    ${rows || '<div class="empty">No feedback yet.</div>'}`;
}

function sameOrigin(c: Context): boolean {
  const o = c.req.header("origin");
  if (!o) return true; // cookie is SameSite=Lax anyway
  try { return new URL(o).host === new URL(config.publicBaseUrl).host || new URL(o).host === c.req.header("host"); } catch { return false; }
}

// ── routes ───────────────────────────────────────────────────────────────────
async function me(c: Context) {
  const s = await currentSession(c);
  if (!s) return null;
  return { sub: s.sub, username: s.username, admin: !!s.admin };
}

export type FeedbackKind = Kind;
export { isKind as isFeedbackKind, MAX_MSG as FEEDBACK_MAX };

/** Records a submission, files the GitHub issue and DMs the owner. Shared by the panel form and the MCP tool. */
export async function submitFeedback(o: { userId: string; username: string; kind: Kind; message: string; page: string | null; viaClaude?: boolean }):
  Promise<{ message: string; issue: { number: number; url: string } | null }> {
  const id = randomUUID();
  db.run(
    "INSERT INTO feedback (id, user_id, username, kind, message, page, source, created_at) VALUES (?,?,?,?,?,?,?,?)",
    [id, o.userId, o.username, o.kind, o.message, o.page, o.viaClaude ? "claude" : "panel", now()],
  );
  // 1) File a GitHub issue (best-effort).
  const issue = await createGithubIssue(o.kind, issueTitle(o.kind, o.message), issueBody(o));
  if (issue) db.run("UPDATE feedback SET issue_number = ?, issue_url = ? WHERE id = ?", [issue.number, issue.url, id]);
  // 2) DM the owner over Telegram (best-effort; no-ops if the bot is unset).
  const k = KINDS[o.kind];
  const preview = o.message.length > 600 ? o.message.slice(0, 600) + "…" : o.message;
  await notifyOwner(
    `<b>New ${tgEsc(k.label.toLowerCase())}</b> from <b>${tgEsc(o.username)}</b>${o.viaClaude ? " <i>(via their Claude)</i>" : ""}\n\n` +
      `${tgEsc(preview)}` +
      (o.page ? `\n\n<i>Where: ${tgEsc(o.page)}</i>` : "") +
      (issue ? `\n\nIssue #${issue.number}: ${tgEsc(issue.url)}` : ""),
  ).catch(() => {});
  const message = issue
    ? `Thanks! Your ${k.label.toLowerCase()} was sent and filed as issue #${issue.number}.`
    : `Thanks! Your ${k.label.toLowerCase()} was sent to the admin.`;
  return { message, issue };
}

/** A player's recent submissions with their live status (as the panel shows them). */
export async function recentFeedback(userId: string, limit = 10): Promise<Array<{ kind: string; message: string; sent: string; status: string; issue: string | null; replies: Array<{ from: string; message: string; sent: string }> }>> {
  const statuses = await fetchIssueStatuses();
  const rows = recentForUser(userId, limit);
  const reps = repliesFor(rows.map((r) => r.id));
  return rows.map((r) => ({
    replies: (reps.get(r.id) ?? []).map((x) => ({ from: x.author, message: x.message, sent: ymd(x.created_at) })),
    kind: isKind(r.kind) ? KINDS[r.kind].label : r.kind,
    message: r.message.length > 300 ? r.message.slice(0, 299) + "…" : r.message,
    sent: ymd(r.created_at),
    status: statusFor(r.issue_number != null ? statuses.get(r.issue_number) : undefined)?.label ?? (r.issue_number != null ? "Open" : "Sent"),
    issue: r.issue_url,
  }));
}

export function mountFeedback(app: Hono): void {
  app.get("/feedback", async (c) => {
    const m = await me(c);
    if (!m) return c.redirect("/login");
    const statuses = await fetchIssueStatuses();
    return c.html(feedbackPage(m, statuses, c.req.query("kind"), c.req.query("msg"), c.req.query("err")));
  });

  app.post("/feedback/:id/reply", async (c) => {
    const m = await me(c);
    if (!m) return c.redirect("/login");
    if (!m.admin) return c.text("Forbidden", 403);
    if (!sameOrigin(c)) return c.text("Bad origin", 403);
    const id = c.req.param("id");
    const fb = db.query("SELECT * FROM feedback WHERE id = ?").get(id) as FeedbackRow | null;
    if (!fb) return c.redirect("/feedback?err=" + encodeURIComponent("That submission no longer exists."));
    const form = await c.req.parseBody();
    const message = String(form.message ?? "").trim().slice(0, MAX_REPLY);
    if (message.length < 1) return c.redirect("/feedback?err=" + encodeURIComponent("Write a reply first.") + "#fb-" + id);
    const rid = randomUUID();
    db.run("INSERT INTO feedback_replies (id, feedback_id, author, message, emailed, created_at) VALUES (?,?,?,?,0,?)", [rid, id, m.username, message, now()]);
    const u = db.query("SELECT email, email_verified FROM users WHERE id = ?").get(fb.user_id) as { email: string | null; email_verified: number } | null;
    let note = "Reply saved.";
    if (u?.email && u.email_verified) {
      const r = await sendFeedbackReply(u.email, `${config.publicBaseUrl}/feedback`, { reply: message, original: fb.message });
      if (r.ok) { db.run("UPDATE feedback_replies SET emailed = 1 WHERE id = ?", [rid]); note = `Reply sent to ${fb.username} by email and shown on their Feedback tab.`; }
      else note = `Reply saved and shown on ${fb.username}'s Feedback tab, but the email failed (${r.error ?? "unknown error"}).`;
    } else note = `Reply saved and shown on ${fb.username}'s Feedback tab. They have no confirmed email, so nothing was emailed.`;
    return c.redirect("/feedback?msg=" + encodeURIComponent(note) + "#fb-" + id);
  });

  app.post("/feedback", async (c) => {
    // The floating widget submits over fetch with this header and expects a JSON
    // reply (so the page doesn't navigate); the full-page form gets a redirect.
    const wantsJson = c.req.header("x-feedback-widget") === "1";
    const fail = (status: 400 | 401 | 429, msg: string, redirectQs: string) =>
      wantsJson ? c.json({ ok: false, error: msg }, status) : c.redirect("/feedback?" + redirectQs);

    const m = await me(c);
    if (!m) return fail(401, "Please log in again.", "");
    // Light throttle so the form can't be used to spam GitHub issues / Telegram.
    if (rateLimited("feedback:" + clientIp(c), 6, 600)) {
      const msg = "You're sending feedback quickly — please wait a few minutes and try again.";
      return fail(429, msg, "err=" + encodeURIComponent(msg));
    }
    const form = await c.req.parseBody();
    const kindRaw = String(form.kind ?? "general").trim();
    const kind: Kind = isKind(kindRaw) ? kindRaw : "general";
    const message = String(form.message ?? "").trim().slice(0, MAX_MSG);
    const page = String(form.page ?? "").trim().slice(0, 200) || null;
    if (message.length < 3) {
      const msg = "Please write a little more so we know what you mean.";
      return fail(400, msg, "kind=" + kind + "&err=" + encodeURIComponent(msg));
    }

    const { message: thanks, issue } = await submitFeedback({ userId: m.sub, username: m.username, kind, message, page });
    if (wantsJson) {
      return c.json({ ok: true, message: thanks, issue: issue ? { number: issue.number, url: issue.url } : null });
    }
    return c.redirect("/feedback?msg=" + encodeURIComponent(thanks));
  });
}

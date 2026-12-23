import type { Hono, Context } from "hono";
import { currentSession } from "./session.ts";
import { db, type User } from "./db.ts";
import { config } from "./config.ts";
import { shell, esc, jsq, icon, edBadge, pageHead, tiles, panel } from "./layout.ts";
import { listInvites } from "./invites.ts";
import { listAllWorlds, sharesForWorld } from "./worlds.ts";
import { getPresence } from "./presence.ts";
import { isEnabled, multiServer, SERVERS } from "./servers.ts";

const OWNER_EMAIL = (config.adminEmails[0] || "").toLowerCase();

async function meAdmin(c: Context) {
  const s = await currentSession(c);
  if (!s?.admin) return null;
  const u = db.query("SELECT email FROM users WHERE id = ?").get(s.sub) as { email: string | null } | null;
  const owner = !!u?.email && u.email.toLowerCase() === OWNER_EMAIL;
  return { sub: s.sub, username: s.username, owner };
}

const INVITE_FILTERS = ["pending", "accepted", "revoked", "all"] as const;
type InviteFilter = (typeof INVITE_FILTERS)[number];

function adminPage(me: { sub: string; username: string; owner: boolean }, online: Set<string>, inviteFilter: InviteFilter, msg?: string, err?: string): string {
  const users = db.query("SELECT * FROM users ORDER BY created_at").all() as User[];
  const invites = listInvites();
  const every = listAllWorlds();
  const worlds = every.filter((w) => isEnabled(w.server) && w.status === "active");
  // Worlds of a server that no longer runs often share a name with a current one, so they are listed apart. They stay
  // reachable here because a user can't be deleted while one is theirs.
  const retired = every.filter((w) => !worlds.includes(w));
  const userById = (id: string) => users.find((u) => u.id === id);

  // Invite filter (default pending) + per-status counts for the filter tabs.
  const counts = { pending: 0, accepted: 0, revoked: 0, all: invites.length } as Record<InviteFilter, number>;
  for (const iv of invites) if (iv.status in counts) counts[iv.status as InviteFilter]++;
  const shownInvites = inviteFilter === "all" ? invites : invites.filter((iv) => iv.status === inviteFilter);
  const filterTabs = `<div class="filters">${INVITE_FILTERS.map((f) =>
    `<a class="${f === inviteFilter ? "on" : ""}" href="/admin?invites=${f}">${f[0].toUpperCase() + f.slice(1)} (${counts[f]})</a>`).join("")}</div>`;

  const acceptedWhen = (at: number | null) => (at ? new Date(at * 1000).toISOString().slice(0, 10) : "");
  const statusCell = (iv: (typeof invites)[number]) => {
    if (iv.status === "accepted") {
      const who = iv.accepted_username ? esc(iv.accepted_username) : "user removed";
      const when = acceptedWhen(iv.accepted_at);
      return `<span class="badge badge-ok">accepted</span><div class="hint" style="margin-top:.25rem">by ${who}${when ? " · " + when : ""}</div>`;
    }
    if (iv.status === "revoked") return '<span class="badge badge-muted">revoked</span>';
    return '<span class="badge">pending</span>';
  };

  const inviteRows = shownInvites.map((iv) =>
    `<tr>
      <td data-label="Invite">${iv.email ? esc(iv.email) : '<span class="hint">(open link)</span>'}${iv.status === "pending" ? `<br><code style="font-size:.72rem">${esc(config.publicBaseUrl + "/invite/" + iv.code)}</code>` : ""}</td>
      <td data-label="Role">${esc(iv.role)}</td>
      <td data-label="Status">${statusCell(iv)}</td>
      <td data-label="" style="text-align:right">${iv.status === "pending" ? `<form method="post" action="/admin/invites/${esc(iv.code)}/revoke" style="margin:0"><button class="btn-danger">revoke</button></form>` : ""}</td>
    </tr>`).join("");

  const userRows = users.map((u) => {
    const isOwnerRow = (u.email || "").toLowerCase() === OWNER_EMAIL;
    const roleForm = me.owner && !isOwnerRow
      ? `<form method="post" action="/admin/users/${u.id}/role" style="margin:0;display:inline"><input type="hidden" name="is_admin" value="${u.is_admin ? 0 : 1}"/><button class="btn-ghost">${u.is_admin ? "demote" : "make admin"}</button></form>`
      : "";
    // Admins can delete users; the owner is never deletable, you can't delete
    // yourself, and only the owner can delete another admin.
    const canDelete = !isOwnerRow && u.id !== me.sub && (me.owner || !u.is_admin);
    const deleteForm = canDelete
      ? `<form method="post" action="/admin/users/${u.id}/delete" style="margin:0;display:inline" onsubmit="return confirm('Delete ${jsq(u.username)}? This permanently removes their account and revokes all access. They must not own any worlds. This cannot be undone.')"><button class="btn-danger">delete</button></form>`
      : "";
    // Admins can rename any non-owner. The target keeps their worlds, shares and
    // builds; in-game access is re-granted under the new name. They must re-login
    // for it to take effect in their own game session (we can't rotate their cookie).
    const renameForm = !isOwnerRow
      ? `<form method="post" action="/admin/users/${u.id}/username" style="margin:0;display:inline-flex;gap:.3rem" onsubmit="return confirm('Rename ${jsq(u.username)}? Everything carries over — worlds, shares, builds, and their full in-game character (inventory, position, XP). ${jsq(u.username)} must sign out and back in for it to take effect in-game.')"><input name="username" placeholder="new name" minlength="3" maxlength="16" style="width:7.5rem;padding:.3rem .5rem;font-size:.85rem" required/><button class="btn-ghost" style="padding:.3rem .55rem;font-size:.85rem">rename</button></form>`
      : "";
    return `<tr>
      <td data-label="Player"><span class="dot ${online.has(u.username.toLowerCase()) ? "on" : ""}"></span><b>${esc(u.username)}</b>${u.is_admin ? ' <span class="badge badge-admin">admin</span>' : ""}</td>
      <td data-label="Email" class="hint">${u.email ? esc(u.email) : "—"}</td>
      <td data-label="Last login" class="hint nowrap">${u.last_login_at ? new Date(u.last_login_at * 1000).toISOString().slice(0, 10) : "never"}</td>
      <td data-label="" style="text-align:right"><div style="display:inline-flex;gap:.4rem;justify-content:flex-end;flex-wrap:wrap;align-items:center">${renameForm}${roleForm}${deleteForm}</div></td>
    </tr>`;
  }).join("");

  const worldCard = (w: (typeof every)[number]): string => {
      const o = userById(w.owner_user_id);
      const opts = users.filter((u) => u.id !== w.owner_user_id).map((u) => `<option value="${esc(u.username)}">${esc(u.username)}</option>`).join("");
      const shared = sharesForWorld(w.id).length;
      return `<div class="world">
        <div class="row" style="justify-content:space-between;margin:0;gap:.5rem">
          <span>${edBadge(w.server)} <b title="ID ${esc(w.mv_world_name)}">${esc(w.name)}</b> <span class="hint">owner: ${esc(o?.username || "?")} · ${shared} shared${isEnabled(w.server) ? "" : ` · old ${esc(SERVERS[w.server].label)} server`}</span></span>
          <span class="row" style="margin:0;gap:.4rem">
            ${opts && w.mv_world_name !== "world"
              ? `<form method="post" action="/worlds/${w.id}/reassign" class="row" style="margin:0" onsubmit="return confirm('Reassign ${jsq(w.name)} to the selected user? The current owner becomes a shared build member, and you can then delete them if needed.')">
                   <select name="username" required style="min-width:120px">${opts}</select>
                   <button class="btn-ghost">Reassign</button>
                 </form>`
              : ""}
          </span>
        </div>
      </div>`;
    };

  const body = `
    ${pageHead({ eyebrow: "Manage", title: `${icon("shield")} Admin`, sub: "Invite people, manage roles, and see every world. Only you and admins can invite." })}
    ${tiles([
      { k: "Players", v: users.length, f: `${users.filter((u) => u.is_admin).length} admins`, icon: "users" },
      { k: "Online now", v: users.filter((u) => online.has(u.username.toLowerCase())).length, f: multiServer() ? "across both servers" : "on the server", tone: "18", icon: "activity", href: "/worlds?view=people" },
      { k: "Pending invites", v: counts.pending, f: `${counts.accepted} accepted`, tone: "acc", icon: "inbox" },
      { k: "Worlds", v: worlds.length, f: multiServer() ? `${worlds.filter((w) => w.server === "18").length} on 1.8 · ${worlds.filter((w) => w.server === "26").length} on 26` : "including the lobby", tone: "26", icon: "globe", href: "/worlds" },
    ])}
    <div class="cols">
    <div>
    <h2>Invite a friend</h2>
    <div class="card">
      <form method="post" action="/admin/invites">
        <div class="row">
          <input name="email" type="email" placeholder="friend's email (optional)" autocomplete="off"/>
          <input name="suggested_username" placeholder="suggested username (optional)" autocomplete="off"/>
        </div>
        <div class="row" style="margin-top:.6rem">
          ${me.owner ? `<label class="inline-field">Role<select name="role" style="flex:none;min-width:130px"><option value="user">user</option><option value="admin">admin</option></select></label>` : ""}
          <label class="switch"><input type="checkbox" name="send_email" value="1"/><span class="track"></span><span>Email the invite</span></label>
          <button class="btn-primary" style="margin-left:auto">Create invite link</button>
        </div>
      </form>
      <p class="hint" style="margin:.7rem 0 0">Share the generated link; they pick a username + password and they're in. Turn on "Email the invite" (needs an email) to have us send it for you.</p>
    </div>
    </div>
    <div>
    <h2>Invites</h2>
    ${filterTabs}
    ${shownInvites.length
      ? `<table class="adm"><thead><tr><th>Invite</th><th>Role</th><th>Status</th><th></th></tr></thead><tbody>${inviteRows}</tbody></table>`
      : `<div class="empty">No ${inviteFilter === "all" ? "" : inviteFilter + " "}invites${inviteFilter === "all" ? " yet" : ""}.</div>`}
    </div>
    </div>

    <h2>Item names</h2>
    <div class="card">Rename the custom items (jet, hammer, suits, vials and the rest) in the game and on the Packs page. <a class="btn btn-ghost" href="/admin/names">Edit item names</a></div>

    <h2>Users (${users.length})</h2>
    <div class="card" style="padding:.3rem .6rem"><table class="adm"><thead><tr><th>Player</th><th>Email</th><th>Last login</th><th></th></tr></thead><tbody>${userRows}</tbody></table></div>

    <h2>All worlds (${worlds.length})</h2>
    ${worlds.map(worldCard).join("") || '<p class="hint">none</p>'}
    ${retired.length ? `<details style="margin-top:1rem"><summary class="hint" style="cursor:pointer">Retired worlds (${retired.length}): kept from the old server, not playable</summary><div style="margin-top:.6rem">${retired.map(worldCard).join("")}</div></details>` : ""}

  `;
  return shell({ title: "Admin", active: "admin", username: me.username, admin: true, body, msg, err, wide: true });
}

export function mountAdmin(app: Hono): void {
  app.get("/admin", async (c) => {
    const m = await meAdmin(c);
    if (!m) return c.redirect("/worlds?err=" + encodeURIComponent("Admins only."));
    const online = new Set((await getPresence({ stale: true })).map((p) => p.name.toLowerCase()));
    const q = c.req.query("invites");
    const filter: InviteFilter = (INVITE_FILTERS as readonly string[]).includes(q ?? "") ? (q as InviteFilter) : "pending";
    return c.html(adminPage(m, online, filter, c.req.query("msg"), c.req.query("err")));
  });
}

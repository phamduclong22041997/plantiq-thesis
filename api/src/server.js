// PlantIQ API (BFF) — gateway giữa Angular và Python Engine (FastAPI).
// Response theo envelope chuẩn RFT/WMS: { Status, Data } | { Status:false, ErrorCode, ErrorMessages }.
import express from "express";
import cors from "cors";
import {
  loadUsers, verifyCredentials, issueToken, authMiddleware, publicUser,
  allUsers, addUser, deleteUser, resetPassword,
} from "./auth.js";
import * as store from "./store.js";
import { ok, okList, fail } from "./lib/response.js";

const app = express();
// CORS: chỉ cho phép chính giao diện của hệ thống, không mở cho mọi nguồn.
// Mở toàn bộ nghĩa là một trang web bất kỳ cũng gọi được API này bằng token
// của người dùng đang đăng nhập.
const ORIGINS = (process.env.CORS_ORIGINS || "").split(",").map(s => s.trim()).filter(Boolean);
app.use(cors(ORIGINS.length ? { origin: ORIGINS } : {
  // Không cấu hình thì cho phép same-origin (giao diện do nginx phục vụ cùng
  // tên miền nên KHÔNG gửi Origin) và chặn mọi nguồn khác.
  origin: (origin, cb) => cb(null, !origin),
}));

// ── Giới hạn số lần đăng nhập sai ──
// Không có giới hạn thì ai cũng dò được mật khẩu bằng cách thử liên tục.
// Đếm theo địa chỉ IP, trong bộ nhớ: đủ cho một hệ nội bộ, không cần Redis.
const LOGIN_WINDOW_MS = 15 * 60 * 1000;
const LOGIN_MAX_FAILS = 10;
const loginFails = new Map();

function loginGuard(req, res, next) {
  const ip = req.ip || req.socket.remoteAddress || "?";
  const rec = loginFails.get(ip);
  if (rec && rec.until > Date.now()) {
    const mins = Math.ceil((rec.until - Date.now()) / 60000);
    return fail(res, `Sai mật khẩu quá nhiều lần. Thử lại sau ${mins} phút.`, 429);
  }
  req._loginIp = ip;
  next();
}

function noteLoginResult(ip, okLogin) {
  if (okLogin) { loginFails.delete(ip); return; }
  const rec = loginFails.get(ip) || { n: 0, until: 0 };
  rec.n += 1;
  if (rec.n >= LOGIN_MAX_FAILS) { rec.until = Date.now() + LOGIN_WINDOW_MS; rec.n = 0; }
  loginFails.set(ip, rec);
}

// Dọn bản ghi cũ để Map không phình mãi
setInterval(() => {
  const now = Date.now();
  for (const [ip, r] of loginFails) if (r.until && r.until < now) loginFails.delete(ip);
}, 10 * 60 * 1000).unref();
app.use(express.json({ limit: "4mb" }));

const ENGINE = process.env.ENGINE_URL || "http://localhost:8000";
const PORT = process.env.PORT || 3000;

loadUsers();

app.use((req, _res, next) => {
  console.log(`[${new Date().toISOString()}] ${req.method} ${req.path}`);
  next();
});

// Gọi engine, trả JSON đã parse (ném lỗi nếu engine chết)
async function engine(path, opts) {
  const r = await fetch(`${ENGINE}${path}`, opts);
  return { status: r.status, body: await r.json() };
}
const adminOnly = (req, res, next) =>
  req.user.role === "admin" ? next() : fail(res, "Chỉ admin được phép", 403);

// ─────────────────────────── AUTH ───────────────────────────
app.post("/auth/login", loginGuard, (req, res) => {
  const { username, password } = req.body || {};
  const u = verifyCredentials(username, password);
  noteLoginResult(req._loginIp, !!u);
  // Thông báo giống nhau cho sai tài khoản và sai mật khẩu — nói rõ cái nào
  // sai là giúp kẻ tấn công biết tài khoản nào có thật.
  if (!u) return fail(res, "Sai tài khoản hoặc mật khẩu", 401);
  ok(res, { token: issueToken(u), user: publicUser(u) });
});

app.get("/auth/me", authMiddleware, (req, res) => ok(res, publicUser(req.user)));

// ─────────────────────────── HEALTH / MODE ───────────────────────────
app.get("/health", async (_req, res) => {
  try { const e = await engine("/health"); ok(res, { api: "ok", engine: e.body }); }
  catch (e) { ok(res, { api: "ok", engine: "unreachable", error: String(e) }); }
});

app.get("/mode", async (_req, res) => {
  try { const e = await engine("/mode"); ok(res, e.body); }
  catch (e) { fail(res, "engine unreachable: " + e, 502); }
});
app.post("/mode", authMiddleware, async (req, res) => {
  try {
    const e = await engine("/mode", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(req.body) });
    ok(res, e.body);
  } catch (e) { fail(res, "engine unreachable: " + e, 502); }
});

// ─────────────────────────── ADMIN: user ───────────────────────────
// Tải TỆP GỐC của tài liệu. Cần đăng nhập; không giới hạn admin vì công
// nhân chính là người cần cầm bản hướng dẫn ra chuyền.
app.get("/documents/file", authMiddleware, async (req, res) => {
  try {
    const code = String(req.query.code || "");
    const r = await fetch(`${ENGINE}/documents/file?code=${encodeURIComponent(code)}`);
    if (!r.ok) return fail(res, `Không tải được tài liệu ${code}`, r.status);
    const cd = r.headers.get("content-disposition");
    if (cd) res.setHeader("Content-Disposition", cd);
    res.setHeader("Content-Type", r.headers.get("content-type") || "application/octet-stream");
    const buf = Buffer.from(await r.arrayBuffer());
    res.end(buf);
  } catch (e) { fail(res, "engine unreachable: " + e, 502); }
});

// Ảnh trang tài liệu gốc. Cần đăng nhập (tài liệu nội bộ) nhưng KHÔNG giới
// hạn admin: công nhân chính là người cần nhìn hình hướng dẫn thao tác.
app.get("/figures", authMiddleware, async (req, res) => {
  try {
    const p = new URLSearchParams({
      code: String(req.query.code || ""),
      figs: String(req.query.figs || ""),
      pages: String(req.query.pages || ""),
      q: String(req.query.q || ""),
    });
    const r = await fetch(`${ENGINE}/figures?${p}`);
    ok(res, await r.json());
  } catch (e) { fail(res, "engine unreachable: " + e, 502); }
});

// Đối soát index với sổ đăng ký ISO — chỉ admin, vì nó phơi bày toàn bộ
// danh mục tài liệu của nhà máy, kể cả tài liệu của phòng ban khác.
app.get("/admin/overview", authMiddleware, adminOnly, async (req, res) => {
  try {
    const lim = Number(req.query.missing_limit || 200);
    const r = await fetch(`${ENGINE}/admin/overview?missing_limit=${lim}`);
    ok(res, await r.json());
  } catch (e) { fail(res, "engine unreachable: " + e, 502); }
});

app.get("/admin/users", authMiddleware, adminOnly, (_req, res) => okList(res, { Data: allUsers() }));
app.post("/admin/users", authMiddleware, adminOnly, (req, res) => {
  try { ok(res, addUser(req.body || {})); }
  catch (e) { fail(res, String(e.message || e), 400); }
});
app.post("/admin/users/:username/password", authMiddleware, adminOnly, (req, res) => {
  const done = resetPassword(req.params.username, (req.body || {}).password || "");
  done ? ok(res, { ok: true }) : fail(res, "Không tìm thấy người dùng", 404);
});
app.delete("/admin/users/:username", authMiddleware, adminOnly, (req, res) => {
  if (req.params.username === req.user.username) return fail(res, "Không thể tự xóa tài khoản đang đăng nhập", 400);
  ok(res, { ok: deleteUser(req.params.username) });
});

// ─────────────────────────── SESSIONS (theo user) ───────────────────────────
app.get("/sessions", authMiddleware, (req, res) => okList(res, { Data: store.listSessions(req.user.uid) }));
app.post("/sessions", authMiddleware, (req, res) => ok(res, store.createSession(req.user.uid)));
app.get("/sessions/:id", authMiddleware, (req, res) => {
  const s = store.getSession(req.user.uid, req.params.id);
  s ? ok(res, s) : fail(res, "Không tìm thấy phiên", 404);
});
app.put("/sessions/:id", authMiddleware, (req, res) => {
  const s = store.saveMessages(req.user.uid, req.params.id, req.body.messages || []);
  s ? ok(res, { id: s.id, title: s.title, updatedAt: s.updatedAt }) : fail(res, "Không tìm thấy phiên", 404);
});
app.patch("/sessions/:id", authMiddleware, (req, res) => {
  const s = store.renameSession(req.user.uid, req.params.id, req.body.title || "");
  s ? ok(res, { id: s.id, title: s.title }) : fail(res, "Không tìm thấy phiên", 404);
});
app.delete("/sessions/:id", authMiddleware, (req, res) => ok(res, { ok: store.deleteSession(req.user.uid, req.params.id) }));

// ─────────────────────────── RBAC helper ───────────────────────────
// dept có thể là một chuỗi HOẶC một mảng. Một người có thể thuộc nhiều phạm
// vi: tài khoản dùng để trình bày cần xem được cả IT lẫn EHS, mà mô hình một
// phòng một tài khoản thì không diễn đạt được điều đó. Thiếu cấu hình thì vẫn
// áp bộ lọc như cũ, không mở toang.
function depts(user) {
  const d = user.dept;
  return Array.isArray(d) ? d : [d];
}

function withRbac(req) {
  const body = { ...req.body };
  if (req.user.role !== "admin") body.departments = depts(req.user);
  return body;
}

// ─────────────────────────── FEEDBACK (learning loop) ───────────────────────────
app.post("/feedback", authMiddleware, async (req, res) => {
  try {
    const e = await engine("/feedback", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(req.body) });
    ok(res, e.body);
  } catch (e) { fail(res, "engine unreachable: " + e, 502); }
});
app.get("/feedback/stats", authMiddleware, async (_req, res) => {
  try { const e = await engine("/feedback/stats"); ok(res, e.body); }
  catch (e) { fail(res, "engine unreachable: " + e, 502); }
});
app.get("/feedback/list", authMiddleware, adminOnly, async (req, res) => {
  try { const e = await engine(`/feedback/list?limit=${req.query.limit || 50}`); ok(res, e.body); }
  catch (e) { fail(res, "engine unreachable: " + e, 502); }
});
app.get("/chunks", authMiddleware, adminOnly, async (req, res) => {
  try {
    const p = new URLSearchParams({ limit: req.query.limit || 30, offset: req.query.offset || 0, q: req.query.q || "" });
    const e = await engine(`/chunks?${p}`); ok(res, e.body);
  } catch (e) { fail(res, "engine unreachable: " + e, 502); }
});
app.get("/feedback/export", authMiddleware, adminOnly, async (_req, res) => {
  try { const e = await engine("/feedback/export"); ok(res, e.body); }
  catch (e) { fail(res, "engine unreachable: " + e, 502); }
});

// ─────────────────────────── ASK ───────────────────────────
app.post("/ask", authMiddleware, async (req, res) => {
  try {
    const e = await engine("/ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(withRbac(req)) });
    ok(res, e.body);
  } catch (e) { fail(res, "engine unreachable: " + e, 502); }
});

// ─────────────────────────── DOCUMENTS ───────────────────────────
app.get("/documents", authMiddleware, async (req, res) => {
  try {
    const e = await engine("/documents");
    let docs = e.body.documents || [];
    if (req.user.role !== "admin")
      docs = docs.filter((d) => !d.department || d.department === "ALL" || depts(req.user).includes(d.department));
    okList(res, { Data: docs });
  } catch (e) { fail(res, "engine unreachable: " + e, 502); }
});
app.post("/documents", authMiddleware, async (req, res) => {
  try {
    const e = await engine("/documents", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(req.body) });
    ok(res, e.body);
  } catch (e) { fail(res, "engine unreachable: " + e, 502); }
});
app.delete("/documents", authMiddleware, adminOnly, async (req, res) => {
  try {
    const e = await engine("/documents", { method: "DELETE", headers: { "Content-Type": "application/json" }, body: JSON.stringify(req.body) });
    ok(res, e.body);
  } catch (e) { fail(res, "engine unreachable: " + e, 502); }
});

// ─────────────────────────── STREAM (token thô, không bọc envelope) ───────────────────────────
app.post("/ask/stream", authMiddleware, async (req, res) => {
  try {
    const upstream = await fetch(`${ENGINE}/ask/stream`, {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(withRbac(req)),
    });
    res.setHeader("Content-Type", "text/plain; charset=utf-8");
    const reader = upstream.body.getReader();
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      res.write(Buffer.from(value));   // chuyển thẳng BYTE (không decode/encode lại → giữ nguyên UTF-8)
    }
    res.end();
  } catch (e) { res.status(502).end("engine unreachable: " + e); }
});

app.listen(PORT, () => console.log(`PlantIQ API (BFF) :${PORT} -> engine ${ENGINE}`));

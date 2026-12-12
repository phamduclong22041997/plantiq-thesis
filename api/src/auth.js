// Xác thực người dùng: seed tài khoản, băm mật khẩu (scrypt + salt),
// ký/verify token (HMAC-SHA256) — dùng crypto built-in, không cần thư viện ngoài.
import crypto from "crypto";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DATA_DIR = path.join(__dirname, "..", "data");
const USERS_FILE = path.join(DATA_DIR, "users.json");

// Khoá ký token. KHÔNG được có giá trị mặc định trên môi trường chạy thật:
// khoá mặc định nằm trong mã nguồn, ai đọc được repo đều tự ký được token cho
// bất kỳ tài khoản nào — kể cả admin — và toàn bộ phân quyền theo phòng ban
// trở nên vô nghĩa. Thà không khởi động được còn hơn chạy mà ai cũng vào được.
const DEV_SECRET = "plantiq-dev-secret-change-me";
const SECRET = process.env.JWT_SECRET || DEV_SECRET;

if (process.env.NODE_ENV === "production" && (!process.env.JWT_SECRET || SECRET === DEV_SECRET)) {
  console.error(
    "\nDỪNG: chưa đặt JWT_SECRET.\n" +
    "  Môi trường production không được dùng khoá ký mặc định — nó nằm trong\n" +
    "  mã nguồn, nên bất kỳ ai cũng tự ký được token admin.\n" +
    "  Sinh khoá mới:  openssl rand -base64 48\n" +
    "  Rồi đặt JWT_SECRET cho dịch vụ api.\n");
  process.exit(1);
}
if (SECRET === DEV_SECRET) {
  console.warn("[CẢNH BÁO] Đang dùng JWT_SECRET mặc định — chỉ chấp nhận khi phát triển.");
}

const TOKEN_TTL = 12 * 60 * 60 * 1000; // 12 giờ

function ensureDir() {
  if (!fs.existsSync(DATA_DIR)) fs.mkdirSync(DATA_DIR, { recursive: true });
}

// ── Băm mật khẩu ──
// SHA-256 một vòng (bản cũ) KHÔNG đủ: nó được thiết kế để chạy nhanh, nên nếu
// users.json lọt ra ngoài, kẻ tấn công thử được hàng tỉ mật khẩu mỗi giây.
// scrypt cố tình tốn CPU và bộ nhớ, làm việc dò mật khẩu đắt lên hàng triệu lần.
// Dùng scrypt có sẵn trong Node, không cần thêm thư viện.
const SCRYPT = { N: 16384, r: 8, p: 1, keylen: 32 };

function hashScrypt(password, salt) {
  const buf = crypto.scryptSync(String(password), salt, SCRYPT.keylen, {
    N: SCRYPT.N, r: SCRYPT.r, p: SCRYPT.p,
  });
  return `scrypt$${SCRYPT.N}$${SCRYPT.r}$${SCRYPT.p}$${buf.toString("hex")}`;
}

/** Băm kiểu CŨ — chỉ còn dùng để kiểm tra mật khẩu của tài khoản chưa nâng cấp. */
function hashLegacy(password, salt) {
  return crypto.createHash("sha256").update(salt + password).digest("hex");
}

function hash(password, salt) {
  return hashScrypt(password, salt);
}

/** So sánh theo thời gian hằng số: so bằng === sẽ dừng sớm ở byte đầu khác
 *  nhau, để lộ thông tin qua thời gian phản hồi. */
function safeEqual(a, b) {
  const ba = Buffer.from(String(a));
  const bb = Buffer.from(String(b));
  if (ba.length !== bb.length) return false;
  return crypto.timingSafeEqual(ba, bb);
}

function makeUser(username, password, name, dept, role = "user") {
  const salt = crypto.randomBytes(16).toString("hex");
  return { id: crypto.randomUUID(), username, name, dept, role, salt, pass: hash(password, salt) };
}

// Seed tài khoản quản trị lần đầu chạy.
// Mật khẩu KHÔNG có giá trị mặc định: phải đặt qua biến môi trường
// ADMIN_PASSWORD trước khi chạy lần đầu, nếu không server sẽ dừng.
function seed() {
  const pw = process.env.ADMIN_PASSWORD;
  if (!pw || pw.length < 10) {
    throw new Error(
      "Chưa đặt ADMIN_PASSWORD (tối thiểu 10 ký tự). " +
      "Ví dụ: ADMIN_PASSWORD='...' npm start"
    );
  }
  return [makeUser("admin", pw, "Quản trị hệ thống", "IT", "admin")];
}

let users = [];
export function loadUsers() {
  ensureDir();
  if (fs.existsSync(USERS_FILE)) {
    users = JSON.parse(fs.readFileSync(USERS_FILE, "utf-8"));
  } else {
    users = seed();
    fs.writeFileSync(USERS_FILE, JSON.stringify(users, null, 2));
    console.log("[auth] Đã tạo users.json với tài khoản admin. Hãy đổi mật khẩu sau khi đăng nhập lần đầu.");
  }
  return users;
}

export function verifyCredentials(username, password) {
  const u = users.find((x) => x.username === (username || "").toLowerCase().trim());
  if (!u) return null;
  const stored = String(u.pass || "");
  if (stored.startsWith("scrypt$")) {
    if (!safeEqual(hashScrypt(password, u.salt), stored)) return null;
  } else {
    // Tài khoản tạo từ bản cũ: kiểm tra bằng cách cũ, đúng thì NÂNG CẤP ngay.
    // Không bắt người dùng đổi mật khẩu — họ không gây ra lỗi này.
    if (!safeEqual(hashLegacy(password, u.salt), stored)) return null;
    u.salt = crypto.randomBytes(16).toString("hex");
    u.pass = hashScrypt(password, u.salt);
    try {
      fs.writeFileSync(USERS_FILE, JSON.stringify(users, null, 2));
      console.log(`[auth] đã nâng cấp băm mật khẩu sang scrypt: ${u.username}`);
    } catch (e) {
      console.error("[auth] không ghi được users.json:", e.message);
    }
  }
  return u;
}

// --- Token: base64url(payload).hmac ---
function b64url(obj) {
  return Buffer.from(JSON.stringify(obj)).toString("base64url");
}
function sign(payloadB64) {
  return crypto.createHmac("sha256", SECRET).update(payloadB64).digest("base64url");
}

export function issueToken(user) {
  const payload = {
    uid: user.id, username: user.username, name: user.name,
    dept: user.dept, role: user.role, exp: Date.now() + TOKEN_TTL,
  };
  const p = b64url(payload);
  return `${p}.${sign(p)}`;
}

export function verifyToken(token) {
  if (!token || !token.includes(".")) return null;
  const [p, sig] = token.split(".");
  if (!safeEqual(sign(p), sig)) return null;
  try {
    const payload = JSON.parse(Buffer.from(p, "base64url").toString("utf-8"));
    if (payload.exp && Date.now() > payload.exp) return null;
    return payload;
  } catch {
    return null;
  }
}

// Middleware bảo vệ route — gắn req.user
export function authMiddleware(req, res, next) {
  const h = req.headers.authorization || "";
  const token = h.startsWith("Bearer ") ? h.slice(7) : "";
  const user = verifyToken(token);
  if (!user) return res.status(401).json({ error: "unauthorized" });
  req.user = user;
  next();
}

export function publicUser(user) {
  return { username: user.username, name: user.name, dept: user.dept, role: user.role };
}

// ─────────────────────────── Quản lý user (admin) ───────────────────────────
function persist() {
  fs.writeFileSync(USERS_FILE, JSON.stringify(users, null, 2));
}

export function allUsers() {
  return users.map(publicUser);
}

export function addUser({ username, password, name, dept, role }) {
  username = (username || "").toLowerCase().trim();
  if (!username || !password) throw new Error("Thiếu tài khoản/mật khẩu");
  if (users.some((u) => u.username === username)) throw new Error("Tài khoản đã tồn tại");
  const u = makeUser(username, password, name || username, dept || "", role === "admin" ? "admin" : "user");
  users.push(u);
  persist();
  return publicUser(u);
}

export function deleteUser(username) {
  const before = users.length;
  users = users.filter((u) => u.username !== username);
  persist();
  return users.length < before;
}

export function resetPassword(username, newPassword) {
  const u = users.find((x) => x.username === username);
  if (!u) return false;
  u.salt = crypto.randomBytes(16).toString("hex");
  u.pass = hash(newPassword, u.salt);
  persist();
  return true;
}

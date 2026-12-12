// Lưu phiên hội thoại (session) theo từng user, persist ra JSON file.
// Cấu trúc: { [userId]: [ {id, title, createdAt, updatedAt, messages:[{role,text,sources?}]} ] }
import crypto from "crypto";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const DATA_DIR = path.join(__dirname, "..", "data");
const FILE = path.join(DATA_DIR, "sessions.json");

let db = {};
function load() {
  if (!fs.existsSync(DATA_DIR)) fs.mkdirSync(DATA_DIR, { recursive: true });
  db = fs.existsSync(FILE) ? JSON.parse(fs.readFileSync(FILE, "utf-8")) : {};
}
function save() {
  fs.writeFileSync(FILE, JSON.stringify(db, null, 2));
}
load();

const now = () => new Date().toISOString();

// Danh sách session của user (không kèm messages — cho sidebar)
export function listSessions(uid) {
  return (db[uid] || [])
    .map((s) => ({ id: s.id, title: s.title, createdAt: s.createdAt, updatedAt: s.updatedAt, count: s.messages.length }))
    .sort((a, b) => (b.updatedAt || "").localeCompare(a.updatedAt || ""));
}

export function createSession(uid, title = "Cuộc trò chuyện mới") {
  const s = { id: crypto.randomUUID(), title, createdAt: now(), updatedAt: now(), messages: [] };
  (db[uid] ||= []).unshift(s);
  save();
  return s;
}

export function getSession(uid, sid) {
  return (db[uid] || []).find((s) => s.id === sid) || null;
}

// Ghi đè toàn bộ messages của 1 session (client gửi lên sau mỗi lượt)
export function saveMessages(uid, sid, messages) {
  const s = getSession(uid, sid);
  if (!s) return null;
  s.messages = messages;
  s.updatedAt = now();
  // Tự đặt tiêu đề theo câu hỏi đầu tiên của người dùng
  if ((s.title === "Cuộc trò chuyện mới" || !s.title) && messages.length) {
    const firstUser = messages.find((m) => m.role === "user");
    if (firstUser) s.title = firstUser.text.slice(0, 48) + (firstUser.text.length > 48 ? "…" : "");
  }
  save();
  return s;
}

export function deleteSession(uid, sid) {
  if (!db[uid]) return false;
  const before = db[uid].length;
  db[uid] = db[uid].filter((s) => s.id !== sid);
  save();
  return db[uid].length < before;
}

export function renameSession(uid, sid, title) {
  const s = getSession(uid, sid);
  if (!s) return null;
  s.title = title;
  s.updatedAt = now();
  save();
  return s;
}

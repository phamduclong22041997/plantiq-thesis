// Quay clip demo từ hệ thống ĐANG CHẠY THẬT trên máy chủ nhà máy.
//
// Vì sao quay ở đây chứ không quay màn hình máy cá nhân: hệ thống nằm
// trong mạng nội bộ nhà máy. Quay từ ngoài phải qua VPN, mà VPN đã rớt
// giữa chừng hai lần trong tuần. Chạy ngay trên máy chủ thì không còn
// đường mạng nào để hỏng.
//
// Clip này là PHƯƠNG ÁN DỰ PHÒNG cho buổi bảo vệ: demo trực tiếp mà
// mạng hỏng thì thứ mạnh nhất của đề tài biến thành điểm yếu.
const puppeteer = require('puppeteer-core');

const BASE = process.env.BASE || 'http://127.0.0.1';
const OUT = process.env.OUT || '/out';
// Ẩn nhãn hiệu công ty trước khi chụp. Luận văn gọi nhà máy là "một
// doanh nghiệp sản xuất nước giải khát"; ảnh chụp để lộ logo thì hai
// tài liệu nói ngược nhau, và sai cam kết đã đưa ra với công ty.
async function anDanh(page) {
  await page.addStyleTag({ content: `
    .logo-plate img { display: none !important; }
    .logo-plate::after {
      content: "PlantIQ"; display: block; text-align: center;
      font: 700 19px/1.4 system-ui, sans-serif; color: #0F172A;
    }
  ` }).catch(() => {});
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// Mỗi cảnh một năng lực khác nhau, xếp từ ấn tượng nhanh tới chiều sâu
const SCENES = [
  { q: 'FR-HR12 là gì', note: 'Tra cứu mã — tức thì' },
  { q: 'có bao nhiêu quy trình liên quan đến IT', note: 'Đếm xác định' },
  { q: 'Bao gồm file nào', note: 'Hiểu câu hỏi nối tiếp' },
  { q: 'bảo trì máy MX-ME-99 bao lâu', note: 'Từ chối mã không có thật' },
  { q: 'Khi phát hiện sản phẩm lỗi thì báo cho ai', note: 'Trả lời kèm nguồn và ảnh trang gốc' },
];

async function login(page, user, pass) {
  await page.goto(`${BASE}/login`, { waitUntil: 'networkidle2' });
  await page.evaluate(async (u, p) => {
    const r = await fetch('/auth/login', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: u, password: p }),
    });
    const d = await r.json();
    localStorage.setItem('plantiq_token', d.Data.token);
    localStorage.setItem('plantiq_user', JSON.stringify(d.Data.user || {}));
  }, user, pass);
}

async function ask(page, q) {
  await page.waitForSelector('.composer input', { timeout: 30000 });
  // Gõ từng ký tự: người xem cần thấy câu hỏi hình thành, chứ không phải
  // cả câu hiện ra một lúc như dán vào.
  // Đếm mốc TRƯỚC khi bấm gửi. Lấy sau khi bấm thì câu trả lời tức thì
  // (từ chối mã không có thật mất 0,0 giây) đã kịp tăng mốc, và vòng chờ
  // ngồi đợi một thứ đã xảy ra rồi cho tới khi hết giờ.
  const before = await page.$$eval('.acts', (e) => e.length).catch(() => 0);
  await page.type('.composer input', q, { delay: 55 });
  await sleep(500);
  await page.click('.composer button[type=submit]');
  const t0 = Date.now();
  await page.waitForFunction(
    (n) => document.querySelectorAll('.acts').length > n
           && document.querySelectorAll('.caret').length === 0,
    { timeout: 240000, polling: 500 }, before);
  return ((Date.now() - t0) / 1000).toFixed(1);
}

(async () => {
  const browser = await puppeteer.launch({
    // Puppeteer mặc định cắt kết nối CDP sau 180 giây. Câu hỏi nội
    // dung lúc mô hình còn nguội mất tới 85 giây, và chờ lâu hơn
    // ngưỡng này thì hỏng ở TẦNG GIAO THỨC chứ không phải ở bộ đếm
    // giờ của mình — lỗi báo ra là ProtocolError, không liên quan gì
    // tới câu hỏi, nên rất dễ đi tìm sai chỗ.
    protocolTimeout: 300000,
    executablePath: process.env.PUPPETEER_EXECUTABLE_PATH || '/usr/bin/chromium-browser',
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--hide-scrollbars',
           '--window-size=1440,900'],
  });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });
  await login(page, process.env.SHOT_USER || 'long', process.env.SHOT_PASS || '<SET_ON_INSTALL>');
  await page.goto(`${BASE}/chat`, { waitUntil: 'networkidle2' });
  await anDanh(page);
  await sleep(2500);

  const rec = await page.screencast({ path: `${OUT}/demo.webm` });
  await sleep(1500);
  const timing = [];
  for (const sc of SCENES) {
    const secs = await ask(page, sc.q);
    timing.push(`${secs}s  ${sc.note} — "${sc.q}"`);
    console.log(`  ${secs}s  ${sc.q}`);
    await sleep(2200);   // để người xem kịp đọc câu trả lời
  }
  await sleep(1500);
  await rec.stop();
  await browser.close();

  // Ghi lại thời gian thật của từng câu. Clip có tua nhanh thì vẫn phải
  // nói được con số thật khi hội đồng hỏi "chạy mất bao lâu".
  require('fs').writeFileSync(`${OUT}/thoi_gian.txt`,
    'Thời gian trả lời đo trên hệ thống thật:\n' + timing.join('\n') + '\n');
  console.log('xong');
})();

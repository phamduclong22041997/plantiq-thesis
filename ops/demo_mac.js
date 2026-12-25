// Quay clip demo trên máy Mac (dev), dùng Chrome của hệ thống.
//
// Khác ops/demo.js (chạy trong Docker trên máy chủ nhà máy): ở chế độ
// dev, Angular ở :4200 gọi thẳng http://localhost:3000, không qua proxy
// cùng origin — nên đăng nhập phải gọi URL tuyệt đối tới :3000, chứ
// fetch('/auth/login') sẽ rơi vào chính :4200 và trả về trang index.
const puppeteer = require('puppeteer-core');

const WEB = process.env.WEB || 'http://127.0.0.1:4300';
const API = process.env.API || WEB;   // same-origin qua proxy dev của Angular
const OUT = process.env.OUT || '.';
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// Năm câu ĐÃ CHẠY THẬT và kiểm chứng (NOP_BAO_VE/ON_TAP/6_KICH_BAN_DEMO_CHI_TIET.md).
// Không dùng số liệu lấy từ luận văn: luận văn đo trên index BGE-M3 724
// chunk, máy này chạy index MiniLM 4.736 chunk, kết quả khác nhau.
const SCENES = [
  { q: 'Làm việc trên cao cần chuẩn bị gì?',      note: 'Hỏi bằng lời thường — trả lời kèm trích dẫn' },
  { q: 'Quy trình SP-EH-08 nói về cái gì?',        note: 'Tra theo mã tài liệu' },
  { q: 'Công ty có bao nhiêu tài liệu kiểm soát?', note: 'Đếm xác định, không gọi LLM' },
  { q: 'Quy trình SP-QA-99 quy định những gì?',    note: 'CAO TRÀO — từ chối mã không có thật' },
  { q: 'Máy MX-ME-99 bảo trì bao lâu một lần?',    note: 'Từ chối thiết bị không có thật' },
];

// Ẩn nhãn hiệu trước khi quay. Luận văn gọi nhà máy là "một doanh nghiệp
// sản xuất nước giải khát"; clip để lộ logo thì hai tài liệu nói ngược
// nhau, và sai cam kết đã ký với công ty.
async function anDanh(page) {
  // Giao diện vốn chỉ hiện chữ "PlantIQ" (app.component.ts dùng
  // <span class="wordmark">), KHÔNG có logo công ty. Chèn thêm ::after
  // như bản ops/demo.js làm sẽ ra "PlantIQ PlantIQ". Chỉ ẩn thẻ <img>
  // cho chắc, phòng khi bản dựng khác có nhúng ảnh nhãn hiệu.
  await page.addStyleTag({ content: `.logo-plate img { display: none !important; }` })
    .catch(() => {});
}

async function ask(page, q) {
  await page.waitForSelector('.composer input', { timeout: 30000 });
  // Đếm mốc TRƯỚC khi bấm gửi: câu từ chối trả lời trong 0,0 giây, lấy
  // mốc sau khi bấm thì vòng chờ ngồi đợi một việc đã xong rồi.
  const before = await page.$$eval('.acts', (e) => e.length).catch(() => 0);
  await page.type('.composer input', q, { delay: 55 });   // gõ từng ký tự cho người xem thấy
  await sleep(600);
  await page.click('.composer button[type=submit]');
  const t0 = Date.now();
  await page.waitForFunction(
    (n) => document.querySelectorAll('.acts').length > n
           && document.querySelectorAll('.caret').length === 0,
    { timeout: 420000, polling: 500 }, before);
  const secs = ((Date.now() - t0) / 1000).toFixed(1);
  // Khung nhìn KHÔNG tự cuộn khi điều khiển bằng Puppeteer: clip đứng im
  // ở câu đầu và ba câu sau — kể cả cảnh từ chối mã bịa, phần đáng giá
  // nhất — không bao giờ lên hình.
  await page.evaluate(() => {
    const r = document.querySelectorAll('.row');
    if (r.length) r[r.length - 1].scrollIntoView({ behavior: 'smooth', block: 'end' });
  });
  await sleep(1400);
  return secs;
}

(async () => {
  const browser = await puppeteer.launch({
    // Puppeteer cắt kết nối CDP sau 180 giây. Câu hỏi nội dung lúc mô
    // hình còn nguội mất tới 85 giây, vượt ngưỡng thì hỏng ở tầng giao
    // thức (ProtocolError), rất dễ đi tìm sai chỗ.
    protocolTimeout: 420000,
    executablePath: process.env.PUPPETEER_EXECUTABLE_PATH
      || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    args: ['--no-sandbox', '--hide-scrollbars', '--window-size=1440,900'],
  });
  const page = await browser.newPage();
  await page.setViewport({ width: 1440, height: 900 });

  await page.goto(`${WEB}/login`, { waitUntil: 'networkidle2' });
  const ok = await page.evaluate(async (api, u, p) => {
    const r = await fetch(`${api}/auth/login`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ username: u, password: p }),
    });
    const d = await r.json();
    if (!d || !d.Data || !d.Data.token) return false;
    localStorage.setItem('plantiq_token', d.Data.token);
    localStorage.setItem('plantiq_user', JSON.stringify(d.Data.user || {}));
    return true;
  }, API, process.env.SHOT_USER || 'admin', process.env.SHOT_PASS || 'admin123');
  if (!ok) { console.error('ĐĂNG NHẬP HỎNG'); await browser.close(); process.exit(1); }

  // CHỐT AN TOÀN: máy này còn chạy hai app khác (ERP :4200, Portal :4000)
  // có TÊN CÔNG TY ngay trên tiêu đề trang. Quay nhầm vào đó là nộp cho
  // hội đồng một clip lộ danh tính nhà máy. Thà hỏng còn hơn quay nhầm.
  const tieuDe = await page.title();
  if (!/PlantIQ/i.test(tieuDe)) {
    console.error(`DỪNG: trang đang mở là "${tieuDe}", không phải PlantIQ.`);
    await browser.close(); process.exit(1);
  }

  await page.goto(`${WEB}/chat`, { waitUntil: 'networkidle2' });
  await anDanh(page);
  await sleep(3000);

  const rec = await page.screencast({ path: `${OUT}/demo.mp4` });
  await sleep(1800);
  const timing = [];
  for (const sc of SCENES) {
    const secs = await ask(page, sc.q);
    timing.push(`${secs} s   ${sc.note}\n          "${sc.q}"`);
    console.log(`  ${secs}s  ${sc.q}`);
    await sleep(2600);   // để người xem kịp đọc
  }
  await sleep(2000);
  await rec.stop();
  await browser.close();

  // Clip có thể tua nhanh, nhưng khi hội đồng hỏi "chạy mất bao lâu"
  // thì phải có con số thật để trả lời.
  require('fs').writeFileSync(`${OUT}/thoi_gian.txt`,
    'Thời gian trả lời đo thật khi quay clip (máy Mac, index MiniLM 4.736 chunk):\n\n'
    + timing.join('\n') + '\n');
  console.log('xong');
})();

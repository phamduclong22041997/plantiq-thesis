// Chụp màn hình giao diện từ hệ thống VỪA ĐƯỢC TRIỂN KHAI.
//
// Chạy trên runner tự cài đặt trong nhà máy, ngay sau bước kiểm tra sức
// khoẻ — nên nó gọi được 127.0.0.1 mà không cần mở cổng nào ra ngoài.
//
// Vì sao tự động: ảnh demo trong luận văn và tài liệu chỉ đúng tại thời
// điểm chụp tay. Mỗi lần giao diện đổi là chúng âm thầm sai đi, và không
// ai biết cho tới lúc có người mở ra xem. Chụp lại ở mỗi lần triển khai
// thì ảnh luôn khớp với thứ đang chạy thật.
// puppeteer-core: dùng Chromium của hệ điều hành thay vì tự tải về một
// bản riêng — ảnh nhẹ hơn và không tải nhị phân lạ lúc dựng.
const puppeteer = require('puppeteer-core');

const BASE = process.env.BASE || 'http://127.0.0.1';
const OUT = process.env.OUT || '/out';
const USER = process.env.SHOT_USER || 'long';
const PASS = process.env.SHOT_PASS || '<SET_ON_INSTALL>';

// Câu hỏi chọn theo loại, để ảnh thể hiện đủ các đường đi của hệ thống
// Chỉ dùng tài liệu của hai phòng CNTT và An toàn - Môi trường: đơn xác
// nhận công ty đã ký giới hạn nội dung tài liệu đưa vào đề án ở hai phòng
// này. Câu hỏi bên dưới đều đã đo và trả đúng tài liệu ở hạng 1.
const SCENES = [
  { f: '01_tra_cuu_ma.png', ask: 'SP-EH-05 là gì' },
  { f: '02_dem_theo_phong.png', ask: 'phòng An toàn Môi trường có bao nhiêu quy trình' },
  { f: '03_noi_tiep.png', ask: 'có bao nhiêu quy trình liên quan đến IT',
    then: 'Bao gồm file nào' },
  { f: '04_tu_choi.png', ask: 'bảo trì máy MX-ME-99 bao lâu' },
  { f: '05_noi_dung_co_nguon.png', ask: 'Quy trình an toàn khi làm việc trên cao là gì' },
  // Mở đúng trang tài liệu gốc — thay cho ảnh cũ chụp tài liệu phòng Sản xuất.
  // Ảnh trang tài liệu: chờ hàng ảnh trang hiện ra rồi mới bấm. Lần trước
  // bấm ngay nên chưa có nút — ảnh trang được nạp SAU khi câu trả lời xong.
  { f: '07_trang_tai_lieu.png', ask: 'Quy trình cách ly nguồn năng lượng quy định những bước nào',
    waitFor: 'button.fig', click: 'button.fig' },
  { f: '06_quan_ly.png', path: '/dashboard', user: 'admin', pass: '<SET_ON_INSTALL>' },
  // Trang đăng nhập: KHÔNG đăng nhập trước, nếu không sẽ bị chuyển hướng.
  { f: '08_dang_nhap.png', path: '/login', noLogin: true },
];

// Ẩn nhãn hiệu công ty trước khi chụp. Luận văn gọi nhà máy là "một
// doanh nghiệp sản xuất nước giải khát"; ảnh chụp để lộ logo thì hai
// tài liệu nói ngược nhau, và sai cam kết đã đưa ra với công ty.
async function anDanh(page) {
  // Giao diện đã tự hiện nhãn "PlantIQ" thay cho logo (app.component.ts),
  // nên ở đây KHÔNG chèn chữ nữa — chèn thêm là in trùng hai lần. Giữ lại
  // phần ẩn ảnh làm lưới an toàn, phòng khi có bản dựng cũ còn logo.
  await page.addStyleTag({ content: `
    .logo-plate img, img[src*="[Company]"], img[alt*="[Company]"] {
      display: none !important;
    }
  ` }).catch(() => {});
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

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
  await page.type('.composer input', q);
  // Angular cần một vòng dò thay đổi thì nút gửi mới hết bị khoá
  await sleep(400);
  await page.click('.composer button[type=submit]');
  // Hàng nút phụ CHỈ xuất hiện khi đã trả lời xong — mốc đáng tin hơn là
  // canh con trỏ gõ, vì trước lúc chảy chữ thì con trỏ cũng chưa có.
  const before = await page.$$eval('.acts', (e) => e.length).catch(() => 0);
  await page.waitForFunction(
    (n) => document.querySelectorAll('.acts').length > n
           && document.querySelectorAll('.caret').length === 0,
    { timeout: 180000, polling: 1000 }, before);
  await sleep(1200);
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
    args: ['--no-sandbox', '--disable-dev-shm-usage', '--hide-scrollbars'],
  });
  let failed = 0;
  for (const sc of SCENES) {
    const page = await browser.newPage();
    await page.setViewport({ width: 1440, height: 980 });
    try {
      if (!sc.noLogin) await login(page, sc.user || USER, sc.pass || PASS);
      await page.goto(BASE + (sc.path || '/chat'), { waitUntil: 'networkidle2' });
      await anDanh(page);
      await sleep(sc.path ? 6000 : 2500);
      if (sc.ask) await ask(page, sc.ask);
      if (sc.then) await ask(page, sc.then);
      // Mở trang tài liệu gốc nếu cảnh yêu cầu. Không tìm thấy nút thì chụp
      // màn hình trả lời như bình thường, chứ không làm hỏng cả lượt chụp.
      if (sc.waitFor) {
        await page.waitForSelector(sc.waitFor, { timeout: 45000 })
                  .catch(() => console.log(`  (chờ ${sc.waitFor} quá hạn)`));
        await sleep(1500);
      }
      if (sc.click) {
        const btn = await page.$(sc.click);
        if (btn) { await btn.click(); await sleep(2500); }
        else console.log(`  (không thấy nút mở trang cho ${sc.f})`);
      }
      await page.screenshot({ path: `${OUT}/${sc.f}` });
      console.log(`đã chụp ${sc.f}`);
    } catch (e) {
      failed++;
      console.log(`HỎNG ${sc.f}: ${e.message.split('\n')[0]}`);
    }
    await page.close();
  }
  await browser.close();
  // Không làm hỏng cả lần triển khai chỉ vì chụp ảnh thất bại: dịch vụ đã
  // qua kiểm tra sức khoẻ rồi. Báo ra log để biết, nhưng vẫn thoát 0.
  console.log(failed ? `${failed}/${SCENES.length} cảnh hỏng` : 'chụp đủ');
})();

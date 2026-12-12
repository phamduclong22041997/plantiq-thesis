import { Component, HostListener, OnInit, effect } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { PlantIQService, Source, PageImage } from '../services/plantiq.service';
import { SessionService } from '../services/session.service';
import { MdLitePipe } from '../pipes/md-lite.pipe';

interface Msg { role: 'user' | 'bot'; text: string; sources?: Source[]; streaming?: boolean; q?: string; rated?: 'up' | 'down'; figs?: PageImage[]; figNote?: string; }

@Component({
  selector: 'page-chat',
  standalone: true,
  imports: [CommonModule, FormsModule, MdLitePipe],
  template: `
    <div class="page">
      <!-- Một hàng duy nhất. Bản cũ dùng 3 dòng tiêu đề + 1 hàng lọc riêng,
           tốn ~165px (20% màn hình) cho phần không mang nội dung nào. -->
      <header class="topbar">
        <h2>Trợ lý hỏi–đáp</h2>

        <div class="filters">
          <button *ngFor="let f of typeFilters" [class.on]="active.has(f.v)"
                  (click)="toggleType(f.v)" [title]="'Chỉ tìm trong ' + f.label">{{ f.label }}</button>
          <button class="clear" *ngIf="active.size" (click)="active.clear()" title="Bỏ lọc">✕</button>
        </div>

        <span class="spacer"></span>

        <button class="mode" [class.on]="strict" (click)="toggleMode()" role="switch" [attr.aria-checked]="strict"
                [title]="strict ? 'Chỉ trả lời từ tài liệu nội bộ' : 'Được dùng cả kiến thức chung'">
          <span class="track"><span class="knob"></span></span>
          <span class="mlabel">{{ strict ? 'Chỉ tài liệu' : 'Mở rộng' }}</span>
        </button>
      </header>

      <div class="chat">
        <!-- Empty state hero -->
        <div class="hero" *ngIf="messages.length===0">
          <div class="hero-badge">
            <svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M12 8V4M8 4h8"/><rect x="4" y="8" width="16" height="12" rx="2"/><path d="M2 14h2M20 14h2M9 13v2M15 13v2"/></svg>
          </div>
          <h3>Xin chào 👋 Tôi là PlantIQ</h3>
          <p>Hỏi tôi về quy trình, SOP, tiêu chuẩn ISO, máy móc hay hồ sơ bảo trì. Tôi chỉ trả lời dựa trên tài liệu nội bộ và luôn dẫn nguồn.</p>
          <div class="suggest">
            <button *ngFor="let s of suggestions" (click)="send(s)">
              <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7c.6.5 1 1.3 1 2.1h6c0-.8.4-1.6 1-2.1A7 7 0 0 0 12 2z"/></svg>
              <span>{{ s }}</span>
            </button>
          </div>
        </div>

        <div *ngFor="let m of messages" class="row" [class.me]="m.role==='user'">

          <div class="bubble" [class.mine]="m.role==='user'">
            <div class="txt" [innerHTML]="m.text | mdLite"></div><span class="caret" *ngIf="m.streaming"></span>
            <div class="src" *ngIf="m.role === 'bot' && m.sources?.length">
              <span class="src-h">
                <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/></svg>
                Nguồn tham chiếu
              </span>
              <!-- Nguồn không có mã tài liệu thì không tải được: dựng nó
                   thành nút tải chỉ dẫn người dùng tới một lỗi 404. Vẫn
                   hiện để họ biết câu trả lời dựa trên cái gì. -->
              <a class="srcard" *ngFor="let s of uniqueSources(m)"
                 [class.nodl]="!s.doc_code"
                 [attr.href]="s.doc_code ? docUrl(s.doc_code) : null"
                 target="_blank" rel="noopener"
                 [attr.title]="s.doc_code ? 'Tải ' + s.doc_code + ' — ' + srcName(s) : srcName(s)">
                <span class="sc-ico" aria-hidden="true">
                  <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/></svg>
                </span>
                <span class="sc-txt">
                  <span class="sc-code">{{ s.doc_code || file(s.source_path || '') }}</span>
                  <span class="sc-name" *ngIf="srcName(s)">{{ srcName(s) }}</span>
                </span>
                <span class="sc-dl" aria-hidden="true" *ngIf="s.doc_code">
                  <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>
                </span>
              </a>
            </div>
            <div class="acts" *ngIf="m.role === 'bot' && !m.streaming && m.text && !m.text.startsWith('⚠️')">
              <button type="button" (click)="copyAnswer(m)">{{ copied===m ? '✓ Đã chép' : 'Chép' }}</button>
              <button type="button" (click)="printAnswer(m)">In / Lưu PDF</button>
            </div>

            <!-- Ảnh TRANG GỐC khi câu trả lời nhắc tới hình. Không phải hình do
                 AI vẽ: đây là trang đã được phê duyệt trong tài liệu kiểm soát. -->
            <div class="figs" *ngIf="m.role === 'bot' && m.figs?.length">
              <span class="src-h">
                <svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="8.5" cy="8.5" r="1.5"/><path d="m21 15-5-5L5 21"/></svg>
                Hình trong tài liệu gốc
              </span>
              <button class="fig" *ngFor="let f of m.figs; let i = index"
                      type="button" (click)="openViewer(m, i)"
                      [attr.aria-label]="'Phóng to trang ' + f.page">
                <img [src]="f.url" [alt]="'Trang ' + f.page" loading="lazy" />
                <span class="cap">Trang {{ f.page }}<ng-container *ngIf="f.figures.length"> · Hình {{ f.figures.join(', ') }}</ng-container></span>
              </button>
            </div>
            <p class="fignote" *ngIf="m.figNote">{{ m.figNote }}</p>

            <div class="rate" *ngIf="!m.streaming && m.q && m.text && !m.text.startsWith('⚠️')">
              <span *ngIf="!m.rated">Câu trả lời hữu ích?</span>
              <button *ngIf="!m.rated" class="up" (click)="rate(m,'up')" title="Đúng/hữu ích" aria-label="Hữu ích"><svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M7 10v12"/><path d="M15 5.88 14 10h5.83a2 2 0 0 1 1.92 2.56l-2.33 8A2 2 0 0 1 17.5 22H4a2 2 0 0 1-2-2v-8a2 2 0 0 1 2-2h2.76a2 2 0 0 0 1.79-1.11L12 2a3.13 3.13 0 0 1 3 3.88Z"/></svg></button>
              <button *ngIf="!m.rated" class="down" (click)="rate(m,'down')" title="Sai/không hữu ích" aria-label="Không hữu ích"><svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"><path d="M17 14V2"/><path d="M9 18.12 10 14H4.17a2 2 0 0 1-1.92-2.56l2.33-8A2 2 0 0 1 6.5 2H20a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-2.76a2 2 0 0 0-1.79 1.11L12 22a3.13 3.13 0 0 1-3-3.88Z"/></svg></button>
              <span class="thanks" *ngIf="m.rated">Cảm ơn phản hồi — hệ thống sẽ học từ đây</span>
            </div>
          </div>
        </div>

        <div class="row" *ngIf="loading">
          <div class="avatar" aria-hidden="true"><svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 8V4M8 4h8"/><rect x="4" y="8" width="16" height="12" rx="2"/><path d="M2 14h2M20 14h2M9 13v2M15 13v2"/></svg></div>
          <!-- Tiến độ THẬT, không phải mô phỏng: danh sách nguồn về trước khi
               chữ bắt đầu chảy, nên dùng nó làm mốc. Ba chấm câm suốt 15 giây
               khiến người dùng không biết hệ thống đang chạy hay đã treo. -->
          <div class="bubble prog">
            <div class="dots"><i></i><i></i><i></i></div>
            <span class="ptext">{{ progress }}</span>
            <div class="psrc" *ngIf="pendingSrc.length">
              <span class="chip" *ngFor="let c of pendingSrc">{{ c }}</span>
            </div>
          </div>
        </div>
      </div>

      <div class="composer-wrap">
        <form class="composer" (ngSubmit)="send(q)">
          <input [(ngModel)]="q" name="q" placeholder="Nhập câu hỏi về SOP, ISO, máy móc, bảo trì…" autocomplete="off" [disabled]="loading" />
          <button type="submit" [disabled]="loading || !q.trim()" aria-label="Gửi câu hỏi">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 2L11 13"/><path d="M22 2l-7 20-4-9-9-4 20-7z"/></svg>
          </button>
        </form>
        <p class="disclaimer">PlantIQ chỉ trả lời trong phạm vi tài liệu đã nạp · dữ liệu on-premise</p>
      </div>
    </div>

    <!-- Trình xem ảnh toàn màn hình. Mở tab mới với PNG thô thì không phóng
         to được, không chuyển trang được, không biết đang xem trang mấy. -->
    <div class="viewer" *ngIf="viewer" (click)="closeViewer()">
      <div class="vbar" (click)="$event.stopPropagation()">
        <span class="vtitle">
          {{ viewer!.code }} · Trang {{ viewer!.imgs[viewer!.i].page }}
          <ng-container *ngIf="viewer!.imgs[viewer!.i].figures.length">· Hình {{ viewer!.imgs[viewer!.i].figures.join(', ') }}</ng-container>
          <small>({{ viewer!.i + 1 }}/{{ viewer!.imgs.length }})</small>
        </span>
        <span class="vspace"></span>
        <button type="button" (click)="zoom = zoom > 1 ? 1 : 2">{{ zoom > 1 ? 'Thu nhỏ' : 'Phóng to' }}</button>
        <a [href]="docUrl(viewer!.code)" target="_blank" rel="noopener">Tải tài liệu gốc</a>
        <button type="button" class="x" (click)="closeViewer()" aria-label="Đóng">✕</button>
      </div>
      <div class="vwrap" (click)="$event.stopPropagation()">
        <button type="button" class="nav" (click)="step(-1)" [disabled]="viewer!.i === 0" aria-label="Trang trước">‹</button>
        <div class="vscroll"><img [src]="viewer!.imgs[viewer!.i].url" [style.width.%]="zoom * 100" [alt]="'Trang ' + viewer!.imgs[viewer!.i].page" /></div>
        <button type="button" class="nav" (click)="step(1)" [disabled]="viewer!.i >= viewer!.imgs.length - 1" aria-label="Trang sau">›</button>
      </div>
    </div>
  `,
  styles: [`
    .page { display:flex; flex-direction:column; height:100vh; }
    .topbar { display:flex; align-items:center; gap:var(--s4); flex-wrap:wrap;
              padding:var(--s3) var(--s8); background:var(--surface);
              border-bottom:1px solid var(--border); }
    .topbar h2 { font-size:16px; font-weight:700; margin:0; letter-spacing:-.01em; }
    .spacer { flex:1; }
    .tl .eyebrow { display:block; font-size:11px; font-weight:700; letter-spacing:.1em; text-transform:uppercase; color:var(--accent-600); margin-bottom:3px; }
    .tl h2 { font-size:21px; }
    .tl .sub { font-size:13px; color:var(--muted-fg); }
    .mode { display:inline-flex; align-items:center; gap:10px; background:var(--surface-2); border:1px solid var(--border); padding:6px 13px 6px 8px; border-radius:22px; transition:.2s var(--ease); }
    .mode:hover { border-color:var(--border-2); }
    .mode .track { width:38px; height:22px; border-radius:22px; background:var(--border-2); position:relative; transition:background .22s var(--ease); flex-shrink:0; }
    .mode .knob { position:absolute; top:2px; left:2px; width:18px; height:18px; border-radius:50%; background:#fff; box-shadow:var(--sh-1); transition:transform .22s var(--ease); }
    .mode.on .track { background:var(--success); }
    .mode.on .knob { transform:translateX(16px); }
    .mode .mlabel { font-size:12px; font-weight:600; color:var(--fg-2); white-space:nowrap; }
    .mode.on .mlabel { color:var(--success); }

    .filters { display:flex; align-items:center; gap:6px; flex-wrap:wrap;
               padding-left:var(--s4); border-left:1px solid var(--border); }
    .flabel { font-size:12px; color:var(--muted-fg); font-weight:600; }
    .filters button { font-size:12px; padding:4px 10px; border:1px solid transparent;
                      border-radius:var(--r-sm); background:var(--muted);
                      color:var(--muted-fg); font-weight:600; transition:.15s var(--ease); }
    .filters button:hover { border-color:var(--accent); }
    .filters button.on { background:var(--accent); color:#fff; border-color:var(--accent); }
    .filters .clear { color:var(--danger); border-color:transparent; background:transparent; }
    .chat { flex:1; overflow-y:auto; padding:28px 32px; display:flex; flex-direction:column; gap:18px; }

    /* Hero empty state */
    .hero { margin:auto; max-width:520px; text-align:center; padding:24px; animation:fade .5s var(--ease); }
    .hero-badge { width:60px; height:60px; margin:0 auto 20px; border-radius:18px; display:grid; place-items:center;
      color:#fff; background:linear-gradient(135deg,var(--accent),var(--accent-600)); box-shadow:var(--sh-accent); }
    .hero h3 { font-size:24px; font-weight:800; letter-spacing:-.03em; }
    .hero p { color:var(--fg-2); font-size:15px; margin:12px 0 24px; line-height:1.65; }
    .suggest { display:flex; flex-direction:column; gap:10px; }
    .suggest button { display:inline-flex; align-items:center; gap:11px; text-align:left; background:var(--surface); border:1px solid var(--border); color:var(--fg); padding:14px 16px; border-radius:12px; font-size:14px; font-weight:500; box-shadow:var(--sh-1); transition:.2s var(--ease); }
    .suggest button svg { color:var(--accent); flex-shrink:0; }
    .suggest button:hover { border-color:var(--accent); box-shadow:var(--sh-2); transform:translateY(-1px); }

    /* Không còn avatar lặp trên mỗi tin nhắn: 36px biểu tượng giống hệt nhau
       nhắc lại hàng chục lần chỉ làm rối, người đọc đã biết ai đang nói nhờ
       vị trí và màu nền. */
    .row { display:flex; align-items:flex-start; animation:up .3s var(--ease); }
    .row.me { justify-content:flex-end; }
    .row.me { justify-content:flex-end; }
    @keyframes up { from{opacity:0; transform:translateY(10px)} to{opacity:1; transform:none} }
    @keyframes fade { from{opacity:0} to{opacity:1} }
    .avatar { width:36px; height:36px; border-radius:11px; flex-shrink:0; margin-top:2px; display:grid; place-items:center; color:#fff; background:linear-gradient(135deg,var(--accent),var(--accent-600)); box-shadow:var(--sh-1); }
    /* 15.5px thay vì 14.5px: màn hình trong xưởng thường đặt xa hơn bàn làm
       việc, và người đọc hay đeo kính bảo hộ. */
    .bubble { max-width:min(88%, 880px); padding:var(--s4) var(--s5);
              border-radius:var(--r-lg); background:var(--surface);
              border:1px solid var(--border); line-height:1.68;
              white-space:pre-wrap; font-size:15.5px; box-shadow:var(--sh-1); }
    /* Bong bóng câu trả lời cần đủ rộng cho dải chân (nguồn + nút tải). Để
       nó co theo nội dung thì câu trả lời ngắn làm các nút bị ép xuống ba
       dòng chen chúc, trong khi bên phải bỏ trống hơn nửa màn hình. */
    .bubble:not(.mine) { border-top-left-radius:var(--s1);
                         min-width:min(100%, 620px); }
    .bubble .h { display:block; font-size:14px; font-weight:700; margin:var(--s3) 0 var(--s1);
                 color:var(--fg); letter-spacing:-.01em; }
    .bubble .h:first-child { margin-top:0; }
    .bubble hr { border:none; border-top:1px solid var(--border); margin:var(--s3) 0; }
    .bubble code { background:var(--muted); padding:1px 5px; border-radius:5px;
                   font-size:.92em; }
    .bubble.mine { border-top-left-radius:16px; border-top-right-radius:6px; background:linear-gradient(135deg,var(--primary),var(--primary-700)); border-color:transparent; color:#fff; }
    /* Nguồn + nút + đánh giá gộp thành MỘT dải chân. Bản cũ xếp ba hàng
       riêng, mỗi hàng một kiểu viền, nhìn như ba khối rời rạc dán chồng. */
    .src { margin:var(--s4) calc(var(--s5) * -1) 0; padding:var(--s3) var(--s5) 0;
           border-top:1px solid var(--border); display:flex; flex-wrap:wrap;
           align-items:center; gap:var(--s2); }
    .acts { margin:var(--s2) calc(var(--s5) * -1) calc(var(--s4) * -1);
            padding:0 var(--s5) var(--s3); }
    .rate { margin:0 calc(var(--s5) * -1) calc(var(--s4) * -1);
            padding:var(--s2) var(--s5) var(--s3); border-top:none; }
    .src-h { display:inline-flex; align-items:center; gap:6px; font-size:11.5px; color:var(--muted-fg); font-weight:600; }
    /* Nhãn "Nguồn tham chiếu" chiếm trọn một dòng để các thẻ nguồn bên
       dưới xếp thẳng hàng, không bị nhãn đẩy lệch. */
    .src .src-h { flex:0 0 100%; }
    /* Vẫn dùng cho chỉ báo tiến trình "đã tìm thấy tài liệu…": lúc đó mới
       có mã, chưa có tên, nên để nguyên dạng nhãn nhỏ. */
    .chip { display:inline-flex; align-items:center; background:var(--accent-soft); color:var(--accent-600); padding:4px 11px; border-radius:8px; font-size:11.5px; font-weight:600; border:1px solid #dbe6ff; }
    /* Thẻ nguồn: mã + TÊN + nút tải trong một khối bấm được. Bản cũ chỉ
       hiện mã ("QM-MR-05") — người đọc không thể biết đó là tài liệu gì,
       nên phải bấm thử từng cái mới biết mình đang tải về thứ nào. */
    /* Co giãn thay vì cố định 420px: hai thẻ cộng khoảng cách là 848px
       trong khi bong bóng chỉ có 843px dùng được — hụt 5px nên thẻ thứ hai
       bị đẩy xuống dòng, bỏ phí nửa bề ngang mà tên vẫn bị cắt cụt.
       Nay chúng chia nhau chiều ngang còn trống; một thẻ thì không kéo dài
       hết hàng vì như vậy nhìn như một thanh trống. */
    .srcard { display:flex; align-items:center; gap:10px;
              flex:1 1 300px; max-width:520px; min-width:0;
              padding:8px 10px 8px 9px; border-radius:var(--r-md); text-decoration:none;
              background:var(--surface); border:1px solid var(--border);
              box-shadow:var(--sh-1); transition:all .18s var(--ease); }
    .srcard:hover { border-color:var(--accent); box-shadow:var(--sh-2);
                    transform:translateY(-1px); }
    .sc-ico { display:grid; place-items:center; width:28px; height:28px; flex:0 0 28px;
              border-radius:8px; background:var(--accent-soft); color:var(--accent-600); }
    .sc-txt { display:flex; flex-direction:column; min-width:0; line-height:1.3; }
    .sc-code { font-size:11.5px; font-weight:700; color:var(--accent-600);
               letter-spacing:.01em; }
    .sc-name { font-size:12px; color:var(--fg-2); overflow:hidden;
               text-overflow:ellipsis; white-space:nowrap; }
    .sc-dl { color:var(--muted-fg); flex:0 0 auto; margin-left:auto; display:grid;
             place-items:center; transition:color .18s var(--ease); }
    .srcard:hover .sc-dl { color:var(--accent); }
    .srcard.nodl { cursor:default; }
    .srcard.nodl:hover { border-color:var(--border); box-shadow:var(--sh-1);
                         transform:none; }
    .rate { margin-top:10px; display:flex; align-items:center; gap:8px; font-size:12px; color:var(--muted-fg); }
    /* Biểu tượng nét thay cho emoji: emoji do hệ điều hành vẽ, mỗi máy một
       kiểu và không ăn nhập với phần còn lại của giao diện. */
    .rate button { display:grid; place-items:center; width:28px; height:28px;
                   background:transparent; border:1px solid var(--border);
                   border-radius:8px; color:var(--muted-fg); cursor:pointer;
                   transition:.15s var(--ease); }
    .rate .up:hover { border-color:var(--success); color:var(--success); background:#ecfdf5; }
    .rate .down:hover { border-color:var(--danger); color:var(--danger); background:#fef2f2; }
    .rate .down svg { transform:translateY(1px); }
    .rate .thanks { color:var(--success); font-weight:600; }
    .prog { display:flex; flex-direction:column; gap:7px; }
    .prog .ptext { font-size:13px; color:var(--muted-fg); }
    .prog .psrc { display:flex; gap:6px; flex-wrap:wrap; }
    .dots { display:flex; gap:5px; padding:4px 2px; } .dots i { width:8px; height:8px; border-radius:50%; background:var(--accent); animation:b 1.2s infinite; }
    .dots i:nth-child(2){animation-delay:.2s} .dots i:nth-child(3){animation-delay:.4s}
    @keyframes b { 0%,60%,100%{opacity:.25; transform:scale(.8)} 30%{opacity:1; transform:scale(1)} }
    .figs { margin-top:12px; display:flex; flex-wrap:wrap; gap:12px; align-items:flex-start; }
    .figs .src-h { flex:0 0 100%; }
    .fig { display:block; width:200px; padding:0; border:1px solid var(--border);
           border-radius:10px; overflow:hidden; background:var(--bg); color:inherit;
           cursor:zoom-in; transition:border-color .15s; font:inherit; text-align:left; }
    .fig:hover { border-color:var(--accent-600); }
    /* contain chứ KHÔNG phải cover: cover cắt mất phần giữa và dưới trang,
       mà hình hướng dẫn nằm đúng ở đó — người dùng chỉ thấy mỗi tiêu đề. */
    .fig img { display:block; width:100%; height:262px; object-fit:contain;
               background:#fff; }
    .fig .cap { display:block; padding:6px 9px; font-size:11.5px; color:var(--muted-fg);
                border-top:1px solid var(--border); }
    .fignote { margin:8px 0 0; font-size:12px; color:var(--muted-fg); }

    /* Hàng nút xuất */
    .acts { display:flex; flex-wrap:wrap; gap:8px; margin-top:10px; }
    /* Nút phụ làm nhạt đi để câu TRẢ LỜI là thứ nổi nhất trong bong bóng;
       rê chuột vào mới hiện rõ. Trên cảm ứng không có hover nên luôn hiện. */
    .acts { opacity:.55; transition:opacity .18s var(--ease); }
    .bubble:hover .acts, .acts:focus-within { opacity:1; }
    @media (hover:none) { .acts { opacity:1; } }
    .acts button, .acts .dl { padding:5px 11px; font-size:12px; border-radius:var(--r-sm);
      border:1px solid var(--border); background:var(--surface); color:var(--fg-2);
      cursor:pointer; text-decoration:none; line-height:1.6; font-weight:600;
      transition:.15s var(--ease); }
    .acts .dl { border-color:var(--accent-soft); background:var(--accent-soft);
                color:var(--accent-600); }
    .acts button:hover, .acts .dl:hover { border-color:var(--accent-600); }

    /* Trình xem ảnh toàn màn hình */
    .viewer { position:fixed; inset:0; z-index:9999; background:rgba(0,0,0,.86);
              display:flex; flex-direction:column; }
    .vbar { display:flex; align-items:center; gap:10px; padding:10px 16px;
            background:rgba(0,0,0,.55); color:#fff; font-size:13px; }
    .vtitle small { opacity:.65; margin-left:6px; }
    .vspace { flex:1; }
    .vbar button, .vbar a { padding:5px 12px; font-size:12.5px; border-radius:7px;
      border:1px solid rgba(255,255,255,.32); background:transparent; color:#fff;
      cursor:pointer; text-decoration:none; }
    .vbar button:hover, .vbar a:hover { background:rgba(255,255,255,.14); }
    .vbar .x { border:none; font-size:17px; padding:2px 10px; }
    .vwrap { flex:1; display:flex; align-items:center; gap:6px; padding:12px; min-height:0; }
    .vscroll { flex:1; height:100%; overflow:auto; display:flex; justify-content:center;
               align-items:flex-start; }
    .vscroll img { height:auto; background:#fff; border-radius:4px;
                   box-shadow:0 8px 40px rgba(0,0,0,.5); }
    .nav { flex:0 0 auto; width:44px; height:68px; font-size:28px; line-height:1;
           border:1px solid rgba(255,255,255,.28); border-radius:9px;
           background:rgba(255,255,255,.08); color:#fff; cursor:pointer; }
    .nav:disabled { opacity:.22; cursor:default; }

    /* Khi in: chỉ in nội dung câu trả lời, bỏ mọi thứ khác */
    @media print {
      .topbar, .filters, .composer, .acts, .rate, .viewer, .avatar { display:none !important; }
      .page, .scroll, .row, .bubble { display:block !important; height:auto !important;
        overflow:visible !important; background:#fff !important; color:#000 !important;
        border:none !important; box-shadow:none !important; }
      .fig img { height:auto !important; }
    }
    .caret { display:inline-block; width:2px; height:1.05em; background:var(--accent); margin-left:2px; vertical-align:text-bottom; animation:blink 1s steps(2) infinite; }
    @keyframes blink { 0%,50%{opacity:1} 51%,100%{opacity:0} }

    .composer-wrap { padding:16px 32px 20px; background:var(--surface); border-top:1px solid var(--border); }
    .composer { display:flex; gap:12px; align-items:center; max-width:900px; margin:0 auto; }
    .composer input { flex:1; padding:15px 18px; border:1.5px solid var(--border-2); border-radius:14px; font-size:15px; background:var(--surface-2); color:var(--fg); transition:.2s var(--ease); }
    .composer input:focus { outline:none; border-color:var(--accent); background:#fff; box-shadow:0 0 0 4px rgba(37,99,235,.1); }
    .composer input::placeholder { color:#94a3b8; }
    .composer button { width:52px; height:52px; flex-shrink:0; display:grid; place-items:center; background:linear-gradient(135deg,var(--accent),var(--accent-600)); color:#fff; border:0; border-radius:14px; transition:.2s var(--ease); box-shadow:var(--sh-1); }
    .composer button:hover:not(:disabled) { transform:translateY(-1px); box-shadow:var(--sh-accent); }
    .composer button:active:not(:disabled) { transform:translateY(0); }
    .composer button:disabled { opacity:.4; cursor:not-allowed; }
    .disclaimer { text-align:center; font-size:11.5px; color:#94a3b8; margin:12px 0 0; }
    @media (max-width:820px){ .bubble{max-width:92%} .topbar,.chat,.composer-wrap{ padding-left:20px; padding-right:20px; } }
  `],
})
export class ChatComponent {
  q = '';
  loading = false;
  strict = false;
  active = new Set<string>();
  typeFilters = [
    { label: 'Quy trình (SP)', v: 'SOP' },
    { label: 'Hướng dẫn (WI)', v: 'WI' },
    { label: 'GMP', v: 'GMP' },
    { label: 'Biểu mẫu', v: 'Form' },
    { label: 'Sổ tay', v: 'Manual' },
  ];
  messages: Msg[] = [];
  suggestions = ['Quy trình vệ sinh máy chiết rót E-201 gồm những bước nào?', 'Dung dịch nào dùng để khử trùng máy E-201?', 'Nhật ký vệ sinh được ghi vào biểu mẫu nào?'];

  private lastLoaded: string | null = null;

  constructor(private api: PlantIQService, private sess: SessionService) {
    // Khi đổi session ở sidebar → nạp lại tin nhắn của session đó
    effect(() => {
      const id = this.sess.activeId();
      if (id && id !== this.lastLoaded) {
        this.lastLoaded = id;
        this.sess.load(id).then((msgs) => {
          // Chỉ ghi đè nếu phiên KHÔNG đổi và KHÔNG đang gửi câu hỏi.
          // Lời nạp này bất đồng bộ: nếu nó về sau khi người dùng vừa gửi câu
          // hỏi, nó sẽ ghi đè mảng tin nhắn và XOÁ MẤT câu hỏi vừa gõ — đúng
          // lỗi đã thấy: màn hình chỉ còn câu trả lời, không thấy mình hỏi gì.
          if (id === this.sess.activeId() && !this.loading && !this.sending) {
            this.messages = msgs as Msg[];
          }
        }).catch(() => {});
      } else if (!id) {
        this.lastLoaded = null;
        this.messages = [];
      }
    });
  }

  ngOnInit() { this.api.getMode().subscribe({ next: (m) => (this.strict = m.strict), error: () => {} }); }
  file(p: string) { return (p || '').split('/').pop(); }
  toggleType(v: string) { this.active.has(v) ? this.active.delete(v) : this.active.add(v); }

  rate(m: Msg, r: 'up' | 'down') {
    m.rated = r;
    const good = r === 'up' ? (m.sources?.[0]?.doc_code || m.sources?.[0]?.source_path || '') : '';
    this.api.sendFeedback(m.q || '', r, good, m.text).subscribe({ next: () => {}, error: () => {} });
  }

  private persist() {
    const id = this.sess.activeId();
    if (!id) return;
    const clean = this.messages.map((m) => ({ role: m.role, text: m.text, sources: m.sources }));
    this.sess.save(id, clean as any).catch(() => {});
  }

  toggleMode() {
    const next = !this.strict;
    this.api.setMode(next).subscribe({
      next: (m) => {
        this.strict = m.strict;
        this.messages.push({ role: 'bot', text: m.strict
          ? '🔒 Đã chuyển sang chế độ STRICT — chỉ trả lời dựa trên tài liệu, từ chối khi không đủ căn cứ (chống ảo giác).'
          : '💬 Đã chuyển sang chế độ MỞ — có thể chat tự do, vẫn ưu tiên & trích dẫn tài liệu khi có.' });
      },
      error: () => {},
    });
  }

  /** Đang trong quá trình gửi: chặn effect nạp đè mảng tin nhắn. */
  private sending = false;

  progress = 'Đang tìm trong tài liệu…';
  pendingSrc: string[] = [];

  async send(text: string) {
    const q = (text || '').trim();
    if (!q || this.loading) return;

    this.sending = true;
    try {
      // Chưa có session đang mở → tạo mới
      if (!this.sess.activeId()) {
        const id = await this.sess.newSession();
        this.lastLoaded = id;   // tránh effect nạp đè
      }
    } finally {
      this.sending = false;
    }

    // Lịch sử trước câu hỏi hiện tại (bỏ lời chào/thông báo hệ thống rỗng)
    const history = this.messages
      .filter((m) => m.text && !m.streaming)
      .slice(-6)
      .map((m) => ({ role: m.role, content: m.text }));

    this.messages.push({ role: 'user', text: q });
    this.q = ''; this.loading = true;
    this.progress = 'Đang tìm trong tài liệu…';
    this.pendingSrc = [];

    const bot: Msg = { role: 'bot', text: '', streaming: true, q };
    try {
      await this.api.askStream(
        q,
        (tok) => {
          if (this.loading) { this.loading = false; this.messages.push(bot); }  // ẩn "đang gõ", hiện bubble khi có token đầu
          bot.text += tok;
        },
        (sources) => {
          bot.sources = sources;
          // Mốc thật: đã truy hồi và xếp hạng xong, giờ LLM mới bắt đầu đọc.
          this.pendingSrc = [...new Set(sources.map((x: Source) => x.doc_code).filter(Boolean))] as string[];
          this.progress = this.pendingSrc.length
            ? 'Đã tìm thấy tài liệu · đang soạn câu trả lời…'
            : 'Đang soạn câu trả lời…';
        },
        history,
        Array.from(this.active),
      );
    } catch {
      if (!this.messages.includes(bot)) this.messages.push(bot);
      bot.text = bot.text || '⚠️ Không kết nối được máy chủ. Vui lòng kiểm tra Node API và Engine.';
    } finally {
      bot.streaming = false;
      this.loading = false;
      this.loadFigures(bot);   // câu trả lời nhắc hình thì kéo ảnh trang gốc về
      this.persist();          // lưu hội thoại vào session của user
    }
  }

  // ─── Trình xem ảnh ───
  viewer: { code: string; imgs: PageImage[]; i: number } | null = null;
  zoom = 1;
  copied: Msg | null = null;

  openViewer(m: Msg, i: number) {
    const code = m.sources?.find((x) => x.doc_code)?.doc_code || '';
    this.viewer = { code, imgs: m.figs || [], i };
    this.zoom = 1;
  }
  closeViewer() { this.viewer = null; this.zoom = 1; }
  step(d: number) {
    if (!this.viewer) return;
    const n = this.viewer.imgs.length;
    this.viewer.i = Math.min(Math.max(0, this.viewer.i + d), n - 1);
    this.zoom = 1;
  }

  @HostListener('document:keydown', ['$event'])
  onKey(e: KeyboardEvent) {
    if (!this.viewer) return;
    if (e.key === 'Escape') this.closeViewer();
    else if (e.key === 'ArrowLeft') this.step(-1);
    else if (e.key === 'ArrowRight') this.step(1);
    else return;
    e.preventDefault();
  }

  // ─── Xuất ───
  /** Nguồn bỏ trùng: hai đoạn văn từ CÙNG một tài liệu vẫn là một nguồn,
   *  hiện hai thẻ giống hệt nhau chỉ làm người đọc tưởng có hai tài liệu. */
  uniqueSources(m: Msg): Source[] {
    const seen = new Set<string>();
    return (m.sources || []).filter((s) => {
      const k = s.doc_code || s.source_path || '';
      if (!k || seen.has(k)) return false;
      seen.add(k);
      return true;
    });
  }

  /** Tên chính thức của tài liệu nguồn. Engine lấy từ sổ đăng ký ISO; lùi
   *  về tiêu đề đoạn văn rồi tên tệp nếu sổ đăng ký chưa có tên. Cắt ngắn
   *  để thẻ nguồn không tràn — tên đầy đủ nằm ở thuộc tính title. */
  srcName(s: Source): string {
    const n = (s.doc_name || s.title || this.file(s.source_path || '') || '').trim();
    return n.length > 80 ? n.slice(0, 79).trimEnd() + '…' : n;
  }

  /** Các mã tài liệu đã trích dẫn, bỏ trùng — mỗi mã một nút tải. */
  docCodes(m: Msg): string[] {
    return [...new Set((m.sources || []).map((s) => s.doc_code).filter(Boolean) as string[])];
  }
  docUrl(code: string): string {
    return `${this.api.base}/documents/file?code=${encodeURIComponent(code)}`;
  }

  async copyAnswer(m: Msg) {
    const codes = this.docCodes(m);
    // Kèm nguồn: câu trả lời tách khỏi trích dẫn thì mất khả năng kiểm chứng
    const text = m.text + (codes.length ? `\n\nNguồn: ${codes.join(', ')}` : '');
    try {
      await navigator.clipboard.writeText(text);
    } catch {
      const t = document.createElement('textarea');
      t.value = text; document.body.appendChild(t); t.select();
      document.execCommand('copy'); t.remove();
    }
    this.copied = m;
    setTimeout(() => { if (this.copied === m) this.copied = null; }, 2000);
  }

  /** In câu trả lời. Trình duyệt cho chọn "Lưu thành PDF" trong hộp thoại in,
   *  nên không cần thư viện sinh PDF nào. */
  printAnswer(m: Msg) {
    const codes = this.docCodes(m);
    const imgs = (m.figs || []).map((f) =>
      `<img src="${f.url}" style="max-width:100%;margin:10px 0;border:1px solid #ccc">`).join('');
    const esc = (x: string) => x.replace(/[<>&]/g, (c) =>
      ({ '<': '&lt;', '>': '&gt;', '&': '&amp;' }[c] as string));
    const w = window.open('', '_blank');
    if (!w) return;
    w.document.write(`<!doctype html><html lang="vi"><head><meta charset="utf-8">
      <title>PlantIQ — ${esc(codes.join(', ') || 'Câu trả lời')}</title>
      <style>body{font:14px/1.65 system-ui,sans-serif;max-width:760px;margin:28px auto;padding:0 20px}
        h1{font-size:15px;margin:0 0 4px}.q{color:#555;margin:0 0 18px;font-size:13px}
        .src{margin-top:20px;padding-top:12px;border-top:1px solid #ddd;font-size:12px;color:#555}
        pre{white-space:pre-wrap;font:inherit;margin:0}</style></head><body>
      <h1>PlantIQ — Trợ lý tài liệu ISO</h1>
      <p class="q">Câu hỏi: ${esc(m.q || '')}</p>
      <pre>${esc(m.text)}</pre>
      ${imgs}
      <p class="src">Nguồn: ${esc(codes.join(', ') || '—')}<br>
         In lúc ${new Date().toLocaleString('vi-VN')}.
         Bản in này chỉ để tham khảo — tài liệu có hiệu lực là bản gốc trong hệ thống ISO.</p>
      </body></html>`);
    w.document.close();
    w.focus();
    setTimeout(() => w.print(), 350);
  }

  /** Số hình được nhắc trong văn bản: "Hình 22", "Fig 25", "Hình/Fig 26". */
  private figureNumbers(text: string): number[] {
    const re = /\b(?:hình|fig(?:ure)?)\s*[/\\]?\s*(?:fig\s*)?(\d{1,3})\b/gi;
    const out = new Set<number>();
    let m: RegExpExecArray | null;
    while ((m = re.exec(text || ''))) out.add(Number(m[1]));
    return [...out].sort((a, b) => a - b);
  }

  /** Tải ảnh TRANG GỐC của tài liệu được trích dẫn.
   *
   * Không sinh hình bằng AI: tài liệu hướng dẫn chứa ảnh chụp thiết bị thật,
   * công nhân cần nhìn đúng cái máy của mình. Câu trả lời nhắc "Hình 22" mà
   * không kèm hình thì gần như vô dụng.
   */
  private loadFigures(m: Msg) {
    const figs = this.figureNumbers(m.text);
    const code = m.sources?.find((s) => s.doc_code)?.doc_code;
    if (!code) return;
    // Gọi cả khi câu trả lời KHÔNG nhắc số hình: máy chủ sẽ tìm trang nguồn
    // theo nội dung. Chỉ dựa vào "Hình 22" xuất hiện trong văn bản là phụ
    // thuộc may rủi — nó chỉ có khi đoạn được truy hồi tình cờ chứa chú thích.
    this.api.figures(code, figs, m.q || '').subscribe({
      next: (r) => {
        if (r?.ok && r.images?.length) {
          m.figs = r.images;
          const shown = new Set(r.images.flatMap((i) => i.figures));
          const miss = figs.filter((f) => f && !shown.has(f));
          // Nói rõ hình nào không tìm được, thay vì im lặng bỏ qua
          if (miss.length) m.figNote = `Không tìm thấy trang chứa hình ${miss.join(', ')}.`;
          this.persist();
        } else if (r?.reason) {
          m.figNote = r.reason;
        }
      },
      error: () => { /* thiếu hình không được làm hỏng câu trả lời */ },
    });
  }
}

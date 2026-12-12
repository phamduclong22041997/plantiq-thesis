import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { firstValueFrom } from 'rxjs';
import { PlantIQService } from '../services/plantiq.service';

@Component({
  selector: 'page-data',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="page">
      <header class="topbar">
        <div><span class="eyebrow">PlantIQ · Quản trị</span><h2>Xem cơ sở dữ liệu</h2>
          <span class="sub">Duyệt chunk trong Vector DB · nhật ký phản hồi (learning loop)</span></div>
      </header>

      <div class="scroll">
        <div class="stats">
          <div class="stat"><b>{{ total }}</b><span>chunk trong DB</span></div>
          <div class="stat"><b class="g">{{ fb?.up ?? 0 }}</b><span>👍 phản hồi tốt</span></div>
          <div class="stat"><b class="r">{{ fb?.down ?? 0 }}</b><span>👎 phản hồi xấu</span></div>
          <div class="stat"><b>{{ fb?.with_source ?? 0 }}</b><span>có nguồn đúng (để học)</span></div>
        </div>

        <div class="tabs">
          <button [class.on]="tab==='chunks'" (click)="tab='chunks'">Vector DB (chunks)</button>
          <button [class.on]="tab==='fb'" (click)="tab='fb'; loadFb()">Nhật ký phản hồi</button>
        </div>

        <!-- CHUNKS -->
        <div class="card" *ngIf="tab==='chunks'">
          <div class="searchbar">
            <input [(ngModel)]="q" (keyup.enter)="search()" placeholder="Tìm trong nội dung / mã / phòng ban…" />
            <button (click)="search()">Tìm</button>
            <span class="cnt">{{ total }} kết quả</span>
          </div>
          <div class="chunk" *ngFor="let c of chunks">
            <div class="chead">
              <span class="code" *ngIf="c.doc_code">{{ c.doc_code }}</span>
              <span class="tag" *ngIf="c.doc_type">{{ c.doc_type }}</span>
              <span class="dept" *ngIf="c.department">{{ c.department }}</span>
              <span class="ver" *ngIf="c.version">v{{ c.version }}</span>
              <span class="fn">{{ c.filename }}</span>
            </div>
            <div class="ctext">{{ c.preview }}</div>
          </div>
          <div class="pager" *ngIf="total > limit">
            <button (click)="prev()" [disabled]="offset===0">‹ Trước</button>
            <span>{{ offset+1 }}–{{ min(offset+limit, total) }} / {{ total }}</span>
            <button (click)="next()" [disabled]="offset+limit>=total">Sau ›</button>
          </div>
          <p class="none" *ngIf="!chunks.length">Không có chunk nào khớp.</p>
        </div>

        <!-- FEEDBACK -->
        <div class="card" *ngIf="tab==='fb'">
          <table *ngIf="fbList.length; else nofb">
            <thead><tr><th>Thời gian</th><th>Câu hỏi</th><th class="c">Đánh giá</th><th>Nguồn đúng</th></tr></thead>
            <tbody>
              <tr *ngFor="let f of fbList">
                <td class="mono">{{ f.ts }}</td>
                <td>{{ f.question }}</td>
                <td class="c"><span [class.up]="f.rating==='up'" [class.down]="f.rating==='down'">{{ f.rating==='up' ? '👍' : '👎' }}</span></td>
                <td class="mono">{{ f.good_source || '—' }}</td>
              </tr>
            </tbody>
          </table>
          <ng-template #nofb><p class="none">Chưa có phản hồi nào. Vào Trợ lý bấm 👍/👎 để hệ thống học.</p></ng-template>
        </div>
      </div>
    </div>
  `,
  styles: [`
    .page { min-height:100vh; }
    .topbar { padding:20px 32px; background:var(--surface); border-bottom:1px solid var(--border); }
    .topbar h2 { font-size:21px; } .topbar .sub { font-size:13px; color:var(--muted-fg); }
    .eyebrow { display:block; font-size:11px; font-weight:700; letter-spacing:.1em; text-transform:uppercase; color:var(--accent-600); margin-bottom:3px; }
    .scroll { padding:26px 32px; max-width:960px; }
    .stats { display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:14px; margin-bottom:20px; }
    .stat { background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:16px 18px; box-shadow:var(--sh-1); }
    .stat b { font-size:26px; font-weight:800; color:var(--fg); } .stat b.g { color:var(--success); } .stat b.r { color:var(--danger); }
    .stat span { display:block; font-size:12.5px; color:var(--muted-fg); margin-top:3px; }
    .tabs { display:flex; gap:8px; margin-bottom:16px; }
    .tabs button { padding:9px 16px; border:1px solid var(--border); background:var(--surface); border-radius:10px; font-weight:600; font-size:13.5px; color:var(--fg-2); }
    .tabs button.on { background:var(--accent); color:#fff; border-color:var(--accent); }
    .card { background:var(--surface); border:1px solid var(--border); border-radius:var(--r-lg); box-shadow:var(--sh-2); padding:22px; }
    .searchbar { display:flex; gap:10px; align-items:center; margin-bottom:18px; }
    .searchbar input { flex:1; padding:11px 14px; border:1.5px solid var(--border-2); border-radius:10px; font-size:14px; background:var(--surface-2); color:var(--fg); }
    .searchbar input:focus { outline:none; border-color:var(--accent); background:#fff; }
    .searchbar button { padding:11px 20px; background:var(--accent); color:#fff; border:0; border-radius:10px; font-weight:600; }
    .searchbar .cnt { font-size:12.5px; color:var(--muted-fg); }
    .chunk { border:1px solid var(--border); border-radius:11px; padding:14px 16px; margin-bottom:12px; background:var(--surface-2); }
    .chead { display:flex; flex-wrap:wrap; gap:7px; align-items:center; margin-bottom:8px; font-size:12px; }
    .code { background:var(--accent-soft); color:var(--accent-600); padding:2px 9px; border-radius:6px; font-weight:700; }
    .tag { background:#eef2f7; color:var(--fg-2); padding:2px 9px; border-radius:6px; font-weight:600; }
    .dept { background:#fef3c7; color:#92400e; padding:2px 9px; border-radius:6px; font-weight:600; }
    .ver { color:var(--muted-fg); } .fn { color:var(--muted-fg); font-size:11.5px; margin-left:auto; }
    .ctext { font-size:13.5px; color:var(--fg-2); line-height:1.55; white-space:pre-wrap; max-height:120px; overflow:hidden; }
    .pager { display:flex; align-items:center; justify-content:center; gap:14px; margin-top:14px; font-size:13px; color:var(--muted-fg); }
    .pager button { padding:7px 14px; border:1px solid var(--border-2); border-radius:8px; background:var(--surface); font-weight:600; } .pager button:disabled { opacity:.4; }
    table { width:100%; border-collapse:collapse; } th { text-align:left; font-size:11.5px; text-transform:uppercase; color:var(--muted-fg); font-weight:700; padding:0 10px 10px; border-bottom:1px solid var(--border); } th.c,td.c{ text-align:center; }
    td { padding:11px 10px; border-bottom:1px solid var(--border); font-size:13.5px; } .mono { font-family:monospace; font-size:12px; color:var(--fg-2); }
    .up { color:var(--success); } .down { color:var(--danger); }
    .none { color:var(--muted-fg); font-size:14px; padding:10px 4px; }
  `],
})
export class DataComponent implements OnInit {
  tab: 'chunks' | 'fb' = 'chunks';
  q = ''; offset = 0; limit = 30; total = 0;
  chunks: any[] = []; fbList: any[] = [];
  fb: any = null;
  constructor(private api: PlantIQService) {}
  min = Math.min;

  ngOnInit() {
    this.api.feedbackStats().subscribe({ next: (s) => (this.fb = s), error: () => {} });
    this.search();
  }
  async search() {
    this.offset = 0; await this.load();
  }
  async load() {
    try { const r = await firstValueFrom(this.api.browseChunks(this.q, this.offset, this.limit)); this.total = r.total; this.chunks = r.chunks; } catch {}
  }
  next() { this.offset += this.limit; this.load(); }
  prev() { this.offset = Math.max(0, this.offset - this.limit); this.load(); }
  async loadFb() {
    try { this.fbList = (await firstValueFrom(this.api.feedbackList(100))).items || []; } catch {}
  }
}

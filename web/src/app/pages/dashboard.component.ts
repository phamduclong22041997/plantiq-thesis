import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { PlantIQService, Overview, DeptCoverage, MissingDoc } from '../services/plantiq.service';
import { AuthService } from '../services/auth.service';

@Component({
  selector: 'page-dashboard',
  standalone: true,
  imports: [CommonModule],
  template: `
    <div class="page">
      <header class="topbar">
        <div>
          <span class="eyebrow">PlantIQ · Quản lý hệ thống</span>
          <h2>Tổng quan hệ thống</h2>
          <span class="sub">Trạng thái kho tri thức · đối soát với sổ đăng ký ISO</span>
        </div>
        <button class="refresh" (click)="load()" [disabled]="loading">
          {{ loading ? 'Đang tải…' : 'Làm mới' }}
        </button>
      </header>

      <div class="scroll">
        <!-- Hàng trạng thái -->
        <div class="grid">
          <div class="card">
            <div class="k">Trạng thái engine</div>
            <div class="v" [class.g]="online" [class.r]="online===false">
              {{ online===null ? '…' : online ? 'Đang chạy' : 'Mất kết nối' }}
            </div>
          </div>
          <div class="card">
            <div class="k">Đoạn tri thức đã index</div>
            <div class="v">{{ ov ? fmt(ov.chunks) : '…' }}</div>
          </div>
          <div class="card">
            <div class="k">Mô hình ngôn ngữ</div>
            <div class="v s">{{ model || '…' }}<small>{{ backendLabel }}</small></div>
          </div>
          <div class="card">
            <div class="k">Bản sao tài liệu</div>
            <div class="v s" *ngIf="ov?.sync?.ok; else noSync">
              {{ fmt(ov!.sync.files!) }} tệp<small>{{ ov!.sync.size_gb }} GB trên đĩa</small>
            </div>
            <ng-template #noSync><div class="v r s">Chưa đồng bộ</div></ng-template>
          </div>
        </div>

        <!-- Đối soát: phần quan trọng nhất -->
        <section class="panel" *ngIf="ov">
          <div class="phead">
            <h3>Đối soát với sổ đăng ký ISO</h3>
            <p>Sổ đăng ký là chuẩn pháp lý về việc nhà máy có những tài liệu nào.
               So với kho tri thức để biết tài liệu nào <strong>chưa được nạp</strong> —
               điều mà bản thân hệ thống không tự phát hiện được.</p>
          </div>

          <div class="cov">
            <div class="bar">
              <div class="fill" [style.width.%]="ov.coverage_pct"></div>
            </div>
            <div class="covnums">
              <span class="big">{{ ov.coverage_pct }}%</span>
              <span class="det">
                <strong>{{ fmt(ov.indexed_docs) }}</strong> / {{ fmt(ov.register_total) }} tài liệu đã nạp
                · <span class="warn">còn thiếu {{ fmt(ov.missing_docs) }}</span>
              </span>
            </div>
          </div>

          <table class="tbl">
            <thead>
              <tr><th>Phòng ban</th><th class="n">Trong sổ</th><th class="n">Đã nạp</th>
                  <th class="n">Thiếu</th><th class="pc">Độ phủ</th></tr>
            </thead>
            <tbody>
              <tr *ngFor="let d of ov.by_department" [class.zero]="d.indexed===0">
                <td>{{ d.name }} <span class="code">{{ d.dept }}</span></td>
                <td class="n">{{ d.total }}</td>
                <td class="n">{{ d.indexed }}</td>
                <td class="n" [class.warn]="d.missing>0">{{ d.missing || '—' }}</td>
                <td class="pc">
                  <div class="mini"><div class="mfill"
                       [class.low]="d.pct<50" [class.mid]="d.pct>=50 && d.pct<85"
                       [style.width.%]="d.pct"></div></div>
                  <span class="pct">{{ d.pct }}%</span>
                </td>
              </tr>
            </tbody>
          </table>

          <p class="note" *ngIf="zeroDepts.length">
            <strong>{{ zeroDepts.length }} phòng ban chưa có tài liệu nào trong kho:</strong>
            {{ zeroDeptNames }}. Hệ thống sẽ trả lời “không tìm thấy” cho mọi câu hỏi
            thuộc các phòng này.
          </p>
        </section>

        <!-- Danh sách tài liệu thiếu -->
        <section class="panel" *ngIf="ov && ov.missing_sample.length">
          <div class="phead">
            <h3>Tài liệu có trong sổ đăng ký nhưng chưa vào kho</h3>
            <p>{{ fmt(ov.missing_sample.length) }} mục
               <ng-container *ngIf="ov.missing_truncated">đầu tiên trong tổng số {{ fmt(ov.missing_docs) }}</ng-container>.</p>
            <div class="filters">
              <input class="search" type="search" placeholder="Lọc theo mã, tên hoặc phòng ban…"
                     [value]="filter" (input)="onFilter($any($event.target).value)" />
              <select class="search sel" [value]="perPage" (change)="onPerPage($any($event.target).value)">
                <option [value]="15">15 / trang</option>
                <option [value]="25">25 / trang</option>
                <option [value]="50">50 / trang</option>
              </select>
            </div>
          </div>
          <table class="tbl">
            <thead><tr><th>Mã</th><th>Tên tài liệu</th><th>Loại</th><th>Phòng ban</th></tr></thead>
            <tbody>
              <tr *ngFor="let m of pageRows">
                <td><span class="code strong">{{ m.code }}</span></td>
                <td class="nm">{{ m.name || '—' }}</td>
                <td>{{ m.type }}</td>
                <td>{{ m.dept_name }}</td>
              </tr>
            </tbody>
          </table>

          <div class="pager" *ngIf="filtered.length > perPage">
            <button (click)="goTo(page-1)" [disabled]="page===0">‹ Trước</button>
            <span>{{ page*perPage+1 }}–{{ min((page+1)*perPage, filtered.length) }}
                  / {{ fmt(filtered.length) }}</span>
            <button (click)="goTo(page+1)" [disabled]="(page+1)*perPage >= filtered.length">Sau ›</button>
          </div>
          <p class="none" *ngIf="!filtered.length">Không có mục nào khớp bộ lọc.</p>
        </section>

        <p class="stamp" *ngIf="ov">Số liệu lúc {{ ov.generated_at | date:'HH:mm dd/MM/yyyy' }}</p>
        <p class="err" *ngIf="error">{{ error }}</p>
      </div>
    </div>
  `,
  styles: [`
    .page { min-height:100vh; }
    .topbar { padding:20px 32px; background:var(--surface); border-bottom:1px solid var(--border);
              display:flex; align-items:center; justify-content:space-between; gap:16px; }
    .topbar h2 { font-size:21px; margin:0; } .topbar .sub { font-size:13px; color:var(--muted-fg); }
    .eyebrow { display:block; font-size:11px; font-weight:700; letter-spacing:.1em;
               text-transform:uppercase; color:var(--accent-600); margin-bottom:3px; }
    .refresh { padding:8px 16px; border-radius:8px; border:1px solid var(--border);
               background:var(--bg); cursor:pointer; font-size:13px; font-weight:600; }
    .refresh:disabled { opacity:.5; cursor:default; }
    .scroll { padding:24px 32px 48px; }

    .grid { display:grid; grid-template-columns:repeat(auto-fit,minmax(210px,1fr)); gap:14px; }
    .card { background:var(--surface); border:1px solid var(--border); border-radius:12px; padding:16px 18px; }
    .card .k { font-size:12px; color:var(--muted-fg); margin-bottom:6px; }
    .card .v { font-size:26px; font-weight:700; line-height:1.15; }
    .card .v.s { font-size:16px; }
    .card .v small { display:block; font-size:12px; font-weight:500; color:var(--muted-fg); margin-top:3px; }
    .v.g { color:#16a34a; } .v.r { color:#dc2626; }

    .panel { margin-top:26px; background:var(--surface); border:1px solid var(--border);
             border-radius:12px; overflow:hidden; }
    .phead { padding:18px 20px 14px; border-bottom:1px solid var(--border); }
    .phead h3 { margin:0 0 6px; font-size:16px; }
    .phead p { margin:0; font-size:13px; color:var(--muted-fg); line-height:1.55; max-width:72ch; }

    .cov { padding:18px 20px; border-bottom:1px solid var(--border); }
    .bar { height:10px; border-radius:6px; background:var(--border); overflow:hidden; }
    .fill { height:100%; background:var(--accent-600); border-radius:6px; }
    .covnums { margin-top:10px; display:flex; align-items:baseline; gap:12px; flex-wrap:wrap; }
    .covnums .big { font-size:24px; font-weight:700; }
    .covnums .det { font-size:13px; color:var(--muted-fg); }
    .warn { color:#d97706; font-weight:600; }

    .tbl { width:100%; border-collapse:collapse; font-size:13px; }
    .tbl th { text-align:left; padding:10px 20px; font-size:11px; letter-spacing:.06em;
              text-transform:uppercase; color:var(--muted-fg); background:var(--bg);
              border-bottom:1px solid var(--border); font-weight:700; }
    .tbl td { padding:9px 20px; border-bottom:1px solid var(--border); vertical-align:middle; }
    .tbl tr:last-child td { border-bottom:none; }
    .tbl .n { text-align:right; font-variant-numeric:tabular-nums; }
    .tbl .nm { color:var(--muted-fg); max-width:46ch; }
    .tbl tr.zero td { background:rgba(220,38,38,.05); }
    .code { font-family:ui-monospace,SFMono-Regular,Menlo,monospace; font-size:12px; color:var(--muted-fg); }
    .code.strong { color:inherit; font-weight:600; }

    .pc { width:190px; } .pc { display:flex; align-items:center; gap:10px; }
    .mini { flex:1; height:6px; border-radius:4px; background:var(--border); overflow:hidden; }
    .mfill { height:100%; background:#16a34a; border-radius:4px; }
    .mfill.mid { background:#d97706; } .mfill.low { background:#dc2626; }
    .pct { width:44px; text-align:right; font-variant-numeric:tabular-nums; color:var(--muted-fg); }

    .note { margin:0; padding:14px 20px; font-size:13px; line-height:1.6;
            background:rgba(217,119,6,.07); border-top:1px solid var(--border); }
    .filters { display:flex; gap:10px; margin-top:12px; flex-wrap:wrap; }
    .search { padding:7px 11px; border:1px solid var(--border); border-radius:8px;
              background:var(--bg); font-size:13px; color:inherit; min-width:260px; flex:1; }
    .search.sel { min-width:auto; flex:0 0 auto; cursor:pointer; }
    .pager { display:flex; align-items:center; justify-content:center; gap:14px;
             padding:14px 20px; border-top:1px solid var(--border); font-size:13px; }
    .pager button { padding:6px 14px; border:1px solid var(--border); border-radius:8px;
                    background:var(--bg); cursor:pointer; font-size:13px; }
    .pager button:disabled { opacity:.4; cursor:default; }
    .pager span { color:var(--muted-fg); font-variant-numeric:tabular-nums; }
    .none { padding:18px 20px; margin:0; font-size:13px; color:var(--muted-fg); }
    .stamp { margin-top:18px; font-size:12px; color:var(--muted-fg); }
    .err { margin-top:14px; color:#dc2626; font-size:13px; }
  `],
})
export class DashboardComponent implements OnInit {
  online: boolean | null = null;
  model = '';
  backendLabel = '';
  ov: Overview | null = null;
  loading = false;
  error = '';

  constructor(private api: PlantIQService, private auth: AuthService) {}

  ngOnInit() { this.load(); }

  load() {
    this.loading = true;
    this.error = '';

    this.api.health().subscribe({
      next: (h: any) => {
        const e = h?.engine || {};
        this.online = e.status === 'ok';
        this.model = e.llm_model || '';
        this.backendLabel = e.llm_backend === 'openai'
          ? 'Cloud' : 'Ollama · CPU, chạy nội bộ';
      },
      error: () => { this.online = false; },
    });

    // Đối soát chỉ dành cho admin: người dùng thường gọi sẽ nhận 403,
    // nên không coi đó là lỗi hệ thống mà chỉ ẩn phần này đi.
    this.api.overview(200).subscribe({
      next: (o) => { this.ov = o; this.page = 0; this.loading = false; },
      error: (e) => {
        this.loading = false;
        this.error = e?.status === 403
          ? '' : 'Không tải được số liệu đối soát. Kiểm tra kết nối tới engine.';
      },
    });
  }

  // ─── Phân trang bảng tài liệu thiếu ───
  // Danh sách có thể lên tới hàng trăm dòng; đổ hết ra một trang thì không
  // ai dò được, và MR cần tìm theo phòng ban hoặc mã cụ thể.
  page = 0;
  perPage = 25;
  filter = '';

  get filtered(): MissingDoc[] {
    const rows = this.ov?.missing_sample ?? [];
    const f = this.filter.trim().toLowerCase();
    if (!f) return rows;
    return rows.filter((m) =>
      m.code.toLowerCase().includes(f) ||
      (m.name || '').toLowerCase().includes(f) ||
      m.dept_name.toLowerCase().includes(f) ||
      m.dept.toLowerCase().includes(f) ||
      m.type.toLowerCase().includes(f));
  }

  get pageRows(): MissingDoc[] {
    const start = this.page * this.perPage;
    return this.filtered.slice(start, start + this.perPage);
  }

  goTo(p: number) {
    const last = Math.max(0, Math.ceil(this.filtered.length / this.perPage) - 1);
    this.page = Math.min(Math.max(0, p), last);
  }
  onFilter(v: string) { this.filter = v; this.page = 0; }
  onPerPage(v: string) { this.perPage = Number(v) || 25; this.page = 0; }
  min(a: number, b: number) { return Math.min(a, b); }

  get zeroDepts(): DeptCoverage[] {
    return this.ov ? this.ov.by_department.filter((d) => d.indexed === 0) : [];
  }
  get zeroDeptNames(): string {
    return this.zeroDepts.map((d) => d.name).join(', ');
  }
  fmt(n: number): string { return n?.toLocaleString('vi-VN') ?? '—'; }
}

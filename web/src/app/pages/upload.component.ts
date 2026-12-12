import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { firstValueFrom } from 'rxjs';
import { PlantIQService, DocMeta } from '../services/plantiq.service';
import { AuthService } from '../services/auth.service';

@Component({
  selector: 'page-upload',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="page">
      <header class="topbar">
        <div><span class="eyebrow">PlantIQ · Factory Knowledge AI</span><h2>Quản lý tài liệu</h2>
          <span class="sub">Nạp SOP · ISO · GMP · hồ sơ máy vào kho tri thức và quản lý</span></div>
      </header>

      <div class="scroll">
        <!-- NẠP -->
        <div class="card">
          <h3 class="ct">Nạp tài liệu mới</h3>
          <div class="grid2">
            <label class="field"><span class="lbl">Phòng ban</span>
              <select [(ngModel)]="department">
                <option value="">Dùng chung (mọi phòng ban)</option>
                <option value="Production">Production</option>
                <option value="QA">QA</option>
                <option value="Maintenance">Maintenance</option>
                <option value="IT">IT</option>
              </select>
            </label>
            <label class="field"><span class="lbl">Tiêu đề (bỏ trống = lấy tên file)</span>
              <input [(ngModel)]="title" placeholder="VD: SOP vệ sinh máy E-201" />
            </label>
          </div>

          <div class="drop" [class.drag]="drag"
               (dragover)="$event.preventDefault(); drag=true" (dragleave)="drag=false" (drop)="onDrop($event)"
               (click)="fileIn.click()">
            <div class="drop-ic"><svg viewBox="0 0 24 24" width="26" height="26" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="M17 8l-5-5-5 5"/><path d="M12 3v12"/></svg></div>
            <b>Kéo–thả nhiều file, hoặc bấm để chọn</b>
            <small>.txt · .md · nhiều file cùng lúc</small>
            <input #fileIn type="file" accept=".txt,.md" multiple hidden (change)="onFiles($event)" />
          </div>

          <label class="field"><span class="lbl">Hoặc dán nội dung (1 tài liệu)</span>
            <textarea [(ngModel)]="content" rows="6" placeholder="Dán nội dung tài liệu…"></textarea>
          </label>

          <div class="actions">
            <button class="cta" (click)="submitPaste()" [disabled]="busy || !content.trim()">
              {{ busy ? 'Đang index…' : 'Nạp nội dung đã dán' }}
            </button>
            <span class="hint" *ngIf="content.trim()">{{ content.trim().length }} ký tự</span>
          </div>

          <div class="queue" *ngIf="queue.length">
            <div class="qitem" *ngFor="let q of queue">
              <svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6"/></svg>
              <span class="qname">{{ q.name }}</span>
              <span class="qst" [class.ok]="q.status==='ok'" [class.err]="q.status==='err'">
                {{ q.status==='wait' ? 'chờ…' : q.status==='run' ? 'đang nạp…' : q.status==='ok' ? '✓ ' + q.chunks + ' đoạn' : '✗ lỗi' }}
              </span>
            </div>
          </div>
          <div class="result" *ngIf="msg" [class.err]="err">{{ msg }}</div>
        </div>

        <!-- DANH SÁCH -->
        <div class="card">
          <div class="lhead">
            <h3 class="ct">Tài liệu trong kho <span class="badge">{{ docs.length }}</span></h3>
            <button class="refresh" (click)="loadDocs()" title="Tải lại"><svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M23 4v6h-6M1 20v-6h6"/><path d="M3.5 9a9 9 0 0 1 14.9-3.4L23 10M1 14l4.6 4.4A9 9 0 0 0 20.5 15"/></svg></button>
          </div>
          <table *ngIf="docs.length; else empty">
            <thead><tr><th>Tài liệu</th><th>Phòng ban</th><th class="c">Số đoạn</th><th *ngIf="isAdmin" class="c">Xóa</th></tr></thead>
            <tbody>
              <tr *ngFor="let d of docs">
                <td class="tt">{{ d.title }}</td>
                <td><span class="dept">{{ d.department || 'Dùng chung' }}</span></td>
                <td class="c">{{ d.chunks }}</td>
                <td *ngIf="isAdmin" class="c">
                  <button class="del" (click)="del(d)" title="Xóa tài liệu"><svg viewBox="0 0 24 24" width="15" height="15" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6"/></svg></button>
                </td>
              </tr>
            </tbody>
          </table>
          <ng-template #empty><p class="none">Chưa có tài liệu nào trong phạm vi của bạn.</p></ng-template>
          <p class="rbac-note" *ngIf="!isAdmin">Bạn chỉ thấy tài liệu phòng <b>{{ dept }}</b> và tài liệu dùng chung. Chỉ admin mới xóa được.</p>
        </div>
      </div>
    </div>
  `,
  styles: [`
    .page { display:flex; flex-direction:column; min-height:100vh; }
    .topbar { padding:20px 32px; background:var(--surface); border-bottom:1px solid var(--border); }
    .topbar h2 { font-size:21px; } .topbar .sub { font-size:13px; color:var(--muted-fg); }
    .eyebrow { display:block; font-size:11px; font-weight:700; letter-spacing:.1em; text-transform:uppercase; color:var(--accent-600); margin-bottom:3px; }
    .scroll { padding:26px 32px; display:flex; flex-direction:column; gap:20px; max-width:860px; }
    .card { background:var(--surface); border:1px solid var(--border); border-radius:var(--r-lg); box-shadow:var(--sh-2); padding:26px; }
    .ct { font-size:16px; margin-bottom:18px; }
    .grid2 { display:grid; grid-template-columns:1fr 1fr; gap:16px; margin-bottom:16px; }
    .field { display:flex; flex-direction:column; gap:7px; margin-bottom:16px; }
    .lbl { font-size:12.5px; color:var(--fg-2); font-weight:600; }
    .field input, .field textarea, .field select { padding:11px 14px; border:1.5px solid var(--border-2); border-radius:10px; font-size:14.5px; background:var(--surface-2); color:var(--fg); font-family:var(--font); transition:.2s var(--ease); }
    .field input:focus, .field textarea:focus, .field select:focus { outline:none; border-color:var(--accent); background:#fff; box-shadow:0 0 0 4px rgba(37,99,235,.1); }
    .drop { border:1.5px dashed var(--border-2); border-radius:14px; padding:26px; display:flex; flex-direction:column; align-items:center; gap:6px; color:var(--muted-fg); cursor:pointer; transition:.2s var(--ease); background:var(--surface-2); margin-bottom:16px; }
    .drop:hover, .drop.drag { border-color:var(--accent); background:var(--accent-soft); }
    .drop-ic { width:52px; height:52px; border-radius:14px; display:grid; place-items:center; background:var(--accent-soft); color:var(--accent); margin-bottom:4px; }
    .drop b { color:var(--fg); font-weight:600; font-size:14px; } .drop small { font-size:12px; }
    .actions { display:flex; align-items:center; gap:14px; }
    .cta { padding:12px 24px; background:linear-gradient(135deg,var(--accent),var(--accent-600)); color:#fff; border:0; border-radius:11px; font-size:14.5px; font-weight:600; box-shadow:var(--sh-1); transition:.2s var(--ease); }
    .cta:hover:not(:disabled) { transform:translateY(-1px); box-shadow:var(--sh-accent); } .cta:disabled { opacity:.4; }
    .hint { font-size:12.5px; color:var(--muted-fg); }
    .queue { margin-top:16px; display:flex; flex-direction:column; gap:6px; }
    .qitem { display:flex; align-items:center; gap:10px; padding:9px 12px; background:var(--surface-2); border:1px solid var(--border); border-radius:9px; font-size:13px; }
    .qitem svg { color:var(--muted-fg); flex-shrink:0; } .qname { flex:1; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
    .qst { font-size:12px; color:var(--muted-fg); font-weight:600; } .qst.ok { color:var(--success); } .qst.err { color:var(--danger); }
    .result { margin-top:14px; padding:12px 15px; border-radius:10px; background:#ecfdf5; border:1px solid #a7f3d0; color:var(--success); font-size:14px; font-weight:600; }
    .result.err { background:#fef2f2; border-color:#fecaca; color:var(--danger); }
    .lhead { display:flex; align-items:center; justify-content:space-between; margin-bottom:16px; }
    .lhead .ct { margin:0; }
    .badge { display:inline-grid; place-items:center; min-width:22px; height:22px; padding:0 7px; margin-left:8px; background:var(--accent-soft); color:var(--accent-600); border-radius:11px; font-size:12px; font-weight:700; vertical-align:middle; }
    .refresh { width:34px; height:34px; display:grid; place-items:center; background:var(--surface-2); border:1px solid var(--border); border-radius:9px; color:var(--fg-2); transition:.2s; } .refresh:hover { border-color:var(--accent); color:var(--accent); }
    table { width:100%; border-collapse:collapse; }
    th { text-align:left; font-size:11.5px; text-transform:uppercase; letter-spacing:.05em; color:var(--muted-fg); font-weight:700; padding:0 12px 10px; border-bottom:1px solid var(--border); }
    th.c, td.c { text-align:center; }
    td { padding:13px 12px; border-bottom:1px solid var(--border); font-size:14px; }
    tr:last-child td { border-bottom:0; }
    .tt { font-weight:600; color:var(--fg); }
    .dept { font-size:12px; background:var(--muted); color:var(--fg-2); padding:3px 10px; border-radius:7px; font-weight:600; }
    .del { width:32px; height:32px; display:grid; place-items:center; background:none; border:1px solid var(--border); border-radius:8px; color:var(--muted-fg); transition:.15s; } .del:hover { border-color:#fecaca; background:#fef2f2; color:var(--danger); }
    .none { color:var(--muted-fg); font-size:14px; padding:8px 4px; }
    .rbac-note { margin-top:16px; font-size:12.5px; color:var(--muted-fg); background:var(--surface-2); padding:11px 14px; border-radius:9px; border:1px solid var(--border); }
    @media (max-width:600px){ .grid2{ grid-template-columns:1fr; } .card{ padding:18px; } }
  `],
})
export class UploadComponent implements OnInit {
  title = ''; department = ''; content = '';
  busy = false; msg = ''; err = false; drag = false;
  docs: DocMeta[] = [];
  queue: { name: string; text: string; status: 'wait' | 'run' | 'ok' | 'err'; chunks?: number }[] = [];

  constructor(private api: PlantIQService, private auth: AuthService) {}
  get isAdmin() { return this.auth.user()?.role === 'admin'; }
  get dept() { return this.auth.user()?.dept || ''; }

  ngOnInit() { this.loadDocs(); }

  async loadDocs() {
    try { this.docs = (await firstValueFrom(this.api.listDocuments())) || []; } catch {}
  }

  onFiles(e: Event) { const fs = (e.target as HTMLInputElement).files; if (fs) this.enqueue(Array.from(fs)); }
  onDrop(e: DragEvent) { e.preventDefault(); this.drag = false; const fs = e.dataTransfer?.files; if (fs) this.enqueue(Array.from(fs)); }

  enqueue(files: File[]) {
    let pending = files.length;
    files.forEach((f) => {
      const r = new FileReader();
      r.onload = () => {
        this.queue.push({ name: f.name, text: String(r.result || ''), status: 'wait' });
        if (--pending === 0) this.runQueue();
      };
      r.readAsText(f);
    });
  }

  async runQueue() {
    this.msg = ''; this.err = false;
    for (const q of this.queue) {
      if (q.status !== 'wait') continue;
      q.status = 'run';
      try {
        const r: any = await firstValueFrom(this.api.postDocument(q.name.replace(/\.(txt|md)$/i, ''), this.department, q.text));
        q.status = 'ok'; q.chunks = r.added_chunks ?? 0;
      } catch { q.status = 'err'; }
    }
    await this.loadDocs();
  }

  async submitPaste() {
    this.busy = true; this.msg = ''; this.err = false;
    try {
      const r: any = await firstValueFrom(this.api.postDocument(this.title || 'untitled', this.department, this.content));
      this.msg = `Đã nạp! Tổng số đoạn trong kho: ${r.total_chunks ?? '?'}`;
      this.content = ''; this.title = ''; await this.loadDocs();
    } catch { this.err = true; this.msg = 'Lỗi nạp tài liệu — kiểm tra API/Engine.'; }
    this.busy = false;
  }

  async del(d: DocMeta) {
    if (!confirm(`Xóa tài liệu "${d.title}" khỏi kho tri thức?`)) return;
    try { await firstValueFrom(this.api.deleteDocument(d.source_path)); await this.loadDocs(); } catch {}
  }
}

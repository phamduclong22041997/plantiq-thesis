import { Component, OnInit } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { firstValueFrom } from 'rxjs';
import { AuthService, User } from '../services/auth.service';

@Component({
  selector: 'page-admin',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="page">
      <header class="topbar">
        <div><span class="eyebrow">PlantIQ · Quản trị</span><h2>Quản lý người dùng</h2>
          <span class="sub">Thêm / xóa tài khoản · đặt lại mật khẩu · phân phòng ban</span></div>
      </header>

      <div class="scroll">
        <div class="card">
          <h3 class="ct">Thêm người dùng</h3>
          <div class="form">
            <label class="field"><span>Tài khoản</span><input [(ngModel)]="nu.username" placeholder="vd: maintenance01" /></label>
            <label class="field"><span>Mật khẩu</span><input [(ngModel)]="nu.password" placeholder="••••••" /></label>
            <label class="field"><span>Họ tên</span><input [(ngModel)]="nu.name" placeholder="Nguyễn Văn A" /></label>
            <label class="field"><span>Phòng ban</span>
              <select [(ngModel)]="nu.dept"><option value="Production">Production</option><option value="QA">QA</option><option value="Maintenance">Maintenance</option><option value="IT">IT</option></select>
            </label>
            <label class="field"><span>Vai trò</span>
              <select [(ngModel)]="nu.role"><option value="user">Người dùng</option><option value="admin">Quản trị</option></select>
            </label>
            <button class="cta" (click)="add()" [disabled]="!nu.username || !nu.password">Thêm</button>
          </div>
          <div class="err" *ngIf="error">{{ error }}</div>
        </div>

        <div class="card">
          <div class="lhead"><h3 class="ct">Danh sách người dùng <span class="badge">{{ users.length }}</span></h3></div>
          <table>
            <thead><tr><th>Tài khoản</th><th>Họ tên</th><th>Phòng ban</th><th>Vai trò</th><th class="c">Thao tác</th></tr></thead>
            <tbody>
              <tr *ngFor="let u of users">
                <td class="mono">{{ u.username }}</td>
                <td>{{ u.name }}</td>
                <td><span class="dept">{{ u.dept || '—' }}</span></td>
                <td><span class="role" [class.admin]="u.role==='admin'">{{ u.role==='admin' ? 'Quản trị' : 'Người dùng' }}</span></td>
                <td class="c actions">
                  <button class="mini" (click)="resetPw(u)" title="Đặt lại mật khẩu">Đổi MK</button>
                  <button class="mini del" (click)="remove(u)" [disabled]="u.username===me" title="Xóa">Xóa</button>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
  `,
  styles: [`
    .page { min-height:100vh; }
    .topbar { padding:20px 32px; background:var(--surface); border-bottom:1px solid var(--border); }
    .topbar h2 { font-size:21px; } .topbar .sub { font-size:13px; color:var(--muted-fg); }
    .eyebrow { display:block; font-size:11px; font-weight:700; letter-spacing:.1em; text-transform:uppercase; color:var(--accent-600); margin-bottom:3px; }
    .scroll { padding:26px 32px; display:flex; flex-direction:column; gap:20px; max-width:900px; }
    .card { background:var(--surface); border:1px solid var(--border); border-radius:var(--r-lg); box-shadow:var(--sh-2); padding:26px; }
    .ct { font-size:16px; margin-bottom:18px; }
    .form { display:flex; flex-wrap:wrap; gap:14px; align-items:flex-end; }
    .field { display:flex; flex-direction:column; gap:6px; flex:1; min-width:150px; }
    .field span { font-size:12px; color:var(--fg-2); font-weight:600; }
    .field input, .field select { padding:10px 13px; border:1.5px solid var(--border-2); border-radius:10px; font-size:14px; background:var(--surface-2); color:var(--fg); font-family:var(--font); }
    .field input:focus, .field select:focus { outline:none; border-color:var(--accent); background:#fff; box-shadow:0 0 0 4px rgba(37,99,235,.1); }
    .cta { padding:11px 24px; height:42px; background:linear-gradient(135deg,var(--accent),var(--accent-600)); color:#fff; border:0; border-radius:10px; font-weight:600; box-shadow:var(--sh-1); transition:.2s; } .cta:hover:not(:disabled){ transform:translateY(-1px); box-shadow:var(--sh-accent); } .cta:disabled{ opacity:.4; }
    .err { margin-top:14px; background:#fef2f2; border:1px solid #fecaca; color:var(--danger); padding:10px 13px; border-radius:9px; font-size:13.5px; }
    .lhead .ct { margin:0; } .badge { display:inline-grid; place-items:center; min-width:22px; height:22px; padding:0 7px; margin-left:8px; background:var(--accent-soft); color:var(--accent-600); border-radius:11px; font-size:12px; font-weight:700; vertical-align:middle; }
    table { width:100%; border-collapse:collapse; }
    th { text-align:left; font-size:11.5px; text-transform:uppercase; letter-spacing:.05em; color:var(--muted-fg); font-weight:700; padding:0 12px 10px; border-bottom:1px solid var(--border); } th.c,td.c{ text-align:center; }
    td { padding:13px 12px; border-bottom:1px solid var(--border); font-size:14px; } tr:last-child td { border-bottom:0; }
    .mono { font-family:monospace; font-weight:600; color:var(--fg); }
    .dept { font-size:12px; background:var(--muted); color:var(--fg-2); padding:3px 10px; border-radius:7px; font-weight:600; }
    .role { font-size:12px; padding:3px 10px; border-radius:7px; font-weight:600; background:var(--muted); color:var(--fg-2); }
    .role.admin { background:#fef3c7; color:#92400e; }
    .actions { display:flex; gap:8px; justify-content:center; }
    .mini { padding:6px 12px; font-size:12.5px; font-weight:600; border:1px solid var(--border-2); border-radius:8px; background:var(--surface); color:var(--fg-2); transition:.15s; } .mini:hover { border-color:var(--accent); color:var(--accent); }
    .mini.del:hover:not(:disabled) { border-color:#fecaca; background:#fef2f2; color:var(--danger); } .mini:disabled { opacity:.35; }
  `],
})
export class AdminComponent implements OnInit {
  users: User[] = [];
  error = '';
  nu = { username: '', password: '', name: '', dept: 'Production', role: 'user' };
  get me() { return this.auth.user()?.username; }
  constructor(private auth: AuthService) {}

  ngOnInit() { this.load(); }
  async load() { try { this.users = (await firstValueFrom(this.auth.adminUsers())) || []; } catch {} }

  async add() {
    this.error = '';
    try {
      await firstValueFrom(this.auth.adminAddUser(this.nu));
      this.nu = { username: '', password: '', name: '', dept: 'Production', role: 'user' };
      await this.load();
    } catch (e: any) { this.error = e?.error?.ErrorMessages?.[0] || 'Không thêm được người dùng.'; }
  }
  async resetPw(u: User) {
    const p = prompt(`Mật khẩu mới cho "${u.username}":`);
    if (!p) return;
    try { await firstValueFrom(this.auth.adminResetPassword(u.username, p)); alert('Đã đổi mật khẩu.'); } catch {}
  }
  async remove(u: User) {
    if (!confirm(`Xóa tài khoản "${u.username}"?`)) return;
    try { await firstValueFrom(this.auth.adminDeleteUser(u.username)); await this.load(); } catch {}
  }
}

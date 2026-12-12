import { Component } from '@angular/core';
import { CommonModule } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Router } from '@angular/router';
import { AuthService } from '../services/auth.service';

@Component({
  selector: 'page-login',
  standalone: true,
  imports: [CommonModule, FormsModule],
  template: `
    <div class="wrap">
      <div class="card">
        <div class="head">
          <div class="logo-plate"><span class="wordmark">PlantIQ</span></div>
          <h1>PlantIQ</h1>
          <p>Factory Knowledge AI · Đăng nhập nội bộ</p>
        </div>

        <form (ngSubmit)="submit()">
          <label class="field"><span>Tài khoản</span>
            <input [(ngModel)]="username" name="u" placeholder="vd: long" autocomplete="username" autofocus />
          </label>
          <label class="field"><span>Mật khẩu</span>
            <input [(ngModel)]="password" name="p" type="password" placeholder="••••••••" autocomplete="current-password" />
          </label>

          <div class="err" *ngIf="error">{{ error }}</div>

          <button class="cta" type="submit" [disabled]="busy || !username || !password">
            {{ busy ? 'Đang đăng nhập…' : 'Đăng nhập' }}
          </button>
        </form>

        <!-- Đã gỡ gợi ý tài khoản/mật khẩu. Đây là hệ thống đang chạy thật, và
             ảnh chụp trang này nằm trong luận văn nộp thư viện trường: in sẵn
             mật khẩu lên màn hình đăng nhập là trao chìa khoá cho bất kỳ ai
             nhìn thấy, kể cả người ngoài công ty. -->
      </div>
      <p class="foot">© PlantIQ · On-premise · Dữ liệu không rời khỏi nhà máy</p>
    </div>
  `,
  styles: [`
    .wrap { min-height:100vh; display:flex; flex-direction:column; align-items:center; justify-content:center; gap:18px;
      background:radial-gradient(1200px 600px at 50% -10%, #16234a, var(--bg)); padding:24px; }
    .card { width:100%; max-width:400px; background:var(--surface); border:1px solid var(--border); border-radius:var(--r-xl); box-shadow:var(--sh-3); padding:34px 30px; }
    .head { text-align:center; margin-bottom:26px; }
    .logo-plate { display:inline-grid; place-items:center; background:#fff; border:1px solid var(--border); border-radius:14px; padding:10px 16px; box-shadow:var(--sh-1); }
    .wordmark { display:block; font-size:20px; font-weight:800; letter-spacing:.5px; color:#0F172A; white-space:nowrap; }
    .logo-plate img { height:26px; display:block; }
    .head h1 { font-size:26px; font-weight:800; margin-top:16px; letter-spacing:-.03em; }
    .head p { color:var(--muted-fg); font-size:13px; margin-top:4px; }
    form { display:flex; flex-direction:column; gap:15px; }
    .field { display:flex; flex-direction:column; gap:7px; }
    .field span { font-size:12.5px; font-weight:600; color:var(--fg-2); }
    .field input { padding:13px 15px; border:1.5px solid var(--border-2); border-radius:11px; font-size:15px; background:var(--surface-2); color:var(--fg); transition:.2s var(--ease); }
    .field input:focus { outline:none; border-color:var(--accent); background:#fff; box-shadow:0 0 0 4px rgba(37,99,235,.1); }
    .err { background:#fef2f2; border:1px solid #fecaca; color:var(--danger); padding:10px 13px; border-radius:10px; font-size:13.5px; }
    .cta { margin-top:4px; padding:14px; background:linear-gradient(135deg,var(--accent),var(--accent-600)); color:#fff; border:0; border-radius:12px; font-size:15.5px; font-weight:700; box-shadow:var(--sh-1); transition:.2s var(--ease); }
    .cta:hover:not(:disabled) { transform:translateY(-1px); box-shadow:var(--sh-accent); }
    .cta:disabled { opacity:.5; cursor:not-allowed; }
    .hint { margin-top:22px; padding-top:18px; border-top:1px solid var(--border); font-size:12.5px; color:var(--muted-fg); display:flex; flex-wrap:wrap; gap:8px; align-items:center; }
    .hint b { color:var(--fg-2); width:100%; margin-bottom:2px; }
    .hint span { background:var(--muted); padding:3px 10px; border-radius:7px; font-family:monospace; font-size:12px; color:var(--fg-2); }
    .foot { color:var(--muted-fg); font-size:12px; }
  `],
})
export class LoginComponent {
  username = ''; password = ''; busy = false; error = '';
  constructor(private auth: AuthService, private router: Router) {}

  submit() {
    this.busy = true; this.error = '';
    this.auth.login(this.username, this.password).subscribe({
      next: () => { this.busy = false; this.router.navigate(['/chat']); },
      error: (e) => { this.busy = false; this.error = e?.error?.ErrorMessages?.[0] || 'Đăng nhập thất bại. Kiểm tra kết nối.'; },
    });
  }
}

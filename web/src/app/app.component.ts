import { Component, OnInit, effect } from '@angular/core';
import { CommonModule } from '@angular/common';
import { RouterOutlet, RouterLink, RouterLinkActive, Router, NavigationEnd } from '@angular/router';
import { filter } from 'rxjs';
import { PlantIQService } from './services/plantiq.service';
import { AuthService } from './services/auth.service';
import { SessionService, SessionMeta } from './services/session.service';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [CommonModule, RouterOutlet, RouterLink, RouterLinkActive],
  template: `
    <!-- Trang login: không có sidebar -->
    <router-outlet *ngIf="bare"></router-outlet>

    <div class="shell" [class.collapsed]="collapsed" *ngIf="!bare">
      <aside class="sidebar">
        <button class="collapse-btn" (click)="toggle()" [title]="collapsed ? 'Mở rộng' : 'Thu gọn'">
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path [attr.d]="collapsed ? 'M9 6l6 6-6 6' : 'M15 6l-6 6 6 6'"/></svg>
        </button>
        <!-- Nhãn sản phẩm, KHÔNG dùng logo công ty: luận văn cam kết ẩn danh
             doanh nghiệp, nên giao diện lúc demo không được để lộ thương hiệu. -->
        <div class="brand"><div class="logo-plate"><span class="wordmark">PlantIQ</span></div></div>

        <button class="newchat" (click)="newChat()" title="Cuộc trò chuyện mới">
          <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 5v14M5 12h14"/></svg>
          <span>Cuộc trò chuyện mới</span>
        </button>

        <p class="nav-label">ĐIỀU HƯỚNG</p>
        <nav>
          <a routerLink="/chat" routerLinkActive="active" title="Trợ lý hỏi–đáp">
            <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>
            <span>Trợ lý hỏi–đáp</span>
          </a>
          <a routerLink="/upload" routerLinkActive="active" title="Tài liệu">
            <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M9 13h6M9 17h6"/></svg>
            <span>Tài liệu</span>
          </a>
          <a routerLink="/dashboard" routerLinkActive="active" title="Tổng quan">
            <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="3" width="7" height="9" rx="1"/><rect x="14" y="3" width="7" height="5" rx="1"/><rect x="14" y="12" width="7" height="9" rx="1"/><rect x="3" y="16" width="7" height="5" rx="1"/></svg>
            <span>Tổng quan</span>
          </a>
          <a routerLink="/data" routerLinkActive="active" title="Xem dữ liệu" *ngIf="auth.isAdmin()">
            <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14a9 3 0 0 0 18 0V5"/><path d="M3 12a9 3 0 0 0 18 0"/></svg>
            <span>Xem dữ liệu</span>
          </a>
          <a routerLink="/admin" routerLinkActive="active" title="Quản trị" *ngIf="auth.isAdmin()">
            <svg viewBox="0 0 24 24" width="19" height="19" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2l8 4v6c0 5-3.5 8-8 10-4.5-2-8-5-8-10V6z"/><path d="M9 12l2 2 4-4"/></svg>
            <span>Quản trị</span>
          </a>
        </nav>

        <p class="nav-label hist-label">LỊCH SỬ CỦA TÔI</p>
        <div class="history">
          <ng-container *ngFor="let g of groups()">
            <p class="hgroup">{{ g.label }}</p>
            <div class="hitem" *ngFor="let s of g.items" [class.active]="s.id===sess.activeId()" (click)="openSession(s.id)">
              <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/></svg>
              <span class="htitle">{{ s.title }}</span>
              <button class="del" (click)="del($event, s.id)" title="Xóa"><svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 6h18M8 6V4h8v2M19 6l-1 14H6L5 6"/></svg></button>
            </div>
          </ng-container>
          <p class="empty" *ngIf="!groups().length">Chưa có cuộc trò chuyện nào</p>
        </div>

        <div class="userbox">
          <div class="ava">{{ initials() }}</div>
          <div class="uinfo"><b>{{ auth.user()?.name }}</b><small>{{ auth.user()?.dept }}</small></div>
          <button class="logout" (click)="logout()" title="Đăng xuất">
            <svg viewBox="0 0 24 24" width="17" height="17" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/></svg>
          </button>
        </div>
      </aside>
      <main><router-outlet></router-outlet></main>
    </div>
  `,
  styles: [`
    :host { display:block; }
    .shell { display:flex; min-height:100vh; background:var(--bg); }
    .sidebar { width:280px; flex-shrink:0; position:relative; background:linear-gradient(180deg,#0F172A,#131f38); display:flex; flex-direction:column; padding:22px 14px 14px; gap:5px; }
    .sidebar::after { content:''; position:absolute; top:0; right:0; width:3px; height:100%; background:linear-gradient(180deg,var(--rb-red),var(--rb-yellow)); opacity:.9; }
    .collapse-btn { position:absolute; top:20px; right:-13px; z-index:5; width:26px; height:26px; display:grid; place-items:center; background:#1e293b; border:1px solid rgba(255,255,255,.14); border-radius:50%; color:#aeb9d4; box-shadow:0 2px 8px rgba(0,0,0,.3); transition:.2s var(--ease); }
    .collapse-btn:hover { background:var(--accent); border-color:var(--accent); color:#fff; }
    .brand { display:flex; justify-content:center; padding:2px 6px 14px; }
    .logo-plate { background:#fff; border-radius:12px; padding:9px 14px; box-shadow:0 4px 14px rgba(0,0,0,.28); }
    .logo-plate img { height:24px; display:block; }
    .wordmark { display:block; font-size:17px; font-weight:800; letter-spacing:.4px; line-height:24px; color:#0F172A; white-space:nowrap; }
    .shell.collapsed .wordmark { font-size:0; }
    .shell.collapsed .wordmark::first-letter { font-size:17px; }
    .newchat { display:flex; align-items:center; gap:10px; padding:11px 13px; margin-bottom:6px; border-radius:10px; background:linear-gradient(135deg,var(--accent),var(--accent-600)); color:#fff; border:0; font-size:14px; font-weight:600; box-shadow:var(--sh-1); transition:.2s var(--ease); }
    .newchat:hover { transform:translateY(-1px); box-shadow:var(--sh-accent); }
    .nav-label { font-size:10.5px; letter-spacing:.15em; color:#5d6f95; margin:8px 12px 5px; font-weight:700; white-space:nowrap; }
    .hist-label { margin-top:12px; }
    nav { display:flex; flex-direction:column; gap:3px; }
    nav a { display:flex; align-items:center; gap:12px; padding:10px 13px; border-radius:9px; color:#aeb9d4; text-decoration:none; font-size:14px; font-weight:500; transition:.2s var(--ease); white-space:nowrap; overflow:hidden; }
    nav a svg { flex-shrink:0; opacity:.9; }
    nav a:hover { background:rgba(255,255,255,.06); color:#e8edf7; }
    nav a.active { background:linear-gradient(90deg,rgba(37,99,235,.22),rgba(37,99,235,.08)); color:#fff; box-shadow:inset 0 0 0 1px rgba(96,138,240,.25); }
    nav a.active svg { color:#7ba3ff; opacity:1; }
    .history { flex:1; overflow-y:auto; display:flex; flex-direction:column; gap:2px; min-height:40px; }
    .hitem { display:flex; align-items:center; gap:9px; padding:9px 11px; border-radius:8px; color:#9aa8c9; cursor:pointer; font-size:13px; transition:.15s var(--ease); }
    .hitem svg { flex-shrink:0; opacity:.7; }
    .hitem:hover { background:rgba(255,255,255,.05); color:#dbe4f5; }
    .hitem.active { background:rgba(255,255,255,.09); color:#fff; }
    .htitle { flex:1; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; }
    .del { opacity:0; background:none; border:0; color:#8ea3d6; padding:2px; border-radius:5px; transition:.15s; }
    .hitem:hover .del { opacity:.7; } .del:hover { opacity:1 !important; color:var(--rb-red); background:rgba(255,255,255,.08); }
    .hgroup { font-size:10px; letter-spacing:.13em; color:#5d6f95; font-weight:700;
              margin:12px 12px 4px; text-transform:uppercase; }
    .hgroup:first-child { margin-top:2px; }
    .empty { color:#5d6f95; font-size:12px; padding:8px 11px; }
    .userbox { display:flex; align-items:center; gap:10px; padding:10px; margin-top:8px; border-radius:12px; background:rgba(255,255,255,.05); border:1px solid rgba(255,255,255,.09); }
    .ava { width:36px; height:36px; flex-shrink:0; border-radius:50%; display:grid; place-items:center; background:linear-gradient(135deg,var(--accent),var(--accent-600)); color:#fff; font-weight:700; font-size:14px; }
    .uinfo { flex:1; min-width:0; } .uinfo b { color:#fff; font-size:13.5px; display:block; white-space:nowrap; overflow:hidden; text-overflow:ellipsis; } .uinfo small { color:#8ea3d6; font-size:11.5px; }
    .logout { background:none; border:0; color:#8ea3d6; padding:6px; border-radius:8px; transition:.15s; } .logout:hover { color:var(--rb-red); background:rgba(255,255,255,.08); }
    main { flex:1; overflow:auto; min-width:0; }

    .shell.collapsed .sidebar { width:80px; padding:22px 12px 14px; }
    .shell.collapsed .brand { padding-bottom:12px; } .shell.collapsed .logo-plate { padding:7px 0 7px 7px; width:44px; overflow:hidden; } .shell.collapsed .logo-plate img { height:22px; max-width:none; }
    .shell.collapsed .newchat span, .shell.collapsed nav a span, .shell.collapsed .nav-label, .shell.collapsed .history, .shell.collapsed .uinfo { display:none; }
    .shell.collapsed .newchat { justify-content:center; } .shell.collapsed nav a { justify-content:center; }
    .shell.collapsed .userbox { justify-content:center; padding:8px; }
  `],
})
export class AppComponent implements OnInit {
  bare = true;            // true = ẩn sidebar (trang login)
  collapsed = false;
  constructor(public auth: AuthService, public sess: SessionService, private api: PlantIQService, private router: Router) {
    // Khi user đăng nhập/đăng xuất → nạp lại danh sách session
    effect(() => {
      if (this.auth.user()) this.sess.refresh().catch(() => {});
      else this.sess.clearLocal();
    });
  }

  ngOnInit() {
    try { this.collapsed = localStorage.getItem('plantiq_collapsed') === '1'; } catch {}
    const setBare = (url: string) => (this.bare = url.startsWith('/login') || !this.auth.isLoggedIn());
    setBare(this.router.url);
    this.router.events.pipe(filter((e) => e instanceof NavigationEnd))
      .subscribe((e: any) => setBare(e.urlAfterRedirects));
  }

  /** Lịch sử gom theo mốc thời gian, bỏ cuộc trò chuyện RỖNG.
   *
   *  Trước đây danh sách là một dãy dài những mục gần giống hệt nhau, xen
   *  lẫn hàng loạt "Cuộc trò chuyện mới" chưa hỏi gì — mỗi lần mở trang là
   *  sinh thêm một mục. Nhìn như lỗi, và che mất những cuộc thật sự có nội
   *  dung. Cuộc đang mở thì vẫn giữ, dù chưa có tin nhắn nào.
   */
  groups(): { label: string; items: SessionMeta[] }[] {
    const day = 86400000, now = Date.now();
    const buckets: { label: string; max: number; items: SessionMeta[] }[] = [
      { label: 'Hôm nay', max: day, items: [] },
      { label: '7 ngày qua', max: 7 * day, items: [] },
      { label: '30 ngày qua', max: 30 * day, items: [] },
      { label: 'Cũ hơn', max: Infinity, items: [] },
    ];
    for (const s of this.sess.sessions()) {
      if (!s.count && s.id !== this.sess.activeId()) continue;
      const age = now - new Date(s.updatedAt || s.createdAt).getTime();
      (buckets.find((b) => age < b.max) || buckets[3]).items.push(s);
    }
    return buckets.filter((b) => b.items.length).map(({ label, items }) => ({ label, items }));
  }

  initials() {
    const n = this.auth.user()?.name || '?';
    return n.split(' ').slice(-2).map((w) => w[0]).join('').toUpperCase();
  }
  toggle() { this.collapsed = !this.collapsed; try { localStorage.setItem('plantiq_collapsed', this.collapsed ? '1' : '0'); } catch {} }
  async newChat() { await this.sess.newSession(); this.router.navigate(['/chat']); }
  openSession(id: string) { this.sess.select(id); this.router.navigate(['/chat']); }
  async del(ev: Event, id: string) { ev.stopPropagation(); await this.sess.remove(id); }
  logout() { this.auth.logout(); this.router.navigate(['/login']); }
}

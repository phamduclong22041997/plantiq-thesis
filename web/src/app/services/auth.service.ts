import { Injectable, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable, tap } from 'rxjs';
import { apiBase } from './api-base';

export interface User { username: string; name: string; dept: string; role: string; }
interface LoginResp { token: string; user: User; }

const KEY_TOKEN = 'plantiq_token';
const KEY_USER = 'plantiq_user';

@Injectable({ providedIn: 'root' })
export class AuthService {
  readonly base = apiBase();
  user = signal<User | null>(this.readUser());

  constructor(private http: HttpClient) {}

  private readUser(): User | null {
    try { return JSON.parse(localStorage.getItem(KEY_USER) || 'null'); } catch { return null; }
  }
  token(): string | null { return localStorage.getItem(KEY_TOKEN); }
  isLoggedIn(): boolean { return !!this.token(); }

  login(username: string, password: string): Observable<LoginResp> {
    return this.http.post<LoginResp>(`${this.base}/auth/login`, { username, password }).pipe(
      tap((r) => {
        localStorage.setItem(KEY_TOKEN, r.token);
        localStorage.setItem(KEY_USER, JSON.stringify(r.user));
        this.user.set(r.user);
      }),
    );
  }

  logout() {
    localStorage.removeItem(KEY_TOKEN);
    localStorage.removeItem(KEY_USER);
    this.user.set(null);
  }

  isAdmin(): boolean { return this.user()?.role === 'admin'; }

  // --- Admin: quản lý user ---
  adminUsers(): Observable<User[]> { return this.http.get<User[]>(`${this.base}/admin/users`); }
  adminAddUser(u: { username: string; password: string; name: string; dept: string; role: string }): Observable<any> {
    return this.http.post(`${this.base}/admin/users`, u);
  }
  adminResetPassword(username: string, password: string): Observable<any> {
    return this.http.post(`${this.base}/admin/users/${username}/password`, { password });
  }
  adminDeleteUser(username: string): Observable<any> {
    return this.http.delete(`${this.base}/admin/users/${username}`);
  }
}

import { Injectable, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { firstValueFrom } from 'rxjs';
import { Source } from './plantiq.service';
import { apiBase } from './api-base';

export interface ChatMsg { role: 'user' | 'bot'; text: string; sources?: Source[]; }
export interface SessionMeta { id: string; title: string; createdAt: string; updatedAt: string; count: number; }
export interface Session { id: string; title: string; messages: ChatMsg[]; }

@Injectable({ providedIn: 'root' })
export class SessionService {
  private base = apiBase();
  sessions = signal<SessionMeta[]>([]);
  activeId = signal<string | null>(null);

  constructor(private http: HttpClient) {}

  async refresh() {
    this.sessions.set(await firstValueFrom(this.http.get<SessionMeta[]>(`${this.base}/sessions`)));
  }

  async newSession(): Promise<string> {
    const s = await firstValueFrom(this.http.post<Session>(`${this.base}/sessions`, {}));
    await this.refresh();
    this.activeId.set(s.id);
    return s.id;
  }

  select(id: string) { this.activeId.set(id); }

  async load(id: string): Promise<ChatMsg[]> {
    const s = await firstValueFrom(this.http.get<Session>(`${this.base}/sessions/${id}`));
    return s.messages || [];
  }

  async save(id: string, messages: ChatMsg[]) {
    await firstValueFrom(this.http.put(`${this.base}/sessions/${id}`, { messages }));
    await this.refresh();
  }

  async remove(id: string) {
    await firstValueFrom(this.http.delete(`${this.base}/sessions/${id}`));
    if (this.activeId() === id) this.activeId.set(null);
    await this.refresh();
  }

  clearLocal() { this.sessions.set([]); this.activeId.set(null); }
}

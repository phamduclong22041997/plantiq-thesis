import { Injectable } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { Observable } from 'rxjs';
import { apiBase } from './api-base';

export interface Source { n?: number; source_path?: string; title?: string; doc_name?: string; score?: number; doc_code?: string; version?: string; doc_type?: string; cached?: boolean; }
export interface AskResponse { answer: string; sources: Source[]; }
export interface Health { api: string; engine: any; }
export interface Turn { role: 'user' | 'bot'; content: string; }
export interface DocMeta { title: string; source_path: string; department: string; chunks: number; }

export interface DeptCoverage { dept: string; name: string; total: number; indexed: number; missing: number; pct: number; }
export interface MissingDoc { code: string; name: string; dept: string; dept_name: string; type: string; }
export interface PageImage { url: string; page: number; figures: number[]; }
export interface FiguresResult { ok: boolean; images: PageImage[]; total_pages?: number; reason?: string; }

export interface Overview {
  generated_at: string; chunks: number;
  register_total: number; indexed_docs: number; missing_docs: number; coverage_pct: number;
  by_department: DeptCoverage[];
  chunks_by_department: Record<string, number>;
  chunks_by_type: Record<string, number>;
  missing_sample: MissingDoc[]; missing_truncated: boolean;
  sync: { ok: boolean; files?: number; size_gb?: number; newest_doc?: string; reason?: string };
}

@Injectable({ providedIn: 'root' })
export class PlantIQService {
  readonly base = apiBase(); // Node BFF

  constructor(private http: HttpClient) {}

  health(): Observable<Health> {
    return this.http.get<Health>(`${this.base}/health`);
  }

  /** Đối soát index với sổ đăng ký ISO — chỉ admin xem được. */
  overview(missingLimit = 200): Observable<Overview> {
    return this.http.get<Overview>(`${this.base}/admin/overview?missing_limit=${missingLimit}`);
  }

  /** Ảnh TRANG GỐC của tài liệu (không sinh hình bằng AI). */
  figures(code: string, figs: number[], q = ''): Observable<FiguresResult> {
    const p = new URLSearchParams({ code, figs: figs.join(','), q });
    return this.http.get<FiguresResult>(`${this.base}/figures?${p}`);
  }

  sendFeedback(question: string, rating: 'up' | 'down', good_source = '', answer = ''): Observable<any> {
    return this.http.post(`${this.base}/feedback`, { question, rating, good_source, answer });
  }
  feedbackStats(): Observable<{ total: number; up: number; down: number; with_source: number }> {
    return this.http.get<any>(`${this.base}/feedback/stats`);
  }
  feedbackList(limit = 50): Observable<{ items: any[] }> {
    return this.http.get<any>(`${this.base}/feedback/list?limit=${limit}`);
  }
  browseChunks(q = '', offset = 0, limit = 30): Observable<{ total: number; chunks: any[] }> {
    const p = new URLSearchParams({ q, offset: String(offset), limit: String(limit) });
    return this.http.get<any>(`${this.base}/chunks?${p}`);
  }

  postDocument(title: string, department: string, text: string): Observable<any> {
    return this.http.post(`${this.base}/documents`, { title, department, text });
  }
  listDocuments(): Observable<DocMeta[]> {
    return this.http.get<DocMeta[]>(`${this.base}/documents`);
  }
  deleteDocument(source_path: string): Observable<any> {
    return this.http.request('delete', `${this.base}/documents`, { body: { source_path } });
  }

  getMode(): Observable<{ strict: boolean }> {
    return this.http.get<{ strict: boolean }>(`${this.base}/mode`);
  }
  setMode(strict: boolean): Observable<{ strict: boolean }> {
    return this.http.post<{ strict: boolean }>(`${this.base}/mode`, { strict });
  }

  ask(question: string, department?: string): Observable<AskResponse> {
    return this.http.post<AskResponse>(`${this.base}/ask`, { question, department });
  }

  /** Streaming: dòng đầu là JSON {sources} (kết bằng \f), sau đó là token text.
   *  onSources gọi 1 lần khi có nguồn; onToken gọi mỗi đoạn text. */
  async askStream(
    question: string,
    onToken: (t: string) => void,
    onSources?: (s: Source[]) => void,
    history?: Turn[],
    doc_types?: string[],
  ): Promise<void> {
    const token = localStorage.getItem('plantiq_token');
    const res = await fetch(`${this.base}/ask/stream`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
      body: JSON.stringify({ question, history, doc_types: doc_types?.length ? doc_types : undefined }),
    });
    if (!res.body) throw new Error('no stream');
    const reader = res.body.getReader();
    const dec = new TextDecoder();
    let headerDone = false;
    let buf = '';
    for (;;) {
      const { value, done } = await reader.read();
      if (done) break;
      const piece = dec.decode(value, { stream: true });
      if (!headerDone) {
        buf += piece;
        const i = buf.indexOf('\f');
        if (i === -1) continue;              // chưa đủ header
        const header = buf.slice(0, i);
        const rest = buf.slice(i + 1);
        headerDone = true;
        try { onSources?.(JSON.parse(header).sources ?? []); } catch {}
        if (rest) onToken(rest);
      } else {
        onToken(piece);
      }
    }
  }
}

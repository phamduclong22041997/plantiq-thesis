import { HttpInterceptorFn, HttpErrorResponse, HttpResponse } from '@angular/common/http';
import { inject } from '@angular/core';
import { Router } from '@angular/router';
import { catchError, map, throwError } from 'rxjs';
import { AuthService } from './auth.service';

// 1) Gắn Bearer token. 2) Bóc envelope RFT/WMS {Status,Data} → trả thẳng Data.
// 3) 401 → đăng xuất & về /login.
export const authInterceptor: HttpInterceptorFn = (req, next) => {
  const auth = inject(AuthService);
  const router = inject(Router);
  const token = auth.token();
  const authReq = token ? req.clone({ setHeaders: { Authorization: `Bearer ${token}` } }) : req;

  return next(authReq).pipe(
    map((event) => {
      if (event instanceof HttpResponse) {
        const b: any = event.body;
        if (b && typeof b === 'object' && 'Status' in b) {
          if (b.Status === false) {
            throw new HttpErrorResponse({ error: b, status: event.status, url: event.url || undefined });
          }
          return event.clone({ body: b.Data }); // bóc lấy Data
        }
      }
      return event;
    }),
    catchError((err: HttpErrorResponse) => {
      if (err.status === 401 && !req.url.includes('/auth/login')) {
        auth.logout();
        router.navigate(['/login']);
      }
      return throwError(() => err);
    }),
  );
};

// Base URL của Node BFF.
//  - Dev (ng serve :4200): gọi trực tiếp http://localhost:3000
//  - Prod (đóng gói nginx): same-origin '' → nginx reverse-proxy /auth,/ask,… sang api:3000
export function apiBase(): string {
  if (typeof window !== 'undefined' && window.location.port === '4200') {
    return 'http://localhost:3000';
  }
  return '';
}

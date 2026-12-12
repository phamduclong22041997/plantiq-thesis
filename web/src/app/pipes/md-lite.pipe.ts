import { Pipe, PipeTransform } from '@angular/core';
import { DomSanitizer, SafeHtml } from '@angular/platform-browser';

/**
 * Định dạng nhẹ cho câu trả lời của LLM: **đậm**, *nghiêng*, `mã`.
 *
 * AN TOÀN: nội dung do LLM sinh ra từ tài liệu OCR nên KHÔNG được tin cậy.
 * Vì vậy ta escape toàn bộ HTML TRƯỚC, rồi mới thay thế các dấu markdown
 * bằng thẻ do chính ta tạo ra → không thể chèn HTML/script từ tài liệu.
 */
@Pipe({ name: 'mdLite', standalone: true })
export class MdLitePipe implements PipeTransform {
  constructor(private sanitizer: DomSanitizer) {}

  transform(value: string | null | undefined): SafeHtml {
    if (!value) return '';
    const esc = value
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');

    const html = esc
      // Tiêu đề ### / ## / # — mô hình hay mở đầu bằng "### Trả lời:" và
      // nếu không xử lý thì dấu thăng hiện nguyên ra màn hình, nhìn rất thô.
      .replace(/^\s*#{1,6}\s+(.+)$/gm, '<b class="h">$1</b>')
      .replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')   // **đậm**
      .replace(/(^|[^*])\*([^*\n]+)\*/g, '$1<em>$2</em>')      // *nghiêng*
      .replace(/`([^`\n]+)`/g, '<code>$1</code>')              // `mã`
      // Gạch ngang phân cách --- cũng hay xuất hiện
      .replace(/^\s*(-{3,}|_{3,})\s*$/gm, '<hr>');

    return this.sanitizer.bypassSecurityTrustHtml(html);
  }
}

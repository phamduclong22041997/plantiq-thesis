// Envelope response chuẩn — theo convention RFT/WMS (OVTeam):
//   thành công: { Status: true,  Data: <payload> }
//   lỗi:        { Status: false, ErrorCode: <code>, ErrorMessages: [<msg>] }
//   danh sách (phân trang): { Status:true, TotalRecords, TotalPages, RecordsPerPage, PageIndex, Data }
export class ResponseServer {
  constructor() {
    this.Status = true;
    this.Data = null;
  }
  error(msg, code = 500) {
    this.Status = false;
    this.ErrorCode = code;
    this.ErrorMessages = typeof msg === "string" ? [msg] : msg;
    return this;
  }
  success(data) {
    this.Status = true;
    this.Data = data;
    return this;
  }
  list({ Data = [], TotalRecords, PageIndex = 1, RecordsPerPage }) {
    this.Status = true;
    this.Data = Data;
    this.TotalRecords = TotalRecords ?? Data.length;
    this.RecordsPerPage = RecordsPerPage ?? Data.length;
    this.PageIndex = PageIndex;
    this.TotalPages = this.RecordsPerPage ? Math.ceil(this.TotalRecords / this.RecordsPerPage) : 1;
    return this;
  }
}

// Helper ngắn gọn cho controller
export function ok(res, data) {
  return res.json(new ResponseServer().success(data));
}
export function okList(res, payload) {
  return res.json(new ResponseServer().list(payload));
}
export function fail(res, msg, code = 500) {
  return res.status(code).json(new ResponseServer().error(msg, code));
}

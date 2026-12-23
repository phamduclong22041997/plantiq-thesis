"""Mã tài liệu phải sạch: không nuốt đuôi tiếng Anh, không nhận cụm toàn chữ.

Các ca dưới đây lấy từ chính index sản xuất (4.736 đoạn), nơi 45 đoạn bị
gắn mã rác. Xem NOP_BAO_VE/ON_TAP/8_KET_QUA_CHAY_THU.md.
"""
import pytest
from ingestion.metadata import clean_doc_code

# (đầu vào, kỳ vọng)
JUNK = [
    ("ENG-VIE", ""),            # 17 đoạn — nhãn song ngữ, không phải mã
    ("CT-TTG", ""),             # 10 đoạn
    ("THU", ""),                #  2 đoạn
    ("LON/", ""),               #  1 đoạn
    ("CNV", ""),                #  1 đoạn
    ("CORRECTIVE", ""),         #  1 đoạn
    ("PHI", ""),                #  1 đoạn
]
TRUNCATE = [
    ("FR-MR-46-OPERATING", "FR-MR-46"),   # 3 đoạn
    ("FR-MR-46-MANAGE",    "FR-MR-46"),   # 2 đoạn
    ("FR-MR-46-USING",     "FR-MR-46"),   # 2 đoạn
    ("FR-AC-15-MINUTES",   "FR-AC-15"),
    ("FR-AC-22-ASSET",     "FR-AC-22"),
    ("FR-AC-23-DAMAGE",    "FR-AC-23"),
    ("FR-AC-24-ASSET",     "FR-AC-24"),
]
VALID = [
    "SP-IT-01", "SP-QA-05", "SP-EH-08", "QM-MR-07", "FR-MR-02",
    "WI-MX-10", "JD-IT-03", "SD-FE-04", "SSOP-QA-01", "MR-02",
]

@pytest.mark.parametrize("raw,want", JUNK)
def test_loai_bo_cum_toan_chu(raw, want):
    assert clean_doc_code(raw) == want

@pytest.mark.parametrize("raw,want", TRUNCATE)
def test_cat_duoi_tieng_anh(raw, want):
    assert clean_doc_code(raw) == want

@pytest.mark.parametrize("code", VALID)
def test_khong_dung_den_ma_hop_le(code):
    assert clean_doc_code(code) == code

def test_chuan_hoa_hoa_thuong_va_dau_thua():
    assert clean_doc_code(" sp-it-01 ") == "SP-IT-01"
    assert clean_doc_code("(SP-IT-01)") == "SP-IT-01"
    assert clean_doc_code("") == ""
    assert clean_doc_code(None) == ""

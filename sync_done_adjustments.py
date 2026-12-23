import os
import re
import sys
import time
import requests
from datetime import datetime, timezone, timedelta
from bs4 import BeautifulSoup

# ==============================================================================
# KONFIGURASI SUPABASE 1 & JEZPRO
# ==============================================================================
SUPABASE_URL_1 = os.environ.get(
    "SUPABASE_URL_1",
    os.environ.get("SUPABASE_URL", "https://fanzsmghhbefhhaicrok.supabase.co")
)
SUPABASE_KEY_1 = os.environ.get(
    "SUPABASE_KEY_1",
    os.environ.get(
        "SUPABASE_KEY",
        "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImZhbnpzbWdoaGJlZmhoYWljcm9rIiwicm9sZSI6ImFub24iLCJpYXQiOjE3ODgxNTQzNDgsImV4cCI6MjEwMzczMDM0OH0.brCSOO9nHAUK8CxDWPperpJ--_NA_nwy5cO9OqGv3I0"
    )
)

HEADERS_SB_1 = {
    "apikey": SUPABASE_KEY_1,
    "Authorization": f"Bearer {SUPABASE_KEY_1}",
    "Content-Type": "application/json",
    "Prefer": "resolution=merge-duplicates"
}

JEZPRO_EMAIL = os.environ.get("JEZPRO_EMAIL", "fajarbintang786@jez.co.id")
JEZPRO_PASSWORD = os.environ.get("JEZPRO_PASSWORD", "131199")
WIB = timezone(timedelta(hours=7))

# Rentang data: 3 bulan ke belakang (90 hari)
LOOKBACK_DAYS = 90
# Interval sync otomatis: tiap 1 jam (3600 detik)
SYNC_INTERVAL_SECONDS = 3600

BRANCH_MAP = {
    "JEZ SURABAYA": 3,
    "JEZ KEDIRI": 5,
    "JEZ MALANG": 2,
    "JEZ JEMBER": 40,
    "JEZ SIDOARJO": 8,
    "JEZ SEMARANG": 53,
    "HUB JAKARTA": 55,
    "ONLINE HUB SURABAYA": 30,
    "ONLINE HUB MALANG": 20,
}

INVALID_PERSON_TOKENS = {"", "-", "--", "NONE", "NAN", "NULL", "N/A"}
PENDING_OR_CANCEL_KEYWORDS = (
    "CANCEL", "BATAL", "REJECT", "MENUNGGU", "PENDING", "DRAFT", "PROGRESS", "NEED", "WAITING"
)
DONE_STATUS_KEYWORDS = ("DONE", "SELESAI", "FINISH", "COMPLET", "SUDAH", "EXECUT", "SUCCESS", "APPROV")

# ==============================================================================
# HELPER
# ==============================================================================
def strip_html(val) -> str:
    if val is None:
        return ""
    s = str(val)
    if "<" in s:
        s = re.sub(r"<[^>]+>", "", s)
    return " ".join(s.split()).strip()

def safe_int(val, default=0) -> int:
    try:
        if val is None:
            return default
        if isinstance(val, (int, float)):
            return int(round(val))
        s = strip_html(str(val)).replace("Rp", "").strip()
        if not s:
            return default
        if "," in s and "." in s:
            s = s.replace(".", "").replace(",", ".")
        elif "," in s:
            s = s.replace(",", ".")
        elif re.match(r"^-?\d{1,3}(\.\d{3})+$", s):
            s = s.replace(".", "")
        return int(round(float(s)))
    except Exception:
        digits = re.findall(r"-?\d+", strip_html(str(val)))
        return int(digits[0]) if digits else default

def is_valid_person(val: str) -> bool:
    up = strip_html(val).upper()
    if up in INVALID_PERSON_TOKENS:
        return False
    if any(kw in up for kw in PENDING_OR_CANCEL_KEYWORDS):
        return False
    return True

def is_done_status(status_val: str) -> bool:
    up = strip_html(status_val).upper()
    if not up:
        return False
    if any(kw in up for kw in PENDING_OR_CANCEL_KEYWORDS):
        return False
    return any(kw in up for kw in DONE_STATUS_KEYWORDS)

def is_cc_note(note_val: str) -> bool:
    up = strip_html(note_val).upper()
    return ("PARTIAL" in up) or ("CYCLE COUNT" in up)

def parse_jezpro_dt(dt_str: str):
    s = strip_html(dt_str)
    if not s:
        return None
    for fmt in ("%d/%m/%Y %H:%M:%S", "%d-%m-%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(s[:19], fmt)
        except Exception:
            pass
    return None

# ==============================================================================
# LOGIN JEZPRO
# ==============================================================================
def create_jezpro_session():
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/120.0.0.0 Safari/537.36"
    })
    print(f"🔐 [{datetime.now(WIB).strftime('%H:%M:%S')}] Login ke Jezpro ({JEZPRO_EMAIL})...")
    res = session.get("https://jezpro.id/", timeout=20)
    soup = BeautifulSoup(res.text, "html.parser")
    token_tag = soup.find("input", {"name": "_token"})
    if not token_tag:
        raise Exception("Gagal mendapatkan CSRF Token Jezpro!")

    session.post("https://jezpro.id/user_login", data={
        "_token": token_tag["value"],
        "u_email": JEZPRO_EMAIL,
        "password": JEZPRO_PASSWORD
    }, timeout=20)
    session.get("https://jezpro.id/mass_adjustment", timeout=15)
    session.get("https://jezpro.id/adjustment", timeout=15)
    print("✅ Berhasil login Jezpro!")
    return session

def relogin_jezpro(session) -> bool:
    try:
        res = session.get("https://jezpro.id/", timeout=20)
        soup = BeautifulSoup(res.text, "html.parser")
        token_tag = soup.find("input", {"name": "_token"})
        if not token_tag:
            return False
        session.post("https://jezpro.id/user_login", data={
            "_token": token_tag["value"],
            "u_email": JEZPRO_EMAIL,
            "password": JEZPRO_PASSWORD
        }, timeout=20)
        session.get("https://jezpro.id/mass_adjustment", timeout=15)
        session.get("https://jezpro.id/adjustment", timeout=15)
        return True
    except Exception:
        return False

# ==============================================================================
# 1. MULTIPLE ADJUSTMENT (3 BULAN TERAKHIR, DONE, APPROVAL & EKSEKUTOR ADA, NOTE PARTIAL/CC)
# ==============================================================================
def fetch_done_mass_adjustments(session):
    print("⏳ [1/2] Menarik Multiple Adjustment (3 bulan, DONE, Approval & Eksekutor ada, Note PARTIAL/CYCLE COUNT)...")
    url_ma = "https://jezpro.id/mass_adjustment_datatables"
    headers = {
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": "https://jezpro.id/mass_adjustment"
    }

    now_wib = datetime.now(WIB).replace(tzinfo=None)
    now_iso = datetime.now(WIB).isoformat()
    cutoff_dt = now_wib - timedelta(days=LOOKBACK_DAYS)
    hard_stop_dt = cutoff_dt - timedelta(days=7)

    raw_adjustments = []
    start_row = 0
    batch_size = 500
    total_expected = 999999
    old_streak = 0

    while start_row < total_expected:
        params = {
            "draw": "1",
            "columns[0][data]": "DT_RowIndex", "columns[0][name]": "id",
            "columns[1][data]": "ma_code_show", "columns[1][name]": "ma_code",
            "columns[2][data]": "st_name", "columns[2][name]": "st_name",
            "columns[3][data]": "u_name", "columns[3][name]": "u_name",
            "columns[4][data]": "approve", "columns[4][name]": "",
            "columns[5][data]": "executor", "columns[5][name]": "",
            "columns[6][data]": "editor", "columns[6][name]": "",
            "columns[7][data]": "note", "columns[7][name]": "",
            "columns[8][data]": "ma_proof_file", "columns[8][name]": "",
            "columns[9][data]": "tipe", "columns[9][name]": "",
            "columns[10][data]": "created_at", "columns[10][name]": "",
            "columns[11][data]": "updated_at", "columns[11][name]": "",
            "columns[12][data]": "ma_status", "columns[12][name]": "",
            "columns[13][data]": "action", "columns[13][name]": "",
            "order[0][column]": "0", "order[0][dir]": "desc",
            "start": str(start_row), "length": str(batch_size), "search": "", "st_id": ""
        }

        try:
            res = session.get(url_ma, params=params, headers=headers, timeout=30)
            if res.status_code in [401, 419] or "login" in res.url:
                if relogin_jezpro(session):
                    res = session.get(url_ma, params=params, headers=headers, timeout=30)
            if res.status_code != 200:
                break

            data_json = res.json()
            chunk = data_json.get("data", [])
            if not chunk:
                break

            total_expected = data_json.get("recordsTotal", total_expected)
            raw_adjustments.extend(chunk)
            start_row += len(chunk)

            # Hentikan paging jika sudah konsisten melewati batas 3 bulan
            for r_chk in chunk:
                dt_chk = parse_jezpro_dt(r_chk.get("created_at") or "")
                if dt_chk and dt_chk < hard_stop_dt:
                    old_streak += 1
                else:
                    old_streak = 0
            if old_streak >= 50:
                break
        except Exception as e:
            print(f"   ⚠️ Error paging MADJ: {e}")
            break

    done_headers = []
    done_items = []
    seen_ma_ids = set()

    for row in raw_adjustments:
        status_raw = strip_html(row.get("ma_status") or "")
        approve_raw = strip_html(row.get("approve") or "")
        executor_raw = strip_html(row.get("executor") or "")
        note_raw = strip_html(row.get("note") or "")

        # 1. Wajib 3 bulan terakhir
        tgl_str = strip_html(row.get("created_at") or "")
        dt_ma = parse_jezpro_dt(tgl_str)
        if dt_ma and dt_ma < cutoff_dt:
            continue

        # 2. Wajib DONE, Approval ada, Eksekutor ada, dan Note hanya PARTIAL / CYCLE COUNT
        if not is_done_status(status_raw):
            continue
        if not (is_valid_person(approve_raw) and is_valid_person(executor_raw)):
            continue
        if not is_cc_note(note_raw):
            continue

        raw_code = str(row.get("ma_code_show") or row.get("ma_code") or "")
        m_code = re.search(r"MADJ\d+", raw_code)
        ma_code = m_code.group(0) if m_code else strip_html(raw_code)

        ma_id_val = safe_int(row.get("id"))
        if not ma_id_val:
            m_id = re.search(r"detail[/?](\d+)|ma_id=(\d+)", str(row.get("action") or ""))
            ma_id_val = int(m_id.group(1) or m_id.group(2)) if m_id else 0
        if not ma_id_val and ma_code:
            ma_id_val = abs(hash(ma_code)) % (10**10)
        if not ma_id_val or ma_id_val in seen_ma_ids:
            continue
        seen_ma_ids.add(ma_id_val)

        done_headers.append({
            "ma_id": ma_id_val,
            "ma_code": ma_code,
            "store_name": strip_html(row.get("st_name") or "-"),
            "u_name": strip_html(row.get("u_name") or "-"),
            "approve": approve_raw,
            "executor": executor_raw,
            "editor": strip_html(row.get("editor") or "-"),
            "note": note_raw,
            "tipe": strip_html(row.get("tipe") or "-"),
            "created_at": tgl_str or now_iso,
            "updated_at": strip_html(row.get("updated_at") or ""),
            "ma_status": status_raw.upper(),
            "status_category": "DONE",
            "synced_at": now_iso
        })

        # Tarik detail item MADJ
        start_item = 0
        chunk_sz = 250
        url_detail = "https://jezpro.id/mass_adjustment_detail_datatables"
        while True:
            params_det = {
                "draw": "1",
                "columns[0][data]": "DT_RowIndex", "columns[0][name]": "id",
                "columns[1][data]": "pl_code", "columns[1][name]": "pl_code",
                "columns[2][data]": "br_name", "columns[2][name]": "br_name",
                "columns[3][data]": "ps_barcode", "columns[3][name]": "ps_barcode",
                "columns[4][data]": "p_name", "columns[4][name]": "p_name",
                "columns[5][data]": "p_color", "columns[5][name]": "p_color",
                "columns[6][data]": "sz_name", "columns[6][name]": "sz_name",
                "columns[7][data]": "psc_name", "columns[7][name]": "psc_name",
                "columns[8][data]": "purchase", "columns[8][name]": "purchase",
                "columns[9][data]": "sell", "columns[9][name]": "sell",
                "columns[10][data]": "qty_export", "columns[10][name]": "qty_export",
                "columns[11][data]": "qty_so", "columns[11][name]": "qty_so",
                "columns[12][data]": "mad_type", "columns[12][name]": "mad_type",
                "columns[13][data]": "mad_diff", "columns[13][name]": "mad_diff",
                "order[0][column]": "0", "order[0][dir]": "desc",
                "start": str(start_item), "length": str(chunk_sz), "search": "",
                "ma_id": str(ma_id_val)
            }
            try:
                res_det = session.get(url_detail, params=params_det, headers=headers, timeout=25)
                if res_det.status_code != 200:
                    break
                data_det = res_det.json()
                raw_items = data_det.get("data", [])
                if not raw_items:
                    break

                for it in raw_items:
                    done_items.append({
                        "ma_id": ma_id_val,
                        "bin_code": strip_html(it.get("pl_code") or "-"),
                        "brand": strip_html(it.get("br_name") or "-"),
                        "barcode_sku": strip_html(it.get("ps_barcode") or "-"),
                        "article_name": strip_html(it.get("p_name") or "-"),
                        "color": strip_html(it.get("p_color") or "-"),
                        "size_variant": strip_html(it.get("sz_name") or "-"),
                        "sub_category": strip_html(it.get("psc_name") or "-"),
                        "cogs_price": safe_int(it.get("purchase")),
                        "sell_price": safe_int(it.get("sell")),
                        "qty_system": safe_int(it.get("qty_export")),
                        "qty_so": safe_int(it.get("qty_so")),
                        "diff_qty": safe_int(it.get("mad_diff")),
                        "adj_type": strip_html(it.get("mad_type") or "-"),
                        "synced_at": now_iso
                    })

                total_rec = data_det.get("recordsTotal", 0)
                start_item += len(raw_items)
                if (total_rec > 0 and start_item >= total_rec) or len(raw_items) < chunk_sz:
                    break
                time.sleep(0.03)
            except Exception:
                break

    print(f"   ✅ MADJ DONE (PARTIAL/CC): {len(done_headers)} dokumen & {len(done_items)} item.")
    return done_headers, done_items

# ==============================================================================
# 2. SINGLE ADJUSTMENT (3 BULAN TERAKHIR, DONE, APPROVAL & EKSEKUTOR ADA, NOTE PARTIAL/CC)
# ==============================================================================
def fetch_done_single_adjustments(session):
    print("⏳ [2/2] Menarik Single Adjustment (3 bulan, DONE, Approval & Eksekutor ada, Note PARTIAL/CYCLE COUNT)...")
    url_single = "https://jezpro.id/adjustment_history_datatables"
    headers = {
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": "https://jezpro.id/adjustment"
    }

    now_wib = datetime.now(WIB)
    now_iso = now_wib.isoformat()
    cutoff_dt = now_wib.replace(tzinfo=None) - timedelta(days=LOOKBACK_DAYS)
    start_date_str = cutoff_dt.strftime("%Y-%m-%d")
    today_str = now_wib.strftime("%Y-%m-%d")
    date_range = f"{start_date_str}|{today_str}"

    done_single = []
    seen_ids = set()

    for branch_name, st_id in BRANCH_MAP.items():
        start_row = 0
        batch_size = 500
        total_expected = 999999

        while start_row < total_expected:
            params = {
                "draw": "1",
                "columns[0][data]": "DT_RowIndex", "columns[0][name]": "ba_id",
                "columns[1][data]": "ba_code", "columns[1][name]": "ba_code",
                "columns[2][data]": "st_name", "columns[2][name]": "st_name",
                "columns[3][data]": "pl_code", "columns[3][name]": "pl_code",
                "columns[4][data]": "u_name", "columns[4][name]": "u_name",
                "columns[5][data]": "ba_approve", "columns[5][name]": "ba_approve",
                "columns[6][data]": "ba_executor", "columns[6][name]": "ba_executor",
                "columns[7][data]": "br_name", "columns[7][name]": "br_name",
                "columns[8][data]": "p_name", "columns[8][name]": "p_name",
                "columns[9][data]": "ps_barcode", "columns[9][name]": "ps_barcode",
                "columns[10][data]": "p_color", "columns[10][name]": "p_color",
                "columns[11][data]": "sz_name", "columns[11][name]": "sz_name",
                "columns[12][data]": "cogs", "columns[12][name]": "cogs",
                "columns[13][data]": "ba_updated_at", "columns[13][name]": "ba_updated_at",
                "columns[14][data]": "ba_old_qty", "columns[14][name]": "ba_old_qty",
                "columns[15][data]": "ba_new_qty", "columns[15][name]": "ba_new_qty",
                "columns[16][data]": "adjust", "columns[16][name]": "adjust",
                "columns[17][data]": "ba_note", "columns[17][name]": "ba_note",
                "columns[18][data]": "ba_proof_file", "columns[18][name]": "ba_proof_file",
                "columns[19][data]": "ba_status", "columns[19][name]": "ba_status",
                "order[0][column]": "0", "order[0][dir]": "desc",
                "start": str(start_row), "length": str(batch_size),
                "search": "", "st_id": str(st_id), "adjustment_date": date_range, "status": ""
            }

            try:
                res = session.get(url_single, params=params, headers=headers, timeout=30)
                if res.status_code in [401, 419] or "login" in res.url:
                    if relogin_jezpro(session):
                        res = session.get(url_single, params=params, headers=headers, timeout=30)
                if res.status_code != 200:
                    break
                data_json = res.json()
                chunk = data_json.get("data", [])
                if not chunk:
                    break

                total_expected = data_json.get("recordsTotal", total_expected)
                start_row += len(chunk)

                for idx, row in enumerate(chunk):
                    status_raw = strip_html(row.get("ba_status") or "")
                    approve_raw = strip_html(row.get("ba_approve") or "")
                    executor_raw = strip_html(row.get("ba_executor") or "")
                    note_raw = strip_html(row.get("ba_note") or "")
                    upd_raw = strip_html(row.get("ba_updated_at") or "")

                    # 1. Wajib 3 bulan terakhir
                    dt_sa = parse_jezpro_dt(upd_raw)
                    if dt_sa and dt_sa < cutoff_dt:
                        continue

                    # 2. Wajib DONE, Approval ada, Eksekutor ada, dan Note hanya PARTIAL / CYCLE COUNT
                    if not is_done_status(status_raw):
                        continue
                    if not (is_valid_person(approve_raw) and is_valid_person(executor_raw)):
                        continue
                    if not is_cc_note(note_raw):
                        continue

                    raw_code = strip_html(row.get("ba_code") or "-")
                    ba_id_val = safe_int(row.get("ba_id") or row.get("id"))
                    if not ba_id_val:
                        ba_id_val = abs(hash(f"{raw_code}_{st_id}_{start_row}_{idx}")) % (10**10)
                    if ba_id_val in seen_ids:
                        continue
                    seen_ids.add(ba_id_val)

                    done_single.append({
                        "id": ba_id_val,
                        "ba_code": raw_code,
                        "store_name": strip_html(row.get("st_name") or branch_name),
                        "bin_code": strip_html(row.get("pl_code") or "-"),
                        "creator": strip_html(row.get("u_name") or "-"),
                        "approval": approve_raw,
                        "executor": executor_raw,
                        "brand": strip_html(row.get("br_name") or "-"),
                        "article_name": strip_html(row.get("p_name") or "-"),
                        "barcode_sku": strip_html(row.get("ps_barcode") or "-"),
                        "color": strip_html(row.get("p_color") or "-"),
                        "size_variant": strip_html(row.get("sz_name") or "-"),
                        "cogs": safe_int(row.get("cogs")),
                        "old_qty": safe_int(row.get("ba_old_qty")),
                        "new_qty": safe_int(row.get("ba_new_qty")),
                        "adjust_qty": safe_int(row.get("adjust")),
                        "note": note_raw,
                        "proof_file": strip_html(row.get("ba_proof_file") or "-"),
                        "status": status_raw.upper(),
                        "updated_at": upd_raw,
                        "synced_at": now_iso
                    })
            except Exception as e:
                print(f"   ⚠️ Error Single Adj ({branch_name}): {e}")
                break

    print(f"   ✅ Single Adj DONE (PARTIAL/CC): {len(done_single)} baris.")
    return done_single

# ==============================================================================
# 3. PUSH KE TABEL BARU SUPABASE 1
# ==============================================================================
def push_done_adjustments_to_supabase(ma_headers, ma_items, single_items):
    print("🚀 Mengunggah data DONE Adjustment (PARTIAL / CYCLE COUNT) ke Supabase 1...")

    requests.delete(f"{SUPABASE_URL_1}/rest/v1/jezpro_done_adjustment_items?id=gt.0", headers=HEADERS_SB_1, timeout=30)
    r_del_h = requests.delete(f"{SUPABASE_URL_1}/rest/v1/jezpro_done_adjustment_headers?ma_id=gt.0", headers=HEADERS_SB_1, timeout=30)
    if r_del_h.status_code not in (200, 204):
        print(f"   ⚠️ Delete MADJ Headers status {r_del_h.status_code}: {r_del_h.text}")

    for i in range(0, len(ma_headers), 200):
        r = requests.post(f"{SUPABASE_URL_1}/rest/v1/jezpro_done_adjustment_headers", json=ma_headers[i:i + 200], headers=HEADERS_SB_1, timeout=30)
        if r.status_code not in (200, 201, 204):
            print(f"   ❌ Insert MADJ Headers error ({r.status_code}): {r.text}")

    for i in range(0, len(ma_items), 200):
        r = requests.post(f"{SUPABASE_URL_1}/rest/v1/jezpro_done_adjustment_items", json=ma_items[i:i + 200], headers=HEADERS_SB_1, timeout=30)
        if r.status_code not in (200, 201, 204):
            print(f"   ❌ Insert MADJ Items error ({r.status_code}): {r.text}")

    r_del_s = requests.delete(f"{SUPABASE_URL_1}/rest/v1/jezpro_done_single_adjustments?id=gt.0", headers=HEADERS_SB_1, timeout=30)
    if r_del_s.status_code not in (200, 204):
        print(f"   ⚠️ Delete Single Adj status {r_del_s.status_code}: {r_del_s.text}")

    for i in range(0, len(single_items), 200):
        r = requests.post(f"{SUPABASE_URL_1}/rest/v1/jezpro_done_single_adjustments", json=single_items[i:i + 200], headers=HEADERS_SB_1, timeout=30)
        if r.status_code not in (200, 201, 204):
            print(f"   ❌ Insert Single Adj error ({r.status_code}): {r.text}")

    print(f"✅ Selesai! MADJ Headers: {len(ma_headers)} | MADJ Items: {len(ma_items)} | Single Adj: {len(single_items)}\n")

def run_once():
    session = create_jezpro_session()
    ma_h, ma_i = fetch_done_mass_adjustments(session)
    sng = fetch_done_single_adjustments(session)
    push_done_adjustments_to_supabase(ma_h, ma_i, sng)

if __name__ == "__main__":
    if "--once" in sys.argv:
        run_once()
    else:
        print(f"🚀 SYNC DONE ADJUSTMENTS (3 Bulan Terakhir | PARTIAL & CYCLE COUNT | Tiap {SYNC_INTERVAL_SECONDS // 60} Menit)")
        session = create_jezpro_session()
        while True:
            try:
                ma_h, ma_i = fetch_done_mass_adjustments(session)
                sng = fetch_done_single_adjustments(session)
                push_done_adjustments_to_supabase(ma_h, ma_i, sng)
            except Exception as e:
                print(f"❌ Error sync done adjustments: {e}")
            time.sleep(SYNC_INTERVAL_SECONDS)
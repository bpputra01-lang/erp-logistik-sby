import os
import re
import time
import requests
from datetime import datetime, timezone, timedelta
from bs4 import BeautifulSoup

# ==============================================================================
# 🔑 KONFIGURASI & KREDENSIAL
# ==============================================================================
SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://fanzsmghhbefhhaicrok.supabase.co")
SUPABASE_KEY = os.environ.get(
    "SUPABASE_KEY",
    "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImZhbnpzbWdoaGJlZmhoYWljcm9rIiwicm9sZSI6ImFub24iLCJpYXQiOjE3ODgxNTQzNDgsImV4cCI6MjEwMzczMDM0OH0.brCSOO9nHAUK8CxDWPperpJ--_NA_nwy5cO9OqGv3I0"
)

JEZPRO_EMAIL = os.environ.get("JEZPRO_EMAIL", "fajarbintang786@jez.co.id")
JEZPRO_PASSWORD = os.environ.get("JEZPRO_PASSWORD", "131199")

WIB = timezone(timedelta(hours=7))

HEADERS_SB = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {SUPABASE_KEY}",
    "Content-Type": "application/json",
    "Prefer": "resolution=merge-duplicates"
}


# ==============================================================================
# HELPER PEMBERSIH DATA
# ==============================================================================
def strip_html(val):
    if val is None:
        return ""
    s = str(val)
    if "<" in s:
        s = re.sub(r"<[^>]+>", "", s)
    return " ".join(s.split()).strip()


def safe_int(val, default=0):
    try:
        if val is None:
            return default
        if isinstance(val, (int, float)):
            return int(round(val))
        s = strip_html(val).replace("Rp", "").strip()
        if not s or s.lower() in ["nan", "none", "null", "-"]:
            return default
        if "," in s and "." in s:
            s = s.replace(".", "").replace(",", ".")
        elif "," in s:
            s = s.replace(",", ".")
        elif s.count(".") >= 1:
            parts = s.split(".")
            if all(len(p) == 3 for p in parts[1:]):
                s = "".join(parts)
        return int(round(float(s)))
    except Exception:
        digits = re.findall(r"-?\d+", strip_html(val))
        return int(digits[0]) if digits else default


def clean_sku_key(sku):
    if not sku:
        return ""
    s = strip_html(sku).upper()
    if s.endswith(".0"):
        s = s[:-2]
    return s if s not in ["-", "NAN", "NONE", "NULL", ""] else ""


# ==============================================================================
# AUTENTIKASI JEZPRO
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

    session.post(
        "https://jezpro.id/user_login",
        data={
            "_token": token_tag["value"],
            "u_email": JEZPRO_EMAIL,
            "password": JEZPRO_PASSWORD,
        },
        timeout=20,
    )
    session.get("https://jezpro.id/approval_penerimaan", timeout=20)
    print("✅ Berhasil login & inisialisasi halaman approval_penerimaan!")
    return session


def relogin_jezpro(session):
    try:
        print(f"🔄 [{datetime.now(WIB).strftime('%H:%M:%S')}] Sesi habis, login ulang ke Jezpro...")
        res = session.get("https://jezpro.id/", timeout=20)
        soup = BeautifulSoup(res.text, "html.parser")
        token_tag = soup.find("input", {"name": "_token"})
        if not token_tag:
            return False

        session.post(
            "https://jezpro.id/user_login",
            data={
                "_token": token_tag["value"],
                "u_email": JEZPRO_EMAIL,
                "password": JEZPRO_PASSWORD,
            },
            timeout=20,
        )
        session.get("https://jezpro.id/approval_penerimaan", timeout=20)
        print("✅ Berhasil login ulang ke Jezpro!")
        return True
    except Exception as e:
        print(f"❌ Gagal login ulang: {e}")
        return False


# ==============================================================================
# PARSER TANGGAL APPROVAL & SCRAPER PO
# ==============================================================================
def extract_po_approval_date(row):
    """
    Mengambil tanggal approval dari baris /ap_datatables.
    Mengembalikan "" jika blank atau "-".
    """
    # 1. Cek status_approval dulu (jika ada tanggal angka atau tanggal nama bulan seperti '29 Nov 2026')
    status_txt = strip_html(row.get("status_approval")).strip()
    if status_txt and status_txt != "-":
        m_dt = re.search(
            r"(\d{2,4}[-/]\d{2}[-/]\d{2,4}(?:\s+\d{2}:\d{2}(?::\d{2})?)?|"
            r"\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}(?:\s+\d{2}:\d{2}(?::\d{2})?)?|"
            r"\d{1,2}-[A-Za-z]{3,9}-\d{4}(?:\s+\d{2}:\d{2}(?::\d{2})?)?)",
            status_txt,
        )
        if m_dt:
            return m_dt.group(1)

    # 2. Cek stock_in_at
    val_stock_in = strip_html(row.get("stock_in_at")).strip()
    if val_stock_in and val_stock_in.lower() not in ["-", "null", "none", "nan", "0000-00-00", "0000-00-00 00:00:00"]:
        return val_stock_in

    return ""


def fetch_po_detail_items(session, po_id, poads_invoice, header_info, today_str, now_wib):
    """Mengambil rincian barang (SKU, Qty, Harga, dll.) dari /apd_datatables."""
    url_apd = "https://jezpro.id/apd_datatables"
    headers_apd = {
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": "https://jezpro.id/approval_penerimaan",
    }

    items = []
    start_row = 0
    batch_size = 250
    draw_count = 1
    total_expected = 999999

    while start_row < total_expected:
        params = {
            "draw": str(draw_count),
            "columns[0][data]": "DT_RowIndex", "columns[0][name]": "po_id", "columns[0][searchable]": "false", "columns[0][orderable]": "true",
            "columns[1][data]": "created_at_show", "columns[1][name]": "created_at", "columns[1][searchable]": "true", "columns[1][orderable]": "true",
            "columns[2][data]": "poads_invoice", "columns[2][name]": "poads_invoice", "columns[2][searchable]": "true", "columns[2][orderable]": "true",
            "columns[3][data]": "ps_barcode", "columns[3][name]": "ps_barcode", "columns[3][searchable]": "true", "columns[3][orderable]": "true",
            "columns[4][data]": "br_name", "columns[4][name]": "br_name", "columns[4][searchable]": "true", "columns[4][orderable]": "true",
            "columns[5][data]": "p_name", "columns[5][name]": "p_name", "columns[5][searchable]": "true", "columns[5][orderable]": "true",
            "columns[6][data]": "p_color", "columns[6][name]": "p_color", "columns[6][searchable]": "true", "columns[6][orderable]": "true",
            "columns[7][data]": "sz_name", "columns[7][name]": "sz_name", "columns[7][searchable]": "true", "columns[7][orderable]": "true",
            "columns[8][data]": "stkt_name", "columns[8][name]": "stkt_name", "columns[8][searchable]": "true", "columns[8][orderable]": "true",
            "columns[9][data]": "poads_qty", "columns[9][name]": "poads_qty", "columns[9][searchable]": "true", "columns[9][orderable]": "true",
            "columns[10][data]": "pls_qty_current", "columns[10][name]": "pls_qty_current", "columns[10][searchable]": "true", "columns[10][orderable]": "true",
            "columns[11][data]": "current_price_tag", "columns[11][name]": "current_price_tag", "columns[11][searchable]": "true", "columns[11][orderable]": "true",
            "columns[12][data]": "poads_price_tag", "columns[12][name]": "poads_price_tag", "columns[12][searchable]": "true", "columns[12][orderable]": "true",
            "columns[13][data]": "poads_purchase_price", "columns[13][name]": "poads_purchase_price", "columns[13][searchable]": "true", "columns[13][orderable]": "true",
            "columns[14][data]": "", "columns[14][name]": "shipping_contribution_simulation", "columns[14][searchable]": "true", "columns[14][orderable]": "true",
            "columns[15][data]": "poads_total_price", "columns[15][name]": "poads_total_price", "columns[15][searchable]": "true", "columns[15][orderable]": "true",
            "columns[16][data]": "", "columns[16][name]": "total_receive_shipping_simulation", "columns[16][searchable]": "true", "columns[16][orderable]": "true",
            "columns[17][data]": "delete", "columns[17][name]": "poads_total_price", "columns[17][searchable]": "true", "columns[17][orderable]": "true",
            "order[0][column]": "0", "order[0][dir]": "desc",
            "start": str(start_row), "length": str(batch_size),
            "search[value]": "", "search[regex]": "false",
            "po_id": str(po_id),
            "poads_invoice": poads_invoice,
            "_": int(time.time() * 1000),
        }

        try:
            res = session.get(url_apd, params=params, headers=headers_apd, timeout=30)
            if res.status_code in [401, 419] or "login" in res.url:
                if relogin_jezpro(session):
                    res = session.get(url_apd, params=params, headers=headers_apd, timeout=30)

            if res.status_code != 200:
                print(f"   ⚠️ [PO DETAIL] HTTP {res.status_code} untuk PO {po_id} ({poads_invoice})")
                break

            j_data = res.json()
            chunk = j_data.get("data", [])
            if not chunk:
                break

            total_expected = safe_int(j_data.get("recordsFiltered") or j_data.get("recordsTotal"), 0)

            for it in chunk:
                items.append({
                    "po_id": int(po_id),
                    "poads_invoice": poads_invoice,
                    "po_invoice": header_info["po_invoice"],
                    "store_name": header_info["store_name"],
                    "supplier_name": header_info["supplier_name"],
                    "approval_date": header_info["approval_date"],
                    "created_at_item": strip_html(it.get("created_at_show") or it.get("created_at")) or "-",
                    "barcode_sku": clean_sku_key(it.get("ps_barcode")),
                    "brand": strip_html(it.get("br_name")) or "-",
                    "article_name": strip_html(it.get("p_name")) or "-",
                    "color": strip_html(it.get("p_color")) or "-",
                    "size_variant": strip_html(it.get("sz_name")) or "-",
                    "stock_type": strip_html(it.get("stkt_name")) or "-",
                    "qty_po": safe_int(it.get("poads_qty"), 0),
                    "qty_current": safe_int(it.get("pls_qty_current"), 0),
                    "current_price_tag": safe_int(it.get("current_price_tag"), 0),
                    "po_price_tag": safe_int(it.get("poads_price_tag"), 0),
                    "purchase_price": safe_int(it.get("poads_purchase_price"), 0),
                    "total_price": safe_int(it.get("poads_total_price"), 0),
                    "sync_date": today_str,
                    "synced_at": now_wib.isoformat(),
                })

            start_row += len(chunk)
            draw_count += 1
            if (total_expected > 0 and start_row >= total_expected) or len(chunk) < batch_size:
                break
            time.sleep(0.05)
        except Exception as e:
            print(f"   ⚠️ [PO DETAIL] Error PO {po_id} ({poads_invoice}): {e}")
            break

    return items


def run_po_approval_scraper(session):
    now_wib = datetime.now(WIB)
    today_str = now_wib.strftime("%Y-%m-%d")
    date_param = f"{today_str}|{today_str}"  # Range hari ini saja

    print(f"\n📥 [{now_wib.strftime('%H:%M:%S')}] Memulai scraping PO Approval (Range: {date_param})...")

    try:
        chk = session.get("https://jezpro.id/approval_penerimaan", timeout=20)
        if chk.status_code in [401, 419] or "login" in chk.url:
            relogin_jezpro(session)
    except Exception:
        relogin_jezpro(session)

    url_ap = "https://jezpro.id/ap_datatables"
    headers_ap = {
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": "https://jezpro.id/approval_penerimaan",
    }

    raw_po_rows = []
    start_row = 0
    batch_size = 500
    draw_count = 1
    total_expected = 999999

    while start_row < total_expected:
        params = {
            "draw": str(draw_count),
            "columns[0][data]": "DT_RowIndex", "columns[0][name]": "id", "columns[0][searchable]": "false", "columns[0][orderable]": "true",
            "columns[1][data]": "st_name", "columns[1][name]": "st_name", "columns[1][searchable]": "true", "columns[1][orderable]": "true",
            "columns[2][data]": "po_invoice", "columns[2][name]": "po_invoice", "columns[2][searchable]": "true", "columns[2][orderable]": "true",
            "columns[3][data]": "ps_name", "columns[3][name]": "ps_name", "columns[3][searchable]": "true", "columns[3][orderable]": "true",
            "columns[4][data]": "poads_invoice_show", "columns[4][name]": "poads_invoice", "columns[4][searchable]": "true", "columns[4][orderable]": "true",
            "columns[5][data]": "invoice_date_show", "columns[5][name]": "invoice_date", "columns[5][searchable]": "true", "columns[5][orderable]": "true",
            "columns[6][data]": "arrived_at", "columns[6][name]": "arrived_at", "columns[6][searchable]": "true", "columns[6][orderable]": "true",
            "columns[7][data]": "receive_date_show", "columns[7][name]": "received_date", "columns[7][searchable]": "true", "columns[7][orderable]": "true",
            "columns[8][data]": "u_name", "columns[8][name]": "u_name", "columns[8][searchable]": "true", "columns[8][orderable]": "true",
            "columns[9][data]": "stock_in_at", "columns[9][name]": "stock_in_at", "columns[9][searchable]": "true", "columns[9][orderable]": "true",
            "columns[10][data]": "status_approval", "columns[10][name]": "status_approval", "columns[10][searchable]": "true", "columns[10][orderable]": "false",
            "order[0][column]": "0", "order[0][dir]": "desc",
            "start": str(start_row), "length": str(batch_size),
            "search": "",
            "filter_status": "",
            "filter_cabang": "",
            "filter_dispute": "",
            "filter_status_dispute": "",
            "date": date_param,
            "_": int(time.time() * 1000),
        }

        try:
            res = session.get(url_ap, params=params, headers=headers_ap, timeout=30)
            if res.status_code in [401, 419] or "login" in res.url:
                if relogin_jezpro(session):
                    res = session.get(url_ap, params=params, headers=headers_ap, timeout=30)

            if res.status_code != 200:
                print(f"   ⚠️ Gagal tarik header PO (HTTP {res.status_code})")
                break

            j_data = res.json()
            chunk = j_data.get("data", [])
            if not chunk:
                break

            total_expected = safe_int(j_data.get("recordsFiltered") or j_data.get("recordsTotal"), 0)
            raw_po_rows.extend(chunk)
            start_row += len(chunk)
            draw_count += 1
            if (total_expected > 0 and start_row >= total_expected) or len(chunk) < batch_size:
                break
            time.sleep(0.05)
        except Exception as e:
            print(f"   ⚠️ Error request ap_datatables: {e}")
            break

    print(f"   -> Total baris mentah hari ini: {len(raw_po_rows)}")
    if raw_po_rows:
        print(f"   🔎 [DEBUG KEYS] {list(raw_po_rows[0].keys())}")

    po_headers = []
    po_items = []
    seen_po_keys = set()

    for row in raw_po_rows:
        # Filter wajib: tanggal approval TIDAK blank dan TIDAK "-"
        approval_date_val = extract_po_approval_date(row)
        if not approval_date_val or approval_date_val == "-":
            continue

    for idx, row in enumerate(raw_po_rows, start=1):
        print(
            f"   [ROW #{idx}] PO={row.get('po_invoice')} | ADS={row.get('poads_invoice')} | "
            f"u_id_approve={row.get('u_id_approve')} | stock_in_at={repr(row.get('stock_in_at'))} | "
            f"status_approval={repr(strip_html(row.get('status_approval')))}"
        )

        status_approval_txt = strip_html(row.get("status_approval")).strip()
        if any(x in status_approval_txt.upper() for x in ["WAITING", "MENUNGGU", "PENDING", "BELUM", "REJECT", "CANCEL", "BATAL"]):
            continue

        poads_inv = strip_html(row.get("poads_invoice") or row.get("poads_invoice_show")).strip()
        po_id_val = safe_int(row.get("po_id") or row.get("id"), 0)
        if not po_id_val:
            raw_html_inv = str(row.get("poads_invoice_show") or row.get("status_approval") or "")
            m_id = re.search(r"po_id=(\d+)|\((\d+),", raw_html_inv)
            if m_id:
                po_id_val = int(m_id.group(1) or m_id.group(2))

        if not po_id_val or not poads_inv or poads_inv == "-":
            continue

        key_pair = (po_id_val, poads_inv)
        if key_pair in seen_po_keys:
            continue
        seen_po_keys.add(key_pair)

        header_rec = {
            "po_id": int(po_id_val),
            "poads_invoice": poads_inv,
            "po_invoice": strip_html(row.get("po_invoice")) or "-",
            "store_name": strip_html(row.get("st_name")) or "-",
            "supplier_name": strip_html(row.get("ps_name")) or "-",
            "invoice_date": strip_html(row.get("invoice_date_show") or row.get("invoice_date")) or "-",
            "arrived_at": strip_html(row.get("arrived_at")) or "-",
            "received_date": strip_html(row.get("receive_date_show") or row.get("received_date")) or "-",
            "pic_name": strip_html(row.get("u_name")) or "-",
            "stock_in_at": strip_html(row.get("stock_in_at")) or "-",
            "approval_date": approval_date_val,
            "status_approval": status_approval_txt or "-",
            "sync_date": today_str,
            "synced_at": now_wib.isoformat(),
        }
        po_headers.append(header_rec)

        detail_list = fetch_po_detail_items(session, po_id_val, poads_inv, header_rec, today_str, now_wib)
        po_items.extend(detail_list)
        time.sleep(0.05)

    # Simpan ke Supabase (bersihkan data sync_date hari ini agar tidak duplikat)
    try:
        requests.delete(f"{SUPABASE_URL}/rest/v1/jezpro_po_headers?sync_date=eq.{today_str}", headers=HEADERS_SB, timeout=20)
        requests.delete(f"{SUPABASE_URL}/rest/v1/jezpro_po_items?sync_date=eq.{today_str}", headers=HEADERS_SB, timeout=20)
    except Exception as e:
        print(f"   ⚠️ Gagal bersihkan data lama hari ini: {e}")

    if po_headers:
        for i in range(0, len(po_headers), 200):
            r_h = requests.post(f"{SUPABASE_URL}/rest/v1/jezpro_po_headers", json=po_headers[i:i + 200], headers=HEADERS_SB, timeout=60)
            if r_h.status_code not in [200, 201, 204]:
                print(f"   ❌ Gagal insert headers ({r_h.status_code}): {r_h.text}")

    if po_items:
        for i in range(0, len(po_items), 200):
            r_i = requests.post(f"{SUPABASE_URL}/rest/v1/jezpro_po_items", json=po_items[i:i + 200], headers=HEADERS_SB, timeout=60)
            if r_i.status_code not in [200, 201, 204]:
                print(f"   ❌ Gagal insert items ({r_i.status_code}): {r_i.text}")

    print(f"✅ [{datetime.now(WIB).strftime('%H:%M:%S')}] Selesai! {len(po_headers)} Header Approved & {len(po_items)} Detail Item disimpan ke Supabase.\n")


# ==============================================================================
# MAIN LOOP: SCRAPING AWAL LANGSUNG JALAN, SELANJUTNYA TIAP PUKUL 22:30 WIB
# ==============================================================================
if __name__ == "__main__":
    print("=" * 75)
    print("🚀 STANDALONE SCRAPER: PO APPROVAL JEZPRO -> SUPABASE")
    print("=" * 75)

    jez_session = create_jezpro_session()
    last_scheduled_run_date = ""
    last_standby_log = 0

    # 1. Eksekusi awal langsung saat script pertama kali dijalankan
    startup_wib = datetime.now(WIB)
    print("⚡ Menjalankan scraping awal (initial run)...")
    try:
        run_po_approval_scraper(jez_session)
        # Jika kebetulan dijalankan pas pukul 22:30, tandai agar tidak dobel di menit yang sama
        if startup_wib.hour == 22 and startup_wib.minute == 30:
            last_scheduled_run_date = startup_wib.strftime("%Y-%m-%d")
    except Exception as e:
        print(f"❌ [INITIAL RUN Error]: {e}")

    # 2. Masuk mode standby menunggu jadwal pukul 22:30 WIB
    while True:
        now_wib = datetime.now(WIB)
        today_str = now_wib.strftime("%Y-%m-%d")
        curr_ts = time.time()

        if now_wib.hour == 22 and now_wib.minute == 30 and last_scheduled_run_date != today_str:
            try:
                run_po_approval_scraper(jez_session)
                last_scheduled_run_date = today_str
            except Exception as e:
                print(f"❌ [PO SCRAPER Error]: {e}")

        if curr_ts - last_standby_log >= 600:
            print(f"💤 [{now_wib.strftime('%H:%M:%S')}] Standby menunggu jadwal berikutnya pukul 22:30 WIB (Terakhir jadwal 22:30: {last_scheduled_run_date or 'Belum'}).")
            last_standby_log = curr_ts

        time.sleep(15)
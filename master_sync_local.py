import os
import io
import re
import time
import threading
import requests
import pandas as pd
from datetime import datetime, timezone, timedelta
from bs4 import BeautifulSoup

# ==============================================================================
# 🔑 KREDENSIAL & KONFIGURASI PUSAT
# ==============================================================================
# SUPABASE 1 (INSTOCK DAILY, MULTIPLE ADJUSTMENT, SINGLE ADJUSTMENT)
SUPABASE_URL_1 = os.environ.get("SUPABASE_URL_1", os.environ.get("SUPABASE_URL", "https://fanzsmghhbefhhaicrok.supabase.co"))
SUPABASE_KEY_1 = os.environ.get("SUPABASE_KEY_1", os.environ.get("SUPABASE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImZhbnpzbWdoaGJlZmhoYWljcm9rIiwicm9sZSI6ImFub24iLCJpYXQiOjE3ODgxNTQzNDgsImV4cCI6MjEwMzczMDM0OH0.brCSOO9nHAUK8CxDWPperpJ--_NA_nwy5cO9OqGv3I0"))

HEADERS_SB_1 = {
    "apikey": SUPABASE_KEY_1,
    "Authorization": f"Bearer {SUPABASE_KEY_1}",
    "Content-Type": "application/json",
    "Prefer": "resolution=merge-duplicates"
}

# SUPABASE 2 (MASTER STOCK CACHE 9 CABANG)
SUPABASE_URL_2 = os.environ.get("SUPABASE_URL_2", "https://gncydccmitxwbxcsywlp.supabase.co")
SUPABASE_KEY_2 = os.environ.get("SUPABASE_KEY_2", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImduY3lkY2NtaXR4d2J4Y3N5d2xwIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTYxNzgzNzAsImV4cCI6MjExMTc1NDM3MH0.5E_N-LRc1hbXW2pY132emiSQi3ZAoJZWwpqreEKumzk")

HEADERS_SB_2 = {
    "apikey": SUPABASE_KEY_2,
    "Authorization": f"Bearer {SUPABASE_KEY_2}",
    "Content-Type": "application/json",
    "Prefer": "resolution=merge-duplicates"
}

JEZPRO_EMAIL = os.environ.get("JEZPRO_EMAIL", "fajarbintang786@jez.co.id")
JEZPRO_PASSWORD = os.environ.get("JEZPRO_PASSWORD", "131199")

STORE_ID_SURABAYA = 3
BRANCH_SURABAYA = "JEZ SURABAYA"
WIB = timezone(timedelta(hours=7))

BRANCH_MAP = {
    "JEZ SURABAYA": {"st_id": 3, "db_id": "SURABAYA_LATEST"},
    "JEZ KEDIRI": {"st_id": 5, "db_id": "KEDIRI_LATEST"},
    "JEZ MALANG": {"st_id": 2, "db_id": "MALANG_LATEST"},
    "JEZ JEMBER": {"st_id": 40, "db_id": "JEMBER_LATEST"},
    "JEZ SIDOARJO": {"st_id": 8, "db_id": "SIDOARJO_LATEST"},
    "JEZ SEMARANG": {"st_id": 53, "db_id": "SEMARANG_LATEST"},
    "HUB JAKARTA": {"st_id": 55, "db_id": "JAKARTA_LATEST"},
    "ONLINE HUB SURABAYA": {"st_id": 30, "db_id": "ONL_SBY_LATEST"},
    "ONLINE HUB MALANG": {"st_id": 20, "db_id": "ONL_MLG_LATEST"},
}

SESSION_LOCK = threading.Lock()
_LAST_RELOGIN_TS = 0.0

# ==============================================================================
# HELPER PEMBERSIH & PARSER UNIVERSAL
# ==============================================================================
def strip_html(val):
    if not val:
        return ""
    s = str(val)
    if "<" in s:
        s = re.sub(r'<[^>]+>', '', s)
    return s.strip()

def clean_bin(val):
    txt = strip_html(val)
    return txt.replace('[', '').replace(']', '').strip().upper()

def safe_int(val, default=0):
    try:
        if pd.isna(val) or val is None:
            return default
        if isinstance(val, (int, float)):
            return int(round(val))
        s = strip_html(str(val)).replace("Rp", "").strip()
        if "," in s and "." in s:
            s = s.replace(".", "").replace(",", ".")
        elif "," in s:
            s = s.replace(",", ".")
        return int(round(float(s)))
    except Exception:
        digits = re.findall(r'-?\d+', strip_html(str(val)))
        return int(digits[0]) if digits else default

def safe_int_val(val, default=0):
    return safe_int(val, default)

def clean_sku_key(sku):
    if not sku:
        return ""
    s = str(sku).strip().upper()
    if s.endswith('.0'):
        s = s[:-2]
    return s if s not in ["-", "NAN", "NONE", "NULL", ""] else ""

def clean_article_name(raw_text):
    if not raw_text:
        return "-"
    t = strip_html(raw_text)
    t = re.sub(r'\b(WAITING OFFLINE|WAITING|REFUND|JEZ SURABAYA|Jml\s*:\s*\d+)\b', '', t, flags=re.IGNORECASE)
    return " ".join(t.split()).strip() or "-"

def parse_wib_datetime(dt_str):
    if not dt_str:
        return None
    clean_str = strip_html(dt_str).strip()
    for fmt in ("%d/%m/%Y %H:%M:%S", "%d-%m-%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(clean_str[:19], fmt).replace(tzinfo=WIB)
        except Exception:
            pass
    try:
        return datetime.fromisoformat(clean_str.replace('Z', '+00:00')).astimezone(WIB)
    except Exception:
        return None

def get_next_supabase_id():
    try:
        url = f"{SUPABASE_URL_1}/rest/v1/jezpro_instock_daily?select=id&order=id.desc&limit=1"
        res = requests.get(url, headers=HEADERS_SB_1, timeout=10)
        if res.status_code == 200 and res.json():
            max_id = res.json()[0].get("id")
            if max_id is not None:
                return int(max_id) + 1
    except Exception:
        pass
    return int(time.time() * 1000) % 2147483640

# ==============================================================================
# AUTENTIKASI KE JEZPRO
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
    print("✅ Berhasil login Jezpro!")

    # Inisialisasi route yang digunakan
    session.get("https://jezpro.id/setup_lokasi_stok_v2", timeout=15)
    session.get("https://jezpro.id/mass_adjustment", timeout=15)
    session.get("https://jezpro.id/adjustment", timeout=15)
    session.get("https://jezpro.id/stock_tracking", timeout=15)
    return session

def relogin_jezpro(session):
    global _LAST_RELOGIN_TS
    with SESSION_LOCK:
        # Cegah relogin ganda jika thread lain baru saja relogin < 10 detik lalu
        if time.time() - _LAST_RELOGIN_TS < 10:
            return True
        try:
            print(f"🔄 [{datetime.now(WIB).strftime('%H:%M:%S')}] Sesi habis (401/419), login ulang ke Jezpro...")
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

            session.get("https://jezpro.id/setup_lokasi_stok_v2", timeout=15)
            session.get("https://jezpro.id/mass_adjustment", timeout=15)
            session.get("https://jezpro.id/adjustment", timeout=15)
            session.get("https://jezpro.id/stock_tracking", timeout=15)
            _LAST_RELOGIN_TS = time.time()
            print("✅ Berhasil login ulang ke Jezpro!")
            return True
        except Exception as e:
            print(f"❌ Gagal login ulang: {e}")
            return False

# ==============================================================================
# MODUL 1: INSTOCK DAILY SURABAYA (BACKGROUND THREAD) -> SUPABASE 1
# ==============================================================================
def run_module_instock_daily(session):
    now_wib = datetime.now(WIB)
    today_str = now_wib.strftime("%Y-%m-%d")
    date_param = f"{today_str}|{today_str}"

    print(f"⚡ [{now_wib.strftime('%H:%M:%S')}] [INSTOCK SBY] Memeriksa pergerakan stok harian Surabaya...")

    try:
        cleanup_url = f"{SUPABASE_URL_1}/rest/v1/jezpro_instock_daily?sync_date=lt.{today_str}"
        requests.delete(cleanup_url, headers=HEADERS_SB_1, timeout=10)
    except Exception:
        pass

    url_stk = "https://jezpro.id/stock_tracking_datatables"
    params = {
        "draw": "1", "start": "0", "length": "2000",
        "st_id": str(STORE_ID_SURABAYA), "date": date_param,
        "status": "",
        "_": int(time.time() * 1000)
    }
    headers_req = {
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": "https://jezpro.id/stock_tracking"
    }

    try:
        res = session.get(url_stk, params=params, headers=headers_req, timeout=25)
        if res.status_code in [401, 419] or "login" in res.url:
            if relogin_jezpro(session):
                res = session.get(url_stk, params=params, headers=headers_req, timeout=25)

        if res.status_code != 200:
            print(f"   ⚠️ [INSTOCK SBY] Respons Jezpro bukan 200 (Code: {res.status_code})")
            return
        raw_data = res.json().get("data", [])
    except Exception as e:
        print(f"   ⚠️ [INSTOCK SBY] Gagal request datatables: {e}")
        return

    raw_tracking_items = []
    for item in raw_data:
        sku = ""
        for k in ["ps_barcode", "barcode", "sku", "2"]:
            if isinstance(item, dict) and item.get(k):
                sku = clean_sku_key(item[k])
                break
            elif isinstance(item, list) and len(item) > 2:
                sku = clean_sku_key(item[2])
                break
        if not sku:
            continue

        raw_time = ""
        for k in ["datetime", "plst_created", "1"]:
            if isinstance(item, dict) and item.get(k):
                raw_time = strip_html(item[k])
                break
            elif isinstance(item, list) and len(item) > 1:
                raw_time = strip_html(item[1])
                break

        dt_wib = parse_wib_datetime(raw_time)

        loc_bin = ""
        for k in ["product_location", "pl_code", "7"]:
            if isinstance(item, dict) and item.get(k):
                loc_bin = clean_bin(item[k])
                break
            elif isinstance(item, list) and len(item) > 7:
                loc_bin = clean_bin(item[7])
                break
        loc_bin = loc_bin if loc_bin else "STAGING INBOUND"

        status_val = ""
        for k in ["status", "plst_status", "8"]:
            if isinstance(item, dict) and item.get(k):
                status_val = strip_html(item[k]).upper()
                break
            elif isinstance(item, list) and len(item) > 8:
                status_val = strip_html(item[8]).upper()
                break

        full_row_text = " ".join([str(v) for v in (item.values() if isinstance(item, dict) else item) if v]).upper()
        text_no_bin = full_row_text.replace(loc_bin, "")

        if status_val:
            is_instock = ("INSTOCK" in status_val and "WAITING" not in status_val) or (status_val == "INSTOCK")
            is_waiting = ("WAITING" in status_val) and not is_instock
        else:
            is_instock = ("INSTOCK" in text_no_bin and "WAITING" not in text_no_bin)
            is_waiting = ("WAITING" in text_no_bin) and not is_instock

        if not (is_instock or is_waiting):
            continue

        art_name = ""
        for k in ["article", "p_name", "3"]:
            if isinstance(item, dict) and item.get(k):
                art_name = clean_article_name(item[k])
                if art_name != "-":
                    break

        qty_val = 1
        for k in ["qty", "6"]:
            if isinstance(item, dict) and item.get(k):
                qty_val = safe_int_val(item[k], 1)
                break

        raw_tracking_items.append({
            "sku": sku, "article": art_name, "qty": qty_val,
            "location": loc_bin, "is_instock": is_instock, "is_waiting": is_waiting,
            "raw_time": raw_time, "dt_wib": dt_wib
        })

    grouped_tracking = {}
    for it in raw_tracking_items:
        st_type = "INSTOCK" if it["is_instock"] else "WAITING"
        group_key = (it["sku"], it["location"], st_type)

        if group_key not in grouped_tracking:
            grouped_tracking[group_key] = dict(it)
        else:
            grouped_tracking[group_key]["qty"] += it["qty"]
            if grouped_tracking[group_key]["article"] in ["-", ""] and it["article"] not in ["-", ""]:
                grouped_tracking[group_key]["article"] = it["article"]
            if it["dt_wib"] and (grouped_tracking[group_key]["dt_wib"] is None or it["dt_wib"] > grouped_tracking[group_key]["dt_wib"]):
                grouped_tracking[group_key]["dt_wib"] = it["dt_wib"]
                grouped_tracking[group_key]["raw_time"] = it["raw_time"]

    tracking_today = list(grouped_tracking.values())

    sb_url = f"{SUPABASE_URL_1}/rest/v1/jezpro_instock_daily?select=*&sync_date=eq.{today_str}"
    try:
        res_sb = requests.get(sb_url, headers=HEADERS_SB_1, timeout=15)
        sb_records = res_sb.json() if res_sb.status_code == 200 else []
    except Exception:
        sb_records = []

    waiting_by_sku_bin = {}
    waiting_by_sku_only = {}
    need_setup_by_sku_bin = {}
    all_sb_sku_bin_keys = set()
    done_setup_in_sb = [x for x in sb_records if x.get("status") == "DONE_SETUP"]
    need_setup_in_sb = [x for x in sb_records if x.get("status") == "NEED_SETUP"]
    used_mutasi_ids = set(str(d.get("matched_mutasi_id")) for d in done_setup_in_sb if d.get("matched_mutasi_id"))

    for r in sb_records:
        r_sku = clean_sku_key(r.get("barcode_sku"))
        r_bin = clean_bin(r.get("bin_code") or "STAGING INBOUND")
        if not r_sku:
            continue

        key_pair = (r_sku, r_bin)
        all_sb_sku_bin_keys.add(key_pair)

        if r.get("status") == "WAITING OFFLINE":
            waiting_by_sku_bin.setdefault(key_pair, []).append(r)
            waiting_by_sku_only.setdefault(r_sku, []).append(r)
        elif r.get("status") == "NEED_SETUP":
            need_setup_by_sku_bin.setdefault(key_pair, []).append(r)

    current_auto_id = get_next_supabase_id()
    new_inserts = []
    updated_to_need = 0

    for tr in tracking_today:
        sku = tr["sku"]
        lokasi_bin = tr["location"]
        sku_bin_key = (sku, lokasi_bin)
        qty_val = tr["qty"]
        jam_instock_now = now_wib.isoformat()
        jam_transaksi_asal = (tr["dt_wib"] or now_wib).isoformat()

        if tr["is_instock"]:
            matched_wait = None
            if sku_bin_key in waiting_by_sku_bin and len(waiting_by_sku_bin[sku_bin_key]) > 0:
                matched_wait = waiting_by_sku_bin[sku_bin_key].pop(0)
                if sku in waiting_by_sku_only and matched_wait in waiting_by_sku_only[sku]:
                    waiting_by_sku_only[sku].remove(matched_wait)
            elif sku in waiting_by_sku_only and len(waiting_by_sku_only[sku]) > 0:
                matched_wait = waiting_by_sku_only[sku].pop(0)

            if matched_wait:
                t_id = matched_wait.get("id")
                patch_payload = {
                    "status": "NEED_SETUP",
                    "disappeared_at": jam_instock_now,
                    "bin_code": lokasi_bin,
                    "qty": qty_val
                }
                res_patch = requests.patch(f"{SUPABASE_URL_1}/rest/v1/jezpro_instock_daily?id=eq.{t_id}", headers=HEADERS_SB_1, json=patch_payload)
                if res_patch.status_code in [200, 204]:
                    matched_wait["status"] = "NEED_SETUP"
                    matched_wait["disappeared_at"] = jam_instock_now
                    matched_wait["bin_code"] = lokasi_bin
                    matched_wait["qty"] = qty_val
                    need_setup_in_sb.append(matched_wait)
                    updated_to_need += 1
            elif sku_bin_key in need_setup_by_sku_bin and len(need_setup_by_sku_bin[sku_bin_key]) > 0:
                exist_need = need_setup_by_sku_bin[sku_bin_key][0]
                if safe_int_val(exist_need.get("qty")) != qty_val:
                    t_id = exist_need.get("id")
                    requests.patch(f"{SUPABASE_URL_1}/rest/v1/jezpro_instock_daily?id=eq.{t_id}", headers=HEADERS_SB_1, json={"qty": qty_val})
                    exist_need["qty"] = qty_val
            elif sku_bin_key not in all_sb_sku_bin_keys:
                new_row = {
                    "id": current_auto_id, "store_id": STORE_ID_SURABAYA, "store_name": BRANCH_SURABAYA,
                    "barcode_sku": sku, "article_name": tr["article"], "bin_code": lokasi_bin,
                    "qty": qty_val, "status": "NEED_SETUP", "invoice": "-", "sync_date": today_str,
                    "created_at": jam_transaksi_asal, "disappeared_at": jam_instock_now,
                    "matched_mutasi_id": None, "setup_done_at": None
                }
                new_inserts.append(new_row)
                current_auto_id += 1
                all_sb_sku_bin_keys.add(sku_bin_key)

        elif tr["is_waiting"]:
            if sku_bin_key in waiting_by_sku_bin and len(waiting_by_sku_bin[sku_bin_key]) > 0:
                exist_wait = waiting_by_sku_bin[sku_bin_key][0]
                if safe_int_val(exist_wait.get("qty")) != qty_val:
                    t_id = exist_wait.get("id")
                    requests.patch(f"{SUPABASE_URL_1}/rest/v1/jezpro_instock_daily?id=eq.{t_id}", headers=HEADERS_SB_1, json={"qty": qty_val})
                    exist_wait["qty"] = qty_val
            elif sku_bin_key not in all_sb_sku_bin_keys:
                new_row = {
                    "id": current_auto_id, "store_id": STORE_ID_SURABAYA, "store_name": BRANCH_SURABAYA,
                    "barcode_sku": sku, "article_name": tr["article"], "bin_code": lokasi_bin,
                    "qty": qty_val, "status": "WAITING OFFLINE", "invoice": "-", "sync_date": today_str,
                    "created_at": jam_transaksi_asal, "disappeared_at": None, "matched_mutasi_id": None, "setup_done_at": None
                }
                new_inserts.append(new_row)
                current_auto_id += 1
                all_sb_sku_bin_keys.add(sku_bin_key)

    if new_inserts:
        res_ins = requests.post(f"{SUPABASE_URL_1}/rest/v1/jezpro_instock_daily", headers=HEADERS_SB_1, json=new_inserts)
        if res_ins.status_code in [200, 201]:
            for ins in new_inserts:
                if ins["status"] == "NEED_SETUP":
                    need_setup_in_sb.append(ins)

    done_matched = 0
    if need_setup_in_sb:
        url_bin = "https://jezpro.id/bin_history_datatables"
        params_bin = {
            "draw": "1", "start": "0", "length": "1000",
            "st_id": str(STORE_ID_SURABAYA), "date": today_str,
            "_": int(time.time() * 1000)
        }
        headers_bin = {
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "X-Requested-With": "XMLHttpRequest",
            "Referer": "https://jezpro.id/setup_lokasi_stok_v2"
        }
        try:
            r_bin = session.get(url_bin, params=params_bin, headers=headers_bin, timeout=20)
            mutasi_raw = r_bin.json().get("data", []) if r_bin.status_code == 200 else []
        except Exception:
            mutasi_raw = []

        mutasi_today = []
        for m in mutasi_raw:
            m_time = strip_html(m.get("pm_created_at") or m.get("created_at") or "")
            sku_val = clean_sku_key(m.get("ps_barcode") or m.get("barcode") or m.get("sku") or "")
            bin_tujuan = clean_bin(m.get("end_bin") or m.get("bin_end") or m.get("pl_code_end") or m.get("pl_code") or "")
            qty_mts = safe_int_val(m.get("pmt_qty") or m.get("qty") or m.get("qty_mts"), 1)

            if sku_val:
                mutasi_today.append({
                    "pmt_id": str(strip_html(m.get("pmt_id") or m.get("DT_RowIndex") or m.get("id") or "")),
                    "sku": sku_val, "bin_tujuan": bin_tujuan, "pmt_qty": qty_mts,
                    "pm_created_at": m_time, "dt_wib": parse_wib_datetime(m_time) or now_wib
                })

        mutasi_today = sorted(mutasi_today, key=lambda x: x["dt_wib"])

        for target in need_setup_in_sb:
            t_sku = clean_sku_key(target.get("barcode_sku"))
            t_qty = safe_int_val(target.get("qty"), 1)
            t_id = target.get("id")
            matched_m = None

            for m in mutasi_today:
                m_id = m["pmt_id"]
                if m_id and m_id in used_mutasi_ids:
                    continue
                if m["sku"] == t_sku and ("GL1-INSTOCK" in m["bin_tujuan"] or "INSTOCK" in m["bin_tujuan"]) and m["pmt_qty"] >= t_qty:
                    matched_m = m
                    break

            if matched_m:
                if matched_m["pmt_id"]:
                    used_mutasi_ids.add(matched_m["pmt_id"])
                requests.patch(
                    f"{SUPABASE_URL_1}/rest/v1/jezpro_instock_daily?id=eq.{t_id}",
                    headers=HEADERS_SB_1,
                    json={"status": "DONE_SETUP", "matched_mutasi_id": matched_m["pmt_id"], "setup_done_at": matched_m["pm_created_at"]}
                )
                done_matched += 1

    print(f"   ✅ [INSTOCK SBY] Selesai! (+{len(new_inserts)} data baru, {updated_to_need} masuk Need Setup, {done_matched} selesai disetup)\n")

# ==============================================================================
# MODUL 2: MULTIPLE & SINGLE ADJUSTMENT MENGGANTUNG -> SUPABASE 1
# ==============================================================================

# --- A. MULTIPLE / MASS ADJUSTMENT (ALL STORE - MENGGANTUNG 3 BULAN TERAKHIR) ---
def fetch_mass_adjustment_data(session):
    print("   ⏳ [ADJ 1/2] Menarik Data Multiple Adjustment (Menggantung - 3 Bulan Terakhir)...")
    url_ma = "https://jezpro.id/mass_adjustment_datatables"
    headers = {
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": "https://jezpro.id/mass_adjustment"
    }

    raw_adjustments = []
    start_row = 0
    batch_size = 500
    total_expected = 999999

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
            data_chunk = data_json.get("data", [])
            if not data_chunk:
                break

            total_expected = data_json.get("recordsTotal", total_expected)
            raw_adjustments.extend(data_chunk)
            start_row += len(data_chunk)
        except Exception:
            break

    open_ma_headers = []
    open_ma_items = []
    now_wib = datetime.now(WIB).replace(tzinfo=None)
    cutoff_dt = now_wib - timedelta(days=90)

    for row in raw_adjustments:
        status_raw = strip_html(row.get("ma_status") or "").upper()
        approve_raw = strip_html(row.get("approve") or "")
        is_menggantung = any(k in status_raw for k in ["MENUNGGU", "PENDING", "DRAFT", "PROGRESS"]) or "MENUNGGU" in approve_raw.upper()
        if not is_menggantung:
            continue

        raw_code = str(row.get("ma_code_show") or row.get("ma_code") or "")
        m_code = re.search(r'MADJ\d+', raw_code)
        ma_code = m_code.group(0) if m_code else strip_html(raw_code).strip()

        ma_id_val = safe_int_val(row.get("id"))
        if not ma_id_val:
            m_id = re.search(r'detail[/?](\d+)|ma_id=(\d+)', str(row.get("action") or ""))
            ma_id_val = int(m_id.group(1) or m_id.group(2)) if m_id else None
        if not ma_id_val and ma_code:
            ma_id_val = abs(hash(ma_code)) % (10**10)

        tgl_str = strip_html(row.get("created_at") or "")
        aging_jam = 0.0
        dt_ma = None

        if tgl_str:
            for fmt in ("%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M:%S", "%d/%m/%Y"):
                try:
                    dt_ma = datetime.strptime(tgl_str[:19].strip(), fmt)
                    diff_sec = (now_wib - dt_ma).total_seconds()
                    aging_jam = max(0.0, round(diff_sec / 3600.0, 1))
                    break
                except Exception:
                    pass

        if dt_ma and dt_ma < cutoff_dt:
            continue

        open_ma_headers.append({
            "ma_id": ma_id_val,
            "ma_code": ma_code,
            "store_name": strip_html(row.get("st_name") or "-"),
            "u_name": strip_html(row.get("u_name") or "-"),
            "approve": approve_raw if approve_raw else "-",
            "executor": strip_html(row.get("executor") or "-"),
            "note": strip_html(row.get("note") or "-"),
            "created_at": tgl_str if tgl_str else now_wib.isoformat(),
            "ma_status": status_raw if status_raw else "MENGGANTUNG",
            "status_category": "MENGGANTUNG",
            "aging_hours": float(aging_jam),
            "synced_at": now_wib.isoformat()
        })

        # Ambil rincian detail barang MADJ yang menggantung
        start_item_ma = 0
        chunk_ma = 250
        while True:
            url_detail = "https://jezpro.id/mass_adjustment_detail_datatables"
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
                "start": str(start_item_ma), "length": str(chunk_ma), "search": "",
                "ma_id": str(ma_id_val)
            }
            try:
                res_det = session.get(url_detail, params=params_det, headers=headers, timeout=25)
                data_json_ma = res_det.json() if res_det.status_code == 200 else {}
                raw_items = data_json_ma.get("data", [])
                if not raw_items:
                    break

                for it in raw_items:
                    open_ma_items.append({
                        "ma_id": ma_id_val,
                        "bin_code": strip_html(it.get("pl_code") or "-"),
                        "brand": strip_html(it.get("br_name") or "-"),
                        "barcode_sku": strip_html(it.get("ps_barcode") or "-"),
                        "article_name": strip_html(it.get("p_name") or "-"),
                        "color": strip_html(it.get("p_color") or "-"),
                        "size_variant": strip_html(it.get("sz_name") or "-"),
                        "sub_category": strip_html(it.get("psc_name") or "-"),
                        "cogs_price": safe_int_val(it.get("purchase")),
                        "qty_system": safe_int_val(it.get("qty_export")),
                        "qty_so": safe_int_val(it.get("qty_so")),
                        "diff_qty": safe_int_val(it.get("mad_diff")),
                        "adj_type": strip_html(it.get("mad_type") or "-"),
                        "synced_at": now_wib.isoformat()
                    })

                total_rec_doc = data_json_ma.get("recordsTotal", 0)
                start_item_ma += len(raw_items)
                if (total_rec_doc > 0 and start_item_ma >= total_rec_doc) or len(raw_items) < chunk_ma:
                    break
                time.sleep(0.05)
            except Exception:
                break

    print(f"   -> Ditemukan {len(open_ma_headers)} MADJ Menggantung & {len(open_ma_items)} Rincian Item.")
    return open_ma_headers, open_ma_items

# --- B. SINGLE ADJUSTMENT (MENGGANTUNG ALL CABANG - 3 BULAN TERAKHIR) ---
def fetch_single_adjustment_data(session):
    print("   ⏳ [ADJ 2/2] Menarik Data Single Adjustment (Menggantung - 3 Bulan Terakhir)...")
    url_single = "https://jezpro.id/adjustment_history_datatables"
    headers = {
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": "https://jezpro.id/adjustment"
    }

    now_wib_dt = datetime.now(WIB)
    start_date_90d = (now_wib_dt - timedelta(days=90)).strftime("%Y-%m-%d")
    today_str = now_wib_dt.strftime("%Y-%m-%d")
    date_range = f"{start_date_90d}|{today_str}"

    now_wib = now_wib_dt.replace(tzinfo=None)
    clean_single_records = []

    for branch_name, b_info in BRANCH_MAP.items():
        st_id = b_info["st_id"]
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
                data_chunk = data_json.get("data", [])
                if not data_chunk:
                    break

                total_expected = data_json.get("recordsTotal", total_expected)
                start_row += len(data_chunk)

                for idx, row in enumerate(data_chunk):
                    status_raw = strip_html(row.get("ba_status") or "").upper()
                    approve_raw = strip_html(row.get("ba_approve") or "").upper()

                    if any(x in status_raw for x in ["DONE", "SELESAI", "CANCEL", "BATAL"]):
                        continue

                    is_need_approval = (
                        any(k in status_raw for k in ["MENUNGGU", "PENDING", "NEED", "WAITING", "PROGRESS", "DRAFT"])
                        or approve_raw in ["-", "", "NONE", "NAN"]
                        or "MENUNGGU" in approve_raw
                    )
                    if not is_need_approval:
                        continue

                    ba_id_val = safe_int_val(row.get("ba_id") or row.get("id"))
                    raw_code = strip_html(row.get("ba_code") or "-")
                    if not ba_id_val:
                        ba_id_val = abs(hash(f"{raw_code}_{st_id}_{start_row}_{idx}")) % (10**10)

                    clean_single_records.append({
                        "id": ba_id_val,
                        "ba_code": raw_code,
                        "store_name": strip_html(row.get("st_name") or branch_name),
                        "bin_code": strip_html(row.get("pl_code") or "-"),
                        "creator": strip_html(row.get("u_name") or "-"),
                        "approval": strip_html(row.get("ba_approve") or "-"),
                        "executor": strip_html(row.get("ba_executor") or "-"),
                        "brand": strip_html(row.get("br_name") or "-"),
                        "article_name": strip_html(row.get("p_name") or "-"),
                        "barcode_sku": strip_html(row.get("ps_barcode") or "-"),
                        "color": strip_html(row.get("p_color") or "-"),
                        "size_variant": strip_html(row.get("sz_name") or "-"),
                        "cogs": safe_int_val(row.get("cogs")),
                        "old_qty": safe_int_val(row.get("ba_old_qty")),
                        "new_qty": safe_int_val(row.get("ba_new_qty")),
                        "adjust_qty": safe_int_val(row.get("adjust")),
                        "note": strip_html(row.get("ba_note") or "-"),
                        "proof_file": strip_html(row.get("ba_proof_file") or "-"),
                        "status": strip_html(row.get("ba_status") or "Menunggu"),
                        "updated_at": strip_html(row.get("ba_updated_at") or ""),
                        "synced_at": now_wib.isoformat()
                    })
            except Exception:
                break

    print(f"   -> Ditemukan {len(clean_single_records)} Single Adjustment Menggantung.")
    return clean_single_records

# --- C. PUSH ADJUSTMENT KE SUPABASE 1 ---
def push_adjustments_to_supabase(ma_headers, ma_items, single_items):
    print("🚀 [ADJUSTMENT -> SUPABASE 1] Mengosongkan data lama & mengunggah sinkronisasi...")

    # 1. Mass Adjustment Headers
    requests.delete(f"{SUPABASE_URL_1}/rest/v1/jezpro_adjustment_headers?ma_id=gt.0", headers=HEADERS_SB_1)
    if ma_headers:
        for i in range(0, len(ma_headers), 200):
            requests.post(f"{SUPABASE_URL_1}/rest/v1/jezpro_adjustment_headers", json=ma_headers[i:i+200], headers=HEADERS_SB_1)
    print(f"   ✅ [1/3] MADJ Headers: {len(ma_headers)} dokumen disimpan.")

    # 2. Mass Adjustment Items
    requests.delete(f"{SUPABASE_URL_1}/rest/v1/jezpro_adjustment_items?id=gt.0", headers=HEADERS_SB_1)
    if ma_items:
        for i in range(0, len(ma_items), 200):
            requests.post(f"{SUPABASE_URL_1}/rest/v1/jezpro_adjustment_items", json=ma_items[i:i+200], headers=HEADERS_SB_1)
    print(f"   ✅ [2/3] MADJ Items: {len(ma_items)} item disimpan.")

    # 3. Single Adjustments
    requests.delete(f"{SUPABASE_URL_1}/rest/v1/jezpro_single_adjustments?id=gt.0", headers=HEADERS_SB_1)
    if single_items:
        for i in range(0, len(single_items), 200):
            requests.post(f"{SUPABASE_URL_1}/rest/v1/jezpro_single_adjustments", json=single_items[i:i+200], headers=HEADERS_SB_1)
    print(f"   ✅ [3/3] Single Adjustments: {len(single_items)} baris disimpan ke Supabase 1.\n")

def run_module_pending_adjustments(session):
    print(f"\n📊 [{datetime.now(WIB).strftime('%H:%M:%S')}] [ADJUSTMENT MONITOR] Memulai Sinkronisasi Multiple & Single Adjustment Menggantung...")
    ma_h, ma_i = fetch_mass_adjustment_data(session)
    sng = fetch_single_adjustment_data(session)
    push_adjustments_to_supabase(ma_h, ma_i, sng)

# ==============================================================================
# MODUL 3: MASTER STOCK 9 CABANG -> SUPABASE 2
# ==============================================================================
def run_module_master_stock_9_branches(session):
    print(f"\n📦 [{datetime.now(WIB).strftime('%H:%M:%S')}] [MASTER STOCK -> SUPABASE 2] Memulai Ekspor Master Stock 9 Cabang...")
    for branch_name, info in BRANCH_MAP.items():
        st_id = info["st_id"]
        db_id = info["db_id"]
        try:
            print(f"   ⏳ [MASTER STOCK] Mengunduh template stok: {branch_name}...")
            url_exp = f"https://jezpro.id/export_mass_adjustment_template?st_id={st_id}&psc_id=&br_id=&pl_id=&qty_filter=1"
            r_exp = session.get(url_exp, headers={"Referer": "https://jezpro.id/mass_adjustment"}, timeout=300)

            if r_exp.status_code in [401, 419] or "login" in r_exp.url:
                if relogin_jezpro(session):
                    r_exp = session.get(url_exp, headers={"Referer": "https://jezpro.id/mass_adjustment"}, timeout=300)

            excel_bytes = None
            if "application/json" in r_exp.headers.get("Content-Type", ""):
                notif_id = r_exp.json().get("notification_id")
                check_url = f"https://jezpro.id/notifications/{notif_id}/open-export"
                final_url = ""
                for _ in range(15):
                    time.sleep(3)
                    r_chk = session.get(check_url, allow_redirects=False, timeout=60)
                    loc = r_chk.headers.get("Location", "")
                    if r_chk.status_code == 302 and ("neo.id" in loc or "http" in loc):
                        final_url = loc
                        break
                if final_url:
                    excel_bytes = requests.get(final_url, timeout=300).content
            else:
                excel_bytes = r_exp.content

            if excel_bytes:
                df_stk = pd.read_excel(io.BytesIO(excel_bytes))
                df_stk["STORE_NAME"] = branch_name
                payload = df_stk.fillna("").to_dict(orient="records")
                requests.post(f"{SUPABASE_URL_2}/rest/v1/stock_live_cache", headers=HEADERS_SB_2, json={
                    "id": db_id, "branch": branch_name, "updated_at": datetime.now(WIB).isoformat(),
                    "total_rows": len(payload), "stock_data": payload
                }, timeout=120)

                if st_id == STORE_ID_SURABAYA:
                    requests.post(f"{SUPABASE_URL_2}/rest/v1/balancing_stock_cache", headers=HEADERS_SB_2, json={
                        "id": "SURABAYA_BALANCING_STOCK", "branch": BRANCH_SURABAYA,
                        "updated_at": datetime.now(WIB).isoformat(), "total_rows": len(payload),
                        "stock_data": payload
                    }, timeout=120)
                print(f"   ✅ [MASTER STOCK -> SUPABASE 2] {branch_name} berhasil di-cache ({len(payload)} baris).")
        except Exception as e:
            print(f"   ⚠️ [MASTER STOCK] Gagal ekspor {branch_name}: {e}")

    print(f"✅ [{datetime.now(WIB).strftime('%H:%M:%S')}] [MASTER STOCK -> SUPABASE 2] Ekspor master stock 9 cabang selesai!\n")

# ==============================================================================
# BACKGROUND THREAD INSTOCK
# ==============================================================================
def thread_instock_worker(session):
    while True:
        try:
            run_module_instock_daily(session)
        except Exception as e:
            print(f"⚠️ [INSTOCK SBY Error]: {e}")
        time.sleep(45)

# ==============================================================================
# MAIN ORCHESTRATOR
# ==============================================================================
if __name__ == "__main__":
    print("=" * 80)
    print("🚀 MASTER LOCAL ORCHESTRATOR: INSTOCK + ADJUSTMENT MENGGANTUNG + MASTER STOCK 9 CABANG")
    print("=" * 80)

    jez = create_jezpro_session()

    # Jalankan background thread Instock Surabaya (tiap 45 detik)
    t_instock = threading.Thread(target=thread_instock_worker, args=(jez,), daemon=True)
    t_instock.start()
    print("🧵 [BACKGROUND THREAD] Instock Surabaya AKTIF mandiri tiap 45 detik.\n")

    last_adj = 0
    last_stock = 0
    last_triggered_minute = ""
    last_standby_log = 0

    while True:
        curr = time.time()
        now_wib = datetime.now(WIB)
        current_hour = now_wib.hour
        current_minute = now_wib.minute
        minute_str = now_wib.strftime("%Y-%m-%d-%H-%M")

        # 1. Jadwal khusus sinkronisasi Adjustment: 15:20, 21:20, dan 21:50 WIB
        is_specific_time = (
            (current_hour == 15 and current_minute == 20) or
            (current_hour == 21 and current_minute == 20) or
            (current_hour == 21 and current_minute == 50)
        )

        # 2. Interval rutin Multiple & Single Adjustment Menggantung tiap 1 JAM (3600 detik)
        should_run_adj = (curr - last_adj >= 3600) or (is_specific_time and minute_str != last_triggered_minute)

        if should_run_adj:
            try:
                run_module_pending_adjustments(jez)
                last_adj = curr
                if is_specific_time:
                    last_triggered_minute = minute_str
            except Exception as e:
                print(f"❌ [ADJUSTMENT Error]: {e}")

        # 3. Master Stock 9 Cabang tiap 1 JAM (3600 detik)
        if curr - last_stock >= 3600 or last_stock == 0:
            try:
                run_module_master_stock_9_branches(jez)
                last_stock = curr
            except Exception as e:
                print(f"❌ [MASTER STOCK Error]: {e}")

        # 4. Log heartbeat standby tiap 5 menit
        if curr - last_standby_log >= 300:
            sisa_adj = max(0, int(3600 - (curr - last_adj))) // 60
            sisa_stock = max(0, int(3600 - (curr - last_stock))) // 60
            print(f"💤 [{now_wib.strftime('%H:%M:%S')}] [STANDBY] Orchestrator standby normal.")
            print(f"   -> Sisa waktu menuju Adjustment (MADJ & Single Adj): ~{sisa_adj} menit")
            print(f"   -> Sisa waktu menuju Master Stock 9 Cabang: ~{sisa_stock} menit")
            print(f"   -> Instock Surabaya tetap berjalan mandiri di background.\n")
            last_standby_log = curr

        time.sleep(10)
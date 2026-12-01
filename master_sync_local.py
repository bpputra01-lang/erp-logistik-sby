import os
import io
import re
import json
import time
import random
import threading
import requests
import pandas as pd
from datetime import datetime, timezone, timedelta
from bs4 import BeautifulSoup

# ==============================================================================
# 🔑 KREDENSIAL & KONFIGURASI PUSAT
# ==============================================================================
SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://fanzsmghhbefhhaicrok.supabase.co")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6ImZhbnpzbWdoaGJlZmhoYWljcm9rIiwicm9sZSI6ImFub24iLCJpYXQiOjE3ODgxNTQzNDgsImV4cCI6MjEwMzczMDM0OH0.brCSOO9nHAUK8CxDWPperpJ--_NA_nwy5cO9OqGv3I0")

JEZPRO_EMAIL = os.environ.get("JEZPRO_EMAIL", "fajarbintang786@jez.co.id")
JEZPRO_PASSWORD = os.environ.get("JEZPRO_PASSWORD", "131199")

STORE_ID_SURABAYA = 3
BRANCH_SURABAYA = "JEZ SURABAYA"
WIB = timezone(timedelta(hours=7))

# Map 9 cabang lengkap untuk stock_live_cache (Modul 3)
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

# Map khusus 4 cabang untuk Warehouse Monitor (Modul 2)
MONITOR_BRANCH_MAP = {
    "JEZ SURABAYA": {"st_id": 3, "db_id": "SURABAYA_LATEST"},
    "ONLINE HUB SURABAYA": {"st_id": 30, "db_id": "ONL_SBY_LATEST"},
    "JEZ SEMARANG": {"st_id": 53, "db_id": "SEMARANG_LATEST"},
    "JEZ SIDOARJO": {"st_id": 8, "db_id": "SIDOARJO_LATEST"},
}

def is_allowed_monitor_store(store_str):
    s = strip_html(store_str).upper()
    if not s:
        return False
    return any(k in s for k in ["SURABAYA", "SEMARANG", "SIDOARJO"])

HEADERS_SB = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {SUPABASE_KEY}",
    "Content-Type": "application/json",
    "Prefer": "resolution=merge-duplicates"
}

# ==============================================================================
# HELPER PEMBERSIH & PARSER UNIVERSAL
# ==============================================================================
def strip_html(val):
    if not val: return ""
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
    if not sku: return ""
    s = str(sku).strip().upper()
    if s.endswith('.0'): s = s[:-2]
    return s if s not in ["-", "NAN", "NONE", "NULL", ""] else ""

def clean_article_name(raw_text):
    if not raw_text: return "-"
    t = strip_html(raw_text)
    t = re.sub(r'\b(WAITING OFFLINE|WAITING|REFUND|JEZ SURABAYA|Jml\s*:\s*\d+)\b', '', t, flags=re.IGNORECASE)
    return " ".join(t.split()).strip() or "-"

def clean_stock_tracking_article(raw_html):
    if not raw_html: return {"article": "-", "brand": "-"}
    s = strip_html(str(raw_html)).strip()
    m_brand = re.search(r'\[(.*?)\]', s)
    brand_val = m_brand.group(1).strip() if m_brand else "-"
    clean_name = re.sub(r'^\[.*?\]\s*', '', s).split('|')[0].strip()
    return {"article": clean_name if clean_name else s, "brand": brand_val}

def parse_wib_datetime(dt_str):
    if not dt_str: return None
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

def parse_to_iso_timestamp(dt_raw):
    if not dt_raw:
        return datetime.now(WIB).isoformat()
    s = strip_html(str(dt_raw)).strip().replace('–', '-').replace('—', '-').replace('/', '-')
    for fmt in ("%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M:%S", "%d-%b-%Y %H:%M:%S", "%d-%B-%Y %H:%M:%S", "%Y-%m-%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(s[:19].strip(), fmt).replace(tzinfo=WIB).isoformat()
        except Exception:
            pass
    return datetime.now(WIB).isoformat()

def get_next_supabase_id():
    try:
        url = f"{SUPABASE_URL}/rest/v1/jezpro_instock_daily?select=id&order=id.desc&limit=1"
        res = requests.get(url, headers=HEADERS_SB, timeout=10)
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

    # Inisialisasi Cookie / Route Jezpro
    session.get("https://jezpro.id/helper_backup", timeout=15)
    session.get("https://jezpro.id/setup_lokasi_stok_v2", timeout=15)
    session.get("https://jezpro.id/transfer_stok", timeout=15)
    session.get("https://jezpro.id/mass_adjustment", timeout=15)
    session.get("https://jezpro.id/adjustment", timeout=15)
    session.get("https://jezpro.id/stock_tracking", timeout=15)
    return session

def relogin_jezpro(session):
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

        session.get("https://jezpro.id/transfer_stok", timeout=15)
        session.get("https://jezpro.id/mass_adjustment", timeout=15)
        session.get("https://jezpro.id/adjustment", timeout=15)
        session.get("https://jezpro.id/stock_tracking", timeout=15)
        print("✅ Berhasil login ulang ke Jezpro!")
        return True
    except Exception as e:
        print(f"❌ Gagal login ulang: {e}")
        return False

_INSTOCK_SB_CACHE = {
    "date": "",
    "records": [],
    "next_id": None,
    "last_sync_ts": 0.0,
    "cleaned_date": ""
}
# ==============================================================================
# MODUL 1: INSTOCK DAILY SURABAYA (BACKGROUND THREAD)
# ==============================================================================
def run_module_instock_daily(session):
    now_wib = datetime.now(WIB)
    today_str = now_wib.strftime("%Y-%m-%d")
    date_param = f"{today_str}|{today_str}"
    now_ts = time.time()

    print(f"⚡ [{now_wib.strftime('%H:%M:%S')}] [INSTOCK SBY] Memeriksa pergerakan stok harian Surabaya...")

    # Cleanup hari sebelumnya cukup 1x per hari
    if _INSTOCK_SB_CACHE["cleaned_date"] != today_str:
        try:
            cleanup_url = f"{SUPABASE_URL}/rest/v1/jezpro_instock_daily?sync_date=lt.{today_str}"
            requests.delete(cleanup_url, headers=HEADERS_SB, timeout=10)
            _INSTOCK_SB_CACHE["cleaned_date"] = today_str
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
                sku = clean_sku_key(item[k]); break
            elif isinstance(item, list) and len(item) > 2:
                sku = clean_sku_key(item[2]); break
        if not sku: continue

        raw_time = ""
        for k in ["datetime", "plst_created", "1"]:
            if isinstance(item, dict) and item.get(k):
                raw_time = strip_html(item[k]); break
            elif isinstance(item, list) and len(item) > 1:
                raw_time = strip_html(item[1]); break

        dt_wib = parse_wib_datetime(raw_time)

        loc_bin = ""
        for k in ["product_location", "pl_code", "7"]:
            if isinstance(item, dict) and item.get(k):
                loc_bin = clean_bin(item[k]); break
            elif isinstance(item, list) and len(item) > 7:
                loc_bin = clean_bin(item[7]); break
        loc_bin = loc_bin if loc_bin else "STAGING INBOUND"

        status_val = ""
        for k in ["status", "plst_status", "8"]:
            if isinstance(item, dict) and item.get(k):
                status_val = strip_html(item[k]).upper(); break
            elif isinstance(item, list) and len(item) > 8:
                status_val = strip_html(item[8]).upper(); break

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
                if art_name != "-": break

        qty_val = 1
        for k in ["qty", "6"]:
            if isinstance(item, dict) and item.get(k):
                qty_val = safe_int_val(item[k], 1); break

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

    # Cache Supabase read: hanya fetch saat ganti hari / startup / tiap 15 menit (hemat egress!)
    if _INSTOCK_SB_CACHE["date"] != today_str or (now_ts - _INSTOCK_SB_CACHE["last_sync_ts"] >= 900):
        sb_url = (
            f"{SUPABASE_URL}/rest/v1/jezpro_instock_daily"
            f"?select=id,barcode_sku,bin_code,qty,status,matched_mutasi_id"
            f"&sync_date=eq.{today_str}"
        )
        try:
            res_sb = requests.get(sb_url, headers=HEADERS_SB, timeout=15)
            _INSTOCK_SB_CACHE["records"] = res_sb.json() if res_sb.status_code == 200 else []
            _INSTOCK_SB_CACHE["date"] = today_str
            _INSTOCK_SB_CACHE["last_sync_ts"] = now_ts
        except Exception:
            if _INSTOCK_SB_CACHE["date"] != today_str:
                _INSTOCK_SB_CACHE["records"] = []
                _INSTOCK_SB_CACHE["date"] = today_str

        if _INSTOCK_SB_CACHE["next_id"] is None:
            _INSTOCK_SB_CACHE["next_id"] = get_next_supabase_id()

    sb_records = _INSTOCK_SB_CACHE["records"]
    current_auto_id = _INSTOCK_SB_CACHE["next_id"] or get_next_supabase_id()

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
        if not r_sku: continue

        key_pair = (r_sku, r_bin)
        all_sb_sku_bin_keys.add(key_pair)

        if r.get("status") == "WAITING OFFLINE":
            waiting_by_sku_bin.setdefault(key_pair, []).append(r)
            waiting_by_sku_only.setdefault(r_sku, []).append(r)
        elif r.get("status") == "NEED_SETUP":
            need_setup_by_sku_bin.setdefault(key_pair, []).append(r)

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
                res_patch = requests.patch(f"{SUPABASE_URL}/rest/v1/jezpro_instock_daily?id=eq.{t_id}", headers=HEADERS_SB, json=patch_payload)
                if res_patch.status_code in [200, 204]:
                    matched_wait["status"] = "NEED_SETUP"
                    matched_wait["bin_code"] = lokasi_bin
                    matched_wait["qty"] = qty_val
                    need_setup_in_sb.append(matched_wait)
                    updated_to_need += 1
            elif sku_bin_key in need_setup_by_sku_bin and len(need_setup_by_sku_bin[sku_bin_key]) > 0:
                exist_need = need_setup_by_sku_bin[sku_bin_key][0]
                if safe_int_val(exist_need.get("qty")) != qty_val:
                    t_id = exist_need.get("id")
                    requests.patch(f"{SUPABASE_URL}/rest/v1/jezpro_instock_daily?id=eq.{t_id}", headers=HEADERS_SB, json={"qty": qty_val})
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
                    requests.patch(f"{SUPABASE_URL}/rest/v1/jezpro_instock_daily?id=eq.{t_id}", headers=HEADERS_SB, json={"qty": qty_val})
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

    _INSTOCK_SB_CACHE["next_id"] = current_auto_id

    if new_inserts:
        res_ins = requests.post(f"{SUPABASE_URL}/rest/v1/jezpro_instock_daily", headers=HEADERS_SB, json=new_inserts)
        if res_ins.status_code in [200, 201]:
            for ins in new_inserts:
                sb_records.append({
                    "id": ins["id"], "barcode_sku": ins["barcode_sku"],
                    "bin_code": ins["bin_code"], "qty": ins["qty"],
                    "status": ins["status"], "matched_mutasi_id": None
                })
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

        for target in list(need_setup_in_sb):
            t_sku = clean_sku_key(target.get("barcode_sku"))
            t_qty = safe_int_val(target.get("qty"), 1)
            t_id = target.get("id")
            matched_m = None

            for m in mutasi_today:
                m_id = m["pmt_id"]
                if m_id and m_id in used_mutasi_ids: continue
                if m["sku"] == t_sku and ("GL1-INSTOCK" in m["bin_tujuan"] or "INSTOCK" in m["bin_tujuan"]) and m["pmt_qty"] >= t_qty:
                    matched_m = m; break

            if matched_m:
                if matched_m["pmt_id"]: used_mutasi_ids.add(matched_m["pmt_id"])
                r_p = requests.patch(
                    f"{SUPABASE_URL}/rest/v1/jezpro_instock_daily?id=eq.{t_id}",
                    headers=HEADERS_SB,
                    json={"status": "DONE_SETUP", "matched_mutasi_id": matched_m["pmt_id"], "setup_done_at": matched_m["pm_created_at"]}
                )
                if r_p.status_code in [200, 204]:
                    target["status"] = "DONE_SETUP"
                    target["matched_mutasi_id"] = matched_m["pmt_id"]
                    done_matched += 1

    print(f"   ✅ [INSTOCK SBY] Selesai! (+{len(new_inserts)} data baru, {updated_to_need} masuk Need Setup, {done_matched} selesai disetup)\n")

# ==============================================================================
# MODUL 2: WAREHOUSE ACTIVITY MONITOR (STAGING + TF + MADJ + SINGLE ADJ)
# ==============================================================================

# --- A. STAGING TRACKING (4 CABANG, LAST 1 MONTH) ---
def fetch_staging_data(session):
    print(f"   ⏳ [MONITOR 1/4] Menarik Data Staging & Refund (4 Cabang - Last 1 Month)...")
    url_stg = "https://jezpro.id/stock_tracking_datatables"

    now_wib = datetime.now(WIB)
    start_date_str = (now_wib - timedelta(days=30)).strftime("%Y-%m-%d")
    today_str = now_wib.strftime("%Y-%m-%d")
    date_range = f"{start_date_str}|{today_str}"
    cutoff_dt = now_wib.replace(tzinfo=None) - timedelta(days=30)

    headers_req = {"Accept": "application/json, text/javascript, */*; q=0.01", "X-Requested-With": "XMLHttpRequest"}

    query_targets = [
        {"status": "REFUND", "status_search": ""}, {"status": "", "status_search": "REFUND"},
        {"status": "WAITING OFFLINE", "status_search": ""}, {"status": "WAITING CHECKOUT", "status_search": ""},
        {"status": "CHECKOUT", "status_search": ""}, {"status": "WAITING NAMESET", "status_search": ""},
        {"status": "NAMESET", "status_search": ""}, {"status": "WAITING ONLINE", "status_search": ""},
        {"status": "DONE ONLINE", "status_search": ""}, {"status": "", "status_search": "DONE ONLINE"},
        {"status": "WAITING", "status_search": ""}, {"status": "", "status_search": "WAITING"}, {"status": "", "status_search": ""}
    ]

    all_staging_records = []
    seen_stg_ids = set()

    for branch_name, b_info in MONITOR_BRANCH_MAP.items():
        st_id = b_info["st_id"]
        for q in query_targets:
            params = {
                "draw": "1",
                "columns[0][data]": "DT_RowIndex", "columns[0][name]": "plst_id", "columns[0][orderable]": "false",
                "columns[1][data]": "datetime", "columns[1][name]": "plst_created", "columns[1][orderable]": "true",
                "columns[2][data]": "ps_barcode", "columns[2][name]": "ps_barcode", "columns[2][orderable]": "true",
                "columns[3][data]": "article", "columns[3][name]": "p_name", "columns[3][orderable]": "true",
                "columns[4][data]": "invoice", "columns[4][name]": "p_name", "columns[4][orderable]": "true",
                "columns[5][data]": "cust_name", "columns[5][name]": "cust_name", "columns[5][orderable]": "true",
                "columns[6][data]": "qty", "columns[6][name]": "p_name", "columns[6][orderable]": "true",
                "columns[7][data]": "product_location", "columns[7][name]": "pl_code", "columns[7][orderable]": "true",
                "columns[8][data]": "status", "columns[8][name]": "plst_status", "columns[8][search][value]": q["status_search"],
                "columns[9][data]": "instock_source", "columns[9][name]": "instock_source_status",
                "order[0][column]": "1", "order[0][dir]": "desc",
                "start": "0", "length": "500", "status": q["status"], "st_id": str(st_id), "date": date_range
            }
            try:
                res = session.get(url_stg, params=params, headers=headers_req, timeout=20)
                if res.status_code != 200: continue
                raw_list = res.json().get("data", [])
            except Exception:
                raw_list = []

            for item in raw_list:
                status_raw = strip_html(item.get("status") or item.get("plst_status") or "").upper()
                loc_raw = strip_html(item.get("product_location") or item.get("pl_code") or "").upper()
                is_refund = "REFUND" in status_raw
                is_done_online = "DONE ONLINE" in status_raw or ("DONE" in status_raw and "ONLINE" in status_raw)
                is_waiting = any(k in status_raw for k in ["WAITING", "CHECKOUT", "NAMESET"]) or "WAITING" in loc_raw
                if not (is_refund or is_waiting or is_done_online): continue

                dt_raw = strip_html(item.get("datetime") or item.get("plst_created") or "")
                doc_dt = None
                for fmt in ("%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M:%S", "%d/%m/%Y", "%Y-%m-%d"):
                    try:
                        doc_dt = datetime.strptime(dt_raw[:19].strip(), fmt)
                        break
                    except Exception: pass

                if doc_dt and doc_dt < cutoff_dt:
                    continue

                raw_id = item.get("plst_id") or item.get("id")
                p_id = safe_int_val(raw_id)
                if not p_id:
                    bar = strip_html(item.get("ps_barcode") or "")
                    p_id = abs(hash(f"{st_id}_{bar}_{dt_raw}")) % 2147483647
                if p_id in seen_stg_ids: continue
                seen_stg_ids.add(p_id)

                if is_refund: kategori_label = "REFUND"
                elif is_done_online: kategori_label = "DONE ONLINE"
                elif "NAMESET" in status_raw: kategori_label = "WAITING NAMESET"
                elif "CHECKOUT" in status_raw: kategori_label = "WAITING CHECKOUT"
                elif "ONLINE" in status_raw: kategori_label = "WAITING ONLINE"
                elif "RECEIPT" in status_raw: kategori_label = "WAITING RECEIPT"
                else: kategori_label = "WAITING OFFLINE"

                art_info = clean_stock_tracking_article(item.get("article") or item.get("p_name"))

                all_staging_records.append({
                    "plst_id": int(p_id), "pls_id": int(item.get("pls_id") or p_id),
                    "kategori": kategori_label, "waiting_status": status_raw or kategori_label,
                    "brand": art_info["brand"], "article_name": art_info["article"],
                    "qty": safe_int_val(item.get("qty"), 1), "bin_target": loc_raw or "[STAGING INBOUND]",
                    "pic_name": strip_html(item.get("u_name") or item.get("user_name") or "Petugas"),
                    "scanned_at": parse_to_iso_timestamp(dt_raw), "store_id": int(st_id),
                    "synced_at": datetime.now(WIB).isoformat()
                })
            time.sleep(0.04)

    print(f"   -> Terkumpul {len(all_staging_records)} data Staging/Waiting (4 Cabang, 1 Bulan).")
    return all_staging_records
def fetch_all_items_for_single_tf(session, tf_id, tf_code, st_id_start, st_id_end, status_txt, now_wib, start_store="-", end_store="-", debug_first=False):
    """Menarik detail item per dokumen Transfer Order dengan proteksi anti-crash."""
    if not tf_id:
        return []

    headers_req = {
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": "https://jezpro.id/transfer_stok"
    }

    candidate_urls = [
        "https://jezpro.id/transfer_detail_datatables",
        "https://jezpro.id/transfer_stok_detail_datatables"
    ]

    items_out = []
    for url_det in candidate_urls:
        try:
            params = {
                "draw": "1",
                "start": "0",
                "length": "500",
                "stf_id": str(tf_id),
                "id": str(tf_id),
                "st_id_start": str(st_id_start or ""),
                "st_id_end": str(st_id_end or ""),
                "_": int(time.time() * 1000)
            }
            res = session.get(url_det, params=params, headers=headers_req, timeout=20)
            if res.status_code in [401, 419] or "login" in res.url:
                if relogin_jezpro(session):
                    res = session.get(url_det, params=params, headers=headers_req, timeout=20)
            if res.status_code != 200:
                continue

            raw_list = res.json().get("data", [])
            for it in raw_list:
                if isinstance(it, dict):
                    art = clean_article_name(it.get("p_name") or it.get("article") or it.get("article_name") or "-")
                    bin_asal = clean_bin(it.get("pl_code") or it.get("bin_asal") or it.get("start_bin") or "-")
                    q_tf = safe_int_val(it.get("stfd_qty") or it.get("qty_send") or it.get("qty_tf") or it.get("qty"), 1)
                    q_bin = safe_int_val(it.get("pls_qty") or it.get("qty_in_bin") or it.get("stock"), 0)
                elif isinstance(it, list) and len(it) > 4:
                    art = clean_article_name(it[2] if len(it) > 2 else "-")
                    bin_asal = clean_bin(it[3] if len(it) > 3 else "-")
                    q_tf = safe_int_val(it[4] if len(it) > 4 else 1, 1)
                    q_bin = safe_int_val(it[5] if len(it) > 5 else 0, 0)
                else:
                    continue

                items_out.append({
                    "stf_code": tf_code,
                    "article_name": art,
                    "bin_asal": bin_asal or "-",
                    "qty_tf": q_tf,
                    "qty_in_bin": q_bin,
                    "start_store": start_store,
                    "end_store": end_store,
                    "synced_at": now_wib.isoformat()
                })
            if items_out:
                break
        except Exception as e:
            if debug_first:
                print(f"      ⚠️ [TF DETAIL] {tf_code} via {url_det}: {e}")
            continue

    return items_out

# --- B. TRANSFER STOK (4 CABANG, LAST 1 MONTH) ---
def fetch_transfer_data(session):
    print(f"   ⏳ [MONITOR 2/4] Menarik Riwayat Transfer Stok (4 Cabang - Last 1 Month)...")
    url_history = "https://jezpro.id/transfer_history_datatables"
    headers = {"Accept": "application/json, text/javascript, */*; q=0.01", "X-Requested-With": "XMLHttpRequest", "Referer": "https://jezpro.id/transfer_stok"}

    raw_history = []
    start_row = 0
    batch_size = 500
    total_expected = 999999

    while start_row < total_expected:
        params = {
            "draw": "1",
            "columns[0][data]": "DT_RowIndex", "columns[0][name]": "stf_id",
            "columns[1][data]": "stf_code", "columns[1][name]": "stf_code",
            "columns[2][data]": "u_name", "columns[2][name]": "u_name",
            "columns[3][data]": "stf_notes", "columns[3][name]": "stf_notes",
            "columns[4][data]": "qty_send", "columns[4][name]": "qty_send",
            "columns[5][data]": "qty_receive", "columns[5][name]": "qty_receive",
            "columns[6][data]": "start_store", "columns[6][name]": "start_store",
            "columns[7][data]": "end_store", "columns[7][name]": "end_store",
            "columns[8][data]": "u_name_receive", "columns[8][name]": "u_name_receive",
            "columns[9][data]": "stf_created", "columns[9][name]": "stf_created",
            "columns[10][data]": "stf_status", "columns[10][name]": "stf_status",
            "order[0][column]": "0", "order[0][dir]": "desc",
            "start": str(start_row), "length": str(batch_size), "search": "", "status": ""
        }

        try:
            res = session.get(url_history, params=params, headers=headers, timeout=30)
            if res.status_code != 200: break
            data_json = res.json()
            data_chunk = data_json.get("data", [])
            if not data_chunk: break

            total_expected = data_json.get("recordsTotal", total_expected)
            raw_history.extend(data_chunk)
            start_row += len(data_chunk)
        except Exception:
            break

    open_headers = []
    open_items = []
    now_wib = datetime.now(WIB).replace(tzinfo=None)
    cutoff_dt = now_wib - timedelta(days=30)

    for row in raw_history:
        status_txt = strip_html(row.get("stf_status") or row.get("status") or "").upper()
        if status_txt not in ["DRAFT", "IN PROGRESS"]:
            continue

        start_store_val = strip_html(row.get("start_store") or "-")
        end_store_val = strip_html(row.get("end_store") or "-")

        # Ambil hanya jika rute melibatkan salah satu dari 4 cabang target
        if not (is_allowed_monitor_store(start_store_val) or is_allowed_monitor_store(end_store_val)):
            continue

        raw_code = strip_html(row.get("stf_code") or row.get("kode") or "")
        tf_code = " ".join(raw_code.split()).strip()
        if not tf_code: continue

        tf_id = safe_int_val(row.get("stf_id") or row.get("id"))
        st_id_start = safe_int_val(row.get("st_id_start"))
        st_id_end = safe_int_val(row.get("st_id_end"))

        tgl_str = strip_html(row.get("stf_created") or row.get("tanggal") or "")
        aging_jam = 0.0
        dt_tf = None

        if tgl_str:
            for fmt in ("%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y %H:%M:%S"):
                try:
                    dt_tf = datetime.strptime(tgl_str[:19].strip(), fmt)
                    diff_sec = (now_wib - dt_tf).total_seconds()
                    aging_jam = max(0.0, round(diff_sec / 3600.0, 1))
                    break
                except Exception: pass

        if dt_tf and dt_tf < cutoff_dt:
            continue

        open_headers.append({
            "stf_code": tf_code,
            "u_name": strip_html(row.get("u_name") or "-"),
            "stf_notes": strip_html(row.get("stf_notes") or "-"),
            "qty_send": safe_int_val(row.get("qty_send")),
            "qty_receive": safe_int_val(row.get("qty_receive")),
            "start_store": start_store_val,
            "end_store": end_store_val,
            "u_name_receive": strip_html(row.get("u_name_receive") or "-"),
            "stf_created": tgl_str if tgl_str else now_wib.isoformat(),
            "stf_status": status_txt,
            "aging_hours": float(aging_jam),
            "synced_at": now_wib.isoformat()
        })

        is_first = (len(open_headers) == 1)
        doc_items = fetch_all_items_for_single_tf(
            session, tf_id, tf_code, st_id_start, st_id_end, status_txt, now_wib,
            start_store=start_store_val, end_store=end_store_val, debug_first=is_first
        )
        open_items.extend(doc_items)

    print(f"   -> Ditemukan {len(open_headers)} Surat Jalan TF Aktif & {len(open_items)} Rincian Item.")
    return open_headers, open_items


# --- C. MASS ADJUSTMENT (4 CABANG, LAST 1 MONTH) ---
def fetch_mass_adjustment_data(session):
    print(f"   ⏳ [MONITOR 3/4] Menarik Data Multiple Adjustment (4 Cabang - Last 1 Month)...")
    url_ma = "https://jezpro.id/mass_adjustment_datatables"
    headers = {"Accept": "application/json, text/javascript, */*; q=0.01", "X-Requested-With": "XMLHttpRequest", "Referer": "https://jezpro.id/mass_adjustment"}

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
            if res.status_code != 200: break
            data_json = res.json()
            data_chunk = data_json.get("data", [])
            if not data_chunk: break

            total_expected = data_json.get("recordsTotal", total_expected)
            raw_adjustments.extend(data_chunk)
            start_row += len(data_chunk)
        except Exception:
            break

    open_ma_headers = []
    open_ma_items = []
    now_wib = datetime.now(WIB).replace(tzinfo=None)
    cutoff_dt = now_wib - timedelta(days=30)

    for row in raw_adjustments:
        status_raw = strip_html(row.get("ma_status") or "").upper()
        approve_raw = strip_html(row.get("approve") or "")
        is_menggantung = any(k in status_raw for k in ["MENUNGGU", "PENDING", "DRAFT", "PROGRESS"]) or "MENUNGGU" in approve_raw.upper()
        if not is_menggantung: continue

        store_name_val = strip_html(row.get("st_name") or "-")
        if not is_allowed_monitor_store(store_name_val):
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
                except Exception: pass

        if dt_ma and dt_ma < cutoff_dt:
            continue

        open_ma_headers.append({
            "ma_id": ma_id_val,
            "ma_code": ma_code,
            "store_name": store_name_val,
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
                if not raw_items: break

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


# --- D. SINGLE ADJUSTMENT (4 CABANG, LAST 1 MONTH) ---
def fetch_single_adjustment_data(session):
    print(f"   ⏳ [MONITOR 4/4] Menarik Data Single Adjustment (4 Cabang - Last 1 Month)...")
    url_single = "https://jezpro.id/adjustment_history_datatables"
    headers = {"Accept": "application/json, text/javascript, */*; q=0.01", "X-Requested-With": "XMLHttpRequest", "Referer": "https://jezpro.id/adjustment"}

    now_wib_dt = datetime.now(WIB)
    start_date_30d = (now_wib_dt - timedelta(days=30)).strftime("%Y-%m-%d")
    today_str = now_wib_dt.strftime("%Y-%m-%d")
    date_range = f"{start_date_30d}|{today_str}"

    now_wib = now_wib_dt.replace(tzinfo=None)
    clean_single_records = []

    for branch_name, b_info in MONITOR_BRANCH_MAP.items():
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
                if res.status_code != 200: break
                data_json = res.json()
                data_chunk = data_json.get("data", [])
                if not data_chunk: break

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
                    if not is_need_approval: continue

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

    print(f"   -> Ditemukan {len(clean_single_records)} Single Adjustment Butuh Approval.")
    return clean_single_records

# --- E. PUSH KE SUPABASE (6 TABEL WAREHOUSE MONITOR) ---
def push_monitor_to_supabase(staging_data, tf_headers, tf_items, ma_headers, ma_items, single_items):
    print("🚀 [MONITOR -> SUPABASE] Mengosongkan data lama & mengunggah sinkronisasi...")

    # 1. Staging Waiting
    requests.delete(f"{SUPABASE_URL}/rest/v1/jezpro_waiting_staging?plst_id=gt.0", headers=HEADERS_SB)
    if staging_data:
        for i in range(0, len(staging_data), 100):
            requests.post(f"{SUPABASE_URL}/rest/v1/jezpro_waiting_staging", json=staging_data[i:i+100], headers=HEADERS_SB)
    print(f"   ✅ [1/6] Staging Waiting: {len(staging_data)} baris disimpan.")

    # 2. Transfer Headers
    requests.delete(f"{SUPABASE_URL}/rest/v1/jezpro_transfer_headers?stf_code=neq.", headers=HEADERS_SB)
    if tf_headers:
        for i in range(0, len(tf_headers), 200):
            requests.post(f"{SUPABASE_URL}/rest/v1/jezpro_transfer_headers", json=tf_headers[i:i+200], headers=HEADERS_SB)
    print(f"   ✅ [2/6] Transfer Headers: {len(tf_headers)} dokumen disimpan.")

    # 3. Transfer Items
    requests.delete(f"{SUPABASE_URL}/rest/v1/jezpro_transfer_items?id=gt.0", headers=HEADERS_SB)
    if tf_items:
        for i in range(0, len(tf_items), 200):
            requests.post(f"{SUPABASE_URL}/rest/v1/jezpro_transfer_items", json=tf_items[i:i+200], headers=HEADERS_SB)
    print(f"   ✅ [3/6] Transfer Items: {len(tf_items)} item disimpan.")

    # 4. Mass Adjustment Headers
    requests.delete(f"{SUPABASE_URL}/rest/v1/jezpro_adjustment_headers?ma_id=gt.0", headers=HEADERS_SB)
    if ma_headers:
        for i in range(0, len(ma_headers), 200):
            requests.post(f"{SUPABASE_URL}/rest/v1/jezpro_adjustment_headers", json=ma_headers[i:i+200], headers=HEADERS_SB)
    print(f"   ✅ [4/6] MADJ Headers: {len(ma_headers)} dokumen disimpan.")

    # 5. Mass Adjustment Items
    requests.delete(f"{SUPABASE_URL}/rest/v1/jezpro_adjustment_items?id=gt.0", headers=HEADERS_SB)
    if ma_items:
        for i in range(0, len(ma_items), 200):
            requests.post(f"{SUPABASE_URL}/rest/v1/jezpro_adjustment_items", json=ma_items[i:i+200], headers=HEADERS_SB)
    print(f"   ✅ [5/6] MADJ Items: {len(ma_items)} item disimpan.")

    # 6. Single Adjustments
    requests.delete(f"{SUPABASE_URL}/rest/v1/jezpro_single_adjustments?id=gt.0", headers=HEADERS_SB)
    if single_items:
        for i in range(0, len(single_items), 200):
            requests.post(f"{SUPABASE_URL}/rest/v1/jezpro_single_adjustments", json=single_items[i:i+200], headers=HEADERS_SB)
    print(f"   ✅ [6/6] Single Adjustments: {len(single_items)} baris disimpan.\n")

def run_module_warehouse_monitor(session):
    print(f"\n📊 [{datetime.now(WIB).strftime('%H:%M:%S')}] [MONITOR] Memulai Sinkronisasi Warehouse Activity Monitor Lengkap (All Area)...")
    stg = fetch_staging_data(session)
    tf_h, tf_i = fetch_transfer_data(session)
    ma_h, ma_i = fetch_mass_adjustment_data(session)
    sng = fetch_single_adjustment_data(session)
    push_monitor_to_supabase(stg, tf_h, tf_i, ma_h, ma_i, sng)

# ==============================================================================
# MODUL 3: EKSPOR STOK & SALES 2 BULAN TERAKHIR (SURABAYA, SIDOARJO, SEMARANG)
# ==============================================================================
TARGET_SALES_BRANCHES = [
    {"st_id": 3, "branch": "JEZ SURABAYA", "cache_id": "SURABAYA_SALES_90D"},
    {"st_id": 8, "branch": "JEZ SIDOARJO", "cache_id": "SIDOARJO_SALES_90D"},
    {"st_id": 53, "branch": "JEZ SEMARANG", "cache_id": "SEMARANG_SALES_90D"}
]

def fetch_branch_sales_90days(session, st_id, branch_name, cache_id):
    now_dt = datetime.now(WIB)
    # Rentang 2 bulan terakhir (60 hari)
    start_date = now_dt - timedelta(days=60)
    p_start = start_date.strftime('%Y-%m-%d')
    p_end = now_dt.strftime('%Y-%m-%d')
    date_param = f"{p_start}|{p_end}"

    print(f"\n   ⏳ [HEAVY] Menghitung rekap sales 2 bulan {branch_name} ({p_start} s/d {p_end})...")

    # 1. Pastikan Sesi Jezpro Masih Aktif Sebelum Scraping Sales
    try:
        chk = session.get("https://jezpro.id/stock_tracking", timeout=15)
        if chk.status_code in [401, 419] or "login" in chk.url:
            print("      🔄 Sesi login Jezpro kedaluwarsa, melakukan relogin...")
            relogin_jezpro(session)
    except Exception:
        relogin_jezpro(session)

    url_dt = "https://jezpro.id/stock_tracking_datatables"
    headers_dt = {
        "Accept": "application/json, text/javascript, */*; q=0.01",
        "X-Requested-With": "XMLHttpRequest",
        "Referer": "https://jezpro.id/stock_tracking"
    }

    sales_by_sku = {}
    total_raw_rows = 0

    start_row = 0
    batch_size = 1000  # Diturunkan ke 1000 agar stabil dan tidak 504 Timeout
    total_expected = 999999
    draw_count = 1

    while start_row < total_expected:
        # Parameter resmi yang sesuai dengan Datatables Jezpro
        params = {
            "draw": str(draw_count),
            "columns[0][data]": "DT_RowIndex", "columns[0][name]": "plst_id", "columns[0][orderable]": "false",
            "columns[1][data]": "datetime", "columns[1][name]": "plst_created", "columns[1][orderable]": "true",
            "columns[2][data]": "ps_barcode", "columns[2][name]": "ps_barcode", "columns[2][orderable]": "true",
            "columns[3][data]": "article", "columns[3][name]": "p_name", "columns[3][orderable]": "true",
            "columns[4][data]": "invoice", "columns[4][name]": "p_name", "columns[4][orderable]": "true",
            "columns[5][data]": "cust_name", "columns[5][name]": "cust_name", "columns[5][orderable]": "true",
            "columns[6][data]": "qty", "columns[6][name]": "p_name", "columns[6][orderable]": "true",
            "columns[7][data]": "product_location", "columns[7][name]": "pl_code", "columns[7][orderable]": "true",
            "columns[8][data]": "status", "columns[8][name]": "plst_status", "columns[8][orderable]": "true",
            "columns[9][data]": "instock_source", "columns[9][name]": "instock_source_status",
            "order[0][column]": "1", "order[0][dir]": "desc",  # Urutkan berdasarkan kolom 1 (datetime), bukan kolom 0
            "start": str(start_row), "length": str(batch_size),
            "status": "", "st_id": str(st_id), "date": date_param
        }

        try:
            res_s = session.get(url_dt, params=params, headers=headers_dt, timeout=45)

            # Jika terkena logout di tengah pagination
            if res_s.status_code in [401, 419] or "login" in res_s.url:
                print(f"      🔄 Sesi terputus pada batch start={start_row}, relogin...")
                if relogin_jezpro(session):
                    res_s = session.get(url_dt, params=params, headers=headers_dt, timeout=45)

            if res_s.status_code != 200:
                print(f"      ⚠️ Gagal ambil batch start={start_row} (HTTP {res_s.status_code})")
                break

            j_data = res_s.json()
            chunk = j_data.get("data", [])
            
            # Parsing aman untuk total data (menghindari error int vs str)
            total_expected = safe_int(j_data.get("recordsFiltered") or j_data.get("recordsTotal"), 0)

            if not chunk:
                break

            for item in chunk:
                # Kompatibel untuk response item berbentuk Dict maupun List
                status_raw = ""
                raw_sku = ""
                raw_qty = 1
                inv_val = ""
                raw_art = ""

                if isinstance(item, dict):
                    status_raw = strip_html(item.get("status") or item.get("plst_status") or "").upper()
                    raw_sku = strip_html(item.get("ps_barcode") or item.get("barcode") or item.get("sku") or "")
                    raw_qty = item.get("qty")
                    inv_val = strip_html(item.get("invoice") or "").upper()
                    raw_art = item.get("article") or item.get("p_name") or ""
                elif isinstance(item, list) and len(item) > 8:
                    status_raw = strip_html(item[8]).upper()
                    raw_sku = strip_html(item[2])
                    raw_qty = item[6]
                    inv_val = strip_html(item[4]).upper()
                    raw_art = item[3]

                if "DONE" not in status_raw:
                    continue

                sku = raw_sku.split('.')[0].strip().upper()
                if not sku or sku in ["-", "NAN", "NONE", "NULL", ""]:
                    continue

                qty_val = safe_int(raw_qty, 1)
                is_online = ("INV" not in inv_val)

                if sku not in sales_by_sku:
                    sales_by_sku[sku] = {
                        "SKU": sku,
                        "ARTICLE": clean_article_name(raw_art),
                        "SALES_OFFLINE": 0,
                        "SALES_ONLINE": 0,
                        "TOTAL_SALES": 0
                    }

                if is_online:
                    sales_by_sku[sku]["SALES_ONLINE"] += qty_val
                else:
                    sales_by_sku[sku]["SALES_OFFLINE"] += qty_val
                sales_by_sku[sku]["TOTAL_SALES"] += qty_val
                total_raw_rows += 1

            start_row += len(chunk)
            draw_count += 1
            time.sleep(0.04)

        except Exception as e_batch:
            print(f"      ⚠️ Terjadi error saat membaca batch {start_row}: {e_batch}")
            break

    summary_sales = list(sales_by_sku.values())

    # 2. Simpan ke Supabase (Hapus Baris Lama Terlebih Dahulu agar Tidak Error 409 Conflict)
    if summary_sales:
        payload = {
            "id": cache_id,
            "branch": branch_name,
            "period_start": p_start,
            "period_end": p_end,
            "updated_at": datetime.now(WIB).isoformat(),
            "total_rows": total_raw_rows,
            "sales_data": summary_sales
        }

        # Bersihkan record lama untuk id cabang ini
        try:
            requests.delete(
                f"{SUPABASE_URL}/rest/v1/balancing_sales_cache?id=eq.{cache_id}",
                headers=HEADERS_SB,
                timeout=15
            )
        except Exception:
            pass

        # Insert data baru yang bersih
        res_sb = requests.post(
            f"{SUPABASE_URL}/rest/v1/balancing_sales_cache",
            headers=HEADERS_SB,
            json=payload,
            timeout=120
        )

        if res_sb.status_code in [200, 201, 204]:
            print(f"   ✅ [HEAVY] Rekap Sales {branch_name} Berhasil Disimpan ke Supabase! ({len(summary_sales):,} SKU terdeteksi, {total_raw_rows:,} baris)")
        else:
            print(f"   ❌ [HEAVY] Gagal simpan ke Supabase ({res_sb.status_code}): {res_sb.text}")
    else:
        print(f"   ⚠️ [HEAVY] Tidak ada data transaksi sales 'DONE' ditemukan untuk {branch_name} dalam 2 bulan terakhir.")
def run_module_exports_and_balancing(session):
    print(f"\n📦 [{datetime.now(WIB).strftime('%H:%M:%S')}] [HEAVY] Memulai Ekspor Stok Excel Seluruh Cabang...")
    buffer_transit_all = []

    for branch_name, info in BRANCH_MAP.items():
        st_id = info["st_id"]
        db_id = info["db_id"]
        try:
            print(f"   ⏳ [HEAVY] Mengunduh template stok: {branch_name}...")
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
                        final_url = loc; break
                if final_url: excel_bytes = requests.get(final_url, timeout=300).content
            else:
                excel_bytes = r_exp.content

            if excel_bytes and excel_bytes[:1] != b"<":
                df_stk = pd.read_excel(io.BytesIO(excel_bytes))
                df_stk["STORE_NAME"] = branch_name
                payload = df_stk.fillna("").to_dict(orient="records")
                now_iso = datetime.now(WIB).isoformat()

                # 1. Simpan Full Stock Cache (untuk Balancing, Reloc Koli, Percentage Display)
                requests.post(f"{SUPABASE_URL}/rest/v1/stock_live_cache", headers=HEADERS_SB, json={
                    "id": db_id, "branch": branch_name, "updated_at": now_iso,
                    "total_rows": len(payload), "stock_data": payload
                }, timeout=120)

                # 2. Pre-compute Metadata Ringan (~2 KB) agar Shiny tidak perlu tarik 10 MB cuma buat ambil BIN / Total Qty
                col_bin = next((c for c in df_stk.columns if str(c).strip().upper() in ["BIN", "LOKASI"]), df_stk.columns[1] if df_stk.shape[1] > 1 else df_stk.columns[0])
                col_sku = next((c for c in df_stk.columns if str(c).strip().upper() in ["SKU", "BARCODE"]), df_stk.columns[2] if df_stk.shape[1] > 2 else df_stk.columns[0])
                col_brand = next((c for c in df_stk.columns if "BRAND" in str(c).strip().upper()), df_stk.columns[3] if df_stk.shape[1] > 3 else None)
                col_item = next((c for c in df_stk.columns if any(k in str(c).strip().upper() for k in ["ITEM NAME", "ARTIKEL"])), df_stk.columns[4] if df_stk.shape[1] > 4 else None)
                col_var = next((c for c in df_stk.columns if any(k in str(c).strip().upper() for k in ["VARIANT", "SIZE"])), df_stk.columns[5] if df_stk.shape[1] > 5 else None)
                col_sub = next((c for c in df_stk.columns if "SUB KATEGORI" in str(c).strip().upper()), df_stk.columns[6] if df_stk.shape[1] > 6 else None)
                col_qty = next((c for c in df_stk.columns if str(c).strip().upper() in ["QTY SYSTEM", "QTY SYS", "QTY"]), df_stk.columns[9] if df_stk.shape[1] > 9 else df_stk.columns[-1])

                bin_s = df_stk[col_bin].fillna("").astype(str).str.strip().str.upper()
                qty_s = pd.to_numeric(df_stk[col_qty], errors="coerce").fillna(0).astype(int)

                unique_bins = sorted([b for b in bin_s.unique() if b and b not in ["NAN", "NONE", "-"]])
                total_stock_qty = int(qty_s.sum())

                requests.post(f"{SUPABASE_URL}/rest/v1/stock_live_cache", headers=HEADERS_SB, json={
                    "id": f"{db_id}_META", "branch": "SYSTEM_META", "updated_at": now_iso,
                    "total_rows": total_stock_qty,
                    "stock_data": [{"unique_bins": unique_bins, "total_stock_qty": total_stock_qty}]
                }, timeout=30)

                # 3. Ekstrak hanya baris Buffer/Transit (Tab 4 Warehouse Monitor)
                mask_buf = bin_s.str.contains(r"KARANTINA|INB|INBOUND|PUTAWAY|OUT|OUTBOUND|GAGAL QC|QC|REFUND", na=False, regex=True) & (qty_s > 0)
                if mask_buf.any():
                    df_buf = df_stk[mask_buf]
                    for idx_b, r_b in df_buf.iterrows():
                        b_val = str(bin_s.loc[idx_b])
                        matched_types = []
                        if "KARANTINA" in b_val: matched_types.append("KARANTINA")
                        if "INB" in b_val or "INBOUND" in b_val: matched_types.append("INBOUND")
                        if "PUTAWAY" in b_val: matched_types.append("PUTAWAY")
                        if "OUT" in b_val or "OUTBOUND" in b_val: matched_types.append("OUT")
                        if "GAGAL QC" in b_val or "QC" in b_val: matched_types.append("GAGAL QC")
                        if "REFUND" in b_val: matched_types.append("REFUND")
                        if matched_types:
                            buffer_transit_all.append({
                                "branch": branch_name,
                                "tipe_bin": " / ".join(matched_types),
                                "bin": b_val,
                                "sku": clean_sku_key(r_b[col_sku]) or "-",
                                "item_name": str(r_b[col_item]).strip() if col_item else "-",
                                "brand": str(r_b[col_brand]).strip().upper() if col_brand else "-",
                                "variant": str(r_b[col_var]).strip().upper() if col_var else "-",
                                "sub_kategori": str(r_b[col_sub]).strip().upper() if col_sub else "-",
                                "qty": int(qty_s.loc[idx_b])
                            })

                if st_id == STORE_ID_SURABAYA:
                    requests.post(f"{SUPABASE_URL}/rest/v1/balancing_stock_cache", headers=HEADERS_SB, json={
                        "id": "SURABAYA_BALANCING_STOCK", "branch": BRANCH_SURABAYA,
                        "updated_at": now_iso, "total_rows": len(payload),
                        "stock_data": payload
                    }, timeout=120)
                print(f"   ✅ [HEAVY] {branch_name} berhasil di-cache ({len(payload)} baris + _META).")
        except Exception as e:
            print(f"   ⚠️ [HEAVY] Gagal ekspor {branch_name}: {e}")

    # Simpan ringkasan Tab 4 (Outstanding Items) ke 1 record kecil (~150 KB, bukan 40 MB!)
    try:
        requests.post(f"{SUPABASE_URL}/rest/v1/stock_live_cache", headers=HEADERS_SB, json={
            "id": "BUFFER_TRANSIT_LATEST",
            "branch": "SYSTEM_META",
            "updated_at": datetime.now(WIB).isoformat(),
            "total_rows": len(buffer_transit_all),
            "stock_data": buffer_transit_all
        }, timeout=60)
        print(f"   ✅ [HEAVY] BUFFER_TRANSIT_LATEST tersimpan ({len(buffer_transit_all):,} baris).")
    except Exception as e_buf:
        print(f"   ⚠️ [HEAVY] Gagal simpan BUFFER_TRANSIT_LATEST: {e_buf}")

    for b_sales in TARGET_SALES_BRANCHES:
        try:
            fetch_branch_sales_90days(session, b_sales["st_id"], b_sales["branch"], b_sales["cache_id"])
        except Exception as e:
            print(f"   ⚠️ [HEAVY] Gagal balancing sales {b_sales['branch']}: {e}")

    print(f"✅ [{datetime.now(WIB).strftime('%H:%M:%S')}] [HEAVY] Seluruh rangkaian ekspor berat selesai!")

def thread_instock_worker(session):
    while True:
        try:
            run_module_instock_daily(session)
        except Exception as e:
            print(f"⚠️ [INSTOCK SBY Error]: {e}")
        time.sleep(45)

# ==============================================================================
# MAIN ORCHESTRATOR (HANYA JALAN DI JAM KHUSUS: 15:20, 21:20, 21:50 WIB)
# ==============================================================================
if __name__ == "__main__":
    print("=" * 80)
    print("🚀 MASTER LOCAL ORCHESTRATOR: JEZPRO -> SUPABASE (SCHEDULED ONLY)")
    print("   Jadwal Khusus Monitor & Heavy Export: 15:20, 21:20, 21:50 WIB")
    print("=" * 80)

    jez = create_jezpro_session()

    t_instock = threading.Thread(target=thread_instock_worker, args=(jez,), daemon=True)
    t_instock.start()
    print("🧵 [BACKGROUND THREAD] Instock Surabaya AKTIF mandiri tiap 45 detik.\n")

    SPECIAL_TIMES = {(15, 20), (21, 20), (21, 50)}
    triggered_slots = set()
    last_standby_log = 0

    while True:
        curr = time.time()
        now_wib = datetime.now(WIB)
        slot_key = f"{now_wib.strftime('%Y-%m-%d')}_{now_wib.hour:02d}:{now_wib.minute:02d}"

        if (now_wib.hour, now_wib.minute) in SPECIAL_TIMES and slot_key not in triggered_slots:
            triggered_slots.add(slot_key)
            print(f"\n⏰ [{now_wib.strftime('%H:%M:%S')}] Memasuki jam khusus ({now_wib.hour:02d}:{now_wib.minute:02d} WIB)...")

            try:
                run_module_warehouse_monitor(jez)
            except Exception as e:
                print(f"❌ [MONITOR Error]: {e}")

            try:
                run_module_exports_and_balancing(jez)
            except Exception as e:
                print(f"❌ [HEAVY Error]: {e}")

        if curr - last_standby_log >= 300:
            print(f"💤 [{now_wib.strftime('%H:%M:%S')}] [STANDBY] Menunggu jam khusus berikutnya (15:20 / 21:20 / 21:50 WIB).")
            last_standby_log = curr

        time.sleep(10)
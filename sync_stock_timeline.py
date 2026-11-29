import os
import io
import sys
import time
import requests
import pandas as pd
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

# 3 Cabang Target: Surabaya, Sidoarjo, Semarang
TARGET_BRANCHES = [
    {"st_id": 3,  "branch": "JEZ SURABAYA", "code": "SURABAYA", "display": "Surabaya"},
    {"st_id": 8,  "branch": "JEZ SIDOARJO", "code": "SIDOARJO", "display": "Sidoarjo"},
    {"st_id": 53, "branch": "JEZ SEMARANG", "code": "SEMARANG", "display": "Semarang"},
]

HEADERS_SB = {
    "apikey": SUPABASE_KEY,
    "Authorization": f"Bearer {SUPABASE_KEY}",
    "Content-Type": "application/json",
    "Prefer": "resolution=merge-duplicates"
}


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
    session.get("https://jezpro.id/mass_adjustment", timeout=20)
    print("✅ Berhasil login & inisialisasi halaman mass_adjustment!")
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
        session.get("https://jezpro.id/mass_adjustment", timeout=20)
        print("✅ Berhasil login ulang ke Jezpro!")
        return True
    except Exception as e:
        print(f"❌ Gagal login ulang: {e}")
        return False


# ==============================================================================
# LOGIKA PEMILIHAN SLOT ROLLING (4 TIMELINE PER CABANG)
# ==============================================================================
def resolve_target_slot(branch_name, branch_code, phase, today_str):
    """
    Menentukan slot (1 atau 2) untuk cabang & phase ('BEFORE' / 'AFTER'):
    - Jika slot untuk tanggal hari ini sudah ada -> timpa slot tersebut.
    - Jika masih ada slot kosong (1 atau 2) -> isi slot kosong.
    - Jika 2 slot penuh -> timpa slot dengan snapshot_date paling tua.
    """
    url_chk = (
        f"{SUPABASE_URL}/rest/v1/jezpro_stock_snapshots"
        f"?select=id,slot_no,snapshot_date"
        f"&branch=eq.{requests.utils.quote(branch_name)}"
        f"&phase=eq.{phase}"
    )
    existing_by_slot = {}
    try:
        res = requests.get(url_chk, headers=HEADERS_SB, timeout=20)
        if res.status_code == 200:
            for row in res.json():
                s_no = int(row.get("slot_no", 0))
                if s_no in (1, 2):
                    existing_by_slot[s_no] = row
    except Exception as e:
        print(f"   ⚠️ Gagal cek slot Supabase ({branch_name} {phase}): {e}")

    # 1. Jika tanggal hari ini sudah tercatat di salah satu slot, timpa slot itu
    for s_no in (1, 2):
        if s_no in existing_by_slot and existing_by_slot[s_no].get("snapshot_date") == today_str:
            return s_no, f"{branch_code}_{phase}_{s_no}", existing_by_slot[s_no].get("snapshot_date")

    # 2. Jika slot 1 atau slot 2 masih belum ada
    if 1 not in existing_by_slot:
        return 1, f"{branch_code}_{phase}_1", "SLOT BARU"
    if 2 not in existing_by_slot:
        return 2, f"{branch_code}_{phase}_2", "SLOT BARU"

    # 3. Keduanya penuh -> timpa yang snapshot_date-nya paling lama
    date_1 = existing_by_slot[1].get("snapshot_date") or "0000-00-00"
    date_2 = existing_by_slot[2].get("snapshot_date") or "0000-00-00"
    target_slot = 1 if date_1 <= date_2 else 2
    replaced_date = date_1 if target_slot == 1 else date_2
    return target_slot, f"{branch_code}_{phase}_{target_slot}", replaced_date


# ==============================================================================
# DOWNLOAD EXCEL STOK & SIMPAN KE SUPABASE
# ==============================================================================
def export_branch_stock_excel(session, st_id, branch_name):
    url_exp = f"https://jezpro.id/export_mass_adjustment_template?st_id={st_id}&psc_id=&br_id=&pl_id=&qty_filter=1"
    headers_exp = {"Referer": "https://jezpro.id/mass_adjustment"}

    r_exp = session.get(url_exp, headers=headers_exp, timeout=300)
    if r_exp.status_code in [401, 419] or "login" in r_exp.url:
        if relogin_jezpro(session):
            r_exp = session.get(url_exp, headers=headers_exp, timeout=300)

    excel_bytes = None
    content_type = r_exp.headers.get("Content-Type", "")

    if "application/json" in content_type:
        notif_id = r_exp.json().get("notification_id")
        if not notif_id:
            raise Exception(f"notification_id kosong untuk {branch_name}")
        check_url = f"https://jezpro.id/notifications/{notif_id}/open-export"
        final_url = ""
        for _ in range(30):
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

    if not excel_bytes or excel_bytes[:1] == b"<":
        raise Exception(f"File Excel tidak valid untuk {branch_name}")

    df_stk = pd.read_excel(io.BytesIO(excel_bytes))
    df_stk["STORE_NAME"] = branch_name
    return df_stk.fillna("").to_dict(orient="records")


def run_stock_snapshot(session, phase, schedule_time):
    now_wib = datetime.now(WIB)
    today_str = now_wib.strftime("%Y-%m-%d")
    tgl_display = now_wib.strftime("%d/%m/%Y")

    print(f"\n📦 [{now_wib.strftime('%H:%M:%S')}] Memulai Scraping Stock {phase} ({schedule_time} WIB) untuk 3 Cabang...")

    # Pastikan sesi masih aktif
    try:
        chk = session.get("https://jezpro.id/mass_adjustment", timeout=20)
        if chk.status_code in [401, 419] or "login" in chk.url:
            relogin_jezpro(session)
    except Exception:
        relogin_jezpro(session)

    for info in TARGET_BRANCHES:
        st_id = info["st_id"]
        branch_name = info["branch"]
        branch_code = info["code"]
        branch_display = info["display"]

        try:
            print(f"   ⏳ Mengunduh stok {branch_name}...")
            stock_payload = export_branch_stock_excel(session, st_id, branch_name)

            slot_no, row_id, replaced_info = resolve_target_slot(branch_name, branch_code, phase, today_str)
            timeline_label = f"{tgl_display} {branch_display} {schedule_time}"

            sb_body = {
                "id": row_id,
                "st_id": st_id,
                "branch": branch_name,
                "phase": phase,
                "schedule_time": schedule_time,
                "slot_no": slot_no,
                "snapshot_date": today_str,
                "timeline_label": timeline_label,
                "total_rows": len(stock_payload),
                "stock_data": stock_payload,
                "updated_at": datetime.now(WIB).isoformat(),
            }

            res_sb = requests.post(
                f"{SUPABASE_URL}/rest/v1/jezpro_stock_snapshots",
                headers=HEADERS_SB,
                json=sb_body,
                timeout=180,
            )

            if res_sb.status_code in [200, 201, 204]:
                print(
                    f"   ✅ [{timeline_label}] Tersimpan ke slot '{row_id}' "
                    f"(Timpa: {replaced_info}, {len(stock_payload):,} baris)."
                )
            else:
                print(f"   ❌ Gagal simpan {branch_name} ({res_sb.status_code}): {res_sb.text}")

        except Exception as e:
            print(f"   ⚠️ Gagal scraping stok {branch_name}: {e}")

    print(f"🏁 [{datetime.now(WIB).strftime('%H:%M:%S')}] Snapshot Stock {phase} ({schedule_time}) selesai!\n")


# ==============================================================================
# MAIN SCHEDULER: JAM 06.00 WIB (BEFORE) & JAM 23.00 WIB (AFTER)
# ==============================================================================
if __name__ == "__main__":
    print("=" * 78)
    print("🚀 STANDALONE SCRAPER: STOCK TIMELINE (SURABAYA, SIDOARJO, SEMARANG)")
    print("   Jadwal Otomatis: 06:00 WIB (BEFORE) & 23:00 WIB (AFTER) | 4 Slot/Cabang")
    print("=" * 78)

    jez_session = create_jezpro_session()
    last_before_date = ""
    last_after_date = ""
    last_standby_log = 0

    # Opsional untuk tes langsung sekarang: jalankan `python sync_stock_timeline.py --test-now`
    if "--test-now" in sys.argv:
        now_test = datetime.now(WIB)
        if now_test.hour >= 18:
            run_stock_snapshot(jez_session, phase="AFTER", schedule_time="23.00")
        else:
            run_stock_snapshot(jez_session, phase="BEFORE", schedule_time="06.00")

    while True:
        now_wib = datetime.now(WIB)
        today_str = now_wib.strftime("%Y-%m-%d")
        curr_ts = time.time()

        # 1. Jadwal BEFORE: Pukul 06:00 WIB
        if now_wib.hour == 6 and now_wib.minute == 0 and last_before_date != today_str:
            try:
                run_stock_snapshot(jez_session, phase="BEFORE", schedule_time="06.00")
                last_before_date = today_str
            except Exception as e:
                print(f"❌ [BEFORE 06:00 Error]: {e}")

        # 2. Jadwal AFTER: Pukul 23:00 WIB
        if now_wib.hour == 23 and now_wib.minute == 0 and last_after_date != today_str:
            try:
                run_stock_snapshot(jez_session, phase="AFTER", schedule_time="23.00")
                last_after_date = today_str
            except Exception as e:
                print(f"❌ [AFTER 23:00 Error]: {e}")

        # Log standby setiap 10 menit
        if curr_ts - last_standby_log >= 600:
            print(
                f"💤 [{now_wib.strftime('%H:%M:%S')}] Standby jadwal 06:00 & 23:00 WIB "
                f"(Last BEFORE: {last_before_date or '-'} | Last AFTER: {last_after_date or '-'})"
            )
            last_standby_log = curr_ts

        time.sleep(15)
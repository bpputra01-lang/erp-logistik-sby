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
# CEK & PENENTUAN SLOT ROLLING (FAIL-SAFE)
# ==============================================================================
def fetch_existing_slots(branch_name, phase):
    """
    Mengambil status slot di Supabase untuk (branch, phase).
    Raise exception jika gagal konek agar tidak salah menimpa slot!
    """
    url_chk = (
        f"{SUPABASE_URL}/rest/v1/jezpro_stock_snapshots"
        f"?select=id,slot_no,snapshot_date"
        f"&branch=eq.{requests.utils.quote(branch_name)}"
        f"&phase=eq.{phase}"
    )
    res = requests.get(url_chk, headers=HEADERS_SB, timeout=20)
    if res.status_code != 200:
        raise Exception(f"Supabase GET slot error HTTP {res.status_code}: {res.text}")

    existing_by_slot = {}
    for row in res.json():
        s_no = int(row.get("slot_no", 0))
        if s_no in (1, 2):
            existing_by_slot[s_no] = row
    return existing_by_slot


def has_snapshot_for_today(existing_by_slot, today_str):
    for s_no in (1, 2):
        if s_no in existing_by_slot and existing_by_slot[s_no].get("snapshot_date") == today_str:
            return True
    return False


def resolve_target_slot(existing_by_slot, branch_code, phase, today_str):
    """
    Menentukan slot (1 atau 2) sesuai aturan rolling 2 hari:
    - Jika tanggal hari ini sudah ada -> timpa slot hari ini.
    - Jika masih ada slot kosong (1 atau 2) -> isi slot kosong.
    - Jika 2 slot penuh -> timpa slot dengan snapshot_date paling lama.
    """
    for s_no in (1, 2):
        if s_no in existing_by_slot and existing_by_slot[s_no].get("snapshot_date") == today_str:
            return s_no, f"{branch_code}_{phase}_{s_no}", existing_by_slot[s_no].get("snapshot_date")

    if 1 not in existing_by_slot:
        return 1, f"{branch_code}_{phase}_1", "SLOT BARU"
    if 2 not in existing_by_slot:
        return 2, f"{branch_code}_{phase}_2", "SLOT BARU"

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


_COMPLETED_SNAPSHOTS = {}  # {(branch_name, phase): "YYYY-MM-DD"}

def run_stock_snapshot(session, phase, schedule_time, force_overwrite=False, cooldown_map=None):
    now_wib = datetime.now(WIB)
    today_str = now_wib.strftime("%Y-%m-%d")
    tgl_display = now_wib.strftime("%d/%m/%Y")
    now_ts = time.time()

    pending_branches = []
    for info in TARGET_BRANCHES:
        b_name = info["branch"]
        if not force_overwrite and _COMPLETED_SNAPSHOTS.get((b_name, phase)) == today_str:
            continue

        if cooldown_map is not None:
            last_fail = cooldown_map.get((b_name, phase), 0)
            if now_ts - last_fail < 180:
                continue

        try:
            existing_by_slot = fetch_existing_slots(b_name, phase)
        except Exception as e:
            print(f"⚠️ [{now_wib.strftime('%H:%M:%S')}] Gagal cek Supabase ({b_name} {phase}), tunda dulu: {e}")
            if cooldown_map is not None:
                cooldown_map[(b_name, phase)] = now_ts
            continue

        if force_overwrite or not has_snapshot_for_today(existing_by_slot, today_str):
            pending_branches.append((info, existing_by_slot))
        else:
            _COMPLETED_SNAPSHOTS[(b_name, phase)] = today_str

    if not pending_branches:
        return False  # Semua cabang untuk phase & tanggal hari ini sudah lengkap

    print(f"\n📦 [{now_wib.strftime('%H:%M:%S')}] Menjalankan Stock {phase} ({schedule_time} WIB) untuk {len(pending_branches)} cabang...")

    try:
        chk = session.get("https://jezpro.id/mass_adjustment", timeout=20)
        if chk.status_code in [401, 419] or "login" in chk.url:
            relogin_jezpro(session)
    except Exception:
        relogin_jezpro(session)

    for info, existing_by_slot in pending_branches:
        st_id = info["st_id"]
        branch_name = info["branch"]
        branch_code = info["code"]
        branch_display = info["display"]

        try:
            print(f"   ⏳ Mengunduh stok {branch_name}...")
            stock_payload = export_branch_stock_excel(session, st_id, branch_name)

            slot_no, row_id, replaced_info = resolve_target_slot(existing_by_slot, branch_code, phase, today_str)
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
                _COMPLETED_SNAPSHOTS[(branch_name, phase)] = today_str
                print(
                    f"   ✅ [{timeline_label}] Tersimpan ke slot '{row_id}' "
                    f"(Timpa: {replaced_info}, {len(stock_payload):,} baris)."
                )
            else:
                print(f"   ❌ Gagal simpan {branch_name} ({res_sb.status_code}): {res_sb.text}")
                if cooldown_map is not None:
                    cooldown_map[(branch_name, phase)] = time.time()

        except Exception as e:
            print(f"   ⚠️ Gagal scraping stok {branch_name}: {e}")
            if cooldown_map is not None:
                cooldown_map[(branch_name, phase)] = time.time()

    print(f"🏁 [{datetime.now(WIB).strftime('%H:%M:%S')}] Proses Stock {phase} ({schedule_time}) selesai!\n")
    return True


# ==============================================================================
# MAIN SCHEDULER DENGAN CATCH-UP AMAN
# ==============================================================================
if __name__ == "__main__":
    print("=" * 78)
    print("🚀 STANDALONE SCRAPER: STOCK TIMELINE + CATCH-UP (SBY, SDA, SMG)")
    print("   Window BEFORE (06.00): 06:00 - 21:59 WIB")
    print("   Window AFTER  (23.00): 23:00 - 23:59 WIB")
    print("=" * 78)

    # Retry login di awal jika laptop baru bangun dan Wi-Fi belum siap
    jez_session = None
    while jez_session is None:
        try:
            jez_session = create_jezpro_session()
        except Exception as e:
            print(f"⚠️ Gagal login awal ({e}), coba lagi 15 detik...")
            time.sleep(15)

    if "--test-now" in sys.argv:
        now_test = datetime.now(WIB)
        if now_test.hour >= 18:
            run_stock_snapshot(jez_session, phase="AFTER", schedule_time="23.00", force_overwrite=True)
        else:
            run_stock_snapshot(jez_session, phase="BEFORE", schedule_time="06.00", force_overwrite=True)

    cooldown_map = {}
    last_standby_log = 0

    while True:
        now_wib = datetime.now(WIB)
        curr_ts = time.time()

        # 1. Catch-Up / Jadwal BEFORE (06:00 s/d 21:59 WIB)
        if 6 <= now_wib.hour < 22:
            run_stock_snapshot(jez_session, phase="BEFORE", schedule_time="06.00", cooldown_map=cooldown_map)

        # 2. Catch-Up / Jadwal AFTER (23:00 s/d 23:59 WIB)
        elif now_wib.hour == 23:
            run_stock_snapshot(jez_session, phase="AFTER", schedule_time="23.00", cooldown_map=cooldown_map)

        # Log standby setiap 10 menit
        if curr_ts - last_standby_log >= 600:
            print(f"💤 [{now_wib.strftime('%H:%M:%S')}] Standby aktif (cek otomatis Supabase setiap 30 detik).")
            last_standby_log = curr_ts

        time.sleep(30)
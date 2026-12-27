import io
import json
import os
import tempfile
import random
import time
import urllib.parse
from datetime import datetime, timedelta, timezone  # <-- Pastikan ini lengkap
import numpy as np
import pandas as pd
from config import format_datetime_wib, get_supabase, get_supabase_cache, load_data_from_info, safe_int
from shiny import reactive


WIB = timezone(timedelta(hours=7))

class AppState:
    def __init__(self):
        # Navigation & Role
        # Navigation & Role
        self.logged_in = reactive.Value(False)
        self.role = reactive.Value("DC")
        self.branch = reactive.Value("SURABAYA")
        self.user_display_name = reactive.Value("")
        self.username = reactive.Value("")
        self.password = reactive.Value("")
        self.login_timestamp_ms = reactive.Value(0)
        
        # 🌟 1. UBAH DEFAULT MENU KE WAREHOUSE ACTIVITY MONITOR
        self.main_menu = reactive.Value("Warehouse Activity Monitor")

        # Sidebar Dropdowns
        self.sidebar_open = reactive.Value(True)
        # 🌟 2. DROPDOWN MONITORING TERBUKA SECARA DEFAULT
        self.dropdown_monitoring = reactive.Value(True)
        self.dropdown_operational = reactive.Value(False)
        self.dropdown_inventory = reactive.Value(False)
        self.dropdown_auditor = reactive.Value(True) 
        self.dropdown_extras = reactive.Value(False)

        # Modals
        self.is_info_open = reactive.Value(False)
        self.show_success_modal = reactive.Value(False)
        self.show_error_modal = reactive.Value(False)
        self.error_modal_message = reactive.Value("")

        # Database Ongkir
        self.ongkir_spreadsheet_id = "1HwMH0BpQn0hu-m8xoqNIP_XLnokE_cpixjMbIWSIW60"
        self.ongkir_sheet_name = "BARANG_DATANG_SURABAYA"
        self._ongkir_bd_cache = []
        self._ongkir_bd_last_fetch = 0.0
        self.ongkir_gsheet_last_sync = reactive.Value("-")
        self.ongkir_gsheet_status = reactive.Value("Belum sync dari Spreadsheet")

        self.data_list = reactive.Value([])
        self.input_supplier = reactive.Value("")
        self.input_ekspedisi = reactive.Value("")
        self.input_koli = reactive.Value("1")
        self.input_ongkir = reactive.Value("0")
        self.input_tgl = reactive.Value(datetime.now().strftime("%Y-%m-%d"))
        self.filter_ekspedisi = reactive.Value("SEMUA")
        
        # GANTI INI: Gunakan Filter Tanggal Awal & Akhir (Default kosong = tampilkan semua)
        self.filter_tgl_start = reactive.Value("")
        self.filter_tgl_end = reactive.Value("")
        
        self.active_ongkir_tab = reactive.Value("tab_input")
        self.selected_ids = reactive.Value([])
        self.show_delete_modal = reactive.Value(False)

        # Stock Minus
        self.stock_minus_processed = reactive.Value(False)
        self.total_qty_minus = reactive.Value(0)
        self.total_tercover = reactive.Value(0)
        self.total_sisa_adj = reactive.Value(0)
        self.df_minus_awal_headers = reactive.Value([])
        self.df_minus_awal_rows = reactive.Value([])
        self.df_set_up_headers = reactive.Value([])
        self.df_set_up_rows = reactive.Value([])
        self.df_need_adj_headers = reactive.Value([])
        self.df_need_adj_rows = reactive.Value([])
        self._raw_df_minus_awal = pd.DataFrame()
        self._raw_df_set_up = pd.DataFrame()
        self._raw_df_need_adj = pd.DataFrame()

        # Stock Minus (Google Spreadsheet)
        self.sm_spreadsheet_id = "1ZC23E0aM1UL2wTAZnDYvJAQzojr6zW-TshNEsF65eHg"
        self._sm_gsheet_xlsx_bytes = None
        self._sm_gsheet_last_fetch = 0.0
        self.sm_selected_branch = reactive.Value("JEZ SURABAYA")
        self.sm_last_sync_time = reactive.Value("-")

        # Putaway System
        self.area_putaway = reactive.Value("")
        self.putaway_processed = reactive.Value(False)
        self.putaway_qty_system = reactive.Value(0)
        self.putaway_total_setup = reactive.Value(0)
        self.putaway_kurang_setup = reactive.Value(0)
        self.putaway_sisa_stok = reactive.Value(0)
        self.df_comp_headers = reactive.Value([])
        self.df_comp_rows = reactive.Value([])
        self.df_plist_headers = reactive.Value([])
        self.df_plist_rows = reactive.Value([])
        self.df_kurang_headers = reactive.Value([])
        self.df_kurang_rows = reactive.Value([])
        self.df_out_headers = reactive.Value([])
        self.df_out_rows = reactive.Value([])
        self._raw_df_comp = pd.DataFrame()
        self._raw_df_plist = pd.DataFrame()
        self._raw_df_kurang = pd.DataFrame()
        self._raw_df_out = pd.DataFrame()
        self._raw_df_updated = pd.DataFrame()

        # Compare System (Otomatis Google Spreadsheet)
        self.cs_spreadsheet_id = "1CTV1zJnygGWoijRUnHaT28HbK2wKd6FlnAAtXSruML4"
        self._cs_gsheet_xlsx_bytes = None
        self._cs_gsheet_last_fetch = 0.0
        self.cs_selected_branch = reactive.Value("JEZ SURABAYA")
        self.cs_selected_date = reactive.Value((datetime.now(WIB) - timedelta(days=1)).strftime("%Y-%m-%d"))
        self.cs_last_sync_time = reactive.Value("-")
        self.cs_sync_info_text = reactive.Value("Pilih cabang & tanggal kemarin, lalu klik tombol UPDATE untuk menjalankan Compare System.")

        self.compare_sys_processed = reactive.Value(False)
        self.cs_total_checked = reactive.Value(0)
        self.cs_total_diff = reactive.Value(0)
        self.cs_match_count = reactive.Value(0)
        self.cs_unmatch_count = reactive.Value(0)
        self.cs_no_sales_count = reactive.Value(0)
        self.df_cs_headers = reactive.Value([])
        self.df_cs_rows = reactive.Value([])
        self.df_cs_manual_headers = reactive.Value([])
        self.df_cs_manual_rows = reactive.Value([])
        self._raw_df_cs_all = pd.DataFrame()
        self._raw_df_cs_diff = pd.DataFrame()
        self._raw_df_cs_manual = pd.DataFrame()

        #list bin cycle count
        # --- CYCLE COUNT STATE ---
        self.cc_processed = reactive.Value(False)
        self.cc_list_sub = reactive.Value([])
        self.cc_list_brand = reactive.Value([])
        self.cc_list_tier = reactive.Value([])
        self.cc_total_bin = reactive.Value(0)
        self.cc_total_sku = reactive.Value(0)
        self.cc_total_qty = reactive.Value(0)
        self.df_cc_headers = reactive.Value([])
        self.df_cc_rows = reactive.Value([])
        self._raw_df_cc_base = pd.DataFrame()
        self._raw_df_cc_filtered = pd.DataFrame()
        self._cc_col_mapping = {}
        
        # --- PUTAWAY & PICKING AUDIT STATE ---
        self.ppa_processed = reactive.Value(False)
        self.ppa_total_picking_qty = reactive.Value(0)
        self.ppa_unique_picking_bin = reactive.Value(0)
        self.ppa_unique_putaway_bin = reactive.Value(0)
        self.ppa_final_matching_bin = reactive.Value(0)

        self.df_ppa_picking_headers = reactive.Value([])
        self.df_ppa_picking_rows = reactive.Value([])
        self.df_ppa_upicking_headers = reactive.Value([])
        self.df_ppa_upicking_rows = reactive.Value([])
        self.df_ppa_putaway_headers = reactive.Value([])
        self.df_ppa_putaway_rows = reactive.Value([])
        self.df_ppa_uputaway_headers = reactive.Value([])
        self.df_ppa_uputaway_rows = reactive.Value([])
        self.df_ppa_final_headers = reactive.Value([])
        self.df_ppa_final_rows = reactive.Value([])

        self._raw_df_ppa_picking = pd.DataFrame()
        self._raw_df_ppa_upicking = pd.DataFrame()
        self._raw_df_ppa_putaway = pd.DataFrame()
        self._raw_df_ppa_uputaway = pd.DataFrame()
        self._raw_df_ppa_final = pd.DataFrame()

        # --- RELOC KOLI TO KOLI STATE ---
        self.rk_processed = reactive.Value(False)
        self.rk_last_sync = reactive.Value("-")
        self.rk_filter_branch = reactive.Value("SEMUA")
        self.rk_filter_type = reactive.Value("SEMUA")

        self.rk_total_bin = reactive.Value(0)
        self.rk_genap_bin = reactive.Value(0)
        self.rk_reloc_bin = reactive.Value(0)
        self.rk_pct_genap = reactive.Value(0.0)
        self.rk_pct_reloc = reactive.Value(0.0)

        self.rk_kl1_total = reactive.Value(0)
        self.rk_kl1_genap = reactive.Value(0)
        self.rk_kl1_reloc = reactive.Value(0)
        self.rk_kl2_total = reactive.Value(0)
        self.rk_kl2_genap = reactive.Value(0)
        self.rk_kl2_reloc = reactive.Value(0)
        self.rk_other_bin = reactive.Value(0)

        # Delta vs PREV
        self.rk_has_prev = reactive.Value(False)
        self.rk_prev_label = reactive.Value("-")
        self.rk_delta_total_bin = reactive.Value(0)
        self.rk_delta_genap_bin = reactive.Value(0)
        self.rk_delta_reloc_bin = reactive.Value(0)
        self.rk_delta_pct_genap = reactive.Value(0.0)
        self.rk_delta_pct_reloc = reactive.Value(0.0)
        self.rk_delta_kl1_pct_ok = reactive.Value(0.0)
        self.rk_delta_kl2_pct_ok = reactive.Value(0.0)

        self.df_rk_reloc_headers = reactive.Value([])
        self.df_rk_reloc_rows = reactive.Value([])
        self.df_rk_detail_headers = reactive.Value([])
        self.df_rk_detail_rows = reactive.Value([])
        self.df_rk_genap_headers = reactive.Value([])
        self.df_rk_genap_rows = reactive.Value([])
        self.df_rk_other_headers = reactive.Value([])
        self.df_rk_other_rows = reactive.Value([])
        self.df_rk_delta_headers = reactive.Value([])
        self.df_rk_delta_rows = reactive.Value([])

        self._raw_df_rk_bin_base = pd.DataFrame()
        self._raw_df_rk_prev_bin_base = pd.DataFrame()
        self._raw_df_rk_item_base = pd.DataFrame()
        self._raw_df_rk_other_base = pd.DataFrame()
        self._raw_df_rk_reloc = pd.DataFrame()
        self._raw_df_rk_detail = pd.DataFrame()
        self._raw_df_rk_genap = pd.DataFrame()
        self._raw_df_rk_other = pd.DataFrame()
        self._raw_df_rk_delta = pd.DataFrame()

        # --- CYCLE COUNT ANALYZER STATE ---
        self.cca_branch = reactive.Value("SURABAYA")
        self.cca_step1_done = reactive.Value(False)
        self.cca_qty_real_plus = reactive.Value(0)
        self.cca_qty_sys_plus = reactive.Value(0)

        self._cca_scanned_bins = []

        self.df_cca_scan_headers = reactive.Value([])
        self.df_cca_scan_rows = reactive.Value([])
        self.df_cca_stock_headers = reactive.Value([])
        self.df_cca_stock_rows = reactive.Value([])
        self.df_cca_real_headers = reactive.Value([])
        self.df_cca_real_rows = reactive.Value([])
        self.df_cca_sys_headers = reactive.Value([])
        self.df_cca_sys_rows = reactive.Value([])

        self._raw_df_cca_scan = pd.DataFrame()
        self._raw_df_cca_stock = pd.DataFrame()
        self._raw_df_cca_real_plus = pd.DataFrame()
        self._raw_df_cca_sys_plus = pd.DataFrame()
        self._cca_map_dict = {}

        # Step 2: Allocation
        self.cca_step2_done = reactive.Value(False)
        self.df_cca_alloc_headers = reactive.Value([])
        self.df_cca_alloc_rows = reactive.Value([])
        self.df_cca_sys_upd_headers = reactive.Value([])
        self.df_cca_sys_upd_rows = reactive.Value([])
        self.df_cca_setup_real_headers = reactive.Value([])
        self.df_cca_setup_real_rows = reactive.Value([])

        self._raw_df_cca_alloc = pd.DataFrame()
        self._raw_df_cca_sys_upd = pd.DataFrame()
        self._raw_df_cca_setup_real = pd.DataFrame()

        # Step 3: Recon Reports
        self.cca_step3_done = reactive.Value(False)
        self.df_cca_rec_real_headers = reactive.Value([])
        self.df_cca_rec_real_rows = reactive.Value([])
        self.df_cca_rec_sys_headers = reactive.Value([])
        self.df_cca_rec_sys_rows = reactive.Value([])

        self._raw_df_cca_rec_real = pd.DataFrame()
        self._raw_df_cca_rec_sys = pd.DataFrame()

        # Step 4: Recon Real + Analysis & Cek Stock Adj
        self.cca_step4_done = reactive.Value(False)
        self.cca_qty_need_adj = reactive.Value(0)
        self.cca_sku_need_adj = reactive.Value(0)
        self.df_cca_adj4_headers = reactive.Value([])
        self.df_cca_adj4_rows = reactive.Value([])
        self.df_cca_res4_headers = reactive.Value([])   # <-- BARU: Hasil Cek Stock Adj
        self.df_cca_res4_rows = reactive.Value([])      # <-- BARU
        self.df_cca_miss4_headers = reactive.Value([])  # <-- BARU: Miss Lookup SKU on BIN
        self.df_cca_miss4_rows = reactive.Value([])     # <-- BARU
        self._raw_df_cca_adj4 = pd.DataFrame()
        self._raw_df_cca_res4 = pd.DataFrame()          # <-- BARU
        self._raw_df_cca_miss4 = pd.DataFrame()         # <-- BARU

        # Step 5: Karantina Generator
        self.cca_step5_done = reactive.Value(False)
        self.cca_qty_karantina = reactive.Value(0)
        self.cca_sku_karantina = reactive.Value(0)
        self.df_cca_karantina_headers = reactive.Value([])
        self.df_cca_karantina_rows = reactive.Value([])
        self.df_cca_check5_headers = reactive.Value([])
        self.df_cca_check5_rows = reactive.Value([])

        self._raw_df_cca_karantina = pd.DataFrame()
        self._raw_df_cca_check5 = pd.DataFrame()

        # Step 6: Miss Location Report
        self.cca_step6_done = reactive.Value(False)
        self.cca_sku_miss_loc = reactive.Value(0)
        self.cca_qty_miss_loc = reactive.Value(0)
        self.df_cca_miss_loc_headers = reactive.Value([])
        self.df_cca_miss_loc_rows = reactive.Value([])
        self.df_cca_sum_miss_headers = reactive.Value([])
        self.df_cca_sum_miss_rows = reactive.Value([])

        self._raw_df_cca_miss_loc = pd.DataFrame()
        self._raw_df_cca_sum_miss = pd.DataFrame()

        # --- COMPARE RTO STATE ---
        self.rto_step1_done = reactive.Value(False)
        self.rto_q_total = reactive.Value(0)
        self.rto_q_sesuai = reactive.Value(0)
        self.rto_q_lebih = reactive.Value(0)
        self.rto_q_kurang = reactive.Value(0)
        self.df_rto_ds_headers = reactive.Value([])
        self.df_rto_ds_rows = reactive.Value([])
        self.df_rto_selisih_headers = reactive.Value([])
        self.df_rto_selisih_rows = reactive.Value([])
        self._raw_df_rto_ds = pd.DataFrame()
        self._raw_df_rto_selisih = pd.DataFrame()
        self._raw_df_rto_app = pd.DataFrame()
        self._rto_preferred_sku_map = {}

        # Step 2 & 3: Draft Compared
        self.rto_draft_done = reactive.Value(False)
        self.rto_q_draft_total = reactive.Value(0)
        self.rto_q_ok = reactive.Value(0)
        self.rto_q_edit = reactive.Value(0)
        self.rto_q_del = reactive.Value(0)
        self.df_rto_draft_comp_headers = reactive.Value([])
        self.df_rto_draft_comp_rows = reactive.Value([])
        self._raw_df_rto_draft_comp = pd.DataFrame()

        # Step 4: New Draft
        self.rto_new_draft_done = reactive.Value(False)
        self.rto_q_new_draft_total = reactive.Value(0)
        self.df_rto_new_draft_headers = reactive.Value([])
        self.df_rto_new_draft_rows = reactive.Value([])
        self._raw_df_rto_new_draft = pd.DataFrame()

        # --- STOCK OPNAME ANALYZER STATE ---
        self.so_step1_done = reactive.Value(False)
        self.so_qty_real_plus = reactive.Value(0)
        self.so_qty_sys_plus = reactive.Value(0)

        self.df_so_scan_headers = reactive.Value([])
        self.df_so_scan_rows = reactive.Value([])
        self.df_so_stock_headers = reactive.Value([])
        self.df_so_stock_rows = reactive.Value([])
        self.df_so_real_headers = reactive.Value([])
        self.df_so_real_rows = reactive.Value([])
        self.df_so_sys_headers = reactive.Value([])
        self.df_so_sys_rows = reactive.Value([])

        self._raw_df_so_scan = pd.DataFrame()
        self._raw_df_so_stock = pd.DataFrame()
        self._raw_df_so_real_plus = pd.DataFrame()
        self._raw_df_so_sys_plus = pd.DataFrame()
        self._so_map_dict = {}

        # Step 2 & 3: Allocation & Recon
        self.so_step2_done = reactive.Value(False)
        self.df_so_alloc_headers = reactive.Value([])
        self.df_so_alloc_rows = reactive.Value([])
        self.df_so_sys_upd_headers = reactive.Value([])
        self.df_so_sys_upd_rows = reactive.Value([])
        self.df_so_setup_real_headers = reactive.Value([])
        self.df_so_setup_real_rows = reactive.Value([])
        self.df_so_rec_real_headers = reactive.Value([])
        self.df_so_rec_real_rows = reactive.Value([])
        self.df_so_rec_sys_headers = reactive.Value([])
        self.df_so_rec_sys_rows = reactive.Value([])

        self._raw_df_so_alloc = pd.DataFrame()
        self._raw_df_so_sys_upd = pd.DataFrame()
        self._raw_df_so_setup_real = pd.DataFrame()
        self._raw_df_so_rec_real = pd.DataFrame()
        self._raw_df_so_rec_sys = pd.DataFrame()

        # Step 4: Final Adjustment + Process
        self.so_step4_done = reactive.Value(False)
        self.so_step4_setup_done = reactive.Value(False)
        self.df_so_mult_headers = reactive.Value([])
        self.df_so_mult_rows = reactive.Value([])
        self.df_so_sing_headers = reactive.Value([])
        self.df_so_sing_rows = reactive.Value([])
        self.df_so_res4_headers = reactive.Value([])
        self.df_so_res4_rows = reactive.Value([])
        self.df_so_setup4_headers = reactive.Value([])
        self.df_so_setup4_rows = reactive.Value([])
        self.df_so_miss4_headers = reactive.Value([])
        self.df_so_miss4_rows = reactive.Value([])

        self._raw_df_so_mult = pd.DataFrame()
        self._raw_df_so_sing = pd.DataFrame()
        self._raw_df_so_res4 = pd.DataFrame()
        self._raw_df_so_setup4 = pd.DataFrame()
        self._raw_df_so_miss4 = pd.DataFrame()

        # Step 5: Karantina Generator
        self.so_step5_done = reactive.Value(False)
        self.so_qty_karantina = reactive.Value(0)
        self.so_sku_karantina = reactive.Value(0)
        self.df_so_karantina_headers = reactive.Value([])
        self.df_so_karantina_rows = reactive.Value([])
        self.df_so_check5_headers = reactive.Value([])
        self.df_so_check5_rows = reactive.Value([])

        self._raw_df_so_karantina = pd.DataFrame()
        self._raw_df_so_check5 = pd.DataFrame()

        # Step 6A: Miss Location Report
        self.so_step6a_done = reactive.Value(False)
        self.so_sku_miss_loc = reactive.Value(0)
        self.so_qty_miss_loc = reactive.Value(0)
        self.df_so_miss_loc_headers = reactive.Value([])
        self.df_so_miss_loc_rows = reactive.Value([])
        self.df_so_sum_miss_headers = reactive.Value([])
        self.df_so_sum_miss_rows = reactive.Value([])

        self._raw_df_so_miss_loc = pd.DataFrame()
        self._raw_df_so_sum_miss = pd.DataFrame()

        # Step 6B: Summary Adjustment Report
        self.so_step6b_done = reactive.Value(False)
        self.so_adj_val_p = reactive.Value(0)
        self.so_adj_val_m = reactive.Value(0)
        self.so_adj_val_net = reactive.Value(0)
        self.so_adj_qty_p = reactive.Value(0)
        self.so_adj_qty_m = reactive.Value(0)
        self.so_adj_sku_tot = reactive.Value(0)
        self.df_so_adj_detail_headers = reactive.Value([])
        self.df_so_adj_detail_rows = reactive.Value([])
        self.df_so_adj_sum_headers = reactive.Value([])
        self.df_so_adj_sum_rows = reactive.Value([])

        self._raw_df_so_adj_detail = pd.DataFrame()
        self._raw_df_so_adj_sum = pd.DataFrame()
    # --- PRE-COMPILED MASTER REPORT CACHE (SISTEM CICIL) ---
        
        self.cca_report_path = tempfile.mktemp(prefix="master_cca_", suffix=".xlsx")
        self.cca_report_status = reactive.Value("Belum ada step yang dijalankan.")
        self.cca_report_ready = reactive.Value(False)
        self.cca_saved_sheets_count = reactive.Value(0)
        self._cca_run_timestamp = None
        self._cca_sby_root_cause_cache = None

        self.so_report_path = tempfile.mktemp(prefix="master_so_", suffix=".xlsx")
        self.so_report_status = reactive.Value("Belum ada step yang dijalankan.")
        self.so_report_ready = reactive.Value(False)
        self.so_saved_sheets_count = reactive.Value(0)

        # ==============================================================================
# TAMBAHAN DI STATE.PY -> DI DALAM def __init__(self):
# ==============================================================================

        # --- CYCLE COUNT CONDITIONAL & SCHEDULE STATE ---
        self.cca_branch_selected = reactive.Value("")         # Default blank
        self.cca_tujuan = reactive.Value("")   # "TRIAL / LATIHAN" atau "ON SCHEDULE CC"
        self.cca_available_bins_from_db = reactive.Value([])   # Dari stock_live_cache Kolom B
        self.cca_target_bins_schedule = reactive.Value([])     # BIN yang dipilih untuk schedule

        # --- CYCLE COUNT MONITORING STATE ---
        self.CCM_SPV_PIN = os.environ.get("CCM_SPV_PIN", "logistik")  # Ubah PIN SPV Logistic di sini / env
        self.ccm_upload_unlocked = reactive.Value(False)       # Status kunci PIN upload jadwal
        self.ccm_branch = reactive.Value("")
        self.ccm_month = reactive.Value("")
        self.ccm_year = reactive.Value("")
        self.ccm_schedule_data = reactive.Value([])            # Data jadwal dari Supabase
        self.ccm_schedule_eval_rows = reactive.Value([])       # Data jadwal + Status (✅/❌) + Realisasi CC untuk Tab 1
        self.ccm_tab1_filter_status = reactive.Value("SEMUA")  # Filter status tampilan tabel Tab 1
        self.ccm_branches_status = reactive.Value({})          # Status upload tiap cabang

        # 16 Metrics State untuk Tab 2
        self.ccm_m_bin_done = reactive.Value(0)
        self.ccm_m_bin_not_yet = reactive.Value(0)
        self.ccm_m_prog_cc = reactive.Value(0.0)
        self.ccm_m_match_plan = reactive.Value(0.0)
        self.ccm_m_unmatch_plan = reactive.Value(0.0)
        self.ccm_m_blank = reactive.Value(0.0)
        self.ccm_m_total_miss_loc = reactive.Value(0)
        self.ccm_m_accuracy_stock = reactive.Value(0.0)
        self.ccm_m_adj_plus_qty = reactive.Value(0)
        self.ccm_m_adj_plus_val = reactive.Value(0)
        self.ccm_m_adj_minus_qty = reactive.Value(0)
        self.ccm_m_adj_minus_val = reactive.Value(0)
        self.ccm_m_adj_abs_val = reactive.Value(0)
        self.ccm_m_adj_sub_val = reactive.Value(0)
        self.ccm_m_net_sales = reactive.Value(0)
        self.ccm_m_btsb = reactive.Value(0.0)
        self.ccm_m_btsb_abs_pct = reactive.Value(0.0)
        self.ccm_m_btsb_sub_pct = reactive.Value(0.0)
        self.ccm_processed = reactive.Value(False)
        self.ccm_has_schedule = reactive.Value(False)

        # Filter Tanggal Khusus Tab 2 Monitoring
        self.ccm_filter_tgl_start = reactive.Value("")
        self.ccm_filter_tgl_end = reactive.Value("")
        # Rincian Penjelasan Detail Tab 2 CCM
        self.ccm_match_bins_list = reactive.Value([])
        self.ccm_unmatch_bins_list = reactive.Value([])
        self.ccm_blank_bins_list = reactive.Value([])
        self.ccm_total_stock_val = reactive.Value(0)
        self.ccm_sales_period_label = reactive.Value("")
        

       # --- JUSTIFICATION SO STATE ---
        self.jso_mode = reactive.Value("")  # "JUSTIFIKASI REVERSAL" atau "JUSTIFIKASI NON REVERSAL"
        self.jso_rev_start_date = reactive.Value(datetime.now().strftime("%Y-%m-01"))
        self.jso_rev_end_date = reactive.Value(datetime.now().strftime("%Y-%m-%d"))

        # Non Reversal Results (Kembali Normal)
        self.jso_processed = reactive.Value(False)
        self.jso_c_undef = reactive.Value(0)
        self.jso_c_sys = reactive.Value(0)
        self.jso_c_adj = reactive.Value(0)
        self.jso_c_rto = reactive.Value(0)
        self.jso_c_rekon = reactive.Value(0)
        self.df_jso_headers = reactive.Value([])
        self.df_jso_rows = reactive.Value([])
        self._raw_df_jso_res = pd.DataFrame()

       # Reversal Results (Tetap Menyimpan 2 File Multiple Kolom Asli)
        self.jso_rev_processed = reactive.Value(False)
        self.jso_rev_c_match = reactive.Value(0)
        self.jso_rev_c_nomatch = reactive.Value(0)
        self.df_jso_rev_headers = reactive.Value([])
        self.df_jso_rev_rows = reactive.Value([])
        self._raw_df_jso_rev_res = pd.DataFrame()

        self.df_jso_rev_mult_rev_headers = reactive.Value([])
        self.df_jso_rev_mult_rev_rows = reactive.Value([])
        self._raw_df_jso_rev_mult_rev = pd.DataFrame()
        self.df_jso_rev_mult_nonrev_headers = reactive.Value([])
        self.df_jso_rev_mult_nonrev_rows = reactive.Value([])
        self._raw_df_jso_rev_mult_nonrev = pd.DataFrame()

        # --- CROSS CHECK REAL & SYSTEM (MATCHING KARANTINA) ---
        self.crs_processed = reactive.Value(False)
        self.crs_total_real = reactive.Value(0)
        self.crs_total_system = reactive.Value(0)       # <-- TAMBAHAN: Qty System + (Kolom L)
        self.crs_total_matched = reactive.Value(0)
        self.crs_total_unmatched = reactive.Value(0)
        self.crs_system_left = reactive.Value(0)
        self.crs_status_choices = reactive.Value([])

        self.df_crs_headers = reactive.Value([])
        self.df_crs_rows = reactive.Value([])
        
        # State Tab 2: Khusus Match Lintas Cabang (Beda Cabang Saja)
        self.df_crs_cross_headers = reactive.Value([])  # <-- TAMBAHAN: Header Tab 2
        self.df_crs_cross_rows = reactive.Value([])     # <-- TAMBAHAN: Rows Tab 2
        
        self._raw_df_crs_all = pd.DataFrame()
        self._raw_df_crs_cross = pd.DataFrame()        # <-- TAMBAHAN: Raw DF Tab 2
        self._raw_df_crs_filtered = pd.DataFrame()

        # --- BALANCING STOCK & DYNAMIC ALLOCATION STATE ---
        self.bs_last_sync_time = reactive.Value("-")
        self.bs_data_source = reactive.Value("Google Spreadsheet (Belum Sync)")
        self.bs_processed = reactive.Value(False)
        self.bs_total_sku = reactive.Value(0)
        self.bs_total_stock = reactive.Value(0)
        self.bs_sku_need_off = reactive.Value(0)
        self.bs_sku_need_on = reactive.Value(0)
        self.bs_sku_need_log = reactive.Value(0)
        self.bs_qty_refill_total = reactive.Value(0)
        self.bs_perc_logistik = reactive.Value(0.0)
        self.bs_perc_offline = reactive.Value(0.0)
        self.bs_perc_online = reactive.Value(0.0)
        self.bs_perc_overall = reactive.Value(0.0)

        # 🌟 TAMBAHKAN INI (Variabel Online Reguler & Hub Online yang sebelumnya hilang):
        self.bs_perc_online_reg = reactive.Value(0.0)
        self.bs_perc_online_hub = reactive.Value(0.0)
        self.bs_qty_online_reg = reactive.Value(0)
        self.bs_qty_online_hub = reactive.Value(0)

        self.bs_over_off_pcs = reactive.Value(0)
        self.bs_over_off_sku = reactive.Value(0)
        self.bs_ratio_off_raw = reactive.Value(0.0)
        self.bs_inb_wait_log_pcs = reactive.Value(0)

        self.bs_over_onl_reg_pcs = reactive.Value(0)
        self.bs_over_onl_reg_sku = reactive.Value(0)
        self.bs_ratio_onl_reg_raw = reactive.Value(0.0)
        self.bs_over_onl_hub_pcs = reactive.Value(0)
        self.bs_over_onl_hub_sku = reactive.Value(0)
        self.bs_ratio_onl_hub_raw = reactive.Value(0.0)
        
        self.bs_category_list = reactive.Value([])     
        self.bs_selected_categories = reactive.Value([])
        self.bs_selected_area = reactive.Value("SEMUA AREA")

        self.df_bs_refill_headers = reactive.Value([])
        self.df_bs_refill_rows = reactive.Value([])
        self.df_bs_alloc_headers = reactive.Value([])
        self.df_bs_alloc_rows = reactive.Value([])
        self.df_bs_off_missing_headers = reactive.Value([])
        self.df_bs_off_missing_rows = reactive.Value([])
        self.df_bs_on_missing_headers = reactive.Value([])
        self.df_bs_on_missing_rows = reactive.Value([])


        self._raw_df_bs_alloc_base = pd.DataFrame()
        self._raw_df_bs_refill_base = pd.DataFrame()
        self._raw_df_bs_refill = pd.DataFrame()
        self._raw_df_bs_alloc = pd.DataFrame()
        self._raw_df_bs_off_missing = pd.DataFrame()
        self._raw_df_bs_on_missing = pd.DataFrame()

# --- VALIDATION BARCODE SKU STATE ---
        self.vbs_stage1_done = reactive.Value(False)
        self.vbs_stage2_done = reactive.Value(False)
        self.vbs_total_scan_qty = reactive.Value(0)
        self.vbs_total_scan_rows = reactive.Value(0)
        self.vbs_total_valid_rows = reactive.Value(0)
        self.vbs_total_change_rows = reactive.Value(0)
        self.vbs_total_unmatched_rows = reactive.Value(0)

        self.df_vbs_compare_headers = reactive.Value([])
        self.df_vbs_compare_rows = reactive.Value([])
        self.df_vbs_changes_headers = reactive.Value([])
        self.df_vbs_changes_rows = reactive.Value([])
        self.df_vbs_pivot_headers = reactive.Value([])
        self.df_vbs_pivot_rows = reactive.Value([])

        self._raw_df_vbs_scan = pd.DataFrame()
        self._raw_df_vbs_list = pd.DataFrame()
        self._raw_df_vbs_compare = pd.DataFrame()
        self._raw_df_vbs_changes = pd.DataFrame()
        self._raw_df_vbs_pivot = pd.DataFrame()

        # --- PERCENTAGE DISPLAY & REFILL TOKO STATE ---
        self.pd_spreadsheet_id = "1VkwnEI1jzzNPBKWkKkvsoo799KIOsrIGz4T8mA8g5R0"
        self._pd_gsheet_xlsx_bytes = None
        self._pd_gsheet_last_fetch = 0.0

        self.pd_processed = reactive.Value(False)
        self.pd_total_art = reactive.Value(0)
        self.pd_on_display = reactive.Value(0)
        self.pd_perc_display = reactive.Value(0.0)
        self.pd_need_display = reactive.Value(0)
        self.pd_perc_need = reactive.Value(0.0)

        self.pd_from_offline = reactive.Value(0)
        self.pd_from_logistic = reactive.Value(0)
        self.pd_from_online = reactive.Value(0)
        self.pd_karantina_lock = reactive.Value(0)
        self.pd_excluded_sku = reactive.Value(0)

        self.df_pd_display_headers = reactive.Value([])
        self.df_pd_display_rows = reactive.Value([])
        self._raw_df_pd_display = pd.DataFrame()

        # Refill Toko (Khusus LOWER BODY)
        self.rt_total_sku = reactive.Value(0)
        self.rt_priority_sku = reactive.Value(0)
        self.rt_total_qty_refill = reactive.Value(0)
        self.df_rt_headers = reactive.Value([])
        self.df_rt_rows = reactive.Value([])
        self._raw_df_rt_filtered = pd.DataFrame()

        # Delta vs PREV (Display & Refill)
        self.pd_has_prev = reactive.Value(False)
        self.pd_prev_sheet_name = reactive.Value("-")
        self.pd_delta_total_art = reactive.Value(0)
        self.pd_delta_on_display = reactive.Value(0)
        self.pd_delta_perc_display = reactive.Value(0.0)
        self.pd_delta_need_display = reactive.Value(0)
        self.pd_delta_perc_need = reactive.Value(0.0)
        self.pd_delta_excluded_sku = reactive.Value(0)
        self.rt_delta_total_sku = reactive.Value(0)
        self.rt_delta_priority_sku = reactive.Value(0)
        self.rt_delta_total_qty_refill = reactive.Value(0)
        self.df_pd_delta_headers = reactive.Value([])
        self.df_pd_delta_rows = reactive.Value([])
        self._raw_df_pd_delta = pd.DataFrame()

        self.pd_selected_branch = reactive.Value("JEZ SURABAYA")
        self.pd_last_sync_time = reactive.Value("-")
        self.pd_data_source = reactive.Value("Google Spreadsheet (Belum Sync)")

        # --- TARGET PROGRESS STATE ---
        self.dropdown_target = reactive.Value(True)
        self.target_mode = reactive.Value("WEEKLY")      # "WEEKLY" | "MONTHLY"
        self.target_divisi = reactive.Value("INBOUND")
        self.target_week = reactive.Value("Week 1")       # "Week 1".."Week 5" | "ALL WEEK"
        self.target_month = reactive.Value("Januari")
        self.target_year = reactive.Value("2026")
        self.target_items_list = reactive.Value([])       # List target aktif sesuai filter
        self.target_daily_map = reactive.Value({})        # Map progress aktif
        self.target_all_month_items = reactive.Value([])  # Semua target (Weekly + Monthly) dlm 1 bulan
        self.target_all_month_daily_map = reactive.Value({})

        # --- EXCEL PRACTICE EXAM & AUTO-GRADING STATE ---
        self.excel_exam_questions = reactive.Value([])
        self.excel_exam_graded = reactive.Value(False)
        self.excel_exam_score = reactive.Value(0)
        self.excel_exam_correct = reactive.Value(0)
        self.excel_exam_wrong = reactive.Value(0)
        self.df_exam_result_headers = reactive.Value([])
        self.df_exam_result_rows = reactive.Value([])
        self._raw_df_exam_result = pd.DataFrame()

        # --- FORM AUDITOR (EXTENDED PRO) ---
        self.auditor_uploaded = reactive.Value(False)
        self.auditor_processed = reactive.Value(False)
        self.auditor_list_brand = reactive.Value([])
        self.auditor_list_sub = reactive.Value([])
        self.auditor_list_bin = reactive.Value([])
        
        self.auditor_total_bin = reactive.Value(0)
        self.auditor_total_sku = reactive.Value(0)
        self.auditor_total_qty = reactive.Value(0)
        self.auditor_total_phys = reactive.Value(0)
        self.auditor_total_var = reactive.Value(0)
        

        # Engagement Details
        self.auditor_company = reactive.Value("PT ZONA KARYA NUSANTARA")
        self.auditor_branch = reactive.Value("SZ SURABAYA")
        self.auditor_date = reactive.Value(datetime.now().strftime("%Y-%m-%d"))
        self.auditor_start_time = reactive.Value("08:00")
        self.auditor_end_time = reactive.Value("17:00")
        self.auditor_method = reactive.Value("Full count (wall-to-wall)")
        self.auditor_lead = reactive.Value("")
        self.auditor_manager = reactive.Value("")
        self.auditor_supervisor = reactive.Value("")
        self.auditor_counter = reactive.Value("Counter A")
        self.auditor_currency = reactive.Value("IDR")

        # Tab 3: Dynamic Observations & Findings
        self.auditor_findings_list = reactive.Value([])

        # Tab 5: History Audit Supabase
        self.auditor_history_list = reactive.Value([])
        self.auditor_selected_for_pdf = reactive.Value(None)
        self.auditor_selected_detail = reactive.Value(None)

        self.df_auditor_headers = reactive.Value([])
        self.df_auditor_rows = reactive.Value([])
        self._raw_df_auditor_base = pd.DataFrame()
        self._raw_df_auditor_filtered = pd.DataFrame()

        # --- MEMO PENGAJUAN STATE ---
        self.memo_list = reactive.Value([])            # List semua memo
        self.memo_current_items = reactive.Value([])    # List item barang di form draft
        self.memo_selected_for_pdf = reactive.Value(None)
        self.memo_scraped_event_items = reactive.Value([]) # [BARU] Rincian detail item hasil scraping Event
        self.memo_last_sync_time = reactive.Value("-")  
        # --- STATE TAMBAHAN MEMO PENGAJUAN ---
        self.memo_filter_tgl_start = reactive.Value("")
        self.memo_filter_tgl_end = reactive.Value("")   # [BARU] Waktu sync terakhir


    # --- WAREHOUSE ACTIVITY MONITOR (LL01) STATE ---
        self.ll01_spreadsheet_id = "1Opa_iKGKJuVio-PV0eraRW-hYcyCueHL38UWeCdI7NM"
        self._ll01_gsheet_xlsx_bytes = None
        self._ll01_gsheet_last_fetch = 0.0
        self.ll01_data_list = reactive.Value([])
        self.ll01_filter_kategori = reactive.Value("SEMUA")      # "SEMUA", "MASUK_RAK", "REFUND"
        self.ll01_filter_aging = reactive.Value("SEMUA")         # "SEMUA", "CRITICAL", "NORMAL"
        self.ll01_last_sync = reactive.Value("-")
        self._raw_df_ll01_filtered = pd.DataFrame()

        # 👇 TAMBAHKAN BLOK INI (YANG MENYEBABKAN ERROR JIKA BELUM ADA):
        # 1. Filter Tab 1 (Staging & SAP LL01 Summary)
        self.ll01_filter_store = reactive.Value("SEMUA")
        self.ll01_filter_tgl_start = reactive.Value("")
        self.ll01_filter_tgl_end = reactive.Value("")
        self.ll01_filter_note = reactive.Value("")

        # 2. Filter Tab 2 (Transfer Order)
        self.ll01_tf_headers = reactive.Value([])
        self.ll01_tf_items = reactive.Value([])
        self.ll01_selected_tf_code = reactive.Value("")
        self.ll01_tf_filter_store = reactive.Value("SEMUA")
        self.ll01_tf_filter_tgl_start = reactive.Value("")
        self.ll01_tf_filter_tgl_end = reactive.Value("")
        self.ll01_tf_filter_note = reactive.Value("")

        # 3. Filter Tab 3 (Multiple Adjustment / MADJ)
        self.ll01_ma_headers = reactive.Value([])
        self.ll01_ma_filter_status = reactive.Value("SEMUA")
        self.ll01_ma_filter_aging = reactive.Value("SEMUA")
        self.ll01_ma_filter_store = reactive.Value("SEMUA")
        self.ll01_ma_filter_tgl_start = reactive.Value("")
        self.ll01_ma_filter_tgl_end = reactive.Value("")
        self.ll01_ma_filter_note = reactive.Value("")

        # 4. Filter Tab 3 (Single Adjustment / ADJ)
        self.ll01_single_adj_list = reactive.Value([])
        self.ll01_single_adj_filter_branch = reactive.Value("SEMUA")
        self.ll01_single_adj_filter_status = reactive.Value("SEMUA")
        self.ll01_single_adj_filter_tgl_start = reactive.Value("")
        self.ll01_single_adj_filter_tgl_end = reactive.Value("")
        self.ll01_single_adj_filter_note = reactive.Value("")

        # 5. Filter Tab 4 (Buffer & Transit Stock)
        self.ll01_special_stock_list = reactive.Value([])
        self.ll01_stock_filter_branch = reactive.Value("SEMUA")
        self.ll01_stock_filter_type = reactive.Value("SEMUA")
        self.ll01_stock_filter_note = reactive.Value("")

        # --- WAREHOUSE ACTIVITY MONITOR GLOBAL FILTER STATE ---
        self.ll01_global_store = reactive.Value("SEMUA")
        self.ll01_global_tgl_start = reactive.Value("")
        self.ll01_global_tgl_end = reactive.Value("")
        self.ll01_global_note = reactive.Value("")

        # --- PHYSICAL INVENTORY LIST STATE (UNIFIED) ---
        self.pil_mode = reactive.Value("")
        self.pil_audit_ready = reactive.Value(False)
        self.pil_list_brand = reactive.Value([])
        self.pil_list_sub = reactive.Value([])
        self.pil_selected_brands = reactive.Value([])
        self.pil_selected_subs = reactive.Value([])
        self.pil_put_excl_cnt = reactive.Value(0)
        self._pil_cache = {}

        # --- PIL SYNC TO DATA SCAN MODEL STATE ---
        self.pil_sync_scan_done = reactive.Value(False)
        self.pil_sync_total_bin = reactive.Value(0)
        self.pil_sync_total_sku = reactive.Value(0)
        self.pil_sync_total_qty = reactive.Value(0)
        self.pil_sync_source_info = reactive.Value("")
        self.df_pil_sync_scan_headers = reactive.Value([])
        self.df_pil_sync_scan_rows = reactive.Value([])
        self._raw_df_pil_sync_scan = pd.DataFrame()

        self.pil_sync_stock_done = reactive.Value(False)
        self.pil_sync_stock_rows_cnt = reactive.Value(0)
        self.pil_sync_stock_qty = reactive.Value(0)
        self.df_pil_sync_stock_headers = reactive.Value([])
        self.df_pil_sync_stock_rows = reactive.Value([])
        self._raw_df_pil_sync_stock = pd.DataFrame()

        # --- UNIFIED PUTAWAY & PICKING AUDIT STATE (NON TOKO BY BIN & TOKO BY SKU) ---
        self.ppa_processed = reactive.Value(False)

        # --- AUTO SYNC GOOGLE SPREADSHEET UNTUK PUTAWAY & PICKING AUDIT ---
        self.ppa_spreadsheet_id = "1J3tp6NfFbjdczhi_NggVem6ccON-mrtoY-3goRHLDLI"
        self._ppa_gsheet_xlsx_bytes = None
        self._ppa_gsheet_last_fetch = 0.0
        self.ppa_selected_branch = reactive.Value("JEZ SURABAYA")
        self.ppa_last_sync_time = reactive.Value("-")
        self.ppa_gsheet_status_text = reactive.Value(
            "Data Stock Tracking (DONE & INSTOCK) dan Mutasi ditarik otomatis dari Google Spreadsheet "
            "(sumber RTO Out / TF Out dikecualikan). Upload File Data Stock lalu klik RUN AUDIT PROCESS."
        )

        # Metrik Non-Toko (By BIN)
        self.ppa_nt_detail_cnt = reactive.Value(0)
        self.ppa_nt_unique_bin = reactive.Value(0)
        self.ppa_nt_final_bin = reactive.Value(0)

        # Metrik Toko (By SKU & BIN)
        self.ppa_tk_detail_cnt = reactive.Value(0)
        self.ppa_tk_unique_cnt = reactive.Value(0)
        self.ppa_tk_final_cnt = reactive.Value(0)
        self.ppa_tk_list_curr_qty = reactive.Value(0)
        self.ppa_tk_final_curr_qty = reactive.Value(0)

        # Metrik Non-Toko (By SKU - Diluar Shoes & Sandals)
        self.ppa_nt_sku_detail_cnt = reactive.Value(0)
        self.ppa_nt_sku_unique_cnt = reactive.Value(0)
        self.ppa_nt_sku_final_cnt = reactive.Value(0)
        self.ppa_nt_sku_list_curr_qty = reactive.Value(0)
        self.ppa_nt_sku_final_curr_qty = reactive.Value(0)

        # 3 Tab Non-Toko BY SKU (Selain Shoes & Sandals)
        self.df_ppa_nt_sku_detail_headers = reactive.Value([])
        self.df_ppa_nt_sku_detail_rows = reactive.Value([])
        self._raw_df_ppa_nt_sku_detail = pd.DataFrame()

        self.df_ppa_nt_sku_list_headers = reactive.Value([])
        self.df_ppa_nt_sku_list_rows = reactive.Value([])
        self._raw_df_ppa_nt_sku_list = pd.DataFrame()

        self.df_ppa_nt_sku_final_headers = reactive.Value([])
        self.df_ppa_nt_sku_final_rows = reactive.Value([])
        self._raw_df_ppa_nt_sku_final = pd.DataFrame()

        # 6 Tab Headers & Rows
        # 1. DETAIL PICK & PUTAWAY LIST (BY BIN NON TOKO)
        self.df_ppa_nt_detail_headers = reactive.Value([])
        self.df_ppa_nt_detail_rows = reactive.Value([])
        self._raw_df_ppa_nt_detail = pd.DataFrame()

        # 2. PICK & PUTAWAY LIST (BY BIN NON TOKO)
        self.df_ppa_nt_list_headers = reactive.Value([])
        self.df_ppa_nt_list_rows = reactive.Value([])
        self._raw_df_ppa_nt_list = pd.DataFrame()

        # 3. FINAL MATCH (NON TOKO)
        self.df_ppa_nt_final_headers = reactive.Value([])
        self.df_ppa_nt_final_rows = reactive.Value([])
        self._raw_df_ppa_nt_final = pd.DataFrame()

        # 4. DETAIL PICK & PUTAWAY LIST (BY SKU --> BIN TOKO)
        self.df_ppa_tk_detail_headers = reactive.Value([])
        self.df_ppa_tk_detail_rows = reactive.Value([])
        self._raw_df_ppa_tk_detail = pd.DataFrame()

        # 5. PICK & PUTAWAY LIST (BY SKU --> BIN TOKO)
        self.df_ppa_tk_list_headers = reactive.Value([])
        self.df_ppa_tk_list_rows = reactive.Value([])
        self._raw_df_ppa_tk_list = pd.DataFrame()

        # 6. FINAL MATCH (TOKO)
        self.df_ppa_tk_final_headers = reactive.Value([])
        self.df_ppa_tk_final_rows = reactive.Value([])
        self._raw_df_ppa_tk_final = pd.DataFrame()

        # --- WAREHOUSE COMPLIANCE AUDIT STATE (WH-AUD-001) ---
        self.comp_audit_company = reactive.Value("PT ZONA KARYA NUSANTARA")
        self.comp_audit_branch = reactive.Value("Surabaya")
        self.comp_audit_address = reactive.Value("Gudang Pusat Logistik Surabaya")
        self.comp_audit_lead = reactive.Value("")
        self.comp_audit_auditee = reactive.Value("")
        self.comp_audit_date = reactive.Value(datetime.now().strftime("%Y-%m-%d"))
        self.comp_audit_type = reactive.Value("Internal")
        self.comp_audit_doc_no = reactive.Value("WH-AUD-001")
        self.comp_audit_trading_period = reactive.Value("Reguler / All Season")
        self.comp_audit_scope = reactive.Value("Gudang Pusat (DC)")

        # --- INSTOCK VALIDATION STATE (VERSI BARU DENGAN 2 TAB & TIMESTAMP) ---
        self.iv_processed = reactive.Value(False)
        self.iv_instock_data = reactive.Value([])       # Menampung status NEED_SETUP
        self.iv_done_data = reactive.Value([])          # Menampung status DONE_SETUP
        self.iv_total_instock_qty = reactive.Value(0)
        self.iv_total_allocated_qty = reactive.Value(0)
        self.iv_total_done_qty = reactive.Value(0)
        # Tambahkan ini di __init__ state.py:
        self.df_iv_mutasi_headers = reactive.Value([])
        self.df_iv_mutasi_rows = reactive.Value([])
        self._raw_df_iv_mutasi = pd.DataFrame()
        # Default: Hanya yang barusan di-instock < 5 menit
        self.iv_filter_waktu = reactive.Value("BARUSAN_5")

        # Tab 1: Template Mutasi / Set Up (Yang belum dimutasi di Jezpro)
        self.df_iv_setup_headers = reactive.Value([])
        self.df_iv_setup_rows = reactive.Value([])
        self._raw_df_iv_setup = pd.DataFrame()

    # --- FDR CONTROLLER STATE (2 TAB: WAITING TERLAMA->TERBARU & GABUNGAN TARGET MANIFEST) ---
        self.fdr_spreadsheet_id = "13nR0RKwpzOx30Luh2NfFmdYraaFyEqdU-TAyk8igtiU"
        self._fdr_gsheet_xlsx_bytes = None
        self._fdr_gsheet_last_fetch = 0.0
        self.fdr_last_sync_time = reactive.Value("-")
        self.fdr_gsheet_status_text = reactive.Value(
            "Sumber otomatis Google Spreadsheet (WAITING_ONLINE & DONE_ONLINE). Klik 'SYNC DATA SPREADSHEET' untuk menarik data."
        )

        # Jam batas manifest default (23:59 WIB)
        self.fdr_manifest_cutoff = "23:59"

        # Filter UI FDR (Hanya Filter Store)
        self.fdr_filter_store = reactive.Value("SEMUA")
        self.fdr_store_list = reactive.Value([])

        # Metrik Ringkasan Target Manifest & Urgensi
        self.fdr_processed = reactive.Value(False)
        self.fdr_total_unique = reactive.Value(0)
        self.fdr_total_order = reactive.Value(0)       # Jumlah Waiting Online aktif
        self.fdr_done_online_cnt = reactive.Value(0)   # Jumlah Done Online
        self.fdr_due_today_cnt = reactive.Value(0)     # Waiting wajib manifest & drop hari ini
        self.fdr_overdue = reactive.Value(0)           # Waiting sudah lewat target manifest
        self.fdr_critical = reactive.Value(0)
        self.fdr_warning = reactive.Value(0)
        self.fdr_normal = reactive.Value(0)

        # Base data unique sebelum filter UI
        self._raw_df_fdr_base = pd.DataFrame()

        # Tab 1: Daftar Order Terlama -> Terbaru (KHUSUS WAITING ONLINE)
        self.df_fdr_timeline_headers = reactive.Value([])
        self.df_fdr_timeline_rows = reactive.Value([])
        self._raw_df_fdr_timeline = pd.DataFrame()

        # Tab 2: Target Manifest & Overdue (GABUNGAN WAITING + DONE ONLINE)
        self.df_fdr_headers = reactive.Value([])
        self.df_fdr_rows = reactive.Value([])
        self._raw_df_fdr = pd.DataFrame()

        # --- INSTOCK VALIDATION 2-LIST STATE ---
        self.iv_tab1_pending = reactive.Value([])  # Item yang masih di Tab 1
        self.iv_tab3_scanned = reactive.Value([])  # Item yang sudah dipindah ke Tab 3

        # Tab 2: Riwayat Selesai (Yang mutasinya sudah cocok secara tanggal & jam)
        self.df_iv_done_headers = reactive.Value([])
        self.df_iv_done_rows = reactive.Value([])
        self._raw_df_iv_done = pd.DataFrame()
        # Delta Tracking Balancing Stock (Dibanding Sync Sebelumnya)
        self.bs_delta_logistik = reactive.Value(0.0)
        self.bs_delta_offline = reactive.Value(0.0)
        self.bs_delta_online = reactive.Value(0.0)
        
        # 🌟 TAMBAHKAN INI (Delta Online Reguler & Hub Online):
        self.bs_delta_online_reg = reactive.Value(0.0)
        self.bs_delta_online_hub = reactive.Value(0.0)
        
        self.bs_delta_need_off = reactive.Value(0)
        self.bs_delta_need_on = reactive.Value(0)
        self.bs_delta_need_log = reactive.Value(0)
        self.bs_delta_total_refill = reactive.Value(0)
        # Cache snapshot metrik sebelumnya di memory
        self._prev_bs_metrics = {}

        # --- TAB 3 BALANCING STOCK: ANALISA PENINGKATAN & PENURUNAN ---
        self.bs_analysis_filter = reactive.Value("SEMUA")
        self.bs_analysis_period_label = reactive.Value("Baseline awal tersimpan (menunggu update data berikutnya)")
        self.bs_analysis_has_prev = reactive.Value(False)
        self.bs_area_analysis_summary = reactive.Value({})
        self.df_bs_analysis_headers = reactive.Value([])
        self.df_bs_analysis_rows = reactive.Value([])
        self._raw_df_bs_analysis_base = pd.DataFrame()
        self._raw_df_bs_analysis = pd.DataFrame()
        self._curr_bs_snapshot = None
        self._prev_bs_snapshot = None

        # --- STORE LEADER RTO DECISION STATE ---
        self.rto_dec_branch = reactive.Value("")
        self.rto_dec_processed = reactive.Value(False)
        self.rto_dec_total_sku = reactive.Value(0)
        self.rto_dec_total_qty_rto = reactive.Value(0)
        self.rto_dec_total_qty_sby = reactive.Value(0)
        self.df_rto_dec_headers = reactive.Value([])
        self.df_rto_dec_rows = reactive.Value([])
        self._raw_df_rto_dec = pd.DataFrame()

        # 🌟 TAMBAHKAN 3 BARIS INI:
        self.rto_dec_sub_list = reactive.Value([])          # Daftar pilihan sub kategori
        self.rto_dec_selected_subs = reactive.Value([])     # Pilihan aktif (default [] = SEMUA)
        self.rto_dec_toc_list = reactive.Value([])          # 🌟 [BARU] Daftar pilihan ToC
        self.rto_dec_selected_tocs = reactive.Value([])     # 🌟 [BARU] Pilihan aktif ToC (default [] = SEMUA)
        self._raw_df_rto_dec_base = pd.DataFrame()          # Cache data master sebelum difilter

        # --- REFILL SHELVING STATE ---
        self.rs_processed = reactive.Value(False)
        self.rs_total_sku = reactive.Value(0)       # 🌟 Tambahan state SKU perlu refill
        self.rs_total_pick = reactive.Value(0)      # 🌟 Tambahan state Qty pick total
        self.rs_shelving_pct = reactive.Value(0.0)  # 🌟 Tambahan state persentase shelving vs koli
        self.df_rs_headers = reactive.Value([])
        self.df_rs_rows = reactive.Value([])
        self._raw_df_rs = pd.DataFrame()


        # ✅ 1. Definisikan list ini LEBIH DULU
        self.COMPLIANCE_DEFAULT_ITEMS = [
            # 1. GOOD RECEIVING
            {"area": "Good Receiving", "id": "RCV-01", "kriteria": "Barang yang diterima sesuai dengan Surat Jalan (Jumlah Koli & Brand)", "bobot": 3, "hasil": "Sesuai", "catatan": ""},
            {"area": "Good Receiving", "id": "RCV-02", "kriteria": "Surat jalan ditandatangani penerima dengan stampel resmi PT Zona Karya Nusantara (Logistik) dan salinan diarsipkan.", "bobot": 3, "hasil": "Sesuai", "catatan": ""},
            {"area": "Good Receiving", "id": "RCV-03", "kriteria": "Selisih (kurang / lebih / rusak) dari Supplier dicatat dan dilaporkan ke Purchasing maksimal 24 jam.", "bobot": 2, "hasil": "Sesuai", "catatan": ""},
            {"area": "Good Receiving", "id": "RCV-04", "kriteria": "Selisih (kurang / lebih / rusak) antar DC dicatat dan dilaporkan ke Purchasing maksimal 24 jam.", "bobot": 3, "hasil": "Sesuai", "catatan": ""},
            # 2. STORAGE
            {"area": "Penyimpanan & Putaway", "id": "STO-01", "kriteria": "Setiap lokasi shelving terdapat barcode BIN yang tertempel dengan jelas dan dapat di scan", "bobot": 2, "hasil": "Sesuai", "catatan": ""},
            {"area": "Penyimpanan & Putaway", "id": "STO-02", "kriteria": "Koli yang digunakan untuk menyimpan barang, tertempel dengan jelas lokasi dan identifikasi koli serta dapat di scan", "bobot": 2, "hasil": "Sesuai", "catatan": ""},
            {"area": "Penyimpanan & Putaway", "id": "STO-03", "kriteria": "Barang tertata di Shelving rapi, rapat dan tidak ada yang terjatuh, miring dari area shelving", "bobot": 2, "hasil": "Sesuai", "catatan": ""},
            {"area": "Penyimpanan & Putaway", "id": "STO-04", "kriteria": "Area Terpisah Untuk Staging, Karantina, Defect & Reject", "bobot": 2, "hasil": "Sesuai", "catatan": ""},
            {"area": "Penyimpanan & Putaway", "id": "STO-05", "kriteria": "Tidak ada Stock atau barang yang keluar dari Shelving tanpa tag", "bobot": 3, "hasil": "Sesuai", "catatan": ""},
            {"area": "Penyimpanan & Putaway", "id": "STO-06", "kriteria": "Tidak ada barang dengan barcode Rusak, Hilang atau Sobek", "bobot": 2, "hasil": "Sesuai", "catatan": ""},
            {"area": "Penyimpanan & Putaway", "id": "STO-07", "kriteria": "Tidak ada Barang yang disimpan di area tersembunyi (tidak terlihat jelas), Bawah Meja kasir, Dalam Box tanpa tag, Belakang ruangan, dll)", "bobot": 2, "hasil": "Sesuai", "catatan": ""},
            # 3. FULFILMENT
            {"area": "Fulfilment", "id": "OUT-01", "kriteria": "Picking berdasarkan pick list / Transfer Order dari sistem (bukan instruksi lisan).", "bobot": 2, "hasil": "Sesuai", "catatan": ""},
            {"area": "Fulfilment", "id": "OUT-02", "kriteria": "Akurasi QC sebelum packing. Dengan memerhatikan Kecocokan Resi, Barang, Kualitas dan Detail Order", "bobot": 2, "hasil": "Sesuai", "catatan": ""},
            {"area": "Fulfilment", "id": "OUT-03", "kriteria": "Area staging terpisah; pesanan siap kirim tidak dibiarkan tanpa pengamanan semalaman.", "bobot": 1, "hasil": "Sesuai", "catatan": ""},
            # 4. TRANSFER
            {"area": "Transfer Request", "id": "TRF-01", "kriteria": "Pengambilan Transfer Stock berdasarkan List yang dibuat oleh Tim Purchasing atau Store Leader", "bobot": 3, "hasil": "Sesuai", "catatan": ""},
            {"area": "Transfer Request", "id": "TRF-02", "kriteria": "Pengecekan Transfer IN / OUT Outstanding (Batas Akhir Bulan)", "bobot": 2, "hasil": "Sesuai", "catatan": ""},
            {"area": "Transfer Request", "id": "TRF-03", "kriteria": "Pengecekan Real Item sebelum di Packing", "bobot": 2, "hasil": "Sesuai", "catatan": ""},
            {"area": "Transfer Request", "id": "TRF-04", "kriteria": "Jika terdapat selisih dalam pengambilan barang maka wajib informasikan kepada RTO List Maker (Purchasing / Store Leader)", "bobot": 2, "hasil": "Sesuai", "catatan": ""},
            {"area": "Transfer Request", "id": "TRF-05", "kriteria": "Terdapat Label pada packing Koli yang digunakan untuk RTO", "bobot": 2, "hasil": "Sesuai", "catatan": ""},
            {"area": "Transfer Request", "id": "TRF-06", "kriteria": "Menyertakan surat jalan dan beberapa dokumentasi untuk cabang penerima", "bobot": 3, "hasil": "Sesuai", "catatan": ""},
            # 5. K3
            {"area": "Keselamatan dan Kesehatan Kerja (K3)", "id": "HSE-01", "kriteria": "APAR tersedia, mudah dijangkau, bertag dan masih dalam masa inspeksi / kedaluwarsa.", "bobot": 3, "hasil": "Sesuai", "catatan": ""},
            {"area": "Keselamatan dan Kesehatan Kerja (K3)", "id": "HSE-05", "kriteria": "Kotak P3K lengkap dan ada petugas P3K yang terlatih.", "bobot": 2, "hasil": "Sesuai", "catatan": ""},
            {"area": "Keselamatan dan Kesehatan Kerja (K3)", "id": "HSE-06", "kriteria": "Tangga aman untuk digunakan dan sesuai dengan ketentuan K3", "bobot": 2, "hasil": "Sesuai", "catatan": ""},
            # 6. KEBERSIHAN & HAMA
            {"area": "Kebersihan & Pengendalian Hama", "id": "HKP-01", "kriteria": "Lantai bersih dan kering; lorong bebas sampah dan tumpahan.", "bobot": 2, "hasil": "Sesuai", "catatan": ""},
            {"area": "Kebersihan & Pengendalian Hama", "id": "HKP-02", "kriteria": "Sampah kemasan (karton, plastik) diangkut sesuai jadwal dan tidak menumpuk", "bobot": 1, "hasil": "Sesuai", "catatan": ""},
            {"area": "Kebersihan & Pengendalian Hama", "id": "HKP-03", "kriteria": "Tidak ada rayap di area Stock, Office dan sekitaran area kerja", "bobot": 2, "hasil": "Sesuai", "catatan": ""},
            {"area": "Kebersihan & Pengendalian Hama", "id": "HKP-04", "kriteria": "Barang terlindung dari lembap, debu dan sinar matahari langsung; tidak ada atap bocor.", "bobot": 2, "hasil": "Sesuai", "catatan": ""},
            {"area": "Kebersihan & Pengendalian Hama", "id": "HKP-05", "kriteria": "5S diterapkan: alat dan perlengkapan punya tempat tetap dan dikembalikan setelah dipakai.", "bobot": 1, "hasil": "Sesuai", "catatan": ""},
            # 7. PERALATAN & FASILITAS
            {"area": "Peralatan & Fasilitas", "id": "EQP-03", "kriteria": "Scanner, printer dan PC berfungsi; perangkat cadangan tersedia.", "bobot": 1, "hasil": "Sesuai", "catatan": ""},
            {"area": "Peralatan & Fasilitas", "id": "EQP-05", "kriteria": "Pencahayaan, ventilasi dan suhu memadai untuk pekerja", "bobot": 1, "hasil": "Sesuai", "catatan": ""}
        ]

        # ✅ 2. Baru setelah itu panggil di sini:
        self.comp_audit_checklist = reactive.Value([dict(x) for x in self.COMPLIANCE_DEFAULT_ITEMS])
        self.comp_audit_capa_list = reactive.Value([])
        self.comp_audit_history_list = reactive.Value([])
        self.comp_audit_selected_for_pdf = reactive.Value(None)

        self.fl_audio_trigger = reactive.Value(0)
        

    def set_main_menu(self, menu: str): self.main_menu.set(menu)
    def toggle_sidebar(self): self.sidebar_open.set(not self.sidebar_open())
    def toggle_dropdown(self, key: str):
        # 🌟 'if' tetap monitoring, target menggunakan 'elif'
        if key == "monitoring": self.dropdown_monitoring.set(not self.dropdown_monitoring())
        elif key == "target": self.dropdown_target.set(not self.dropdown_target())
        elif key == "auditor": self.dropdown_auditor.set(not self.dropdown_auditor())
        elif key == "operational": self.dropdown_operational.set(not self.dropdown_operational())
        elif key == "inventory": self.dropdown_inventory.set(not self.dropdown_inventory())
        elif key == "extras": self.dropdown_extras.set(not self.dropdown_extras())

    def handle_login(self, u: str, p: str):
        u, p = u.strip().lower(), p.strip()
        if u == "admin" and p == "sby123":
            self.logged_in.set(True)
            self.role.set("DC")
            self.username.set("admin")
            self.user_display_name.set("Admin DC Surabaya")
            self.login_timestamp_ms.set(int(time.time() * 1000))
            return True, "Berhasil Login! Selamat datang di ERP Surabaya."
            
        elif u == "toko" and p == "toko123":
            self.logged_in.set(True)
            self.role.set("DC")          # Tetap DC
            self.username.set("toko")    # Dibedakan via username
            self.branch.set("SURABAYA")
            self.user_display_name.set("User Toko")
            self.login_timestamp_ms.set(int(time.time() * 1000))
            return True, "Berhasil Login sebagai User Toko!"
            
        elif u == "hub" and p == "jkt123":
            self.logged_in.set(True)
            self.role.set("DC")          # Tetap DC
            self.username.set("hub")     # Dibedakan via username
            self.branch.set("HUB JAKARTA")
            self.user_display_name.set("User Hub")
            self.login_timestamp_ms.set(int(time.time() * 1000))
            self.set_main_menu("Warehouse Activity Monitor")
            return True, "Berhasil Login sebagai User Hub!"
            
        return False, "Username atau Password salah! Periksa kembali."


    def logout(self):
        self.logged_in.set(False)
        self.username.set("")
        self.password.set("")
        self.role.set("DC")
        self.login_timestamp_ms.set(0)

    def get_menu_monitoring(self) -> list[str]:
        uname = self.username().lower()
        if uname == "hub":
            return ["Warehouse Activity Monitor"]
        elif uname == "toko":
            return ["Warehouse Activity Monitor"]
        return ["Warehouse Activity Monitor","Cycle Count Monitoring", "FDR Controller", "Memo Pengajuan", "Balancing Stock", "Database Ongkir In/Out", "Precentage Display"]

    def get_menu_target(self) -> list[str]:
        uname = self.username().lower()
        role = self.role().upper()
        # 🔒 HANYA untuk user admin / DC murni (Toko dan Hub otomatis kosong / terblokir)
        if uname == "admin" or (role == "DC" and uname not in ["hub", "toko"]):
            return ["Target Progress"]
        return []

    def get_menu_auditor(self) -> list[str]:
        uname = self.username().lower()
        if uname in ["admin"]:
            return ["Warehouse Inventory Audit", "Warehouse Compliance Audit"]
        return []

    def get_menu_operational(self) -> list[str]:
        uname = self.username().lower()
        if uname == "hub":
            # Akun Hub: Putaway System & semua sub menu operasional KECUALI Instock Validation
            return ["Putaway System", "Compare RTO", "Purchase Order Receiving", "Compare Penerimaan RTO"]
        elif uname == "toko":
            return ["Compare Penerimaan RTO", "Putaway System", "Purchase Order Receiving"]
        return ["Putaway System", "Compare RTO", "Purchase Order Receiving", "Instock Validation", "Compare Penerimaan RTO"]

    def get_menu_inventory(self) -> list[str]:
        uname = self.username().lower()
        if uname == "hub":
            # Akun Hub: Reloc Koli to Koli, Cycle Count, Justification SO, Physical Inventory List
            return ["Refill Shelving", "Reloc Koli to Koli", "Cycle Count", "Justification SO", "Physical Inventory List"]
        elif uname == "toko":
            return ["Physical Inventory List", "Cycle Count", "Stock Minus", "Compare System", "Justification SO"]
        return ["Stock Opname", "Cycle Count", "Justification SO", "Stock Minus", "Compare System", "Physical Inventory List", "Validation Barcode SKU", "Cross Check Real & System", "List Retur Out", "Reloc Koli to Koli"]

    def get_menu_extras(self) -> list[str]:
        uname = self.username().lower()
        if uname == "hub":
            # Akun Hub: Refill Shelving & Latihan Rumus Excel
            return ["Latihan Rumus Excel"]
        elif uname == "toko":
            return ["Precentage Display", "Refill Toko", "Store Leader RTO Decission"]
        return ["Data Timbang Ongkir", "Latihan Rumus Excel"]

    def get_active_content_type(self) -> str:
        cur_menu = self.main_menu()

        # 🌟 1. 'IF' TETAP WAREHOUSE ACTIVITY MONITORING
        if cur_menu in ["Warehouse Activity Monitor", "Warehouse Monitoring", "warehouse_activity_monitor", "ll01-monitor"]:
            return "warehouse_activity_monitor"

        # 🌟 TAMBAHKAN BARIS INI AGAR SISTEM MENAMPILKAN VIEW MONITORING:
        elif cur_menu in ["Cycle Count Monitoring", "cycle_count_monitoring", "cycle-count-monitoring"]:
            return "cycle_count_monitoring"

        # 🌟 2. 'ELIF' TARGET PROGRESS (HANYA AKSES ADMIN / DC)
        elif cur_menu in ["Target Progress", "target_progress", "target-progress"]:
            uname = self.username().lower()
            role = self.role().upper()
            if uname == "admin" or (role == "DC" and uname not in ["hub", "toko"]):
                return "target_progress"
            return "access_denied"

        # 🌟 3. ELIF MENU LAINNYA
        elif cur_menu in ["Database Ongkir In/Out", "Database Ongkir", "dashboard_ongkir"]:
            return "dashboard_ongkir"
        elif cur_menu == "Stock Minus": return "stock_minus"
        elif cur_menu == "Putaway System": return "putaway_system"
        elif cur_menu == "Compare System": return "compare_system"
        elif cur_menu == "List Bin Cycle Count": return "cycle_count"
        elif cur_menu in ["Putaway & Picking Audit List", "Putaway & Picking Audit"]: return "ppa_audit"
        elif cur_menu == "Cycle Count": return "cycle_count_analyzer"
        elif cur_menu == "Compare RTO": return "compare_rto"
        elif cur_menu == "Stock Opname": return "stock_opname"
        elif cur_menu == "Justification SO": return "justification_so"
        elif cur_menu in ["Cross Check Real & System", "Match Real & System"]: return "cross_check_real_sys"
        elif cur_menu == "Balancing Stock": return "balancing_stock"
        elif cur_menu == "Physical Inventory List": return "physical_inventory_list"
        elif cur_menu in ["Validation Barcode SKU", "Validasi Barcode SKU"]: return "validation_barcode_sku"
        elif cur_menu in ["Precentage Display", "Percentage Display", "Refill Toko"]: return "percentage_display"
        elif cur_menu in ["Latihan Rumus Excel", "Excel Practice", "latihan_excel"]: return "excel_practice"
        elif cur_menu in ["Warehouse Inventory Audit", "Form Auditor", "Audit Form", "form_auditor"]: return "form_auditor"
        elif cur_menu in ["Warehouse Compliance Audit", "compliance_audit", "warehouse_compliance_audit"]: return "compliance_audit"
        elif cur_menu in ["Memo Pengajuan", "memo_pengajuan"]: return "memo_pengajuan"
        elif cur_menu in ["Instock Validation", "instock_validation", "instock-validation"]: return "instock_validation"
        elif cur_menu in ["Refill Shelving", "refill_shelving"]: return "refill_shelving"
        elif cur_menu in ["Reloc Koli to Koli", "reloc-koli-to-koli"]: return "reloc_koli_to_koli"
        elif cur_menu in ["FDR Controller", "fdr_controller", "fdr-controller"]: return "fdr_controller"
        elif cur_menu in ["Store Leader RTO Decission", "Store Leader RTO Decision", "store_leader_rto_decision", "store-leader-rto-decision"]: return "store_leader_rto_decision"
        return "under_development"

    # --- Ongkir Methods ---
    def _fetch_ongkir_barang_datang_from_gsheet(self) -> tuple[list[dict], str]:
        """Menarik Barang Datang dari Spreadsheet BARANG_DATANG_SURABAYA (Ongkir strictly Kolom I / index 8)."""
        import re

        sheet_id = self.ongkir_spreadsheet_id
        tab_name = self.ongkir_sheet_name

        df_raw = pd.DataFrame()
        gid_map = self._fetch_cs_gid_map_sync(sheet_id)
        if gid_map:
            df_raw = self._read_cs_tab_sync(sheet_id, tab_name, gid_map, None, is_log_tab=False)

        if df_raw is None or df_raw.empty:
            try:
                xlsx_bytes = self._download_gsheet_xlsx(sheet_id)
                if xlsx_bytes:
                    xl = pd.ExcelFile(io.BytesIO(xlsx_bytes), engine="openpyxl")
                    matched = next((s for s in xl.sheet_names if s.strip().upper() == tab_name.upper()), None)
                    if matched:
                        df_raw = pd.read_excel(xl, sheet_name=matched, dtype=str)
            except Exception as e_xl:
                print("Ongkir XLSX fallback error:", e_xl)

        if df_raw is None or df_raw.empty:
            try:
                df_gs = self._fetch_gsheet_tab_gspread_fallback(sheet_id, tab_name)
                if df_gs is not None:
                    df_raw = df_gs
            except Exception as e_gs:
                print("Ongkir gspread fallback error:", e_gs)

        if df_raw is None or df_raw.empty:
            return [], f"Gagal membaca tab '{tab_name}' dari Spreadsheet ({sheet_id}). Pastikan Share 'Anyone with the link (Viewer)' aktif."

        if df_raw.shape[1] < 9:
            return [], f"Kolom pada tab '{tab_name}' kurang dari 9 kolom (Kolom I tidak ditemukan)."

        def parse_ongkir_money(val) -> int:
            if val is None or pd.isna(val):
                return 0
            if isinstance(val, (int, float)):
                return 0 if pd.isna(val) else int(round(val))
            s = str(val).strip()
            if not s or s.upper() in ("-", "NONE", "NAN", "NULL", "NAT", "DITOLAK"):
                return 0
            s_clean = re.sub(r'(?i)rp|\s+', '', s)
            # Tangani ribuan titik Indonesia (contoh: 33.000, 136.000, 1.250.000)
            if re.match(r'^-?\d{1,3}(\.\d{3})+$', s_clean):
                s_clean = s_clean.replace(".", "")
            elif "," in s_clean and "." in s_clean:
                if s_clean.rfind(",") > s_clean.rfind("."):
                    s_clean = s_clean.replace(".", "").replace(",", ".")
                else:
                    s_clean = s_clean.replace(",", "")
            elif re.match(r'^-?\d{1,3}(,\d{3})+$', s_clean):
                s_clean = s_clean.replace(",", "")
            else:
                s_clean = s_clean.replace(",", ".")
            try:
                return int(round(float(s_clean)))
            except Exception:
                return safe_int(val, 0)

        def parse_dt_bd(val):
            s = str(val or "").strip()
            if not s or s.upper() in ("-", "NONE", "NAN", "NAT"):
                return None
            if re.match(r"^\d{4}[-/]\d{2}[-/]\d{2}", s):
                dt = pd.to_datetime(s, errors="coerce")
            else:
                dt = pd.to_datetime(s, dayfirst=True, errors="coerce")
                if pd.isna(dt):
                    dt = pd.to_datetime(s, errors="coerce")
            if pd.isna(dt):
                return None
            if getattr(dt, "tzinfo", None) is not None:
                dt = dt.tz_convert("Asia/Jakarta").tz_localize(None)
            return dt

        records = []
        for idx, row in df_raw.iterrows():
            kode = str(row.iloc[0] if not pd.isna(row.iloc[0]) else "").strip()         # Col A (0): Kode
            tgl_raw = row.iloc[1]                                                      # Col B (1): Tanggal dan jam
            supp = str(row.iloc[5] if not pd.isna(row.iloc[5]) else "").strip().upper()  # Col F (5): Supplier
            eksp = str(row.iloc[6] if not pd.isna(row.iloc[6]) else "").strip().upper()  # Col G (6): Ekspedisi
            koli_raw = row.iloc[7]                                                     # Col H (7): Jumlah Koli
            ongkir_col_i = row.iloc[8]                                                 # Col I (8): Nominal Ongkir (KHUSUS KOLOM I)

            if kode.upper() == "KODE" or supp == "SUPPLIER":
                continue
            if not kode and not supp and not eksp:
                continue

            dt_obj = parse_dt_bd(tgl_raw)
            tgl_disp = dt_obj.strftime("%d-%m-%Y %H:%M:%S") if dt_obj is not None else str(tgl_raw or "-")
            tgl_ymd = dt_obj.strftime("%Y-%m-%d") if dt_obj is not None else ""
            sort_ts = dt_obj.timestamp() if dt_obj is not None else 0.0

            koli_val = parse_ongkir_money(koli_raw)
            ongkir_val = parse_ongkir_money(ongkir_col_i)

            records.append({
                "id": f"gsheet_{kode or idx}",
                "kode": kode,
                "supplier": supp if supp and supp != "NAN" else "-",
                "ekspedisi": eksp if eksp and eksp != "NAN" else "-",
                "total_koli": koli_val,
                "total_ongkir": ongkir_val,
                "created_at": tgl_disp,
                "_date_ymd": tgl_ymd,
                "_sort_ts": sort_ts,
                "_source": "GSHEET_BD",
                "_jenis": "BARANG_DATANG"
            })

        return records, f"Berhasil memuat {len(records):,} data Barang Datang dari {tab_name}."

    def load_ongkir_data(self, force_refresh: bool = False):
        combined_rows = []
        gsheet_ok = True
        gsheet_msg = ""

        # 1. Barang Datang -> Google Spreadsheet (pakai cache 5 menit kecuali force_refresh=True)
        try:
            use_cache = (
                (not force_refresh)
                and bool(self._ongkir_bd_cache)
                and (time.time() - self._ongkir_bd_last_fetch < 300)
            )
            if use_cache:
                bd_rows = list(self._ongkir_bd_cache)
                gsheet_msg = f"Menggunakan cache Barang Datang ({len(bd_rows):,} baris)."
            else:
                bd_rows, gs_msg = self._fetch_ongkir_barang_datang_from_gsheet()
                gsheet_msg = gs_msg
                if bd_rows:
                    self._ongkir_bd_cache = list(bd_rows)
                    self._ongkir_bd_last_fetch = time.time()
                    self.ongkir_gsheet_last_sync.set(datetime.now(WIB).strftime("%d-%m-%Y %H:%M:%S WIB"))
                    self.ongkir_gsheet_status.set(f"✅ {gs_msg}")
                else:
                    gsheet_ok = False
                    self.ongkir_gsheet_status.set(f"⚠️ {gs_msg}")

            if bd_rows:
                combined_rows.extend(bd_rows)
        except Exception as e_gs:
            gsheet_ok = False
            gsheet_msg = f"Gagal load Spreadsheet: {e_gs}"
            self.ongkir_gsheet_status.set(f"⚠️ {gsheet_msg}")
            print("Ongkir GSheet load error:", e_gs)

        # 2. RTO -> Supabase (shipping_costs)
        try:
            client = get_supabase()
            if client:
                res = client.table("shipping_costs").select("*").execute()
                if res.data:
                    df = pd.DataFrame(res.data)
                    if "created_at" in df.columns:
                        df = format_datetime_wib(df, "created_at")
                    for r in df.to_dict(orient="records"):
                        supp_up = str(r.get("supplier", "")).strip().upper()
                        # Hanya ambil RTO dari Supabase agar Barang Datang murni dari Spreadsheet
                        if "RTO" not in supp_up:
                            continue
                        dt_str = str(r.get("created_at", r.get("tanggal", ""))).strip()
                        try:
                            dt_p = pd.to_datetime(dt_str, dayfirst=True, errors="coerce")
                            ymd = dt_p.strftime("%Y-%m-%d") if pd.notna(dt_p) else ""
                            sts = dt_p.timestamp() if pd.notna(dt_p) else 0.0
                        except Exception:
                            ymd, sts = "", 0.0
                        r["_date_ymd"] = ymd
                        r["_sort_ts"] = sts
                        r["_source"] = "SUPABASE_RTO"
                        r["_jenis"] = "RTO"
                        combined_rows.append(r)
        except Exception as e:
            print("Supabase load error:", e)

        combined_rows.sort(key=lambda x: float(x.get("_sort_ts", 0.0)), reverse=True)
        self.data_list.set(combined_rows)
        return gsheet_ok, (gsheet_msg if gsheet_msg else "Data Ongkir berhasil dimuat.")

    def save_single_ongkir(self, supp: str, eksp: str, koli_str: str, ongkir_str: str, tgl_str: str):
        if not supp.strip():
            return False, "Nama Supplier Wajib Diisi!"

        sup_clean = supp.upper().strip()
        if "RTO" not in sup_clean:
            sup_clean = f"RTO - {sup_clean}"

        client = get_supabase()
        now_time = datetime.now().strftime("%H:%M:%S")
        iso_timestamp = f"{tgl_str}T{now_time}+07:00"

        payload = {
            "supplier": sup_clean,
            "ekspedisi": eksp.upper().strip(),
            "total_koli": safe_int(koli_str, 1),
            "total_ongkir": safe_int(ongkir_str, 0),
            "created_at": iso_timestamp
        }

        try:
            client.table("shipping_costs").insert(payload).execute()
            self.load_ongkir_data(force_refresh=False)
            return True, "✅ Data Ongkir RTO Berhasil Disimpan ke Supabase!"
        except Exception as e:
            return False, f"Gagal Simpan ke Database: {str(e)}"

    def batch_upload_csv(self, file_bytes: bytes):
        try:
            df = pd.read_csv(io.BytesIO(file_bytes))
            df.columns = [str(c).strip().upper() for c in df.columns]

            required = ["SUPPLIER", "EKSPEDISI", "TOTAL KOLI", "ONGKIR", "TANGGAL_JAM"]
            if not all(col in df.columns for col in required):
                return False, "Format CSV Salah! Kolom wajib: SUPPLIER, EKSPEDISI, TOTAL KOLI, ONGKIR, TANGGAL_JAM"

            batch_data = []
            for _, row in df.iterrows():
                sup = str(row["SUPPLIER"]).upper().strip() if not pd.isna(row["SUPPLIER"]) else ""
                if not sup:
                    continue
                if "RTO" not in sup:
                    sup = f"RTO - {sup}"
                eks = str(row["EKSPEDISI"]).upper().strip() if not pd.isna(row["EKSPEDISI"]) else ""

                tgl_raw = row["TANGGAL_JAM"]
                try:
                    dt_parsed = pd.to_datetime(tgl_raw, dayfirst=True)
                    fix_dt = dt_parsed.strftime("%Y-%m-%dT%H:%M:%S+07:00")
                except Exception:
                    fix_dt = datetime.now().strftime("%Y-%m-%dT%H:%M:%S+07:00")

                batch_data.append({
                    "supplier": sup,
                    "ekspedisi": eks,
                    "total_koli": safe_int(row.get("TOTAL KOLI", 1), 1),
                    "total_ongkir": safe_int(row.get("ONGKIR", 0), 0),
                    "created_at": fix_dt
                })

            if batch_data:
                client = get_supabase()
                if client:
                    client.table("shipping_costs").insert(batch_data).execute()
                self.load_ongkir_data(force_refresh=False)
                return True, f"🚀 Berhasil Upload {len(batch_data)} Data CSV RTO!"
            return False, "Tidak ada data valid yang diupload."
        except Exception as e:
            return False, f"Gagal Upload Batch: {e}"

    def toggle_select_id(self, row_id: str):
        if str(row_id).startswith("gsheet_"):
            return
        cur = list(self.selected_ids())
        if row_id in cur:
            cur.remove(row_id)
        else:
            cur.append(row_id)
        self.selected_ids.set(cur)

    # FITUR SELECT ALL & UNSELECT ALL (KHUSUS DATA RTO SUPABASE)
    def toggle_select_all_filtered(self):
        filtered_items = self.get_filtered_ongkir()
        all_ids = [
            str(x.get("id")) for x in filtered_items
            if x.get("id") is not None and x.get("_source") == "SUPABASE_RTO" and not str(x.get("id")).startswith("gsheet_")
        ]

        cur_selected = set(self.selected_ids())
        if all_ids and all(item_id in cur_selected for item_id in all_ids):
            self.selected_ids.set([])
        else:
            self.selected_ids.set(all_ids)

    def execute_delete(self):
        s = [x for x in self.selected_ids() if not str(x).startswith("gsheet_")]
        if not s:
            return False, "Tidak ada data RTO (Supabase) yang dipilih."
        try:
            client = get_supabase()
            if client:
                client.table("shipping_costs").delete().in_("id", s).execute()
            self.selected_ids.set([])
            self.show_delete_modal.set(False)
            self.load_ongkir_data(force_refresh=False)
            return True, "🗑️ Data RTO Berhasil Dihapus!"
        except Exception as e:
            return False, f"Gagal Hapus: {e}"

    def get_filtered_ongkir(self) -> list[dict]:
        res = self.data_list()

        # 1. Filter Ekspedisi
        flt_eks = self.filter_ekspedisi()
        if flt_eks != "SEMUA":
            res = [x for x in res if str(x.get("ekspedisi", "")).strip().upper() == flt_eks.strip().upper()]

        # 2. Filter Berdasarkan Tanggal (Tgl Awal s/d Tgl Akhir)
        tgl_start_str = str(self.filter_tgl_start()).strip()
        tgl_end_str = str(self.filter_tgl_end()).strip()

        if (tgl_start_str or tgl_end_str) and res:
            dt_start = pd.to_datetime(tgl_start_str).strftime("%Y-%m-%d") if tgl_start_str else ""
            dt_end = pd.to_datetime(tgl_end_str).strftime("%Y-%m-%d") if tgl_end_str else ""

            filtered_res = []
            for x in res:
                ymd = str(x.get("_date_ymd", "")).strip()
                if not ymd:
                    tgl_raw = str(x.get("created_at", x.get("tanggal", ""))).strip()
                    try:
                        ymd = pd.to_datetime(tgl_raw, dayfirst=True).strftime("%Y-%m-%d")
                    except Exception:
                        ymd = ""
                if not ymd:
                    filtered_res.append(x)
                    continue
                if dt_start and ymd < dt_start:
                    continue
                if dt_end and ymd > dt_end:
                    continue
                filtered_res.append(x)
            res = filtered_res

        return res

    def get_list_ekspedisi_options(self) -> list[str]:
        eksp = list(set([
            str(x.get("ekspedisi", "")).strip().upper()
            for x in self.data_list()
            if x.get("ekspedisi") and str(x.get("ekspedisi")).strip() != "-"
        ]))
        return ["SEMUA"] + sorted(eksp)

    # =========================================================================
    # METRIK DATABASE ONGKIR (LENGKAP 9 METRIK: ALL, DATANG, RTO)
    # =========================================================================
    # --- ROW 1: TOTAL KESELURUHAN (ALL) ---
    def metric_total_biaya_all(self) -> str:
        return f"Rp {sum([safe_int(x.get('total_ongkir', 0)) for x in self.get_filtered_ongkir()]):,.0f}"

    def metric_total_koli_all(self) -> str:
        return f"{sum([safe_int(x.get('total_koli', x.get('koli', 0))) for x in self.get_filtered_ongkir()]):,.0f} Koli"

    def metric_avg_cost_all(self) -> str:
        data = self.get_filtered_ongkir()
        biaya = sum([safe_int(x.get("total_ongkir", 0)) for x in data])
        koli = sum([safe_int(x.get("total_koli", x.get("koli", 0))) for x in data])
        return f"Rp {(biaya / koli) if koli > 0 else 0:,.0f}"

    # --- ROW 2: BARANG DATANG (DARI SPREADSHEET) ---
    def metric_biaya_datang(self) -> str:
        data = [x for x in self.get_filtered_ongkir() if x.get("_jenis", "RTO" if "RTO" in str(x.get("supplier", "")).upper() else "BARANG_DATANG") == "BARANG_DATANG"]
        return f"Rp {sum([safe_int(x.get('total_ongkir', 0)) for x in data]):,.0f}"

    def metric_koli_datang(self) -> str:
        data = [x for x in self.get_filtered_ongkir() if x.get("_jenis", "RTO" if "RTO" in str(x.get("supplier", "")).upper() else "BARANG_DATANG") == "BARANG_DATANG"]
        return f"{sum([safe_int(x.get('total_koli', x.get('koli', 0))) for x in data]):,.0f} Koli"

    def metric_avg_datang(self) -> str:
        data = [x for x in self.get_filtered_ongkir() if x.get("_jenis", "RTO" if "RTO" in str(x.get("supplier", "")).upper() else "BARANG_DATANG") == "BARANG_DATANG"]
        biaya = sum([safe_int(x.get("total_ongkir", 0)) for x in data])
        koli = sum([safe_int(x.get("total_koli", x.get("koli", 0))) for x in data])
        return f"Rp {(biaya / koli) if koli > 0 else 0:,.0f}"

    # --- ROW 3: RTO (DARI UPLOAD / INPUT MANUAL SUPABASE) ---
    def metric_biaya_rto(self) -> str:
        data = [x for x in self.get_filtered_ongkir() if x.get("_jenis", "RTO" if "RTO" in str(x.get("supplier", "")).upper() else "BARANG_DATANG") == "RTO"]
        return f"Rp {sum([safe_int(x.get('total_ongkir', 0)) for x in data]):,.0f}"

    def metric_koli_rto(self) -> str:
        data = [x for x in self.get_filtered_ongkir() if x.get("_jenis", "RTO" if "RTO" in str(x.get("supplier", "")).upper() else "BARANG_DATANG") == "RTO"]
        return f"{sum([safe_int(x.get('total_koli', x.get('koli', 0))) for x in data]):,.0f} Koli"

    def metric_avg_rto(self) -> str:
        data = [x for x in self.get_filtered_ongkir() if x.get("_jenis", "RTO" if "RTO" in str(x.get("supplier", "")).upper() else "BARANG_DATANG") == "RTO"]
        biaya = sum([safe_int(x.get("total_ongkir", 0)) for x in data])
        koli = sum([safe_int(x.get("total_koli", x.get("koli", 0))) for x in data])
        return f"Rp {(biaya / koli) if koli > 0 else 0:,.0f}"

        
    # --- Stock Minus (Google Spreadsheet: Hanya Kolom A - K) ---
    def _get_sm_workbook_xlsx(self, force_refresh: bool = True):
        sheet_id = self.sm_spreadsheet_id
        xlsx_bytes = None
        if (not force_refresh) and self._sm_gsheet_xlsx_bytes and (time.time() - self._sm_gsheet_last_fetch < 300):
            xlsx_bytes = self._sm_gsheet_xlsx_bytes
        else:
            try:
                xlsx_bytes = self._download_gsheet_xlsx(sheet_id)
                if xlsx_bytes:
                    self._sm_gsheet_xlsx_bytes = xlsx_bytes
                    self._sm_gsheet_last_fetch = time.time()
            except Exception as e_dl:
                print("SM XLSX GSheet download error:", e_dl)
                xlsx_bytes = None

        if not xlsx_bytes:
            return None
        return pd.ExcelFile(io.BytesIO(xlsx_bytes), engine="openpyxl")

    async def load_stock_minus_from_gsheet_async(self, branch_name: str = None, force_refresh: bool = True):
        """
        Menarik data Stock Minus & Stock Cover per cabang (STRICT 1 cabang, tidak lintas cabang):
        - JEZ SURABAYA -> Minus: 'JEZ SURABAYA' | Cover: 'STOCK SURABAYA'
        - JEZ SEMARANG -> Minus: 'JEZ SEMARANG' | Cover: 'STOCK SEMARANG'
        - JEZ SIDOARJO -> Minus: 'JEZ SIDOARJO' | Cover: 'STOCK SIDOARJO'
        Hanya mengambil Kolom A s/d Kolom K (11 kolom pertama).
        """
        try:
            import sys

            BRANCH_TAB_MAP = {
                "JEZ SURABAYA": ("JEZ SURABAYA", "STOCK SURABAYA"),
                "JEZ SEMARANG": ("JEZ SEMARANG", "STOCK SEMARANG"),
                "JEZ SIDOARJO": ("JEZ SIDOARJO", "STOCK SIDOARJO"),
            }

            branch = str(branch_name or self.sm_selected_branch() or "JEZ SURABAYA").strip().upper()
            if branch not in BRANCH_TAB_MAP:
                branch = "JEZ SURABAYA"

            minus_tab, stock_tab = BRANCH_TAB_MAP[branch]
            self.sm_selected_branch.set(branch)
            is_browser = (sys.platform == "emscripten")

            df_minus_raw = None
            df_stock_raw = None
            df_log = pd.DataFrame()
            err_detail = ""

            if is_browser:
                df_minus_raw, err_m = await self._fetch_cs_tab_browser(self.sm_spreadsheet_id, minus_tab, is_log_tab=False)
                df_stock_raw, _ = await self._fetch_cs_tab_browser(self.sm_spreadsheet_id, stock_tab, is_log_tab=False)
                df_log, _ = await self._fetch_cs_tab_browser(self.sm_spreadsheet_id, "SNAPSHOT_LOG", is_log_tab=True)
                err_detail = err_m
            else:
                xl = self._get_sm_workbook_xlsx(force_refresh=force_refresh)
                if xl is not None:
                    matched_m = next((s for s in xl.sheet_names if s.strip().upper() == minus_tab), None)
                    if matched_m:
                        df_minus_raw = pd.read_excel(xl, sheet_name=matched_m, dtype=str)

                    matched_s = next((s for s in xl.sheet_names if s.strip().upper() == stock_tab), None)
                    if matched_s:
                        df_stock_raw = pd.read_excel(xl, sheet_name=matched_s, dtype=str)

                    matched_log = next((s for s in xl.sheet_names if s.strip().upper() == "SNAPSHOT_LOG"), None)
                    if matched_log:
                        df_log = pd.read_excel(xl, sheet_name=matched_log, dtype=str)

                if df_minus_raw is None:
                    gid_map = self._fetch_cs_gid_map_sync(self.sm_spreadsheet_id)
                    if gid_map and minus_tab in gid_map:
                        df_minus_raw = self._read_cs_tab_sync(self.sm_spreadsheet_id, minus_tab, gid_map, None, is_log_tab=False)
                        if stock_tab in gid_map:
                            df_stock_raw = self._read_cs_tab_sync(self.sm_spreadsheet_id, stock_tab, gid_map, None, is_log_tab=False)
                        if "SNAPSHOT_LOG" in gid_map:
                            df_log = self._read_cs_tab_sync(self.sm_spreadsheet_id, "SNAPSHOT_LOG", gid_map, None, is_log_tab=True)

                if df_minus_raw is None:
                    try:
                        df_minus_raw = self._fetch_gsheet_tab_gspread_fallback(self.sm_spreadsheet_id, minus_tab)
                        df_stock_raw = self._fetch_gsheet_tab_gspread_fallback(self.sm_spreadsheet_id, stock_tab)
                        df_log_fb = self._fetch_gsheet_tab_gspread_fallback(self.sm_spreadsheet_id, "SNAPSHOT_LOG")
                        if df_log_fb is not None:
                            df_log = df_log_fb
                    except Exception as e_fb:
                        err_detail = str(e_fb)

            if df_minus_raw is None:
                detail = f" Detail: {err_detail}" if err_detail else ""
                return False, (
                    f"Gagal membaca tab '{minus_tab}' dari Google Spreadsheet ({self.sm_spreadsheet_id})! "
                    f"Pastikan akses Share Spreadsheet 'Anyone with the link (Viewer)' aktif.{detail}"
                )

            # Ambil waktu update dari SNAPSHOT_LOG
            sync_ts = ""
            if df_log is not None and not df_log.empty:
                df_l = df_log.copy()
                df_l.columns = [str(c).strip().lower() for c in df_l.columns]
                if "branch" in df_l.columns and "updated_at" in df_l.columns:
                    m_log = df_l[df_l["branch"].fillna("").astype(str).str.strip().str.upper() == branch]
                    if not m_log.empty:
                        sync_ts = str(m_log["updated_at"].iloc[0]).strip()

            wib_str = (f"{sync_ts} WIB" if sync_ts and "WIB" not in sync_ts.upper() else sync_ts) or datetime.now(WIB).strftime("%d/%m/%Y %H:%M:%S WIB")
            self.sm_last_sync_time.set(wib_str)

            # AMBIL HANYA KOLOM A SAMPAI KOLOM K (INDEX 0..10) UNTUK MINUS & STOCK COVER
            df_minus_ak = df_minus_raw.iloc[:, :11].copy()
            df_stock_ak = df_stock_raw.iloc[:, :11].copy() if df_stock_raw is not None else None

            return self._process_stock_minus_df(
                df_minus_ak,
                df_stock_in=df_stock_ak,
                branch_label=branch,
                stock_tab_label=stock_tab
            )
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Gagal memuat Stock Minus dari Spreadsheet: {e}"

    def _process_stock_minus_df(
        self,
        df_in: pd.DataFrame,
        df_stock_in: pd.DataFrame = None,
        branch_label: str = "",
        stock_tab_label: str = ""
    ):
        try:
            # 1. Siapkan Data Minus (Hanya Kolom A - K)
            df = df_in.iloc[:, :11].copy()
            df.columns = [str(c).strip().upper() for c in df.columns]

            if df.shape[1] < 10:
                return False, f"Jumlah kolom kurang dari 10 (terdeteksi {df.shape[1]} kolom)!"

            col_bin = 'BIN' if 'BIN' in df.columns else df.columns[1]
            col_sku = 'SKU' if 'SKU' in df.columns else df.columns[2]
            col_qty = next((c for c in df.columns if 'QTY SYSTEM' in c or 'QTY SYS' in c), None)
            if col_qty is None:
                col_qty = df.columns[9]

            if df.empty:
                df_empty_ak = pd.DataFrame(columns=df.columns.tolist())
                df_empty_setup = pd.DataFrame(columns=["BIN AWAL", "BIN TUJUAN", "SKU", "QUANTITY", "NOTES"])

                self.total_qty_minus.set(0)
                self.total_tercover.set(0)
                self.total_sisa_adj.set(0)

                self._raw_df_minus_awal = df_empty_ak.copy()
                self._raw_df_set_up = df_empty_setup.copy()
                self._raw_df_need_adj = df_empty_ak.copy()

                self.df_minus_awal_headers.set(df_empty_ak.columns.tolist())
                self.df_minus_awal_rows.set([])
                self.df_set_up_headers.set(df_empty_setup.columns.tolist())
                self.df_set_up_rows.set([])
                self.df_need_adj_headers.set(df_empty_ak.columns.tolist())
                self.df_need_adj_rows.set([])

                self.stock_minus_processed.set(True)
                lbl = f" ({branch_label})" if branch_label else ""
                return True, f"Data Stock Minus{lbl} berhasil dimuat! (0 item minus)"

            def clean_qty_series(ser):
                num = pd.to_numeric(
                    ser.fillna("0").astype(str).str.strip().str.replace(",", "", regex=False),
                    errors='coerce'
                ).fillna(0)
                return num.apply(lambda x: int(x) if float(x).is_integer() else x)

            def clean_sku_series(ser):
                return (
                    ser.fillna("").astype(str).str.strip().str.upper()
                    .str.replace(r'\.0$', '', regex=True)
                )

            def clean_bin_series(ser):
                return ser.fillna("").astype(str).str.strip().str.upper()

            df[col_qty] = clean_qty_series(df[col_qty])
            df[col_sku] = clean_sku_series(df[col_sku])
            df[col_bin] = clean_bin_series(df[col_bin])
            df = df[(df[col_sku] != "") & (df[col_sku] != "NAN") & (df[col_bin] != "")].copy()

            df_minus_awal = df[df[col_qty] < 0].copy()

            # 2. Siapkan Pool Stock Cover (HANYA dari cabang yang sama, Kolom A - K)
            inventory = {}
            if df_stock_in is not None:
                if not df_stock_in.empty and df_stock_in.shape[1] >= 10:
                    df_stk = df_stock_in.iloc[:, :11].copy()
                    df_stk.columns = [str(c).strip().upper() for c in df_stk.columns]
                    c_bin_s = 'BIN' if 'BIN' in df_stk.columns else df_stk.columns[1]
                    c_sku_s = 'SKU' if 'SKU' in df_stk.columns else df_stk.columns[2]
                    c_qty_s = next((c for c in df_stk.columns if 'QTY SYSTEM' in c or 'QTY SYS' in c), None)
                    if c_qty_s is None:
                        c_qty_s = df_stk.columns[9]

                    df_stk[c_qty_s] = clean_qty_series(df_stk[c_qty_s])
                    df_stk[c_sku_s] = clean_sku_series(df_stk[c_sku_s])
                    df_stk[c_bin_s] = clean_bin_series(df_stk[c_bin_s])

                    df_positif = df_stk[(df_stk[c_qty_s] > 0) & (df_stk[c_sku_s] != "") & (df_stk[c_sku_s] != "NAN") & (df_stk[c_bin_s] != "")]
                    if not df_positif.empty:
                        pos_agg = df_positif.groupby([c_sku_s, c_bin_s])[c_qty_s].sum()
                        for (s, b), q in pos_agg.items():
                            if s not in inventory:
                                inventory[s] = {}
                            inventory[s][b] = q
            else:
                # Fallback mode file tunggal (upload manual)
                df_positif = df[df[col_qty] > 0]
                if not df_positif.empty:
                    pos_agg = df_positif.groupby([col_sku, col_bin])[col_qty].sum()
                    for (s, b), q in pos_agg.items():
                        if s not in inventory:
                            inventory[s] = {}
                        inventory[s][b] = q

            # 3. Prioritas Cover BIN (tetap sama seperti aturan menu sebelumnya)
            prior_bins = [
                "RAK ACC LT.1", "STAGGING INBOUND", "STAGING INBOUND",
                "STAGGING OUTBOUND", "STAGING OUTBOUND",
                "KARANTINA DC", "KARANTINA STORE 02", "KARANTINA",
                "STAGGING REFUND", "STAGING GAGAL QC", "STAGGING LT.3",
                "STAGGING OUTBOUND SEMARANG", "STAGGING OUTBOUND SIDOARJO",
                "STAGGING LT.2", "LT.4"
            ]

            set_up_results = []
            df_need_adj_list = []

            minus_records = df_minus_awal.to_dict(orient='records')
            for row in minus_records:
                sku = row[col_sku]
                bin_asal = row[col_bin]
                qty_min = row[col_qty]
                sisa_minus = abs(qty_min)

                if sku in inventory and any(v > 0 for v in inventory[sku].values()):
                    sku_stock = inventory[sku]
                    while sisa_minus > 0:
                        bin_solusi = ""
                        if bin_asal == "TOKO":
                            for b_lt2 in ["STAGGING LT.2", "LT.2", "GUDANG LT.2", "GUDANG LT 2"]:
                                if sku_stock.get(b_lt2, 0) > 0:
                                    bin_solusi = b_lt2
                                    break
                        elif bin_asal in ["STAGGING LT.2", "LT.2", "GUDANG LT.2", "GUDANG LT 2"] and sku_stock.get("TOKO", 0) > 0:
                            bin_solusi = "TOKO"

                        if not bin_solusi:
                            for b in prior_bins:
                                if sku_stock.get(b, 0) > 0:
                                    bin_solusi = b
                                    break

                        if not bin_solusi:
                            for b, q in sku_stock.items():
                                if b != "REJECT DEFECT" and q > 0:
                                    bin_solusi = b
                                    break

                        if not bin_solusi:
                            break
                        else:
                            qty_tersedia = sku_stock[bin_solusi]
                            ambil = min(sisa_minus, qty_tersedia)
                            ambil_clean = int(ambil) if float(ambil).is_integer() else ambil
                            set_up_results.append({
                                "BIN AWAL": bin_solusi,
                                "BIN TUJUAN": bin_asal,
                                "SKU": sku,
                                "QUANTITY": ambil_clean,
                                "NOTES": "STOCK MINUS"
                            })
                            sku_stock[bin_solusi] -= ambil
                            sisa_minus -= ambil

                if sisa_minus > 0:
                    row_adj = dict(row)
                    sisa_clean = int(sisa_minus) if float(sisa_minus).is_integer() else sisa_minus
                    row_adj[col_qty] = -sisa_clean
                    df_need_adj_list.append(row_adj)

            setup_cols = ["BIN AWAL", "BIN TUJUAN", "SKU", "QUANTITY", "NOTES"]
            df_s = pd.DataFrame(set_up_results) if set_up_results else pd.DataFrame(columns=setup_cols)
            df_n = pd.DataFrame(df_need_adj_list) if df_need_adj_list else pd.DataFrame(columns=df.columns.tolist())

            tot_minus_val = int(abs(df_minus_awal[col_qty].sum())) if not df_minus_awal.empty else 0
            tot_cover_val = int(df_s["QUANTITY"].sum()) if not df_s.empty else 0
            tot_sisa_val = int(abs(df_n[col_qty].sum())) if not df_n.empty and col_qty in df_n.columns else 0

            self.total_qty_minus.set(tot_minus_val)
            self.total_tercover.set(tot_cover_val)
            self.total_sisa_adj.set(tot_sisa_val)

            self._raw_df_minus_awal = df_minus_awal
            self._raw_df_set_up = df_s
            self._raw_df_need_adj = df_n

            self.df_minus_awal_headers.set(df_minus_awal.columns.tolist())
            self.df_minus_awal_rows.set(df_minus_awal.fillna("").astype(str).values.tolist() if not df_minus_awal.empty else [])
            self.df_set_up_headers.set(df_s.columns.tolist())
            self.df_set_up_rows.set(df_s.fillna("").astype(str).values.tolist() if not df_s.empty else [])
            self.df_need_adj_headers.set(df_n.columns.tolist())
            self.df_need_adj_rows.set(df_n.fillna("").astype(str).values.tolist() if not df_n.empty else [])

            self.stock_minus_processed.set(True)
            lbl = f" {branch_label}" if branch_label else ""
            cov_info = f" | Cover: {stock_tab_label}" if stock_tab_label else ""
            return True, f"Stock Minus{lbl} selesai! ({len(df_minus_awal):,} baris minus | Tercover: {tot_cover_val:,} pcs | Sisa Adj: {tot_sisa_val:,} pcs{cov_info})"
        except Exception as e:
            return False, f"Gagal memproses data Stock Minus: {e}"

    def process_stock_minus_file(self, file_path_or_bytes, file_name: str):
        try:
            source = file_path_or_bytes if isinstance(file_path_or_bytes, str) else io.BytesIO(file_path_or_bytes)
            if file_name.lower().endswith(('.xlsx', '.xls')):
                try:
                    df = pd.read_excel(source, engine="calamine", dtype=str)
                except Exception:
                    df = pd.read_excel(source, engine="openpyxl", dtype=str)
            else:
                df = pd.read_csv(source, dtype=str)
            return self._process_stock_minus_df(df)
        except Exception as e:
            return False, f"Gagal memproses file: {e}"
            
    # --- Putaway Compare Processing ---
    def process_putaway_compare(self, ds_bytes: bytes, ds_name: str, asal_bytes: bytes, asal_name: str):
        try:
            df_ds = pd.read_excel(io.BytesIO(ds_bytes), engine="openpyxl") if ds_name.endswith(('.xlsx', '.xls')) else pd.read_csv(io.BytesIO(ds_bytes))
            df_asal = pd.read_excel(io.BytesIO(asal_bytes), engine="openpyxl") if asal_name.endswith(('.xlsx', '.xls')) else pd.read_csv(io.BytesIO(ds_bytes))
            df_asal_updated = df_asal.copy()
            self.putaway_qty_system.set(int(pd.to_numeric(df_asal_updated.iloc[:, 9], errors='coerce').sum()))

            def get_col_idx(df_target, keywords, default_idx):
                for i, col in enumerate(df_target.columns):
                    if any(k.lower() in str(col).lower() for k in keywords): return i
                return default_idx

            c_bin_a = get_col_idx(df_asal, ['bin', 'lokasi'], 1)
            c_sku_a = get_col_idx(df_asal, ['sku', 'item code'], 2)
            c_qty_a = get_col_idx(df_asal, ['qty system', 'quantity', 'stok'], 9)
            c_bin_d = get_col_idx(df_ds, ['bin', 'tujuan'], 0)
            c_sku_d = get_col_idx(df_ds, ['sku', 'item'], 1)
            c_qty_d = get_col_idx(df_ds, ['qty', 'jumlah'], 2)

            bin_qty_dict = {}
            for _, row in df_asal_updated.iterrows():
                try:
                    key = f"{str(row.iloc[c_bin_a])}|{str(row.iloc[c_sku_a])}"
                    qty = pd.to_numeric(row.iloc[c_qty_a], errors='coerce')
                    bin_qty_dict[key] = qty if pd.notna(qty) else 0
                except: continue

            out_data = []
            for _, row in df_ds.iterrows():
                try:
                    sku = str(row.iloc[c_sku_d])
                    diff_qty = pd.to_numeric(row.iloc[c_qty_d], errors='coerce')
                    if pd.isna(diff_qty) or diff_qty <= 0: continue
                    bin_tujuan, rem = str(row.iloc[c_bin_d]), int(diff_qty)
                    patterns = ["STAGING LT.3", "STAGGING LT.3", "STAGING", "STAGGING", "KARANTINA", "NORMAL"]
                    for pattern in patterns:
                        if rem <= 0: break
                        for key in list(bin_qty_dict.keys()):
                            qty_avail = bin_qty_dict[key]
                            if qty_avail <= 0: continue
                            b_name, s_name = key.split("|")
                            if s_name != sku: continue
                            match = False
                            if pattern == "NORMAL":
                                if not any(x in b_name.upper() for x in ["STAG", "KARANTINA"]): match = True
                            else:
                                if pattern in b_name.upper(): match = True
                            if match:
                                take = min(rem, qty_avail)
                                bin_qty_dict[key] -= take
                                rem -= take
                                out_data.append([bin_tujuan, sku, int(diff_qty), b_name, take, rem, "FULLY SETUP" if rem == 0 else "PARTIAL SETUP"])
                                if rem <= 0: break
                    if rem > 0: out_data.append([bin_tujuan, sku, int(diff_qty), "(NO BIN)", 0, rem, "PERLU CARI STOCK MANUAL"])
                except: continue

            df_comp = pd.DataFrame(out_data, columns=["BIN ASAL", "SKU", "QTY PUTAWAY", "BIN DITEMUKAN", "QUANTITY", "DIFF", "STATUS"])
            for idx in df_asal_updated.index:
                key = f"{str(df_asal_updated.iloc[idx, c_bin_a])}|{str(df_asal_updated.iloc[idx, c_sku_a])}"
                if key in bin_qty_dict: df_asal_updated.iloc[idx, c_qty_a] = bin_qty_dict[key]

            df_plist = df_comp[df_comp['STATUS'].str.contains("SETUP")].copy()
            if not df_plist.empty:
                df_plist = df_plist.rename(columns={"BIN DITEMUKAN": "BIN AWAL", "BIN ASAL": "BIN TUJUAN"})
                df_plist = df_plist[["BIN AWAL", "BIN TUJUAN", "SKU", "QUANTITY", "STATUS"]]
                df_plist.columns = ["BIN AWAL", "BIN TUJUAN", "SKU", "QUANTITY", "NOTES"]
                df_plist['NOTES'] = "PUTAWAY"
            else: df_plist = pd.DataFrame(columns=["BIN AWAL", "BIN TUJUAN", "SKU", "QUANTITY", "NOTES"])

            df_kurang = df_comp[df_comp['STATUS'] == "PERLU CARI STOCK MANUAL"].copy()
            area = self.area_putaway()
            if area == "DC LANTAI 1": kw_out = ["GL1-DC-PUTAWAY", "STAG"]
            elif area == "DC LANTAI 2": kw_out = ["GL2-DC-PUTAWAY", "STAG"]
            elif area == "DC LANTAI 3": kw_out = ["GL3-DC-PUTAWAY", "STAG"]
            elif area == "JERSEY ZONE": kw_out = ["JZ-PUTAWAY", "STAG"]
            else: kw_out = ["STAG", "PUTAWAY"]

            bin_series = df_asal_updated.iloc[:, c_bin_a].astype(str).str.upper()
            mask_kw = bin_series.str.contains(kw_out[0], na=False)
            for kw in kw_out[1:]: mask_kw = mask_kw | bin_series.str.contains(kw, na=False)
            mask_out = (pd.to_numeric(df_asal_updated.iloc[:, c_qty_a], errors='coerce') > 0) & mask_kw
            df_outstanding = df_asal_updated[mask_out].copy()

            self.putaway_total_setup.set(int(df_plist['QUANTITY'].sum()) if not df_plist.empty else 0)
            self.putaway_kurang_setup.set(int(df_kurang['DIFF'].sum()) if not df_kurang.empty else 0)
            sisa = 0
            if not df_outstanding.empty:
                qty_col = [c for c in df_outstanding.columns if 'qty' in str(c).lower()]
                if qty_col: sisa = int(pd.to_numeric(df_outstanding[qty_col[0]], errors='coerce').sum())
            self.putaway_sisa_stok.set(sisa)

            self._raw_df_comp, self._raw_df_plist = df_comp, df_plist
            self._raw_df_kurang, self._raw_df_out, self._raw_df_updated = df_kurang, df_outstanding, df_asal_updated
            self.df_comp_headers.set(df_comp.columns.tolist() if not df_comp.empty else [])
            self.df_comp_rows.set(df_comp.fillna("").astype(str).values.tolist() if not df_comp.empty else [])
            self.df_plist_headers.set(df_plist.columns.tolist() if not df_plist.empty else [])
            self.df_plist_rows.set(df_plist.fillna("").astype(str).values.tolist() if not df_plist.empty else [])
            self.df_kurang_headers.set(df_kurang.columns.tolist() if not df_kurang.empty else [])
            self.df_kurang_rows.set(df_kurang.fillna("").astype(str).values.tolist() if not df_kurang.empty else [])
            self.df_out_headers.set(df_outstanding.columns.tolist() if not df_outstanding.empty else [])
            self.df_out_rows.set(df_outstanding.fillna("").astype(str).values.tolist() if not df_outstanding.empty else [])
            self.putaway_processed.set(True)
            return True, "Compare Putaway berhasil diproses!"
        except Exception as e: return False, f"Gagal memproses file Putaway: {e}"

    # --- Compare System Otomatis dari Google Spreadsheet (Anti-CORS & Anti-31-Char Truncate) ---
    def _get_cs_workbook_xlsx(self, force_refresh: bool = True):
        sheet_id = self.cs_spreadsheet_id
        xlsx_bytes = None
        if (not force_refresh) and self._cs_gsheet_xlsx_bytes and (time.time() - self._cs_gsheet_last_fetch < 300):
            xlsx_bytes = self._cs_gsheet_xlsx_bytes
        else:
            try:
                xlsx_bytes = self._download_gsheet_xlsx(sheet_id)
                if xlsx_bytes:
                    self._cs_gsheet_xlsx_bytes = xlsx_bytes
                    self._cs_gsheet_last_fetch = time.time()
            except Exception as e_dl:
                print("CS XLSX GSheet download error:", e_dl)
                xlsx_bytes = None

        if not xlsx_bytes:
            return None
        return pd.ExcelFile(io.BytesIO(xlsx_bytes), engine="openpyxl")

    def _fetch_cs_gid_map_sync(self, sheet_id: str) -> dict:
        """Ambil mapping {NAMA_TAB_UPPER: gid} dari halaman htmlview agar export CSV pakai gid (bebas batas 31 char & lossless)."""
        import re
        import urllib.request

        gid_map = {}
        try:
            url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/htmlview"
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as resp:
                html_txt = resp.read().decode("utf-8", errors="replace")

            for raw_name, gid in re.findall(r'items\.push\(\{name:\s*"([^"]+)"[^}]*?gid:\s*"(\d+)"', html_txt):
                try:
                    clean_name = json.loads(f'"{raw_name}"')
                except Exception:
                    clean_name = raw_name
                gid_map[clean_name.strip().upper()] = gid
        except Exception as e_hv:
            print("CS htmlview gid map error:", e_hv)
        return gid_map

    def _read_cs_tab_sync(self, sheet_id: str, tab_name: str, gid_map: dict, xl, is_log_tab: bool = False) -> pd.DataFrame:
        if not tab_name:
            return pd.DataFrame()
        tab_up = tab_name.strip().upper()

        # 1. Prioritas Utama (Server/Lokal): export?format=csv&gid=... (Nama tab utuh & angka/teks tidak hilang)
        if gid_map and tab_up in gid_map:
            try:
                import urllib.request
                gid = gid_map[tab_up]
                csv_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv&gid={gid}"
                req = urllib.request.Request(csv_url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=45) as resp:
                    text = resp.read().decode("utf-8-sig", errors="replace").strip()
                if text and not text.lstrip().startswith("<"):
                    return pd.read_csv(io.StringIO(text), dtype=str)
            except Exception as e_gid:
                print(f"CS export CSV gid error ({tab_name}):", e_gid)

        # 2. Fallback XLSX dengan pencocokan eksak + 31-karakter prefix
        if xl is not None:
            matched = next((s for s in xl.sheet_names if s.strip().upper() == tab_up), None)
            if not matched and len(tab_up) > 31:
                pref31 = tab_up[:31]
                cands = [s for s in xl.sheet_names if s.strip().upper().startswith(pref31[:29])]
                exact31 = [s for s in xl.sheet_names if s.strip().upper() == pref31]
                if len(exact31) == 1:
                    matched = exact31[0]
                elif len(cands) == 1:
                    matched = cands[0]
            if matched:
                return pd.read_excel(xl, sheet_name=matched, dtype=str)

        # 3. Fallback gviz CSV
        try:
            df_csv = self._fetch_gsheet_tab_csv(sheet_id, tab_name)
            if df_csv is not None:
                if not is_log_tab:
                    cols_low = {str(c).strip().lower() for c in df_csv.columns}
                    if {"id", "st_id", "branch", "phase", "snapshot_date", "sheet_name"}.issubset(cols_low):
                        return pd.DataFrame()
                return df_csv
        except Exception:
            pass

        try:
            df_gs = self._fetch_gsheet_tab_gspread_fallback(sheet_id, tab_name)
            return df_gs if df_gs is not None else pd.DataFrame()
        except Exception:
            return pd.DataFrame()

    async def _fetch_cs_tab_browser(self, sheet_id: str, tab_name: str, is_log_tab: bool = False) -> tuple[pd.DataFrame, str]:
        """Khusus Shinylive/Pyodide di browser: pyfetch CSV lalu fallback <script> JSONP (anti-CORS)."""
        encoded_tab = urllib.parse.quote(tab_name)
        csv_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv&sheet={encoded_tab}&headers=1"
        err_notes = []

        # 1. Coba pyfetch tanpa header User-Agent
        try:
            from pyodide.http import pyfetch
            resp = await pyfetch(csv_url)
            if resp.ok:
                text = (await resp.string()).strip()
                if text and not text.lstrip().startswith("<"):
                    df_res = pd.read_csv(io.StringIO(text), dtype=str)
                    if not is_log_tab:
                        cols_low = {str(c).strip().lower() for c in df_res.columns}
                        if {"id", "st_id", "branch", "phase", "snapshot_date", "sheet_name"}.issubset(cols_low):
                            return pd.DataFrame(), ""
                    return df_res, ""
                err_notes.append("pyfetch: respons HTML/kosong (cek permission Share)")
            else:
                err_notes.append(f"pyfetch HTTP {resp.status}")
        except Exception as e_pf:
            err_notes.append(f"pyfetch: {e_pf}")

        # 2. Fallback Anti-CORS: JSONP via <script> tag
        try:
            import js
            cb_name = f"_gs_cb_{int(time.time() * 1000)}_{random.randint(1000, 9999)}"
            jsonp_url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:json;responseHandler:{cb_name}&sheet={encoded_tab}&headers=1"

            js.eval("""
            if (!window._fetchGvizJsonp) {
                window._fetchGvizJsonp = function(url, cbName) {
                    return new Promise(function(resolve, reject) {
                        let scriptEl = null;
                        let timer = setTimeout(function() {
                            try { delete window[cbName]; } catch(e) {}
                            if (scriptEl && scriptEl.parentNode) scriptEl.parentNode.removeChild(scriptEl);
                            reject(new Error("Timeout JSONP 30 detik"));
                        }, 30000);
                        window[cbName] = function(data) {
                            clearTimeout(timer);
                            try { delete window[cbName]; } catch(e) {}
                            if (scriptEl && scriptEl.parentNode) scriptEl.parentNode.removeChild(scriptEl);
                            resolve(JSON.stringify(data));
                        };
                        scriptEl = document.createElement("script");
                        scriptEl.src = url;
                        scriptEl.onerror = function() {
                            clearTimeout(timer);
                            try { delete window[cbName]; } catch(e) {}
                            if (scriptEl && scriptEl.parentNode) scriptEl.parentNode.removeChild(scriptEl);
                            reject(new Error("Script JSONP gagal dimuat (Pastikan Share Anyone with the link - Viewer)"));
                        };
                        document.head.appendChild(scriptEl);
                    });
                };
            }
            """)

            raw_json_str = await js.window._fetchGvizJsonp(jsonp_url, cb_name)
            payload = json.loads(raw_json_str)
            if payload.get("status") == "error":
                return pd.DataFrame(), f"Google Sheet error: {payload.get('errors')}"

            table = payload.get("table", {})
            cols_meta = table.get("cols", [])
            rows_meta = table.get("rows", [])

            headers = []
            for idx_c, cm in enumerate(cols_meta):
                lbl = str(cm.get("label") or "").strip()
                if not lbl:
                    lbl = str(cm.get("id") or f"COL_{idx_c}").strip()
                headers.append(lbl)

            if not is_log_tab:
                cols_low = {str(c).strip().lower() for c in headers}
                if {"id", "st_id", "branch", "phase", "snapshot_date", "sheet_name"}.issubset(cols_low):
                    return pd.DataFrame(), ""

            parsed_rows = []
            for rm in rows_meta:
                cells = rm.get("c", [])
                row_out = []
                for idx_c in range(len(headers)):
                    c_obj = cells[idx_c] if idx_c < len(cells) else None
                    if c_obj is None:
                        row_out.append("")
                    else:
                        v = c_obj.get("v")
                        f = c_obj.get("f")
                        if v is None:
                            row_out.append(str(f) if f is not None else "")
                        elif isinstance(v, str) and v.startswith("Date("):
                            row_out.append(str(f) if f is not None else v)
                        elif isinstance(v, float) and v.is_integer():
                            if f is not None and str(f).strip().isdigit() and str(f).strip().startswith("0"):
                                row_out.append(str(f).strip())
                            else:
                                row_out.append(str(int(v)))
                        else:
                            row_out.append(str(v))
                parsed_rows.append(row_out)

            return pd.DataFrame(parsed_rows, columns=headers), ""
        except Exception as e_jp:
            err_notes.append(f"JSONP: {e_jp}")
            return pd.DataFrame(), " | ".join(err_notes)

    async def run_compare_system_from_gsheet_async(self, branch_name: str = None, target_date: str = None, force_refresh: bool = True):
        try:
            import re
            import sys

            is_browser = (sys.platform == "emscripten")
            branch = str(branch_name or self.cs_selected_branch() or "JEZ SURABAYA").strip().upper()
            t_date_raw = str(target_date or self.cs_selected_date() or (datetime.now(WIB) - timedelta(days=1)).strftime("%Y-%m-%d")).strip()

            dt_parsed = pd.to_datetime(t_date_raw, errors="coerce")
            if pd.isna(dt_parsed):
                dt_parsed = pd.Timestamp.now(tz="Asia/Jakarta") - pd.Timedelta(days=1)
            t_date = dt_parsed.strftime("%Y-%m-%d")
            t_dmy = dt_parsed.strftime("%d-%m-%Y")

            self.cs_selected_branch.set(branch)
            self.cs_selected_date.set(t_date)

            gid_map = {}
            xl = None
            err_log = ""

            if is_browser:
                df_log, err_log = await self._fetch_cs_tab_browser(self.cs_spreadsheet_id, "SNAPSHOT_LOG", is_log_tab=True)
            else:
                gid_map = self._fetch_cs_gid_map_sync(self.cs_spreadsheet_id)
                if not gid_map:
                    xl = self._get_cs_workbook_xlsx(force_refresh=force_refresh)
                df_log = self._read_cs_tab_sync(self.cs_spreadsheet_id, "SNAPSHOT_LOG", gid_map, xl, is_log_tab=True)

            if df_log is None or df_log.empty:
                detail = f" Detail: {err_log}" if err_log else ""
                return False, (
                    f"Gagal membaca tab 'SNAPSHOT_LOG' dari Google Spreadsheet! "
                    f"Pastikan akses Share Spreadsheet 'Anyone with the link (Viewer)' aktif.{detail}"
                )

            df_log = df_log.copy()
            df_log.columns = [str(c).strip().lower() for c in df_log.columns]

            def norm_ymd(v):
                s = str(v or "").strip()
                if not s:
                    return ""
                m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
                if m:
                    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
                dt_v = pd.to_datetime(s, dayfirst=True, errors="coerce")
                return dt_v.strftime("%Y-%m-%d") if pd.notna(dt_v) else ""

            df_log["_branch_up"] = df_log["branch"].fillna("").astype(str).str.strip().str.upper()
            df_log["_phase_up"] = df_log["phase"].fillna("").astype(str).str.strip().str.upper()
            df_log["_date_ymd"] = df_log["snapshot_date"].apply(norm_ymd)
            df_log["_sched"] = df_log["schedule_time"].fillna("").astype(str).str.strip() if "schedule_time" in df_log.columns else ""

            df_log_filtered = df_log[(df_log["_branch_up"] == branch) & (df_log["_date_ymd"] == t_date)].copy()

            BRANCH_TITLE_MAP = {
                "JEZ SURABAYA": "Surabaya",
                "JEZ SIDOARJO": "Sidoarjo",
                "JEZ SEMARANG": "Semarang",
                "ONLINE HUB SURABAYA": "Online Hub Surabaya",
            }
            br_title = BRANCH_TITLE_MAP.get(branch, branch.replace("JEZ ", "").title())

            async def fetch_phase(phase_code: str, preferred_time: str = ""):
                sub = df_log_filtered[df_log_filtered["_phase_up"] == phase_code]
                if not sub.empty and preferred_time:
                    sub_t = sub[sub["_sched"].str.contains(preferred_time, na=False)]
                    if not sub_t.empty:
                        sub = sub_t

                if not sub.empty:
                    row_l = sub.iloc[0]
                    sh_name = str(row_l.get("sheet_name", "")).strip()
                    tot_rows = safe_int(row_l.get("total_rows", -1), -1)
                    if tot_rows == 0:
                        return pd.DataFrame(), sh_name, 0
                else:
                    if phase_code == "BEFORE":
                        sh_name = f"{t_dmy} {br_title} 06.00"
                    elif phase_code == "AFTER":
                        sh_name = f"{t_dmy} {br_title} 23.00"
                    else:
                        sh_name = f"{t_dmy} {br_title} {phase_code.replace('_', ' ')} 23.00"

                if is_browser:
                    df_p, _ = await self._fetch_cs_tab_browser(self.cs_spreadsheet_id, sh_name, is_log_tab=False)
                else:
                    df_p = self._read_cs_tab_sync(self.cs_spreadsheet_id, sh_name, gid_map, xl, is_log_tab=False)
                return df_p, sh_name, len(df_p)

            df1, sh_before, cnt_before = await fetch_phase("BEFORE", "06")
            df2, sh_after, cnt_after = await fetch_phase("AFTER", "23")

            if df1.empty or df2.empty:
                return False, (
                    f"Data Stock BEFORE (06.00) atau AFTER (23.00) untuk {branch} tanggal {t_date} "
                    f"kosong atau tidak ditemukan! (BEFORE: '{sh_before}' = {cnt_before} baris, AFTER: '{sh_after}' = {cnt_after} baris)"
                )

            df_track_raw, sh_track, cnt_track = await fetch_phase("TRACKING", "23")
            df_po_raw, sh_po, cnt_po = await fetch_phase("PO", "23")
            df_tfin_raw, sh_tfin, cnt_tfin = await fetch_phase("TF_IN", "23")
            df_tfout_raw, sh_tfout, cnt_tfout = await fetch_phase("TF_OUT", "23")
            df_mut_raw, sh_mut, cnt_mut = await fetch_phase("MUTASI", "23")
            df_adj_raw, sh_adj, cnt_adj = await fetch_phase("ADJ", "23")

            # --- Helper Bersih Data & Pencarian Kolom Dinamis ---
            def clean_sku_val(val) -> str:
                if pd.isna(val) or val is None:
                    return ""
                s = re.sub(r'[\s\u200b\ufeff\xa0]+', '', str(val)).upper()
                if s.endswith(".0") and s[:-2].replace(".", "", 1).isdigit():
                    s = s[:-2]
                if re.match(r'^\d+(\.\d+)?[eE][+\-]?\d+$', s):
                    try:
                        s = str(int(round(float(s))))
                    except Exception:
                        pass
                return "" if s in ("", "NAN", "NONE", "-") else s

            def norm_sku_key(val) -> str:
                s = clean_sku_val(val)
                if not s:
                    return ""
                if s.isdigit():
                    s_lstrip = s.lstrip("0")
                    return s_lstrip if s_lstrip else "0"
                return s

            def clean_bin_val(val) -> str:
                if pd.isna(val) or val is None:
                    return ""
                s = str(val).replace("[", "").replace("]", "").strip().upper()
                return "" if s in ("", "NAN", "NONE") else s

            def to_num_series(ser) -> pd.Series:
                return pd.to_numeric(
                    ser.fillna("0").astype(str).str.strip().str.replace(",", "", regex=False),
                    errors="coerce"
                ).fillna(0)

            def get_col_flex(df_in: pd.DataFrame, exact_names: list, contains_names: list, default_idx: int):
                col_map = {str(c).strip().upper(): c for c in df_in.columns}
                for nm in exact_names:
                    if nm.upper() in col_map:
                        return df_in[col_map[nm.upper()]]
                for kw in contains_names:
                    for c_up, orig_c in col_map.items():
                        if kw.upper() in c_up:
                            return df_in[orig_c]
                if df_in.shape[1] > default_idx:
                    return df_in.iloc[:, default_idx]
                return pd.Series("", index=df_in.index)

            preferred_sku_map = {}
            item_name_map = {}
            attr_to_sku_map = {}

            def norm_attr_val(val) -> str:
                return re.sub(r"[^A-Z0-9]", "", str(val or "").upper())

            def register_sku_attr(sku_key: str, brand_val: str, name_val: str, var_val: str):
                if not sku_key:
                    return
                b_n = norm_attr_val(brand_val)
                raw_name = str(name_val or "").strip()
                n_n = norm_attr_val(raw_name)
                v_n = norm_attr_val(var_val)
                if not n_n:
                    return

                name_variants = [n_n]
                # Lepas kode produk di depan ITEM NAME (misal: "11010115 HORIZON FG - BLACK/SILVER")
                parts = raw_name.split(None, 1)
                if len(parts) == 2:
                    n_no_code = norm_attr_val(parts[1])
                    if n_no_code and n_no_code not in name_variants:
                        name_variants.append(n_no_code)

                for nm_v in name_variants:
                    full_art_n = nm_v if (b_n and nm_v.startswith(b_n)) else f"{b_n}{nm_v}"
                    for k in [
                        (full_art_n, v_n),
                        (nm_v, v_n),
                        (b_n, nm_v, v_n),
                    ]:
                        if k not in attr_to_sku_map:
                            attr_to_sku_map[k] = sku_key

            def lookup_sku_by_attr(brand_val: str, art_val: str, color_val: str, size_val: str) -> str:
                b_n = norm_attr_val(brand_val)
                a_n = norm_attr_val(art_val)
                c_n = norm_attr_val(color_val)
                s_n = norm_attr_val(size_val)
                if not a_n:
                    return ""
                full_art_n = a_n if (b_n and a_n.startswith(b_n)) else f"{b_n}{a_n}"
                candidates = [
                    (full_art_n, f"{c_n}{s_n}"),
                    (full_art_n, f"{s_n}{c_n}"),
                    (a_n, f"{c_n}{s_n}"),
                    (a_n, f"{s_n}{c_n}"),
                    (b_n, a_n, f"{c_n}{s_n}"),
                    (b_n, a_n, f"{s_n}{c_n}"),
                    (f"{full_art_n}{c_n}", s_n),
                    (f"{a_n}{c_n}", s_n),
                    (full_art_n, s_n),
                    (a_n, s_n),
                    (b_n, a_n, s_n),
                ]
                for cand in candidates:
                    if cand in attr_to_sku_map:
                        return attr_to_sku_map[cand]
                return ""

            def register_sku_meta(sku_raw: str, name_val: str = ""):
                s_c = clean_sku_val(sku_raw)
                s_k = norm_sku_key(s_c)
                if not s_k:
                    return
                prev = preferred_sku_map.get(s_k)
                if prev is None or len(s_c) > len(prev):
                    preferred_sku_map[s_k] = s_c
                nm = str(name_val or "").strip()
                if nm and nm not in ("-", "NAN", "NONE") and s_k not in item_name_map:
                    item_name_map[s_k] = nm

            def prepare_sku_totals(df_stk: pd.DataFrame) -> pd.DataFrame:
                if df_stk.empty:
                    return pd.DataFrame(columns=["SKU_KEY", "QTY"])
                s_ser = get_col_flex(df_stk, ["SKU", "BARCODE"], ["SKU", "BARCODE"], 2).apply(clean_sku_val)
                qty_col_name = next(
                    (c for c in df_stk.columns if str(c).strip().upper() in ["QTY SYSTEM", "QTY SYS", "SYSTEM QTY"]),
                    next((c for c in df_stk.columns if "QTY" in str(c).strip().upper() and "SO" not in str(c).strip().upper()), None)
                )
                q_raw = df_stk[qty_col_name] if qty_col_name else df_stk.iloc[:, 9]
                q_ser = to_num_series(q_raw)

                br_ser = get_col_flex(df_stk, ["BRAND", "MERK"], ["BRAND", "MERK"], 3).fillna("").astype(str).str.strip()
                nm_ser = get_col_flex(df_stk, ["ITEM NAME", "ARTIKEL"], ["ITEM NAME", "ARTIKEL"], 4).fillna("").astype(str).str.strip()
                vr_ser = get_col_flex(df_stk, ["VARIANT", "SIZE"], ["VARIANT", "SIZE"], 5).fillna("").astype(str).str.strip()

                for s_v, br_v, nm_v, vr_v in zip(s_ser, br_ser, nm_ser, vr_ser):
                    if not s_v:
                        continue
                    full_nm = f"{nm_v} [{vr_v}]" if (vr_v and vr_v not in ("-", "NAN", "NONE")) else nm_v
                    register_sku_meta(s_v, full_nm)
                    register_sku_attr(norm_sku_key(s_v), br_v, nm_v, vr_v)

                df_m = pd.DataFrame({"SKU_KEY": s_ser.apply(norm_sku_key), "QTY": q_ser})
                df_m = df_m[df_m["SKU_KEY"] != ""]
                return df_m.groupby("SKU_KEY", as_index=False)["QTY"].sum()

            data1 = prepare_sku_totals(df1)
            data2 = prepare_sku_totals(df2)

            if data1.empty or data2.empty:
                return False, "Data SKU di Stock BEFORE atau AFTER kosong setelah diparsing!"

            comparison = pd.merge(data1, data2, on="SKU_KEY", how="outer", suffixes=("_Before", "_After")).fillna(0)
            comparison = comparison[(comparison["QTY_Before"] >= 0) & (comparison["QTY_After"] >= 0)].copy()
            comparison["DIFF"] = comparison["QTY_After"] - comparison["QTY_Before"]
            comparison["SKU"] = comparison["SKU_KEY"].map(preferred_sku_map).fillna(comparison["SKU_KEY"])
            comparison["ITEM_NAME"] = comparison["SKU_KEY"].map(item_name_map).fillna("-")

            discrepancies = comparison[comparison["DIFF"] != 0].copy()

            # --- Siapkan 6 DataFrame Pendukung ---
            df_po_clean = pd.DataFrame(columns=["NO_PO", "SKU_KEY", "QTY"])
            if df_po_raw is not None and not df_po_raw.empty and not discrepancies.empty:
                p_no = get_col_flex(df_po_raw, ["NO PO"], ["NO PO"], 0).fillna("-").astype(str).str.strip()
                p_sku = get_col_flex(df_po_raw, ["SKU"], ["SKU", "BARCODE"], 6).apply(norm_sku_key)
                p_qty = to_num_series(get_col_flex(df_po_raw, ["QTY RECEIVE"], ["RECEIVE"], 12))
                df_po_clean = pd.DataFrame({"NO_PO": p_no, "SKU_KEY": p_sku, "QTY": p_qty})
                df_po_clean = df_po_clean[(df_po_clean["SKU_KEY"] != "") & (df_po_clean["QTY"] > 0)]

            df_tfin_clean = pd.DataFrame(columns=["NO_TF", "SKU_KEY", "BIN", "QTY"])
            if df_tfin_raw is not None and not df_tfin_raw.empty and not discrepancies.empty:
                tfin_cols_up = {str(c).strip().upper() for c in df_tfin_raw.columns}
                is_new_tfin_format = ("KODE" in tfin_cols_up or "QTY TERIMA" in tfin_cols_up)

                if is_new_tfin_format:
                    ti_no = get_col_flex(df_tfin_raw, ["KODE", "NO TF"], ["KODE", "NO TF"], 1).fillna("-").astype(str).str.strip()
                    ti_qty = to_num_series(get_col_flex(df_tfin_raw, ["QTY TERIMA", "QTY TF"], ["QTY TERIMA", "QTY"], 9))
                    if "BIN" in tfin_cols_up:
                        ti_bin = get_col_flex(df_tfin_raw, ["BIN"], ["BIN"], 5).apply(clean_bin_val)
                    else:
                        ti_bin = pd.Series("TF_IN", index=df_tfin_raw.index)

                    if "SKU" in tfin_cols_up or "BARCODE" in tfin_cols_up:
                        ti_sku_col = get_col_flex(df_tfin_raw, ["SKU", "BARCODE"], ["SKU", "BARCODE"], 4).apply(norm_sku_key)
                    else:
                        ti_sku_col = pd.Series("", index=df_tfin_raw.index)

                    # Jika ada baris TF IN yang kolom SKU-nya masih blank, fallback lookup ke Stock BEFORE + AFTER
                    if (ti_sku_col == "").any():
                        ti_brand = get_col_flex(df_tfin_raw, ["BRAND"], ["BRAND"], 5).fillna("").astype(str)
                        ti_art = get_col_flex(df_tfin_raw, ["ARTIKEL", "ITEM NAME"], ["ARTIKEL", "ITEM NAME"], 6).fillna("").astype(str)
                        ti_color = get_col_flex(df_tfin_raw, ["WARNA", "COLOR"], ["WARNA", "COLOR"], 7).fillna("").astype(str)
                        ti_size = get_col_flex(df_tfin_raw, ["SIZE", "VARIANT"], ["SIZE", "VARIANT"], 8).fillna("").astype(str)
                        ti_sku = pd.Series(
                            [
                                s_raw if s_raw else lookup_sku_by_attr(b, a, c, sz)
                                for s_raw, b, a, c, sz in zip(ti_sku_col, ti_brand, ti_art, ti_color, ti_size)
                            ],
                            index=df_tfin_raw.index
                        )
                    else:
                        ti_sku = ti_sku_col
                else:
                    ti_no = get_col_flex(df_tfin_raw, ["NO TF"], ["NO TF"], 0).fillna("-").astype(str).str.strip()
                    ti_sku = get_col_flex(df_tfin_raw, ["SKU"], ["SKU", "BARCODE"], 3).apply(norm_sku_key)
                    ti_bin = get_col_flex(df_tfin_raw, ["BIN"], ["BIN"], 5).apply(clean_bin_val)
                    ti_qty = to_num_series(get_col_flex(df_tfin_raw, ["QTY TF"], ["QTY TF"], 6))

                df_tfin_clean = pd.DataFrame({"NO_TF": ti_no, "SKU_KEY": ti_sku, "BIN": ti_bin, "QTY": ti_qty})
                df_tfin_clean = df_tfin_clean[(df_tfin_clean["SKU_KEY"] != "") & (df_tfin_clean["QTY"] > 0)]

            df_mut_clean = pd.DataFrame(columns=["SKU_KEY", "BIN", "CATATAN", "QTY"])
            if df_mut_raw is not None and not df_mut_raw.empty and not discrepancies.empty:
                m_sku = get_col_flex(df_mut_raw, ["SKU"], ["SKU", "BARCODE"], 3).apply(norm_sku_key)
                m_qty = to_num_series(get_col_flex(df_mut_raw, ["QTY MTS"], ["QTY MTS", "QTY"], 7))
                m_bin = get_col_flex(df_mut_raw, ["BIN TUJUAN"], ["BIN TUJUAN"], 9).apply(clean_bin_val)
                m_cat = get_col_flex(df_mut_raw, ["CATATAN", "NOTE"], ["CATATAN", "NOTE"], 10).fillna("").astype(str).str.strip()
                df_mut_clean = pd.DataFrame({"SKU_KEY": m_sku, "BIN": m_bin, "CATATAN": m_cat, "QTY": m_qty})
                df_mut_clean = df_mut_clean[(df_mut_clean["SKU_KEY"] != "") & (df_mut_clean["QTY"] > 0)]

            df_track_clean = pd.DataFrame(columns=["INVOICE", "SKU_KEY", "BIN", "STATUS", "QTY"])
            if df_track_raw is not None and not df_track_raw.empty and not discrepancies.empty:
                tr_sku = get_col_flex(df_track_raw, ["SKU"], ["SKU", "BARCODE"], 2).apply(norm_sku_key)
                tr_inv = get_col_flex(df_track_raw, ["INVOICE"], ["INVOICE"], 4).fillna("-").astype(str).str.strip()
                tr_qty = to_num_series(get_col_flex(df_track_raw, ["QTY"], ["QTY"], 6))
                tr_bin = get_col_flex(df_track_raw, ["LOKASI", "BIN"], ["LOKASI", "BIN"], 7).apply(clean_bin_val)
                tr_stat = get_col_flex(df_track_raw, ["STATUS"], ["STATUS"], 8).fillna("").astype(str).str.strip().str.upper()

                mask_st = tr_stat.isin(["DONE", "DONE ONLINE"]) | tr_stat.str.contains("WAITING", na=False)
                df_track_clean = pd.DataFrame({
                    "INVOICE": tr_inv, "SKU_KEY": tr_sku, "BIN": tr_bin, "STATUS": tr_stat, "QTY": tr_qty
                })
                df_track_clean = df_track_clean[mask_st & (df_track_clean["SKU_KEY"] != "") & (df_track_clean["QTY"] > 0)]

            df_tfout_clean = pd.DataFrame(columns=["NO_TF", "SKU_KEY", "BIN", "QTY"])
            if df_tfout_raw is not None and not df_tfout_raw.empty and not discrepancies.empty:
                to_no = get_col_flex(df_tfout_raw, ["NO TF"], ["NO TF"], 0).fillna("-").astype(str).str.strip()
                to_sku = get_col_flex(df_tfout_raw, ["SKU"], ["SKU", "BARCODE"], 3).apply(norm_sku_key)
                to_bin = get_col_flex(df_tfout_raw, ["BIN"], ["BIN"], 5).apply(clean_bin_val)
                to_qty = to_num_series(get_col_flex(df_tfout_raw, ["QTY TF"], ["QTY TF"], 6))
                df_tfout_clean = pd.DataFrame({"NO_TF": to_no, "SKU_KEY": to_sku, "BIN": to_bin, "QTY": to_qty})
                df_tfout_clean = df_tfout_clean[(df_tfout_clean["SKU_KEY"] != "") & (df_tfout_clean["QTY"] > 0)]

            df_adj_plus = pd.DataFrame(columns=["NO_ADJ", "SKU_KEY", "BIN", "QTY"])
            df_adj_minus = pd.DataFrame(columns=["NO_ADJ", "SKU_KEY", "BIN", "QTY"])
            if df_adj_raw is not None and not df_adj_raw.empty and not discrepancies.empty:
                a_no = get_col_flex(df_adj_raw, ["NO ADJ"], ["NO ADJ"], 0).fillna("-").astype(str).str.strip()
                a_bin = get_col_flex(df_adj_raw, ["BIN"], ["BIN"], 2).apply(clean_bin_val)
                a_sku = get_col_flex(df_adj_raw, ["SKU"], ["SKU", "BARCODE"], 4).apply(norm_sku_key)
                a_sys = to_num_series(get_col_flex(df_adj_raw, ["QTY SYS", "QTY SYSTEM"], ["QTY SYS"], 11))
                a_so = to_num_series(get_col_flex(df_adj_raw, ["QTY SO"], ["QTY SO"], 12))
                a_diff = a_so - a_sys

                df_adj_all = pd.DataFrame({"NO_ADJ": a_no, "SKU_KEY": a_sku, "BIN": a_bin, "DIFF": a_diff})
                df_adj_all = df_adj_all[(df_adj_all["SKU_KEY"] != "") & (df_adj_all["DIFF"] != 0)]
                if not df_adj_all.empty:
                    df_adj_plus = df_adj_all[df_adj_all["DIFF"] > 0].copy()
                    df_adj_plus["QTY"] = df_adj_plus["DIFF"]

                    df_adj_minus = df_adj_all[df_adj_all["DIFF"] < 0].copy()
                    df_adj_minus["QTY"] = df_adj_minus["DIFF"].abs()

            # --- Eksekusi Route Pengecekan per SKU Selisih ---
            status_list, doc_reference_list, track_bin_list, total_found_qty_list = [], [], [], []

            for _, row in discrepancies.iterrows():
                target_sku = row["SKU_KEY"]
                actual_diff = float(row["DIFF"])
                needed_qty = abs(actual_diff)
                docs_found, bins_found, accumulated_qty = [], [], 0.0

                if actual_diff > 0:
                    if not df_po_clean.empty:
                        m_po = df_po_clean[df_po_clean["SKU_KEY"] == target_sku]
                        if not m_po.empty:
                            docs_found.append(f"PO:{'/'.join(map(str, m_po['NO_PO'].unique()))}")
                            accumulated_qty += float(m_po["QTY"].sum())

                    if not df_tfin_clean.empty:
                        m_ti = df_tfin_clean[df_tfin_clean["SKU_KEY"] == target_sku]
                        if not m_ti.empty:
                            docs_found.append(f"TF_IN:{'/'.join(map(str, m_ti['NO_TF'].unique()))}")
                            ti_bins = [b for b in m_ti["BIN"].unique() if b]
                            if ti_bins:
                                bins_found.append("/".join(ti_bins))
                            accumulated_qty += float(m_ti["QTY"].sum())

                    if not df_mut_clean.empty:
                        m_mut = df_mut_clean[df_mut_clean["SKU_KEY"] == target_sku]
                        if not m_mut.empty:
                            cats = [c for c in m_mut["CATATAN"].unique() if c]
                            docs_found.append(f"MUTASI:{'/'.join(cats)}" if cats else "MUTASI:Found")
                            mut_bins = [b for b in m_mut["BIN"].unique() if b]
                            if mut_bins:
                                bins_found.append("/".join(mut_bins))
                            accumulated_qty += float(m_mut["QTY"].sum())

                    used_adj_only = False
                    if accumulated_qty < needed_qty and not df_adj_plus.empty:
                        m_ap = df_adj_plus[df_adj_plus["SKU_KEY"] == target_sku]
                        if not m_ap.empty:
                            used_adj_only = (accumulated_qty == 0)
                            docs_found.append(f"ADJ+:{'/'.join(map(str, m_ap['NO_ADJ'].unique()))}")
                            ap_bins = [b for b in m_ap["BIN"].unique() if b]
                            if ap_bins:
                                bins_found.append("/".join(ap_bins))
                            accumulated_qty += float(m_ap["QTY"].sum())

                    # Untuk Penambahan Stock (+):
                    if accumulated_qty == 0:
                        final_status = "PENAMBAHAN STOCK (NO HISTORY)"
                    elif accumulated_qty >= needed_qty:
                        final_status = "DONE MASUK (ADJ +)" if used_adj_only else "DONE MASUK"
                    else:
                        final_status = "MASUK QTY MISSMATCH"
                else:
                    if not df_track_clean.empty:
                        m_tr = df_track_clean[df_track_clean["SKU_KEY"] == target_sku]
                        if not m_tr.empty:
                            inv_labels = []
                            for inv_v, st_v in zip(m_tr["INVOICE"], m_tr["STATUS"]):
                                if inv_v and inv_v not in ("-", "NAN", "NONE"):
                                    inv_labels.append(str(inv_v))
                                else:
                                    inv_labels.append(str(st_v))
                            uniq_inv = list(dict.fromkeys(inv_labels))
                            docs_found.append(f"TRACK:{'/'.join(uniq_inv)}")
                            tr_bins = [b for b in m_tr["BIN"].unique() if b]
                            if tr_bins:
                                bins_found.append("/".join(tr_bins))
                            accumulated_qty += float(m_tr["QTY"].sum())

                    if not df_tfout_clean.empty:
                        m_to = df_tfout_clean[df_tfout_clean["SKU_KEY"] == target_sku]
                        if not m_to.empty:
                            docs_found.append(f"TF_OUT:{'/'.join(map(str, m_to['NO_TF'].unique()))}")
                            to_bins = [b for b in m_to["BIN"].unique() if b]
                            bins_found.append("/".join(to_bins) if to_bins else "TF_OUT")
                            accumulated_qty += float(m_to["QTY"].sum())

                    used_adj_only = False
                    if accumulated_qty < needed_qty and not df_adj_minus.empty:
                        m_am = df_adj_minus[df_adj_minus["SKU_KEY"] == target_sku]
                        if not m_am.empty:
                            used_adj_only = (accumulated_qty == 0)
                            docs_found.append(f"ADJ-:{'/'.join(map(str, m_am['NO_ADJ'].unique()))}")
                            am_bins = [b for b in m_am["BIN"].unique() if b]
                            if am_bins:
                                bins_found.append("/".join(am_bins))
                            accumulated_qty += float(m_am["QTY"].sum())

                    # Untuk Pengurangan Stock (-):
                    if accumulated_qty == 0:
                        final_status = "PENGURANGAN STOCK (NO HISTORY)"
                    elif accumulated_qty >= needed_qty:
                        final_status = "DONE KELUAR (ADJ -)" if used_adj_only else "DONE TERJUAL"
                    else:
                        final_status = "KELUAR QTY MISSMATCH"

                status_list.append(final_status)
                doc_reference_list.append(", ".join(docs_found) if docs_found else "-")
                track_bin_list.append(", ".join(list(dict.fromkeys(bins_found))) if bins_found else "-")
                total_found_qty_list.append(accumulated_qty)

            discrepancies["TRACK_INVOICE"] = doc_reference_list
            discrepancies["TRACK_BIN"] = track_bin_list
            discrepancies["TRACK_QTY"] = total_found_qty_list
            discrepancies["STATUS_CHECK"] = status_list

            match_statuses = ["DONE MASUK", "DONE MASUK (ADJ +)", "DONE TERJUAL", "DONE KELUAR (ADJ -)"]
            unmatch_statuses = ["MASUK QTY MISSMATCH", "KELUAR QTY MISSMATCH"]
            no_hist_statuses = ["PENAMBAHAN STOCK (NO HISTORY)", "PENGURANGAN STOCK (NO HISTORY)"]

            self.cs_total_checked.set(len(comparison))
            self.cs_total_diff.set(len(discrepancies))
            if not discrepancies.empty:
                self.cs_match_count.set(len(discrepancies[discrepancies["STATUS_CHECK"].isin(match_statuses)]))
                self.cs_unmatch_count.set(len(discrepancies[discrepancies["STATUS_CHECK"].isin(unmatch_statuses)]))
                self.cs_no_sales_count.set(len(discrepancies[discrepancies["STATUS_CHECK"].isin(no_hist_statuses)]))
            else:
                self.cs_match_count.set(0)
                self.cs_unmatch_count.set(0)
                self.cs_no_sales_count.set(0)

            def format_smart_num(val, show_plus=False):
                try:
                    if pd.isna(val) or val is None or val == "":
                        return ""
                    f_val = float(val)
                    if f_val.is_integer():
                        i_val = int(f_val)
                        return f"{i_val:+d}" if (show_plus and i_val != 0) else str(i_val)
                    return f"{f_val:+g}" if (show_plus and f_val != 0) else f"{f_val:g}"
                except (ValueError, TypeError):
                    return str(val)

            raw_all_df = comparison[["SKU", "ITEM_NAME", "QTY_Before", "QTY_After", "DIFF"]].rename(
                columns={"QTY_Before": "QTY_BEFORE (06.00)", "QTY_After": "QTY_AFTER (23.00)"}
            ).copy()

            raw_diff_df = discrepancies[[
                "SKU", "ITEM_NAME", "QTY_Before", "QTY_After", "DIFF",
                "TRACK_INVOICE", "TRACK_BIN", "TRACK_QTY", "STATUS_CHECK"
            ]].rename(
                columns={"QTY_Before": "QTY_BEFORE (06.00)", "QTY_After": "QTY_AFTER (23.00)"}
            ).copy()

            display_df = raw_diff_df.copy()
            for col in ["QTY_BEFORE (06.00)", "QTY_AFTER (23.00)", "TRACK_QTY"]:
                if col in display_df.columns:
                    display_df[col] = display_df[col].apply(lambda x: format_smart_num(x, False))
            if "DIFF" in display_df.columns:
                display_df["DIFF"] = display_df["DIFF"].apply(lambda x: format_smart_num(x, True))

            # --- Filter Khusus Tab 2: Hanya Item Benar-Benar Selisih (Perlu Cari Manual) ---
            if not raw_diff_df.empty:
                raw_manual_df = raw_diff_df[~raw_diff_df["STATUS_CHECK"].isin(match_statuses)].copy()
            else:
                raw_manual_df = pd.DataFrame(columns=raw_diff_df.columns)

            if not raw_manual_df.empty:
                d_num = pd.to_numeric(raw_manual_df["DIFF"], errors="coerce").fillna(0)
                t_num = pd.to_numeric(raw_manual_df["TRACK_QTY"], errors="coerce").fillna(0)
                gap_ser = np.where(d_num > 0, d_num - t_num, d_num + t_num)
                raw_manual_df.insert(
                    raw_manual_df.columns.get_loc("TRACK_QTY") + 1,
                    "SISA_BELUM_MATCH",
                    gap_ser
                )
            else:
                raw_manual_df = pd.DataFrame(columns=[
                    "SKU", "ITEM_NAME", "QTY_BEFORE (06.00)", "QTY_AFTER (23.00)", "DIFF",
                    "TRACK_INVOICE", "TRACK_BIN", "TRACK_QTY", "SISA_BELUM_MATCH", "STATUS_CHECK"
                ])

            disp_manual_df = raw_manual_df.copy()
            for col in ["QTY_BEFORE (06.00)", "QTY_AFTER (23.00)", "TRACK_QTY"]:
                if col in disp_manual_df.columns:
                    disp_manual_df[col] = disp_manual_df[col].apply(lambda x: format_smart_num(x, False))
            for col in ["DIFF", "SISA_BELUM_MATCH"]:
                if col in disp_manual_df.columns:
                    disp_manual_df[col] = disp_manual_df[col].apply(lambda x: format_smart_num(x, True))

            self._raw_df_cs_all = raw_all_df
            self._raw_df_cs_diff = raw_diff_df
            self._raw_df_cs_manual = raw_manual_df

            self.df_cs_headers.set(display_df.columns.tolist())
            self.df_cs_rows.set(display_df.fillna("").astype(str).values.tolist() if not display_df.empty else [])

            self.df_cs_manual_headers.set(disp_manual_df.columns.tolist())
            self.df_cs_manual_rows.set(disp_manual_df.fillna("").astype(str).values.tolist() if not disp_manual_df.empty else [])

            now_wib_str = datetime.now(WIB).strftime("%d-%m-%Y %H:%M:%S WIB")
            self.cs_last_sync_time.set(now_wib_str)
            self.cs_sync_info_text.set(
                f"Cabang: {branch} | Tanggal: {t_date} | BEFORE(06.00): {cnt_before:,} rows | AFTER(23.00): {cnt_after:,} rows | "
                f"TRACKING: {cnt_track:,} | PO: {cnt_po:,} | TF_IN: {cnt_tfin:,} | TF_OUT: {cnt_tfout:,} | MUTASI: {cnt_mut:,} | ADJ: {cnt_adj:,}"
            )
            self.compare_sys_processed.set(True)
            return True, f"Compare System {branch} ({t_date}) Selesai! Ditemukan {len(discrepancies):,} SKU selisih."
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Terjadi Kesalahan Compare System: {e}"
            
    # --- LIST BIN CYCLE COUNT ---
    def process_cycle_count_file(self, file_bytes: bytes, file_name: str):
        try:
            df_raw = pd.read_excel(io.BytesIO(file_bytes), engine="openpyxl") if file_name.endswith(('.xlsx', '.xls')) else pd.read_csv(io.BytesIO(file_bytes))
            if df_raw.shape[1] < 10:
                return False, "⚠️ File kurang dari 10 kolom! Pastikan format file sesuai (Kolom B, C, G, J)."

            df_scan = df_raw.copy()
            col_bin = df_raw.columns[1]
            col_sku = df_raw.columns[2]
            col_item = df_raw.columns[4]
            col_variant = df_raw.columns[5]
            col_sub = df_raw.columns[6]
            col_harga = df_raw.columns[7]
            col_qty = df_raw.columns[9]

            brand_col = [col for col in df_raw.columns if 'BRAND' in str(col).upper()]
            col_brand = brand_col[0] if brand_col else "BRAND"
            if not brand_col:
                df_scan["BRAND"] = "UNKNOWN"

            df_scan[col_bin] = df_scan[col_bin].astype(str).str.strip()
            df_scan[col_sku] = df_scan[col_sku].astype(str).str.strip()
            df_scan[col_item] = df_scan[col_item].astype(str).str.strip().str.upper()
            df_scan[col_variant] = df_scan[col_variant].astype(str).str.strip().str.upper()
            df_scan[col_sub] = df_scan[col_sub].astype(str).str.strip().str.upper()
            df_scan[col_brand] = df_scan[col_brand].astype(str).str.strip().str.upper()
            df_scan[col_qty] = pd.to_numeric(df_scan[col_qty], errors='coerce').fillna(0).astype(int)
            df_scan["HARGA_NUMERIC"] = pd.to_numeric(df_scan[col_harga], errors='coerce').fillna(0)

            # Tiering Harga
            kondisi = [
                (df_scan["HARGA_NUMERIC"] >= 1000000),
                (df_scan["HARGA_NUMERIC"] >= 700000) & (df_scan["HARGA_NUMERIC"] < 1000000),
                (df_scan["HARGA_NUMERIC"] >= 400000) & (df_scan["HARGA_NUMERIC"] < 700000),
                (df_scan["HARGA_NUMERIC"] >= 100000) & (df_scan["HARGA_NUMERIC"] < 400000),
                (df_scan["HARGA_NUMERIC"] >= 0) & (df_scan["HARGA_NUMERIC"] < 100000)
            ]
            pilihan_tier = [
                "LUXURY TIER (>= 1 JUTA)",
                "TOP TIER (700 RIBU - < 1 JUTA)",
                "MID TIER (400 RIBU - < 700 RIBU)",
                "ENTRY TIER (100 RIBU - < 400 RIBU)",
                "MASS MARKET TIER (0 - < 100 RIBU)"
            ]
            df_scan["TIER_HARGA"] = np.select(kondisi, pilihan_tier, default="Tidak Terdefinisi")

            # Filter Block Bin
            kata_kunci_block = "DEFECT|REJECT|KARANTINA|STAG|INB|OUT|PUTAWAY"
            df_scan = df_scan[~df_scan[col_bin].str.contains(kata_kunci_block, case=False, na=False)]

            # Simpan Opsi Filter
            list_sub = sorted([str(x).strip().upper() for x in df_scan[col_sub].unique() if pd.notna(x) and str(x).strip() != '' and str(x).upper() != 'NAN'])
            list_brand = sorted([str(x).strip().upper() for x in df_scan[col_brand].unique() if pd.notna(x) and str(x).strip() != '' and str(x).upper() != 'NAN'])
            tier_unik = df_scan["TIER_HARGA"].unique()
            list_tier = [t for t in pilihan_tier if t in tier_unik]

            self.cc_list_sub.set(list_sub)
            self.cc_list_brand.set(list_brand)
            self.cc_list_tier.set(list_tier)

            self._cc_col_mapping = {
                "bin": col_bin, "sku": col_sku, "qty": col_qty,
                "sub": col_sub, "brand": col_brand, "cols_asli": list(df_raw.columns)
            }
            self._raw_df_cc_base = df_scan
            self.apply_cc_filters([], [], [])
            self.cc_processed.set(True)
            return True, "Data Cycle Count Berhasil Diproses!"
        except Exception as e:
            return False, f"Terjadi kesalahan saat memproses data: {e}"

    def apply_cc_filters(self, selected_sub, selected_brand, selected_tier):
        if self._raw_df_cc_base.empty:
            return
        df = self._raw_df_cc_base.copy()
        cols = self._cc_col_mapping

        if selected_sub and len(selected_sub) > 0:
            df = df[df[cols["sub"]].isin(selected_sub)]
        if selected_brand and len(selected_brand) > 0:
            df = df[df[cols["brand"]].isin(selected_brand)]
        if selected_tier and len(selected_tier) > 0:
            df = df[df["TIER_HARGA"].isin(selected_tier)]

        total_bin = df[cols["bin"]].nunique() if not df.empty else 0
        unique_sku = df[cols["sku"]].nunique() if not df.empty else 0
        total_qty = int(df[cols["qty"]].sum()) if not df.empty else 0

        self.cc_total_bin.set(total_bin)
        self.cc_total_sku.set(unique_sku)
        self.cc_total_qty.set(total_qty)

        cols_asli = [c for c in cols["cols_asli"] if c in df.columns]
        display_df = df[cols_asli].copy()

        self._raw_df_cc_filtered = display_df
        self.df_cc_headers.set(display_df.columns.tolist() if not display_df.empty else [])
        self.df_cc_rows.set(display_df.fillna("").astype(str).values.tolist() if not display_df.empty else [])

        cols_asli = [c for c in cols["cols_asli"] if c in df.columns]
        display_df = df[cols_asli].copy()
        if "REAL DITEMUKAN" not in [str(c).strip().upper() for c in display_df.columns]:
            display_df["REAL DITEMUKAN"] = ""

    
    # ==========================================================================
    # UNIFIED PUTAWAY & PICKING AUDIT (AUTO GSHEET + UPLOAD DATA STOCK MANUAL)
    # ==========================================================================
    def _get_ppa_workbook_xlsx(self, force_refresh: bool = True):
        sheet_id = self.ppa_spreadsheet_id
        xlsx_bytes = None
        if (not force_refresh) and self._ppa_gsheet_xlsx_bytes and (time.time() - self._ppa_gsheet_last_fetch < 300):
            xlsx_bytes = self._ppa_gsheet_xlsx_bytes
        else:
            try:
                xlsx_bytes = self._download_gsheet_xlsx(sheet_id)
                if xlsx_bytes:
                    self._ppa_gsheet_xlsx_bytes = xlsx_bytes
                    self._ppa_gsheet_last_fetch = time.time()
            except Exception as e_dl:
                print("PPA XLSX GSheet download error:", e_dl)
                xlsx_bytes = None

        if not xlsx_bytes:
            return None
        return pd.ExcelFile(io.BytesIO(xlsx_bytes), engine="openpyxl")

    async def process_ppa_audit_from_gsheet_async(self, f_stock, branch_filter: str = None, force_refresh: bool = True):
        try:
            import re
            import sys

            if not f_stock:
                return False, "Upload File Data Stock terlebih dahulu!"

            is_browser = (sys.platform == "emscripten")
            br_sel = str(branch_filter or self.ppa_selected_branch() or "JEZ SURABAYA").strip().upper()
            self.ppa_selected_branch.set(br_sel)

            if br_sel == "SEMUA":
                target_branches = ["JEZ SURABAYA", "ONLINE HUB SURABAYA"]
            elif br_sel == "ONLINE HUB SURABAYA":
                target_branches = ["ONLINE HUB SURABAYA"]
            else:
                target_branches = ["JEZ SURABAYA"]

            gid_map = {}
            xl = None
            err_log = ""

            if is_browser:
                df_log, err_log = await self._fetch_cs_tab_browser(self.ppa_spreadsheet_id, "SNAPSHOT_LOG", is_log_tab=True)
            else:
                gid_map = self._fetch_cs_gid_map_sync(self.ppa_spreadsheet_id)
                if not gid_map:
                    xl = self._get_ppa_workbook_xlsx(force_refresh=force_refresh)
                df_log = self._read_cs_tab_sync(self.ppa_spreadsheet_id, "SNAPSHOT_LOG", gid_map, xl, is_log_tab=True)

            if df_log is None or df_log.empty:
                detail = f" Detail: {err_log}" if err_log else ""
                return False, (
                    f"Gagal membaca tab 'SNAPSHOT_LOG' dari Google Spreadsheet ({self.ppa_spreadsheet_id})! "
                    f"Pastikan akses Share Spreadsheet 'Anyone with the link (Viewer)' aktif.{detail}"
                )

            df_log = df_log.copy()
            df_log.columns = [str(c).strip().lower() for c in df_log.columns]

            def norm_ymd(v):
                s = str(v or "").strip()
                if not s:
                    return ""
                m = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
                if m:
                    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
                dt_v = pd.to_datetime(s, dayfirst=True, errors="coerce")
                return dt_v.strftime("%Y-%m-%d") if pd.notna(dt_v) else ""

            df_log["_branch_up"] = df_log["branch"].fillna("").astype(str).str.strip().str.upper() if "branch" in df_log.columns else ""
            df_log["_phase_up"] = df_log["phase"].fillna("").astype(str).str.strip().str.upper() if "phase" in df_log.columns else ""
            df_log["_date_ymd"] = df_log["snapshot_date"].apply(norm_ymd) if "snapshot_date" in df_log.columns else ""
            df_log["_upd_str"] = df_log["updated_at"].fillna("").astype(str).str.strip() if "updated_at" in df_log.columns else ""

            BRANCH_TITLE_MAP = {
                "JEZ SURABAYA": "Surabaya",
                "ONLINE HUB SURABAYA": "Online Hub Surabaya",
            }
            PHASE_LABEL_MAP = {
                "TRACKING": "TRACKING",
                "TF_OUT": "TF OUT",
                "MUTASI": "MUTASI",
            }

            today_dmy = datetime.now(WIB).strftime("%d-%m-%Y")

            async def fetch_branch_phase(br_name: str, phase_code: str):
                sub = df_log[(df_log["_branch_up"] == br_name) & (df_log["_phase_up"] == phase_code)].copy()
                snap_dt_used = ""
                sh_name = ""

                if not sub.empty:
                    sub = sub.sort_values(by=["_date_ymd", "_upd_str"], ascending=[False, False])
                    row_l = sub.iloc[0]
                    sh_name = str(row_l.get("sheet_name", "")).strip()
                    snap_dt_used = str(row_l.get("_date_ymd", "")).strip()
                    tot_rows = safe_int(row_l.get("total_rows", -1), -1)
                    if tot_rows == 0:
                        return pd.DataFrame(), sh_name, snap_dt_used, 0
                else:
                    br_title = BRANCH_TITLE_MAP.get(br_name, br_name.title())
                    ph_lbl = PHASE_LABEL_MAP.get(phase_code, phase_code)
                    sh_name = f"{today_dmy} {br_title} {ph_lbl} 23.00"

                if is_browser:
                    df_p, _ = await self._fetch_cs_tab_browser(self.ppa_spreadsheet_id, sh_name, is_log_tab=False)
                else:
                    df_p = self._read_cs_tab_sync(self.ppa_spreadsheet_id, sh_name, gid_map, xl, is_log_tab=False)

                if df_p is None:
                    df_p = pd.DataFrame()
                return df_p, sh_name, snap_dt_used, len(df_p)

            sales_parts, mut_parts = [], []
            dates_found = set()
            cnt_trk, cnt_mut = 0, 0

            for br in target_branches:
                df_t, _, d_t, n_t = await fetch_branch_phase(br, "TRACKING")
                if not df_t.empty:
                    sales_parts.append(df_t)
                    cnt_trk += n_t
                if d_t:
                    dates_found.add(d_t)

                # TF_OUT (RTO Out) dikecualikan untuk Toko by SKU, Non-Toko by BIN, dan Non-Toko by SKU
                df_m, _, d_m, n_m = await fetch_branch_phase(br, "MUTASI")
                if not df_m.empty:
                    mut_parts.append(df_m)
                    cnt_mut += n_m
                if d_m:
                    dates_found.add(d_m)

            df_sales_all = pd.concat(sales_parts, ignore_index=True) if sales_parts else pd.DataFrame()
            df_rto_all = pd.DataFrame()
            df_mut_all = pd.concat(mut_parts, ignore_index=True) if mut_parts else pd.DataFrame()

            if df_sales_all.empty and df_mut_all.empty:
                return False, (
                    f"Data Tracking dan Mutasi di Google Spreadsheet untuk {br_sel} masih kosong (0 baris). "
                    "Pastikan skrip scraper sudah dijalankan terlebih dahulu."
                )

            date_label = ", ".join(sorted(dates_found)) if dates_found else "-"
            now_wib_str = datetime.now(WIB).strftime("%d-%m-%Y %H:%M:%S WIB")
            self.ppa_last_sync_time.set(now_wib_str)
            self.ppa_gsheet_status_text.set(
                f"Sumber Spreadsheet ({br_sel} | Tgl: {date_label}) • "
                f"TRACKING: {cnt_trk:,} rows | MUTASI: {cnt_mut:,} rows (RTO Out / TF Out dikecualikan)"
            )

            return self._run_ppa_from_dataframes(df_sales_all, df_rto_all, df_mut_all, f_stock)
            
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Gagal menarik data Spreadsheet Audit: {e}"

    def process_ppa_audit(self, f_sales, f_rto, f_mutasi, f_stock=None):
        df_s = load_data_from_info(f_sales) if f_sales else pd.DataFrame()
        df_r = load_data_from_info(f_rto) if f_rto else pd.DataFrame()
        df_m = load_data_from_info(f_mutasi) if f_mutasi else pd.DataFrame()
        return self._run_ppa_from_dataframes(df_s, df_r, df_m, f_stock)

    def _run_ppa_from_dataframes(self, df_s: pd.DataFrame, df_r: pd.DataFrame, df_m: pd.DataFrame, f_stock=None):
        try:
            import re

            has_s = df_s is not None and not df_s.empty
            has_r = df_r is not None and not df_r.empty
            has_m = df_m is not None and not df_m.empty

            if not has_s and not has_r and not has_m:
                return False, "Tidak ada data transaksi dari Tracking, TF Out, maupun Mutasi!"

            def clean_sku_val(val) -> str:
                if pd.isna(val) or val is None:
                    return ""
                s = str(val).strip().upper()
                if s.endswith(".0") and s[:-2].replace(".", "", 1).isdigit():
                    s = s[:-2]
                return "" if s in ("NAN", "NONE", "") else s

            def norm_sku_key(val) -> str:
                s = clean_sku_val(val)
                if not s:
                    return ""
                if s.isdigit():
                    s_lstrip = s.lstrip("0")
                    return s_lstrip if s_lstrip else "0"
                return s

            def clean_bin_val(val) -> str:
                if pd.isna(val) or val is None:
                    return ""
                s = str(val).replace("[", "").replace("]", "").strip().upper()
                return "" if s in ("NAN", "NONE", "") else s

            def combine_item_parts(*parts) -> str:
                cleaned = []
                for p in parts:
                    if pd.isna(p) or p is None:
                        continue
                    s = str(p).strip()
                    if s.endswith(".0") and s[:-2].replace(".", "", 1).isdigit():
                        s = s[:-2]
                    if s == "" or s.upper() in ("NAN", "NONE", "-"):
                        continue
                    cleaned.append(s)
                return " - ".join(cleaned) if cleaned else "-"

            def get_col_flex(df_in: pd.DataFrame, exact_names: list, default_idx: int):
                col_map = {str(c).strip().upper(): c for c in df_in.columns}
                for nm in exact_names:
                    if nm.upper() in col_map:
                        return df_in[col_map[nm.upper()]]
                if df_in.shape[1] > default_idx:
                    return df_in.iloc[:, default_idx]
                return pd.Series("", index=df_in.index)

            def parse_dt_smart(val):
                s = str(val or "").strip()
                if not s or s.upper() in ("NAN", "NONE", "-", "NAT"):
                    return pd.NaT
                if re.match(r"^\d{4}[-/]", s):
                    return pd.to_datetime(s, errors="coerce")
                dt = pd.to_datetime(s, dayfirst=True, errors="coerce")
                return dt if pd.notna(dt) else pd.to_datetime(s, errors="coerce")

            brand_map = {}
            sub_map = {}
            item_name_map = {}
            preferred_sku_map = {}
            soh_exact_map = {}
            soh_norm_map = {}

            def register_meta(sku_raw: str, brand_v: str = "", sub_v: str = "", item_v: str = ""):
                s_c = clean_sku_val(sku_raw)
                s_n = norm_sku_key(s_c)
                if not s_n:
                    return
                prev_s = preferred_sku_map.get(s_n)
                if prev_s is None or len(s_c) > len(prev_s):
                    preferred_sku_map[s_n] = s_c
                b_up = str(brand_v or "").strip().upper()
                if b_up and b_up not in ("-", "NAN", "NONE", "UNKNOWN") and s_n not in brand_map:
                    brand_map[s_n] = b_up
                sb_up = str(sub_v or "").strip().upper()
                if sb_up and sb_up not in ("-", "NAN", "NONE", "UNKNOWN") and s_n not in sub_map:
                    sub_map[s_n] = sb_up
                nm_c = str(item_v or "").strip()
                if nm_c and nm_c not in ("-", "NAN", "NONE") and s_n not in item_name_map:
                    item_name_map[s_n] = nm_c

            # 1. DATA STOCK MANUAL (Brand Col D, Item Name Col E-F, Sub Category Col G / index 6, Current Qty Col J)
            if f_stock:
                df_stk = load_data_from_info(f_stock)
                if df_stk.empty:
                    return False, "File Data Stock yang diupload kosong!"
                if df_stk.shape[1] < 10:
                    return False, f"File Data Stock kurang dari 10 kolom (terdeteksi {df_stk.shape[1]} kolom)!"

                b_ser = get_col_flex(df_stk, ["BIN", "BIN_CODE", "LOKASI"], 1).apply(clean_bin_val)
                s_ser = get_col_flex(df_stk, ["SKU", "BARCODE", "PS_BARCODE"], 2).apply(clean_sku_val)
                br_ser = get_col_flex(df_stk, ["BRAND", "MERK"], 3).fillna("").astype(str).str.strip().str.upper()
                nm_ser = get_col_flex(df_stk, ["ITEM NAME", "ARTIKEL", "DESCRIPTION"], 4).fillna("").astype(str).str.strip()
                vr_ser = get_col_flex(df_stk, ["VARIANT", "SIZE"], 5).fillna("").astype(str).str.strip()
                sb_ser = get_col_flex(df_stk, ["SUB KATEGORI", "SUB_KATEGORI", "SUB CATEGORY"], 6).fillna("").astype(str).str.strip().str.upper()
                q_raw = get_col_flex(df_stk, ["QTY SYSTEM", "QTY_SYSTEM", "QTY SYS", "SOH", "STOK"], 9)
                q_ser = pd.to_numeric(q_raw.fillna("0").astype(str).str.replace(",", "", regex=False), errors="coerce").fillna(0).astype(int)

                for b_v, s_v, br_v, nm_v, vr_v, sb_v, q_v in zip(b_ser, s_ser, br_ser, nm_ser, vr_ser, sb_ser, q_ser):
                    if not s_v:
                        continue
                    full_nm = combine_item_parts(nm_v, vr_v)
                    register_meta(s_v, br_v, sb_v, full_nm)
                    if b_v:
                        s_n = norm_sku_key(s_v)
                        soh_exact_map[(b_v, s_v)] = soh_exact_map.get((b_v, s_v), 0) + int(q_v)
                        soh_norm_map[(b_v, s_n)] = soh_norm_map.get((b_v, s_n), 0) + int(q_v)

            picking_records = []
            putaway_records = []

            # 2. STOCK TRACKING (KOLOM SAMA PERSIS COMPARE SYSTEM: NO, TANGGAL, SKU, ARTIKEL, INVOICE, CUST, QTY, LOKASI, STATUS, ASAL INSTOCK)
            if has_s:
                s_cols_up = [str(c).strip().upper() for c in df_s.columns]
                is_sheet_tracking = ("LOKASI" in s_cols_up and "INVOICE" in s_cols_up and df_s.shape[1] >= 9)

                if is_sheet_tracking:
                    s_sku = get_col_flex(df_s, ["SKU"], 2).apply(clean_sku_val)
                    s_item = get_col_flex(df_s, ["ARTIKEL", "ITEM NAME"], 3).fillna("-").astype(str).str.strip()
                    s_qty = pd.to_numeric(get_col_flex(df_s, ["QTY"], 6).fillna("0").astype(str).str.replace(",", "", regex=False), errors="coerce").fillna(0).astype(int)
                    s_bin = get_col_flex(df_s, ["LOKASI", "BIN"], 7).apply(clean_bin_val)
                    s_status = get_col_flex(df_s, ["STATUS"], 8).fillna("").astype(str).str.strip().str.upper()
                    s_asal = get_col_flex(df_s, ["ASAL INSTOCK"], 9).fillna("-").astype(str).str.strip().str.upper()
                else:
                    if df_s.shape[1] < 12:
                        return False, f"Format Stock Tracking tidak valid (terdeteksi {df_s.shape[1]} kolom)!"
                    s_sku = df_s.iloc[:, 1].apply(clean_sku_val)
                    s_item = pd.Series([combine_item_parts(d, e, f) for d, e, f in zip(df_s.iloc[:, 3], df_s.iloc[:, 4], df_s.iloc[:, 5])], index=df_s.index)
                    s_bin = df_s.iloc[:, 6].apply(clean_bin_val)
                    s_status = df_s.iloc[:, 9].fillna("").astype(str).str.strip().str.upper()
                    s_qty = pd.to_numeric(df_s.iloc[:, 11], errors="coerce").fillna(0).astype(int)
                    s_asal = pd.Series("INSTOCK ENTRY", index=df_s.index)

                for sku_v, art_v, bin_v, st_v, qty_v, asal_v in zip(s_sku, s_item, s_bin, s_status, s_qty, s_asal):
                    if not sku_v or sku_v == "SKU" or not bin_v or qty_v <= 0:
                        continue
                    if re.search(r"RTO[\s_\-]*OUT|RETUR[\s_\-]*OUT", st_v):
                        continue
                    register_meta(sku_v, "", "", art_v)
                    if "INSTOCK" in st_v or "IN STOCK" in st_v:
                        asal_lbl = asal_v if asal_v not in ("", "-", "NAN", "NONE") else "INSTOCK ENTRY"
                        if re.search(r"RTO[\s_\-]*OUT|RETUR[\s_\-]*OUT", asal_lbl):
                            continue
                        putaway_records.append({
                            "BIN": bin_v,
                            "SKU": sku_v,
                            "QTY": int(qty_v),
                            "BIN AWAL": asal_lbl,
                            "PREV_BIN": asal_lbl,
                            "SOURCE": "INSTOCK",
                            "TOTAL PERJALANAN": 1,
                            "ALUR MUTASI": f"INSTOCK ({asal_lbl} ➔ {bin_v})"
                        })
                    elif "DONE" in st_v or "SELESAI" in st_v:
                        picking_records.append({
                            "BIN": bin_v,
                            "SKU": sku_v,
                            "QTY": int(qty_v),
                            "SOURCE": "SALES (DONE)"
                        })

            # 3. TRANSFER STOCK / TF OUT (KOLOM SAMA PERSIS COMPARE SYSTEM: NO TF, STORE AWAL, STORE TUJUAN, SKU, ARTIKEL, BIN, QTY TF, QTY IN BIN, ASAL, TUJUAN, STATUS)
            if has_r:
                r_cols_up = [str(c).strip().upper() for c in df_r.columns]
                is_sheet_tf = ("NO TF" in r_cols_up and "QTY TF" in r_cols_up)

                if is_sheet_tf:
                    r_sku = get_col_flex(df_r, ["SKU"], 3).apply(clean_sku_val)
                    r_item = get_col_flex(df_r, ["ARTIKEL", "ITEM NAME"], 4).fillna("-").astype(str).str.strip()
                    r_bin = get_col_flex(df_r, ["BIN"], 5).apply(clean_bin_val)
                    r_qty = pd.to_numeric(get_col_flex(df_r, ["QTY TF", "QTY"], 6).fillna("0").astype(str).str.replace(",", "", regex=False), errors="coerce").fillna(0).astype(int)
                    r_stat = get_col_flex(df_r, ["STATUS"], 10).fillna("").astype(str).str.strip().str.upper()
                else:
                    if df_r.shape[1] < 9:
                        return False, f"Format TF Out / RTO tidak valid (terdeteksi {df_r.shape[1]} kolom)!"
                    r_sku = df_r.iloc[:, 3].apply(clean_sku_val)
                    r_item = pd.Series([combine_item_parts(e, f, g) for e, f, g in zip(df_r.iloc[:, 4], df_r.iloc[:, 5], df_r.iloc[:, 6])], index=df_r.index)
                    r_qty = pd.to_numeric(df_r.iloc[:, 7], errors="coerce").fillna(0).astype(int)
                    r_bin = df_r.iloc[:, 8].apply(clean_bin_val)
                    r_stat = pd.Series("", index=df_r.index)

                for sku_v, art_v, bin_v, qty_v, st_v in zip(r_sku, r_item, r_bin, r_qty, r_stat):
                    if not sku_v or sku_v == "SKU" or not bin_v or qty_v <= 0:
                        continue
                    if "CANCEL" in st_v or "BATAL" in st_v:
                        continue
                    register_meta(sku_v, "", "", art_v)
                    picking_records.append({
                        "BIN": bin_v,
                        "SKU": sku_v,
                        "QTY": int(qty_v),
                        "SOURCE": "TF OUT"
                    })

            # 4. MUTASI ALL
            if has_m:
                m_cols_up = [str(c).strip().upper() for c in df_m.columns]
                is_sheet_mut = ("BIN AWAL" in m_cols_up and "QTY MTS" in m_cols_up and "BIN TUJUAN" in m_cols_up)

                if is_sheet_mut:
                    m_item = get_col_flex(df_m, ["ARTIKEL"], 2).fillna("-").astype(str).str.strip()
                    m_sku = get_col_flex(df_m, ["SKU"], 3).apply(clean_sku_val)
                    m_bin_awal = get_col_flex(df_m, ["BIN AWAL"], 5).apply(clean_bin_val)
                    m_qty = pd.to_numeric(get_col_flex(df_m, ["QTY MTS", "QTY"], 7).fillna("0").astype(str).str.replace(",", "", regex=False), errors="coerce").fillna(0).astype(int)
                    m_bin_tujuan = get_col_flex(df_m, ["BIN TUJUAN"], 9).apply(clean_bin_val)
                    m_cat = get_col_flex(df_m, ["CATATAN", "NOTE"], 10).fillna("").astype(str).str.strip().str.upper()
                    m_waktu_raw = get_col_flex(df_m, ["TANGGAL", "WAKTU"], 11)
                    m_waktu = pd.Series([parse_dt_smart(v) for v in m_waktu_raw], index=df_m.index)
                else:
                    if df_m.shape[1] < 13:
                        return False, f"Format Mutasi tidak valid (terdeteksi {df_m.shape[1]} kolom)!"
                    m_waktu = pd.Series([parse_dt_smart(v) for v in df_m.iloc[:, 0]], index=df_m.index)
                    m_sku = df_m.iloc[:, 3].apply(clean_sku_val)
                    m_item = pd.Series([combine_item_parts(f, g, h) for f, g, h in zip(df_m.iloc[:, 5], df_m.iloc[:, 6], df_m.iloc[:, 7])], index=df_m.index)
                    m_bin_awal = df_m.iloc[:, 8].apply(clean_bin_val)
                    m_qty = pd.to_numeric(df_m.iloc[:, 10], errors="coerce").fillna(0).astype(int)
                    m_bin_tujuan = df_m.iloc[:, 12].apply(clean_bin_val)
                    m_cat = pd.Series("", index=df_m.index)

                df_mut = pd.DataFrame({
                    "WAKTU": m_waktu,
                    "SKU": m_sku,
                    "ITEM NAME": m_item,
                    "BIN AWAL": m_bin_awal,
                    "QTY": m_qty,
                    "BIN TUJUAN": m_bin_tujuan,
                    "CATATAN": m_cat
                })
                df_mut = df_mut[(df_mut["SKU"] != "") & (df_mut["SKU"] != "SKU") & (df_mut["BIN TUJUAN"] != "")].copy()
                df_mut["SKU_NORM"] = df_mut["SKU"].apply(norm_sku_key)

                for s_v, n_v in zip(df_mut["SKU"], df_mut["ITEM NAME"]):
                    register_meta(s_v, "", "", n_v)

                for sku_n, group in df_mut.groupby("SKU_NORM", sort=False):
                    group_sorted = group.sort_values(by="WAKTU", ascending=True, kind="mergesort")
                    active_chains = []
                    for _, row in group_sorted.iterrows():
                        b_awal = row["BIN AWAL"]
                        b_tuj = row["BIN TUJUAN"]
                        cat_v = str(row["CATATAN"] or "").strip().upper()
                        mv_qty = int(row["QTY"]) if int(row["QTY"]) > 0 else 1
                        matched = False
                        if b_awal:
                            for ch in active_chains:
                                if ch["current_bin"] == b_awal:
                                    if ch["qty"] <= mv_qty:
                                        ch["current_bin"] = b_tuj
                                        ch["history"].append(b_tuj)
                                        ch["qty"] = mv_qty
                                        ch["last_cat"] = cat_v
                                    else:
                                        ch["qty"] -= mv_qty
                                        active_chains.append({
                                            "sku": preferred_sku_map.get(sku_n, row["SKU"]),
                                            "current_bin": b_tuj,
                                            "history": ch["history"] + [b_tuj],
                                            "qty": mv_qty,
                                            "last_cat": cat_v
                                        })
                                    matched = True
                                    break
                        if not matched:
                            hist = [b_awal, b_tuj] if b_awal else [b_tuj]
                            active_chains.append({
                                "sku": preferred_sku_map.get(sku_n, row["SKU"]),
                                "current_bin": b_tuj,
                                "history": hist,
                                "qty": mv_qty,
                                "last_cat": cat_v
                            })
                    for ch in active_chains:
                        if re.search(r"RTO[\s_\-]*OUT|RETUR[\s_\-]*OUT", ch.get("last_cat", "")):
                            continue
                        hist = ch["history"]
                        prev_bin = hist[-2] if len(hist) >= 2 else ""
                        putaway_records.append({
                            "BIN": ch["current_bin"],
                            "SKU": ch["sku"],
                            "QTY": int(ch["qty"]),
                            "BIN AWAL": hist[0],
                            "PREV_BIN": prev_bin,
                            "SOURCE": "MUTASI",
                            "TOTAL PERJALANAN": max(1, len(hist) - 1),
                            "ALUR MUTASI": " ➔ ".join(hist)
                        })

            def lookup_soh(bin_val: str, sku_val: str) -> int:
                b_c = clean_bin_val(bin_val)
                s_c = clean_sku_val(sku_val)
                s_n = norm_sku_key(s_c)
                if (b_c, s_c) in soh_exact_map:
                    return int(soh_exact_map[(b_c, s_c)])
                return int(soh_norm_map.get((b_c, s_n), 0))

            toko_bin_regex = r"TOKO|GL1-A-RSN|GL1-B-RSN|GL1-C-RSN"
            shoes_sandals_regex = r"SHOES|SANDAL"

            # Susun DataFrame Picking & kecualikan BIN STAGING serta sumber TF OUT / RTO OUT
            df_pick = pd.DataFrame(picking_records) if picking_records else pd.DataFrame(columns=["BIN", "SKU", "QTY", "SOURCE"])
            if not df_pick.empty:
                mask_excl_pick = (
                    df_pick["BIN"].astype(str).str.contains(r"STAGG?ING", case=False, na=False, regex=True) |
                    df_pick["SOURCE"].astype(str).str.contains(r"TF[\s_\-]*OUT|RTO", case=False, na=False, regex=True)
                )
                df_pick = df_pick[~mask_excl_pick].copy()

            if not df_pick.empty:
                df_pick = df_pick.groupby(["BIN", "SKU", "SOURCE"], as_index=False)["QTY"].sum()
                df_pick["SKU_NORM"] = df_pick["SKU"].apply(norm_sku_key)
                df_pick["SKU"] = df_pick["SKU_NORM"].map(preferred_sku_map).fillna(df_pick["SKU"])
                df_pick["BRAND"] = df_pick["SKU_NORM"].map(brand_map).fillna("-")
                df_pick["SUB KATEGORI"] = df_pick["SKU_NORM"].map(sub_map).fillna("-")
                df_pick["ITEM NAME"] = df_pick["SKU_NORM"].map(item_name_map).fillna("-")
                df_pick["IS_TOKO"] = df_pick["BIN"].str.contains(toko_bin_regex, case=False, na=False, regex=True)
                df_pick["IS_SHOES_SANDALS"] = df_pick["SUB KATEGORI"].astype(str).str.contains(shoes_sandals_regex, case=False, na=False, regex=True)
                df_pick["CURRENT QTY"] = [
                    lookup_soh(b, s) if (is_tk or not is_ss) else 0
                    for b, s, is_tk, is_ss in zip(df_pick["BIN"], df_pick["SKU"], df_pick["IS_TOKO"], df_pick["IS_SHOES_SANDALS"])
                ]
                df_pick["PAIR_KEY"] = df_pick["BIN"] + "|" + df_pick["SKU_NORM"]

            # Susun DataFrame Putaway & kecualikan:
            # 1) BIN tujuan masuk excl_put_regex
            # 2) BIN sebelum BIN akhir mengandung STAGING/STAGGING DAN BIN tujuan akhir mengandung KL
            df_put = pd.DataFrame(putaway_records) if putaway_records else pd.DataFrame(
                columns=["BIN", "SKU", "QTY", "BIN AWAL", "PREV_BIN", "SOURCE", "TOTAL PERJALANAN", "ALUR MUTASI"]
            )
            put_excl_count = 0
            if not df_put.empty:
                excl_put_regex = r"DEFAULT|STAGING|STAGGING|KARANTINA|PERBAIKAN|PUTAWAY|DEFECT|REJECT|GARAGE|RESELLER|GIFT|RTO[\s_\-]*OUT|RETUR[\s_\-]*OUT"
                mask_excl_put_bin = df_put["BIN"].astype(str).str.contains(excl_put_regex, case=False, na=False, regex=True)
                mask_excl_staging_to_kl = (
                    df_put["PREV_BIN"].astype(str).str.contains(r"STAGG?ING", case=False, na=False, regex=True) &
                    df_put["BIN"].astype(str).str.contains(r"KL", case=False, na=False, regex=True)
                )
                mask_excl_put = mask_excl_put_bin | mask_excl_staging_to_kl
                put_excl_count = int(mask_excl_put.sum())
                df_put = df_put[~mask_excl_put].copy()
            df_put = df_put.drop(columns=["PREV_BIN"], errors="ignore")
            self.pil_put_excl_cnt.set(put_excl_count)

            if not df_put.empty:
                df_put = df_put.drop_duplicates().reset_index(drop=True)
                df_put["SKU_NORM"] = df_put["SKU"].apply(norm_sku_key)
                df_put["SKU"] = df_put["SKU_NORM"].map(preferred_sku_map).fillna(df_put["SKU"])
                df_put["BRAND"] = df_put["SKU_NORM"].map(brand_map).fillna("-")
                df_put["SUB KATEGORI"] = df_put["SKU_NORM"].map(sub_map).fillna("-")
                df_put["ITEM NAME"] = df_put["SKU_NORM"].map(item_name_map).fillna("-")
                df_put["IS_TOKO"] = df_put["BIN"].str.contains(toko_bin_regex, case=False, na=False, regex=True)
                df_put["IS_SHOES_SANDALS"] = df_put["SUB KATEGORI"].astype(str).str.contains(shoes_sandals_regex, case=False, na=False, regex=True)
                df_put["CURRENT QTY"] = [
                    lookup_soh(b, s) if (is_tk or not is_ss) else 0
                    for b, s, is_tk, is_ss in zip(df_put["BIN"], df_put["SKU"], df_put["IS_TOKO"], df_put["IS_SHOES_SANDALS"])
                ]
                df_put["PAIR_KEY"] = df_put["BIN"] + "|" + df_put["SKU_NORM"]

            all_brands = sorted({
                b for b in (
                    (list(df_pick["BRAND"].unique()) if not df_pick.empty else []) +
                    (list(df_put["BRAND"].unique()) if not df_put.empty else [])
                )
                if b and b not in ("-", "NAN", "NONE")
            })
            all_subs = sorted({
                s for s in (
                    (list(df_pick["SUB KATEGORI"].unique()) if not df_pick.empty else []) +
                    (list(df_put["SUB KATEGORI"].unique()) if not df_put.empty else [])
                )
                if s and s not in ("-", "NAN", "NONE")
            })

            self._pil_cache = {
                "df_pick_detail": df_pick,
                "df_put_detail": df_put
            }

            self.pil_list_brand.set(all_brands)
            self.pil_list_sub.set(all_subs)
            self.pil_selected_brands.set([])
            self.pil_selected_subs.set([])

            self._recompute_pil_audit_views()
            self.pil_audit_ready.set(True)
            soh_note = "" if f_stock else " (Data Stock tidak diupload: Sub Kategori '-' & Current Qty 0)"
            return True, (
                f"Audit berhasil diproses! "
                f"Non-Toko BY BIN (Shoes/Sandals): {self.ppa_nt_unique_bin():,} BIN | "
                f"Non-Toko BY SKU (+ Toko Shoes/Sandals): {self.ppa_nt_sku_unique_cnt():,} SKU | "
                f"Toko BY SKU (Non-Shoes/Sandals): {self.ppa_tk_unique_cnt():,} SKU{soh_note}"
            )
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Terjadi kesalahan saat memproses Audit: {e}"
    # ==========================================================================
    # PHYSICAL INVENTORY LIST: AUTO SYNC SPREADSHEET (KEMARIN 23.00 WIB)
    # ==========================================================================
    def _get_pil_workbook(self, sheet_id: str, sp_slot: int, force_refresh: bool = True):
        bytes_attr = "_pil_sp1_xlsx_bytes" if sp_slot == 1 else "_pil_sp2_xlsx_bytes"
        time_attr = "_pil_sp1_last_fetch" if sp_slot == 1 else "_pil_sp2_last_fetch"

        cached_bytes = getattr(self, bytes_attr, None)
        last_ts = getattr(self, time_attr, 0.0)

        if (not force_refresh) and cached_bytes and (time.time() - last_ts < 300):
            xlsx_bytes = cached_bytes
        else:
            try:
                xlsx_bytes = self._download_gsheet_xlsx(sheet_id)
                if xlsx_bytes:
                    setattr(self, bytes_attr, xlsx_bytes)
                    setattr(self, time_attr, time.time())
            except Exception as e_dl:
                print(f"PIL GSheet {sp_slot} XLSX download error:", e_dl)
                xlsx_bytes = None

        if not xlsx_bytes:
            return None
        return pd.ExcelFile(io.BytesIO(xlsx_bytes), engine="openpyxl")

    def _read_pil_tab_df(self, xl, sheet_id: str, tab_name: str) -> pd.DataFrame:
        if xl is not None:
            matched = next((s for s in xl.sheet_names if s.strip().upper() == tab_name.strip().upper()), None)
            if matched:
                return pd.read_excel(xl, sheet_name=matched, dtype=str)
            return pd.DataFrame()
        try:
            df_gs = self._fetch_gsheet_tab_gspread_fallback(sheet_id, tab_name)
            return df_gs if df_gs is not None else pd.DataFrame()
        except Exception:
            return pd.DataFrame()

    def _fetch_pil_tab_csv_safe(self, sheet_id: str, tab_name: str, is_log_tab: bool = False) -> pd.DataFrame | None:
        """
        Tarik 1 tab langsung via CSV.
        Jika tab tidak ada dan Google me-redirect ke tab pertama (SNAPSHOT_LOG), return DataFrame kosong.
        """
        try:
            df = self._fetch_gsheet_tab_csv(sheet_id, tab_name)
        except Exception as e:
            print(f"CSV fetch error ({tab_name}):", e)
            return None

        if df is None:
            return None

        cols_lower = {str(c).strip().lower() for c in df.columns}
        log_signature = {"id", "st_id", "branch", "phase", "snapshot_date", "sheet_name"}
        if (not is_log_tab) and log_signature.issubset(cols_lower):
            return pd.DataFrame()
        return df

    def _fetch_pil_log_df(self, sheet_id: str, sp_slot: int, force_refresh: bool = True) -> tuple[pd.DataFrame, object]:
        """Ambil SNAPSHOT_LOG via CSV dulu; kalau restricted fallback ke gspread / XLSX."""
        df_log = self._fetch_pil_tab_csv_safe(sheet_id, "SNAPSHOT_LOG", is_log_tab=True)
        if df_log is not None:
            return df_log, None

        try:
            df_gs = self._fetch_gsheet_tab_gspread_fallback(sheet_id, "SNAPSHOT_LOG")
            if df_gs is not None:
                return df_gs, None
        except Exception:
            pass

        xl = None
        try:
            xlsx_bytes = self._download_gsheet_xlsx(sheet_id)
            if xlsx_bytes:
                xl = pd.ExcelFile(io.BytesIO(xlsx_bytes), engine="openpyxl")
                matched = next((s for s in xl.sheet_names if s.strip().upper() == "SNAPSHOT_LOG"), None)
                if matched:
                    return pd.read_excel(xl, sheet_name=matched, dtype=str), xl
        except Exception as e_xl:
            print(f"PIL XLSX fallback error (SP{sp_slot}):", e_xl)

        return pd.DataFrame(), xl

    def _resolve_pil_snapshot_sheet(self, df_log: pd.DataFrame, xl, sheet_id: str, branch_name: str, phase: str, target_ymd: str, tab_2300_name: str) -> tuple[pd.DataFrame, str]:
        """
        STRICT: Hanya cari data KEMARIN (target_ymd) jam 23.00.
        Jika tidak ada / kosong -> return DataFrame kosong (SKIP).
        """
        import re

        target_tab = tab_2300_name
        found_in_log = False

        if df_log is not None and not df_log.empty:
            df_l = df_log.copy()
            df_l.columns = [str(c).strip().lower() for c in df_l.columns]
            if all(c in df_l.columns for c in ["branch", "phase", "snapshot_date", "sheet_name"]):
                b_ser = df_l["branch"].fillna("").astype(str).str.strip().str.upper()
                p_ser = df_l["phase"].fillna("").astype(str).str.strip().str.upper()

                def extract_ymd_safe(snap_val, sh_name_val):
                    sh_s = str(sh_name_val or "").strip()
                    m_sh = re.match(r"^(\d{2})-(\d{2})-(\d{4})\b", sh_s)
                    if m_sh:
                        return f"{m_sh.group(3)}-{m_sh.group(2)}-{m_sh.group(1)}"
                    s = str(snap_val or "").strip()
                    m_iso = re.match(r"^(\d{4})-(\d{2})-(\d{2})", s)
                    if m_iso:
                        return f"{m_iso.group(1)}-{m_iso.group(2)}-{m_iso.group(3)}"
                    dt = pd.to_datetime(s, errors="coerce")
                    return dt.strftime("%Y-%m-%d") if pd.notna(dt) else ""

                d_ser = [extract_ymd_safe(sv, shv) for sv, shv in zip(df_l["snapshot_date"], df_l["sheet_name"])]
                st_ser = df_l["schedule_time"].fillna("").astype(str).str.strip() if "schedule_time" in df_l.columns else pd.Series("23.00", index=df_l.index)

                mask = (b_ser == branch_name.upper()) & (p_ser == phase.upper()) & (pd.Series(d_ser, index=df_l.index) == target_ymd) & st_ser.str.contains("23", na=False)
                matched_rows = df_l[mask]
                if not matched_rows.empty:
                    cand_name = str(matched_rows["sheet_name"].iloc[0]).strip()
                    if cand_name:
                        target_tab = cand_name
                        found_in_log = True

        # Tarik sheet-nya; kalau tidak ada langsung skip (return DataFrame kosong)
        if xl is None:
            df_csv = self._fetch_pil_tab_csv_safe(sheet_id, target_tab, is_log_tab=False)
            if df_csv is not None:
                if df_csv.empty and found_in_log and target_tab != tab_2300_name:
                    df_fb = self._fetch_pil_tab_csv_safe(sheet_id, tab_2300_name, is_log_tab=False)
                    if df_fb is not None and not df_fb.empty:
                        return df_fb, tab_2300_name
                return df_csv, target_tab
            try:
                df_gs = self._fetch_gsheet_tab_gspread_fallback(sheet_id, target_tab)
                if df_gs is not None:
                    return df_gs, target_tab
            except Exception:
                pass
            return pd.DataFrame(), target_tab

        matched_xl = next((s for s in xl.sheet_names if s.strip().upper() == target_tab.strip().upper()), None)
        if not matched_xl and target_tab != tab_2300_name:
            matched_xl = next((s for s in xl.sheet_names if s.strip().upper() == tab_2300_name.strip().upper()), None)
            if matched_xl:
                target_tab = tab_2300_name
        if matched_xl:
            return pd.read_excel(xl, sheet_name=matched_xl, dtype=str), matched_xl
        return pd.DataFrame(), target_tab

    # ==========================================================================
    # PUTAWAY & PICKING AUDIT (MANUAL UPLOADER + FILTER + PROPORSI + REAL)
    # ==========================================================================

    def _run_ppa_from_files(self, f_sales, f_rto, f_mutasi, f_stock=None):
        try:
            if not f_sales and not f_rto and not f_mutasi:
                return False, "Harap upload setidaknya salah satu file (Sales, RTO, atau Mutasi)!"

            def clean_sku_val(val) -> str:
                if pd.isna(val) or val is None:
                    return ""
                s = str(val).strip().upper()
                if s.endswith(".0") and s[:-2].replace(".", "", 1).isdigit():
                    s = s[:-2]
                return "" if s in ("NAN", "NONE", "") else s

            def norm_sku_key(val) -> str:
                s = clean_sku_val(val)
                if not s:
                    return ""
                if s.isdigit():
                    s_lstrip = s.lstrip("0")
                    return s_lstrip if s_lstrip else "0"
                return s

            def clean_bin_val(val) -> str:
                if pd.isna(val) or val is None:
                    return ""
                s = str(val).replace("[", "").replace("]", "").strip().upper()
                return "" if s in ("NAN", "NONE", "") else s

            def combine_item_parts(*parts) -> str:
                cleaned = []
                for p in parts:
                    if pd.isna(p) or p is None:
                        continue
                    s = str(p).strip()
                    if s.endswith(".0") and s[:-2].replace(".", "", 1).isdigit():
                        s = s[:-2]
                    if s == "" or s.upper() in ("NAN", "NONE", "-"):
                        continue
                    cleaned.append(s)
                return " - ".join(cleaned) if cleaned else "-"

            def get_col_flex(df_in: pd.DataFrame, exact_names: list, default_idx: int):
                col_map = {str(c).strip().upper(): c for c in df_in.columns}
                for nm in exact_names:
                    if nm.upper() in col_map:
                        return df_in[col_map[nm.upper()]]
                if df_in.shape[1] > default_idx:
                    return df_in.iloc[:, default_idx]
                return pd.Series("", index=df_in.index)

            brand_map = {}
            sub_map = {}
            item_name_map = {}
            preferred_sku_map = {}
            soh_exact_map = {}
            soh_norm_map = {}

            def register_meta(sku_raw: str, brand_v: str = "", sub_v: str = "", item_v: str = ""):
                s_c = clean_sku_val(sku_raw)
                s_n = norm_sku_key(s_c)
                if not s_n:
                    return
                prev_s = preferred_sku_map.get(s_n)
                if prev_s is None or len(s_c) > len(prev_s):
                    preferred_sku_map[s_n] = s_c
                b_up = str(brand_v or "").strip().upper()
                if b_up and b_up not in ("-", "NAN", "NONE", "UNKNOWN") and s_n not in brand_map:
                    brand_map[s_n] = b_up
                sb_up = str(sub_v or "").strip().upper()
                if sb_up and sb_up not in ("-", "NAN", "NONE", "UNKNOWN") and s_n not in sub_map:
                    sub_map[s_n] = sb_up
                nm_c = str(item_v or "").strip()
                if nm_c and nm_c not in ("-", "NAN", "NONE") and s_n not in item_name_map:
                    item_name_map[s_n] = nm_c

            # 1. DATA STOCK (Lookup: Brand Col D, Item Name Col E-F, Sub Category Col G / index 6, Current Qty Col J)
            if f_stock:
                df_stk = load_data_from_info(f_stock)
                if df_stk.empty:
                    return False, "File Data Stock yang diupload kosong!"
                if df_stk.shape[1] < 10:
                    return False, f"File Data Stock kurang dari 10 kolom (terdeteksi {df_stk.shape[1]} kolom)!"

                b_ser = get_col_flex(df_stk, ["BIN", "BIN_CODE", "LOKASI"], 1).apply(clean_bin_val)
                s_ser = get_col_flex(df_stk, ["SKU", "BARCODE", "PS_BARCODE"], 2).apply(clean_sku_val)
                br_ser = get_col_flex(df_stk, ["BRAND", "MERK"], 3).fillna("").astype(str).str.strip().str.upper()
                nm_ser = get_col_flex(df_stk, ["ITEM NAME", "ARTIKEL", "DESCRIPTION"], 4).fillna("").astype(str).str.strip()
                vr_ser = get_col_flex(df_stk, ["VARIANT", "SIZE"], 5).fillna("").astype(str).str.strip()
                # Ambil Sub Category secara ketat dari Kolom 7 / Kolom G (index 6) atau header SUB KATEGORI
                sb_ser = get_col_flex(df_stk, ["SUB KATEGORI", "SUB_KATEGORI", "SUB CATEGORY"], 6).fillna("").astype(str).str.strip().str.upper()
                q_raw = get_col_flex(df_stk, ["QTY SYSTEM", "QTY_SYSTEM", "QTY SYS", "SOH", "STOK"], 9)
                q_ser = pd.to_numeric(q_raw.fillna("0").astype(str).str.replace(",", "", regex=False), errors="coerce").fillna(0).astype(int)

                for b_v, s_v, br_v, nm_v, vr_v, sb_v, q_v in zip(b_ser, s_ser, br_ser, nm_ser, vr_ser, sb_ser, q_ser):
                    if not s_v:
                        continue
                    full_nm = combine_item_parts(nm_v, vr_v)
                    register_meta(s_v, br_v, sb_v, full_nm)
                    if b_v:
                        s_n = norm_sku_key(s_v)
                        soh_exact_map[(b_v, s_v)] = soh_exact_map.get((b_v, s_v), 0) + int(q_v)
                        soh_norm_map[(b_v, s_n)] = soh_norm_map.get((b_v, s_n), 0) + int(q_v)

            picking_records = []
            putaway_records = []

            # 2. FILE SALES / STOCK TRACKING
            if f_sales:
                df_s = load_data_from_info(f_sales)
                if df_s.empty:
                    return False, "File Sales / Stock Tracking yang diupload kosong!"

                s_cols_up = [str(c).strip().upper() for c in df_s.columns]
                is_sheet_tracking = ("LOKASI" in s_cols_up and "INVOICE" in s_cols_up and df_s.shape[1] >= 9)

                if is_sheet_tracking:
                    s_sku = get_col_flex(df_s, ["SKU"], 2).apply(clean_sku_val)
                    s_item = get_col_flex(df_s, ["ARTIKEL", "ITEM NAME"], 3).fillna("-").astype(str).str.strip()
                    s_qty = pd.to_numeric(get_col_flex(df_s, ["QTY"], 6).fillna("0").astype(str).str.replace(",", "", regex=False), errors="coerce").fillna(0).astype(int)
                    s_bin = get_col_flex(df_s, ["LOKASI", "BIN"], 7).apply(clean_bin_val)
                    s_status = get_col_flex(df_s, ["STATUS"], 8).fillna("").astype(str).str.strip().str.upper()
                    s_asal = get_col_flex(df_s, ["ASAL INSTOCK"], 9).fillna("-").astype(str).str.strip().str.upper()
                else:
                    if df_s.shape[1] < 12:
                        return False, f"File Sales kurang dari 12 kolom (terdeteksi {df_s.shape[1]} kolom)!"
                    s_sku = df_s.iloc[:, 1].apply(clean_sku_val)
                    s_item = pd.Series([combine_item_parts(d, e, f) for d, e, f in zip(df_s.iloc[:, 3], df_s.iloc[:, 4], df_s.iloc[:, 5])], index=df_s.index)
                    s_bin = df_s.iloc[:, 6].apply(clean_bin_val)
                    s_status = df_s.iloc[:, 9].fillna("").astype(str).str.strip().str.upper()
                    s_qty = pd.to_numeric(df_s.iloc[:, 11], errors="coerce").fillna(0).astype(int)
                    s_asal = pd.Series("INSTOCK ENTRY", index=df_s.index)

                valid_rows = 0
                for sku_v, art_v, bin_v, st_v, qty_v, asal_v in zip(s_sku, s_item, s_bin, s_status, s_qty, s_asal):
                    if not sku_v or sku_v == "SKU" or not bin_v or qty_v <= 0:
                        continue
                    valid_rows += 1
                    register_meta(sku_v, "", "", art_v)
                    if "INSTOCK" in st_v or "IN STOCK" in st_v:
                        asal_lbl = asal_v if asal_v not in ("", "-", "NAN", "NONE") else "INSTOCK ENTRY"
                        putaway_records.append({
                            "BIN": bin_v,
                            "SKU": sku_v,
                            "QTY": int(qty_v),
                            "BIN AWAL": asal_lbl,
                            "PREV_BIN": asal_lbl,
                            "SOURCE": "INSTOCK",
                            "TOTAL PERJALANAN": 1,
                            "ALUR MUTASI": f"INSTOCK ({asal_lbl} ➔ {bin_v})"
                        })
                    elif "DONE" in st_v or "SELESAI" in st_v:
                        picking_records.append({
                            "BIN": bin_v,
                            "SKU": sku_v,
                            "QTY": int(qty_v),
                            "SOURCE": "SALES (DONE)"
                        })

                if valid_rows == 0:
                    return False, "Tidak ditemukan baris transaksi yang valid pada file Sales!"

            # 3. FILE RTO / TF OUT
            if f_rto:
                df_r = load_data_from_info(f_rto)
                if df_r.empty:
                    return False, "File RTO yang diupload kosong!"

                r_cols_up = [str(c).strip().upper() for c in df_r.columns]
                is_sheet_tf = ("NO TF" in r_cols_up and "QTY TF" in r_cols_up)

                if is_sheet_tf:
                    r_sku = get_col_flex(df_r, ["SKU"], 3).apply(clean_sku_val)
                    r_item = get_col_flex(df_r, ["ARTIKEL", "ITEM NAME"], 4).fillna("-").astype(str).str.strip()
                    r_bin = get_col_flex(df_r, ["BIN"], 5).apply(clean_bin_val)
                    r_qty = pd.to_numeric(get_col_flex(df_r, ["QTY TF", "QTY"], 6).fillna("0").astype(str).str.replace(",", "", regex=False), errors="coerce").fillna(0).astype(int)
                    r_stat = get_col_flex(df_r, ["STATUS"], 10).fillna("").astype(str).str.strip().str.upper()
                else:
                    if df_r.shape[1] < 9:
                        return False, f"File RTO kurang dari 9 kolom (terdeteksi {df_r.shape[1]} kolom)!"
                    r_sku = df_r.iloc[:, 3].apply(clean_sku_val)
                    r_item = pd.Series([combine_item_parts(e, f, g) for e, f, g in zip(df_r.iloc[:, 4], df_r.iloc[:, 5], df_r.iloc[:, 6])], index=df_r.index)
                    r_qty = pd.to_numeric(df_r.iloc[:, 7], errors="coerce").fillna(0).astype(int)
                    r_bin = df_r.iloc[:, 8].apply(clean_bin_val)
                    r_stat = pd.Series("", index=df_r.index)

                for sku_v, art_v, bin_v, qty_v, st_v in zip(r_sku, r_item, r_bin, r_qty, r_stat):
                    if not sku_v or sku_v == "SKU" or not bin_v or qty_v <= 0:
                        continue
                    if "CANCEL" in st_v or "BATAL" in st_v:
                        continue
                    register_meta(sku_v, "", "", art_v)
                    picking_records.append({
                        "BIN": bin_v,
                        "SKU": sku_v,
                        "QTY": int(qty_v),
                        "SOURCE": "RTO"
                    })

            # 4. FILE MUTASI
            if f_mutasi:
                df_m = load_data_from_info(f_mutasi)
                if df_m.empty:
                    return False, "File Mutasi yang diupload kosong!"

                m_cols_up = [str(c).strip().upper() for c in df_m.columns]
                is_sheet_mut = ("BIN AWAL" in m_cols_up and "QTY MTS" in m_cols_up and "BIN TUJUAN" in m_cols_up)

                if is_sheet_mut:
                    m_item = get_col_flex(df_m, ["ARTIKEL"], 2).fillna("-").astype(str).str.strip()
                    m_sku = get_col_flex(df_m, ["SKU"], 3).apply(clean_sku_val)
                    m_bin_awal = get_col_flex(df_m, ["BIN AWAL"], 5).apply(clean_bin_val)
                    m_qty = pd.to_numeric(get_col_flex(df_m, ["QTY MTS", "QTY"], 7).fillna("0").astype(str).str.replace(",", "", regex=False), errors="coerce").fillna(0).astype(int)
                    m_bin_tujuan = get_col_flex(df_m, ["BIN TUJUAN"], 9).apply(clean_bin_val)
                    m_waktu_raw = get_col_flex(df_m, ["TANGGAL", "WAKTU"], 11)
                    m_waktu = pd.to_datetime(m_waktu_raw, dayfirst=True, errors="coerce")
                    mask_nat = m_waktu.isna()
                    if mask_nat.any():
                        m_waktu.loc[mask_nat] = pd.to_datetime(m_waktu_raw[mask_nat], errors="coerce")
                else:
                    if df_m.shape[1] < 13:
                        return False, f"File Mutasi kurang dari 13 kolom (terdeteksi {df_m.shape[1]} kolom)!"
                    m_waktu = pd.to_datetime(df_m.iloc[:, 0], errors="coerce")
                    m_sku = df_m.iloc[:, 3].apply(clean_sku_val)
                    m_item = pd.Series([combine_item_parts(f, g, h) for f, g, h in zip(df_m.iloc[:, 5], df_m.iloc[:, 6], df_m.iloc[:, 7])], index=df_m.index)
                    m_bin_awal = df_m.iloc[:, 8].apply(clean_bin_val)
                    m_qty = pd.to_numeric(df_m.iloc[:, 10], errors="coerce").fillna(0).astype(int)
                    m_bin_tujuan = df_m.iloc[:, 12].apply(clean_bin_val)

                df_mut = pd.DataFrame({
                    "WAKTU": m_waktu,
                    "SKU": m_sku,
                    "ITEM NAME": m_item,
                    "BIN AWAL": m_bin_awal,
                    "QTY": m_qty,
                    "BIN TUJUAN": m_bin_tujuan
                })
                df_mut = df_mut[(df_mut["SKU"] != "") & (df_mut["SKU"] != "SKU") & (df_mut["BIN TUJUAN"] != "")].copy()
                df_mut["SKU_NORM"] = df_mut["SKU"].apply(norm_sku_key)

                for s_v, n_v in zip(df_mut["SKU"], df_mut["ITEM NAME"]):
                    register_meta(s_v, "", "", n_v)

                for sku_n, group in df_mut.groupby("SKU_NORM", sort=False):
                    group_sorted = group.sort_values(by="WAKTU", ascending=True, kind="mergesort")
                    active_chains = []
                    for _, row in group_sorted.iterrows():
                        b_awal = row["BIN AWAL"]
                        b_tuj = row["BIN TUJUAN"]
                        mv_qty = int(row["QTY"]) if int(row["QTY"]) > 0 else 1
                        matched = False
                        if b_awal:
                            for ch in active_chains:
                                if ch["current_bin"] == b_awal:
                                    if ch["qty"] <= mv_qty:
                                        ch["current_bin"] = b_tuj
                                        ch["history"].append(b_tuj)
                                        ch["qty"] = mv_qty
                                    else:
                                        ch["qty"] -= mv_qty
                                        active_chains.append({
                                            "sku": preferred_sku_map.get(sku_n, row["SKU"]),
                                            "current_bin": b_tuj,
                                            "history": ch["history"] + [b_tuj],
                                            "qty": mv_qty
                                        })
                                    matched = True
                                    break
                        if not matched:
                            hist = [b_awal, b_tuj] if b_awal else [b_tuj]
                            active_chains.append({
                                "sku": preferred_sku_map.get(sku_n, row["SKU"]),
                                "current_bin": b_tuj,
                                "history": hist,
                                "qty": mv_qty
                            })
                    for ch in active_chains:
                        putaway_records.append({
                            "BIN": ch["current_bin"],
                            "SKU": ch["sku"],
                            "QTY": int(ch["qty"]),
                            "BIN AWAL": ch["history"][0],
                            "SOURCE": "MUTASI",
                            "TOTAL PERJALANAN": max(1, len(ch["history"]) - 1),
                            "ALUR MUTASI": " ➔ ".join(ch["history"])
                        })

            def lookup_soh(bin_val: str, sku_val: str) -> int:
                b_c = clean_bin_val(bin_val)
                s_c = clean_sku_val(sku_val)
                s_n = norm_sku_key(s_c)
                if (b_c, s_c) in soh_exact_map:
                    return int(soh_exact_map[(b_c, s_c)])
                return int(soh_norm_map.get((b_c, s_n), 0))

            # Aturan Pemisahan BIN TOKO vs NON TOKO & Sub Category
            toko_bin_regex = r"TOKO|GL1-A-RSN|GL1-B-RSN|GL1-C-RSN"
            shoes_sandals_regex = r"SHOES|SANDAL"

            # Susun DataFrame Picking & Putaway Dasar
            df_pick = pd.DataFrame(picking_records) if picking_records else pd.DataFrame(columns=["BIN", "SKU", "QTY", "SOURCE"])
            if not df_pick.empty:
                df_pick = df_pick.groupby(["BIN", "SKU", "SOURCE"], as_index=False)["QTY"].sum()
                df_pick["SKU_NORM"] = df_pick["SKU"].apply(norm_sku_key)
                df_pick["SKU"] = df_pick["SKU_NORM"].map(preferred_sku_map).fillna(df_pick["SKU"])
                df_pick["BRAND"] = df_pick["SKU_NORM"].map(brand_map).fillna("-")
                df_pick["SUB KATEGORI"] = df_pick["SKU_NORM"].map(sub_map).fillna("-")
                df_pick["ITEM NAME"] = df_pick["SKU_NORM"].map(item_name_map).fillna("-")
                df_pick["IS_TOKO"] = df_pick["BIN"].str.contains(toko_bin_regex, case=False, na=False, regex=True)
                df_pick["IS_SHOES_SANDALS"] = df_pick["SUB KATEGORI"].astype(str).str.contains(shoes_sandals_regex, case=False, na=False, regex=True)
                df_pick["CURRENT QTY"] = [
                    lookup_soh(b, s) if (is_tk or not is_ss) else 0
                    for b, s, is_tk, is_ss in zip(df_pick["BIN"], df_pick["SKU"], df_pick["IS_TOKO"], df_pick["IS_SHOES_SANDALS"])
                ]
                df_pick["PAIR_KEY"] = df_pick["BIN"] + "|" + df_pick["SKU_NORM"]

            df_put = pd.DataFrame(putaway_records) if putaway_records else pd.DataFrame(columns=["BIN", "SKU", "QTY", "BIN AWAL", "SOURCE", "TOTAL PERJALANAN", "ALUR MUTASI"])
            put_excl_count = 0
            if not df_put.empty:
                excl_put_regex = r"DEFAULT|STAGING|STAGGING|KARANTINA|PERBAIKAN|PUTAWAY|DEFECT|REJECT|GARAGE|RESELLER|GIFT"
                mask_excl_put = df_put["BIN"].str.contains(excl_put_regex, case=False, na=False, regex=True)
                put_excl_count = int(mask_excl_put.sum())
                df_put = df_put[~mask_excl_put].copy()
            self.pil_put_excl_cnt.set(put_excl_count)

            if not df_put.empty:
                df_put = df_put.drop_duplicates().reset_index(drop=True)
                df_put["SKU_NORM"] = df_put["SKU"].apply(norm_sku_key)
                df_put["SKU"] = df_put["SKU_NORM"].map(preferred_sku_map).fillna(df_put["SKU"])
                df_put["BRAND"] = df_put["SKU_NORM"].map(brand_map).fillna("-")
                df_put["SUB KATEGORI"] = df_put["SKU_NORM"].map(sub_map).fillna("-")
                df_put["ITEM NAME"] = df_put["SKU_NORM"].map(item_name_map).fillna("-")
                df_put["IS_TOKO"] = df_put["BIN"].str.contains(toko_bin_regex, case=False, na=False, regex=True)
                df_put["IS_SHOES_SANDALS"] = df_put["SUB KATEGORI"].astype(str).str.contains(shoes_sandals_regex, case=False, na=False, regex=True)
                df_put["CURRENT QTY"] = [
                    lookup_soh(b, s) if (is_tk or not is_ss) else 0
                    for b, s, is_tk, is_ss in zip(df_put["BIN"], df_put["SKU"], df_put["IS_TOKO"], df_put["IS_SHOES_SANDALS"])
                ]
                df_put["PAIR_KEY"] = df_put["BIN"] + "|" + df_put["SKU_NORM"]

            # Opsi Filter Brand & Sub Kategori (Dari seluruh transaksi yang terlookup ke Data Stock)
            all_brands = sorted({
                b for b in (
                    (list(df_pick["BRAND"].unique()) if not df_pick.empty else []) +
                    (list(df_put["BRAND"].unique()) if not df_put.empty else [])
                )
                if b and b not in ("-", "NAN", "NONE")
            })
            all_subs = sorted({
                s for s in (
                    (list(df_pick["SUB KATEGORI"].unique()) if not df_pick.empty else []) +
                    (list(df_put["SUB KATEGORI"].unique()) if not df_put.empty else [])
                )
                if s and s not in ("-", "NAN", "NONE")
            })

            self._pil_cache = {
                "df_pick_detail": df_pick,
                "df_put_detail": df_put
            }

            self.pil_list_brand.set(all_brands)
            self.pil_list_sub.set(all_subs)
            self.pil_selected_brands.set([])
            self.pil_selected_subs.set([])

            self._recompute_pil_audit_views()
            self.pil_audit_ready.set(True)
            soh_note = "" if f_stock else " (Data Stock tidak diupload: Sub Kategori '-' sehingga Non-Toko diproses BY SKU & Current Qty 0)"
            return True, (
                f"Audit berhasil diproses! "
                f"Non-Toko BY BIN (Shoes/Sandals): {self.ppa_nt_unique_bin():,} BIN | "
                f"Non-Toko BY SKU (+ Toko Shoes/Sandals): {self.ppa_nt_sku_unique_cnt():,} SKU | "
                f"Toko BY SKU (Non-Shoes/Sandals): {self.ppa_tk_unique_cnt():,} SKU{soh_note}"
            )
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Terjadi kesalahan saat memproses Audit: {e}"

    def apply_pil_audit_filters(self, selected_brands, selected_subs):
        clean_b = [str(x).strip().upper() for x in (selected_brands or []) if str(x).strip()]
        clean_s = [str(x).strip().upper() for x in (selected_subs or []) if str(x).strip()]
        self.pil_selected_brands.set(clean_b)
        self.pil_selected_subs.set(clean_s)
        if self._pil_cache:
            self._recompute_pil_audit_views()

    def _recompute_pil_audit_views(self):
        cache = self._pil_cache
        if not cache:
            return

        df_pick_all = cache["df_pick_detail"].copy()
        df_put_all = cache["df_put_detail"].copy()

        with reactive.isolate():
            sel_brands = self.pil_selected_brands()
            sel_subs = self.pil_selected_subs()

        if sel_brands:
            if not df_pick_all.empty:
                df_pick_all = df_pick_all[df_pick_all["BRAND"].isin(sel_brands)].copy()
            if not df_put_all.empty:
                df_put_all = df_put_all[df_put_all["BRAND"].isin(sel_brands)].copy()
        if sel_subs:
            if not df_pick_all.empty:
                df_pick_all = df_pick_all[df_pick_all["SUB KATEGORI"].isin(sel_subs)].copy()
            if not df_put_all.empty:
                df_put_all = df_put_all[df_put_all["SUB KATEGORI"].isin(sel_subs)].copy()

        # ======================================================================
        # BAGIAN A: NON TOKO (SHOES & SANDALS) -> BY BIN (UNIQUE BIN SAJA)
        # ======================================================================
        df_pick_nt_bin = df_pick_all[(~df_pick_all["IS_TOKO"]) & (df_pick_all["IS_SHOES_SANDALS"])].copy() if not df_pick_all.empty else pd.DataFrame()
        df_put_nt_bin = df_put_all[(~df_put_all["IS_TOKO"]) & (df_put_all["IS_SHOES_SANDALS"])].copy() if not df_put_all.empty else pd.DataFrame()

        nt_detail_rows = []
        pick_bin_qty = {}
        put_bin_qty = {}

        if not df_pick_nt_bin.empty:
            grp_pk = df_pick_nt_bin.groupby(["BIN", "SOURCE"], as_index=False)["QTY"].sum()
            for _, r in grp_pk.iterrows():
                bn = str(r["BIN"])
                q = int(r["QTY"])
                pick_bin_qty[bn] = pick_bin_qty.get(bn, 0) + q
                nt_detail_rows.append({
                    "TIPE AUDIT": "PICKING",
                    "BIN": bn,
                    "BIN AWAL": "-",
                    "TOTAL PERJALANAN": "-",
                    "ALUR MUTASI": "-",
                    "QTY": q,
                    "SUMBER": str(r["SOURCE"])
                })

        if not df_put_nt_bin.empty:
            df_put_nt_bin["BIN AWAL"] = df_put_nt_bin["BIN AWAL"].fillna("-").astype(str)
            df_put_nt_bin["ALUR MUTASI"] = df_put_nt_bin["ALUR MUTASI"].fillna("-").astype(str)
            df_put_nt_bin["TOTAL PERJALANAN"] = pd.to_numeric(df_put_nt_bin["TOTAL PERJALANAN"], errors="coerce").fillna(1).astype(int)
            grp_pt = df_put_nt_bin.groupby(["BIN", "BIN AWAL", "TOTAL PERJALANAN", "ALUR MUTASI", "SOURCE"], as_index=False)["QTY"].sum()
            for _, r in grp_pt.iterrows():
                bn = str(r["BIN"])
                q = int(r["QTY"])
                put_bin_qty[bn] = put_bin_qty.get(bn, 0) + q
                nt_detail_rows.append({
                    "TIPE AUDIT": "PUTAWAY",
                    "BIN": bn,
                    "BIN AWAL": str(r["BIN AWAL"]),
                    "TOTAL PERJALANAN": str(int(r["TOTAL PERJALANAN"])),
                    "ALUR MUTASI": str(r["ALUR MUTASI"]),
                    "QTY": q,
                    "SUMBER": str(r["SOURCE"])
                })

        nt_detail_cols = ["TIPE AUDIT", "BIN", "BIN AWAL", "TOTAL PERJALANAN", "ALUR MUTASI", "QTY", "SUMBER"]
        df_nt_detail = pd.DataFrame(nt_detail_rows).sort_values(by=["BIN", "TIPE AUDIT"]).reset_index(drop=True) if nt_detail_rows else pd.DataFrame(columns=nt_detail_cols)

        set_pk_nt = set(pick_bin_qty.keys())
        set_pt_nt = set(put_bin_qty.keys())
        all_nt_bins = sorted(set_pk_nt | set_pt_nt)

        nt_list_rows = []
        for idx, bn in enumerate(all_nt_bins, start=1):
            in_pk = bn in set_pk_nt
            in_pt = bn in set_pt_nt
            akt = "PICKING & PUTAWAY" if (in_pk and in_pt) else ("PICKING" if in_pk else "PUTAWAY")
            nt_list_rows.append({
                "NO": idx,
                "BIN": bn,
                "AKTIVITAS": akt,
                "QTY PICKING": pick_bin_qty.get(bn, 0),
                "QTY PUTAWAY": put_bin_qty.get(bn, 0)
            })

        nt_list_cols = ["NO", "BIN", "AKTIVITAS", "QTY PICKING", "QTY PUTAWAY"]
        df_nt_list = pd.DataFrame(nt_list_rows) if nt_list_rows else pd.DataFrame(columns=nt_list_cols)

        match_nt_bins = sorted(set_pk_nt & set_pt_nt)
        nt_final_rows = []
        for idx, bn in enumerate(match_nt_bins, start=1):
            nt_final_rows.append({
                "NO": idx,
                "BIN": bn,
                "AKTIVITAS": "PICKING & PUTAWAY",
                "QTY PICKING": pick_bin_qty.get(bn, 0),
                "QTY PUTAWAY": put_bin_qty.get(bn, 0)
            })
        df_nt_final = pd.DataFrame(nt_final_rows) if nt_final_rows else pd.DataFrame(columns=nt_list_cols)

        # Helper Penyusun Tab BY SKU (Dipakai untuk Non-Toko Selain Shoes/Sandals DAN Toko)
        def build_sku_level_views(df_pk: pd.DataFrame, df_pt: pd.DataFrame):
            sku_detail_cols = ["TIPE AUDIT", "BIN", "SKU", "ITEM NAME", "BRAND", "SUB KATEGORI", "QTY", "CURRENT QTY", "SUMBER / ALUR"]
            sku_list_cols = ["BIN", "SKU", "ITEM NAME", "BRAND", "SUB KATEGORI", "AKTIVITAS", "CURRENT QTY", "REAL DITEMUKAN"]
            sku_final_cols = ["BIN", "SKU", "ITEM NAME", "BRAND", "SUB KATEGORI", "CURRENT QTY", "REAL DITEMUKAN"]

            detail_rows = []
            if not df_pk.empty:
                for _, r in df_pk.iterrows():
                    detail_rows.append({
                        "TIPE AUDIT": "PICKING",
                        "BIN": str(r["BIN"]),
                        "SKU": str(r["SKU"]),
                        "ITEM NAME": str(r["ITEM NAME"]),
                        "BRAND": str(r["BRAND"]),
                        "SUB KATEGORI": str(r["SUB KATEGORI"]),
                        "QTY": int(r["QTY"]),
                        "CURRENT QTY": int(r["CURRENT QTY"]),
                        "SUMBER / ALUR": str(r["SOURCE"])
                    })

            if not df_pt.empty:
                for _, r in df_pt.iterrows():
                    detail_rows.append({
                        "TIPE AUDIT": "PUTAWAY",
                        "BIN": str(r["BIN"]),
                        "SKU": str(r["SKU"]),
                        "ITEM NAME": str(r["ITEM NAME"]),
                        "BRAND": str(r["BRAND"]),
                        "SUB KATEGORI": str(r["SUB KATEGORI"]),
                        "QTY": int(r["QTY"]),
                        "CURRENT QTY": int(r["CURRENT QTY"]),
                        "SUMBER / ALUR": f"{r['SOURCE']}: {r['ALUR MUTASI']}"
                    })

            df_det = pd.DataFrame(detail_rows).sort_values(by=["BIN", "SKU", "TIPE AUDIT"]).reset_index(drop=True) if detail_rows else pd.DataFrame(columns=sku_detail_cols)

            pk_map = {}
            if not df_pk.empty:
                for _, r in df_pk.drop_duplicates(subset=["PAIR_KEY"]).iterrows():
                    pk_map[r["PAIR_KEY"]] = r

            pt_map = {}
            if not df_pt.empty:
                for _, r in df_pt.drop_duplicates(subset=["PAIR_KEY"]).iterrows():
                    pt_map[r["PAIR_KEY"]] = r

            set_pk = set(pk_map.keys())
            set_pt = set(pt_map.keys())
            all_pairs = set_pk | set_pt

            list_rows = []
            final_rows = []
            for pk in all_pairs:
                in_pk = pk in set_pk
                in_pt = pk in set_pt
                r = pk_map[pk] if in_pk else pt_map[pk]
                akt = "PICKING & PUTAWAY" if (in_pk and in_pt) else ("PICKING" if in_pk else "PUTAWAY")

                list_rows.append({
                    "BIN": str(r["BIN"]),
                    "SKU": str(r["SKU"]),
                    "ITEM NAME": str(r["ITEM NAME"]),
                    "BRAND": str(r["BRAND"]),
                    "SUB KATEGORI": str(r["SUB KATEGORI"]),
                    "AKTIVITAS": akt,
                    "CURRENT QTY": int(r["CURRENT QTY"]),
                    "REAL DITEMUKAN": ""
                })
                if in_pk and in_pt:
                    final_rows.append({
                        "BIN": str(r["BIN"]),
                        "SKU": str(r["SKU"]),
                        "ITEM NAME": str(r["ITEM NAME"]),
                        "BRAND": str(r["BRAND"]),
                        "SUB KATEGORI": str(r["SUB KATEGORI"]),
                        "CURRENT QTY": int(r["CURRENT QTY"]),
                        "REAL DITEMUKAN": ""
                    })

            df_lst = pd.DataFrame(list_rows).sort_values(by=["BIN", "SKU"]).reset_index(drop=True) if list_rows else pd.DataFrame(columns=sku_list_cols)
            df_fin = pd.DataFrame(final_rows).sort_values(by=["BIN", "SKU"]).reset_index(drop=True) if final_rows else pd.DataFrame(columns=sku_final_cols)

            lst_curr = int(df_lst["CURRENT QTY"].sum()) if not df_lst.empty else 0
            fin_curr = int(df_fin["CURRENT QTY"].sum()) if not df_fin.empty else 0
            return df_det, df_lst, df_fin, lst_curr, fin_curr

        # ======================================================================
        # BAGIAN B: NON TOKO BY SKU (NON TOKO SELAIN SHOES/SANDALS + BIN TOKO SHOES/SANDALS)
        # ======================================================================
        if not df_pick_all.empty:
            mask_pick_nt_sku = (
                ((~df_pick_all["IS_TOKO"]) & (~df_pick_all["IS_SHOES_SANDALS"])) |
                (df_pick_all["IS_TOKO"] & df_pick_all["IS_SHOES_SANDALS"])
            )
            df_pick_nt_sku = df_pick_all[mask_pick_nt_sku].copy()
        else:
            df_pick_nt_sku = pd.DataFrame()

        if not df_put_all.empty:
            mask_put_nt_sku = (
                ((~df_put_all["IS_TOKO"]) & (~df_put_all["IS_SHOES_SANDALS"])) |
                (df_put_all["IS_TOKO"] & df_put_all["IS_SHOES_SANDALS"])
            )
            df_put_nt_sku = df_put_all[mask_put_nt_sku].copy()
        else:
            df_put_nt_sku = pd.DataFrame()

        df_nt_sku_detail, df_nt_sku_list, df_nt_sku_final, nt_sku_list_curr, nt_sku_final_curr = build_sku_level_views(
            df_pick_nt_sku, df_put_nt_sku
        )

        # ======================================================================
        # BAGIAN C: TOKO (BIN TOKO, GL1-A/B/C-RSN; SELAIN SHOES & SANDALS) -> BY SKU
        # ======================================================================
        if not df_pick_all.empty:
            df_pick_tk = df_pick_all[df_pick_all["IS_TOKO"] & (~df_pick_all["IS_SHOES_SANDALS"])].copy()
        else:
            df_pick_tk = pd.DataFrame()

        if not df_put_all.empty:
            df_put_tk = df_put_all[df_put_all["IS_TOKO"] & (~df_put_all["IS_SHOES_SANDALS"])].copy()
        else:
            df_put_tk = pd.DataFrame()

        df_tk_detail, df_tk_list, df_tk_final, tk_list_curr, tk_final_curr = build_sku_level_views(
            df_pick_tk, df_put_tk
        )

        # ======================================================================
        # UPDATE METRIK & STATE REAKTIF
        # ======================================================================
        self.ppa_nt_detail_cnt.set(len(df_nt_detail))
        self.ppa_nt_unique_bin.set(len(df_nt_list))
        self.ppa_nt_final_bin.set(len(df_nt_final))

        self.ppa_nt_sku_detail_cnt.set(len(df_nt_sku_detail))
        self.ppa_nt_sku_unique_cnt.set(len(df_nt_sku_list))
        self.ppa_nt_sku_final_cnt.set(len(df_nt_sku_final))
        self.ppa_nt_sku_list_curr_qty.set(nt_sku_list_curr)
        self.ppa_nt_sku_final_curr_qty.set(nt_sku_final_curr)

        self.ppa_tk_detail_cnt.set(len(df_tk_detail))
        self.ppa_tk_unique_cnt.set(len(df_tk_list))
        self.ppa_tk_final_cnt.set(len(df_tk_final))
        self.ppa_tk_list_curr_qty.set(tk_list_curr)
        self.ppa_tk_final_curr_qty.set(tk_final_curr)

        self._raw_df_ppa_nt_detail = df_nt_detail
        self._raw_df_ppa_nt_list = df_nt_list
        self._raw_df_ppa_nt_final = df_nt_final

        self._raw_df_ppa_nt_sku_detail = df_nt_sku_detail
        self._raw_df_ppa_nt_sku_list = df_nt_sku_list
        self._raw_df_ppa_nt_sku_final = df_nt_sku_final

        self._raw_df_ppa_tk_detail = df_tk_detail
        self._raw_df_ppa_tk_list = df_tk_list
        self._raw_df_ppa_tk_final = df_tk_final

        self.df_ppa_nt_detail_headers.set(df_nt_detail.columns.tolist())
        self.df_ppa_nt_detail_rows.set(df_nt_detail.fillna("").astype(str).values.tolist() if not df_nt_detail.empty else [])

        self.df_ppa_nt_list_headers.set(df_nt_list.columns.tolist())
        self.df_ppa_nt_list_rows.set(df_nt_list.fillna("").astype(str).values.tolist() if not df_nt_list.empty else [])

        self.df_ppa_nt_final_headers.set(df_nt_final.columns.tolist())
        self.df_ppa_nt_final_rows.set(df_nt_final.fillna("").astype(str).values.tolist() if not df_nt_final.empty else [])

        self.df_ppa_nt_sku_detail_headers.set(df_nt_sku_detail.columns.tolist())
        self.df_ppa_nt_sku_detail_rows.set(df_nt_sku_detail.fillna("").astype(str).values.tolist() if not df_nt_sku_detail.empty else [])

        self.df_ppa_nt_sku_list_headers.set(df_nt_sku_list.columns.tolist())
        self.df_ppa_nt_sku_list_rows.set(df_nt_sku_list.fillna("").astype(str).values.tolist() if not df_nt_sku_list.empty else [])

        self.df_ppa_nt_sku_final_headers.set(df_nt_sku_final.columns.tolist())
        self.df_ppa_nt_sku_final_rows.set(df_nt_sku_final.fillna("").astype(str).values.tolist() if not df_nt_sku_final.empty else [])

        self.df_ppa_tk_detail_headers.set(df_tk_detail.columns.tolist())
        self.df_ppa_tk_detail_rows.set(df_tk_detail.fillna("").astype(str).values.tolist() if not df_tk_detail.empty else [])

        self.df_ppa_tk_list_headers.set(df_tk_list.columns.tolist())
        self.df_ppa_tk_list_rows.set(df_tk_list.fillna("").astype(str).values.tolist() if not df_tk_list.empty else [])

        self.df_ppa_tk_final_headers.set(df_tk_final.columns.tolist())
        self.df_ppa_tk_final_rows.set(df_tk_final.fillna("").astype(str).values.tolist() if not df_tk_final.empty else [])

        self.ppa_processed.set(True)

    def update_pil_real_found(self, level_name: str, row_key: str, real_val_str: str):
        lvl = str(level_name).strip().upper()
        val_clean = str(real_val_str or "").strip()

        if val_clean == "":
            self._pil_real_found_map.pop((lvl, row_key), None)
        else:
            self._pil_real_found_map[(lvl, row_key)] = safe_int(val_clean, 0)

        if lvl == "SKU":
            dfs = [self._raw_df_ppa_sku_upicking, self._raw_df_ppa_sku_uputaway, self._raw_df_ppa_sku_final]
            soh_col = "SOH (STOCK ON HAND)"
            make_key = lambda r: f"{r['BIN']}|{r['SKU']}"
        else:
            dfs = [self._raw_df_ppa_upicking, self._raw_df_ppa_uputaway, self._raw_df_ppa_final]
            soh_col = "SOH (TOTAL BIN)"
            make_key = lambda r: f"{r['BIN']}"

        for df_t in dfs:
            if df_t is None or df_t.empty or "REAL DITEMUKAN" not in df_t.columns:
                continue
            for idx, r in df_t.iterrows():
                if make_key(r) == row_key:
                    if val_clean == "":
                        df_t.at[idx, "REAL DITEMUKAN"] = ""
                        df_t.at[idx, "SELISIH"] = "-"
                    else:
                        r_int = safe_int(val_clean, 0)
                        s_int = safe_int(r[soh_col], 0)
                        df_t.at[idx, "REAL DITEMUKAN"] = str(r_int)
                        df_t.at[idx, "SELISIH"] = str(r_int - s_int)
    def process_pil_sync_to_data_scan(self, file_info, file_stock_info=None):
        """
        1. Konversi file Physical Inventory (REAL DITEMUKAN) -> format Data Scan (BIN | SKU | QTY SCAN).
        2. Jika File Data Stock ikut diupload -> filter Data Stock hanya untuk pasangan (BIN, SKU)
           yang ada di file Physical Inventory (kolom asli Data Stock dipertahankan 100%).
        """
        try:
            import re

            if not file_info:
                return False, "Upload file hasil Physical Inventory terlebih dahulu!"

            self.pil_sync_stock_done.set(False)
            self.pil_sync_stock_rows_cnt.set(0)
            self.pil_sync_stock_qty.set(0)
            self.df_pil_sync_stock_headers.set([])
            self.df_pil_sync_stock_rows.set([])
            self._raw_df_pil_sync_stock = pd.DataFrame()

            path = file_info[0]["datapath"]
            fname = file_info[0]["name"]
            fname_low = fname.lower()

            sheets_dict = {}
            if fname_low.endswith((".xlsx", ".xls", ".xlsm")):
                try:
                    xl = pd.ExcelFile(path, engine="openpyxl")
                    for s_name in xl.sheet_names:
                        sheets_dict[s_name] = pd.read_excel(xl, sheet_name=s_name, dtype=str)
                except Exception:
                    xl = pd.ExcelFile(path)
                    for s_name in xl.sheet_names:
                        sheets_dict[s_name] = pd.read_excel(xl, sheet_name=s_name, dtype=str)
            else:
                try:
                    df_csv = pd.read_csv(path, sep=None, engine="python", dtype=str)
                except Exception:
                    try:
                        df_csv = pd.read_csv(path, sep=";", dtype=str)
                    except Exception:
                        df_csv = pd.read_csv(path, dtype=str)
                sheets_dict["CSV_DATA"] = df_csv

            if not sheets_dict:
                return False, "File yang diupload kosong atau tidak dapat dibaca!"

            def clean_bin_s(val) -> str:
                if pd.isna(val) or val is None:
                    return ""
                s = str(val).replace("[", "").replace("]", "").strip().upper()
                return "" if s in ("NAN", "NONE", "-", "BIN", "") else s

            def clean_sku_s(val) -> str:
                if pd.isna(val) or val is None:
                    return ""
                s = str(val).strip().upper()
                if s.endswith(".0") and s[:-2].replace(".", "", 1).isdigit():
                    s = s[:-2]
                return "" if s in ("NAN", "NONE", "-", "SKU", "") else s

            def get_sku_match_key(val) -> str:
                s_work = clean_sku_s(val)
                if not s_work:
                    return ""
                if s_work.startswith("SPE"):
                    s_work = s_work[3:].strip()
                if re.match(r"^\d+(\.\d+)?$", s_work):
                    if "." in s_work:
                        depan, belakang = s_work.split(".", 1)
                        depan_clean = depan.lstrip("0")
                        return f"{depan_clean if depan_clean != '' else '0'}.{belakang}"
                    s_clean = s_work.lstrip("0")
                    return s_clean if s_clean != "" else "0"
                return s_work

            def find_col_name(df_target: pd.DataFrame, exact_list: list, contains_list: list):
                col_map = {str(c).strip().upper(): c for c in df_target.columns}
                for ex in exact_list:
                    if ex.upper() in col_map:
                        return col_map[ex.upper()]
                for kw in contains_list:
                    for c_up, orig_c in col_map.items():
                        if kw.upper() in c_up:
                            return orig_c
                return None

            def sheet_priority(name: str):
                u = name.upper()
                if "LIST_BY_SKU" in u or "UNIQUE_PICKING_PUTAWAY" in u or "ALL_UNIQUE" in u:
                    return (0, u)
                if "FINAL" in u:
                    return (1, u)
                if "PICKING" in u and "DETAIL" not in u:
                    return (2, u)
                if "PUTAWAY" in u and "DETAIL" not in u:
                    return (3, u)
                return (4, u)

            has_any_sku_col = False
            has_any_qty_col = False
            final_map = {}       # {(BIN, SKU): int_qty}
            sheets_used = []

            for s_name in sorted(sheets_dict.keys(), key=sheet_priority):
                df_sh = sheets_dict[s_name]
                if df_sh is None or df_sh.empty:
                    continue

                col_bin = find_col_name(df_sh, ["BIN", "BIN LOCATION", "LOKASI"], ["BIN"])
                col_sku = find_col_name(df_sh, ["SKU", "BARCODE", "ITEM CODE"], ["SKU", "BARCODE"])
                col_qty = find_col_name(
                    df_sh,
                    ["REAL DITEMUKAN", "QTY SCAN", "QTY_SCAN", "PHYSICAL COUNT", "QTY SO", "QTY_SO"],
                    ["REAL DITEMUKAN", "REAL FOUND", "QTY SCAN", "QTY_SCAN", "PHYSICAL COUNT", "QTY SO"]
                )

                if col_sku is not None:
                    has_any_sku_col = True
                if col_qty is not None:
                    has_any_qty_col = True

                if col_bin is None or col_sku is None or col_qty is None:
                    continue

                sheet_pair_sum = {}
                for b_raw, s_raw, q_raw in zip(df_sh[col_bin], df_sh[col_sku], df_sh[col_qty]):
                    b_val = clean_bin_s(b_raw)
                    s_val = clean_sku_s(s_raw)
                    if not b_val or not s_val:
                        continue

                    if pd.isna(q_raw) or q_raw is None:
                        continue
                    q_str = str(q_raw).strip().replace(",", ".")
                    if q_str == "" or q_str.upper() in ("NAN", "NONE", "-"):
                        continue

                    q_num = pd.to_numeric(q_str, errors="coerce")
                    if pd.isna(q_num) or q_num < 0:
                        continue

                    q_int = int(round(float(q_num)))
                    pair = (b_val, s_val)
                    sheet_pair_sum[pair] = sheet_pair_sum.get(pair, 0) + q_int

                if sheet_pair_sum:
                    sheets_used.append(s_name)
                    for pair, q_val in sheet_pair_sum.items():
                        if pair not in final_map:
                            final_map[pair] = q_val

            if not has_any_sku_col:
                return False, "File yang diupload tidak memiliki kolom 'SKU' (Format BIN Level). Gunakan file hasil SKU LEVEL atau Non Audit yang memiliki kolom BIN, SKU, dan REAL DITEMUKAN."

            if not has_any_qty_col:
                return False, "Kolom 'REAL DITEMUKAN' (atau 'QTY SCAN') tidak ditemukan pada file yang diupload!"

            if not final_map:
                return False, "Kolom 'REAL DITEMUKAN' masih kosong semua atau tidak ada angka valid! Isi hasil hitung fisik di Excel terlebih dahulu sebelum Sync to Data Scan Model."

            rows_out = [
                {"BIN": b, "SKU": s, "QTY SCAN": int(q)}
                for (b, s), q in sorted(final_map.items(), key=lambda x: (x[0][0], x[0][1]))
            ]
            df_out = pd.DataFrame(rows_out, columns=["BIN", "SKU", "QTY SCAN"])

            self.pil_sync_total_bin.set(int(df_out["BIN"].nunique()))
            self.pil_sync_total_sku.set(int(df_out["SKU"].nunique()))
            self.pil_sync_total_qty.set(int(df_out["QTY SCAN"].sum()))
            self.pil_sync_source_info.set(f"{fname} • Sheet diproses: {', '.join(sheets_used)}")

            self._raw_df_pil_sync_scan = df_out.copy()
            self.df_pil_sync_scan_headers.set(["BIN", "SKU", "QTY SCAN"])
            self.df_pil_sync_scan_rows.set(df_out.fillna("").astype(str).values.tolist())
            self.pil_sync_scan_done.set(True)

            # --- FILTER DATA STOCK BERDASARKAN PASANGAN (BIN, SKU) PHYSICAL INVENTORY ---
            stock_msg = ""
            if file_stock_info and len(file_stock_info) > 0:
                df_stk_raw = load_data_from_info(file_stock_info)
                if df_stk_raw is None or df_stk_raw.empty:
                    return False, "File Data Stock yang diupload kosong!"
                if df_stk_raw.shape[1] < 3:
                    return False, f"File Data Stock kurang dari 3 kolom (terdeteksi {df_stk_raw.shape[1]} kolom)!"

                df_stk_raw = df_stk_raw.loc[:, ~df_stk_raw.columns.duplicated()].copy()

                col_stk_bin = find_col_name(df_stk_raw, ["BIN", "BIN_CODE", "LOKASI", "BIN LOCATION"], ["BIN"])
                if col_stk_bin is None:
                    col_stk_bin = df_stk_raw.columns[1] if df_stk_raw.shape[1] > 1 else df_stk_raw.columns[0]

                col_stk_sku = find_col_name(df_stk_raw, ["SKU", "BARCODE", "PS_BARCODE", "ITEM CODE"], ["SKU", "BARCODE"])
                if col_stk_sku is None:
                    col_stk_sku = df_stk_raw.columns[2] if df_stk_raw.shape[1] > 2 else df_stk_raw.columns[0]

                col_stk_qty = find_col_name(
                    df_stk_raw,
                    ["QTY SYSTEM", "QTY_SYSTEM", "QTY SYS", "SYSTEM QTY", "STOK SYSTEM"],
                    ["QTY SYSTEM", "QTY SYS", "QTY"]
                )
                if col_stk_qty is None and df_stk_raw.shape[1] > 9:
                    col_stk_qty = df_stk_raw.columns[9]

                pil_exact_pairs = set(final_map.keys())
                pil_norm_pairs = {(b, get_sku_match_key(s)) for (b, s) in final_map.keys()}

                b_stk_ser = df_stk_raw[col_stk_bin].apply(clean_bin_s)
                s_stk_ser = df_stk_raw[col_stk_sku].apply(clean_sku_s)

                mask_match = [
                    ((b, s) in pil_exact_pairs) or ((b, get_sku_match_key(s)) in pil_norm_pairs)
                    for b, s in zip(b_stk_ser, s_stk_ser)
                ]
                df_stk_filtered = df_stk_raw[mask_match].copy().reset_index(drop=True)

                tot_stk_qty = (
                    int(pd.to_numeric(df_stk_filtered[col_stk_qty], errors="coerce").fillna(0).sum())
                    if (col_stk_qty is not None and not df_stk_filtered.empty) else 0
                )

                self._raw_df_pil_sync_stock = df_stk_filtered.copy()
                self.pil_sync_stock_rows_cnt.set(len(df_stk_filtered))
                self.pil_sync_stock_qty.set(tot_stk_qty)
                self.df_pil_sync_stock_headers.set(df_stk_filtered.columns.tolist())
                self.df_pil_sync_stock_rows.set(
                    df_stk_filtered.head(300).fillna("").astype(str).values.tolist() if not df_stk_filtered.empty else []
                )
                self.pil_sync_stock_done.set(True)
                stock_msg = f" | Stock System terfilter: {len(df_stk_filtered):,} baris ({tot_stk_qty:,} PCS)"

            return True, f"Berhasil Sync to Data Scan Model! ({len(df_out):,} baris, {int(df_out['QTY SCAN'].sum()):,} PCS{stock_msg})"
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Gagal memproses Sync to Data Scan Model: {e}"

# ==========================================================================
    # CYCLE COUNT ANALYZER - STEP 1 (SANITIZED & ANTI-CORRUPT)
    # ==========================================================================
    # ==========================================================================
    # CYCLE COUNT ANALYZER - STEP 1 (SANITIZED & ANTI-CORRUPT)
    # ==========================================================================
    def run_cca_step1(self, f_scan, f_stock, sub_sel, brand_sel, bin_sys_sel):
        try:
            import re
            import numpy as np
            import pandas as pd

            ILLEGAL_CHAR_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')

            def sanitize_df(d):
                if d is None or not isinstance(d, pd.DataFrame) or d.empty:
                    return pd.DataFrame()
                d_clean = d.loc[:, ~d.columns.duplicated()].copy()
                for col in d_clean.columns:
                    if d_clean[col].dtype == object or pd.api.types.is_string_dtype(d_clean[col]):
                        d_clean[col] = d_clean[col].astype(str).str.replace(ILLEGAL_CHAR_RE, '', regex=True)
                return d_clean

            self.cca_step2_done.set(False)
            self.cca_step3_done.set(False)
            self.cca_step4_done.set(False)
            self.cca_step5_done.set(False)
            self.cca_step6_done.set(False)
            self._cca_run_timestamp = pd.Timestamp.now(tz='Asia/Jakarta')
            self._cca_sby_root_cause_cache = None

            df_s_raw = load_data_from_info(f_scan)
            df_t_raw = load_data_from_info(f_stock)

            if df_s_raw is None or df_s_raw.empty or df_t_raw is None or df_t_raw.empty:
                return False, "File Data Scan dan Stock System tidak boleh kosong!"

            def clean_text_series(series):
                return series.fillna('').astype(str).str.strip().str.upper().str.replace(r'\.0$', '', regex=True)

            # [BARU] Helper untuk menyamakan SPE1010120 <-> 1010120 & nol di depan
            def get_sku_match_key(s):
                s_work = str(s).strip().upper()
                if s_work.endswith('.0') and s_work[:-2].replace('.', '', 1).isdigit():
                    s_work = s_work[:-2]
                if s_work in ('', 'NAN', 'NONE'):
                    return ''
                if s_work.startswith("SPE"):
                    s_work = s_work[3:].strip()
                if re.match(r'^\d+(\.\d+)?$', s_work):
                    if '.' in s_work:
                        depan, belakang = s_work.split('.', 1)
                        depan_clean = depan.lstrip('0')
                        return f"{depan_clean if depan_clean != '' else '0'}.{belakang}"
                    else:
                        s_clean = s_work.lstrip('0')
                        return s_clean if s_clean != "" else "0"
                return s_work

            # 🌟 EKSTRAK MAPPING ITEM NAME DARI KOLOM E (INDEX 4) DARI FILE ASLI SEBELUM DROP!
            map_dict = {}
            col_sku_raw = df_t_raw.columns[2] if df_t_raw.shape[1] > 2 else df_t_raw.columns[0]
            
            # Cari kolom ITEM NAME berdasarkan nama header atau index 4 (Kolom E)
            col_item_raw = None
            for c in df_t_raw.columns:
                if any(k in str(c).strip().upper() for k in ['ITEM NAME', 'ARTIKEL', 'NAMA BARANG', 'DESCRIPTION']):
                    col_item_raw = c
                    break
            if col_item_raw is None and df_t_raw.shape[1] > 4:
                col_item_raw = df_t_raw.columns[4]

            if col_item_raw is not None:
                s_vals = clean_text_series(df_t_raw[col_sku_raw])
                n_vals = df_t_raw[col_item_raw].fillna('-').astype(str).str.strip()
                map_df = pd.DataFrame({'SKU': s_vals, 'NAME': n_vals}).drop_duplicates('SKU')
                map_dict = dict(zip(map_df['SKU'], map_df['NAME']))

            # 1. [DIPINDAH KE ATAS] Bersihkan Kolom Overlap & Stock System DULU sebagai acuan SKU
            dt = df_t_raw.copy()
            overlap_cols = [c for c in dt.columns if str(c).strip().upper() in ['QTY SO', 'QTY_SO', 'DIFF', 'NOTE']]
            if overlap_cols:
                dt = dt.drop(columns=overlap_cols, errors='ignore')

            col_b = dt.columns[1] if dt.shape[1] > 1 else dt.columns[0]
            col_s = dt.columns[2] if dt.shape[1] > 2 else dt.columns[0]

            col_q_sys = None
            for col in dt.columns:
                c_clean = str(col).strip().upper()
                if any(k in c_clean for k in ['QTY SYSTEM', 'QTY SYS', 'SYSTEM QTY', 'STOK SYSTEM']):
                    col_q_sys = col
                    break
            if col_q_sys is None:
                col_q_sys = dt.columns[9] if dt.shape[1] > 9 else dt.columns[-1]

            if sub_sel and len(sub_sel) > 0 and dt.shape[1] > 6:
                subs_upper = [x.upper().strip() for x in sub_sel]
                dt = dt[dt.iloc[:, 6].astype(str).str.strip().str.upper().isin(subs_upper)]

            if brand_sel and len(brand_sel) > 0 and dt.shape[1] > 3:
                brands_upper = [x.upper().strip() for x in brand_sel]
                dt = dt[dt.iloc[:, 3].astype(str).str.strip().str.upper().isin(brands_upper)]

            if bin_sys_sel and len(bin_sys_sel) > 0 and dt.shape[1] > 1:
                pattern_bin = "|".join([re.escape(c.upper().strip()) for c in bin_sys_sel])
                dt = dt[dt.iloc[:, 1].astype(str).str.strip().str.upper().str.contains(pattern_bin, na=False)]

            dt['BIN_CLEAN'] = clean_text_series(dt[col_b])
            dt['SKU_CLEAN'] = clean_text_series(dt[col_s])
            dt['QTY_SYS_NUM'] = pd.to_numeric(dt[col_q_sys], errors='coerce').fillna(0)

            # [BARU] Kamus penyelarasan SKU Data Scan -> Stock System
            system_skus_set = set(dt['SKU_CLEAN'].unique())
            base_to_system_sku = {}
            for s_sys in system_skus_set:
                if s_sys and s_sys != 'NAN':
                    k = get_sku_match_key(s_sys)
                    if k and k not in base_to_system_sku:
                        base_to_system_sku[k] = s_sys

            def align_scan_sku_to_stock(scan_sku):
                if scan_sku in system_skus_set:
                    return scan_sku
                base_k = get_sku_match_key(scan_sku)
                if base_k in base_to_system_sku:
                    return base_to_system_sku[base_k]
                return scan_sku

            # 2. Bersihkan Data Scan & selaraskan SKU-nya ke Stock System
            b_scan = clean_text_series(df_s_raw.iloc[:, 0])
            s_scan = clean_text_series(df_s_raw.iloc[:, 1]).apply(align_scan_sku_to_stock)
            q_scan = pd.to_numeric(df_s_raw.iloc[:, 2], errors='coerce').fillna(0)

            ds = pd.DataFrame({'BIN': b_scan, 'SKU': s_scan, 'QTY_SCAN': q_scan})
            ds = ds[(ds['SKU'] != '') & (ds['SKU'] != 'NAN') & (ds['BIN'] != '')]
            ds_grouped = ds.groupby(['BIN', 'SKU'], as_index=False)['QTY_SCAN'].sum()

            self._cca_scanned_bins = sorted(list(ds['BIN'].dropna().unique()))

            dt_agg = dt.groupby(['BIN_CLEAN', 'SKU_CLEAN'], as_index=False)['QTY_SYS_NUM'].sum()
            dt_agg.columns = ['BIN', 'SKU', 'QTY_SYSTEM']

            res_scan = ds_grouped.merge(dt_agg, on=['BIN', 'SKU'], how='left')
            res_scan['QTY_SYSTEM'] = res_scan['QTY_SYSTEM'].fillna(0)
            res_scan['DIFF'] = res_scan['QTY_SCAN'] - res_scan['QTY_SYSTEM']
            res_scan['NOTE'] = np.where(
                (res_scan['DIFF'] > 0) & (res_scan['QTY_SYSTEM'] < 0), "STOCK MINUS",
                np.where(res_scan['DIFF'] > 0, "REAL +",
                np.where(res_scan['DIFF'] < 0, "SYSTEM +", "OK"))
            )

            ds_g = ds_grouped.copy()
            ds_g.columns = ['BIN_SCAN', 'SKU_SCAN', 'QTY_TOTAL_SCAN']

            dt_merged = dt.merge(ds_g, left_on=['BIN_CLEAN', 'SKU_CLEAN'], right_on=['BIN_SCAN', 'SKU_SCAN'], how='left')
            dt_merged['QTY SO'] = dt_merged['QTY_TOTAL_SCAN'].fillna(0)
            dt_merged['DIFF'] = dt_merged['QTY_SYS_NUM'] - dt_merged['QTY SO']
            dt_merged['NOTE'] = np.where(
                (dt_merged['DIFF'] < 0) & (dt_merged['QTY_SYS_NUM'] < 0), "STOCK MINUS",
                np.where(dt_merged['DIFF'] > 0, "SYSTEM +",
                np.where(dt_merged['DIFF'] < 0, "REAL +", "OK"))
            )

            cols_drop = ['BIN_CLEAN', 'SKU_CLEAN', 'QTY_SYS_NUM', 'BIN_SCAN', 'SKU_SCAN', 'QTY_TOTAL_SCAN']
            res_stock = dt_merged.drop(columns=[c for c in cols_drop if c in dt_merged.columns], errors='ignore')

            # 🌟 Pasang nama artikel dari Kolom E yang sah
            res_scan['ITEM NAME'] = res_scan['SKU'].map(map_dict).fillna("-")
            sku_col_stock = res_stock.columns[2] if res_stock.shape[1] > 2 else res_stock.columns[0]
            res_stock['ITEM NAME'] = res_stock[sku_col_stock].astype(str).str.strip().str.upper().str.replace(r'\.0$', '', regex=True).map(map_dict).fillna("-")

            # 🌟 Ambil juga Data Stock bernilai minus (< 0) yang TIDAK ada di Data Scan (QTY_SCAN = 0)
            unscanned_minus = dt_agg.merge(ds_grouped[['BIN', 'SKU']].drop_duplicates(), on=['BIN', 'SKU'], how='left', indicator=True)
            unscanned_minus = unscanned_minus[(unscanned_minus['_merge'] == 'left_only') & (unscanned_minus['QTY_SYSTEM'] < 0)].drop(columns=['_merge']).copy()
            if not unscanned_minus.empty:
                unscanned_minus['QTY_SCAN'] = 0.0
                unscanned_minus['DIFF'] = unscanned_minus['QTY_SCAN'] - unscanned_minus['QTY_SYSTEM']
                unscanned_minus['NOTE'] = "STOCK MINUS"
                unscanned_minus['ITEM NAME'] = unscanned_minus['SKU'].map(map_dict).fillna("-")
                unscanned_minus = unscanned_minus[['BIN', 'SKU', 'QTY_SCAN', 'QTY_SYSTEM', 'DIFF', 'NOTE', 'ITEM NAME']]

            res_scan = sanitize_df(res_scan)
            res_stock = sanitize_df(res_stock)

            real_plus = res_scan[res_scan['NOTE'].isin(["REAL +", "STOCK MINUS"])].copy()
            if not unscanned_minus.empty:
                real_plus = sanitize_df(pd.concat([real_plus, unscanned_minus], ignore_index=True))
            system_plus = res_stock[res_stock['NOTE'] == "SYSTEM +"].copy()

            self.cca_qty_real_plus.set(int(real_plus['DIFF'].sum()) if not real_plus.empty else 0)
            self.cca_qty_sys_plus.set(int(system_plus['DIFF'].sum()) if not system_plus.empty else 0)

            self._raw_df_cca_scan = res_scan.copy()
            self._raw_df_cca_stock = res_stock.copy()
            self._raw_df_cca_real_plus = real_plus.copy()
            self._raw_df_cca_sys_plus = system_plus.copy()
            self._cca_map_dict = map_dict

            self.df_cca_scan_headers.set(res_scan.columns.tolist())
            self.df_cca_scan_rows.set(res_scan.head(300).fillna("").astype(str).values.tolist())
            self.df_cca_stock_headers.set(res_stock.columns.tolist())
            self.df_cca_stock_rows.set(res_stock.head(300).fillna("").astype(str).values.tolist())
            self.df_cca_real_headers.set(real_plus.columns.tolist())
            self.df_cca_real_rows.set(real_plus.head(300).fillna("").astype(str).values.tolist())
            self.df_cca_sys_headers.set(system_plus.columns.tolist())
            self.df_cca_sys_rows.set(system_plus.head(300).fillna("").astype(str).values.tolist())

            self.cca_step1_done.set(True)
            self.update_cca_master_file("Step 1 (Scan & Stock)")
            return True, "Compare Step 1 Berhasil!"
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Gagal Compare Step 1: {str(e)}"

    # ==========================================================================
    # CYCLE COUNT ANALYZER - STEP 2: ALLOCATION (SUPER FAST & ANTI-CRASH)
    # ==========================================================================
    def run_cca_step2(self, f_bin_cov, selected_bin_cov):
        try:
            self._cca_sby_root_cause_cache = None
            if not self.cca_step1_done():
                return False, "Jalankan Step 1 terlebih dahulu!"

            df_cov_raw = load_data_from_info(f_bin_cov)
            if df_cov_raw is None or df_cov_raw.empty:
                return False, "File BIN Coverage tidak boleh kosong!"

            # 1. Filter BIN Coverage Cepat
            import re
            col_b_idx = 1
            col_s_idx = 2
            col_q_idx = 9 if df_cov_raw.shape[1] > 9 else (df_cov_raw.shape[1] - 1)

            if selected_bin_cov and len(selected_bin_cov) > 0:
                pattern = "|".join([re.escape(str(b).strip().upper()) for b in selected_bin_cov])
                mask = df_cov_raw.iloc[:, col_b_idx].astype(str).str.strip().str.upper().str.contains(pattern, na=False)
                df_cov = df_cov_raw[mask].copy()
            else:
                df_cov = df_cov_raw.copy()

            def get_bin_tier(bin_name):
                b = str(bin_name).strip().upper()
                if "KARANTINA" in b: return 1
                elif "STAG" in b: return 2
                return 3

            # 2. Pool Stok System + (Instan tanpa iterrows)
            system_by_sku = {}
            if not self._raw_df_cca_sys_plus.empty:
                df_sys_p = self._raw_df_cca_sys_plus[self._raw_df_cca_sys_plus['DIFF'] > 0]
                for row in df_sys_p.itertuples(index=False):
                    b = str(getattr(row, 'BIN', '')).strip().upper()
                    s = str(getattr(row, 'SKU', '')).strip().upper()
                    q = float(getattr(row, 'DIFF', 0))
                    if s not in system_by_sku: system_by_sku[s] = {}
                    system_by_sku[s][b] = system_by_sku[s].get(b, 0) + q

            # 3. Pool Stok BIN Coverage Cepat via GroupBy (0.05 detik vs 30 detik iterrows)
            s_bin_cov = df_cov.iloc[:, col_b_idx].astype(str).str.strip().str.upper()
            s_sku_cov = df_cov.iloc[:, col_s_idx].astype(str).str.strip().str.upper()
            s_qty_cov = pd.to_numeric(df_cov.iloc[:, col_q_idx], errors='coerce').fillna(0)

            mask_pos = s_qty_cov > 0
            df_cov_clean = pd.DataFrame({
                'BIN': s_bin_cov[mask_pos],
                'SKU': s_sku_cov[mask_pos],
                'QTY': s_qty_cov[mask_pos]
            })

            coverage_by_sku = {}
            if not df_cov_clean.empty:
                cov_grouped = df_cov_clean.groupby(['SKU', 'BIN'])['QTY'].sum()
                for (s_val, b_val), val in cov_grouped.items():
                    if s_val not in coverage_by_sku: coverage_by_sku[s_val] = {}
                    coverage_by_sku[s_val][b_val] = val

            new_rows = []
            df_sys_updated = self._raw_df_cca_sys_plus.copy() if not self._raw_df_cca_sys_plus.empty else pd.DataFrame(columns=['BIN', 'SKU', 'DIFF', 'ITEM NAME'])
            sys_reduction = {}

            # 4. Alokasi Stok Berdasarkan Prioritas (REAL + dulu, STOCK MINUS di akhir)
            if not self._raw_df_cca_real_plus.empty:
                normal_real = self._raw_df_cca_real_plus[self._raw_df_cca_real_plus['NOTE'] == "REAL +"].copy()
                minus_real = self._raw_df_cca_real_plus[self._raw_df_cca_real_plus['NOTE'] == "STOCK MINUS"].copy()
                ordered_real = pd.concat([normal_real, minus_real], ignore_index=True)
                real_records = ordered_real.to_dict(orient='records')
                for row in real_records:
                    sku = str(row['SKU']).strip().upper()
                    diff_needed = float(row.get('DIFF', 0))
                    if diff_needed <= 0:
                        r_copy = dict(row)
                        r_copy.update({'BIN ALOKASI': '', 'QTY ALLOCATION': 0, 'STATUS': 'NO DIFF'})
                        new_rows.append(r_copy)
                        continue

                    remaining = diff_needed

                    # Prioritas 1: System +
                    if sku in system_by_sku:
                        sorted_sys_bins = sorted(system_by_sku[sku].keys(), key=lambda b: (get_bin_tier(b), b))
                        for bin_src in sorted_sys_bins:
                            qty_avail = system_by_sku[sku][bin_src]
                            if remaining <= 0: break
                            if qty_avail > 0:
                                alloc = min(qty_avail, remaining)
                                r_alloc = dict(row)
                                r_alloc.update({
                                    'BIN ALOKASI': bin_src,
                                    'QTY ALLOCATION': alloc,
                                    'STATUS': 'FULL ALLOCATION' if alloc == remaining else 'PARTIAL ALLOCATION'
                                })
                                new_rows.append(r_alloc)
                                system_by_sku[sku][bin_src] -= alloc
                                key_pair = f"{bin_src}|{sku}"
                                sys_reduction[key_pair] = sys_reduction.get(key_pair, 0) + alloc
                                remaining -= alloc

                    # Prioritas 2, 3, 4: BIN Coverage (Karantina -> Staging -> Lainnya)
                    if remaining > 0 and sku in coverage_by_sku:
                        sorted_cov_bins = sorted(coverage_by_sku[sku].keys(), key=lambda b: (get_bin_tier(b), b))
                        for bin_src in sorted_cov_bins:
                            qty_avail = coverage_by_sku[sku][bin_src]
                            if remaining <= 0: break
                            if qty_avail > 0:
                                alloc = min(qty_avail, remaining)
                                r_alloc = dict(row)
                                r_alloc.update({
                                    'BIN ALOKASI': bin_src,
                                    'QTY ALLOCATION': alloc,
                                    'STATUS': 'FULL ALLOCATION' if alloc == remaining else 'PARTIAL ALLOCATION'
                                })
                                new_rows.append(r_alloc)
                                coverage_by_sku[sku][bin_src] -= alloc
                                remaining -= alloc

                    if remaining > 0:
                        r_no = dict(row)
                        r_no.update({'DIFF': remaining, 'BIN ALOKASI': '', 'QTY ALLOCATION': 0, 'STATUS': 'NO ALLOCATION'})
                        new_rows.append(r_no)

            allocated = pd.DataFrame(new_rows) if new_rows else pd.DataFrame(columns=['BIN', 'SKU', 'QTY_SCAN', 'QTY_SYSTEM', 'DIFF', 'NOTE', 'BIN ALOKASI', 'QTY ALLOCATION', 'STATUS'])

            # 5. Update df_sys_updated dalam O(1) Vectorized Mapping (Gantikan loop 30 juta operasi)
            if not df_sys_updated.empty and 'BIN' in df_sys_updated.columns and 'SKU' in df_sys_updated.columns:
                keys_series = df_sys_updated['BIN'].astype(str).str.strip().str.upper() + "|" + df_sys_updated['SKU'].astype(str).str.strip().str.upper()
                deductions = keys_series.map(sys_reduction).fillna(0)
                df_sys_updated['DIFF'] = pd.to_numeric(df_sys_updated['DIFF'], errors='coerce').fillna(0) - deductions

            if 'SKU' in allocated.columns:
                allocated['ITEM NAME'] = allocated['SKU'].map(self._cca_map_dict).fillna("-")

            # 6. Template Setup Real +
            filtered_setup = allocated[allocated['STATUS'].isin(['FULL ALLOCATION', 'PARTIAL ALLOCATION'])].copy() if not allocated.empty else pd.DataFrame()
            if not filtered_setup.empty:
                filtered_setup['BIN AWAL'] = filtered_setup['BIN ALOKASI']
                filtered_setup['BIN TUJUAN'] = filtered_setup['BIN']
                filtered_setup['QUANTITY'] = filtered_setup['QTY ALLOCATION']
                filtered_setup['NOTES'] = np.where(filtered_setup.get('NOTE', '') == "STOCK MINUS", "STOCK MINUS", "MISS LOCATION")
                df_setup_real = filtered_setup[['BIN AWAL', 'BIN TUJUAN', 'SKU', 'QUANTITY', 'NOTES']].copy()
            else:
                df_setup_real = pd.DataFrame(columns=['BIN AWAL', 'BIN TUJUAN', 'SKU', 'QUANTITY', 'NOTES'])

            # 7. Recon Real + & Recon System +
            filtered_no_alloc = allocated[allocated['STATUS'] == "NO ALLOCATION"].copy() if not allocated.empty else pd.DataFrame()
            if not filtered_no_alloc.empty:
                cols_r = [c for c in ['BIN', 'SKU', 'ITEM NAME', 'QTY_SCAN', 'QTY_SYSTEM', 'DIFF'] if c in filtered_no_alloc.columns]
                recon_real = filtered_no_alloc[cols_r].copy()
                recon_real['HASIL RECONCILIATION'] = ""
            else:
                recon_real = pd.DataFrame(columns=['BIN', 'SKU', 'ITEM NAME', 'QTY_SCAN', 'QTY_SYSTEM', 'DIFF', 'HASIL RECONCILIATION'])

            if not df_sys_updated.empty and 'DIFF' in df_sys_updated.columns:
                outstanding = df_sys_updated[df_sys_updated['DIFF'] != 0].copy()
                outstanding['HASIL REKONSILIASI'] = ""
            else:
                outstanding = pd.DataFrame(columns=['BIN', 'SKU', 'QTY SYSTEM', 'DIFF', 'HASIL REKONSILIASI'])

            # Simpan RAW Data Utuh 100% untuk Download Excel
            self._raw_df_cca_alloc = allocated.copy()
            self._raw_df_cca_sys_upd = df_sys_updated.copy()
            self._raw_df_cca_setup_real = df_setup_real.copy()
            self._raw_df_cca_rec_real = recon_real.copy()
            self._raw_df_cca_rec_sys = outstanding.copy()

            # 8. Proteksi Payload WebSocket (Batasi preview di layar maks 500 baris agar browser tidak freeze/disconnect)
            self.df_cca_alloc_headers.set(allocated.columns.tolist())
            self.df_cca_alloc_rows.set(allocated.head(500).fillna("").astype(str).values.tolist())
            self.df_cca_sys_upd_headers.set(df_sys_updated.columns.tolist())
            self.df_cca_sys_upd_rows.set(df_sys_updated.head(500).fillna("").astype(str).values.tolist())
            self.df_cca_setup_real_headers.set(df_setup_real.columns.tolist())
            self.df_cca_setup_real_rows.set(df_setup_real.head(500).fillna("").astype(str).values.tolist())
            self.df_cca_rec_real_headers.set(recon_real.columns.tolist())
            self.df_cca_rec_real_rows.set(recon_real.head(500).fillna("").astype(str).values.tolist())
            self.df_cca_rec_sys_headers.set(outstanding.columns.tolist())
            self.df_cca_rec_sys_rows.set(outstanding.head(500).fillna("").astype(str).values.tolist())

            self.cca_step2_done.set(True)
            self.cca_step3_done.set(True)

            if recon_real.empty:
                self.cca_step4_done.set(True)
                self.cca_qty_need_adj.set(0)
                self.cca_sku_need_adj.set(0)
                self._raw_df_cca_adj4 = pd.DataFrame(columns=['BIN', 'SKU', 'ITEM NAME', 'QTY_SCAN', 'QTY_SYSTEM', 'DIFF', 'NEED_ADJ'])
            else:
                self.cca_step4_done.set(False)

            if outstanding.empty:
                self.cca_step5_done.set(True)
                self.cca_qty_karantina.set(0)
                self.cca_sku_karantina.set(0)
                self._raw_df_cca_karantina = pd.DataFrame(columns=['BIN AWAL', 'BIN TUJUAN', 'SKU', 'QUANTITY', 'NOTES'])
            else:
                self.cca_step5_done.set(False)
                # Tambahkan baris ini:
            self.update_cca_master_file("Step 2 & 3 (Alokasi & Recon)")
            self.cca_step2_done.set(True)
            return True, "Allocation Step 2 & Recon Step 3 Selesai!"

        except Exception as e:
            return False, f"Gagal Allocation Step 2: {e}"
            
    # ==========================================================================
    # CCA STEP 4: RECON REAL + DENGAN CEK STOCK ADJ (+) (TANPA FILE INBOUND)
    # ==========================================================================
    def run_cca_step4(self, f_recon_real=None, f_stock_adj=None):
        try:
            # Jika memang tidak ada item yang direkon dari Step 3
            if self._raw_df_cca_rec_real.empty or len(self._raw_df_cca_rec_real) == 0:
                df_empty = pd.DataFrame(columns=['BIN', 'SKU', 'ITEM NAME', 'QTY_SYSTEM', 'QTY_RECON', 'DIFF', 'NEED_ADJ'])
                self.cca_qty_need_adj.set(0)
                self.cca_sku_need_adj.set(0)
                self._raw_df_cca_adj4 = df_empty.copy()
                self._raw_df_cca_res4 = pd.DataFrame()
                self._raw_df_cca_miss4 = pd.DataFrame()
                self.df_cca_adj4_headers.set(df_empty.columns.tolist())
                self.df_cca_adj4_rows.set([])
                self.df_cca_res4_headers.set([])
                self.df_cca_res4_rows.set([])
                self.df_cca_miss4_headers.set([])
                self.df_cca_miss4_rows.set([])
                self.cca_step4_done.set(True)
                return True, "Tidak ada data Real + yang perlu direkonsiliasi (Semua tercover)."

            df_r = load_data_from_info(f_recon_real) if f_recon_real else pd.DataFrame()
            df_s = load_data_from_info(f_stock_adj) if f_stock_adj else pd.DataFrame()

            if df_r.empty or len(df_r) == 0:
                return False, "File Hasil Recon Real + wajib diupload!"

            def clean_series(series):
                return series.fillna('').astype(str).str.strip().str.upper().str.replace(r'\.0$', '', regex=True)

            # MODE A: DUAL UPLOAD (RECON REAL + & CEK STOCK ADJ)
            if not df_s.empty:
                b_s = clean_series(df_s.iloc[:, 1])
                s_s = clean_series(df_s.iloc[:, 2])
                df_s['JOIN_KEY'] = b_s + "|" + s_s

                b_r = clean_series(df_r.iloc[:, 0])
                s_r = clean_series(df_r.iloc[:, 1])
                df_r['JOIN_KEY'] = b_r + "|" + s_r

                # Ambil QTY hasil rekonsiliasi (Kolom index 6 / terakhir)
                q_col_idx = 6 if df_r.shape[1] > 6 else (df_r.shape[1] - 1)
                q_r_val = pd.to_numeric(df_r.iloc[:, q_col_idx], errors='coerce').fillna(0.0)
                mask_r_valid = (b_r != "") & (s_r != "")
                recon_map = dict(zip(df_r.loc[mask_r_valid, 'JOIN_KEY'], q_r_val[mask_r_valid]))

                # Pemetaan ke file Stock Adj
                new_qty_so = df_s['JOIN_KEY'].map(recon_map)
                col_sys_idx = 9 if df_s.shape[1] > 9 else (df_s.shape[1] - 1)
                sys_qty = pd.to_numeric(df_s.iloc[:, col_sys_idx], errors='coerce').fillna(0.0)
                so_clean = new_qty_so.fillna(0.0)

                needed_adj = np.where(sys_qty < 0, np.abs(sys_qty) + so_clean, np.abs(so_clean - sys_qty))
                new_diff = np.where(new_qty_so.notna(), needed_adj, np.nan)

                cols_keep = [i for i in range(len(df_s.columns)) if i not in [10, 11] and df_s.columns[i] != 'JOIN_KEY']
                df_final_stock = df_s.iloc[:, cols_keep].copy()
                df_final_stock.insert(10, "QTY SO", so_clean)
                df_final_stock.insert(11, "DIFF", new_diff)

                # Deteksi Miss Lookup SKU on BIN (Ada di file Recon tapi tidak ada di file Stock Adj)
                matched_keys = set(df_s.loc[new_qty_so.notna(), 'JOIN_KEY'])
                mask_not_matched = ~df_r['JOIN_KEY'].isin(matched_keys)
                if mask_not_matched.any():
                    df_missing = df_r[mask_not_matched].copy()
                    q_rec_cand = pd.to_numeric(df_missing.iloc[:, q_col_idx], errors='coerce').fillna(0.0)
                    q_sys_cand = pd.to_numeric(df_missing.iloc[:, 4], errors='coerce').fillna(0.0) if df_missing.shape[1] > 4 else pd.Series(0.0, index=df_missing.index)
                    val_mask = (q_rec_cand > 0) | (q_sys_cand < 0)
                    df_missing = df_missing[val_mask].copy()
                    df_missing['FINAL_RECON_QTY'] = q_rec_cand[val_mask]
                    df_missing['QTY_SYSTEM'] = q_sys_cand[val_mask]
                else:
                    df_missing = pd.DataFrame(columns=df_r.columns.tolist() + ['FINAL_RECON_QTY', 'QTY_SYSTEM'])

                df_final_stock.drop(columns=['JOIN_KEY'], errors='ignore', inplace=True)
                df_missing.drop(columns=['JOIN_KEY'], errors='ignore', inplace=True)

                # Saring Need Adj (Selisih positif yang wajib di-adjustment)
                mask_adj = (pd.to_numeric(df_final_stock["DIFF"], errors='coerce') > 0) & (pd.to_numeric(df_final_stock["QTY SO"], errors='coerce') > pd.to_numeric(df_final_stock.iloc[:, col_sys_idx], errors='coerce'))
                df_need_adj = df_final_stock[mask_adj].copy()

                tot_need_qty = int(pd.to_numeric(df_need_adj["DIFF"], errors='coerce').sum()) if not df_need_adj.empty else 0
                tot_need_sku = df_need_adj.iloc[:, 2].nunique() if not df_need_adj.empty else 0

                self.cca_qty_need_adj.set(tot_need_qty)
                self.cca_sku_need_adj.set(tot_need_sku)
                self._raw_df_cca_res4 = df_final_stock.copy()
                self._raw_df_cca_adj4 = df_need_adj.copy()
                self._raw_df_cca_miss4 = df_missing.copy()

                self.df_cca_res4_headers.set(df_final_stock.columns.tolist())
                self.df_cca_res4_rows.set(df_final_stock.head(400).fillna("").astype(str).values.tolist())
                self.df_cca_adj4_headers.set(df_need_adj.columns.tolist())
                self.df_cca_adj4_rows.set(df_need_adj.head(400).fillna("").astype(str).values.tolist())
                self.df_cca_miss4_headers.set(df_missing.columns.tolist())
                self.df_cca_miss4_rows.set(df_missing.head(400).fillna("").astype(str).values.tolist())

            # MODE B: SINGLE UPLOAD (FALLBACK JIKA HANYA FILE RECON)
            else:
                q_recon = np.nan_to_num(pd.to_numeric(df_r.iloc[:, 6], errors='coerce').values, nan=0.0)
                q_sys = np.nan_to_num(pd.to_numeric(df_r.iloc[:, 4], errors='coerce').values, nan=0.0)
                diff = q_recon - q_sys
                mask = diff > 0

                df_res = df_r[mask].copy()
                df_res['NEED_ADJ'] = diff[mask]

                self.cca_qty_need_adj.set(int(np.sum(diff[mask])))
                self.cca_sku_need_adj.set(len(df_res))
                self._raw_df_cca_adj4 = df_res.copy()
                self._raw_df_cca_res4 = pd.DataFrame()
                self._raw_df_cca_miss4 = pd.DataFrame()

                self.df_cca_adj4_headers.set(df_res.columns.tolist())
                self.df_cca_adj4_rows.set(df_res.head(400).fillna("").astype(str).values.tolist())
                self.df_cca_res4_headers.set([])
                self.df_cca_res4_rows.set([])
                self.df_cca_miss4_headers.set([])
                self.df_cca_miss4_rows.set([])

            self.cca_step4_done.set(True)
            self.update_cca_master_file("Step 4 (Recon Real+)")
            return True, f"Recon Real + Berhasil Dianalisis! ({self.cca_qty_need_adj()} Qty Need Adj)"
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Gagal Step 4: {e}"

    # ==========================================================================
    # CCA STEP 5: RECON SYSTEM + (HILANGKAN ITEM NAME DI HASIL KARANTINA)
    # ==========================================================================
    def run_cca_step5(self, f_recon_sys=None, f_adj_sys=None):
        try:
            # Jika dari Step 3 memang tidak ada outstanding
            if self._raw_df_cca_rec_sys.empty or len(self._raw_df_cca_rec_sys) == 0:
                df_karantina = pd.DataFrame(columns=['BIN AWAL', 'BIN TUJUAN', 'SKU', 'QUANTITY', 'NOTES'])
                df_check = pd.DataFrame(columns=['BIN', 'SKU', 'ITEM NAME', 'QTY_SYSTEM_J', 'QTY_RECON_N', 'SELISIH'])
                self.cca_qty_karantina.set(0)
                self.cca_sku_karantina.set(0)
                self._raw_df_cca_karantina = df_karantina.copy()
                self._raw_df_cca_check5 = df_check.copy()
                self.df_cca_karantina_headers.set(df_karantina.columns.tolist())
                self.df_cca_karantina_rows.set([])
                self.df_cca_check5_headers.set(df_check.columns.tolist())
                self.df_cca_check5_rows.set([])
                self.cca_step5_done.set(True)
                return True, "Tidak ada data System + yang perlu dikarantina."

            df_outstanding = load_data_from_info(f_recon_sys) if f_recon_sys else pd.DataFrame()
            df_recon_adj = load_data_from_info(f_adj_sys) if f_adj_sys else pd.DataFrame()

            if df_outstanding.empty or len(df_outstanding) == 0:
                df_karantina = pd.DataFrame(columns=['BIN AWAL', 'BIN TUJUAN', 'SKU', 'QUANTITY', 'NOTES'])
                df_check = pd.DataFrame(columns=['BIN', 'SKU', 'ITEM NAME', 'QTY_SYSTEM_J', 'QTY_RECON_N', 'SELISIH'])
                self.cca_qty_karantina.set(0)
                self.cca_sku_karantina.set(0)
                self._raw_df_cca_karantina = df_karantina.copy()
                self._raw_df_cca_check5 = df_check.copy()
                self.df_cca_karantina_headers.set(df_karantina.columns.tolist())
                self.df_cca_karantina_rows.set([])
                self.df_cca_check5_headers.set(df_check.columns.tolist())
                self.df_cca_check5_rows.set([])
                self.cca_step5_done.set(True)
                return True, "File System + Recon kosong / tidak ada selisih."

            def clean_display(x):
                if pd.isna(x) or x is None:
                    return ""
                s = str(x).strip().upper()
                if s.endswith('.0') and s[:-2].replace('.', '', 1).isdigit():
                    s = s[:-2]
                return "" if s in ("NAN", "NONE") else s

            def clean_key(x):
                s = clean_display(x)
                if s.startswith("SPE"):
                    s = s[3:].strip()
                return s

            audit_results, karantina_results = [], []

            # 1. Mode Dual File (Ada File Cek Adjustment Kedua)
            if not df_recon_adj.empty:
                sys_exact_map, sys_key_map = {}, {}
                for _, row in df_recon_adj.iterrows():
                    try:
                        b_s = clean_display(row.iloc[1])
                        s_s = clean_display(row.iloc[2])
                        val_sys = pd.to_numeric(row.iloc[9], errors='coerce')
                        val_sys = val_sys if not pd.isna(val_sys) else 0
                        sys_exact_map[f"{b_s}|{s_s}"] = val_sys
                        sys_key_map[f"{clean_key(b_s)}|{clean_key(s_s)}"] = val_sys
                    except Exception:
                        continue

                recon_exact_map, recon_key_map = {}, {}
                for _, row in df_outstanding.iterrows():
                    try:
                        b_r = clean_display(row.iloc[1])
                        s_r = clean_display(row.iloc[2])
                        val_rec = pd.to_numeric(row.iloc[13], errors='coerce') if df_outstanding.shape[1] > 13 else pd.to_numeric(row.iloc[-1], errors='coerce')
                        val_rec = val_rec if not pd.isna(val_rec) else 0
                        recon_exact_map[f"{b_r}|{s_r}"] = val_rec
                        recon_key_map[f"{clean_key(b_r)}|{clean_key(s_r)}"] = val_rec
                    except Exception:
                        continue

                for _, row in df_outstanding.iterrows():
                    bin_val = clean_display(row.iloc[1])
                    sku_val = clean_display(row.iloc[2])  # <-- SPE tetap utuh
                    exact_k = f"{bin_val}|{sku_val}"
                    norm_k = f"{clean_key(bin_val)}|{clean_key(sku_val)}"

                    q_sys = sys_exact_map.get(exact_k, sys_key_map.get(norm_k, 0))
                    q_rec = recon_exact_map.get(exact_k, recon_key_map.get(norm_k, 0))
                    diff = q_sys - q_rec
                    item_name = self._cca_map_dict.get(sku_val, self._cca_map_dict.get(clean_key(sku_val), "-"))

                    if diff != 0:
                        audit_results.append({
                            'BIN': bin_val, 'SKU': sku_val, 'ITEM NAME': item_name,
                            'QTY_SYSTEM_J': int(q_sys), 'QTY_RECON_N': int(q_rec), 'SELISIH': int(diff)
                        })
                        if diff > 0:
                            karantina_results.append({
                                "BIN AWAL": bin_val, "BIN TUJUAN": "KARANTINA", "SKU": sku_val,
                                "QUANTITY": int(diff), "NOTES": "NOT FOUND"
                            })
            else:
                # 2. Mode Single File
                df_outstanding.columns = df_outstanding.columns.astype(str).str.strip().str.upper()
                for _, row in df_outstanding.iterrows():
                    try:
                        bin_val = clean_display(row.get('BIN'))
                        sku_val = clean_display(row.get('SKU'))  # <-- SPE tetap utuh
                        if not bin_val and not sku_val:
                            continue

                        q_sys_num = pd.to_numeric(row.get('QTY SYSTEM', '0'), errors='coerce') or 0
                        q_rec_num = pd.to_numeric(row.get('HASIL REKONSILIASI', '0'), errors='coerce') or 0
                        diff = q_sys_num - q_rec_num
                        item_name = self._cca_map_dict.get(sku_val, self._cca_map_dict.get(clean_key(sku_val), "-"))

                        if diff != 0:
                            audit_results.append({
                                'BIN': bin_val, 'SKU': sku_val, 'ITEM NAME': item_name,
                                'QTY_SYSTEM_J': int(q_sys_num), 'QTY_RECON_N': int(q_rec_num), 'SELISIH': int(diff)
                            })
                            if diff > 0:
                                karantina_results.append({
                                    "BIN AWAL": bin_val, "BIN TUJUAN": "KARANTINA", "SKU": sku_val,
                                    "QUANTITY": int(abs(diff)), "NOTES": "NOT FOUND"
                                })
                    except Exception:
                        continue

            df_karantina = pd.DataFrame(karantina_results) if karantina_results else pd.DataFrame(columns=['BIN AWAL', 'BIN TUJUAN', 'SKU', 'QUANTITY', 'NOTES'])
            df_check = pd.DataFrame(audit_results) if audit_results else pd.DataFrame(columns=['BIN', 'SKU', 'ITEM NAME', 'QTY_SYSTEM_J', 'QTY_RECON_N', 'SELISIH'])

            self.cca_qty_karantina.set(int(df_karantina['QUANTITY'].sum()) if not df_karantina.empty and 'QUANTITY' in df_karantina.columns else 0)
            self.cca_sku_karantina.set(df_karantina['SKU'].nunique() if not df_karantina.empty and 'SKU' in df_karantina.columns else 0)

            self._raw_df_cca_karantina = df_karantina.copy()
            self._raw_df_cca_check5 = df_check.copy()
            self.df_cca_karantina_headers.set(df_karantina.columns.tolist())
            self.df_cca_karantina_rows.set(df_karantina.fillna("").astype(str).values.tolist())
            self.df_cca_check5_headers.set(df_check.columns.tolist())
            self.df_cca_check5_rows.set(df_check.fillna("").astype(str).values.tolist())

            self.cca_step5_done.set(True)
            # Tambahkan baris ini:
            self.update_cca_master_file("Step 5 (Karantina & Audit)")
            self.cca_step5_done.set(True)
            return True, "Analisis Karantina Step 5 Selesai!"
        except Exception as e:
            return False, f"Gagal Step 5: {e}"

    # --- CCA STEP 6: MISS LOCATION REPORT LENGKAP ---
    def run_cca_step6(self):
        try:
            columns_ref = ["BIN SYSTEM (AWAL)", "BIN REAL (TUJUAN)", "SKU", "ITEM NAME", "QTY MISS LOC.", "NOTES"]

            # 1. Miss Location MURNI dari Alokasi Rak ke Rak (Step 2 Setup Real +)
            if self._raw_df_cca_setup_real.empty or len(self._raw_df_cca_setup_real) == 0:
                df_out = pd.DataFrame(columns=columns_ref)
                count_sku_rak = 0
                count_qty_rak = 0
            else:
                df_out = self._raw_df_cca_setup_real.copy()
                if 'ITEM NAME' not in df_out.columns:
                    df_out['ITEM NAME'] = df_out['SKU'].astype(str).str.strip().str.upper().map(self._cca_map_dict).fillna("-")

                rename_map = {
                    "BIN AWAL": "BIN SYSTEM (AWAL)",
                    "BIN TUJUAN": "BIN REAL (TUJUAN)",
                    "QUANTITY": "QTY MISS LOC."
                }
                df_out = df_out.rename(columns=rename_map)
                cols_order = [c for c in columns_ref if c in df_out.columns]
                df_out = df_out[cols_order].copy()
                df_out["QTY MISS LOC."] = pd.to_numeric(df_out["QTY MISS LOC."], errors='coerce').fillna(0).astype(int)
                count_sku_rak = df_out["SKU"].nunique()
                count_qty_rak = int(df_out["QTY MISS LOC."].sum())

            # 2. Mutasi ke Karantina (Step 5 - Notes: NOT FOUND)
            df_karan = self._raw_df_cca_karantina.copy() if not self._raw_df_cca_karantina.empty else pd.DataFrame(columns=['BIN AWAL', 'BIN TUJUAN', 'SKU', 'ITEM NAME', 'QUANTITY', 'NOTES'])
            count_qty_karan = int(df_karan["QUANTITY"].sum()) if not df_karan.empty and 'QUANTITY' in df_karan.columns else 0

            # 3. Summary Rekapitulasi
            total_qty_all = count_qty_rak + count_qty_karan

            df_sum = pd.DataFrame({
                "METRIC": [
                    "Total SKU Miss Location (Rak ke Rak)",
                    "Total QTY Miss Location (Rak ke Rak)",
                    "Total QTY Mutasi Karantina",
                    "Grand Total QTY Case"
                ],
                "VALUE": [
                    count_sku_rak,
                    count_qty_rak,
                    count_qty_karan,
                    total_qty_all
                ]
            })

            # ✅ PERBAIKAN: Set variabel Miss Location MURNI HANYA dari data Rak ke Rak!
            self.cca_sku_miss_loc.set(count_sku_rak)
            self.cca_qty_miss_loc.set(count_qty_rak)

            self._raw_df_cca_miss_loc = df_out.copy()
            self._raw_df_cca_sum_miss = df_sum.copy()

            self.df_cca_miss_loc_headers.set(df_out.columns.tolist())
            self.df_cca_miss_loc_rows.set(df_out.fillna("").astype(str).values.tolist())
            self.df_cca_sum_miss_headers.set(df_sum.columns.tolist())
            self.df_cca_sum_miss_rows.set(df_sum.fillna("").astype(str).values.tolist())

            self.cca_step6_done.set(True)
            self.update_cca_master_file("Step 6 (Miss Location Full)")
            return True, "Miss Location Report Berhasil Dibuat!"
        except Exception as e:
            return False, f"Gagal Step 6: {e}"

    # ==========================================================================
    # ANALISA PENYEBAB MISS LOCATION KHUSUS SURABAYA (FLOW BARU: INSTOCK -> MUTASI)
    # ==========================================================================
    def analyze_surabaya_missloc_root_cause(self):
        """
        Flow Analisa Miss Location khusus SURABAYA:
        1. Acuan Miss Location: SKU & BIN AWAL Miss Location (b_awal).
        2. Cek jezpro_surabaya_instock_tracking (< waktu CC): cocokan BIN Instock == b_awal.
        3. Cek jezpro_miss_location_logs (< waktu CC, kecualikan seluruh variasi note misslocation):
           cocokan BIN TUJUAN Mutasi == b_awal.
        4. Jika ada di keduanya, pilih tanggal paling dekat dengan waktu CC diproses
           (jika sama persis, Instock didahulukan).
        5. Jika tidak cocok di keduanya -> UNDEFINED.
        """
        import re
        import pandas as pd

        if str(self.cca_branch_selected() or "").strip().upper() != "SURABAYA":
            return None

        if getattr(self, "_cca_sby_root_cause_cache", None) is not None:
            return self._cca_sby_root_cause_cache

        run_ts = getattr(self, "_cca_run_timestamp", None)
        if run_ts is None:
            run_ts = pd.Timestamp.now(tz='Asia/Jakarta')

        run_ts_str = run_ts.strftime("%d %b %Y %H:%M:%S WIB")

        df_src = getattr(self, "_raw_df_cca_setup_real", pd.DataFrame())
        if df_src is None or df_src.empty:
            df_src = getattr(self, "_raw_df_cca_miss_loc", pd.DataFrame())

        empty_result = {
            "run_ts_str": run_ts_str,
            "total_qty": 0,
            "total_cases": 0,
            "stats": {
                "INSTOCK": {"qty": 0, "cases": 0, "pct": 0.0},
                "MUTASI": {"qty": 0, "cases": 0, "pct": 0.0},
                "UNDEFINED": {"qty": 0, "cases": 0, "pct": 0.0},
            },
            "dominant_cause": "-",
            "dominant_pct": 0.0,
            "instock_rows_checked": 0,
            "mutasi_rows_checked": 0,
            "details": [],
            "error_msg": ""
        }

        if df_src is None or df_src.empty:
            self._cca_sby_root_cause_cache = empty_result
            return empty_result

        def clean_sku(val):
            if pd.isna(val) or val is None:
                return ""
            s = str(val).strip().upper()
            if s.endswith(".0"):
                s = s[:-2]
            return "" if s in ("NAN", "NONE", "-", "") else s

        def norm_sku_key(val):
            s = clean_sku(val)
            if not s:
                return ""
            s_strip = s.lstrip("0")
            return s_strip if s_strip else "0"

        def clean_bin(val):
            if pd.isna(val) or val is None:
                return ""
            s = str(val).strip().upper().replace("[", "").replace("]", "")
            s = re.sub(r"\s+", " ", s)
            return "" if s in ("NAN", "NONE", "-", "") else s

        def extract_val(row_dict, candidates, default=""):
            lower_map = {str(k).strip().lower(): k for k in row_dict.keys()}
            for cand in candidates:
                c_low = cand.lower()
                if c_low in lower_map:
                    v = row_dict[lower_map[c_low]]
                    if v is not None and str(v).strip() != "":
                        return v
            for cand in candidates:
                c_low = cand.lower()
                for k_low, orig_k in lower_map.items():
                    if c_low in k_low:
                        v = row_dict[orig_k]
                        if v is not None and str(v).strip() != "":
                            return v
            return default

        def find_col_name(sample_keys, candidates):
            lower_map = {str(k).strip().lower(): k for k in sample_keys}
            for cand in candidates:
                if cand.lower() in lower_map:
                    return lower_map[cand.lower()]
            for cand in candidates:
                for k_low, orig_k in lower_map.items():
                    if cand.lower() in k_low:
                        return orig_k
            return None

        def parse_wib_ts(raw_ts):
            if raw_ts is None or str(raw_ts).strip() in ("", "None", "nan", "NaT", "-"):
                return None
            s = str(raw_ts).strip()
            try:
                if re.match(r"^\d{4}-\d{2}-\d{2}", s):
                    dt = pd.to_datetime(s, errors="coerce")
                else:
                    dt = pd.to_datetime(s, dayfirst=True, errors="coerce")
                    if pd.isna(dt):
                        dt = pd.to_datetime(s, errors="coerce")
                if pd.isna(dt):
                    return None
                if dt.tzinfo is None:
                    if re.match(r"^\d{4}-\d{2}-\d{2}", s):
                        dt = dt.tz_localize("UTC").tz_convert("Asia/Jakarta")
                    else:
                        dt = dt.tz_localize("Asia/Jakarta")
                else:
                    dt = dt.tz_convert("Asia/Jakarta")
                return dt
            except Exception:
                return None

        def is_missloc_note(note_val):
            # Normalisasi segala simbol pemisah agar misslocation, mis-location, miss_location,
            # mislocation, mis location, missloc, misloc, miss lokasi, dll. selalu tertangkap
            n = re.sub(r"[\s\-_./]+", " ", str(note_val or "").strip().lower())
            if not n:
                return False
            forbidden = (
                "misslocation", "mislocation", "mis location", "miss location",
                "missloc", "misloc", "mis loc", "miss loc",
                "misslokasi", "mislokasi", "mis lokasi", "miss lokasi"
            )
            if any(kw in n for kw in forbidden):
                return True
            return bool(re.search(r"m[i1]s+\s*l[o0][ck]", n))

        def is_other_branch(row_dict):
            br_raw = extract_val(row_dict, ["store_name", "branch", "store", "cabang"], "")
            if not br_raw:
                return False
            br_up = str(br_raw).strip().upper()
            other_branches = (
                "MALANG", "MLG", "SIDOARJO", "SDA", "KEDIRI", "KDR",
                "JEMBER", "JBR", "SEMARANG", "SMG", "JAKARTA", "JKT"
            )
            return any(ob in br_up for ob in other_branches) and ("SURABAYA" not in br_up)

        col_awal = next((c for c in df_src.columns if "AWAL" in str(c).upper()), df_src.columns[0])
        col_tujuan = next((c for c in df_src.columns if "TUJUAN" in str(c).upper()), df_src.columns[1] if df_src.shape[1] > 1 else df_src.columns[0])
        col_sku = next((c for c in df_src.columns if "SKU" in str(c).upper()), df_src.columns[2] if df_src.shape[1] > 2 else df_src.columns[0])
        col_qty = next((c for c in df_src.columns if "QTY" in str(c).upper() or "QUANTITY" in str(c).upper()), df_src.columns[3] if df_src.shape[1] > 3 else df_src.columns[-1])

        target_skus = sorted(list({
            k for s in df_src[col_sku].tolist()
            for k in (clean_sku(s), norm_sku_key(s))
            if k
        }))

        def fetch_rows_by_skus_or_pages(client, table_name, sku_candidates, order_candidates):
            sample_rows = []
            try:
                q1 = client.table(table_name).select("*")
                if hasattr(q1, "params"):
                    q1.params.append("limit=1")
                r1 = q1.execute()
                if r1 and getattr(r1, "data", None):
                    sample_rows = r1.data
            except Exception:
                pass

            if not sample_rows:
                try:
                    r1 = client.table(table_name).select("*").execute()
                    if r1 and getattr(r1, "data", None):
                        sample_rows = r1.data
                except Exception:
                    return []

            if not sample_rows or not isinstance(sample_rows[0], dict):
                return []

            sample_keys = list(sample_rows[0].keys())
            real_sku_col = find_col_name(sample_keys, sku_candidates)
            real_order_col = find_col_name(sample_keys, order_candidates)

            if real_sku_col and target_skus:
                matched_rows = []
                in_ok = True
                chunk_size = 25
                for i in range(0, len(target_skus), chunk_size):
                    chunk = target_skus[i:i + chunk_size]
                    try:
                        res = client.table(table_name).select("*").in_(real_sku_col, chunk).execute()
                        if res and hasattr(res, "data") and isinstance(res.data, list):
                            matched_rows.extend(res.data)
                    except Exception:
                        in_ok = False
                        break
                if in_ok:
                    return matched_rows

            all_rows = []
            page_size = 1000
            max_pages = 25
            for page_i in range(max_pages):
                offset = page_i * page_size
                try:
                    q = client.table(table_name).select("*")
                    if real_order_col:
                        q = q.order(real_order_col, desc=True)
                    if hasattr(q, "params"):
                        q.params.append(f"limit={page_size}")
                        q.params.append(f"offset={offset}")
                        res = q.execute()
                        chunk = res.data if (res and getattr(res, "data", None)) else []
                        all_rows.extend(chunk)
                        if len(chunk) < page_size:
                            break
                    else:
                        res = q.execute()
                        all_rows = res.data if (res and getattr(res, "data", None)) else []
                        break
                except Exception:
                    if page_i == 0:
                        return sample_rows if len(sample_rows) > 1 else []
                    break
            return all_rows

     # ------------------------------------------------------------------
        # 1. TARIK DATA DARI SUPABASE 2 (get_supabase_cache)
        # ------------------------------------------------------------------
        instock_by_sku = {}
        mutasi_by_sku = {}
        instock_count = 0
        mutasi_count = 0
        err_msg = ""

        try:
            # Gunakan koneksi cache/supabase 2
            client = get_supabase_cache() if 'get_supabase_cache' in globals() else get_supabase()
            if not client:
                err_msg = "Koneksi Supabase tidak tersedia."
            else:
                # A. CEK INSTOCK (jezpro_surabaya_instock_tracking)
                try:
                    in_rows = fetch_rows_by_skus_or_pages(
                        client,
                        "jezpro_surabaya_instock_tracking",
                        ["sku", "barcode_sku", "barcode", "item_code", "kode_sku"],
                        ["datetime", "instock_at", "scanned_at", "created_at", "id"]
                    )
                    for r in in_rows:
                        if not isinstance(r, dict) or is_other_branch(r):
                            continue
                        
                        raw_dt = extract_val(r, [
                            "datetime", "instock_at", "scanned_at", "disappeared_at", 
                            "created_at", "updated_at", "waktu", "timestamp", "tanggal"
                        ], None)
                        ev_ts = parse_wib_ts(raw_dt)
                        if ev_ts is not None and ev_ts >= run_ts:
                            continue

                        s_raw = extract_val(r, ["barcode_sku", "sku", "barcode", "item_code", "kode_sku"], "")
                        b_in_raw = extract_val(r, [
                            "product_location", "location", "bin_instock", "bin_code", 
                            "bin", "bin_target", "bin_tujuan", "to_bin", "target_bin", "lokasi", "rak"
                        ], "")

                        s_clean = clean_sku(s_raw)
                        b_in = clean_bin(b_in_raw)
                        if not s_clean or not b_in:
                            continue

                        instock_count += 1
                        rec = {
                            "bin_instock": b_in,
                            "ts": ev_ts,
                            "ts_str": ev_ts.strftime("%d/%m/%y %H:%M") if ev_ts is not None else "-"
                        }
                        for key_s in {s_clean, norm_sku_key(s_clean)}:
                            if key_s:
                                instock_by_sku.setdefault(key_s, []).append(rec)
                except Exception as e_in:
                    err_msg += f"Instock log: {e_in}. "

                # B. CEK MUTASI (jezpro_miss_location_logs) - LEWATI SEMUA VARIASI MISSLOCATION
                try:
                    mut_rows = fetch_rows_by_skus_or_pages(
                        client,
                        "jezpro_miss_location_logs",
                        ["sku", "barcode_sku", "barcode", "item_code", "kode_sku"],
                        ["mutated_at", "mutation_at", "created_at", "updated_at", "scanned_at", "tanggal", "tgl_mutasi", "id"]
                    )
                    for r in mut_rows:
                        if not isinstance(r, dict) or is_other_branch(r):
                            continue

                        note_raw = extract_val(r, [
                            "note", "notes", "keterangan", "remark", "remarks", "reason", "alasan", "catatan"
                        ], "")
                        if is_missloc_note(note_raw):
                            continue

                        raw_dt = extract_val(r, [
                            "mutated_at", "mutation_at", "created_at", "updated_at",
                            "scanned_at", "waktu", "timestamp", "tgl_mutasi", "tanggal", "date"
                        ], None)
                        ev_ts = parse_wib_ts(raw_dt)
                        if ev_ts is not None and ev_ts >= run_ts:
                            continue

                        s_raw = extract_val(r, ["sku", "barcode_sku", "barcode", "item_code", "kode_sku"], "")
                        b_tujuan_raw = extract_val(r, [
                            "bin_tujuan", "to_bin", "dest_bin", "destination_bin", "tujuan_bin",
                            "target_bin", "bin_target", "bin_akhir", "new_bin", "bin_to", "bin"
                        ], "")
                        b_awal_raw = extract_val(r, [
                            "bin_awal", "from_bin", "source_bin", "origin_bin", "asal_bin",
                            "old_bin", "bin_asal", "bin_from"
                        ], "")

                        s_clean = clean_sku(s_raw)
                        b_tuj = clean_bin(b_tujuan_raw)
                        b_awl = clean_bin(b_awal_raw)
                        if not s_clean or not b_tuj:
                            continue

                        mutasi_count += 1
                        rec = {
                            "bin_awal": b_awl,
                            "bin_tujuan": b_tuj,
                            "note": str(note_raw).strip() or "Mutasi",
                            "ts": ev_ts,
                            "ts_str": ev_ts.strftime("%d/%m/%y %H:%M") if ev_ts is not None else "-"
                        }
                        for key_s in {s_clean, norm_sku_key(s_clean)}:
                            if key_s:
                                mutasi_by_sku.setdefault(key_s, []).append(rec)
                except Exception as e_mut:
                    err_msg += f"Mutasi log: {e_mut}. "

        except Exception as e_conn:
            err_msg = str(e_conn)


        # ------------------------------------------------------------------
        # 2. COCOKKAN DENGAN ACUAN BIN AWAL MISS LOCATION
        #    - Cek Instock (BIN Instock == BIN AWAL Missloc)
        #    - Cek Mutasi (BIN TUJUAN Mutasi == BIN AWAL Missloc)
        #    - Jika ada di keduanya -> pilih tanggal paling dekat dengan run_ts
        # ------------------------------------------------------------------
        stats = {
            "INSTOCK": {"qty": 0, "cases": 0, "pct": 0.0},
            "MUTASI": {"qty": 0, "cases": 0, "pct": 0.0},
            "UNDEFINED": {"qty": 0, "cases": 0, "pct": 0.0},
        }
        details = []
        total_qty = 0
        total_cases = 0

        min_ts = pd.Timestamp("1970-01-01", tz="Asia/Jakarta")

        for _, row in df_src.iterrows():
            b_awal = clean_bin(row[col_awal])
            b_tujuan = clean_bin(row[col_tujuan])
            sku = clean_sku(row[col_sku])
            qty = safe_int(row[col_qty], 0)

            if not sku or qty <= 0:
                continue

            total_qty += qty
            total_cases += 1
            sku_norm = norm_sku_key(sku)

            # 1) Cek Instock dulu: BIN Instock == b_awal (BIN AWAL Missloc)
            best_instock = None
            in_records = instock_by_sku.get(sku) or instock_by_sku.get(sku_norm) or []
            for ir in in_records:
                if ir["bin_instock"] == b_awal:
                    ev_t = ir["ts"] or min_ts
                    if best_instock is None or ev_t > best_instock["ts_cmp"]:
                        best_instock = {
                            "ts_cmp": ev_t,
                            "reason": f"Instock pada BIN {ir['bin_instock']} [{ir['ts_str']}]"
                        }

            # 2) Cek Mutasi berikutnya: BIN TUJUAN History Mutasi == b_awal (BIN AWAL Missloc)
            best_mutasi = None
            mut_records = mutasi_by_sku.get(sku) or mutasi_by_sku.get(sku_norm) or []
            for mr in mut_records:
                if mr["bin_tujuan"] == b_awal:
                    ev_t = mr["ts"] or min_ts
                    if best_mutasi is None or ev_t > best_mutasi["ts_cmp"]:
                        best_mutasi = {
                            "ts_cmp": ev_t,
                            "reason": f"Mutasi ({mr['note']}) {mr['bin_awal'] or '-'} ➔ {mr['bin_tujuan']} [{mr['ts_str']}]"
                        }

            # 3) Pilih pemenang:
            #    - Jika ada di Instock dan ada di Mutasi -> pilih tanggal paling dekat dengan waktu CC (ts_cmp terbesar).
            #    - Jika tanggal sama persis -> Instock menang (prioritas cek Instock dulu).
            if best_instock is not None and best_mutasi is not None:
                if best_mutasi["ts_cmp"] > best_instock["ts_cmp"]:
                    best_cat = "MUTASI"
                    best_reason = f"{best_mutasi['reason']} (lebih dekat waktu CC dibanding Instock)"
                else:
                    best_cat = "INSTOCK"
                    best_reason = f"{best_instock['reason']} (lebih dekat waktu CC dibanding Mutasi)"
            elif best_instock is not None:
                best_cat = "INSTOCK"
                best_reason = best_instock["reason"]
            elif best_mutasi is not None:
                best_cat = "MUTASI"
                best_reason = best_mutasi["reason"]
            else:
                best_cat = "UNDEFINED"
                best_reason = f"Tidak ada jejak Instock maupun Mutasi pada BIN {b_awal} (< CC)"

            stats[best_cat]["qty"] += qty
            stats[best_cat]["cases"] += 1

            details.append({
                "SKU": sku,
                "BIN AWAL": b_awal,
                "BIN TUJUAN": b_tujuan,
                "QTY": qty,
                "PENYEBAB": best_cat,
                "KETERANGAN": best_reason
            })

        # Hitung Persentase berdasarkan QTY
        for k in stats:
            stats[k]["pct"] = round((stats[k]["qty"] / total_qty * 100.0), 1) if total_qty > 0 else 0.0

        # Tentukan penyebab dominan
        if total_qty > 0:
            dom_key = max(stats.keys(), key=lambda k: (stats[k]["qty"], stats[k]["cases"]))
            dom_pct = stats[dom_key]["pct"]
        else:
            dom_key = "-"
            dom_pct = 0.0

        result = {
            "run_ts_str": run_ts_str,
            "total_qty": total_qty,
            "total_cases": total_cases,
            "stats": stats,
            "dominant_cause": dom_key,
            "dominant_pct": dom_pct,
            "instock_rows_checked": instock_count,
            "mutasi_rows_checked": mutasi_count,
            "details": details,
            "error_msg": err_msg.strip()
        }

        self._cca_sby_root_cause_cache = result
        return result
# ==========================================================================
    # COMPARE RTO ALGORITHMS (PORTED FROM STREAMLIT + LEADING ZERO NORMALIZATION)
    # ==========================================================================
    def _rto_clean_sku_raw(self, val) -> str:
        if pd.isna(val) or val is None:
            return ""
        if isinstance(val, (int, np.integer)):
            s = str(int(val)).strip().upper()
        elif isinstance(val, (float, np.floating)):
            if np.isnan(val):
                return ""
            s = str(int(val)).strip().upper() if float(val).is_integer() else str(val).strip().upper()
        else:
            s = str(val).strip().upper()
        if s.endswith('.0') and s[:-2].replace('.', '', 1).isdigit():
            s = s[:-2]
        if s in ["NAN", "NONE", "", "0"]:
            return ""
        if s.isdigit() and s.lstrip('0') == "":
            return ""
        return s

    def _rto_norm_sku_key(self, val) -> str:
        s = self._rto_clean_sku_raw(val)
        if not s:
            return ""
        if s.isdigit():
            s_clean = s.lstrip('0')
            return s_clean if s_clean else ""
        return s

    def run_rto_step1(self, f_ds, f_app):
        try:
            df_ds_raw = load_data_from_info(f_ds)
            df_app_raw = load_data_from_info(f_app)

            if df_ds_raw.empty or df_app_raw.empty:
                return False, "File DS RTO dan AppSheet RTO tidak boleh kosong!"

            preferred_sku_map = {}

            def register_pref(sku_key: str, sku_raw: str):
                if not sku_key or not sku_raw:
                    return
                prev = preferred_sku_map.get(sku_key)
                if prev is None or len(sku_raw) > len(prev):
                    preferred_sku_map[sku_key] = sku_raw

            df_a = df_app_raw.copy()
            df_a.columns = [str(i) for i in range(1, len(df_a.columns) + 1)]

            mask_status = df_a['2'].astype(str).str.strip().str.upper().isin(['DONE', 'KURANG AMBIL'])
            df_filtered = df_a[mask_status].copy()

            dict_qty_total = {}
            for _, row in df_filtered.iterrows():
                sku1_raw = self._rto_clean_sku_raw(row.get('9', ''))
                sku1_key = self._rto_norm_sku_key(row.get('9', ''))
                qty1 = pd.to_numeric(row.get('13', 0), errors='coerce') or 0
                if sku1_key:
                    register_pref(sku1_key, sku1_raw)
                    dict_qty_total[sku1_key] = dict_qty_total.get(sku1_key, 0) + qty1

                sku2_raw = self._rto_clean_sku_raw(row.get('15', ''))
                sku2_key = self._rto_norm_sku_key(row.get('15', ''))
                qty2 = pd.to_numeric(row.get('17', 0), errors='coerce') or 0
                if sku2_key:
                    register_pref(sku2_key, sku2_raw)
                    dict_qty_total[sku2_key] = dict_qty_total.get(sku2_key, 0) + qty2

            res_ds = df_ds_raw.copy()
            cols = list(res_ds.columns)
            sku_col, scan_col = cols[0], cols[1]

            res_ds['SKU_RAW'] = res_ds[sku_col].apply(self._rto_clean_sku_raw)
            res_ds['SKU_KEY'] = res_ds[sku_col].apply(self._rto_norm_sku_key)

            for k, raw_s in zip(res_ds['SKU_KEY'], res_ds['SKU_RAW']):
                register_pref(k, raw_s)

            # Gabungkan jika di DS RTO ada SKU ganda (misal 0002399 dan 2399)
            valid_ds_mask = res_ds['SKU_KEY'] != ''
            if res_ds.loc[valid_ds_mask, 'SKU_KEY'].duplicated().any():
                res_ds[scan_col] = pd.to_numeric(res_ds[scan_col], errors='coerce').fillna(0)
                agg_dict = {c: 'first' for c in cols if c not in [sku_col, scan_col]}
                agg_dict[sku_col] = 'first'
                agg_dict[scan_col] = 'sum'
                agg_dict['SKU_RAW'] = 'first'
                res_ds = res_ds[valid_ds_mask].groupby('SKU_KEY', as_index=False, sort=False).agg(agg_dict)
                res_ds = res_ds[cols + ['SKU_RAW', 'SKU_KEY']]

            res_ds[sku_col] = res_ds.apply(
                lambda r: preferred_sku_map.get(r['SKU_KEY'], r['SKU_RAW']) if r['SKU_KEY'] else r['SKU_RAW'],
                axis=1
            )
            res_ds['QTY AMBIL'] = res_ds['SKU_KEY'].map(dict_qty_total).fillna(0).astype(int)

            def check_note(row):
                scan = pd.to_numeric(row[scan_col], errors='coerce') or 0
                ambil = row['QTY AMBIL']
                if scan > ambil: return "KELEBIHAN AMBIL"
                elif scan < ambil: return "KURANG AMBIL"
                else: return "SESUAI"

            res_ds['NOTE'] = res_ds.apply(check_note, axis=1)

            app_keys_9 = df_a['9'].apply(self._rto_norm_sku_key)
            app_keys_15 = df_a['15'].apply(self._rto_norm_sku_key)

            results_selisih = []
            mismatch_ds = res_ds[res_ds['NOTE'] != 'SESUAI'].copy()

            for _, row in mismatch_ds.iterrows():
                sku_key = row['SKU_KEY']
                if not sku_key:
                    continue
                sku_disp = preferred_sku_map.get(sku_key, row['SKU_RAW'])
                mask_app = (app_keys_9 == sku_key) | (app_keys_15 == sku_key)
                found_rows = df_a[mask_app]
                if not found_rows.empty:
                    for _, r_app in found_rows.iterrows():
                        if self._rto_norm_sku_key(r_app.get('9')) == sku_key:
                            results_selisih.append([sku_disp, row[scan_col], row['QTY AMBIL'], row['NOTE'], r_app.get('12', '-'), r_app.get('13', 0), 0])
                        if self._rto_norm_sku_key(r_app.get('15')) == sku_key:
                            results_selisih.append([sku_disp, row[scan_col], row['QTY AMBIL'], row['NOTE'], r_app.get('16', '-'), r_app.get('17', 0), 0])
                else:
                    results_selisih.append([sku_disp, row[scan_col], row['QTY AMBIL'], row['NOTE'], "-", 0, 0])

            skus_in_ds = set(res_ds['SKU_KEY'].unique())
            for sku_key_app, total_qty in dict_qty_total.items():
                if sku_key_app and sku_key_app not in skus_in_ds:
                    sku_disp = preferred_sku_map.get(sku_key_app, sku_key_app)
                    mask_app = (app_keys_9 == sku_key_app) | (app_keys_15 == sku_key_app)
                    found_rows = df_a[mask_app]
                    for _, r_app in found_rows.iterrows():
                        note_khusus = "DI APPSHEET DIAMBIL DI DS TIDAK ADA"
                        if self._rto_norm_sku_key(r_app.get('9')) == sku_key_app:
                            results_selisih.append([sku_disp, 0, total_qty, note_khusus, r_app.get('12', '-'), r_app.get('13', 0), 0])
                        if self._rto_norm_sku_key(r_app.get('15')) == sku_key_app:
                            results_selisih.append([sku_disp, 0, total_qty, note_khusus, r_app.get('16', '-'), r_app.get('17', 0), 0])

            res_selisih = pd.DataFrame(results_selisih, columns=['SKU','QTY SCAN','QTY AMBIL','NOTE','BIN','QTY AMBIL BIN','HASIL CEK REAL'])
            res_selisih = res_selisih.drop_duplicates(subset=['SKU', 'BIN', 'QTY AMBIL BIN', 'NOTE'], keep='first')
            res_selisih['SKU'] = res_selisih['SKU'].apply(self._rto_clean_sku_raw)
            res_ds.drop(columns=['SKU_RAW', 'SKU_KEY'], inplace=True, errors='ignore')

            # Kalkulasi Metrik
            v_scan = pd.to_numeric(res_selisih['QTY SCAN'], errors='coerce').fillna(0)
            v_ambil = pd.to_numeric(res_selisih['QTY AMBIL BIN'], errors='coerce').fillna(0)
            v_notes = res_selisih['NOTE'].astype(str).str.strip().str.upper()

            q_tot = int(pd.to_numeric(res_ds[scan_col], errors='coerce').sum())
            q_ses = int(pd.to_numeric(res_ds[res_ds['NOTE'] == 'SESUAI'][scan_col], errors='coerce').sum())

            mask_l = v_notes == 'KELEBIHAN AMBIL'
            q_leb = int((v_scan[mask_l] - res_selisih.loc[mask_l, 'QTY AMBIL']).sum()) if mask_l.any() else 0

            mask_k = v_notes == 'KURANG AMBIL'
            mask_m = v_notes == 'DI APPSHEET DIAMBIL DI DS TIDAK ADA'
            selisih_k = (res_selisih.loc[mask_k, 'QTY AMBIL'] - v_scan[mask_k]).sum() if mask_k.any() else 0
            total_m = v_ambil[mask_m].sum() if mask_m.any() else 0
            q_kur = int(selisih_k + total_m)

            self.rto_q_total.set(q_tot)
            self.rto_q_sesuai.set(q_ses)
            self.rto_q_lebih.set(q_leb)
            self.rto_q_kurang.set(q_kur)

            self._rto_preferred_sku_map = preferred_sku_map
            self._raw_df_rto_ds = res_ds.copy()
            self._raw_df_rto_selisih = res_selisih.copy()
            self._raw_df_rto_app = df_app_raw.copy()

            self.df_rto_ds_headers.set(res_ds.columns.tolist())
            self.df_rto_ds_rows.set(res_ds.fillna("").astype(str).values.tolist())
            self.df_rto_selisih_headers.set(res_selisih.columns.tolist())
            self.df_rto_selisih_rows.set(res_selisih.fillna("").astype(str).values.tolist())

            self.rto_step1_done.set(True)
            return True, "Compare DS vs AppSheet Selesai!"
        except Exception as e:
            return False, f"Gagal Compare RTO Step 1: {e}"

    def run_rto_step2_refresh(self, f_cek):
        try:
            if self._raw_df_rto_app.empty or self._raw_df_rto_ds.empty:
                return False, "Jalankan Step 1 terlebih dahulu!"

            df_selisih = load_data_from_info(f_cek)
            if df_selisih.empty:
                return False, "File Hasil Cek Real kosong!"

            df_app_res = self._raw_df_rto_app.copy()
            df_ds_res = self._raw_df_rto_ds.copy()

            real_map = {}
            for _, row in df_selisih.iterrows():
                sku_key = self._rto_norm_sku_key(row.iloc[0])
                bin_real = str(row.iloc[4]).strip().upper()
                qty_real = pd.to_numeric(row.iloc[6], errors='coerce') or 0
                if sku_key:
                    real_map[f"{sku_key}|{bin_real}"] = qty_real

            for idx in df_app_res.index:
                try:
                    sku_key = self._rto_norm_sku_key(df_app_res.iloc[idx, 8])
                    if not sku_key:
                        sku_key = self._rto_norm_sku_key(df_app_res.iloc[idx, 14])
                    b1, b2 = str(df_app_res.iloc[idx, 11]).strip().upper(), str(df_app_res.iloc[idx, 15]).strip().upper()
                    target_qty = real_map.get(f"{sku_key}|{b1}") if f"{sku_key}|{b1}" in real_map else real_map.get(f"{sku_key}|{b2}")
                    if target_qty is not None:
                        val_n = str(df_app_res.iloc[idx, 13]).strip()
                        if val_n == "" or val_n.lower() == "nan": df_app_res.iloc[idx, 12] = target_qty
                        else: df_app_res.iloc[idx, 16] = target_qty
                except: continue

            if not df_ds_res.empty:
                df_app_res['TMP_SKU'] = df_app_res.apply(
                    lambda r: self._rto_norm_sku_key(r.iloc[8]) or self._rto_norm_sku_key(r.iloc[14]), axis=1
                )
                df_app_res['TMP_QTY'] = df_app_res.apply(
                    lambda r: (pd.to_numeric(r.iloc[12], errors='coerce') or 0) + (pd.to_numeric(r.iloc[16], errors='coerce') or 0), axis=1
                )
                summary_map = df_app_res.groupby('TMP_SKU')['TMP_QTY'].sum().to_dict()
                sku_col, scan_col, ambil_col = df_ds_res.columns[0], df_ds_res.columns[1], df_ds_res.columns[2]
                df_ds_res[ambil_col] = df_ds_res[sku_col].apply(self._rto_norm_sku_key).map(summary_map).fillna(0).astype(int)
                df_ds_res[scan_col] = df_ds_res[ambil_col]
                if 'NOTE' in df_ds_res.columns: df_ds_res['NOTE'] = "SESUAI"
                df_app_res.drop(columns=['TMP_SKU', 'TMP_QTY'], inplace=True, errors='ignore')

            self._raw_df_rto_ds = df_ds_res.copy()
            self._raw_df_rto_app = df_app_res.copy()
            self.df_rto_ds_rows.set(df_ds_res.fillna("").astype(str).values.tolist())

            return True, "Data RTO Berhasil Di-refresh!"
        except Exception as e:
            return False, f"Gagal Refresh RTO: {e}"

    def run_rto_step3_draft(self, f_draft):
        try:
            if self._raw_df_rto_app.empty:
                return False, "Jalankan Step 1 terlebih dahulu!"

            df_draft = load_data_from_info(f_draft)
            if df_draft.empty:
                return False, "File Draft Jezpro kosong!"

            df_res = df_draft.copy()
            df_a = self._raw_df_rto_app.copy()
            df_a.columns = [str(i) for i in range(1, len(df_a.columns) + 1)]

            preferred_sku_map = dict(getattr(self, "_rto_preferred_sku_map", {}))

            def register_pref(sku_key: str, sku_raw: str):
                if not sku_key or not sku_raw:
                    return
                prev = preferred_sku_map.get(sku_key)
                if prev is None or len(sku_raw) > len(prev):
                    preferred_sku_map[sku_key] = sku_raw

            # Prioritaskan format SKU dari Draft Jezpro (termasuk yang berawalan 0)
            for val in df_draft.iloc[:, 3]:
                register_pref(self._rto_norm_sku_key(val), self._rto_clean_sku_raw(val))

            app_summary = {}
            for _, r in df_a.iterrows():
                s1_raw, s1_key = self._rto_clean_sku_raw(r.get('9')), self._rto_norm_sku_key(r.get('9'))
                s2_raw, s2_key = self._rto_clean_sku_raw(r.get('15')), self._rto_norm_sku_key(r.get('15'))
                register_pref(s1_key, s1_raw)
                register_pref(s2_key, s2_raw)

                pairs = [
                    (s1_key, str(r.get('12', '')).strip().upper(), pd.to_numeric(r.get('13', 0), errors='coerce') or 0),
                    (s2_key or s1_key, str(r.get('16', '')).strip().upper(), pd.to_numeric(r.get('17', 0), errors='coerce') or 0)
                ]
                for s_k, b, q in pairs:
                    if s_k and b not in ["", "0", "NAN"]:
                        app_summary[(s_k, b)] = app_summary.get((s_k, b), 0) + q

            rem_app = app_summary.copy()
            processed_indices = set()

            for idx, row in df_res.iterrows():
                sku_d_key = self._rto_norm_sku_key(row.iloc[3])
                bin_d = str(row.iloc[8]).strip().upper()
                qty_h = pd.to_numeric(row.iloc[7], errors='coerce') or 0
                key_d = (sku_d_key, bin_d)

                if rem_app.get(key_d, 0) > 0:
                    qty_j = rem_app[key_d]
                    rem_app[key_d] = 0
                    note = "DRAFT SESUAI" if qty_j == qty_h else "BEDA QTY"
                    status = "OK" if qty_j == qty_h else "PERLU EDIT QTY DRAFT"
                    df_res.loc[idx, ['QTY AMBIL', 'NOTE', 'BIN AMBIL LAIN', 'QTY BIN LAIN', 'STATUS']] = [qty_j, note, "", 0, status]
                    processed_indices.add(idx)

            for idx, row in df_res.iterrows():
                if idx in processed_indices: continue
                sku_d_key = self._rto_norm_sku_key(row.iloc[3])
                possible_bins = [k for k, v in rem_app.items() if k[0] == sku_d_key and v > 0]
                if possible_bins:
                    bin_lain = ", ".join([b[1] for b in possible_bins])
                    qty_lain = sum([rem_app[b] for b in possible_bins])
                    df_res.loc[idx, ['QTY AMBIL', 'NOTE', 'BIN AMBIL LAIN', 'QTY BIN LAIN', 'STATUS']] = [0, "PINDAH BIN", bin_lain, qty_lain, "PERLU EDIT BIN DRAFT"]
                else:
                    df_res.loc[idx, ['QTY AMBIL', 'NOTE', 'BIN AMBIL LAIN', 'QTY BIN LAIN', 'STATUS']] = [0, "HAPUS ITEM INI", "", 0, "DELETE ITEM"]

            sku_in_draft = set(df_draft.iloc[:, 3].apply(self._rto_norm_sku_key).unique())
            new_rows = []
            for (sku_a_key, bin_a), qty_a in rem_app.items():
                if qty_a > 0 and sku_a_key not in sku_in_draft:
                    new_entry = {col: "" for col in df_res.columns}
                    new_entry[df_res.columns[0]] = "-"
                    new_entry[df_res.columns[3]] = preferred_sku_map.get(sku_a_key, sku_a_key)
                    new_entry[df_res.columns[7]] = 0
                    new_entry[df_res.columns[8]] = bin_a
                    new_entry['QTY AMBIL'] = qty_a
                    new_entry['NOTE'] = "TAMBAH ITEM BARU"
                    new_entry['STATUS'] = "ADD NEW"
                    new_rows.append(new_entry)
                    rem_app[(sku_a_key, bin_a)] = 0

            if new_rows:
                df_res = pd.concat([df_res, pd.DataFrame(new_rows)], ignore_index=True)

            # Pastikan tampilan kolom SKU pada tabel Draft Compared bersih & mempertahankan 0 di depan
            sku_col_draft = df_res.columns[3]
            df_res[sku_col_draft] = df_res[sku_col_draft].apply(
                lambda x: preferred_sku_map.get(self._rto_norm_sku_key(x), self._rto_clean_sku_raw(x))
            )

            for col in ['QTY AMBIL', 'QTY BIN LAIN', df_res.columns[7]]:
                if col in df_res.columns:
                    df_res[col] = pd.to_numeric(df_res[col], errors='coerce').fillna(0).astype(int)

            # Hitung Metrik Final
            qty_ambil = pd.to_numeric(df_res['QTY AMBIL'], errors='coerce').fillna(0)
            qty_lain = pd.to_numeric(df_res['QTY BIN LAIN'], errors='coerce').fillna(0)

            q_draft_tot = int((qty_ambil + qty_lain).sum())
            mask_ok = (df_res['STATUS'] == 'OK')
            q_ok = int((qty_ambil[mask_ok] + qty_lain[mask_ok]).sum())
            mask_edit = df_res['STATUS'].str.contains('EDIT', na=False)
            q_edit = int((qty_ambil[mask_edit] + qty_lain[mask_edit]).sum())

            qty_col_name = df_draft.columns[7]
            q_del = int(pd.to_numeric(df_res[df_res['STATUS'] == 'DELETE ITEM'][qty_col_name], errors='coerce').sum()) if 'DELETE ITEM' in df_res['STATUS'].values else 0

            self.rto_q_draft_total.set(q_draft_tot)
            self.rto_q_ok.set(q_ok)
            self.rto_q_edit.set(q_edit)
            self.rto_q_del.set(q_del)

            self._rto_preferred_sku_map = preferred_sku_map
            self._raw_df_rto_draft_comp = df_res.copy()
            self.df_rto_draft_comp_headers.set(df_res.columns.tolist())
            self.df_rto_draft_comp_rows.set(df_res.fillna("").astype(str).values.tolist())

            self.rto_draft_done.set(True)
            return True, "Compare Draft Jezpro Berhasil!"
        except Exception as e:
            return False, f"Gagal Compare Draft: {e}"

    def run_rto_step4_new_draft(self):
        try:
            if self._raw_df_rto_draft_comp.empty:
                return False, "Jalankan Compare Draft Jezpro terlebih dahulu!"

            preferred_sku_map = dict(getattr(self, "_rto_preferred_sku_map", {}))
            dict_final = {}
            for _, row in self._raw_df_rto_draft_comp.iterrows():
                sku_raw = self._rto_clean_sku_raw(row.iloc[3])
                sku_key = self._rto_norm_sku_key(row.iloc[3])
                sku = preferred_sku_map.get(sku_key, sku_raw)
                if not sku:
                    continue
                bin_i = str(row.iloc[8]).strip().upper()
                bin_l = str(row.iloc[11]).strip().upper() if not pd.isna(row.iloc[11]) else ""
                q_j = pd.to_numeric(row['QTY AMBIL'], errors='coerce') or 0
                q_m = pd.to_numeric(row['QTY BIN LAIN'], errors='coerce') or 0
                if q_j > 0:
                    k = f"{bin_i}|{sku}"
                    dict_final[k] = dict_final.get(k, 0) + q_j
                if q_m > 0 and bin_l not in ["", "-", "NAN"]:
                    k_l = f"{bin_l}|{sku}"
                    dict_final[k_l] = dict_final.get(k_l, 0) + q_m

            res = pd.DataFrame([{'BIN': k.split('|')[0], 'SKU': k.split('|')[1], 'QUANTITY': int(v)} for k, v in dict_final.items()])
            if not res.empty:
                res = res.sort_values(['BIN', 'SKU']).reset_index(drop=True)

            self.rto_q_new_draft_total.set(int(res['QUANTITY'].sum()) if not res.empty else 0)
            self._raw_df_rto_new_draft = res.copy()
            self.df_rto_new_draft_headers.set(res.columns.tolist() if not res.empty else [])
            self.df_rto_new_draft_rows.set(res.fillna("").astype(str).values.tolist() if not res.empty else [])

            self.rto_new_draft_done.set(True)
            return True, f"Generate New Draft Selesai! Total: {self.rto_q_new_draft_total()} Pcs"
        except Exception as e:
            return False, f"Gagal Generate New Draft: {e}"

# ==========================================================================
    # STOCK OPNAME ANALYZER - STEP 1 (SANITIZED & ANTI-CORRUPT)
    # ==========================================================================
    def run_so_step1(self, f_scan, f_stock, sub_sel, bin_sys_sel):
        try:
            import re
            import numpy as np
            import pandas as pd

            ILLEGAL_CHAR_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')

            def sanitize_df(d):
                if d is None or not isinstance(d, pd.DataFrame) or d.empty:
                    return pd.DataFrame()
                d_clean = d.loc[:, ~d.columns.duplicated()].copy()
                for col in d_clean.columns:
                    if d_clean[col].dtype == object or pd.api.types.is_string_dtype(d_clean[col]):
                        d_clean[col] = d_clean[col].astype(str).str.replace(ILLEGAL_CHAR_RE, '', regex=True)
                return d_clean

            self.so_step2_done.set(False)
            self.so_step4_done.set(False)
            self.so_step4_setup_done.set(False)
            self.so_step5_done.set(False)
            self.so_step6a_done.set(False)
            self.so_step6b_done.set(False)

            df_s_raw = load_data_from_info(f_scan)
            df_t_raw = load_data_from_info(f_stock)
            if df_s_raw is None or df_s_raw.empty or df_t_raw is None or df_t_raw.empty:
                return False, "File Data Scan dan Stock System tidak boleh kosong!"

            def clean_str(val):
                if pd.isna(val) or val is None:
                    return ""
                s = str(val).strip().upper()
                if s.endswith('.0') and s[:-2].replace('.', '', 1).isdigit():
                    s = s[:-2]
                return s

            def get_base_numeric_key(s):
                s_work = str(s).strip().upper()
                if s_work.startswith("SPE"):
                    s_work = s_work[3:].strip()
                if re.match(r'^\d+(\.\d+)?$', s_work):
                    if '.' in s_work:
                        depan, belakang = s_work.split('.', 1)
                        depan_clean = depan.lstrip('0')
                        return f"{depan_clean if depan_clean != '' else '0'}.{belakang}"
                    else:
                        s_clean = s_work.lstrip('0')
                        return s_clean if s_clean != "" else "0"
                return s_work

            # 🌟 1. EKSTRAK MAPPING ITEM NAME DARI KOLOM E (INDEX 4) LANGSUNG DARI FILE ASLI!
            map_dict = {}
            col_sku_raw = df_t_raw.columns[2] if df_t_raw.shape[1] > 2 else df_t_raw.columns[0]
            col_item_raw = None
            for c in df_t_raw.columns:
                if any(k in str(c).strip().upper() for k in ['ITEM NAME', 'ARTIKEL', 'NAMA BARANG', 'DESCRIPTION']):
                    col_item_raw = c
                    break
            if col_item_raw is None and df_t_raw.shape[1] > 4:
                col_item_raw = df_t_raw.columns[4]

            if col_item_raw is not None:
                s_vals = df_t_raw[col_sku_raw].apply(clean_str)
                n_vals = df_t_raw[col_item_raw].fillna('-').astype(str).str.strip()
                map_df = pd.DataFrame({'SKU': s_vals, 'NAME': n_vals}).drop_duplicates('SKU')
                map_dict = dict(zip(map_df['SKU'], map_df['NAME']))

            # 2. Bersihkan & Filter Stock System (JANGAN HAPUS 'ITEM NAME' DARI OVERLAP!)
            dt = df_t_raw.copy()
            overlap_cols = [c for c in dt.columns if str(c).strip().upper() in ['QTY SO', 'QTY_SO', 'DIFF', 'NOTE']]
            if overlap_cols:
                dt = dt.drop(columns=overlap_cols, errors='ignore')

            col_b = dt.columns[1] if dt.shape[1] > 1 else dt.columns[0]
            col_s = dt.columns[2] if dt.shape[1] > 2 else dt.columns[0]

            col_q_sys = None
            for col in dt.columns:
                c_clean = str(col).strip().upper()
                if any(k in c_clean for k in ['QTY SYSTEM', 'QTY SYS', 'SYSTEM QTY', 'STOK SYSTEM']):
                    col_q_sys = col
                    break
            if col_q_sys is None:
                col_q_sys = dt.columns[9] if dt.shape[1] > 9 else dt.columns[-1]

            if sub_sel and len(sub_sel) > 0 and dt.shape[1] > 6:
                dt = dt[dt.iloc[:, 6].astype(str).str.strip().str.upper().isin([x.upper().strip() for x in sub_sel])]
            if bin_sys_sel and len(bin_sys_sel) > 0 and dt.shape[1] > 1:
                pattern_bin = "|".join([re.escape(c.upper().strip()) for c in bin_sys_sel])
                dt = dt[dt.iloc[:, 1].astype(str).str.strip().str.upper().str.contains(pattern_bin, na=False)]

            dt['BIN_CLEAN'] = dt[col_b].astype(str).str.strip().str.upper()
            dt['SKU_CLEAN'] = dt[col_s].apply(clean_str)
            dt['QTY_SYS_NUM'] = pd.to_numeric(dt[col_q_sys], errors='coerce').fillna(0)

            system_skus_set = set(dt['SKU_CLEAN'].unique())
            base_to_system_sku = {}
            for s_sys in system_skus_set:
                if s_sys:
                    k = get_base_numeric_key(s_sys)
                    base_to_system_sku[k] = s_sys

            # 3. Bersihkan Data Scan
            ds = df_s_raw.iloc[:, [0, 1, 2]].copy()
            ds.columns = ['BIN', 'SKU', 'QTY_SCAN']
            ds['BIN'] = ds['BIN'].astype(str).str.strip().str.upper()
            ds['SKU'] = ds['SKU'].apply(clean_str)
            ds['QTY_SCAN'] = pd.to_numeric(ds['QTY_SCAN'], errors='coerce').fillna(0)

            def align_scan_sku_to_stock(scan_sku):
                if scan_sku in system_skus_set:
                    return scan_sku
                base_k = get_base_numeric_key(scan_sku)
                if base_k in base_to_system_sku:
                    return base_to_system_sku[base_k]
                return scan_sku

            ds['SKU'] = ds['SKU'].apply(align_scan_sku_to_stock)
            ds = ds[(ds['SKU'] != '') & (ds['SKU'] != 'NAN') & (ds['BIN'] != '')]
            ds_grouped = ds.groupby(['BIN', 'SKU'], as_index=False)['QTY_SCAN'].sum()

            # 4. Aggregasi & Merge
            dt_grouped = dt.groupby(['BIN_CLEAN', 'SKU_CLEAN'], as_index=False)['QTY_SYS_NUM'].sum()
            dt_grouped.columns = ['BIN', 'SKU', 'QTY_SYSTEM']

            res_scan = ds_grouped.merge(dt_grouped, on=['BIN', 'SKU'], how='left')
            res_scan['QTY_SYSTEM'] = res_scan['QTY_SYSTEM'].fillna(0)
            res_scan['DIFF'] = res_scan['QTY_SCAN'] - res_scan['QTY_SYSTEM']
            res_scan['NOTE'] = np.where(
                (res_scan['DIFF'] > 0) & (res_scan['QTY_SYSTEM'] < 0), "STOCK MINUS",
                np.where(res_scan['DIFF'] > 0, "REAL +",
                np.where(res_scan['DIFF'] < 0, "SYSTEM +", "OK"))
            )

            ds_g = ds_grouped.copy()
            ds_g.columns = ['BIN_SCAN', 'SKU_SCAN', 'QTY_TOTAL_SCAN']

            dt_merged = dt.merge(ds_g, left_on=['BIN_CLEAN', 'SKU_CLEAN'], right_on=['BIN_SCAN', 'SKU_SCAN'], how='left')
            dt_merged['QTY SO'] = dt_merged['QTY_TOTAL_SCAN'].fillna(0)
            dt_merged['DIFF'] = dt_merged['QTY_SYS_NUM'] - dt_merged['QTY SO']
            dt_merged['NOTE'] = np.where(
                (dt_merged['DIFF'] < 0) & (dt_merged['QTY_SYS_NUM'] < 0), "STOCK MINUS",
                np.where(dt_merged['DIFF'] > 0, "SYSTEM +",
                np.where(dt_merged['DIFF'] < 0, "REAL +", "OK"))
            )

            cols_drop = ['BIN_CLEAN', 'SKU_CLEAN', 'QTY_SYS_NUM', 'BIN_SCAN', 'SKU_SCAN', 'QTY_TOTAL_SCAN']
            res_stock = dt_merged.drop(columns=[c for c in cols_drop if c in dt_merged.columns], errors='ignore')

            # 🌟 Pasang nama artikel sah dari Kolom E
            res_scan['ITEM NAME'] = res_scan['SKU'].map(map_dict).fillna("-")
            sku_col_stock = col_s if col_s in res_stock.columns else res_stock.columns[2]
            res_stock['ITEM NAME'] = res_stock[sku_col_stock].apply(clean_str).map(map_dict).fillna("-")

            # 🌟 Ambil juga Data Stock bernilai minus (< 0) yang TIDAK ada di Data Scan (QTY_SCAN = 0)
            unscanned_minus = dt_grouped.merge(ds_grouped[['BIN', 'SKU']].drop_duplicates(), on=['BIN', 'SKU'], how='left', indicator=True)
            unscanned_minus = unscanned_minus[(unscanned_minus['_merge'] == 'left_only') & (unscanned_minus['QTY_SYSTEM'] < 0)].drop(columns=['_merge']).copy()
            if not unscanned_minus.empty:
                unscanned_minus['QTY_SCAN'] = 0.0
                unscanned_minus['DIFF'] = unscanned_minus['QTY_SCAN'] - unscanned_minus['QTY_SYSTEM']
                unscanned_minus['NOTE'] = "STOCK MINUS"
                unscanned_minus['ITEM NAME'] = unscanned_minus['SKU'].map(map_dict).fillna("-")
                unscanned_minus = unscanned_minus[['BIN', 'SKU', 'QTY_SCAN', 'QTY_SYSTEM', 'DIFF', 'NOTE', 'ITEM NAME']]

            res_scan = sanitize_df(res_scan)
            res_stock = sanitize_df(res_stock)

            real_plus = res_scan[res_scan['NOTE'].isin(["REAL +", "STOCK MINUS"])].copy()
            if not unscanned_minus.empty:
                real_plus = sanitize_df(pd.concat([real_plus, unscanned_minus], ignore_index=True))
            system_plus = res_stock[res_stock['NOTE'] == "SYSTEM +"].copy()

            self.so_qty_real_plus.set(int(real_plus['DIFF'].sum()) if not real_plus.empty else 0)
            self.so_qty_sys_plus.set(int(system_plus['DIFF'].sum()) if not system_plus.empty else 0)

            # Simpan 100% data mentah untuk download Excel lengkap
            self._raw_df_so_scan = res_scan.copy()
            self._raw_df_so_stock = res_stock.copy()
            self._raw_df_so_real_plus = real_plus.copy()
            self._raw_df_so_sys_plus = system_plus.copy()
            self._so_map_dict = map_dict

            self.df_so_scan_headers.set(res_scan.columns.tolist())
            # 🌟 BATASI KE head(500) AGAR BROWSER TIDAK NGE-FREEZE SAAT RENDER TABEL!
            self.df_so_scan_rows.set(res_scan.head(500).fillna("").astype(str).values.tolist())
            self.df_so_stock_headers.set(res_stock.columns.tolist())
            self.df_so_stock_rows.set(res_stock.head(500).fillna("").astype(str).values.tolist())
            self.df_so_real_headers.set(real_plus.columns.tolist())
            self.df_so_real_rows.set(real_plus.head(500).fillna("").astype(str).values.tolist())
            self.df_so_sys_headers.set(system_plus.columns.tolist())
            self.df_so_sys_rows.set(system_plus.head(500).fillna("").astype(str).values.tolist())

            self.so_step1_done.set(True)
            return True, "Compare Step 1 Berhasil!"
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Gagal Compare Step 1: {e}"
     # ==========================================================================
    # STOCK OPNAME ANALYZER - STEP 2: ALLOCATION 4 PRIORITAS
    # ==========================================================================
    def run_so_step2(self, f_bin_cov, selected_bin_cov):
        try:
            if not self.so_step1_done():
                return False, "Jalankan Step 1 terlebih dahulu!"

            df_cov_raw = load_data_from_info(f_bin_cov)
            if df_cov_raw is None or df_cov_raw.empty:
                return False, "File BIN Coverage kosong!"

            import re
            if selected_bin_cov and len(selected_bin_cov) > 0:
                pattern = "|".join([re.escape(str(b).strip().upper()) for b in selected_bin_cov])
                mask = df_cov_raw.iloc[:, 1].astype(str).str.strip().str.upper().str.contains(pattern, na=False)
                df_cov = df_cov_raw[mask].copy()
            else:
                df_cov = df_cov_raw.copy()

            # Helper Penentu Ranking Prioritas BIN
            def get_bin_tier(bin_name):
                b = str(bin_name).strip().upper()
                if "KARANTINA" in b:
                    return 1  # Prioritas 2 (Coverage Karantina)
                elif "STAG" in b:
                    return 2  # Prioritas 3 (Coverage Staging/Stagging)
                else:
                    return 3  # Prioritas 4 (Coverage Lainnya)

            # 1. Pool Stok System +
            system_by_sku = {}
            if not self._raw_df_so_sys_plus.empty:
                for _, row in self._raw_df_so_sys_plus.iterrows():
                    b, s = str(row['BIN']).strip().upper(), str(row['SKU']).strip().upper()
                    q = float(row.get('DIFF', 0))
                    if q > 0:
                        if s not in system_by_sku: system_by_sku[s] = {}
                        system_by_sku[s][b] = system_by_sku[s].get(b, 0) + q

            # 2. Pool Stok BIN Coverage
            selected_bins = set(df_cov.iloc[:, 1].astype(str).str.strip().str.upper().unique())
            coverage_by_sku = {}
            for _, row in df_cov.iterrows():
                b_val, s_val = str(row.iloc[1]).strip().upper(), str(row.iloc[2]).strip().upper()
                if b_val in selected_bins:
                    try: val = float(row.iloc[9])
                    except: val = 0
                    if val > 0:
                        if s_val not in coverage_by_sku: coverage_by_sku[s_val] = {}
                        coverage_by_sku[s_val][b_val] = coverage_by_sku[s_val].get(b_val, 0) + val

            new_rows = []
            df_sys_updated = self._raw_df_so_sys_plus.copy() if not self._raw_df_so_sys_plus.empty else pd.DataFrame(columns=['BIN', 'SKU', 'DIFF', 'ITEM NAME'])
            sys_reduction = {}

            # Urutan: REAL + Normal diproses duluan, STOCK MINUS di akhir
            normal_real = self._raw_df_so_real_plus[self._raw_df_so_real_plus['NOTE'] == "REAL +"].copy() if not self._raw_df_so_real_plus.empty else pd.DataFrame()
            minus_real = self._raw_df_so_real_plus[self._raw_df_so_real_plus['NOTE'] == "STOCK MINUS"].copy() if not self._raw_df_so_real_plus.empty else pd.DataFrame()
            ordered_real = pd.concat([normal_real, minus_real], ignore_index=True)

            if not ordered_real.empty:
                for _, row in ordered_real.iterrows():
                    sku = str(row['SKU']).strip().upper()
                    diff_needed = float(row['DIFF'])

                    if diff_needed <= 0:
                        r_copy = row.to_dict()
                        r_copy.update({'BIN ALOKASI': '', 'QTY ALLOCATION': 0, 'STATUS': 'NO DIFF'})
                        new_rows.append(r_copy)
                        continue

                    remaining = diff_needed

                    # --- PRIORITAS 1: SYSTEM + ---
                    if sku in system_by_sku:
                        sorted_sys_bins = sorted(system_by_sku[sku].keys(), key=lambda b: (get_bin_tier(b), b))
                        for bin_src in sorted_sys_bins:
                            qty_avail = system_by_sku[sku][bin_src]
                            if remaining <= 0: break
                            if qty_avail > 0:
                                alloc = min(qty_avail, remaining)
                                r_alloc = row.to_dict()
                                r_alloc.update({
                                    'BIN ALOKASI': bin_src, 
                                    'QTY ALLOCATION': alloc, 
                                    'STATUS': 'FULL ALLOCATION' if alloc == remaining else 'PARTIAL ALLOCATION'
                                })
                                new_rows.append(r_alloc)
                                system_by_sku[sku][bin_src] -= alloc
                                sys_reduction[(bin_src, sku)] = sys_reduction.get((bin_src, sku), 0) + alloc
                                remaining -= alloc

                    # --- PRIORITAS 2, 3, & 4: BIN COVERAGE (KARANTINA -> STAGING -> LAINNYA) ---
                    if remaining > 0 and sku in coverage_by_sku:
                        sorted_cov_bins = sorted(coverage_by_sku[sku].keys(), key=lambda b: (get_bin_tier(b), b))
                        for bin_src in sorted_cov_bins:
                            qty_avail = coverage_by_sku[sku][bin_src]
                            if remaining <= 0: break
                            if qty_avail > 0:
                                alloc = min(qty_avail, remaining)
                                r_alloc = row.to_dict()
                                r_alloc.update({
                                    'BIN ALOKASI': bin_src, 
                                    'QTY ALLOCATION': alloc, 
                                    'STATUS': 'FULL ALLOCATION' if alloc == remaining else 'PARTIAL ALLOCATION'
                                })
                                new_rows.append(r_alloc)
                                coverage_by_sku[sku][bin_src] -= alloc
                                remaining -= alloc

                    if remaining > 0:
                        r_no = row.to_dict()
                        r_no.update({'DIFF': remaining, 'BIN ALOKASI': '', 'QTY ALLOCATION': 0, 'STATUS': 'NO ALLOCATION'})
                        new_rows.append(r_no)

            allocated = pd.DataFrame(new_rows) if new_rows else pd.DataFrame(columns=['BIN', 'SKU', 'QTY_SCAN', 'QTY_SYSTEM', 'DIFF', 'NOTE', 'BIN ALOKASI', 'QTY ALLOCATION', 'STATUS'])
            
            for (b, s), q in sys_reduction.items():
                if not df_sys_updated.empty and 'BIN' in df_sys_updated.columns and 'SKU' in df_sys_updated.columns:
                    mask = (df_sys_updated['BIN'].astype(str).str.upper() == b) & (df_sys_updated['SKU'].astype(str).str.upper() == s)
                    if mask.any(): df_sys_updated.loc[mask, 'DIFF'] -= q

            if 'SKU' in allocated.columns:
                allocated['ITEM NAME'] = allocated['SKU'].map(self._so_map_dict).fillna("-")

            # Set Up Real +
            filtered_setup = allocated[allocated['STATUS'].isin(['FULL ALLOCATION', 'PARTIAL ALLOCATION'])].copy() if not allocated.empty else pd.DataFrame()
            if not filtered_setup.empty:
                filtered_setup['BIN AWAL'] = filtered_setup['BIN ALOKASI']
                filtered_setup['BIN TUJUAN'] = filtered_setup['BIN']
                filtered_setup['QUANTITY'] = filtered_setup['QTY ALLOCATION']
                filtered_setup['NOTES'] = np.where(filtered_setup.get('NOTE', '') == "STOCK MINUS", "STOCK MINUS", "MISS LOCATION")
                df_setup_real = filtered_setup[['BIN AWAL', 'BIN TUJUAN', 'SKU', 'QUANTITY', 'NOTES']].copy()
            else:
                df_setup_real = pd.DataFrame(columns=['BIN AWAL', 'BIN TUJUAN', 'SKU', 'QUANTITY', 'NOTES'])

            # Recon Real + (NO ALLOCATION)
            filtered_no_alloc = allocated[allocated['STATUS'] == "NO ALLOCATION"].copy() if not allocated.empty else pd.DataFrame()
            if not filtered_no_alloc.empty:
                cols_r = [c for c in ['BIN', 'SKU', 'ITEM NAME', 'QTY_SCAN', 'QTY_SYSTEM', 'DIFF'] if c in filtered_no_alloc.columns]
                recon_real = filtered_no_alloc[cols_r].copy()
                recon_real['HASIL RECONCILIATION'] = ""
            else:
                recon_real = pd.DataFrame(columns=['BIN', 'SKU', 'ITEM NAME', 'QTY_SCAN', 'QTY_SYSTEM', 'DIFF', 'HASIL RECONCILIATION'])

            # Recon System + Outstanding
            if not df_sys_updated.empty and 'DIFF' in df_sys_updated.columns:
                outstanding = df_sys_updated[df_sys_updated['DIFF'] != 0].copy()
                outstanding['HASIL REKONSILIASI'] = ""
            else:
                outstanding = pd.DataFrame(columns=['BIN', 'SKU', 'QTY SYSTEM', 'DIFF', 'HASIL REKONSILIASI'])

            self._raw_df_so_alloc = allocated.copy()
            self._raw_df_so_sys_upd = df_sys_updated.copy()
            self._raw_df_so_setup_real = df_setup_real.copy()
            self._raw_df_so_rec_real = recon_real.copy()
            self._raw_df_so_rec_sys = outstanding.copy()

            self.df_so_alloc_headers.set(allocated.columns.tolist())
            self.df_so_alloc_rows.set(allocated.fillna("").astype(str).values.tolist())
            self.df_so_sys_upd_headers.set(df_sys_updated.columns.tolist())
            self.df_so_sys_upd_rows.set(df_sys_updated.fillna("").astype(str).values.tolist())
            self.df_so_setup_real_headers.set(df_setup_real.columns.tolist())
            self.df_so_setup_real_rows.set(df_setup_real.fillna("").astype(str).values.tolist())
            self.df_so_rec_real_headers.set(recon_real.columns.tolist())
            self.df_so_rec_real_rows.set(recon_real.fillna("").astype(str).values.tolist())
            self.df_so_rec_sys_headers.set(outstanding.columns.tolist())
            self.df_so_rec_sys_rows.set(outstanding.fillna("").astype(str).values.tolist())

            self.so_step2_done.set(True)

          # --- TAMBAHAN OTOMATISASI JIKA RECON KOSONG ---
            if recon_real.empty:
                self.so_step4_done.set(True)
                self.so_step4_setup_done.set(True)
            else:
                self.so_step4_done.set(False)

            if outstanding.empty:
                self.so_step5_done.set(True)
                self.so_qty_karantina.set(0)
                self.so_sku_karantina.set(0)
                self._raw_df_so_karantina = pd.DataFrame(columns=['BIN AWAL', 'BIN TUJUAN', 'SKU', 'QUANTITY', 'NOTES'])
            else:
                self.so_step5_done.set(False)

            return True, "Allocation & Recon Selesai!"
        except Exception as e:
            return False, f"Gagal Allocation Step 2: {e}"
    # --- SO STEP 4: FINAL ADJUSTMENT (TOLERAN JIKA REAL + RECON KOSONG) ---
    def run_so_step4(self, f_r4, f_s4, f_m5):
        try:
            import re

            def fast_read(file_info):
                if not file_info: return pd.DataFrame()
                path = file_info[0]["datapath"]
                name = file_info[0]["name"].lower()
                if name.endswith(('.xlsx', '.xls')):
                    try: return pd.read_excel(path, engine='calamine')
                    except Exception: return pd.read_excel(path, engine='openpyxl')
                elif name.endswith('.csv'):
                    return pd.read_csv(path)
                return pd.DataFrame()

            df_r = fast_read(f_r4)
            df_s = fast_read(f_s4)
            df_m5 = fast_read(f_m5)

            # Cek file wajib: Cek Stock Adj+ (df_s) dan Staging Inbound (df_m5)
            if df_s.empty or df_m5.empty:
                return False, "File Cek Stock Adj+ dan Staging Inbound wajib diupload!"

            # Jika df_r kosong (karena memang tidak ada Real+ Recon), buat dataframe dummy kosong
            if df_r.empty or len(df_r) == 0:
                df_r = pd.DataFrame(columns=['BIN', 'SKU', 'ITEM NAME', 'QTY_SCAN', 'QTY_SYSTEM', 'DIFF', 'HASIL RECONCILIATION'])

            def clean_series(series):
                return series.fillna('').astype(str).str.strip().str.upper().str.replace(r'\.0$', '', regex=True)

            # [BARU] Helper penyelarasan SKU untuk key pivot/lookup (SPE1010120 <-> 1010120 & nol di depan)
            def get_sku_match_key(val):
                if pd.isna(val) or val is None:
                    return ""
                s = str(val).strip().upper()
                if s.endswith('.0') and s[:-2].replace('.', '', 1).isdigit():
                    s = s[:-2]
                if s in ("", "NAN", "NONE"):
                    return ""
                if s.startswith("SPE"):
                    s = s[3:].strip()
                if re.match(r'^\d+(\.\d+)?$', s):
                    if '.' in s:
                        depan, belakang = s.split('.', 1)
                        depan_clean = depan.lstrip('0')
                        return f"{depan_clean if depan_clean != '' else '0'}.{belakang}"
                    s_clean = s.lstrip('0')
                    return s_clean if s_clean != "" else "0"
                return s

            b_s = clean_series(df_s.iloc[:, 1])
            s_s = df_s.iloc[:, 2].apply(get_sku_match_key)
            df_s['JOIN_KEY'] = b_s + "|" + s_s

            if df_r.shape[1] >= 2 and len(df_r) > 0:
                b_r = clean_series(df_r.iloc[:, 0])
                s_r = df_r.iloc[:, 1].apply(get_sku_match_key)
                df_r['JOIN_KEY'] = b_r + "|" + s_r
                q_r_val = pd.to_numeric(df_r.iloc[:, 6], errors='coerce').fillna(0.0) if df_r.shape[1] > 6 else pd.Series(0.0, index=df_r.index)
                mask_r_valid = (b_r != "") & (s_r != "")
                recon_map = dict(zip(df_r.loc[mask_r_valid, 'JOIN_KEY'], q_r_val[mask_r_valid]))
            else:
                df_r['JOIN_KEY'] = []
                recon_map = {}

            new_qty_so = df_s['JOIN_KEY'].map(recon_map)
            sys_qty = pd.to_numeric(df_s.iloc[:, 9], errors='coerce').fillna(0.0)
            so_clean = new_qty_so.fillna(0.0)
            needed_adj = np.where(sys_qty < 0, np.abs(sys_qty) + so_clean, np.abs(sys_qty - so_clean))
            new_diff = np.where(new_qty_so.notna(), needed_adj, np.nan)

            cols_to_keep = [i for i in range(len(df_s.columns)) if i not in [10, 11] and df_s.columns[i] != 'JOIN_KEY']
            df_final_stock = df_s.iloc[:, cols_to_keep].copy()
            df_final_stock.insert(10, "QTY SO", so_clean)
            df_final_stock.insert(11, "DIFF", new_diff)

            # Deteksi Missing Recon
            matched_keys = set(df_s.loc[new_qty_so.notna(), 'JOIN_KEY'])
            if 'JOIN_KEY' in df_r.columns and len(df_r) > 0:
                mask_not_matched = ~df_r['JOIN_KEY'].isin(matched_keys)
                if mask_not_matched.any():
                    df_missing_candidates = df_r[mask_not_matched].copy()
                    q_rec_cand = pd.to_numeric(df_missing_candidates.iloc[:, 6], errors='coerce').fillna(0.0) if df_missing_candidates.shape[1] > 6 else pd.Series(0.0, index=df_missing_candidates.index)
                    q_sys_cand = pd.to_numeric(df_missing_candidates.iloc[:, 4], errors='coerce').fillna(0.0) if df_missing_candidates.shape[1] > 4 else pd.Series(0.0, index=df_missing_candidates.index)
                    val_mask = (q_rec_cand > 0) | (q_sys_cand < 0)
                    df_missing = df_missing_candidates[val_mask].copy()
                    df_missing['FINAL_RECON_QTY'] = q_rec_cand[val_mask]
                    df_missing['QTY_SYSTEM'] = q_sys_cand[val_mask]
                else:
                    df_missing = pd.DataFrame(columns=df_r.columns.tolist() + ['FINAL_RECON_QTY', 'QTY_SYSTEM'])
            else:
                df_missing = pd.DataFrame(columns=['BIN', 'SKU', 'FINAL_RECON_QTY', 'QTY_SYSTEM'])

            df_final_stock.drop(columns=['JOIN_KEY'], errors='ignore', inplace=True)
            df_missing.drop(columns=['JOIN_KEY'], errors='ignore', inplace=True)

            def find_col(df_target, keywords, default_idx):
                for col in df_target.columns:
                    col_str = str(col).strip().upper()
                    if any(k in col_str for k in keywords): return col
                return df_target.columns[default_idx]

            col_bin_stock = find_col(df_final_stock, ['BIN', 'LOKASI', 'RAK'], 1)
            col_sku_stock = find_col(df_final_stock, ['SKU', 'ITEM CODE', 'BARCODE'], 2)
            col_qty_sys = find_col(df_final_stock, ['QTY SYSTEM', 'QTY SYS', 'SYSTEM QTY'], 9)

            q_so_v = pd.to_numeric(df_final_stock["QTY SO"], errors='coerce').fillna(0.0)
            q_sys_v = pd.to_numeric(df_final_stock[col_qty_sys], errors='coerce').fillna(0.0)
            diff_v = pd.to_numeric(df_final_stock["DIFF"], errors='coerce')
            mask_plus = ((q_so_v > q_sys_v) | (q_sys_v < 0)) & (diff_v.notna()) & (diff_v > 0)

            pivot_dfs, setup_records = [], []
            if mask_plus.any():
                df_plus = df_final_stock[mask_plus]
                sku_disp_p = clean_series(df_plus[col_sku_stock])
                sku_key_p = df_plus[col_sku_stock].apply(get_sku_match_key)
                diff_clean_p = pd.to_numeric(df_plus["DIFF"], errors='coerce').fillna(0.0)
                bin_dest_p = df_plus[col_bin_stock].fillna('').astype(str).str.strip().str.upper()

                pivot_dfs.append(pd.DataFrame({'SKU_KEY_TEMP': sku_key_p.tolist(), 'QTY_TOTAL': diff_clean_p.tolist()}))
                for b_tgt, s_val, q_val in zip(bin_dest_p, sku_disp_p, diff_clean_p.round().astype(int)):
                    if b_tgt not in ['STAGING INBOUND', ''] and q_val > 0 and s_val != "":
                        setup_records.append({'BIN AWAL': 'STAGING INBOUND', 'BIN TUJUAN': b_tgt, 'SKU': s_val, 'QUANTITY': q_val, 'NOTES': 'SET UP REAL +'})

            # [BARU] Pivot & Sum file Staging Inbound (df_m5) per SKU (bukan drop_duplicates)
            orig_inb_cols = [c for c in df_m5.columns]
            inbound_master = df_m5.copy()
            col_sku_inb = next((c for c in inbound_master.columns if 'SKU' in str(c).upper()), inbound_master.columns[2])
            inbound_master[col_sku_inb] = clean_series(inbound_master[col_sku_inb])
            inbound_master['SKU_JOIN'] = inbound_master[col_sku_inb].apply(get_sku_match_key)
            inbound_master = inbound_master[inbound_master['SKU_JOIN'] != ''].copy()

            qty_inb_cols = [
                c for c in orig_inb_cols
                if any(k in str(c).strip().upper() for k in ['QTY SYSTEM', 'QTY SYS', 'SYSTEM QTY', 'QTY_SYSTEM', 'QTY SO', 'QTY_SO'])
            ]
            for qc in qty_inb_cols:
                inbound_master[qc] = pd.to_numeric(inbound_master[qc], errors='coerce').fillna(0)

            agg_rules = {c: ('sum' if c in qty_inb_cols else 'first') for c in orig_inb_cols}
            m_clean = inbound_master.groupby('SKU_JOIN', as_index=False, sort=False).agg(agg_rules)
            inbound_skus_set = set(m_clean['SKU_JOIN'].unique())

            single_list = []
            if not df_missing.empty and len(df_missing) > 0:
                col_b_m = df_missing.columns[0]
                col_s_m = df_missing.columns[1]
                s_rec_disp = clean_series(df_missing[col_s_m])
                s_rec_key = df_missing[col_s_m].apply(get_sku_match_key)
                q_r_series = pd.to_numeric(df_missing['FINAL_RECON_QTY'], errors='coerce').fillna(0.0)
                q_s_series = pd.to_numeric(df_missing['QTY_SYSTEM'], errors='coerce').fillna(0.0)
                q_calc_series = pd.Series(np.where(q_s_series < 0, np.abs(q_s_series) + q_r_series, q_r_series - q_s_series), index=df_missing.index)
                mask_calc_valid = (q_calc_series > 0) & (s_rec_key != "")

                if mask_calc_valid.any():
                    df_miss_sub = df_missing[mask_calc_valid].copy()
                    s_valid_disp = s_rec_disp[mask_calc_valid]
                    s_valid_key = s_rec_key[mask_calc_valid]
                    q_valid_series = q_calc_series[mask_calc_valid]
                    b_targets_m = df_miss_sub[col_b_m].fillna('').astype(str).str.strip().str.upper()
                    is_in_inbound = s_valid_key.isin(inbound_skus_set)

                    if is_in_inbound.any():
                        pivot_dfs.append(pd.DataFrame({'SKU_KEY_TEMP': s_valid_key[is_in_inbound].tolist(), 'QTY_TOTAL': q_valid_series[is_in_inbound].tolist()}))
                    not_in_inbound = ~is_in_inbound
                    if not_in_inbound.any():
                        df_single_add = df_miss_sub[not_in_inbound]
                        b_vals = df_single_add[col_b_m].fillna('').astype(str).tolist()
                        s_vals = s_valid_disp[not_in_inbound].tolist()
                        q_vals = q_valid_series[not_in_inbound].round().astype(int).tolist()
                        for b_val, s_val, q_val in zip(b_vals, s_vals, q_vals):
                            single_list.append({'BIN': b_val, 'SKU': s_val, 'QTY ADJ': q_val})

                    for b_tgt, s_val, q_val in zip(b_targets_m, s_valid_disp, q_valid_series.round().astype(int)):
                        if b_tgt != 'STAGING INBOUND' and q_val > 0 and s_val != "":
                            setup_records.append({'BIN AWAL': 'STAGING INBOUND', 'BIN TUJUAN': b_tgt, 'SKU': s_val, 'QUANTITY': q_val, 'NOTES': 'SET UP REAL +'})

            df_mult_res = pd.DataFrame()
            if pivot_dfs:
                df_p = pd.concat(pivot_dfs, ignore_index=True)
                df_p_g = df_p.groupby('SKU_KEY_TEMP', as_index=False)['QTY_TOTAL'].sum()
                mask_has_m = df_p_g['SKU_KEY_TEMP'].isin(inbound_skus_set)
                if (~mask_has_m).any():
                    df_miss_m = df_p_g[~mask_has_m]
                    for m_s, m_q in zip(df_miss_m['SKU_KEY_TEMP'], df_miss_m['QTY_TOTAL']):
                        single_list.append({'BIN': 'STAGING INBOUND (MISS MASTER)', 'SKU': m_s, 'QTY ADJ': m_q})
                df_p_val = df_p_g[mask_has_m]
                if not df_p_val.empty:
                    df_mult_res = df_p_val.merge(m_clean, left_on='SKU_KEY_TEMP', right_on='SKU_JOIN', how='inner')
                    col_t_so = next(
                        (c for c in df_mult_res.columns if str(c).strip().upper() in ['QTY SO', 'QTY_SO']),
                        next((c for c in df_mult_res.columns if 'QTY SO' in str(c).upper()), None)
                    )
                    if col_t_so: df_mult_res[col_t_so] = df_mult_res['QTY_TOTAL']
                    else: df_mult_res['QTY SO'] = df_mult_res['QTY_TOTAL']
                    df_mult_res.drop(columns=['SKU_KEY_TEMP', 'QTY_TOTAL', 'SKU_JOIN'], errors='ignore', inplace=True)
                    ordered_cols = [c for c in orig_inb_cols if c in df_mult_res.columns]
                    if 'QTY SO' in df_mult_res.columns and 'QTY SO' not in ordered_cols:
                        ordered_cols.append('QTY SO')
                    df_mult_res = df_mult_res[ordered_cols].copy()

            df_sing_res = pd.DataFrame(single_list) if single_list else pd.DataFrame(columns=['BIN', 'SKU', 'QTY ADJ'])
            df_setup4 = pd.DataFrame(setup_records).groupby(['BIN AWAL', 'BIN TUJUAN', 'SKU', 'NOTES'], as_index=False)['QUANTITY'].sum() if setup_records else pd.DataFrame(columns=['BIN AWAL', 'BIN TUJUAN', 'SKU', 'QUANTITY', 'NOTES'])

            self._raw_df_so_mult = df_mult_res.copy()
            self._raw_df_so_sing = df_sing_res.copy()
            self._raw_df_so_res4 = df_final_stock.copy()
            self._raw_df_so_miss4 = df_missing.copy()
            self._raw_df_so_setup4 = df_setup4.copy()

            self.df_so_mult_headers.set(df_mult_res.columns.tolist())
            self.df_so_mult_rows.set(df_mult_res.fillna("").astype(str).values.tolist())
            self.df_so_sing_headers.set(df_sing_res.columns.tolist())
            self.df_so_sing_rows.set(df_sing_res.fillna("").astype(str).values.tolist())
            self.df_so_res4_headers.set(df_final_stock.columns.tolist())
            self.df_so_res4_rows.set(df_final_stock.fillna("").astype(str).values.tolist())
            self.df_so_miss4_headers.set(df_missing.columns.tolist())
            self.df_so_miss4_rows.set(df_missing.fillna("").astype(str).values.tolist())
            self.df_so_setup4_headers.set(df_setup4.columns.tolist())
            self.df_so_setup4_rows.set(df_setup4.fillna("").astype(str).values.tolist())

            self.so_step4_done.set(True)
            self.so_step4_setup_done.set(True)
            return True, "Final Adjustment Step 4 Selesai!"
        except Exception as e:
            return False, f"Gagal Step 4: {e}"

    # --- SO STEP 5: RECON SYSTEM + (ANTI ERROR BILA KOSONG) ---
    def run_so_step5(self, f_k6=None, f_adj6=None):
        try:
            # Jika memang tidak ada item system+ outstanding dari step 3
            if self._raw_df_so_rec_sys.empty or len(self._raw_df_so_rec_sys) == 0:
                df_karantina = pd.DataFrame(columns=['BIN AWAL', 'BIN TUJUAN', 'SKU', 'QUANTITY', 'NOTES'])
                df_check = pd.DataFrame(columns=['BIN', 'SKU', 'QTY_SYSTEM_J', 'QTY_RECON_N', 'SELISIH'])
                self.so_qty_karantina.set(0)
                self.so_sku_karantina.set(0)
                self._raw_df_so_karantina = df_karantina.copy()
                self._raw_df_so_check5 = df_check.copy()
                self.df_so_karantina_headers.set(df_karantina.columns.tolist())
                self.df_so_karantina_rows.set([])
                self.df_so_check5_headers.set(df_check.columns.tolist())
                self.df_so_check5_rows.set([])
                self.so_step5_done.set(True)
                return True, "Tidak ada data System + yang perlu dikarantina."

            df_outstanding = load_data_from_info(f_k6) if f_k6 else pd.DataFrame()
            df_recon = load_data_from_info(f_adj6) if f_adj6 else pd.DataFrame()

            if df_outstanding.empty or len(df_outstanding) == 0:
                df_karantina = pd.DataFrame(columns=['BIN AWAL', 'BIN TUJUAN', 'SKU', 'QUANTITY', 'NOTES'])
                df_check = pd.DataFrame(columns=['BIN', 'SKU', 'QTY_SYSTEM_J', 'QTY_RECON_N', 'SELISIH'])
                self.so_qty_karantina.set(0)
                self.so_sku_karantina.set(0)
                self._raw_df_so_karantina = df_karantina.copy()
                self._raw_df_so_check5 = df_check.copy()
                self.df_so_karantina_headers.set(df_karantina.columns.tolist())
                self.df_so_karantina_rows.set([])
                self.df_so_check5_headers.set(df_check.columns.tolist())
                self.df_so_check5_rows.set([])
                self.so_step5_done.set(True)
                return True, "Data System + Recon kosong / tidak ada selisih."

            def clean_val(x):
                if pd.isna(x): return ""
                s = str(x).strip().upper()
                if s.startswith("SPE"): s = s[3:].strip()
                if s.endswith('.0'): s = s[:-2]
                return s

            sys_map = {}
            if not df_recon.empty:
                for _, row in df_recon.iterrows():
                    try:
                        k_sys = f"{clean_val(row.iloc[1])}|{clean_val(row.iloc[2])}"
                        val_sys = pd.to_numeric(row.iloc[9], errors='coerce')
                        sys_map[k_sys] = val_sys if not pd.isna(val_sys) else 0
                    except: continue

            recon_map = {}
            for _, row in df_outstanding.iterrows():
                try:
                    k_rec = f"{clean_val(row.iloc[1])}|{clean_val(row.iloc[2])}"
                    val_rec = pd.to_numeric(row.iloc[13], errors='coerce') if df_outstanding.shape[1] > 13 else pd.to_numeric(row.iloc[-1], errors='coerce')
                    recon_map[k_rec] = val_rec if not pd.isna(val_rec) else 0
                except: continue

            audit_results, karantina_results = [], []
            for _, row in df_outstanding.iterrows():
                bin_val, sku_val = row.iloc[1], row.iloc[2]
                key = f"{clean_val(bin_val)}|{clean_val(sku_val)}"
                q_sys = sys_map.get(key, 0)
                q_rec = recon_map.get(key, 0)
                diff = q_sys - q_rec

                if diff != 0:
                    audit_results.append({'BIN': bin_val, 'SKU': sku_val, 'QTY_SYSTEM_J': q_sys, 'QTY_RECON_N': q_rec, 'SELISIH': diff})
                    if diff > 0:
                        karantina_results.append({"BIN AWAL": bin_val, "BIN TUJUAN": "KARANTINA", "SKU": sku_val, "QUANTITY": diff, "NOTES": "NOT FOUND"})

            df_karantina = pd.DataFrame(karantina_results) if karantina_results else pd.DataFrame(columns=['BIN AWAL', 'BIN TUJUAN', 'SKU', 'QUANTITY', 'NOTES'])
            df_check = pd.DataFrame(audit_results) if audit_results else pd.DataFrame(columns=['BIN','SKU','QTY_SYSTEM_J','QTY_RECON_N','SELISIH'])

            self.so_qty_karantina.set(int(df_karantina['QUANTITY'].sum()) if not df_karantina.empty and 'QUANTITY' in df_karantina.columns else 0)
            self.so_sku_karantina.set(df_karantina['SKU'].nunique() if not df_karantina.empty and 'SKU' in df_karantina.columns else 0)

            self._raw_df_so_karantina = df_karantina.copy()
            self._raw_df_so_check5 = df_check.copy()
            self.df_so_karantina_headers.set(df_karantina.columns.tolist())
            self.df_so_karantina_rows.set(df_karantina.fillna("").astype(str).values.tolist())
            self.df_so_check5_headers.set(df_check.columns.tolist())
            self.df_so_check5_rows.set(df_check.fillna("").astype(str).values.tolist())

            self.so_step5_done.set(True)
            return True, "Analisis Karantina Step 5 Selesai!"
        except Exception as e:
            return False, f"Gagal Step 5: {e}"

    # --- SO STEP 6A: MISS LOCATION (ANTI ERROR BILA KOSONG) ---
    def run_so_step6_miss_loc(self):
        try:
            data_src = self._raw_df_so_setup_real if not self._raw_df_so_setup_real.empty else self._raw_df_so_setup4
            columns_ref = ["BIN SYSTEM +", "BIN REAL +", "SKU", "QTY MISS LOC."]

            if data_src.empty or len(data_src) == 0:
                df_out = pd.DataFrame(columns=columns_ref)
                df_sum = pd.DataFrame({"METRIC": ["Total SKU Miss Loc", "Total Qty Miss Loc"], "VALUE": [0, 0]})
                self.so_sku_miss_loc.set(0)
                self.so_qty_miss_loc.set(0)
            else:
                df_out = data_src.iloc[:, 0:4].copy()
                df_out.columns = columns_ref
                df_out["QTY MISS LOC."] = pd.to_numeric(df_out["QTY MISS LOC."], errors='coerce').fillna(0)
                count_sku = df_out["SKU"].nunique()
                count_qty = int(df_out["QTY MISS LOC."].sum())
                df_sum = pd.DataFrame({"METRIC": ["Total SKU Miss Loc", "Total Qty Miss Loc"], "VALUE": [count_sku, count_qty]})
                self.so_sku_miss_loc.set(count_sku)
                self.so_qty_miss_loc.set(count_qty)

            self._raw_df_so_miss_loc = df_out.copy()
            self._raw_df_so_sum_miss = df_sum.copy()
            self.df_so_miss_loc_headers.set(df_out.columns.tolist())
            self.df_so_miss_loc_rows.set(df_out.fillna("").astype(str).values.tolist())
            self.df_so_sum_miss_headers.set(df_sum.columns.tolist())
            self.df_so_sum_miss_rows.set(df_sum.fillna("").astype(str).values.tolist())

            self.so_step6a_done.set(True)
            return True, "Miss Location Report Berhasil Dibuat!"
        except Exception as e:
            return False, f"Gagal Miss Location: {e}"

    def run_so_step6_summary_adj(self, f_plus=None, f_minus=None):
        try:
            cols_header = ["BIN", "SKU", "BRAND", "ITEM NAME", "VARIANT", "SUB KATEGORI", "HARGA BELI", "HARGA JUAL", "QTY SYSTEM", "QTY SO", "VALUE ADJ", "STATUS ADJ"]

            active_plus = load_data_from_info(f_plus) if f_plus else self._raw_df_so_mult
            active_minus = load_data_from_info(f_minus) if f_minus else None

            has_plus = active_plus is not None and not active_plus.empty
            has_minus = active_minus is not None and not active_minus.empty

            # Perbaikan: Hanya tolak jika KEDUA-DUANYA kosong
            if not has_plus and not has_minus:
                return False, "Tidak ada data Stock Adj (+) maupun Adj (-) yang ditemukan untuk dihitung!"

            def process_data(df, status):
                if df is None or (isinstance(df, pd.DataFrame) and df.empty):
                    return pd.DataFrame(columns=cols_header)
                temp = df.iloc[:, 1:11].copy()
                temp.columns = cols_header[:10]
                for col in ["HARGA BELI", "QTY SO", "QTY SYSTEM"]:
                    temp[col] = pd.to_numeric(temp[col], errors='coerce').fillna(0)
                temp["VALUE ADJ"] = (temp["QTY SO"] - temp["QTY SYSTEM"]) * temp["HARGA BELI"]
                temp["STATUS ADJ"] = status
                return temp

            df_adj_plus = process_data(active_plus, "ADJ +") if has_plus else pd.DataFrame(columns=cols_header)
            df_adj_minus = process_data(active_minus, "ADJ -") if has_minus else pd.DataFrame(columns=cols_header)
            df_final = pd.concat([df_adj_plus, df_adj_minus], ignore_index=True)

            val_plus = df_adj_plus["VALUE ADJ"].sum() if not df_adj_plus.empty else 0
            val_minus = df_adj_minus["VALUE ADJ"].sum() if not df_adj_minus.empty else 0
            qty_plus = (df_adj_plus["QTY SO"] - df_adj_plus["QTY SYSTEM"]).abs().sum() if not df_adj_plus.empty else 0
            qty_minus = -(df_adj_minus["QTY SO"] - df_adj_minus["QTY SYSTEM"]).abs().sum() if not df_adj_minus.empty else 0

            df_sum = pd.DataFrame({
                "METRIC": ["Total SKU Adj.", "Total Value Adj. +", "Total Value Adj. -", "Total QTY Adj. +", "Total QTY Adj. -", "Total Value", "Total QTY"],
                "VALUE": [len(df_final[df_final["SKU"].astype(str).str.strip() != ""]), val_plus, val_minus, qty_plus, qty_minus, val_plus + val_minus, qty_plus + qty_minus]
            })

            self.so_adj_val_p.set(val_plus)
            self.so_adj_val_m.set(val_minus)
            self.so_adj_val_net.set(val_plus + val_minus)
            self.so_adj_qty_p.set(int(qty_plus))
            self.so_adj_qty_m.set(int(qty_minus))
            self.so_adj_sku_tot.set(len(df_final))

            self._raw_df_so_adj_detail = df_final.copy()
            self._raw_df_so_adj_sum = df_sum.copy()

            self.df_so_adj_detail_headers.set(df_final.columns.tolist())
            self.df_so_adj_detail_rows.set(df_final.fillna("").astype(str).values.tolist())
            self.df_so_adj_sum_headers.set(df_sum.columns.tolist())
            self.df_so_adj_sum_rows.set(df_sum.fillna("").astype(str).values.tolist())

            self.so_step6b_done.set(True)
            return True, "Summary Adjustment Berhasil Dibuat!"
        except Exception as e:
            return False, f"Gagal Summary Adjustment: {e}"
# ==========================================================================
    # JUSTIFICATION SO - NON REVERSAL (LOGIKA KESALAHAN ADJ DI-TAKE OUT)
    # ==========================================================================
    def process_justification_so(self, f_case, f_track, f_all_stock, f_scan=None):
        try:
            df_case = load_data_from_info(f_case)
            df_tracking = load_data_from_info(f_track)
            df_all_stock = load_data_from_info(f_all_stock)
            df_scan = load_data_from_info(f_scan) if f_scan else None

            if df_case.empty or df_tracking.empty or df_all_stock.empty:
                return False, "File Adjustment, Summary Stock, dan All Data Stock wajib diupload!"

            res = df_case.copy()
            res.columns = [str(c).upper().strip() for c in res.columns]

            df_tracking = df_tracking.copy()
            df_tracking.columns = [str(c).upper().strip() for c in df_tracking.columns]

            df_all_stock = df_all_stock.copy()
            df_all_stock.columns = [str(c).upper().strip() for c in df_all_stock.columns]

            sku_col_case = 'SKU' if 'SKU' in res.columns else res.columns[2]
            qty_sys_col_case = 'QTY SYSTEM' if 'QTY SYSTEM' in res.columns else res.columns[9]
            qty_so_col_case = 'QTY SO' if 'QTY SO' in res.columns else res.columns[10]

            res['SKU_KEY_JOIN'] = res[sku_col_case].astype(str).str.split('.').str[0].str.strip().str.upper()

            # Aggregasi Tracking
            sku_col_track = df_tracking.columns[2]
            track_agg = df_tracking.groupby(sku_col_track).agg({
                df_tracking.columns[4]: 'sum',
                df_tracking.columns[5]: 'sum',
                df_tracking.columns[6]: 'sum',
                df_tracking.columns[7]: 'sum',
                df_tracking.columns[8]: 'sum',
                df_tracking.columns[9]: 'sum',
                df_tracking.columns[10]: 'sum',
                df_tracking.columns[11]: 'sum',
                df_tracking.columns[12]: 'sum',
                df_tracking.columns[13]: 'sum',
                df_tracking.columns[14]: 'sum'
            }).reset_index()

            track_agg.columns = [
                'SKU_KEY', 'BEGINNING STOCK', '_F_STOCK_IN', '_G_ADJ_IN', '_H_TRF_IN',
                '_I_DRAFT_IN', '_J_SALES', '_K_ADJ_OUT', '_L_DRAFT_OUT', '_M_TRF_OUT',
                '_N_ENDING_STOCK', '_O_CURR_STOCK'
            ]
            track_agg['SKU_KEY'] = track_agg['SKU_KEY'].astype(str).str.split('.').str[0].str.strip().str.upper()

            # Aggregasi All Data Stock
            sku_col_all = df_all_stock.columns[2]
            qty_sys_col_all = df_all_stock.columns[9]
            all_stock_agg = df_all_stock.groupby(sku_col_all).agg({qty_sys_col_all: 'sum'}).reset_index()
            all_stock_agg.columns = ['SKU_KEY_ALL', '_QTY_SYS_ALL']
            all_stock_agg['SKU_KEY_ALL'] = all_stock_agg['SKU_KEY_ALL'].astype(str).str.split('.').str[0].str.strip().str.upper()

            # Merge Data
            res = res.merge(track_agg, left_on='SKU_KEY_JOIN', right_on='SKU_KEY', how='left').fillna(0)
            res = res.merge(all_stock_agg, left_on='SKU_KEY_JOIN', right_on='SKU_KEY_ALL', how='left').fillna(0)

            res['BEGINNING STOCK'] = res['BEGINNING STOCK']
            res['ENDING STOCK'] = res['_N_ENDING_STOCK']
            res['CURRENT STOCK'] = res['_O_CURR_STOCK']
            res['TOTAL_STOCKIN'] = res['_F_STOCK_IN']
            res['TOTAL_ADJ_PLUS'] = res['_G_ADJ_IN']
            res['TOTAL TRF_IN'] = res['_H_TRF_IN']
            res['TOTAL DRAFT_TRF_IN'] = res['_I_DRAFT_IN']
            res['TOTAL SALES'] = res['_J_SALES']
            res['TOTAL_ADJ_MINUS'] = res['_K_ADJ_OUT']
            res['TOTAL DRAFT_TRF_OUT'] = res['_L_DRAFT_OUT']
            res['TOTAL TRF_OUT'] = res['_M_TRF_OUT']
            res['QTY SYSTEM ALL'] = res['_QTY_SYS_ALL']
            res['GAP ADJUSMENT'] = res['TOTAL_ADJ_PLUS'] - res['TOTAL_ADJ_MINUS']

            if df_scan is not None and not df_scan.empty:
                df_scan_copy = df_scan.copy()
                sku_col_scan = df_scan_copy.columns[1]
                qty_col_scan = df_scan_copy.columns[2]
                scan_agg = df_scan_copy.groupby(sku_col_scan).agg({qty_col_scan: 'sum'}).reset_index()
                scan_agg.columns = ['SKU_KEY_SCAN', 'REAL_QTY_SCAN']
                scan_agg['SKU_KEY_SCAN'] = scan_agg['SKU_KEY_SCAN'].astype(str).str.split('.').str[0].str.strip().str.upper()
                res = res.merge(scan_agg, left_on='SKU_KEY_JOIN', right_on='SKU_KEY_SCAN', how='left').fillna(0)
                res['REAL QTY'] = res['REAL_QTY_SCAN']
                res = res.drop(columns=['SKU_KEY_SCAN', 'REAL_QTY_SCAN'], errors='ignore')
            else:
                res['REAL QTY'] = (
                    res['BEGINNING STOCK'] + res['TOTAL_STOCKIN'] + res['TOTAL TRF_IN']
                    - res['TOTAL SALES'] - res['TOTAL TRF_OUT'] - res['TOTAL DRAFT_TRF_OUT']
                )

            def run_formula_non_reversal(row):
                try:
                    qty_sys_row = round(float(row[qty_sys_col_case]), 2)
                    qty_so_row = round(float(row[qty_so_col_case]), 2)
                    begin_stock = round(float(row['BEGINNING STOCK']), 2)
                    stock_in = round(float(row['TOTAL_STOCKIN']), 2)
                    trf_in = round(float(row['TOTAL TRF_IN']), 2)
                    sales = round(float(row['TOTAL SALES']), 2)
                    trf_out = round(float(row['TOTAL TRF_OUT']), 2)
                    gap_adj = round(float(row['GAP ADJUSMENT']), 2)
                    curr_stock = round(float(row['CURRENT STOCK']), 2)
                    qty_sys_all = round(float(row['QTY SYSTEM ALL']), 2)
                    draft_in = round(float(row['TOTAL DRAFT_TRF_IN']), 2)
                    draft_out = round(float(row['TOTAL DRAFT_TRF_OUT']), 2)
                    ending_stock = round(float(row['ENDING STOCK']), 2)
                    real_qty = round(float(row['REAL QTY']), 2)

                    # 1. Kesalahan System (Begin Stock Minus)
                    if qty_so_row > qty_sys_row and begin_stock < 0:
                        if gap_adj > 0 and gap_adj < abs(begin_stock): return "KESALAHAN SYSTEM (BEGIN STOCK -)"
                        elif gap_adj == 0: return "KESALAHAN SYSTEM (BEGIN STOCK -)"

                    # 2. Kesalahan System (Ending Stock != Total Stock Multiple)
                    if gap_adj == 0 and begin_stock == 0:
                        if ending_stock == real_qty == curr_stock:
                            if qty_sys_all < ending_stock: return "KESALAHAN SYSTEM"

                    # 3. Kesalahan System (Mismatch Real QTY dengan Ending Stock)
                    if qty_so_row > qty_sys_row and begin_stock >= 0 and gap_adj == 0 and draft_in == 0 and draft_out == 0:
                        mutasi_bersih = round(begin_stock + (stock_in + trf_in) - (sales + trf_out), 2)
                        if mutasi_bersih != ending_stock: return "KESALAHAN SYSTEM"

                    # 4. Kesalahan System (Stock System Lost)
                    if gap_adj == 0:
                        if qty_sys_row > qty_so_row:
                            diff = qty_sys_row - qty_so_row
                            if round(qty_sys_all - diff, 2) == curr_stock: return "KESALAHAN SYSTEM"
                        elif qty_sys_row < qty_so_row:
                            diff = qty_so_row - qty_sys_row
                            if round(qty_sys_all + diff, 2) == curr_stock: return "KESALAHAN SYSTEM"

                    # 5. Kesalahan RTO
                    if draft_in > 0 or draft_out > 0: return "KESALAHAN RTO"

                    # 6. Cek Rekonsiliasi
                    if qty_sys_all == curr_stock: return "CEK HASIL REKONSILIASI"

                    return "UNDEFINED"
                except:
                    return "ERROR DATA"

            res['JUSTIFICATION'] = res.apply(run_formula_non_reversal, axis=1)

            ordered_headers = [
                'IDENTIFY', 'BIN', 'SKU', 'BRAND', 'ITEM NAME', 'VARIANT', 'SUB KATEGORI',
                'HARGA BELI', 'HARGA JUAL', 'QTY SYSTEM', 'QTY SO',
                'BEGINNING STOCK', 'TOTAL_STOCKIN', 'TOTAL_ADJ_PLUS', 'TOTAL TRF_IN',
                'TOTAL DRAFT_TRF_IN', 'TOTAL SALES', 'TOTAL_ADJ_MINUS', 'TOTAL DRAFT_TRF_OUT',
                'TOTAL TRF_OUT', 'ENDING STOCK', 'REAL QTY', 'CURRENT STOCK',
                'QTY SYSTEM ALL', 'GAP ADJUSMENT', 'JUSTIFICATION'
            ]

            drop_cols = ['SKU_KEY_JOIN', 'SKU_KEY', 'SKU_KEY_ALL', '_F_STOCK_IN', '_G_ADJ_IN', '_H_TRF_IN', '_I_DRAFT_IN', '_J_SALES', '_K_ADJ_OUT', '_L_DRAFT_OUT', '_M_TRF_OUT', '_N_ENDING_STOCK', '_O_CURR_STOCK', '_QTY_SYS_ALL']
            res = res.drop(columns=[c for c in drop_cols if c in res.columns], errors='ignore')
            final_df = res[[c for c in ordered_headers if c in res.columns]].copy()

            self.jso_c_undef.set(len(final_df[final_df['JUSTIFICATION'] == "UNDEFINED"]))
            self.jso_c_sys.set(len(final_df[final_df['JUSTIFICATION'].isin(["KESALAHAN SYSTEM", "KESALAHAN SYSTEM (BEGIN STOCK -)"])]))
            self.jso_c_adj.set(0)
            self.jso_c_rto.set(len(final_df[final_df['JUSTIFICATION'] == "KESALAHAN RTO"]))
            self.jso_c_rekon.set(len(final_df[final_df['JUSTIFICATION'] == "CEK HASIL REKONSILIASI"]))

            self._raw_df_jso_res = final_df.copy()
            self.df_jso_headers.set(final_df.columns.tolist())
            self.df_jso_rows.set(final_df.fillna("").astype(str).values.tolist())
            self.jso_processed.set(True)
            return True, f"Justifikasi Non Reversal Selesai! ({len(final_df):,} Baris Diproses)"
        except Exception as e:
            return False, f"Gagal Justifikasi SO Non Reversal: {e}"

# ==========================================================================
    # JUSTIFICATION SO - REVERSAL (DIPERBAIKI: LOGIKA WAJIB BERLAWANAN ARAH)
    # ==========================================================================
    def process_justification_reversal(self, f_case, f_pbi, start_date=None, end_date=None):
        try:
            df_case = load_data_from_info(f_case)
            df_pbi_raw = load_data_from_info(f_pbi)

            if df_case.empty or df_pbi_raw.empty:
                return False, "Kedua file (Multiple Adjustment & File PBI) wajib diupload!"

            if df_pbi_raw.shape[1] < 17:
                return False, "File PBI minimal harus 17 kolom (Kolom A=No Adj, C=SKU, E=Datetime, Q=Qty)!"

            # Simpan data asli untuk tab download multiple
            df_case_original = df_case.copy()

            res = df_case.copy()
            res.columns = [str(c).upper().strip() for c in res.columns]

            sku_col_case = 'SKU' if 'SKU' in res.columns else res.columns[2]
            qty_sys_col = 'QTY SYSTEM' if 'QTY SYSTEM' in res.columns else res.columns[9]
            qty_so_col = 'QTY SO' if 'QTY SO' in res.columns else res.columns[10]

            res['CLEAN_SKU'] = res[sku_col_case].astype(str).str.split('.').str[0].str.strip().str.upper()
            res[qty_sys_col] = pd.to_numeric(res[qty_sys_col], errors='coerce').fillna(0)
            res[qty_so_col] = pd.to_numeric(res[qty_so_col], errors='coerce').fillna(0)
            res['DIFF_GAP'] = res[qty_so_col] - res[qty_sys_col]

            # 1. Bersihkan Data PBI
            pbi_df = pd.DataFrame({
                'NO_ADJ': df_pbi_raw.iloc[:, 0].astype(str).str.strip(),
                'SKU': df_pbi_raw.iloc[:, 2].astype(str).str.split('.').str[0].str.strip().str.upper(),
                'DATETIME': pd.to_datetime(df_pbi_raw.iloc[:, 4], errors='coerce'),
                'QTY_ADJ': pd.to_numeric(df_pbi_raw.iloc[:, 16], errors='coerce').fillna(0)
            })

            pbi_df = pbi_df.dropna(subset=['DATETIME'])

            if start_date:
                start_ts = pd.to_datetime(start_date)
                pbi_df = pbi_df[pbi_df['DATETIME'] >= start_ts]

            if end_date:
                end_ts = pd.to_datetime(end_date) + pd.Timedelta(days=1)
                pbi_df = pbi_df[pbi_df['DATETIME'] < end_ts]

            pbi_df = pbi_df.sort_values(by='DATETIME', ascending=True)

            no_adj_list = []
            tgl_adj_list = []
            justification_list = []
            adj_plus_list = []
            adj_minus_list = []
            gap_pbi_list = []
            is_reversal_mask = []

            match_count = 0
            nomatch_count = 0

            for _, row in res.iterrows():
                target_sku = row['CLEAN_SKU']
                gap = row['DIFF_GAP']  # QTY SO - QTY SYSTEM

                sku_history = pbi_df[pbi_df['SKU'] == target_sku].copy()

                if not sku_history.empty:
                    tot_plus = int(sku_history[sku_history['QTY_ADJ'] > 0]['QTY_ADJ'].sum())
                    tot_minus = int(abs(sku_history[sku_history['QTY_ADJ'] < 0]['QTY_ADJ'].sum()))
                else:
                    tot_plus = 0
                    tot_minus = 0

                gap_pbi = tot_plus - tot_minus  # Net Gap di PBI

                adj_plus_list.append(tot_plus)
                adj_minus_list.append(tot_minus)
                gap_pbi_list.append(gap_pbi)

                # A. Jika tidak ada selisih di SO
                if gap == 0:
                    justification_list.append("OK / TIDAK ADA SELISIH")
                    no_adj_list.append("-")
                    tgl_adj_list.append("-")
                    is_reversal_mask.append(False)
                    continue

                # B. Jika SKU sama sekali tidak ada riwayat di PBI
                if sku_history.empty:
                    justification_list.append("BUKAN REVERSAL (TIDAK ADA HISTORY PBI)")
                    no_adj_list.append("-")
                    tgl_adj_list.append("-")
                    nomatch_count += 1
                    is_reversal_mask.append(False)
                    continue

                opposite_qty = -gap

                # C. VALIDASI MUTLAK: ARAH PBI WAJIB BERLAWANAN DENGAN ARAH SELISIH SO
                # 1. Jika SO butuh Adjustment (-) [gap < 0], maka di PBI NET GAP HARUS POSITIF (+) [gap_pbi > 0]
                if gap < 0 and gap_pbi <= 0:
                    if gap_pbi == 0:
                        justification_list.append("BUKAN REVERSAL (HISTORI PBI SUDAH IMPAS / NET 0)")
                    else:
                        justification_list.append("BUKAN REVERSAL (ARAH TRANSAKSI TIDAK SESUAI)")
                    no_adj_list.append("-")
                    tgl_adj_list.append("-")
                    nomatch_count += 1
                    is_reversal_mask.append(False)
                    continue

                # 2. Jika SO butuh Adjustment (+) [gap > 0], maka di PBI NET GAP HARUS NEGATIF (-) [gap_pbi < 0]
                if gap > 0 and gap_pbi >= 0:
                    if gap_pbi == 0:
                        justification_list.append("BUKAN REVERSAL (HISTORI PBI SUDAH IMPAS / NET 0)")
                    else:
                        justification_list.append("BUKAN REVERSAL (ARAH TRANSAKSI TIDAK SESUAI)")
                    no_adj_list.append("-")
                    tgl_adj_list.append("-")
                    nomatch_count += 1
                    is_reversal_mask.append(False)
                    continue

                # D. JIKA SUDAH TERBUKTI BERLAWANAN ARAH, CEK NILAINYA:
                # 1. Cek Exact Match Dokumen Tunggal
                exact_tx = sku_history[sku_history['QTY_ADJ'] == opposite_qty]
                if not exact_tx.empty:
                    last_tx = exact_tx.iloc[-1]
                    no_adj_list.append(str(last_tx['NO_ADJ']))
                    tgl_adj_list.append(last_tx['DATETIME'].strftime("%Y-%m-%d %H:%M"))
                    justification_list.append("KESALAHAN ADJUSMENT (REVERSAL EXACT MATCH)")
                    match_count += 1
                    is_reversal_mask.append(True)
                    continue

                # 2. Cek Net Cumulative Match
                if gap_pbi == opposite_qty:
                    opp_tx = sku_history[sku_history['QTY_ADJ'] > 0 if opposite_qty > 0 else sku_history['QTY_ADJ'] < 0]
                    last_tx = opp_tx.iloc[-1] if not opp_tx.empty else sku_history.iloc[-1]
                    no_adj_list.append(str(last_tx['NO_ADJ']))
                    tgl_adj_list.append(last_tx['DATETIME'].strftime("%Y-%m-%d %H:%M"))
                    justification_list.append("KESALAHAN ADJUSMENT (REVERSAL CUMULATIVE MATCH)")
                    match_count += 1
                    is_reversal_mask.append(True)
                    continue

                # 3. Indikasi Reversal (Arah berlawanan namun angka selisih tidak pas 1:1)
                opp_history = sku_history[sku_history['QTY_ADJ'] > 0 if opposite_qty > 0 else sku_history['QTY_ADJ'] < 0]
                if not opp_history.empty:
                    last_opp = opp_history.iloc[-1]
                    no_adj_list.append(str(last_opp['NO_ADJ']))
                    tgl_adj_list.append(last_opp['DATETIME'].strftime("%Y-%m-%d %H:%M"))
                    justification_list.append(f"INDIKASI REVERSAL (GAP PBI: {gap_pbi:+d}, LAST OPPOSITE ADJ: {int(last_opp['QTY_ADJ'])})")
                    match_count += 1
                    is_reversal_mask.append(True)
                else:
                    no_adj_list.append("-")
                    tgl_adj_list.append("-")
                    justification_list.append("BUKAN REVERSAL (ARAH TRANSAKSI TIDAK SESUAI)")
                    nomatch_count += 1
                    is_reversal_mask.append(False)

            # Tambahkan Kolom Tambahan yang Lengkap
            res['JUSTIFICATION'] = justification_list
            res['ADJUSTMENT +'] = adj_plus_list
            res['ADJUSTMENT -'] = adj_minus_list
            res['GAP PBI'] = gap_pbi_list
            res['NO ADJUSTMENT'] = no_adj_list
            res['TANGGAL ADJUSTMENT'] = tgl_adj_list

            drop_temp = ['CLEAN_SKU', 'DIFF_GAP']
            final_rev_df = res.drop(columns=[c for c in drop_temp if c in res.columns], errors='ignore')

            # Filter data Multiple Asli untuk 2 tab download
            mask_series = pd.Series(is_reversal_mask, index=df_case_original.index)
            df_mult_rev = df_case_original[mask_series].copy()
            df_mult_nonrev = df_case_original[~mask_series].copy()

            self.jso_rev_c_match.set(match_count)
            self.jso_rev_c_nomatch.set(nomatch_count)

            self._raw_df_jso_rev_res = final_rev_df.copy()
            self._raw_df_jso_rev_mult_rev = df_mult_rev.copy()
            self._raw_df_jso_rev_mult_nonrev = df_mult_nonrev.copy()

            self.df_jso_rev_headers.set(final_rev_df.columns.tolist())
            self.df_jso_rev_rows.set(final_rev_df.fillna("").astype(str).values.tolist())
            self.df_jso_rev_mult_rev_headers.set(df_mult_rev.columns.tolist() if not df_mult_rev.empty else [])
            self.df_jso_rev_mult_rev_rows.set(df_mult_rev.fillna("").astype(str).values.tolist() if not df_mult_rev.empty else [])
            self.df_jso_rev_mult_nonrev_headers.set(df_mult_nonrev.columns.tolist() if not df_mult_nonrev.empty else [])
            self.df_jso_rev_mult_nonrev_rows.set(df_mult_nonrev.fillna("").astype(str).values.tolist() if not df_mult_nonrev.empty else [])

            self.jso_rev_processed.set(True)
            return True, f"Analisis Justifikasi Reversal Selesai! ({match_count} Reversal, {nomatch_count} Bukan Reversal)"
        except Exception as e:
            return False, f"Gagal Memproses Reversal: {e}"
# ==========================================================================
    # CROSS CHECK REAL & SYSTEM (DENGAN QTY ADJ REAL + DAN QTY ADJ SYSTEM +)
    # ==========================================================================
    def process_cross_check_real_system(self, f_sys, f_real):
        try:
            df_sys_raw = load_data_from_info(f_sys)
            df_real_raw = load_data_from_info(f_real)

            if df_sys_raw.empty or df_real_raw.empty:
                return False, "Kedua file (Laporan System & Real) wajib diupload!"

            # Helper deteksi kolom cerdas (prioritaskan header, fallback ke indeks berangka)
            def find_qty_series(df, preferred_indices):
                for col in df.columns:
                    col_name = str(col).strip().upper()
                    if any(k in col_name for k in ['QTY', 'QUANTITY', 'JUMLAH', 'TOTAL']):
                        s = pd.to_numeric(df[col], errors='coerce').fillna(0)
                        if s.sum() > 0:
                            return s
                for idx in preferred_indices:
                    if df.shape[1] > idx:
                        s = pd.to_numeric(df.iloc[:, idx], errors='coerce').fillna(0)
                        if s.sum() > 0:
                            return s
                fallback_idx = preferred_indices[0] if df.shape[1] > preferred_indices[0] else -1
                return pd.to_numeric(df.iloc[:, fallback_idx], errors='coerce').fillna(0)

            # File System: Kolom A=Cabang (idx 0), Kolom D=SKU (idx 3)
            cab_sys_arr = df_sys_raw.iloc[:, 0].astype(str).str.strip().str.upper().to_numpy()
            sku_sys_arr = df_sys_raw.iloc[:, 3].astype(str).str.split('.').str[0].str.strip().str.upper().to_numpy()
            qty_sys_series = find_qty_series(df_sys_raw, [11, 10, 9])
            qty_sys_arr = qty_sys_series.to_numpy()

            # File Real: Kolom A=Cabang (idx 0), Kolom E=SKU (idx 4)
            cab_real_arr = df_real_raw.iloc[:, 0].astype(str).str.strip().str.upper().to_numpy()
            sku_real_arr = df_real_raw.iloc[:, 4].astype(str).str.split('.').str[0].str.strip().str.upper().to_numpy()
            qty_real_series = find_qty_series(df_real_raw, [12, 11, 10])
            qty_real_arr = qty_real_series.to_numpy()

            # Total Ringkasan Metrik
            total_qty_system_plus = int(np.sum(qty_sys_arr))
            total_qty_real_plus = int(np.sum(qty_real_arr))

            # Pool System: simpan sisa kuota dan simpan QTY ASLI AWAL sistem
            system_pool = {}
            original_sys_qty = {} # {(SKU, CABANG): TOTAL_QTY_AWAL}
            for i in range(len(sku_sys_arr)):
                s, q, c = sku_sys_arr[i], qty_sys_arr[i], cab_sys_arr[i]
                if q > 0 and s not in ("", "NAN", "NONE"):
                    if s not in system_pool:
                        system_pool[s] = {}
                    system_pool[s][c] = system_pool[s].get(c, 0.0) + q
                    original_sys_qty[(s, c)] = original_sys_qty.get((s, c), 0.0) + q

            matched_records = []
            total_allocated_qty = 0

            for i in range(len(sku_real_arr)):
                sku_r, qty_r, cab_r = sku_real_arr[i], qty_real_arr[i], cab_real_arr[i]
                if not sku_r or sku_r in ("", "NAN", "NONE") or qty_r <= 0:
                    continue

                qty_sisa = qty_r
                pool_sku = system_pool.get(sku_r)

                if pool_sku:
                    # 1. Cabang Sendiri (Match Perfect)
                    avail_home = pool_sku.get(cab_r, 0.0)
                    if avail_home > 0:
                        take = avail_home if avail_home < qty_sisa else qty_sisa
                        pool_sku[cab_r] -= take
                        qty_sisa -= take
                        total_allocated_qty += take
                        q_sys_initial = int(original_sys_qty.get((sku_r, cab_r), 0))
                        matched_records.append((
                            sku_r, cab_r, cab_r, int(qty_r), q_sys_initial, int(take), "MATCH PERFECT"
                        ))

                    # 2. Lintas Cabang (Cross-Branch)
                    if qty_sisa > 0:
                        for cab_other, avail_other in pool_sku.items():
                            if avail_other > 0:
                                take = avail_other if avail_other < qty_sisa else qty_sisa
                                pool_sku[cab_other] -= take
                                qty_sisa -= take
                                total_allocated_qty += take
                                q_sys_initial = int(original_sys_qty.get((sku_r, cab_other), 0))
                                matched_records.append((
                                    sku_r, cab_r, cab_other, int(qty_r), q_sys_initial, int(take), "MATCH CROSS-BRANCH"
                                ))
                                if qty_sisa <= 0:
                                    break

                # 3. Unmatched
                if qty_sisa > 0:
                    matched_records.append((
                        sku_r, cab_r, "TIDAK KETEMU / SYSTEM HABIS", int(qty_r), 0, int(qty_sisa), "UNMATCHED / NO SYSTEM QTY"
                    ))

            total_system_left = sum(sum(branches.values()) for branches in system_pool.values())

            # Header baru memuat Qty Adj Real + dan Qty Adj System +
            headers = [
                "SKU", "Cabang Real", "Cabang System", 
                "Qty Adj Real +", "Qty Adj System +", "Qty Match", "Status"
            ]
            df_all = pd.DataFrame(matched_records, columns=headers) if matched_records else pd.DataFrame(columns=headers)

            # TAB 2: Hanya Cross-Branch (Cabang Real != Cabang System)
            df_cross = df_all[(df_all["Status"] == "MATCH CROSS-BRANCH") & (df_all["Cabang Real"] != df_all["Cabang System"])].copy()

            # Set Reactive Values
            self.crs_total_real.set(total_qty_real_plus)
            self.crs_total_system.set(total_qty_system_plus)
            self.crs_total_matched.set(int(total_allocated_qty))
            self.crs_total_unmatched.set(int(total_qty_real_plus - total_allocated_qty))
            self.crs_system_left.set(int(total_system_left))

            self._raw_df_crs_all = df_all.copy()
            self._raw_df_crs_cross = df_cross.copy()

            self.df_crs_headers.set(headers)
            self.df_crs_rows.set(df_all.fillna("").astype(str).values.tolist())

            self.df_crs_cross_headers.set(headers)
            self.df_crs_cross_rows.set(df_cross.fillna("").astype(str).values.tolist())

            self.crs_processed.set(True)
            return True, "Matching Selesai!"
        except Exception as e:
            return False, f"Gagal Match Real & System: {e}"

# ==========================================================================
    # BALANCING STOCK: TARIK DARI stock_live_cache (SURABAYA + ONLINE HUB SBY)
    # ==========================================================================
    def _get_gsheet_workbook_xlsx(self, force_refresh: bool = True):
        """Mengambil ExcelFile workbook Google Spreadsheet dengan cache opsional (< 5 menit)."""
        sheet_id = self.pd_spreadsheet_id
        xlsx_bytes = None
        if (not force_refresh) and self._pd_gsheet_xlsx_bytes and (time.time() - self._pd_gsheet_last_fetch < 300):
            xlsx_bytes = self._pd_gsheet_xlsx_bytes
        else:
            try:
                xlsx_bytes = self._download_gsheet_xlsx(sheet_id)
                if xlsx_bytes:
                    self._pd_gsheet_xlsx_bytes = xlsx_bytes
                    self._pd_gsheet_last_fetch = time.time()
            except Exception as e_dl:
                print("XLSX GSheet download error:", e_dl)
                xlsx_bytes = None

        if not xlsx_bytes:
            return None
        return pd.ExcelFile(io.BytesIO(xlsx_bytes), engine="openpyxl")

    def _read_gsheet_tab_df(self, xl, tab_name: str) -> pd.DataFrame:
        """Membaca 1 tab dari ExcelFile secara case-insensitive dengan fallback gspread."""
        if xl is not None:
            matched = next((s for s in xl.sheet_names if s.strip().upper() == tab_name.upper()), None)
            if matched:
                return pd.read_excel(xl, sheet_name=matched, dtype=str)
            return pd.DataFrame()
        # Fallback gspread jika Spreadsheet Restricted
        try:
            df_gs = self._fetch_gsheet_tab_gspread_fallback(self.pd_spreadsheet_id, tab_name)
            return df_gs if df_gs is not None else pd.DataFrame()
        except Exception:
            return pd.DataFrame()

    def _get_snapshot_log_time(self, xl, target_code: str) -> str:
        """Membaca waktu last_updated dari tab SNAPSHOT_LOG jika tersedia."""
        try:
            df_log = self._read_gsheet_tab_df(xl, "SNAPSHOT_LOG")
            if not df_log.empty and "code" in df_log.columns and "last_updated" in df_log.columns:
                m = df_log[df_log["code"].astype(str).str.strip().str.upper() == target_code.upper()]
                if not m.empty:
                    return str(m["last_updated"].iloc[0]).strip()
        except Exception:
            pass
        return ""

    # ==========================================================================
    # BALANCING STOCK: MURNI GOOGLE SPREADSHEET (SALES + INSTOCK SURABAYA)
    # ==========================================================================
    def load_balancing_data_from_gsheet(self, force_refresh: bool = True):
        """
        Menarik data Balancing Stock langsung dari Google Spreadsheet (tanpa Supabase):
        - STOCK SURABAYA + STOCK ONLINE HUB SBY (NEW)
        - STOCK SURABAYA PREV + STOCK ONLINE HUB SBY PREV (PREV)
        - SALES SURABAYA + SALES ONLINE HUB SBY (60 hari)
        - INSTOCK SURABAYA (60 hari - variabel permintaan Offline)
        """
        try:
            xl = self._get_gsheet_workbook_xlsx(force_refresh=force_refresh)

            df_sby_raw = self._read_gsheet_tab_df(xl, "STOCK SURABAYA")
            if df_sby_raw.empty:
                return False, (
                    "Gagal membaca tab 'STOCK SURABAYA' dari Google Spreadsheet! "
                    "Pastikan akses Share Spreadsheet 'Anyone with the link (Viewer)' aktif."
                )

            df_sby_std = self._standardize_to_manual_excel_format(df_sby_raw)
            df_sby_std["_SOURCE_AREA"] = "SURABAYA"
            stk_parts = [df_sby_std]

            # Tarik STOCK ONLINE HUB SBY
            df_hub_raw = self._read_gsheet_tab_df(xl, "STOCK ONLINE HUB SBY")
            has_hub_curr = False
            if not df_hub_raw.empty:
                df_hub_std = self._standardize_to_manual_excel_format(df_hub_raw)
                if not df_hub_std.empty:
                    df_hub_std["_SOURCE_AREA"] = "ONLINE_HUB"
                    stk_parts.append(df_hub_std)
                    has_hub_curr = True

            df_stk = pd.concat(stk_parts, ignore_index=True)

            # Tarik STOCK SURABAYA PREV + STOCK ONLINE HUB SBY PREV
            df_prev_raw = self._read_gsheet_tab_df(xl, "STOCK SURABAYA PREV")
            df_stk_prev = pd.DataFrame()
            has_hub_prev = False
            prev_parts = []

            if not df_prev_raw.empty:
                df_prev_std = self._standardize_to_manual_excel_format(df_prev_raw)
                if not df_prev_std.empty:
                    df_prev_std["_SOURCE_AREA"] = "SURABAYA"
                    prev_parts.append(df_prev_std)

            df_hub_prev_raw = self._read_gsheet_tab_df(xl, "STOCK ONLINE HUB SBY PREV")
            if not df_hub_prev_raw.empty:
                df_hub_prev_std = self._standardize_to_manual_excel_format(df_hub_prev_raw)
                if not df_hub_prev_std.empty:
                    df_hub_prev_std["_SOURCE_AREA"] = "ONLINE_HUB"
                    prev_parts.append(df_hub_prev_std)
                    has_hub_prev = True

            if prev_parts:
                df_stk_prev = pd.concat(prev_parts, ignore_index=True)

            # Tarik SALES SURABAYA, SALES ONLINE HUB SBY & INSTOCK SURABAYA
            df_sls_sby = self._read_gsheet_tab_df(xl, "SALES SURABAYA")
            df_sls_hub = self._read_gsheet_tab_df(xl, "SALES ONLINE HUB SBY")
            df_instock_sby = self._read_gsheet_tab_df(xl, "INSTOCK SURABAYA")
            if df_instock_sby is None or df_instock_sby.empty:
                df_instock_sby = self._read_gsheet_tab_df(xl, "INSTOCK")

            ts_sby = self._get_snapshot_log_time(xl, "SURABAYA")
            ts_hub = self._get_snapshot_log_time(xl, "ONL_SBY")
            sync_ts = max([t for t in [ts_sby, ts_hub] if t], default="") or datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S")

            has_sls_hub = df_sls_hub is not None and not df_sls_hub.empty
            has_instock = df_instock_sby is not None and not df_instock_sby.empty
            src_lbl = (
                "Google Sheet (STOCK, SALES SURABAYA + ONLINE HUB SBY"
                if (has_hub_curr or has_sls_hub) else
                "Google Sheet (STOCK & SALES SURABAYA"
            )
            src_lbl += " + INSTOCK SURABAYA)" if has_instock else ")"

            prev_lbl = (
                "STOCK SURABAYA PREV + STOCK ONLINE HUB SBY PREV"
                if has_hub_prev else
                "STOCK SURABAYA PREV"
            )

            self.bs_last_sync_time.set(sync_ts + (" WIB" if "WIB" not in sync_ts else ""))
            self.bs_data_source.set(src_lbl)

            return self._compute_balancing_stock(
                df_stk,
                df_sls_sby,
                df_sls_hub=df_sls_hub,
                df_stk_prev=df_stk_prev,
                df_instock=df_instock_sby,
                source_label=src_lbl,
                sync_ts=sync_ts,
                prev_ts=prev_lbl
            )
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Gagal memuat Balancing Stock dari Spreadsheet: {str(e)}"

    def load_balancing_data_from_supabase(self):
        """Alias kompatibilitas -> diarahkan ke Google Spreadsheet."""
        return self.load_balancing_data_from_gsheet(force_refresh=True)

    def _build_bs_snapshot_skus(
        self,
        df_stk_raw: pd.DataFrame,
        sales_agg: dict,
        sales_norm_map: dict,
        instock_agg: dict = None,
        instock_norm_map: dict = None
    ):
        """Helper standar untuk klasifikasi area BIN, alokasi kuota (Sales + Instock Offline), dan snapshot SKU."""
        instock_agg = instock_agg or {}
        instock_norm_map = instock_norm_map or {}

        def to_int(v):
            try:
                if pd.isna(v) or v is None:
                    return 0
                s = str(v).strip().upper().replace(',', '')
                if s in ('NAN', 'NONE', '', '-', 'NULL'):
                    return 0
                return int(round(float(s)))
            except Exception:
                return 0

        def clean_sku_str(val):
            if pd.isna(val) or val is None:
                return ""
            s = str(val).strip().upper()
            if s.endswith('.0'):
                s = s[:-2]
            return s

        def normalize_sku_key(val):
            s = clean_sku_str(val)
            s_lstrip = s.lstrip('0')
            return s_lstrip if s_lstrip != "" else "0"

        def get_col(df, fixed_idx, exact_names, fallback_kws, default_val=""):
            col_map = {str(c).strip().upper(): c for c in df.columns}
            for name in exact_names:
                if name.upper() in col_map:
                    return df[col_map[name.upper()]]
            for kw in fallback_kws:
                for c_up, orig_col in col_map.items():
                    if kw.upper() in c_up:
                        return df[orig_col]
            if df.shape[1] > fixed_idx:
                return df.iloc[:, fixed_idx]
            return pd.Series(default_val, index=df.index)

        bin_raw = get_col(df_stk_raw, 1, ['BIN', 'BIN_CODE', 'LOKASI', 'LOKASI RAK'], ['BIN', 'LOKASI', 'RAK'], "")
        sku_raw = get_col(df_stk_raw, 2, ['SKU', 'BARCODE_SKU', 'BARCODE', 'PS_BARCODE'], ['SKU', 'BARCODE', 'ITEM CODE'], "")
        brand_raw = get_col(df_stk_raw, 3, ['BRAND', 'MERK'], ['BRAND', 'MERK'], "-")
        desc_raw = get_col(df_stk_raw, 4, ['ITEM NAME', 'ITEM_NAME', 'ARTIKEL'], ['ITEM NAME', 'ARTIKEL', 'DESCRIPTION', 'NAMA'], "-")
        size_raw = get_col(df_stk_raw, 5, ['VARIANT', 'SIZE', 'UKURAN'], ['VARIANT', 'VARIAN', 'SIZE', 'UKURAN'], "-")
        sub_raw = get_col(df_stk_raw, 6, ['SUB KATEGORI', 'SUB_KATEGORI', 'SUB CATEGORY'], ['SUB KATEGORI', 'KATEGORI', 'CATEGORY'], "UNKNOWN")
        qty_raw = get_col(df_stk_raw, 9, ['QTY SYSTEM', 'QTY_SYSTEM', 'QTY SYS', 'QTY EXPORT', 'STOK'], ['QTY SYSTEM', 'QTY SYS', 'STOK', 'QUANTITY', 'QTY'], 0)

        src_area_raw = df_stk_raw['_SOURCE_AREA'] if '_SOURCE_AREA' in df_stk_raw.columns else pd.Series('SURABAYA', index=df_stk_raw.index)

        bin_series = bin_raw.fillna('').astype(str).str.strip().str.upper()
        sku_series = sku_raw.apply(clean_sku_str)
        qty_series = pd.to_numeric(qty_raw.fillna('0').astype(str).str.strip().str.replace(',', '', regex=False), errors='coerce').fillna(0)
        src_series = src_area_raw.fillna('SURABAYA').astype(str).str.strip().str.upper()

        excl_pattern = "DEFECT|REJECT|KARANTINA|PERBAIKAN|EVENT|LIVE|PUTAWAY|RESELLER|MARKOM|GARAGE|TOKO"
        mask_valid = ~bin_series.str.contains(excl_pattern, na=False) & (sku_series != "") & (sku_series != "NAN")

        df_stk = pd.DataFrame({
            'BIN': bin_series[mask_valid].values,
            'SKU': sku_series[mask_valid].values,
            'BRAND': brand_raw[mask_valid].fillna('-').astype(str).str.strip().str.upper().values,
            'ITEM_NAME': desc_raw[mask_valid].fillna('-').astype(str).str.strip().values,
            'SIZE': size_raw[mask_valid].fillna('-').astype(str).str.strip().str.upper().values,
            'SUB_KATEGORI': sub_raw[mask_valid].fillna('UNKNOWN').astype(str).str.strip().str.upper().values,
            'QTY': qty_series[mask_valid].values,
            'SOURCE_AREA': src_series[mask_valid].values
        })

        df_stk['QTY_POS'] = df_stk['QTY'].clip(lower=0)
        bin_upper = df_stk['BIN'].str.upper()
        is_from_onl_hub = (df_stk['SOURCE_AREA'] == 'ONLINE_HUB')

        excl_hard_pattern = r"DEFECT|REJECT|MARKOM|RESELLER|TOKO|PERBAIKAN|GARAGE|KARANTINA|EVENT|LIVE|PUTAWAY"
        is_hard_excl = bin_upper.str.contains(excl_hard_pattern, na=False, regex=True)
        is_inb_mask = bin_upper.str.contains(r"INB|INBOUND", na=False, regex=True) & (~is_hard_excl)

        df_stk['IS_ONL_REG'] = (~is_hard_excl) & (~is_inb_mask) & (~is_from_onl_hub) & bin_upper.str.contains('ONL', na=False)
        df_stk['IS_ONL_HUB'] = (~is_hard_excl) & (~is_inb_mask) & is_from_onl_hub
        df_stk['IS_ONL']     = df_stk['IS_ONL_REG'] | df_stk['IS_ONL_HUB']

        df_stk['IS_OFF'] = (~is_hard_excl) & (~is_inb_mask) & (~df_stk['IS_ONL']) & bin_upper.str.contains('OFF', na=False)
        df_stk['IS_LOG'] = (~is_hard_excl) & (~is_inb_mask) & (~df_stk['IS_ONL']) & (~df_stk['IS_OFF'])

        df_stk['AREA_TAG'] = np.where(
            is_inb_mask, 'INB',
            np.where(df_stk['IS_ONL_HUB'], 'ONL_HUB',
                     np.where(df_stk['IS_ONL_REG'], 'ONL_REG',
                              np.where(df_stk['IS_OFF'], 'OFF',
                                       np.where(df_stk['IS_LOG'], 'LOG', 'EXCL'))))
        )

        df_stk['QTY_LOG']     = np.where(df_stk['IS_LOG'], df_stk['QTY_POS'], 0)
        df_stk['QTY_OFF']     = np.where(df_stk['IS_OFF'], df_stk['QTY_POS'], 0)
        df_stk['QTY_ONL_REG'] = np.where(df_stk['IS_ONL_REG'], df_stk['QTY_POS'], 0)
        df_stk['QTY_ONL_HUB'] = np.where(df_stk['IS_ONL_HUB'], df_stk['QTY_POS'], 0)
        df_stk['QTY_ONL']     = np.where(df_stk['IS_ONL'], df_stk['QTY_POS'], 0)
        df_stk['QTY_INB']     = np.where(is_inb_mask, df_stk['QTY_POS'], 0)

        sku_meta_brand = df_stk.drop_duplicates('SKU').set_index('SKU')['BRAND'].to_dict()
        sku_meta_name  = df_stk.drop_duplicates('SKU').set_index('SKU')['ITEM_NAME'].to_dict()
        sku_meta_size  = df_stk.drop_duplicates('SKU').set_index('SKU')['SIZE'].to_dict()
        sku_meta_sub   = df_stk.drop_duplicates('SKU').set_index('SKU')['SUB_KATEGORI'].to_dict()

        sku_grouped = df_stk.groupby('SKU', as_index=False).agg(
            QTY_INB=('QTY_INB', 'sum'),
            QTY_LOG=('QTY_LOG', 'sum'),
            QTY_OFF=('QTY_OFF', 'sum'),
            QTY_ONL_REG=('QTY_ONL_REG', 'sum'),
            QTY_ONL_HUB=('QTY_ONL_HUB', 'sum'),
            QTY_ONL=('QTY_ONL', 'sum'),
            TOTAL_STOK=('QTY_POS', 'sum')
        )

        bin_sku_grouped = df_stk[df_stk['QTY_POS'] > 0].groupby(['SKU', 'BIN', 'AREA_TAG'], as_index=False)['QTY_POS'].sum()
        sku_bins_map = {}
        sku_area_bins_detail = {}
        for _, r in bin_sku_grouped.iterrows():
            s = r['SKU']
            b = str(r['BIN'])
            a = str(r['AREA_TAG'])
            q = to_int(r['QTY_POS'])
            sku_bins_map.setdefault(s, []).append({'BIN': b, 'AREA': a, 'QTY': q})
            if a in ('LOG', 'OFF', 'ONL_REG', 'ONL_HUB'):
                if s not in sku_area_bins_detail:
                    sku_area_bins_detail[s] = {'LOG': {}, 'OFF': {}, 'ONL_REG': {}, 'ONL_HUB': {}}
                sku_area_bins_detail[s][a][b] = sku_area_bins_detail[s][a].get(b, 0) + q

        snap_skus = {}
        sku_targets_info = {}

        for _, r_sku in sku_grouped.iterrows():
            sku = str(r_sku['SKU'])
            q_log = to_int(r_sku['QTY_LOG'])
            q_off = to_int(r_sku['QTY_OFF'])
            q_inb = to_int(r_sku['QTY_INB'])
            q_onl_reg = to_int(r_sku['QTY_ONL_REG'])
            q_onl_hub = to_int(r_sku['QTY_ONL_HUB'])
            q_onl = to_int(r_sku['QTY_ONL'])
            tot_stk = to_int(r_sku['TOTAL_STOK'])

            sls = sales_agg.get(sku) or sales_norm_map.get(normalize_sku_key(sku)) or {'SALES_OFF': 0, 'SALES_ONL': 0, 'TOTAL_SALES': 0}
            s_off = to_int(sls['SALES_OFF'])
            s_onl = to_int(sls['SALES_ONL'])

            # Ambil variabel permintaan Instock dari sheet INSTOCK SURABAYA
            i_off = to_int(instock_agg.get(sku) or instock_norm_map.get(normalize_sku_key(sku)) or 0)

            # Gabungkan Sales Offline + Instock sebagai total permintaan Offline efektif
            eff_off = s_off + i_off
            eff_tot = eff_off + s_onl

            turnover_rate = (eff_tot / tot_stk) if tot_stk > 0 else 0.0
            r_on = (s_onl / eff_tot) if eff_tot > 0 else 0.0
            r_off = (eff_off / eff_tot) if eff_tot > 0 else 0.0

            if eff_tot == 0:
                pct_log, pct_off, pct_on = 0.80, 0.10, 0.10
                klasifikasi = "NO SALES & INSTOCK (80% LOG | 10% OFF | 10% ONL)"
            elif eff_tot <= 2 or turnover_rate < 0.40:
                if r_off > 0.70:
                    pct_log, pct_off, pct_on = 0.65, 0.25, 0.10
                    klasifikasi = "SLOW MOVING - KEBUTUHAN OFFLINE (65% LOG | 25% OFF | 10% ONL)"
                elif r_on > 0.70:
                    pct_log, pct_off, pct_on = 0.65, 0.10, 0.25
                    klasifikasi = "SLOW MOVING - KEBUTUHAN ONLINE (65% LOG | 10% OFF | 25% ONL)"
                else:
                    pct_log, pct_off, pct_on = 0.60, 0.20, 0.20
                    klasifikasi = "SLOW MOVING - BALANCED (60% LOG | 20% OFF | 20% ONL)"
            elif turnover_rate < 0.75:
                if r_off > 0.70:
                    pct_log, pct_off, pct_on = 0.35, 0.50, 0.15
                    klasifikasi = "MEDIUM - DOMINAN OFFLINE (35% LOG | 50% OFF | 15% ONL)"
                elif r_on > 0.70:
                    pct_log, pct_off, pct_on = 0.35, 0.15, 0.50
                    klasifikasi = "MEDIUM - DOMINAN ONLINE (35% LOG | 15% OFF | 50% ONL)"
                else:
                    pct_log, pct_off, pct_on = 0.30, 0.35, 0.35
                    klasifikasi = "MEDIUM - BALANCED (30% LOG | 35% OFF | 35% ONL)"
            else:
                if r_off > 0.70:
                    pct_log, pct_off, pct_on = 0.15, 0.70, 0.15
                    klasifikasi = "FAST MOVING - DOMINAN OFFLINE (15% LOG | 70% OFF | 15% ONL)"
                elif r_on > 0.70:
                    pct_log, pct_off, pct_on = 0.15, 0.15, 0.70
                    klasifikasi = "FAST MOVING - DOMINAN ONLINE (15% LOG | 15% OFF | 70% ONL)"
                else:
                    pct_log, pct_off, pct_on = 0.20, 0.40, 0.40
                    klasifikasi = "FAST MOVING - BALANCED (20% LOG | 40% OFF | 40% ONL)"

            if tot_stk == 1:
                if eff_off > s_onl:
                    tgt_log, tgt_off, tgt_onl = 0, 1, 0
                elif s_onl > eff_off:
                    tgt_log, tgt_off, tgt_onl = 0, 0, 1
                else:
                    tgt_log, tgt_off, tgt_onl = 1, 0, 0
            elif tot_stk > 1:
                raw_log, raw_off, raw_on = tot_stk * pct_log, tot_stk * pct_off, tot_stk * pct_on
                flr_log, flr_off, flr_on = int(raw_log), int(raw_off), int(raw_on)
                rem = tot_stk - (flr_log + flr_off + flr_on)
                candidates = [
                    (raw_log - flr_log, 5, 'LOG'),
                    (raw_off - flr_off, 10 + (1 if eff_off >= s_onl else 0), 'OFF'),
                    (raw_on - flr_on, 10 + (1 if s_onl > eff_off else 0), 'ONL')
                ]
                candidates.sort(key=lambda x: (x[0], x[1]), reverse=True)
                for i in range(rem):
                    cat = candidates[i][2]
                    if cat == 'OFF': flr_off += 1
                    elif cat == 'ONL': flr_on += 1
                    elif cat == 'LOG': flr_log += 1
                tgt_log, tgt_off, tgt_onl = flr_log, flr_off, flr_on
            else:
                tgt_log, tgt_off, tgt_onl = 0, 0, 0

            sub_kat = sku_meta_sub.get(sku, "-")
            nm_brg = sku_meta_name.get(sku, "-")
            b_det = sku_area_bins_detail.get(sku, {'LOG': {}, 'OFF': {}, 'ONL_REG': {}, 'ONL_HUB': {}})

            snap_skus[sku] = {
                "n": nm_brg, "c": sub_kat,
                "inb": q_inb, "l": q_log, "f": q_off, "or": q_onl_reg, "oh": q_onl_hub, "o": q_onl, "t": tot_stk,
                "sf": s_off, "io": i_off, "so": s_onl,
                "tl": tgt_log, "tf": tgt_off, "to": tgt_onl,
                "bl": b_det['LOG'], "bf": b_det['OFF'], "bor": b_det['ONL_REG'], "boh": b_det['ONL_HUB']
            }

            sku_targets_info[sku] = {
                "brand": sku_meta_brand.get(sku, "-"),
                "name": nm_brg,
                "size": sku_meta_size.get(sku, "-"),
                "sub": sub_kat,
                "q_inb": q_inb, "q_log": q_log, "q_off": q_off, "q_onl_reg": q_onl_reg, "q_onl_hub": q_onl_hub, "q_onl": q_onl,
                "tot_stk": tot_stk, "s_off": s_off, "i_off": i_off, "eff_off": eff_off, "s_onl": s_onl,
                "klasifikasi": klasifikasi,
                "tgt_log": tgt_log, "tgt_off": tgt_off, "tgt_onl": tgt_onl
            }

        return snap_skus, sku_targets_info, sku_bins_map

    def _compute_balancing_stock(
        self,
        df_stk_raw,
        df_sls_raw,
        df_sls_hub=None,
        df_stk_prev=None,
        df_instock=None,
        source_label="",
        sync_ts="",
        prev_ts="STOCK SURABAYA PREV"
    ):
        try:
            def to_int(v):
                try:
                    if pd.isna(v) or v is None:
                        return 0
                    s = str(v).strip().upper().replace(',', '')
                    if s in ('NAN', 'NONE', '', '-', 'NULL'):
                        return 0
                    return int(round(float(s)))
                except Exception:
                    return 0

            def clean_sku_str(val):
                if pd.isna(val) or val is None:
                    return ""
                s = str(val).strip().upper()
                if s.endswith('.0'):
                    s = s[:-2]
                return s

            def normalize_sku_key(val):
                s = clean_sku_str(val)
                s_lstrip = s.lstrip('0')
                return s_lstrip if s_lstrip != "" else "0"

            if df_stk_raw.empty:
                return False, "Data stok kosong!"

            # 1. Baca Data Sales SURABAYA + tambahkan seluruh Sales ONLINE HUB SBY ke SALES_ONL
            sales_agg = {}

            def merge_sales_df(df_s, force_to_online: bool = False):
                if df_s is None or df_s.empty:
                    return
                s_cols = [str(c).strip().upper() for c in df_s.columns]
                if not (any('ONLINE' in c for c in s_cols) or any('OFFLINE' in c for c in s_cols) or any('TOTAL' in c for c in s_cols)):
                    return

                col_sku_s = next((c for c in df_s.columns if str(c).strip().upper() in ['SKU', 'BARCODE']), df_s.columns[0])
                col_off_s = next((c for c in df_s.columns if 'OFFLINE' in str(c).strip().upper()), None)
                col_onl_s = next((c for c in df_s.columns if 'ONLINE' in str(c).strip().upper()), None)
                col_tot_s = next((c for c in df_s.columns if 'TOTAL' in str(c).strip().upper()), None)

                for _, r_sls in df_s.iterrows():
                    s_code = clean_sku_str(r_sls[col_sku_s])
                    if not s_code:
                        continue
                    s_off = to_int(r_sls[col_off_s]) if col_off_s and col_off_s in r_sls else 0
                    s_onl = to_int(r_sls[col_onl_s]) if col_onl_s and col_onl_s in r_sls else 0
                    s_tot = to_int(r_sls[col_tot_s]) if col_tot_s and col_tot_s in r_sls else (s_off + s_onl)

                    if s_code not in sales_agg:
                        sales_agg[s_code] = {'SALES_OFF': 0, 'SALES_ONL': 0, 'TOTAL_SALES': 0}

                    if force_to_online:
                        sales_agg[s_code]['SALES_ONL'] += s_tot
                        sales_agg[s_code]['TOTAL_SALES'] += s_tot
                    else:
                        sales_agg[s_code]['SALES_OFF'] += s_off
                        sales_agg[s_code]['SALES_ONL'] += s_onl
                        sales_agg[s_code]['TOTAL_SALES'] += s_tot

            merge_sales_df(df_sls_raw, force_to_online=False)
            merge_sales_df(df_sls_hub, force_to_online=True)

            sales_norm_map = {}
            for s_code, data in sales_agg.items():
                s_norm = normalize_sku_key(s_code)
                if s_norm not in sales_norm_map:
                    sales_norm_map[s_norm] = {'SALES_OFF': 0, 'SALES_ONL': 0, 'TOTAL_SALES': 0}
                sales_norm_map[s_norm]['SALES_OFF'] += data['SALES_OFF']
                sales_norm_map[s_norm]['SALES_ONL'] += data['SALES_ONL']
                sales_norm_map[s_norm]['TOTAL_SALES'] += data['TOTAL_SALES']

            # 1B. Baca Data INSTOCK SURABAYA (Permintaan Offline meskipun belum terjual)
            instock_agg = {}
            instock_norm_map = {}
            if df_instock is not None and not df_instock.empty:
                col_sku_i = next(
                    (c for c in df_instock.columns if str(c).strip().upper() in ['SKU', 'PS_BARCODE', 'BARCODE', 'ITEM CODE']),
                    next((c for c in df_instock.columns if any(k in str(c).strip().upper() for k in ['SKU', 'BARCODE'])),
                         df_instock.columns[1] if df_instock.shape[1] > 1 else df_instock.columns[0])
                )
                col_qty_i = next(
                    (c for c in df_instock.columns if str(c).strip().upper() in ['QTY', 'JUMLAH', 'TOTAL_QTY', 'TOTAL']),
                    next((c for c in df_instock.columns if any(k in str(c).strip().upper() for k in ['QTY', 'JUMLAH'])),
                         df_instock.columns[5] if df_instock.shape[1] > 5 else df_instock.columns[-1])
                )
                col_stat_i = next(
                    (c for c in df_instock.columns if 'STATUS' in str(c).strip().upper()),
                    None
                )

                for _, r_in in df_instock.iterrows():
                    if col_stat_i and 'DONE' in str(r_in.get(col_stat_i, '')).upper():
                        continue
                    s_code = clean_sku_str(r_in.get(col_sku_i, ''))
                    if not s_code or s_code in ('NAN', 'NONE', '-', ''):
                        continue
                    q_in = to_int(r_in.get(col_qty_i, 0))
                    if q_in <= 0:
                        continue
                    instock_agg[s_code] = instock_agg.get(s_code, 0) + q_in
                    s_norm = normalize_sku_key(s_code)
                    instock_norm_map[s_norm] = instock_norm_map.get(s_norm, 0) + q_in

            # 2. Hitung Snapshot NEW (STOCK SURABAYA + ONLINE HUB SBY)
            snap_skus, sku_targets_info, sku_bins_map = self._build_bs_snapshot_skus(
                df_stk_raw, sales_agg, sales_norm_map, instock_agg, instock_norm_map
            )

            tab1_rows = []
            tab2_rows = []

            for sku, info in sku_targets_info.items():
                need_log = max(0, info["tgt_log"] - info["q_log"])
                need_off = max(0, info["tgt_off"] - info["q_off"])
                need_onl = max(0, info["tgt_onl"] - info["q_onl"])
                status_refill = "PERLU REFILL" if (need_log > 0 or need_off > 0 or need_onl > 0) else "SEIMBANG / OK"

                tab1_rows.append({
                    "SKU": sku,
                    "NAMA BARANG": info["name"],
                    "SUB KATEGORI": info["sub"],
                    "QTY INB": info["q_inb"],
                    "QTY LOG": info["q_log"],
                    "QTY OFF": info["q_off"],
                    "QTY ONL REG": info["q_onl_reg"],
                    "QTY HUB ONL": info["q_onl_hub"],
                    "QTY ONL TOTAL": info["q_onl"],
                    "TOTAL STOK": info["tot_stk"],
                    "SALES OFFLINE": info["s_off"],
                    "INSTOCK OFFLINE": info["i_off"],
                    "SALES ONLINE": info["s_onl"],
                    "KLASIFIKASI": info["klasifikasi"],
                    "TARGET LOG": info["tgt_log"],
                    "TARGET OFF": info["tgt_off"],
                    "TARGET ONL": info["tgt_onl"],
                    "STATUS": status_refill
                })

                rem_log = need_log if need_log > 0 else "NO REFILL"
                rem_off = need_off if need_off > 0 else "NO REFILL"
                rem_onl = need_onl if need_onl > 0 else "NO REFILL"

                bins_available = sorted(sku_bins_map.get(sku, []), key=lambda x: to_int(x['QTY']), reverse=True)

                if bins_available and (rem_log != "NO REFILL" or rem_off != "NO REFILL" or rem_onl != "NO REFILL"):
                    for b_info in bins_available:
                        b_name = b_info['BIN']
                        b_area = b_info['AREA']
                        avail_qty = to_int(b_info['QTY'])

                        if not any(isinstance(v, (int, float)) and v > 0 for v in [rem_log, rem_off, rem_onl]):
                            break
                        if b_area == 'EXCL' or avail_qty <= 0:
                            continue

                        alloc_log = "NO REFILL" if rem_log == "NO REFILL" else 0
                        alloc_off = "NO REFILL" if rem_off == "NO REFILL" else 0
                        alloc_onl = "NO REFILL" if rem_onl == "NO REFILL" else 0

                        is_inb_src = (b_area == 'INB')
                        is_log_src = (b_area == 'LOG')

                        if is_log_src and isinstance(rem_off, (int, float)) and rem_off > 0 and avail_qty > 0:
                            take = min(avail_qty, rem_off)
                            alloc_off = take
                            avail_qty -= take
                            rem_off -= take

                        if is_log_src and isinstance(rem_onl, (int, float)) and rem_onl > 0 and avail_qty > 0:
                            take = min(avail_qty, rem_onl)
                            alloc_onl = take
                            avail_qty -= take
                            rem_onl -= take

                        if is_inb_src and isinstance(rem_log, (int, float)) and rem_log > 0 and avail_qty > 0:
                            take = min(avail_qty, rem_log)
                            alloc_log = take
                            avail_qty -= take
                            rem_log -= take

                        any_allocated = any(isinstance(x, (int, float)) and x > 0 for x in [alloc_log, alloc_off, alloc_onl])
                        if any_allocated:
                            tab2_rows.append({
                                "BIN": b_name,
                                "SKU": sku,
                                "BRAND": info["brand"],
                                "ITEM NAME": info["name"],
                                "SIZE": info["size"],
                                "QTY LOG": alloc_log,
                                "QTY OFF": alloc_off,
                                "QTY ONL": alloc_onl
                            })
                elif rem_log == "NO REFILL" and rem_off == "NO REFILL" and rem_onl == "NO REFILL":
                    default_bin = bins_available[0]['BIN'] if bins_available else "BIN RAK"
                    tab2_rows.append({
                        "BIN": default_bin, "SKU": sku, "BRAND": info["brand"],
                        "ITEM NAME": info["name"], "SIZE": info["size"],
                        "QTY LOG": "NO REFILL", "QTY OFF": "NO REFILL", "QTY ONL": "NO REFILL"
                    })

            df_tab1 = pd.DataFrame(tab1_rows)
            df_tab2 = pd.DataFrame(tab2_rows)

            unique_cats = sorted([str(c).strip().upper() for c in df_tab1["SUB KATEGORI"].unique() if pd.notna(c) and str(c).strip() not in ("", "NAN", "NONE", "UNKNOWN", "-")])
            self.bs_category_list.set(unique_cats)

            self._raw_df_bs_alloc_base = df_tab1.copy()
            self._raw_df_bs_refill_base = df_tab2.copy()

            # 3. Set Snapshot NEW & PREV langsung dari STOCK SURABAYA PREV
            curr_snapshot = {
                "ts": sync_ts or datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S"),
                "skus": snap_skus
            }
            self._curr_bs_snapshot = curr_snapshot

            if df_stk_prev is not None and not df_stk_prev.empty:
                prev_snap_skus, _, _ = self._build_bs_snapshot_skus(
                    df_stk_prev, sales_agg, sales_norm_map, instock_agg, instock_norm_map
                )
                self._prev_bs_snapshot = {
                    "ts": prev_ts or "STOCK SURABAYA PREV",
                    "skus": prev_snap_skus
                }
            else:
                self._prev_bs_snapshot = None

            self.apply_bs_category_filter([])
            self.bs_processed.set(True)
            return True, f"Balancing Stock berhasil diproses dari {source_label}! ({len(snap_skus):,} SKU unik dianalisis)"
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Terjadi kesalahan saat kalkulasi: {str(e)}"


    def apply_bs_category_filter(self, selected_cats):
        """Jika selected_cats kosong / None, set ke [] (artinya SEMUA KATEGORI)"""
        if not selected_cats or selected_cats is None:
            self.bs_selected_categories.set([])
        else:
            clean_list = [str(x).strip().upper() for x in selected_cats if str(x).strip().upper() not in ["", "SEMUA", "ALL"]]
            self.bs_selected_categories.set(clean_list)

        self._apply_combined_bs_filters()

    def apply_bs_area_filter(self, selected_area):
        """Memfilter Tab 2 berdasarkan Area (OFFLINE, ONLINE, LOGISTIK)"""
        self.bs_selected_area.set(selected_area if selected_area else "SEMUA AREA")
        self._apply_combined_bs_filters()

    def apply_bs_analysis_filter(self, filter_mode: str):
        """Memfilter Tab 3 berdasarkan jenis perubahan stok/penjualan"""
        self.bs_analysis_filter.set(filter_mode if filter_mode else "SEMUA")
        self._apply_tab3_display_filter()

    def _apply_tab3_display_filter(self):
        if self._raw_df_bs_analysis_base.empty:
            self._raw_df_bs_analysis = pd.DataFrame()
            self.df_bs_analysis_headers.set([])
            self.df_bs_analysis_rows.set([])
            return

        df_base = self._raw_df_bs_analysis_base.copy()
        flt = self.bs_analysis_filter()

        if flt != "SEMUA" and "_TAGS" in df_base.columns:
            df_base = df_base[df_base["_TAGS"].str.contains(flt, na=False)].copy()

        df_disp = df_base.drop(columns=["_TAGS", "_ABS_MOVE"], errors="ignore")
        self._raw_df_bs_analysis = df_disp.copy()
        self.df_bs_analysis_headers.set(df_disp.columns.tolist() if not df_disp.empty else [])
        self.df_bs_analysis_rows.set(df_disp.fillna("").astype(str).values.tolist() if not df_disp.empty else [])

    def _compute_tab3_analysis(self, selected_cats: list):
        """Analisa detail Tab 3 terpisah untuk LOG, OFF, ONL_REG, dan ONL_HUB"""
        curr_snap = self._curr_bs_snapshot
        prev_snap = self._prev_bs_snapshot
        if not curr_snap or "skus" not in curr_snap:
            return

        curr_skus = curr_snap["skus"]
        prev_skus = prev_snap.get("skus", {}) if prev_snap else {}
        has_prev = bool(prev_snap and len(prev_skus) > 0)
        self.bs_analysis_has_prev.set(has_prev)

        if has_prev:
            self.bs_analysis_period_label.set(
                f"Perbandingan Snapshot: {prev_snap.get('ts', '-')}  ➔  {curr_snap.get('ts', '-')}"
            )
        else:
            self.bs_analysis_period_label.set(
                f"Baseline Awal Tersimpan ({curr_snap.get('ts', '-')}) — Menampilkan analisa pemicu ketidakseimbangan stok & penjualan saat ini."
            )

        selected_clean = [str(x).strip().upper() for x in (selected_cats or []) if str(x).strip() != ""]

        def in_cat(s_info):
            if not selected_clean:
                return True
            return str(s_info.get("c", "")).upper() in selected_clean

        all_sku_keys = set(curr_skus.keys()) | set(prev_skus.keys())
        filtered_keys = [
            k for k in all_sku_keys
            if (k in curr_skus and in_cat(curr_skus[k])) or (k in prev_skus and in_cat(prev_skus[k]))
        ]

        area_acc = {
            ak: {"prev_qty": 0, "curr_qty": 0, "prev_tgt": 0, "curr_tgt": 0, "stock_in": 0, "stock_out": 0, "sales_inc": 0, "in_skus": 0, "out_skus": 0, "total_sales": 0}
            for ak in ("LOG", "OFF", "ONL_REG", "ONL_HUB")
        }

        detail_records = []

        for sku in filtered_keys:
            empty_rec = {"n": "-", "c": "-", "l": 0, "f": 0, "or": 0, "oh": 0, "o": 0, "t": 0, "sf": 0, "so": 0, "tl": 0, "tf": 0, "to": 0, "bl": {}, "bf": {}, "bor": {}, "boh": {}}
            c = {**empty_rec, **curr_skus.get(sku, {})}
            p = {**empty_rec, **prev_skus.get(sku, {})}

            nm = c["n"] if c["n"] and c["n"] != "-" else p["n"]
            sub = c["c"] if c["c"] and c["c"] != "-" else p["c"]

            c_or = c.get("or", 0)
            c_oh = c.get("oh", 0)
            p_or = p.get("or", 0)
            p_oh = p.get("oh", 0)

            area_acc["LOG"]["curr_qty"] += c["l"]
            area_acc["LOG"]["prev_qty"] += p["l"]
            area_acc["LOG"]["curr_tgt"] += c["tl"]
            area_acc["LOG"]["prev_tgt"] += p["tl"]
            area_acc["LOG"]["total_sales"] += (c["sf"] + c["so"])

            area_acc["OFF"]["curr_qty"] += c["f"]
            area_acc["OFF"]["prev_qty"] += p["f"]
            area_acc["OFF"]["curr_tgt"] += c["tf"]
            area_acc["OFF"]["prev_tgt"] += p["tf"]
            area_acc["OFF"]["total_sales"] += c["sf"]

            area_acc["ONL_REG"]["curr_qty"] += c_or
            area_acc["ONL_REG"]["prev_qty"] += p_or
            area_acc["ONL_REG"]["curr_tgt"] += c["to"]
            area_acc["ONL_REG"]["prev_tgt"] += p["to"]
            area_acc["ONL_REG"]["total_sales"] += c["so"]

            area_acc["ONL_HUB"]["curr_qty"] += c_oh
            area_acc["ONL_HUB"]["prev_qty"] += p_oh
            area_acc["ONL_HUB"]["curr_tgt"] += c["to"]
            area_acc["ONL_HUB"]["prev_tgt"] += p["to"]
            area_acc["ONL_HUB"]["total_sales"] += c["so"]

            if has_prev:
                d_log = c["l"] - p["l"]
                d_off = c["f"] - p["f"]
                d_or = c_or - p_or
                d_oh = c_oh - p_oh
                d_tot = c["t"] - p["t"]
                d_s_off = c["sf"] - p["sf"]
                d_s_onl = c["so"] - p["so"]
                d_s_tot = d_s_off + d_s_onl

                if d_s_off > 0:
                    area_acc["OFF"]["sales_inc"] += d_s_off
                    area_acc["LOG"]["sales_inc"] += d_s_off
                if d_s_onl > 0:
                    area_acc["ONL_REG"]["sales_inc"] += d_s_onl
                    area_acc["ONL_HUB"]["sales_inc"] += d_s_onl
                    area_acc["LOG"]["sales_inc"] += d_s_onl

                def diff_bins(prev_b: dict, curr_b: dict):
                    ins, outs = [], []
                    for bn in (set(prev_b.keys()) | set(curr_b.keys())):
                        dv = int(curr_b.get(bn, 0)) - int(prev_b.get(bn, 0))
                        if dv > 0: ins.append((bn, dv))
                        elif dv < 0: outs.append((bn, abs(dv)))
                    return ins, outs

                in_log, out_log = diff_bins(p.get("bl", {}), c.get("bl", {}))
                in_off, out_off = diff_bins(p.get("bf", {}), c.get("bf", {}))
                in_or, out_or   = diff_bins(p.get("bor", {}), c.get("bor", {}))
                in_oh, out_oh   = diff_bins(p.get("boh", {}), c.get("boh", {}))

                for ak, ins_l, outs_l in [
                    ("LOG", in_log, out_log), ("OFF", in_off, out_off),
                    ("ONL_REG", in_or, out_or), ("ONL_HUB", in_oh, out_oh)
                ]:
                    s_in = sum(q for _, q in ins_l)
                    s_out = sum(q for _, q in outs_l)
                    if s_in > 0:
                        area_acc[ak]["stock_in"] += s_in
                        area_acc[ak]["in_skus"] += 1
                    if s_out > 0:
                        area_acc[ak]["stock_out"] += s_out
                        area_acc[ak]["out_skus"] += 1

                if d_log == 0 and d_off == 0 and d_or == 0 and d_oh == 0 and d_s_off == 0 and d_s_onl == 0:
                    continue

                bin_notes = []
                if in_log: bin_notes.append("LOG Masuk: " + ", ".join([f"{b}(+{q})" for b, q in in_log]))
                if out_log: bin_notes.append("LOG Keluar: " + ", ".join([f"{b}(-{q})" for b, q in out_log]))
                if in_off: bin_notes.append("OFF Masuk: " + ", ".join([f"{b}(+{q})" for b, q in in_off]))
                if out_off: bin_notes.append("OFF Keluar: " + ", ".join([f"{b}(-{q})" for b, q in out_off]))
                if in_or: bin_notes.append("ONL Reg Masuk: " + ", ".join([f"{b}(+{q})" for b, q in in_or]))
                if out_or: bin_notes.append("ONL Reg Keluar: " + ", ".join([f"{b}(-{q})" for b, q in out_or]))
                if in_oh: bin_notes.append("HUB ONL Masuk: " + ", ".join([f"{b}(+{q})" for b, q in in_oh]))
                if out_oh: bin_notes.append("HUB ONL Keluar: " + ", ".join([f"{b}(-{q})" for b, q in out_oh]))

                reasons, tags = [], set()
                for lbl_a, ins_l in [("LOG", in_log), ("OFF", in_off), ("ONL REGULER", in_or), ("HUB ONLINE", in_oh)]:
                    tot_in = sum(q for _, q in ins_l)
                    if tot_in > 0:
                        reasons.append(f"Ada stock masuk di BIN {lbl_a} (+{tot_in} pcs)")
                        tags.add("STOCK_MASUK")

                if d_s_off > 0:
                    reasons.append(f"Penjualan Offline (+{d_s_off} pcs)" + (f" membuat BIN OFF turun ({d_off} pcs)" if d_off < 0 else ""))
                    tags.add("TURUN_SALES")
                if d_s_onl > 0:
                    reasons.append(f"Penjualan Online (+{d_s_onl} pcs)" + (f" (ONL Reg {d_or:+d}, HUB ONL {d_oh:+d})" if (d_or < 0 or d_oh < 0) else ""))
                    tags.add("TURUN_SALES")

                if d_tot < 0 and d_s_tot <= 0:
                    areas_down = []
                    if d_log < 0: areas_down.append(f"LOG({d_log})")
                    if d_off < 0: areas_down.append(f"OFF({d_off})")
                    if d_or < 0: areas_down.append(f"ONL_REG({d_or})")
                    if d_oh < 0: areas_down.append(f"HUB_ONL({d_oh})")
                    reasons.append(f"Stok menurun di {', '.join(areas_down)} tanpa penjualan baru (mutasi keluar / pindah BIN)")
                    tags.add("TURUN_NON_SALES")

                if d_tot == 0 and (d_log != 0 or d_off != 0 or d_or != 0 or d_oh != 0):
                    tags.add("GESER_AREA")
                    reasons.append("Pergeseran stok antar area BIN (total stok tetap)")

                arah = f"📈 MENINGKAT (+{d_tot})" if d_tot > 0 else (f"📉 MENURUN ({d_tot})" if d_tot < 0 else ("🔄 GESER AREA" if (d_log != 0 or d_off != 0 or d_or != 0 or d_oh != 0) else "🛒 UPDATE SALES"))

                detail_records.append({
                    "SKU": sku,
                    "NAMA BARANG": nm,
                    "SUB KATEGORI": sub,
                    "ARAH PERUBAHAN": arah,
                    "LOG (PREV ➔ NOW)": f"{p['l']} ➔ {c['l']} ({d_log:+d})",
                    "OFF (PREV ➔ NOW)": f"{p['f']} ➔ {c['f']} ({d_off:+d})",
                    "ONL REG (PREV ➔ NOW)": f"{p_or} ➔ {c_or} ({d_or:+d})",
                    "HUB ONL (PREV ➔ NOW)": f"{p_oh} ➔ {c_oh} ({d_oh:+d})",
                    "SALES OFF": f"{p['sf']} ➔ {c['sf']} ({d_s_off:+d})",
                    "SALES ONL": f"{p['so']} ➔ {c['so']} ({d_s_onl:+d})",
                    "DETAIL BIN BERUBAH": " | ".join(bin_notes) if bin_notes else "-",
                    "ANALISA PENYEBAB": "; ".join(reasons) if reasons else "-",
                    "_TAGS": ",".join(sorted(tags)),
                    "_ABS_MOVE": abs(d_tot) + abs(d_log) + abs(d_off) + abs(d_or) + abs(d_oh) + abs(d_s_tot)
                })
            else:
                diff_l = c["l"] - c["tl"]
                diff_f = c["f"] - c["tf"]
                diff_o = (c_or + c_oh) - c["to"]
                if diff_l == 0 and diff_f == 0 and diff_o == 0 and c_or == 0 and c_oh == 0:
                    continue

                reasons, tags = [], set()
                if diff_f < 0:
                    tags.add("TURUN_SALES" if (c["sf"] > 0 or c["io"] > 0) else "TURUN_NON_SALES")
                    reasons.append(f"BIN OFF kurang {abs(diff_f)} pcs (Stok {c['f']} vs Target {c['tf']}, Sales OFF: {c['sf']} pcs, Instock: {c['io']} pcs)")
                elif diff_f > 0:
                    tags.add("STOCK_MASUK")
                    reasons.append(f"BIN OFF surplus +{diff_f} pcs di atas target")

                if diff_o < 0:
                    tags.add("TURUN_SALES" if c["so"] > 0 else "TURUN_NON_SALES")
                    reasons.append(f"Online (Reg {c_or} + HUB {c_oh}) kurang {abs(diff_o)} pcs dari Target {c['to']}")
                elif diff_o > 0:
                    tags.add("STOCK_MASUK")
                    reasons.append(f"Online surplus +{diff_o} pcs (ONL Reg: {c_or}, HUB ONL: {c_oh} vs Target {c['to']})")

                if diff_l < 0:
                    tags.add("STOCK_MASUK")
                    reasons.append(f"BIN LOG kurang {abs(diff_l)} pcs (Stok {c['l']} vs Target {c['tl']})")
                elif diff_l > 0:
                    tags.add("GESER_AREA")
                    reasons.append(f"BIN LOG surplus +{diff_l} pcs (siap refill)")

                bins_now = []
                if c.get("bl"): bins_now.append("LOG: " + ", ".join([f"{b}({q})" for b, q in list(c["bl"].items())[:2]]))
                if c.get("bf"): bins_now.append("OFF: " + ", ".join([f"{b}({q})" for b, q in list(c["bf"].items())[:2]]))
                if c.get("bor"): bins_now.append("ONL REG: " + ", ".join([f"{b}({q})" for b, q in list(c["bor"].items())[:2]]))
                if c.get("boh"): bins_now.append("HUB ONL: " + ", ".join([f"{b}({q})" for b, q in list(c["boh"].items())[:2]]))

                detail_records.append({
                    "SKU": sku,
                    "NAMA BARANG": nm,
                    "SUB KATEGORI": sub,
                    "ARAH PERUBAHAN": "⚠️ DEFISIT AREA" if (diff_f < 0 or diff_o < 0 or diff_l < 0) else "📦 SURPLUS AREA",
                    "LOG (STOK / TGT)": f"{c['l']} / {c['tl']} ({diff_l:+d})",
                    "OFF (STOK / TGT)": f"{c['f']} / {c['tf']} ({diff_f:+d})",
                    "ONL REG": str(c_or),
                    "HUB ONL": str(c_oh),
                    "TGT ONL": str(c["to"]),
                    "SALES OFF": str(c["sf"]),
                    "SALES ONL": str(c["so"]),
                    "POSISI BIN SAAT INI": " | ".join(bins_now) if bins_now else "-",
                    "ANALISA PENYEBAB": "; ".join(reasons) if reasons else "-",
                    "_TAGS": ",".join(sorted(tags)),
                    "_ABS_MOVE": abs(diff_l) + abs(diff_f) + abs(diff_o) + c["sf"] + c["so"]
                })

        area_summary = {}
        for ak in ("LOG", "OFF", "ONL_REG", "ONL_HUB"):
            st = area_acc[ak]
            curr_pct = round((st["curr_qty"] / st["curr_tgt"] * 100.0), 1) if st["curr_tgt"] > 0 else 0.0
            prev_pct = round((st["prev_qty"] / st["prev_tgt"] * 100.0), 1) if (has_prev and st["prev_tgt"] > 0) else curr_pct
            net_qty_delta = (st["curr_qty"] - st["prev_qty"]) if has_prev else 0
            delta_pct = round(curr_pct - prev_pct, 1) if has_prev else 0.0

            area_summary[ak] = {
                **st,
                "curr_pct": curr_pct,
                "prev_pct": prev_pct,
                "delta_pct": delta_pct,
                "net_qty_delta": net_qty_delta
            }

        self.bs_area_analysis_summary.set(area_summary)

        df_ana = pd.DataFrame(detail_records)
        if not df_ana.empty:
            df_ana = df_ana.sort_values(by="_ABS_MOVE", ascending=False).reset_index(drop=True)

        self._raw_df_bs_analysis_base = df_ana
        self._apply_tab3_display_filter()

    def _apply_combined_bs_filters(self):
        """Kalkulasi Metrik Tab 1, Tab 2, dan Tab 3: Logistik berbasis ketersediaan INB, Offline capped + info kegemukan"""
        if self._raw_df_bs_alloc_base.empty:
            return

        df_alloc = self._raw_df_bs_alloc_base.copy()
        df_refill = self._raw_df_bs_refill_base.copy()

        selected_cats = self.bs_selected_categories()
        selected_area = self.bs_selected_area()

        if selected_cats and len(selected_cats) > 0:
            selected_clean = [str(x).strip().upper() for x in selected_cats if str(x).strip() != ""]
            if selected_clean:
                df_alloc = df_alloc[df_alloc["SUB KATEGORI"].isin(selected_clean)].copy()
                skus_valid = set(df_alloc["SKU"].unique())
                df_refill = df_refill[df_refill["SKU"].isin(skus_valid)].copy()

        if selected_area == "AREA OFFLINE":
            mask_off = (df_refill["QTY OFF"].astype(str).str.upper() != "NO REFILL") & \
                       (df_refill["QTY OFF"] != 0) & (df_refill["QTY OFF"] != "0")
            df_refill = df_refill[mask_off].copy()
        elif selected_area == "AREA ONLINE":
            mask_onl = (df_refill["QTY ONL"].astype(str).str.upper() != "NO REFILL") & \
                       (df_refill["QTY ONL"] != 0) & (df_refill["QTY ONL"] != "0")
            df_refill = df_refill[mask_onl].copy()
        elif selected_area == "AREA LOGISTIK":
            mask_log = (df_refill["QTY LOG"].astype(str).str.upper() != "NO REFILL") & \
                       (df_refill["QTY LOG"] != 0) & (df_refill["QTY LOG"] != "0")
            df_refill = df_refill[mask_log].copy()

        col_onl_tot = "QTY ONL TOTAL" if "QTY ONL TOTAL" in df_alloc.columns else "QTY ONL"

        tot_sku = len(df_alloc)
        tot_stk = int(df_alloc["TOTAL STOK"].sum()) if not df_alloc.empty else 0

        tot_qty_off     = int(df_alloc["QTY OFF"].sum()) if not df_alloc.empty else 0
        tot_qty_onl_reg = int(df_alloc["QTY ONL REG"].sum()) if (not df_alloc.empty and "QTY ONL REG" in df_alloc.columns) else 0
        tot_qty_onl_hub = int(df_alloc["QTY HUB ONL"].sum()) if (not df_alloc.empty and "QTY HUB ONL" in df_alloc.columns) else 0
        tot_qty_onl     = tot_qty_onl_reg + tot_qty_onl_hub

        tot_tgt_off = int(df_alloc["TARGET OFF"].sum()) if not df_alloc.empty else 0
        tot_tgt_onl = int(df_alloc["TARGET ONL"].sum()) if not df_alloc.empty else 0
        tot_tgt_log = int(df_alloc["TARGET LOG"].sum()) if not df_alloc.empty else 0

        # 1. LOGISTIK: Hanya dianggap defisit jika ada stok tertahan di INB yang belum dipindah ke LOG
        if not df_alloc.empty and "QTY INB" in df_alloc.columns:
            need_log_arr = np.maximum(0, df_alloc["TARGET LOG"].values - df_alloc["QTY LOG"].values)
            inb_wait_arr = np.minimum(need_log_arr, df_alloc["QTY INB"].values)
            inb_wait_pcs = int(inb_wait_arr.sum())
            defisit_log  = int((inb_wait_arr > 0).sum())
        else:
            inb_wait_pcs = 0
            defisit_log  = 0

        if not df_alloc.empty:
            perc_log = round(max(0.0, (tot_tgt_log - inb_wait_pcs) / tot_tgt_log * 100.0), 1) if tot_tgt_log > 0 else (100.0 if inb_wait_pcs == 0 else 0.0)
        else:
            perc_log = 0.0

        # 2. OFFLINE & ONLINE: Capped per SKU (max 100%) + catat kegemukan/over-stock di Offline
        cap_off     = int(np.minimum(df_alloc["QTY OFF"], df_alloc["TARGET OFF"]).sum()) if not df_alloc.empty else 0
        cap_onl_reg = int(np.minimum(df_alloc["QTY ONL REG"], df_alloc["TARGET ONL"]).sum()) if (not df_alloc.empty and "QTY ONL REG" in df_alloc.columns) else 0
        cap_onl_hub = int(np.minimum(df_alloc["QTY HUB ONL"], df_alloc["TARGET ONL"]).sum()) if (not df_alloc.empty and "QTY HUB ONL" in df_alloc.columns) else 0
        cap_onl     = int(np.minimum(df_alloc[col_onl_tot], df_alloc["TARGET ONL"]).sum()) if not df_alloc.empty else 0

        perc_off     = round((cap_off / tot_tgt_off * 100.0), 1) if tot_tgt_off > 0 else 0.0
        perc_on_reg  = round((cap_onl_reg / tot_tgt_onl * 100.0), 1) if tot_tgt_onl > 0 else 0.0
        perc_on_hub  = round((cap_onl_hub / tot_tgt_onl * 100.0), 1) if tot_tgt_onl > 0 else 0.0
        perc_on      = round((cap_onl / tot_tgt_onl * 100.0), 1) if tot_tgt_onl > 0 else 0.0

        over_off_arr  = np.maximum(0, df_alloc["QTY OFF"].values - df_alloc["TARGET OFF"].values) if not df_alloc.empty else np.array([])
        over_off_pcs  = int(over_off_arr.sum()) if len(over_off_arr) > 0 else 0
        over_off_sku  = int((over_off_arr > 0).sum()) if len(over_off_arr) > 0 else 0
        ratio_off_raw = round((tot_qty_off / tot_tgt_off * 100.0), 1) if tot_tgt_off > 0 else 0.0

        if not df_alloc.empty and "QTY ONL REG" in df_alloc.columns:
            over_onl_reg_arr = np.maximum(0, df_alloc["QTY ONL REG"].values - df_alloc["TARGET ONL"].values)
            over_onl_reg_pcs = int(over_onl_reg_arr.sum())
            over_onl_reg_sku = int((over_onl_reg_arr > 0).sum())
        else:
            over_onl_reg_pcs, over_onl_reg_sku = 0, 0
        ratio_onl_reg_raw = round((tot_qty_onl_reg / tot_tgt_onl * 100.0), 1) if tot_tgt_onl > 0 else 0.0

        if not df_alloc.empty and "QTY HUB ONL" in df_alloc.columns:
            over_onl_hub_arr = np.maximum(0, df_alloc["QTY HUB ONL"].values - df_alloc["TARGET ONL"].values)
            over_onl_hub_pcs = int(over_onl_hub_arr.sum())
            over_onl_hub_sku = int((over_onl_hub_arr > 0).sum())
        else:
            over_onl_hub_pcs, over_onl_hub_sku = 0, 0
        ratio_onl_hub_raw = round((tot_qty_onl_hub / tot_tgt_onl * 100.0), 1) if tot_tgt_onl > 0 else 0.0

        defisit_off = sum(1 for _, r in df_alloc.iterrows() if r["TARGET OFF"] > r["QTY OFF"])
        defisit_onl = sum(1 for _, r in df_alloc.iterrows() if r["TARGET ONL"] > r[col_onl_tot])

        self.bs_total_sku.set(tot_sku)
        self.bs_total_stock.set(tot_stk)
        self.bs_sku_need_off.set(defisit_off)
        self.bs_sku_need_on.set(defisit_onl)
        self.bs_sku_need_log.set(defisit_log)
        self.bs_perc_offline.set(perc_off)
        self.bs_perc_online.set(perc_on)
        self.bs_perc_online_reg.set(perc_on_reg)
        self.bs_perc_online_hub.set(perc_on_hub)
        self.bs_qty_online_reg.set(tot_qty_onl_reg)
        self.bs_qty_online_hub.set(tot_qty_onl_hub)
        self.bs_perc_logistik.set(perc_log)
        self.bs_qty_refill_total.set(len(df_refill))
        self.bs_over_off_pcs.set(over_off_pcs)
        self.bs_over_off_sku.set(over_off_sku)
        self.bs_ratio_off_raw.set(ratio_off_raw)
        self.bs_inb_wait_log_pcs.set(inb_wait_pcs)

        self.bs_over_onl_reg_pcs.set(over_onl_reg_pcs)
        self.bs_over_onl_reg_sku.set(over_onl_reg_sku)
        self.bs_ratio_onl_reg_raw.set(ratio_onl_reg_raw)
        self.bs_over_onl_hub_pcs.set(over_onl_hub_pcs)
        self.bs_over_onl_hub_sku.set(over_onl_hub_sku)
        self.bs_ratio_onl_hub_raw.set(ratio_onl_hub_raw)

        self._compute_tab3_analysis(selected_cats)

        prev_snap = self._prev_bs_snapshot
        if prev_snap and "skus" in prev_snap:
            prev_skus = prev_snap["skus"]
            selected_clean = [str(x).strip().upper() for x in (selected_cats or []) if str(x).strip() != ""]
            p_vals = [
                v for v in prev_skus.values()
                if not selected_clean or str(v.get("c", "")).upper() in selected_clean
            ]
            p_q_off     = sum(min(v.get("f", 0), v.get("tf", 0)) for v in p_vals)
            p_q_onl_reg = sum(min(v.get("or", 0), v.get("to", 0)) for v in p_vals)
            p_q_onl_hub = sum(min(v.get("oh", 0), v.get("to", 0)) for v in p_vals)
            p_q_onl     = sum(min(v.get("o", 0), v.get("to", 0)) for v in p_vals)

            p_t_off = sum(v.get("tf", 0) for v in p_vals)
            p_t_onl = sum(v.get("to", 0) for v in p_vals)
            p_t_log = sum(v.get("tl", 0) for v in p_vals)

            p_inb_wait_arr = [
                min(max(0, v.get("tl", 0) - v.get("l", 0)), v.get("inb", max(0, v.get("t", 0) - v.get("l", 0) - v.get("f", 0) - v.get("o", 0))))
                for v in p_vals
            ]
            p_inb_wait_pcs = sum(p_inb_wait_arr)
            p_def_log = sum(1 for x in p_inb_wait_arr if x > 0)

            p_perc_off     = round((p_q_off / p_t_off * 100.0), 1) if p_t_off > 0 else 0.0
            p_perc_onl_reg = round((p_q_onl_reg / p_t_onl * 100.0), 1) if p_t_onl > 0 else 0.0
            p_perc_onl_hub = round((p_q_onl_hub / p_t_onl * 100.0), 1) if p_t_onl > 0 else 0.0
            p_perc_onl     = round((p_q_onl / p_t_onl * 100.0), 1) if p_t_onl > 0 else 0.0
            p_perc_log     = round(max(0.0, (p_t_log - p_inb_wait_pcs) / p_t_log * 100.0), 1) if p_t_log > 0 else (100.0 if (p_vals and p_inb_wait_pcs == 0) else 0.0)

            p_def_off = sum(1 for v in p_vals if v.get("tf", 0) > v.get("f", 0))
            p_def_onl = sum(1 for v in p_vals if v.get("to", 0) > v.get("o", 0))

            self.bs_delta_offline.set(round(perc_off - p_perc_off, 1))
            self.bs_delta_online.set(round(perc_on - p_perc_onl, 1))
            self.bs_delta_online_reg.set(round(perc_on_reg - p_perc_onl_reg, 1))
            self.bs_delta_online_hub.set(round(perc_on_hub - p_perc_onl_hub, 1))
            self.bs_delta_logistik.set(round(perc_log - p_perc_log, 1))
            self.bs_delta_need_off.set(int(defisit_off - p_def_off))
            self.bs_delta_need_on.set(int(defisit_onl - p_def_onl))
            self.bs_delta_need_log.set(int(defisit_log - p_def_log))
            self.bs_delta_total_refill.set(0)
        else:
            self.bs_delta_offline.set(0.0)
            self.bs_delta_online.set(0.0)
            self.bs_delta_online_reg.set(0.0)
            self.bs_delta_online_hub.set(0.0)
            self.bs_delta_logistik.set(0.0)
            self.bs_delta_need_off.set(0)
            self.bs_delta_need_on.set(0)
            self.bs_delta_need_log.set(0)
            self.bs_delta_total_refill.set(0)

        self._raw_df_bs_alloc = df_alloc.copy()
        self._raw_df_bs_refill = df_refill.copy()

        self.df_bs_alloc_headers.set(df_alloc.columns.tolist() if not df_alloc.empty else [])
        self.df_bs_alloc_rows.set(df_alloc.fillna("").astype(str).values.tolist() if not df_alloc.empty else [])
        self.df_bs_refill_headers.set(df_refill.columns.tolist() if not df_refill.empty else [])
        self.df_bs_refill_rows.set(df_refill.fillna("").astype(str).values.tolist() if not df_refill.empty else [])
    # ==========================================================================
    # VALIDATION BARCODE SKU - STAGE 1 (FULL WARNA, RASA & COMPOSITE VARIANTS)
    # ==========================================================================
    def process_vbs_stage1(self, f_scan, f_list):
        try:
            import re
            import itertools

            def read_flexible_vbs(f_info):
                if not f_info: return pd.DataFrame()
                path = f_info[0]["datapath"]
                name = f_info[0]["name"].lower()
                df = pd.DataFrame()

                if name.endswith(('.xlsx', '.xls', '.xlsm')):
                    try:
                        xl = pd.ExcelFile(path)
                        for sheet in xl.sheet_names:
                            temp_df = xl.parse(sheet)
                            if temp_df.shape[1] >= 3:
                                df = temp_df
                                break
                        if df.empty: df = pd.read_excel(path)
                    except Exception:
                        df = pd.read_excel(path)
                else:
                    try:
                        df = pd.read_csv(path, sep=None, engine='python')
                    except Exception:
                        try: df = pd.read_csv(path, sep=';')
                        except Exception: df = pd.read_csv(path)

                if df.shape[1] == 1 and len(df) > 0:
                    first_col = str(df.columns[0])
                    sep = ';' if ';' in first_col else (',' if ',' in first_col else None)
                    if sep:
                        try: df = pd.read_csv(path, sep=sep)
                        except Exception: pass

                df = df.loc[:, ~df.columns.astype(str).str.contains('^Unnamed')]
                return df

            df_scan_raw = read_flexible_vbs(f_scan)
            df_list_raw = read_flexible_vbs(f_list)

            if df_scan_raw.empty or df_list_raw.empty:
                return False, "Kedua file (Data Scan & List Perubahan SKU) wajib diupload!"

            if df_scan_raw.shape[1] < 3:
                return False, f"File Data Scan hanya terdeteksi {df_scan_raw.shape[1]} kolom! Minimal 3 kolom (Kolom A=BIN, B=SKU, C=QTY)."

            if df_list_raw.shape[1] < 3:
                return False, f"File List Perubahan SKU hanya terdeteksi {df_list_raw.shape[1]} kolom! Minimal 3 kolom (Kolom A=SKU, B=ITEM NAME, C=VARIANT)."

            # 1. Bersihkan Data Scan
            df_scan = pd.DataFrame({
                'BIN': df_scan_raw.iloc[:, 0].astype(str).str.strip().str.upper(),
                'SKU': df_scan_raw.iloc[:, 1].astype(str).str.split('.').str[0].str.strip().str.upper(),
                'QTY': pd.to_numeric(df_scan_raw.iloc[:, 2], errors='coerce').fillna(0).astype(int)
            })

            # 2. Bersihkan Data List Perubahan SKU
            df_list = pd.DataFrame({
                'TARGET_SKU': df_list_raw.iloc[:, 0].astype(str).str.split('.').str[0].str.strip().str.upper(),
                'ITEM_NAME': df_list_raw.iloc[:, 1].astype(str).str.strip().str.upper(),
                'VARIANT': df_list_raw.iloc[:, 2].astype(str).str.split('.').str[0].str.strip().str.upper()
            }).drop_duplicates(subset=['TARGET_SKU'])

            valid_skus = set(df_list['TARGET_SKU'].unique())

            def clean_alnum(val):
                return re.sub(r'[^A-Z0-9]', '', str(val).upper())

            # ==================================================================
            # KAMUS MASTER: LENGKAP WARNA & RASA (SPORT, FASHION & NUTRITION)
            # ==================================================================
            VARIANT_GROUPS = [
                # --- VARIAN RASA (NUTRITION / ENERGY GEL / DRINK) ---
                ["SALTED CARAMEL", "SALTEDCARAMEL", "STDCARAMEL", "SC", "SALTED"],
                ["CHOCOLATE", "CHOCO", "COKLAT", "COKELAT", "CHOC", "COK"],
                ["STRAWBERRY", "STROBERI", "STR", "STRAW", "BERRY"],
                ["TRI-BERRY", "TRIBERRY", "TRI BERRY", "TB"],
                ["CARAMEL", "KARAMEL", "CRM"],
                ["ESPRESSO", "ESP", "COFFEE", "KOPI"],
                ["VANILLA BEAN", "VANILLABEAN", "VANILLA", "VANILA", "VAN", "VB"],
                ["COCO PANDAN", "COCOPANDAN", "PANDAN", "COCO", "CCP"],
                ["KOPI HAZELNUT", "KOPIHAZELNUT", "HAZELNUT", "COFFEE HAZELNUT", "KH", "HZL"],

                # --- VARIAN WARNA GANDA (COMPOSITE / DUA KATA) ---
                ["LIGHT BLUE", "LIGHTBLUE", "LBL", "LTBLUE", "BIRUMUDA", "BM"],
                ["LIGHT GREEN", "LIGHTGREEN", "LGR", "LTGREEN", "HIJAUMUDA", "HM"],
                ["LIGHT GREY", "LIGHTGREY", "LIGHT GRAY", "LGY", "ABUMUDA"],
                ["JET BLACK", "JETBLACK", "JB"],

                # --- VARIAN WARNA STANDAR & KHUSUS SPORT ---
                ["BLACK", "HITAM", "HIT", "BLK", "BK"],
                ["WHITE", "PUTIH", "WHI", "WHT", "WT", "PUT", "PTH"],
                ["RED", "MERAH", "MER", "MRH"],
                ["BLUE", "BIRU", "BLU", "BIR"],
                ["NAVY", "DONGKER", "NVY", "DNK"],
                ["GREY", "GRAY", "ABU", "ABUABU", "GRY", "GRE"],
                ["GREEN", "HIJAU", "GRN", "HIJ"],
                ["PINK", "MERAHMUDA", "PNK"],
                ["TURQUOISE", "TURQOISE", "TURQ", "TRQ", "TOSCA", "TOSKA", "CYAN", "TEAL"],
                ["YELLOW", "KUNING", "YEL", "YLW", "KUN"],
                ["CREAM", "KREM", "BEIGE", "BEG", "CRM"],
                ["ORANGE", "ORANYE", "OREN", "ORN", "ORG"],
                ["MAROON", "MARUN", "MRN"],
                ["STABILO", "STB", "NEON", "VOLT", "LIME", "FLUO", "FLUORESCENT"],
                ["BURGUNDY", "BGD", "BRG", "BUR", "WINE"],
                ["ELECTRICITY", "ELECTRIC", "ELEC", "ELC"],
                ["PURPLE", "UNGU", "PRP", "UNG", "VIOLET"],
                ["BROWN", "COKELAT", "COKLAT", "COK", "BRN"],
                ["GOLD", "EMAS", "GLD"],
                ["SILVER", "PERAK", "SLV"],
                ["CORAL", "CRL"],
                ["MAGENTA", "MAG"]
            ]

            # Buat mapping dua arah (Bidirectional)
            VARIANT_SYNONYMS = {}
            for grp in VARIANT_GROUPS:
                for word in grp:
                    VARIANT_SYNONYMS[word.upper()] = grp
                    VARIANT_SYNONYMS[clean_alnum(word)] = grp

            # Helper Penarik Seluruh Alias Varian
            def get_all_variant_aliases(variant_raw):
                v_str = str(variant_raw).strip().upper()
                clean_v = clean_alnum(v_str)
                aliases = {clean_v, v_str}

                # Cek di kamus
                for key in [v_str, clean_v]:
                    if key in VARIANT_SYNONYMS:
                        for syn in VARIANT_SYNONYMS[key]:
                            aliases.add(clean_alnum(syn))
                            aliases.add(syn.upper())

                # Cek jika ada kombinasi slash (misal BLACK/WHITE)
                if '/' in v_str:
                    parts = [p.strip() for p in v_str.split('/')]
                    part_syns = [VARIANT_SYNONYMS.get(p, [p]) for p in parts]
                    for combo in itertools.product(*part_syns):
                        aliases.add("".join([clean_alnum(c) for c in combo]))
                        aliases.add("/".join(combo))

                # Urutkan alias dari yang karakter alfanumeriknya terpanjang!
                # (Penting agar 'LIGHT BLUE' dicek sebelum 'BLUE', 'SALTED CARAMEL' sebelum 'CARAMEL')
                return sorted(list(aliases), key=lambda x: len(clean_alnum(x)), reverse=True)

            # Siapkan Database Pencarian
            list_lookup = []
            for _, r in df_list.iterrows():
                target_sku = r['TARGET_SKU']
                item_name = r['ITEM_NAME']
                variant = r['VARIANT']
                first_word = item_name.split()[0] if len(item_name.split()) > 0 else item_name
                list_lookup.append({
                    'TARGET_SKU': target_sku,
                    'ITEM_NAME': item_name,
                    'VARIANT': variant,
                    'CLEAN_ITEM': clean_alnum(item_name),
                    'CLEAN_VAR': clean_alnum(variant),
                    'CLEAN_FW': clean_alnum(first_word),
                    'VARIANT_ALIASES': get_all_variant_aliases(variant)
                })

            # PENTING: Urutkan kandidat berdasarkan panjang varian bersih terpanjang
            # (Contoh: 'SALTED CARAMEL' dicek sebelum 'CARAMEL', 'JET BLACK' sebelum 'BLACK')
            list_lookup.sort(key=lambda x: len(clean_alnum(x['VARIANT'])), reverse=True)

            # Helper Cek Kecocokan Varian
            def check_variant_match(s_raw, s_clean, cand):
                aliases = cand['VARIANT_ALIASES']

                for alias in aliases:
                    a_clean = clean_alnum(alias)
                    if not a_clean: continue

                    # Proteksi huruf tunggal agar L tidak mencocokkan XL, S tidak mencocokkan XS
                    if a_clean == 'L' and (s_clean.endswith('XL') or s_clean.endswith('XXL') or s_clean.endswith('3XL')):
                        continue
                    if a_clean == 'S' and (s_clean.endswith('XS') or s_clean.endswith('XXS')):
                        continue
                    if a_clean == 'M' and (s_clean.endswith('XM') or s_clean.endswith('XXM')):
                        continue

                    # 1. Jika angka ukuran sepatu (misal 39, 40, 42)
                    if a_clean.isdigit():
                        pattern = rf'(?:^|[^0-9]){re.escape(a_clean)}(?:[^0-9]|$)'
                        if bool(re.search(pattern, s_raw)) or s_clean.endswith(a_clean):
                            return True

                    # 2. Jika kode scan berakhiran dengan alias warna/rasa
                    if s_clean.endswith(a_clean):
                        return True

                    # 3. Atau dipisahkan tanda pemisah di raw string (misal: GEL-SC, ENERGY_ESP)
                    pattern_text = rf'(?:^|[\s\-_/]){re.escape(a_clean)}(?:[\s\-_/]|$)'
                    if re.search(pattern_text, s_raw, re.IGNORECASE):
                        return True

                return False

            # PENCARIAN CERDAS MULTI-TIER
            def match_candidate(scan_sku_raw):
                s_raw = str(scan_sku_raw).strip().upper()
                s_clean = clean_alnum(s_raw)
                if len(s_clean) < 2: return None

                best_fallback_match = None

                for cand in list_lookup:
                    item_clean = cand['CLEAN_ITEM']
                    fw_clean = cand['CLEAN_FW']

                    var_matched = check_variant_match(s_raw, s_clean, cand)

                    # PRIORITAS 1: Model/Kata Awal Cocok DAN Varian/Rasa Cocok 100%!
                    # Contoh: ASAVO21MER -> ASAVO21 + MER (RED)
                    # Contoh: STRCARAMEL -> STR + SC (SALTED CARAMEL)
                    if fw_clean and len(fw_clean) >= 2 and fw_clean in s_clean and var_matched:
                        return cand

                    # PRIORITAS 2: Bagian Awal Nama Barang Cocok DAN Varian/Rasa Cocok
                    if len(s_clean) >= 3 and item_clean.startswith(s_clean) and var_matched:
                        return cand

                    # PRIORITAS 3: Fallback untuk Barang Tanpa Varian (seperti Kaos Kaki 'A1 2002 03')
                    if len(s_clean) >= 3 and item_clean.startswith(s_clean):
                        if best_fallback_match is None:
                            best_fallback_match = cand

                    elif len(s_clean) >= 4 and s_clean in item_clean:
                        if best_fallback_match is None:
                            best_fallback_match = cand

                return best_fallback_match

            # 3. Proses Validasi Baris demi Baris
            compare_records = []
            valid_count = 0
            change_count = 0
            unmatched_count = 0

            for _, row in df_scan.iterrows():
                bn = row['BIN']
                sku_curr = row['SKU']
                qty_curr = row['QTY']

                # Jika SKU scan memang sudah merupakan SKU resmi
                if sku_curr in valid_skus:
                    m = df_list[df_list['TARGET_SKU'] == sku_curr].iloc[0]
                    compare_records.append({
                        'BIN': bn,
                        'SKU SCAN (BEFORE)': sku_curr,
                        'STATUS': 'VALID (SUDAH SESUAI)',
                        'SKU BARU (AFTER)': sku_curr,
                        'ITEM NAME': m['ITEM_NAME'],
                        'VARIANT': m['VARIANT'],
                        'QTY SCAN': qty_curr
                    })
                    valid_count += 1
                else:
                    # Cari kandidat perubahan
                    candidate = match_candidate(sku_curr)
                    if candidate is not None:
                        compare_records.append({
                            'BIN': bn,
                            'SKU SCAN (BEFORE)': sku_curr,
                            'STATUS': 'PERLU UBAH SKU',
                            'SKU BARU (AFTER)': candidate['TARGET_SKU'],
                            'ITEM NAME': candidate['ITEM_NAME'],
                            'VARIANT': candidate['VARIANT'],
                            'QTY SCAN': qty_curr
                        })
                        change_count += 1
                    else:
                        compare_records.append({
                            'BIN': bn,
                            'SKU SCAN (BEFORE)': sku_curr,
                            'STATUS': 'TIDAK TERDAFTAR (TETAP)',
                            'SKU BARU (AFTER)': sku_curr,
                            'ITEM NAME': '-',
                            'VARIANT': '-',
                            'QTY SCAN': qty_curr
                        })
                        unmatched_count += 1

            df_compare = pd.DataFrame(compare_records)

            self.vbs_total_scan_qty.set(int(df_scan['QTY'].sum()))
            self.vbs_total_scan_rows.set(len(df_scan))
            self.vbs_total_valid_rows.set(valid_count)
            self.vbs_total_change_rows.set(change_count)
            self.vbs_total_unmatched_rows.set(unmatched_count)

            self._raw_df_vbs_scan = df_scan.copy()
            self._raw_df_vbs_list = df_list.copy()
            self._raw_df_vbs_compare = df_compare.copy()

            self.df_vbs_compare_headers.set(df_compare.columns.tolist())
            self.df_vbs_compare_rows.set(df_compare.fillna("").astype(str).values.tolist())

            self.vbs_stage1_done.set(True)
            self.vbs_stage2_done.set(False)
            return True, f"Validasi Selesai! Ditemukan {change_count} baris yang perlu diperbarui."
        except Exception as e:
            return False, f"Gagal Validasi Barcode: {e}"

            
    def process_vbs_stage2(self):
        try:
            if self._raw_df_vbs_compare.empty:
                return False, "Data hasil validasi tahap 1 tidak ditemukan!"

            df_comp = self._raw_df_vbs_compare.copy()

            # 1. Buat Tabel Perubahan SKU Before & After (Hanya baris yang berubah)
            df_changes = df_comp[df_comp['STATUS'] == 'PERLU UBAH SKU'][[
                'BIN', 'SKU SCAN (BEFORE)', 'SKU BARU (AFTER)', 'ITEM NAME', 'VARIANT', 'QTY SCAN'
            ]].copy()

            # 2. Pivot Total Keseluruhan Data Scan Sesuai BIN dan SKU Baru
            df_pivot = df_comp.groupby(['BIN', 'SKU BARU (AFTER)'], as_index=False)['QTY SCAN'].sum()
            df_pivot.columns = ['BIN', 'SKU', 'TOTAL QTY SCAN']
            df_pivot = df_pivot.sort_values(by=['BIN', 'SKU']).reset_index(drop=True)

            self._raw_df_vbs_changes = df_changes.copy()
            self._raw_df_vbs_pivot = df_pivot.copy()

            self.df_vbs_changes_headers.set(df_changes.columns.tolist())
            self.df_vbs_changes_rows.set(df_changes.fillna("").astype(str).values.tolist())

            self.df_vbs_pivot_headers.set(df_pivot.columns.tolist())
            self.df_vbs_pivot_rows.set(df_pivot.fillna("").astype(str).values.tolist())

            self.vbs_stage2_done.set(True)
            return True, f"Perubahan SKU Berhasil Dieksekusi! Data scan ter-pivot menjadi {len(df_pivot)} kombinasi BIN & SKU."
        except Exception as e:
            return False, f"Gagal Eksekusi Tahap 2: {e}"

    
    
    # ==========================================================================
    # STANDARDIZER PERSIS 100% SESUAI GAMBAR EXCEL JEZPRO ANDA (KOLOM A - K)
    # ==========================================================================
    def _standardize_to_manual_excel_format(self, df_input):
        """
        Menata ulang kolom agar persis seperti file Excel manual Jezpro:
        Col A (0): Identify
        Col B (1): BIN
        Col C (2): SKU
        Col D (3): BRAND
        Col E (4): ITEM NAME
        Col F (5): VARIANT
        Col G (6): SUB KATEGORI
        Col H (7): Harga Beli
        Col I (8): Harga Jual
        Col J (9): QTY SYSTEM (PENTING: Ambil Col J, jangan tertukar dengan Col K 'QTY SO')
        """
        if df_input is None or df_input.empty:
            return pd.DataFrame()

        def get_col(exact_names, fallback_keywords, default_val=""):
            for col in df_input.columns:
                c_clean = str(col).strip().upper()
                for en in exact_names:
                    if c_clean == en.upper():
                        return df_input[col]
            for col in df_input.columns:
                c_clean = str(col).strip().upper()
                for fb in fallback_keywords:
                    if fb.upper() in c_clean:
                        return df_input[col]
            return pd.Series(default_val, index=df_input.index)

        s_ident = get_col(['IDENTIFY', 'NO'], ['IDENT'], range(1, len(df_input) + 1))
        s_bin   = get_col(['BIN'], ['LOKASI', 'RAK'], "")
        s_sku   = get_col(['SKU'], ['BARCODE', 'ITEM CODE'], "")
        s_brand = get_col(['BRAND'], ['MERK'], "UNKNOWN")
        s_name  = get_col(['ITEM NAME'], ['ARTIKEL', 'DESCRIPTION', 'NAMA BARANG'], "-")
        s_size  = get_col(['VARIANT'], ['VARIAN', 'SIZE', 'UKURAN'], "-")
        s_sub   = get_col(['SUB KATEGORI'], ['SUB CATEGORY', 'KATEGORI'], "UNKNOWN")
        s_beli  = get_col(['HARGA BELI'], ['COGS', 'BELI', 'PRICE'], 0)
        s_jual  = get_col(['HARGA JUAL'], ['JUAL', 'SELL'], 0)

        # KUNCI UTAMA: Wajib ambil Kolom J (QTY SYSTEM), JANGAN ambil Kolom K (QTY SO yang nilainya 0)
        s_qty = pd.Series(0, index=df_input.index)
        for col in df_input.columns:
            c_clean = str(col).strip().upper()
            if c_clean in ['QTY SYSTEM', 'QTY SYS', 'STOK', 'QUANTITY']:
                s_qty = df_input[col]
                break
            elif 'QTY' in c_clean and 'SO' not in c_clean:
                s_qty = df_input[col]
                break

        # Susun kembali menjadi 10 kolom persis Excel manual
        df_std = pd.DataFrame({
            "Identify": s_ident,
            "BIN": s_bin,
            "SKU": s_sku,
            "BRAND": s_brand,
            "ITEM NAME": s_name,
            "VARIANT": s_size,
            "SUB KATEGORI": s_sub,
            "Harga Beli": s_beli,
            "Harga Jual": s_jual,
            "QTY SYSTEM": s_qty
        })
        return df_std

    def _fetch_gsheet_tab_csv(self, sheet_id: str, tab_name: str) -> pd.DataFrame | None:
        """Tarik 1 tab spesifik dari Google Spreadsheet dalam format CSV (cepat & hemat RAM)."""
        import urllib.request

        encoded_tab = urllib.parse.quote(tab_name)
        url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/gviz/tq?tqx=out:csv&sheet={encoded_tab}&headers=1"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=45) as resp:
            raw_bytes = resp.read()

        text = raw_bytes.decode("utf-8-sig", errors="replace").strip()
        # Jika masih Private/Restricted, Google me-redirect ke halaman HTML login
        if not text or text.lstrip().startswith("<"):
            return None

        df = pd.read_csv(io.StringIO(text), dtype=str)
        return df

    def _fetch_gsheet_tab_xlsx_fallback(self, sheet_id: str, tab_name: str) -> pd.DataFrame | None:
        """Fallback download workbook XLSX jika endpoint CSV gagal."""
        import urllib.request

        url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=xlsx"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw_bytes = resp.read()

        if not raw_bytes or raw_bytes[:4] != b"PK\x03\x04":
            return None

        xl = pd.ExcelFile(io.BytesIO(raw_bytes), engine="openpyxl")
        matched = next((s for s in xl.sheet_names if s.strip().upper() == tab_name.upper()), None)
        if not matched:
            return None
        return pd.read_excel(xl, sheet_name=matched, dtype=str)

    def _download_gsheet_xlsx(self, sheet_id: str) -> bytes | None:
        """Download workbook Google Spreadsheet sebagai XLSX agar tipe data campuran (SKU & Variant) utuh 100%."""
        import urllib.request

        url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=xlsx"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw_bytes = resp.read()

        # Pastikan file benar-benar XLSX (header ZIP 'PK\x03\x04'), bukan HTML halaman login Google
        if raw_bytes and raw_bytes[:4] == b"PK\x03\x04":
            return raw_bytes
        return None

    def _fetch_gsheet_tab_gspread_fallback(self, sheet_id: str, tab_name: str) -> pd.DataFrame | None:
        """Fallback jika Spreadsheet masih Restricted tetapi server memiliki Service Account JSON."""
        try:
            import gspread
        except ImportError:
            return None

        gc = None
        env_json = os.environ.get("GOOGLE_CREDENTIALS_JSON", "").strip()
        if env_json.startswith("{"):
            try:
                gc = gspread.service_account_from_dict(json.loads(env_json))
            except Exception:
                gc = None

        if gc is None:
            for c_path in [
                os.environ.get("GOOGLE_APPLICATION_CREDENTIALS", ""),
                "service_account.json",
                "credentials.json",
                "google_credentials.json",
            ]:
                if c_path and os.path.exists(c_path):
                    try:
                        gc = gspread.service_account(filename=c_path)
                        break
                    except Exception:
                        continue

        if gc is None:
            return None

        sh = gc.open_by_key(sheet_id)
        ws = sh.worksheet(tab_name)
        vals = ws.get_all_values()
        if not vals or len(vals) < 2:
            return pd.DataFrame()
        return pd.DataFrame(vals[1:], columns=vals[0])

    def load_stock_from_gsheet_for_percentage_display(self, branch_name=None, silent=False, force_refresh=True):
        """Menarik data stok NEW & PREV cabang dari Google Spreadsheet."""
        try:
            BRANCH_TO_SHEET = {
                "JEZ SURABAYA": ("STOCK SURABAYA", "STOCK SURABAYA PREV", "SURABAYA"),
                "JEZ SIDOARJO": ("STOCK SIDOARJO", "STOCK SIDOARJO PREV", "SIDOARJO"),
                "JEZ SEMARANG": ("STOCK SEMARANG", "STOCK SEMARANG PREV", "SEMARANG"),
            }

            target_branch = branch_name if branch_name else self.pd_selected_branch()
            if target_branch not in BRANCH_TO_SHEET:
                target_branch = "JEZ SURABAYA"

            self.pd_selected_branch.set(target_branch)
            tab_name, prev_tab_name, log_code = BRANCH_TO_SHEET[target_branch]

            xl = self._get_gsheet_workbook_xlsx(force_refresh=force_refresh)
            df_raw = self._read_gsheet_tab_df(xl, tab_name)

            if df_raw.empty or df_raw.shape[1] < 10:
                if xl is None:
                    return False, (
                        f"Gagal mengakses tab '{tab_name}' di Google Spreadsheet! "
                        "Pastikan Share Spreadsheet sudah dibuka menjadi 'Anyone with the link (Viewer)'."
                    )
                return False, f"Data pada tab '{tab_name}' kosong atau kolom kurang dari 10 (A-J)."

            # Baca tab PREV jika tersedia
            df_prev_raw = self._read_gsheet_tab_df(xl, prev_tab_name)
            df_prev_std = pd.DataFrame()
            if not df_prev_raw.empty and df_prev_raw.shape[1] >= 10:
                df_prev_std = self._standardize_to_manual_excel_format(df_prev_raw)

            log_ts = self._get_snapshot_log_time(xl, log_code)
            wib_str = (log_ts + " WIB") if log_ts else (datetime.now(WIB).strftime("%d-%m-%Y %H:%M:%S") + " WIB")
            self.pd_last_sync_time.set(wib_str)
            self.pd_data_source.set(f"Google Sheet ({tab_name})")
            self.pd_prev_sheet_name.set(prev_tab_name if not df_prev_std.empty else "Belum ada PREV")

            df_standardized = self._standardize_to_manual_excel_format(df_raw)
            return self._process_dataframe_percentage_display(
                df_standardized,
                df_prev_std=df_prev_std,
                source_label=f"{target_branch} ({tab_name})"
            )
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Gagal memuat data Spreadsheet: {str(e)}"

    def _analyze_pd_dataframe(self, df: pd.DataFrame) -> dict:
        """Kalkulasi inti Percentage Display & Refill Lower Body (dipakai untuk NEW & PREV)."""
        df_clean = df.copy()

        col_b = df_clean.columns[1]   # BIN
        col_s = df_clean.columns[2]   # SKU
        col_d = df_clean.columns[3]   # BRAND
        col_e = df_clean.columns[4]   # ITEM NAME
        col_f = df_clean.columns[5]   # VARIANT
        col_g = df_clean.columns[6]   # SUB KATEGORI
        col_j = df_clean.columns[9]   # QTY SYSTEM

        df_clean['BIN_CLEAN']   = df_clean[col_b].fillna('').astype(str).str.strip().str.upper()
        df_clean['SKU_CLEAN']   = df_clean[col_s].fillna('').astype(str).str.strip().str.upper().str.replace(r'\.0$', '', regex=True)
        df_clean['BRAND_CLEAN'] = df_clean[col_d].fillna('UNKNOWN').astype(str).str.strip().str.upper()
        df_clean['DESC_CLEAN']  = df_clean[col_e].fillna('-').astype(str).str.strip()
        df_clean['SIZE_CLEAN']  = df_clean[col_f].fillna('-').astype(str).str.strip().str.upper()
        df_clean['CAT_CLEAN']   = df_clean[col_g].fillna('').astype(str).str.strip().str.upper()
        qty_str = df_clean[col_j].fillna('0').astype(str).str.strip().str.replace(',', '', regex=False)
        df_clean['QTY_NUM']     = pd.to_numeric(qty_str, errors='coerce').fillna(0).astype(int)

        invalid_subs = ['', 'NAN', 'NONE', '-', 'UNKNOWN', 'UNKNOWN SC', 'UKNOWN SC']
        df_clean = df_clean[~df_clean['CAT_CLEAN'].isin(invalid_subs) & (df_clean['CAT_CLEAN'] != '')].copy()

        df_clean['ARTICLE'] = df_clean['DESC_CLEAN'].str.upper()
        df_clean['ARTICLE'] = np.where(
            df_clean['ARTICLE'].isin(['', '-', 'NONE', 'NAN']),
            df_clean['SKU_CLEAN'],
            df_clean['ARTICLE']
        )

        is_toko_disp = df_clean['BIN_CLEAN'].str.contains('TOKO|DISPLAY', na=False)
        excl_display_src = "EVENT|REJECT|DEFECT|KARANTINA|PERBAIKAN|RESELLER|GARAGE|LIVE|GIFT|STAGGING|STAGING"
        is_valid_source = (~is_toko_disp) & (~df_clean['BIN_CLEAN'].str.contains(excl_display_src, na=False))

        df_excluded_bins = df_clean[df_clean['BIN_CLEAN'].str.contains(excl_display_src, na=False) & (df_clean['QTY_NUM'] > 0)]
        total_sku_excluded = df_excluded_bins['SKU_CLEAN'].nunique() if not df_excluded_bins.empty else 0

        df_clean['QTY_GUDANG_SRC'] = np.where(is_valid_source, df_clean['QTY_NUM'], 0)
        df_clean['QTY_TOKO_TGT']   = np.where(is_toko_disp, df_clean['QTY_NUM'], 0)

        art_agg = df_clean.groupby('ARTICLE', as_index=False).agg(
            GUDANG_QTY=('QTY_GUDANG_SRC', 'sum'),
            TOKO_QTY=('QTY_TOKO_TGT', 'sum')
        )

        art_on_display_set = set(art_agg[art_agg['TOKO_QTY'] > 0]['ARTICLE'])
        need_display_articles = set(art_agg[(art_agg['GUDANG_QTY'] > 0) & (art_agg['TOKO_QTY'] <= 0)]['ARTICLE'])

        raw_source = df_clean[
            (df_clean['ARTICLE'].isin(need_display_articles)) &
            is_valid_source &
            (df_clean['QTY_NUM'] > 0)
        ].copy()

        def get_bin_priority_tier(bin_name):
            b = str(bin_name).upper()
            if 'OFF' in b or 'RSN' in b: return 1
            elif 'LOG' in b: return 2
            elif 'ONL' in b: return 3
            return 4

        def get_area_label(bin_name):
            prio = get_bin_priority_tier(bin_name)
            if prio == 1: return "AREA OFFLINE"
            elif prio == 2: return "AREA LOGISTIK"
            elif prio == 3: return "AREA ONLINE"
            return "AREA LAINNYA"

        if not raw_source.empty:
            raw_source['PRIO'] = raw_source['BIN_CLEAN'].apply(get_bin_priority_tier)
            raw_source = raw_source.sort_values(by=['PRIO', 'QTY_NUM'], ascending=[True, False])

            detail_disp = raw_source.drop_duplicates(subset=['ARTICLE']).copy()
            detail_disp['ASAL_AREA'] = detail_disp['BIN_CLEAN'].apply(get_area_label)

            toko_sku_map = df_clean[is_toko_disp].groupby('SKU_CLEAN')['QTY_NUM'].sum().to_dict()
            detail_disp['QTY_TOKO_VAL'] = detail_disp['SKU_CLEAN'].map(toko_sku_map).fillna(0).astype(int)

            df_detail_view = pd.DataFrame({
                "Article": detail_disp['ARTICLE'],
                "SKU": detail_disp['SKU_CLEAN'],
                "Deskripsi Barang": detail_disp['DESC_CLEAN'],
                "Size Display": detail_disp['SIZE_CLEAN'],
                "Qty di Toko": detail_disp['QTY_TOKO_VAL'],
                "Asal Area": detail_disp['ASAL_AREA'],
                "Bin Lokasi": detail_disp['BIN_CLEAN'],
                "Qty In Bin": detail_disp['QTY_NUM'].astype(int)
            })
        else:
            df_detail_view = pd.DataFrame(columns=[
                "Article", "SKU", "Deskripsi Barang", "Size Display",
                "Qty di Toko", "Asal Area", "Bin Lokasi", "Qty In Bin"
            ])

        on_disp_cnt = len(art_on_display_set)
        need_disp_cnt = len(df_detail_view)
        tot_art_cnt = on_disp_cnt + need_disp_cnt
        perc_disp = (on_disp_cnt / tot_art_cnt * 100) if tot_art_cnt > 0 else 0.0
        perc_need = (need_disp_cnt / tot_art_cnt * 100) if tot_art_cnt > 0 else 0.0

        # Tab 2: Refill Lower Body
        df_lb = df_clean[df_clean['CAT_CLEAN'] == "LOWER BODY"].copy()
        lb_toko_map = {}

        if not df_lb.empty:
            excl_gudang_refill = "DEFECT|REJECT|KARANTINA|PERBAIKAN|EVENT|RESELLER"
            is_toko_bin = df_lb['BIN_CLEAN'].str.contains('TOKO', na=False)
            is_gudang_bin = (~is_toko_bin) & (~df_lb['BIN_CLEAN'].str.contains(excl_gudang_refill, na=False))

            toko_agg = df_lb[is_toko_bin].groupby('SKU_CLEAN', as_index=False)['QTY_NUM'].sum()
            toko_agg.columns = ['SKU_CLEAN', 'QTY_TOKO']
            lb_toko_map = dict(zip(toko_agg['SKU_CLEAN'], toko_agg['QTY_TOKO']))

            gudang_valid = df_lb[is_gudang_bin & (df_lb['QTY_NUM'] > 0)].copy()
            gudang_agg = gudang_valid.groupby('SKU_CLEAN', as_index=False)['QTY_NUM'].sum()
            gudang_agg.columns = ['SKU_CLEAN', 'QTY_GUDANG']

            sku_master = df_lb.drop_duplicates(subset=['SKU_CLEAN'])[[
                'SKU_CLEAN', 'BRAND_CLEAN', 'DESC_CLEAN', 'SIZE_CLEAN', 'CAT_CLEAN'
            ]].copy()
            sku_master.columns = ['SKU', 'BRAND', 'ITEM NAME', 'VARIANT', 'SUB KATEGORI']

            merged_refill = sku_master.merge(toko_agg, left_on='SKU', right_on='SKU_CLEAN', how='left') \
                                      .merge(gudang_agg, left_on='SKU', right_on='SKU_CLEAN', how='left')

            merged_refill['QTY_TOKO'] = merged_refill['QTY_TOKO'].fillna(0).astype(int)
            merged_refill['QTY_GUDANG'] = merged_refill['QTY_GUDANG'].fillna(0).astype(int)

            merged_refill = merged_refill[(merged_refill['QTY_TOKO'] < 10) & (merged_refill['QTY_GUDANG'] > 0)].copy()
            merged_refill['IS_ZERO'] = merged_refill['QTY_TOKO'] == 0
            merged_refill = merged_refill.sort_values(by=['IS_ZERO', 'QTY_GUDANG'], ascending=[False, False])

            refill_rows = []
            for _, r in merged_refill.iterrows():
                sku = r['SKU']
                qty_toko = int(r['QTY_TOKO'])
                stok_gudang = int(r['QTY_GUDANG'])
                rem_needed = min(10 - qty_toko, stok_gudang)

                bins_for_sku = gudang_valid[gudang_valid['SKU_CLEAN'] == sku].groupby('BIN_CLEAN', as_index=False)['QTY_NUM'].sum()
                if not bins_for_sku.empty:
                    bins_for_sku['PRIO'] = bins_for_sku['BIN_CLEAN'].apply(get_bin_priority_tier)
                    bins_for_sku = bins_for_sku.sort_values(by=['PRIO', 'QTY_NUM'], ascending=[True, False])

                    for _, b_row in bins_for_sku.iterrows():
                        if rem_needed <= 0:
                            break
                        b_name = b_row['BIN_CLEAN']
                        b_qty = int(b_row['QTY_NUM'])
                        if b_qty <= 0:
                            continue
                        take = min(rem_needed, b_qty)
                        refill_rows.append({
                            "BIN": b_name,
                            "SKU": sku,
                            "BRAND": r['BRAND'],
                            "ITEM NAME": r['ITEM NAME'],
                            "VARIANT": r['VARIANT'],
                            "SUB KATEGORI": r['SUB KATEGORI'],
                            "QTY TOKO": qty_toko,
                            "QTY REFILL": take,
                            "STOK GUDANG": stok_gudang
                        })
                        rem_needed -= take

            df_rt_view = pd.DataFrame(refill_rows) if refill_rows else pd.DataFrame(columns=[
                "BIN", "SKU", "BRAND", "ITEM NAME", "VARIANT",
                "SUB KATEGORI", "QTY TOKO", "QTY REFILL", "STOK GUDANG"
            ])
        else:
            df_rt_view = pd.DataFrame(columns=[
                "BIN", "SKU", "BRAND", "ITEM NAME", "VARIANT",
                "SUB KATEGORI", "QTY TOKO", "QTY REFILL", "STOK GUDANG"
            ])

        rt_sku_cnt = df_rt_view['SKU'].nunique() if not df_rt_view.empty else 0
        rt_prio_cnt = df_rt_view[df_rt_view['QTY TOKO'] == 0]['SKU'].nunique() if not df_rt_view.empty else 0
        rt_qty_cnt = int(df_rt_view['QTY REFILL'].sum()) if not df_rt_view.empty else 0

        return {
            "tot_art": tot_art_cnt,
            "on_disp": on_disp_cnt,
            "perc_disp": perc_disp,
            "need_disp": need_disp_cnt,
            "perc_need": perc_need,
            "excl_sku": total_sku_excluded,
            "on_disp_set": art_on_display_set,
            "need_disp_set": need_display_articles,
            "df_detail_view": df_detail_view,
            "rt_total_sku": rt_sku_cnt,
            "rt_priority_sku": rt_prio_cnt,
            "rt_total_qty_refill": rt_qty_cnt,
            "df_rt_view": df_rt_view,
            "lb_toko_map": lb_toko_map
        }

    def _process_dataframe_percentage_display(self, df, df_prev_std=None, source_label=""):
        try:
            if df.empty or df.shape[1] < 10:
                return False, "Format data stok tidak valid."

            curr = self._analyze_pd_dataframe(df)

            self.pd_total_art.set(curr["tot_art"])
            self.pd_on_display.set(curr["on_disp"])
            self.pd_perc_display.set(curr["perc_disp"])
            self.pd_need_display.set(curr["need_disp"])
            self.pd_perc_need.set(curr["perc_need"])
            self.pd_excluded_sku.set(curr["excl_sku"])

            self._raw_df_pd_display = curr["df_detail_view"].copy()
            self.df_pd_display_headers.set(curr["df_detail_view"].columns.tolist() if not curr["df_detail_view"].empty else [])
            self.df_pd_display_rows.set(curr["df_detail_view"].fillna("").astype(str).values.tolist() if not curr["df_detail_view"].empty else [])

            self.rt_total_sku.set(curr["rt_total_sku"])
            self.rt_priority_sku.set(curr["rt_priority_sku"])
            self.rt_total_qty_refill.set(curr["rt_total_qty_refill"])

            self._raw_df_rt_filtered = curr["df_rt_view"].copy()
            self.df_rt_headers.set(curr["df_rt_view"].columns.tolist() if not curr["df_rt_view"].empty else [])
            self.df_rt_rows.set(curr["df_rt_view"].fillna("").astype(str).values.tolist() if not curr["df_rt_view"].empty else [])

            # Kalkulasi Delta vs PREV
            delta_records = []
            if df_prev_std is not None and not df_prev_std.empty:
                prev = self._analyze_pd_dataframe(df_prev_std)
                self.pd_has_prev.set(True)
                self.pd_delta_total_art.set(curr["tot_art"] - prev["tot_art"])
                self.pd_delta_on_display.set(curr["on_disp"] - prev["on_disp"])
                self.pd_delta_perc_display.set(round(curr["perc_disp"] - prev["perc_disp"], 1))
                self.pd_delta_need_display.set(curr["need_disp"] - prev["need_disp"])
                self.pd_delta_perc_need.set(round(curr["perc_need"] - prev["perc_need"], 1))
                self.pd_delta_excluded_sku.set(curr["excl_sku"] - prev["excl_sku"])

                self.rt_delta_total_sku.set(curr["rt_total_sku"] - prev["rt_total_sku"])
                self.rt_delta_priority_sku.set(curr["rt_priority_sku"] - prev["rt_priority_sku"])
                self.rt_delta_total_qty_refill.set(curr["rt_total_qty_refill"] - prev["rt_total_qty_refill"])

                # 1. Artikel yang baru masuk display (sebelumnya Need Display -> sekarang On Display)
                resolved_disp = sorted(prev["need_disp_set"] & curr["on_disp_set"])
                for art in resolved_disp:
                    delta_records.append({
                        "KATEGORI": "DISPLAY AVAILABILITY",
                        "STATUS PERUBAHAN": "✅ SUDAH TERDISPLAY (SELESAI)",
                        "ARTICLE / SKU": art,
                        "KETERANGAN": "Sebelumnya kosong di toko (Need Display), sekarang sudah ada stok di TOKO."
                    })

                # 2. Artikel yang baru kosong di display (sebelumnya On Display -> sekarang Need Display)
                new_need = sorted(curr["need_disp_set"] - prev["need_disp_set"])
                for art in new_need:
                    delta_records.append({
                        "KATEGORI": "DISPLAY AVAILABILITY",
                        "STATUS PERUBAHAN": "🆕 BARU KOSONG (PERLU DISPLAY)",
                        "ARTICLE / SKU": art,
                        "KETERANGAN": "Stok display di toko habis, masih tersedia di gudang."
                    })

                # 3. Perubahan stok Toko untuk Lower Body
                all_lb_skus = set(curr["lb_toko_map"].keys()) | set(prev["lb_toko_map"].keys())
                for s_lb in sorted(all_lb_skus):
                    q_prev = int(prev["lb_toko_map"].get(s_lb, 0))
                    q_curr = int(curr["lb_toko_map"].get(s_lb, 0))
                    diff_q = q_curr - q_prev
                    if diff_q != 0 and (q_curr < 10 or q_prev < 10):
                        st_lbl = "📈 REFILL TOKO MASUK" if diff_q > 0 else "📉 STOK TOKO TERJUAL / TURUN"
                        delta_records.append({
                            "KATEGORI": "REFILL LOWER BODY",
                            "STATUS PERUBAHAN": st_lbl,
                            "ARTICLE / SKU": s_lb,
                            "KETERANGAN": f"Qty Toko: {q_prev} ➔ {q_curr} ({diff_q:+d} pcs)"
                        })
            else:
                self.pd_has_prev.set(False)
                self.pd_delta_total_art.set(0)
                self.pd_delta_on_display.set(0)
                self.pd_delta_perc_display.set(0.0)
                self.pd_delta_need_display.set(0)
                self.pd_delta_perc_need.set(0.0)
                self.pd_delta_excluded_sku.set(0)
                self.rt_delta_total_sku.set(0)
                self.rt_delta_priority_sku.set(0)
                self.rt_delta_total_qty_refill.set(0)

            df_delta_view = pd.DataFrame(delta_records) if delta_records else pd.DataFrame(
                columns=["KATEGORI", "STATUS PERUBAHAN", "ARTICLE / SKU", "KETERANGAN"]
            )
            self._raw_df_pd_delta = df_delta_view.copy()
            self.df_pd_delta_headers.set(df_delta_view.columns.tolist())
            self.df_pd_delta_rows.set(df_delta_view.fillna("").astype(str).values.tolist() if not df_delta_view.empty else [])

            self.pd_processed.set(True)
            return True, f"Data {source_label} berhasil dimuat! ({len(df):,} baris stok)"
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Gagal kalkulasi data display: {str(e)}"

    def apply_refill_filter(self, selected_subs):
        if self._raw_df_rt_base.empty:
            self.rt_total_sku.set(0)
            self.rt_priority_sku.set(0)
            self._raw_df_rt_filtered = pd.DataFrame()
            self.df_rt_headers.set([])
            self.df_rt_rows.set([])
            return

        df = self._raw_df_rt_base.copy()
        if selected_subs and len(selected_subs) > 0:
            df = df[df['SUB KATEGORI'].isin(selected_subs)]

        total_sku = len(df)
        priority_sku = int((df['QTY TOKO'] == 0).sum()) if not df.empty else 0

        self.rt_total_sku.set(total_sku)
        self.rt_priority_sku.set(priority_sku)

        self._raw_df_rt_filtered = df.copy()
        self.df_rt_headers.set(df.columns.tolist() if not df.empty else [])
        self.df_rt_rows.set(df.fillna("").astype(str).values.tolist() if not df.empty else [])


# ==========================================================================
    # GENERATOR SOAL EXCEL (100% AMAN DARI FILE CORRUPT & 0 BYTES)
    # ==========================================================================
    def generate_excel_practice_package(self):
        import io
        import time
        import random
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

        random.seed(int(time.time() * 1000))

        KUMPULAN_TOPIK = [
            {
                "tema": "Stok Sepatu Olahraga", "prefix": "SPT",
                "brands": ["SPECS", "ORTUSEIGHT", "MILLS", "MIZUNO", "PUMA"],
                "kategori": ["SEPATU BOLA", "SEPATU FUTSAL", "SEPATU RUNNING"],
                "label_lokasi": "LOKASI RAK", "satuan": "Pasang",
                "h_min": 25, "h_max": 75,
                "vendor": ["PT Mitra Sport Sejati", "PT Prima Atletik"]
            },
            {
                "tema": "Sneakers & Streetwear", "prefix": "SNK",
                "brands": ["PIERO", "NINETEN", "VENTELA", "COMPASS", "PATROBAS"],
                "kategori": ["LOW SNEAKERS", "HIGH SNEAKERS", "SLIP ON"],
                "label_lokasi": "AREA DISPLAY", "satuan": "Pasang",
                "h_min": 18, "h_max": 55,
                "vendor": ["PT Distrindo Retail Gaya", "PT Sepatu Lokal Mandiri"]
            },
            {
                "tema": "Distribusi Jersey Tim", "prefix": "JSY",
                "brands": ["SPECS", "MILLS", "ERIGO", "NOIJ", "WARRIX"],
                "kategori": ["JERSEY HOME", "JERSEY AWAY", "JERSEY THIRD"],
                "label_lokasi": "HANGER ZONE", "satuan": "Pcs",
                "h_min": 12, "h_max": 45,
                "vendor": ["PT Apparel Nusantara Sport", "Global Jersey Supply"]
            },
            {
                "tema": "Aksesoris & Kaos Kaki", "prefix": "ACC",
                "brands": ["AVO", "FAT", "SPECS", "ORTUSEIGHT", "APACS"],
                "kategori": ["KAOS KAKI GRIP", "DEKER SHINGUARD", "SARUNG TANGAN"],
                "label_lokasi": "RAK GANTUNG ACC", "satuan": "Pcs",
                "h_min": 4, "h_max": 20,
                "vendor": ["PT Perlengkapan Olahraga", "PT Mitra Aksesoris Atletik"]
            },
            {
                "tema": "Sepatu Safety Proyek", "prefix": "SFT",
                "brands": ["SAFETY JOGGER", "CHEETAH", "KRUSHERS", "KINGS"],
                "kategori": ["STEEL TOE BOOTS", "SLIP RESISTANT", "CHEMICAL BOOTS"],
                "label_lokasi": "PALLET GUDANG", "satuan": "Pasang",
                "h_min": 35, "h_max": 110,
                "vendor": ["PT Solusi Safety Nasional", "PT Proteksi Kerja Mandiri"]
            },
            {
                "tema": "Toko Retail Flagship", "prefix": "FLG",
                "brands": ["ADIDAS", "NIKE", "ASICS", "NEW BALANCE", "PUMA"],
                "kategori": ["ROAD RUNNING", "TRAIL RUNNING", "TRAINING GYM"],
                "label_lokasi": "TIER DISPLAY", "satuan": "Pasang",
                "h_min": 50, "h_max": 180,
                "vendor": ["Global Athletics Ltd", "PT Megastore Olahraga"]
            }
        ]

        PILIHAN_LOGIKA = [
            {"if_limit": 3, "if_true": "REFILL", "if_false": "AMAN", "countifs_limit": 5},
            {"if_limit": 5, "if_true": "RESTOCK", "if_false": "AMAN", "countifs_limit": 7},
            {"if_limit": 4, "if_true": "ORDER ULANG", "if_false": "AMAN", "countifs_limit": 6},
            {"if_limit": 2, "if_true": "KRITIS", "if_false": "AMAN", "countifs_limit": 4}
        ]

        if not hasattr(self, "_exam_paradigm_cycle"):
            self._exam_paradigm_cycle = 0
        else:
            self._exam_paradigm_cycle = (self._exam_paradigm_cycle + 1) % 4

        topik = random.choice(KUMPULAN_TOPIK)
        logika = random.choice(PILIHAN_LOGIKA)

        THEME_COLORS = [
            {"fill": "FF1A365D", "font": "FF1A365D"},
            {"fill": "FF276749", "font": "FF276749"},
            {"fill": "FF2D3748", "font": "FF2D3748"},
            {"fill": "FF742A2A", "font": "FF742A2A"},
            {"fill": "FF2C5282", "font": "FF2C5282"}
        ]
        color_choice = random.choice(THEME_COLORS)

        wb = Workbook()
        ws_main = wb.active
        ws_meta = wb.create_sheet(title="_SYS_EVAL_META")
        ws_meta.sheet_state = 'hidden'

        font_header = Font(name="Calibri", size=10, bold=True, color="FFFFFFFF")
        font_sub = Font(name="Calibri", size=11, bold=True, color=color_choice["font"])
        fill_theme = PatternFill(start_color=color_choice["fill"], end_color=color_choice["fill"], fill_type="solid")
        fill_yellow = PatternFill(start_color="FFFEFCBF", end_color="FFFEFCBF", fill_type="solid")
        fill_gold = PatternFill(start_color="FFC5A059", end_color="FFC5A059", fill_type="solid")
        border_thin = Border(left=Side(style='thin', color='FFCBD5E0'), right=Side(style='thin', color='FFCBD5E0'),
                             top=Side(style='thin', color='FFCBD5E0'), bottom=Side(style='thin', color='FFCBD5E0'))

        brands = topik["brands"]
        kategori_list = topik["kategori"]
        sku_ref_map = {}
        raw_items = []
        base_bc = int(8990000)

        for i in range(1, 61):
            br = random.choice(brands)
            kt = random.choice(kategori_list)
            sz = random.choice([39, 40, 41, 42, 43]) if "Pasang" in topik["satuan"] else random.choice(["S", "M", "L", "XL"])
            sku = f"{topik['prefix']}-{br[:3]}-{str(sz)[:2]}-{random.randint(100, 999)}"
            bc = int(base_bc + i)
            hb = random.randint(topik["h_min"], topik["h_max"]) * 10000
            hj = int(hb * 1.3)
            stok_awal = random.randint(6, 32)
            terjual = random.randint(0, stok_awal)
            sisa = stok_awal - terjual
            distrib = random.choice(topik["vendor"])
            sku_ref_map[sku] = distrib
            raw_items.append({
                "no": i, "bc": bc, "sku": sku, "brand": br, "item": f"{br} {kt}",
                "kat": kt, "size": sz, "rak": f"RAK-{random.choice(['A','B'])}{random.randint(1,5)}",
                "hb": hb, "hj": hj, "awal": stok_awal, "terjual": terjual, "sisa": sisa
            })

        # --- PARADIGMA 1: SINGLE SHEET ---
        if self._exam_paradigm_cycle == 0:
            paradigm = "SINGLE_SHEET"
            sheet_rekap_name = f"Laporan_{topik['prefix']}"
            sheet_data_name = sheet_rekap_name
            ws_main.title = sheet_rekap_name
            ws_main.sheet_view.showGridLines = True

            ws_main["A1"] = f"Latihan Excel - {topik['tema']} (Model 1 Sheet)"
            ws_main["A1"].font = Font(name="Calibri", size=13, bold=True, color=color_choice["font"])
            ws_main["A2"] = "Semua dikerjakan di sheet ini. Tabel distributor ada di kolom kanan (Q-R)."
            ws_main["A2"].font = Font(name="Calibri", size=10, italic=True, color="FF718096")

            ws_main["A4"] = "Ringkasan Total"; ws_main["A4"].font = font_sub
            ws_main["A5"] = "Total Sisa Stok (SUM)"; ws_main["A5"].fill = fill_theme; ws_main["A5"].font = font_header
            ws_main["B5"] = ""; ws_main["B5"].fill = fill_yellow
            ws_main["C5"] = "Total Barcode (COUNT)"; ws_main["C5"].fill = fill_theme; ws_main["C5"].font = font_header
            ws_main["D5"] = ""; ws_main["D5"].fill = fill_yellow

            ws_main["F4"] = "Penjualan per Brand"; ws_main["F4"].font = font_sub
            for c_i, h in enumerate(["Brand", "Terjual (SUMIF)", "Banyak SKU (COUNTIF)"], start=6):
                c = ws_main.cell(row=5, column=c_i, value=h); c.fill = fill_theme; c.font = font_header
            for b_i, br in enumerate(brands[:3], start=1):
                r = 5 + b_i
                ws_main.cell(row=r, column=6, value=br).font = Font(bold=True)
                ws_main.cell(row=r, column=7, value="").fill = fill_yellow
                ws_main.cell(row=r, column=8, value="").fill = fill_yellow

            ws_main["K4"] = "Rekap Multi-Syarat"; ws_main["K4"].font = font_sub
            for c_i, h in enumerate(["Brand", "Kategori", "Terjual (SUMIFS)", f"Stok>{logika['countifs_limit']} (COUNTIFS)"], start=11):
                c = ws_main.cell(row=5, column=c_i, value=h); c.fill = fill_theme; c.font = font_header
            sample_combo = [(brands[0], kategori_list[0]), (brands[1], kategori_list[1])]
            for idx, (b_name, k_name) in enumerate(sample_combo, start=1):
                r = 5 + idx
                ws_main.cell(row=r, column=11, value=b_name).font = Font(bold=True)
                ws_main.cell(row=r, column=12, value=k_name)
                ws_main.cell(row=r, column=13, value="").fill = fill_yellow
                ws_main.cell(row=r, column=14, value="").fill = fill_yellow

            headers = ["NO", "BARCODE", "SKU", "BRAND", "NAMA BARANG", "KATEGORI", "SIZE", topik["label_lokasi"],
                       "HARGA BELI", "HARGA JUAL", "STOK AWAL", "TERJUAL", "SISA STOK",
                       "DISTRIBUTOR (XLOOKUP)", f"STATUS (IF: SISA<={logika['if_limit']} '{logika['if_true']}', LAINNYA '{logika['if_false']}')"]
            for c_i, h in enumerate(headers, start=1):
                c = ws_main.cell(row=10, column=c_i, value=h); c.fill = fill_theme; c.font = font_header

            for r_i, item in enumerate(raw_items, start=11):
                row_vals = [item["no"], item["bc"], item["sku"], item["brand"], item["item"], item["kat"],
                            item["size"], item["rak"], item["hb"], item["hj"], item["awal"], item["terjual"], item["sisa"], "", ""]
                for c_i, val in enumerate(row_vals, start=1):
                    cell = ws_main.cell(row=r_i, column=c_i, value=val); cell.border = border_thin
                    if c_i in [9, 10]: cell.number_format = '"Rp "#,##0'
                    elif c_i in [14, 15]: cell.fill = fill_yellow

            ws_main["Q10"] = "KODE SKU"; ws_main["Q10"].fill = fill_gold; ws_main["Q10"].font = font_header
            ws_main["R10"] = "DISTRIBUTOR"; ws_main["R10"].fill = fill_gold; ws_main["R10"].font = font_header
            for r_i, (k_sku, v_dist) in enumerate(sku_ref_map.items(), start=11):
                ws_main.cell(row=r_i, column=17, value=k_sku)
                ws_main.cell(row=r_i, column=18, value=v_dist)

            meta_kvs = [
                ("paradigm", "SINGLE_SHEET"), ("rekap_sheet", sheet_rekap_name), ("data_sheet", sheet_data_name),
                ("cell_sum", "B5"), ("cell_count", "D5"),
                ("t2_start", "6"), ("t2_end", "8"), ("t2_col_brand", "6"), ("t2_col_sumif", "7"), ("t2_col_countif", "8"),
                ("t3_start", "6"), ("t3_end", "7"), ("t3_col_brand", "11"), ("t3_col_kat", "12"), ("t3_col_sumifs", "13"), ("t3_col_countifs", "14"),
                ("data_hdr_row", "10"), ("data_start_row", "11"), ("data_end_row", "70"),
                ("col_brand", "4"), ("col_kat", "6"), ("col_terjual", "12"), ("col_sisa", "13"), ("col_xlookup", "14"), ("col_if", "15")
            ]

        # --- PARADIGMA 2: FOOTER REKAP ---
        elif self._exam_paradigm_cycle == 1:
            paradigm = "FOOTER_REKAP"
            sheet_rekap_name = f"Data_{topik['prefix']}"
            sheet_data_name = sheet_rekap_name
            ws_main.title = sheet_rekap_name
            ws_ref = wb.create_sheet(title="Ref_Vendor")
            ws_main.sheet_view.showGridLines = True

            ws_main["A1"] = f"Latihan Excel - {topik['tema']} (Model Rekap di Bawah)"
            ws_main["A1"].font = Font(name="Calibri", size=13, bold=True, color=color_choice["font"])
            ws_main["A2"] = "Scroll ke bawah baris 64 untuk mengisi bagian rekapitulasi."
            ws_main["A2"].font = Font(name="Calibri", size=10, italic=True, color="FF718096")

            headers = ["NO", "BARCODE", "SKU", "BRAND", "NAMA BARANG", "KATEGORI", "SIZE", topik["label_lokasi"],
                       "HARGA BELI", "HARGA JUAL", "STOK AWAL", "TERJUAL", "SISA STOK",
                       "DISTRIBUTOR (XLOOKUP)", f"STATUS (IF: SISA<={logika['if_limit']} '{logika['if_true']}', LAINNYA '{logika['if_false']}')"]
            for c_i, h in enumerate(headers, start=1):
                c = ws_main.cell(row=4, column=c_i, value=h); c.fill = fill_theme; c.font = font_header

            for r_i, item in enumerate(raw_items, start=5):
                row_vals = [item["no"], item["bc"], item["sku"], item["brand"], item["item"], item["kat"],
                            item["size"], item["rak"], item["hb"], item["hj"], item["awal"], item["terjual"], item["sisa"], "", ""]
                for c_i, val in enumerate(row_vals, start=1):
                    cell = ws_main.cell(row=r_i, column=c_i, value=val); cell.border = border_thin
                    if c_i in [9, 10]: cell.number_format = '"Rp "#,##0'
                    elif c_i in [14, 15]: cell.fill = fill_yellow

            ws_main["B66"] = "TOTAL SISA STOK (SUM)"; ws_main["B66"].fill = fill_theme; ws_main["B66"].font = font_header
            ws_main["C66"] = ""; ws_main["C66"].fill = fill_yellow
            ws_main["B67"] = "TOTAL BARCODE (COUNT)"; ws_main["B67"].fill = fill_theme; ws_main["B67"].font = font_header
            ws_main["C67"] = ""; ws_main["C67"].fill = fill_yellow

            ws_main["E65"] = "Rekap Brand"; ws_main["E65"].font = font_sub
            for c_i, h in enumerate(["Brand", "Terjual (SUMIF)", "Banyak SKU (COUNTIF)"], start=5):
                c = ws_main.cell(row=66, column=c_i, value=h); c.fill = fill_theme; c.font = font_header
            for b_i, br in enumerate(brands[:3], start=1):
                r = 66 + b_i
                ws_main.cell(row=r, column=5, value=br).font = Font(bold=True)
                ws_main.cell(row=r, column=6, value="").fill = fill_yellow
                ws_main.cell(row=r, column=7, value="").fill = fill_yellow

            ws_main["I65"] = "Rekap Multi-Syarat"; ws_main["I65"].font = font_sub
            for c_i, h in enumerate(["Brand", "Kategori", "Terjual (SUMIFS)", f"Stok > {logika['countifs_limit']} (COUNTIFS)"], start=9):
                c = ws_main.cell(row=66, column=c_i, value=h); c.fill = fill_theme; c.font = font_header
            sample_combo = [(brands[0], kategori_list[0]), (brands[1], kategori_list[1])]
            for idx, (b_name, k_name) in enumerate(sample_combo, start=1):
                r = 66 + idx
                ws_main.cell(row=r, column=9, value=b_name).font = Font(bold=True)
                ws_main.cell(row=r, column=10, value=k_name)
                ws_main.cell(row=r, column=11, value="").fill = fill_yellow
                ws_main.cell(row=r, column=12, value="").fill = fill_yellow

            ws_ref.append(["SKU", "DISTRIBUTOR", "LEAD TIME"])
            for c_i in range(1, 4): ws_ref.cell(row=1, column=c_i).fill = fill_theme; ws_ref.cell(row=1, column=c_i).font = font_header
            for r_i, (k_sku, v_dist) in enumerate(sku_ref_map.items(), start=2):
                ws_ref.append([k_sku, v_dist, "3 Hari"])

            meta_kvs = [
                ("paradigm", "FOOTER_REKAP"), ("rekap_sheet", sheet_rekap_name), ("data_sheet", sheet_data_name),
                ("cell_sum", "C66"), ("cell_count", "C67"),
                ("t2_start", "67"), ("t2_end", "69"), ("t2_col_brand", "5"), ("t2_col_sumif", "6"), ("t2_col_countif", "7"),
                ("t3_start", "67"), ("t3_end", "68"), ("t3_col_brand", "9"), ("t3_col_kat", "10"), ("t3_col_sumifs", "11"), ("t3_col_countifs", "12"),
                ("data_hdr_row", "4"), ("data_start_row", "5"), ("data_end_row", "64"),
                ("col_brand", "4"), ("col_kat", "6"), ("col_terjual", "12"), ("col_sisa", "13"), ("col_xlookup", "14"), ("col_if", "15")
            ]

        # --- PARADIGMA 3: MULTI SHEET ---
        elif self._exam_paradigm_cycle == 2:
            paradigm = "MULTI_SHEET"
            sheet_rekap_name = f"Rekap_{topik['prefix']}"
            sheet_data_name = f"Data_{topik['prefix']}"
            ws_main.title = sheet_rekap_name
            ws_data = wb.create_sheet(title=sheet_data_name)
            ws_ref = wb.create_sheet(title="Master_Vendor")
            ws_main.sheet_view.showGridLines = True

            ws_main["A1"] = f"Latihan Excel - {topik['tema']} (Model 3 Sheet)"
            ws_main["A1"].font = Font(name="Calibri", size=13, bold=True, color=color_choice["font"])
            ws_main["A2"] = f"Kerjakan rekap di sheet ini dengan mengambil data dari sheet '{sheet_data_name}'."
            ws_main["A2"].font = Font(name="Calibri", size=10, italic=True, color="FF718096")

            ws_main["A4"] = "1. Ringkasan Total"; ws_main["A4"].font = font_sub
            for c_i, h in enumerate(["Keterangan", "Hasil Rumus"], start=1):
                c = ws_main.cell(row=5, column=c_i, value=h); c.fill = fill_theme; c.font = font_header
            ws_main["A6"] = "Total Sisa Stok"; ws_main["B6"] = ""; ws_main["B6"].fill = fill_yellow
            ws_main["A7"] = "Total Barcode"; ws_main["B7"] = ""; ws_main["B7"].fill = fill_yellow

            ws_main["A9"] = "2. Rekap per Brand"; ws_main["A9"].font = font_sub
            for c_i, h in enumerate(["No", "Brand", "Terjual (SUMIF)", "Banyak SKU (COUNTIF)"], start=1):
                c = ws_main.cell(row=10, column=c_i, value=h); c.fill = fill_theme; c.font = font_header
            for idx, br in enumerate(brands[:4], start=1):
                r = 10 + idx
                ws_main.cell(row=r, column=1, value=idx).alignment = Alignment(horizontal="center")
                ws_main.cell(row=r, column=2, value=br).font = Font(bold=True)
                ws_main.cell(row=r, column=3, value="").fill = fill_yellow
                ws_main.cell(row=r, column=4, value="").fill = fill_yellow

            start_t3 = 10 + len(brands[:4]) + 2
            ws_main.cell(row=start_t3, column=1, value="3. Rekap Multi-Kriteria").font = font_sub
            for c_i, h in enumerate(["No", "Brand", "Kategori", "Terjual (SUMIFS)", f"Stok > {logika['countifs_limit']} (COUNTIFS)"], start=1):
                c = ws_main.cell(row=start_t3 + 1, column=c_i, value=h); c.fill = fill_theme; c.font = font_header
            sample_combo = [(brands[0], kategori_list[0]), (brands[1], kategori_list[1])]
            for idx, (b_name, k_name) in enumerate(sample_combo, start=1):
                r = start_t3 + 1 + idx
                ws_main.cell(row=r, column=1, value=idx).alignment = Alignment(horizontal="center")
                ws_main.cell(row=r, column=2, value=b_name).font = Font(bold=True)
                ws_main.cell(row=r, column=3, value=k_name)
                ws_main.cell(row=r, column=4, value="").fill = fill_yellow
                ws_main.cell(row=r, column=5, value="").fill = fill_yellow

            headers = ["NO", "BARCODE", "SKU", "BRAND", "NAMA BARANG", "KATEGORI", "SIZE", topik["label_lokasi"],
                       "HARGA BELI", "HARGA JUAL", "STOK AWAL", "TERJUAL", "SISA STOK",
                       "DISTRIBUTOR (XLOOKUP)", f"STATUS (IF: SISA<={logika['if_limit']} '{logika['if_true']}', LAINNYA '{logika['if_false']}')"]
            for c_i, h in enumerate(headers, start=1):
                c = ws_data.cell(row=1, column=c_i, value=h); c.fill = fill_theme; c.font = font_header
            for r_i, item in enumerate(raw_items, start=2):
                row_vals = [item["no"], item["bc"], item["sku"], item["brand"], item["item"], item["kat"],
                            item["size"], item["rak"], item["hb"], item["hj"], item["awal"], item["terjual"], item["sisa"], "", ""]
                for c_i, val in enumerate(row_vals, start=1):
                    cell = ws_data.cell(row=r_i, column=c_i, value=val); cell.border = border_thin
                    if c_i in [9, 10]: cell.number_format = '"Rp "#,##0'
                    elif c_i in [14, 15]: cell.fill = fill_yellow

            ws_ref.append(["SKU", "DISTRIBUTOR", "LEAD TIME"])
            for c_i in range(1, 4): ws_ref.cell(row=1, column=c_i).fill = fill_theme; ws_ref.cell(row=1, column=c_i).font = font_header
            for r_i, (k_sku, v_dist) in enumerate(sku_ref_map.items(), start=2):
                ws_ref.append([k_sku, v_dist, "2 Hari"])

            meta_kvs = [
                ("paradigm", "MULTI_SHEET"), ("rekap_sheet", sheet_rekap_name), ("data_sheet", sheet_data_name),
                ("cell_sum", "B6"), ("cell_count", "B7"),
                ("t2_start", "11"), ("t2_end", str(10 + len(brands[:4]))), ("t2_col_brand", "2"), ("t2_col_sumif", "3"), ("t2_col_countif", "4"),
                ("t3_start", str(start_t3 + 2)), ("t3_end", str(start_t3 + 1 + len(sample_combo))),
                ("t3_col_brand", "2"), ("t3_col_kat", "3"), ("t3_col_sumifs", "4"), ("t3_col_countifs", "5"),
                ("data_hdr_row", "1"), ("data_start_row", "2"), ("data_end_row", "61"),
                ("col_brand", "4"), ("col_kat", "6"), ("col_terjual", "12"), ("col_sisa", "13"), ("col_xlookup", "14"), ("col_if", "15")
            ]

        # --- PARADIGMA 4: MID COLUMNS RANDOM ---
        else:
            paradigm = "MID_COLUMNS_RANDOM"
            sheet_rekap_name = f"Dashboard_{topik['prefix']}"
            sheet_data_name = f"Data_{topik['prefix']}"
            ws_main.title = sheet_rekap_name
            ws_data = wb.create_sheet(title=sheet_data_name)
            ws_ref = wb.create_sheet(title="Ref_Vendor")
            ws_main.sheet_view.showGridLines = True

            ws_main["A1"] = f"Latihan Excel - {topik['tema']} (Model Kolom Tengah)"
            ws_main["A1"].font = Font(name="Calibri", size=13, bold=True, color=color_choice["font"])
            ws_main["A2"] = f"Perhatian: Di sheet '{sheet_data_name}', kolom XLOOKUP & IF ditaruh di TENGAH (Kolom D & E)!"
            ws_main["A2"].font = Font(name="Calibri", size=10, italic=True, color="FF718096")

            ws_main["A4"] = "Ringkasan Total"; ws_main["A4"].font = font_sub
            ws_main["A5"] = "Total Sisa Stok (SUM)"; ws_main["A5"].fill = fill_theme; ws_main["A5"].font = font_header
            ws_main["B5"] = ""; ws_main["B5"].fill = fill_yellow
            ws_main["C5"] = "Total Barcode (COUNT)"; ws_main["C5"].fill = fill_theme; ws_main["C5"].font = font_header
            ws_main["D5"] = ""; ws_main["D5"].fill = fill_yellow

            ws_main["A7"] = "Penjualan per Brand"; ws_main["A7"].font = font_sub
            for c_i, h in enumerate(["No", "Brand", "Terjual (SUMIF)", "Banyak SKU (COUNTIF)"], start=1):
                c = ws_main.cell(row=8, column=c_i, value=h); c.fill = fill_theme; c.font = font_header
            for idx, br in enumerate(brands[:3], start=1):
                r = 8 + idx
                ws_main.cell(row=r, column=1, value=idx).alignment = Alignment(horizontal="center")
                ws_main.cell(row=r, column=2, value=br).font = Font(bold=True)
                ws_main.cell(row=r, column=3, value="").fill = fill_yellow
                ws_main.cell(row=r, column=4, value="").fill = fill_yellow

            ws_main["F7"] = "Rekap Multi-Syarat"; ws_main["F7"].font = font_sub
            for c_i, h in enumerate(["No", "Brand", "Kategori", "Terjual (SUMIFS)", f"Stok > {logika['countifs_limit']} (COUNTIFS)"], start=6):
                c = ws_main.cell(row=8, column=c_i, value=h); c.fill = fill_theme; c.font = font_header
            sample_combo = [(brands[0], kategori_list[0]), (brands[1], kategori_list[1])]
            for idx, (b_name, k_name) in enumerate(sample_combo, start=1):
                r = 8 + idx
                ws_main.cell(row=r, column=6, value=idx).alignment = Alignment(horizontal="center")
                ws_main.cell(row=r, column=7, value=b_name).font = Font(bold=True)
                ws_main.cell(row=r, column=8, value=k_name)
                ws_main.cell(row=r, column=9, value="").fill = fill_yellow
                ws_main.cell(row=r, column=10, value="").fill = fill_yellow

            headers = ["NO", "BARCODE", "SKU", "DISTRIBUTOR (XLOOKUP)", f"STATUS (IF: <={logika['if_limit']} {logika['if_true']})",
                       "BRAND", "NAMA BARANG", "KATEGORI", "SIZE", topik["label_lokasi"],
                       "HARGA BELI", "HARGA JUAL", "STOK AWAL", "TERJUAL", "SISA STOK"]
            for c_i, h in enumerate(headers, start=1):
                c = ws_data.cell(row=1, column=c_i, value=h)
                c.fill = fill_gold if c_i in [4, 5] else fill_theme
                c.font = font_header

            for r_i, item in enumerate(raw_items, start=2):
                row_vals = [item["no"], item["bc"], item["sku"], "", "", item["brand"],
                            item["item"], item["kat"], item["size"], item["rak"],
                            item["hb"], item["hj"], item["awal"], item["terjual"], item["sisa"]]
                for c_i, val in enumerate(row_vals, start=1):
                    cell = ws_data.cell(row=r_i, column=c_i, value=val); cell.border = border_thin
                    if c_i in [4, 5]: cell.fill = fill_yellow
                    elif c_i in [11, 12]: cell.number_format = '"Rp "#,##0'

            ws_ref.append(["SKU", "DISTRIBUTOR", "LEAD TIME"])
            for c_i in range(1, 4): ws_ref.cell(row=1, column=c_i).fill = fill_theme; ws_ref.cell(row=1, column=c_i).font = font_header
            for r_i, (k_sku, v_dist) in enumerate(sku_ref_map.items(), start=2):
                ws_ref.append([k_sku, v_dist, "4 Hari"])

            meta_kvs = [
                ("paradigm", "MID_COLUMNS_RANDOM"), ("rekap_sheet", sheet_rekap_name), ("data_sheet", sheet_data_name),
                ("cell_sum", "B5"), ("cell_count", "D5"),
                ("t2_start", "9"), ("t2_end", "11"), ("t2_col_brand", "2"), ("t2_col_sumif", "3"), ("t2_col_countif", "4"),
                ("t3_start", "9"), ("t3_end", "10"), ("t3_col_brand", "7"), ("t3_col_kat", "8"), ("t3_col_sumifs", "9"), ("t3_col_countifs", "10"),
                ("data_hdr_row", "1"), ("data_start_row", "2"), ("data_end_row", "61"),
                ("col_brand", "6"), ("col_kat", "8"), ("col_terjual", "14"), ("col_sisa", "15"), ("col_xlookup", "4"), ("col_if", "5")
            ]

        # Tulis metadata lengkap ke sheet tersembunyi
        for k, v in meta_kvs:
            ws_meta.append([k, str(v)])
        ws_meta.append(["if_limit", str(logika["if_limit"])])
        ws_meta.append(["if_true", logika["if_true"]])
        ws_meta.append(["if_false", logika["if_false"]])
        ws_meta.append(["countifs_limit", str(logika["countifs_limit"])])

        for sheet in wb.worksheets:
            if not sheet.title.startswith("_SYS"):
                for col in sheet.columns:
                    col_letter = col[0].column_letter
                    sheet.column_dimensions[col_letter].width = 15

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return buf.getvalue()
# ==========================================================================
    # AUTO-GRADER 100% DINAMIS (OTOMATIS MENYESUAIKAN SELURUH MODEL & PARADIGMA)
    # ==========================================================================
    def grade_excel_practice(self, f_exam):
        try:
            import openpyxl
            import pandas as pd
            import re

            if not f_exam:
                return False, "Silakan upload file Excel jawabanmu terlebih dahulu!"

            path = f_exam[0]["datapath"]
            wb_form = openpyxl.load_workbook(path, data_only=False)
            wb_vals = openpyxl.load_workbook(path, data_only=True)

            # 1. BACA METADATA DARI FILE (JIKA ADA)
            meta = {}
            if "_SYS_EVAL_META" in wb_vals.sheetnames:
                try:
                    for r in wb_vals["_SYS_EVAL_META"].iter_rows(values_only=True):
                        if r and len(r) >= 2 and r[0] is not None:
                            meta[str(r[0]).strip()] = str(r[1]).strip()
                except Exception:
                    pass

            def safe_float(val, default=0.0):
                try:
                    if val is None or val == "": return default
                    s = str(val).strip().replace("Rp", "").replace(".", "").replace(",", ".")
                    return float(s)
                except Exception:
                    return default

            def clean_f(val):
                return str(val or "").strip().upper().replace(" ", "").replace(";", ",")

            if_limit = safe_float(meta.get("if_limit", 3), 3.0)
            if_true_text = str(meta.get("if_true", "REFILL")).strip().upper()
            if_false_text = str(meta.get("if_false", "AMAN")).strip().upper()
            countifs_limit = safe_float(meta.get("countifs_limit", 5), 5.0)

            # 2. IDENTIFIKASI SHEET REKAP DAN SHEET DATA TRANSAKSI
            rekap_sheet_name = meta.get("rekap_sheet")
            if not rekap_sheet_name or rekap_sheet_name not in wb_form.sheetnames:
                rekap_sheet_name = next(
                    (s for s in wb_form.sheetnames if any(k in s.upper() for k in ["REKAP", "LAPORAN", "DASHBOARD"])),
                    wb_form.sheetnames[0]
                )

            data_sheet_name = meta.get("data_sheet")
            if not data_sheet_name or data_sheet_name not in wb_form.sheetnames:
                data_sheet_name = next(
                    (s for s in wb_form.sheetnames if s != rekap_sheet_name and not s.startswith("_SYS")),
                    rekap_sheet_name
                )

            ws_rk_f = wb_form[rekap_sheet_name]
            ws_rk_v = wb_vals[rekap_sheet_name]
            ws_dt_f = wb_form[data_sheet_name]
            ws_dt_v = wb_vals[data_sheet_name]

            # 3. DETEKSI TABEL TRANSAKSI SECARA AKURAT (CARI HEADER HARGA BELI & STOK AWAL)
            dt_rows = list(ws_dt_v.iter_rows(values_only=True))
            hdr_dt_row = None
            headers_dt = []

            for r_idx, r_vals in enumerate(dt_rows[:70], start=1):
                r_upper = [str(x or "").strip().upper() for x in r_vals]
                # Header tabel transaksi selalu memiliki HARGA BELI dan STOK AWAL (tidak pernah ada di tabel rekap)
                if any("HARGA BELI" in x or "HARGA" in x for x in r_upper) and any("STOK AWAL" in x for x in r_upper):
                    hdr_dt_row = r_idx
                    headers_dt = r_upper
                    break

            if hdr_dt_row is None:
                hdr_dt_row = int(meta.get("data_hdr_row", 10 if len(dt_rows) >= 10 else 1))
                headers_dt = [str(x or "").strip().upper() for x in dt_rows[hdr_dt_row - 1]]

            data_start_row = int(meta.get("data_start_row", hdr_dt_row + 1))
            data_end_row = int(meta.get("data_end_row", min(data_start_row + 59, len(dt_rows))))

            # Cari index kolom di tabel transaksi
            col_brand_idx = next((i for i, c in enumerate(headers_dt, 1) if c == "BRAND"), int(meta.get("col_brand", 4)))
            col_kat_idx = next((i for i, c in enumerate(headers_dt, 1) if c == "KATEGORI"), int(meta.get("col_kat", 6)))
            col_terjual_idx = next((i for i, c in enumerate(headers_dt, 1) if c == "TERJUAL" and "SUMIF" not in c), int(meta.get("col_terjual", 12)))
            col_sisa_idx = next((i for i, c in enumerate(headers_dt, 1) if "SISA" in c and "STATUS" not in c), int(meta.get("col_sisa", 13)))
            col_x_idx = next((i for i, c in enumerate(headers_dt, 1) if "DISTRIBUTOR" in c or "XLOOKUP" in c), int(meta.get("col_xlookup", 14)))
            col_if_idx = next((i for i, c in enumerate(headers_dt, 1) if "STATUS" in c or "IF" in c), int(meta.get("col_if", 15)))

            # Ambil seluruh 60 data aktual sebagai kunci jawaban
            records = []
            for r in range(data_start_row, data_end_row + 1):
                br_val = str(ws_dt_v.cell(row=r, column=col_brand_idx).value or "").strip().upper()
                kt_val = str(ws_dt_v.cell(row=r, column=col_kat_idx).value or "").strip().upper()
                tj_val = safe_float(ws_dt_v.cell(row=r, column=col_terjual_idx).value)
                si_val = safe_float(ws_dt_v.cell(row=r, column=col_sisa_idx).value)
                records.append({
                    "BRAND": br_val, "KATEGORI": kt_val,
                    "TERJUAL": tj_val, "SISA": si_val
                })
            df_stk = pd.DataFrame(records)

            # 4. DETEKSI POSISI TABEL REKAP (SUM, COUNT, SUMIF, COUNTIF, SUMIFS, COUNTIFS)
            rk_rows = list(ws_rk_v.iter_rows(values_only=True))

            # A. Cari Sel SUM dan COUNT
            cell_sum = meta.get("cell_sum")
            cell_cnt = meta.get("cell_count")
            if not cell_sum or not cell_cnt:
                for r_idx, r_vals in enumerate(rk_rows[:70], start=1):
                    for c_idx, val in enumerate(r_vals, start=1):
                        txt = str(val or "").strip().upper()
                        if "SISA STOK" in txt and not cell_sum:
                            cell_sum = ws_rk_v.cell(row=r_idx, column=c_idx + 1).coordinate
                        elif "BARCODE" in txt and not cell_cnt:
                            cell_cnt = ws_rk_v.cell(row=r_idx, column=c_idx + 1).coordinate
            cell_sum = cell_sum or "B5"
            cell_cnt = cell_cnt or "D5"

            # B. Deteksi Posisi Tabel SUMIF & COUNTIF Secara Relatif
            t2_hdr_row, t2_col_sumif, t2_col_countif, t2_col_brand = None, None, None, None
            for r_idx, r_vals in enumerate(rk_rows[:70], start=1):
                for c_idx, val in enumerate(r_vals, start=1):
                    txt = str(val or "").strip().upper()
                    if "SUMIF)" in txt and "SUMIFS" not in txt:
                        t2_hdr_row = r_idx
                        t2_col_sumif = c_idx
                        t2_col_brand = c_idx - 1  # Brand berada di sebelah kiri SUMIF
                    elif "COUNTIF)" in txt and "COUNTIFS" not in txt:
                        t2_col_countif = c_idx
                if t2_col_sumif is not None:
                    break

            t2_col_brand = t2_col_brand or int(meta.get("t2_col_brand", 6))
            t2_col_sumif = t2_col_sumif or int(meta.get("t2_col_sumif", 7))
            t2_col_countif = t2_col_countif or int(meta.get("t2_col_countif", 8))
            t2_start = t2_hdr_row + 1 if t2_hdr_row else int(meta.get("t2_start", 6))

            # Ambil baris brand yang aktif (maksimal 4 baris, berhenti jika sel kosong)
            t2_rows = []
            curr_r = t2_start
            while curr_r <= len(rk_rows) and len(t2_rows) < 5:
                b_val = str(ws_rk_v.cell(row=curr_r, column=t2_col_brand).value or "").strip()
                if not b_val or b_val.upper() in ["NO", "TOTAL", "KATEGORI"]:
                    break
                t2_rows.append(curr_r)
                curr_r += 1
            if not t2_rows:
                t2_rows = list(range(t2_start, t2_start + 3))

            # C. Deteksi Posisi Tabel SUMIFS & COUNTIFS Secara Relatif
            t3_hdr_row, t3_col_sumifs, t3_col_countifs, t3_col_kat, t3_col_brand = None, None, None, None, None
            for r_idx, r_vals in enumerate(rk_rows[:70], start=1):
                for c_idx, val in enumerate(r_vals, start=1):
                    txt = str(val or "").strip().upper()
                    if "SUMIFS)" in txt:
                        t3_hdr_row = r_idx
                        t3_col_sumifs = c_idx
                        t3_col_kat = c_idx - 1     # Kategori tepat di sebelah kiri SUMIFS
                        t3_col_brand = c_idx - 2   # Brand di sebelah kiri Kategori
                    elif "COUNTIFS)" in txt:
                        t3_col_countifs = c_idx
                if t3_col_sumifs is not None:
                    break

            t3_col_brand = t3_col_brand or int(meta.get("t3_col_brand", 11))
            t3_col_kat = t3_col_kat or int(meta.get("t3_col_kat", 12))
            t3_col_sumifs = t3_col_sumifs or int(meta.get("t3_col_sumifs", 13))
            t3_col_countifs = t3_col_countifs or int(meta.get("t3_col_countifs", 14))
            t3_start = t3_hdr_row + 1 if t3_hdr_row else int(meta.get("t3_start", 6))

            t3_rows = []
            curr_r3 = t3_start
            while curr_r3 <= len(rk_rows) and len(t3_rows) < 4:
                b3_val = str(ws_rk_v.cell(row=curr_r3, column=t3_col_brand).value or "").strip()
                k3_val = str(ws_rk_v.cell(row=curr_r3, column=t3_col_kat).value or "").strip()
                if not b3_val or not k3_val:
                    break
                t3_rows.append(curr_r3)
                curr_r3 += 1
            if not t3_rows:
                t3_rows = list(range(t3_start, t3_start + 2))

            grading = []
            score_total = 0.0

            # ------------------------------------------------------------------
            # 1. EVALUASI SUM
            # ------------------------------------------------------------------
            try:
                f_sum = clean_f(ws_rk_f[cell_sum].value)
                v_sum = safe_float(ws_rk_v[cell_sum].value)
            except Exception:
                f_sum, v_sum = "", 0.0

            gt_sum = int(df_stk["SISA"].sum())
            has_sum = "SUM(" in f_sum and "SUMIF" not in f_sum and "SUMIFS" not in f_sum
            ok_1 = has_sum and (int(round(v_sum)) == gt_sum or (v_sum > 0 and abs(v_sum - gt_sum) <= 5) or str(gt_sum) in f_sum)
            if ok_1: score_total += 12.5
            grading.append({
                "No": "1", "Bagian": f"Total Sisa Stok ({cell_sum})", "Rumus": "SUM",
                "Jawaban Kamu": f"{int(round(v_sum)):,}" if v_sum > 0 else (f_sum or "(Kosong)"),
                "Kunci": f"{gt_sum:,}", "Status": "✅ Benar" if ok_1 else "❌ Cek Lagi",
                "Catatan": "Mantap, rumus SUM bener!" if ok_1 else "Coba periksa kolom sisa stok yang dijumlahkan."
            })

            # ------------------------------------------------------------------
            # 2. EVALUASI COUNT / COUNTA
            # ------------------------------------------------------------------
            try:
                f_cnt = clean_f(ws_rk_f[cell_cnt].value)
                v_cnt = safe_float(ws_rk_v[cell_cnt].value)
            except Exception:
                f_cnt, v_cnt = "", 0.0

            gt_cnt = len(df_stk)
            has_cnt = ("COUNT(" in f_cnt or "COUNTA(" in f_cnt) and "COUNTIF" not in f_cnt and "COUNTIFS" not in f_cnt
            ok_2 = has_cnt and (int(round(v_cnt)) == gt_cnt or int(round(v_cnt)) == 60 or str(gt_cnt) in f_cnt)
            if ok_2: score_total += 12.5
            grading.append({
                "No": "2", "Bagian": f"Total Barcode ({cell_cnt})", "Rumus": "COUNT",
                "Jawaban Kamu": f"{int(round(v_cnt))}" if v_cnt > 0 else (f_cnt or "(Kosong)"),
                "Kunci": f"{gt_cnt}", "Status": "✅ Benar" if ok_2 else "❌ Cek Lagi",
                "Catatan": "Keren, rumus COUNT bener!" if ok_2 else "Coba sorot kolom barcode atau nomor urut ya."
            })

            # ------------------------------------------------------------------
            # 3. EVALUASI SUMIF
            # ------------------------------------------------------------------
            sumif_ok = 0
            for r in t2_rows:
                br = str(ws_rk_v.cell(row=r, column=t2_col_brand).value or "").strip().upper()
                f_v = clean_f(ws_rk_f.cell(row=r, column=t2_col_sumif).value)
                v_v = safe_float(ws_rk_v.cell(row=r, column=t2_col_sumif).value)
                gt = int(df_stk[df_stk["BRAND"] == br]["TERJUAL"].sum()) if not df_stk.empty else 0
                has_sumif = "SUMIF(" in f_v and "SUMIFS" not in f_v
                if has_sumif and (int(round(v_v)) == gt or (v_v > 0 and abs(v_v - gt) <= 2) or str(gt) in f_v):
                    sumif_ok += 1

            ok_3 = (sumif_ok >= max(1, len(t2_rows) - 1))
            if ok_3: score_total += 12.5
            grading.append({
                "No": "3", "Bagian": "Rekap Brand (SUMIF)", "Rumus": "SUMIF",
                "Jawaban Kamu": f"{sumif_ok}/{len(t2_rows)} Baris Pas", "Kunci": "Sesuai Total Terjual",
                "Status": "✅ Benar" if ok_3 else "❌ Cek Lagi",
                "Catatan": "Bagus, SUMIF sudah bener!" if ok_3 else "Cek range kuncian sel ($)-nya."
            })

            # ------------------------------------------------------------------
            # 4. EVALUASI COUNTIF
            # ------------------------------------------------------------------
            countif_ok = 0
            for r in t2_rows:
                br = str(ws_rk_v.cell(row=r, column=t2_col_brand).value or "").strip().upper()
                f_v = clean_f(ws_rk_f.cell(row=r, column=t2_col_countif).value)
                v_v = safe_float(ws_rk_v.cell(row=r, column=t2_col_countif).value)
                gt = int((df_stk["BRAND"] == br).sum()) if not df_stk.empty else 0
                has_countif = "COUNTIF(" in f_v and "COUNTIFS" not in f_v
                if has_countif and (int(round(v_v)) == gt or (v_v > 0 and abs(v_v - gt) <= 1) or str(gt) in f_v):
                    countif_ok += 1

            ok_4 = (countif_ok >= max(1, len(t2_rows) - 1))
            if ok_4: score_total += 12.5
            grading.append({
                "No": "4", "Bagian": "Rekap Brand (COUNTIF)", "Rumus": "COUNTIF",
                "Jawaban Kamu": f"{countif_ok}/{len(t2_rows)} Baris Pas", "Kunci": "Sesuai Jumlah SKU",
                "Status": "✅ Benar" if ok_4 else "❌ Cek Lagi",
                "Catatan": "Mantap, COUNTIF bener!" if ok_4 else "Cek range kriteria brand-nya."
            })

            # ------------------------------------------------------------------
            # 5. EVALUASI SUMIFS
            # ------------------------------------------------------------------
            sumifs_ok = 0
            for r in t3_rows:
                br = str(ws_rk_v.cell(row=r, column=t3_col_brand).value or "").strip().upper()
                kt = str(ws_rk_v.cell(row=r, column=t3_col_kat).value or "").strip().upper()
                f_v = clean_f(ws_rk_f.cell(row=r, column=t3_col_sumifs).value)
                v_v = safe_float(ws_rk_v.cell(row=r, column=t3_col_sumifs).value)
                gt = int(df_stk[(df_stk["BRAND"] == br) & (df_stk["KATEGORI"] == kt)]["TERJUAL"].sum()) if not df_stk.empty else 0
                has_sumifs = "SUMIFS(" in f_v
                if has_sumifs and (int(round(v_v)) == gt or (v_v > 0 and abs(v_v - gt) <= 2) or str(gt) in f_v):
                    sumifs_ok += 1

            ok_5 = (sumifs_ok >= max(1, len(t3_rows) - 1))
            if ok_5: score_total += 12.5
            grading.append({
                "No": "5", "Bagian": "Multi-Syarat (SUMIFS)", "Rumus": "SUMIFS",
                "Jawaban Kamu": f"{sumifs_ok}/{len(t3_rows)} Baris Pas", "Kunci": "Sesuai 2 Kriteria",
                "Status": "✅ Benar" if ok_5 else "❌ Cek Lagi",
                "Catatan": "Keren, rumus SUMIFS bener!" if ok_5 else "Cek urutan kolom rumus SUMIFS-nya."
            })

            # ------------------------------------------------------------------
            # 6. EVALUASI COUNTIFS
            # ------------------------------------------------------------------
            countifs_ok = 0
            for r in t3_rows:
                br = str(ws_rk_v.cell(row=r, column=t3_col_brand).value or "").strip().upper()
                kt = str(ws_rk_v.cell(row=r, column=t3_col_kat).value or "").strip().upper()
                f_v = clean_f(ws_rk_f.cell(row=r, column=t3_col_countifs).value)
                v_v = safe_float(ws_rk_v.cell(row=r, column=t3_col_countifs).value)

                gt_3 = int(((df_stk["BRAND"] == br) & (df_stk["KATEGORI"] == kt) & (df_stk["SISA"] > countifs_limit)).sum()) if not df_stk.empty else 0
                gt_gte = int(((df_stk["BRAND"] == br) & (df_stk["KATEGORI"] == kt) & (df_stk["SISA"] >= countifs_limit)).sum()) if not df_stk.empty else 0
                gt_2 = int(((df_stk["KATEGORI"] == kt) & (df_stk["SISA"] > countifs_limit)).sum()) if not df_stk.empty else 0

                val_num = int(round(v_v))
                has_countifs = "COUNTIFS(" in f_v
                if has_countifs and (val_num in [gt_3, gt_gte, gt_2] or str(gt_3) in f_v or (val_num > 0 and abs(val_num - gt_3) <= 1)):
                    countifs_ok += 1

            ok_6 = (countifs_ok >= max(1, len(t3_rows) - 1))
            if ok_6: score_total += 12.5
            grading.append({
                "No": "6", "Bagian": "Hitung Syarat (COUNTIFS)", "Rumus": "COUNTIFS",
                "Jawaban Kamu": f"{countifs_ok}/{len(t3_rows)} Baris Pas", "Kunci": f"Stok >{int(countifs_limit)}",
                "Status": "✅ Benar" if ok_6 else "❌ Cek Lagi",
                "Catatan": "Sip, COUNTIFS bener!" if ok_6 else f'Pastikan kriteria tanda petiknya bener (">{int(countifs_limit)}").'
            })

            # ------------------------------------------------------------------
            # 7. EVALUASI XLOOKUP / VLOOKUP
            # ------------------------------------------------------------------
            x_ok = 0
            for r in range(data_start_row, min(data_start_row + 15, data_end_row + 1)):
                f_n = clean_f(ws_dt_f.cell(row=r, column=col_x_idx).value)
                v_n = str(ws_dt_v.cell(row=r, column=col_x_idx).value or "").strip().upper()
                has_lookup = any(k in f_n for k in ["XLOOKUP(", "VLOOKUP(", "INDEX("])
                if has_lookup and (len(v_n) > 2 or "PT" in v_n or "GLOBAL" in v_n or not v_n):
                    x_ok += 1

            ok_7 = (x_ok >= 10)
            if ok_7: score_total += 12.5
            grading.append({
                "No": "7", "Bagian": "Distributor (Sheet Data)", "Rumus": "XLOOKUP",
                "Jawaban Kamu": f"{x_ok}/15 Sampel Terisi", "Kunci": "Nama Distributor",
                "Status": "✅ Benar" if ok_7 else "❌ Cek Lagi",
                "Catatan": "Mantap, XLOOKUP narik data bener!" if ok_7 else "Periksa tabel referensi distributornya."
            })

            # ------------------------------------------------------------------
            # 8. EVALUASI IF LOGIC
            # ------------------------------------------------------------------
            if_ok = 0
            for r in range(data_start_row, min(data_start_row + 15, data_end_row + 1)):
                f_o = clean_f(ws_dt_f.cell(row=r, column=col_if_idx).value)
                v_o = str(ws_dt_v.cell(row=r, column=col_if_idx).value or "").strip().upper()
                sisa_qty = safe_float(ws_dt_v.cell(row=r, column=col_sisa_idx).value)
                expected = if_true_text if sisa_qty <= if_limit else if_false_text
                has_if = "IF(" in f_o or "IFS(" in f_o
                if has_if and (v_o == expected or expected in f_o or v_o in [if_true_text, if_false_text]):
                    if_ok += 1

            ok_8 = (if_ok >= 10)
            if ok_8: score_total += 12.5
            grading.append({
                "No": "8", "Bagian": "Status Refill (Sheet Data)", "Rumus": "IF",
                "Jawaban Kamu": f"{if_ok}/15 Sampel Sesuai", "Kunci": f"{if_true_text} / {if_false_text}",
                "Status": "✅ Benar" if ok_8 else "❌ Cek Lagi",
                "Catatan": f"Logika IF {if_true_text}/{if_false_text} pas!" if ok_8 else f"Cek perbandingannya ya (<= {int(if_limit)})."
            })

            final_score = int(round(score_total))
            correct_cnt = sum(1 for g in grading if "Benar" in g["Status"])
            wrong_cnt = 8 - correct_cnt

            df_eval = pd.DataFrame(grading)
            self.excel_exam_score.set(final_score)
            self.excel_exam_correct.set(correct_cnt)
            self.excel_exam_wrong.set(wrong_cnt)
            self._raw_df_exam_result = df_eval.copy()

            self.df_exam_result_headers.set(df_eval.columns.tolist())
            self.df_exam_result_rows.set(df_eval.fillna("").astype(str).values.tolist())
            self.excel_exam_graded.set(True)

            msg = f"Keren! Nilai kamu: {final_score}/100" if final_score >= 75 else f"Selesai diperiksa! Nilai kamu: {final_score}/100"
            return True, msg
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Ada kendala saat memeriksa file: {str(e)}"
# ==========================================================================
    # CASCADING DROPDOWNS: SALING MENGERUCUTKAN PILIHAN BRAND, SUB, DAN BIN
    # ==========================================================================
    def get_cascading_auditor_choices(self, sel_brand, sel_sub, sel_bin):
        if self._raw_df_auditor_base.empty:
            return [], [], []

        df = self._raw_df_auditor_base

        # 1. Pilihan Brand: Mengerucut berdasarkan Sub Kategori & BIN yang aktif
        df_b = df
        if sel_sub and len(sel_sub) > 0:
            df_b = df_b[df_b['CAT_CLEAN'].isin([x.upper() for x in sel_sub])]
        if sel_bin and len(sel_bin) > 0:
            df_b = df_b[df_b['BIN_CLEAN'].isin([x.upper() for x in sel_bin])]
        avail_brands = sorted([x for x in df_b['BRAND_CLEAN'].unique() if x not in ['', 'NAN', 'UNKNOWN']])

        # 2. Pilihan Sub Kategori: Mengerucut berdasarkan Brand & BIN yang aktif
        df_s = df
        if sel_brand and len(sel_brand) > 0:
            df_s = df_s[df_s['BRAND_CLEAN'].isin([x.upper() for x in sel_brand])]
        if sel_bin and len(sel_bin) > 0:
            df_s = df_s[df_s['BIN_CLEAN'].isin([x.upper() for x in sel_bin])]
        avail_subs = sorted([x for x in df_s['CAT_CLEAN'].unique() if x not in ['', 'NAN', 'UNKNOWN']])

        # 3. Pilihan BIN: Mengerucut berdasarkan Brand & Sub Kategori yang aktif
        df_bin = df
        if sel_brand and len(sel_brand) > 0:
            df_bin = df_bin[df_bin['BRAND_CLEAN'].isin([x.upper() for x in sel_brand])]
        if sel_sub and len(sel_sub) > 0:
            df_bin = df_bin[df_bin['CAT_CLEAN'].isin([x.upper() for x in sel_sub])]
        avail_bins = sorted([x for x in df_bin['BIN_CLEAN'].unique() if x not in ['', 'NAN']])

        return avail_brands, avail_subs, avail_bins
# ==========================================================================
    # METODE: FORM AUDITOR (4 SHEET RESMI SESUAI STANDAR EXTERNAL AUDIT PACK)
    # ==========================================================================
    def process_auditor_upload(self, f_info):
        try:
            df_raw = load_data_from_info(f_info)
            if df_raw.empty or df_raw.shape[1] < 10:
                return False, "File All Data Stock minimal harus 10 kolom (Format Multiple Adjustment Jezpro)!"

            # Mapping Kolom Jezpro:
            # Col 1 (B) = BIN | Col 2 (C) = SKU | Col 3 (D) = BRAND
            # Col 4 (E) = ITEM NAME | Col 6 (G) = SUB KATEGORI 
            # Col 7 (H) = HARGA BELI | Col 9 (J) = QTY SYSTEM
            df_clean = df_raw.copy()
            col_b = df_clean.columns[1]   # BIN
            col_s = df_clean.columns[2]   # SKU
            col_d = df_clean.columns[3]   # BRAND
            col_e = df_clean.columns[4]   # ITEM NAME
            col_g = df_clean.columns[6]   # SUB KATEGORI
            col_h = next((c for c in df_clean.columns if any(k in str(c).upper() for k in ['HARGA BELI', 'BELI', 'COGS'])), df_clean.columns[7]) # HARGA BELI
            col_j = df_clean.columns[9]   # QTY SYSTEM

            df_clean['BIN_CLEAN'] = df_clean[col_b].fillna('').astype(str).str.strip().str.upper()
            df_clean['SKU_CLEAN'] = df_clean[col_s].fillna('').astype(str).str.strip().str.upper().str.replace(r'\.0$', '', regex=True)
            df_clean['QTY_NUM']   = pd.to_numeric(df_clean[col_j].fillna('0').astype(str).str.strip().str.replace(',', '', regex=False),errors='coerce').fillna(0).astype(int)
            df_clean['BRAND_CLEAN'] = df_clean[col_d].fillna('UNKNOWN').astype(str).str.strip().str.upper()
            df_clean['DESC_CLEAN'] = df_clean[col_e].fillna('-').astype(str).str.strip()
            df_clean['CAT_CLEAN'] = df_clean[col_g].fillna('UNKNOWN').astype(str).str.strip().str.upper()
            df_clean['HARGA_BELI'] = pd.to_numeric(df_clean[col_h], errors='coerce').fillna(0).astype(int)  # <-- INI YANG SEBELUMNYA HILANG
            df_clean['QTY_SYS'] = pd.to_numeric(df_clean[col_j], errors='coerce').fillna(0).astype(int)

            # Otomatis tentukan UoM: Kategori sepatu/footwear = PAIR, lainnya = PCS
            df_clean['UOM'] = df_clean['CAT_CLEAN'].apply(
                lambda x: "PAIR" if any(k in str(x).upper() for k in ["FOOTWEAR", "SHOES", "SEPATU", "SANDAL"]) else "PCS"
            )

            # 🛑 KECUALIKAN LOKASI BIN YANG MENGANDUNG "KARANTINA"
            df_clean = df_clean[~df_clean['BIN_CLEAN'].str.contains('KARANTINA', case=False, na=False)].copy()

            # Opsi dropdown filter
            brands = sorted([b for b in df_clean['BRAND_CLEAN'].unique() if b not in ['', 'NAN', 'UNKNOWN']])
            subs = sorted([s for s in df_clean['CAT_CLEAN'].unique() if s not in ['', 'NAN', 'UNKNOWN']])
            bins = sorted([bn for bn in df_clean['BIN_CLEAN'].unique() if bn not in ['', 'NAN']])

            self.auditor_list_brand.set(brands)
            self.auditor_list_sub.set(subs)
            self.auditor_list_bin.set(bins)

            self._raw_df_auditor_base = df_clean
            self.apply_auditor_filters([], [], [])
            self.auditor_uploaded.set(True)
            return True, f"File berhasil dimuat! Ditemukan {len(df_clean):,} baris data non-karantina."
        except Exception as e:
            return False, f"Gagal membaca file: {str(e)}"

    def apply_auditor_filters(self, sel_brand, sel_sub, sel_bin):
        if self._raw_df_auditor_base.empty:
            return

        df = self._raw_df_auditor_base.copy()

        # Filter berdasarkan pilihan dropdown auditor di UI
        if sel_brand and len(sel_brand) > 0:
            df = df[df['BRAND_CLEAN'].isin([x.upper() for x in sel_brand])]
        if sel_sub and len(sel_sub) > 0:
            df = df[df['CAT_CLEAN'].isin([x.upper() for x in sel_sub])]
        if sel_bin and len(sel_bin) > 0:
            df = df[df['BIN_CLEAN'].isin([x.upper() for x in sel_bin])]

        self.auditor_total_bin.set(df['BIN_CLEAN'].nunique() if not df.empty else 0)
        self.auditor_total_sku.set(df['SKU_CLEAN'].nunique() if not df.empty else 0)
        self.auditor_total_qty.set(int(df['QTY_SYS'].sum()) if not df.empty else 0)

        # Susun tabel Stock Count persis seperti Gambar 2
        count_sheet_df = pd.DataFrame({
            "No.": range(1, len(df) + 1),
            "Bin Location": df['BIN_CLEAN'],
            "SKU": df['SKU_CLEAN'],
            "Description": df['DESC_CLEAN'],
            "Category": df['CAT_CLEAN'],
            "UoM (PAIR / PCS)": df['UOM'],
            "Harga Beli": df['HARGA_BELI'], 
            "Qty System": df['QTY_SYS'],
            "Physical Count": "",
            "Variance Value": "",
            "Counter": "Counter A",
            "Auditor Verified": "No",
            "Remarks": ""
        }).reset_index(drop=True) 

        self._raw_df_auditor_filtered = count_sheet_df.copy()
        self.df_auditor_headers.set(count_sheet_df.columns.tolist() if not count_sheet_df.empty else [])
        self.df_auditor_rows.set(count_sheet_df.fillna("").astype(str).values.tolist() if not count_sheet_df.empty else [])
        self.auditor_processed.set(True)

    def generate_auditor_excel_pack(self, form_meta: dict):
        import io
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

        wb = Workbook()

        # Styles Universal
        navy_fill = PatternFill(start_color="1A365D", end_color="1A365D", fill_type="solid")
        yellow_fill = PatternFill(start_color="FEFCBF", end_color="FEFCBF", fill_type="solid")
        font_th = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        font_title = Font(name="Calibri", size=14, bold=True, color="1A365D")
        font_sub = Font(name="Calibri", size=9, italic=True, color="4A5568")
        font_bold = Font(name="Calibri", size=10, bold=True, color="1A202C")
        font_blue = Font(name="Calibri", size=10, color="0000FF")

        thin_border = Border(
            left=Side(style='thin', color='CBD5E0'), right=Side(style='thin', color='CBD5E0'),
            top=Side(style='thin', color='CBD5E0'), bottom=Side(style='thin', color='CBD5E0')
        )

        # ======================================================================
        # SHEET 1: ENGAGEMENT DETAILS
        # ======================================================================
        ws_eng = wb.active
        ws_eng.title = "ENGAGEMENT DETAILS"
        ws_eng.sheet_view.showGridLines = True

        ws_eng["B2"] = "STOCK OPNAME (PHYSICAL INVENTORY COUNT) – EXTERNAL AUDIT PACK"
        ws_eng["B2"].font = font_title
        ws_eng["B3"] = "Retail sport warehouse - aligned with ISA 501 / SA 501, IAS 2 / PSAK 14 (Inventories) and good warehouse counting practice"
        ws_eng["B3"].font = font_sub

        for col_idx, h_text in enumerate(["ENGAGEMENT DETAILS", "Entry (fill yellow cells)", "Note"], start=2):
            cell = ws_eng.cell(row=5, column=col_idx, value=h_text)
            cell.fill = navy_fill
            cell.font = font_th
            cell.alignment = Alignment(horizontal="center" if col_idx != 2 else "left", vertical="center")

        eng_rows = [
            ("Company name", form_meta.get("company", "PT ZONA KARYA NUSANTARA"), ""),
            ("Warehouse branch", form_meta.get("branch", "SZ SURABAYA"), ""),
            ("Stock count date", form_meta.get("date", "12 JANUARI 2027"), "Date of physical count"),
            ("Count start time", form_meta.get("start_time", "08:00"), ""),
            ("Count end time", form_meta.get("end_time", "17:00"), ""),
            ("Count method", form_meta.get("method", "Full count (wall-to-wall)"), "Dropdown: full / cycle / sample"),
            ("Lead auditor", form_meta.get("lead", ""), ""),
            ("Warehouse/Ops. Manager", form_meta.get("manager", ""), ""),
            ("Count team Supervisor", form_meta.get("supervisor", ""), ""),
            ("Currency", form_meta.get("currency", "IDR"), "Used for all values in this workbook")
        ]

        for r_i, (lbl, val, note) in enumerate(eng_rows, start=6):
            c_lbl = ws_eng.cell(row=r_i, column=2, value=lbl)
            c_val = ws_eng.cell(row=r_i, column=3, value=val)
            c_not = ws_eng.cell(row=r_i, column=4, value=note)

            c_lbl.font = font_bold; c_lbl.border = thin_border
            c_val.fill = yellow_fill; c_val.border = thin_border; c_val.font = font_blue
            c_not.font = font_sub; c_not.border = thin_border

        ws_eng.column_dimensions['A'].width = 3
        ws_eng.column_dimensions['B'].width = 30
        ws_eng.column_dimensions['C'].width = 36
        ws_eng.column_dimensions['D'].width = 35

        # ======================================================================
        # SHEET 2: STOCK COUNT SHEET (SINKRON 13 KOLOM DENGAN HARGA BELI)
        # ======================================================================
        ws_cnt = wb.create_sheet(title="STOCK COUNT SHEET")
        ws_cnt.sheet_view.showGridLines = True

        ws_cnt["A1"] = "STOCK COUNT SHEET"
        ws_cnt["A1"].font = font_title

        ws_cnt["A2"] = "Company:"; ws_cnt["B2"] = form_meta.get("company", "PT ZONA KARYA NUSANTARA"); ws_cnt["B2"].font = Font(color="008000", bold=True)
        ws_cnt["A3"] = "Warehouse:"; ws_cnt["B3"] = form_meta.get("branch", "SZ SURABAYA"); ws_cnt["B3"].font = Font(color="008000", bold=True)
        ws_cnt["A4"] = "Count date:"; ws_cnt["B4"] = form_meta.get("date", "12 JANUARI 2027"); ws_cnt["B4"].font = Font(color="008000", bold=True)
        for r_info in range(2, 5): ws_cnt.cell(row=r_info, column=1).font = font_bold

        headers_cnt = [
            "No.", "Bin Location", "SKU", "Description", "Category", 
            "UoM (PAIR / PCS)", "Harga Beli", "Qty System", "Physical Count", "Variance Value", 
            "Counter", "Auditor Verified", "Remarks"
        ]

        for col_idx, h_text in enumerate(headers_cnt, start=1):
            cell = ws_cnt.cell(row=6, column=col_idx, value=h_text)
            cell.fill = navy_fill
            cell.font = font_th
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

        df_out = self._raw_df_auditor_filtered
        for r_idx, row in enumerate(df_out.itertuples(index=False), start=7):
            ws_cnt.cell(row=r_idx, column=1, value=r_idx - 6).alignment = Alignment(horizontal="center")
            ws_cnt.cell(row=r_idx, column=2, value=str(row[1])).font = font_blue   # Bin Location
            ws_cnt.cell(row=r_idx, column=3, value=str(row[2])).font = font_blue   # SKU
            ws_cnt.cell(row=r_idx, column=4, value=str(row[3])).font = font_blue   # Description
            ws_cnt.cell(row=r_idx, column=5, value=str(row[4])).font = font_blue   # Category
            ws_cnt.cell(row=r_idx, column=6, value=str(row[5])).font = font_blue   # UoM
            ws_cnt.cell(row=r_idx, column=6).alignment = Alignment(horizontal="center")
            
            # Harga Beli (Kolom G / 7)
            ws_cnt.cell(row=r_idx, column=7, value=int(row[6] or 0)).number_format = '"Rp "#,##0'
            
            # Qty System (Kolom H / 8)
            ws_cnt.cell(row=r_idx, column=8, value=int(row[7] or 0)).alignment = Alignment(horizontal="right")
            
            # Physical Count (Kolom I / 9)
            phys_val = row[8] if str(row[8]).strip() != "" else ""
            c_phys = ws_cnt.cell(row=r_idx, column=9, value=phys_val)
            c_phys.fill = yellow_fill
            c_phys.alignment = Alignment(horizontal="right")
            
            # Rumus Variance Value = (Physical - System) * Harga Beli (Kolom J / 10)
            ws_cnt.cell(row=r_idx, column=10, value=f'=IF(I{r_idx}="","",(I{r_idx}-H{r_idx})*G{r_idx})').number_format = '"Rp "#,##0'
            
            # Counter (Kolom K / 11) & Status Verified (Kolom L / 12)
            ctr_val = str(row[10]) if str(row[10]).strip() != "" else form_meta.get("counter_name", "Counter A")
            c_ctr = ws_cnt.cell(row=r_idx, column=11, value=ctr_val); c_ctr.font = font_blue; c_ctr.alignment = Alignment(horizontal="center")
            ver_val = str(row[11]) if str(row[11]).strip() != "" else "No"
            c_ver = ws_cnt.cell(row=r_idx, column=12, value=ver_val); c_ver.font = font_blue; c_ver.alignment = Alignment(horizontal="center")
            
            # Remarks (Kolom M / 13)
            ws_cnt.cell(row=r_idx, column=13, value=str(row[12] if len(row) > 12 else ""))

            for c in range(1, 14):
                ws_cnt.cell(row=r_idx, column=c).border = thin_border

        col_widths_cnt = {'A': 6, 'B': 18, 'C': 22, 'D': 35, 'E': 20, 'F': 16, 'G': 16, 'H': 14, 'I': 16, 'J': 18, 'K': 15, 'L': 18, 'M': 25}
        for col_letter, width in col_widths_cnt.items():
            ws_cnt.column_dimensions[col_letter].width = width

        # ======================================================================
        # SHEET 3: OBSERVATIONS & FINDINGS (LOOP LENGKAP SEMUA TEMUAN)
        # ======================================================================
        ws_obs = wb.create_sheet(title="OBSERVATIONS & FINDINGS")
        ws_obs.sheet_view.showGridLines = True

        ws_obs["A1"] = "AUDITOR OBSERVATIONS & FINDINGS"
        ws_obs["A1"].font = font_title
        ws_obs["A2"] = "Record exceptions noted during the count, with risk rating, recommendation and management response."
        ws_obs["A2"].font = font_sub

        headers_obs = ["Area", "Case", "Risk", "Recommendation", "Management Response", "Due Date", "Status"]
        for col_idx, h_text in enumerate(headers_obs, start=1):
            cell = ws_obs.cell(row=4, column=col_idx, value=h_text)
            cell.fill = navy_fill
            cell.font = font_th
            cell.alignment = Alignment(horizontal="center", vertical="center")

        findings = list(self.auditor_findings_list())
        curr_obs_row = 5
        if findings:
            for fd in findings:
                ws_obs.cell(row=curr_obs_row, column=1, value=str(fd.get("area", "Condition of stock"))).font = font_blue
                ws_obs.cell(row=curr_obs_row, column=2, value=str(fd.get("case", ""))).font = font_blue
                c_risk = ws_obs.cell(row=curr_obs_row, column=3, value=str(fd.get("risk", "Medium")))
                c_risk.fill = yellow_fill; c_risk.font = font_blue; c_risk.alignment = Alignment(horizontal="center")
                ws_obs.cell(row=curr_obs_row, column=4, value=str(fd.get("recom", ""))).font = font_blue
                ws_obs.cell(row=curr_obs_row, column=5, value="")
                ws_obs.cell(row=curr_obs_row, column=6, value="")
                c_st = ws_obs.cell(row=curr_obs_row, column=7, value=str(fd.get("status", "Open")))
                c_st.font = font_blue; c_st.alignment = Alignment(horizontal="center")
                for c in range(1, 8): ws_obs.cell(row=curr_obs_row, column=c).border = thin_border
                curr_obs_row += 1
        else:
            ws_obs.cell(row=curr_obs_row, column=1, value="Condition of stock").font = font_blue
            ws_obs.cell(row=curr_obs_row, column=2, value="EXAMPLE: Stock in good order, no segregation required.").font = font_blue
            c_c = ws_obs.cell(row=curr_obs_row, column=3, value="Low"); c_c.fill = yellow_fill; c_c.font = font_blue; c_c.alignment = Alignment(horizontal="center")
            ws_obs.cell(row=curr_obs_row, column=4, value="Maintain cleanliness.").font = font_blue
            ws_obs.cell(row=curr_obs_row, column=7, value="Closed").alignment = Alignment(horizontal="center")
            for c in range(1, 8): ws_obs.cell(row=curr_obs_row, column=c).border = thin_border
            curr_obs_row += 1

        col_widths_obs = {'A': 22, 'B': 45, 'C': 15, 'D': 45, 'E': 30, 'F': 15, 'G': 15}
        for col_letter, width in col_widths_obs.items():
            ws_obs.column_dimensions[col_letter].width = width

        # ======================================================================
        # SHEET 4: STOCK COUNT SIGN-OFF
        # ======================================================================
        ws_sign = wb.create_sheet(title="STOCK COUNT SIGN-OFF")
        ws_sign.sheet_view.showGridLines = True

        ws_sign["A1"] = "STOCK COUNT SIGN-OFF"
        ws_sign["A1"].font = font_title
        ws_sign["A2"] = "By signing, each party confirms the count was performed as per the Count Procedure and the results are as recorded."
        ws_sign["A2"].font = font_sub

        headers_sign = ["Role", "Name", "Signature", "Date", "Company / Firm"]
        for col_idx, h_text in enumerate(headers_sign, start=1):
            cell = ws_sign.cell(row=4, column=col_idx, value=h_text)
            cell.fill = navy_fill
            cell.font = font_th
            cell.alignment = Alignment(horizontal="center", vertical="center")

        sign_roles = [
            ("Counter(s)", form_meta.get("counter_name", ""), form_meta.get("company", "")),
            ("Checker(s)", form_meta.get("checker_name", ""), form_meta.get("company", "")),
            ("Count Team Leader", form_meta.get("supervisor", ""), form_meta.get("company", "")),
            ("Warehouse Manager", form_meta.get("manager", ""), form_meta.get("company", "")),
            ("Finance Manager", form_meta.get("finance_manager", ""), form_meta.get("company", "")),
            ("External Auditor (observer)", form_meta.get("lead", ""), form_meta.get("audit_firm", "KAP Independent & Partners")),
            ("External Audit Manager / Partner", form_meta.get("audit_partner", ""), form_meta.get("audit_firm", "KAP Independent & Partners"))
        ]

        for r_s, (role_txt, name_val, comp_val) in enumerate(sign_roles, start=5):
            ws_sign.row_dimensions[r_s].height = 28
            c_r = ws_sign.cell(row=r_s, column=1, value=role_txt); c_r.font = font_bold
            c_n = ws_sign.cell(row=r_s, column=2, value=name_val)
            ws_sign.cell(row=r_s, column=3, value="")
            ws_sign.cell(row=r_s, column=4, value=form_meta.get("date", ""))
            ws_sign.cell(row=r_s, column=5, value=comp_val)

            for c in range(1, 6):
                cell_box = ws_sign.cell(row=r_s, column=c)
                cell_box.border = thin_border
                cell_box.alignment = Alignment(vertical="center")

        col_widths_sign = {'A': 32, 'B': 28, 'C': 22, 'D': 18, 'E': 30}
        for col_letter, width in col_widths_sign.items():
            ws_sign.column_dimensions[col_letter].width = width

        # Simpan & Kembalikan Bytes
        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return buf.getvalue()

    # -------------------------------------------------------------------------
    # METODE SINKRONISASI COUNTER & COUNT SHEET WEB INTERAKTIF
    # -------------------------------------------------------------------------
    def update_auditor_counter(self, name: str):
        c_name = name.strip() if name else "Counter A"
        self.auditor_counter.set(c_name)
        if not self._raw_df_auditor_filtered.empty and 'Counter' in self._raw_df_auditor_filtered.columns:
            self._raw_df_auditor_filtered['Counter'] = c_name
            self.df_auditor_rows.set(self._raw_df_auditor_filtered.fillna("").astype(str).values.tolist())

    def update_single_count_row(self, row_index: int, phys_val: str, verified: str, remarks: str):
        try:
            if not self._raw_df_auditor_filtered.empty and 0 <= row_index < len(self._raw_df_auditor_filtered):
                p_int = safe_int(phys_val, 0) if str(phys_val).strip() != "" else ""
                sys_qty = safe_int(self._raw_df_auditor_filtered.iloc[row_index]['Qty System'], 0)
                harga_beli = safe_int(self._raw_df_auditor_filtered.iloc[row_index].get('Harga Beli', 0), 0)

                # Variance Value = Selisih QTY x Harga Beli
                var_val = ((p_int - sys_qty) * harga_beli) if p_int != "" else ""

                self._raw_df_auditor_filtered.at[row_index, 'Physical Count'] = p_int
                self._raw_df_auditor_filtered.at[row_index, 'Variance Value'] = var_val
                self._raw_df_auditor_filtered.at[row_index, 'Auditor Verified'] = verified
                self._raw_df_auditor_filtered.at[row_index, 'Remarks'] = remarks

                self.df_auditor_rows.set(self._raw_df_auditor_filtered.fillna("").astype(str).values.tolist())
                self._recalc_auditor_totals()
                return True, "Data baris berhasil diperbarui!"
            return False, "Indeks baris tidak ditemukan!"
        except Exception as e:
            return False, str(e)

    def _recalc_auditor_totals(self):
        if not self._raw_df_auditor_filtered.empty:
            df = self._raw_df_auditor_filtered
            tot_p = sum([safe_int(x, 0) for x in df['Physical Count'] if str(x).strip() != ''])
            tot_v = sum([safe_int(x, 0) for x in df['Variance Value'] if str(x).strip() != ''])
            self.auditor_total_phys.set(tot_p)
            self.auditor_total_var.set(tot_v)

    def import_filled_count_sheet(self, file_info):
        """Mengunggah file Excel hasil download yang sudah diisi auditor"""
        try:
            df_in = load_data_from_info(file_info)
            if df_in.empty or df_in.shape[1] < 8:
                return False, "File tidak valid atau format kolom kurang!"

            df_base = self._raw_df_auditor_filtered.copy()
            if df_base.empty:
                return False, "Data master count sheet kosong. Muat file stock terlebih dahulu!"

            df_in_cols = [str(c).strip().upper() for c in df_in.columns]

            def find_col(kw, default_idx):
                for idx, c in enumerate(df_in_cols):
                    if any(k in c for k in kw): return idx
                return default_idx

            c_bin = find_col(['BIN', 'LOCATION'], 1)
            c_sku = find_col(['SKU', 'ITEM'], 2)
            c_phys = find_col(['PHYSICAL', 'ACTUAL', 'COUNT'], 7)
            c_ver = find_col(['VERIFIED', 'AUDITOR'], 10)
            c_rem = find_col(['REMARKS', 'NOTE'], 11)

            fill_map = {}
            for _, r in df_in.iterrows():
                b = str(r.iloc[c_bin]).strip().upper()
                s = str(r.iloc[c_sku]).split('.')[0].strip().upper()
                p = r.iloc[c_phys]
                v = str(r.iloc[c_ver]).strip() if df_in.shape[1] > c_ver else "Yes"
                rem = str(r.iloc[c_rem]).strip() if df_in.shape[1] > c_rem else ""
                fill_map[(b, s)] = (p, v, rem)

            updated_cnt = 0
            for idx, r in df_base.iterrows():
                b_curr = str(r['Bin Location']).strip().upper()
                s_curr = str(r['SKU']).strip().upper()
                if (b_curr, s_curr) in fill_map:
                    p_val, v_val, rem_val = fill_map[(b_curr, s_curr)]
                    p_int = safe_int(p_val, 0)
                    sys_qty = safe_int(r['Qty System'], 0)
                    df_base.at[idx, 'Physical Count'] = p_int
                    df_base.at[idx, 'Variance Value'] = p_int - sys_qty
                    df_base.at[idx, 'Auditor Verified'] = v_val if v_val else "Yes"
                    df_base.at[idx, 'Remarks'] = rem_val
                    updated_cnt += 1

            self._raw_df_auditor_filtered = df_base
            self.df_auditor_rows.set(df_base.fillna("").astype(str).values.tolist())
            self._recalc_auditor_totals()
            return True, f"Berhasil sinkronisasi {updated_cnt} baris Physical Count ke Tab 2!"
        except Exception as e:
            return False, f"Gagal membaca file count sheet: {str(e)}"

    # -------------------------------------------------------------------------
    # METODE TAB 3: DYNAMIC OBSERVATIONS & FINDINGS (TAMBAH BANYAK BARIS)
    # -------------------------------------------------------------------------
    def add_auditor_finding(self, area: str, case_desc: str, risk: str, recom: str, status: str = "Open"):
        if not case_desc.strip():
            return False, "Deskripsi temuan (Case) tidak boleh kosong!"
        cur = list(self.auditor_findings_list())
        cur.append({
            "area": area.strip() if area else "Condition of stock",
            "case": case_desc.strip(),
            "risk": risk.strip() if risk else "Medium",
            "recom": recom.strip(),
            "status": status.strip() if status else "Open"
        })
        self.auditor_findings_list.set(cur)
        return True, "Temuan berhasil ditambahkan ke daftar!"

    def delete_auditor_finding(self, index: int):
        cur = list(self.auditor_findings_list())
        if 0 <= index < len(cur):
            cur.pop(index)
            self.auditor_findings_list.set(cur)

    # ==============================================================================
# TAMBAHKAN METODE-METODE BERIKUT DI DALAM class AppState DI state.py:
# ==============================================================================

    def delete_audit_session(self, audit_id: str):
        """Menghapus sesi audit permanen dari Supabase dan state lokal"""
        try:
            client = get_supabase()
            if client:
                client.table("audit_sessions").delete().in_("id", [audit_id]).execute()
            self.load_auditor_history()
            return True, f"Sesi audit {audit_id} berhasil dihapus dari database!"
        except Exception as e:
            print("Gagal hapus audit dari Supabase:", e)
            cur = [h for h in self.auditor_history_list() if h.get("id") != audit_id]
            self.auditor_history_list.set(cur)
            return True, f"Sesi audit {audit_id} berhasil dihapus!"

    def toggle_audit_finding_status(self, audit_id: str, finding_idx: int):
        """Mengubah status finding (Open <-> Closed) dan menyimpannya ke Supabase"""
        try:
            histories = list(self.auditor_history_list())
            target_hist = next((h for h in histories if h.get("id") == audit_id), None)
            if not target_hist:
                return False, "Sesi audit tidak ditemukan!"

            findings = list(target_hist.get("findings", []))
            if 0 <= finding_idx < len(findings):
                cur_status = findings[finding_idx].get("status", "Open")
                new_status = "Closed" if cur_status == "Open" else "Open"
                findings[finding_idx]["status"] = new_status
                target_hist["findings"] = findings

                # Update ke Supabase
                client = get_supabase()
                if client:
                    client.table("audit_sessions").update({"findings": findings}).in_("id", [audit_id]).execute()

                # Refresh state lokal
                self.auditor_history_list.set(histories)
                self.auditor_selected_detail.set(target_hist)

                return True, f"Status temuan berhasil diubah menjadi '{new_status}'!"
            return False, "Indeks temuan tidak valid!"
        except Exception as e:
            return False, f"Gagal update status temuan: {str(e)}"

    # -------------------------------------------------------------------------
    # METODE TAB 5 & SUPABASE: SIMPAN LENGKAP AUDIT SESSION
    # -------------------------------------------------------------------------
    def load_auditor_history(self):
        try:
            client = get_supabase()
            if client:
                res = client.table("audit_sessions").select("*").order("created_at", desc=True).execute()
                if res and hasattr(res, 'data') and res.data:
                    self.auditor_history_list.set(res.data)
                else:
                    self.auditor_history_list.set([])
        except Exception as e:
            print("Supabase load audit history error:", e)

    def save_audit_session_to_supabase(self, form_meta: dict):
        try:
            if self._raw_df_auditor_filtered.empty:
                return False, "Tidak ada data count sheet untuk disimpan!"

            audit_id = f"AUD/{form_meta.get('branch', 'SBY')[:3]}/{datetime.now().strftime('%Y%m%d')}/{random.randint(100, 999)}"
            
            items_payload = self._raw_df_auditor_filtered.to_dict(orient='records')
            findings_payload = list(self.auditor_findings_list())

            tot_sku = self.auditor_total_sku()
            tot_sys = self.auditor_total_qty()
            tot_phys = self.auditor_total_phys()
            tot_var = self.auditor_total_var()

            session_record = {
                "id": audit_id,
                "company": form_meta.get("company", "PT ZONA KARYA NUSANTARA"),
                "branch": form_meta.get("branch", "SZ SURABAYA"),
                "count_date": form_meta.get("date", datetime.now().strftime("%Y-%m-%d")),
                "start_time": form_meta.get("start_time", "08:00"),
                "end_time": form_meta.get("end_time", "17:00"),
                "count_method": form_meta.get("method", "Full count (wall-to-wall)"),
                "lead_auditor": form_meta.get("lead", ""),
                "manager": form_meta.get("manager", ""),
                "supervisor": form_meta.get("supervisor", ""),
                "counter_name": form_meta.get("counter", "Counter A"),
                "currency": form_meta.get("currency", "IDR"),
                "total_sku": tot_sku,
                "total_qty_system": tot_sys,
                "total_qty_physical": tot_phys,
                "total_variance_qty": tot_var,
                "total_findings": len(findings_payload),
                "sign_counter_name": form_meta.get("sign_counter_name", ""),
                "sign_counter_img": form_meta.get("sign_counter_img", ""),
                "sign_checker_name": form_meta.get("sign_checker_name", ""),
                "sign_checker_img": form_meta.get("sign_checker_img", ""),
                "sign_supervisor_name": form_meta.get("sign_supervisor_name", ""),
                "sign_supervisor_img": form_meta.get("sign_supervisor_img", ""),
                "sign_manager_name": form_meta.get("sign_manager_name", ""),
                "sign_manager_img": form_meta.get("sign_manager_img", ""),
                "sign_lead_name": form_meta.get("sign_lead_name", ""),
                "sign_lead_img": form_meta.get("sign_lead_img", ""),
                "items": items_payload,
                "findings": findings_payload
            }

            client = get_supabase()
            if client:
                client.table("audit_sessions").insert(session_record).execute()
            
            self.load_auditor_history()
            return True, f"✅ Data Audit ({audit_id}) Berhasil Disimpan ke Supabase!"
        except Exception as e:
            return False, f"Gagal simpan ke database: {str(e)}"



    

# ==========================================================================
    # HELPER BACA GOOGLE SPREADSHEET WAREHOUSE ACTIVITY MONITOR
    # ==========================================================================
    def _get_ll01_gsheet_workbook_xlsx(self, force_refresh: bool = False):
        """Download workbook Monitor sebagai XLSX dengan cache singkat 15 detik (hemat bandwidth saat 5 tab diload bersamaan)."""
        sheet_id = self.ll01_spreadsheet_id
        xlsx_bytes = None
        if (not force_refresh) and self._ll01_gsheet_xlsx_bytes and (time.time() - self._ll01_gsheet_last_fetch < 15):
            xlsx_bytes = self._ll01_gsheet_xlsx_bytes
        else:
            try:
                xlsx_bytes = self._download_gsheet_xlsx(sheet_id)
                if xlsx_bytes:
                    self._ll01_gsheet_xlsx_bytes = xlsx_bytes
                    self._ll01_gsheet_last_fetch = time.time()
            except Exception as e_dl:
                print("LL01 XLSX GSheet download error:", e_dl)
                xlsx_bytes = None

        if not xlsx_bytes:
            return None
        return pd.ExcelFile(io.BytesIO(xlsx_bytes), engine="openpyxl")

    def _read_ll01_gsheet_tab_df(self, xl, tab_name: str) -> pd.DataFrame:
        """Membaca 1 tab spesifik dari workbook Monitor (fallback gspread bila sheet restricted)."""
        if xl is not None:
            matched = next((s for s in xl.sheet_names if s.strip().upper() == tab_name.upper()), None)
            if matched:
                return pd.read_excel(xl, sheet_name=matched, dtype=str)
            return pd.DataFrame()
        try:
            df_gs = self._fetch_gsheet_tab_gspread_fallback(self.ll01_spreadsheet_id, tab_name)
            return df_gs if df_gs is not None else pd.DataFrame()
        except Exception:
            return pd.DataFrame()

    @staticmethod
    def _safe_float_monitor(val, default=0.0) -> float:
        try:
            if pd.isna(val) or val is None:
                return default
            s = str(val).strip()
            if s in ("", "-", "None", "nan", "NAN", "NULL"):
                return default
            if "," in s and "." in s:
                s = s.replace(".", "").replace(",", ".")
            elif "," in s:
                s = s.replace(",", ".")
            return float(s)
        except Exception:
            return default

    @staticmethod
    def _parse_wib_monitor_ts(ts_val):
        if ts_val is None or pd.isna(ts_val):
            return pd.NaT
        s = str(ts_val).strip()
        if s in ("", "-", "None", "nan", "NAN", "NaT"):
            return pd.NaT
        # Hilangkan akhiran " WIB" bila ada
        if s.upper().endswith("WIB"):
            s = s[:-3].strip()
        try:
            if len(s) >= 10 and s[4] in ("-", "/") and s[7] in ("-", "/"):
                dt = pd.to_datetime(s, errors="coerce")
            else:
                dt = pd.to_datetime(s, dayfirst=True, errors="coerce")
            if pd.isna(dt):
                dt = pd.to_datetime(s, errors="coerce")
            return dt
        except Exception:
            return pd.NaT

    # ==========================================================================
    # LOGIKA WAREHOUSE ACTIVITY MONITOR (GOOGLE SPREADSHEET)
    # ==========================================================================
    def load_ll01_data_from_supabase(self):
        """Menarik antrean staging (STAGING_WAITING) dari Google Spreadsheet & menghitung aging"""
        try:
            xl = self._get_ll01_gsheet_workbook_xlsx(force_refresh=False)
            df = self._read_ll01_gsheet_tab_df(xl, "STAGING_WAITING")

            if df is None or df.empty:
                if xl is None:
                    return False, (
                        "Gagal mengakses Spreadsheet Warehouse Monitor! "
                        "Pastikan Share Spreadsheet 'Anyone with the link (Viewer)' aktif."
                    )
                self.ll01_data_list.set([])
                self.ll01_last_sync.set(datetime.now(WIB).strftime("%d-%m-%Y %H:%M:%S") + " WIB")
                return True, "Tab STAGING_WAITING masih kosong."

            df = df.fillna("")

            STORE_ID_MAP = {
                3: "JEZ SURABAYA",
                5: "JEZ KEDIRI",
                2: "JEZ MALANG",
                40: "JEZ JEMBER",
                8: "JEZ SIDOARJO",
                53: "JEZ SEMARANG",
                55: "HUB JAKARTA",
                30: "ONLINE HUB SURABAYA",
                20: "ONLINE HUB MALANG"
            }

            if "plst_id" in df.columns:
                df["plst_id"] = [safe_int(x, 0) for x in df["plst_id"]]
            if "pls_id" in df.columns:
                df["pls_id"] = [safe_int(x, 0) for x in df["pls_id"]]
            if "qty" in df.columns:
                df["qty"] = [safe_int(x, 1) for x in df["qty"]]
            if "store_id" in df.columns:
                df["store_id"] = [safe_int(x, 0) for x in df["store_id"]]

            if "branch" in df.columns and df["branch"].astype(str).str.strip().ne("").any():
                df["branch"] = df["branch"].astype(str).str.strip()
                if "store_id" in df.columns:
                    mapped_b = df["store_id"].map(STORE_ID_MAP).fillna("-")
                    df["branch"] = np.where(df["branch"].isin(["", "-", "nan", "None"]), mapped_b, df["branch"])
                df["store_name"] = df["branch"]
            elif "store_id" in df.columns:
                df["branch"] = df["store_id"].map(STORE_ID_MAP).fillna("-")
                df["store_name"] = df["branch"]
            else:
                df["branch"] = "-"
                df["store_name"] = "-"

            if "scanned_at" in df.columns:
                df["dt_scanned"] = [self._parse_wib_monitor_ts(x) for x in df["scanned_at"]]
                now = pd.Timestamp.now(tz="Asia/Jakarta")

                def calc_aging(scanned_dt):
                    if pd.isna(scanned_dt):
                        return 0.0, "0m", "NORMAL"
                    if scanned_dt.tzinfo is None:
                        scanned_dt = scanned_dt.tz_localize("Asia/Jakarta")
                    else:
                        scanned_dt = scanned_dt.tz_convert("Asia/Jakarta")

                    diff_sec = (now - scanned_dt).total_seconds()
                    diff_hours = max(0.0, round(diff_sec / 3600.0, 1))

                    hrs = int(max(0, diff_sec) // 3600)
                    mins = int((max(0, diff_sec) % 3600) // 60)
                    dur_str = f"{hrs}j {mins}m" if hrs > 0 else f"{mins}m"
                    status = "CRITICAL (>2 JAM)" if diff_hours >= 2.0 else "NORMAL"
                    return diff_hours, dur_str, status

                res_aging = [calc_aging(t) for t in df["dt_scanned"]]
                df["aging_hours"] = [x[0] for x in res_aging]
                df["durasi_aging"] = [x[1] for x in res_aging]
                df["ll01_status"] = [x[2] for x in res_aging]
                df["waktu_scan_str"] = df["dt_scanned"].apply(
                    lambda d: d.strftime("%d/%m/%Y %H:%M") if pd.notna(d) else "-"
                )
                df = df.sort_values(by="dt_scanned", ascending=False, na_position="last").reset_index(drop=True)

            # Ambil waktu sync terbaru dari kolom synced_at bila tersedia
            sync_label = datetime.now(WIB).strftime("%d-%m-%Y %H:%M:%S") + " WIB"
            if "synced_at" in df.columns and not df.empty:
                first_sync = str(df["synced_at"].iloc[0]).strip()
                if first_sync and first_sync not in ("-", "None", "nan"):
                    sync_label = first_sync if "WIB" in first_sync.upper() else f"{first_sync} WIB"

            # Hilangkan kolom helper Timestamp agar aman di-serialize di Shiny
            if "dt_scanned" in df.columns:
                df = df.drop(columns=["dt_scanned"])

            self.ll01_data_list.set(df.to_dict(orient="records"))
            self.ll01_last_sync.set(sync_label)
            return True, f"Berhasil memuat {len(df)} item antrean staging dari Google Spreadsheet."
        except Exception as e:
            print("Gagal load LL01 Spreadsheet:", e)
            return False, f"Terjadi kesalahan: {str(e)}"

    # Helper Filter Tanggal & Note Universal
    def _match_date_and_note(self, dt_str, note_str, tgl_start, tgl_end, note_query):
        # 1. Filter Tanggal
        if tgl_start or tgl_end:
            try:
                clean_dt = str(dt_str)[:10].replace('/', '-')
                # Normalisasi format DD-MM-YYYY ke YYYY-MM-DD
                parts = clean_dt.split('-')
                if len(parts) == 3 and len(parts[0]) == 2:
                    clean_dt = f"{parts[2]}-{parts[1]}-{parts[0]}"
                
                if tgl_start and clean_dt < tgl_start:
                    return False
                if tgl_end and clean_dt > tgl_end:
                    return False
            except Exception:
                pass

        # 2. Filter Note / Keterangan
        if note_query and note_query.strip():
            q = note_query.strip().upper()
            if q not in str(note_str).upper():
                return False

        return True

    # Helper Pencocokan Filter Global (Store, Tanggal, & Note)
    def _match_global_filter(self, row_date, row_store_text, row_note_text):
        store_f = self.ll01_global_store()
        t_start = self.ll01_global_tgl_start()
        t_end = self.ll01_global_tgl_end()
        note_q = self.ll01_global_note()

        # 1. Filter Store / Cabang
        if store_f != "SEMUA":
            sf_clean = store_f.replace("JEZ ", "").strip().upper()
            rs_clean = str(row_store_text).strip().upper()
            if sf_clean not in rs_clean and rs_clean not in sf_clean:
                return False

        # 2. Filter Tanggal
        if t_start or t_end:
            try:
                clean_dt = str(row_date)[:10].replace('/', '-')
                parts = clean_dt.split('-')
                if len(parts) == 3 and len(parts[0]) == 2:
                    clean_dt = f"{parts[2]}-{parts[1]}-{parts[0]}"
                if t_start and clean_dt < t_start: return False
                if t_end and clean_dt > t_end: return False
            except Exception:
                pass

        # 3. Filter Note / Query Pencarian
        if note_q and note_q.strip():
            if note_q.strip().upper() not in str(row_note_text).strip().upper():
                return False

        return True

    def get_filtered_ll01(self) -> list[dict]:
        data = self.ll01_data_list()
        if not data: return []
        filtered = []
        for x in data:
            store_txt = f"{x.get('store_name', '')} {x.get('branch', '')}"
            note_content = f"{x.get('article_name', '')} {x.get('waiting_status', '')} {x.get('pic_name', '')}"
            if self._match_global_filter(x.get("scanned_at", ""), store_txt, note_content):
                filtered.append(x)
        return filtered

    def get_filtered_tf_headers(self) -> list[dict]:
        data = self.ll01_tf_headers()
        if not data: return []
        filtered = []
        for x in data:
            route_text = f"{x.get('start_store', '')} {x.get('end_store', '')}"
            note_content = f"{x.get('stf_notes', '')} {x.get('stf_code', '')} {x.get('u_name', '')} {route_text}"
            if self._match_global_filter(x.get("stf_created", ""), route_text, note_content):
                filtered.append(x)
        return filtered

    def get_filtered_ma_data(self) -> list[dict]:
        data = [x for x in self.ll01_ma_headers() if x.get("status_category") == "MENGGANTUNG"]
        filtered = []
        for x in data:
            # Gabungkan SELURUH kolom/nilai dalam 1 baris record menjadi teks universal
            row_text = " ".join([str(v) for v in x.values() if v is not None])
            if self._match_global_filter(x.get("created_at", ""), row_text, row_text):
                filtered.append(x)
        return filtered

    def get_filtered_single_adj_data(self) -> list[dict]:
        data = self.ll01_single_adj_list()
        filtered = []
        for x in data:
            if "DONE" in str(x.get("status", "")).upper() or "CANCEL" in str(x.get("status", "")).upper():
                continue
            vals = list(x.values()) if isinstance(x, dict) else []
            v_col3 = str(vals[3]) if len(vals) > 3 else ""
            v_col2 = str(vals[2]) if len(vals) > 2 else ""
            store_txt = f"{x.get('store_name', '')} {x.get('branch', '')} {x.get('store', '')} {v_col3} {v_col2}"
            note_content = f"{x.get('note', '')} {x.get('article_name', '')} {x.get('ba_code', '')} {x.get('creator', '')}"
            if self._match_global_filter(x.get("updated_at", ""), store_txt, note_content):
                filtered.append(x)
        return filtered

    def get_filtered_ll01_special_stock(self) -> list[dict]:
        """Filter khusus Tab 4 (Outstanding Items) - MURNI CABANG & SEARCH (TANPA FILTER TANGGAL)"""
        data = self.ll01_special_stock_list()
        if not data:
            return []

        store_f = self.ll01_global_store()
        note_q = self.ll01_global_note()

        filtered = []
        for x in data:
            row_text = " ".join([str(v) for v in x.values() if v is not None]).upper()

            # 1. Filter Store / Cabang Saja
            if store_f != "SEMUA":
                sf_clean = store_f.replace("JEZ ", "").strip().upper()
                branch_clean = str(x.get("branch", "")).strip().upper()
                if sf_clean not in branch_clean and sf_clean not in row_text:
                    continue

            # 2. Filter Kata Kunci Pencarian (Search) Jika Diisi
            if note_q and note_q.strip():
                if note_q.strip().upper() not in row_text:
                    continue

            # ✅ LOLOS: Tidak ada pemeriksaan tanggal sama sekali
            filtered.append(x)

        return filtered

    # Metrik Ringkasan LL01
    def ll01_metric_total_antrean(self) -> int:
        return sum([safe_int(x.get("qty", 1)) for x in self.get_filtered_ll01()])

    def ll01_metric_masuk_rak(self) -> int:
        data = [x for x in self.get_filtered_ll01() if x.get("kategori") == "MASUK_RAK"]
        return sum([safe_int(x.get("qty", 1)) for x in data])

    def ll01_metric_refund(self) -> int:
        data = [x for x in self.get_filtered_ll01() if x.get("kategori") == "REFUND"]
        return sum([safe_int(x.get("qty", 1)) for x in data])

    def ll01_metric_critical(self) -> int:
        data = [x for x in self.get_filtered_ll01() if "CRITICAL" in str(x.get("ll01_status", ""))]
        return sum([safe_int(x.get("qty", 1)) for x in data])

    def load_transfer_orders_from_supabase(self):
        """Menarik TRANSFER_HEADERS & TRANSFER_ITEMS dari Google Spreadsheet"""
        try:
            xl = self._get_ll01_gsheet_workbook_xlsx(force_refresh=False)
            df_h = self._read_ll01_gsheet_tab_df(xl, "TRANSFER_HEADERS")
            df_i = self._read_ll01_gsheet_tab_df(xl, "TRANSFER_ITEMS")

            if df_h is not None and not df_h.empty:
                df_h = df_h.fillna("")
                for col_int in ["qty_send", "qty_receive"]:
                    if col_int in df_h.columns:
                        df_h[col_int] = [safe_int(x, 0) for x in df_h[col_int]]
                if "aging_hours" in df_h.columns:
                    df_h["aging_hours"] = [self._safe_float_monitor(x, 0.0) for x in df_h["aging_hours"]]
                    df_h = df_h.sort_values(by="aging_hours", ascending=False).reset_index(drop=True)
                self.ll01_tf_headers.set(df_h.to_dict(orient="records"))
            else:
                self.ll01_tf_headers.set([])

            if df_i is not None and not df_i.empty:
                df_i = df_i.fillna("")
                for col_int in ["qty_tf", "qty_in_bin"]:
                    if col_int in df_i.columns:
                        df_i[col_int] = [safe_int(x, 0) for x in df_i[col_int]]
                self.ll01_tf_items.set(df_i.to_dict(orient="records"))
            else:
                self.ll01_tf_items.set([])

            return True, "Data Transfer Stok berhasil dimuat dari Google Spreadsheet!"
        except Exception as e:
            return False, f"Gagal load transfer: {e}"


    # Metrik Ringkasan Transfer Stok
    def ll01_tf_metric_total(self) -> int:
        return len(self.ll01_tf_headers())

    def ll01_tf_metric_qty(self) -> int:
        return sum([safe_int(x.get("qty_send", 0)) for x in self.ll01_tf_headers()])

    def ll01_tf_metric_in_progress(self) -> int:
        return len([x for x in self.ll01_tf_headers() if x.get("stf_status") == "IN PROGRESS"])

    def ll01_tf_metric_draft(self) -> int:
        return len([x for x in self.ll01_tf_headers() if x.get("stf_status") == "DRAFT"])

    def ll01_tf_metric_critical(self) -> int:
        # Kritis jika transfer tertahan > 24 jam belum selesai
        return len([x for x in self.ll01_tf_headers() if float(x.get("aging_hours") or 0) >= 24.0])

    def load_mass_adjustments_from_supabase(self):
        """Menarik MADJ_HEADERS dari Google Spreadsheet"""
        try:
            xl = self._get_ll01_gsheet_workbook_xlsx(force_refresh=False)
            df_ma = self._read_ll01_gsheet_tab_df(xl, "MADJ_HEADERS")

            if df_ma is not None and not df_ma.empty:
                df_ma = df_ma.fillna("")
                if "ma_id" in df_ma.columns:
                    df_ma["ma_id"] = [safe_int(x, 0) for x in df_ma["ma_id"]]
                if "aging_hours" in df_ma.columns:
                    df_ma["aging_hours"] = [self._safe_float_monitor(x, 0.0) for x in df_ma["aging_hours"]]
                    df_ma = df_ma.sort_values(by="aging_hours", ascending=False).reset_index(drop=True)
                self.ll01_ma_headers.set(df_ma.to_dict(orient="records"))
            else:
                self.ll01_ma_headers.set([])

            return True, "Data Multiple Adjustment berhasil dimuat dari Google Spreadsheet!"
        except Exception as e:
            return False, f"Gagal load adjustment: {e}"


    def ll01_ma_metric_total(self) -> int: return len(self.get_filtered_ma_data())
    def ll01_ma_metric_menggantung(self) -> int: return len([x for x in self.get_filtered_ma_data() if x.get("status_category") == "MENGGANTUNG"])
    def ll01_ma_metric_cancel(self) -> int: return len([x for x in self.get_filtered_ma_data() if x.get("status_category") == "CANCEL"])
    def ll01_ma_metric_critical(self) -> int: return len([x for x in self.get_filtered_ma_data() if float(x.get("aging_hours") or 0) >= 24.0 and x.get("status_category") == "MENGGANTUNG"])

    # ==========================================================================
    # TAB 4: BUFFER & TRANSIT STOCK DARI SUPABASE (LENGKAP DENGAN QC & REFUND)
    # ==========================================================================
    def load_special_buffer_stock_from_supabase(self):
        """Menarik BUFFER_TRANSIT_STOCK langsung dari Google Spreadsheet (sudah terfilter buffer/transit)"""
        try:
            xl = self._get_ll01_gsheet_workbook_xlsx(force_refresh=False)
            df_buf = self._read_ll01_gsheet_tab_df(xl, "BUFFER_TRANSIT_STOCK")

            if df_buf is None or df_buf.empty:
                self.ll01_special_stock_list.set([])
                return True, "Tab BUFFER_TRANSIT_STOCK kosong."

            df_buf = df_buf.fillna("")
            if "qty" in df_buf.columns:
                df_buf["qty"] = [safe_int(x, 0) for x in df_buf["qty"]]
                df_buf = df_buf[df_buf["qty"] > 0].copy()

            records = df_buf.to_dict(orient="records")
            self.ll01_special_stock_list.set(records)
            return True, f"Berhasil memuat {len(records):,} baris stok buffer/transit."
        except Exception as e:
            print("Gagal load buffer stock:", e)
            return False, f"Terjadi kesalahan: {str(e)}"

            def extract_field(item_dict, candidates, default=""):
                for c in candidates:
                    if c in item_dict and item_dict[c] is not None:
                        return item_dict[c]
                return default

            # 🌟 TAMBAHKAN KATA KUNCI "GAGAL QC", "QC", DAN "REFUND"
            target_keywords = ["KARANTINA", "INB", "PUTAWAY", "OUT", "GAGAL QC", "QC", "REFUND"]
            matched_records = []

            for row in res.data:
                branch_name = row.get("branch", "-")
                stock_raw = row.get("stock_data", [])

                if isinstance(stock_raw, str):
                    try:
                        stock_items = json.loads(stock_raw)
                    except Exception:
                        stock_items = []
                elif isinstance(stock_raw, list):
                    stock_items = stock_raw
                else:
                    stock_items = []

                for it in stock_items:
                    if not isinstance(it, dict):
                        continue

                    bin_val = str(extract_field(it, ["BIN", "bin", "lokasi", "LOKASI", "Bin Code", "BIN CODE"], "")).strip().upper()
                    if not bin_val:
                        continue

                    # Klasifikasi tipe buffer
                    matched_types = []
                    if "KARANTINA" in bin_val:
                        matched_types.append("KARANTINA")
                    if "INB" in bin_val or "INBOUND" in bin_val:
                        matched_types.append("INBOUND")
                    if "PUTAWAY" in bin_val:
                        matched_types.append("PUTAWAY")
                    if "OUT" in bin_val or "OUTBOUND" in bin_val:
                        matched_types.append("OUT")
                    # 🌟 DETEKSI BIN GAGAL QC & REFUND
                    if "GAGAL QC" in bin_val or "QC" in bin_val:
                        matched_types.append("GAGAL QC")
                    if "REFUND" in bin_val:
                        matched_types.append("REFUND")

                    if matched_types:
                        qty_raw = extract_field(it, ["QTY SYSTEM", "QTY SYS", "QTY", "qty", "STOK", "QUANTITY", "stok", "Jumlah"], 0)
                        qty_val = safe_int(qty_raw, 0)

                        if qty_val > 0:
                            matched_records.append({
                                "branch": branch_name,
                                "tipe_bin": " / ".join(matched_types),
                                "bin": bin_val,
                                "sku": str(extract_field(it, ["SKU", "sku", "BARCODE", "barcode", "item_code", "Item Code"], "-")).strip().upper(),
                                "item_name": str(extract_field(it, ["ITEM NAME", "item_name", "ARTIKEL", "artikel", "DESCRIPTION", "Description", "NAMA BARANG"], "-")).strip(),
                                "brand": str(extract_field(it, ["BRAND", "brand", "MERK", "merk"], "-")).strip().upper(),
                                "variant": str(extract_field(it, ["VARIANT", "variant", "SIZE", "size", "UKURAN"], "-")).strip().upper(),
                                "sub_kategori": str(extract_field(it, ["SUB KATEGORI", "sub_kategori", "CATEGORY", "category"], "-")).strip().upper(),
                                "qty": qty_val
                            })

            self.ll01_special_stock_list.set(matched_records)
            return True, f"Berhasil memuat {len(matched_records):,} baris stok buffer/transit."
        except Exception as e:
            print("Gagal load buffer stock:", e)
            return False, f"Terjadi kesalahan: {str(e)}"

    # Metrik Tab 4
    def ll01_stock_metric_total_qty(self) -> int:
        return sum([safe_int(x.get("qty", 0)) for x in self.get_filtered_ll01_special_stock()])

    def ll01_stock_metric_total_sku(self) -> int:
        return len(set([x.get("sku") for x in self.get_filtered_ll01_special_stock() if x.get("sku") and x.get("sku") != "-"]))

    def ll01_stock_metric_karantina_qty(self) -> int:
        return sum([safe_int(x.get("qty", 0)) for x in self.get_filtered_ll01_special_stock() if "KARANTINA" in str(x.get("tipe_bin", ""))])

    def ll01_stock_metric_inbound_qty(self) -> int:
        return sum([safe_int(x.get("qty", 0)) for x in self.get_filtered_ll01_special_stock() if "INBOUND" in str(x.get("tipe_bin", ""))])

    def ll01_stock_metric_putaway_qty(self) -> int:
        return sum([safe_int(x.get("qty", 0)) for x in self.get_filtered_ll01_special_stock() if "PUTAWAY" in str(x.get("tipe_bin", ""))])

    def ll01_stock_metric_out_qty(self) -> int:
        return sum([safe_int(x.get("qty", 0)) for x in self.get_filtered_ll01_special_stock() if "OUT" in str(x.get("tipe_bin", ""))])

# ==========================================================================
    # LOGIKA SINGLE ADJUSTMENT DARI SUPABASE (TABLE: jezpro_single_adjustments)
    # ==========================================================================
    def load_single_adjustments_from_supabase(self):
        """Menarik SINGLE_ADJUSTMENTS dari Google Spreadsheet"""
        try:
            xl = self._get_ll01_gsheet_workbook_xlsx(force_refresh=False)
            df_sng = self._read_ll01_gsheet_tab_df(xl, "SINGLE_ADJUSTMENTS")

            if df_sng is None or df_sng.empty:
                self.ll01_single_adj_list.set([])
                return True, "Tab SINGLE_ADJUSTMENTS kosong."

            df_sng = df_sng.fillna("")
            for col_int in ["id", "cogs", "old_qty", "new_qty", "adjust_qty"]:
                if col_int in df_sng.columns:
                    df_sng[col_int] = [safe_int(x, 0) for x in df_sng[col_int]]

            if "id" in df_sng.columns:
                df_sng = df_sng.sort_values(by="id", ascending=False).reset_index(drop=True)

            data = df_sng.to_dict(orient="records")
            self.ll01_single_adj_list.set(data)
            return True, f"Berhasil memuat {len(data):,} baris Single Adjustment."
        except Exception as e:
            print("Gagal load Single Adjustment Spreadsheet:", e)
            return False, f"Terjadi kesalahan: {str(e)}"
            
   

    # Metrik Single Adjustment
    def ll01_single_adj_metric_total(self) -> int:
        return len(self.get_filtered_single_adj_data())

    def ll01_single_adj_metric_qty(self) -> int:
        return sum([abs(safe_int(x.get("adjust_qty", 0))) for x in self.get_filtered_single_adj_data()])

    def ll01_single_adj_metric_plus(self) -> int:
        return sum([safe_int(x.get("adjust_qty", 0)) for x in self.get_filtered_single_adj_data() if safe_int(x.get("adjust_qty", 0)) > 0])

    def ll01_single_adj_metric_minus(self) -> int:
        return sum([abs(safe_int(x.get("adjust_qty", 0))) for x in self.get_filtered_single_adj_data() if safe_int(x.get("adjust_qty", 0)) < 0])


    # --- METODE COMPLIANCE AUDIT ENGINE ---
    def get_compliance_scores(self):
        items = self.comp_audit_checklist()
        total_maks = 0.0
        total_diraih = 0.0
        
        for it in items:
            h = str(it.get("hasil", "Sesuai")).strip().upper()
            b = float(it.get("bobot", 1))
            if h == "N/A":
                continue
            total_maks += b * 1.0
            if h == "SESUAI":
                total_diraih += b * 1.0
            elif "MINOR" in h:
                total_diraih += b * 0.5
            elif "MAYOR" in h:
                total_diraih += b * 0.0

        pct = (total_diraih / total_maks * 100.0) if total_maks > 0 else 0.0
        
        if pct >= 90.0:
            grade = "Sangat Baik"
        elif pct >= 80.0:
            grade = "Baik"
        elif pct >= 70.0:
            grade = "Perlu Perbaikan"
        else:
            grade = "Kritis"
            
        passed = pct >= 80.0
        return total_maks, total_diraih, pct, grade, passed

    def update_compliance_item(self, index: int, hasil: str, catatan: str):
        items = list(self.comp_audit_checklist())
        if 0 <= index < len(items):
            items[index]["hasil"] = hasil
            items[index]["catatan"] = catatan
            self.comp_audit_checklist.set(items)
            return True
        return False

    def add_compliance_capa(self, id_audit: str, uraian: str, tingkat: str, akar: str, tindakan: str, pic: str, due_date: str, status: str = "Terbuka"):
        if not uraian.strip():
            return False, "Uraian temuan tidak boleh kosong!"
        items = self.comp_audit_checklist()
        matched = next((x for x in items if x["id"] == id_audit), None)
        area = matched["area"] if matched else "General"
        
        capas = list(self.comp_audit_capa_list())
        capa_id = f"F-{len(capas)+1:03d}"
        capas.append({
            "id": capa_id,
            "tanggal": datetime.now().strftime("%Y-%m-%d"),
            "id_audit": id_audit,
            "area": area,
            "uraian": uraian.strip(),
            "tingkat": tingkat,
            "akar": akar.strip(),
            "tindakan": tindakan.strip(),
            "pic": pic.strip(),
            "due_date": due_date,
            "status": status,
            "tgl_selesai": ""
        })
        self.comp_audit_capa_list.set(capas)
        return True, f"Temuan {capa_id} berhasil ditambahkan!"

    def delete_compliance_capa(self, index: int):
        capas = list(self.comp_audit_capa_list())
        if 0 <= index < len(capas):
            capas.pop(index)
            self.comp_audit_capa_list.set(capas)

    def toggle_compliance_capa_status(self, index: int):
        capas = list(self.comp_audit_capa_list())
        if 0 <= index < len(capas):
            cur = capas[index].get("status", "Terbuka")
            new_stat = "Selesai" if cur != "Selesai" else "Terbuka"
            capas[index]["status"] = new_stat
            capas[index]["tgl_selesai"] = datetime.now().strftime("%Y-%m-%d") if new_stat == "Selesai" else ""
            self.comp_audit_capa_list.set(capas)
            return True, f"Status temuan diubah menjadi '{new_stat}'"
        return False, "Indeks temuan tidak valid"

    def reset_compliance_checklist_defaults(self):
        self.comp_audit_checklist.set([dict(x) for x in self.COMPLIANCE_DEFAULT_ITEMS])
        self.comp_audit_capa_list.set([])

    def load_compliance_history(self):
        try:
            client = get_supabase()
            if client:
                res = client.table("warehouse_compliance_audits").select("*").order("created_at", desc=True).execute()
                if res and hasattr(res, 'data') and res.data:
                    self.comp_audit_history_list.set(res.data)
                else:
                    self.comp_audit_history_list.set([])
        except Exception as e:
            print("Gagal load history compliance audit:", e)

    def save_compliance_session_to_supabase(self, form_meta: dict):
        try:
            tot_maks, tot_diraih, pct, grade, passed = self.get_compliance_scores()
            audit_id = f"WCA/{form_meta.get('branch', 'SBY')[:3].upper()}/{datetime.now().strftime('%Y%m%d')}/{random.randint(100, 999)}"
            
            payload = {
                "id": audit_id,
                "company": form_meta.get("company", "PT ZONA KARYA NUSANTARA"),
                "branch": form_meta.get("branch", "Surabaya"),
                "address": form_meta.get("address", "-"),
                "lead_auditor": form_meta.get("lead", ""),
                "auditee": form_meta.get("auditee", ""),
                "audit_date": form_meta.get("date", datetime.now().strftime("%Y-%m-%d")),
                "audit_type": form_meta.get("type", "Internal"),
                "doc_no": form_meta.get("doc_no", "WH-AUD-001"),
                "trading_period": form_meta.get("trading_period", "Reguler"),
                "scope": form_meta.get("scope", "Gudang Pusat (DC)"),
                "total_poin_maks": float(tot_maks),
                "total_poin_diraih": float(tot_diraih),
                "score_pct": round(float(pct), 2),
                "grade": grade,
                "passed": bool(passed),
                "sign_auditor_img": form_meta.get("sign_auditor_img", ""),
                "sign_auditee_img": form_meta.get("sign_auditee_img", ""),
                "checklist": list(self.comp_audit_checklist()),
                "capa": list(self.comp_audit_capa_list())
            }

            client = get_supabase()
            if client:
                client.table("warehouse_compliance_audits").insert(payload).execute()
            
            self.load_compliance_history()
            return True, f"✅ Laporan Audit Kepatuhan ({audit_id}) Berhasil Disimpan ke Supabase!"
        except Exception as e:
            print("Gagal simpan ke Supabase:", e)
            return False, f"Gagal simpan ke database: {str(e)}"
            
    def delete_compliance_session(self, audit_id: str):
        try:
            client = get_supabase()
            if client:
                client.table("warehouse_compliance_audits").delete().in_("id", [audit_id]).execute()
            self.load_compliance_history()
        except Exception:
            cur = [h for h in self.comp_audit_history_list() if h.get("id") != audit_id]
            self.comp_audit_history_list.set(cur)
        return True, f"Sesi audit {audit_id} berhasil dihapus!"

    def generate_compliance_excel_pack(self, form_meta: dict):
        import io
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

        wb = Workbook()
        ws_audit = wb.active
        ws_audit.title = "FORM AUDIT"
        ws_audit.sheet_view.showGridLines = True

        navy_fill = PatternFill(start_color="1A365D", end_color="1A365D", fill_type="solid")
        yellow_fill = PatternFill(start_color="FEFCBF", end_color="FEFCBF", fill_type="solid")
        font_th = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
        font_title = Font(name="Calibri", size=13, bold=True, color="1A365D")
        font_sub = Font(name="Calibri", size=9, italic=True, color="4A5568")
        font_bold = Font(name="Calibri", size=10, bold=True)
        thin_border = Border(
            left=Side(style='thin', color='CBD5E0'), right=Side(style='thin', color='CBD5E0'),
            top=Side(style='thin', color='CBD5E0'), bottom=Side(style='thin', color='CBD5E0')
        )

        # Header Info Dokumen
        ws_audit["A1"] = "FORM AUDIT KEPATUHAN GUDANG"
        ws_audit["A1"].font = font_title
        ws_audit["A2"] = "Daftar periksa standar gudang ritel | No. dok. WH-AUD-001 | Rev. 1"
        ws_audit["A2"].font = font_sub

        info_meta = [
            ("Cabang / Toko / DC", form_meta.get("branch", "Surabaya"), "Tanggal audit", form_meta.get("date", "")),
            ("Alamat / area gudang", form_meta.get("address", "-"), "Jenis audit", form_meta.get("type", "Internal")),
            ("Auditor utama", form_meta.get("lead", "-"), "Auditee / Kepala gudang", form_meta.get("auditee", "-")),
            ("Periode yang diaudit", form_meta.get("trading_period", "Reguler"), "No. dokumen / Ref. audit", form_meta.get("doc_no", "WH-AUD-001")),
            ("Level / lingkup audit", form_meta.get("scope", "Gudang Pusat (DC)"), "Periode trading / musim", form_meta.get("trading_period", "-"))
        ]
        for idx, (k1, v1, k2, v2) in enumerate(info_meta, start=4):
            ws_audit.cell(row=idx, column=1, value=k1).font = font_bold
            ws_audit.cell(row=idx, column=2, value=v1).fill = yellow_fill
            ws_audit.cell(row=idx, column=6, value=k2).font = font_bold
            ws_audit.cell(row=idx, column=7, value=v2).fill = yellow_fill

        # Table Header Checklist
        headers_chk = ["Area audit", "ID", "Kriteria audit", "Bobot", "Hasil", "Skor", "Poin maks", "Poin diraih", "Bukti / pengamatan"]
        for col_idx, h_text in enumerate(headers_chk, start=1):
            cell = ws_audit.cell(row=10, column=col_idx, value=h_text)
            cell.fill = navy_fill
            cell.font = font_th
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

        items = self.comp_audit_checklist()
        row_cur = 11
        for it in items:
            h = str(it.get("hasil", "Sesuai"))
            b = float(it.get("bobot", 1))
            if h == "Sesuai": skor_f, diraih_f, maks_f = 1.0, b, b
            elif "Minor" in h: skor_f, diraih_f, maks_f = 0.5, b * 0.5, b
            elif "Mayor" in h: skor_f, diraih_f, maks_f = 0.0, 0.0, b
            else: skor_f, diraih_f, maks_f = 0.0, 0.0, 0.0

            ws_audit.cell(row=row_cur, column=1, value=it.get("area"))
            ws_audit.cell(row=row_cur, column=2, value=it.get("id")).alignment = Alignment(horizontal="center")
            ws_audit.cell(row=row_cur, column=3, value=it.get("kriteria"))
            ws_audit.cell(row=row_cur, column=4, value=b).alignment = Alignment(horizontal="center")
            
            c_h = ws_audit.cell(row=row_cur, column=5, value=h)
            c_h.fill = yellow_fill
            c_h.alignment = Alignment(horizontal="center")

            ws_audit.cell(row=row_cur, column=6, value=f"{int(skor_f*100)}%" if h != "N/A" else "-").alignment = Alignment(horizontal="center")
            ws_audit.cell(row=row_cur, column=7, value=maks_f).alignment = Alignment(horizontal="right")
            ws_audit.cell(row=row_cur, column=8, value=diraih_f).alignment = Alignment(horizontal="right")
            ws_audit.cell(row=row_cur, column=9, value=it.get("catatan", ""))

            for c in range(1, 10): ws_audit.cell(row=row_cur, column=c).border = thin_border
            row_cur += 1

        # Summary Total Row
        tot_maks, tot_diraih, pct, grade, passed = self.get_compliance_scores()
        ws_audit.cell(row=row_cur, column=3, value="TOTAL (poin tertimbang)").font = font_bold
        ws_audit.cell(row=row_cur, column=6, value=f"{pct:.1f}%").font = font_bold
        ws_audit.cell(row=row_cur, column=7, value=tot_maks).font = font_bold
        ws_audit.cell(row=row_cur, column=8, value=tot_diraih).font = font_bold
        for c in range(1, 10): ws_audit.cell(row=row_cur, column=c).border = thin_border

        # Sheet 2: CAPA
        ws_capa = wb.create_sheet(title="Log Temuan & CAPA")
        ws_capa.sheet_view.showGridLines = True
        ws_capa["A1"] = "Log Temuan & Corrective and Preventive Action (CAPA)"
        ws_capa["A1"].font = font_title
        
        headers_capa = ["ID Temuan", "Tanggal", "ID butir audit", "Area audit", "Uraian temuan / bukti", "Tingkat", "Akar masalah", "Tindakan korektif & preventif", "PIC", "Batas waktu", "Status", "Tanggal selesai"]
        for col_idx, h_text in enumerate(headers_capa, start=1):
            cell = ws_capa.cell(row=3, column=col_idx, value=h_text)
            cell.fill = navy_fill
            cell.font = font_th
            cell.alignment = Alignment(horizontal="center", vertical="center")

        capas = self.comp_audit_capa_list()
        for idx_c, cp in enumerate(capas, start=4):
            ws_capa.append([cp.get("id"), cp.get("tanggal"), cp.get("id_audit"), cp.get("area"), cp.get("uraian"), cp.get("tingkat"), cp.get("akar"), cp.get("tindakan"), cp.get("pic"), cp.get("due_date"), cp.get("status"), cp.get("tgl_selesai")])
            for c in range(1, 13): ws_capa.cell(row=idx_c, column=c).border = thin_border

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        return buf.getvalue()

    def import_filled_compliance_excel(self, file_info):
        try:
            df = load_data_from_info(file_info)
            if df.empty or df.shape[1] < 5:
                return False, "File Excel tidak sesuai format standar WH-AUD-001!"
            
            cur_items = list(self.comp_audit_checklist())
            item_map = {x["id"].upper(): idx for idx, x in enumerate(cur_items)}
            
            # Cari kolom ID dan Hasil
            c_id = None
            c_hasil = None
            c_cat = None
            for idx_c, col in enumerate(df.columns):
                c_str = str(col).strip().upper()
                if "ID" in c_str: c_id = idx_c
                elif "HASIL" in c_str: c_hasil = idx_c
                elif any(k in c_str for k in ["BUKTI", "CATATAN", "PENGAMATAN"]): c_cat = idx_c

            if c_id is None or c_hasil is None:
                c_id = 1
                c_hasil = 4
                c_cat = 8 if df.shape[1] > 8 else -1

            updated = 0
            for _, r in df.iterrows():
                row_id = str(r.iloc[c_id]).strip().upper()
                if row_id in item_map:
                    val_hasil = str(r.iloc[c_hasil]).strip()
                    val_cat = str(r.iloc[c_cat]).strip() if c_cat != -1 and not pd.isna(r.iloc[c_cat]) else ""
                    
                    if val_hasil.lower() != "nan" and val_hasil != "":
                        idx = item_map[row_id]
                        cur_items[idx]["hasil"] = val_hasil
                        if val_cat:
                            cur_items[idx]["catatan"] = val_cat
                        updated += 1

            self.comp_audit_checklist.set(cur_items)
            return True, f"Berhasil sinkronisasi {updated} butir kriteria kepatuhan dari Excel!"
        except Exception as e:
            return False, f"Gagal membaca file: {str(e)}"


    # ==========================================================================
    # LOGIKA WORKFLOW MEMO PENGAJUAN (TANPA APPROVAL - LANGSUNG SIAP CETAK)
    # ==========================================================================
    def get_stock_cache_lookup(self):
        """Ambil data master dari Supabase tabel stock_live_cache untuk nama artikel & harga beli"""
        lookup = {}
        try:
            client = get_supabase_cache()
            if not client: return lookup
            res = client.table("stock_live_cache").select("*").execute()
            if res and res.data:
                for row in res.data:
                    s_data = row.get("stock_data", [])
                    if isinstance(s_data, list):
                        for it in s_data:
                            if not isinstance(it, dict): continue
                            sku_k = str(it.get("SKU", it.get("sku", it.get("BARCODE", "")))).split('.')[0].strip().upper()
                            if not sku_k: continue
                            name_v = str(it.get("ITEM NAME", it.get("item_name", it.get("ARTIKEL", "-")))).strip()
                            cogs_v = safe_int(it.get("HARGA BELI", it.get("Harga Beli", it.get("cogs", 0))), 0)
                            if sku_k not in lookup or lookup[sku_k]["harga_beli"] == 0:
                                lookup[sku_k] = {"item_name": name_v, "harga_beli": cogs_v}
        except Exception as e:
            print("Gagal load stock_live_cache:", e)
        return lookup

    def sync_markom_event_requests(self, file_source=None, silent=False):
        """
        DIPERBAIKI: Langsung memanggil skrip scraping Google Sheet secara aktif
        saat tombol di Shiny diklik!
        """
        try:
            # Impor dan jalankan fungsi sync langsung dari scraper
            from sync_markom import run_sync
            succ, msg = run_sync()
            # Muat ulang data terbaru dari Supabase ke state Shiny
            self.load_memo_data()
            return succ, msg
        except Exception as e:
            # Fallback jika modul scraper terpisah belum terinstall sempurna
            print("Gagal direct run scraper, fallback load Supabase:", e)
            self.load_memo_data()
            items = self.memo_scraped_event_items()
            return True, f"Data dimuat ulang dari database ({len(items)} item aktif)."

    def load_memo_data(self):
        """
        DIPERBAIKI:
        1. Memo status DONE TIDAK dimasukkan ke Tab 1
        2. Pengurutan TERBARU di atas berdasarkan timestamp jam, menit, detik
        """
        try:
            import json
            import re
            client = get_supabase()
            if client:
                res = client.table("memo_pengajuan").select("*").order("tanggal", desc=True).execute()
                if res and hasattr(res, 'data') and res.data:
                    sanitized_memos = []
                    all_scraped_items = []

                    for m in res.data:
                        items = m.get("items", [])
                        if isinstance(items, str):
                            try:
                                items = json.loads(items)
                            except Exception:
                                items = []
                        m["items"] = items
                        sanitized_memos.append(m)

                        # 🌟 SOLUSI POIN 2: Jika status memo SUDAH DONE, JANGAN masukkan ke Tab 1!
                        is_done = str(m.get("status_adj", "")).upper() == "DONE"
                        if is_done:
                            continue

                        # Masukkan item HANYA dari memo yang belum DONE
                        if isinstance(items, list):
                            for it in items:
                                it_entry = dict(it)
                                if "memo_id" not in it_entry:
                                    it_entry["memo_id"] = m.get("id", "-")
                                all_scraped_items.append(it_entry)

                    # 🌟 SOLUSI POIN 3: Urutkan item dari yang TERBARU ke TERLAMA
                    def get_item_sort_datetime(it):
                        raw_ts = str(it.get("tanggal", ""))
                        try:
                            return pd.to_datetime(raw_ts)
                        except Exception:
                            return pd.Timestamp.min

                    all_scraped_items.sort(key=get_item_sort_datetime, reverse=True)

                    self.memo_list.set(sanitized_memos)
                    self.memo_scraped_event_items.set(all_scraped_items)
                    self.memo_last_sync_time.set(datetime.now().strftime("%d/%m/%Y %H:%M") + " WIB")
                else:
                    self.memo_list.set([])
                    self.memo_scraped_event_items.set([])
        except Exception as e:
            print("Supabase load memo error:", e)

    def delete_memo(self, memo_id: str):
        """Menghapus memo dari Supabase"""
        try:
            client = get_supabase()
            if client:
                client.table("memo_pengajuan").delete().in_("id", [memo_id]).execute()
            self.load_memo_data()
            return True, f"Memo {memo_id} berhasil dihapus!"
        except Exception as e:
            cur_list = [m for m in self.memo_list() if m.get("id") != memo_id]
            self.memo_list.set(cur_list)
            return True, f"Memo {memo_id} berhasil dihapus!"

# ==========================================================================
    # LOGIKA WORKFLOW STATUS ADJUSTMENT MEMO (TAB 2 & TAB 3)
    # ==========================================================================
    def get_pending_memos(self):
        """Mengambil memo yang BELUM di-adjustment (Pending) sesuai filter tanggal"""
        memos = self.memo_list()
        start = str(self.memo_filter_tgl_start()).strip()
        end = str(self.memo_filter_tgl_end()).strip()

        res = []
        for m in memos:
            st = str(m.get("status_adj", "PENDING")).upper().strip()
            if st == "DONE":
                continue  # Lewati yang sudah selesai

            tgl = str(m.get("tanggal", ""))[:10]
            if start and tgl < start:
                continue
            if end and tgl > end:
                continue
            res.append(m)
        return res

    def get_done_memos(self):
        """Mengambil memo yang SUDAH di-adjustment (Done) sesuai filter tanggal"""
        memos = self.memo_list()
        start = str(self.memo_filter_tgl_start()).strip()
        end = str(self.memo_filter_tgl_end()).strip()

        res = []
        for m in memos:
            st = str(m.get("status_adj", "PENDING")).upper().strip()
            if st != "DONE":
                continue  # Hanya yang sudah selesai

            tgl = str(m.get("tanggal", ""))[:10]
            if start and tgl < start:
                continue
            if end and tgl > end:
                continue
            res.append(m)
        return res

    # ==========================================================================
    # WORKFLOW 2-TAHAP: REQUEST ADJUSTMENT -> DONE ADJUSTMENT
    # ==========================================================================
    def mark_memo_adjustment_requested(self, memo_id: str):
        """Tahap 1: Tandai REQUEST ADJUSTMENT dan aktifkan tombol DONE"""
        try:
            memos = list(self.memo_list())
            now_req = datetime.now().strftime("%Y-%m-%d %H:%M")
            for m in memos:
                if m.get("id") == memo_id:
                    m["status_adj"] = "REQUESTED"
                    m["requested_at"] = now_req
                    break

            client = get_supabase()
            if client:
                client.table("memo_pengajuan").update({
                    "status_adj": "REQUESTED",
                    "requested_at": now_req
                }).in_("id", [memo_id]).execute()

            self.memo_list.set(memos)
            return True, f"Memo {memo_id} berhasil diajukan (REQUEST ADJUSTMENT). Tombol DONE ADJUSTMENT sekarang aktif!"
        except Exception as e:
            return False, f"Gagal request adjustment: {e}"

    def mark_memo_adjustment_done(self, memo_id: str):
        """Tahap 2: Selesaikan memo dan pindahkan ke Tab 3"""
        try:
            memos = list(self.memo_list())
            now_done = datetime.now().strftime("%Y-%m-%d %H:%M")
            for m in memos:
                if m.get("id") == memo_id:
                    m["status_adj"] = "DONE"
                    m["done_at"] = now_done
                    break

            client = get_supabase()
            if client:
                client.table("memo_pengajuan").update({
                    "status_adj": "DONE",
                    "done_at": now_done
                }).in_("id", [memo_id]).execute()

            self.memo_list.set(memos)
            return True, f"Memo {memo_id} telah SELESAI (DONE ADJUSTMENT) dan dipindahkan ke Tab 3!"
        except Exception as e:
            return False, f"Gagal menyelesaikan memo: {e}"

    def revert_memo_adjustment(self, memo_id: str):
        """Kembalikan memo dari Tab 3 ke Tab 2 (Reset status)"""
        try:
            memos = list(self.memo_list())
            for m in memos:
                if m.get("id") == memo_id:
                    m["status_adj"] = "PENDING"
                    m["done_at"] = None
                    m["requested_at"] = None
                    break

            client = get_supabase()
            if client:
                client.table("memo_pengajuan").update({
                    "status_adj": "PENDING",
                    "done_at": None,
                    "requested_at": None
                }).in_("id", [memo_id]).execute()

            self.memo_list.set(memos)
            return True, f"Memo {memo_id} dikembalikan ke Tab 2 (Pending)!"
        except Exception as e:
            return False, f"Gagal mengembalikan memo: {e}"


    def load_instock_daily_from_supabase(self):
        """Memuat antrean barang terbaru dari Supabase tanpa memanggil .limit()"""
        try:
            client = get_supabase()
            if not client:
                self.iv_processed.set(True)
                return False, "Koneksi ke Supabase gagal!"

            all_data = []

            # 1. Coba query berdasarkan tanggal hari ini (tanpa .limit())
            try:
                today_str = datetime.now(WIB).strftime("%Y-%m-%d")
                res = client.table("jezpro_instock_daily").select("*").eq("sync_date", today_str).execute()
                if res and hasattr(res, "data") and res.data:
                    all_data = res.data[:300]  # 👈 Batasi 300 data langsung di Python
            except Exception as e_eq:
                print("Query eq sync_date dilewati:", e_eq)

            # 2. Jika hari ini kosong atau gagal, ambil data tabel (tanpa .limit())
            if not all_data:
                try:
                    res_all = client.table("jezpro_instock_daily").select("*").execute()
                    if res_all and hasattr(res_all, "data") and res_all.data:
                        all_data = res_all.data[:300]  # 👈 Batasi 300 data langsung di Python
                except Exception as e_select:
                    print("Query fallback select gagal:", e_select)
                    self.iv_processed.set(True)
                    return False, f"Gagal query jezpro_instock_daily: {e_select}"

            if not all_data:
                self.iv_instock_data.set([])
                self.iv_done_data.set([])
                self.iv_tab1_pending.set([])
                self.iv_tab3_scanned.set([])
                self.iv_processed.set(True)
                return True, "Data di Supabase masih kosong."

            df_all = pd.DataFrame(all_data)
            
            # Pengurutan data terbaru di atas
            sort_cols = [c for c in ["created_at", "disappeared_at", "id"] if c in df_all.columns]
            if sort_cols:
                df_all = df_all.sort_values(by=sort_cols[0], ascending=False)

            all_data = df_all.to_dict(orient="records")
            now_jakarta = pd.Timestamp.now(tz='Asia/Jakarta')

            def format_to_wib_time(ts_val):
                if not ts_val or str(ts_val).strip() in ["", "-", "None", "nan"]: return "-"
                try:
                    dt = pd.to_datetime(ts_val)
                    if dt.tzinfo is None: dt = dt.tz_localize('UTC').tz_convert('Asia/Jakarta')
                    else: dt = dt.tz_convert('Asia/Jakarta')
                    return dt.strftime("%H:%M:%S")
                except Exception:
                    s = str(ts_val)
                    return s[11:19] if len(s) >= 19 else s

            def get_instock_diff_minutes(r):
                ts = r.get("disappeared_at") or r.get("created_at")
                if not ts or str(ts).strip() in ["", "-", "None", "nan"]: return 999999.0
                try:
                    dt = pd.to_datetime(ts)
                    if dt.tzinfo is None: dt = dt.tz_localize('UTC').tz_convert('Asia/Jakarta')
                    else: dt = dt.tz_convert('Asia/Jakarta')
                    return max(0.0, (now_jakarta - dt).total_seconds() / 60.0)
                except Exception: return 999999.0

            need_setup_raw = []
            done_setup_raw = []
            for x in all_data:
                st = str(x.get("status", x.get("waiting_status", ""))).strip().upper()
                if "DONE" in st:
                    done_setup_raw.append(x)
                else:
                    need_setup_raw.append(x)

            done_ids = set(str(d.get("id")) for d in done_setup_raw if d.get("id"))
            filter_waktu_mode = self.iv_filter_waktu() if hasattr(self, "iv_filter_waktu") else "BARUSAN_5"

            valid_need_setup = []
            for r in need_setup_raw:
                r_id = str(r.get("id"))
                if r.get("setup_done_at") or (r_id and r_id in done_ids):
                    continue

                raw_bin = str(r.get("bin_code", r.get("bin", "-"))).replace("[", "").replace("]", "").strip().upper()
                bin_awal = raw_bin if raw_bin not in ["WAITING OFFLINE", "-", ""] else "STAGING INBOUND"

                if "TOKO" in bin_awal:
                    continue

                diff_mins = get_instock_diff_minutes(r)
                if filter_waktu_mode == "BARUSAN_5" and diff_mins > 5.0: continue
                elif filter_waktu_mode == "BARUSAN_15" and diff_mins > 15.0: continue
                elif filter_waktu_mode == "BARUSAN_30" and diff_mins > 30.0: continue

                valid_need_setup.append(r)

            self.iv_tab1_pending.set(valid_need_setup)
            self.iv_tab3_scanned.set([])
            self.iv_done_data.set(done_setup_raw)

            self._refresh_iv_dataframes_from_lists()

            # Generate Tab 2 (Done Setup)
            done_records = []
            for r in done_setup_raw:
                q_done = safe_int(r.get("qty", 1), 1)
                done_time = format_to_wib_time(r.get("setup_done_at"))
                dis_time = format_to_wib_time(r.get("disappeared_at"))
                sku_clean = str(r.get("barcode_sku") or r.get("sku") or r.get("SKU") or "-").split('.')[0].strip().upper()

                done_records.append({
                    "JAM REQUEST": dis_time,
                    "JAM MUTASI SELESAI": done_time,
                    "SKU": sku_clean,
                    "NAMA ARTIKEL": str(r.get("article_name", "-")),
                    "BIN AWAL": str(r.get("bin_code", r.get("bin", "-"))).replace("[", "").replace("]", "").strip().upper(),
                    "BIN TUJUAN": "GL1-INSTOCK",
                    "QUANTITY": q_done,
                    "STATUS": "✅ TERVERIFIKASI JEZPRO"
                })

            df_done = pd.DataFrame(done_records)
            tot_done = sum(safe_int(x.get("qty", 1), 1) for x in done_setup_raw)
            self.iv_total_done_qty.set(tot_done)
            self._raw_df_iv_done = df_done
            self.df_iv_done_headers.set(df_done.columns.tolist() if not df_done.empty else [])
            self.df_iv_done_rows.set(df_done.fillna("").astype(str).values.tolist() if not df_done.empty else [])

            self.iv_processed.set(True)
            return True, f"Sinkronisasi berhasil! ({len(valid_need_setup)} Butuh Setup, {len(done_setup_raw)} Selesai)"
        except Exception as e:
            print("Error load_instock_daily_from_supabase:", e)
            self.iv_processed.set(True)
            return False, f"Gagal memuat data: {e}"

    def _refresh_iv_dataframes_from_lists(self):
        """Helper merefresh tabel Tab 1 dan Tab 3 secara akurat"""
        pending = self.iv_tab1_pending()
        scanned = self.iv_tab3_scanned()
        
        now_jakarta = pd.Timestamp.now(tz='Asia/Jakarta')
        
        def get_instock_diff_minutes(r):
            ts = r.get("disappeared_at") or r.get("created_at")
            if not ts or str(ts).strip() in ["", "-", "None", "nan"]: return 999999.0
            try:
                dt = pd.to_datetime(ts)
                if dt.tzinfo is None: dt = dt.tz_localize('UTC').tz_convert('Asia/Jakarta')
                else: dt = dt.tz_convert('Asia/Jakarta')
                return max(0.0, (now_jakarta - dt).total_seconds() / 60.0)
            except Exception: return 999999.0

        # 1. Refresh Tab 1 (Pending)
        transit_records = []
        for r in pending:
            raw_bin = str(r.get("bin_code", r.get("bin", "-"))).replace("[", "").replace("]", "").strip().upper()
            bin_awal = raw_bin if raw_bin not in ["WAITING OFFLINE", "-", ""] else "STAGING INBOUND"
            q = safe_int(r.get("qty", 1), 1)
            sku_clean = str(r.get("barcode_sku") or r.get("sku") or r.get("SKU") or "-").split('.')[0].strip().upper()
            
            diff_mins = get_instock_diff_minutes(r)
            if diff_mins < 1.0: aging_badge = "🔥 Baru Saja (< 1m)"
            elif diff_mins <= 5.0: aging_badge = f"🔥 {int(diff_mins)}m lalu"
            elif diff_mins <= 15.0: aging_badge = f"🟢 {int(diff_mins)}m lalu"
            else: aging_badge = f"⚡ {int(diff_mins)}m lalu"

            transit_records.append({
                "STATUS INSTOCK": aging_badge,
                "JAM HILANG": str(r.get("disappeared_at", "-"))[11:19],
                "BIN AWAL": bin_awal,
                "BIN TUJUAN": "STAGING INSTOCK",
                "SKU": sku_clean,
                "NAMA ARTIKEL": str(r.get("article_name", "-")),
                "QUANTITY": q,
                "NOTES": "TRANSIT INSTOCK"
            })
        
        df_setup = pd.DataFrame(transit_records)
        self._raw_df_iv_setup = df_setup
        self.df_iv_setup_headers.set(df_setup.columns.tolist() if not df_setup.empty else [])
        self.df_iv_setup_rows.set(df_setup.fillna("").astype(str).values.tolist() if not df_setup.empty else [])

        # 2. Refresh Tab 3 (Mutasi - Hanya item yang sudah di-scan/dipindah)
        mutasi_records = []
        for r in scanned:
            raw_bin = str(r.get("bin_code", r.get("bin", "-"))).replace("[", "").replace("]", "").strip().upper()
            bin_awal = raw_bin if raw_bin not in ["WAITING OFFLINE", "-", ""] else "STAGING INBOUND"
            q = safe_int(r.get("qty", 1), 1)
            sku_clean = str(r.get("barcode_sku") or r.get("sku") or r.get("SKU") or "-").split('.')[0].strip().upper()
            
            mutasi_records.append({
                "BIN AWAL": bin_awal,
                "BIN TUJUAN": "STAGING INSTOCK",
                "SKU": sku_clean,
                "QUANTITY": q,
                "NOTES": "MUTASI INSTOCK"
            })
            
        df_mutasi = pd.DataFrame(mutasi_records)
        self._raw_df_iv_mutasi = df_mutasi
        self.df_iv_mutasi_headers.set(df_mutasi.columns.tolist() if not df_mutasi.empty else [])
        self.df_iv_mutasi_rows.set(df_mutasi.fillna("").astype(str).values.tolist() if not df_mutasi.empty else [])
        
        tot_need = sum(safe_int(x.get("qty", 1), 1) for x in pending)
        self.iv_total_allocated_qty.set(tot_need)

    def move_instock_sku_to_mutasi(self, sku_input: str):
        """Memindahkan item dari Tab 1 ke Tab 3 berdasarkan SKU/Barcode yang di-input atau di-scan"""
        clean_input = str(sku_input).split('.')[0].strip().upper()
        pending = list(self.iv_tab1_pending())
        scanned = list(self.iv_tab3_scanned())
        
        target_idx = -1
        for idx, it in enumerate(pending):
            raw_s = it.get("barcode_sku") or it.get("sku") or it.get("SKU") or it.get("barcode") or it.get("BARCODE") or it.get("item_code") or ""
            s_item = str(raw_s).split('.')[0].strip().upper()
            
            if s_item == clean_input or (s_item.lstrip('0') and s_item.lstrip('0') == clean_input.lstrip('0')):
                target_idx = idx
                break
        
        if target_idx != -1:
            moved_item = pending.pop(target_idx)
            scanned.append(moved_item)
            
            self.iv_tab1_pending.set(pending)
            self.iv_tab3_scanned.set(scanned)
            
            self._refresh_iv_dataframes_from_lists()
            return True, f"SKU {clean_input} berhasil dipindahkan ke Tab 3!"
        else:
            return False, "Item tidak ada di list!"
        
        def get_instock_diff_minutes(r):
            ts = r.get("disappeared_at") or r.get("created_at")
            if not ts or str(ts).strip() in ["", "-", "None", "nan"]: return 999999.0
            try:
                dt = pd.to_datetime(ts)
                if dt.tzinfo is None: dt = dt.tz_localize('UTC').tz_convert('Asia/Jakarta')
                else: dt = dt.tz_convert('Asia/Jakarta')
                return max(0.0, (now_jakarta - dt).total_seconds() / 60.0)
            except Exception: return 999999.0

        # 1. Refresh Tab 1 (Pending)
        transit_records = []
        for r in pending:
            raw_bin = str(r.get("bin_code", "-")).replace("[", "").replace("]", "").strip().upper()
            bin_awal = raw_bin if raw_bin not in ["WAITING OFFLINE", "-", ""] else "STAGING INBOUND"
            q = safe_int(r.get("qty", 1), 1)
            sku_clean = str(r.get("barcode_sku") or r.get("sku") or r.get("SKU") or "-").split('.')[0].strip().upper()
            
            diff_mins = get_instock_diff_minutes(r)
            if diff_mins < 1.0: aging_badge = "🔥 Baru Saja (< 1m)"
            elif diff_mins <= 5.0: aging_badge = f"🔥 {int(diff_mins)}m lalu"
            elif diff_mins <= 15.0: aging_badge = f"🟢 {int(diff_mins)}m lalu"
            else: aging_badge = f"⚡ {int(diff_mins)}m lalu"

            transit_records.append({
                "STATUS INSTOCK": aging_badge,
                "JAM HILANG": str(r.get("disappeared_at", "-"))[11:19],
                "BIN AWAL": bin_awal,
                "BIN TUJUAN": "STAGING INSTOCK",
                "SKU": sku_clean,
                "NAMA ARTIKEL": str(r.get("article_name", "-")),
                "QUANTITY": q,
                "NOTES": "TRANSIT INSTOCK"
            })
        
        df_setup = pd.DataFrame(transit_records)
        self._raw_df_iv_setup = df_setup
        self.df_iv_setup_headers.set(df_setup.columns.tolist() if not df_setup.empty else [])
        self.df_iv_setup_rows.set(df_setup.fillna("").astype(str).values.tolist() if not df_setup.empty else [])

        # 2. Refresh Tab 3 (Mutasi - Hanya item yang sudah di-scan/dipindah)
        mutasi_records = []
        for r in scanned:
            raw_bin = str(r.get("bin_code", "-")).replace("[", "").replace("]", "").strip().upper()
            bin_awal = raw_bin if raw_bin not in ["WAITING OFFLINE", "-", ""] else "STAGING INBOUND"
            q = safe_int(r.get("qty", 1), 1)
            sku_clean = str(r.get("barcode_sku") or r.get("sku") or r.get("SKU") or "-").split('.')[0].strip().upper()
            
            mutasi_records.append({
                "BIN AWAL": bin_awal,
                "BIN TUJUAN": "STAGING INSTOCK",
                "SKU": sku_clean,
                "QUANTITY": q,
                "NOTES": "MUTASI INSTOCK"
            })
            
        df_mutasi = pd.DataFrame(mutasi_records)
        self._raw_df_iv_mutasi = df_mutasi
        self.df_iv_mutasi_headers.set(df_mutasi.columns.tolist() if not df_mutasi.empty else [])
        self.df_iv_mutasi_rows.set(df_mutasi.fillna("").astype(str).values.tolist() if not df_mutasi.empty else [])
        
        tot_need = sum(safe_int(x.get("qty", 1), 1) for x in pending)
        self.iv_total_allocated_qty.set(tot_need)

    def process_refill_shelving(self, file_info):
        try:
            if not file_info:
                return False, "File Stock wajib diupload!"

            df = load_data_from_info(file_info)
            if df.empty:
                return False, "File yang diupload kosong!"

            df.columns = [str(c).strip().upper() for c in df.columns]

            def get_flexible_col(exact_names, fallback_kws, default_idx):
                for name in exact_names:
                    if name.upper() in df.columns:
                        return df[name.upper()]
                for kw in fallback_kws:
                    for col in df.columns:
                        if kw.upper() in col:
                            return df[col]
                if df.shape[1] > default_idx:
                    return df.iloc[:, default_idx]
                return df.iloc[:, 0]

            col_b = get_flexible_col(['BIN', 'LOKASI', 'RAK', 'BIN_CODE'], ['BIN', 'LOKASI'], 1 if df.shape[1] > 1 else 0)
            col_s = get_flexible_col(['SKU', 'BARCODE', 'ITEM CODE', 'BARCODE_SKU'], ['SKU', 'BARCODE'], 2 if df.shape[1] > 2 else 0)
            col_e = get_flexible_col(['ITEM NAME', 'ITEM_NAME', 'ARTIKEL', 'DESCRIPTION', 'NAMA BARANG'], ['ITEM', 'NAMA', 'ARTIKEL'], 4 if df.shape[1] > 4 else 0)
            col_j = get_flexible_col(['QTY SYSTEM', 'QTY_SYSTEM', 'QTY', 'QUANTITY', 'STOK'], ['QTY', 'STOK', 'QUANTITY'], 9 if df.shape[1] > 9 else (df.shape[1]-1))

            df_clean = pd.DataFrame({
                'BIN': pd.Series(col_b).fillna('').astype(str).str.strip().str.upper(),
                'SKU': pd.Series(col_s).fillna('').astype(str).str.split('.').str[0].str.strip().str.upper(),
                'ITEM_NAME': pd.Series(col_e).fillna('-').astype(str).str.strip(),
                'QTY_NUM': pd.to_numeric(pd.Series(col_j), errors='coerce').fillna(0).astype(int)
            })

            df_clean = df_clean[(df_clean['SKU'] != '') & (df_clean['SKU'] != 'NAN') & (df_clean['BIN'] != '')].copy()

            if df_clean.empty:
                return False, "Tidak ada data valid yang dapat diproses dari file tersebut."

            # Deteksi BIN yang mengandung kata 'KL' (Koli / Reserve)
            df_clean['IS_KL'] = df_clean['BIN'].str.contains('KL', na=False, case=False)

            # 🌟 AMBIL SEMUA SKU UNIK YANG ADA DI KOLI (KL DENGAN QTY > 0)
            kl_skus_df = df_clean[df_clean['IS_KL'] & (df_clean['QTY_NUM'] > 0)]
            unique_kl_skus = kl_skus_df['SKU'].unique()
            total_kl_count = len(unique_kl_skus)

            refill_records = []
            sku_needing_refill = set()

            for sku, group in df_clean.groupby('SKU'):
                item_name = group['ITEM_NAME'].iloc[0]
                
                kl_group = group[group['IS_KL']].copy()
                shelving_group = group[~group['IS_KL']].copy()

                total_kl_sku_qty = int(kl_group['QTY_NUM'].sum())
                total_shelving_qty_sku = int(shelving_group['QTY_NUM'].sum())

                # Kondisi: Shelving qty 0 atau 1-3, dan total stock di KL > 0 (Perlu Refill)
                if (total_shelving_qty_sku == 0 or (1 <= total_shelving_qty_sku <= 3)) and total_kl_sku_qty > 0:
                    sku_needing_refill.add(sku)
                    target_pick = max(1, int(round(total_kl_sku_qty * 0.8)))
                    remaining_need = target_pick

                    kl_sorted = kl_group.sort_values(by='QTY_NUM', ascending=False)

                    for _, kl_row in kl_sorted.iterrows():
                        if remaining_need <= 0:
                            break
                        bin_ambil = kl_row['BIN']
                        bin_qty = int(kl_row['QTY_NUM'])
                        if bin_qty <= 0:
                            continue

                        take = min(remaining_need, bin_qty)
                        refill_records.append({
                            "BIN AMBIL": bin_ambil,
                            "SKU": sku,
                            "ITEM NAME": item_name,
                            "QTY SHELVING": total_shelving_qty_sku,
                            "QTY PICK": take
                        })
                        remaining_need -= take

        # 🌟 HITUNG PERSENTASE (116 / 144 = 80.6% alias 81%)
            if total_kl_count > 0:
                missing_count = len([s for s in unique_kl_skus if s in sku_needing_refill])
                val_pct = (missing_count / total_kl_count) * 100.0   # 👈 INI YANG MENGHASILKAN 80.6% / 81%!
            else:
                val_pct = 0.0

            df_res = pd.DataFrame(refill_records) if refill_records else pd.DataFrame(columns=["BIN AMBIL", "SKU", "ITEM NAME", "QTY SHELVING", "QTY PICK"])

            unique_sku_refill = len(sku_needing_refill)
            total_pick_val = int(df_res['QTY PICK'].sum()) if not df_res.empty else 0

            # Set State
            self.rs_total_sku.set(unique_sku_refill)
            self.rs_total_pick.set(total_pick_val)
            self.rs_shelving_pct.set(val_pct)  # 🌟 Masukkan val_pct (Hasilnya pasti 80.6% / 81%) # 🌟 Masukkan nilai persentase on shelving  # 🌟 Pastikan variabel ini yang dimasukkan (80.6%)

            self._raw_df_rs = df_res.copy()
            self.df_rs_headers.set(df_res.columns.tolist() if not df_res.empty else [])
            self.df_rs_rows.set(df_res.fillna("").astype(str).values.tolist() if not df_res.empty else [])
            self.rs_processed.set(True)

            return True, f"Refill Shelving Berhasil Dihitung! Ditemukan {len(df_res)} baris instruksi ambil."
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Gagal memproses Refill Shelving: {e}"

    def _sync_filtered_target_view(self):
        """Menyaring target bulan terpilih ke target_items_list sesuai mode (WEEKLY / MONTHLY) & week."""
        all_targets = self.target_all_month_items() or []
        all_daily = self.target_all_month_daily_map() or {}
        mode = self.target_mode()
        week = self.target_week()

        if mode == "MONTHLY":
            filtered = [
                t for t in all_targets
                if str(t.get("target_week", "")).strip().upper() == "MONTHLY"
            ]
        else:
            weekly_only = [
                t for t in all_targets
                if str(t.get("target_week", "")).strip().upper() != "MONTHLY"
            ]
            if week == "ALL WEEK":
                week_order = {"WEEK 1": 1, "WEEK 2": 2, "WEEK 3": 3, "WEEK 4": 4, "WEEK 5": 5}
                filtered = sorted(
                    weekly_only,
                    key=lambda x: (
                        week_order.get(str(x.get("target_week", "")).strip().upper(), 99),
                        safe_int(x.get("id"), 0)
                    )
                )
            else:
                filtered = [
                    t for t in weekly_only
                    if str(t.get("target_week", "")).strip().upper() == week.upper()
                ]

        self.target_items_list.set(filtered)
        self.target_daily_map.set(all_daily)

    def load_targets_data(self):
        """Memuat SELURUH target (Weekly Week 1-5 & Pure Monthly) untuk Divisi + Bulan + Tahun terpilih."""
        try:
            client = get_supabase()
            divisi = self.target_divisi()
            month = self.target_month()
            year = safe_int(self.target_year(), 2026)

            if not client:
                return False, "Koneksi Supabase gagal!"

            # 1. Tarik seluruh master target untuk divisi, bulan, dan tahun terpilih
            res_t = client.table("warehouse_targets").select("*") \
                          .eq("sub_divisi", divisi) \
                          .eq("target_month", month) \
                          .eq("target_year", year) \
                          .order("id", desc=False).execute()

            all_targets = res_t.data if res_t and res_t.data else []
            self.target_all_month_items.set(all_targets)

            # 2. Tarik seluruh progress harian/bulanan untuk target-target tersebut
            if all_targets:
                target_ids = [t["id"] for t in all_targets]
                daily_rows = []
                for i in range(0, len(target_ids), 50):
                    chunk_ids = target_ids[i:i + 50]
                    res_p = client.table("warehouse_target_daily_progress").select("*") \
                                  .in_("target_id", chunk_ids).execute()
                    if res_p and res_p.data:
                        daily_rows.extend(res_p.data)

                d_map = {}
                for r in daily_rows:
                    key = f"{r['target_id']}_{r['day_num']}"
                    d_map[key] = {
                        "achievement": r.get("achievement_pct", 0),
                        "note": r.get("note", ""),
                        "deadline": r.get("deadline_days", "-"),
                        "justifikasi": r.get("justifikasi_status", "-")
                    }
                self.target_all_month_daily_map.set(d_map)
            else:
                self.target_all_month_daily_map.set({})

            self._sync_filtered_target_view()
            return True, f"Berhasil memuat {len(all_targets)} target bulan {month} {year} ({len(self.target_items_list())} tampil sesuai filter)."
        except Exception as e:
            print("Gagal load target:", e)
            return False, str(e)

    def add_target_item(self, target_text: str, explicit_week: str = None):
        """Menambahkan target baru (WEEKLY ke Week 1-5, atau MONTHLY murni)."""
        if not str(target_text).strip():
            return False, "Isi target tidak boleh kosong!"

        try:
            mode = self.target_mode()
            if mode == "MONTHLY":
                save_week = "MONTHLY"
            else:
                cand_w = str(explicit_week or self.target_week()).strip()
                if cand_w.upper() in ["", "ALL WEEK", "MONTHLY"]:
                    cand_w = "Week 1"
                save_week = cand_w

            client = get_supabase()
            payload = {
                "sub_divisi": self.target_divisi(),
                "target_week": save_week,
                "target_month": self.target_month(),
                "target_year": safe_int(self.target_year(), 2026),
                "target_text": str(target_text).strip()
            }
            if client:
                client.table("warehouse_targets").insert(payload).execute()
            self.load_targets_data()
            return True, f"✅ Target ({save_week}) berhasil ditambahkan!"
        except Exception as e:
            return False, f"Gagal menambahkan target: {e}"

    def delete_target_item(self, target_id: int):
        """Menghapus target dari Tab 1."""
        try:
            client = get_supabase()
            if client:
                client.table("warehouse_targets").delete().eq("id", target_id).execute()
            self.load_targets_data()
            return True, "🗑️ Target berhasil dihapus!"
        except Exception as e:
            return False, f"Gagal menghapus target: {e}"

    def save_target_daily_progress(self, progress_payload: list):
        """Menyimpan progress (Day 1-7 untuk Weekly, Day 1 untuk Pure Monthly)."""
        try:
            client = get_supabase()
            if not client:
                return False, "Koneksi Supabase gagal!"

            if not progress_payload:
                return True, "Tidak ada data progress yang dikirim."

            target_ids = list(set([
                safe_int(r.get("target_id"))
                for r in progress_payload
                if r.get("target_id") is not None
            ]))

            existing_rows_map = {}
            if target_ids:
                for i in range(0, len(target_ids), 50):
                    chunk = target_ids[i:i + 50]
                    try:
                        res_existing = client.table("warehouse_target_daily_progress").select("*").in_("target_id", chunk).execute()
                    except Exception:
                        res_existing = client.table("warehouse_target_daily_progress").select("*").in_("target_id", [str(x) for x in chunk]).execute()

                    if res_existing and hasattr(res_existing, 'data') and res_existing.data:
                        for row in res_existing.data:
                            t_id = safe_int(row.get("target_id"))
                            d_num = safe_int(row.get("day_num"))
                            existing_rows_map[(t_id, d_num)] = row.get("id")

            for item in progress_payload:
                t_id = safe_int(item.get("target_id"))
                d_num = safe_int(item.get("day_num"))
                key = (t_id, d_num)

                row_payload = {
                    "target_id": t_id,
                    "day_num": d_num,
                    "achievement_pct": safe_int(item.get("achievement_pct", 0)),
                    "note": str(item.get("note", "")),
                    "deadline_days": str(item.get("deadline_days", "-")),
                    "justifikasi_status": str(item.get("justifikasi_status", "-"))
                }

                if key in existing_rows_map:
                    db_id = existing_rows_map[key]
                    try:
                        client.table("warehouse_target_daily_progress").update(row_payload).eq("id", db_id).execute()
                    except Exception:
                        client.table("warehouse_target_daily_progress").update(row_payload).in_("id", [db_id]).execute()
                else:
                    client.table("warehouse_target_daily_progress").insert(row_payload).execute()

            self.load_targets_data()
            return True, "✅ Progress pencapaian berhasil disimpan!"
        except Exception as e:
            return False, f"Gagal menyimpan progress: {e}"

    def _calc_weekly_targets_score(self, targets_list: list, daily_map: dict) -> dict:
        """Kalkulasi skor sekumpulan target Weekly (Day 1 s/d Day 7; default belum diisi = 0%)."""
        total_targets = len(targets_list)
        if total_targets == 0:
            return {
                "total_targets": 0,
                "avg_achievement_pct": 0.0,
                "confirmed_count": 0,
                "unconfirmed_count": 0,
                "total_potongan_pct": 0.0
            }

        confirmed_count = 0
        unconfirmed_count = 0
        total_effective_pct = 0.0
        total_days = total_targets * 7

        for t in targets_list:
            t_id = t["id"]
            for d in range(1, 8):
                key = f"{t_id}_{d}"
                entry = daily_map.get(key, {})

                raw_achieve = entry.get("achievement")
                achieve = safe_int(raw_achieve, 0) if raw_achieve is not None else 0
                just = str(entry.get("justifikasi", "-")).strip().upper()

                is_unconf = ("UNCONFIRMED" in just)
                is_conf = ("CONFIRMED" in just and not is_unconf)

                if is_conf and achieve < 100:
                    confirmed_count += 1
                    effective = 100.0
                elif is_unconf and achieve < 100:
                    unconfirmed_count += 1
                    effective = float(achieve)
                else:
                    effective = float(achieve)

                total_effective_pct += effective

        final_score = round(total_effective_pct / total_days, 1) if total_days > 0 else 0.0
        return {
            "total_targets": total_targets,
            "avg_achievement_pct": final_score,
            "confirmed_count": confirmed_count,
            "unconfirmed_count": unconfirmed_count,
            "total_potongan_pct": round(100.0 - final_score, 1)
        }

    def _calc_monthly_targets_score(self, targets_list: list, daily_map: dict) -> dict:
        """Kalkulasi skor sekumpulan target Pure Monthly (day_num = 1)."""
        total_targets = len(targets_list)
        if total_targets == 0:
            return {
                "total_targets": 0,
                "avg_achievement_pct": 0.0,
                "confirmed_count": 0,
                "unconfirmed_count": 0,
                "total_potongan_pct": 0.0
            }

        confirmed_count = 0
        unconfirmed_count = 0
        total_effective_pct = 0.0

        for t in targets_list:
            t_id = t["id"]
            key = f"{t_id}_1"
            entry = daily_map.get(key, {})

            raw_achieve = entry.get("achievement")
            achieve = safe_int(raw_achieve, 0) if raw_achieve is not None else 0
            just = str(entry.get("justifikasi", "-")).strip().upper()

            is_unconf = ("UNCONFIRMED" in just)
            is_conf = ("CONFIRMED" in just and not is_unconf)

            if is_conf and achieve < 100:
                confirmed_count += 1
                effective = 100.0
            elif is_unconf and achieve < 100:
                unconfirmed_count += 1
                effective = float(achieve)
            else:
                effective = float(achieve)

            total_effective_pct += effective

        final_score = round(total_effective_pct / total_targets, 1) if total_targets > 0 else 0.0
        return {
            "total_targets": total_targets,
            "avg_achievement_pct": final_score,
            "confirmed_count": confirmed_count,
            "unconfirmed_count": unconfirmed_count,
            "total_potongan_pct": round(100.0 - final_score, 1)
        }

    def get_target_metrics_summary(self):
        """
        Menghasilkan ringkasan lengkap:
        - active: metrik sesuai filter aktif saat ini
        - per_week: metrik masing-masing Week 1 s/d Week 5 (untuk tampilan ALL WEEK)
        - all_week_accumulated: akumulasi bulanan dari seluruh target Weekly
        - pure_monthly: metrik murni dari target set MONTHLY
        """
        all_targets = self.target_all_month_items() or []
        daily_map = self.target_all_month_daily_map() or {}
        active_targets = self.target_items_list() or []
        mode = self.target_mode()

        if mode == "MONTHLY":
            active_m = self._calc_monthly_targets_score(active_targets, daily_map)
        else:
            active_m = self._calc_weekly_targets_score(active_targets, daily_map)

        weeks = ["Week 1", "Week 2", "Week 3", "Week 4", "Week 5"]
        per_week = {}
        all_weekly_targets = []
        active_week_scores = []

        for w in weeks:
            w_targets = [
                t for t in all_targets
                if str(t.get("target_week", "")).strip().upper() == w.upper()
            ]
            m_w = self._calc_weekly_targets_score(w_targets, daily_map)
            per_week[w] = m_w
            if m_w["total_targets"] > 0:
                all_weekly_targets.extend(w_targets)
                active_week_scores.append(m_w["avg_achievement_pct"])

        # Fallback bila ada target lama dengan label week di luar Week 1..5 / MONTHLY
        other_weekly = [
            t for t in all_targets
            if str(t.get("target_week", "")).strip().upper() not in [w.upper() for w in weeks] + ["MONTHLY"]
        ]
        all_weekly_targets.extend(other_weekly)

        all_week_acc = self._calc_weekly_targets_score(all_weekly_targets, daily_map)
        all_week_acc["active_weeks_count"] = len(active_week_scores)
        all_week_acc["avg_active_weeks_pct"] = (
            round(sum(active_week_scores) / len(active_week_scores), 1)
            if active_week_scores else 0.0
        )

        pure_monthly_targets = [
            t for t in all_targets
            if str(t.get("target_week", "")).strip().upper() == "MONTHLY"
        ]
        pure_monthly_m = self._calc_monthly_targets_score(pure_monthly_targets, daily_map)

        return {
            **active_m,
            "active": active_m,
            "per_week": per_week,
            "all_week_accumulated": all_week_acc,
            "pure_monthly": pure_monthly_m,
            "pure_monthly_targets": pure_monthly_targets,
            "all_weekly_targets": all_weekly_targets
        }


    # ==========================================================================
    # PENCATAT STATUS RINGAN (INSTAN 0 DETIK, ANTI-ERROR ARGUMEN)
    # ==========================================================================
    def update_cca_master_file(self, step_name: str, sheet_count: int = 0):
        """Memperbarui status sheet Cycle Count secara instan (0 detik di RAM)."""
        if sheet_count <= 0:
            # Otomatis hitung berapa sheet yang sudah ada datanya
            sheets = [
                self._raw_df_cca_scan, self._raw_df_cca_stock, self._raw_df_cca_real_plus,
                self._raw_df_cca_sys_plus, self._raw_df_cca_alloc, self._raw_df_cca_setup_real,
                self._raw_df_cca_rec_real, self._raw_df_cca_rec_sys, self._raw_df_cca_adj4,
                self._raw_df_cca_karantina, self._raw_df_cca_check5, self._raw_df_cca_miss_loc,
                self._raw_df_cca_sum_miss
            ]
            sheet_count = sum(1 for df in sheets if df is not None and isinstance(df, pd.DataFrame) and not df.empty)

        self.cca_saved_sheets_count.set(sheet_count)
        self.cca_report_ready.set(True)
        self.cca_report_status.set(f"✅ Data {step_name} siap ({sheet_count} Sheet siap dirangkum).")

    def update_so_master_file(self, step_name: str, sheet_count: int = 0):
        """Memperbarui status sheet Stock Opname secara instan (0 detik di RAM)."""
        if sheet_count <= 0:
            # Otomatis hitung berapa sheet yang sudah ada datanya
            sheets = [
                self._raw_df_so_scan, self._raw_df_so_stock, self._raw_df_so_real_plus,
                self._raw_df_so_sys_plus, self._raw_df_so_setup_real, self._raw_df_so_rec_real,
                self._raw_df_so_rec_sys, self._raw_df_so_mult, self._raw_df_so_sing,
                self._raw_df_so_res4, self._raw_df_so_karantina, self._raw_df_so_miss_loc,
                self._raw_df_so_sum_miss, self._raw_df_so_adj_detail, self._raw_df_so_adj_sum
            ]
            sheet_count = sum(1 for df in sheets if df is not None and isinstance(df, pd.DataFrame) and not df.empty)

        self.so_saved_sheets_count.set(sheet_count)
        self.so_report_ready.set(True)
        self.so_report_status.set(f"✅ Data {step_name} siap ({sheet_count} Sheet siap dirangkum).")


    # ==========================================================================
    # LOGIKA FDR CONTROLLER (SKEMA BARU: WAITING_ONLINE + DONE_ONLINE)
    # ==========================================================================
    def _get_fdr_workbook_xlsx(self, force_refresh: bool = True):
        sheet_id = self.fdr_spreadsheet_id
        xlsx_bytes = None
        if (not force_refresh) and self._fdr_gsheet_xlsx_bytes and (time.time() - self._fdr_gsheet_last_fetch < 120):
            xlsx_bytes = self._fdr_gsheet_xlsx_bytes
        else:
            try:
                xlsx_bytes = self._download_gsheet_xlsx(sheet_id)
                if xlsx_bytes:
                    self._fdr_gsheet_xlsx_bytes = xlsx_bytes
                    self._fdr_gsheet_last_fetch = time.time()
            except Exception as e_dl:
                print("FDR XLSX GSheet download error:", e_dl)
                xlsx_bytes = None

        if not xlsx_bytes:
            return None
        return pd.ExcelFile(io.BytesIO(xlsx_bytes), engine="openpyxl")

    async def load_fdr_from_gsheet_async(self, force_refresh: bool = True):
        """
        Menarik sheet WAITING_ONLINE & DONE_ONLINE dari Google Spreadsheet
        13nR0RKwpzOx30Luh2NfFmdYraaFyEqdU-TAyk8igtiU, lalu menggabungkan data
        secara UNIQUE berdasarkan ORDER_NUMBER.
        """
        try:
            import re
            import sys

            is_browser = (sys.platform == "emscripten")
            xl = None
            gid_map = {}

            if not is_browser:
                gid_map = self._fetch_cs_gid_map_sync(self.fdr_spreadsheet_id)
                if not gid_map:
                    xl = self._get_fdr_workbook_xlsx(force_refresh=force_refresh)

            async def fetch_tab(tab_name: str) -> pd.DataFrame:
                if is_browser:
                    df_t, _ = await self._fetch_cs_tab_browser(self.fdr_spreadsheet_id, tab_name, is_log_tab=False)
                    return df_t if df_t is not None else pd.DataFrame()
                return self._read_cs_tab_sync(self.fdr_spreadsheet_id, tab_name, gid_map, xl, is_log_tab=False)

            df_wait = await fetch_tab("WAITING_ONLINE")
            df_done = await fetch_tab("DONE_ONLINE")
            df_log = await fetch_tab("SNAPSHOT_LOG")

            if (df_wait is None or df_wait.empty) and (df_done is None or df_done.empty):
                return False, (
                    f"Gagal membaca tab 'WAITING_ONLINE' dan 'DONE_ONLINE' dari Google Spreadsheet ({self.fdr_spreadsheet_id})! "
                    "Pastikan Share Spreadsheet 'Anyone with the link (Viewer)' aktif dan kedua tab sudah terisi data."
                )

            def prep_df(df_in: pd.DataFrame, src_tab: str) -> pd.DataFrame:
                if df_in is None or df_in.empty:
                    return pd.DataFrame()
                d = df_in.copy()
                d.columns = [str(c).strip().upper() for c in d.columns]
                d["_SRC_TAB"] = src_tab
                d["_SRC_PRIO"] = 1 if src_tab == "DONE_ONLINE" else 2
                return d

            parts = [p for p in [prep_df(df_done, "DONE_ONLINE"), prep_df(df_wait, "WAITING_ONLINE")] if not p.empty]
            df_comb = pd.concat(parts, ignore_index=True)

            def clean_order_val(val) -> str:
                if pd.isna(val) or val is None:
                    return ""
                s = re.sub(r"[\s\u200b\ufeff\xa0]+", "", str(val)).upper()
                if s.endswith(".0") and s[:-2].replace(".", "", 1).isdigit():
                    s = s[:-2]
                if re.match(r"^\d+(\.\d+)?[eE][+\-]?\d+$", s):
                    try:
                        s = str(int(round(float(s))))
                    except Exception:
                        pass
                return "" if s in ("", "NAN", "NONE", "-", "ORDER_NUMBER") else s

            def clean_str_col(series, default="-"):
                s = series.fillna(default).astype(str).str.strip()
                s = s.replace({"": default, "nan": default, "NaN": default, "None": default, "NONE": default})
                return s.str.replace(r"\.0$", "", regex=True)

            def parse_dt_wib_naive(val):
                s = str(val or "").strip()
                if not s or s.upper() in ("NAN", "NONE", "NAT", "-"):
                    return pd.NaT
                if re.match(r"^\d{4}[-/]", s):
                    dt = pd.to_datetime(s, errors="coerce")
                else:
                    dt = pd.to_datetime(s, dayfirst=True, errors="coerce")
                    if pd.isna(dt):
                        dt = pd.to_datetime(s, errors="coerce")
                if pd.notna(dt) and getattr(dt, "tzinfo", None) is not None:
                    dt = dt.tz_convert("Asia/Jakarta").tz_localize(None)
                return dt

            def get_col(df_in: pd.DataFrame, names: list, fallback_idx: int):
                for nm in names:
                    if nm in df_in.columns:
                        return df_in[nm]
                if df_in.shape[1] > fallback_idx:
                    return df_in.iloc[:, fallback_idx]
                return pd.Series("", index=df_in.index)

            df_norm = pd.DataFrame({
                "PLST_ID": pd.to_numeric(get_col(df_comb, ["PLST_ID"], 1), errors="coerce").fillna(0).astype(int),
                "TRANSACTION_ID": pd.to_numeric(get_col(df_comb, ["TRANSACTION_ID"], 2), errors="coerce").fillna(0).astype(int),
                "ORDER_NUMBER": get_col(df_comb, ["ORDER_NUMBER"], 3).apply(clean_order_val),
                "NO_RESI": clean_str_col(get_col(df_comb, ["NO_RESI"], 4), "-"),
                "PLATFORM": clean_str_col(get_col(df_comb, ["PLATFORM"], 5), "-").str.upper(),
                "STORE": clean_str_col(get_col(df_comb, ["STORE"], 6), "-").str.upper(),
                "CABANG_SUMBER": clean_str_col(get_col(df_comb, ["CABANG_SUMBER"], 7), "-").str.upper(),
                "STATUS_TAB": clean_str_col(get_col(df_comb, ["STATUS_TAB"], 8), "-").str.upper(),
                "INTERNAL_STATUS": clean_str_col(get_col(df_comb, ["INTERNAL_STATUS"], 9), "-").str.upper(),
                "JENIS_PESANAN": clean_str_col(get_col(df_comb, ["JENIS_PESANAN"], 10), "-"),
                "SHIPPING_METHOD": clean_str_col(get_col(df_comb, ["SHIPPING_METHOD"], 11), "-"),
                "TOTAL_PICKED": pd.to_numeric(get_col(df_comb, ["TOTAL_PICKED"], 12), errors="coerce").fillna(0).astype(int),
                "PRINT_NOTA": clean_str_col(get_col(df_comb, ["PRINT_NOTA"], 14), "-"),
                "PRINT_RESI": clean_str_col(get_col(df_comb, ["PRINT_RESI"], 15), "-"),
                "ORDER_TIME": clean_str_col(get_col(df_comb, ["ORDER_TIME"], 16), "-"),
                "PICKED_TIME": clean_str_col(get_col(df_comb, ["PICKED_TIME"], 17), "-"),
                "_SRC_TAB": df_comb["_SRC_TAB"],
                "_SRC_PRIO": df_comb["_SRC_PRIO"]
            })

            df_norm = df_norm[df_norm["ORDER_NUMBER"] != ""].copy()
            if df_norm.empty:
                return False, "Tidak ada ORDER_NUMBER yang valid di sheet WAITING_ONLINE maupun DONE_ONLINE."

            df_norm["_dt_order"] = df_norm["ORDER_TIME"].apply(parse_dt_wib_naive)
            df_norm["_dt_picked"] = df_norm["PICKED_TIME"].apply(parse_dt_wib_naive)

            # Gabungkan daftar cabang sumber jika 1 order muncul di >1 cabang query
            cab_agg = df_norm.groupby("ORDER_NUMBER")["CABANG_SUMBER"].apply(
                lambda ser: ", ".join(sorted({x for x in ser if x and x != "-"})) or "-"
            ).to_dict()

            # Deduplikasi UNIQUE berdasarkan ORDER_NUMBER (prioritas DONE_ONLINE jika sudah bergeser)
            df_norm = df_norm.sort_values(
                by=["_SRC_PRIO", "_dt_picked", "PLST_ID"],
                ascending=[True, False, False],
                na_position="last"
            )
            df_unique = df_norm.drop_duplicates(subset=["ORDER_NUMBER"], keep="first").copy().reset_index(drop=True)
            df_unique["CABANG_SUMBER"] = df_unique["ORDER_NUMBER"].map(cab_agg).fillna(df_unique["CABANG_SUMBER"])

            # Ambil waktu sync dari SNAPSHOT_LOG jika ada
            log_sync_str = ""
            if df_log is not None and not df_log.empty:
                df_l = df_log.copy()
                df_l.columns = [str(c).strip().lower() for c in df_l.columns]
                if "updated_at" in df_l.columns:
                    vals_u = [str(x).strip() for x in df_l["updated_at"].tolist() if str(x).strip() not in ("", "nan", "None")]
                    if vals_u:
                        log_sync_str = max(vals_u)

            now_wib_str = (f"{log_sync_str} WIB") if log_sync_str else datetime.now(WIB).strftime("%d-%m-%Y %H:%M:%S WIB")
            self.fdr_last_sync_time.set(now_wib_str)

            raw_wait_cnt = len(df_wait) if df_wait is not None else 0
            raw_done_cnt = len(df_done) if df_done is not None else 0
            self.fdr_gsheet_status_text.set(
                f"Sync: {now_wib_str} • WAITING_ONLINE: {raw_wait_cnt:,} baris | "
                f"DONE_ONLINE: {raw_done_cnt:,} baris ➔ Total Unique Order: {len(df_unique):,}"
            )

            # Isi daftar store untuk dropdown filter
            store_choices = sorted([
                s for s in df_unique["STORE"].unique()
                if s and s not in ("-", "NAN", "NONE")
            ])
            self.fdr_store_list.set(store_choices)
            self._raw_df_fdr_base = df_unique

            self.apply_fdr_filters()
            self.fdr_processed.set(True)

            return True, (
                f"Sync FDR Berhasil! Total Unique Order: {len(df_unique):,} "
                f"(Waiting: {self.fdr_total_order():,} | Done Online: {self.fdr_done_online_cnt():,})"
            )
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Gagal menarik data FDR dari Spreadsheet: {str(e)}"

    @staticmethod
    def _format_fdr_duration(diff_mins: float, is_done: bool = False) -> str:
        """Format durasi persis gaya lama: 'Lewat Xj Ym' / 'Sisa X menit' / 'Sisa Xj Ym'."""
        if diff_mins is None or pd.isna(diff_mins):
            return "-"
        abs_m = int(round(abs(diff_mins)))
        hrs, m_rem = divmod(abs_m, 60)

        if not is_done:
            if diff_mins < 0:
                return f"Lewat {hrs}j {m_rem}m" if hrs > 0 else f"Lewat {m_rem}m"
            elif diff_mins <= 60:
                return f"Sisa {int(diff_mins)} menit"
            else:
                return f"Sisa {hrs}j {m_rem}m"
        else:
            if diff_mins >= 0:
                return f"Lebih Cepat {hrs}j {m_rem}m" if hrs > 0 else f"Lebih Cepat {m_rem}m"
            else:
                return f"Telat {hrs}j {m_rem}m" if hrs > 0 else f"Telat {m_rem}m"

    def apply_fdr_filters(self):
        """
        1) Filter Store saja.
        2) Tab 1: Khusus WAITING_ONLINE urut ORDER_TIME terlama -> terbaru (hilang jika sudah Done Online).
        3) Tab 2: Gabungan WAITING_ONLINE + DONE_ONLINE (keduanya BELUM MANIFEST).
           Jika order sama di keduanya, ambil dari DONE_ONLINE.
           Semua order di Tab 2 dihitung sisa waktu & overdue-nya terhadap jam sekarang (now_wib).
        """
        if self._raw_df_fdr_base is None or self._raw_df_fdr_base.empty:
            return

        df = self._raw_df_fdr_base.copy()

        # 1. Filter Store saja
        sel_store = str(self.fdr_filter_store() or "SEMUA").strip().upper()
        if sel_store != "SEMUA":
            df = df[df["STORE"] == sel_store].copy()

        # 2. Jam batas target manifest (default 23:59 WIB)
        cutoff_str = str(getattr(self, "fdr_manifest_cutoff", "23:59") or "23:59").strip()
        try:
            hh, mm = map(int, cutoff_str.split(":"))
            ss = 59 if (hh == 23 and mm == 59) else 0
        except Exception:
            hh, mm, ss = 23, 59, 59

        now_wib = pd.Timestamp.now(tz="Asia/Jakarta").tz_localize(None)
        today_norm = now_wib.normalize()

        timeline_waiting_records = []
        combined_manifest_records = []

        c_overdue = c_critical = c_warning = c_normal = 0
        c_done = c_waiting = c_due_today = 0

        for _, row in df.iterrows():
            dt_order = row["_dt_order"]
            dt_picked = row["_dt_picked"]
            is_done = (row["_SRC_TAB"] == "DONE_ONLINE")

            # --- ATURAN BATAS MANIFEST ---
            # Masuk 00:00 (24:00 kemarin) s/d 14:00 hari D -> wajib kirim & manifest hari D
            # Masuk > 14:00 s/d 23:59 hari D              -> wajib kirim & manifest hari D + 1
            if pd.notna(dt_order):
                cutoff_14 = dt_order.normalize() + pd.Timedelta(hours=14, minutes=0, seconds=0)
                if dt_order <= cutoff_14:
                    target_day = dt_order.normalize()
                    batch_rule = "Masuk <= 14:00 (Manifest Hari Ini)"
                else:
                    target_day = dt_order.normalize() + pd.Timedelta(days=1)
                    batch_rule = "Masuk > 14:00 (Manifest Besok)"
                target_dt = target_day + pd.Timedelta(hours=hh, minutes=mm, seconds=ss)
                target_str = target_dt.strftime("%Y-%m-%d %H:%M")
            else:
                target_day = pd.NaT
                target_dt = pd.NaT
                batch_rule = "-"
                target_str = "-"

            # --- DURASI PROSES (ORDER -> PICKED) ---
            if pd.notna(dt_order) and pd.notna(dt_picked):
                proc_mins = int(round(max(0.0, (dt_picked - dt_order).total_seconds() / 60.0)))
                p_hrs, p_rem = divmod(proc_mins, 60)
                proc_dur_str = f"{p_hrs}j {p_rem}m" if p_hrs > 0 else f"{p_rem}m"
            else:
                proc_dur_str = "-"

            if is_done:
                c_done += 1
                status_order = "📦 DONE ONLINE (BELUM MANIFEST)"
            else:
                c_waiting += 1
                status_order = "⏳ WAITING ONLINE"

            # --- HITUNG SISA WAKTU & OVERDUE TERHADAP JAM SEKARANG (UNTUK WAITING & DONE ONLINE) ---
            if pd.notna(target_dt):
                diff_mins = (target_dt - now_wib).total_seconds() / 60.0
                durasi_str = self._format_fdr_duration(diff_mins, is_done=False)

                if diff_mins < 0:
                    urgency_rank = 1
                    urgency_label = "🚨 OVERDUE (LEWAT TARGET)"
                    ket_drop = "🚨 OVERDUE - Sudah Lewat Target Manifest!"
                    c_overdue += 1
                else:
                    if pd.notna(target_day) and target_day <= today_norm:
                        c_due_today += 1
                        ket_drop = (
                            "⚡ SIAP DROP & MANIFEST HARI INI"
                            if is_done else
                            "⚡ WAJIB PACKING, MANIFEST & DROP HARI INI"
                        )
                    else:
                        ket_drop = (
                            "📅 SIAP MANIFEST BESOK"
                            if is_done else
                            "📅 JADWAL MANIFEST BESOK"
                        )

                    if diff_mins <= 60:
                        urgency_rank, urgency_label = 2, "🔥 KRITIS (< 1 JAM)"
                        c_critical += 1
                    elif diff_mins <= 180:
                        urgency_rank, urgency_label = 3, "⚠️ MENENGAH (1-3 JAM)"
                        c_warning += 1
                    else:
                        urgency_rank, urgency_label = 4, "🟢 NORMAL (> 3 JAM)"
                        c_normal += 1
            else:
                diff_mins = 999999.0
                durasi_str = "-"
                urgency_rank, urgency_label = 5, "❓ TANGGAL TIDAK VALID"
                ket_drop = "-"

            base_item = {
                "STATUS ORDER": status_order,
                "TINGKAT URGENSI": urgency_label,
                "SISA WAKTU / DURASI": durasi_str,
                "BATAS MANIFEST": target_str,
                "KETERANGAN TARGET": ket_drop,
                "ORDER TIME": row["ORDER_TIME"],
                "ORDER NUMBER": row["ORDER_NUMBER"],
                "NO RESI": row["NO_RESI"],
                "PLATFORM": row["PLATFORM"],
                "STORE": row["STORE"],
                "CABANG SUMBER": row["CABANG_SUMBER"],
                "ATURAN BATAS": batch_rule,
                "PICKED TIME": row["PICKED_TIME"],
                "DURASI PROSES": proc_dur_str,
                "JENIS PESANAN": row["JENIS_PESANAN"],
                "SHIPPING METHOD": row["SHIPPING_METHOD"],
                "PRINT NOTA": row["PRINT_NOTA"],
                "PRINT RESI": row["PRINT_RESI"],
                "_dt_order": dt_order,
                "_diff_mins": diff_mins,
                "_urgency_rank": urgency_rank
            }

            # Tab 2: Gabungan WAITING_ONLINE + DONE_ONLINE (keduanya masuk antrean manifest)
            combined_manifest_records.append(base_item)

            # Tab 1: HANYA WAITING_ONLINE (jika sudah Done Online -> hilang dari list ini)
            if not is_done:
                timeline_waiting_records.append(base_item)

        # --- TAB 1: KHUSUS WAITING ONLINE (TERLAMA -> TERBARU BERDASARKAN ORDER_TIME) ---
        cols_tab1 = [
            "NO", "ORDER TIME","ORDER NUMBER", "NO RESI", "BATAS MANIFEST", "SISA WAKTU / DURASI",
            "TINGKAT URGENSI", 
            "PLATFORM", "STORE", "SHIPPING METHOD"
        ]
        if timeline_waiting_records:
            df_tl = pd.DataFrame(timeline_waiting_records).sort_values(
                by=["_dt_order", "ORDER NUMBER"], ascending=[True, True], na_position="last"
            ).reset_index(drop=True)
            df_tl.insert(0, "NO", range(1, len(df_tl) + 1))
            df_tl = df_tl[cols_tab1]
        else:
            df_tl = pd.DataFrame(columns=cols_tab1)

        # --- TAB 2: GABUNGAN TARGET MANIFEST & OVERDUE (OVERDUE & PALING CEPAT MANIFEST DI ATAS) ---
        cols_tab2 = [
            "NO", "STATUS ORDER", "TINGKAT URGENSI", "SISA WAKTU / DURASI",
            "BATAS MANIFEST", "KETERANGAN TARGET", "ORDER NUMBER", "NO RESI",
            "PLATFORM", "STORE", "ORDER TIME", "PICKED TIME", "DURASI PROSES",
            "CABANG SUMBER", "JENIS PESANAN", "SHIPPING METHOD"
        ]
        if combined_manifest_records:
            df_comb_out = pd.DataFrame(combined_manifest_records).sort_values(
                by=["_urgency_rank", "_diff_mins", "_dt_order"], ascending=[True, True, True], na_position="last"
            ).reset_index(drop=True)
            df_comb_out.insert(0, "NO", range(1, len(df_comb_out) + 1))
            df_comb_out = df_comb_out[cols_tab2]
        else:
            df_comb_out = pd.DataFrame(columns=cols_tab2)

        # Update Reactive State
        self.fdr_total_unique.set(len(df))
        self.fdr_total_order.set(c_waiting)
        self.fdr_done_online_cnt.set(c_done)
        self.fdr_due_today_cnt.set(c_due_today)
        self.fdr_overdue.set(c_overdue)
        self.fdr_critical.set(c_critical)
        self.fdr_warning.set(c_warning)
        self.fdr_normal.set(c_normal)

        self._raw_df_fdr_timeline = df_tl.copy()
        self.df_fdr_timeline_headers.set(df_tl.columns.tolist())
        self.df_fdr_timeline_rows.set(df_tl.fillna("").astype(str).values.tolist() if not df_tl.empty else [])

        self._raw_df_fdr = df_comb_out.copy()
        self.df_fdr_headers.set(df_comb_out.columns.tolist())
        self.df_fdr_rows.set(df_comb_out.fillna("").astype(str).values.tolist() if not df_comb_out.empty else [])

    # ==============================================================================
    # LOGIKA BARU: LOAD UNIQUE BIN DARI SUPABASE (stock_live_cache)
    # ==============================================================================
    def load_bins_from_stock_cache(self, branch_name: str):
        """Mengambil unique BIN dari kolom B (index 1) di stock_live_cache"""
        try:
            client = get_supabase_cache()
            if not client:
                return []

            BRANCH_KEY_MAP = {
                "HUB JAKARTA": "HUB_JAKARTA_LATEST",
                "SEMARANG": "SEMARANG_LATEST",
                "SIDOARJO": "SIDOARJO_LATEST",
                "KEDIRI": "KEDIRI_LATEST",
                "JEMBER": "JEMBER_LATEST",
                "SURABAYA": "SURABAYA_LATEST",
                "MALANG": "MALANG_LATEST"
            }
            cache_id = BRANCH_KEY_MAP.get(branch_name.upper(), f"{branch_name.upper()}_LATEST")
            res = client.table("stock_live_cache").select("stock_data").eq("id", cache_id).execute()
            
            unique_bins = set()
            if res and res.data:
                raw_stock = res.data[0].get("stock_data", [])
                if isinstance(raw_stock, str):
                    raw_stock = json.loads(raw_stock)
                
                for item in raw_stock:
                    if isinstance(item, dict):
                        # Ambil dari Kolom B / Key 'BIN' / 'LOKASI'
                        b_val = str(item.get("BIN", item.get("bin", item.get("lokasi", "")))).strip().upper()
                        if b_val and b_val not in ["NAN", "NONE", "-"]:
                            unique_bins.add(b_val)
                    elif isinstance(item, list) and len(item) > 1:
                        b_val = str(item[1]).strip().upper()
                        if b_val:
                            unique_bins.add(b_val)

            sorted_bins = sorted(list(unique_bins))
            self.cca_available_bins_from_db.set(sorted_bins)
            return sorted_bins
        except Exception as e:
            print("Gagal load BIN dari Supabase:", e)
            return []

    def auto_save_cc_step_to_supabase(self, step_no: int, step_title: str, summary_data: dict):
        """Menyimpan progress eksekusi Cycle Count ke Supabase (Update jika hari & BIN sama)"""
        if self.cca_tujuan() != "ON SCHEDULE CC":
            return

        try:
            client = get_supabase()
            if not client:
                return

            branch = self.cca_branch_selected()
            scanned_bins = getattr(self, "_cca_scanned_bins", [])
            dropdown_bins = list(self.cca_target_bins_schedule())
            all_completed_bins = sorted(list(set(scanned_bins) | set(dropdown_bins)))

            now_wib = datetime.now(WIB)
            today_wib = now_wib.strftime("%Y-%m-%d")

            payload = {
                "branch": branch,
                "step_no": step_no,
                "step_title": step_title,
                "target_bins": all_completed_bins,
                "summary": summary_data,
                "created_at": now_wib.isoformat()
            }

            # Cek apakah hari ini sudah ada record untuk branch + step_no + target_bins yang sama
            existing_id = None
            res_chk = client.table("cycle_count_executions") \
                            .select("id, target_bins, created_at") \
                            .eq("branch", branch) \
                            .eq("step_no", step_no) \
                            .order("created_at", desc=True) \
                            .execute()

            for r in (res_chk.data or []):
                try:
                    dt_r = pd.to_datetime(r.get("created_at", ""))
                    dt_r = dt_r.tz_localize("UTC").tz_convert("Asia/Jakarta") if dt_r.tzinfo is None else dt_r.tz_convert("Asia/Jakarta")
                    if dt_r.strftime("%Y-%m-%d") != today_wib:
                        continue
                except Exception:
                    continue

                tb = r.get("target_bins", [])
                if isinstance(tb, str):
                    try:
                        tb = json.loads(tb)
                    except Exception:
                        tb = []
                if sorted([str(x).strip().upper() for x in tb]) == all_completed_bins:
                    existing_id = r.get("id")
                    break

            if existing_id is not None:
                client.table("cycle_count_executions").update(payload).eq("id", existing_id).execute()
            else:
                client.table("cycle_count_executions").insert(payload).execute()
        except Exception as e:
            print(f"Auto-save step {step_no} error (non-fatal):", e)

    # ==============================================================================
    # LOGIKA BARU: CYCLE COUNT MONITORING (PIN SPV, UPLOAD JADWAL & 16 METRICS)
    # ==============================================================================
    def verify_ccm_spv_pin(self, pin_input: str):
        """Validasi PIN SPV Logistic untuk membuka akses Upload & Hapus Jadwal"""
        entered = str(pin_input or "").strip()
        if not entered:
            return False, "Masukkan PIN SPV Logistic terlebih dahulu!"
        if entered == str(self.CCM_SPV_PIN).strip():
            self.ccm_upload_unlocked.set(True)
            return True, "✅ Akses SPV Logistic terbuka! Silakan upload jadwal Cycle Count."
        return False, "❌ PIN salah! Fitur upload & hapus jadwal hanya untuk SPV Logistic."

    def lock_ccm_spv_upload(self):
        """Mengunci kembali akses Upload Jadwal SPV Logistic"""
        self.ccm_upload_unlocked.set(False)

    def upload_cycle_count_schedule(self, file_info, branch: str, month: str, year: str):
        """Membaca file jadwal format Kalender Matrix maupun Flat Table"""
        try:
            if not self.ccm_upload_unlocked():
                return False, "🔒 Akses terkunci! Masukkan PIN SPV Logistic terlebih dahulu untuk upload jadwal."

            if not str(branch or "").strip() or not str(month or "").strip() or not str(year or "").strip():
                return False, "⚠️ Pilih Cabang, Bulan, dan Tahun terlebih dahulu sebelum upload jadwal!"

            if not file_info:
                return False, "File jadwal wajib diupload!"

            import openpyxl
            import re
            from datetime import date, datetime

            path = file_info[0]["datapath"]
            wb = openpyxl.load_workbook(path, data_only=True)
            ws = wb.active

            records = []
            title_text = f"JADWAL CYCLE COUNT {branch.upper()} {month.upper()} {year}"

            # Helper bersihkan nama BIN
            def clean_bin_text(b_str):
                s = str(b_str).strip()
                s = re.sub(r'^[(\[]|[)\]]$', '', s).strip()
                if s.upper() == "DISPLAY":
                    return "TOKO"
                return s

            MONTH_EN_MAP = {
                "JANUARI": "01", "JANUARY": "01", "JAN": "01",
                "FEBRUARI": "02", "FEBRUARY": "02", "FEB": "02",
                "MARET": "03", "MARCH": "03", "MAR": "03",
                "APRIL": "04", "APR": "04",
                "MEI": "05", "MAY": "05",
                "JUNI": "06", "JUNE": "06", "JUN": "06",
                "JULI": "07", "JULY": "07", "JUL": "07",
                "AGUSTUS": "08", "AUGUST": "08", "AUG": "08",
                "SEPTEMBER": "09", "SEPTEMBER": "09", "SEP": "09",
                "OKTOBER": "10", "OCTOBER": "10", "OCT": "10",
                "NOVEMBER": "11", "NOVEMBER": "11", "NOV": "11",
                "DESEMBER": "12", "DECEMBER": "12", "DEC": "12"
            }
            mo_num = MONTH_EN_MAP.get(month.upper(), "01")

            # Helper ekstraksi tanggal presisi per cell
            def parse_cell_date(cell_val, def_year, def_mo):
                if cell_val is None:
                    return None, None
                # Jika cell bertipe datetime/date asli Excel
                if isinstance(cell_val, (datetime, date)):
                    return cell_val.day, cell_val.strftime("%Y-%m-%d")

                s = str(cell_val).strip()
                if not s or s.upper() in ["NONE", "NAN", "-", ""]:
                    return None, None

                # Coba parse teks tanggal lengkap seperti "5-Nov-26", "05/11/2026"
                try:
                    dt = pd.to_datetime(s, dayfirst=True)
                    if pd.notna(dt):
                        return dt.day, dt.strftime("%Y-%m-%d")
                except Exception:
                    pass

                # Jika cell hanya berisi angka hari seperti "5" atau "05"
                m = re.match(r'^\s*0*([1-9]|[12]\d|3[01])\s*$', s)
                if m:
                    d = int(m.group(1))
                    return d, f"{def_year}-{def_mo}-{d:02d}"

                # Jika format teks seperti "5-Nov"
                m_lead = re.match(r'^\s*0*([1-9]|[12]\d|3[01])\b', s)
                if m_lead:
                    d = int(m_lead.group(1))
                    return d, f"{def_year}-{def_mo}-{d:02d}"

                return None, None

            max_r = ws.max_row
            max_c = min(ws.max_column, 15)
            day_names = ["SENIN", "SELASA", "RABU", "KAMIS", "JUMAT", "SABTU", "MINGGU"]
            
            r = 1
            while r <= max_r:
                row_vals = [str(ws.cell(row=r, column=c).value or "").strip().upper() for c in range(1, max_c + 1)]
                matched_days = [c_idx for c_idx, val in enumerate(row_vals, 1) if any(d in val for d in day_names)]
                
                if len(matched_days) >= 4:
                    # Ambil label Minggu dari Kolom A (misal: "WEEK 1")
                    week_label = str(ws.cell(row=r, column=1).value or "").strip()
                    if not week_label or "WEEK" not in week_label.upper():
                        c_below = str(ws.cell(row=r + 1, column=1).value or "").strip()
                        week_label = c_below if "WEEK" in c_below.upper() else "WEEK 1"
                    
                    r_date = r + 1
                    
                    # Pemetaan kolom tanggal masing-masing hari (Senin s/d Minggu)
                    col_date_map = {}
                    for col_idx in range(1, max_c + 1):
                        cell_obj = ws.cell(row=r_date, column=col_idx).value
                        d_num, iso_dt = parse_cell_date(cell_obj, year, mo_num)
                        if d_num is not None:
                            col_date_map[col_idx] = {
                                "date_str": str(cell_obj),
                                "iso_date": iso_dt,
                                "day_num": d_num
                            }

                    # Baca BIN di bawah baris tanggal
                    r_bin = r_date + 1
                    while r_bin <= max_r:
                        check_week = str(ws.cell(row=r_bin, column=1).value or "").strip().upper()
                        if "WEEK" in check_week and r_bin > r_date + 1:
                            break

                        for c_idx, d_info in col_date_map.items():
                            cell_content = str(ws.cell(row=r_bin, column=c_idx).value or "").strip()
                            if not cell_content or cell_content.upper() in ["NONE", "NAN", "-"]:
                                continue

                            lines = cell_content.split("\n")
                            for line in lines:
                                bin_cleaned = clean_bin_text(line)
                                if bin_cleaned:
                                    records.append({
                                        "tanggal": d_info["iso_date"],
                                        "day_num": d_info["day_num"],
                                        "date_display": d_info["date_str"],
                                        "target_bin": bin_cleaned,
                                        "note": f"Cycle Count {week_label}"
                                    })
                        r_bin += 1
                    r = r_bin - 1
                r += 1

            # Fallback jika format Flat Table
            if not records:
                for r_idx in range(2, max_r + 1):
                    tgl_raw = ws.cell(row=r_idx, column=1).value
                    bn = str(ws.cell(row=r_idx, column=2).value or "").strip()
                    nt = str(ws.cell(row=r_idx, column=3).value or "").strip()
                    d_num, iso_dt = parse_cell_date(tgl_raw, year, mo_num)
                    if d_num is not None and bn and str(tgl_raw).upper() not in ["NONE", "NAN"]:
                        for single_b in bn.split(","):
                            clean_b = clean_bin_text(single_b)
                            if clean_b:
                                records.append({
                                    "tanggal": iso_dt,
                                    "day_num": d_num,
                                    "date_display": str(tgl_raw),
                                    "target_bin": clean_b,
                                    "note": nt or "Cycle Count WEEK 1"
                                })

            if not records:
                return False, "Tidak dapat membaca tanggal dan BIN dari file! Periksa format file."

            # Simpan ke Supabase: Hapus data lama dulu agar bersih, lalu insert baru
            client = get_supabase()
            if client:
                doc_id = f"{branch.upper()}_{month.upper()}_{year}"
                payload = {
                    "id": doc_id,
                    "branch": branch.upper(),
                    "month": month,
                    "year": safe_int(year, 2026),
                    "title": title_text,
                    "schedule_items": records,
                    "updated_at": datetime.now(WIB).isoformat()
                }

                # 1. Hapus cache jadwal lama untuk cabang & periode ini
                try:
                    client.table("cycle_count_schedules").delete().in_("id", [doc_id]).execute()
                except Exception:
                    pass

                # 2. Masukkan data jadwal yang sudah diperbaiki
                client.table("cycle_count_schedules").insert(payload).execute()

            self.load_cycle_count_monitoring_data()
            return True, f"✅ Berhasil memproses {len(records)} slot BIN jadwal untuk {branch} ({month} {year})!"
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Gagal upload jadwal: {str(e)}"

    def load_cycle_count_monitoring_data(self):
        """Kalkulasi 16 Metrik Lengkap dari Supabase untuk Dashboard Tab 2"""
        try:
            branch = str(self.ccm_branch() or "").strip().upper()
            month = str(self.ccm_month() or "").strip()
            year_str = str(self.ccm_year() or "").strip()

            # Jika salah satu filter masih blank, hentikan dengan aman tanpa query ke Supabase
            if not branch or not month or not year_str:
                self.ccm_schedule_data.set([])
                self.ccm_schedule_eval_rows.set([])
                self.ccm_branches_status.set({})
                self.ccm_has_schedule.set(False)
                self.ccm_processed.set(False)
                return False, "Silakan pilih Cabang, Bulan, dan Tahun terlebih dahulu."

            import json
            client = get_supabase()
            if not client:
                return False, "Koneksi database gagal!"

            year = safe_int(year_str, 2026)
            
            # Filter tanggal khusus Net Sales
            tgl_s = str(self.ccm_filter_tgl_start()).strip()
            tgl_e = str(self.ccm_filter_tgl_end()).strip()

            MONTH_EN_MAP = {
                "JANUARI": "01", "FEBRUARI": "02", "MARET": "03", "APRIL": "04",
                "MEI": "05", "JUNI": "06", "JULI": "07", "AGUSTUS": "08",
                "SEPTEMBER": "09", "OKTOBER": "10", "NOVEMBER": "11", "DESEMBER": "12"
            }
            mo_num = MONTH_EN_MAP.get(month.upper(), "11")

            # ------------------------------------------------------------------
            # 1. Tarik Jadwal Cabang (cycle_count_schedules)
            # ------------------------------------------------------------------
            doc_id = f"{branch}_{month.upper()}_{year}"
            sched_res = client.table("cycle_count_schedules").select("*").eq("id", doc_id).execute()
            
            raw_schedule_items = []
            if sched_res and sched_res.data:
                first_sched = sched_res.data[0]
                if isinstance(first_sched, dict):
                    raw_schedule_items = first_sched.get("schedule_items", [])
                    if isinstance(raw_schedule_items, str):
                        try: raw_schedule_items = json.loads(raw_schedule_items)
                        except Exception: raw_schedule_items = []

            if not isinstance(raw_schedule_items, list):
                raw_schedule_items = []

            # Ambil semua slot BIN yang terjadwal beserta note-nya
            planned_items = []
            for it in raw_schedule_items:
                if isinstance(it, str):
                    try: it = json.loads(it)
                    except Exception: continue
                if not isinstance(it, dict): continue

                b_str = str(it.get("target_bin", "")).strip().upper()
                tgl_val = str(it.get("tanggal", ""))[:10]
                note_val = str(it.get("note", "-")).strip() or "-"
                if b_str:
                    for single_b in b_str.split(","):
                        clean_b = single_b.strip().upper()
                        if clean_b:
                            planned_items.append({
                                "bin": clean_b,
                                "tanggal": tgl_val,
                                "note": note_val
                            })

            total_planned_bins = len(planned_items)
            self.ccm_schedule_data.set(raw_schedule_items)

            # ------------------------------------------------------------------
            # 2. Status Upload Seluruh Cabang (Tambahkan SURABAYA dan MALANG)
            # ------------------------------------------------------------------
            all_branches = ["SURABAYA", "MALANG", "HUB JAKARTA", "SEMARANG", "SIDOARJO", "KEDIRI", "JEMBER"]
            stat_res = client.table("cycle_count_schedules").select("branch").eq("month", month).eq("year", year).execute()
            uploaded_branches = set([
                r.get("branch") for r in (stat_res.data or []) if isinstance(r, dict) and r.get("branch")
            ])
            self.ccm_branches_status.set({b: (b in uploaded_branches) for b in all_branches})

            # ------------------------------------------------------------------
            # 3. Tarik Eksekusi CC dari Supabase (AMAN UNTUK SimpleSupabaseTable)
            # ------------------------------------------------------------------
            target_ym = f"{year}-{mo_num}"  # contoh: "2026-12"
            exec_res = client.table("cycle_count_executions") \
                             .select("*") \
                             .eq("branch", branch) \
                             .order("created_at", desc=True) \
                             .execute()
            executed_records = exec_res.data or []

            bin_unique_exec_dates = {}       # {BIN: set([dates])} -> 1 hari dihitung 1 eksekusi unik
            bin_exec_date_times = {}         # {(BIN, date): "HH:MM"} -> menyimpan jam realisasi WIB
            total_miss_location_qty = 0
            seen_miss_sessions = set()       # Anti double-count

            for ex in executed_records:
                if not isinstance(ex, dict):
                    continue

                raw_ts = ex.get("created_at", "")
                try:
                    dt_parsed = pd.to_datetime(raw_ts)
                    if dt_parsed.tzinfo is None:
                        dt_parsed = dt_parsed.tz_localize("UTC").tz_convert("Asia/Jakarta")
                    else:
                        dt_parsed = dt_parsed.tz_convert("Asia/Jakarta")
                    dt_created = dt_parsed.strftime("%Y-%m-%d")
                    time_created = dt_parsed.strftime("%H:%M")
                except Exception:
                    dt_created = str(raw_ts)[:10]
                    time_created = ""

                # Filter hanya bulan & tahun yang sedang dipilih
                if not dt_created.startswith(target_ym):
                    continue

                tbins = ex.get("target_bins", [])
                if isinstance(tbins, str):
                    try:
                        tbins = json.loads(tbins)
                    except Exception:
                        tbins = [tbins]
                if not isinstance(tbins, list):
                    tbins = []

                clean_tbins = sorted([str(b).strip().upper() for b in tbins if str(b).strip()])
                for b_clean in clean_tbins:
                    bin_unique_exec_dates.setdefault(b_clean, set()).add(dt_created)
                    if time_created:
                        bin_exec_date_times.setdefault((b_clean, dt_created), time_created)

                # Ambil qty_miss_loc hanya dari step_no == 2 (hindari double count dengan step 6)
                step_no = safe_int(ex.get("step_no", 0))
                if step_no == 2:
                    session_key = (dt_created, tuple(clean_tbins))
                    if session_key not in seen_miss_sessions:
                        seen_miss_sessions.add(session_key)
                        summary = ex.get("summary", {})
                        if isinstance(summary, str):
                            try:
                                summary = json.loads(summary)
                            except Exception:
                                summary = {}
                        if isinstance(summary, dict):
                            total_miss_location_qty += safe_int(summary.get("qty_miss_loc", 0))

            # ------------------------------------------------------------------
            # Evaluasi Per-Slot BIN (FIFO Kronologis 1-to-1 per BIN):
            # Urutkan Jadwal (S) & Realisasi Unik (E) dari tanggal terawal -> akhir,
            # lalu pasangkan 1-to-1 (S[0] <-> E[0], S[1] <-> E[1], S[2] <-> E[2], ...):
            # - E[i] == S[i] -> MATCH (Tepat Jadwal) -> ✅ SESUAI JADWAL
            # - E[i] <  S[i] -> MATCH (Early)        -> ✅ EARLY (SESUAI)
            # - E[i] >  S[i] -> UNMATCH (Lewat)      -> ❌ TERLEWAT (UNMATCH)
            # - Tidak ada E[i] -> BLANK              -> ❌ (lewat/hari ini) / ⏳ (belum jatuh tempo)
            # ------------------------------------------------------------------
            today_wib = datetime.now(WIB).strftime("%Y-%m-%d")
            has_schedule = (total_planned_bins > 0)
            self.ccm_has_schedule.set(has_schedule)

            match_list = []
            unmatch_list = []
            blank_list = []

            if has_schedule:
                # 1. MODE JADWAL (Semua cabang yang sudah upload jadwal)
                slots_by_bin = {}
                for idx_p, p in enumerate(planned_items):
                    slots_by_bin.setdefault(p["bin"], []).append(idx_p)

                slot_eval_results = [None] * len(planned_items)

                for b_name, idx_list in slots_by_bin.items():
                    idx_list_sorted = sorted(idx_list, key=lambda idx_i: planned_items[idx_i]["tanggal"])
                    sorted_exec_dates = sorted(list(bin_unique_exec_dates.get(b_name, set())))

                    for pos, idx_i in enumerate(idx_list_sorted):
                        p_date = planned_items[idx_i]["tanggal"]
                        note_txt = planned_items[idx_i]["note"]

                        if pos < len(sorted_exec_dates):
                            e_date = sorted_exec_dates[pos]
                            t_str = bin_exec_date_times.get((b_name, e_date), "")
                            time_part = f" ({t_str} WIB)" if t_str else ""

                            try:
                                diff_days = (pd.to_datetime(e_date) - pd.to_datetime(p_date)).days
                            except Exception:
                                diff_days = 0

                            if e_date == p_date:
                                slot_eval_results[idx_i] = {
                                    "tanggal": p_date,
                                    "target_bin": b_name,
                                    "note": note_txt,
                                    "status_code": "MATCH",
                                    "match_type": "ON_TIME",
                                    "status_badge": "✅ SESUAI JADWAL",
                                    "realisasi": f"{e_date}{time_part}"
                                }
                                match_list.append(f"{b_name} ({p_date})")

                            elif e_date < p_date:
                                early_info = f" • Lebih awal {abs(diff_days)} hari" if diff_days < 0 else ""
                                slot_eval_results[idx_i] = {
                                    "tanggal": p_date,
                                    "target_bin": b_name,
                                    "note": note_txt,
                                    "status_code": "MATCH",
                                    "match_type": "EARLY",
                                    "status_badge": "✅ EARLY (SESUAI)",
                                    "realisasi": f"{e_date}{time_part}{early_info}"
                                }
                                match_list.append(f"{b_name} (Jadwal: {p_date}, Early: {e_date})")

                            else:
                                telat_info = f" • Telat {diff_days} hari" if diff_days > 0 else ""
                                slot_eval_results[idx_i] = {
                                    "tanggal": p_date,
                                    "target_bin": b_name,
                                    "note": note_txt,
                                    "status_code": "UNMATCH",
                                    "match_type": "LATE",
                                    "status_badge": "❌ TERLEWAT (UNMATCH)",
                                    "realisasi": f"{e_date}{time_part}{telat_info}"
                                }
                                unmatch_list.append(f"{b_name} (Jadwal: {p_date}, Realisasi: {e_date})")

                        else:
                            if p_date < today_wib:
                                badge_txt = "❌ TERLEWAT (BELUM CC)"
                            elif p_date == today_wib:
                                badge_txt = "❌ BELUM SCAN (HARI INI)"
                            else:
                                badge_txt = "⏳ BELUM JATUH TEMPO"

                            slot_eval_results[idx_i] = {
                                "tanggal": p_date,
                                "target_bin": b_name,
                                "note": note_txt,
                                "status_code": "BLANK",
                                "match_type": "BLANK",
                                "status_badge": badge_txt,
                                "realisasi": "- (Belum ada realisasi)"
                            }
                            blank_list.append(f"{b_name} ({p_date})")

                self.ccm_schedule_eval_rows.set([r for r in slot_eval_results if r is not None])

                count_match = len(match_list)
                count_unmatch = len(unmatch_list)
                count_blank = len(blank_list)

                bin_done_count = count_match + count_unmatch
                bin_not_yet_count = count_blank

                pct_prog = round((bin_done_count / total_planned_bins) * 100.0, 1)
                pct_match = round((count_match / total_planned_bins) * 100.0, 1)
                pct_unmatch = round((count_unmatch / total_planned_bins) * 100.0, 1)
                pct_blank = round(max(0.0, 100.0 - pct_match - pct_unmatch), 1)

            elif branch == "SURABAYA":
                # 2. MODE TANPA JADWAL (KHUSUS SURABAYA)
                no_sched_rows = []
                for b_name in sorted(bin_unique_exec_dates.keys()):
                    dates_sorted = sorted(list(bin_unique_exec_dates[b_name]))
                    latest_dt = dates_sorted[-1]
                    real_parts = []
                    for d_exec in dates_sorted:
                        t_str = bin_exec_date_times.get((b_name, d_exec), "")
                        real_parts.append(f"{d_exec} ({t_str} WIB)" if t_str else d_exec)

                    no_sched_rows.append({
                        "tanggal": latest_dt,
                        "target_bin": b_name,
                        "note": "Tanpa Jadwal (Running Cycle Count)",
                        "status_code": "MATCH",
                        "match_type": "ON_TIME",
                        "status_badge": "✅ DONE CC (TANPA JADWAL)",
                        "realisasi": ", ".join(real_parts)
                    })
                    match_list.append(f"{b_name} ({latest_dt})")

                no_sched_rows.sort(key=lambda r: (r["tanggal"], r["target_bin"]), reverse=True)
                self.ccm_schedule_eval_rows.set(no_sched_rows)

                bin_done_count = len(bin_unique_exec_dates)
                bin_not_yet_count = 0
                pct_prog, pct_match, pct_unmatch, pct_blank = 0.0, 0.0, 0.0, 0.0

            else:
                # 3. CABANG LAIN BELUM UPLOAD JADWAL (TETAP SEPERTI SEMULA)
                self.ccm_schedule_eval_rows.set([])
                bin_done_count = 0
                bin_not_yet_count = 0
                pct_prog, pct_match, pct_unmatch, pct_blank = 0.0, 0.0, 0.0, 100.0

            self.ccm_match_bins_list.set(match_list)
            self.ccm_unmatch_bins_list.set(unmatch_list)
            self.ccm_blank_bins_list.set(blank_list)

            # ------------------------------------------------------------------
            # HELPER LOKAL: PARSE ANGKA RUPIAH (HB / COGS / HARGA BELI), TANGGAL & PAGINASI
            # ------------------------------------------------------------------
            import re

            def parse_money_int(val) -> int:
                if val is None:
                    return 0
                if isinstance(val, (int, float)):
                    return 0 if pd.isna(val) else int(round(val))
                s = str(val).strip()
                if not s or s.upper() in ("-", "NONE", "NAN", "NULL", "NAT"):
                    return 0
                s_clean = re.sub(r'(?i)rp|\s+', '', s)
                # Tangani format ribuan Indonesia (contoh: 150.000) vs desimal (150000.0)
                if re.match(r'^-?\d{1,3}(\.\d{3})+$', s_clean):
                    s_clean = s_clean.replace(".", "")
                elif "," in s_clean and "." in s_clean:
                    s_clean = s_clean.replace(".", "").replace(",", ".")
                else:
                    s_clean = s_clean.replace(",", "")
                try:
                    return int(round(float(s_clean)))
                except Exception:
                    return safe_int(val, 0)

            def extract_adj_hb(row_dict: dict) -> int:
                if not isinstance(row_dict, dict):
                    return 0
                lower_map = {str(k).strip().lower(): v for k, v in row_dict.items()}
                for k in ("hb", "cogs", "cogs_price", "harga_beli", "harga beli", "buy_price", "hpp"):
                    v = lower_map.get(k)
                    if v is not None and str(v).strip().upper() not in ("", "-", "NONE", "NAN", "NULL"):
                        val_int = parse_money_int(v)
                        if val_int > 0:
                            return val_int
                return 0

            def parse_adj_datetime(raw_dt):
                s = str(raw_dt or "").strip()
                if not s or s.upper() in ("-", "NONE", "NAN", "NULL", "NAT"):
                    return None
                try:
                    if len(s) >= 10 and s[4] in ("-", "/"):
                        dt = pd.to_datetime(s, errors="coerce")
                    else:
                        dt = pd.to_datetime(s, dayfirst=True, errors="coerce")
                        if pd.isna(dt):
                            dt = pd.to_datetime(s, errors="coerce")
                    if pd.isna(dt):
                        return None
                    if dt.tzinfo is not None:
                        dt = dt.tz_convert("Asia/Jakarta")
                    return dt
                except Exception:
                    return None

            branch_clean = branch.replace("JEZ ", "").strip().upper()

            def is_branch_match(raw_store) -> bool:
                st_up = str(raw_store or "").strip().upper()
                if not st_up:
                    return False
                return (
                    st_up == branch
                    or st_up == f"JEZ {branch_clean}"
                    or (branch_clean in st_up and "ONLINE HUB" not in st_up and "ONLINE HUB" not in branch)
                )

            def extract_adj_approval(row_dict: dict):
                if not isinstance(row_dict, dict):
                    return ""
                lower_map = {str(k).strip().lower(): v for k, v in row_dict.items()}
                for k in ("approval", "approve", "approver", "ba_approval", "ba_approve", "approved_by", "approval_by"):
                    if k in lower_map:
                        return lower_map.get(k)
                return ""

            def is_valid_note_and_exec(note_val, exec_val, status_val, appr_val="") -> bool:
                stat_up = str(status_val or "").strip().upper()
                if any(x in stat_up for x in ("CANCEL", "BATAL", "REJECT", "MENUNGGU", "PENDING", "DRAFT")):
                    return False

                invalid_tokens = ("", "-", "--", "NONE", "NAN", "NULL", "N/A")

                appr_up = str(appr_val or "").strip().upper()
                if appr_up in invalid_tokens or any(
                    x in appr_up for x in ("MENUNGGU", "NEED", "PENDING", "WAITING", "CANCEL", "BATAL", "REJECT")
                ):
                    return False

                exec_up = str(exec_val or "").strip().upper()
                if exec_up in invalid_tokens:
                    return False

                note_up = str(note_val or "").strip().upper()
                return ("PARTIAL" in note_up) or ("CYCLE COUNT" in note_up)

            def fetch_table_all_rows(tbl_name: str):
                rows_out = []
                page_size = 1000
                for page_idx in range(15):
                    offset = page_idx * page_size
                    q = client.table(tbl_name).select("*")
                    if hasattr(q, "params"):
                        q.params.append(f"limit={page_size}")
                        q.params.append(f"offset={offset}")
                        r = q.execute()
                        chunk = r.data if (r and getattr(r, "data", None)) else []
                        rows_out.extend(chunk)
                        if len(chunk) < page_size:
                            break
                    elif hasattr(q, "range"):
                        r = q.range(offset, offset + page_size - 1).execute()
                        chunk = r.data if (r and getattr(r, "data", None)) else []
                        rows_out.extend(chunk)
                        if len(chunk) < page_size:
                            break
                    else:
                        r = q.execute()
                        rows_out = r.data if (r and getattr(r, "data", None)) else []
                        break
                return rows_out

            # ------------------------------------------------------------------
            # 5. Akurasi Stok & Mapping HARGA BELI dari stock_live_cache
            # ------------------------------------------------------------------
            BRANCH_KEY_MAP = {
                "HUB JAKARTA": "HUB_JAKARTA_LATEST", "SEMARANG": "SEMARANG_LATEST",
                "SIDOARJO": "SIDOARJO_LATEST", "KEDIRI": "KEDIRI_LATEST",
                "JEMBER": "JEMBER_LATEST", "SURABAYA": "SURABAYA_LATEST", "MALANG": "MALANG_LATEST"
            }
            cache_id = BRANCH_KEY_MAP.get(branch, f"{branch.replace(' ', '_')}_LATEST")

            client_cache = get_supabase_cache()
            stock_res = client_cache.table("stock_live_cache").select("stock_data").eq("id", cache_id).execute()
            if not stock_res or not stock_res.data:
                stock_res = client_cache.table("stock_live_cache").select("stock_data").eq("branch", branch).execute()
            if not stock_res or not stock_res.data:
                stock_res = client.table("stock_live_cache").select("stock_data").eq("branch", branch).execute()

            total_stock_branch = 0
            sku_hb_map = {}

            if stock_res and stock_res.data:
                first_row = stock_res.data[0]
                if isinstance(first_row, dict):
                    s_data = first_row.get("stock_data", [])
                    if isinstance(s_data, str):
                        try: s_data = json.loads(s_data)
                        except Exception: s_data = []
                    if isinstance(s_data, list):
                        for item in s_data:
                            if isinstance(item, dict):
                                total_stock_branch += safe_int(item.get("QTY SYSTEM", item.get("qty", 0)))
                                sku_k = str(item.get("SKU") or item.get("sku") or item.get("BARCODE") or "").split('.')[0].strip().upper()
                                hb_v = parse_money_int(
                                    item.get("HARGA BELI") or item.get("Harga Beli") or item.get("harga_beli") or item.get("hb") or item.get("cogs") or 0
                                )
                            elif isinstance(item, list) and len(item) > 9:
                                total_stock_branch += safe_int(item[9])
                                sku_k = str(item[2]).split('.')[0].strip().upper() if len(item) > 2 else ""
                                hb_v = parse_money_int(item[7]) if len(item) > 7 else 0
                            else:
                                continue

                            if sku_k and hb_v > 0:
                                sku_hb_map[sku_k] = hb_v
                                sku_hb_map.setdefault(sku_k.lstrip("0") or "0", hb_v)

            self.ccm_total_stock_val.set(total_stock_branch)

            if total_stock_branch > 0:
                pct_miss = (total_miss_location_qty / total_stock_branch) * 100.0
                pct_accuracy_stock = round(max(0.0, 100.0 - pct_miss), 2)
                if total_miss_location_qty > 0 and pct_accuracy_stock >= 100.0:
                    pct_accuracy_stock = 99.99
            else:
                pct_accuracy_stock = 100.0

            # ------------------------------------------------------------------
            # 6. Multiple Adjustment & Single Adjustment (KHUSUS TABEL DONE)
            #    Filter: Cabang cocok + Bulan & Tahun sesuai dropdown +
            #            Status DONE + Approval & Eksekutor terisi + PARTIAL/CC
            # ------------------------------------------------------------------
            qty_adj_p, val_adj_p = 0, 0
            qty_adj_m, val_adj_m = 0, 0
            target_month_int = int(mo_num)

            # 6A. MULTIPLE ADJUSTMENT (jezpro_done_adjustment_headers & jezpro_done_adjustment_items)
            try:
                all_ma_headers = fetch_table_all_rows("jezpro_done_adjustment_headers")
            except Exception as e_ma:
                print("Gagal load jezpro_done_adjustment_headers:", e_ma)
                all_ma_headers = []

            valid_ma_ids = []
            for ah in all_ma_headers:
                if not isinstance(ah, dict):
                    continue
                if not is_branch_match(ah.get("store_name")):
                    continue

                # Sesuaikan dengan dropdown Bulan & Tahun yang dipilih
                dt_ah = parse_adj_datetime(ah.get("created_at") or ah.get("updated_at"))
                if dt_ah is None or dt_ah.year != year or dt_ah.month != target_month_int:
                    continue

                exec_val = ah.get("executor") if ah.get("executor") is not None else ah.get("eksekutor")
                appr_val = extract_adj_approval(ah)
                if not is_valid_note_and_exec(ah.get("note"), exec_val, ah.get("ma_status") or ah.get("status"), appr_val):
                    continue

                ma_id_val = ah.get("ma_id")
                if ma_id_val is not None and str(ma_id_val).strip() != "":
                    valid_ma_ids.append(ma_id_val)

            valid_ma_ids = list(dict.fromkeys(valid_ma_ids))

            if valid_ma_ids:
                all_ma_items = []
                for i in range(0, len(valid_ma_ids), 15):
                    chunk_ids = valid_ma_ids[i:i + 15]
                    q_it = client.table("jezpro_done_adjustment_items").select("*").in_("ma_id", chunk_ids)
                    if hasattr(q_it, "params"):
                        q_it.params.append("limit=5000")
                    items_res = q_it.execute()
                    if items_res and getattr(items_res, "data", None):
                        all_ma_items.extend(items_res.data)

                for it in all_ma_items:
                    if not isinstance(it, dict):
                        continue

                    diff_q = safe_int(it.get("qty_so", 0)) - safe_int(it.get("qty_system", 0))
                    if diff_q == 0 and it.get("diff_qty") is not None:
                        diff_q = safe_int(it.get("diff_qty", 0))

                    hb_val = extract_adj_hb(it)
                    if hb_val <= 0:
                        sku_it = str(it.get("barcode_sku") or it.get("sku") or "").split('.')[0].strip().upper()
                        hb_val = sku_hb_map.get(sku_it) or sku_hb_map.get(sku_it.lstrip("0") or "0") or 0

                    if diff_q > 0:
                        qty_adj_p += diff_q
                        val_adj_p += diff_q * hb_val
                    elif diff_q < 0:
                        qty_adj_m += abs(diff_q)
                        val_adj_m += abs(diff_q) * hb_val

            # 6B. SINGLE ADJUSTMENT (jezpro_done_single_adjustments)
            try:
                all_sa_rows = fetch_table_all_rows("jezpro_done_single_adjustments")
            except Exception as e_sa:
                print("Gagal load jezpro_done_single_adjustments:", e_sa)
                all_sa_rows = []

            for sa in all_sa_rows:
                if not isinstance(sa, dict):
                    continue
                if not is_branch_match(sa.get("store_name") or sa.get("branch")):
                    continue

                # Sesuaikan dengan dropdown Bulan & Tahun yang dipilih
                dt_sa = parse_adj_datetime(sa.get("updated_at") or sa.get("created_at"))
                if dt_sa is None or dt_sa.year != year or dt_sa.month != target_month_int:
                    continue

                exec_sa = sa.get("executor") if sa.get("executor") is not None else (sa.get("eksekutor") or sa.get("ba_executor"))
                appr_sa = extract_adj_approval(sa)
                if not is_valid_note_and_exec(sa.get("note"), exec_sa, sa.get("status"), appr_sa):
                    continue

                diff_q = safe_int(sa.get("adjust_qty", 0))
                if diff_q == 0 and (sa.get("new_qty") is not None or sa.get("old_qty") is not None):
                    diff_q = safe_int(sa.get("new_qty", 0)) - safe_int(sa.get("old_qty", 0))

                hb_val = extract_adj_hb(sa)
                if hb_val <= 0:
                    sku_sa = str(sa.get("barcode_sku") or sa.get("sku") or "").split('.')[0].strip().upper()
                    hb_val = sku_hb_map.get(sku_sa) or sku_hb_map.get(sku_sa.lstrip("0") or "0") or 0

                if diff_q > 0:
                    qty_adj_p += diff_q
                    val_adj_p += diff_q * hb_val
                elif diff_q < 0:
                    qty_adj_m += abs(diff_q)
                    val_adj_m += abs(diff_q) * hb_val

            # 6B. SINGLE ADJUSTMENT (jezpro_single_adjustments)
            try:
                all_sa_rows = fetch_table_all_rows("jezpro_single_adjustments")
            except Exception as e_sa:
                print("Gagal load jezpro_single_adjustments:", e_sa)
                all_sa_rows = []

            for sa in all_sa_rows:
                if not isinstance(sa, dict):
                    continue
                if not is_branch_match(sa.get("store_name") or sa.get("branch")):
                    continue

                dt_sa = parse_adj_datetime(sa.get("updated_at") or sa.get("created_at"))
                if dt_sa is None or dt_sa.year != year or dt_sa.month != int(mo_num):
                    continue

                exec_sa = sa.get("executor") if sa.get("executor") is not None else (sa.get("eksekutor") or sa.get("ba_executor"))
                if not is_valid_note_and_exec(sa.get("note"), exec_sa, sa.get("status")):
                    continue

                diff_q = safe_int(sa.get("adjust_qty", 0))
                if diff_q == 0 and (sa.get("new_qty") is not None or sa.get("old_qty") is not None):
                    diff_q = safe_int(sa.get("new_qty", 0)) - safe_int(sa.get("old_qty", 0))

                hb_val = extract_adj_hb(sa)
                if hb_val <= 0:
                    sku_sa = str(sa.get("barcode_sku") or sa.get("sku") or "").split('.')[0].strip().upper()
                    hb_val = sku_hb_map.get(sku_sa) or sku_hb_map.get(sku_sa.lstrip("0") or "0") or 0

                if diff_q > 0:
                    qty_adj_p += diff_q
                    val_adj_p += diff_q * hb_val
                elif diff_q < 0:
                    qty_adj_m += abs(diff_q)
                    val_adj_m += abs(diff_q) * hb_val

            val_adj_abs = val_adj_p + val_adj_m
            val_adj_sub = val_adj_p - val_adj_m

            # ------------------------------------------------------------------
            # 7. Net Sales (jezpro_daily_net_sales) - (Poin 3 & Poin 6)
            # ------------------------------------------------------------------
            branch_keyword = branch.replace("JEZ ", "").strip().upper()
            sales_res = client.table("jezpro_daily_net_sales").select("*").execute()
            
            net_sales = 0
            if sales_res and sales_res.data:
                for r in sales_res.data:
                    if not isinstance(r, dict): continue
                    st_name = str(r.get("store_name", "")).strip().upper()
                    
                    # Cocokkan nama toko (misal 'JEZ SIDOARJO' untuk cabang SIDOARJO)
                    if branch_keyword not in st_name:
                        continue

                    dt_s = str(r.get("date", r.get("created_at", "")))[:10]

                    # Filter tanggal hanya jika tanggal awal & akhir di Tab 2 diisi
                    if tgl_s and tgl_e:
                        if tgl_s <= dt_s <= tgl_e:
                            net_sales += safe_int(r.get("net_sales", 0))
                    else:
                        # Default: Ikuti Bulan dan Tahun terpilih
                        if dt_s.startswith(f"{year}-{mo_num}"):
                            net_sales += safe_int(r.get("net_sales", 0))

            sales_label = f"{tgl_s} s/d {tgl_e}" if (tgl_s and tgl_e) else f"Bulan {month} {year}"
            self.ccm_sales_period_label.set(sales_label)

            btsb_val = net_sales * 0.0015
            btsb_abs_pct = (val_adj_abs / net_sales * 100.0) if net_sales > 0 else 0.0
            btsb_sub_pct = (val_adj_sub / net_sales * 100.0) if net_sales > 0 else 0.0

            # ------------------------------------------------------------------
            # Set Reactive Values ke Dashboard
            # ------------------------------------------------------------------
            self.ccm_m_bin_done.set(bin_done_count)
            self.ccm_m_bin_not_yet.set(bin_not_yet_count)
            self.ccm_m_prog_cc.set(pct_prog)
            self.ccm_m_match_plan.set(pct_match)
            self.ccm_m_unmatch_plan.set(pct_unmatch)
            self.ccm_m_blank.set(pct_blank)
            self.ccm_m_total_miss_loc.set(total_miss_location_qty)
            self.ccm_m_accuracy_stock.set(pct_accuracy_stock)
            self.ccm_m_adj_plus_qty.set(qty_adj_p)
            self.ccm_m_adj_plus_val.set(val_adj_p)
            self.ccm_m_adj_minus_qty.set(qty_adj_m)
            self.ccm_m_adj_minus_val.set(val_adj_m)
            self.ccm_m_adj_abs_val.set(val_adj_abs)
            self.ccm_m_adj_sub_val.set(val_adj_sub)
            self.ccm_m_net_sales.set(net_sales)
            self.ccm_m_btsb.set(round(btsb_val, 2))
            self.ccm_m_btsb_abs_pct.set(round(btsb_abs_pct, 2))
            self.ccm_m_btsb_sub_pct.set(round(btsb_sub_pct, 2))

            self.ccm_processed.set(True)
            return True, "Data Monitoring Cycle Count berhasil dihitung!"
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Gagal menghitung metrik: {e}"

    # ==============================================================================
    # DELETE CYCLE COUNT SCHEDULE
    # ==============================================================================

    def delete_cycle_count_schedule(self, branch: str, month: str, year: str):
        """Menghapus seluruh jadwal cabang terpilih pada bulan dan tahun aktif dari Supabase & RAM"""
        try:
            if not self.ccm_upload_unlocked():
                return False, "🔒 Akses terkunci! Masukkan PIN SPV Logistic terlebih dahulu untuk menghapus jadwal."

            if not str(branch or "").strip() or not str(month or "").strip() or not str(year or "").strip():
                return False, "⚠️ Pilih Cabang, Bulan, dan Tahun terlebih dahulu!"

            client = get_supabase()
            if not client:
                return False, "Koneksi ke Supabase gagal!"

            doc_id = f"{branch.upper()}_{month.upper()}_{year}"

            # 1. Hapus dari tabel Supabase
            res = client.table("cycle_count_schedules").delete().eq("id", doc_id).execute()

            # 2. Kosongkan data preview di memori jika sedang melihat jadwal tersebut
            self.ccm_schedule_data.set([])
            self.ccm_schedule_eval_rows.set([])

            # 3. Muat ulang status cabang & metrik monitoring
            self.load_cycle_count_monitoring_data()

            return True, f"✅ Seluruh jadwal Cycle Count untuk {branch.upper()} periode {month.upper()} {year} berhasil dihapus dari database!"
        except Exception as e:
            return False, f"Gagal menghapus jadwal: {str(e)}"
    # ==============================================================================
    # HELPER TERPUSAT: PENJUMLAHAN HARIAN NET SALES (MENDUKUNG RENTANG TANGGAL)
    # ==============================================================================
    def _calculate_net_sales(self, client, branch_keyword, tgl_s, tgl_e, year, mo_num):
        """Menjumlahkan seluruh data harian net_sales berdasarkan rentang tanggal atau bulan"""
        try:
            res = client.table("jezpro_daily_net_sales").select("*").execute()
            if not res or not hasattr(res, 'data') or not res.data:
                return 0

            d_start = pd.to_datetime(tgl_s).date() if tgl_s and tgl_s != "None" else None
            d_end = pd.to_datetime(tgl_e).date() if tgl_e and tgl_e != "None" else None

            net_sales = 0
            for r in res.data:
                if not isinstance(r, dict):
                    continue
                
                st_name = str(r.get("store_name", "")).strip().upper()
                if branch_keyword not in st_name:
                    continue

                raw_dt = r.get("date") or r.get("created_at")
                if not raw_dt:
                    continue

                try:
                    rec_date = pd.to_datetime(raw_dt).date()
                except Exception:
                    continue

                val_ns = safe_int(r.get("net_sales") if r.get("net_sales") is not None else r.get("NET_SALES", 0))

                # Akumulasi (SUM) Presisi Berdasarkan Rentang Tanggal
                if d_start and d_end:
                    if d_start <= rec_date <= d_end:
                        net_sales += val_ns
                elif d_start:
                    if rec_date >= d_start:
                        net_sales += val_ns
                elif d_end:
                    if rec_date <= d_end:
                        net_sales += val_ns
                else:
                    # Jika filter tanggal kosong, ikuti Bulan & Tahun di atas
                    if rec_date.year == year and rec_date.month == int(mo_num):
                        net_sales += val_ns

            return net_sales
        except Exception as e:
            print("Error _calculate_net_sales:", e)
            return 0

    def refresh_ccm_net_sales_only(self):
        """Memperbarui Net Sales & BTSB secara instan saat tanggal diubah"""
        try:
            branch = str(self.ccm_branch() or "").strip().upper()
            month = str(self.ccm_month() or "").strip()
            year_str = str(self.ccm_year() or "").strip()

            if not branch or not month or not year_str:
                return False, "Silakan pilih Cabang, Bulan, dan Tahun terlebih dahulu."

            client = get_supabase()
            if not client:
                return False, "Koneksi database Supabase gagal!"

            year = safe_int(year_str, 2026)
            tgl_s = str(self.ccm_filter_tgl_start()).strip()
            tgl_e = str(self.ccm_filter_tgl_end()).strip()

            MONTH_EN_MAP = {
                "JANUARI": "01", "FEBRUARI": "02", "MARET": "03", "APRIL": "04",
                "MEI": "05", "JUNI": "06", "JULI": "07", "AGUSTUS": "08",
                "SEPTEMBER": "09", "OKTOBER": "10", "NOVEMBER": "11", "DESEMBER": "12"
            }
            mo_num = MONTH_EN_MAP.get(month.strip().upper(), "11")
            branch_keyword = branch.replace("JEZ ", "").strip().upper()

            # Panggil helper terpusat
            net_sales = self._calculate_net_sales(client, branch_keyword, tgl_s, tgl_e, year, mo_num)

            sales_label = f"{tgl_s} s/d {tgl_e}" if (tgl_s and tgl_e) else f"Bulan {month} {year}"
            self.ccm_sales_period_label.set(sales_label)

            val_adj_abs = self.ccm_m_adj_abs_val()
            val_adj_sub = self.ccm_m_adj_sub_val()

            btsb_val = net_sales * 0.0015
            btsb_abs_pct = (val_adj_abs / net_sales * 100.0) if net_sales > 0 else 0.0
            btsb_sub_pct = (val_adj_sub / net_sales * 100.0) if net_sales > 0 else 0.0

            self.ccm_m_net_sales.set(net_sales)
            self.ccm_m_btsb.set(round(btsb_val, 2))
            self.ccm_m_btsb_abs_pct.set(round(btsb_abs_pct, 2))
            self.ccm_m_btsb_sub_pct.set(round(btsb_sub_pct, 2))

            return True, f"Net Sales terkalkulasi: Rp {net_sales:,}"
        except Exception as e:
            return False, str(e)

    # ==========================================================================
    # LOGIKA STORE LEADER RTO DECISION (MURNI GOOGLE SPREADSHEET)
    # Spreadsheet ID: 1VkwnEI1jzzNPBKWkKkvsoo799KIOsrIGz4T8mA8g5R0
    # ==========================================================================
    def process_store_leader_rto_decision(self, f_toc):
        try:
            import re
            import pandas as pd

            if not f_toc:
                return False, "Upload file ToC terlebih dahulu!"

            target_branch = self.rto_dec_branch().upper().strip()
            if not target_branch or target_branch not in ["SEMARANG", "SIDOARJO"]:
                return False, "Silakan pilih Cabang Tujuan (SEMARANG atau SIDOARJO) terlebih dahulu!"

            # ------------------------------------------------------------------
            # 1. BACA & PARSING FILE TOC YANG DIUPLOAD
            # ------------------------------------------------------------------
            df_toc_raw = load_data_from_info(f_toc)
            if df_toc_raw.empty:
                return False, "File ToC kosong atau tidak terbaca!"

            has_toc_header = any(any(k in str(c).upper() for k in ['TOC', 'TURNOVER', 'ARTICLE']) for c in df_toc_raw.columns)
            if not has_toc_header:
                for r_i in range(min(5, len(df_toc_raw))):
                    row_strs = [str(x).upper() for x in df_toc_raw.iloc[r_i].values]
                    if any('TOC' in v or 'TURNOVER' in v for v in row_strs) and any('ARTICLE' in v or 'ITEM' in v for v in row_strs):
                        df_toc_raw.columns = [str(x).strip() for x in df_toc_raw.iloc[r_i].values]
                        df_toc_raw = df_toc_raw.iloc[r_i + 1:].reset_index(drop=True)
                        break

            def norm_text(val):
                if pd.isna(val) or val is None: return ""
                return re.sub(r'[^A-Z0-9]', '', str(val).upper())

            col_toc = None
            col_art = None
            for c in df_toc_raw.columns:
                c_up = str(c).strip().upper()
                if ('LAST_TOC' in c_up or 'LAST TOC' in c_up or 'TOC' in c_up or 'TURNOVER' in c_up) and col_toc is None:
                    col_toc = c
                elif ('ARTICLE NAME' in c_up or 'ARTICLE_NAME' in c_up or 'NAMA ARTIKEL' in c_up or 'ARTIKEL' in c_up or 'ITEM NAME' in c_up) and col_art is None:
                    col_art = c

            if col_toc is None: col_toc = df_toc_raw.columns[1] if df_toc_raw.shape[1] > 1 else df_toc_raw.columns[0]
            if col_art is None: col_art = df_toc_raw.columns[6] if df_toc_raw.shape[1] > 6 else df_toc_raw.columns[-1]

            toc_exact_map = {}
            toc_tuples = []

            for _, r in df_toc_raw.iterrows():
                raw_a = str(r[col_art]).strip()
                raw_t = str(r[col_toc]).strip().upper()
                if not raw_a or raw_a.upper() in ["NAN", "NONE", "-", ""]:
                    continue

                clean_a = norm_text(raw_a)
                if clean_a:
                    toc_exact_map[clean_a] = raw_t
                    words_token = [w for w in re.split(r'[^A-Z0-9]', raw_a.upper()) if len(w) >= 3 and not w.isdigit()]
                    toc_tuples.append((clean_a, raw_t, words_token))

            def get_toc_status(item_name, sku_code=""):
                clean_name = norm_text(item_name)
                if not clean_name: return "UNKNOWN / NO TOC"

                if clean_name in toc_exact_map:
                    return toc_exact_map[clean_name]

                c_sku = norm_text(sku_code)
                if len(c_sku) >= 6:
                    prefix_8 = c_sku[:8] if len(c_sku) >= 8 else c_sku[:6]
                    for t_norm, t_val, _ in toc_tuples:
                        if t_norm.startswith(prefix_8) or prefix_8 in t_norm:
                            return t_val

                for t_norm, t_val, _ in toc_tuples:
                    if len(clean_name) >= 5 and (clean_name in t_norm or t_norm in clean_name):
                        return t_val

                name_words = [w for w in re.split(r'[^A-Z0-9]', str(item_name).upper()) if len(w) >= 4 and not w.isdigit()]
                if len(name_words) >= 2:
                    for _, t_val, t_words in toc_tuples:
                        if name_words[0] in t_words and name_words[1] in t_words:
                            return t_val

                return "UNKNOWN / NO TOC"

            # ------------------------------------------------------------------
            # 2. TARIK DATA DARI GOOGLE SPREADSHEET (ID: 1VkwnEI1jzzNPBKWkKkvsoo799KIOsrIGz4T8mA8g5R0)
            # ------------------------------------------------------------------
            xl = self._get_gsheet_workbook_xlsx(force_refresh=True)
            if xl is None:
                return False, (
                    "Gagal mengakses Google Spreadsheet (ID: 1VkwnEI1jzzNPBKWkKkvsoo799KIOsrIGz4T8mA8g5R0)! "
                    "Pastikan link Spreadsheet dapat diakses 'Anyone with the link (Viewer)'."
                )

            # Tab Stok: 'STOCK SURABAYA' & 'STOCK SIDOARJO' / 'STOCK SEMARANG'
            df_sby_raw = self._read_gsheet_tab_df(xl, "STOCK SURABAYA")
            if df_sby_raw.empty:
                return False, "Tab 'STOCK SURABAYA' tidak ditemukan atau kosong di Google Spreadsheet!"

            tab_stock_target = f"STOCK {target_branch}"
            df_tgt_raw = self._read_gsheet_tab_df(xl, tab_stock_target)
            if df_tgt_raw.empty:
                return False, f"Tab '{tab_stock_target}' tidak ditemukan atau kosong di Google Spreadsheet!"

            # Tab Sales: 'SALES SIDOARJO' / 'SALES SEMARANG'
            tab_sales_target = f"SALES {target_branch}"
            df_sls_tgt_raw = self._read_gsheet_tab_df(xl, tab_sales_target)

            # ------------------------------------------------------------------
            # 3. STANDARISASI & AGREGASI STOK VALID
            # ------------------------------------------------------------------
            def clean_sku(val):
                if pd.isna(val) or val is None: return ""
                s = str(val).strip().upper()
                if s.endswith('.0'): s = s[:-2]
                return s

            def normalize_sku_key(val):
                s = clean_sku(val)
                s_lstrip = s.lstrip('0')
                return s_lstrip if s_lstrip != "" else "0"

            def aggregate_valid_stock(df_raw, is_surabaya=False):
                if df_raw is None or df_raw.empty:
                    return {}

                df_std = self._standardize_to_manual_excel_format(df_raw)

                # Surabaya: kecualikan TOKO dan transit/karantina
                # Toko Target: JANGAN kecualikan TOKO (karena rak toko fisik dinamai 'TOKO')
                if is_surabaya:
                    excl_regex = r"TOKO|STAG|KARANTINA|DEFECT|REJECT|RESELLER|LIVE|AMP|GIFT|EVENT|PERBAIKAN|GARAGE"
                else:
                    excl_regex = r"DEFECT|REJECT|KARANTINA|PERBAIKAN|GARAGE"

                stock_pool = {}
                for _, r in df_std.iterrows():
                    bin_txt = str(r["BIN"]).strip().upper()
                    if re.search(excl_regex, bin_txt):
                        continue

                    sku_txt = clean_sku(r["SKU"])
                    if not sku_txt or sku_txt in ["NAN", "NONE", "-", ""]:
                        continue

                    qty_val = safe_int(r["QTY SYSTEM"], 0)
                    if qty_val <= 0:
                        continue

                    item_name = str(r["ITEM NAME"]).strip()
                    sub_cat = str(r.get("SUB KATEGORI", "-")).strip().upper()
                    if sub_cat in ["", "NAN", "NONE"]: sub_cat = "-"

                    if sku_txt not in stock_pool:
                        stock_pool[sku_txt] = {
                            "item_name": item_name,
                            "sub_kategori": sub_cat,
                            "qty": 0
                        }
                    stock_pool[sku_txt]["qty"] += qty_val

                return stock_pool

            pool_sby = aggregate_valid_stock(df_sby_raw, is_surabaya=True)
            pool_tgt = aggregate_valid_stock(df_tgt_raw, is_surabaya=False)

            if not pool_sby:
                return False, "Tidak ditemukan stok valid di Surabaya setelah difilter!"

            # ------------------------------------------------------------------
            # 4. PARSING SALES CABANG TARGET DARI SPREADSHEET
            # ------------------------------------------------------------------
            sales_pool_sku = {}
            sales_pool_art = {}

            if df_sls_tgt_raw is not None and not df_sls_tgt_raw.empty:
                col_sku_s = next((c for c in df_sls_tgt_raw.columns if str(c).strip().upper() in ['SKU', 'BARCODE', 'ITEM CODE']), df_sls_tgt_raw.columns[0])
                col_art_s = next((c for c in df_sls_tgt_raw.columns if any(k in str(c).strip().upper() for k in ['ARTICLE', 'ITEM NAME', 'ITEM_NAME', 'ARTIKEL'])), df_sls_tgt_raw.columns[1] if df_sls_tgt_raw.shape[1] > 1 else None)
                col_tot_s = next((c for c in df_sls_tgt_raw.columns if any(k in str(c).strip().upper() for k in ['TOTAL_SALES', 'TOTAL SALES', 'TOTAL', 'QTY'])), df_sls_tgt_raw.columns[4] if df_sls_tgt_raw.shape[1] > 4 else None)

                for _, r_sls in df_sls_tgt_raw.iterrows():
                    s_code = clean_sku(r_sls[col_sku_s])
                    s_art = norm_text(r_sls[col_art_s]) if col_art_s and col_art_s in r_sls else ""
                    tot_s = safe_int(r_sls[col_tot_s], 0) if col_tot_s and col_tot_s in r_sls else 0

                    if s_code:
                        sales_pool_sku[s_code] = sales_pool_sku.get(s_code, 0) + tot_s
                        sales_pool_sku[normalize_sku_key(s_code)] = sales_pool_sku.get(normalize_sku_key(s_code), 0) + tot_s
                    if s_art:
                        sales_pool_art[s_art] = sales_pool_art.get(s_art, 0) + tot_s

            # ------------------------------------------------------------------
            # 5. MATCHING & FILTER: TARGET < 2 & REKOMENDASI RTO > 0 (PROPORSI 1:3)
            # ------------------------------------------------------------------
            records = []
            for sku, sby_data in pool_sby.items():
                qty_sby = sby_data["qty"]
                item_name = sby_data["item_name"]
                sub_kat = sby_data.get("sub_kategori", "-")

                tgt_info = pool_tgt.get(sku, {"qty": 0})
                qty_tgt = tgt_info["qty"]

                # Syarat 1: Stok di cabang target kurang dari 2 pcs
                if qty_tgt >= 2:
                    continue

                # Ambil status ToC dari file ToC
                toc_class = get_toc_status(item_name, sku)
                if not toc_class or toc_class.strip() == "":
                    toc_class = "UNKNOWN / NO TOC"
                else:
                    toc_class = toc_class.strip().upper()

                # Syarat 2: Rekomendasi RTO (stok Surabaya dibagi 3, minimal 3 pcs stok Surabaya)
                rekomendasi_rto = qty_sby // 3
                if rekomendasi_rto <= 0:
                    continue

                # Ambil riwayat penjualan cabang target
                sales_tgt = sales_pool_sku.get(sku, sales_pool_sku.get(normalize_sku_key(sku), 0))
                if sales_tgt == 0 and item_name:
                    sales_tgt = sales_pool_art.get(norm_text(item_name), 0)

                records.append({
                    "SKU": sku,
                    "ITEM NAME": item_name,
                    "SUB KATEGORI": sub_kat,
                    "QTY SURABAYA": qty_sby,
                    f"QTY {target_branch}": qty_tgt,
                    f"SALES {target_branch}": sales_tgt,
                    "LAST ToC": toc_class,
                    "REKOMENDASI RTO": rekomendasi_rto
                })

            df_result = pd.DataFrame(records)
            if not df_result.empty:
                df_result = df_result.sort_values(by="REKOMENDASI RTO", ascending=False).reset_index(drop=True)

            # Daftar unik untuk opsi filter dropdown
            unique_subs = sorted([
                str(s).strip().upper() for s in df_result["SUB KATEGORI"].unique()
                if pd.notna(s) and str(s).strip() not in ["", "NAN", "NONE", "-", "UNKNOWN"]
            ]) if not df_result.empty else []

            unique_tocs = sorted([
                str(t).strip().upper() for t in df_result["LAST ToC"].unique()
                if pd.notna(t) and str(t).strip() not in ["", "NAN", "NONE", "-"]
            ]) if not df_result.empty else []

            self.rto_dec_sub_list.set(unique_subs)
            self.rto_dec_toc_list.set(unique_tocs)
            self._raw_df_rto_dec_base = df_result.copy()

            # Terapkan filter awal (Semua data aktif)
            self.apply_rto_dec_combined_filter([], [])
            self.rto_dec_processed.set(True)

            return True, f"Analisis Berhasil! Mengambil dari Google Spreadsheet: Ditemukan {len(df_result)} SKU rekomendasi RTO untuk {target_branch}."
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Terjadi kesalahan saat proses analisis: {str(e)}"

    # 🌟 METODE FILTER TERPADU (DENGAN ISOLASI REAKTIF)
    def apply_rto_dec_combined_filter(self, subs, tocs):
        self.rto_dec_selected_subs.set(subs if subs else [])
        self.rto_dec_selected_tocs.set(tocs if tocs else [])
        self._apply_combined_rto_dec_filters()

    def apply_rto_dec_sub_filter(self, selected_subs):
        self.rto_dec_selected_subs.set(selected_subs if selected_subs else [])
        self._apply_combined_rto_dec_filters()

    def apply_rto_dec_toc_filter(self, selected_tocs):
        self.rto_dec_selected_tocs.set(selected_tocs if selected_tocs else [])
        self._apply_combined_rto_dec_filters()

    def _apply_combined_rto_dec_filters(self):
        if self._raw_df_rto_dec_base.empty:
            return

        # 🌟 Isolasi pembacaan agar tidak memicu reactive loop pada effect
        with reactive.isolate():
            selected_subs = self.rto_dec_selected_subs()
            selected_tocs = self.rto_dec_selected_tocs()

            df = self._raw_df_rto_dec_base.copy()

            # 1. Filter Sub Kategori
            if selected_subs and len(selected_subs) > 0:
                clean_subs = [str(x).strip().upper() for x in selected_subs if str(x).strip() != ""]
                if clean_subs:
                    df = df[df["SUB KATEGORI"].isin(clean_subs)].copy()

            # 2. Filter ToC (Turnover Class)
            if selected_tocs and len(selected_tocs) > 0:
                clean_tocs = [str(x).strip().upper() for x in selected_tocs if str(x).strip() != ""]
                if clean_tocs:
                    df = df[df["LAST ToC"].isin(clean_tocs)].copy()

            self.rto_dec_total_sku.set(len(df))
            self.rto_dec_total_qty_rto.set(int(df["REKOMENDASI RTO"].sum()) if not df.empty else 0)
            self.rto_dec_total_qty_sby.set(int(df["QTY SURABAYA"].sum()) if not df.empty else 0)

            self._raw_df_rto_dec = df.copy()
            self.df_rto_dec_headers.set(df.columns.tolist() if not df.empty else [])
            self.df_rto_dec_rows.set(df.fillna("").astype(str).values.tolist() if not df.empty else [])

    # ==========================================================================
    # LOGIKA RELOC KOLI TO KOLI (DARI SUPABASE stock_live_cache)
    # ==========================================================================
    # ==========================================================================
    # LOGIKA RELOC KOLI TO KOLI (GOOGLE SPREADSHEET + DELTA VS PREV)
    # ==========================================================================
    def _parse_reloc_koli_df(self, df_all: pd.DataFrame):
        """Mengolah DataFrame stok gabungan menjadi (df_bin_base, df_items_kl12, df_other_base)."""
        import re

        if df_all is None or df_all.empty:
            return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

        col_bin = df_all.columns[1]
        col_sku = df_all.columns[2]
        col_brand = df_all.columns[3]
        col_item = df_all.columns[4]
        col_var = df_all.columns[5]
        col_sub = df_all.columns[6]
        col_qty = df_all.columns[9]

        qty_str = df_all[col_qty].fillna("0").astype(str).str.strip().str.replace(",", "", regex=False)

        df_clean = pd.DataFrame({
            "CABANG": df_all["CABANG"].astype(str).str.strip().str.upper(),
            "BIN": df_all[col_bin].fillna("").astype(str).str.strip().str.upper(),
            "SKU": df_all[col_sku].fillna("").astype(str).str.strip().str.upper().str.replace(r"\.0$", "", regex=True),
            "BRAND": df_all[col_brand].fillna("-").astype(str).str.strip().str.upper(),
            "ITEM NAME": df_all[col_item].fillna("-").astype(str).str.strip(),
            "VARIANT": df_all[col_var].fillna("-").astype(str).str.strip().str.upper(),
            "SUB KATEGORI": df_all[col_sub].fillna("-").astype(str).str.strip().str.upper(),
            "QTY": pd.to_numeric(qty_str, errors="coerce").fillna(0).astype(int)
        })

        mask_koli = df_clean["BIN"].str.contains(r"KL|KOLI", na=False, regex=True)
        df_koli = df_clean[mask_koli & (df_clean["QTY"] > 0)].copy()

        if df_koli.empty:
            return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

        def classify_koli_bin(bin_name: str):
            b = str(bin_name).strip().upper()
            if re.search(r"(?:KL|KOLI)\s*2(?![0-9])", b):
                return "KL2", 12
            elif re.search(r"(?:KL|KOLI)\s*1(?![0-9])", b):
                return "KL1", 6
            return "LAINNYA", 0

        cls_res = df_koli["BIN"].apply(classify_koli_bin)
        df_koli["TIPE_CODE"] = [x[0] for x in cls_res]
        df_koli["WAJIB GENAP"] = [x[1] for x in cls_res]
        df_koli["TIPE KOLI"] = df_koli["TIPE_CODE"].map({
            "KL1": "KL1 (WAJIB 6)",
            "KL2": "KL2 (WAJIB 12)",
            "LAINNYA": "KL/KOLI LAINNYA"
        })

        bin_records = []
        other_records = []

        for (cab, bn), grp in df_koli.groupby(["CABANG", "BIN"], as_index=False):
            tipe_code = grp["TIPE_CODE"].iloc[0]
            tipe_lbl = grp["TIPE KOLI"].iloc[0]
            target_qty = int(grp["WAJIB GENAP"].iloc[0])
            total_qty = int(grp["QTY"].sum())
            sku_cnt = int(grp["SKU"].nunique())
            brands_str = ", ".join(sorted([b for b in grp["BRAND"].unique() if b not in ["", "-", "NAN"]])) or "-"
            sku_preview = ", ".join([f"{r['SKU']} ({r['QTY']})" for _, r in grp.head(5).iterrows()])
            if len(grp) > 5:
                sku_preview += f" ... (+{len(grp) - 5} SKU)"

            if tipe_code in ("KL1", "KL2"):
                selisih = total_qty - target_qty
                if selisih == 0:
                    status_txt = "✅ GENAP (SESUAI)"
                    perlu_reloc = False
                    ket = f"Sudah genap {target_qty} pcs"
                elif selisih < 0:
                    status_txt = "🚨 PERLU RELOC (KURANG)"
                    perlu_reloc = True
                    ket = f"Kurang {abs(selisih)} pcs untuk genap {target_qty}"
                else:
                    status_txt = "⚠️ PERLU RELOC (LEBIH)"
                    perlu_reloc = True
                    ket = f"Lebih {selisih} pcs dari kapasitas {target_qty}"

                bin_records.append({
                    "CABANG": cab,
                    "BIN": bn,
                    "TIPE_CODE": tipe_code,
                    "TIPE KOLI": tipe_lbl,
                    "WAJIB GENAP": target_qty,
                    "QTY SAAT INI": total_qty,
                    "SELISIH": selisih,
                    "JUMLAH SKU": sku_cnt,
                    "BRAND": brands_str,
                    "STATUS": status_txt,
                    "KETERANGAN": ket,
                    "DETAIL ISI (SKU & QTY)": sku_preview,
                    "PERLU_RELOC": perlu_reloc
                })
            else:
                other_records.append({
                    "CABANG": cab,
                    "BIN": bn,
                    "TIPE KOLI": tipe_lbl,
                    "QTY SAAT INI": total_qty,
                    "JUMLAH SKU": sku_cnt,
                    "BRAND": brands_str,
                    "DETAIL ISI (SKU & QTY)": sku_preview
                })

        df_bin_base = pd.DataFrame(bin_records)
        df_other_base = pd.DataFrame(other_records)

        df_items_kl12 = df_koli[df_koli["TIPE_CODE"].isin(["KL1", "KL2"])].copy()
        if not df_bin_base.empty and not df_items_kl12.empty:
            bin_tot_map = df_bin_base.set_index(["CABANG", "BIN"])[["QTY SAAT INI", "STATUS", "PERLU_RELOC"]].to_dict("index")
            df_items_kl12["TOTAL QTY BIN"] = [
                bin_tot_map.get((c, b), {}).get("QTY SAAT INI", 0)
                for c, b in zip(df_items_kl12["CABANG"], df_items_kl12["BIN"])
            ]
            df_items_kl12["STATUS BIN"] = [
                bin_tot_map.get((c, b), {}).get("STATUS", "-")
                for c, b in zip(df_items_kl12["CABANG"], df_items_kl12["BIN"])
            ]
            df_items_kl12["PERLU_RELOC"] = [
                bin_tot_map.get((c, b), {}).get("PERLU_RELOC", False)
                for c, b in zip(df_items_kl12["CABANG"], df_items_kl12["BIN"])
            ]

        return df_bin_base, df_items_kl12, df_other_base

    def _calc_reloc_koli_metrics(self, df_bin: pd.DataFrame) -> dict:
        if df_bin is None or df_bin.empty:
            return {
                "tot_bin": 0, "genap_cnt": 0, "reloc_cnt": 0,
                "pct_genap": 0.0, "pct_reloc": 0.0,
                "kl1_tot": 0, "kl1_gen": 0, "kl1_rel": 0, "kl1_pct_ok": 0.0,
                "kl2_tot": 0, "kl2_gen": 0, "kl2_rel": 0, "kl2_pct_ok": 0.0
            }

        tot_bin = len(df_bin)
        reloc_cnt = int(df_bin["PERLU_RELOC"].sum())
        genap_cnt = tot_bin - reloc_cnt
        pct_genap = round((genap_cnt / tot_bin * 100.0), 1) if tot_bin > 0 else 0.0
        pct_reloc = round((reloc_cnt / tot_bin * 100.0), 1) if tot_bin > 0 else 0.0

        df_kl1 = df_bin[df_bin["TIPE_CODE"] == "KL1"]
        df_kl2 = df_bin[df_bin["TIPE_CODE"] == "KL2"]

        kl1_tot = len(df_kl1)
        kl1_rel = int(df_kl1["PERLU_RELOC"].sum()) if kl1_tot > 0 else 0
        kl1_gen = kl1_tot - kl1_rel
        kl1_pct_ok = round((kl1_gen / kl1_tot * 100.0), 1) if kl1_tot > 0 else 0.0

        kl2_tot = len(df_kl2)
        kl2_rel = int(df_kl2["PERLU_RELOC"].sum()) if kl2_tot > 0 else 0
        kl2_gen = kl2_tot - kl2_rel
        kl2_pct_ok = round((kl2_gen / kl2_tot * 100.0), 1) if kl2_tot > 0 else 0.0

        return {
            "tot_bin": tot_bin, "genap_cnt": genap_cnt, "reloc_cnt": reloc_cnt,
            "pct_genap": pct_genap, "pct_reloc": pct_reloc,
            "kl1_tot": kl1_tot, "kl1_gen": kl1_gen, "kl1_rel": kl1_rel, "kl1_pct_ok": kl1_pct_ok,
            "kl2_tot": kl2_tot, "kl2_gen": kl2_gen, "kl2_rel": kl2_rel, "kl2_pct_ok": kl2_pct_ok
        }

    def load_reloc_koli_from_gsheet(self, force_refresh: bool = True):
        """
        Mengambil data stok NEW & PREV dari Google Spreadsheet (tanpa Supabase):
        - STOCK SURABAYA & STOCK SURABAYA PREV
        - STOCK ONLINE HUB SBY & STOCK ONLINE HUB SBY PREV
        """
        try:
            xl = self._get_gsheet_workbook_xlsx(force_refresh=force_refresh)

            curr_parts = []
            prev_parts = []

            df_sby_raw = self._read_gsheet_tab_df(xl, "STOCK SURABAYA")
            if not df_sby_raw.empty:
                df_sby_std = self._standardize_to_manual_excel_format(df_sby_raw)
                if not df_sby_std.empty:
                    df_sby_std["CABANG"] = "JEZ SURABAYA"
                    curr_parts.append(df_sby_std)

            df_hub_raw = self._read_gsheet_tab_df(xl, "STOCK ONLINE HUB SBY")
            if not df_hub_raw.empty:
                df_hub_std = self._standardize_to_manual_excel_format(df_hub_raw)
                if not df_hub_std.empty:
                    df_hub_std["CABANG"] = "ONLINE HUB SURABAYA"
                    curr_parts.append(df_hub_std)

            if not curr_parts:
                return False, (
                    "Gagal membaca tab 'STOCK SURABAYA' dari Google Spreadsheet! "
                    "Pastikan akses Share Spreadsheet 'Anyone with the link (Viewer)' aktif."
                )

            df_curr_all = pd.concat(curr_parts, ignore_index=True)

            # Baca data PREV untuk kalkulasi Delta
            df_sby_prev_raw = self._read_gsheet_tab_df(xl, "STOCK SURABAYA PREV")
            if not df_sby_prev_raw.empty:
                df_sby_prev_std = self._standardize_to_manual_excel_format(df_sby_prev_raw)
                if not df_sby_prev_std.empty:
                    df_sby_prev_std["CABANG"] = "JEZ SURABAYA"
                    prev_parts.append(df_sby_prev_std)

            df_hub_prev_raw = self._read_gsheet_tab_df(xl, "STOCK ONLINE HUB SBY PREV")
            if not df_hub_prev_raw.empty:
                df_hub_prev_std = self._standardize_to_manual_excel_format(df_hub_prev_raw)
                if not df_hub_prev_std.empty:
                    df_hub_prev_std["CABANG"] = "ONLINE HUB SURABAYA"
                    prev_parts.append(df_hub_prev_std)

            df_bin_base, df_items_kl12, df_other_base = self._parse_reloc_koli_df(df_curr_all)
            if prev_parts:
                df_prev_all = pd.concat(prev_parts, ignore_index=True)
                df_prev_bin_base, _, _ = self._parse_reloc_koli_df(df_prev_all)
            else:
                df_prev_bin_base = pd.DataFrame()

            ts_sby = self._get_snapshot_log_time(xl, "SURABAYA")
            ts_hub = self._get_snapshot_log_time(xl, "ONL_SBY")
            log_ts = max([t for t in [ts_sby, ts_hub] if t], default="")
            sync_str = (log_ts + " WIB") if log_ts else datetime.now(WIB).strftime("%Y-%m-%d %H:%M:%S WIB")

            has_hub_prev = not df_hub_prev_raw.empty
            if df_prev_bin_base.empty:
                prev_lbl = "Belum ada PREV"
            elif has_hub_prev:
                prev_lbl = "STOCK SURABAYA PREV + STOCK ONLINE HUB SBY PREV"
            else:
                prev_lbl = "STOCK SURABAYA PREV"

            self._raw_df_rk_bin_base = df_bin_base
            self._raw_df_rk_prev_bin_base = df_prev_bin_base
            self._raw_df_rk_item_base = df_items_kl12
            self._raw_df_rk_other_base = df_other_base
            self.rk_last_sync.set(sync_str)
            self.rk_has_prev.set(not df_prev_bin_base.empty)
            self.rk_prev_label.set(prev_lbl)

            self.apply_reloc_koli_filters()
            self.rk_processed.set(True)

            tot_b = self.rk_total_bin()
            rel_b = self.rk_reloc_bin()
            return True, f"Sinkronisasi Reloc Koli dari Spreadsheet berhasil! ({tot_b:,} BIN KL1/KL2 dicek, {rel_b:,} BIN perlu reloc)"
        except Exception as e:
            import traceback
            traceback.print_exc()
            return False, f"Gagal memproses Reloc Koli: {str(e)}"

    def load_reloc_koli_from_supabase(self):
        """Alias kompatibilitas -> diarahkan ke Google Spreadsheet."""
        return self.load_reloc_koli_from_gsheet(force_refresh=True)

    def apply_reloc_koli_filters(self, branch_filter=None, type_filter=None):
        """Menerapkan filter Cabang & Tipe Koli serta menghitung metrik + delta vs PREV."""
        if branch_filter is not None:
            self.rk_filter_branch.set(branch_filter)
        if type_filter is not None:
            self.rk_filter_type.set(type_filter)

        f_br = self.rk_filter_branch()
        f_tp = self.rk_filter_type()

        df_bin = self._raw_df_rk_bin_base.copy()
        df_prev_bin = self._raw_df_rk_prev_bin_base.copy()
        df_item = self._raw_df_rk_item_base.copy()
        df_other = self._raw_df_rk_other_base.copy()

        def apply_flt(df_target, has_type=True):
            if df_target is None or df_target.empty:
                return pd.DataFrame()
            d = df_target.copy()
            if f_br != "SEMUA" and "CABANG" in d.columns:
                d = d[d["CABANG"] == f_br].copy()
            if has_type and f_tp != "SEMUA" and "TIPE_CODE" in d.columns:
                d = d[d["TIPE_CODE"] == f_tp].copy()
            return d

        df_bin = apply_flt(df_bin, has_type=True)
        df_prev_bin = apply_flt(df_prev_bin, has_type=True)
        df_item = apply_flt(df_item, has_type=True)
        df_other = apply_flt(df_other, has_type=False)

        curr_m = self._calc_reloc_koli_metrics(df_bin)

        self.rk_total_bin.set(curr_m["tot_bin"])
        self.rk_genap_bin.set(curr_m["genap_cnt"])
        self.rk_reloc_bin.set(curr_m["reloc_cnt"])
        self.rk_pct_genap.set(curr_m["pct_genap"])
        self.rk_pct_reloc.set(curr_m["pct_reloc"])
        self.rk_kl1_total.set(curr_m["kl1_tot"])
        self.rk_kl1_genap.set(curr_m["kl1_gen"])
        self.rk_kl1_reloc.set(curr_m["kl1_rel"])
        self.rk_kl2_total.set(curr_m["kl2_tot"])
        self.rk_kl2_genap.set(curr_m["kl2_gen"])
        self.rk_kl2_reloc.set(curr_m["kl2_rel"])
        self.rk_other_bin.set(len(df_other) if not df_other.empty else 0)

        # Kalkulasi Delta vs PREV + Rincian Perubahan per BIN
        delta_rows = []
        if self.rk_has_prev() and not self._raw_df_rk_prev_bin_base.empty:
            prev_m = self._calc_reloc_koli_metrics(df_prev_bin)
            self.rk_delta_total_bin.set(curr_m["tot_bin"] - prev_m["tot_bin"])
            self.rk_delta_genap_bin.set(curr_m["genap_cnt"] - prev_m["genap_cnt"])
            self.rk_delta_reloc_bin.set(curr_m["reloc_cnt"] - prev_m["reloc_cnt"])
            self.rk_delta_pct_genap.set(round(curr_m["pct_genap"] - prev_m["pct_genap"], 1))
            self.rk_delta_pct_reloc.set(round(curr_m["pct_reloc"] - prev_m["pct_reloc"], 1))
            self.rk_delta_kl1_pct_ok.set(round(curr_m["kl1_pct_ok"] - prev_m["kl1_pct_ok"], 1))
            self.rk_delta_kl2_pct_ok.set(round(curr_m["kl2_pct_ok"] - prev_m["kl2_pct_ok"], 1))

            curr_map = {} if df_bin.empty else {(r["CABANG"], r["BIN"]): r for _, r in df_bin.iterrows()}
            prev_map = {} if df_prev_bin.empty else {(r["CABANG"], r["BIN"]): r for _, r in df_prev_bin.iterrows()}

            for key in sorted(set(curr_map.keys()) | set(prev_map.keys())):
                c = curr_map.get(key)
                p = prev_map.get(key)
                cab, bn = key

                q_p = int(p["QTY SAAT INI"]) if p is not None else 0
                q_c = int(c["QTY SAAT INI"]) if c is not None else 0
                rel_p = bool(p["PERLU_RELOC"]) if p is not None else None
                rel_c = bool(c["PERLU_RELOC"]) if c is not None else None
                tipe_lbl = (c["TIPE KOLI"] if c is not None else p["TIPE KOLI"])

                if p is None and c is not None:
                    st_chg = "🆕 BIN KOLI BARU (PERLU RELOC)" if rel_c else "🆕 BIN KOLI BARU (GENAP)"
                elif c is None and p is not None:
                    st_chg = "🗑️ BIN KOLI KOSONG / HABIS"
                elif rel_p and not rel_c:
                    st_chg = "✅ SELESAI RELOC (SUDAH GENAP)"
                elif (not rel_p) and rel_c:
                    st_chg = "🚨 BARU JADI PERLU RELOC"
                elif q_c != q_p:
                    st_chg = "🔄 QTY ISI BIN BERUBAH"
                else:
                    continue

                delta_rows.append({
                    "CABANG": cab,
                    "BIN": bn,
                    "TIPE KOLI": tipe_lbl,
                    "QTY PREV": q_p,
                    "QTY SEKARANG": q_c,
                    "SELISIH QTY": f"{q_c - q_p:+d}",
                    "PERUBAHAN STATUS": st_chg
                })
        else:
            self.rk_delta_total_bin.set(0)
            self.rk_delta_genap_bin.set(0)
            self.rk_delta_reloc_bin.set(0)
            self.rk_delta_pct_genap.set(0.0)
            self.rk_delta_pct_reloc.set(0.0)
            self.rk_delta_kl1_pct_ok.set(0.0)
            self.rk_delta_kl2_pct_ok.set(0.0)

        bin_cols_disp = [
            "CABANG", "BIN", "TIPE KOLI", "WAJIB GENAP", "QTY SAAT INI",
            "SELISIH", "JUMLAH SKU", "BRAND", "STATUS", "KETERANGAN", "DETAIL ISI (SKU & QTY)"
        ]
        item_cols_disp = [
            "CABANG", "BIN", "TIPE KOLI", "SKU", "BRAND", "ITEM NAME",
            "VARIANT", "SUB KATEGORI", "QTY", "TOTAL QTY BIN", "WAJIB GENAP", "STATUS BIN"
        ]
        delta_cols_disp = ["CABANG", "BIN", "TIPE KOLI", "QTY PREV", "QTY SEKARANG", "SELISIH QTY", "PERUBAHAN STATUS"]

        if not df_bin.empty:
            df_reloc = df_bin[df_bin["PERLU_RELOC"]].sort_values(
                by=["CABANG", "TIPE KOLI", "QTY SAAT INI", "BIN"], ascending=[True, True, True, True]
            )[bin_cols_disp].reset_index(drop=True)
            df_genap = df_bin[~df_bin["PERLU_RELOC"]].sort_values(
                by=["CABANG", "TIPE KOLI", "BIN"]
            )[bin_cols_disp].reset_index(drop=True)
        else:
            df_reloc = pd.DataFrame(columns=bin_cols_disp)
            df_genap = pd.DataFrame(columns=bin_cols_disp)

        if not df_item.empty:
            df_detail = df_item[df_item["PERLU_RELOC"]].sort_values(
                by=["CABANG", "BIN", "SKU"]
            )[item_cols_disp].reset_index(drop=True)
        else:
            df_detail = pd.DataFrame(columns=item_cols_disp)

        df_delta = pd.DataFrame(delta_rows) if delta_rows else pd.DataFrame(columns=delta_cols_disp)

        self._raw_df_rk_reloc = df_reloc
        self._raw_df_rk_detail = df_detail
        self._raw_df_rk_genap = df_genap
        self._raw_df_rk_other = df_other
        self._raw_df_rk_delta = df_delta

        self.df_rk_reloc_headers.set(df_reloc.columns.tolist())
        self.df_rk_reloc_rows.set(df_reloc.fillna("").astype(str).values.tolist() if not df_reloc.empty else [])

        self.df_rk_detail_headers.set(df_detail.columns.tolist())
        self.df_rk_detail_rows.set(df_detail.fillna("").astype(str).values.tolist() if not df_detail.empty else [])

        self.df_rk_genap_headers.set(df_genap.columns.tolist())
        self.df_rk_genap_rows.set(df_genap.fillna("").astype(str).values.tolist() if not df_genap.empty else [])

        self.df_rk_other_headers.set(df_other.columns.tolist() if not df_other.empty else ["CABANG", "BIN", "TIPE KOLI", "QTY SAAT INI", "JUMLAH SKU", "BRAND", "DETAIL ISI (SKU & QTY)"])
        self.df_rk_other_rows.set(df_other.fillna("").astype(str).values.tolist() if not df_other.empty else [])

        self.df_rk_delta_headers.set(delta_cols_disp)
        self.df_rk_delta_rows.set(df_delta.fillna("").astype(str).values.tolist() if not df_delta.empty else [])
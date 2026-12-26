import io
import time
import os
import re
import tempfile
import asyncio
from datetime import datetime
import pandas as pd
from config import get_supabase, safe_int
from shiny import App, Inputs, Outputs, Session, reactive, render, ui
from state import AppState
from views import (
    CUSTOM_HEAD, static_loading_spinner, success_modal, error_modal,
    render_clean_table, metric_box, dark_metric_box, BRANCH_BIN_MAPPING, 
    custom_uploader_box, compare_system_view, stock_minus_view, stock_opname_view,
    putaway_view, main_dashboard_view, sidebar, ongkir_tab2_view, compare_rto_view, 
    justification_so_view, cycle_count_view, login_page, ppa_audit_view, 
    cycle_count_analyzer_view, global_header, cross_check_real_system_view,
    balancing_stock_view, physical_inventory_list_view, validation_barcode_sku_view, percentage_display_view,excel_practice_view,
    auditor_view, memo_pengajuan_view, warehouse_activity_monitor_view, compliance_audit_view, instock_validation_view, target_progress_view, fdr_controller_view,
    cycle_count_monitoring_view, store_leader_rto_decision_view, reloc_koli_to_koli_view
)

app_ui = ui.page_fluid(
    CUSTOM_HEAD,
    static_loading_spinner(),
    ui.output_ui("global_success_modal_ui"),
    ui.output_ui("global_error_modal_ui"),
    ui.output_ui("main_root_container"),
    title="ZKN WAREHOUSE ERP",  # <-- TAMBAHKAN INI AGAR SHINY TIDAK MENGGANTI KE 'Shiny App'
    style="padding: 0; margin: 0; background-color: #111318;"
)

def build_full_report_bytes(sheets_list: list) -> bytes:
    import io
    import re
    import pandas as pd

    buf = io.BytesIO()
    seen_sheets = set()
    valid = []
    illegal_xml_re = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')

    for raw_title, df in sheets_list:
        if df is None or not isinstance(df, pd.DataFrame) or df.empty:
            continue

        clean_title = re.sub(r'[\\/*?:\[\]]', '', str(raw_title))[:31].strip() or "Sheet"
        base = clean_title[:28]
        n = 1
        while clean_title.upper() in seen_sheets:
            clean_title = f"{base}_{n}"
            n += 1
        seen_sheets.add(clean_title.upper())

        # Buang kolom duplikat jika ada (agar tidak AttributeError)
        df_clean = df.loc[:, ~df.columns.duplicated()].copy()

        # Ringankan Sheet 2 (Stock System): Buang baris yang Qty System == 0 agar file cepat dan tidak berat
        if any(k in clean_title.upper() for k in ["STOCK_SYSTEM", "STOCK SYSTEM"]):
            qty_col = next((c for c in df_clean.columns if "QTY" in str(c).upper()), None)
            if qty_col:
                # Ambil hanya yang ada stok atau minus
                df_clean = df_clean[df_clean[qty_col] != 0].copy()

        # Bersihkan karakter ilegal XML & format tanggal
        for col in df_clean.columns:
            if pd.api.types.is_datetime64_any_dtype(df_clean[col]):
                df_clean[col] = df_clean[col].astype(str)
            elif df_clean[col].dtype == object or pd.api.types.is_string_dtype(df_clean[col]):
                df_clean[col] = df_clean[col].fillna("").astype(str).str.replace(illegal_xml_re, '', regex=True)

        valid.append((clean_title, df_clean))

    if not valid:
        valid = [("INFO", pd.DataFrame({"STATUS": ["Belum ada step yang dijalankan atau data kosong."]}))]

    # Tulis langsung ke RAM buffer (Sangat stabil, cepat, dan tidak butuh file di disk)
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        for title, df in valid:
            df.to_excel(writer, sheet_name=title, index=False)

    buf.seek(0)
    return buf.getvalue()
        
def server(input: Inputs, output: Outputs, session: Session):
    state = AppState()
    _last_filter_state = {"c_brands": [], "c_subs": [], "c_bins": []}
    
    @reactive.Effect
    @reactive.event(input.close_success_modal_event)
    def _on_close_success_modal():
        state.show_success_modal.set(False)

    @reactive.Effect
    @reactive.event(input.change_filter_tgl_start)
    def _update_filter_tgl_start():
        state.filter_tgl_start.set(input.change_filter_tgl_start())

    @reactive.Effect
    @reactive.event(input.change_filter_tgl_end)
    def _update_filter_tgl_end():
        state.filter_tgl_end.set(input.change_filter_tgl_end())

    @reactive.Effect
    @reactive.event(input.btn_reset_filter_tgl)
    def _reset_filter_tgl():
        state.filter_tgl_start.set("")
        state.filter_tgl_end.set("")

    @reactive.Effect
    @reactive.event(input.btn_toggle_select_all)
    def _toggle_select_all():
        state.toggle_select_all_filtered()


    @reactive.Effect
    @reactive.event(input.close_error_modal_event)
    def _on_close_error_modal():
        state.show_error_modal.set(False)
        state.error_modal_message.set("")

    @render.ui
    def global_success_modal_ui():
        return success_modal(state.show_success_modal())

    @render.ui
    def global_error_modal_ui():
        return error_modal(state.show_error_modal(), state.error_modal_message())

    # Authentication & Navigation
    @render.ui
    def ongkir_tab2_dynamic_ui():
        return ongkir_tab2_view(state)

    # Authentication & Navigation
    @reactive.Effect
    @reactive.event(input.btn_submit_login)
    def _login_event():
        data = input.btn_submit_login()
        u, p = data.get("user", ""), data.get("pass", "")
        success, msg = state.handle_login(u, p)
        if success:
            state.load_ongkir_data()
            state.load_memo_data()
            state.load_auditor_history()
            state.load_compliance_history()
            state.load_targets_data()
            ui.notification_show(msg, type="message", duration=4)
        else:
            state.error_modal_message.set(msg)
            ui.notification_show(msg, type="error", duration=4)

    @reactive.Effect
    @reactive.event(input.btn_execute_logout)
    def _logout_event():
        state.logout()
        ui.notification_show("Anda telah keluar dari sistem.", type="warning", duration=4)

    SLUG_TO_MENU = {
        "database-ongkir-in-out": "Database Ongkir In/Out",
        "stock-minus": "Stock Minus",
        "putaway-system": "Putaway System",
        "compare-system": "Compare System",
        "cycle-count": "Cycle Count",
        "compare-rto": "Compare RTO",
        "stock-opname": "Stock Opname",
        "justification-so": "Justification SO",
        "cross-check-real-system": "Cross Check Real & System",
        "balancing-stock": "Balancing Stock",
        "physical-inventory-list": "Physical Inventory List",
        "validation-barcode-sku": "Validation Barcode SKU",
        "precentage-display": "Precentage Display",
        "percentage-display": "Percentage Display",
        "latihan-excel": "Latihan Excel",
        "excel-practice": "Latihan Excel",
        "form-auditor": "Form Auditor",
        "auditor-pack": "Form Auditor",
        "memo-pengajuan": "Memo Pengajuan",
        "warehouse-activity-monitor": "Warehouse Activity Monitor",
        "warehouse-monitoring": "Warehouse Activity Monitor",
        "ll01-monitor": "Warehouse Activity Monitor",
        "warehouse-compliance-audit": "Warehouse Compliance Audit",
        "instock-validation": "Instock Validation",
        "instock_validation": "Instock Validation",
        "refill-shelving": "Refill Shelving",
        "refill_shelving": "Refill Shelving",
        "reloc-koli-to-koli": "Reloc Koli to Koli",
        "reloc_koli_to_koli": "Reloc Koli to Koli",
        "target-progress": "Target Progress",
        "target_progress": "Target Progress",
        "fdr-controller": "FDR Controller",
        "fdr_controller": "FDR Controller",
        "cycle-count-monitoring": "Cycle Count Monitoring",
        "cycle_count_monitoring": "Cycle Count Monitoring",
        "store-leader-rto-decission": "Store Leader RTO Decission",
        "store-leader-rto-decision": "Store Leader RTO Decission"
    }

    # 1. Saat menu diklik di sidebar -> URL di browser otomatis berubah
    @reactive.Effect
    @reactive.event(input.select_menu_item)
    def _nav_event():
        menu = input.select_menu_item()
        state.set_main_menu(menu)
        # Update URL address bar tanpa refresh
        ui.insert_ui(
            ui.tags.script(f"window.updateUrlMenu('{menu}');"),
            selector="head",
            where="beforeEnd"
        )

    # 2. Saat web dibuka langsung lewat link spesifik (misal: #balancing-stock)
    @reactive.Effect
    @reactive.event(input.initial_url_hash)
    def _on_initial_hash_load():
        slug = input.initial_url_hash().lower().strip()
        if slug in SLUG_TO_MENU:
            state.set_main_menu(SLUG_TO_MENU[slug])

    

    @reactive.Effect
    @reactive.event(input.btn_toggle_sidebar)
    def _side_toggle(): state.toggle_sidebar()

    @reactive.Effect
    @reactive.event(input.toggle_dropdown_section)
    def _drop_toggle(): state.toggle_dropdown(input.toggle_dropdown_section())

    # Panduan & Logic Modal
   # ==========================================================================
    # MODAL PANDUAN & LOGIC LENGKAP UNTUK SELURUH MENU
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.btn_open_panduan_modal)
    def _panduan_modal():
        cur = state.main_menu()

        # 1. PANDUAN: CYCLE COUNT (ANALYZER)
        if cur == "Cycle Count":
            guide_body = ui.div(
                ui.tags.details(
                    ui.tags.summary("📋 Informasi Format File"),
                    ui.div(
                        ui.tags.strong("Format yang diharapkan:"),
                        ui.tags.ul(
                            ui.tags.li(ui.strong("FILTER:"), " Pilih Cabang, Sub Kategori, Brand, dan BIN System sesuai data yang dianalisa."),
                            ui.tags.li(ui.strong("1. DATA SCAN:"), " Kolom A = BIN, Kolom B = SKU, Kolom C = QTY SCAN."),
                            ui.tags.li(ui.strong("2. STOCK SYSTEM:"), " Download All Stock dari Multiple Adjustment (Pilih 'Termasuk yang sudah habis')."),
                            ui.tags.li(ui.strong("3. BIN COVERAGE:"), " Download dari Multiple Adjustment (Pilih 'Hanya ada di stock')."),
                            ui.tags.li(ui.strong("4. RECON REAL +:"), " Upload file hasil recon (Pastikan Kolom A bukan Number)."),
                            ui.tags.li(ui.strong("5. SYSTEM + RECON:"), " Upload file master audit hasil rekonsiliasi untuk generate Karantina.")
                        ),
                        class_="accordion-content"
                    ), open=True
                ),
                ui.tags.details(
                    ui.tags.summary("💡 Logic Thinking"),
                    ui.div(
                        ui.tags.strong("Alur Logika Cycle Count Analyzer:"),
                        ui.tags.ol(
                            ui.tags.li(ui.strong("REAL +:"), " QTY SCAN > QTY SYSTEM (Fokus pada data scan aktual fisik)."),
                            ui.tags.li(ui.strong("SYSTEM +:"), " QTY SYSTEM > QTY SCAN (Fokus pada data sistem yang belum terscan)."),
                            ui.tags.li(ui.strong("ALOKASI REAL +:"), " Mencari kover stok dari System + dan BIN Coverage (Status: FULL, PARTIAL, atau NO ALLOCATION)."),
                            ui.tags.li(ui.strong("RECON REPORT:"), " Item NO ALLOCATION otomatis ditarik untuk investigasi rekonsiliasi lanjutan."),
                            ui.tags.li(ui.strong("SET UP KARANTINA:"), " Item selisih (DIFF > 0) dimutasi ke BIN KARANTINA dengan note MISS LOCATION."),
                            ui.tags.li(ui.strong("MISS LOCATION REPORT:"), " Rekapitulasi total SKU & QTY yang mengalami salah letak lokasi.")
                        ),
                        class_="accordion-content"
                    ), open=True
                )
            )


        # 2. PANDUAN: COMPARE SYSTEM
        elif cur == "Compare System":
            guide_body = ui.div(
                ui.tags.details(
                    ui.tags.summary("📋 Sumber Data Otomatis (Google Spreadsheet)"),
                    ui.div(
                        ui.tags.ul(
                            ui.tags.li(ui.strong("Stock BEFORE vs AFTER:"), " Membandingkan total QTY SYSTEM per SKU pada H-1 jam 06.00 (BEFORE) vs H-1 jam 23.00 (AFTER)."),
                            ui.tags.li(ui.strong("PO:"), " Menggunakan kolom QTY RECEIVE."),
                            ui.tags.li(ui.strong("TRACKING:"), " Menghitung status DONE, DONE ONLINE, dan yang mengandung WAITING."),
                            ui.tags.li(ui.strong("TF IN & TF OUT:"), " Menghitung seluruh baris menggunakan kolom QTY TF."),
                            ui.tags.li(ui.strong("MUTASI:"), " Menghitung seluruh baris menggunakan kolom QTY MTS."),
                            ui.tags.li(ui.strong("ADJ:"), " Menghitung QTY SO - QTY SYS (+ untuk penambahan stok, - untuk pengurangan stok).")
                        ),
                        class_="accordion-content"
                    ), open=True
                ),
                ui.tags.details(
                    ui.tags.summary("💡 Route Pengecekan Selisih"),
                    ui.div(
                        ui.tags.ul(
                            ui.tags.li(ui.strong("Jika Penambahan Stock (+):"), " Cek PO ➔ TF IN ➔ MUTASI ➔ baru ADJUSTMENT (+)."),
                            ui.tags.li(ui.strong("Jika Pengurangan Stock (-):"), " Cek TRACKING ➔ TF OUT ➔ baru ADJUSTMENT (-).")
                        ),
                        class_="accordion-content"
                    ), open=True
                )
            )

        # 3. PANDUAN: LIST BIN CYCLE COUNT
        elif cur == "List Bin Cycle Count":
            guide_body = ui.div(
                ui.tags.details(
                    ui.tags.summary("📋 Informasi Format File"),
                    ui.div(
                        ui.tags.strong("Format yang diharapkan:"),
                        ui.tags.ul(
                            ui.tags.li("Upload file ", ui.strong("Multiple Adjustment"), " dari Jezpro."),
                            ui.tags.li("File minimal memiliki 10 kolom: Kolom B (BIN), Kolom C (SKU), Kolom G (Sub Kategori), Kolom H (Harga Jual), dan Kolom J (Qty System)."),
                            ui.tags.li("Gunakan filter interaktif untuk memilah berdasarkan Sub Kategori, Brand, atau Tiering Kategori Harga.")
                        ),
                        class_="accordion-content"
                    ), open=True
                )
            )

        # 4. PANDUAN: PUTAWAY & PICKING AUDIT LIST
        elif cur in ["Putaway & Picking Audit List", "Putaway & Picking Audit"]:
            guide_body = ui.div(
                ui.tags.details(
                    ui.tags.summary("📋 Format Dokumen Audit"),
                    ui.div(
                        ui.tags.ul(
                            ui.tags.li(ui.strong("1. File Sales:"), " Memeriksa data penjualan (Minimal hingga Kolom K / Qty Sales)."),
                            ui.tags.li(ui.strong("2. File RTO:"), " Memeriksa data retur keluar (Minimal hingga Kolom I / Qty RTO)."),
                            ui.tags.li(ui.strong("3. File Mutasi:"), " Memeriksa rantai perjalanan perpindahan BIN secara kronologis (Kolom A=Waktu, D=SKU, I=Bin Awal, M=Bin Tujuan)."),
                            ui.tags.li(ui.strong("4. Final Match BIN:"), " Menghasilkan irisan BIN yang mengalami Picking dan Putaway secara bersamaan.")
                        ),
                        class_="accordion-content"
                    ), open=True
                )
            )

        # 5. PANDUAN: STOCK MINUS
        elif cur == "Stock Minus":
            guide_body = ui.div(
                ui.tags.details(
                    ui.tags.summary("📋 Informasi Format File & Logic"),
                    ui.div(
                        ui.tags.ul(
                            ui.tags.li("Download file ", ui.strong("Multiple Adjustment"), " dari Jezpro dan pilih ", ui.strong("'Termasuk yang sudah habis'"), "."),
                            ui.tags.li("Sistem akan mendeteksi seluruh SKU dengan Qty System minus (-)."),
                            ui.tags.li("Sistem memprioritaskan penutupan stok minus dari BIN Prioritas (Staging Inbound/Outbound, Karantina, dll)."),
                            ui.tags.li("Jika stok minus terjadi di Toko, sistem akan memprioritaskan kover dari Gudang Lt.2, begitupun sebaliknya.")
                        ),
                        class_="accordion-content"
                    ), open=True
                )
            )

        # 6. PANDUAN: PUTAWAY SYSTEM
        elif cur == "Putaway System":
            guide_body = ui.div(
                ui.tags.details(
                    ui.tags.summary("📋 Format File Putaway"),
                    ui.div(
                        ui.tags.ul(
                            ui.tags.li(ui.strong("DATA SCAN PUTAWAY:"), " Kolom A = BIN, Kolom B = SKU, Kolom C = QTY SCAN."),
                            ui.tags.li(ui.strong("DATA ASAL BIN:"), " Sesuai format template Jezpro."),
                            ui.tags.li("Pilih Area Putaway terlebih dahulu (DC Lt.1, Lt.2, Lt.3, atau Jersey Zone) sebelum komparasi.")
                        ),
                        class_="accordion-content"
                    ), open=True
                )
            )

        # 7. PANDUAN: DATABASE ONGKIR
        elif cur in ["Database Ongkir In/Out", "Database Ongkir", "dashboard_ongkir"]:
            guide_body = ui.div(
                ui.tags.details(
                    ui.tags.summary("📋 Panduan Sumber Data & Upload Ongkir"),
                    ui.div(
                        ui.tags.ul(
                            ui.tags.li(ui.strong("Barang Datang (Otomatis Google Spreadsheet):"), " Ditarik dari sheet BARANG_DATANG_SURABAYA (Tanggal Kolom B, Supplier Kolom F, Ekspedisi Kolom G, Koli Kolom H, Nominal Ongkir Kolom I)."),
                            ui.tags.li(ui.strong("RTO - Input Manual:"), " Masukkan Supplier/Tujuan RTO, Ekspedisi, Total Koli, Total Biaya Ongkir, dan Tanggal Transaksi."),
                            ui.tags.li(ui.strong("RTO - Batch CSV Upload:"), " Format header CSV wajib: SUPPLIER, EKSPEDISI, TOTAL KOLI, ONGKIR, TANGGAL_JAM.")
                        ),
                        class_="accordion-content"
                    ), open=True
                )
            )

        elif cur == "Compare RTO":
            guide_body = ui.div(
                ui.tags.details(
                    ui.tags.summary("📋 Informasi Format File"),
                    ui.div(
                        ui.tags.strong("Format yang diharapkan:"),
                        ui.tags.ul(
                            ui.tags.li(ui.strong("DS RTO:"), " Kolom A = SKU, Kolom B = QTY SCAN."),
                            ui.tags.li(ui.strong("APPSHEET RTO:"), " Download Spreadsheet Rekap AppSheet sesuai sheet RTO yang dituju."),
                            ui.tags.li(ui.strong("UPLOAD HASIL CEK REAL:"), " Upload hasil rekonsiliasi yang sudah diisi real fisik."),
                            ui.tags.li(ui.strong("DRAFT RTO:"), " Download Draft RTO yang dibuat purchasing di awal.")
                        ),
                        class_="accordion-content"
                    ), open=True
                ),
                ui.tags.details(
                    ui.tags.summary("💡 Logic Thinking"),
                    ui.div(
                        ui.tags.strong("Alur Process Compare RTO (DS vs AppSheet vs Draft):"),
                        ui.tags.ol(
                            ui.tags.li("Compare SKU & QTY antara Data Scan (DS) vs AppSheet."),
                            ui.tags.li(ui.strong("Kelebihan Ambil:"), " QTY di DS > AppSheet. ", ui.strong("Kurang Ambil:"), " QTY di DS < AppSheet."),
                            ui.tags.li("Hasil rekonsiliasi dimasukkan untuk refresh sinkronisasi."),
                            ui.tags.li("Compare hasil AppSheet dengan Draft RTO Jezpro (Validasi QTY & BIN)."),
                            ui.tags.li("Status: ", ui.strong("OK"), ", ", ui.strong("Perlu Edit QTY Draft"), ", ", ui.strong("Perlu Edit BIN Draft"), ", ", ui.strong("Delete Item"), ", dan ", ui.strong("Add New"), "."),
                            ui.tags.li("Generate New Draft otomatis untuk upload balik ke Jezpro.")
                        ),
                        class_="accordion-content"
                    ), open=True
                )
            )

        elif cur == "Stock Opname":
            guide_body = ui.div(
                ui.tags.details(
                    ui.tags.summary("📋 Informasi Format File"),
                    ui.div(
                        ui.tags.strong("Format yang diharapkan:"),
                        ui.tags.ul(
                            ui.tags.li(ui.strong("FILTER:"), " Pilih Cabang, Sub Kategori, dan BIN System."),
                            ui.tags.li(ui.strong("1. DATA SCAN:"), " Kolom A = BIN, Kolom B = SKU, Kolom C = QTY SCAN."),
                            ui.tags.li(ui.strong("2. STOCK SYSTEM:"), " Download All Stock dari Multiple Adjustment (Termasuk yang sudah habis)."),
                            ui.tags.li(ui.strong("3. BIN COVERAGE:"), " Download All BIN & Karantina (Hanya ada di stock)."),
                            ui.tags.li(ui.strong("4. FINAL ADJ +:"), " Upload Real+ Recon, Cek Stock Adj+, dan File Staging Inbound."),
                            ui.tags.li(ui.strong("5. KARANTINA:"), " Upload System+ Recon dan Stock Cek Adj (-)."),
                            ui.tags.li(ui.strong("6. SUMMARY ADJ:"), " Laporan rekapitulasi finansial & QTY adjustment.")
                        ),
                        class_="accordion-content"
                    ), open=True
                ),
                ui.tags.details(
                    ui.tags.summary("💡 Logic Thinking"),
                    ui.div(
                        ui.tags.strong("Alur Logika Stock Opname Analyzer:"),
                        ui.tags.ol(
                            ui.tags.li(ui.strong("DS VS Stock System:"), " Real + (QTY Scan > Qty System), System + (Qty System > Qty Scan)."),
                            ui.tags.li(ui.strong("Alokasi Real +:"), " Cover stok ke BIN Coverage & System +."),
                            ui.tags.li(ui.strong("Recon Reports:"), " Validasi rekonsiliasi Real + & System Outstanding."),
                            ui.tags.li(ui.strong("Final Adjustment:"), " Sinkronisasi ke Staging Inbound untuk Multiple & Single Adj +."),
                            ui.tags.li(ui.strong("Set Up Karantina:"), " Selisih fisik positif (DIFF > 0) dimutasi ke BIN Karantina (Note: NOT FOUND)."),
                            ui.tags.li(ui.strong("Miss Location & Summary:"), " Evaluasi rekapitulasi salah letak dan net finansial value adjustment.")
                        ),
                        class_="accordion-content"
                    ), open=True
                )
            )

        elif cur == "Justification SO":
            # Helper untuk membuat tabel mini contoh kasus yang rapi
            def mini_tbl(headers, rows):
                th_list = [ui.tags.th(h, style="background: #E2E8F0; padding: 6px 10px; border: 1px solid #CBD5E0; font-size: 11px; text-align: center; color: #1A202C;") for h in headers]
                tr_list = []
                for r in rows:
                    td_list = [ui.tags.td(ui.HTML(str(c)), style="padding: 6px 10px; border: 1px solid #E2E8F0; font-size: 11px; text-align: center; color: #2D3748;") for c in r]
                    tr_list.append(ui.tags.tr(*td_list))
                return ui.tags.table(
                    ui.tags.thead(ui.tags.tr(*th_list)),
                    ui.tags.tbody(*tr_list),
                    style="border-collapse: collapse; width: 100%; margin: 8px 0; background: white; border-radius: 6px; overflow: hidden;"
                )

            guide_body = ui.div(

                # ==============================================================
                # PANDUAN MODE 1: JUSTIFIKASI REVERSAL
                # ==============================================================
                ui.tags.details(
                    ui.tags.summary("🔄 MODE 1: PANDUAN & LOGIKA JUSTIFIKASI REVERSAL (HISTORI PBI)"),
                    ui.div(
                        ui.div(
                            ui.p(ui.strong("Tujuan Mode Reversal:"), " Membuktikan apakah selisih stok bulan ini merupakan akibat dari kesalahan input penambahan/pengurangan di masa lalu (*Reversal Adjustment*) berdasarkan histori transaksi resmi PBI.", style="margin-bottom: 8px; color: #2D3748; font-size: 13px;"),
                            style="background: #EBF8FF; border-left: 4px solid #3182CE; padding: 10px 14px; border-radius: 6px; margin-bottom: 1rem;"
                        ),
                        ui.tags.strong("📋 Ketentuan File & Filter Tanggal:"),
                        ui.tags.ul(
                            ui.tags.li(ui.strong("Filter Tanggal PBI:"), " Sistem HANYA memeriksa data transaksi PBI pada rentang tanggal yang dipilih. Transaksi di luar rentang tanggal otomatis diabaikan 100%."),
                            ui.tags.li(ui.strong("File 1 (Multiple Adjustment):"), " File gabungan hasil SO (Real & System) yang berisi kolom SKU, Qty System, dan Qty SO."),
                            ui.tags.li(ui.strong("File 2 (File Adjustment PBI):"), " Laporan histori transaksi adjustment dari PBI dengan acuan kolom wajib:"),
                            ui.tags.ul(
                                ui.tags.li("Kolom A (Index 0): ", ui.code("No Adjustment")),
                                ui.tags.li("Kolom C (Index 2): ", ui.code("SKU")),
                                ui.tags.li("Kolom E (Index 4): ", ui.code("Datetime Transaksi")),
                                ui.tags.li("Kolom Q (Index 16): ", ui.code("Qty Adjustment"), " (+ berarti Adj Tambah, - berarti Adj Kurang)")
                            )
                        ),
                        ui.hr(style="margin: 10px 0; border-color: #CBD5E0;"),
                        ui.tags.strong("💡 Arti Hasil Status Justification Reversal:"),
                        ui.tags.ol(
                            ui.tags.li(ui.strong("KESALAHAN ADJUSMENT (REVERSAL EXACT MATCH):"), " Ditemukan 1 dokumen PBI masa lalu yang nilainya 100% pas (berlawanan tanda) dengan selisih sekarang. Dokumen tersebut sah sebagai biang keladi selisih."),
                            ui.tags.li(ui.strong("KESALAHAN ADJUSMENT (REVERSAL CUMULATIVE MATCH):"), " Total penjumlahan bersih (*net sum*) transaksi PBI di rentang tanggal tersebut nilainya persis sama dengan selisih saat ini."),
                            ui.tags.li(ui.strong("INDIKASI REVERSAL (LAST OPPOSITE ADJ: X):"), " Ditemukan transaksi adjustment berlawanan arah di PBI, namun nilainya tidak pas 1:1 (*over-adjustment* atau tersisa sebagian karena mutasi/sales lain)."),
                            ui.tags.li(ui.strong("BUKAN REVERSAL (ARAH TRANSAKSI TIDAK SESUAI):"), " Ada transaksi di PBI pada tanggal tersebut, tetapi arahnya searah/tidak dapat menjelaskan selisih saat ini. Selisih kemungkinan murni fisik hilang, salah taruh rak (*miss location*), atau salah picking."),
                            ui.tags.li(ui.strong("BUKAN REVERSAL (TIDAK ADA HISTORY PBI):"), " SKU ini sama sekali tidak pernah di-adjustment pada rentang tanggal yang dipilih.")
                        ),
                        ui.hr(style="margin: 10px 0; border-color: #CBD5E0;"),
                        ui.tags.strong("📊 Penjelasan Kolom Tambahan Hasil Reversal:"),
                        ui.tags.ul(
                            ui.tags.li(ui.strong("ADJUSTMENT +:"), " Total akumulasi kuantitas penambahan stok di PBI untuk SKU tersebut dalam periode filter."),
                            ui.tags.li(ui.strong("ADJUSTMENT -:"), " Total akumulasi kuantitas pengurangan stok di PBI untuk SKU tersebut dalam periode filter."),
                            ui.tags.li(ui.strong("NO ADJUSTMENT & TGL ADJUSTMENT:"), " Nomor dokumen dan waktu transaksi PBI yang teridentifikasi sebagai penyebab selisih.")
                        ),
                        class_="accordion-content"
                    ), open=True
                ),

                # --- SECTION 1: FORMAT FILE ---
                ui.tags.details(
                    ui.tags.summary("🔄 MODE 2: PANDUAN & LOGIKA JUSTIFIKASI NON REVERSAL"),
                    ui.div(
                        ui.tags.strong("Format yang diharapkan:"),
                        ui.tags.ul(
                            ui.tags.li(ui.strong("ADJUSTMENT FILE:"), " Gabungkan antara Multiple Adjustment ", ui.strong("(Plus)"), " dan ", ui.strong("(Minus)"), " dalam 1 File."),
                            ui.tags.li(ui.strong("SUMMARY STOCK:"), " Download dari ", ui.strong("JEZPRO"), " pada menu ", ui.strong("Dashboard Asset"), " (Store: ", ui.strong("JEZ SURABAYA"), ")."),
                            ui.tags.li(ui.strong("ALL DATA STOCK:"), " Upload file All data Stock (Multiple Adjustment) ", ui.strong("HANYA ADA STOCK"), "."),
                            ui.tags.li(ui.strong("DATA SCAN (Opsional):"), " Jika diupload maka perhitungan ", ui.strong("Real QTY"), " akan mengambil qty dari data scan dan apabila tidak diupload maka akan kembali ke perhitungan awal.")
                        ),
                        class_="accordion-content"
                    ), open=True
                ),

                # --- SECTION 2: 7 ATURAN LOGIKA LENGKAP & CONTOH KASUS ---
                ui.tags.details(
                    ui.tags.summary("💡 Logic Thinking (Justification) - 7 Aturan Lengkap"),
                    ui.div(
                        # Rumus Banner
                        ui.div(
                            ui.span("REAL QTY / HITUNGAN MANUAL ➡️ : ", style="font-weight: 800; color: #2C5282;"),
                            ui.span("BEGINNING STOCK + (TOTAL_STOCKIN + TOTAL TRF_IN) - (TOTAL SALES + TOTAL TRF_OUT + TOTAL DRAFT TRF_OUT)", style="font-weight: bold; font-family: monospace; color: #1A365D;"),
                            style="background: #EBF8FF; border-left: 4px solid #3182CE; padding: 10px 14px; border-radius: 6px; margin-bottom: 1rem;"
                        ),

                        # 1. Kesalahan System (Begin Stock Minus)
                        ui.div(
                            ui.h5("🛑 1. Kesalahan System (Begin Stock Minus)", style="font-weight: 800; color: #C53030; font-size: 13px; margin: 0 0 4px 0;"),
                            ui.tags.ul(
                                ui.tags.li(ui.strong("Kondisinya:"), " Stok SO lebih besar dari stok Sistem (ADJUSTMENT +), Tetapi ", ui.strong("Beginning Stock bernilai minus (di bawah 0)"), "."),
                                ui.tags.li(ui.strong("Artinya:"), " Sistem dari awal sudah error/bocor datanya karena mencatat stok minus yang artinya memang perlu dilakukan Adjustment +.")
                            ),
                            ui.p("Contoh Kasus:", style="font-weight: bold; margin: 4px 0 2px 0; font-size: 11px;"),
                            mini_tbl(
                                ["Stok SO", "Stok Sistem", "BEGINNING STOCK", "GAP ADJUSTMENT"],
                                [["10", "5", "<b style='color: #E53E3E;'>-2</b>", "0"]]
                            ),
                            style="background: #FFF5F5; padding: 10px; border-radius: 8px; border: 1px solid #FED7D7; margin-bottom: 0.75rem;"
                        ),

                        # 2. Kesalahan System (Ending Stock != Total Stock Multiple)
                        ui.div(
                            ui.h5("🛡️ 2. Kesalahan System (Ending Stock ≠ Total Stock dari Multiple)", style="font-weight: 800; color: #DD6B20; font-size: 13px; margin: 0 0 4px 0;"),
                            ui.tags.ul(
                                ui.tags.li(ui.strong("Kondisinya:"), " ", ui.code("GAP ADJUSTMENT"), " dan ", ui.code("BEGINNING STOCK"), " sama-sama nol. Total stock antara (", ui.strong("Ending Stock, Real Qty, Current Stock"), ") nilainya sama (senilai), tapi total stock di multiple (", ui.strong("QTY SYSTEM ALL"), ") malah lebih kecil dari stok akhir."),
                                ui.tags.li(ui.strong("Artinya:"), " Ada mismatch antara data di multiple dan summary sehingga menyebabkan adjustment +.")
                            ),
                            ui.p("Contoh Kasus:", style="font-weight: bold; margin: 4px 0 2px 0; font-size: 11px;"),
                            mini_tbl(
                                ["GAP ADJ", "BEGINNING STOCK", "ENDING / REAL / CURR STOCK", "QTY SYSTEM ALL"],
                                [["0", "0", "<b style='color: #3182CE;'>10 (Kembar)</b>", "<b style='color: #E53E3E;'>3 (Lebih Kecil)</b>"]]
                            ),
                            style="background: #FFFAF0; padding: 10px; border-radius: 8px; border: 1px solid #FEEBC8; margin-bottom: 0.75rem;"
                        ),

                        # 3. Kesalahan System (Miss Match Real QTY Manual dengan Ending Stock)
                        ui.div(
                            ui.h5("⚙️ 3. Kesalahan System (Miss Match Real QTY dengan Ending Stock/Current Stock)", style="font-weight: 800; color: #2B6CB0; font-size: 13px; margin: 0 0 4px 0;"),
                            ui.tags.ul(
                                ui.tags.li(ui.strong("Kondisinya:"), " Stok SO lebih besar dari stok Sistem (ADJUSTMENT +), tidak ada transaksi gantung (Draft TRF), tidak ada GAP ADJUSTMENT, ", ui.strong("TAPI hasil hitungan manual tidak match dengan nilai ENDING STOCK"), " di sistem."),
                                ui.tags.li(ui.strong("Detail Hitungan Manual:"), " BEGINNING STOCK + (TOTAL_STOCKIN + TOTAL TRF_IN) - (TOTAL SALES + TOTAL TRF_OUT)."),
                                ui.tags.li(ui.strong("Artinya:"), " Sistem salah hitung mutasi barang (hasil gabungan barang masuk dan keluar tidak sinkron dengan stok akhir).")
                            ),
                            ui.p("Contoh Kasus:", style="font-weight: bold; margin: 4px 0 2px 0; font-size: 11px;"),
                            mini_tbl(
                                ["BEGINNING", "STOCKIN + TRF_IN", "SALES + TRF_OUT", "Hitungan Manual", "ENDING STOCK"],
                                [["10", "5", "2", "<b style='color: #276749;'>13</b>", "<b style='color: #E53E3E;'>15 (Gak Match!)</b>"]]
                            ),
                            style="background: #EBF8FF; padding: 10px; border-radius: 8px; border: 1px solid #BEE3F8; margin-bottom: 0.75rem;"
                        ),

                        # 4. Kesalahan System (Stock System Lost)
                        ui.div(
                            ui.h5("💻 4. Kesalahan System (Stock System Lost)", style="font-weight: 800; color: #805AD5; font-size: 13px; margin: 0 0 4px 0;"),
                            ui.tags.ul(
                                ui.tags.li(ui.strong("Kondisinya:"), " Tidak ada GAP ADJUSTMENT (= 0), tapi ada selisih antara Sistem dan SO. Ketika selisih itu ditambah/dikurang ke master QTY SYSTEM ALL, hasilnya pas dengan CURRENT STOCK."),
                                ui.tags.li(ui.strong("Artinya:"), " Bug bawaan sistem yang membuat angka di layar tidak ter-update.")
                            ),
                            ui.p("Contoh Kasus:", style="font-weight: bold; margin: 4px 0 2px 0; font-size: 11px;"),
                            mini_tbl(
                                ["QTY SO", "QTY System", "Selisih (Diff)", "QTY SYSTEM ALL", "CURRENT STOCK"],
                                [
                                    ["12", "10", "<b>+2</b>", "15", "<b style='color: #276749;'>17 (15 + 2 Pas!)</b>"],
                                    ["8", "10", "<b>-2</b>", "15", "<b style='color: #276749;'>13 (15 - 2 Pas!)</b>"]
                                ]
                            ),
                            style="background: #FAF5FF; padding: 10px; border-radius: 8px; border: 1px solid #E9D8FD; margin-bottom: 0.75rem;"
                        ),

                        # 5. Cek Hasil Rekonsiliasi
                        ui.div(
                            ui.h5("🔍 5. Cek Hasil Rekonsiliasi", style="font-weight: 800; color: #D69E2E; font-size: 13px; margin: 0 0 4px 0;"),
                            ui.tags.ul(
                                ui.tags.li(ui.strong("Kondisinya:"), " Total stock di multiple (", ui.strong("QTY SYSTEM ALL"), ") ternyata pas/sama persis dengan ", ui.strong("CURRENT STOCK / ENDING STOCK"), "."),
                                ui.tags.li(ui.strong("Artinya:"), " Data sebenarnya aman dan sinkron secara total keseluruhan.")
                            ),
                            ui.p("Contoh Kasus:", style="font-weight: bold; margin: 4px 0 2px 0; font-size: 11px;"),
                            mini_tbl(
                                ["QTY SYSTEM ALL", "CURRENT STOCK", "ENDING STOCK"],
                                [["<b style='color: #276749;'>25</b>", "<b style='color: #276749;'>25</b>", "<b style='color: #276749;'>25</b>"]]
                            ),
                            style="background: #FFFFF0; padding: 10px; border-radius: 8px; border: 1px solid #FEFCBF; margin-bottom: 0.75rem;"
                        ),

                        # 6. Kesalahan Adjustment (+ / -)
                        ui.div(
                            ui.h5("⚠️ 6. Kesalahan Adjustment (+ / -)", style="font-weight: 800; color: #C53030; font-size: 13px; margin: 0 0 4px 0;"),
                            ui.tags.ul(
                                ui.tags.li("Stok Sistem > Stok SO, tapi ada data GAP ADJUSTMENT positif (+)."),
                                ui.tags.li("Stok Sistem < Stok SO, tapi ada data GAP ADJUSTMENT negatif (-)."),
                                ui.tags.li(ui.strong("Artinya:"), " Koreksi dari Proses Adjustment Sebelumnya (Reversal).")
                            ),
                            ui.p("Contoh Kasus:", style="font-weight: bold; margin: 4px 0 2px 0; font-size: 11px;"),
                            mini_tbl(
                                ["Kondisi Lapangan", "GAP ADJUSTMENT di Sistem", "Keterangan"],
                                [
                                    ["QTY Sistem (10) > QTY SO (5)", "<b style='color: #276749;'>+5</b>", "Ada Koreksi (Reversal)"],
                                    ["QTY Sistem (5) < QTY SO (10)", "<b style='color: #E53E3E;'>-5</b>", "Ada Koreksi (Reversal)"]
                                ]
                            ),
                            style="background: #FFF5F5; padding: 10px; border-radius: 8px; border: 1px solid #FED7D7; margin-bottom: 0.75rem;"
                        ),

                        # 7. Kesalahan RTO (Barang Gantung)
                        ui.div(
                            ui.h5("🚚 7. Kesalahan RTO (Barang Gantung)", style="font-weight: 800; color: #2B6CB0; font-size: 13px; margin: 0 0 4px 0;"),
                            ui.tags.ul(
                                ui.tags.li(ui.strong("Kondisinya:"), " Masih ada angka di kolom TOTAL DRAFT TRF IN atau TOTAL DRAFT TRF OUT yang menggantung (belum di-approve/finish)."),
                                ui.tags.li(ui.strong("Artinya:"), " Masalah klasik RTO/mutasi barang yang statusnya masih draf.")
                            ),
                            ui.p("Contoh Kasus:", style="font-weight: bold; margin: 4px 0 2px 0; font-size: 11px;"),
                            mini_tbl(
                                ["TOTAL DRAFT TRF IN", "TOTAL DRAFT TRF OUT", "Status"],
                                [
                                    ["<b style='color: #DD6B20;'>5</b>", "0", "Ada barang gantung"],
                                    ["0", "<b style='color: #DD6B20;'>3</b>", "Ada barang gantung"]
                                ]
                            ),
                            style="background: #EBF8FF; padding: 10px; border-radius: 8px; border: 1px solid #BEE3F8; margin-bottom: 0.75rem;"
                        ),

                        # Catatan Tambahan (Undefined & Error Data)
                        ui.div(
                            ui.p("❓ Kenapa muncul UNDEFINED? ➔ Berarti kasus item tersebut tidak masuk ke dalam 7 kondisi di atas (butuh dicek manual).", style="margin: 0 0 4px 0; font-weight: bold; color: #4A5568; font-size: 12px;"),
                            ui.p("❓ Kenapa muncul ERROR DATA? ➔ Ada kolom yang isinya kosong, teks rusak, atau tidak bisa dihitung angka.", style="margin: 0; font-weight: bold; color: #E53E3E; font-size: 12px;"),
                            style="background: #EDF2F7; padding: 10px 14px; border-radius: 6px; margin-top: 0.5rem;"
                        ),
                        class_="accordion-content"
                    ), open=True
                )
            )


        elif cur == "Reloc Koli to Koli":
            guide_body = ui.div(
                ui.tags.details(
                    ui.tags.summary("📋 Sumber Data & Kriteria Koli"),
                    ui.div(
                        ui.tags.ul(
                            ui.tags.li(ui.strong("Sumber Data:"), " Ditarik langsung dari Supabase tabel ", ui.code("stock_live_cache"), " untuk ", ui.strong("JEZ SURABAYA"), " dan ", ui.strong("ONLINE HUB SURABAYA"), "."),
                            ui.tags.li(ui.strong("Filter BIN (Kolom B):"), " Hanya memproses BIN yang mengandung kata ", ui.code("KL"), " atau ", ui.code("KOLI"), " dengan stok > 0."),
                            ui.tags.li(ui.strong("Aturan KL1:"), " BIN mengandung ", ui.code("KL1"), " total qty di dalamnya wajib ", ui.strong("Genap 6 pcs"), "."),
                            ui.tags.li(ui.strong("Aturan KL2:"), " BIN mengandung ", ui.code("KL2"), " total qty di dalamnya wajib ", ui.strong("Genap 12 pcs"), ".")
                        ),
                        class_="accordion-content"
                    ), open=True
                ),
                ui.tags.details(
                    ui.tags.summary("💡 Output & Persentase Reloc"),
                    ui.div(
                        ui.tags.ul(
                            ui.tags.li(ui.strong("% Genap vs % Perlu Reloc:"), " Menghitung proporsi BIN yang sudah genap (6/12) dibanding BIN yang belum genap."),
                            ui.tags.li(ui.strong("Detail BIN Perlu Reloc:"), " Menampilkan seluruh BIN yang tidak genap beserta kekurangan/kelebihannya dan rincian SKU di dalamnya.")
                        ),
                        class_="accordion-content"
                    ), open=True
                )
            )

# 8. PANDUAN: CROSS CHECK REAL & SYSTEM
        elif cur in ["Cross Check Real & System", "Match Real & System"]:
            guide_body = ui.div(
                ui.tags.details(
                    ui.tags.summary("📋 Informasi Format File"),
                    ui.div(
                        ui.tags.strong("Ketentuan Kolom untuk Masing-masing File Uploader:"),
                        ui.tags.ul(
                            ui.tags.li(ui.strong("1. FILE SYSTEM (+):"), " Kolom A = Cabang, Kolom D = SKU System, Kolom K = Qty System."),
                            ui.tags.li(ui.strong("2. FILE REAL (+):"), " Kolom A = Cabang, Kolom E = SKU Real, Kolom M = Qty Real.")
                        ),
                        class_="accordion-content"
                    ), open=True
                ),
                ui.tags.details(
                    ui.tags.summary("💡 Logic Thinking"),
                    ui.div(
                        ui.tags.strong("Alur Alokasi Stok Lintas Cabang (Cross-Branch):"),
                        ui.tags.ol(
                            ui.tags.li(ui.strong("Pool Lock System:"), " Seluruh data dari Uploader System akan dikunci kuotanya berdasarkan kombinasi Cabang + SKU System."),
                            ui.tags.li(ui.strong("Pencarian Pasangan:"), " Data dari Uploader Real discan baris demi baris, lalu diprioritaskan mencari kecocokan di cabang asalnya dulu (", ui.strong("MATCH PERFECT"), ")."),
                            ui.tags.li(ui.strong("Alokasi Lintas Cabang:"), " Jika kuota system di cabang asalnya habis, sistem otomatis mencarikan sisa kuota ke cabang lain (", ui.strong("MATCH CROSS-BRANCH"), ")."),
                            ui.tags.li(ui.strong("Kontrol Kuota:"), " Jika kuota system di semua cabang sudah habis, sisa qty real dicatat sebagai ", ui.strong("UNMATCHED / NO SYSTEM QTY"), ".")
                        ),
                        class_="accordion-content"
                    ), open=True
                )
            )

            # 9. PANDUAN: BALANCING STOCK & DYNAMIC ALLOCATION
        # 9. PANDUAN & LOGIC: BALANCING STOCK & DYNAMIC ALLOCATION (VERSI TERBARU)
        elif cur in ["Balancing Stock", "Stock Allocation"]:
            guide_body = ui.div(
                # --- SECTION 1: SUMBER DATA & PEMETAAN KOLOM ---
                ui.tags.details(
                    ui.tags.summary("📋 1. Sumber Data & Ketentuan Kolom (Supabase Cache)"),
                    ui.div(
                        ui.div(
                            ui.tags.p(ui.strong("Sinkronisasi Otomatis Supabase:"), " Data ditarik langsung dari tabel ", ui.code("stock_live_cache"), " (Surabaya & Online Hub Surabaya) dan ", ui.code("balancing_sales_cache"), " tanpa perlu upload manual.", style="margin-bottom: 6px; color: #1A365D; font-size: 13px;"),
                            style="background: #EBF8FF; border-left: 4px solid #3182CE; padding: 10px 14px; border-radius: 6px; margin-bottom: 0.75rem;"
                        ),
                        ui.tags.li(ui.strong("Aturan Sumber BIN Refill:"),
                            ui.tags.ul(
                                ui.tags.li(ui.strong("Refill AREA LOGISTIK:"), " HANYA diambil dari BIN yang mengandung ", ui.code("INB"), " / ", ui.code("INBOUND"), " (dilarang mengambil dari OFF, ONL, maupun sesama LOG)."),
                                ui.tags.li(ui.strong("Refill AREA OFFLINE:"), " HANYA diambil dari BIN Gudang Area ", ui.code("LOG"), " (termasuk ", ui.code("RSN"), ", ", ui.code("LOG-KL"), ", ", ui.code("LOG-RAK"), ", dll. — dilarang mengambil dari ONL maupun OFF)."),
                                ui.tags.li(ui.strong("Refill AREA ONLINE:"), " HANYA diambil dari BIN Gudang Area ", ui.code("LOG"), " (termasuk ", ui.code("RSN"), ", ", ui.code("LOG-KL"), ", ", ui.code("LOG-RAK"), ", dll. — dilarang mengambil dari OFF maupun ONL).")
                            )
                        ),
                        ui.hr(style="margin: 8px 0; border-color: #CBD5E0;"),
                        ui.tags.strong("Pengecualian & Klasifikasi Area BIN:"),
                        ui.tags.ul(
                            ui.tags.li("🛑 ", ui.strong("BIN yang Dikecualikan:"), " BIN yang mengandung kata ", ui.code("DEFECT"), ", ", ui.code("REJECT"), ", ", ui.code("KARANTINA"), ", ", ui.code("PERBAIKAN"), ", dan ", ui.code("TOKO"), " otomatis dihapus dari perhitungan stok."),
                            ui.tags.li("📦 ", ui.strong("Area Logistik (QTY LOG):"), " Dihitung dari BIN Logistik Surabaya termasuk yang mengandung kata ", ui.code("LOG"), ", ", ui.code("RSN"), ", ", ui.code("KL"), ", dan rak reguler non-OFF/non-ONL."),
                            ui.tags.li("🏪 ", ui.strong("Area Offline (QTY OFF):"), " Dihitung dari seluruh BIN yang mengandung kata ", ui.code("OFF"), "."),
                            ui.tags.li("🌐 ", ui.strong("Area Online (QTY ONL):"), " Dihitung dari seluruh BIN yang mengandung kata ", ui.code("ONL"), " serta seluruh stok valid dari cabang ", ui.strong("ONLINE HUB SURABAYA"), ".")
                        ),
                        class_="accordion-content"
                    ), open=True
                ),

                # --- SECTION 2: LOGIKA ALOKASI DINAMIS BERDASARKAN TURNOVER ---
                ui.tags.details(
                    ui.tags.summary("💡 2. Logika Alokasi Dinamis & Kuota Presisi (Turnover-Based)"),
                    ui.div(
                        ui.div(
                            ui.span("RUMUS KONTROL KUOTA: ", style="font-weight: 800; color: #744210; font-size: 12px;"),
                            ui.span("TARGET LOG + TARGET OFF + TARGET ONL = TOTAL STOK (TIDAK BOLEH LEBIH/KURANG)", style="font-weight: bold; font-family: monospace; color: #975A16; font-size: 12px;"),
                            style="background: #FEFCBF; border-left: 4px solid #D69E2E; padding: 10px 14px; border-radius: 6px; margin-bottom: 0.75rem;"
                        ),
                        ui.tags.strong("Aturan Alokasi Berdasarkan Kecepatan Penjualan (Turnover Rate = Sales / Stok):"),
                        ui.tags.ol(
                            ui.tags.li(ui.strong("Stok 1 Unit:"), " Dialokasikan utuh 1 unit ke channel yang penjualannya lebih tinggi (atau Logistik jika belum ada sales). Tidak akan pernah dibagi 1 di Offline dan 1 di Online."),
                            ui.tags.li(ui.strong("No Sales (0 Penjualan):"), " Alokasi ", ui.strong("80% Disimpan di Buffer Logistik"), ", 10% Offline, 10% Online."),
                            ui.tags.li(ui.strong("Slow-Moving (Penjualan <= 2 pcs atau < 40% dari Stok):"), " Karena penjualan lambat/jauh di bawah total stok, ", ui.strong("Logistik tetap memegang mayoritas (65%)"), ", channel penjualan hanya diberi kuota wajar (25% Offline atau 25% Online) agar toko tidak kebanjiran stok mati."),
                            ui.tags.li(ui.strong("Medium Turnover (40% - 74% dari Stok):"), " Alokasi 35% Logistik, 50% Channel Dominan, 15% Channel Lain."),
                            ui.tags.li(ui.strong("Fast-Moving (>= 75% dari Stok & Sales > 2):"), " Barang terbukti laris dan perputaran cepat, barulah channel dominan dialokasikan porsi besar ", ui.strong("70%"), ", 15% Logistik, 15% Channel Lain."),
                            ui.tags.li(ui.strong("Metode Pembagian Pecahan:"), " Menggunakan ", ui.em("Largest Remainder Method"), " sehingga sisa desimal diberikan kepada channel dengan penjualan tertinggi. Total target dijamin pas senilai total stok fisik.")
                        ),
                        class_="accordion-content"
                    ), open=True
                ),

                # --- SECTION 3: LOGIKA TAB 2 (LIST REFILL PROGRESIF) ---
                ui.tags.details(
                    ui.tags.summary("🔄 3. Alur Logika Tab 2 (List Refill Progresif per BIN)"),
                    ui.div(
                        ui.tags.strong("Format Output & Ketentuan Refill:"),
                        ui.tags.ul(
                            ui.tags.li("Header Tabel: ", ui.code("BIN | SKU | BRAND | ITEM NAME | SIZE | QTY LOG | QTY OFF | QTY ONL")),
                            ui.tags.li(ui.strong("Status 'NO REFILL':"), " Jika stok aktual di suatu area sudah mencukupi target alokasinya, kolom kuotanya otomatis bertuliskan ", ui.strong("'NO REFILL'"), "."),
                            ui.tags.li(ui.strong("Alokasi Bertingkat (Progresif):"), " Jika BIN awal tidak cukup memenuhi kuota refill, sistem otomatis memunculkan baris BIN berikutnya dan ", ui.strong("hanya mencatat sisa kekurangannya saja"), " hingga target terpenuhi."),
                            ui.tags.li(ui.strong("Filter Area Refill:"), " Gunakan dropdown filter di Tab 2 untuk memilah instruksi kerja:"),
                            ui.tags.ul(
                                ui.tags.li(ui.strong("AREA OFFLINE:"), " Hanya memunculkan baris barang yang benar-benar wajib di-refill ke Offline (menyembunyikan baris NO REFILL dan 0)."),
                                ui.tags.li(ui.strong("AREA ONLINE:"), " Hanya memunculkan baris barang yang wajib di-refill ke Online/Hub."),
                                ui.tags.li(ui.strong("AREA LOGISTIK:"), " Hanya memunculkan baris barang yang wajib dikembalikan ke buffer Logistik.")
                            ),
                            ui.tags.li(ui.strong("Download Excel Dinamis:"), " Tombol unduh file Excel otomatis mengikuti filter Area dan Sub Kategori yang sedang aktif.")
                        ),
                        class_="accordion-content"
                    ), open=True
                )
            )

        elif cur in ["Percentage Display", "Precentage Display"]:
            guide_body = ui.div(
                # --- SECTION 1: METRIK RINGKASAN & ATURAN UMUM ---
                ui.tags.details(
                    ui.tags.summary("📊 1. Penjelasan Metrik Ringkasan & BIN Eksklusi"),
                    ui.div(
                        ui.div(
                            ui.p(ui.strong("Tujuan Menu:"), " Memonitor ketersediaan display toko fisik (Article Base) dan memberikan instruksi refill terarah per BIN untuk kategori Lower Body.", style="margin-bottom: 6px; color: #1A365D; font-size: 13px;"),
                            style="background: #EBF8FF; border-left: 4px solid #3182CE; padding: 10px 14px; border-radius: 6px; margin-bottom: 0.75rem;"
                        ),
                        ui.tags.strong("📋 Ketentuan Metrik Box:"),
                        ui.tags.ul(
                            ui.tags.li(ui.strong("Total Article:"), " Total artikel unik yang terdaftar pada sistem cabang terpilih."),
                            ui.tags.li(ui.strong("On Display (%):"), " Persentase artikel yang sudah memiliki stok pajangan di area toko (BIN Toko/Display > 0)."),
                            ui.tags.li(ui.strong("Need Display (%):"), " Persentase artikel yang belum dipajang di toko, namun stok fisiknya tersedia di gudang."),
                            ui.tags.li(ui.strong("Artikel Tersedia di Gudang:"), " Menghitung akumulasi artikel siap tarik dari seluruh area gudang penyimpanan (OFF / LOG / ONL / Lainnya)."),
                            ui.tags.li(ui.strong("🚫 SKU di BIN Dikecualikan:"), " Menghitung total SKU unik yang berada di BIN non-operasional: ", ui.code("EVENT"), ", ", ui.code("REJECT"), ", ", ui.code("DEFECT"), ", ", ui.code("KARANTINA"), ", ", ui.code("PERBAIKAN"), ", ", ui.code("RESELLER"), ", ", ui.code("GARAGE"), ", dan ", ui.code("LIVE"), ".")
                        ),
                        class_="accordion-content"
                    ), open=True
                ),

                # --- SECTION 2: LOGIKA TAB 1 (DISPLAY AVAILABILITY) ---
                ui.tags.details(
                    ui.tags.summary("🧥 2. Logika Tab 1: Display Availability (Article Base)"),
                    ui.div(
                        ui.tags.strong("Kriteria Artikel Masuk List Display:"),
                        ui.tags.ul(
                            ui.tags.li("Stok artikel di area Toko kosong (", ui.strong("Qty di Toko <= 0"), ")."),
                            ui.tags.li("Memiliki stok fisik yang valid dan tersedia di gudang (", ui.strong("Qty Gudang > 0"), ")."),
                            ui.tags.li("Terdapat kolom ", ui.strong("Qty di Toko"), " untuk memudahkan verifikasi kekosongan barang di display.")
                        ),
                        ui.hr(style="margin: 8px 0; border-color: #CBD5E0;"),
                        ui.tags.strong("🎯 Alur Prioritas Pencarian Lokasi BIN Sumber:"),
                        ui.tags.ol(
                            ui.tags.li(ui.strong("Prioritas 1 (Area Offline):"), " Sistem memprioritaskan pencarian dari BIN yang mengandung kata ", ui.code("OFF"), " atau ", ui.code("RSN"), "."),
                            ui.tags.li(ui.strong("Prioritas 2 (Area Logistik):"), " Jika di area Offline tidak ditemukan, sistem mencari dari BIN yang mengandung kata ", ui.code("LOG"), "."),
                            ui.tags.li(ui.strong("Prioritas 3 (Area Online):"), " Jika di Logistik tidak ditemukan, sistem mencari dari BIN yang mengandung kata ", ui.code("ONL"), "."),
                            ui.tags.li(ui.strong("Prioritas 4 (Area Lainnya):"), " Jika tidak ada di ketiga area di atas, sistem mengambil dari BIN penyimpanan valid lainnya di luar BIN yang dikecualikan dan di luar Toko.")
                        ),
                        class_="accordion-content"
                    ), open=True
                ),

                # --- SECTION 3: LOGIKA TAB 2 (REFILL TOKO LOWER BODY) ---
                ui.tags.details(
                    ui.tags.summary("👖 3. Logika Tab 2: Refill Toko (Khusus Lower Body - Maks 10 Pcs)"),
                    ui.div(
                        ui.tags.strong("Ketentuan Syarat & Target Refill:"),
                        ui.tags.ul(
                            ui.tags.li("Khusus memproses sub kategori ", ui.strong("LOWER BODY"), "."),
                            ui.tags.li("Item masuk antrean jika stok di Toko ", ui.strong("< 10 pcs"), " dan stok gudang ", ui.strong("> 0"), "."),
                            ui.tags.li("Target refill maksimal adalah ", ui.strong("10 pcs per SKU"), " (Kebutuhan = min(10 - Qty Toko, Stok Gudang))."),
                            ui.tags.li("Item dengan ", ui.strong("Qty Toko = 0"), " otomatis ditempatkan di urutan teratas sebagai prioritas utama (*Priority Restock*).")
                        ),
                        ui.hr(style="margin: 8px 0; border-color: #CBD5E0;"),
                        ui.tags.strong("📦 Format Tabel & Sistem Progresif 1 BIN per Baris:"),
                        ui.tags.ol(
                            ui.tags.li(ui.strong("Posisi Kolom BIN:"), " Kolom ", ui.code("BIN"), " diletakkan di posisi ", ui.strong("paling kiri"), " (sebelah kiri kolom SKU)."),
                            ui.tags.li(ui.strong("Tunggal per Baris:"), " Setiap baris hanya memuat ", ui.strong("1 lokasi BIN penarikan"), " (tidak digabung tanda koma)."),
                            ui.tags.li(ui.strong("Pecah Baris Progresif (Split Defisit):"), " Jika stok di BIN pertama tidak mencukupi target kekurangan 10 pcs, sistem otomatis menduplikasi baris SKU tersebut ke BIN berikutnya dan ", ui.strong("hanya mengambil sisa kekurangannya saja"), " hingga target terpenuhi."),
                            ui.tags.li(ui.strong("Hierarki Pengambilan:"), " Pengambilan stok per BIN tetap mematuhi urutan prioritas: ", ui.strong("OFF"), " ➔ ", ui.strong("LOG"), " ➔ ", ui.strong("ONL"), " ➔ ", ui.strong("BIN Lainnya"), ".")
                        ),
                        class_="accordion-content"
                    ), open=True
                )
            )
            
        elif cur == "Physical Inventory List":
            guide_body = ui.div(
                ui.tags.details(
                    ui.tags.summary("📋 Mode 1: Putaway & Picking Audit (Auto Spreadsheet + Upload Data Stock)"),
                    ui.div(
                        ui.tags.strong("Sumber Data Otomatis & Upload Manual:"),
                        ui.tags.ul(
                            ui.tags.li(ui.strong("Otomatis Google Spreadsheet:"), " Data Stock Tracking (DONE = Picking, INSTOCK = Putaway) dan Mutasi All (Putaway) ditarik otomatis dari Google Spreadsheet (sumber RTO Out / TF Out dikecualikan pada Toko by SKU, Non-Toko by BIN, dan Non-Toko by SKU)."),
                            ui.tags.li(ui.strong("Upload Manual (Data Stock):"), " Hanya perlu upload File Data Stock untuk lookup Brand (Kolom D), Sub Kategori (Kolom G / Kolom 7), Item Name, dan CURRENT QTY."),
                            ui.tags.li(ui.strong("Kriteria BIN TOKO:"), " BIN mengandung kata ", ui.code("TOKO"), ", ", ui.code("GL1-A-RSN"), ", ", ui.code("GL1-B-RSN"), ", atau ", ui.code("GL1-C-RSN"), " (diproses BY SKU; khusus Sub Kategori mengandung SHOES / SANDALS dipindahkan ke tab NON TOKO BY SKU karena dicek by box di gudang)."),
                            ui.tags.li(ui.strong("Kriteria BIN NON TOKO:"), " Semua BIN selain yang masuk TOKO, dipisah berdasar Sub Kategori Kolom G: ",
                                       ui.strong("Mengandung SHOES / SANDALS ➔ BY BIN"), "; ",
                                       ui.strong("Di luar SHOES & SANDALS (+ SHOES / SANDALS dari BIN TOKO) ➔ BY SKU"), "."),
                            ui.tags.li(ui.strong("Kriteria BIN NON TOKO:"), " Semua BIN selain yang masuk TOKO, dipisah berdasar Sub Kategori Kolom G: ",
                                       ui.strong("Mengandung SHOES / SANDALS ➔ BY BIN"), "; ",
                                       ui.strong("Di luar SHOES & SANDALS ➔ BY SKU"), "."),
                            ui.tags.li(ui.strong("Sync to Data Scan Model:"), " Download Excel hasil BY SKU (Non-Toko maupun Toko), isi kolom REAL DITEMUKAN, lalu upload kembali untuk menghasilkan format BIN | SKU | QTY SCAN.")
                        ),
                        class_="accordion-content"
                    ), open=True
                ),
                ui.tags.details(
                    ui.tags.summary("📋 Mode 2: Non Putaway & Picking Audit (Filter Multiple Adjustment)"),
                    ui.div(
                        ui.tags.strong("Format Dokumen Multiple Adjustment:"),
                        ui.tags.ul(
                            ui.tags.li("Upload file ", ui.strong("Multiple Adjustment"), " dari Jezpro."),
                            ui.tags.li("File minimal 10 kolom: Kolom B (BIN), Kolom C (SKU), Kolom G (Sub Kategori), Kolom H (Harga Jual), dan Kolom J (Qty System)."),
                            ui.tags.li("Gunakan filter interaktif untuk memilah target BIN berdasarkan Sub Kategori, Brand, atau Tiering Kategori Harga.")
                        ),
                        class_="accordion-content"
                    ), open=True
                )
            )

        elif cur == "Validation Barcode SKU":
            guide_body = ui.div(
                ui.tags.details(
                    ui.tags.summary("📋 Panduan Validasi & Perubahan Barcode SKU"),
                    ui.div(
                        ui.tags.strong("Ketentuan 2 File Upload:"),
                        ui.tags.ul(
                            ui.tags.li(ui.strong("1. File Data Scan:"), " Kolom A = BIN, Kolom B = SKU fisik yang terscan, Kolom C = Qty Scan."),
                            ui.tags.li(ui.strong("2. File List Perubahan SKU:"), " Kolom A = SKU Resmi/Baru, Kolom B = Item Name, Kolom C = Variant.")
                        ),
                        ui.hr(style="margin: 8px 0; border-color: #CBD5E0;"),
                        ui.tags.strong("Alur Logika 2-Tahap:"),
                        ui.tags.ol(
                            ui.tags.li(ui.strong("Deteksi Cerdas:"), " Sistem mengecek apakah SKU scan mengandung kata pertama dari Item Name dan nomor variant-nya. Jika cocok, sistem menandai sebagai kandidat perubahan."),
                            ui.tags.li(ui.strong("Tahap 1 (Review):"), " Anda dapat memeriksa detail perbandingan di Tab Compare Detail sebelum data diubah."),
                            ui.tags.li(ui.strong("Tahap 2 (Eksekusi & Pivot):"), " Klik tombol 'EKSEKUSI PERUBAHAN SKU' untuk menerapkan SKU baru dan mengelompokkan (pivot) total stok per BIN dan SKU secara otomatis.")
                        ),
                        class_="accordion-content"
                    ), open=True
                )
            )
        elif cur == "Target Progress":
            guide_body = ui.div(
                ui.tags.details(
                    ui.tags.summary("📋 Panduan Target Progress (3 Tab)"),
                    ui.div(
                        ui.tags.ul(
                            ui.tags.li(ui.strong("Tab 1 (Input Target):"), " Pilih Sub Divisi, Week, Bulan, dan Tahun. Tambah isi target secara dinamis tanpa perlu input ulang metadata."),
                            ui.tags.li(ui.strong("Tab 2 (Progress Daily):"), " Teks target disalin otomatis dari Tab 1. Masukkan persentase (10%-100%), Note jika < 100%, Deadline (1-3 hari), dan Justifikasi (Confirmed / Unconfirmed)."),
                            ui.tags.li(ui.strong("Tab 3 (Metric & Report):"), " Laporan murni Read-Only. Menampilkan pencapaian efektif di mana status 'JUSTIFIKASI UNCONFIRMED' otomatis memotong persentase pencapaian target harian.")
                        ),
                        class_="accordion-content"
                    ), open=True
                )
            )
        # FALLBACK JIKA MENU LAIN
        else:
            guide_body = ui.div(
                ui.tags.i(class_="fa-regular fa-folder-open", style="font-size: 40px; color: #CBD5E0; margin-bottom: 8px;"),
                ui.p(f"Panduan dan Logic untuk halaman '{cur}' belum tersedia.", style="color: #718096; font-style: italic;"),
                style="text-align: center; padding: 2rem;"
            )

        ui.modal_show(ui.modal(
            guide_body, 
            title=ui.div(ui.tags.i(class_="fa-solid fa-book-open", style="color: #C5A059; margin-right: 8px;"), f"Panduan & Logic - {cur}"), 
            easy_close=True, 
            footer=ui.modal_button("Tutup", class_="btn-red-gradient")
        ))

    
    @render.ui
    def putaway_action_btn_ui():
        f_ds, f_as = input.ds_putaway_file() if "ds_putaway_file" in input else None, input.asal_putaway_file() if "asal_putaway_file" in input else None
        if (f_ds and len(f_ds) > 0) and (f_as and len(f_as) > 0):
            return ui.div(ui.tags.button(ui.tags.span(ui.tags.i(class_="fa-solid fa-play", style="margin-right: 6px; font-size: 14px;"), "COMPARE PUTAWAY"), onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_compare_putaway', Math.random(), {priority: 'event'});", class_="btn-red-gradient"), style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;")
        return ui.div(ui.tags.button(ui.tags.i(class_="fa-solid fa-lock", style="margin-right: 6px; font-size: 14px;"), "PILIH KEDUA FILE UNTUK MEMULAI", disabled=True, class_="btn-locked"), style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;")

        # Result Views
    @render.ui
    def compare_system_results_container():
        if not state.compare_sys_processed():
            return ui.div()

        diff_rows = state.df_cs_rows()
        manual_rows = state.df_cs_manual_rows()

        if diff_rows and len(diff_rows) > 0:
            tab_all_ui = ui.div(
                ui.div(
                    ui.span("📋 Seluruh Item yang Mengalami Perubahan Stok (06.00 vs 23.00):", style="font-weight: bold; color: #1A202C; font-size: 13.5px;"),
                    ui.download_button(
                        "btn_dl_compare_system",
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "Download All Compare (.xlsx)"),
                        style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"
                    ),
                    style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem; flex-wrap: wrap; gap: 8px;"
                ),
                render_clean_table(state.df_cs_headers(), diff_rows, "tbl_cs_all_compare"),
                style="padding: 0.75rem 0;"
            )
        else:
            tab_all_ui = ui.div(
                "✅ Tidak ada perbedaan stok! Semua data match.",
                style="background: #C6F6D5; color: #276749; font-weight: bold; padding: 1.25rem; border-radius: 8px; text-align: center; font-size: 15px; margin-top: 0.5rem;"
            )

        if manual_rows and len(manual_rows) > 0:
            tab_manual_ui = ui.div(
                ui.div(
                    ui.div(
                        ui.span("⚠️ Daftar Item Benar-Benar Selisih (Perlu Dicari Manual):", style="font-weight: bold; color: #C53030; font-size: 13.5px; display: block;"),
                        ui.span("Hanya menampilkan status MISSMATCH dan NO HISTORY (PENAMBAHAN / PENGURANGAN STOCK). Yang sudah DONE otomatis disembunyikan.", style="color: #718096; font-size: 12px;")
                    ),
                    ui.download_button(
                        "btn_dl_cs_manual",
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), f"Download Selisih Manual ({len(manual_rows):,} SKU) (.xlsx)"),
                        style="background: linear-gradient(135deg, #E50914 0%, #B20710 100%); color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"
                    ),
                    style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem; flex-wrap: wrap; gap: 8px;"
                ),
                render_clean_table(state.df_cs_manual_headers(), manual_rows, "tbl_cs_manual_only"),
                style="padding: 0.75rem 0;"
            )
        else:
            tab_manual_ui = ui.div(
                "✅ Tidak ada item yang perlu dicari manual! Semua selisih sudah Match / Done.",
                style="background: #C6F6D5; color: #276749; font-weight: bold; padding: 1.25rem; border-radius: 8px; text-align: center; font-size: 15px; margin-top: 0.5rem;"
            )

        tabs_ui = ui.navset_card_tab(
            ui.nav_panel(f"📋 ALL COMPARE ({len(diff_rows):,})", tab_all_ui),
            ui.nav_panel(f"⚠️ PERLU CEK MANUAL ({len(manual_rows):,})", tab_manual_ui),
            id="cs_results_navset"
        )

        return ui.div(
            ui.hr(style="margin: 1.5rem 0; border-color: #CBD5E0;"),
            ui.h4("📋 RINGKASAN PERBANDINGAN STOK", style="font-size: 16px; color: #010B13; font-weight: 800; margin-bottom: 1rem;"),
            ui.div(
                dark_metric_box("📦 TOTAL ITEM DICEK", f"{state.cs_total_checked():,} ROW", "#3182CE"),
                dark_metric_box("⚠️ TOTAL ITEM SELISIH", f"{state.cs_total_diff():,} SKU", "#E53E3E"),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
            ),
            ui.div(
                dark_metric_box("✅ SELISIH MATCH (DONE)", f"{state.cs_match_count()} SKU", "#C5A059"),
                dark_metric_box("⚠️ QTY SELISIH ≠ QTY FOUND", f"{state.cs_unmatch_count()} SKU", "#E53E3E"),
                dark_metric_box("🔍 SELISIH (NO HISTORY)", f"{state.cs_no_sales_count()} SKU", "#ECC94B"),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.5rem;"
            ),
            tabs_ui,
            style="width: 100%; background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0;"
        )

    # ==========================================================================
    # STOCK MINUS (GOOGLE SPREADSHEET: JEZ SURABAYA, SEMARANG, SIDOARJO)
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.sm_branch_selector)
    async def _on_sm_branch_change():
        br = input.sm_branch_selector()
        if br and br != state.sm_selected_branch():
            state.sm_selected_branch.set(br)
            if state.stock_minus_processed():
                succ, msg = await state.load_stock_minus_from_gsheet_async(
                    branch_name=br, force_refresh=False
                )
                ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
                if succ:
                    ui.notification_show(f"🏬 Menampilkan Stock Minus {br} dari Spreadsheet", type="message", duration=3)
                else:
                    ui.notification_show(f"⚠️ {msg}", type="warning", duration=5)

    @reactive.Effect
    @reactive.event(input.btn_sync_stock_minus_gsheet)
    async def _sync_stock_minus_gsheet():
        current_br = state.sm_selected_branch()
        succ, msg = await state.load_stock_minus_from_gsheet_async(
            branch_name=current_br, force_refresh=True
        )
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            state.show_success_modal.set(True)
            ui.notification_show(f"✅ {msg}", type="message", duration=4)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @render.ui
    def sm_header_status_ui():
        last_ts = state.sm_last_sync_time()
        if not last_ts or last_ts == "-":
            return ui.div()
        return ui.span(
            f"Last Update: {last_ts}",
            style="font-size: 11.5px; font-weight: 700; color: #718096;"
        )

    @render.ui
    def stock_minus_results_container():
        if not state.stock_minus_processed():
            return ui.div(
                ui.div(
                    ui.tags.i(class_="fa-solid fa-cloud-arrow-down", style="font-size: 32px; color: #10B981; margin-bottom: 10px;"),
                    ui.h4("Data Stock Minus Belum Dimuat", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 6px 0;"),
                    ui.p("Pilih cabang (JEZ SURABAYA, JEZ SEMARANG, atau JEZ SIDOARJO) lalu klik tombol 'SYNC DATA SPREADSHEET' di atas.", style="color: #718096; font-size: 13px; margin: 0;"),
                    style="text-align: center; padding: 3rem 1.5rem;"
                ),
                style="background: white; border-radius: 12px; border: 2px dashed #CBD5E0;"
            )

        return ui.div(
            ui.div(
                ui.div(
                    ui.div("TOTAL QTY MINUS", style="color: #A0AEC0; font-size: 11px; font-weight: bold;"),
                    ui.div(f"{state.total_qty_minus()}", style="color: #E53E3E; font-size: 22px; font-weight: bold;"),
                    style="background: #1A1A1A; padding: 1rem; border-radius: 8px; border-left: 4px solid #E53E3E; text-align: center;"
                ),
                ui.div(
                    ui.div("TERCOVER", style="color: #A0AEC0; font-size: 11px; font-weight: bold;"),
                    ui.div(f"{state.total_tercover()}", style="color: #38A169; font-size: 22px; font-weight: bold;"),
                    style="background: #1A1A1A; padding: 1rem; border-radius: 8px; border-left: 4px solid #38A169; text-align: center;"
                ),
                ui.div(
                    ui.div("SISA ADJ", style="color: #A0AEC0; font-size: 11px; font-weight: bold;"),
                    ui.div(f"{state.total_sisa_adj()}", style="color: #DD6B20; font-size: 22px; font-weight: bold;"),
                    style="background: #1A1A1A; padding: 1rem; border-radius: 8px; border-left: 4px solid #DD6B20; text-align: center;"
                ),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 0.75rem; width: 100%; margin-bottom: 1.25rem;"
            ),
            ui.navset_card_tab(
                ui.nav_panel(
                    "MINUS AWAL",
                    ui.div(
                        ui.div(
                            ui.download_button(
                                "btn_dl_minus_awal",
                                ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "Download Excel"),
                                style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 6px 14px; cursor: pointer;"
                            ),
                            style="display: flex; justify-content: flex-end; width: 100%; margin-bottom: 0.5rem;"
                        ),
                        render_clean_table(state.df_minus_awal_headers(), state.df_minus_awal_rows(), "tbl_sm_minus_awal"),
                        style="padding: 0.75rem 0;"
                    )
                ),
                ui.nav_panel(
                    "TEMPLATE SET UP",
                    ui.div(
                        ui.div(
                            ui.download_button(
                                "btn_dl_set_up",
                                ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "Download Excel"),
                                style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 6px 14px; cursor: pointer;"
                            ),
                            style="display: flex; justify-content: flex-end; width: 100%; margin-bottom: 0.5rem;"
                        ),
                        render_clean_table(state.df_set_up_headers(), state.df_set_up_rows(), "tbl_sm_set_up"),
                        style="padding: 0.75rem 0;"
                    )
                ),
                ui.nav_panel(
                    "JUSTIFIKASI",
                    ui.div(
                        ui.div(
                            ui.download_button(
                                "btn_dl_justifikasi",
                                ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "Download Excel"),
                                style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 6px 14px; cursor: pointer;"
                            ),
                            style="display: flex; justify-content: flex-end; width: 100%; margin-bottom: 0.5rem;"
                        ),
                        render_clean_table(state.df_need_adj_headers(), state.df_need_adj_rows(), "tbl_sm_justifikasi"),
                        style="padding: 0.75rem 0;"
                    )
                )
            ),
            style="width: 100%;"
        )

    @render.download(filename=lambda: f"Data_Minus_Awal_{state.sm_selected_branch().replace(' ', '_')}.xlsx")
    def btn_dl_minus_awal():
        buf = io.BytesIO()
        df = state._raw_df_minus_awal if not state._raw_df_minus_awal.empty else pd.DataFrame(columns=state.df_minus_awal_headers())
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df.to_excel(writer, index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(filename=lambda: f"Template_Set_Up_{state.sm_selected_branch().replace(' ', '_')}.xlsx")
    def btn_dl_set_up():
        buf = io.BytesIO()
        df = state._raw_df_set_up if not state._raw_df_set_up.empty else pd.DataFrame(columns=["BIN AWAL", "BIN TUJUAN", "SKU", "QUANTITY", "NOTES"])
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df.to_excel(writer, index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(filename=lambda: f"Data_Justifikasi_{state.sm_selected_branch().replace(' ', '_')}.xlsx")
    def btn_dl_justifikasi():
        buf = io.BytesIO()
        df = state._raw_df_need_adj if not state._raw_df_need_adj.empty else pd.DataFrame(columns=state.df_need_adj_headers())
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df.to_excel(writer, index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.ui
    def putaway_results_container():
        if not state.putaway_processed(): return ui.div()
        kurang_rows = state.df_kurang_rows()
        kurang_content = render_clean_table(state.df_kurang_headers(), kurang_rows) if kurang_rows else ui.div("✅ Semua Tercover!", style="background: #C6F6D5; color: #38A169; font-weight: bold; padding: 1rem; border-radius: 8px; text-align: center;")
        out_rows = state.df_out_rows()
        out_content = render_clean_table(state.df_out_headers(), out_rows) if out_rows else ui.div("✅ Tidak ada Outstanding!", style="background: #C6F6D5; color: #38A169; font-weight: bold; padding: 1rem; border-radius: 8px; text-align: center;")

        return ui.div(
            ui.hr(style="margin: 1.5rem 0 1rem 0; border-color: #E2E8F0;"),
            ui.h4("📋 RINGKASAN HASIL", style="font-size: 16px; color: #010B13; font-weight: 800; margin: 1rem 0;"),
            ui.div(ui.div(ui.div("Qty System Putaway", style="color: #A0AEC0; font-size: 11px; font-weight: bold;"), ui.div(f"{state.putaway_qty_system()}", style="color: #E53E3E; font-size: 22px; font-weight: bold;"), style="background: #1A1A1A; padding: 1rem; border-radius: 8px; border-left: 4px solid #E53E3E; text-align: center;"), ui.div(ui.div("Total Tersetup", style="color: #A0AEC0; font-size: 11px; font-weight: bold;"), ui.div(f"{state.putaway_total_setup()}", style="color: #38A169; font-size: 22px; font-weight: bold;"), style="background: #1A1A1A; padding: 1rem; border-radius: 8px; border-left: 4px solid #38A169; text-align: center;"), ui.div(ui.div("Kurang Setup", style="color: #A0AEC0; font-size: 11px; font-weight: bold;"), ui.div(f"{state.putaway_kurang_setup()}", style="color: #DD6B20; font-size: 22px; font-weight: bold;"), style="background: #1A1A1A; padding: 1rem; border-radius: 8px; border-left: 4px solid #DD6B20; text-align: center;"), ui.div(ui.div("Sisa Stok Putaway", style="color: #A0AEC0; font-size: 11px; font-weight: bold;"), ui.div(f"{state.putaway_sisa_stok()}", style="color: #3182CE; font-size: 22px; font-weight: bold;"), style="background: #1A1A1A; padding: 1rem; border-radius: 8px; border-left: 4px solid #3182CE; text-align: center;"), style="display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 0.75rem; width: 100%; margin-bottom: 1.25rem;"),
            ui.div(ui.download_button("btn_dl_putaway_report", ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "DOWNLOAD REPORT LENGKAP"), style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"), style="display: flex; justify-content: flex-end; width: 100%; margin-bottom: 0.5rem;"),
            ui.navset_card_tab(ui.nav_panel("📋 Hasil Compare", ui.div(render_clean_table(state.df_comp_headers(), state.df_comp_rows()), style="padding: 0.75rem 0;")), ui.nav_panel("📝 List Setup", ui.div(render_clean_table(state.df_plist_headers(), state.df_plist_rows()), style="padding: 0.75rem 0;")), ui.nav_panel("⚠️ Kurang Setup", ui.div(kurang_content, style="padding: 0.75rem 0;")), ui.nav_panel("📦 Outstanding", ui.div(out_content, style="padding: 0.75rem 0;"))),
            style="width: 100%;"
        )

    @reactive.Effect
    @reactive.event(input.change_cs_branch)
    def _on_change_cs_branch():
        val = input.change_cs_branch()
        if val:
            state.cs_selected_branch.set(val)

    @reactive.Effect
    @reactive.event(input.change_cs_date)
    def _on_change_cs_date():
        val = input.change_cs_date()
        if val:
            state.cs_selected_date.set(val)

    @render.ui
    def cs_sync_status_ui():
        info_txt = state.cs_sync_info_text()
        last_ts = state.cs_last_sync_time()
        return ui.div(
            ui.span(info_txt, style="font-size: 12px; font-weight: 700; color: #2B6CB0;"),
            ui.span(f"Last Sync: {last_ts}", style="font-size: 11px; font-weight: 700; color: #718096;") if last_ts != "-" else ui.div(),
            style="background: #F8FAFC; border: 1px solid #CBD5E0; border-radius: 8px; padding: 8px 12px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 6px;"
        )

    @reactive.Effect
    @reactive.event(input.btn_update_compare_system)
    async def _proc_compare_system():
        br = state.cs_selected_branch()
        dt = state.cs_selected_date()
        succ, msg = await state.run_compare_system_from_gsheet_async(branch_name=br, target_date=dt, force_refresh=True)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            state.show_success_modal.set(True)
            ui.notification_show(f"✅ {msg}", type="message", duration=4)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @render.download(
        filename=lambda: f"Compare_System_{state.cs_selected_branch().replace(' ', '_')}_{state.cs_selected_date()}.xlsx"
    )
    def btn_dl_compare_system():
        sheets_list = [
            ("SELISIH_VALIDATED", getattr(state, "_raw_df_cs_diff", pd.DataFrame())),
            ("ALL_COMPARISON", getattr(state, "_raw_df_cs_all", pd.DataFrame())),
        ]
        yield build_full_report_bytes(sheets_list)

    @render.download(
        filename=lambda: f"Selisih_Perlu_Cek_Manual_{state.cs_selected_branch().replace(' ', '_')}_{state.cs_selected_date()}.xlsx"
    )
    def btn_dl_cs_manual():
        sheets_list = [
            ("PERLU_CEK_MANUAL", getattr(state, "_raw_df_cs_manual", pd.DataFrame())),
        ]
        yield build_full_report_bytes(sheets_list)
        
    @reactive.Effect
    @reactive.event(input.btn_refresh_ongkir_gsheet)
    def _refresh_ongkir_gsheet():
        succ, msg = state.load_ongkir_data(force_refresh=True)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            state.show_success_modal.set(True)
            ui.notification_show(f"✅ {msg}", type="message", duration=4)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @reactive.Effect
    @reactive.event(input.btn_refresh_ongkir_gsheet)
    def _refresh_ongkir_gsheet():
        succ, msg = state.load_ongkir_data(force_refresh=True)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            state.show_success_modal.set(True)
            ui.notification_show(f"✅ {msg}", type="message", duration=4)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @reactive.Effect
    @reactive.event(input.btn_save_ongkir_manual)
    def _save_manual():
        d = input.btn_save_ongkir_manual()
        succ, msg = state.save_single_ongkir(d.get("supplier", ""), d.get("ekspedisi", ""), d.get("koli", "1"), d.get("ongkir", "0"), d.get("tgl", ""))
        if succ: state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)
            
    @reactive.Effect
    @reactive.event(input.btn_execute_batch_upload)
    def _save_batch():
        f = input.upload_csv_batch()
        if not f:
            state.error_modal_message.set("Pilih file CSV terlebih dahulu!")
            state.show_error_modal.set(True)
            return
        with open(f[0]["datapath"], "rb") as fp:
            succ, msg = state.batch_upload_csv(fp.read())
        if succ: state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @reactive.Effect
    @reactive.event(input.toggle_row_id)
    def _toggle_chk(): state.toggle_select_id(str(input.toggle_row_id()))

    @reactive.Effect
    @reactive.event(input.change_filter_ekspedisi)
    def _filter_chg(): state.filter_ekspedisi.set(input.change_filter_ekspedisi())

    @reactive.Effect
    @reactive.event(input.btn_open_delete_modal)
    def _del_modal():
        ui.modal_show(ui.modal(
            ui.p("Apakah Anda yakin ingin menghapus data terpilih secara permanen dari database Supabase?"),
            title="⚠️ Konfirmasi Hapus Data", easy_close=True,
            footer=ui.div(ui.modal_button("Batal"), ui.tags.button("Ya, Hapus Permanen", onclick="document.body.classList.add('process-running'); Shiny.setInputValue('btn_confirm_delete_permanent', Math.random(), {priority: 'event'});", style="background: #E53E3E; color: white; border: none; padding: 6px 12px; border-radius: 6px; margin-left: 8px; font-weight: bold; cursor: pointer;"), style="display: flex; justify-content: flex-end;")
        ))

    @reactive.Effect
    @reactive.event(input.btn_confirm_delete_permanent)
    def _del_exec():
        succ, msg = state.execute_delete()
        ui.modal_remove()
        if succ:
            state.show_success_modal.set(True)
            ui.notification_show(msg, type="message", duration=4)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)
            ui.notification_show(msg, type="error", duration=4)

    
    @render.download(filename="Data_Minus_Awal.xlsx")
    def btn_dl_minus_awal():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer: state._raw_df_minus_awal.to_excel(writer, index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(filename="Template_Set_Up.xlsx")
    def btn_dl_set_up():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer: state._raw_df_set_up.to_excel(writer, index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(filename="Data_Justifikasi.xlsx")
    def btn_dl_justifikasi():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer: state._raw_df_need_adj.to_excel(writer, index=False)
        buf.seek(0)
        yield buf.getvalue()

    @reactive.Effect
    @reactive.event(input.select_area_putaway)
    def _area_sel(): state.area_putaway.set(input.select_area_putaway())

    @reactive.Effect
    @reactive.event(input.btn_compare_putaway)
    def _proc_putaway_files():
        f_ds, f_as = input.ds_putaway_file(), input.asal_putaway_file()
        if not f_ds or not f_as:
            state.error_modal_message.set("Kedua file (DS Putaway & Asal Bin) wajib diupload!")
            state.show_error_modal.set(True)
            return
        with open(f_ds[0]["datapath"], "rb") as fp_ds, open(f_as[0]["datapath"], "rb") as fp_as:
            succ, msg = state.process_putaway_compare(fp_ds.read(), f_ds[0]["name"], fp_as.read(), f_as[0]["name"])
        if succ: state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @render.download(filename="REPORT_PUTAWAY_SYSTEM.xlsx")
    def btn_dl_putaway_report():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_comp.to_excel(writer, sheet_name='COMPARE', index=False)
            state._raw_df_plist.to_excel(writer, sheet_name='PUTAWAY_LIST', index=False)
            state._raw_df_kurang.to_excel(writer, sheet_name='KURANG_SETUP', index=False)
            state._raw_df_out.to_excel(writer, sheet_name='OUTSTANDING', index=False)
            state._raw_df_updated.to_excel(writer, sheet_name='SISA_STOK_SYSTEM', index=False)
        buf.seek(0)
        yield buf.getvalue()

    # 1. Main Root Container (Hanya dibuat sekali & tidak akan hancur-bangun saat ganti menu)
    @render.ui
    def main_root_container():
        try:
            if not state.logged_in():
                return login_page()

            return ui.div(
                sidebar(state),
                ui.div(
                    global_header(state),
                    ui.output_ui("dynamic_page_content_area"),
                    id="main-scroll-container",
                    style="flex: 1; height: 100vh; overflow-y: auto; padding: 1.5rem; background-color: #F7FAFC;"
                ),
                style="display: flex; width: 100vw; height: 100vh; overflow: hidden; background-color: #111318;"
            )
        except Exception as e:
            import traceback
            return ui.div(
                ui.h3("⚠️ Terjadi Error Saat Render Halaman", style="color: #FCA5A5; margin-bottom: 8px;"),
                ui.pre(traceback.format_exc(), style="color: #F8FAFC; background: #1E293B; padding: 1rem; border-radius: 8px; overflow-x: auto; font-size: 12px;"),
                style="padding: 2rem; color: white;"
            )

    # 2. Sub-Renderer (Hanya bagian dalam ini saja yang berganti saat menu dipilih)
    @render.ui
    def dynamic_page_content_area():
        if not state.logged_in():
            return ui.div()
            
        content_type = state.get_active_content_type()

        # 'if' tetap default / menu awal
        if content_type == "dashboard_ongkir": return main_dashboard_view(state)
        elif content_type == "stock_minus": return stock_minus_view(state)
        elif content_type == "putaway_system": return putaway_view(state)
        elif content_type == "compare_system": return compare_system_view(state)
        elif content_type == "cycle_count": return cycle_count_view(state)
        elif content_type == "ppa_audit": return ppa_audit_view(state)
        elif content_type == "cycle_count_analyzer": return cycle_count_analyzer_view(state)
        elif content_type == "compare_rto": return compare_rto_view(state)
        elif content_type == "stock_opname": return stock_opname_view(state)
        elif content_type == "justification_so": return justification_so_view(state)
        elif content_type == "cross_check_real_sys": return cross_check_real_system_view(state)
        elif content_type == "balancing_stock": return balancing_stock_view(state)
        elif content_type == "physical_inventory_list": return physical_inventory_list_view(state)
        elif content_type == "validation_barcode_sku": return validation_barcode_sku_view(state)
        elif content_type == "fdr_controller": return fdr_controller_view(state)
        elif content_type in ["percentage_display", "percentage-display"]: return percentage_display_view(state)
        elif content_type in ["excel_practice", "latihan_excel"]: return excel_practice_view(state)
        elif content_type == "form_auditor": return auditor_view(state)
        elif content_type in ["memo_pengajuan", "memo-pengajuan"]: return memo_pengajuan_view(state)
        elif content_type == "warehouse_activity_monitor": return warehouse_activity_monitor_view(state)
        elif content_type == "compliance_audit": return compliance_audit_view(state)
        elif content_type in ["instock_validation", "instock-validation"]: return instock_validation_view(state)
        elif content_type == "refill_shelving": 
            from views import refill_shelving_view
            return refill_shelving_view(state)
        elif content_type in ["cycle_count_monitoring", "cycle-count-monitoring"]:
            from views import cycle_count_monitoring_view
            return cycle_count_monitoring_view(state)
        elif content_type == "reloc_koli_to_koli": return reloc_koli_to_koli_view(state)       
        elif content_type in ["store_leader_rto_decision", "Store Leader RTO Decission"]:
            from views import store_leader_rto_decision_view
            return store_leader_rto_decision_view(state)
            
        # 🌟 TARGET MENGGUNAKAN 'ELIF' DENGAN PROTEKSI ROLE ADMIN / DC
        elif content_type in ["target_progress", "target-progress"]:
            uname = state.username().lower()
            role = state.role().upper()
            if uname == "admin" or (role == "DC" and uname not in ["hub", "toko"]):
                with reactive.isolate():
                    return target_progress_view(state)
            else:
                return ui.div(
                    ui.h2("⛔ Akses Ditolak", style="color: #E53E3E; font-weight: bold;"),
                    ui.p("Halaman Target Progress hanya dapat diakses oleh Admin DC.", style="color: #718096;"),
                    style="padding: 3rem; text-align: center;"
                )

        elif content_type == "access_denied":
            return ui.div(ui.h2("⛔ Akses Ditolak", style="color: #E53E3E; font-weight: bold;"), style="padding: 3rem; text-align: center;")
        else:
            return ui.div(ui.h2(f"Halaman: {state.main_menu()}", style="font-weight: bold;"), style="padding: 3rem; text-align: center;")
# ==========================================================================
    # CYCLE COUNT / NON AUDIT CONTROLLER (FIXED: ANTI-RESET FILTER)
    # ==========================================================================
    @render.ui
    def cycle_count_action_btn_ui():
        f = input.upload_cycle_count_file() if "upload_cycle_count_file" in input else None
        if f and len(f) > 0:
            return ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-play", style="margin-right: 6px; font-size: 14px;"), "PROSES DATA"),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_process_cycle_count', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 1rem;"
            )
        return ui.div(
            ui.tags.button(
                ui.tags.i(class_="fa-solid fa-lock", style="margin-right: 6px; font-size: 14px;"),
                "PILIH FILE UNTUK MEMULAI", disabled=True, class_="btn-locked"
            ),
            style="display: flex; justify-content: flex-end; width: 100%; margin-top: 1rem;"
        )
    # 1. Container Filter: HANYA merender kontrol input (TIDAK membaca cc_total_* agar tidak ter-reset)
    @render.ui
    def cycle_count_results_container():
        if not state.cc_processed():
            return ui.div()

        return ui.div(
            # --- 1. FILTER MULTI-SELECT (Stabil & Tetap Terbuka) ---
            ui.div(
                ui.h4("🔍 Filter Brand, Sub Kategori & Kategori Harga", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
                ui.div(
                    ui.div(ui.input_selectize("cc_filter_sub", "🗂 Sub Kategori:", choices=state.cc_list_sub(), multiple=True), style="flex: 1; min-width: 200px;"),
                    ui.div(ui.input_selectize("cc_filter_brand", "🏷️ Brand:", choices=state.cc_list_brand(), multiple=True), style="flex: 1; min-width: 200px;"),
                    ui.div(ui.input_selectize("cc_filter_tier", "💰 Kategori Harga:", choices=state.cc_list_tier(), multiple=True), style="flex: 1; min-width: 200px;"),
                    style="display: flex; gap: 1rem; flex-wrap: wrap; width: 100%; margin-bottom: 1rem;"
                ),
                style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
            ),
            # --- WADAH METRIK & TABEL TERPISAH ---
            ui.output_ui("cycle_count_data_display_ui"),
            style="width: 100%;"
        )

    # 2. Container Data: Khusus merender Metrik & Tabel yang update secara reaktif tanpa mengganggu filter
    @render.ui
    def cycle_count_data_display_ui():
        if not state.cc_processed():
            return ui.div()

        return ui.div(
            # --- 2. KOTAK METRIK DARK GOLD THEME ---
            ui.div(
                dark_metric_box("🏭 Total BIN Harus Di-Scan", f"{state.cc_total_bin():,}", "#C5A059"),
                dark_metric_box("📦 Total SKU Harus Di-Scan", f"{state.cc_total_sku():,}", "#C5A059"),
                dark_metric_box("🔢 Total QTY Harus di Scan", f"{state.cc_total_qty():,}", "#C5A059"),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
            ),

            # --- 3. DETAIL PREVIEW TABLE & DOWNLOAD ---
            ui.div(
                ui.div(
                    ui.h4("📋 Detail List Data Bin Cycle Count", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0;"),
                    ui.download_button(
                        "btn_dl_cycle_count",
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "Download Excel (.xlsx)"),
                        style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"
                    ),
                    style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem;"
                ),
                render_clean_table(state.df_cc_headers(), state.df_cc_rows(), "tbl_cc_filtered_preview"),
                style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0;"
            ),
            style="width: 100%;"
        )

    # Listener Filter Interaktif (Real-time Filter dengan casting list aman)
    @reactive.Effect
    def _on_cc_filter_change():
        if state.cc_processed():
            sub = list(input.cc_filter_sub()) if "cc_filter_sub" in input and input.cc_filter_sub() is not None else []
            brand = list(input.cc_filter_brand()) if "cc_filter_brand" in input and input.cc_filter_brand() is not None else []
            tier = list(input.cc_filter_tier()) if "cc_filter_tier" in input and input.cc_filter_tier() is not None else []
            state.apply_cc_filters(sub, brand, tier)

    # Eksekusi Proses File
    @reactive.Effect
    @reactive.event(input.btn_process_cycle_count)
    def _proc_cycle_count():
        f = input.upload_cycle_count_file()
        if not f:
            state.error_modal_message.set("Pilih file Multiple Adjustment terlebih dahulu!")
            state.show_error_modal.set(True)
            return
        with open(f[0]["datapath"], "rb") as fp:
            succ, msg = state.process_cycle_count_file(fp.read(), f[0]["name"])
        if succ:
            state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @render.download(filename="List_Bin_Cycle_Count.xlsx")
    def btn_dl_cycle_count():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_cc_filtered.to_excel(writer, sheet_name='CYCLE_COUNT', index=False)
        buf.seek(0)
        yield buf.getvalue()

# ==========================================================================
    # CYCLE COUNT ANALYZER CONTROLLER (KARTU MANDIRI ANTI-LONCAT)
    # ==========================================================================
    @render.ui
    def cca_bin_sys_ui():
        # 🌟 BACA CABANG YANG BENAR-BENAR DIPILIH OLEH USER
        b = state.cca_branch_selected()
        if not b or b == "":
            b = "SURABAYA"

        # Tarik BIN sesuai nama cabang terpilih dari BRANCH_BIN_MAPPING
        choices = BRANCH_BIN_MAPPING.get(str(b).upper().strip(), [])
        
        return ui.input_selectize(
            "cca_bin_sys", 
            f"🏭 BIN System ({b.upper()}):", 
            choices=choices, 
            multiple=True, 
            width="100%"
        )
    # ==========================================================================
    # KARTU STEP 1: HANYA MUNCUL JIKA CABANG SUDAH DIPILIH
    # ==========================================================================
    @render.ui
    def cca_step1_card_ui():
        br = state.cca_branch_selected()
        tujuan = state.cca_tujuan()

        # 🛑 Jika cabang belum dipilih: sembunyikan Step 1
        if not br or br == "":
            return ui.div()

        # 🛑 SEMUA CABANG (termasuk Surabaya & Malang) WAJIB pilih tujuan terlebih dahulu
        if not tujuan or tujuan == "":
            return ui.div()

        return ui.div(
            ui.h4("1️⃣ Upload Data Scan & All Data Stock", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
            ui.div(
                custom_uploader_box("cca_up_scan", "📥 DATA SCAN"),
                custom_uploader_box("cca_up_stock", "📥 STOCK SYSTEM"),
                style="display: flex; gap: 1rem; flex-wrap: wrap; width: 100%; margin-bottom: 0.5rem;"
            ),
            ui.output_ui("cca_step1_btn_ui"),
            ui.output_ui("cca_step1_results_ui"),
            class_="step-card-box",
            style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
        )
    # --- STEP 1 ---
    @render.ui
    def cca_step1_btn_ui():
        f1 = input.cca_up_scan() if "cca_up_scan" in input else None
        f2 = input.cca_up_stock() if "cca_up_stock" in input else None
        if f1 and f2:
            return ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-play", style="margin-right: 6px; font-size: 14px;"), "RUN COMPARE"),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_run_cca_step1', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ), style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
            )
        return ui.div(
            ui.tags.button("UPLOAD DATA SCAN & STOCK SYSTEM UNTUK MEMULAI", disabled=True, class_="btn-locked"),
            style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
        )

    @render.ui
    def cca_step1_results_ui():
        if not state.cca_step1_done(): return ui.div()
        return ui.div(
            ui.hr(style="margin: 1rem 0; border-color: #E2E8F0;"),
            ui.div(
                dark_metric_box("📦 QTY REAL +", f"{state.cca_qty_real_plus():,}", "#C5A059"),
                dark_metric_box("🔐 QTY SYSTEM +", f"{state.cca_qty_sys_plus():,}", "#E53E3E"),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
            ),
            # (Tombol download Step 1 dihilangkan)
            ui.navset_card_tab(
                ui.nav_panel("📋 DATA SCAN", ui.div(render_clean_table(state.df_cca_scan_headers(), state.df_cca_scan_rows(), "tbl_cca_scan"), style="padding: 0.75rem 0;")),
                ui.nav_panel("📊 STOCK SYSTEM", ui.div(render_clean_table(state.df_cca_stock_headers(), state.df_cca_stock_rows(), "tbl_cca_stock"), style="padding: 0.75rem 0;")),
                ui.nav_panel("➕ REAL +", ui.div(render_clean_table(state.df_cca_real_headers(), state.df_cca_real_rows(), "tbl_cca_real"), style="padding: 0.75rem 0;")),
                ui.nav_panel("➖ SYSTEM +", ui.div(render_clean_table(state.df_cca_sys_headers(), state.df_cca_sys_rows(), "tbl_cca_sys"), style="padding: 0.75rem 0;"))
            ), style="width: 100%;"
        )

    # ==========================================================================
    # CYCLE COUNT ANALYZER - STEP 1 EVENT HANDLER
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.btn_run_cca_step1)
    def _proc_cca_step1():
        f_scan, f_stock = input.cca_up_scan(), input.cca_up_stock()
        sub = input.cca_sub_kat() if "cca_sub_kat" in input else []
        brand = input.cca_brand() if "cca_brand" in input else []
        bin_sys = input.cca_bin_sys() if "cca_bin_sys" in input else []
        succ, msg = state.run_cca_step1(f_scan, f_stock, sub, brand, bin_sys)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            # ✅ AUTO SAVE STEP 1
            state.auto_save_cc_step_to_supabase(1, "Compare Scan vs System", {
                "qty_real_plus": state.cca_qty_real_plus(),
                "qty_sys_plus": state.cca_qty_sys_plus()
            })
            state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    # --- KARTU MANDIRI STEP 2 & 3 (CYCLE COUNT) ---
    @render.ui
    def cca_step2_card_ui():
        if not state.cca_step1_done(): return ui.div()
        step2_results = ui.div()
        if state.cca_step2_done():
            step2_results = ui.div(
                ui.hr(style="margin: 1rem 0; border-color: #E2E8F0;"),
                ui.div(
                    ui.h4("✅ HASIL ALOKASI", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0;"),
                    ui.download_button("btn_dl_cca_step2", ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "DOWNLOAD HASIL ALOKASI (.xlsx)"), style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"),
                    style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem;"
                ),
                ui.navset_card_tab(
                    ui.nav_panel("📊 ALLOCATION DETAIL", ui.div(render_clean_table(state.df_cca_alloc_headers(), state.df_cca_alloc_rows(), "tbl_cca_alloc"), style="padding: 0.75rem 0;")),
                    ui.nav_panel("📉 UPDATED SYSTEM", ui.div(render_clean_table(state.df_cca_sys_upd_headers(), state.df_cca_sys_upd_rows(), "tbl_cca_sys_upd"), style="padding: 0.75rem 0;")),
                    ui.nav_panel("📦 SET UP REAL +", ui.div(render_clean_table(state.df_cca_setup_real_headers(), state.df_cca_setup_real_rows(), "tbl_cca_setup_real"), style="padding: 0.75rem 0;"))
                ),
                ui.hr(style="margin: 1.5rem 0; border-color: #E2E8F0;"),
                ui.div(
                    ui.h4("📋 RECON REPORTS (HASIL STEP 1 - 3)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0;"),
                    ui.download_button(
                        "btn_dl_cca_rec_all", 
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px; font-size: 13px;"), "DOWNLOAD RECON STEP 3 FULL (.xlsx)"), 
                        style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer; font-size: 13px; box-shadow: 0 2px 6px rgba(16,185,129,0.25);"
                    ),
                    style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 1rem; flex-wrap: wrap; gap: 8px;"
                ),
                ui.div(
                    ui.div(
                        ui.div(
                            ui.h5("📋 REAL + RECON", style="font-size: 14px; font-weight: 800; color: #1A202C; margin: 0;"),
                            ui.download_button("btn_dl_cca_rec_real", ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 12px;"), "Download (.xlsx)"), style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 5px 12px; cursor: pointer; font-size: 12px;"),
                            style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.6rem;"
                        ),
                        render_clean_table(state.df_cca_rec_real_headers(), state.df_cca_rec_real_rows(), "tbl_cca_rec_real"),
                        style="flex: 1; min-width: 320px; background: #F8FAFC; padding: 1rem; border-radius: 8px; border: 1px solid #CBD5E0;"
                    ),
                    ui.div(
                        ui.div(
                            ui.h5("🔐 SYSTEM + OUTSTANDING", style="font-size: 14px; font-weight: 800; color: #1A202C; margin: 0;"),
                            ui.download_button("btn_dl_cca_rec_sys", ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 12px;"), "Download (.xlsx)"), style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 5px 12px; cursor: pointer; font-size: 12px;"),
                            style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.6rem;"
                        ),
                        render_clean_table(state.df_cca_rec_sys_headers(), state.df_cca_rec_sys_rows(), "tbl_cca_rec_sys"),
                        style="flex: 1; min-width: 320px; background: #F8FAFC; padding: 1rem; border-radius: 8px; border: 1px solid #CBD5E0;"
                    ),
                    style="display: flex; gap: 1rem; flex-wrap: wrap; width: 100%;"
                )
            )

        return ui.div(
            ui.h4("2️⃣ Upload BIN COVERAGE (ALL BIN DEFAULT & KARANTINA)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
            custom_uploader_box("cca_up_cov", "📥 FILE BIN COVERAGE"),
            # 👇 TOMBOL LANGSUNG (PASTI MUNCUL) 👇
            ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-play", style="margin-right: 6px; font-size: 14px;"), "RUN ALLOCATION"),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_run_cca_step2', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.75rem;"
            ),
            step2_results,
            class_="step-card-box",
            style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
        )
    @render.ui
    def cca_step2_btn_ui():
        f = input.cca_up_cov() if "cca_up_cov" in input else None
        if f:
            return ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-play", style="margin-right: 6px; font-size: 14px;"), "RUN ALLOCATION"),
                    onclick="document.body.classList.add('process-running'); Shiny.setInputValue('btn_run_cca_step2', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ), style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
            )
        return ui.div(ui.tags.button("UPLOAD FILE BIN COVERAGE UNTUK ALOKASI", disabled=True, class_="btn-locked"), style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;")

    # ==========================================================================
    # CYCLE COUNT ANALYZER - STEP 2 EVENT HANDLER
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.btn_run_cca_step2)
    def _proc_cca_step2():
        f = input.cca_up_cov()
        bin_cov = input.cca_bin_cov() if "cca_bin_cov" in input else []
        succ, msg = state.run_cca_step2(f, bin_cov)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            # ✅ AUTO SAVE STEP 2 (Menyimpan Qty Miss Location untuk Monitoring Tab 2)
            qty_miss_step2 = int(state._raw_df_cca_setup_real['QUANTITY'].sum()) if hasattr(state, '_raw_df_cca_setup_real') and not state._raw_df_cca_setup_real.empty and 'QUANTITY' in state._raw_df_cca_setup_real.columns else 0
            state.auto_save_cc_step_to_supabase(2, "Alokasi BIN Coverage & Recon", {
                "qty_miss_loc": qty_miss_step2,
                "total_allocated_rows": len(state.df_cca_alloc_rows()),
                "rec_real_count": len(state.df_cca_rec_real_rows()),
                "rec_sys_count": len(state.df_cca_rec_sys_rows())
            })
            state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @render.download(filename="Hasil_Alokasi_Step2.xlsx")
    def btn_dl_cca_step2():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_cca_alloc.to_excel(writer, sheet_name='ALLOCATION_DETAIL', index=False)
            state._raw_df_cca_sys_upd.to_excel(writer, sheet_name='UPDATED_SYSTEM', index=False)
            state._raw_df_cca_setup_real.to_excel(writer, sheet_name='SET_UP_REAL_PLUS', index=False)
        buf.seek(0)
        yield buf.getvalue()
# Handler Download Recon Step 3 di Cycle Count
    @render.download(filename="CycleCount_Real_Plus_Recon.xlsx")
    def btn_dl_cca_rec_real():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df = state._raw_df_cca_rec_real if not state._raw_df_cca_rec_real.empty else pd.DataFrame(columns=['BIN', 'SKU', 'ITEM NAME', 'QTY_SCAN', 'QTY_SYSTEM', 'DIFF', 'HASIL RECONCILIATION'])
            df.to_excel(writer, sheet_name='REAL_PLUS_RECON', index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(filename="CycleCount_System_Plus_Recon.xlsx")
    def btn_dl_cca_rec_sys():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df = state._raw_df_cca_rec_sys if not state._raw_df_cca_rec_sys.empty else pd.DataFrame(columns=['BIN', 'SKU', 'DIFF', 'HASIL REKONSILIASI'])
            df.to_excel(writer, sheet_name='SYSTEM_PLUS_RECON', index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(filename="CycleCount_Recon_Step3_Full.xlsx")
    def btn_dl_cca_rec_all():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df_r = state._raw_df_cca_rec_real if not state._raw_df_cca_rec_real.empty else pd.DataFrame(columns=['BIN', 'SKU', 'ITEM NAME', 'QTY_SCAN', 'QTY_SYSTEM', 'DIFF', 'HASIL RECONCILIATION'])
            df_s = state._raw_df_cca_rec_sys if not state._raw_df_cca_rec_sys.empty else pd.DataFrame(columns=['BIN', 'SKU', 'DIFF', 'HASIL REKONSILIASI'])
            df_r.to_excel(writer, sheet_name='REAL_PLUS_RECON', index=False)
            df_s.to_excel(writer, sheet_name='SYSTEM_OUTSTANDING', index=False)
        buf.seek(0)
        yield buf.getvalue()

# ==========================================================================
    # CYCLE COUNT ANALYZER - STEP 4 EVENT HANDLER & DOWNLOAD TAB 1 (FIXED)
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.btn_run_cca_step4)
    def _proc_cca_step4():
        f_recon = input.cca_up_recon_real() if "cca_up_recon_real" in input else None
        f_adj = input.cca_up_stock_adj() if "cca_up_stock_adj" in input else None
        succ, msg = state.run_cca_step4(f_recon, f_adj)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            # ✅ AUTO SAVE STEP 4
            state.auto_save_cc_step_to_supabase(4, "Recon Real + & Cek Stock Adj", {
                "qty_need_adj": state.cca_qty_need_adj(),
                "sku_need_adj": state.cca_sku_need_adj(),
                "miss_lookup_count": len(state.df_cca_miss4_rows())
            })
            state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)
    # 🌟 INI HANDLER DOWNLOAD TAB 1 YANG SEBELUMNYA HILANG:
    @render.download(filename="Real_Plus_Need_Adj_CCA.xlsx")
    def btn_dl_cca_step4():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df = state._raw_df_cca_adj4 if hasattr(state, "_raw_df_cca_adj4") and not state._raw_df_cca_adj4.empty else pd.DataFrame(columns=['BIN', 'SKU', 'ITEM NAME', 'QTY_SCAN', 'QTY_SYSTEM', 'DIFF', 'NEED_ADJ'])
            df.to_excel(writer, sheet_name='REAL_PLUS_NEED_ADJ', index=False)
        buf.seek(0)
        yield buf.getvalue()
    @render.download(filename="Hasil_Cek_Stock_Adj_CCA.xlsx")
    def btn_dl_cca_res4():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_cca_res4.to_excel(writer, sheet_name='HASIL_CEK_STOCK_ADJ', index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(filename="Miss_Lookup_SKU_CCA.xlsx")
    def btn_dl_cca_miss4():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_cca_miss4.to_excel(writer, sheet_name='MISS_LOOKUP_SKU', index=False)
        buf.seek(0)
        yield buf.getvalue()

    # ==========================================================================
    # CYCLE COUNT ANALYZER CONTROLLER (STEP 4: RECON REAL + & CEK STOCK ADJ)
    # ==========================================================================
    @render.ui
    def cca_step4_card_ui():
        if not state.cca_step2_done(): return ui.div()
        
        # JIKA DATA KOSONG: Tampilkan kartu hijau ringkas
        if state._raw_df_cca_rec_real.empty:
            return ui.div(
                ui.h4("3️⃣ RECON REAL + PROCESS", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.5rem;"),
                ui.div(
                    ui.tags.i(class_="fa-solid fa-circle-check", style="color: #22543D; font-size: 18px; margin-right: 8px;"),
                    ui.span("Semua item Real + telah ter-cover penuh oleh System + dan BIN Coverage (0 Selisih). Langkah rekonsiliasi Real + selesai otomatis.", style="font-weight: 600; font-size: 13px;"),
                    style="background: #C6F6D5; color: #22543D; padding: 0.85rem 1.25rem; border-radius: 8px; border: 1px solid #9AE6B4; display: flex; align-items: center;"
                ),
                class_="step-card-box",
                style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
            )

        step4_results = ui.div()
        if state.cca_step4_done():
            step4_results = ui.div(
                ui.hr(style="margin: 1rem 0; border-color: #E2E8F0;"),
                ui.div(
                    dark_metric_box("⚠️ TOTAL REAL + NEED ADJ", f"{state.cca_qty_need_adj():,} QTY", "#E53E3E"),
                    dark_metric_box("📦 TOTAL SKU", f"{state.cca_sku_need_adj():,} SKU", "#3182CE"),
                    style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
                ),
                ui.navset_card_tab(
                    ui.nav_panel(
                        "⚠️ REAL + NEED ADJ",
                        ui.div(
                            ui.div(
                                ui.download_button("btn_dl_cca_step4", ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 12px;"), "Download Need Adj (.xlsx)"), style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 6px 14px; cursor: pointer; font-size: 12px;"),
                                style="display: flex; justify-content: flex-end; margin-bottom: 0.5rem;"
                            ),
                            render_clean_table(state.df_cca_adj4_headers(), state.df_cca_adj4_rows(), "tbl_cca_adj4")
                        )
                    ),
                    ui.nav_panel(
                        "🔍 HASIL CEK STOCK ADJ",
                        ui.div(
                            ui.div(
                                ui.download_button("btn_dl_cca_res4", ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 12px;"), "Download Cek Adj (.xlsx)"), style="background-color: #3182CE; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 6px 14px; cursor: pointer; font-size: 12px;"),
                                style="display: flex; justify-content: flex-end; margin-bottom: 0.5rem;"
                            ),
                            render_clean_table(state.df_cca_res4_headers(), state.df_cca_res4_rows(), "tbl_cca_res4")
                        )
                    ),
                    ui.nav_panel(
                        "❌ MISS LOOKUP SKU ON BIN",
                        ui.div(
                            ui.div(
                                ui.download_button("btn_dl_cca_miss4", ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 12px;"), "Download Missing Items (.xlsx)"), style="background-color: #E53E3E; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 6px 14px; cursor: pointer; font-size: 12px;"),
                                style="display: flex; justify-content: flex-end; margin-bottom: 0.5rem;"
                            ),
                            render_clean_table(state.df_cca_miss4_headers(), state.df_cca_miss4_rows(), "tbl_cca_miss4")
                        )
                    )
                )
            )

        return ui.div(
            ui.h4("3️⃣ RECON REAL + PROCESS (DENGAN CEK STOCK ADJ)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
            ui.div(
                custom_uploader_box("cca_up_recon_real", "1. Sheet REAL + RECON"),
                custom_uploader_box("cca_up_stock_adj", "2. Sheet CEK STOCK ADJ (+) (Opsional/Rekomendasi)"),
                style="display: flex; gap: 1rem; width: 100%; margin-bottom: 0.5rem; flex-wrap: wrap;"
            ),
            ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-play", style="margin-right: 6px; font-size: 14px;"), "RUN RECON ANALYSIS"),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_run_cca_step4', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.75rem;"
            ),
            step4_results,
            class_="step-card-box",
            style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
        )
    # ==========================================================================
    # CYCLE COUNT ANALYZER - STEP 5: RECON SYSTEM + & CEK ADJUSTMENT
    # ==========================================================================
    @render.ui
    def cca_step5_card_ui():
        if not state.cca_step2_done() or not state.cca_step4_done():
            return ui.div()

        if state._raw_df_cca_rec_sys.empty:
            return ui.div(
                ui.h4("4️⃣ RECON SYSTEM + (SET UP KARANTINA)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.5rem;"),
                ui.div(
                    ui.tags.i(class_="fa-solid fa-circle-check", style="color: #22543D; font-size: 18px; margin-right: 8px;"),
                    ui.span("Tidak ada item System + Outstanding (0 Selisih). Tidak ada stok yang perlu dimutasi ke Karantina. Langkah karantina selesai otomatis.", style="font-weight: 600; font-size: 13px;"),
                    style="background: #C6F6D5; color: #22543D; padding: 0.85rem 1.25rem; border-radius: 8px; border: 1px solid #9AE6B4; display: flex; align-items: center;"
                ),
                class_="step-card-box",
                style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
            )

        step5_results = ui.div()
        if state.cca_step5_done():
            step5_results = ui.div(
                ui.hr(style="margin: 1rem 0; border-color: #E2E8F0;"),
                ui.div(
                    dark_metric_box("☣️ QTY TO KARANTINA", f"{state.cca_qty_karantina():,} QTY", "#ECC94B"),
                    dark_metric_box("🏷️ SKU TO KARANTINA", f"{state.cca_sku_karantina():,} SKU", "#ECC94B"),
                    style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
                ),
                ui.div(
                    ui.download_button(
                        "btn_dl_cca_karantina",
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "DOWNLOAD HASIL KARANTINA (.xlsx)"),
                        style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"
                    ),
                    style="display: flex; justify-content: flex-end; width: 100%; margin-bottom: 0.75rem;"
                ),
                ui.navset_card_tab(
                    ui.nav_panel("📦 HASIL KARANTINA", ui.div(render_clean_table(state.df_cca_karantina_headers(), state.df_cca_karantina_rows(), "tbl_cca_karantina"), style="padding: 0.75rem 0;")),
                    ui.nav_panel("🔍 DATA PENGECEKAN (AUDIT)", ui.div(render_clean_table(state.df_cca_check5_headers(), state.df_cca_check5_rows(), "tbl_cca_check5"), style="padding: 0.75rem 0;"))
                )
            )

        return ui.div(
            ui.h4("4️⃣ Recon System + Process (Set Up Karantina & Cek Adjustment)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
            ui.div(
                custom_uploader_box("cca_up_recon_sys", "1. Upload SYSTEM + RECON"),
                custom_uploader_box("cca_up_adj_sys", "2. Upload STOCK CEK ADJUSMENT (-) (Opsional)"),
                style="display: flex; gap: 1rem; width: 100%; margin-bottom: 0.5rem; flex-wrap: wrap;"
            ),
            ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-play", style="margin-right: 6px; font-size: 14px;"), "GENERATE KARANTINA"),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_run_cca_step5', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.75rem;"
            ),
            step5_results,
            class_="step-card-box",
            style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
        )

    # ==========================================================================
    # CYCLE COUNT ANALYZER - STEP 5 EVENT HANDLER
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.btn_run_cca_step5)
    def _proc_cca_step5():
        f1 = input.cca_up_recon_sys() if "cca_up_recon_sys" in input else None
        f2 = input.cca_up_adj_sys() if "cca_up_adj_sys" in input else None

        if state._raw_df_cca_rec_sys.empty:
            succ, msg = state.run_cca_step5(None, None)
        else:
            if not f1:
                ui.insert_ui(ui.tags.script("window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
                state.error_modal_message.set("Upload file SYSTEM + RECON terlebih dahulu!")
                state.show_error_modal.set(True)
                return
            succ, msg = state.run_cca_step5(f1, f2)

        ui.insert_ui(ui.tags.script("window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            # ✅ AUTO SAVE STEP 5
            state.auto_save_cc_step_to_supabase(5, "Recon System + & Karantina", {
                "qty_karantina": state.cca_qty_karantina(),
                "sku_karantina": state.cca_sku_karantina()
            })
            state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    # ==========================================================================
    # CYCLE COUNT ANALYZER - STEP 6: MISS LOCATION REPORT LENGKAP
    # ==========================================================================
    @render.ui
    def cca_step6_card_ui():
        if not state.cca_step2_done() or not state.cca_step5_done():
            return ui.div()

        step6_results = ui.div()
        if state.cca_step6_done():
            step6_results = ui.div(
                ui.hr(style="margin: 1rem 0; border-color: #E2E8F0;"),
                ui.div(
                    dark_metric_box("📦 TOTAL SKU MISS LOC.", f"{state.cca_sku_miss_loc():,} ITEM", "#3182CE"),
                    dark_metric_box("🔢 TOTAL QTY MISS LOC.", f"{state.cca_qty_miss_loc():,} ITEM", "#E53E3E"),
                    dark_metric_box("☣️ QTY KE KARANTINA", f"{state.cca_qty_karantina():,} ITEM", "#ECC94B"),
                    style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
                ),
                ui.div(
                    ui.download_button(
                        "btn_dl_cca_miss_loc", 
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "DOWNLOAD MISS LOC REPORT FULL (.xlsx)"), 
                        style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"
                    ),
                    style="display: flex; justify-content: flex-end; width: 100%; margin-bottom: 0.75rem;"
                ),
                ui.navset_card_tab(
                    ui.nav_panel("📄 Salah Letak (Rak ke Rak)", ui.div(render_clean_table(state.df_cca_miss_loc_headers(), state.df_cca_miss_loc_rows(), "tbl_cca_miss_loc"), style="padding: 0.75rem 0;")),
                    ui.nav_panel("☣️ Miss Loc ke Karantina", ui.div(render_clean_table(state.df_cca_karantina_headers(), state.df_cca_karantina_rows(), "tbl_cca_karan_loc"), style="padding: 0.75rem 0;")),
                    ui.nav_panel("📊 Summary Rekapitulasi", ui.div(render_clean_table(state.df_cca_sum_miss_headers(), state.df_cca_sum_miss_rows(), "tbl_cca_sum_miss"), style="padding: 0.75rem 0;"))
                )
            )

        return ui.div(
            ui.div(
                ui.h4("5️⃣ MISS LOCATION REPORT", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
                ui.div(
                    ui.tags.button(
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-chart-pie", style="margin-right: 6px; font-size: 14px;"), "GENERATE MISS LOC REPORT"),
                        onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_run_cca_step6', Math.random(), {priority: 'event'});",
                        class_="btn-red-gradient"
                    ),
                    style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
                ),
                step6_results,
                class_="step-card-box",
                style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
            ),
            # 🌟 GANTI BANNER STATIS LAMA DENGAN BANNER REAKTIF:
            ui.output_ui("cca_master_report_banner_ui")
        )
        
    # ==========================================================================
    # CYCLE COUNT ANALYZER - STEP 6 EVENT HANDLER
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.btn_run_cca_step6)
    def _proc_cca_step6():
        succ, msg = state.run_cca_step6()
        ui.insert_ui(ui.tags.script("window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            # ✅ AUTO SAVE STEP 6 (Full Summary)
            state.auto_save_cc_step_to_supabase(6, "Miss Location Report", {
                "sku_miss_loc": state.cca_sku_miss_loc(),
                "qty_miss_loc": state.cca_qty_miss_loc(),
                "qty_karantina": state.cca_qty_karantina()
            })
            state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @render.download(filename="Miss_Location_Report_Cycle_Count.xlsx")
    def btn_dl_cca_miss_loc():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_cca_miss_loc.to_excel(writer, sheet_name='MISS_LOC_RAK_KE_RAK', index=False)
            state._raw_df_cca_karantina.to_excel(writer, sheet_name='MISS_LOC_KE_KARANTINA', index=False)
            state._raw_df_cca_sum_miss.to_excel(writer, sheet_name='SUMMARY_MISS_LOCATION', index=False)
        buf.seek(0)
        yield buf.getvalue()

# ==========================================================================
    # HANDLER DOWNLOAD EXCEL STEP 5 KARANTINA (YANG SEBELUMNYA HILANG)
    # ==========================================================================
    @render.download(filename="Hasil_Karantina_CCA.xlsx")
    def btn_dl_cca_karantina():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df = getattr(state, "_raw_df_cca_karantina", pd.DataFrame())
            if not df.empty:
                df.to_excel(writer, sheet_name='KARANTINA_CCA', index=False)
            else:
                pd.DataFrame({"INFO": ["Tidak ada data karantina"]}).to_excel(writer, sheet_name='INFO', index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(
        filename=lambda: f"FULL_CYCLE_COUNT_{state.cca_branch_selected() or 'REPORT'}_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    )
    def btn_dl_cca_master_all():
        sheets_list = [
            ('1_DATA SCAN', getattr(state, "_raw_df_cca_scan", pd.DataFrame())),
            ('2_STOCK SYSTEM', getattr(state, "_raw_df_cca_stock", pd.DataFrame())),
            ('3_REAL PLUS', getattr(state, "_raw_df_cca_real_plus", pd.DataFrame())),
            ('4_SYSTEM PLUS', getattr(state, "_raw_df_cca_sys_plus", pd.DataFrame())),
            ('5_ALLOCATION DETAIL', getattr(state, "_raw_df_cca_alloc", pd.DataFrame())),
            ('6_SET UP REAL PLUS', getattr(state, "_raw_df_cca_setup_real", pd.DataFrame())),
            ('7_REAL PLUS RECON', getattr(state, "_raw_df_cca_rec_real", pd.DataFrame())),
            ('8_SYSTEM OUTSTANDING', getattr(state, "_raw_df_cca_rec_sys", pd.DataFrame())),
            ('9_REAL PLUS NEED ADJ', getattr(state, "_raw_df_cca_adj4", pd.DataFrame())),
            ('10_KARANTINA', getattr(state, "_raw_df_cca_karantina", pd.DataFrame())),
            ('11_CHECK AUDIT', getattr(state, "_raw_df_cca_check5", pd.DataFrame())),
            ('12_MISS LOCATION', getattr(state, "_raw_df_cca_miss_loc", pd.DataFrame())),
            ('13_SUMMARY MISS LOC', getattr(state, "_raw_df_cca_sum_miss", pd.DataFrame())),
        ]
        excel_bytes = build_full_report_bytes(sheets_list)
        yield excel_bytes
        
# ==========================================================================
    # COMPARE RTO CONTROLLER & HANDLERS
    # ==========================================================================
    @render.ui
    def rto_step1_results_ui():
        if not state.rto_step1_done(): return ui.div()
        return ui.div(
            ui.hr(style="margin: 1rem 0; border-color: #E2E8F0;"),
            ui.h4("📋 RINGKASAN HASIL DATA SCAN VS APPSHEET", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 1rem;"),
            ui.div(
                dark_metric_box("Total Qty Scan", f"{state.rto_q_total():,}", "#C5A059"),
                dark_metric_box("Qty Sesuai", f"{state.rto_q_sesuai():,}", "#10B981"),
                dark_metric_box("Qty Kelebihan", f"{state.rto_q_lebih():,}", "#E53E3E"),
                dark_metric_box("Qty Kurang", f"{state.rto_q_kurang():,}", "#DD6B20"),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
            ),
            ui.navset_card_tab(
                ui.nav_panel(
                    "📝 Summary Compare",
                    ui.div(
                        ui.div(
                            ui.download_button(
                                "btn_dl_rto_all",
                                ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "Download All Data (.xlsx)"),
                                style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"
                            ),
                            style="display: flex; justify-content: flex-end; width: 100%; margin-bottom: 0.75rem;"
                        ),
                        render_clean_table(state.df_rto_ds_headers(), state.df_rto_ds_rows(), "tbl_rto_ds"),
                        style="padding: 0.75rem 0;"
                    )
                ),
                ui.nav_panel(
                    "⚠️ Item Selisih",
                    ui.div(
                        ui.div(
                            ui.download_button(
                                "btn_dl_rto_selisih",
                                ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "Download Item Selisih (.xlsx)"),
                                style="background-color: #E50914; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"
                            ),
                            style="display: flex; justify-content: flex-end; width: 100%; margin-bottom: 0.75rem;"
                        ),
                        render_clean_table(state.df_rto_selisih_headers(), state.df_rto_selisih_rows(), "tbl_rto_selisih"),
                        style="padding: 0.75rem 0;"
                    )
                )
            ),
            style="width: 100%;"
        )

    @reactive.Effect
    @reactive.event(input.btn_run_rto_step1)
    def _proc_rto_step1():
        f1, f2 = input.uploader_rto_ds(), input.uploader_rto_app()
        if not f1 or not f2:
            state.error_modal_message.set("Pilih kedua file DS RTO & AppSheet RTO terlebih dahulu!")
            state.show_error_modal.set(True)
            return
        succ, msg = state.run_rto_step1(f1, f2)
        if succ: state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @render.download(filename="ALL_DATA_RTO.xlsx")
    def btn_dl_rto_all():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_rto_ds.to_excel(writer, sheet_name='ALL_DATA_RTO', index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(filename="DETAIL_SELISIH_RTO.xlsx")
    def btn_dl_rto_selisih():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_rto_selisih.to_excel(writer, sheet_name='SELISIH_RTO', index=False)
        buf.seek(0)
        yield buf.getvalue()

    # --- STEP 2: REFRESH DATA (SETELAH CEK REAL) ---
    @render.ui
    def rto_step2_card_ui():
        if not state.rto_step1_done(): return ui.div()
        return ui.div(
            ui.h4("🔄 2. Refresh Data (Setelah Cek Real)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
            custom_uploader_box("uploader_rto_cek", "Upload Hasil Cek Real"),
            ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-arrows-rotate", style="margin-right: 6px; font-size: 14px;"), "REFRESH DATA"),
                    onclick="document.body.classList.add('process-running'); Shiny.setInputValue('btn_run_rto_step2_refresh', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
            ),
            style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
        )

    @reactive.Effect
    @reactive.event(input.btn_run_rto_step2_refresh)
    def _proc_rto_step2_refresh():
        f = input.uploader_rto_cek()
        if not f:
            state.error_modal_message.set("Pilih file Hasil Cek Real terlebih dahulu!")
            state.show_error_modal.set(True)
            return
        succ, msg = state.run_rto_step2_refresh(f)
        if succ: state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    # --- STEP 3: COMPARE APPSHEET VS DRAFT JEZPRO ---
    @render.ui
    def rto_step3_card_ui():
        if not state.rto_step1_done(): return ui.div()
        step3_results = ui.div()
        if state.rto_draft_done():
            step3_results = ui.div(
                ui.hr(style="margin: 1rem 0; border-color: #E2E8F0;"),
                ui.h4("📋 RINGKASAN HASIL APPSHEET VS DRAFT", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 1rem;"),
                ui.div(
                    dark_metric_box("Total Qty Ambil", f"{state.rto_q_draft_total():,}", "#C5A059"),
                    dark_metric_box("Qty OK", f"{state.rto_q_ok():,}", "#10B981"),
                    dark_metric_box("Qty Perlu Edit", f"{state.rto_q_edit():,}", "#DD6B20"),
                    dark_metric_box("Qty Delete", f"{state.rto_q_del():,}", "#E53E3E"),
                    style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
                ),
                ui.div(
                    ui.download_button(
                        "btn_dl_rto_draft_comp",
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "Download Draft Compared (.xlsx)"),
                        style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"
                    ),
                    style="display: flex; justify-content: flex-end; width: 100%; margin-bottom: 0.75rem;"
                ),
                render_clean_table(state.df_rto_draft_comp_headers(), state.df_rto_draft_comp_rows(), "tbl_rto_draft_comp")
            )

        return ui.div(
            ui.h4("3️⃣ Upload Draft Jezpro & Compare", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
            custom_uploader_box("uploader_rto_draft", "Upload Draft Jezpro"),
            ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-magnifying-glass", style="margin-right: 6px; font-size: 14px;"), "COMPARE DRAFT JEZPRO"),
                    onclick="document.body.classList.add('process-running'); Shiny.setInputValue('btn_run_rto_step3_draft', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
            ),
            step3_results,
            style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
        )

    @reactive.Effect
    @reactive.event(input.btn_run_rto_step3_draft)
    def _proc_rto_step3_draft():
        f = input.uploader_rto_draft()
        if not f:
            state.error_modal_message.set("Pilih file Draft Jezpro terlebih dahulu!")
            state.show_error_modal.set(True)
            return
        succ, msg = state.run_rto_step3_draft(f)
        if succ: state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @render.download(filename="DRAFT_COMPARED.xlsx")
    def btn_dl_rto_draft_comp():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_rto_draft_comp.to_excel(writer, sheet_name='DRAFT_COMPARED', index=False)
        buf.seek(0)
        yield buf.getvalue()

    # --- STEP 4: GENERATE NEW DRAFT RTO ---
    @render.ui
    def rto_step4_card_ui():
        if not state.rto_draft_done(): return ui.div()
        step4_results = ui.div()
        if state.rto_new_draft_done():
            step4_results = ui.div(
                ui.hr(style="margin: 1rem 0; border-color: #E2E8F0;"),
                ui.div(
                    dark_metric_box("📦 Total QTY New Draft", f"{state.rto_q_new_draft_total():,} PCS", "#10B981"),
                    style="display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
                ),
                ui.div(
                    ui.download_button(
                        "btn_dl_rto_new_draft",
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "Download New Draft (.xlsx)"),
                        style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"
                    ),
                    style="display: flex; justify-content: flex-end; width: 100%; margin-bottom: 0.75rem;"
                ),
                render_clean_table(state.df_rto_new_draft_headers(), state.df_rto_new_draft_rows(), "tbl_rto_new_draft")
            )

        return ui.div(
            ui.h4("4️⃣ Generate New Draft Jezpro", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
            ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-file-circle-plus", style="margin-right: 6px; font-size: 14px;"), "GENERATE NEW DRAFT"),
                    onclick="document.body.classList.add('process-running'); Shiny.setInputValue('btn_run_rto_step4_new_draft', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
            ),
            step4_results,
            style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
        )

    @reactive.Effect
    @reactive.event(input.btn_run_rto_step4_new_draft)
    def _proc_rto_step4_new_draft():
        succ, msg = state.run_rto_step4_new_draft()
        if succ: state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @render.download(filename="NEW_DRAFT_RTO.xlsx")
    def btn_dl_rto_new_draft():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_rto_new_draft.to_excel(writer, sheet_name='NEW_DRAFT', index=False)
        buf.seek(0)
        yield buf.getvalue()

# ==========================================================================
    # STOCK OPNAME ANALYZER CONTROLLER & HANDLERS
    # ==========================================================================
    @render.ui
    def so_bin_sys_ui():
        b = input.so_branch() if "so_branch" in input else "SURABAYA"
        choices = BRANCH_BIN_MAPPING.get(b, [])
        return ui.input_selectize("so_bin_sys", "🏭 BIN System:", choices=choices, multiple=True, width="100%")

# --- KUNCI OTOMATIS TOMBOL STEP 1 (STOCK OPNAME) ---
    @render.ui
    def so_step1_btn_ui():
        f1 = input.so_up_scan() if "so_up_scan" in input else None
        f2 = input.so_up_stock() if "so_up_stock" in input else None
        
        # Jika kedua file sudah di-upload -> Tombol Merah Aktif
        if (f1 and len(f1) > 0) and (f2 and len(f2) > 0):
            return ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-play", style="margin-right: 6px; font-size: 14px;"), "RUN COMPARE"),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_run_so_step1', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
            )
        
        # Jika belum ada file / belum lengkap -> Tombol Terkunci (Gembok Abu-abu)
        return ui.div(
            ui.tags.button(
                ui.tags.i(class_="fa-solid fa-lock", style="margin-right: 6px; font-size: 14px;"),
                "UPLOAD DATA SCAN & STOCK SYSTEM UNTUK MEMULAI",
                disabled=True,
                class_="btn-locked"
            ),
            style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
        )
    # --- STEP 1 ---
    @render.ui
    def so_step1_results_ui():
        if not state.so_step1_done(): return ui.div()
        return ui.div(
            ui.hr(style="margin: 1rem 0; border-color: #E2E8F0;"),
            ui.div(
                dark_metric_box("📦 QTY REAL +", f"{state.so_qty_real_plus():,}", "#C5A059"),
                dark_metric_box("🔐 QTY SYSTEM +", f"{state.so_qty_sys_plus():,}", "#E53E3E"),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
            ),
            # (Tombol download Step 1 dihilangkan)
            ui.navset_card_tab(
                ui.nav_panel("📋 DATA SCAN", ui.div(render_clean_table(state.df_so_scan_headers(), state.df_so_scan_rows(), "tbl_so_scan"), style="padding: 0.75rem 0;")),
                ui.nav_panel("📊 STOCK SYSTEM", ui.div(render_clean_table(state.df_so_stock_headers(), state.df_so_stock_rows(), "tbl_so_stock"), style="padding: 0.75rem 0;")),
                ui.nav_panel("➕ REAL +", ui.div(render_clean_table(state.df_so_real_headers(), state.df_so_real_rows(), "tbl_so_real"), style="padding: 0.75rem 0;")),
                ui.nav_panel("➖ SYSTEM +", ui.div(render_clean_table(state.df_so_sys_headers(), state.df_so_sys_rows(), "tbl_so_sys"), style="padding: 0.75rem 0;"))
            ), style="width: 100%;"
        )

    @reactive.Effect
    @reactive.event(input.btn_run_so_step1)
    def _proc_so_step1():
        f_scan, f_stock = input.so_up_scan(), input.so_up_stock()
        if not f_scan or not f_stock:
            state.error_modal_message.set("Pilih kedua file Data Scan & Stock System terlebih dahulu!")
            state.show_error_modal.set(True)
            return

        sub = input.so_sub_kat() if "so_sub_kat" in input else []
        bin_sys = input.so_bin_sys() if "so_bin_sys" in input else []
        succ, msg = state.run_so_step1(f_scan, f_stock, sub, bin_sys)
        if succ: state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)


    # --- KARTU MANDIRI STEP 2 & 3 (STOCK OPNAME) ---
    @render.ui
    def so_step2_card_ui():
        if not state.so_step1_done(): return ui.div()
        step2_results = ui.div()
        if state.so_step2_done():
            step2_results = ui.div(
                ui.hr(style="margin: 1rem 0; border-color: #E2E8F0;"),
                ui.div(
                    ui.h4("✅ HASIL ALOKASI", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0;"),
                    ui.download_button("btn_dl_so_step2", ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "DOWNLOAD HASIL ALOKASI (.xlsx)"), style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"),
                    style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem;"
                ),
                ui.navset_card_tab(
                    ui.nav_panel("📊 ALLOCATION DETAIL", ui.div(render_clean_table(state.df_so_alloc_headers(), state.df_so_alloc_rows(), "tbl_so_alloc"), style="padding: 0.75rem 0;")),
                    ui.nav_panel("📉 UPDATED SYSTEM", ui.div(render_clean_table(state.df_so_sys_upd_headers(), state.df_so_sys_upd_rows(), "tbl_so_sys_upd"), style="padding: 0.75rem 0;")),
                    ui.nav_panel("📦 SET UP REAL +", ui.div(render_clean_table(state.df_so_setup_real_headers(), state.df_so_setup_real_rows(), "tbl_so_setup_real"), style="padding: 0.75rem 0;"))
                ),
                ui.hr(style="margin: 1.5rem 0; border-color: #E2E8F0;"),
                
                # --- BAGIAN RECON STEP 3 DENGAN TOMBOL DOWNLOAD LENGKAP & STABIL ---
                ui.div(
                    ui.h4("📋 RECON REPORTS (HASIL STEP 1 - 3)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0;"),
                    ui.download_button(
                        "btn_dl_so_rec_all", 
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px; font-size: 13px;"), "DOWNLOAD RECON STEP 3 FULL (.xlsx)"), 
                        style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer; font-size: 13px; box-shadow: 0 2px 6px rgba(16,185,129,0.25);"
                    ),
                    style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 1rem; flex-wrap: wrap; gap: 8px;"
                ),
                ui.div(
                    # Box 1: Real + Recon
                    ui.div(
                        ui.div(
                            ui.h5("📋 REAL + RECON", style="font-size: 14px; font-weight: 800; color: #1A202C; margin: 0;"),
                            ui.download_button("btn_dl_so_rec_real", ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 12px;"), "Download (.xlsx)"), style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 5px 12px; cursor: pointer; font-size: 12px;"),
                            style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.6rem;"
                        ),
                        render_clean_table(state.df_so_rec_real_headers(), state.df_so_rec_real_rows(), "tbl_so_rec_real"),
                        style="flex: 1; min-width: 320px; background: #F8FAFC; padding: 1rem; border-radius: 8px; border: 1px solid #CBD5E0;"
                    ),
                    # Box 2: System + Recon
                    ui.div(
                        ui.div(
                            ui.h5("🔐 SYSTEM + RECON (OUTSTANDING)", style="font-size: 14px; font-weight: 800; color: #1A202C; margin: 0;"),
                            ui.download_button("btn_dl_so_rec_sys", ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 12px;"), "Download (.xlsx)"), style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 5px 12px; cursor: pointer; font-size: 12px;"),
                            style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.6rem;"
                        ),
                        render_clean_table(state.df_so_rec_sys_headers(), state.df_so_rec_sys_rows(), "tbl_so_rec_sys"),
                        style="flex: 1; min-width: 320px; background: #F8FAFC; padding: 1rem; border-radius: 8px; border: 1px solid #CBD5E0;"
                    ),
                    style="display: flex; gap: 1rem; flex-wrap: wrap; width: 100%;"
                )
            )

        return ui.div(
            ui.h4("2️⃣ Upload BIN COVERAGE (ALL BIN DEFAULT & KARANTINA)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
            custom_uploader_box("so_up_cov", "📥 FILE BIN COVERAGE"),
            ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-play", style="margin-right: 6px; font-size: 14px;"), "RUN ALLOCATION"),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_run_so_step2', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
            ),
            step2_results,
            style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
        )

    @reactive.Effect
    @reactive.event(input.btn_run_so_step2)
    def _proc_so_step2():
        f = input.so_up_cov()
        if not f:
            state.error_modal_message.set("Pilih file BIN Coverage terlebih dahulu!")
            state.show_error_modal.set(True)
            return
        bin_cov = input.so_bin_cov() if "so_bin_cov" in input else []
        succ, msg = state.run_so_step2(f, bin_cov)
        if succ: state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @render.download(filename="Hasil_Alokasi_SO.xlsx")
    def btn_dl_so_step2():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_so_alloc.to_excel(writer, sheet_name='ALLOCATION_DETAIL', index=False)
            state._raw_df_so_sys_upd.to_excel(writer, sheet_name='UPDATED_SYSTEM', index=False)
            state._raw_df_so_setup_real.to_excel(writer, sheet_name='SET_UP_REAL_PLUS', index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(filename="Report_Real_Plus_Recon.xlsx")
    def btn_dl_so_rec_real():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df = state._raw_df_so_rec_real if not state._raw_df_so_rec_real.empty else pd.DataFrame(columns=['BIN', 'SKU', 'ITEM NAME', 'QTY_SCAN', 'QTY_SYSTEM', 'DIFF', 'HASIL RECONCILIATION'])
            df.to_excel(writer, sheet_name='REAL_PLUS_RECON', index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(filename="Report_System_Plus_Recon.xlsx")
    def btn_dl_so_rec_sys():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df = state._raw_df_so_rec_sys if not state._raw_df_so_rec_sys.empty else pd.DataFrame(columns=['BIN', 'SKU', 'DIFF', 'HASIL REKONSILIASI'])
            df.to_excel(writer, sheet_name='SYSTEM_PLUS_RECON', index=False)
        buf.seek(0)
        yield buf.getvalue()

    # Tombol Download 2 Sheet Sekaligus untuk Stock Opname
    @render.download(filename="Report_SO_Recon_Step3_Full.xlsx")
    def btn_dl_so_rec_all():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df_r = state._raw_df_so_rec_real if not state._raw_df_so_rec_real.empty else pd.DataFrame(columns=['BIN', 'SKU', 'ITEM NAME', 'QTY_SCAN', 'QTY_SYSTEM', 'DIFF', 'HASIL RECONCILIATION'])
            df_s = state._raw_df_so_rec_sys if not state._raw_df_so_rec_sys.empty else pd.DataFrame(columns=['BIN', 'SKU', 'DIFF', 'HASIL REKONSILIASI'])
            df_r.to_excel(writer, sheet_name='REAL_PLUS_RECON', index=False)
            df_s.to_excel(writer, sheet_name='SYSTEM_OUTSTANDING', index=False)
        buf.seek(0)
        yield buf.getvalue()

    # ==========================================================================
    # STOCK OPNAME ANALYZER - STEP 4 EVENT HANDLER
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.btn_run_so_step4)
    def _proc_so_step4():
        f_r = input.so_up_r4() if "so_up_r4" in input else None
        f_s = input.so_up_s4() if "so_up_s4" in input else None
        f_m = input.so_up_m5() if "so_up_m5" in input else None

        succ, msg = state.run_so_step4(f_r, f_s, f_m)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)
    # ==========================================================================
    # HANDLER DOWNLOAD EXCEL UNTUK STOCK OPNAME STEP 4 (FINAL ADJUSTMENT +)
    # ==========================================================================
    @render.download(filename="Multiple_Adj_Plus_SO.xlsx")
    def btn_dl_so_mult():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df = getattr(state, "_raw_df_so_mult", pd.DataFrame())
            df.to_excel(writer, sheet_name='MULTIPLE_ADJ_PLUS', index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(filename="Single_Adj_Plus_SO.xlsx")
    def btn_dl_so_sing():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df = getattr(state, "_raw_df_so_sing", pd.DataFrame())
            df.to_excel(writer, sheet_name='SINGLE_ADJ_PLUS', index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(filename="Hasil_Cek_Adj_Plus_SO.xlsx")
    def btn_dl_so_res4():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df = getattr(state, "_raw_df_so_res4", pd.DataFrame())
            df.to_excel(writer, sheet_name='HASIL_CEK_ADJ_PLUS', index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(filename="Set_Up_Real_Plus_SO.xlsx")
    def btn_dl_so_setup4():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df = getattr(state, "_raw_df_so_setup4", pd.DataFrame())
            df.to_excel(writer, sheet_name='SET_UP_REAL_PLUS', index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(filename="Miss_Lookup_SKU_SO.xlsx")
    def btn_dl_so_miss4():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df = getattr(state, "_raw_df_so_miss4", pd.DataFrame())
            df.to_excel(writer, sheet_name='MISS_LOOKUP_SKU', index=False)
        buf.seek(0)
        yield buf.getvalue()

    # 🌟 Sekalian lengkapi untuk Step 5 (Karantina) yang tombolnya juga belum ada handlernya:
    @render.download(filename="Hasil_Karantina_SO.xlsx")
    def btn_dl_so_karantina():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df = getattr(state, "_raw_df_so_karantina", pd.DataFrame())
            df.to_excel(writer, sheet_name='KARANTINA_SO', index=False)
        buf.seek(0)
        yield buf.getvalue()
    # ==========================================================================
    # STOCK OPNAME CONTROLLER (STEP 4, 5, & 6)
    # ==========================================================================
    # --- STEP 4 STOCK OPNAME ---
    @render.ui
    def so_step4_card_ui():
        if not state.so_step2_done(): return ui.div()

        # JIKA DATA KOSONG: Tampilkan kartu hijau ringkas
        if state._raw_df_so_rec_real.empty:
            return ui.div(
                ui.h4("3️⃣ Final Adjustment + Process", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.5rem;"),
                ui.div(
                    ui.tags.i(class_="fa-solid fa-circle-check", style="color: #22543D; font-size: 18px; margin-right: 8px;"),
                    ui.span("Semua item Real + telah ter-cover penuh oleh System + dan BIN Coverage (0 Selisih). Langkah penyesuaian plus selesai otomatis.", style="font-weight: 600; font-size: 13px;"),
                    style="background: #C6F6D5; color: #22543D; padding: 0.85rem 1.25rem; border-radius: 8px; border: 1px solid #9AE6B4; display: flex; align-items: center;"
                ),
                style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
            )

        # JIKA ADA DATA: Tampilkan 3 uploader dan hasil tab normal
        # JIKA ADA DATA: Tampilkan 3 uploader dan hasil tab normal
        step4_results = ui.div()
        btn_green_style = "background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 6px 14px; cursor: pointer; font-size: 12px;"
        btn_red_style = "background-color: #E53E3E; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 6px 14px; cursor: pointer; font-size: 12px;"

        if state.so_step4_done():
            step4_results = ui.div(
                ui.hr(style="margin: 1rem 0; border-color: #E2E8F0;"),
                ui.navset_card_tab(
                    ui.nav_panel("📦 MULTIPLE ADJ +", ui.div(ui.div(ui.download_button("btn_dl_so_mult", ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px;"), "Download Multiple Adj + (.xlsx)"), style=btn_green_style), style="display: flex; justify-content: flex-end; margin-bottom: 0.5rem;"), render_clean_table(state.df_so_mult_headers(), state.df_so_mult_rows(), "tbl_so_mult"))),
                    ui.nav_panel("⚠️ SINGLE ADJ +", ui.div(ui.div(ui.download_button("btn_dl_so_sing", ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px;"), "Download Single Adj + (.xlsx)"), style=btn_green_style), style="display: flex; justify-content: flex-end; margin-bottom: 0.5rem;"), render_clean_table(state.df_so_sing_headers(), state.df_so_sing_rows(), "tbl_so_sing"))),
                    ui.nav_panel("🔍 CEK ADJ + RESULT", ui.div(ui.div(ui.download_button("btn_dl_so_res4", ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px;"), "Download Hasil Cek Adj + (.xlsx)"), style=btn_green_style), style="display: flex; justify-content: flex-end; margin-bottom: 0.5rem;"), render_clean_table(state.df_so_res4_headers(), state.df_so_res4_rows(), "tbl_so_res4"))),
                    ui.nav_panel("➡️ SET UP REAL +", ui.div(ui.div(ui.download_button("btn_dl_so_setup4", ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px;"), "Download Set Up Real + (.xlsx)"), style=btn_green_style), style="display: flex; justify-content: flex-end; margin-bottom: 0.5rem;"), render_clean_table(state.df_so_setup4_headers(), state.df_so_setup4_rows(), "tbl_so_setup4"))),
                    ui.nav_panel("❌ Miss Lookup SKU on BIN", ui.div(ui.div(ui.download_button("btn_dl_so_miss4", ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px;"), "Download Missing Items (.xlsx)"), style=btn_red_style), style="display: flex; justify-content: flex-end; margin-bottom: 0.5rem;"), render_clean_table(state.df_so_miss4_headers(), state.df_so_miss4_rows(), "tbl_so_miss4")))
                )
            )
        return ui.div(
            ui.h4("3️⃣ Final Adjustment + Process (3 File Upload)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
            ui.div(
                custom_uploader_box("so_up_r4", "1. Sheet REAL + RECON"),
                custom_uploader_box("so_up_s4", "2. Sheet CEK STOCK ADJ +"),
                custom_uploader_box("so_up_m5", "3. File STAGGING INBOUND"),
                style="display: flex; gap: 1rem; width: 100%; margin-bottom: 0.5rem; flex-wrap: wrap;"
            ),
            ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-play", style="margin-right: 6px; font-size: 14px;"), "RUN FINAL ADJUSTMENT"),
                    onclick="document.body.classList.add('process-running'); Shiny.setInputValue('btn_run_so_step4', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
            ),
            step4_results,
            style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
        )

    # --- STEP 5 STOCK OPNAME ---
    @render.ui
    def so_step5_card_ui():
        if not state.so_step2_done() or not state.so_step4_done():
            return ui.div()

        # JIKA DATA KOSONG: Tampilkan kartu hijau ringkas
        if state._raw_df_so_rec_sys.empty:
            return ui.div(
                ui.h4("4️⃣ Recon System + Process (Set Up Karantina)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.5rem;"),
                ui.div(
                    ui.tags.i(class_="fa-solid fa-circle-check", style="color: #22543D; font-size: 18px; margin-right: 8px;"),
                    ui.span("Tidak ada item System + Outstanding (0 Selisih). Tidak ada stok yang perlu dimutasi ke Karantina. Langkah karantina selesai otomatis.", style="font-weight: 600; font-size: 13px;"),
                    style="background: #C6F6D5; color: #22543D; padding: 0.85rem 1.25rem; border-radius: 8px; border: 1px solid #9AE6B4; display: flex; align-items: center;"
                ),
                style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
            )

        # JIKA ADA DATA: Tampilkan 2 uploader karantina normal
        step5_results = ui.div()
        if state.so_step5_done():
            step5_results = ui.div(
                ui.hr(style="margin: 1rem 0; border-color: #E2E8F0;"),
                ui.div(
                    dark_metric_box("☣️ QTY TO KARANTINA", f"{state.so_qty_karantina():,} QTY", "#ECC94B"),
                    dark_metric_box("🏷️ SKU TO KARANTINA", f"{state.so_sku_karantina():,} SKU", "#ECC94B"),
                    style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
                ),
                ui.div(
                    ui.download_button("btn_dl_so_karantina", ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "DOWNLOAD HASIL KARANTINA (.xlsx)"), style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"),
                    style="display: flex; justify-content: flex-end; width: 100%; margin-bottom: 0.75rem;"
                ),
                ui.navset_card_tab(
                    ui.nav_panel("📦 HASIL KARANTINA", ui.div(render_clean_table(state.df_so_karantina_headers(), state.df_so_karantina_rows(), "tbl_so_karantina"), style="padding: 0.75rem 0;")),
                    ui.nav_panel("🔍 DATA PENGECEKAN (AUDIT)", ui.div(render_clean_table(state.df_so_check5_headers(), state.df_so_check5_rows(), "tbl_so_check5"), style="padding: 0.75rem 0;"))
                )
            )

        return ui.div(
            ui.h4("4️⃣ Recon System + Process (Set Up Karantina)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
            ui.div(
                custom_uploader_box("so_up_k6", "1. Upload SYSTEM + RECON"),
                custom_uploader_box("so_up_adj6", "2. Upload STOCK CEK ADJUSMENT (-)"),
                style="display: flex; gap: 1rem; width: 100%; margin-bottom: 0.5rem; flex-wrap: wrap;"
            ),
            ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-play", style="margin-right: 6px; font-size: 14px;"), "GENERATE KARANTINA"),
                    onclick="document.body.classList.add('process-running'); Shiny.setInputValue('btn_run_so_step5', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
            ),
            step5_results,
            style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
        )

    @reactive.Effect
    @reactive.event(input.btn_run_so_step5)
    def _proc_so_step5():
        f1 = input.so_up_k6() if "so_up_k6" in input else None
        f2 = input.so_up_adj6() if "so_up_adj6" in input else None

        if state._raw_df_so_rec_sys.empty:
            succ, msg = state.run_so_step5(None, None)
        else:
            if not f1 or not f2:
                state.error_modal_message.set("Upload kedua file (System+ Recon & Stock Cek Adj -) terlebih dahulu!")
                state.show_error_modal.set(True)
                return
            succ, msg = state.run_so_step5(f1, f2)

        if succ:
            state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    # --- STEP 6 STOCK OPNAME ---
    @render.ui
    def so_step6_card_ui():
        # Step 6 baru muncul jika Step 2 dan Step 5 selesai
        if not state.so_step2_done() or not state.so_step5_done():
            return ui.div()

        # 1. Hasil Miss Location (5A)
        miss_loc_results = ui.div()
        if state.so_step6a_done():
            miss_loc_results = ui.div(
                ui.hr(style="margin: 1rem 0; border-color: #E2E8F0;"),
                ui.div(
                    dark_metric_box("📦 TOTAL SKU MISS LOC.", f"{state.so_sku_miss_loc():,} ITEM", "#3182CE"),
                    dark_metric_box("🔢 TOTAL QTY MISS LOC.", f"{state.so_qty_miss_loc():,} ITEM", "#E53E3E"),
                    style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
                ),
                ui.div(
                    ui.download_button(
                        "btn_dl_so_miss_loc", 
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "DOWNLOAD MISS LOC REPORT (.xlsx)"), 
                        style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"
                    ),
                    style="display: flex; justify-content: flex-end; width: 100%; margin-bottom: 0.75rem;"
                ),
                ui.navset_card_tab(
                    ui.nav_panel("📄 Detail List", ui.div(render_clean_table(state.df_so_miss_loc_headers(), state.df_so_miss_loc_rows(), "tbl_so_miss_loc"), style="padding: 0.75rem 0;")),
                    ui.nav_panel("📊 Summary", ui.div(render_clean_table(state.df_so_sum_miss_headers(), state.df_so_sum_miss_rows(), "tbl_so_sum_miss"), style="padding: 0.75rem 0;"))
                )
            )

        # 2. Hasil Summary Adjustment (5B)
        summary_adj_results = ui.div()
        if state.so_step6b_done():
            c_val_p = "#10B981" if state.so_adj_val_p() >= 0 else "#E53E3E"
            c_val_m = "#EF4444"
            c_val_n = "#10B981" if state.so_adj_val_net() >= 0 else "#E53E3E"
            net_sign = "+" if state.so_adj_val_net() > 0 else ""

            summary_adj_results = ui.div(
                ui.hr(style="margin: 1rem 0; border-color: #E2E8F0;"),
                # Baris 1: Nilai Finansial (Rp)
                ui.div(
                    dark_metric_box("📈 TOTAL VALUE ADJ (+)", f"Rp {state.so_adj_val_p():,.0f}", c_val_p),
                    dark_metric_box("📉 TOTAL VALUE ADJ (-)", f"-Rp {abs(state.so_adj_val_m()):,.0f}", c_val_m),
                    dark_metric_box("⚖️ NET VALUE ADJ", f"{net_sign}Rp {state.so_adj_val_net():,.0f}", c_val_n),
                    style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
                ),
                # Baris 2: Kuantitas Fisik
                ui.div(
                    dark_metric_box("🟢 TOTAL QTY ADJ (+)", f"{state.so_adj_qty_p():,} ITEM", "#10B981"),
                    dark_metric_box("🔴 TOTAL QTY ADJ (-)", f"{state.so_adj_qty_m():,} ITEM", "#E53E3E"),
                    dark_metric_box("🔺 TOTAL SKU ADJ", f"{state.so_adj_sku_tot():,} SKU", "#3182CE"),
                    style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
                ),
                ui.div(
                    ui.download_button(
                        "btn_dl_so_adj_master", 
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "DOWNLOAD MASTER ADJUSTMENT REPORT (.xlsx)"), 
                        style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"
                    ),
                    style="display: flex; justify-content: flex-end; width: 100%; margin-bottom: 0.75rem;"
                ),
                ui.navset_card_tab(
                    ui.nav_panel("📄 Detail Report", ui.div(render_clean_table(state.df_so_adj_detail_headers(), state.df_so_adj_detail_rows(), "tbl_so_adj_det"), style="padding: 0.75rem 0;")),
                    ui.nav_panel("📊 Summary Adjustment", ui.div(render_clean_table(state.df_so_adj_sum_headers(), state.df_so_adj_sum_rows(), "tbl_so_adj_sum"), style="padding: 0.75rem 0;"))
                )
            )

        return ui.div(
            # 5A. Bagian Miss Location
            ui.div(
                ui.h4("5️⃣ Miss Location Report", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
                ui.div(
                    ui.tags.button(
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-chart-pie", style="margin-right: 6px; font-size: 14px;"), "GENERATE MISS LOC REPORT"),
                        onclick="document.body.classList.add('process-running'); Shiny.setInputValue('btn_run_so_step6_miss', Math.random(), {priority: 'event'});",
                        class_="btn-red-gradient"
                    ),
                    style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
                ),
                miss_loc_results,
                style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
            ),

            # 5B. Bagian Summary Adjustment
            ui.div(
                ui.h4("6️⃣ Summary Adjustment Report (Financial & Inventory)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
                ui.div(
                    custom_uploader_box("so_up_adj_minus", "Upload STOCK ADJ - (Opsional)"),
                    custom_uploader_box("so_up_adj_plus", "Upload STOCK ADJ + (Opsional)"),
                    style="display: flex; gap: 1rem; width: 100%; margin-bottom: 0.5rem; flex-wrap: wrap;"
                ),
                ui.div(
                    ui.tags.button(
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-calculator", style="margin-right: 6px; font-size: 14px;"), "RUN SUMMARY ADJUSTMENT"),
                        onclick="document.body.classList.add('process-running'); Shiny.setInputValue('btn_run_so_step6_adj', Math.random(), {priority: 'event'});",
                        class_="btn-red-gradient"
                    ),
                    style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
                ),
                summary_adj_results,
                style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
            ),

            # 🌟 5C. MASTER REPORT DENGAN TOMBOL "OVERVIEW ALL HASIL (VISUAL)"
            ui.div(
                ui.div(
                    ui.div(
                        ui.h4("🏆 Master Report & Executive Overview (Stock Opname)", style="font-size: 16px; font-weight: 800; color: #065F46; margin: 0 0 4px 0;"),
                        ui.p("Unduh kompilasi laporan lengkap atau buka rangkuman visual eksekutif.", style="color: #047857; font-size: 13px; margin: 0;"),
                    ),
                    ui.div(
                        # Tombol Visualizer Overview
                        ui.tags.button(
                            ui.tags.span(
                                ui.tags.i(class_="fa-solid fa-chart-pie", style="margin-right: 8px; font-size: 14px;"),
                                "📊 OVERVIEW ALL HASIL (VISUAL)"
                            ),
                            onclick="Shiny.setInputValue('btn_open_so_overview_modal', Math.random(), {priority: 'event'});",
                            style="background: #1A202C; color: #FFFFFF; font-weight: 800; border-radius: 8px; border: 1.5px solid #4A5568; padding: 10px 18px; cursor: pointer; font-size: 13px; box-shadow: 0 4px 12px rgba(0,0,0,0.15);"
                        ),
                        # Tombol Download Full Report
                        ui.download_button(
                            "btn_dl_so_master_all",
                            ui.tags.span(
                                ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 8px; font-size: 14px;"),
                                "DOWNLOAD FULL REPORT (.XLSX)"
                            ),
                            style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border-radius: 8px; border: none; padding: 10px 20px; cursor: pointer; box-shadow: 0 4px 12px rgba(16, 185, 129, 0.3); font-size: 13px;"
                        ),
                        style="display: flex; gap: 10px; align-items: center; flex-wrap: wrap;"
                    ),
                    style="display: flex; justify-content: space-between; align-items: center; width: 100%; flex-wrap: wrap; gap: 12px;"
                ),
                style="background: #D1FAE5; border: 1.5px solid #A7F3D0; padding: 1.25rem 1.5rem; border-radius: 12px; margin-bottom: 1rem; box-shadow: 0 2px 8px rgba(0,0,0,0.04);"
            )
        )

    @reactive.Effect
    @reactive.event(input.btn_run_so_step6_miss)
    def _proc_so_step6_miss():
        succ, msg = state.run_so_step6_miss_loc()
        if succ: state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @render.download(filename="Miss_Location_Report_SO.xlsx")
    def btn_dl_so_miss_loc():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_so_miss_loc.to_excel(writer, sheet_name='DETAIL_MISS_LOC', index=False)
            state._raw_df_so_sum_miss.to_excel(writer, sheet_name='SUMMARY', index=False)
        buf.seek(0)
        yield buf.getvalue()

    @reactive.Effect
    @reactive.event(input.btn_run_so_step6_adj)
    def _proc_so_step6_adj():
        f_p = input.so_up_adj_plus()
        f_m = input.so_up_adj_minus()
        succ, msg = state.run_so_step6_summary_adj(f_p, f_m)
        if succ: state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @render.download(filename="Master_Adjustment_Report.xlsx")
    def btn_dl_so_adj_master():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_so_adj_detail.to_excel(writer, sheet_name='DETAIL_DATA', index=False)
            state._raw_df_so_adj_sum.to_excel(writer, sheet_name='SUMMARY_ADJUSTMENT', index=False)
        buf.seek(0)
        yield buf.getvalue()

    # ==========================================================================
    # FULL REPORT STOCK OPNAME (FIXED: ANTI 0 BYTES)
    # ==========================================================================
    @render.download(
        filename=lambda: f"FULL_STOCK_OPNAME_{input.so_branch() if 'so_branch' in input else 'SURABAYA'}_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    )
    def btn_dl_so_master_all():
        sheets_list = [
            ('1_DATA SCAN', getattr(state, "_raw_df_so_scan", pd.DataFrame())),
            ('2_STOCK SYSTEM', getattr(state, "_raw_df_so_stock", pd.DataFrame())),
            ('3_REAL PLUS', getattr(state, "_raw_df_so_real_plus", pd.DataFrame())),
            ('4_SYSTEM PLUS', getattr(state, "_raw_df_so_sys_plus", pd.DataFrame())),
            ('5_SET UP REAL PLUS', getattr(state, "_raw_df_so_setup_real", pd.DataFrame())),
            ('6_REAL PLUS RECON', getattr(state, "_raw_df_so_rec_real", pd.DataFrame())),
            ('7_SYSTEM OUTSTANDING', getattr(state, "_raw_df_so_rec_sys", pd.DataFrame())),
            ('8_MULTIPLE ADJ PLUS', getattr(state, "_raw_df_so_mult", pd.DataFrame())),
            ('9_SINGLE ADJ PLUS', getattr(state, "_raw_df_so_sing", pd.DataFrame())),
            ('10_HASIL CEK ADJ', getattr(state, "_raw_df_so_res4", pd.DataFrame())),
            ('11_KARANTINA', getattr(state, "_raw_df_so_karantina", pd.DataFrame())),
            ('12_MISS LOCATION', getattr(state, "_raw_df_so_miss_loc", pd.DataFrame())),
            ('13_SUMMARY MISS LOC', getattr(state, "_raw_df_so_sum_miss", pd.DataFrame())),
            ('14_DETAIL ADJUSTMENT', getattr(state, "_raw_df_so_adj_detail", pd.DataFrame())),
            ('15_SUMMARY ADJ', getattr(state, "_raw_df_so_adj_sum", pd.DataFrame())),
        ]
        excel_bytes = build_full_report_bytes(sheets_list)
        yield excel_bytes

# ==========================================================================
    # JUSTIFICATION SO CONTROLLER (DYNAMIC MODE: REVERSAL & NON REVERSAL)
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.change_jso_mode)
    def _on_change_jso_mode():
        state.jso_mode.set(input.change_jso_mode())

    @render.ui
    def jso_dynamic_body_ui():
        mode = state.jso_mode()

        # 0. Kondisi Belum Memilih Mode
        if not mode or mode == "":
            return ui.div(
                ui.div(
                    ui.tags.i(class_="fa-solid fa-hand-pointer", style="font-size: 32px; color: #C5A059; margin-bottom: 12px;"),
                    ui.h4("Silakan Pilih Mode Justifikasi Terlebih Dahulu", style="font-size: 16px; font-weight: 800; color: #1A202C; margin: 0 0 6px 0;"),
                    ui.p("Pilih antara 'JUSTIFIKASI REVERSAL' atau 'JUSTIFIKASI NON REVERSAL' pada dropdown di atas untuk memunculkan form uploader dokumen.", style="color: #718096; font-size: 13px; margin: 0;"),
                    style="background: #FFFFFF; border: 2px dashed #CBD5E0; border-radius: 12px; padding: 3rem 1.5rem; text-align: center; display: flex; flex-direction: column; align-items: center; justify-content: center; width: 100%; box-shadow: 0 4px 12px rgba(0,0,0,0.02);"
                )
            )

        # 1. MODE: JUSTIFIKASI REVERSAL (2 Uploader + Filter Tanggal)
        elif mode == "JUSTIFIKASI REVERSAL":
            upload_section = ui.div(
                ui.h4("🔄 Upload Dokumen Justifikasi Reversal (Histori PBI)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
                ui.div(
                    ui.div(
                        ui.span("📅 Tanggal Awal PBI:", style="font-size: 12px; font-weight: 800; color: #1A202C; margin-bottom: 4px; display: block;"),
                        ui.input_date("jso_rev_start", None, value=state.jso_rev_start_date()),
                        style="flex: 1; min-width: 180px;"
                    ),
                    ui.div(
                        ui.span("📅 Tanggal Akhir PBI:", style="font-size: 12px; font-weight: 800; color: #1A202C; margin-bottom: 4px; display: block;"),
                        ui.input_date("jso_rev_end", None, value=state.jso_rev_end_date()),
                        style="flex: 1; min-width: 180px;"
                    ),
                    style="display: flex; gap: 1rem; width: 100%; margin-bottom: 1.25rem; flex-wrap: wrap; background: #F8FAFC; padding: 1rem; border-radius: 8px; border: 1px solid #E2E8F0;"
                ),
                ui.div(
                    custom_uploader_box("uploader_jso_rev_case", "1. File Multiple Adjustment (Real & System)"),
                    custom_uploader_box("uploader_jso_rev_pbi", "2. File Adjustment PBI (Excel / CSV)"),
                    style="display: flex; gap: 1rem; width: 100%; margin-bottom: 0.5rem; flex-wrap: wrap;"
                ),
                ui.output_ui("jso_rev_action_btn_ui"),
                style="background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.5rem;"
            )
            return ui.div(upload_section, ui.output_ui("jso_rev_results_container"))

        # 2. MODE: JUSTIFIKASI NON REVERSAL
        elif mode == "JUSTIFIKASI NON REVERSAL":
            upload_section = ui.div(
                ui.h4("📥 Upload Dokumen Justifikasi Non Reversal (Sistem & Mutasi)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
                ui.div(
                    custom_uploader_box("uploader_jso_case", "1. File Adjustment (Plus & Minus)"),
                    custom_uploader_box("uploader_jso_track", "2. Summary Stock (Dashboard Asset)"),
                    custom_uploader_box("uploader_jso_all", "3. All Data Stock (Multiple Adj.)"),
                    custom_uploader_box("uploader_jso_scan", "4. Data Scan (Opsional)"),
                    style="display: flex; gap: 1rem; width: 100%; margin-bottom: 0.5rem; flex-wrap: wrap;"
                ),
                ui.output_ui("justification_so_action_btn_ui"),
                style="background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.5rem;"
            )
            return ui.div(upload_section, ui.output_ui("justification_so_results_container"))

    # --- CONTROLLER MODE REVERSAL ---
    @render.ui
    def jso_rev_action_btn_ui():
        f1 = input.uploader_jso_rev_case() if "uploader_jso_rev_case" in input else None
        f2 = input.uploader_jso_rev_pbi() if "uploader_jso_rev_pbi" in input else None

        if (f1 and len(f1) > 0) and (f2 and len(f2) > 0):
            return ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-play", style="margin-right: 6px; font-size: 14px;"), "RUN ANALISIS REVERSAL"),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_run_jso_rev', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
            )
        return ui.div(
            ui.tags.button(
                ui.tags.i(class_="fa-solid fa-lock", style="margin-right: 6px; font-size: 14px;"),
                "UPLOAD KEDUA FILE UNTUK MEMULAI REVERSAL",
                disabled=True,
                class_="btn-locked"
            ),
            style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
        )

    @reactive.Effect
    @reactive.event(input.btn_run_jso_rev)
    def _proc_jso_rev():
        f1 = input.uploader_jso_rev_case()
        f2 = input.uploader_jso_rev_pbi()
        sd = input.jso_rev_start() if "jso_rev_start" in input else None
        ed = input.jso_rev_end() if "jso_rev_end" in input else None

        if not f1 or not f2:
            state.error_modal_message.set("Upload kedua file (Multiple Adjustment & File PBI) terlebih dahulu!")
            state.show_error_modal.set(True)
            return

        succ, msg = state.process_justification_reversal(f1, f2, sd, ed)
        if succ: state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    # ==========================================================================
    # JUSTIFICATION SO - REVERSAL RESULTS CONTAINER (3 TAB: HASIL & 2 FILE MULTIPLE)
    # ==========================================================================
    @render.ui
    def jso_rev_results_container():
        if not state.jso_rev_processed(): return ui.div()
        return ui.div(
            ui.hr(style="margin: 1rem 0; border-color: #E2E8F0;"),
            ui.h4("📋 RINGKASAN HASIL ANALISIS REVERSAL (HISTORI PBI)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 1rem;"),
            ui.div(
                dark_metric_box("🔄 TERINDIKASI REVERSAL", f"{state.jso_rev_c_match():,} SKU", "#10B981"),
                dark_metric_box("❌ BUKAN REVERSAL / TIDAK COCOK", f"{state.jso_rev_c_nomatch():,} SKU", "#E53E3E"),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
            ),
            ui.navset_card_tab(
                # TAB 1: HASIL DETAIL REVERSAL
                ui.nav_panel(
                    "📊 HASIL ANALISIS LENGKAP",
                    ui.div(
                        ui.div(
                            ui.p("Rekapitulasi lengkap hasil penelusuran PBI dan status reversal untuk setiap baris adjustment.", style="font-size: 13px; color: #718096; margin: 0;"),
                            ui.download_button(
                                "btn_dl_jso_rev_excel",
                                ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "DOWNLOAD ANALISIS FULL (.XLSX)"),
                                style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"
                            ),
                            style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem; flex-wrap: wrap; gap: 8px;"
                        ),
                        render_clean_table(state.df_jso_rev_headers(), state.df_jso_rev_rows(), "tbl_jso_rev_summary"),
                        style="padding: 0.75rem 0;"
                    )
                ),
                # TAB 2: MULTIPLE REVERSAL
                ui.nav_panel(
                    "🔄 MULTIPLE ADJ (REVERSAL)",
                    ui.div(
                        ui.div(
                            ui.div(
                                ui.strong("Format File Multiple Asli: "),
                                ui.span(f"Baris yang terbukti Reversal ({len(state._raw_df_jso_rev_mult_rev):,} baris). Kolom sama persis dengan file awal.", style="color: #2D3748; font-size: 13px;")
                            ),
                            ui.download_button(
                                "btn_dl_jso_rev_mult_rev",
                                ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px; font-size: 14px;"), "DOWNLOAD FILE MULTIPLE REVERSAL (.XLSX)"),
                                style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"
                            ),
                            style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem; flex-wrap: wrap; gap: 8px;"
                        ),
                        render_clean_table(state.df_jso_rev_mult_rev_headers(), state.df_jso_rev_mult_rev_rows(), "tbl_jso_rev_mult_rev"),
                        style="padding: 0.75rem 0;"
                    )
                ),
                # TAB 3: MULTIPLE BUKAN REVERSAL (UNTUK DI-UPLOAD KE NON-REVERSAL)
                ui.nav_panel(
                    "➡️ MULTIPLE ADJ (BUKAN REVERSAL ➔ UNTUK NON-REVERSAL)",
                    ui.div(
                        ui.div(
                            ui.div(
                                ui.div(ui.strong("💡 File Siap Pakai Untuk Cek Non-Reversal:"), style="color: #C53030; font-weight: 800; font-size: 13px; margin-bottom: 2px;"),
                                ui.span(f"Berisi {len(state._raw_df_jso_rev_mult_nonrev):,} baris yang BUKAN Reversal dengan struktur kolom sama persis dengan file awal. Download file ini dan langsung upload ke Mode 'JUSTIFIKASI NON REVERSAL'.", style="color: #742A2A; font-size: 12px;")
                            ),
                            ui.download_button(
                                "btn_dl_jso_rev_mult_nonrev",
                                ui.tags.span(ui.tags.i(class_="fa-solid fa-cloud-arrow-down", style="margin-right: 6px; font-size: 14px;"), "DOWNLOAD MULTIPLE BUKAN REVERSAL (.XLSX)"),
                                style="background: linear-gradient(135deg, #E53E3E 0%, #C53030 100%); color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer; box-shadow: 0 2px 6px rgba(229,62,62,0.3);"
                            ),
                            style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem; flex-wrap: wrap; gap: 8px; background: #FFF5F5; border: 1px solid #FEB2B2; padding: 10px 14px; border-radius: 8px;"
                        ),
                        render_clean_table(state.df_jso_rev_mult_nonrev_headers(), state.df_jso_rev_mult_nonrev_rows(), "tbl_jso_rev_mult_nonrev"),
                        style="padding: 0.75rem 0;"
                    )
                )
            ),
            style="width: 100%; background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0;"
        )

    @render.download(filename="Hasil_Justifikasi_Reversal_Full.xlsx")
    def btn_dl_jso_rev_excel():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_jso_rev_res.to_excel(writer, sheet_name='REVERSAL_ANALYSIS', index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(filename="Multiple_Adj_Terindikasi_Reversal.xlsx")
    def btn_dl_jso_rev_mult_rev():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_jso_rev_mult_rev.to_excel(writer, sheet_name='MULTIPLE_ADJ_REVERSAL', index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(filename="Multiple_Adj_Bukan_Reversal_Untuk_NonRev.xlsx")
    def btn_dl_jso_rev_mult_nonrev():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_jso_rev_mult_nonrev.to_excel(writer, sheet_name='BUKAN_REVERSAL', index=False)
        buf.seek(0)
        yield buf.getvalue()


    # ==========================================================================
    # JUSTIFICATION SO - NON REVERSAL RESULTS CONTAINER (KEMBALI KE TAMPILAN AWAL)
    # ==========================================================================
    @render.ui
    def justification_so_action_btn_ui():
        f1 = input.uploader_jso_case() if "uploader_jso_case" in input else None
        f2 = input.uploader_jso_track() if "uploader_jso_track" in input else None
        f3 = input.uploader_jso_all() if "uploader_jso_all" in input else None

        # Jika ketiga file utama sudah di-upload -> Tombol Merah Aktif
        if (f1 and len(f1) > 0) and (f2 and len(f2) > 0) and (f3 and len(f3) > 0):
            return ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-play", style="margin-right: 6px; font-size: 14px;"), "RUN COMPARE JUSTIFIKASI NON REVERSAL"),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_run_jso', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
            )
        # Jika belum lengkap -> Tombol Terkunci (Gembok)
        return ui.div(
            ui.tags.button(
                ui.tags.i(class_="fa-solid fa-lock", style="margin-right: 6px; font-size: 14px;"),
                "UPLOAD 3 FILE UTAMA UNTUK MEMULAI",
                disabled=True,
                class_="btn-locked"
            ),
            style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
        )

    @reactive.Effect
    @reactive.event(input.btn_run_jso)
    def _proc_jso():
        f1 = input.uploader_jso_case()
        f2 = input.uploader_jso_track()
        f3 = input.uploader_jso_all()
        f4 = input.uploader_jso_scan() if "uploader_jso_scan" in input else None

        if not f1 or not f2 or not f3:
            state.error_modal_message.set("Pilih ketiga file utama terlebih dahulu!")
            state.show_error_modal.set(True)
            return

        succ, msg = state.process_justification_so(f1, f2, f3, f4)
        if succ:
            state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)
    @render.ui
    def justification_so_results_container():
        if not state.jso_processed(): return ui.div()
        return ui.div(
            ui.hr(style="margin: 1rem 0; border-color: #E2E8F0;"),
            ui.h4("📋 RINGKASAN METRIK JUSTIFIKASI NON REVERSAL", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 1rem;"),
            ui.div(
                dark_metric_box("❓ UNDEFINED", f"{state.jso_c_undef():,} SKU", "#DD6B20"),
                dark_metric_box("💻 SYS ERROR", f"{state.jso_c_sys():,} SKU", "#E53E3E"),
                dark_metric_box("🗳️ KESALAHAN RTO", f"{state.jso_c_rto():,} SKU", "#3182CE"),
                dark_metric_box("🔁 CEK REKON", f"{state.jso_c_rekon():,} SKU", "#C5A059"),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
            ),
            ui.div(
                ui.div(
                    ui.h4("📋 Ringkasan Hasil Analisis Non Reversal", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0;"),
                    ui.download_button(
                        "btn_dl_jso_excel",
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "DOWNLOAD HASIL REKON (.XLSX)"),
                        style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"
                    ),
                    style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem;"
                ),
                render_clean_table(state.df_jso_headers(), state.df_jso_rows(), "tbl_jso_summary"),
                style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0;"
            ),
            style="width: 100%;"
        )

    @render.download(filename="rekon_stock_so_non_reversal.xlsx")
    def btn_dl_jso_excel():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_jso_res.to_excel(writer, sheet_name='Summary', index=False)
        buf.seek(0)
        yield buf.getvalue()
    # ==========================================================================
    # CROSS CHECK REAL & SYSTEM CONTROLLER & HANDLERS (PERSIS COMPARE SYSTEM)
    # ==========================================================================
    @render.ui
    def cross_check_action_btn_ui():
        f1 = input.uploader_crs_sys() if "uploader_crs_sys" in input else None
        f2 = input.uploader_crs_real() if "uploader_crs_real" in input else None

        if (f1 and len(f1) > 0) and (f2 and len(f2) > 0):
            return ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-play", style="margin-right: 6px; font-size: 14px;"), "RUN MATCHING PROCESS"),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_run_cross_check', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
            )
        return ui.div(
            ui.tags.button(
                ui.tags.i(class_="fa-solid fa-lock", style="margin-right: 6px; font-size: 14px;"),
                "UPLOAD KEDUA FILE UNTUK MEMULAI",
                disabled=True,
                class_="btn-locked"
            ),
            style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
        )
    @reactive.Effect
    @reactive.event(input.btn_run_cross_check)
    def _proc_cross_check():
        f_sys = input.uploader_crs_sys()
        f_real = input.uploader_crs_real()
        if not f_sys or not f_real:
            state.error_modal_message.set("Pilih kedua file (Laporan System & Real Aktual) terlebih dahulu!")
            state.show_error_modal.set(True)
            return

        succ, msg = state.process_cross_check_real_system(f_sys, f_real)
        if succ:
            state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @render.ui
    def cross_check_results_container():
        if not state.crs_processed():
            return ui.div()

        cross_rows = state.df_crs_cross_rows()
        if cross_rows and len(cross_rows) > 0:
            cross_table_ui = render_clean_table(state.df_crs_cross_headers(), cross_rows, "tbl_crs_cross")
        else:
            cross_table_ui = ui.div(
                "✅ Tidak ada selisih lintas cabang (semua match di cabang sendiri atau tidak ditemukan).",
                style="background: #C6F6D5; color: #276749; font-weight: bold; padding: 1.25rem; border-radius: 8px; text-align: center;"
            )

        return ui.div(
            ui.hr(style="margin: 1.5rem 0; border-color: #CBD5E0;"),
            ui.h4("📋 RINGKASAN HASIL MATCHING LINTAS CABANG", style="font-size: 16px; color: #010B13; font-weight: 800; margin-bottom: 1rem;"),
            
            # --- 5 KOTAK METRIK DARK THEME LENGKAP ---
            ui.div(
                dark_metric_box("📦 TOTAL QTY REAL +", f"{state.crs_total_real():,} QTY", "#C5A059"),
                dark_metric_box("💻 TOTAL QTY SYSTEM", f"{state.crs_total_system():,} QTY", "#3182CE"),
                dark_metric_box("✅ TOTAL MATCHED", f"{state.crs_total_matched():,} QTY", "#10B981"),
                dark_metric_box("⚠️ TOTAL UNMATCHED", f"{state.crs_total_unmatched():,} QTY", "#E53E3E"),
                dark_metric_box("🏪 SISA QTY SYSTEM", f"{state.crs_system_left():,} QTY", "#DD6B20"),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
            ),

            # --- 2 TAB HASIL ---
            ui.navset_card_tab(
                # TAB 1: SEMUA DATA
                ui.nav_panel(
                    "📋 SEMUA HASIL MATCHING",
                    ui.div(
                        ui.div(
                            ui.download_button(
                                "btn_dl_cross_check_all",
                                ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "Download Semua Hasil (.xlsx)"),
                                style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"
                            ),
                            style="display: flex; justify-content: flex-end; width: 100%; margin-bottom: 0.75rem;"
                        ),
                        render_clean_table(state.df_crs_headers(), state.df_crs_rows(), "tbl_crs_all"),
                        style="padding: 0.75rem 0;"
                    )
                ),
                # TAB 2: KHUSUS BEDA CABANG (CROSS-BRANCH MATCH ONLY)
                ui.nav_panel(
                    "🔄 MATCH LINTAS CABANG (BEDA CABANG)",
                    ui.div(
                        ui.div(
                            ui.div(
                                ui.strong("Hanya Menampilkan Cross-Branch Match: "),
                                ui.span(f"Ditemukan {len(state._raw_df_crs_cross):,} baris perpindahan lintas cabang. Cabang yang sama otomatis dikecualikan.", style="color: #4A5568; font-size: 13px;")
                            ),
                            ui.download_button(
                                "btn_dl_cross_check_cross",
                                ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px; font-size: 14px;"), "Download Match Lintas Cabang (.xlsx)"),
                                style="background-color: #3182CE; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"
                            ),
                            style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem; flex-wrap: wrap; gap: 8px;"
                        ),
                        cross_table_ui,
                        style="padding: 0.75rem 0;"
                    )
                )
            ),
            style="width: 100%; background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0;"
        )

    @render.download(filename="Hasil_Matching_Semua.xlsx")
    def btn_dl_cross_check_all():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_crs_all.to_excel(writer, sheet_name='ALL_MATCHING', index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(filename="Hasil_Matching_Lintas_Cabang.xlsx")
    def btn_dl_cross_check_cross():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_crs_cross.to_excel(writer, sheet_name='CROSS_BRANCH_ONLY', index=False)
        buf.seek(0)
        yield buf.getvalue()

    # ==========================================================================
    # BALANCING STOCK: CONTROLLER MURNI SUPABASE (TANPA UPLOADER MANUAL)
    # ==========================================================================
    @render.ui
    def bs_header_status_ui():
        last_ts = state.bs_last_sync_time()
        if not last_ts or last_ts == "-":
            return ui.div()
        return ui.span(
            f"Last Update: {last_ts}",
            style="font-size: 11.5px; font-weight: 700; color: #718096;"
        )

    @reactive.Effect
    @reactive.event(input.btn_sync_balancing_supabase)
    def _on_sync_balancing_supabase():
        succ, msg = state.load_balancing_data_from_gsheet(force_refresh=True)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            state.show_success_modal.set(True)
            ui.notification_show(f"✅ {msg}", type="message", duration=4)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)
    @output
    @render.ui
    def bs_category_filter_container_ui():
        cats = state.bs_category_list()
        
        # 🌟 Gunakan reactive.isolate agar dropdown TIDAK berkedip/re-render saat user memilih kategori
        with reactive.isolate():
            current_selected = state.bs_selected_categories()

        return ui.div(
            ui.span("Filter Sub Kategori (Kosongkan untuk SEMUA KATEGORI):", 
                    style="font-size: 12px; font-weight: 800; color: #4A5568; margin-bottom: 4px; display: block;"),
            ui.input_selectize(
                "bs_category_select",  # 👈 ID RESMI
                label=None,
                choices=cats,
                selected=current_selected,  # Default [] (Kosong = Semua Kategori)
                multiple=True,
                options={
                    "placeholder": "🔍 Menampilkan SEMUA Kategori (atau pilih untuk menyaring...)",
                    "plugins": ["remove_button"]
                },
                width="100%"
            ),
            style="width: 100%;"
        )

    # 🌟 ID SUDAH DISAMAKAN: "bs_category_select"
    @reactive.Effect
    def _on_bs_category_filter_change():
        if state.bs_processed() and "bs_category_select" in input:
            sel = input.bs_category_select()
            # Jika user mengosongkan (None atau tuple kosong ()), kirim [] agar menampilkan SEMUA
            cats = list(sel) if sel else []
            state.apply_bs_category_filter(cats)
    @reactive.Effect
    @reactive.event(input.change_bs_filter_area)
    def _on_bs_area_filter_change():
        val = input.change_bs_filter_area()
        state.apply_bs_area_filter(val)

    @reactive.Effect
    @reactive.event(input.change_bs_analysis_filter)
    def _on_bs_analysis_filter_change():
        val = input.change_bs_analysis_filter()
        state.apply_bs_analysis_filter(val)

    # ==========================================================================
    # BALANCING STOCK: WADAH TAB STATIS (ANTI-RESET / ANTI-LONCAT KE TAB 1)
    # ==========================================================================
    @render.ui
    def balancing_stock_results_container():
        # HANYA bergantung pada status proses (Render sekali saja saat data siap)
        if not state.bs_processed():
            return ui.div()

        return ui.div(
            ui.hr(style="margin: 1.5rem 0; border-color: #CBD5E0;"),
            # 1. Metrik diisolasi di output_ui tersendiri
            ui.output_ui("bs_metrics_container_ui"),
            # 2. Kerangka Tab dibuat statis (Tidak akan di-recreate saat filter berubah)
            ui.navset_card_tab(
                ui.nav_panel("1. COMPARE STOK & SALES (UNIQUE SKU)", ui.output_ui("bs_tab1_content_ui")),
                ui.nav_panel("2. LIST REFILL PROGRESIF", ui.output_ui("bs_tab2_content_ui")),
                ui.nav_panel("3. ANALISA PENINGKATAN & PENURUNAN", ui.output_ui("bs_tab3_content_ui")),
                id="bs_navset_tab"
            ),
            style="width: 100%; background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0;"
        )

    # --------------------------------------------------------------------------
    # 1. OUTPUT REAKTIF METRIK (UPDATE OTOMATIS TANPA MENGGANGGU TAB)
    # --------------------------------------------------------------------------
    @render.ui
    def bs_metrics_container_ui():
        if not state.bs_processed():
            return ui.div()

        from views import dark_metric_box_with_delta

        def get_balance_color(pct):
            if pct >= 90.0: return "#10B981"
            elif pct >= 70.0: return "#DD6B20"
            return "#E53E3E"

        def card_with_substrip(card_ui, border_color, strip_text, strip_color):
            return ui.div(
                card_ui,
                ui.div(
                    strip_text,
                    style=f"background: #14161B; color: {strip_color}; font-size: 11px; font-weight: 700; padding: 6px 10px; border-radius: 0 0 8px 8px; border-left: 4px solid {border_color}; text-align: center; margin-top: -6px; border-top: 1px solid #2D3748; flex: 1; display: flex; align-items: center; justify-content: center;"
                ),
                style="display: flex; flex-direction: column; width: 100%; height: 100%;"
            )

        c_log    = get_balance_color(state.bs_perc_logistik())
        c_off    = get_balance_color(state.bs_perc_offline())
        c_on_reg = "#38BDF8"
        c_on_hub = "#818CF8"

        # Strip 1: Logistik
        inb_wait = state.bs_inb_wait_log_pcs()
        log_strip = f"⏳ {inb_wait:,} PCS di INB siap refill ke LOG" if inb_wait > 0 else "✅ 0 PCS tertahan di INB"
        log_strip_col = "#F59E0B" if inb_wait > 0 else "#10B981"

        # Strip 2: Offline
        over_pcs = state.bs_over_off_pcs()
        over_sku = state.bs_over_off_sku()
        raw_ratio = state.bs_ratio_off_raw()
        off_strip = (
            f"📦 Kegemukan: +{over_pcs:,} PCS ({over_sku:,} SKU) • Rasio: {raw_ratio:.1f}%"
            if over_pcs > 0 else "✅ Tidak ada over-stock di Offline"
        )
        off_strip_col = "#F59E0B" if over_pcs > 0 else "#10B981"

        # Strip 3: Online Reguler
        onr_over_pcs = state.bs_over_onl_reg_pcs()
        onr_over_sku = state.bs_over_onl_reg_sku()
        onr_ratio = state.bs_ratio_onl_reg_raw()
        if onr_over_pcs > 0:
            onr_strip = f"📦 Kegemukan: +{onr_over_pcs:,} PCS ({onr_over_sku:,} SKU) • Rasio: {onr_ratio:.1f}%"
            onr_strip_col = "#F59E0B"
        elif state.bs_qty_online_reg() > 0:
            onr_strip = f"📊 Rasio: {onr_ratio:.1f}% • 0 over-stock"
            onr_strip_col = "#10B981"
        else:
            onr_strip = "📭 0 PCS di BIN Online Reguler"
            onr_strip_col = "#718096"

        # Strip 4: Hub Online
        onh_over_pcs = state.bs_over_onl_hub_pcs()
        onh_over_sku = state.bs_over_onl_hub_sku()
        onh_ratio = state.bs_ratio_onl_hub_raw()
        if onh_over_pcs > 0:
            onh_strip = f"📦 Kegemukan: +{onh_over_pcs:,} PCS ({onh_over_sku:,} SKU) • Rasio: {onh_ratio:.1f}%"
            onh_strip_col = "#F59E0B"
        elif state.bs_qty_online_hub() > 0:
            onh_strip = f"📊 Rasio: {onh_ratio:.1f}% • 0 over-stock"
            onh_strip_col = "#10B981"
        else:
            onh_strip = "📭 0 PCS di Hub Online"
            onh_strip_col = "#718096"

        return ui.div(
            # BARIS 1: 4 CARD BALANCE AREA (SEMUA PAKAI SUBSTRIP & TINGGI SEJAJAR)
            ui.div(
                card_with_substrip(
                    dark_metric_box_with_delta("📦 BALANCE AREA LOGISTIK", f"{state.bs_perc_logistik():.1f}%", state.bs_delta_logistik(), "%", c_log),
                    c_log, log_strip, log_strip_col
                ),
                card_with_substrip(
                    dark_metric_box_with_delta("🏪 BALANCE AREA OFFLINE", f"{state.bs_perc_offline():.1f}%", state.bs_delta_offline(), "%", c_off),
                    c_off, off_strip, off_strip_col
                ),
                card_with_substrip(
                    dark_metric_box_with_delta(f"🌐 BALANCE ONLINE REGULER ({state.bs_qty_online_reg():,} PCS)", f"{state.bs_perc_online_reg():.1f}%", state.bs_delta_online_reg(), "%", c_on_reg),
                    c_on_reg, onr_strip, onr_strip_col
                ),
                card_with_substrip(
                    dark_metric_box_with_delta(f"🏢 BALANCE HUB ONLINE ({state.bs_qty_online_hub():,} PCS)", f"{state.bs_perc_online_hub():.1f}%", state.bs_delta_online_hub(), "%", c_on_hub),
                    c_on_hub, onh_strip, onh_strip_col
                ),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem; align-items: stretch;"
            ),
            # BARIS 2: DEFISIT SKU & VOLUME
            ui.div(
                dark_metric_box("📦 TOTAL UNIQUE SKU", f"{state.bs_total_sku():,} SKU", "#3182CE"),
                dark_metric_box("🔢 TOTAL QTY STOCK", f"{state.bs_total_stock():,} PCS", "#C5A059"),
                dark_metric_box_with_delta("🏪 DEFISIT OFFLINE", f"{state.bs_sku_need_off():,} SKU", state.bs_delta_need_off(), " SKU", "#DD6B20", invert_color=True),
                dark_metric_box_with_delta("💻 DEFISIT ONLINE (TOTAL)", f"{state.bs_sku_need_on():,} SKU", state.bs_delta_need_on(), " SKU", "#3182CE", invert_color=True),
                dark_metric_box_with_delta("🚚 DEFISIT LOGISTIK (DARI INB)", f"{state.bs_sku_need_log():,} SKU", state.bs_delta_need_log(), " SKU", "#805AD5", invert_color=True),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
            )
        )

    # --------------------------------------------------------------------------
    # 2. OUTPUT REAKTIF KONTEN TAB 1 (COMPARE SKU)
    # --------------------------------------------------------------------------
    @render.ui
    def bs_tab1_content_ui():
        if not state.bs_processed():
            return ui.div()

        return ui.div(
            ui.div(
                ui.div(
                    ui.h4("📊 Summary Comparation Total Stock to Stock Area", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 2px 0;"),
                    ui.p("Pengecualian otomatis terhadap BIN Defect, Reject, Karantina, Perbaikan, dan Toko.", style="color: #718096; font-size: 12px; margin: 0;"),
                ),
                ui.download_button(
                    "btn_dl_bs_tab1",
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px; font-size: 13px;"), "DOWNLOAD TAB 1 (.XLSX)"),
                    style="background: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer; font-size: 12px;"
                ),
                style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem; flex-wrap: wrap; gap: 8px;"
            ),
            render_clean_table(state.df_bs_alloc_headers(), state.df_bs_alloc_rows(), "tbl_bs_tab1"),
            style="padding: 0.75rem 0;"
        )

    # --------------------------------------------------------------------------
    # 3. OUTPUT REAKTIF KONTEN TAB 2 (LIST REFILL & FILTER AREA)
    # --------------------------------------------------------------------------
    @render.ui
    def bs_tab2_content_ui():
        if not state.bs_processed():
            return ui.div()

        cur_area = state.bs_selected_area()

        return ui.div(
            ui.div(
                ui.div(
                    ui.h4("🔄 List Refill Area Logistik | Offline | Online", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 4px 0;"),
                    ui.p(f"Menampilkan instruksi refill untuk: {cur_area}. Baris tanpa alokasi refill disembunyikan otomatis.", style="color: #718096; font-size: 12px; margin: 0;"),
                ),
                ui.div(
                    # 🌟 FILTER AREA KHUSUS TAB 2
                    ui.div(
                        ui.span("🎯 Filter Area Refill:", style="font-size: 12px; font-weight: 800; color: #1A202C; margin-right: 6px;"),
                        ui.tags.select(
                            ui.tags.option("SEMUA AREA", value="SEMUA AREA", selected=(cur_area == "SEMUA AREA")),
                            ui.tags.option("AREA OFFLINE", value="AREA OFFLINE", selected=(cur_area == "AREA OFFLINE")),
                            ui.tags.option("AREA ONLINE", value="AREA ONLINE", selected=(cur_area == "AREA ONLINE")),
                            ui.tags.option("AREA LOGISTIK", value="AREA LOGISTIK", selected=(cur_area == "AREA LOGISTIK")),
                            id="bs_filter_area_select",
                            onchange="Shiny.setInputValue('change_bs_filter_area', this.value, {priority: 'event'})",
                            style="padding: 6px 12px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12px; background: white; cursor: pointer; min-width: 150px;"
                        ),
                        style="display: flex; align-items: center;"
                    ),
                    ui.download_button(
                        "btn_dl_bs_tab2",
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px; font-size: 13px;"), "DOWNLOAD TEMPLATE REFILL (.XLSX)"),
                        style="background: #3182CE; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer; font-size: 12px;"
                    ),
                    style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap;"
                ),
                style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem; flex-wrap: wrap; gap: 10px;"
            ),
            render_clean_table(state.df_bs_refill_headers(), state.df_bs_refill_rows(), "tbl_bs_tab2"),
            style="padding: 0.75rem 0;"
        )


    @render.download(filename="BALANCING_COMPARE_UNIQUE_SKU.xlsx")
    def btn_dl_bs_tab1():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_bs_alloc.to_excel(writer, sheet_name='COMPARE_SKU', index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(filename="TEMPLATE_LIST_REFILL_PROGRESIF.xlsx")
    def btn_dl_bs_tab2():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_bs_refill.to_excel(writer, sheet_name='LIST_REFILL', index=False)
        buf.seek(0)
        yield buf.getvalue()
    # --------------------------------------------------------------------------
    # 4. OUTPUT REAKTIF KONTEN TAB 3 (ANALISA PENINGKATAN & PENURUNAN PER AREA)
    # --------------------------------------------------------------------------
    @render.ui
    def bs_tab3_content_ui():
        if not state.bs_processed():
            return ui.div()

        has_prev = state.bs_analysis_has_prev()
        period_lbl = state.bs_analysis_period_label()
        area_sum = state.bs_area_analysis_summary() or {}
        cur_flt = state.bs_analysis_filter()

        def render_area_card(area_key, title, icon, accent_color):
            st = area_sum.get(area_key, {})
            p_qty = st.get("prev_qty", 0)
            c_qty = st.get("curr_qty", 0)
            d_qty = st.get("net_qty_delta", 0)
            p_pct = st.get("prev_pct", 0.0)
            c_pct = st.get("curr_pct", 0.0)
            d_pct = st.get("delta_pct", 0.0)
            s_in = st.get("stock_in", 0)
            in_skus = st.get("in_skus", 0)
            s_out = st.get("stock_out", 0)
            sls_inc = st.get("sales_inc", 0)

            delta_color = "#10B981" if d_pct >= 0 else "#E53E3E"
            qty_color = "#10B981" if d_qty >= 0 else "#E53E3E"

            if has_prev:
                if d_qty > 0 and s_in > 0:
                    kesimpulan = f"Meningkat karena ada stock masuk di BIN {area_key} (+{s_in:,} pcs di {in_skus:,} SKU)."
                elif d_qty < 0 and sls_inc > 0:
                    kesimpulan = f"Menurun karena ada penjualan (+{sls_inc:,} pcs terjual) dan keluar dari BIN {area_key}."
                elif d_qty < 0:
                    kesimpulan = f"Stok di BIN {area_key} turun (-{abs(d_qty):,} pcs) akibat mutasi keluar / penyesuaian stok."
                else:
                    kesimpulan = f"Relatif stabil (Masuk BIN {area_key}: +{s_in:,} pcs | Keluar: -{s_out:,} pcs)."

                body_rows = ui.div(
                    ui.div(
                        ui.span("Balance Area:", style="color: #A0AEC0; font-size: 11.5px;"),
                        ui.span(f"{p_pct:.1f}% ➔ {c_pct:.1f}% ({d_pct:+.1f}%)", style=f"color: {delta_color}; font-weight: 800; font-size: 12.5px;"),
                        style="display: flex; justify-content: space-between; margin-bottom: 4px;"
                    ),
                    ui.div(
                        ui.span("Total Stok Area:", style="color: #A0AEC0; font-size: 11.5px;"),
                        ui.span(f"{p_qty:,} ➔ {c_qty:,} ({d_qty:+,} pcs)", style=f"color: {qty_color}; font-weight: 800; font-size: 12.5px;"),
                        style="display: flex; justify-content: space-between; margin-bottom: 6px; padding-bottom: 6px; border-bottom: 1px dashed #2D3748;"
                    ),
                    ui.div(
                        ui.span(f"📥 Stock Masuk BIN {area_key}:", style="color: #CBD5E0; font-size: 11.5px;"),
                        ui.span(f"+{s_in:,} pcs ({in_skus:,} SKU)", style="color: #10B981; font-weight: 700; font-size: 11.5px;"),
                        style="display: flex; justify-content: space-between; margin-bottom: 3px;"
                    ),
                    ui.div(
                        ui.span(f"📤 Stock Keluar BIN {area_key}:", style="color: #CBD5E0; font-size: 11.5px;"),
                        ui.span(f"-{s_out:,} pcs", style="color: #F59E0B; font-weight: 700; font-size: 11.5px;"),
                        style="display: flex; justify-content: space-between; margin-bottom: 3px;"
                    ),
                    ui.div(
                        ui.span("🛒 Kenaikan Penjualan:", style="color: #CBD5E0; font-size: 11.5px;"),
                        ui.span(f"+{sls_inc:,} pcs terjual", style="color: #38BDF8; font-weight: 700; font-size: 11.5px;"),
                        style="display: flex; justify-content: space-between; margin-bottom: 8px;"
                    ),
                    ui.div(
                        ui.span(kesimpulan, style="color: #E2E8F0; font-size: 11px; line-height: 1.4;"),
                        style="background: rgba(255,255,255,0.06); padding: 7px 10px; border-radius: 6px;"
                    )
                )
            else:
                tgt_qty = st.get("curr_tgt", 0)
                gap_q = c_qty - tgt_qty
                body_rows = ui.div(
                    ui.div(
                        ui.span("Balance Saat Ini:", style="color: #A0AEC0; font-size: 11.5px;"),
                        ui.span(f"{c_pct:.1f}%", style=f"color: {accent_color}; font-weight: 800; font-size: 13px;"),
                        style="display: flex; justify-content: space-between; margin-bottom: 4px;"
                    ),
                    ui.div(
                        ui.span("Stok vs Target:", style="color: #A0AEC0; font-size: 11.5px;"),
                        ui.span(f"{c_qty:,} / {tgt_qty:,} pcs ({gap_q:+,})", style="color: #FFFFFF; font-weight: 800; font-size: 12px;"),
                        style="display: flex; justify-content: space-between;"
                    )
                )

            return ui.div(
                ui.div(
                    ui.span(f"{icon} {title}", style=f"color: {accent_color}; font-weight: 900; font-size: 13px;"),
                    style="margin-bottom: 8px;"
                ),
                body_rows,
                style=f"flex: 1; min-width: 260px; background: #1A1D24; border: 1px solid #2D3748; border-left: 4px solid {accent_color}; border-radius: 10px; padding: 1rem 1.15rem;"
            )

        area_cards = ui.div(
            render_area_card("LOG", "AREA LOGISTIK (LOG & RSN)", "📦", "#C5A059"),
            render_area_card("OFF", "AREA OFFLINE (BIN OFF)", "🏪", "#DD6B20"),
            render_area_card("ONL_REG", "ONLINE REGULER (BIN ONL)", "🌐", "#38BDF8"),
            render_area_card("ONL_HUB", "HUB ONLINE (ONLINE HUB SBY)", "🏢", "#818CF8"),
            style="display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
        )

        filter_opts = [
            ("SEMUA", "SEMUA PERUBAHAN"),
            ("STOCK_MASUK", "📈 ADA STOCK MASUK (LOG / OFF / ONL)"),
            ("TURUN_SALES", "📉 MENURUN KARENA PENJUALAN (SALES)"),
            ("TURUN_NON_SALES", "⚠️ MENURUN TANPA PENJUALAN (MUTASI/KELUAR)"),
            ("GESER_AREA", "🔄 PERGESERAN ANTAR AREA (LOG ↔ OFF ↔ ONL)")
        ]

        return ui.div(
            ui.div(
                ui.div(
                    ui.h4("📊 Analisa Detail Peningkatan & Penurunan Stok / Balance", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 4px 0;"),
                    ui.p(period_lbl, style="color: #2B6CB0; font-weight: 700; font-size: 12px; margin: 0;"),
                ),
                ui.div(
                    ui.div(
                        ui.span("🔍 Filter Penyebab:", style="font-size: 12px; font-weight: 800; color: #1A202C; margin-right: 6px;"),
                        ui.tags.select(
                            *[ui.tags.option(lbl, value=val, selected=(cur_flt == val)) for val, lbl in filter_opts],
                            id="bs_analysis_filter_select",
                            onchange="Shiny.setInputValue('change_bs_analysis_filter', this.value, {priority: 'event'})",
                            style="padding: 6px 12px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12px; background: white; cursor: pointer;"
                        ),
                        style="display: flex; align-items: center;"
                    ),
                    ui.download_button(
                        "btn_dl_bs_tab3",
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px; font-size: 13px;"), "DOWNLOAD ANALISA (.XLSX)"),
                        style="background: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer; font-size: 12px;"
                    ),
                    style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;"
                ),
                style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 1rem; flex-wrap: wrap; gap: 10px;"
            ),
            area_cards,
            render_clean_table(state.df_bs_analysis_headers(), state.df_bs_analysis_rows(), "tbl_bs_tab3"),
            style="padding: 0.75rem 0;"
        )

    @render.download(filename="ANALISA_PENINGKATAN_PENURUNAN_STOK.xlsx")
    def btn_dl_bs_tab3():
        buf = io.BytesIO()
        df_out = getattr(state, "_raw_df_bs_analysis", pd.DataFrame())
        if df_out is None or df_out.empty:
            df_out = pd.DataFrame({"INFO": ["Tidak ada data analisa perubahan untuk filter ini."]})
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df_out.to_excel(writer, sheet_name='ANALISA_PERUBAHAN', index=False)
        buf.seek(0)
        yield buf.getvalue()

    # ==========================================================================
    # PHYSICAL INVENTORY LIST CONTROLLER (UNIFIED 2-MODE: PUTAWAY/PICKING & NON AUDIT)
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.change_pil_mode)
    def _on_change_pil_mode():
        state.pil_mode.set(input.change_pil_mode())

    @render.ui
    def pil_filter_container_ui():
        if not state.pil_audit_ready():
            return ui.div()

        brands = state.pil_list_brand()
        subs = state.pil_list_sub()
        with reactive.isolate():
            cur_brands = state.pil_selected_brands()
            cur_subs = state.pil_selected_subs()

        return ui.div(
            ui.h4("🔍 Filter Brand & Sub Kategori (Dari Data Stock Kolom D & G)", style="font-size: 14.5px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
            ui.div(
                ui.div(
                    ui.input_selectize("pil_filter_brand", "🏷️ Filter Brand:", choices=brands, selected=cur_brands, multiple=True, options={"placeholder": "Semua Brand...", "plugins": ["remove_button"]}, width="100%"),
                    style="flex: 1; min-width: 240px;"
                ),
                ui.div(
                    ui.input_selectize("pil_filter_sub", "🗂️ Filter Sub Kategori:", choices=subs, selected=cur_subs, multiple=True, options={"placeholder": "Semua Sub Kategori...", "plugins": ["remove_button"]}, width="100%"),
                    style="flex: 1; min-width: 240px;"
                ),
                style="display: flex; gap: 1rem; flex-wrap: wrap; width: 100%;"
            ),
            style="background: white; padding: 1.25rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
        )

    @reactive.Effect
    def _on_pil_filter_change():
        if state.pil_audit_ready():
            brands = list(input.pil_filter_brand()) if "pil_filter_brand" in input and input.pil_filter_brand() is not None else []
            subs = list(input.pil_filter_sub()) if "pil_filter_sub" in input and input.pil_filter_sub() is not None else []
            with reactive.isolate():
                if brands != state.pil_selected_brands() or subs != state.pil_selected_subs():
                    state.apply_pil_audit_filters(brands, subs)

    @reactive.Effect
    @reactive.event(input.change_ppa_branch)
    def _on_change_ppa_branch():
        val = input.change_ppa_branch()
        if val:
            state.ppa_selected_branch.set(val)

    @render.ui
    def ppa_gsheet_status_ui():
        info_txt = state.ppa_gsheet_status_text()
        last_ts = state.ppa_last_sync_time()
        return ui.div(
            ui.span(info_txt, style="font-size: 12px; font-weight: 700; color: #2B6CB0;"),
            ui.span(f"Last Sync: {last_ts}", style="font-size: 11px; font-weight: 700; color: #718096;") if last_ts != "-" else ui.div(),
            style="background: #F8FAFC; border: 1px solid #CBD5E0; border-radius: 8px; padding: 8px 12px; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 6px; margin-bottom: 1rem;"
        )

    @render.ui
    def pil_dynamic_body_ui():
        mode = state.pil_mode()

        if not mode or mode == "":
            return ui.div(
                ui.div(
                    ui.tags.i(class_="fa-solid fa-hand-pointer", style="font-size: 32px; color: #C5A059; margin-bottom: 12px;"),
                    ui.h4("Silakan Pilih Metode Penarikan Data Terlebih Dahulu", style="font-size: 16px; font-weight: 800; color: #1A202C; margin: 0 0 6px 0;"),
                    ui.p("Pilih 'TARIK BY PUTAWAY & PICKING AUDIT' atau 'TARIK BY NON PUTAWAY & PICKING AUDIT' pada dropdown di atas.", style="color: #718096; font-size: 13px; margin: 0;"),
                    style="background: #FFFFFF; border: 2px dashed #CBD5E0; border-radius: 12px; padding: 3rem 1.5rem; text-align: center; display: flex; flex-direction: column; align-items: center; justify-content: center; width: 100%; box-shadow: 0 4px 12px rgba(0,0,0,0.02);"
                )
            )

        elif mode == "PUTAWAY & PICKING AUDIT":
            with reactive.isolate():
                cur_ppa_br = state.ppa_selected_branch()

            branch_opts = [
                ("JEZ SURABAYA", "JEZ SURABAYA"),
                ("ONLINE HUB SURABAYA", "ONLINE HUB SURABAYA"),
                ("SEMUA", "SEMUA (JEZ SURABAYA + ONLINE HUB SURABAYA)")
            ]

            return ui.div(
                ui.div(
                    ui.h4("📥 Putaway & Picking Audit (Auto Spreadsheet + Upload Data Stock)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.4rem;"),
                    ui.p(
                        "BIN mengandung TOKO, GL1-A-RSN, GL1-B-RSN, GL1-C-RSN masuk TOKO (BY SKU). "
                        "Semua BIN selain itu masuk NON TOKO dan dipisah menurut Sub Kategori Kolom G (Kolom 7 Data Stock): "
                        "SHOES / SANDALS diproses BY BIN, sedangkan di luar SHOES & SANDALS diproses BY SKU.",
                        style="color: #718096; font-size: 12px; margin-bottom: 1rem;"
                    ),
                    ui.div(
                        ui.span("🏢 Pilih Cabang Data Spreadsheet (Tracking, TF Out & Mutasi):", style="font-size: 12px; font-weight: 800; color: #1A202C; margin-bottom: 4px; display: block;"),
                        ui.tags.select(
                            *[ui.tags.option(lbl, value=val, selected=(val == cur_ppa_br)) for val, lbl in branch_opts],
                            id="ppa_branch_select",
                            onchange="Shiny.setInputValue('change_ppa_branch', this.value, {priority: 'event'})",
                            style="width: 100%; padding: 8px 12px; border-radius: 8px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 13px; background: white; cursor: pointer;"
                        ),
                        style="margin-bottom: 0.75rem;"
                    ),
                    ui.output_ui("ppa_gsheet_status_ui"),
                    custom_uploader_box("uploader_ppa_stock", "Upload File Data Stock (Brand, Sub Kat Kolom G & Current Qty)"),
                    ui.output_ui("ppa_action_btn_ui"),
                    style="width: 100%; background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.5rem;"
                ),
                ui.output_ui("pil_filter_container_ui"),
                ui.output_ui("ppa_results_container")
            )

        elif mode == "NON AUDIT (MULTIPLE ADJ)":
            return ui.div(
                ui.div(
                    ui.h4("📥 Upload File Multiple Adjustment", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
                    custom_uploader_box("upload_cycle_count_file", "Upload File Multiple Adjustment"),
                    ui.output_ui("cycle_count_action_btn_ui"),
                    style="width: 100%; background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
                ),
                ui.output_ui("cycle_count_results_container")
            )

    @render.ui
    def ppa_action_btn_ui():
        f_stock = input.uploader_ppa_stock() if "uploader_ppa_stock" in input else None

        if f_stock and len(f_stock) > 0:
            return ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-play", style="margin-right: 6px; font-size: 14px;"), "RUN AUDIT PROCESS (SYNC SPREADSHEET)"),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_process_ppa_audit', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
            )
        return ui.div(
            ui.tags.button(
                ui.tags.i(class_="fa-solid fa-lock", style="margin-right: 6px; font-size: 14px;"),
                "UPLOAD FILE DATA STOCK UNTUK MEMULAI", disabled=True, class_="btn-locked"
            ),
            style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
        )

    @reactive.Effect
    @reactive.event(input.btn_process_ppa_audit)
    async def _proc_ppa_audit():
        f_stock = input.uploader_ppa_stock() if "uploader_ppa_stock" in input else None
        br = state.ppa_selected_branch()

        succ, msg = await state.process_ppa_audit_from_gsheet_async(f_stock, branch_filter=br, force_refresh=True)
        ui.insert_ui(ui.tags.script("""
            if (window.hideGlobalSpinner) window.hideGlobalSpinner();
            document.body.classList.remove('process-running');
        """), selector="head", where="beforeEnd")

        if succ:
            state.show_success_modal.set(True)
            ui.notification_show(f"✅ {msg}", type="message", duration=4)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @render.ui
    def ppa_results_container():
        if not state.ppa_processed():
            return ui.div()

        empty_nt_final = ui.div(
            "⚠️ Tidak ada BIN Non-Toko (Shoes & Sandals) yang mengalami Picking dan Putaway secara bersamaan.",
            style="background: #FFF5F5; color: #E53E3E; font-weight: bold; padding: 1.25rem; border-radius: 8px; text-align: center;"
        )
        empty_nt_sku_final = ui.div(
            "⚠️ Tidak ada kombinasi BIN & SKU Non-Toko (termasuk Toko Shoes & Sandals) yang mengalami Picking dan Putaway secara bersamaan.",
            style="background: #FFF5F5; color: #E53E3E; font-weight: bold; padding: 1.25rem; border-radius: 8px; text-align: center;"
        )
        empty_tk_final = ui.div(
            "⚠️ Tidak ada kombinasi BIN TOKO & SKU (di luar Shoes & Sandals) yang mengalami Picking dan Putaway secara bersamaan.",
            style="background: #FFF5F5; color: #E53E3E; font-weight: bold; padding: 1.25rem; border-radius: 8px; text-align: center;"
        )

        nt_final_ui = render_clean_table(state.df_ppa_nt_final_headers(), state.df_ppa_nt_final_rows(), "tbl_ppa_nt_final") if state.ppa_nt_final_bin() > 0 else empty_nt_final
        nt_sku_final_ui = render_clean_table(state.df_ppa_nt_sku_final_headers(), state.df_ppa_nt_sku_final_rows(), "tbl_ppa_nt_sku_final") if state.ppa_nt_sku_final_cnt() > 0 else empty_nt_sku_final
        tk_final_ui = render_clean_table(state.df_ppa_tk_final_headers(), state.df_ppa_tk_final_rows(), "tbl_ppa_tk_final") if state.ppa_tk_final_cnt() > 0 else empty_tk_final

        return ui.div(
            ui.hr(style="margin: 1.5rem 0; border-color: #CBD5E0;"),
            ui.h4("📋 RINGKASAN HASIL AUDIT (NON-TOKO BY BIN, NON-TOKO BY SKU, & TOKO BY SKU)", style="font-size: 16px; color: #010B13; font-weight: 800; margin-bottom: 1rem;"),
            # Baris 1: 4 Kartu Non-Toko (By BIN & By SKU)
            ui.div(
                dark_metric_box("👟 NON TOKO BY BIN (SHOES/SANDALS)", f"{state.ppa_nt_unique_bin():,} BIN", "#38BDF8"),
                dark_metric_box("✅ FINAL MATCH (NON TOKO BY BIN)", f"{state.ppa_nt_final_bin():,} BIN", "#10B981"),
                dark_metric_box("📦 NT BY SKU (+ TOKO SHOES/SANDALS)", f"{state.ppa_nt_sku_unique_cnt():,} SKU", "#805AD5"),
                dark_metric_box("✅ FINAL MATCH (NT BY SKU)", f"{state.ppa_nt_sku_final_cnt():,} SKU", "#10B981"),
                style="display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
            ),
            # Baris 2: 4 Kartu Current Qty & Toko
            ui.div(
                dark_metric_box("🔢 CURR QTY (NT BY SKU)", f"{state.ppa_nt_sku_list_curr_qty():,} PCS", "#DD6B20"),
                dark_metric_box("🏬 LIST SKU BIN TOKO", f"{state.ppa_tk_unique_cnt():,} SKU", "#C5A059"),
                dark_metric_box("✅ FINAL MATCH (TOKO)", f"{state.ppa_tk_final_cnt():,} SKU", "#E50914"),
                dark_metric_box("📦 CURR QTY (LIST TOKO)", f"{state.ppa_tk_list_curr_qty():,} PCS", "#3182CE"),
                style="display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
            ),
            ui.div(
                ui.download_button(
                    "btn_dl_ppa_nontoko_bin",
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 13px;"), "DOWNLOAD NON TOKO BY BIN (3 SHEETS)"),
                    style="background-color: #3182CE; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 14px; cursor: pointer; font-size: 12px;"
                ),
                ui.download_button(
                    "btn_dl_ppa_nontoko_sku",
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 13px;"), "DOWNLOAD NON TOKO BY SKU (3 SHEETS)"),
                    style="background-color: #805AD5; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 14px; cursor: pointer; font-size: 12px;"
                ),
                ui.download_button(
                    "btn_dl_ppa_toko",
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 13px;"), "DOWNLOAD TOKO (3 SHEETS)"),
                    style="background-color: #E50914; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 14px; cursor: pointer; font-size: 12px;"
                ),
                ui.download_button(
                    "btn_dl_ppa_all",
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px; font-size: 13px;"), "DOWNLOAD ALL 9 SHEETS (.xlsx)"),
                    style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 14px; cursor: pointer; font-size: 12px;"
                ),
                style="display: flex; justify-content: flex-end; gap: 8px; flex-wrap: wrap; width: 100%; margin-bottom: 0.75rem;"
            ),
            ui.div(
                ui.navset_card_tab(
                    ui.nav_panel(
                        f"DETAIL NON TOKO BY BIN - SHOES/SANDALS ({state.ppa_nt_detail_cnt()})",
                        ui.div(render_clean_table(state.df_ppa_nt_detail_headers(), state.df_ppa_nt_detail_rows(), "tbl_ppa_nt_detail"), style="padding: 0.75rem 0;")
                    ),
                    ui.nav_panel(
                        f"LIST NON TOKO BY BIN - SHOES/SANDALS ({state.ppa_nt_unique_bin()})",
                        ui.div(render_clean_table(state.df_ppa_nt_list_headers(), state.df_ppa_nt_list_rows(), "tbl_ppa_nt_list"), style="padding: 0.75rem 0;")
                    ),
                    ui.nav_panel(
                        f"FINAL MATCH NON TOKO BY BIN ({state.ppa_nt_final_bin()})",
                        ui.div(nt_final_ui, style="padding: 0.75rem 0;")
                    ),
                    ui.nav_panel(
                        f"DETAIL NON TOKO BY SKU (+ TOKO SHOES/SANDALS) ({state.ppa_nt_sku_detail_cnt()})",
                        ui.div(render_clean_table(state.df_ppa_nt_sku_detail_headers(), state.df_ppa_nt_sku_detail_rows(), "tbl_ppa_nt_sku_detail"), style="padding: 0.75rem 0;")
                    ),
                    ui.nav_panel(
                        f"LIST NON TOKO BY SKU (+ TOKO SHOES/SANDALS) ({state.ppa_nt_sku_unique_cnt()})",
                        ui.div(render_clean_table(state.df_ppa_nt_sku_list_headers(), state.df_ppa_nt_sku_list_rows(), "tbl_ppa_nt_sku_list"), style="padding: 0.75rem 0;")
                    ),
                    ui.nav_panel(
                        f"FINAL MATCH NON TOKO BY SKU ({state.ppa_nt_sku_final_cnt()})",
                        ui.div(nt_sku_final_ui, style="padding: 0.75rem 0;")
                    ),
                    ui.nav_panel(
                        f"DETAIL TOKO BY SKU ({state.ppa_tk_detail_cnt()})",
                        ui.div(render_clean_table(state.df_ppa_tk_detail_headers(), state.df_ppa_tk_detail_rows(), "tbl_ppa_tk_detail"), style="padding: 0.75rem 0;")
                    ),
                    ui.nav_panel(
                        f"LIST TOKO BY SKU ({state.ppa_tk_unique_cnt()})",
                        ui.div(render_clean_table(state.df_ppa_tk_list_headers(), state.df_ppa_tk_list_rows(), "tbl_ppa_tk_list"), style="padding: 0.75rem 0;")
                    ),
                    ui.nav_panel(
                        f"FINAL MATCH TOKO ({state.ppa_tk_final_cnt()})",
                        ui.div(tk_final_ui, style="padding: 0.75rem 0;")
                    ),
                ),
                class_="ppa-tabset-styled",
                style="width: 100%;"
            ),
            style="width: 100%; background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0;"
        )

    @render.download(
        filename=lambda: f"PHYSICAL_INVENTORY_NON_TOKO_BY_BIN_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    )
    def btn_dl_ppa_nontoko_bin():
        sheets_list = [
            ("1_DETAIL_BY_BIN_NON_TOKO", getattr(state, "_raw_df_ppa_nt_detail", pd.DataFrame())),
            ("2_LIST_BY_BIN_NON_TOKO", getattr(state, "_raw_df_ppa_nt_list", pd.DataFrame())),
            ("3_FINAL_MATCH_NT_BY_BIN", getattr(state, "_raw_df_ppa_nt_final", pd.DataFrame())),
        ]
        yield build_full_report_bytes(sheets_list)

    @render.download(
        filename=lambda: f"PHYSICAL_INVENTORY_NON_TOKO_BY_SKU_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    )
    def btn_dl_ppa_nontoko_sku():
        sheets_list = [
            ("4_DETAIL_BY_SKU_NON_TOKO", getattr(state, "_raw_df_ppa_nt_sku_detail", pd.DataFrame())),
            ("5_LIST_BY_SKU_NON_TOKO", getattr(state, "_raw_df_ppa_nt_sku_list", pd.DataFrame())),
            ("6_FINAL_MATCH_NT_BY_SKU", getattr(state, "_raw_df_ppa_nt_sku_final", pd.DataFrame())),
        ]
        yield build_full_report_bytes(sheets_list)

    @render.download(
        filename=lambda: f"PHYSICAL_INVENTORY_TOKO_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    )
    def btn_dl_ppa_toko():
        sheets_list = [
            ("7_DETAIL_BY_SKU_TOKO", getattr(state, "_raw_df_ppa_tk_detail", pd.DataFrame())),
            ("8_LIST_BY_SKU_TOKO", getattr(state, "_raw_df_ppa_tk_list", pd.DataFrame())),
            ("9_FINAL_MATCH_TOKO", getattr(state, "_raw_df_ppa_tk_final", pd.DataFrame())),
        ]
        yield build_full_report_bytes(sheets_list)

    @render.download(
        filename=lambda: f"REPORT_PHYSICAL_INVENTORY_AUDIT_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    )
    def btn_dl_ppa_all():
        sheets_list = [
            ("1_DETAIL_BY_BIN_NON_TOKO", getattr(state, "_raw_df_ppa_nt_detail", pd.DataFrame())),
            ("2_LIST_BY_BIN_NON_TOKO", getattr(state, "_raw_df_ppa_nt_list", pd.DataFrame())),
            ("3_FINAL_MATCH_NT_BY_BIN", getattr(state, "_raw_df_ppa_nt_final", pd.DataFrame())),
            ("4_DETAIL_BY_SKU_NON_TOKO", getattr(state, "_raw_df_ppa_nt_sku_detail", pd.DataFrame())),
            ("5_LIST_BY_SKU_NON_TOKO", getattr(state, "_raw_df_ppa_nt_sku_list", pd.DataFrame())),
            ("6_FINAL_MATCH_NT_BY_SKU", getattr(state, "_raw_df_ppa_nt_sku_final", pd.DataFrame())),
            ("7_DETAIL_BY_SKU_TOKO", getattr(state, "_raw_df_ppa_tk_detail", pd.DataFrame())),
            ("8_LIST_BY_SKU_TOKO", getattr(state, "_raw_df_ppa_tk_list", pd.DataFrame())),
            ("9_FINAL_MATCH_TOKO", getattr(state, "_raw_df_ppa_tk_final", pd.DataFrame())),
        ]
        yield build_full_report_bytes(sheets_list)        
    # ==========================================================================
    # PHYSICAL INVENTORY LIST: UPLOAD & SYNC TO DATA SCAN MODEL (CYCLE COUNT)
    # ==========================================================================
    @render.ui
    def pil_sync_scan_card_ui():
        mode = state.pil_mode()

        show_card = False
        if mode == "PUTAWAY & PICKING AUDIT" and state.ppa_processed():
            show_card = True
        elif mode == "NON AUDIT (MULTIPLE ADJ)" and state.cc_processed():
            show_card = True

        if not show_card:
            return ui.div()

        return ui.div(
            ui.div(
                ui.h4("🔄 Upload Hasil Hitung Fisik & Filter Data Stock (Siap Cycle Count)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 4px 0;"),
                ui.p(
                    "1) Isi kolom REAL DITEMUKAN pada file Physical Inventory (isi 0 jika barang kosong/tidak ditemukan), "
                    "2) Upload juga File Data Stock agar otomatis difilter hanya sesuai pasangan BIN & SKU yang ada di Physical Inventory.",
                    style="color: #718096; font-size: 12.5px; margin: 0 0 1rem 0;"
                ),
            ),
            ui.div(
                custom_uploader_box("uploader_pil_sync_scan", "1. Upload File Physical Inventory yang Sudah Diisi (.xlsx / .csv)"),
                custom_uploader_box("uploader_pil_sync_stock", "2. Upload File Data Stock (Untuk Filter Stock System CC)"),
                style="display: flex; gap: 1rem; flex-wrap: wrap; width: 100%;"
            ),
            ui.output_ui("pil_sync_scan_action_btn_ui"),
            ui.output_ui("pil_sync_scan_results_ui"),
            style="background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-top: 1.25rem; box-shadow: 0 2px 8px rgba(0,0,0,0.02);"
        )

    @render.ui
    def pil_sync_scan_action_btn_ui():
        f_scan = input.uploader_pil_sync_scan() if "uploader_pil_sync_scan" in input else None
        f_stock = input.uploader_pil_sync_stock() if "uploader_pil_sync_stock" in input else None

        if f_scan and len(f_scan) > 0:
            btn_lbl = (
                "SYNC TO DATA SCAN & FILTER DATA STOCK"
                if (f_stock and len(f_stock) > 0) else
                "SYNC TO DATA SCAN MODEL"
            )
            return ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-arrows-rotate", style="margin-right: 6px; font-size: 14px;"), btn_lbl),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_pil_sync_to_data_scan', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
            )
        return ui.div(
            ui.tags.button(
                ui.tags.i(class_="fa-solid fa-lock", style="margin-right: 6px; font-size: 14px;"),
                "UPLOAD FILE PHYSICAL INVENTORY TERISI UNTUK MEMULAI",
                disabled=True,
                class_="btn-locked"
            ),
            style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
        )

    @reactive.Effect
    @reactive.event(input.btn_pil_sync_to_data_scan)
    def _proc_pil_sync_to_data_scan():
        f_scan = input.uploader_pil_sync_scan() if "uploader_pil_sync_scan" in input else None
        f_stock = input.uploader_pil_sync_stock() if "uploader_pil_sync_stock" in input else None
        succ, msg = state.process_pil_sync_to_data_scan(f_scan, f_stock)
        ui.insert_ui(ui.tags.script("""
            if (window.hideGlobalSpinner) window.hideGlobalSpinner();
            document.body.classList.remove('process-running');
        """), selector="head", where="beforeEnd")
        if succ:
            state.show_success_modal.set(True)
            ui.notification_show(f"✅ {msg}", type="message", duration=4)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @render.ui
    def pil_sync_scan_results_ui():
        if not state.pil_sync_scan_done():
            return ui.div()

        has_stk = state.pil_sync_stock_done()
        metric_cards = [
            dark_metric_box("🏭 TOTAL BIN (DS)", f"{state.pil_sync_total_bin():,} BIN", "#3182CE"),
            dark_metric_box("📦 TOTAL SKU (DS)", f"{state.pil_sync_total_sku():,} SKU", "#C5A059"),
            dark_metric_box("🔢 TOTAL QTY SCAN (DS)", f"{state.pil_sync_total_qty():,} PCS", "#10B981"),
        ]
        if has_stk:
            metric_cards.append(
                dark_metric_box("📊 STOCK SYSTEM FILTERED", f"{state.pil_sync_stock_rows_cnt():,} ROW ({state.pil_sync_stock_qty():,} PCS)", "#805AD5")
            )

        dl_buttons = [
            ui.download_button(
                "btn_dl_pil_data_scan",
                ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px; font-size: 14px;"), "DOWNLOAD DATA SCAN (.XLSX)"),
                style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer; font-size: 12px;"
            )
        ]
        if has_stk:
            dl_buttons.append(
                ui.download_button(
                    "btn_dl_pil_stock_system",
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px; font-size: 14px;"), "DOWNLOAD STOCK SYSTEM FILTERED (.XLSX)"),
                    style="background: linear-gradient(135deg, #805AD5 0%, #6B46C1 100%); color: white; font-weight: 800; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer; font-size: 12px;"
                )
            )
        dl_buttons.append(
            ui.tags.button(
                ui.tags.span(ui.tags.i(class_="fa-solid fa-arrow-right", style="margin-right: 6px; font-size: 13px;"), "LANJUT KE MENU CYCLE COUNT"),
                type="button",
                onclick="window.setMenuRoute('Cycle Count', 'cycle-count');",
                style="background: #1A202C; color: white; font-weight: 800; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer; font-size: 12px;"
            )
        )

        nav_panels = [
            ui.nav_panel(
                f"📋 DATA SCAN / DS ({len(state.df_pil_sync_scan_rows()):,})",
                ui.div(render_clean_table(state.df_pil_sync_scan_headers(), state.df_pil_sync_scan_rows(), "tbl_pil_sync_scan"), style="padding: 0.75rem 0;")
            )
        ]
        if has_stk:
            nav_panels.append(
                ui.nav_panel(
                    f"📊 STOCK SYSTEM FILTERED ({state.pil_sync_stock_rows_cnt():,})",
                    ui.div(render_clean_table(state.df_pil_sync_stock_headers(), state.df_pil_sync_stock_rows(), "tbl_pil_sync_stock"), style="padding: 0.75rem 0;")
                )
            )

        return ui.div(
            ui.hr(style="margin: 1.5rem 0; border-color: #CBD5E0;"),
            ui.h4("✅ DATA SCAN & STOCK SYSTEM SIAP UNTUK CYCLE COUNT", style="font-size: 15px; font-weight: 800; color: #065F46; margin-bottom: 0.35rem;"),
            ui.p(f"Sumber: {state.pil_sync_source_info()} • Format DS: BIN | SKU | QTY SCAN", style="font-size: 12px; font-weight: 700; color: #2B6CB0; margin-bottom: 1rem;"),
            ui.div(
                *metric_cards,
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
            ),
            ui.div(
                *dl_buttons,
                style="display: flex; justify-content: flex-end; gap: 10px; width: 100%; margin-bottom: 0.75rem; flex-wrap: wrap;"
            ),
            ui.navset_card_tab(*nav_panels, id="pil_sync_results_navset"),
            style="width: 100%;"
        )

    @render.download(
        filename=lambda: f"DATA_SCAN_CYCLE_COUNT_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    )
    def btn_dl_pil_data_scan():
        buf = io.BytesIO()
        df = getattr(state, "_raw_df_pil_sync_scan", pd.DataFrame(columns=["BIN", "SKU", "QTY SCAN"]))
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="DATA_SCAN", index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(
        filename=lambda: f"STOCK_SYSTEM_FILTERED_CC_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    )
    def btn_dl_pil_stock_system():
        df = getattr(state, "_raw_df_pil_sync_stock", pd.DataFrame())
        yield build_full_report_bytes([("STOCK_SYSTEM", df)])
    
            # ==========================================================================
    # VALIDATION BARCODE SKU CONTROLLER & HANDLERS
    # ==========================================================================
    @render.ui
    def vbs_action_btn_ui():
        f1 = input.uploader_vbs_scan() if "uploader_vbs_scan" in input else None
        f2 = input.uploader_vbs_list() if "uploader_vbs_list" in input else None

        if (f1 and len(f1) > 0) and (f2 and len(f2) > 0):
            return ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-magnifying-glass", style="margin-right: 6px; font-size: 14px;"), "CEK & VALIDASI BARCODE SKU"),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_run_vbs_stage1', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
            )
        return ui.div(
            ui.tags.button(
                ui.tags.i(class_="fa-solid fa-lock", style="margin-right: 6px; font-size: 14px;"),
                "UPLOAD KEDUA FILE UNTUK MEMULAI VALIDASI",
                disabled=True,
                class_="btn-locked"
            ),
            style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
        )

    @reactive.Effect
    @reactive.event(input.btn_run_vbs_stage1)
    def _proc_vbs_stage1():
        f_scan = input.uploader_vbs_scan()
        f_list = input.uploader_vbs_list()
        if not f_scan or not f_list:
            state.error_modal_message.set("Pilih kedua file terlebih dahulu!")
            state.show_error_modal.set(True)
            return

        succ, msg = state.process_vbs_stage1(f_scan, f_list)
        if succ: state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @reactive.Effect
    @reactive.event(input.btn_run_vbs_stage2)
    def _proc_vbs_stage2():
        succ, msg = state.process_vbs_stage2()
        if succ: state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @render.ui
    def vbs_results_container():
        if not state.vbs_stage1_done(): return ui.div()

        # Banner Konfirmasi / Eksekusi Tahap 2
        if not state.vbs_stage2_done():
            action_stage2_banner = ui.div(
                ui.div(
                    ui.div(
                        ui.h4("⚡ Konfirmasi Perubahan Barcode SKU", style="font-size: 15px; font-weight: 800; color: #92400E; margin: 0 0 4px 0;"),
                        ui.p(f"Ditemukan {state.vbs_total_change_rows():,} baris SKU scan yang perlu diperbarui. Periksa daftar di Tab 'Compare Detail' di bawah. Jika data sudah sesuai, klik tombol di sebelah kanan untuk mengeksekusi.", style="color: #78350F; font-size: 13px; margin: 0;"),
                    ),
                    ui.tags.button(
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-wand-magic-sparkles", style="margin-right: 6px; font-size: 14px;"), "EKSEKUSI PERUBAHAN SKU & PIVOT"),
                        onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_run_vbs_stage2', Math.random(), {priority: 'event'});",
                        style="background: linear-gradient(135deg, #F59E0B 0%, #D97706 100%); color: white; font-weight: 800; border-radius: 8px; border: none; padding: 10px 20px; cursor: pointer; white-space: nowrap; box-shadow: 0 4px 12px rgba(217, 119, 6, 0.3);"
                    ),
                    style="display: flex; justify-content: space-between; align-items: center; width: 100%; flex-wrap: wrap; gap: 10px;"
                ),
                style="background: #FEF3C7; border: 1.5px solid #FCD34D; border-radius: 10px; padding: 1.25rem; margin-bottom: 1.25rem;"
            )
            tabs_ui = ui.navset_card_tab(
                ui.nav_panel("📋 DATA COMPARE DETAIL", ui.div(render_clean_table(state.df_vbs_compare_headers(), state.df_vbs_compare_rows(), "tbl_vbs_compare"), style="padding: 0.75rem 0;"))
            )
        else:
            action_stage2_banner = ui.div(
                ui.div(
                    ui.div(
                        ui.h4("✅ Perubahan SKU Berhasil Diterapkan!", style="font-size: 15px; font-weight: 800; color: #065F46; margin: 0 0 4px 0;"),
                        ui.p("SKU scan telah diperbarui dan dikelompokkan (pivot) kembali per BIN & SKU. Anda dapat mengunduh laporannya di bawah.", style="color: #047857; font-size: 13px; margin: 0;"),
                    ),
                    ui.download_button(
                        "btn_dl_vbs_all",
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px; font-size: 14px;"), "DOWNLOAD LAPORAN VALIDASI (.XLSX)"),
                        style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border-radius: 8px; border: none; padding: 10px 20px; cursor: pointer; white-space: nowrap; box-shadow: 0 4px 12px rgba(16, 185, 129, 0.3);"
                    ),
                    style="display: flex; justify-content: space-between; align-items: center; width: 100%; flex-wrap: wrap; gap: 10px;"
                ),
                style="background: #D1FAE5; border: 1.5px solid #A7F3D0; border-radius: 10px; padding: 1.25rem; margin-bottom: 1.25rem;"
            )
            tabs_ui = ui.navset_card_tab(
                ui.nav_panel("📋 DATA COMPARE DETAIL", ui.div(render_clean_table(state.df_vbs_compare_headers(), state.df_vbs_compare_rows(), "tbl_vbs_compare"), style="padding: 0.75rem 0;")),
                ui.nav_panel("🔄 PERUBAHAN SKU (BEFORE & AFTER)", ui.div(render_clean_table(state.df_vbs_changes_headers(), state.df_vbs_changes_rows(), "tbl_vbs_changes"), style="padding: 0.75rem 0;")),
                ui.nav_panel("📊 DATA SCAN FINAL (PIVOT BIN & SKU)", ui.div(render_clean_table(state.df_vbs_pivot_headers(), state.df_vbs_pivot_rows(), "tbl_vbs_pivot"), style="padding: 0.75rem 0;"))
            )

        return ui.div(
            ui.hr(style="margin: 1.5rem 0; border-color: #CBD5E0;"),
            ui.h4("📋 RINGKASAN VALIDASI BARCODE SKU", style="font-size: 16px; color: #010B13; font-weight: 800; margin-bottom: 1rem;"),
            
            # 4 Kotak Metrik
            ui.div(
                dark_metric_box("📦 TOTAL BARIS SCAN", f"{state.vbs_total_scan_rows():,} BARIS", "#C5A059"),
                dark_metric_box("✅ SUDAH VALID / SESUAI", f"{state.vbs_total_valid_rows():,} BARIS", "#10B981"),
                dark_metric_box("🔄 PERLU UBAH SKU", f"{state.vbs_total_change_rows():,} BARIS", "#DD6B20"),
                dark_metric_box("❓ TIDAK DITEMUKAN (TETAP)", f"{state.vbs_total_unmatched_rows():,} BARIS", "#E53E3E"),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
            ),
            action_stage2_banner,
            tabs_ui,
            style="width: 100%; background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0;"
        )

    @render.download(filename="LAPORAN_VALIDASI_BARCODE_SKU.xlsx")
    def btn_dl_vbs_all():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_vbs_pivot.to_excel(writer, sheet_name='DATA_SCAN_PIVOT_FINAL', index=False)
            state._raw_df_vbs_changes.to_excel(writer, sheet_name='PERUBAHAN_BEFORE_AFTER', index=False)
            state._raw_df_vbs_compare.to_excel(writer, sheet_name='COMPARE_DETAIL', index=False)
        buf.seek(0)
        yield buf.getvalue()



    @reactive.Effect
    @reactive.event(input.btn_process_percentage_display)
    def _proc_percentage_display():
        f = input.upload_percentage_display_file()
        if not f:
            state.error_modal_message.set("Upload file Stock terlebih dahulu!")
            state.show_error_modal.set(True)
            return

        succ, msg = state.process_percentage_display(f)
        if succ:
            state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    # ==========================================================================
    # CONTROLLER PERCENTAGE DISPLAY (GOOGLE SPREADSHEET: STOCK SBY, SDA, SMG)
    # ==========================================================================

    @reactive.Effect
    @reactive.event(input.pd_branch_selector)
    def _on_pd_branch_change():
        br = input.pd_branch_selector()
        if br and br != state.pd_selected_branch():
            state.pd_selected_branch.set(br)
            # Hanya otomatis ganti data jika user sudah pernah klik SYNC sebelumnya
            if state.pd_processed():
                succ, msg = state.load_stock_from_gsheet_for_percentage_display(
                    branch_name=br, silent=True, force_refresh=False
                )
                if succ:
                    ui.notification_show(f"🏬 Menampilkan stok {br} dari Spreadsheet", type="message", duration=3)
                else:
                    ui.notification_show(f"⚠️ {msg}", type="warning", duration=5)

    @reactive.Effect
    @reactive.event(input.btn_fetch_stock_jezpro_pd)
    def _fetch_cloud_stock_pd():
        current_br = state.pd_selected_branch()
        succ, msg = state.load_stock_from_gsheet_for_percentage_display(
            branch_name=current_br, force_refresh=True
        )
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            state.show_success_modal.set(True)
            ui.notification_show(f"✅ {msg}", type="message", duration=4)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)
    @render.ui
    def pd_header_status_ui():
        last_ts = state.pd_last_sync_time()
        if not last_ts or last_ts == "-":
            return ui.div()
        return ui.span(
            f"Last Update: {last_ts}",
            style="font-size: 11.5px; font-weight: 700; color: #718096;"
        )

    @render.ui
    def percentage_display_results_container():
        if not state.pd_processed():
            return ui.div()

        from views import dark_metric_box_with_delta

        # TAB 1: DISPLAY AVAILABILITY (ARTICLE BASE + DELTA VS PREV)
        tab1_display_content = ui.div(
            ui.div(
                dark_metric_box_with_delta(
                    "🧥 TOTAL ARTICLE", f"{state.pd_total_art():,} ART",
                    state.pd_delta_total_art(), " ART", "#7B61FF", vs_label="vs PREV"
                ),
                dark_metric_box_with_delta(
                    "✅ ON DISPLAY", f"{state.pd_on_display():,} ({state.pd_perc_display():.1f}%)",
                    state.pd_delta_perc_display(), "%", "#10B981", vs_label="vs PREV"
                ),
                dark_metric_box_with_delta(
                    "⚠️ NEED DISPLAY", f"{state.pd_need_display():,} ({state.pd_perc_need():.1f}%)",
                    state.pd_delta_perc_need(), "%", "#E53E3E", invert_color=True, vs_label="vs PREV"
                ),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
            ),
            ui.div(
                dark_metric_box_with_delta(
                    "📦 ARTIKEL TERSEDIA DI GUDANG (OFF / LOG / ONL / LAINNYA)", f"{state.pd_need_display():,} ART",
                    state.pd_delta_need_display(), " ART", "#3182CE", invert_color=True, vs_label="vs PREV"
                ),
                dark_metric_box_with_delta(
                    "🚫 SKU DI BIN DIKECUALIKAN", f"{state.pd_excluded_sku():,} SKU",
                    state.pd_delta_excluded_sku(), " SKU", "#E53E3E", invert_color=True, vs_label="vs PREV"
                ),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
            ),
            ui.div(
                ui.div(
                    ui.h4("📋 List Article Kosong di Toko (Wajib Dipajang)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0;"),
                    ui.download_button(
                        "btn_dl_display_refill",
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "Download List Display (.xlsx)"),
                        style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer; font-size: 12px;"
                    ),
                    style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem;"
                ),
                render_clean_table(state.df_pd_display_headers(), state.df_pd_display_rows(), "tbl_pd_display"),
                style="padding: 0.75rem 0;"
            )
        )

        # TAB 2: REFILL TOKO (KHUSUS LOWER BODY + DELTA VS PREV)
        tab2_refill_content = ui.div(
            ui.div(
                dark_metric_box_with_delta(
                    "👖 TOTAL SKU LOWER BODY PERLU REFILL", f"{state.rt_total_sku():,} SKU",
                    state.rt_delta_total_sku(), " SKU", "#3182CE", invert_color=True, vs_label="vs PREV"
                ),
                dark_metric_box_with_delta(
                    "🔥 PRIORITY (QTY TOKO 0)", f"{state.rt_priority_sku():,} SKU",
                    state.rt_delta_priority_sku(), " SKU", "#DD6B20", invert_color=True, vs_label="vs PREV"
                ),
                dark_metric_box_with_delta(
                    "🔢 TOTAL QTY REFILL (TARGET 10)", f"{state.rt_total_qty_refill():,} PCS",
                    state.rt_delta_total_qty_refill(), " PCS", "#10B981", invert_color=True, vs_label="vs PREV"
                ),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
            ),
            ui.div(
                ui.div(
                    ui.div(
                        ui.h4("📋 Detail List Refill Toko (Khusus Lower Body - Maks 10 Pcs)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 2px 0;"),
                        ui.p("Item masuk antrean jika stok di Toko < 10 pcs dan stok gudang > 0. Baris dipecah per 1 BIN (Prioritas: OFF ➔ LOG ➔ ONL ➔ Lainnya).", style="color: #718096; font-size: 12px; margin: 0;")
                    ),
                    ui.download_button(
                        "btn_dl_rt_refill",
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "Download Refill Lower Body (.xlsx)"),
                        style="background-color: #3182CE; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer; font-size: 12px;"
                    ),
                    style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem; flex-wrap: wrap; gap: 8px;"
                ),
                render_clean_table(state.df_rt_headers(), state.df_rt_rows(), "tbl_rt_refill"),
                style="padding: 0.75rem 0;"
            )
        )

        # TAB 3: RINCIAN DELTA PERUBAHAN VS PREV
        tab3_delta_content = ui.div(
            ui.div(
                ui.div(
                    ui.h4(f"🔄 Rincian Perubahan Display & Refill ({state.pd_prev_sheet_name()} ➔ Terbaru)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 2px 0;"),
                    ui.p("Menampilkan artikel yang baru selesai dipajang, baru kosong di display, serta perubahan stok toko kategori Lower Body.", style="color: #718096; font-size: 12px; margin: 0;")
                ),
                ui.download_button(
                    "btn_dl_pd_delta",
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px; font-size: 14px;"), "Download Delta (.xlsx)"),
                    style="background-color: #805AD5; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer; font-size: 12px;"
                ),
                style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem; flex-wrap: wrap; gap: 8px;"
            ),
            render_clean_table(state.df_pd_delta_headers(), state.df_pd_delta_rows(), "tbl_pd_delta"),
            style="padding: 0.75rem 0;"
        )

        return ui.div(
            ui.hr(style="margin: 1.5rem 0; border-color: #CBD5E0;"),
            ui.navset_card_tab(
                ui.nav_panel("📊 DISPLAY AVAILABILITY (ARTICLE BASE)", tab1_display_content),
                ui.nav_panel("🏬 REFILL TOKO (KHUSUS LOWER BODY)", tab2_refill_content),
                ui.nav_panel(f"🔄 DELTA VS PREV ({len(state.df_pd_delta_rows())})", tab3_delta_content)
            ),
            style="width: 100%; background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0;"
        )

    @render.download(filename="LIST_NEED_DISPLAY.xlsx")
    def btn_dl_display_refill():
        buf = io.BytesIO()
        df_disp = getattr(state, "_raw_df_pd_display", pd.DataFrame())
        if df_disp is None or df_disp.empty:
            df_disp = pd.DataFrame(columns=[
                "Article", "SKU", "Deskripsi Barang", "Size Display",
                "Qty di Toko", "Asal Area", "Bin Lokasi", "Qty In Bin"
            ])
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df_disp.to_excel(writer, sheet_name='NEED_DISPLAY', index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(filename="LIST_REFILL_TOKO.xlsx")
    def btn_dl_rt_refill():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_rt_filtered.to_excel(writer, sheet_name='REFILL_TOKO', index=False)
        buf.seek(0)
        yield buf.getvalue()

# ==========================================================================
    # CONTROLLER: LATIHAN FORMULA EXCEL & AUTO-GRADING
    # ==========================================================================
    @render.ui
    def excel_practice_action_btn_ui():
        f = input.upload_exam_answer_file() if "upload_exam_answer_file" in input else None
        if f and len(f) > 0:
            return ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-wand-magic-sparkles", style="margin-right: 6px; font-size: 14px;"), "Cek Nilai Saya"),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_process_exam_grading', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.75rem;"
            )
        return ui.div(
            ui.tags.button(
                ui.tags.i(class_="fa-solid fa-lock", style="margin-right: 6px; font-size: 14px;"),
                "Upload File Dulu Untuk Cek Nilai",
                disabled=True,
                class_="btn-locked"
            ),
            style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.75rem;"
        )

    @render.ui
    def excel_practice_results_container():
        if not state.excel_exam_graded():
            return ui.div()

        score = state.excel_exam_score()
        score_color = "#10B981" if score >= 75 else ("#DD6B20" if score >= 50 else "#E53E3E")

        return ui.div(
            ui.hr(style="margin: 1.5rem 0; border-color: #CBD5E0;"),
            ui.h4("Hasil Latihan Kamu", style="font-size: 16px; font-weight: 800; color: #1A202C; margin-bottom: 1rem;"),
            
            ui.div(
                dark_metric_box("🎯 Nilai Kamu", f"{score} / 100", score_color),
                dark_metric_box("✅ Rumus Bener", f"{state.excel_exam_correct()} Bagian", "#10B981"),
                dark_metric_box("❌ Perlu Dicek Lagi", f"{state.excel_exam_wrong()} Bagian", "#E53E3E"),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
            ),

            ui.div(
                ui.div(
                    ui.h4("Rincian Jawaban", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0;"),
                    ui.download_button(
                        "btn_dl_exam_report",
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px; font-size: 14px;"), "Download Rekap Nilai (.xlsx)"),
                        onclick="setTimeout(function() { document.body.classList.remove('process-running'); }, 1500);",
                        style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer;"
                    ),
                    style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem;"
                ),
                render_clean_table(state.df_exam_result_headers(), state.df_exam_result_rows(), "tbl_exam_report"),
                style="padding: 0.75rem 0;"
            ),
            style="width: 100%; background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0;"
        )

    @render.download(filename="LAPORAN_EVALUASI_EXCEL_PESERTA.xlsx")
    def btn_dl_exam_report():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df = getattr(state, "_raw_df_exam_result", None)
            if df is not None and not df.empty:
                df.to_excel(writer, sheet_name='SCORECARD_EVALUASI', index=False)
            else:
                pd.DataFrame(columns=["NO", "SOAL / MATERI", "STATUS", "KETERANGAN"]).to_excel(
                    writer, sheet_name='SCORECARD_EVALUASI', index=False
                )
        buf.seek(0)
        yield buf.getvalue()

    @render.download(
        filename=lambda: f"SOAL_LATIHAN_EXCEL_{datetime.now().strftime('%d_%m_%Y_%H%M')}.xlsx"
    )
    def btn_dl_excel_practice():
        try:
            content = state.generate_excel_practice_package()
            if content is not None:
                if hasattr(content, "getvalue"):
                    yield content.getvalue()
                elif isinstance(content, (bytes, bytearray)):
                    yield content
                else:
                    yield bytes(content)
            else:
                yield b""
        except Exception as e:
            import traceback
            print(f"Error generate excel: {e}")
            traceback.print_exc()
            yield b""

    @reactive.Effect
    @reactive.event(input.btn_process_exam_grading)
    def _proc_exam_grading():
        f = input.upload_exam_answer_file()
        if not f:
            ui.insert_ui(ui.tags.script("window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
            ui.notification_show("Upload file jawaban Excel kamu terlebih dahulu ya!", type="warning", duration=4)
            return

        try:
            succ, msg = state.grade_excel_practice(f)
            if succ:
                ui.notification_show(msg, type="message", duration=5)
            else:
                ui.notification_show(msg, type="error", duration=6)
        except Exception as e:
            ui.notification_show(f"Terjadi kesalahan saat memeriksa file: {str(e)}", type="error", duration=6)
        finally:
            ui.insert_ui(ui.tags.script("window.hideGlobalSpinner();"), selector="head", where="beforeEnd")

# ==========================================================================
    # CONTROLLER: MENU FORM AUDITOR (EXTERNAL AUDIT PACK)
    # ==========================================================================
    # 1. Saat file berhasil dimuat -> isi seluruh opsi awal
    @reactive.Effect
    @reactive.event(input.btn_load_auditor_file)
    def _proc_load_auditor():
        f = input.upload_auditor_file()
        if not f:
            ui.insert_ui(ui.tags.script("window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
            ui.notification_show("Pilih file All Data Stock terlebih dahulu!", type="warning", duration=4)
            return

        succ, msg = state.process_auditor_upload(f)
        ui.insert_ui(ui.tags.script("window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            # Set cache opsi awal
            _last_filter_state["c_brands"] = state.auditor_list_brand()
            _last_filter_state["c_subs"] = state.auditor_list_sub()
            _last_filter_state["c_bins"] = state.auditor_list_bin()

            # Update ketiga dropdown di browser
            ui.update_selectize("aud_filter_brand", choices=state.auditor_list_brand(), selected=[])
            ui.update_selectize("aud_filter_sub", choices=state.auditor_list_sub(), selected=[])
            ui.update_selectize("aud_filter_bin", choices=state.auditor_list_bin(), selected=[])

            state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    # 2. Logika Saling Mengerucut Real-time (Anti-Flicker & Presisi)
    @reactive.Effect
    def _on_auditor_filter_change():
        if not state.auditor_uploaded():
            return

        brands = list(input.aud_filter_brand()) if "aud_filter_brand" in input and input.aud_filter_brand() is not None else []
        subs = list(input.aud_filter_sub()) if "aud_filter_sub" in input and input.aud_filter_sub() is not None else []
        bins = list(input.aud_filter_bin()) if "aud_filter_bin" in input and input.aud_filter_bin() is not None else []

        # Hitung opsi yang mengerucut (masing-masing dropdown dibatasi 2 dropdown lainnya)
        avail_brands, avail_subs, avail_bins = state.get_cascading_auditor_choices(brands, subs, bins)

        # Pertahankan pilihan user yang masih valid
        valid_brands = [b for b in brands if b in avail_brands]
        valid_subs = [s for s in subs if s in avail_subs]
        valid_bins = [bn for bn in bins if bn in avail_bins]

        # Update opsi di browser HANYA jika list opsinya berubah (mencegah dropdown menutup sendiri saat diklik)
        if avail_brands != _last_filter_state["c_brands"] or len(valid_brands) != len(brands):
            ui.update_selectize("aud_filter_brand", choices=avail_brands, selected=valid_brands)
            _last_filter_state["c_brands"] = avail_brands

        if avail_subs != _last_filter_state["c_subs"] or len(valid_subs) != len(subs):
            ui.update_selectize("aud_filter_sub", choices=avail_subs, selected=valid_subs)
            _last_filter_state["c_subs"] = avail_subs

        if avail_bins != _last_filter_state["c_bins"] or len(valid_bins) != len(bins):
            ui.update_selectize("aud_filter_bin", choices=avail_bins, selected=valid_bins)
            _last_filter_state["c_bins"] = avail_bins

        # Terapkan filter ke tabel data dan metrik
        state.apply_auditor_filters(valid_brands, valid_subs, valid_bins)
    
# RENDER REAKTIF KOTAK DOWNLOAD PDF AUDIT
    @render.ui
    def auditor_pdf_downloader_container_ui():
        sel = state.auditor_selected_for_pdf()
        if not sel:
            return ui.div()
        return ui.div(
            ui.div(
                ui.span(f"📄 Dokumen Audit {sel.get('id')} Siap Diunduh:", style="font-weight: 700; font-size: 13px; color: #065F46;"),
                ui.download_button(
                    "btn_dl_audit_pdf_file_hidden",
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px;"), f"DOWNLOAD {str(sel.get('id')).replace('/', '_')}.PDF"),
                    style="background: #10B981; color: white; border: none; padding: 8px 16px; border-radius: 6px; font-weight: 800; font-size: 12px; cursor: pointer;"
                ),
                style="display: flex; justify-content: space-between; align-items: center; width: 100%;"
            ),
            style="background: #D1FAE5; border: 1.5px solid #6EE7B7; border-radius: 8px; padding: 12px 16px; margin-top: 1rem;"
        )

    # PEMBERSIH STATE PDF AUDIT SETELAH DIKLIK
    @reactive.Effect
    @reactive.event(input.btn_clear_audit_pdf_state)
    def _clear_audit_pdf():
        state.auditor_selected_for_pdf.set(None)

    # PEMBERSIH STATE PDF MEMO SETELAH DIKLIK
    @reactive.Effect
    @reactive.event(input.btn_clear_memo_pdf_state)
    def _clear_memo_pdf():
        state.memo_selected_for_pdf.set(None)
# --------------------------------------------------------------------------
    # CONTROLLER AUDITOR (LANGSUNG KETIK DI TABEL - POP-UP HILANG TOTAL)
    # --------------------------------------------------------------------------
    @render.ui
    def auditor_results_container():
        if not state.auditor_processed():
            return ui.div()

        from views import render_auditor_editable_table

        return ui.div(
            ui.hr(style="margin: 1.5rem 0; border-color: #CBD5E0;"),
            ui.h4("📋 RINGKASAN DATA SASARAN AUDIT", style="font-size: 16px; font-weight: 800; color: #1A202C; margin-bottom: 1rem;"),
            
            # Kartu Metrik Live Update
            ui.output_ui("auditor_metrics_cards_ui"),

            # Tabel Detail Yang Bisa Diketik Langsung
            ui.div(
                ui.div(
                    ui.div(
                        ui.h4("Stock Count Sheet (Tabel Hitung Langsung di Web)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 2px 0;"),
                        ui.span(f"Petugas Counter: {state.auditor_counter()} | Masukkan angka fisik langsung pada kotak kuning di bawah.", style="color: #059669; font-weight: 700; font-size: 12px;"),
                    ),
                    ui.download_button(
                        "btn_dl_auditor_pack",
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 8px; font-size: 14px;"), "DOWNLOAD EXCEL COUNT SHEET (.XLSX)"),
                        style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer; box-shadow: 0 4px 12px rgba(16, 185, 129, 0.3);"
                    ),
                    style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem; flex-wrap: wrap; gap: 8px;"
                ),
                render_auditor_editable_table(state._raw_df_auditor_filtered, state.auditor_counter()),
                style="background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0;"
            ),
            style="width: 100%;"
        )

    # Kartu Ringkasan (Terpisah agar tidak membuat tabel refresh saat user mengetik)
    @render.ui
    def auditor_metrics_cards_ui():
        var_col = "#10B981" if state.auditor_total_var() == 0 else "#E53E3E"
        # Format nilai variance ke format Rupiah
        tot_var_rp = f"Rp {state.auditor_total_var():,}" if state.auditor_total_var() >= 0 else f"-Rp {abs(state.auditor_total_var()):,}"
        
        return ui.div(
            dark_metric_box("🏭 TOTAL LOKASI BIN", f"{state.auditor_total_bin():,} BIN", "#3182CE"),
            dark_metric_box("📦 TOTAL SKU HARUS DICEK", f"{state.auditor_total_sku():,} SKU", "#C5A059"),
            dark_metric_box("🔢 TOTAL QTY SYSTEM", f"{state.auditor_total_qty():,} PCS", "#10B981"),
            dark_metric_box("🎯 TOTAL PHYSICAL COUNT", f"{state.auditor_total_phys():,} PCS", "#3182CE"),
            dark_metric_box("⚖️ TOTAL NET VARIANCE VALUE", tot_var_rp, var_col),
            style="display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
        )
    # Handler Saat Angka Diketik Langsung di Baris Tabel
    @reactive.Effect
    @reactive.event(input.auditor_row_inline_update)
    def _on_auditor_inline_update():
        d = input.auditor_row_inline_update() or {}
        idx = d.get("idx", 0)
        phys = d.get("phys", "")
        ver = d.get("ver", "No")
        rem = d.get("rem", "")

        state.update_single_count_row(idx, phys, ver, rem)

    # Handler Download Excel Bawaan
    @render.download(
        filename=lambda: f"EXTERNAL_AUDIT_PACK_{datetime.now().strftime('%d_%m_%Y_%H%M')}.xlsx"
    )
    def btn_dl_auditor_pack():
        meta_dict = {
            "company": input.aud_company() if "aud_company" in input else "PT ZONA KARYA NUSANTARA",
            "branch": input.aud_branch() if "aud_branch" in input else "SZ SURABAYA",
            "date": input.aud_date() if "aud_date" in input else "12 JANUARI 2027",
            "start_time": input.aud_start_time() if "aud_start_time" in input else "08:00",
            "end_time": input.aud_end_time() if "aud_end_time" in input else "17:00",
            "method": input.aud_method() if "aud_method" in input else "Full count (wall-to-wall)",
            "lead": input.aud_lead() if "aud_lead" in input else "",
            "manager": input.aud_manager() if "aud_manager" in input else "",
            "supervisor": input.aud_supervisor() if "aud_supervisor" in input else "",
            "currency": input.aud_currency() if "aud_currency" in input else "IDR",
            "counter_name": state.auditor_counter(),
            "checker_name": input.sign_checker() if "sign_checker" in input else "",
            "finance_manager": input.sign_finance() if "sign_finance" in input else "",
            "audit_firm": input.sign_kap() if "sign_kap" in input else "KAP Independent & Partners",
            "audit_partner": input.sign_partner() if "sign_partner" in input else "",
        }
        content = state.generate_auditor_excel_pack(meta_dict)
        yield content

# ==========================================================================
    # 4. Handler Upload File Excel yang Sudah Diisi (Poin 3)
    @reactive.Effect
    @reactive.event(input.btn_execute_import_count_sheet)
    def _proc_import_count_sheet():
        f = input.upload_filled_count_sheet() if "upload_filled_count_sheet" in input else None
        if not f:
            ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
            ui.notification_show("Pilih file Excel yang telah diisi terlebih dahulu!", type="warning", duration=4)
            return

        succ, msg = state.import_filled_count_sheet(f)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            ui.notification_show(msg, type="message", duration=5)
        else:
            ui.notification_show(msg, type="error", duration=5)

    # 5. Handler Tambah & Hapus Findings Dinamis di Tab 3 (Poin 7)
    @reactive.Effect
    @reactive.event(input.btn_add_obs_finding)
    def _add_obs_finding():
        d = input.btn_add_obs_finding() or {}
        succ, msg = state.add_auditor_finding(d.get("area", ""), d.get("case", ""), d.get("risk", "Medium"), d.get("recom", ""), d.get("status", "Open"))
        if succ:
            ui.notification_show("✅ " + msg, type="message", duration=3)
        else:
            ui.notification_show("⚠️ " + msg, type="warning", duration=4)

    @reactive.Effect
    @reactive.event(input.btn_delete_obs_finding_idx)
    def _del_obs_finding():
        idx = input.btn_delete_obs_finding_idx()
        state.delete_auditor_finding(idx)
        ui.notification_show("🗑️ Temuan berhasil dihapus.", type="message", duration=2)

    @render.ui
    def auditor_findings_table_ui():
        findings = state.auditor_findings_list()
        if not findings:
            return ui.div(
                ui.p("Belum ada temuan pengecualian fisik yang ditambahkan. Gunakan formulir di atas untuk mencatat temuan auditor.", style="color: #718096; font-style: italic; text-align: center; padding: 1.5rem;"),
                style="background: #F8FAFC; border: 1px dashed #CBD5E0; border-radius: 8px;"
            )

        tr_list = []
        for idx, it in enumerate(findings, start=1):
            del_btn = ui.tags.button(
                ui.tags.i(class_="fa-solid fa-trash", style="color: #E53E3E;"),
                onclick=f"Shiny.setInputValue('btn_delete_obs_finding_idx', {idx-1}, {{priority: 'event'}})",
                style="background: transparent; border: none; cursor: pointer; padding: 4px;"
            )
            r_col = "#E53E3E" if it.get('risk') == "High" else ("#DD6B20" if it.get('risk') == "Medium" else "#3182CE")
            tr_list.append(ui.tags.tr(
                ui.tags.td(str(idx), style="text-align: center; font-weight: bold;"),
                ui.tags.td(str(it.get("area", "-"))),
                ui.tags.td(str(it.get("case", "-"))),
                ui.tags.td(str(it.get("risk", "Medium")), style=f"font-weight: 800; color: {r_col}; text-align: center;"),
                ui.tags.td(str(it.get("recom", "-"))),
                ui.tags.td(str(it.get("status", "Open")), style="text-align: center; font-weight: bold;"),
                ui.tags.td(del_btn, style="text-align: center;")
            ))

        headers = ["NO", "AREA", "TEMUAN / CASE", "RISK", "REKOMENDASI", "STATUS", "AKSI"]
        th_list = [ui.tags.th(h, style="text-align: center;" if h in ["NO", "RISK", "STATUS", "AKSI"] else "") for h in headers]

        return ui.div(
            ui.tags.table(
                ui.tags.thead(ui.tags.tr(*th_list)),
                ui.tags.tbody(*tr_list),
                class_="custom-clean-table",
                style="border: 1px solid #CBD5E0; border-radius: 8px; overflow: hidden; width: 100%;"
            ),
            style="width: 100%; overflow-x: auto;"
        )

    # 6. Handler Simpan Sesi Audit Lengkap ke Supabase (Poin 4 & 6)
    @reactive.Effect
    @reactive.event(input.btn_execute_save_audit_supabase)
    def _save_audit_session_supabase():
        meta = input.btn_execute_save_audit_supabase() or {}
        succ, msg = state.save_audit_session_to_supabase(meta)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            state.show_success_modal.set(True)
            ui.update_navs("auditor_navset_tab", selected="5. AUDIT HISTORY & PDF")
            ui.notification_show(msg, type="message", duration=5)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    # 7. Render History di Tab 5 & Download PDF (Poin 5)
    @reactive.Effect
    @reactive.event(input.btn_refresh_audit_history)
    def _refresh_audit_hist():
        state.load_auditor_history()
        ui.notification_show("Data riwayat audit telah dimuat ulang dari Supabase.", type="message", duration=3)

    # --------------------------------------------------------------------------
    # RENDER RIWAYAT AUDIT (KARTU HISTORY DENGAN DIRECT DOWNLOAD PDF)
    # --------------------------------------------------------------------------
    # RENDER KARTU RIWAYAT (HAPUS DOWNLOAD BAR STATIS DARI DALAM KARTU)
    @render.ui
    def auditor_history_cards_ui():
        histories = state.auditor_history_list()
        if not histories:
            return ui.div(
                ui.p("Belum ada riwayat audit tersimpan di database Supabase. Selesaikan sesi audit pada Tab 4 untuk menyimpan dokumen.", style="color: #718096; font-style: italic; text-align: center; padding: 2rem;"),
                style="background: #F8FAFC; border-radius: 10px; border: 1px dashed #CBD5E0;"
            )

        cards = []
        for h in histories:
            h_id = h.get("id", "-")
            dt = h.get("count_date", "-")
            br = h.get("branch", "-")
            lead = h.get("lead_auditor", "-")
            sku_cnt = h.get("total_sku", 0)
            sys_cnt = h.get("total_qty_system", 0)
            phys_cnt = h.get("total_qty_physical", 0)
            var_cnt = h.get("total_variance_qty", 0)
            open_findings = sum(1 for f in h.get("findings", []) if f.get("status") == "Open")
            var_color = "#E53E3E" if var_cnt != 0 else "#10B981"

            cards.append(ui.div(
                ui.div(
                    ui.div(
                        ui.div(
                            ui.span(h_id, style="font-weight: 800; font-size: 15px; color: #1A202C; margin-right: 8px;"),
                            ui.span(f"Tanggal: {dt}", style="background: #EDF2F7; color: #2D3748; font-weight: 700; font-size: 11px; padding: 3px 8px; border-radius: 4px; margin-right: 6px;"),
                            ui.span(f"⚠️ {open_findings} Open Findings", style="background: #FED7D7; color: #9B2C2C; font-weight: 700; font-size: 11px; padding: 3px 8px; border-radius: 4px;") if open_findings > 0 else ui.span("✅ All Closed", style="background: #C6F6D5; color: #22543D; font-weight: 700; font-size: 11px; padding: 3px 8px; border-radius: 4px;"),
                            style="display: flex; align-items: center; margin-bottom: 4px; flex-wrap: wrap; gap: 4px;"
                        ),
                        ui.p(f"Cabang: {br} • Lead Auditor: {lead}", style="margin: 0; font-size: 12px; color: #718096;")
                    ),
                    ui.div(
                        # 1. Tombol Buka Hasil di Web
                        ui.tags.button(
                            ui.tags.i(class_="fa-solid fa-eye", style="margin-right: 6px;"), "BUKA",
                            onclick=f"Shiny.setInputValue('btn_open_audit_detail_modal', '{h_id}', {{priority: 'event'}})",
                            style="background: #3182CE; color: white; border: none; padding: 8px 14px; border-radius: 6px; font-weight: 800; font-size: 12px; cursor: pointer; margin-right: 6px;"
                        ),
                        # 2. Tombol Persiapan PDF
                        ui.tags.button(
                            ui.tags.i(class_="fa-solid fa-file-pdf", style="margin-right: 6px;"), "SIAPKAN PDF",
                            onclick=f"Shiny.setInputValue('btn_prepare_audit_pdf', '{h_id}', {{priority: 'event'}});",
                            style="background: linear-gradient(135deg, #E50914 0%, #B20710 100%); color: white; border: none; padding: 8px 14px; border-radius: 6px; font-weight: 800; font-size: 12px; cursor: pointer; margin-right: 6px;"
                        ),
                        # 3. Tombol Hapus Sesi Audit
                        ui.tags.button(
                            ui.tags.i(class_="fa-solid fa-trash", style="margin-right: 4px;"), "Hapus",
                            onclick=f"Shiny.setInputValue('btn_open_del_audit_modal', '{h_id}', {{priority: 'event'}})",
                            style="background: #FFF5F5; color: #E53E3E; border: 1.5px solid #FEB2B2; padding: 7px 12px; border-radius: 6px; font-weight: 700; font-size: 12px; cursor: pointer;"
                        ),
                        style="display: flex; align-items: center; flex-wrap: wrap; gap: 4px;"
                    ),
                    style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;"
                ),
                ui.div(
                    ui.span(f"📦 Total SKU: {sku_cnt:,} | 💻 Qty System: {sys_cnt:,} | 🎯 Physical Count: {phys_cnt:,} | ", style="font-size: 12px; color: #4A5568;"),
                    ui.span(f"Net Variance: {var_cnt:,} PCS", style=f"font-size: 12px; font-weight: 800; color: {var_color};"),
                    style="border-top: 1px dashed #E2E8F0; padding-top: 8px; margin-top: 8px;"
                ),
                style="background: white; border: 1.5px solid #CBD5E0; border-radius: 10px; padding: 1rem 1.25rem; margin-bottom: 0.85rem;"
            ))

        return ui.div(*cards)

    # --------------------------------------------------------------------------
    # POP-UP DETAIL HASIL AUDIT DI WEB
    # --------------------------------------------------------------------------
    def _render_and_show_detail_modal(a_id):
        target = next((h for h in state.auditor_history_list() if h.get("id") == a_id), None)
        if not target:
            ui.notification_show("Data sesi audit tidak ditemukan!", type="error")
            return

        state.auditor_selected_detail.set(target)

        findings = target.get("findings", [])
        if findings:
            finding_rows = []
            for f_idx, fd in enumerate(findings, start=1):
                cur_stat = fd.get("status", "Open")
                is_closed = (cur_stat == "Closed")
                
                # Desain badge status dengan ID unik agar mudah di-update lewat JS
                stat_badge_id = f"badge_stat_{a_id.replace('/', '_')}_{f_idx-1}"
                stat_badge_html = (
                    f'<span id="{stat_badge_id}" style="background: #C6F6D5; color: #22543D; font-weight: 800; padding: 3px 8px; border-radius: 4px; font-size: 11px;">Closed</span>'
                    if is_closed else 
                    f'<span id="{stat_badge_id}" style="background: #FED7D7; color: #9B2C2C; font-weight: 800; padding: 3px 8px; border-radius: 4px; font-size: 11px;">Open</span>'
                )
                
                btn_id = f"btn_toggle_f_{a_id.replace('/', '_')}_{f_idx-1}"
                
                # Tombol aksi interaktif instan (mengubah UI browser tanpa reload modal)
                btn_action_html = f"""
                    <button id="{btn_id}" onclick="
                        let isCurrentlyClosed = {str(is_closed).lower()};
                        let badge = document.getElementById('{stat_badge_id}');
                        let btn = document.getElementById('{btn_id}');
                        
                        if (!isCurrentlyClosed) {{
                            badge.style.background = '#C6F6D5';
                            badge.style.color = '#22543D';
                            badge.innerText = 'Closed';
                            btn.style.background = '#EDF2F7';
                            btn.style.color = '#4A5568';
                            btn.style.border = '1px solid #CBD5E0';
                            btn.innerHTML = '<i class=\\'fa-solid fa-arrow-rotate-left\\'></i> Buka Kembali';
                        }} else {{
                            badge.style.background = '#FED7D7';
                            badge.style.color = '#9B2C2C';
                            badge.innerText = 'Open';
                            btn.style.background = '#10B981';
                            btn.style.color = '#FFFFFF';
                            btn.style.border = 'none';
                            btn.innerHTML = '<i class=\\'fa-solid fa-check\\'></i> Selesaikan (Close)';
                        }}
                        
                        // Kirim request ke backend Python secara senyap (silent update) tanpa ganggu modal
                        Shiny.setInputValue('btn_toggle_audit_finding_status', {{id: '{a_id}', idx: {f_idx-1}}}, {{priority: 'event'}});
                    " style="background: {'#EDF2F7' if is_closed else '#10B981'}; color: {'#4A5568' if is_closed else '#FFFFFF'}; border: {'1px solid #CBD5E0' if is_closed else 'none'}; padding: {'4px 10px' if is_closed else '5px 12px'}; border-radius: 4px; font-size: 11px; font-weight: 800; cursor: pointer;">
                        <i class="fa-solid {'fa-arrow-rotate-left' if is_closed else 'fa-check'}"></i> {'Buka Kembali' if is_closed else 'Selesaikan (Close)'}
                    </button>
                """

                risk_color = "#E53E3E" if fd.get("risk") == "High" else ("#DD6B20" if fd.get("risk") == "Medium" else "#3182CE")

                finding_rows.append(ui.tags.tr(
                    ui.tags.td(str(f_idx), style="text-align: center; font-weight: bold;"),
                    ui.tags.td(str(fd.get("area", "-"))),
                    ui.tags.td(str(fd.get("case", "-"))),
                    ui.tags.td(str(fd.get("risk", "-")), style=f"font-weight: 800; color: {risk_color}; text-align: center;"),
                    ui.tags.td(str(fd.get("recom", "-"))),
                    ui.tags.td(ui.HTML(stat_badge_html), style="text-align: center;"),
                    ui.tags.td(ui.HTML(btn_action_html), style="text-align: center;")
                ))

            tbl_findings = ui.tags.table(
                ui.tags.thead(ui.tags.tr(
                    ui.tags.th("No", style="text-align: center;"),
                    ui.tags.th("Area"), ui.tags.th("Temuan / Case"),
                    ui.tags.th("Risk", style="text-align: center;"),
                    ui.tags.th("Rekomendasi Auditor"),
                    ui.tags.th("Status", style="text-align: center;"),
                    ui.tags.th("Aksi Tindak Lanjut", style="text-align: center;")
                )),
                ui.tags.tbody(*finding_rows),
                class_="custom-clean-table", style="width: 100%; border: 1px solid #CBD5E0; border-radius: 8px;"
            )
        else:
            tbl_findings = ui.p("Tidak ada temuan pengecualian yang dicatat pada sesi audit ini.", style="color: #718096; font-style: italic; padding: 1rem; text-align: center;")
        # 2. Tabel Item Count Sheet
        items = target.get("items", [])
        if items:
            item_rows = []
            for i_idx, it in enumerate(items[:200], start=1):
                q_sys = safe_int(it.get("Qty System", 0))
                q_phys = safe_int(it.get("Physical Count", 0)) if str(it.get("Physical Count", "")).strip() != "" else "-"
                v_val = it.get("Variance Value", "-")
                v_str = f"Rp {safe_int(v_val):,}" if v_val != "-" and str(v_val).strip() != "" else "-"

                item_rows.append(ui.tags.tr(
                    ui.tags.td(str(i_idx), style="text-align: center;"),
                    ui.tags.td(str(it.get("Bin Location", "-"))),
                    ui.tags.td(str(it.get("SKU", "-")), style="font-weight: 700; color: #2B6CB0;"),
                    ui.tags.td(str(it.get("Description", "-"))),
                    ui.tags.td(str(it.get("UoM (PAIR / PCS)", "PCS")), style="text-align: center;"),
                    ui.tags.td(str(q_sys), style="text-align: right; font-weight: 700;"),
                    ui.tags.td(str(q_phys), style="text-align: right; font-weight: 700; color: #22543D;"),
                    ui.tags.td(v_str, style="text-align: right; font-weight: 800;"),
                    ui.tags.td(str(it.get("Counter", "-")), style="text-align: center;"),
                    ui.tags.td(str(it.get("Auditor Verified", "No")), style="text-align: center;"),
                    ui.tags.td(str(it.get("Remarks", "")))
                ))

            tbl_items = ui.div(
                ui.tags.table(
                    ui.tags.thead(ui.tags.tr(
                        ui.tags.th("No", style="text-align: center;"),
                        ui.tags.th("Bin Location"), ui.tags.th("SKU"), ui.tags.th("Description"),
                        ui.tags.th("UoM", style="text-align: center;"),
                        ui.tags.th("Qty System", style="text-align: right;"),
                        ui.tags.th("Physical Count", style="text-align: right;"),
                        ui.tags.th("Variance Value", style="text-align: right;"),
                        ui.tags.th("Counter", style="text-align: center;"),
                        ui.tags.th("Verified", style="text-align: center;"),
                        ui.tags.th("Remarks")
                    )),
                    ui.tags.tbody(*item_rows),
                    class_="custom-clean-table", style="width: 100%;"
                ),
                style="max-height: 400px; overflow-y: auto; border: 1px solid #CBD5E0; border-radius: 8px;"
            )
        else:
            tbl_items = ui.p("Data count sheet kosong.", style="color: #718096; font-style: italic; padding: 1rem; text-align: center;")

        # 3. Preview Tanda Tangan Digital
        def sign_box(role_title, name_val, img_data):
            img_tag = ui.tags.img(src=img_data, style="max-height: 60px; max-width: 150px; display: block; margin: 4px auto;") if (img_data and len(img_data) > 50) else ui.span("(Belum ada goresan TTD)", style="color: #A0AEC0; font-size: 11px; font-style: italic;")
            return ui.div(
                ui.strong(role_title, style="font-size: 12px; color: #1A202C; display: block; margin-bottom: 2px;"),
                ui.span(name_val if name_val else "-", style="font-size: 12px; color: #4A5568; display: block; margin-bottom: 6px; font-weight: 600;"),
                ui.div(img_tag, style="height: 65px; display: flex; align-items: center; justify-content: center; background: #FFF; border: 1px dashed #CBD5E0; border-radius: 6px;"),
                style="flex: 1; min-width: 170px; background: #F8FAFC; padding: 10px; border-radius: 8px; border: 1px solid #E2E8F0; text-align: center;"
            )

        signatures_ui = ui.div(
            sign_box("Counter", target.get("sign_counter_name"), target.get("sign_counter_img")),
            sign_box("Supervisor", target.get("sign_supervisor_name"), target.get("sign_supervisor_img")),
            sign_box("Ops. Manager", target.get("sign_manager_name"), target.get("sign_manager_img")),
            sign_box("Lead Auditor", target.get("sign_lead_name"), target.get("sign_lead_img")),
            style="display: flex; gap: 10px; flex-wrap: wrap; width: 100%; margin-top: 1rem;"
        )

        modal_body = ui.div(
            ui.div(
                ui.div(
                    ui.span(f"🏢 Perusahaan: {target.get('company')}", style="font-size: 13px; font-weight: 700; color: #1A202C; display: block;"),
                    ui.span(f"🏬 Cabang: {target.get('branch')} | 📅 Tanggal Hitung: {target.get('count_date')} ({target.get('start_time')} - {target.get('end_time')})", style="font-size: 12px; color: #4A5568; display: block; margin-top: 2px;"),
                    ui.span(f"👤 Tim: Lead Auditor: {target.get('lead_auditor')} • Manager: {target.get('manager')} • SPV: {target.get('supervisor')}", style="font-size: 12px; color: #718096; display: block; margin-top: 2px;"),
                ),
                style="background: #EDF2F7; padding: 12px 16px; border-radius: 8px; margin-bottom: 1.25rem;"
            ),
            ui.navset_card_tab(
                ui.nav_panel(
                    "🔍 OBSERVASI & TEMUAN AUDITOR",
                    ui.div(
                        ui.p("Daftar temuan fisik yang dicatat auditor. Klik tombol 'Selesaikan (Close)' jika tindak lanjut sudah rampung:", style="font-size: 12px; color: #718096; margin-bottom: 8px;"),
                        tbl_findings,
                        style="padding: 10px 0;"
                    )
                ),
                ui.nav_panel(
                    "📦 DETAIL STOCK COUNT SHEET",
                    ui.div(
                        ui.p(f"Menampilkan total {len(items):,} item yang diperiksa secara fisik:", style="font-size: 12px; color: #718096; margin-bottom: 8px;"),
                        tbl_items,
                        style="padding: 10px 0;"
                    )
                ),
                ui.nav_panel(
                    "✍️ TANDA TANGAN DIGITAL RESMI",
                    ui.div(
                        ui.p("Tanda tangan para penanggung jawab yang tercatat dalam sistem:", style="font-size: 12px; color: #718096; margin-bottom: 4px;"),
                        signatures_ui,
                        style="padding: 10px 0;"
                    )
                )
            ),
            style="width: 100%;"
        )

        ui.modal_show(ui.modal(
            modal_body,
            title=ui.div(ui.tags.i(class_="fa-solid fa-file-invoice", style="color: #3182CE; margin-right: 8px;"), f"Detail Hasil Audit: {a_id}"),
            size="xl",
            easy_close=True,
            footer=ui.div(
                ui.modal_button("Tutup", class_="btn-page-nav"),
                style="display: flex; justify-content: flex-end;"
            )
        ))

    # --------------------------------------------------------------------------
    # HANDLER BUKA HASIL AUDIT DI WEB (MENYIMPAN STATE DETAIL)
    # --------------------------------------------------------------------------
    @reactive.Effect
    @reactive.event(input.btn_open_audit_detail_modal)
    def _open_audit_detail():
        a_id = input.btn_open_audit_detail_modal()
        target = next((h for h in state.auditor_history_list() if h.get("id") == a_id), None)
        if not target:
            ui.notification_show("Data sesi audit tidak ditemukan!", type="error")
            return
        
        # Set data detail ke state agar UI reaktif merender halaman detail
        state.auditor_selected_detail.set(target)
        # Buka modal menggunakan UI interaktif Shiny yang aman
        from views import show_audit_detail_modal
        show_audit_detail_modal(target)

    # Handler Ubah Status Temuan Audit (Open <-> Closed)
    @reactive.Effect
    @reactive.event(input.btn_toggle_audit_finding_status)
    def _on_toggle_finding():
        data = input.btn_toggle_audit_finding_status() or {}
        a_id = data.get("id")
        idx = data.get("idx")
        
        if a_id is not None and idx is not None:
            succ, msg = state.toggle_audit_finding_status(a_id, int(idx))
            if succ:
                ui.notification_show(f"✅ {msg}", type="message", duration=2)
            else:
                ui.notification_show(f"⚠️ {msg}", type="warning", duration=3)

    # --------------------------------------------------------------------------
    # MODAL & HANDLER HAPUS SESI AUDIT (POIN 2)
    # --------------------------------------------------------------------------
    @reactive.Effect
    @reactive.event(input.btn_open_del_audit_modal)
    def _open_del_audit_modal():
        a_id = input.btn_open_del_audit_modal()
        ui.modal_show(ui.modal(
            ui.div(
                ui.tags.i(class_="fa-solid fa-triangle-exclamation", style="font-size: 40px; color: #E53E3E; margin-bottom: 8px;"),
                ui.h4(f"Hapus Sesi Audit {a_id}?", style="font-weight: 800; color: #1A202C; margin: 0 0 6px 0;"),
                ui.p("Apakah Anda yakin ingin menghapus data audit ini secara permanen dari database Supabase? Data yang dihapus tidak dapat dipulihkan.", style="color: #718096; font-size: 13px; margin: 0;"),
                style="text-align: center; padding: 1rem 0;"
            ),
            title="🗑️ Konfirmasi Hapus Sesi Audit",
            easy_close=True,
            footer=ui.div(
                ui.modal_button("Batal"),
                ui.tags.button(
                    "Ya, Hapus Permanen",
                    onclick=f"Shiny.setInputValue('btn_confirm_del_audit', '{a_id}', {{priority: 'event'}})",
                    style="background: #E53E3E; color: white; border: none; padding: 6px 14px; border-radius: 6px; font-weight: bold; cursor: pointer; margin-left: 8px;"
                ),
                style="display: flex; justify-content: flex-end;"
            )
        ))

    @reactive.Effect
    @reactive.event(input.btn_confirm_del_audit)
    def _confirm_del_audit():
        a_id = input.btn_confirm_del_audit()
        ui.modal_remove()
        succ, msg = state.delete_audit_session(a_id)
        ui.notification_show(f"🗑️ {msg}", type="message", duration=4)

    # SINKRONISASI NAMA COUNTER DARI TAB 1 KE TAB 2
    @reactive.Effect
    @reactive.event(input.change_auditor_counter_name)
    def _update_auditor_counter():
        val = input.change_auditor_counter_name()
        state.update_auditor_counter(val)

    # HANDLER PERSIAPAN DOWNLOAD PDF AUDIT
    @reactive.Effect
    @reactive.event(input.btn_prepare_audit_pdf)
    def _prep_audit_pdf():
        a_id = input.btn_prepare_audit_pdf()
        matches = [h for h in state.auditor_history_list() if h.get("id") == a_id]
        if matches:
            state.auditor_selected_for_pdf.set(matches[0])
            ui.notification_show(f"File PDF untuk {a_id} siap diunduh!", type="message", duration=3)

    @render.download(filename=lambda: f"{str(state.auditor_selected_for_pdf().get('id', 'AUDIT')).replace('/', '_')}.pdf" if state.auditor_selected_for_pdf() else "AUDIT_REPORT.pdf")
    def btn_dl_audit_pdf_file_hidden():
        from config import generate_audit_pack_pdf_bytes
        sel = state.auditor_selected_for_pdf()
        if not sel:
            yield b""
        else:
            yield generate_audit_pack_pdf_bytes(sel)
    
# ==========================================================================
    # WAREHOUSE ACTIVITY MONITOR (LL01) EVENT HANDLERS
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.btn_refresh_ll01)
    def _on_refresh_ll01():
        succ, msg = state.load_ll01_data_from_supabase()
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            ui.notification_show(f"✅ {msg}", type="message", duration=4)
        else:
            ui.notification_show(f"⚠️ {msg}", type="error", duration=5)

    @reactive.Effect
    @reactive.event(input.change_ll01_kategori)
    def _on_change_ll01_kat():
        state.ll01_filter_kategori.set(input.change_ll01_kategori())

    @reactive.Effect
    @reactive.event(input.change_ll01_aging)
    def _on_change_ll01_aging():
        state.ll01_filter_aging.set(input.change_ll01_aging())

    # Download Excel Report
    @render.download(
        filename=lambda: f"LL01_WAREHOUSE_MONITOR_{datetime.now().strftime('%d_%m_%Y_%H%M')}.xlsx"
    )
    def btn_dl_ll01_report():
        buf = io.BytesIO()
        df_export = pd.DataFrame(state.get_filtered_ll01())
        if not df_export.empty:
            cols = [c for c in ['kategori', 'waiting_status', 'article_name', 'qty', 'bin_target', 'pic_name', 'waktu_scan_str', 'durasi_aging', 'll01_status'] if c in df_export.columns]
            df_export = df_export[cols]
        else:
            df_export = pd.DataFrame(columns=["kategori", "article_name", "qty", "bin_target", "durasi_aging", "ll01_status"])

        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df_export.to_excel(writer, sheet_name='LL01_STAGING_MONITOR', index=False)
        buf.seek(0)
        yield buf.getvalue()
        
    @render.ui
    def ll01_last_sync_ui():
        last_ts = state.ll01_last_sync()
        if not last_ts or last_ts == "-":
            return ui.div()
        return ui.span(
            f"Last Update: {last_ts}",
            style="font-size: 11.5px; font-weight: 700; color: #718096;"
        )

    @reactive.Effect
    @reactive.event(input.btn_refresh_ll01_all)
    def refresh_warehouse_monitor():
        state.load_ll01_data_from_supabase()
        state.load_transfer_orders_from_supabase()
        state.load_mass_adjustments_from_supabase()
        state.load_single_adjustments_from_supabase()
        state.load_special_buffer_stock_from_supabase()
        # Modal hijau langsung muncul tanpa tirai gelap di belakangnya
        state.show_success_modal.set(True)
    # ==========================================================================
    # POP-UP DETAIL ITEM TRANSFER (ANTI-CRASH, NATIVE REGEX, DIRECT QUERY)
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.btn_open_tf_items_modal)
    def _open_tf_detail():
        import re
        import traceback

        raw_code = input.btn_open_tf_items_modal()
        tf_code = str(raw_code).strip()

        matched_items = []

        try:
            # 1. TEMBAK LANGSUNG KE SUPABASE DENGAN QUERY RESMI (stf_code=eq.X)
            client = get_supabase()
            tbl = client.table("jezpro_transfer_items").select("*")
            tbl.params.append(f"stf_code=eq.{tf_code}")
            res_items = tbl.execute()

            if res_items and hasattr(res_items, 'data') and res_items.data:
                matched_items = res_items.data
            else:
                # Fallback: jika tidak ketemu di query spesifik, coba cari di state lokal
                matched_items = [it for it in state.ll01_tf_items() if str(it.get("stf_code", "")).strip() == tf_code]

        except Exception as e:
            print(f"⚠️ Kendala load item Supabase: {e}")
            traceback.print_exc()
            matched_items = [it for it in state.ll01_tf_items() if str(it.get("stf_code", "")).strip() == tf_code]

        # 2. SUSUN TABEL RINCIAN ITEM (Menggunakan Regex Bawaan - Tanpa bs4 agar tidak freeze)
        rows = []
        for idx, it in enumerate(matched_items, start=1):
            art_raw = str(it.get("article_name", "-"))
            # Bersihkan tag HTML menggunakan regex standar bawaan Python (super aman)
            art_clean = re.sub(r'<[^>]+>', ' ', art_raw)
            art_clean = re.sub(r'\s+', ' ', art_clean).strip()

            bin_asal = re.sub(r'<[^>]+>', '', str(it.get("bin_asal", "-"))).strip()
            start_st = re.sub(r'<[^>]+>', '', str(it.get("start_store", "-"))).strip()
            end_st = re.sub(r'<[^>]+>', '', str(it.get("end_store", "-"))).strip()
            qty_tf = it.get('qty_tf', 1)
            qty_bin = it.get('qty_in_bin', 0)

            rows.append(ui.tags.tr(
                ui.tags.td(str(idx), style="text-align: center; font-weight: bold;"),
                ui.tags.td(art_clean, style="font-weight: 700; color: #1A202C; max-width: 320px; white-space: normal;"),
                ui.tags.td(ui.tags.code(bin_asal, style="font-weight: bold; color: #2B6CB0;")),
                ui.tags.td(f"{qty_tf} Pcs", style="text-align: center; font-weight: 800; color: #E50914;"),
                ui.tags.td(f"{qty_bin} Pcs", style="text-align: center; color: #718096;"),
                ui.tags.td(f"{start_st} ➔ {end_st}", style="font-size: 12px;")
            ))

        # 3. TAMPILKAN MODAL SECARA AMAN
        try:
            ui.modal_show(ui.modal(
                ui.div(
                    ui.h4(f"📋 Rincian Item Barang: {tf_code}", style="font-weight: 800; color: #1A202C; margin-bottom: 4px; font-size: 15px;"),
                    ui.p(f"Ditemukan total {len(matched_items)} item barang pada dokumen transfer ini.", style="color: #718096; font-size: 12px; margin-bottom: 12px;"),
                    ui.tags.table(
                        ui.tags.thead(ui.tags.tr(
                            ui.tags.th("NO", style="text-align: center;"),
                            ui.tags.th("NAMA ARTIKEL / DESKRIPSI"),
                            ui.tags.th("BIN ASAL"),
                            ui.tags.th("QTY TF", style="text-align: center;"),
                            ui.tags.th("STOK BIN", style="text-align: center;"),
                            ui.tags.th("RUTE STORE")
                        )),
                        ui.tags.tbody(*rows) if rows else ui.tags.tr(
                            ui.tags.td("Rincian barang kosong pada dokumen transfer ini.", colspan=6, style="text-align: center; padding: 1.5rem; color: #718096; font-style: italic;")
                        ),
                        class_="custom-clean-table", style="width: 100%; border: 1px solid #CBD5E0; border-radius: 8px;"
                    ),
                    style="max-height: 480px; overflow-y: auto; padding: 0.5rem 0;"
                ),
                title=f"🚚 Transfer Order Detail: {tf_code}",
                size="l",
                easy_close=True,
                footer=ui.modal_button("Tutup", class_="btn-page-nav")
            ))
        except Exception as err_modal:
            print("Gagal render modal:", err_modal)
            ui.notification_show(f"Gagal menampilkan pop-up: {err_modal}", type="error")
            # Pop-Up Modal Detail Item Multiple Adjustment (Anti-Freeze & Bebas Limit)

    # ==========================================================================
    # POP-UP MODAL DETAIL ITEM MULTIPLE ADJUSTMENT (FIXED QUERY & AMAN DARI BLOKIR)
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.btn_open_ma_items_modal)
    def _open_ma_detail():
        import re
        import traceback

        raw_id = input.btn_open_ma_items_modal()
        ma_id = safe_int(raw_id) if raw_id else 0

        matched_items = []
        try:
            client = get_supabase()
            if client and ma_id > 0:
                # 🌟 SINTAKS RESMI SUPABASE PYTHON (.eq dan .limit)
                res_items = client.table("jezpro_adjustment_items") \
                                  .select("*") \
                                  .eq("ma_id", ma_id) \
                                  .limit(1000) \
                                  .execute()
                if res_items and hasattr(res_items, 'data') and res_items.data:
                    matched_items = res_items.data
        except Exception as e:
            print(f"⚠️ Gagal ambil item MADJ #{ma_id} dari Supabase:", e)
            traceback.print_exc()

        rows = []
        for idx, it in enumerate(matched_items, start=1):
            diff = safe_int(it.get('diff_qty', 0))
            diff_col = "#10B981" if diff > 0 else "#E53E3E"
            rows.append(ui.tags.tr(
                ui.tags.td(str(idx), style="text-align: center; font-weight: bold;"),
                ui.tags.td(ui.tags.code(str(it.get("bin_code", "-")), style="font-weight: bold; color: #2B6CB0;")),
                ui.tags.td(str(it.get("barcode_sku", "-")), style="font-weight: 700;"),
                ui.tags.td(str(it.get("article_name", "-")), style="max-width: 250px; white-space: normal; font-size: 12px;"),
                ui.tags.td(f"{it.get('color', '-')} / {it.get('size_variant', '-')}", style="text-align: center; font-size: 12px;"),
                ui.tags.td(str(safe_int(it.get("qty_system", 0))), style="text-align: right;"),
                ui.tags.td(str(safe_int(it.get("qty_so", 0))), style="text-align: right; font-weight: 700;"),
                ui.tags.td(f"{diff:+d}", style=f"text-align: right; font-weight: 800; color: {diff_col};")
            ))

        # Bungkus tabel dengan tbody yang benar (mencegah HTML parser error)
        tbody_content = ui.tags.tbody(*rows) if rows else ui.tags.tbody(
            ui.tags.tr(
                ui.tags.td("Rincian barang adjustment kosong atau tidak ditemukan pada dokumen ini.", colspan="8", style="text-align: center; padding: 1.5rem; color: #718096; font-style: italic;")
            )
        )

        ui.modal_show(ui.modal(
            ui.div(
                ui.div(
                    ui.h4(f"📋 Rincian Item Multiple Adjustment: ID #{ma_id}", style="font-weight: 800; color: #1A202C; margin-bottom: 4px; font-size: 15px;"),
                    ui.p(f"Ditemukan total {len(matched_items):,} baris barang pada dokumen adjustment ini.", style="color: #718096; font-size: 12px; margin: 0;"),
                    style="margin-bottom: 12px;"
                ),
                ui.div(
                    ui.tags.table(
                        ui.tags.thead(ui.tags.tr(
                            ui.tags.th("NO", style="text-align: center;"),
                            ui.tags.th("BIN"),
                            ui.tags.th("SKU"),
                            ui.tags.th("NAMA ARTIKEL"),
                            ui.tags.th("WARNA / SIZE", style="text-align: center;"),
                            ui.tags.th("QTY SYS", style="text-align: right;"),
                            ui.tags.th("QTY SO", style="text-align: right;"),
                            ui.tags.th("SELISIH", style="text-align: right;")
                        )),
                        tbody_content,
                        class_="custom-clean-table", style="width: 100%; border: 1px solid #CBD5E0; border-radius: 8px;"
                    ),
                    style="max-height: 480px; overflow-y: auto;"
                ),
                style="padding: 0.5rem 0;"
            ),
            title=f"⚖️ Detail Dokumen Adjustment #{ma_id}",
            size="l",
            easy_close=True,
            footer=ui.modal_button("Tutup", class_="btn-page-nav")
        ))
    @reactive.Effect
    @reactive.event(input.change_ll01_stock_branch)
    def _on_change_ll01_stk_br():
        state.ll01_stock_filter_branch.set(input.change_ll01_stock_branch())

    @reactive.Effect
    @reactive.event(input.change_ll01_stock_type)
    def _on_change_ll01_stk_tp():
        state.ll01_stock_filter_type.set(input.change_ll01_stock_type())

    @render.download(
        filename=lambda: f"STOK_BUFFER_TRANSIT_{datetime.now().strftime('%d_%m_%Y_%H%M')}.xlsx"
    )
    def btn_dl_ll01_transit_stock():
        buf = io.BytesIO()
        df_export = pd.DataFrame(state.get_filtered_ll01_special_stock())
        if not df_export.empty:
            cols = [c for c in ['branch', 'tipe_bin', 'bin', 'sku', 'item_name', 'brand', 'variant', 'sub_kategori', 'qty'] if c in df_export.columns]
            df_export = df_export[cols]
        else:
            df_export = pd.DataFrame(columns=["branch", "tipe_bin", "bin", "sku", "item_name", "brand", "variant", "sub_kategori", "qty"])

        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df_export.to_excel(writer, sheet_name='BUFFER_TRANSIT_STOCK', index=False)
        buf.seek(0)
        yield buf.getvalue()

    @reactive.Effect
    @reactive.event(input.change_ll01_single_branch)
    def _on_change_ll01_sa_br():
        state.ll01_single_adj_filter_branch.set(input.change_ll01_single_branch())

    @reactive.Effect
    @reactive.event(input.change_ll01_single_status)
    def _on_change_ll01_sa_st():
        state.ll01_single_adj_filter_status.set(input.change_ll01_single_status())

    @render.download(
        filename=lambda: f"SINGLE_ADJUSTMENT_{datetime.now().strftime('%d_%m_%Y_%H%M')}.xlsx"
    )
    def btn_dl_ll01_single_adj():
        buf = io.BytesIO()
        df_export = pd.DataFrame(state.get_filtered_single_adj_data())
        if not df_export.empty:
            cols = [c for c in ['ba_code', 'store_name', 'bin_code', 'barcode_sku', 'article_name', 'brand', 'size_variant', 'old_qty', 'new_qty', 'adjust_qty', 'cogs', 'status', 'note', 'creator', 'updated_at'] if c in df_export.columns]
            df_export = df_export[cols]
        else:
            df_export = pd.DataFrame(columns=["ba_code", "store_name", "bin_code", "barcode_sku", "article_name", "brand", "size_variant", "old_qty", "new_qty", "adjust_qty", "cogs", "status", "note", "creator", "updated_at"])

        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df_export.to_excel(writer, sheet_name='SINGLE_ADJUSTMENT', index=False)
        buf.seek(0)
        yield buf.getvalue()

# ==========================================================================
    # EVENT HANDLER UNTUK GLOBAL FILTER WAREHOUSE ACTIVITY MONITOR
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.change_ll01_global_store)
    def _on_change_ll01_global_store():
        state.ll01_global_store.set(input.change_ll01_global_store())

    @reactive.Effect
    @reactive.event(input.change_ll01_global_dates)
    def _on_change_ll01_global_dates():
        data = input.change_ll01_global_dates() or {}
        state.ll01_global_tgl_start.set(data.get("start", ""))
        state.ll01_global_tgl_end.set(data.get("end", ""))

    @reactive.Effect
    @reactive.event(input.change_ll01_global_note)
    def _on_change_ll01_global_note():
        state.ll01_global_note.set(input.change_ll01_global_note())

    
# ==========================================================================
    # WAREHOUSE COMPLIANCE AUDIT CONTROLLERS & EVENT HANDLERS
    # ==========================================================================

    # 1. Update Hasil Item Checklist Live
# ==========================================================================
    # WAREHOUSE COMPLIANCE AUDIT: RENDER CHECKLIST TERISOLASI (ANTI-LONCAT)
    # ==========================================================================
# ==========================================================================
    # WAREHOUSE COMPLIANCE AUDIT - TABEL CHECKLIST (LIVE UPDATE SKOR & POIN)
    # ==========================================================================
    @render.ui
    def comp_checklist_container_ui():
        checklist_items = state.comp_audit_checklist()
        if not checklist_items:
            return ui.p("Data checklist kosong.", style="color: #718096; font-style: italic; padding: 1rem;")

        # Header persis foto screenshot Anda
        headers_chk = ["Area Audit", "ID", "Kriteria Audit", "Bobot", "Hasil Pemeriksaan", "Skor", "Poin Diraih", "Catatan / Bukti"]
        th_cells = [ui.tags.th(h, style="text-align: center;" if h in ["ID", "Bobot", "Hasil Pemeriksaan", "Skor", "Poin Diraih"] else "") for h in headers_chk]

        tr_chk_rows = []
        for idx, it in enumerate(checklist_items):
            cur_hasil = str(it.get("hasil", "Sesuai"))
            b = float(it.get("bobot", 1))
            catatan = str(it.get("catatan", ""))
            
            # Hitung nilai awal
            if cur_hasil == "Sesuai": skor_str, diraih = "100%", f"{b:.1f}"
            elif "Minor" in cur_hasil: skor_str, diraih = "50%", f"{(b * 0.5):.1f}"
            elif "Mayor" in cur_hasil: skor_str, diraih = "0%", "0.0"
            else: skor_str, diraih = "-", "-"

            # Dropdown kotak kuning Excel persis foto
            select_hasil = ui.tags.select(
                ui.tags.option("Sesuai", value="Sesuai", selected=(cur_hasil == "Sesuai")),
                ui.tags.option("NC Minor", value="NC Minor", selected=("Minor" in cur_hasil)),
                ui.tags.option("NC Mayor", value="NC Mayor", selected=("Mayor" in cur_hasil)),
                ui.tags.option("N/A", value="N/A", selected=(cur_hasil == "N/A")),
                id=f"chk_hasil_{idx}",
                onchange=f"window.updateCompRow({idx}, {b})",
                style="padding: 4px 8px; border-radius: 6px; font-weight: 800; font-size: 12px; cursor: pointer; border: 1.5px solid #CBD5E0;"
            )

            input_cat = ui.tags.input(
                id=f"chk_cat_{idx}", 
                type="text", 
                value=catatan, 
                placeholder="Catatan temuan...",
                onchange=f"window.updateCompRow({idx}, {b})",
                style="width: 100%; min-width: 180px; padding: 4px 8px; font-size: 12px; border: 1px solid #CBD5E0; border-radius: 6px;"
            )

            bobot_color = "#E53E3E" if b == 3 else ("#DD6B20" if b == 2 else "#4A5568")

            tr_chk_rows.append(ui.tags.tr(
                ui.tags.td(str(it.get("area")), style="font-weight: 600; font-size: 12px;"),
                ui.tags.td(ui.tags.code(str(it.get("id")), style="font-weight: bold; color: #2B6CB0;"), style="text-align: center;"),
                ui.tags.td(str(it.get("kriteria")), style="max-width: 320px; white-space: normal; font-size: 12.5px;"),
                ui.tags.td(f"{int(b)}", style=f"text-align: center; font-weight: 800; color: {bobot_color};"),
                ui.tags.td(select_hasil, style="text-align: center; background: #FEFCBF;"),
                # 👇 ID INI YANG MEMBUAT SKOR DAN POIN DIRAIS LANGSUNG BERUBAH DI SCREENSHOT
                ui.tags.td(skor_str, id=f"chk_skor_cell_{idx}", style="text-align: center; font-weight: 700;"),
                ui.tags.td(diraih, id=f"chk_diraih_cell_{idx}", style="text-align: right; font-weight: 800; color: #2B6CB0;"),
                ui.tags.td(input_cat)
            ))

        return ui.div(
            ui.tags.table(
                ui.tags.thead(ui.tags.tr(*th_cells)),
                ui.tags.tbody(*tr_chk_rows),
                class_="custom-clean-table", 
                style="width: 100%; border: 1px solid #CBD5E0; border-radius: 8px;"
            ),
            # Skrip otomatis: mengubah angka seketika & kirim ke Python di background
            ui.tags.script("""
                window.updateCompRow = function(idx, bobotVal) {
                    let selectEl = document.getElementById('chk_hasil_' + idx);
                    let catEl = document.getElementById('chk_cat_' + idx);
                    let skorEl = document.getElementById('chk_skor_cell_' + idx);
                    let diraihEl = document.getElementById('chk_diraih_cell_' + idx);

                    let val = selectEl ? selectEl.value : 'Sesuai';
                    let cat = catEl ? catEl.value : '';
                    let b = parseFloat(bobotVal) || 1.0;

                    // 1. Langsung ubah teks Skor dan Poin Diraih di layar (0 detik)
                    if (skorEl && diraihEl) {
                        if (val === 'Sesuai') {
                            skorEl.innerText = '100%';
                            diraihEl.innerText = b.toFixed(1);
                        } else if (val.includes('Minor')) {
                            skorEl.innerText = '50%';
                            diraihEl.innerText = (b * 0.5).toFixed(1);
                        } else if (val.includes('Mayor')) {
                            skorEl.innerText = '0%';
                            diraihEl.innerText = '0.0';
                        } else {
                            skorEl.innerText = '-';
                            diraihEl.innerText = '-';
                        }
                    }

                    // 2. Simpan nilai ke Python Shiny secara senyap
                    if (window.Shiny && window.Shiny.setInputValue) {
                        Shiny.setInputValue('comp_item_changed', {idx: idx, hasil: val, cat: cat}, {priority: 'event'});
                    }
                };
            """),
            style="overflow-x: auto; width: 100%; background: white; margin-bottom: 1rem;"
        )
    
    @reactive.Effect
    @reactive.event(input.comp_item_changed)
    def _on_comp_item_changed():
        d = input.comp_item_changed() or {}
        idx = d.get("idx", 0)
        hasil = d.get("hasil", "Sesuai")
        cat = d.get("cat", "")
        # Gunakan isolate agar tidak memicu render ulang halaman utama
        with reactive.isolate():
            state.update_compliance_item(idx, hasil, cat)

    # 2. Reset Default Items
    @reactive.Effect
    @reactive.event(input.btn_reset_comp_checklist)
    def _on_reset_comp():
        state.reset_compliance_checklist_defaults()
        ui.notification_show("Daftar periksa dikembalikan ke 27 butir standar WH-AUD-001.", type="message", duration=3)

    # 3. Tambah & Hapus CAPA
    @reactive.Effect
    @reactive.event(input.btn_add_comp_capa)
    def _on_add_comp_capa():
        d = input.btn_add_comp_capa() or {}
        succ, msg = state.add_compliance_capa(
            d.get("id_audit", "RCV-01"),
            d.get("uraian", ""),
            d.get("tingkat", "NC Minor"),
            d.get("akar", ""),
            d.get("tindakan", ""),
            d.get("pic", ""),
            d.get("due", "")
        )
        if succ:
            ui.notification_show(f"✅ {msg}", type="message", duration=3)
        else:
            ui.notification_show(f"⚠️ {msg}", type="warning", duration=4)

    @reactive.Effect
    @reactive.event(input.btn_delete_comp_capa)
    def _on_del_comp_capa():
        idx = input.btn_delete_comp_capa()
        state.delete_compliance_capa(idx)
        ui.notification_show("🗑️ Temuan CAPA berhasil dihapus.", type="message", duration=2)

    @reactive.Effect
    @reactive.event(input.btn_toggle_comp_capa)
    def _on_toggle_comp_capa():
        idx = input.btn_toggle_comp_capa()
        succ, msg = state.toggle_compliance_capa_status(idx)
        if succ:
            ui.notification_show(msg, type="message", duration=2)

    # 4. Simpan ke Supabase
    @reactive.Effect
    @reactive.event(input.btn_save_comp_audit_supabase)
    def _on_save_comp_supabase():
        meta = input.btn_save_comp_audit_supabase() or {}
        succ, msg = state.save_compliance_session_to_supabase(meta)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            state.show_success_modal.set(True)
            ui.update_navs("comp_audit_navset_tab", selected="📂 5. RIWAYAT & ARSIP")
            ui.notification_show(msg, type="message", duration=5)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    # 5. Download Excel WH-AUD-001
    @render.download(
        filename=lambda: f"WH_AUD_001_COMPLIANCE_{datetime.now().strftime('%d_%m_%Y_%H%M')}.xlsx"
    )
    def btn_dl_comp_excel():
        meta_dict = {
            "branch": input.comp_branch() if "comp_branch" in input else "Surabaya",
            "address": input.comp_address() if "comp_address" in input else "-",
            "lead": input.comp_lead() if "comp_lead" in input else "",
            "auditee": input.comp_auditee() if "comp_auditee" in input else "",
            "date": input.comp_date() if "comp_date" in input else datetime.now().strftime("%Y-%m-%d"),
            "type": input.comp_type() if "comp_type" in input else "Internal",
            "scope": input.comp_scope() if "comp_scope" in input else "Gudang Pusat (DC)",
            "doc_no": input.comp_doc_no() if "comp_doc_no" in input else "WH-AUD-001",
            "trading_period": input.comp_trading() if "comp_trading" in input else "Reguler"
        }
        content = state.generate_compliance_excel_pack(meta_dict)
        yield content

    # 6. Impor Excel Terisi
    @reactive.Effect
    @reactive.event(input.btn_import_comp_excel)
    def _on_import_comp_excel():
        f = input.upload_filled_comp_excel() if "upload_filled_comp_excel" in input else None
        if not f:
            ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
            ui.notification_show("Pilih file Excel WH-AUD-001 terlebih dahulu!", type="warning", duration=4)
            return

        succ, msg = state.import_filled_compliance_excel(f)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            ui.notification_show(msg, type="message", duration=4)
        else:
            ui.notification_show(msg, type="error", duration=4)

    # 7. Refresh & Hapus History
    @reactive.Effect
    @reactive.event(input.btn_refresh_comp_history)
    def _on_refresh_comp_hist():
        state.load_compliance_history()
        ui.notification_show("Riwayat audit kepatuhan telah dimuat ulang.", type="message", duration=2)

    @reactive.Effect
    @reactive.event(input.btn_delete_comp_history)
    def _on_del_comp_hist():
        a_id = input.btn_delete_comp_history()
        succ, msg = state.delete_compliance_session(a_id)
        ui.notification_show(f"🗑️ {msg}", type="message", duration=3)

    # ==========================================================================
    # 1. RENDER TABEL LOG TEMUAN & CAPA DI TAB 3 (AGAR MUNCUL SAAT DIKLIK TAMBAH)
    # ==========================================================================
    @render.ui
    def comp_capa_table_ui():
        capa_list = state.comp_audit_capa_list()
        if not capa_list:
            return ui.div(
                ui.p("Belum ada temuan ketidaksesuaian (CAPA) yang dicatat.", style="color: #718096; font-style: italic; text-align: center; padding: 1.5rem;"),
                style="background: #F8FAFC; border: 1px dashed #CBD5E0; border-radius: 8px;"
            )

        tr_capa = []
        for idx_cp, cp in enumerate(capa_list):
            c_status = cp.get("status", "Terbuka")
            is_done = (c_status == "Selesai")
            
            badge_stat = (
                ui.span("Selesai", style="background: #C6F6D5; color: #22543D; font-weight: 800; padding: 3px 8px; border-radius: 4px; font-size: 11px;")
                if is_done else 
                ui.span(c_status, style="background: #FED7D7; color: #9B2C2C; font-weight: 800; padding: 3px 8px; border-radius: 4px; font-size: 11px;")
            )

            btn_toggle = ui.tags.button(
                "Buka" if is_done else "Selesaikan",
                onclick=f"Shiny.setInputValue('btn_toggle_comp_capa', {idx_cp}, {{priority: 'event'}})",
                style="background: #EDF2F7; border: 1px solid #CBD5E0; font-size: 11px; padding: 3px 8px; border-radius: 4px; cursor: pointer; margin-right: 4px; font-weight: 600;"
            )
            btn_del = ui.tags.button(
                ui.tags.i(class_="fa-solid fa-trash", style="color: #E53E3E;"),
                onclick=f"Shiny.setInputValue('btn_delete_comp_capa', {idx_cp}, {{priority: 'event'}})",
                style="background: transparent; border: none; cursor: pointer; padding: 4px;"
            )

            tr_capa.append(ui.tags.tr(
                ui.tags.td(str(cp.get("id")), style="font-weight: bold; text-align: center;"),
                ui.tags.td(str(cp.get("tanggal"))),
                ui.tags.td(ui.tags.code(str(cp.get("id_audit")), style="color: #2B6CB0; font-weight: bold;")),
                ui.tags.td(str(cp.get("area"))),
                ui.tags.td(str(cp.get("uraian")), style="max-width: 250px; white-space: normal;"),
                ui.tags.td(str(cp.get("tingkat")), style="font-weight: 700; text-align: center;"),
                ui.tags.td(str(cp.get("akar"))),
                ui.tags.td(str(cp.get("tindakan"))),
                ui.tags.td(str(cp.get("pic"))),
                ui.tags.td(str(cp.get("due_date"))),
                ui.tags.td(badge_stat, style="text-align: center;"),
                ui.tags.td(ui.div(btn_toggle, btn_del, style="display: flex; align-items: center; justify-content: center;"))
            ))

        headers_capa = ["ID", "Tanggal", "Butir", "Area", "Uraian Temuan", "Tingkat", "Akar Masalah", "Tindakan CAPA", "PIC", "Batas Waktu", "Status", "Aksi"]
        th_list = [ui.tags.th(h, style="text-align: center;" if h in ["ID", "Tingkat", "Status", "Aksi"] else "") for h in headers_capa]

        return ui.div(
            ui.tags.table(
                ui.tags.thead(ui.tags.tr(*th_list)),
                ui.tags.tbody(*tr_capa),
                class_="custom-clean-table", style="width: 100%; border: 1px solid #CBD5E0; border-radius: 8px;"
            ),
            style="overflow-x: auto; background: white; margin-top: 1rem;"
        )

    # ==========================================================================
    # 2. RENDER KARTU RIWAYAT DI TAB 5 (DITAMPILKAN DARI SUPABASE)
    # ==========================================================================
    @render.ui
    def comp_history_cards_ui():
        histories = state.comp_audit_history_list()
        if not histories:
            return ui.div(
                ui.p("Belum ada riwayat audit kepatuhan yang tersimpan di Supabase.", style="color: #718096; font-style: italic; text-align: center; padding: 2rem;"),
                style="background: #F8FAFC; border: 1px dashed #CBD5E0; border-radius: 8px; margin-top: 1rem;"
            )

        h_cards = []
        for h in histories:
            h_id = h.get("id", "-")
            dt = str(h.get("audit_date", "-"))
            br = h.get("branch", "-")
            pct_val = h.get("score_pct", 0.0)
            grade_val = h.get("grade", "-")
            passed_val = h.get("passed", False)

            pass_badge = (
                ui.span("LULUS AUDIT", style="background: #C6F6D5; color: #22543D; font-weight: 800; padding: 3px 8px; border-radius: 4px; font-size: 11px;")
                if passed_val else 
                ui.span("BELUM LULUS", style="background: #FED7D7; color: #9B2C2C; font-weight: 800; padding: 3px 8px; border-radius: 4px; font-size: 11px;")
            )

            h_cards.append(ui.div(
                ui.div(
                    ui.div(
                        ui.div(
                            ui.span(h_id, style="font-weight: 800; font-size: 15px; color: #1A202C; margin-right: 8px;"),
                            ui.span(f"Tanggal: {dt}", style="background: #EDF2F7; color: #2D3748; font-weight: 700; font-size: 11px; padding: 3px 8px; border-radius: 4px; margin-right: 6px;"),
                            pass_badge,
                            style="display: flex; align-items: center; margin-bottom: 4px; flex-wrap: wrap; gap: 4px;"
                        ),
                        ui.p(f"Cabang: {br} • Skor: {pct_val}% ({grade_val}) • Lead Auditor: {h.get('lead_auditor', '-')}", style="margin: 0; font-size: 12px; color: #718096;")
                    ),
                    ui.div(
                        ui.tags.button(
                            ui.tags.i(class_="fa-solid fa-trash", style="margin-right: 4px;"), "Hapus",
                            onclick=f"Shiny.setInputValue('btn_delete_comp_history', '{h_id}', {{priority: 'event'}})",
                            style="background: #FFF5F5; color: #E53E3E; border: 1.5px solid #FEB2B2; padding: 6px 12px; border-radius: 6px; font-weight: 700; font-size: 12px; cursor: pointer;"
                        ),
                        style="display: flex; align-items: center;"
                    ),
                    style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px;"
                ),
                style="background: white; border: 1.5px solid #CBD5E0; border-radius: 10px; padding: 1rem 1.25rem; margin-bottom: 0.85rem;"
            ))

        return ui.div(
            ui.div(
                ui.div(
                    ui.h4("📂 Riwayat Laporan Audit Kepatuhan (Supabase)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 4px 0;"),
                    ui.p("Seluruh hasil kepatuhan gudang tersimpan otomatis dan dapat ditinjau kapan saja.", style="color: #718096; font-size: 13px; margin: 0;"),
                ),
                ui.tags.button(
                    ui.tags.i(class_="fa-solid fa-arrows-rotate", style="margin-right: 6px;"), "Refresh History",
                    onclick="Shiny.setInputValue('btn_refresh_comp_history', Math.random(), {priority: 'event'})",
                    style="background: #EDF2F7; color: #2D3748; border: 1.5px solid #CBD5E0; padding: 6px 14px; border-radius: 6px; font-weight: 700; font-size: 12px; cursor: pointer;"
                ),
                style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1.25rem; flex-wrap: wrap; gap: 8px;"
            ),
            *h_cards,
            style="margin-top: 1rem;"
        )

    # ==========================================================================
    # MEMO PENGAJUAN: DIRECT SCRAPING & 2 MODEL PDF (TANPA APPROVAL)
    # ==========================================================================

    @reactive.Effect
    def _auto_scrape_markom_timer():
        reactive.invalidate_later(900)  # 15 menit
        with reactive.isolate():
            if state.logged_in():
                # Jalankan sync secara aman di loop Shiny tanpa membuat thread liar
                try:
                    state.load_memo_data()
                except Exception as e:
                    print("Auto refresh memo error:", e)

    # 2. TRIGGER MANUAL SYNC DARI TOMBOL TAB 1
    @reactive.Effect
    @reactive.event(input.btn_trigger_sync_markom_event)
    def _manual_sync_markom_event():
        succ, msg = state.sync_markom_event_requests(silent=False)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            state.show_success_modal.set(True)
            ui.notification_show(f"✅ {msg}", type="message", duration=4)
        else:
            ui.notification_show(f"ℹ️ {msg}", type="warning", duration=4)

# ==========================================================================
    # 1. TAB 1: DETAIL SCRAPING (FAST PAGINATION 10 DATA + DOWNLOAD EXCEL)
    # ==========================================================================
    @render.ui
    def memo_scraped_items_detail_table_ui():
        items = state.memo_scraped_event_items()
        if not items:
            return ui.div(
                ui.p("Belum ada data permintaan barang aktif (Note: 'EVENT', 'HADIAH', atau 'GIFT').", style="color: #718096; font-style: italic; text-align: center; padding: 2rem;"),
                style="background: white; border-radius: 10px; border: 1px dashed #CBD5E0;"
            )

        # Urutkan berdasarkan waktu lengkap (terbaru di paling atas)
        def parse_full_dt(it):
            try:
                return pd.to_datetime(it.get("tanggal", ""))
            except Exception:
                return pd.Timestamp.min

        items_sorted = sorted(items, key=parse_full_dt, reverse=True)

        headers = ["NO", "UNIQUE ID", "WAKTU REQ", "PIC", "KETERANGAN", "BIN PICK", "SKU", "NAMA ARTIKEL", "QTY", "HARGA BELI", "SUBTOTAL"]
        rows = []
        tot_qty = 0
        tot_nominal = 0

        for idx, it in enumerate(items_sorted, start=1):
            q = safe_int(it.get("qty", 1), 1)
            cogs = safe_int(it.get("cogs", 0), 0)
            subtot = safe_int(it.get("subtotal", 0), 0)
            if subtot == 0 and cogs > 0:
                subtot = q * cogs

            tot_qty += q
            tot_nominal += subtot

            rows.append([
                str(idx),
                str(it.get("id", "-")),
                str(it.get("tanggal", "-")),
                str(it.get("pic", "-")),
                str(it.get("keterangan", "-")),
                str(it.get("bin", "-")),
                str(it.get("sku", "-")),
                str(it.get("item_name", "-")),
                str(q),
                f"Rp {cogs:,}",
                f"Rp {subtot:,}"
            ])

        return ui.div(
            ui.div(
                dark_metric_box("📦 TOTAL BARIS EVENT", f"{len(items_sorted):,} ITEM", "#3182CE"),
                dark_metric_box("🔢 TOTAL QTY BARANG", f"{tot_qty:,} PCS", "#C5A059"),
                dark_metric_box("💰 TOTAL VALUASI HARGA BELI", f"Rp {tot_nominal:,}", "#10B981"),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
            ),
            ui.div(
                ui.div(
                    ui.h4("📋 Daftar Rincian Barang Markom", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0;"),
                    ui.download_button(
                        "btn_dl_memo_scraped_excel",
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px; font-size: 13px;"), "DOWNLOAD EXCEL (.XLSX)"),
                        style="background: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 7px 14px; cursor: pointer; font-size: 12px;"
                    ),
                    style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem; flex-wrap: wrap; gap: 8px;"
                ),
                render_clean_table(headers, rows, "tbl_memo_scraped_fast"),
                style="background: white; border-radius: 12px; border: 1px solid #E2E8F0; padding: 1.25rem;"
            )
        )

    @render.download(
        filename=lambda: f"DETAIL_SCRAPING_MARKOM_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    )
    def btn_dl_memo_scraped_excel():
        items = state.memo_scraped_event_items()
        buf = io.BytesIO()
        df_dl = pd.DataFrame(items)
        if not df_dl.empty:
            cols_map = {
                "id": "UNIQUE ID", "tanggal": "TANGGAL", "pic": "PIC", "keterangan": "KETERANGAN",
                "bin": "BIN PICK", "sku": "SKU", "item_name": "NAMA ARTIKEL", "qty": "QTY",
                "cogs": "HARGA BELI", "subtotal": "SUBTOTAL"
            }
            df_dl = df_dl.rename(columns=cols_map)
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            df_dl.to_excel(writer, sheet_name='SCRAPING_MARKOM', index=False)
        buf.seek(0)
        yield buf.getvalue()

    # ==========================================================================
    # 2. FILTER TANGGAL MEMO
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.change_memo_filter_tgl_start)
    def _on_memo_tgl_start():
        if hasattr(state, "memo_filter_tgl_start"):
            state.memo_filter_tgl_start.set(input.change_memo_filter_tgl_start())

    @reactive.Effect
    @reactive.event(input.change_memo_filter_tgl_end)
    def _on_memo_tgl_end():
        if hasattr(state, "memo_filter_tgl_end"):
            state.memo_filter_tgl_end.set(input.change_memo_filter_tgl_end())

    @reactive.Effect
    @reactive.event(input.btn_reset_memo_filter_tgl)
    def _on_reset_memo_tgl():
        if hasattr(state, "memo_filter_tgl_start"):
            state.memo_filter_tgl_start.set("")
        if hasattr(state, "memo_filter_tgl_end"):
            state.memo_filter_tgl_end.set("")

    def _render_memo_date_filter_bar(total_count: int, label_suffix: str):
        tgl_s = state.memo_filter_tgl_start() if hasattr(state, "memo_filter_tgl_start") else ""
        tgl_e = state.memo_filter_tgl_end() if hasattr(state, "memo_filter_tgl_end") else ""
        return ui.div(
            ui.div(
                ui.div(
                    ui.span("📅 Tanggal Awal:", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-right: 4px;"),
                    ui.tags.input(
                        type="date", id="memo_filter_tgl_start_in", value=tgl_s,
                        onchange="Shiny.setInputValue('change_memo_filter_tgl_start', this.value, {priority: 'event'})",
                        style="padding: 4px 8px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12px; background: white;"
                    ),
                    style="display: flex; align-items: center;"
                ),
                ui.div(
                    ui.span("📅 Tanggal Akhir:", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-left: 8px; margin-right: 4px;"),
                    ui.tags.input(
                        type="date", id="memo_filter_tgl_end_in", value=tgl_e,
                        onchange="Shiny.setInputValue('change_memo_filter_tgl_end', this.value, {priority: 'event'})",
                        style="padding: 4px 8px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12px; background: white;"
                    ),
                    style="display: flex; align-items: center;"
                ),
                ui.tags.button(
                    "🔄 Reset",
                    onclick="Shiny.setInputValue('btn_reset_memo_filter_tgl', Math.random(), {priority: 'event'})",
                    style="background: #EDF2F7; color: #4A5568; border: 1.5px solid #CBD5E0; border-radius: 6px; font-weight: 700; font-size: 12px; padding: 4px 10px; cursor: pointer; margin-left: 6px;"
                ),
                style="display: flex; align-items: center; flex-wrap: wrap; gap: 4px;"
            ),
            ui.span(f"Ditemukan {total_count} Memo {label_suffix}", style="font-weight: 800; font-size: 12px; color: #2B6CB0;"),
            style="display: flex; justify-content: space-between; align-items: center; background: white; padding: 10px 16px; border-radius: 8px; border: 1.5px solid #CBD5E0; margin-bottom: 1rem; flex-wrap: wrap; gap: 8px;"
        )

    # Helper pembaca data (MARKOM vs LOGISTIK vs DONE)
    def _get_memos_by_category(category: str):
        memos = state.memo_list()
        start = str(state.memo_filter_tgl_start()).strip() if hasattr(state, "memo_filter_tgl_start") else ""
        end = str(state.memo_filter_tgl_end()).strip() if hasattr(state, "memo_filter_tgl_end") else ""

        res = []
        for m in memos:
            st = str(m.get("status_adj", "PENDING")).upper().strip()

            if category == "MARKOM":
                # Belum request adjustment
                if st in ["REQUESTED", "DONE"]:
                    continue
            elif category == "LOGISTIK":
                # Sudah request adjustment, menunggu eksekusi
                if st != "REQUESTED":
                    continue
            elif category == "DONE":
                # Sudah selesai dieksekusi
                if st != "DONE":
                    continue

            tgl = str(m.get("tanggal", ""))[:10]
            if start and tgl < start: continue
            if end and tgl > end: continue
            res.append(m)
        return res

    def _render_single_memo_card(m: dict, stage: str):
        m_id = m.get("id", "-")
        divisi = m.get("divisi", "MARKOM")
        tujuan = m.get("tujuan", "-")
        
        items = m.get("items", [])
        if isinstance(items, str):
            import json
            try: items = json.loads(items)
            except: items = []
        items_cnt = len(items)

        # 🌟 SOLUSI POIN 4: Jika nominal di memo 0, hitung langsung dari item-item di dalamnya!
        nominal = safe_int(m.get("nominal", 0), 0)
        if nominal == 0 and items:
            calculated_subtotal = sum(
                safe_int(x.get("subtotal", 0)) or (safe_int(x.get("qty", 1), 1) * safe_int(x.get("cogs", 0), 0))
                for x in items
            )
            if calculated_subtotal > 0:
                nominal = calculated_subtotal

        # 1. MARKOM SUB-TAB
        if stage == "MARKOM":
            badge_status = ui.span("BELUM REQUEST", style="background: #FEFCBF; color: #744210; font-weight: 800; font-size: 10.5px; padding: 2px 8px; border-radius: 4px;")
            btn_action = ui.tags.button(
                ui.tags.i(class_="fa-solid fa-paper-plane", style="margin-right: 5px;"), "REQUEST ADJUSTMENT",
                onclick=f"window.showGlobalSpinner(); Shiny.setInputValue('btn_request_memo_adj', '{m_id}', {{priority: 'event'}})",
                style="background: linear-gradient(135deg, #DD6B20 0%, #C05621 100%); color: white; border: none; padding: 7px 13px; border-radius: 6px; font-weight: 800; font-size: 11.5px; cursor: pointer; box-shadow: 0 2px 6px rgba(221,107,32,0.3);"
            )
            # Terdapat tombol PDF di Tab 2
            buttons_group = [
                ui.tags.button(
                    ui.tags.i(class_="fa-solid fa-eye", style="margin-right: 4px;"), "DETAIL",
                    onclick=f"Shiny.setInputValue('btn_open_memo_detail_modal', '{m_id}', {{priority: 'event'}})",
                    style="background: #3182CE; color: white; border: none; padding: 7px 11px; border-radius: 6px; font-weight: 800; font-size: 11.5px; cursor: pointer;"
                ),
                ui.tags.button(
                    ui.tags.i(class_="fa-solid fa-file-invoice-dollar", style="margin-right: 4px;"), "MEMO KAS (PDF)",
                    onclick=f"Shiny.setInputValue('btn_prepare_pdf_memo_kas', '{m_id}', {{priority: 'event'}})",
                    style="background: linear-gradient(135deg, #E50914 0%, #B20710 100%); color: white; border: none; padding: 7px 11px; border-radius: 6px; font-weight: 800; font-size: 11.5px; cursor: pointer;"
                ),
                ui.tags.button(
                    ui.tags.i(class_="fa-solid fa-file-lines", style="margin-right: 4px;"), "PENGAJUAN (PDF)",
                    onclick=f"Shiny.setInputValue('btn_prepare_pdf_memo_std', '{m_id}', {{priority: 'event'}})",
                    style="background: #2D3748; color: white; border: none; padding: 7px 11px; border-radius: 6px; font-weight: 700; font-size: 11.5px; cursor: pointer;"
                ),
                btn_action,
                ui.tags.button(
                    ui.tags.i(class_="fa-solid fa-trash", style="color: #E53E3E;"),
                    onclick=f"Shiny.setInputValue('btn_open_del_memo_modal', '{m_id}', {{priority: 'event'}})",
                    style="background: #FFF5F5; border: 1px solid #FEB2B2; padding: 7px 10px; border-radius: 6px; cursor: pointer;"
                )
            ]
            nominal_color = "#E50914"

        # 2. LOGISTIK SUB-TAB
        elif stage == "LOGISTIK":
            badge_status = ui.span("MENUNGGU EKSEKUSI ADJUSTMENT", style="background: #BEE3F8; color: #2B6CB0; font-weight: 800; font-size: 10.5px; padding: 2px 8px; border-radius: 4px;")
            btn_action = ui.tags.button(
                ui.tags.i(class_="fa-solid fa-check-double", style="margin-right: 5px;"), "DONE ADJUSTMENT",
                onclick=f"window.showGlobalSpinner(); Shiny.setInputValue('btn_mark_memo_done', '{m_id}', {{priority: 'event'}})",
                style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; border: none; padding: 7px 13px; border-radius: 6px; font-weight: 800; font-size: 11.5px; cursor: pointer; box-shadow: 0 2px 6px rgba(16,185,129,0.3);"
            )
            # Terdapat tombol PDF di Tab 2
            buttons_group = [
                ui.tags.button(
                    ui.tags.i(class_="fa-solid fa-eye", style="margin-right: 4px;"), "DETAIL",
                    onclick=f"Shiny.setInputValue('btn_open_memo_detail_modal', '{m_id}', {{priority: 'event'}})",
                    style="background: #3182CE; color: white; border: none; padding: 7px 11px; border-radius: 6px; font-weight: 800; font-size: 11.5px; cursor: pointer;"
                ),
                ui.tags.button(
                    ui.tags.i(class_="fa-solid fa-file-invoice-dollar", style="margin-right: 4px;"), "MEMO KAS (PDF)",
                    onclick=f"Shiny.setInputValue('btn_prepare_pdf_memo_kas', '{m_id}', {{priority: 'event'}})",
                    style="background: linear-gradient(135deg, #E50914 0%, #B20710 100%); color: white; border: none; padding: 7px 11px; border-radius: 6px; font-weight: 800; font-size: 11.5px; cursor: pointer;"
                ),
                ui.tags.button(
                    ui.tags.i(class_="fa-solid fa-file-lines", style="margin-right: 4px;"), "PENGAJUAN (PDF)",
                    onclick=f"Shiny.setInputValue('btn_prepare_pdf_memo_std', '{m_id}', {{priority: 'event'}})",
                    style="background: #2D3748; color: white; border: none; padding: 7px 11px; border-radius: 6px; font-weight: 700; font-size: 11.5px; cursor: pointer;"
                ),
                btn_action,
                ui.tags.button(
                    ui.tags.i(class_="fa-solid fa-trash", style="color: #E53E3E;"),
                    onclick=f"Shiny.setInputValue('btn_open_del_memo_modal', '{m_id}', {{priority: 'event'}})",
                    style="background: #FFF5F5; border: 1px solid #FEB2B2; padding: 7px 10px; border-radius: 6px; cursor: pointer;"
                )
            ]
            nominal_color = "#E50914"

        # 3. TAB 3: DONE ADJUSTMENT (TANPA TOMBOL DOWNLOAD PDF SESUAI INSTRUKSI)
        else:
            done_at_str = m.get("done_at", "-")
            badge_status = ui.span(f"✅ DONE ({done_at_str})", style="background: #C6F6D5; color: #22543D; font-weight: 800; font-size: 10.5px; padding: 2px 6px; border-radius: 4px;")
            buttons_group = [
                ui.tags.button(
                    ui.tags.i(class_="fa-solid fa-eye", style="margin-right: 4px;"), "DETAIL",
                    onclick=f"Shiny.setInputValue('btn_open_memo_detail_modal', '{m_id}', {{priority: 'event'}})",
                    style="background: #3182CE; color: white; border: none; padding: 7px 11px; border-radius: 6px; font-weight: 800; font-size: 11.5px; cursor: pointer;"
                ),
                ui.tags.button(
                    ui.tags.i(class_="fa-solid fa-rotate-left", style="margin-right: 4px;"), "Buka Kembali",
                    onclick=f"window.showGlobalSpinner(); Shiny.setInputValue('btn_revert_memo_done', '{m_id}', {{priority: 'event'}})",
                    style="background: #EDF2F7; color: #4A5568; border: 1.5px solid #CBD5E0; padding: 6px 11px; border-radius: 6px; font-weight: 700; font-size: 11.5px; cursor: pointer;"
                ),
                ui.tags.button(
                    ui.tags.i(class_="fa-solid fa-trash", style="color: #E53E3E;"),
                    onclick=f"Shiny.setInputValue('btn_open_del_memo_modal', '{m_id}', {{priority: 'event'}})",
                    style="background: #FFF5F5; border: 1px solid #FEB2B2; padding: 7px 10px; border-radius: 6px; cursor: pointer;"
                )
            ]
            nominal_color = "#10B981"

        return ui.div(
            ui.div(
                ui.div(
                    ui.div(
                        ui.span(m_id, style="font-weight: 800; font-size: 14px; color: #1A202C; margin-right: 8px;"),
                        ui.span(f"Tanggal: {m.get('tanggal')}", style="background: #EDF2F7; color: #4A5568; font-weight: 700; font-size: 11px; padding: 2px 6px; border-radius: 4px; margin-right: 6px;"),
                        badge_status,
                        style="display: flex; align-items: center; margin-bottom: 4px; flex-wrap: wrap; gap: 4px;"
                    ),
                    ui.p(f"Pengaju: {m.get('diajukan_oleh')} • Divisi: {divisi} • Keperluan: {tujuan} ({items_cnt} Barang)", style="margin: 0; font-size: 12px; color: #718096;"),
                    style="flex: 1;"
                ),
                ui.div(
                    ui.span(f"Total: Rp {nominal:,}", style=f"font-weight: 800; font-size: 14px; color: {nominal_color}; margin-right: 10px;"),
                    *buttons_group,
                    style="display: flex; align-items: center; gap: 5px; flex-wrap: wrap;"
                ),
                style="display: flex; justify-content: space-between; align-items: center; background: white; border: 1.5px solid #CBD5E0; border-radius: 8px; padding: 12px 16px; margin-bottom: 0.75rem;"
            )
        )

    # ==========================================================================
    # 3. TAB 2 CONTAINER: MEMILIKI 2 SUB-TAB (MARKOM & LOGISTIK)
    # ==========================================================================
    # ==========================================================================
    # TAB 2 CONTAINER: KERANGKA SUB-TAB DIBUAT STATIS (ANTI-LONCAT KE MARKOM)
    # ==========================================================================
    @render.ui
    def memo_tab2_subtabs_container_ui():
        # Kerangka tabset dibuat statis sekali saja (tidak akan recreate saat status memo berubah)
        return ui.div(
            ui.output_ui("memo_tab2_filter_bar_ui"),
            ui.navset_card_tab(
                ui.nav_panel("📢 MARKOM", ui.output_ui("memo_subtab_markom_content_ui"), value="SUB_MARKOM"),
                ui.nav_panel("🚚 LOGISTIK", ui.output_ui("memo_subtab_logistik_content_ui"), value="SUB_LOGISTIK"),
                id="memo_subtabs_navset"
            )
        )

    # 1. Baris Filter Tanggal Tab 2
    @render.ui
    def memo_tab2_filter_bar_ui():
        m_markom = _get_memos_by_category("MARKOM")
        m_logistik = _get_memos_by_category("LOGISTIK")
        total_pending = len(m_markom) + len(m_logistik)
        return _render_memo_date_filter_bar(total_pending, "Pending (Markom & Logistik)")

    # 2. Konten Kartu Khusus Sub-tab Markom
    @render.ui
    def memo_subtab_markom_content_ui():
        m_markom = _get_memos_by_category("MARKOM")
        cards_markom = [_render_single_memo_card(m, "MARKOM") for m in m_markom]
        if not cards_markom:
            return ui.div(
                ui.p("Tidak ada memo di antrean Markom (Semua sudah diajukan).", style="color: #718096; font-style: italic; text-align: center; padding: 2rem;"),
                style="background: white; border-radius: 8px; border: 1px dashed #CBD5E0; margin-top: 0.5rem;"
            )
        return ui.div(*cards_markom, style="padding: 0.75rem 0;")

    # 3. Konten Kartu Khusus Sub-tab Logistik
    @render.ui
    def memo_subtab_logistik_content_ui():
        m_logistik = _get_memos_by_category("LOGISTIK")
        cards_logistik = [_render_single_memo_card(m, "LOGISTIK") for m in m_logistik]
        if not cards_logistik:
            return ui.div(
                ui.p("Tidak ada memo di antrean Logistik (Menunggu Eksekusi Adjustment).", style="color: #718096; font-style: italic; text-align: center; padding: 2rem;"),
                style="background: white; border-radius: 8px; border: 1px dashed #CBD5E0; margin-top: 0.5rem;"
            )
        return ui.div(*cards_logistik, style="padding: 0.75rem 0;")


    # ==========================================================================
    # 4. TAB 3: DONE ADJUSTMENT (TANPA TOMBOL DOWNLOAD PDF)
    # ==========================================================================
    @render.ui
    def memo_done_table_ui():
        done_memos = _get_memos_by_category("DONE")
        filter_bar = _render_memo_date_filter_bar(len(done_memos), "Selesai (Done)")

        if not done_memos:
            return ui.div(
                filter_bar,
                ui.div(
                    ui.p("Belum ada memo yang ditandai Done Adjustment. Klik tombol 'DONE ADJUSTMENT' pada sub-tab Logistik untuk memindahkan dokumen ke sini.", style="color: #718096; font-style: italic; text-align: center; padding: 2rem;"),
                    style="background: white; border-radius: 10px; border: 1px dashed #CBD5E0;"
                )
            )

        cards = [_render_single_memo_card(m, "DONE") for m in done_memos]

        return ui.div(
            filter_bar,
            *cards
        )

    # ==========================================================================
    # 5. LISTENERS PINDAH STATUS (REQUEST -> LOGISTIK -> DONE -> REVERT)
    # ==========================================================================
    # ==========================================================================
    # 3. EVENT HANDLERS: STATUS PINDAH DENGAN GEMBOK POSISI SUB-TAB
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.btn_request_memo_adj)
    def _on_request_memo_adj():
        m_id = input.btn_request_memo_adj()
        try:
            memos = list(state.memo_list())
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
            for m in memos:
                if m.get("id") == m_id:
                    m["status_adj"] = "REQUESTED"
                    m["requested_at"] = now_str
                    break
            client = get_supabase()
            if client:
                client.table("memo_pengajuan").update({
                    "status_adj": "REQUESTED",
                    "requested_at": now_str
                }).in_("id", [m_id]).execute()
            
            state.memo_list.set(memos)
            succ, msg = True, f"Memo {m_id} dipindahkan ke Sub-tab LOGISTIK!"
        except Exception as e:
            succ, msg = False, str(e)

        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            ui.notification_show(f"🚀 {msg}", type="message", duration=4)
        else:
            ui.notification_show(f"⚠️ {msg}", type="warning", duration=4)

    @reactive.Effect
    @reactive.event(input.btn_mark_memo_done)
    def _on_mark_memo_done():
        m_id = input.btn_mark_memo_done()
        try:
            memos = list(state.memo_list())
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
            for m in memos:
                if m.get("id") == m_id:
                    m["status_adj"] = "DONE"
                    m["done_at"] = now_str
                    break
            client = get_supabase()
            if client:
                client.table("memo_pengajuan").update({
                    "status_adj": "DONE",
                    "done_at": now_str
                }).in_("id", [m_id]).execute()
            
            state.memo_list.set(memos)
            succ, msg = True, f"Memo {m_id} selesai adjustment dan dipindahkan ke Tab 3 (Done)!"
        except Exception as e:
            succ, msg = False, str(e)

        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            # 🌟 GEMBOK: Tetap pertahankan user di sub-tab LOGISTIK (tidak loncat ke Markom)
            ui.update_navs("memo_subtabs_navset", selected="SUB_LOGISTIK")
            ui.notification_show(f"✅ {msg}", type="message", duration=4)
        else:
            ui.notification_show(f"⚠️ {msg}", type="warning", duration=4)

    @reactive.Effect
    @reactive.event(input.btn_revert_memo_done)
    def _on_revert_memo_done():
        m_id = input.btn_revert_memo_done()
        try:
            memos = list(state.memo_list())
            for m in memos:
                if m.get("id") == m_id:
                    m["status_adj"] = "REQUESTED"
                    m["done_at"] = None
                    break
            client = get_supabase()
            if client:
                client.table("memo_pengajuan").update({
                    "status_adj": "REQUESTED",
                    "done_at": None
                }).in_("id", [m_id]).execute()
            
            state.memo_list.set(memos)
            succ, msg = True, f"Memo {m_id} dikembalikan ke Sub-tab Logistik!"
        except Exception as e:
            succ, msg = False, str(e)

        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            ui.notification_show(f"↩️ {msg}", type="message", duration=3)
        else:
            ui.notification_show(f"⚠️ {msg}", type="warning", duration=4)
# ==========================================================================
    # MODAL BUKA DETAIL MEMO DI WEB (YANG SEBELUMNYA HILANG)
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.btn_open_memo_detail_modal)
    def _open_memo_detail():
        m_id = input.btn_open_memo_detail_modal()
        target = next((m for m in state.memo_list() if m.get("id") == m_id), None)
        if not target:
            ui.notification_show("Data memo tidak ditemukan!", type="error")
            return

        items = target.get("items", [])
        if isinstance(items, str):
            import json
            try: items = json.loads(items)
            except: items = []

        item_rows = []
        tot_qty = 0
        tot_sub = 0
        for idx, it in enumerate(items, start=1):
            q = safe_int(it.get("qty", 1), 1)
            cogs = safe_int(it.get("cogs", 0), 0)
            subtot = safe_int(it.get("subtotal", q * cogs), q * cogs)
            tot_qty += q
            tot_sub += subtot

            item_rows.append(ui.tags.tr(
                ui.tags.td(str(idx), style="text-align: center; font-weight: bold;"),
                ui.tags.td(ui.tags.code(str(it.get("sku", "-")), style="font-weight: bold; color: #2B6CB0;")),
                ui.tags.td(str(it.get("item_name", "-")), style="max-width: 280px; white-space: normal;"),
                ui.tags.td(str(q), style="text-align: center; font-weight: bold;"),
                ui.tags.td(f"Rp {cogs:,}", style="text-align: right;"),
                ui.tags.td(f"Rp {subtot:,}", style="text-align: right; font-weight: 800; color: #10B981;")
            ))

        ui.modal_show(ui.modal(
            ui.div(
                ui.div(
                    ui.span(f"📄 Nomor Memo: {target.get('id')}", style="font-size: 14px; font-weight: 800; color: #1A202C; display: block;"),
                    ui.span(f"👤 Pengaju: {target.get('diajukan_oleh')} • Tanggal: {target.get('tanggal')}", style="font-size: 12px; color: #4A5568; display: block; margin-top: 2px;"),
                    ui.span(f"📌 Keperluan: {target.get('tujuan')}", style="font-size: 12px; font-weight: 700; color: #C53030; display: block; margin-top: 2px;"),
                    style="background: #EDF2F7; padding: 12px 16px; border-radius: 8px; margin-bottom: 1rem;"
                ),
                ui.div(
                    ui.tags.table(
                        ui.tags.thead(ui.tags.tr(
                            ui.tags.th("NO", style="text-align: center;"),
                            ui.tags.th("SKU"),
                            ui.tags.th("NAMA ARTIKEL"),
                            ui.tags.th("QTY", style="text-align: center;"),
                            ui.tags.th("HARGA BELI", style="text-align: right;"),
                            ui.tags.th("SUBTOTAL", style="text-align: right;")
                        )),
                        ui.tags.tbody(*item_rows) if item_rows else ui.tags.tr(
                            ui.tags.td("Rincian barang memo ini kosong.", colspan=6, style="text-align: center; padding: 1.5rem; color: #718096;")
                        ),
                        class_="custom-clean-table", style="width: 100%; border: 1px solid #CBD5E0; border-radius: 8px;"
                    ),
                    style="max-height: 400px; overflow-y: auto;"
                ),
                ui.div(
                    ui.span(f"Total Qty: {tot_qty:,} Pcs | Grand Total: Rp {tot_sub:,}", style="font-weight: 800; font-size: 14px; color: #E50914;"),
                    style="display: flex; justify-content: flex-end; margin-top: 10px;"
                )
            ),
            title=f"📋 Detail Memo Pengajuan: {m_id}",
            size="l",
            easy_close=True,
            footer=ui.modal_button("Tutup", class_="btn-page-nav")
        ))
    # ==========================================================================
    # 6. POP-UP MODAL DOWNLOAD PDF (ANTI-GAGAL / ANTI-KORUP)
    # ==========================================================================
    def _open_memo_pdf_modal(target: dict, doc_title: str):
        m_id = target.get("id", "-")
        nom = safe_int(target.get("nominal", 0), 0)
        tujuan = target.get("tujuan", "-")

        ui.modal_show(ui.modal(
            ui.div(
                ui.div(
                    ui.tags.i(class_="fa-solid fa-file-pdf", style="font-size: 46px; color: #E50914; margin-bottom: 10px;"),
                    ui.h3(f"Cetak {doc_title}", style="font-size: 17px; font-weight: 800; color: #1A202C; margin: 0 0 6px 0;"),
                    ui.p(f"Nomor Dokumen: {m_id}", style="font-size: 13px; font-weight: bold; color: #2B6CB0; margin-bottom: 2px;"),
                    ui.p(f"Pengaju: {target.get('diajukan_oleh', '-')} • Total: Rp {nom:,}", style="font-size: 12px; color: #4A5568; margin-bottom: 4px;"),
                    ui.p(f"Keperluan: {tujuan}", style="font-size: 12px; color: #718096; margin-bottom: 18px;"),
                    ui.download_button(
                        "btn_dl_memo_pdf_modal",
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-cloud-arrow-down", style="margin-right: 8px; font-size: 15px;"), f"DOWNLOAD {doc_title}"),
                        style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border-radius: 8px; border: none; padding: 12px 24px; font-size: 13px; cursor: pointer; width: 100%; box-shadow: 0 4px 12px rgba(16, 185, 129, 0.3);"
                    ),
                    style="text-align: center; padding: 1rem 0.5rem;"
                )
            ),
            title="📄 Download Dokumen PDF",
            easy_close=True,
            footer=ui.modal_button("Tutup", class_="btn-page-nav")
        ))

    @reactive.Effect
    @reactive.event(input.btn_prepare_pdf_memo_kas)
    def _prep_memo_kas():
        m_id = input.btn_prepare_pdf_memo_kas()
        matches = [m for m in state.memo_list() if m.get("id") == m_id]
        if matches:
            target = {**matches[0], "_pdf_mode": "KAS"}
            state.memo_selected_for_pdf.set(target)
            state._last_memo_pdf_data = target
            _open_memo_pdf_modal(target, "MEMO KAS (PDF)")

    @reactive.Effect
    @reactive.event(input.btn_prepare_pdf_memo_std)
    def _prep_memo_std():
        m_id = input.btn_prepare_pdf_memo_std()
        matches = [m for m in state.memo_list() if m.get("id") == m_id]
        if matches:
            target = {**matches[0], "_pdf_mode": "STD"}
            state.memo_selected_for_pdf.set(target)
            state._last_memo_pdf_data = target
            _open_memo_pdf_modal(target, "SURAT PENGAJUAN (PDF)")

    @render.download(
        filename=lambda: f"MEMO_KAS_{str((state.memo_selected_for_pdf() or getattr(state, '_last_memo_pdf_data', {})).get('id', 'DOC')).replace('/', '_')}.pdf" if (state.memo_selected_for_pdf() or getattr(state, '_last_memo_pdf_data', {})).get("_pdf_mode") == "KAS" else f"MEMO_PENGAJUAN_{str((state.memo_selected_for_pdf() or getattr(state, '_last_memo_pdf_data', {})).get('id', 'DOC')).replace('/', '_')}.pdf"
    )
    def btn_dl_memo_pdf_modal():
        sel = state.memo_selected_for_pdf()
        if not sel and hasattr(state, "_last_memo_pdf_data"):
            sel = state._last_memo_pdf_data
        if not sel:
            yield b""
            return

        import json
        memo_clean = dict(sel)
        items = memo_clean.get("items", [])
        if isinstance(items, str):
            try: items = json.loads(items)
            except: items = []
        memo_clean["items"] = items

        try:
            if memo_clean.get("_pdf_mode") == "KAS":
                from config import generate_memo_kas_pdf_bytes
                content = generate_memo_kas_pdf_bytes(memo_clean)
            else:
                from config import generate_memo_pdf_bytes
                content = generate_memo_pdf_bytes(memo_clean)

            if content:
                yield content
            else:
                yield b""
        except Exception as e_pdf:
            print("Gagal generate PDF memo:", e_pdf)
            ui.notification_show(f"Gagal memproses file PDF: {e_pdf}", type="error")
            yield b""
    # ==========================================================================
    # 8. MODAL & HANDLER HAPUS MEMO
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.btn_open_del_memo_modal)
    def _open_del_memo_modal():
        m_id = input.btn_open_del_memo_modal()
        ui.modal_show(ui.modal(
            ui.div(
                ui.tags.i(class_="fa-solid fa-trash", style="font-size: 36px; color: #E53E3E; margin-bottom: 8px;"),
                ui.h4(f"Hapus Memo {m_id}?", style="font-weight: 800; color: #1A202C; margin: 0 0 6px 0;"),
                ui.p("Data memo ini akan dihapus dari sistem.", style="color: #718096; font-size: 13px; margin: 0;"),
                style="text-align: center; padding: 1rem 0;"
            ),
            title="Konfirmasi Hapus Memo", easy_close=True,
            footer=ui.div(
                ui.modal_button("Batal"),
                ui.tags.button(
                    "Ya, Hapus",
                    onclick=f"Shiny.setInputValue('btn_confirm_del_memo', '{m_id}', {{priority: 'event'}})",
                    style="background: #E53E3E; color: white; border: none; padding: 6px 14px; border-radius: 6px; font-weight: bold; cursor: pointer; margin-left: 8px;"
                ),
                style="display: flex; justify-content: flex-end;"
            )
        ))

    @reactive.Effect
    @reactive.event(input.btn_confirm_del_memo)
    def _on_confirm_del_memo():
        m_id = input.btn_confirm_del_memo()
        ui.modal_remove()
        succ, msg = state.delete_memo(m_id)
        ui.notification_show(f"🗑️ {msg}", type="message", duration=3)
    @reactive.Effect
    @reactive.event(input.btn_process_refill_shelving)
    def _proc_refill_shelving():
        f = input.upload_refill_stock_file()
        if not f:
            state.error_modal_message.set("Upload file stock terlebih dahulu!")
            state.show_error_modal.set(True)
            return
        succ, msg = state.process_refill_shelving(f)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @render.ui
    def refill_shelving_results_container():
        if not state.rs_processed():
            return ui.div()

        total_rows = len(state.df_rs_rows())

        return ui.div(
            ui.hr(style="margin: 1.5rem 0; border-color: #CBD5E0;"),
            ui.h4("📋 HASIL INSTRUKSI REFILL SHELVING", style="font-size: 16px; color: #010B13; font-weight: 800; margin-bottom: 1rem;"),
            
            # 🌟 3 KARTU METRIK (DENGAN % ITEMS ON SHELVING)
            ui.div(
                dark_metric_box("📦 TOTAL SKU PERLU REFILL", f"{state.rs_total_sku():,} SKU", "#3182CE"),
                dark_metric_box("🔢 TOTAL QTY PICK (PCS)", f"{state.rs_total_pick():,} PCS", "#C5A059"),
                dark_metric_box("✅ ITEMS ON SHELVING", f"{state.rs_shelving_pct():.1f}%", "#10B981"),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
            ),
            
            ui.div(
                ui.div(
                    ui.download_button(
                        "btn_dl_refill_shelving",
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-download", style="margin-right: 6px;"), "DOWNLOAD REFILL SHELVING (.XLSX)"),
                        style="background-color: #10B981; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer; font-size: 12px;"
                    ),
                    style="display: flex; justify-content: flex-end; width: 100%; margin-bottom: 0.75rem;"
                ),
                render_clean_table(state.df_rs_headers(), state.df_rs_rows(), "tbl_refill_shelving"),
                style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0;"
            ),
            style="width: 100%;"
        )

    @render.download(
        filename=lambda: f"REFILL_SHELVING_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    )
    def btn_dl_refill_shelving():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_rs.to_excel(writer, sheet_name='REFILL_SHELVING', index=False)
        buf.seek(0)
        yield buf.getvalue()
    # ==========================================================================
    # INSTOCK VALIDATION CONTROLLER (BERSIH, TUNGGAL, & ANTI-REDUP)
    # ==========================================================================
    
    # 1. Tarik data saat pertama kali menu dibuka
    @reactive.Effect
    def _auto_load_instock_on_menu():
        if state.main_menu() in ["Instock Validation", "instock_validation", "instock-validation"]:
            if not state.iv_processed():
                state.load_instock_daily_from_supabase()

    # ✅ HANYA DENGARKAN btn_run_transit_instock
    @reactive.Effect
    @reactive.event(input.btn_run_transit_instock)
    def _on_refresh_iv():
        succ, msg = state.load_instock_daily_from_supabase()
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            ui.notification_show(f"✅ {msg}", type="message", duration=3)
        else:
            ui.notification_show(f"⚠️ {msg}", type="warning", duration=5)

    # 3. Listener Perubahan Filter Waktu
    @reactive.Effect
    @reactive.event(input.change_iv_filter_waktu)
    def _on_iv_filter_waktu_change():
        val = input.change_iv_filter_waktu()
        state.iv_filter_waktu.set(val)
        state.load_instock_daily_from_supabase()

    # 4. EVENT HANDLER TUNGGAL SAAT SKU DI-INPUT / DI-SCAN (ANTI-DOUBLE)
    @reactive.Effect
    @reactive.event(input.btn_process_iv_sku_scan)
    def _on_process_iv_sku_scan():
        scanned_sku = input.btn_process_iv_sku_scan()
        if not scanned_sku:
            return
        
        # Bersihkan string SKU dari suffix waktu acak (jika ada dari JS)
        clean_sku = scanned_sku.split("_")[0] if "_" in scanned_sku else scanned_sku
        
        succ, msg = state.move_instock_sku_to_mutasi(clean_sku)
        
        # KUNCI UTAMA: Kosongkan kotak input teks di server secara otomatis
        ui.update_text("iv_sku_scan_box", value="")

        if succ:
            ui.notification_show(f"✅ {msg}", type="message", duration=3)
        else:
            # Memunculkan pop-up error jika item tidak ada di list
            state.error_modal_message.set("Item tidak ada di list!")
            state.show_error_modal.set(True)

    # 5. RENDER CONTAINER UTAMA INSTOCK VALIDATION (HANYA ADA 1 FUNGSI INI)
    @render.ui
    def instock_validation_results_container():
        tot_need_rows = len(state.df_iv_setup_rows())
        tot_need_qty = state.iv_total_allocated_qty()
        tot_done_rows = len(state.df_iv_done_rows())
        tot_done_qty = state.iv_total_done_qty()
        tot_mutasi_rows = len(state.df_iv_mutasi_rows())

        cur_filter_waktu = state.iv_filter_waktu() if hasattr(state, "iv_filter_waktu") else "BARUSAN_5"

        metric_ui = ui.div(
            dark_metric_box("⏳ PERLU DI-SETUP (TAB 1)", f"{tot_need_rows:,} BARIS ({tot_need_qty:,} PCS)", "#E53E3E"),
            dark_metric_box("🚀 SIAP MUTASI (TAB 3)", f"{tot_mutasi_rows:,} BARIS", "#3182CE"),
            dark_metric_box("✅ DONE SETUP (TAB 2)", f"{tot_done_rows:,} BARIS ({tot_done_qty:,} PCS)", "#10B981"),
            style="display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
        )

        # 🌟 KOTAK INPUT / SCAN SKU (BISA DI-KLIK MAUPUN DITEKAN ENTER)
        sku_input_box = ui.div(
            ui.div(
                ui.h4("🔍 Scan / Input SKU untuk Dipindah ke Tab 3 (Mutasi)", style="font-size: 14px; font-weight: 800; color: #1A202C; margin-bottom: 6px;"),
                ui.div(
                    ui.input_text("iv_sku_scan_box", None, placeholder="Scan barcode atau ketik SKU lalu tekan Enter / klik Pindahkan..."),
                    ui.tags.button(
                        "PINDAHKAN",
                        id="btn_submit_iv_sku", 
                        type="button",
                        onclick="window.submitIvSkuScan();",  # 👈 Event klik tombol sekarang aktif
                        class_="btn-red-gradient",
                        style="padding: 8px 18px; font-size: 12px; height: 38px; white-space: nowrap; border: none; cursor: pointer;"
                    ),
                    style="display: flex; gap: 10px; align-items: center;"
                ),
                # Skrip JS agar tombol klik & tombol Enter menjalankan fungsi yang sama
                ui.tags.script("""
                    window.submitIvSkuScan = function() {
                        let inputEl = document.getElementById("iv_sku_scan_box");
                        let val = inputEl ? inputEl.value.trim() : "";
                        if (val !== "") {
                            if (window.Shiny && window.Shiny.setInputValue) {
                                Shiny.setInputValue("btn_process_iv_sku_scan", val + "_" + Date.now(), {priority: "event"});
                            }
                            inputEl.value = "";
                            inputEl.focus();
                        }
                    };

                    if (!window._ivScannerListenerAdded) {
                        window._ivScannerListenerAdded = true;
                        document.addEventListener("keydown", function(event) {
                            if (event.key === "Enter" && document.activeElement && document.activeElement.id === "iv_sku_scan_box") {
                                event.preventDefault();
                                window.submitIvSkuScan();
                            }
                        });
                    }
                """),
                style="background: #F8FAFC; border: 1.5px solid #CBD5E0; padding: 1rem; border-radius: 10px; margin-bottom: 1rem;"
            )
        )

        filter_control_bar = ui.div(
            ui.div(
                ui.span("⏱️ Filter Waktu Instock:", style="font-size: 12px; font-weight: 800; color: #1A202C; margin-right: 8px;"),
                ui.tags.select(
                    ui.tags.option("🔥 Barusan Saja (< 5 Menit)", value="BARUSAN_5", selected=(cur_filter_waktu == "BARUSAN_5")),
                    ui.tags.option("⚡ 15 Menit Terakhir", value="BARUSAN_15", selected=(cur_filter_waktu == "BARUSAN_15")),
                    ui.tags.option("⏳ 30 Menit Terakhir", value="BARUSAN_30", selected=(cur_filter_waktu == "BARUSAN_30")),
                    ui.tags.option("📋 Semua Antrean Hari Ini", value="SEMUA", selected=(cur_filter_waktu == "SEMUA")),
                    id="iv_filter_waktu_select",
                    onchange="Shiny.setInputValue('change_iv_filter_waktu', this.value, {priority: 'event'})",
                    style="padding: 6px 12px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12px; background: white; cursor: pointer; min-width: 220px;"
                ),
                style="display: flex; align-items: center;"
            ),
            style="display: flex; justify-content: flex-start; align-items: center; width: 100%; margin-bottom: 0.75rem;"
        )

        # TAB 1: LIST SETUP
        tab1_need = ui.div(
            sku_input_box,
            filter_control_bar,
            render_clean_table(state.df_iv_setup_headers(), state.df_iv_setup_rows(), "tbl_iv_setup"),
            style="padding: 0.75rem 0;"
        )

        # TAB 2: DONE SETUP
        tab2_done = ui.div(
            ui.div(
                ui.div(
                    ui.h4("✅ Riwayat Mutasi Sukses Tervalidasi", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 2px 0;"),
                    ui.p("Barang yang mutasinya sudah diverifikasi cocok dengan riwayat Jezpro.", style="color: #718096; font-size: 12px; margin: 0;")
                ),
                ui.download_button(
                    "btn_dl_iv_done",
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px;"), "DOWNLOAD RIWAYAT DONE (.XLSX)"),
                    style="background-color: #3182CE; color: white; font-weight: bold; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer; font-size: 12px;"
                ),
                style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem; flex-wrap: wrap; gap: 8px;"
            ),
            render_clean_table(state.df_iv_done_headers(), state.df_iv_done_rows(), "tbl_iv_done"),
            style="padding: 0.75rem 0;"
        )

        # TAB 3: ITEM MUTASI
        tab3_mutasi = ui.div(
            ui.div(
                ui.div(
                    ui.h4("📄 Template Mutasi Jezpro (Item Hasil Scan)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 2px 0;"),
                    ui.p("Item yang berhasil dipindah melalui scan SKU akan terkumpul di sini, siap di-upload ke Mutasi Bin Jezpro.", style="color: #718096; font-size: 12px; margin: 0;")
                ),
                ui.download_button(
                    "btn_dl_iv_mutasi_5col",
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-cloud-arrow-down", style="margin-right: 6px;"), "DOWNLOAD TEMPLATE MUTASI (.XLSX)"),
                    style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border-radius: 6px; border: none; padding: 8px 18px; cursor: pointer; font-size: 12px; box-shadow: 0 2px 6px rgba(16,185,129,0.3);"
                ),
                style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem; flex-wrap: wrap; gap: 8px;"
            ),
            render_clean_table(state.df_iv_mutasi_headers(), state.df_iv_mutasi_rows(), "tbl_iv_mutasi_clean"),
            style="padding: 0.75rem 0;"
        )

        return ui.div(
            ui.hr(style="margin: 1.5rem 0; border-color: #CBD5E0;"),
            metric_ui,
            ui.navset_card_tab(
                ui.nav_panel(f"⏳ 1. LIST SETUP ({tot_need_rows})", tab1_need),
                ui.nav_panel(f"✅ 2. DONE SETUP ({tot_done_rows})", tab2_done),
                ui.nav_panel(f"📄 3. ITEM MUTASI ({tot_mutasi_rows})", tab3_mutasi)
            ),
            style="width: 100%; background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0;"
        )

    # Handler Download File Excel 5 Kolom Tab 3
    @render.download(
        filename=lambda: f"TEMPLATE_MUTASI_JEZPRO_5KOLOM_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    )
    def btn_dl_iv_mutasi_5col():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_iv_mutasi.to_excel(writer, sheet_name='TEMPLATE_MUTASI', index=False)
        buf.seek(0)
        yield buf.getvalue()

    @render.download(
        filename=lambda: f"DONE_SETUP_INSTOCK_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    )
    def btn_dl_iv_done():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_iv_done.to_excel(writer, sheet_name='DONE_SETUP', index=False)
        buf.seek(0)
        yield buf.getvalue()

    # ==========================================================================
    # CONTROLLER TARGET PROGRESS (WEEKLY + ALL WEEK + PURE MONTHLY)
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.change_target_mode)
    def _on_chg_target_mode():
        state.target_mode.set(input.change_target_mode())
        if not state.target_all_month_items():
            state.load_targets_data()
        else:
            state._sync_filtered_target_view()

    @reactive.Effect
    @reactive.event(input.change_target_divisi)
    def _on_chg_target_divisi():
        state.target_divisi.set(input.change_target_divisi())
        state.load_targets_data()

    @reactive.Effect
    @reactive.event(input.change_target_week)
    def _on_chg_target_week():
        state.target_week.set(input.change_target_week())
        if not state.target_all_month_items():
            state.load_targets_data()
        else:
            state._sync_filtered_target_view()

    @reactive.Effect
    @reactive.event(input.change_target_month)
    def _on_chg_target_month():
        state.target_month.set(input.change_target_month())
        state.load_targets_data()

    @reactive.Effect
    @reactive.event(input.change_target_year)
    def _on_chg_target_year():
        state.target_year.set(input.change_target_year())
        state.load_targets_data()

    @reactive.Effect
    @reactive.event(input.btn_refresh_target_data)
    def _on_btn_refresh_target():
        succ, msg = state.load_targets_data()
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            ui.notification_show(f"✅ {msg}", type="message", duration=3)
        else:
            ui.notification_show(f"⚠️ {msg}", type="warning", duration=4)

    @reactive.Effect
    @reactive.event(input.btn_add_target_submit)
    def _on_btn_add_target():
        raw = input.btn_add_target_submit()
        if isinstance(raw, dict):
            txt = raw.get("text", "")
            exp_week = raw.get("week")
        else:
            txt = str(raw or "")
            exp_week = None
        succ, msg = state.add_target_item(txt, explicit_week=exp_week)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            ui.notification_show(msg, type="message", duration=3)
        else:
            ui.notification_show(msg, type="error", duration=4)

    @reactive.Effect
    @reactive.event(input.btn_delete_target_id)
    def _on_btn_del_target():
        t_id = safe_int(input.btn_delete_target_id(), 0)
        succ, msg = state.delete_target_item(t_id)
        if succ:
            ui.notification_show(msg, type="message", duration=2)
        else:
            ui.notification_show(msg, type="error", duration=4)

    @reactive.Effect
    @reactive.event(input.btn_save_target_daily_submit)
    def _on_save_daily_submit():
        payload = input.btn_save_target_daily_submit() or []
        succ, msg = state.save_target_daily_progress(payload)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            state.show_success_modal.set(True)
            ui.notification_show(msg, type="message", duration=4)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    # --------------------------------------------------------------------------
    # KONTROL FILTER WEEK / MONTHLY DINAMIS
    # --------------------------------------------------------------------------
    @render.ui
    def target_week_selector_ui():
        mode = state.target_mode()
        cur_week = state.target_week()
        if mode == "MONTHLY":
            return ui.div(
                ui.span("📅 Periode Target:", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 2px; display: block;"),
                ui.div(
                    "🗓️ PURE MONTHLY (1 Bulan Penuh)",
                    style="padding: 6px 12px; border-radius: 6px; border: 1.5px solid #A7F3D0; font-weight: 800; font-size: 12.5px; background: #ECFDF5; color: #065F46; min-width: 210px;"
                ),
                style="display: flex; flex-direction: column;"
            )

        WEEKS = ["Week 1", "Week 2", "Week 3", "Week 4", "Week 5", "ALL WEEK"]
        return ui.div(
            ui.span("📅 Target Week:", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 2px; display: block;"),
            ui.tags.select(
                *[ui.tags.option(w, value=w, selected=(w == cur_week)) for w in WEEKS],
                id="target_filter_week",
                onchange="Shiny.setInputValue('change_target_week', this.value, {priority: 'event'})",
                style="padding: 6px 12px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 13px; background: white; cursor: pointer; min-width: 145px;"
            ),
            style="display: flex; flex-direction: column;"
        )

    @render.ui
    def target_tab1_subtitle_ui():
        mode = state.target_mode()
        divisi = state.target_divisi()
        month = state.target_month()
        year = state.target_year()
        week = state.target_week()
        if mode == "MONTHLY":
            lbl = f"Mode: PURE MONTHLY (Target Bulanan Murni) • Divisi: {divisi} • {month} {year}"
        else:
            lbl = f"Mode: WEEKLY ({week}) • Divisi: {divisi} • {month} {year}"
        return ui.p(lbl, style="font-size: 12px; font-weight: 700; color: #2B6CB0; margin: 0 0 10px 0;")

    @render.ui
    def target_tab1_input_controls_ui():
        mode = state.target_mode()
        week = state.target_week()
        need_week_picker = (mode == "WEEKLY" and week == "ALL WEEK")

        week_picker = ui.tags.select(
            *[ui.tags.option(w, value=w) for w in ["Week 1", "Week 2", "Week 3", "Week 4", "Week 5"]],
            id="input_target_week_override",
            style="padding: 8px 12px; border: 1.5px solid #CBD5E0; border-radius: 6px; font-weight: 700; font-size: 12.5px; background: white; height: 38px;"
        ) if need_week_picker else ui.div()

        placeholder_txt = (
            "Ketik target bulanan murni (Contoh: Akurasi stok akhir bulan >= 99.5%)..."
            if mode == "MONTHLY"
            else "Ketik isi target mingguan (Contoh: Putaway tuntas sebelum jam 15:00)..."
        )

        return ui.div(
            week_picker,
            ui.tags.input(
                id="input_target_text_new",
                type="text",
                placeholder=placeholder_txt,
                style="flex: 1; padding: 8px 14px; border: 1.5px solid #CBD5E0; border-radius: 6px; font-size: 13px; outline: none;"
            ),
            ui.tags.button(
                ui.tags.i(class_="fa-solid fa-plus", style="margin-right: 6px;"), "TAMBAH TARGET",
                onclick=f"""
                    let txt = document.getElementById('input_target_text_new').value;
                    if (!txt.trim()) {{ alert('Isi target wajib ditulis!'); return; }}
                    let wkEl = document.getElementById('input_target_week_override');
                    let wkVal = wkEl ? wkEl.value : null;
                    window.showGlobalSpinner();
                    Shiny.setInputValue('btn_add_target_submit', {{text: txt, week: wkVal}}, {{priority: 'event'}});
                    document.getElementById('input_target_text_new').value = '';
                """,
                class_="btn-red-gradient",
                style="padding: 8px 18px; font-size: 12px; height: 38px; white-space: nowrap;"
            ),
            style="display: flex; gap: 10px; align-items: center; width: 100%; flex-wrap: wrap;"
        )

    @render.ui
    def target_tab2_header_ui():
        mode = state.target_mode()
        if mode == "MONTHLY":
            title_txt = "📝 Pengisian Pencapaian Target Bulanan Murni (Pure Monthly)"
            desc_txt = "Target disalin otomatis dari Tab 1 (Target Set Monthly). Isi persentase capaian bulanan (0%-100%), kendala, deadline, dan justifikasi."
            btn_txt = "SIMPAN PROGRESS MONTHLY"
        else:
            title_txt = f"📝 Pengisian Pencapaian Harian ({state.target_week()} • Day 1 - Day 7)"
            desc_txt = "Target disalin otomatis dari Tab 1. Lengkapi persentase (0%-100%), Note & Deadline jika di bawah 100%, serta status justifikasi."
            btn_txt = "SIMPAN PROGRESS HARIAN"

        return ui.div(
            ui.div(
                ui.h4(title_txt, style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 4px 0;"),
                ui.p(desc_txt, style="color: #718096; font-size: 12px; margin: 0;"),
            ),
            ui.tags.button(
                ui.tags.i(class_="fa-solid fa-floppy-disk", style="margin-right: 6px;"), btn_txt,
                onclick="window.submitAllTargetDailyProgress();",
                style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; border: none; padding: 10px 18px; border-radius: 6px; font-weight: 800; font-size: 12px; cursor: pointer; box-shadow: 0 4px 10px rgba(16, 185, 129, 0.3);"
            ),
            style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1.25rem; flex-wrap: wrap; gap: 8px;"
        )

    # --------------------------------------------------------------------------
    # RENDER TAB 1: TABEL TARGET
    # --------------------------------------------------------------------------
    @render.ui
    def target_tab1_table_ui():
        targets = state.target_items_list()
        mode = state.target_mode()
        if not targets:
            periode_lbl = "PURE MONTHLY" if mode == "MONTHLY" else state.target_week()
            return ui.div(
                ui.p(f"Belum ada target {periode_lbl} untuk {state.target_divisi()} ({state.target_month()} {state.target_year()}). Silakan ketik isi target di atas.", style="color: #718096; font-style: italic; text-align: center; padding: 2rem;"),
                style="background: white; border-radius: 8px; border: 1px dashed #CBD5E0;"
            )

        rows = []
        for idx, t in enumerate(targets, start=1):
            t_id = t["id"]
            t_wk = str(t.get("target_week", "-"))
            is_m = (t_wk.strip().upper() == "MONTHLY")
            wk_badge = ui.tags.span(
                "MONTHLY" if is_m else t_wk,
                style=f"background: {'#D1FAE5' if is_m else '#EBF8FF'}; color: {'#065F46' if is_m else '#2B6CB0'}; font-weight: 800; padding: 3px 8px; border-radius: 4px; font-size: 11px;"
            )
            del_btn = ui.tags.button(
                ui.tags.i(class_="fa-solid fa-trash", style="color: #E53E3E;"),
                onclick=f"if(confirm('Hapus target ini beserta progressnya?')) Shiny.setInputValue('btn_delete_target_id', {t_id}, {{priority: 'event'}})",
                style="background: #FFF5F5; border: 1px solid #FEB2B2; padding: 6px 12px; border-radius: 6px; cursor: pointer;"
            )
            rows.append(ui.tags.tr(
                ui.tags.td(str(idx), style="text-align: center; font-weight: bold; width: 50px;"),
                ui.tags.td(ui.tags.span(t.get("sub_divisi", "-"), style="background: #E2E8F0; font-weight: 700; padding: 3px 8px; border-radius: 4px; font-size: 11px;"), style="text-align: center; width: 110px;"),
                ui.tags.td(wk_badge, style="text-align: center; width: 110px;"),
                ui.tags.td(f"{t.get('target_month', '')} {t.get('target_year', '')}", style="font-weight: 600; width: 140px;"),
                ui.tags.td(str(t.get("target_text", "-")), style="font-weight: 700; color: #1A202C;"),
                ui.tags.td(del_btn, style="text-align: center; width: 80px;")
            ))

        return ui.div(
            ui.tags.table(
                ui.tags.thead(ui.tags.tr(
                    ui.tags.th("NO", style="text-align: center;"),
                    ui.tags.th("DIVISI", style="text-align: center;"),
                    ui.tags.th("TARGET SET", style="text-align: center;"),
                    ui.tags.th("BULAN & TAHUN"),
                    ui.tags.th("DESKRIPSI TARGET KERJA"),
                    ui.tags.th("AKSI", style="text-align: center;")
                )),
                ui.tags.tbody(*rows),
                class_="custom-clean-table", style="width: 100%; border: 1px solid #CBD5E0; border-radius: 8px;"
            ),
            style="background: white; border-radius: 12px; border: 1px solid #E2E8F0; padding: 1rem; overflow-x: auto;"
        )

    # --------------------------------------------------------------------------
    # RENDER TAB 2: PROGRESS HARIAN (WEEKLY) & BULANAN (PURE MONTHLY)
    # --------------------------------------------------------------------------
    @render.ui
    def target_tab2_progress_ui():
        targets = state.target_items_list()
        daily_map = state.target_daily_map()
        mode = state.target_mode()

        if not targets:
            return ui.div(
                ui.p("Belum ada target pada periode ini. Silakan input target terlebih dahulu pada Tab 1.", style="color: #718096; font-style: italic; text-align: center; padding: 2rem;"),
                style="background: white; border-radius: 8px; border: 1px dashed #CBD5E0;"
            )

        pct_options = [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100]
        deadline_options = ["-", "1 Hari", "2 Hari", "3 Hari", "Akhir Bulan"]
        justifikasi_options = ["-", "JUSTIFIKASI CONFIRMED", "JUSTIFIKASI UNCONFIRMED"]

        def build_input_row(t_id, d, row_label):
            key = f"{t_id}_{d}"
            entry = daily_map.get(key, {})
            cur_achieve = safe_int(entry.get("achievement", 0))
            cur_note = entry.get("note", "")
            cur_dl = entry.get("deadline", "-")
            cur_just = entry.get("justifikasi", "-")

            sel_achieve = ui.tags.select(
                *[ui.tags.option(f"{p}%", value=str(p), selected=(p == cur_achieve)) for p in pct_options],
                id=f"achieve_{t_id}_{d}",
                class_="target-daily-input",
                data_tid=str(t_id),
                data_day=str(d),
                data_field="achievement",
                onchange=f"window.onDailyAchieveChange({t_id}, {d}, this.value)",
                style="padding: 4px 8px; border-radius: 6px; font-weight: 800; font-size: 12px; border: 1.5px solid #CBD5E0; background: #FEFCBF;"
            )

            is_below = (cur_achieve < 100 and cur_achieve > 0)
            input_note = ui.tags.input(
                id=f"note_{t_id}_{d}",
                type="text",
                value=cur_note,
                placeholder="Catatan kendala..." if is_below else "Catatan (Opsional)...",
                class_="target-daily-input",
                data_tid=str(t_id),
                data_day=str(d),
                data_field="note",
                style=f"width: 100%; min-width: 180px; padding: 4px 8px; font-size: 12px; border-radius: 6px; border: 1.5px solid {'#E53E3E' if is_below else '#CBD5E0'};"
            )

            sel_dl = ui.tags.select(
                *[ui.tags.option(dl, value=dl, selected=(dl == cur_dl)) for dl in deadline_options],
                id=f"dl_{t_id}_{d}",
                class_="target-daily-input",
                data_tid=str(t_id),
                data_day=str(d),
                data_field="deadline",
                style="padding: 4px 8px; border-radius: 6px; font-weight: 700; font-size: 12px; border: 1.5px solid #CBD5E0; background: white;"
            )

            sel_just = ui.tags.select(
                *[ui.tags.option(j, value=j, selected=(j == cur_just)) for j in justifikasi_options],
                id=f"just_{t_id}_{d}",
                class_="target-daily-input",
                data_tid=str(t_id),
                data_day=str(d),
                data_field="justifikasi",
                style=f"padding: 4px 8px; border-radius: 6px; font-weight: 800; font-size: 11.5px; border: 1.5px solid #CBD5E0; background: {'#C6F6D5' if cur_just == 'JUSTIFIKASI CONFIRMED' else ('#FED7D7' if cur_just == 'JUSTIFIKASI UNCONFIRMED' else 'white')};"
            )

            return ui.tags.tr(
                ui.tags.td(row_label, style="text-align: center; font-weight: 800; color: #2B6CB0; width: 120px;"),
                ui.tags.td(sel_achieve, style="text-align: center; width: 120px;"),
                ui.tags.td(input_note),
                ui.tags.td(sel_dl, style="text-align: center; width: 120px;"),
                ui.tags.td(sel_just, style="text-align: center; width: 220px;")
            )

        cards = []
        for idx, t in enumerate(targets, start=1):
            t_id = t["id"]
            t_text = t.get("target_text", "-")
            t_wk = str(t.get("target_week", "-"))

            if mode == "MONTHLY":
                row_items = [build_input_row(t_id, 1, f"{state.target_month()} {state.target_year()}")]
                hdr_col1 = "PERIODE"
                badge_lbl = f"Target Monthly #{idx}: "
                badge_col = "#059669"
            else:
                row_items = [build_input_row(t_id, d, f"Day {d}") for d in range(1, 8)]
                hdr_col1 = "HARI"
                badge_lbl = f"Target #{idx} [{t_wk}]: "
                badge_col = "#E50914"

            cards.append(ui.div(
                ui.div(
                    ui.span(badge_lbl, style=f"font-weight: 800; color: {badge_col}; font-size: 14px;"),
                    ui.span(t_text, style="font-weight: 700; color: #1A202C; font-size: 14px;"),
                    style="background: #EDF2F7; padding: 10px 14px; border-radius: 8px 8px 0 0; border: 1px solid #CBD5E0; border-bottom: none;"
                ),
                ui.tags.table(
                    ui.tags.thead(ui.tags.tr(
                        ui.tags.th(hdr_col1, style="text-align: center;"),
                        ui.tags.th("ACHIEVEMENT (%)", style="text-align: center;"),
                        ui.tags.th("NOTE / CATATAN KENDALA"),
                        ui.tags.th("DEADLINE", style="text-align: center;"),
                        ui.tags.th("STATUS JUSTIFIKASI", style="text-align: center;")
                    )),
                    ui.tags.tbody(*row_items),
                    class_="custom-clean-table", style="width: 100%; border: 1px solid #CBD5E0; border-radius: 0 0 8px 8px;"
                ),
                style="margin-bottom: 1.5rem;"
            ))

        js_submit = ui.tags.script("""
            window.onDailyAchieveChange = function(tid, day, val) {
                let noteInput = document.getElementById('note_' + tid + '_' + day);
                if (noteInput) {
                    let v = parseInt(val);
                    if (v > 0 && v < 100) {
                        noteInput.style.border = '1.5px solid #E53E3E';
                        noteInput.placeholder = 'Wajib isi kendala / catatan...';
                    } else {
                        noteInput.style.border = '1.5px solid #CBD5E0';
                        noteInput.placeholder = 'Catatan (Opsional)...';
                    }
                }
            };

            window.submitAllTargetDailyProgress = function() {
                let inputs = document.querySelectorAll('.target-daily-input');
                let map = {};
                inputs.forEach(function(el) {
                    let tid = el.getAttribute('data-tid');
                    let day = el.getAttribute('data-day');
                    let field = el.getAttribute('data-field');
                    let key = tid + '_' + day;
                    if (!map[key]) {
                        map[key] = { target_id: parseInt(tid), day_num: parseInt(day) };
                    }
                    if (field === 'achievement') map[key]['achievement_pct'] = parseInt(el.value) || 0;
                    else if (field === 'note') map[key]['note'] = el.value || '';
                    else if (field === 'deadline') map[key]['deadline_days'] = el.value || '-';
                    else if (field === 'justifikasi') map[key]['justifikasi_status'] = el.value || '-';
                });

                let payload = Object.values(map);
                window.showGlobalSpinner();
                Shiny.setInputValue('btn_save_target_daily_submit', payload, {priority: 'event'});
            };
        """)

        return ui.div(*cards, js_submit)

    # --------------------------------------------------------------------------
    # RENDER TAB 3: METRIC CARDS (ALL WEEK + MONTHLY AKUMULASI + PURE MONTHLY)
    # --------------------------------------------------------------------------
    @render.ui
    def target_tab3_metrics_ui():
        metrics = state.get_target_metrics_summary()
        mode = state.target_mode()
        cur_week = state.target_week()
        month = state.target_month()
        year = state.target_year()

        all_wk = metrics["all_week_accumulated"]
        pure_m = metrics["pure_monthly"]
        per_week = metrics["per_week"]
        active_m = metrics["active"]

        def get_pct_color(pct, has_data=True):
            if not has_data:
                return "#718096"
            return "#10B981" if pct >= 80 else ("#DD6B20" if pct >= 50 else "#E53E3E")

        # 1. 4 Kartu Utama Atas
        c_active = get_pct_color(active_m["avg_achievement_pct"], active_m["total_targets"] > 0)
        c_all_wk = get_pct_color(all_wk["avg_achievement_pct"], all_wk["total_targets"] > 0)
        c_pure_m = get_pct_color(pure_m["avg_achievement_pct"], pure_m["total_targets"] > 0)

        active_title = "🗓️ FILTER AKTIF: PURE MONTHLY" if mode == "MONTHLY" else f"📅 FILTER AKTIF: {cur_week.upper()}"

        top_cards = ui.div(
            dark_metric_box(
                active_title,
                f"{active_m['avg_achievement_pct']:.1f}% ({active_m['total_targets']} Target)" if active_m["total_targets"] > 0 else "0.0% (0 Target)",
                c_active
            ),
            dark_metric_box(
                "📊 MONTHLY (AKUMULASI ALL WEEK)",
                f"{all_wk['avg_achievement_pct']:.1f}% ({all_wk['total_targets']} Target)",
                c_all_wk
            ),
            dark_metric_box(
                "🎯 PURE MONTHLY (TARGET BULANAN)",
                f"{pure_m['avg_achievement_pct']:.1f}% ({pure_m['total_targets']} Target)" if pure_m["total_targets"] > 0 else "0.0% (0 Target)",
                c_pure_m
            ),
            dark_metric_box(
                "🛡️ JUSTIFIKASI (CONF / UNCONF)",
                f"{active_m['confirmed_count']} CONF | {active_m['unconfirmed_count']} UNCONF",
                "#3182CE"
            ),
            style="display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
        )

        # 2. Panel Rincian ALL WEEK (Week 1 s/d Week 5 + Akumulasi Bulanan)
        week_cards = []
        for w_name in ["Week 1", "Week 2", "Week 3", "Week 4", "Week 5"]:
            wm = per_week.get(w_name, {"total_targets": 0, "avg_achievement_pct": 0.0, "confirmed_count": 0, "unconfirmed_count": 0})
            has_t = wm["total_targets"] > 0
            w_pct = wm["avg_achievement_pct"]
            w_col = get_pct_color(w_pct, has_t)
            is_selected_w = (mode == "WEEKLY" and cur_week == w_name)

            week_cards.append(
                ui.div(
                    ui.div(
                        ui.span(w_name.upper(), style=f"font-size: 11px; font-weight: 800; color: {'#FFFFFF' if is_selected_w else '#A0AEC0'};"),
                        ui.span(f"{wm['total_targets']} Target", style="font-size: 10.5px; font-weight: 700; color: #CBD5E0; background: rgba(255,255,255,0.08); padding: 2px 6px; border-radius: 4px;"),
                        style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;"
                    ),
                    ui.div(
                        f"{w_pct:.1f}%" if has_t else "-",
                        style=f"font-size: 22px; font-weight: 900; color: {w_col}; line-height: 1.1; margin-bottom: 6px;"
                    ),
                    ui.div(
                        ui.div(style=f"width: {w_pct:.1f}%; height: 6px; background: {w_col}; border-radius: 4px;" if has_t else "display: none;"),
                        style="width: 100%; height: 6px; background: #2D3748; border-radius: 4px; overflow: hidden; margin-bottom: 6px;"
                    ),
                    ui.span(
                        f"Conf: {wm['confirmed_count']}h • Unconf: {wm['unconfirmed_count']}h" if has_t else "Belum ada target",
                        style="font-size: 10.5px; color: #718096; font-weight: 600;"
                    ),
                    style=f"background: #1A1D24; padding: 0.9rem 1rem; border-radius: 10px; border: {'2px solid #38BDF8' if is_selected_w else '1px solid #2D3748'}; border-top: 3.5px solid {w_col};"
                )
            )

        # Kartu ke-6: Total All Week & Rata-rata Week Aktif
        week_cards.append(
            ui.div(
                ui.div(
                    ui.span("ALL WEEK (MONTHLY ACC.)", style="font-size: 11px; font-weight: 800; color: #C5A059;"),
                    ui.span(f"{all_wk['active_weeks_count']}/5 Week", style="font-size: 10.5px; font-weight: 700; color: #FDE68A; background: rgba(197,160,89,0.18); padding: 2px 6px; border-radius: 4px;"),
                    style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;"
                ),
                ui.div(
                    f"{all_wk['avg_achievement_pct']:.1f}%" if all_wk["total_targets"] > 0 else "-",
                    style=f"font-size: 22px; font-weight: 900; color: {c_all_wk}; line-height: 1.1; margin-bottom: 6px;"
                ),
                ui.div(
                    ui.div(style=f"width: {all_wk['avg_achievement_pct']:.1f}%; height: 6px; background: {c_all_wk}; border-radius: 4px;" if all_wk["total_targets"] > 0 else "display: none;"),
                    style="width: 100%; height: 6px; background: #2D3748; border-radius: 4px; overflow: hidden; margin-bottom: 6px;"
                ),
                ui.span(
                    f"Avg Week Aktif: {all_wk['avg_active_weeks_pct']:.1f}% ({all_wk['total_targets']} Target)" if all_wk["total_targets"] > 0 else "Belum ada target weekly",
                    style="font-size: 10.5px; color: #CBD5E0; font-weight: 600;"
                ),
                style="background: #161920; padding: 0.9rem 1rem; border-radius: 10px; border: 1.5px solid #C5A059; border-top: 3.5px solid #C5A059;"
            )
        )

        all_week_panel = ui.div(
            ui.div(
                ui.h4(f"📆 Rekap Achievement ALL WEEK — {state.target_divisi()} ({month} {year})", style="font-size: 14px; font-weight: 800; color: #1A202C; margin: 0;"),
                ui.span("Akumulasi seluruh target Weekly menjadi capaian Monthly Weekly + perbandingan Pure Monthly", style="font-size: 11.5px; color: #718096; font-weight: 600;"),
                style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 6px; margin-bottom: 0.75rem;"
            ),
            ui.div(
                *week_cards,
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(175px, 1fr)); gap: 0.85rem; width: 100%;"
            ),
            style="background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 12px; padding: 1.15rem 1.25rem; margin-bottom: 1.25rem;"
        )

        return ui.div(top_cards, all_week_panel, style="width: 100%;")

    # --------------------------------------------------------------------------
    # RENDER TAB 3: READ-ONLY REPORT (WEEKLY & PURE MONTHLY)
    # --------------------------------------------------------------------------
    @render.ui
    def target_tab3_readonly_table_ui():
        metrics = state.get_target_metrics_summary()
        daily_map = state.target_all_month_daily_map() or {}
        mode = state.target_mode()
        cur_week = state.target_week()

        # Tentukan daftar target Weekly yang ditampilkan (Week terpilih atau All Week)
        if mode == "WEEKLY" and cur_week != "ALL WEEK":
            weekly_targets = [
                t for t in metrics["all_weekly_targets"]
                if str(t.get("target_week", "")).strip().upper() == cur_week.upper()
            ]
            weekly_title = f"📋 Laporan Target Weekly ({cur_week}) — Read-Only"
        else:
            week_order = {"WEEK 1": 1, "WEEK 2": 2, "WEEK 3": 3, "WEEK 4": 4, "WEEK 5": 5}
            weekly_targets = sorted(
                metrics["all_weekly_targets"],
                key=lambda x: (week_order.get(str(x.get("target_week", "")).strip().upper(), 99), safe_int(x.get("id"), 0))
            )
            weekly_title = "📋 Laporan Target Weekly (ALL WEEK) — Read-Only"

        monthly_targets = metrics["pure_monthly_targets"]

        def _render_just_badge(is_conf, is_unconf):
            if is_conf:
                return ui.span("CONFIRMED", style="background: #C6F6D5; color: #22543D; font-weight: 800; padding: 3px 8px; border-radius: 4px; font-size: 11px;")
            if is_unconf:
                return ui.span("UNCONFIRMED", style="background: #FED7D7; color: #9B2C2C; font-weight: 800; padding: 3px 8px; border-radius: 4px; font-size: 11px;")
            return ui.span("-", style="color: #A0AEC0;")

        # 1. Bagian Laporan Weekly
        if weekly_targets:
            total_w_cnt = len(weekly_targets)
            bobot_per_hari = 100.0 / (total_w_cnt * 7)
            weekly_cards = []
            for idx, t in enumerate(weekly_targets, start=1):
                t_id = t["id"]
                t_text = t.get("target_text", "-")
                t_wk = str(t.get("target_week", "-"))
                day_rows = []
                for d in range(1, 8):
                    entry = daily_map.get(f"{t_id}_{d}", {})
                    raw_achieve = entry.get("achievement")
                    achieve = safe_int(raw_achieve, 0) if raw_achieve is not None else 0
                    note = entry.get("note", "-")
                    deadline = entry.get("deadline", "-")
                    just = str(entry.get("justifikasi", "-")).strip().upper()
                    is_unconf = ("UNCONFIRMED" in just)
                    is_conf = ("CONFIRMED" in just and not is_unconf)

                    kontribusi = round((achieve / 100.0) * bobot_per_hari, 1)
                    max_bobot = round(bobot_per_hari, 1)

                    if is_conf and achieve < 100:
                        achieve_badge = ui.div(
                            ui.span(f"{achieve}% ➔ 100% ", style="color: #10B981; font-weight: 800; font-size: 13px;"),
                            ui.span(f"(Terkonfirmasi: +{max_bobot}% Penuh)", style="color: #047857; font-weight: 600; font-size: 11px; display: block;")
                        )
                    elif 0 < achieve < 100:
                        achieve_badge = ui.div(
                            ui.span(f"{achieve}% ", style="color: #DD6B20; font-weight: 800; font-size: 13px;"),
                            ui.span(f"(Kontribusi: +{kontribusi}% / {max_bobot}%)", style="color: #C05621; font-weight: 600; font-size: 11px; display: block;")
                        )
                    elif achieve == 100:
                        achieve_badge = ui.div(
                            ui.span("100% ", style="color: #10B981; font-weight: 800; font-size: 13px;"),
                            ui.span(f"(Sempurna: +{max_bobot}%)", style="color: #047857; font-weight: 600; font-size: 11px; display: block;")
                        )
                    else:
                        achieve_badge = ui.span("0% (Belum Berjalan)", style="color: #A0AEC0; font-weight: 600; font-size: 12px;")

                    day_rows.append(ui.tags.tr(
                        ui.tags.td(f"Day {d}", style="text-align: center; font-weight: 700; width: 80px;"),
                        ui.tags.td(achieve_badge, style="text-align: center; width: 280px;"),
                        ui.tags.td(note if note else "-"),
                        ui.tags.td(deadline if deadline else "-", style="text-align: center; width: 100px;"),
                        ui.tags.td(_render_just_badge(is_conf, is_unconf), style="text-align: center; width: 160px;")
                    ))

                weekly_cards.append(ui.div(
                    ui.div(
                        ui.span(f"Target #{idx} [{t_wk}]: ", style="font-weight: 800; color: #3182CE; font-size: 13.5px;"),
                        ui.span(t_text, style="font-weight: 700; color: #1A202C; font-size: 13.5px;"),
                        style="background: #F8FAFC; padding: 8px 14px; border-radius: 8px 8px 0 0; border: 1px solid #CBD5E0; border-bottom: none;"
                    ),
                    ui.tags.table(
                        ui.tags.thead(ui.tags.tr(
                            ui.tags.th("HARI", style="text-align: center;"),
                            ui.tags.th("PROGRESS HARIAN & KONTRIBUSI", style="text-align: center;"),
                            ui.tags.th("CATATAN KENDALA"),
                            ui.tags.th("DEADLINE", style="text-align: center;"),
                            ui.tags.th("JUSTIFIKASI", style="text-align: center;")
                        )),
                        ui.tags.tbody(*day_rows),
                        class_="custom-clean-table", style="width: 100%; border: 1px solid #CBD5E0; border-radius: 0 0 8px 8px;"
                    ),
                    style="margin-bottom: 1.25rem;"
                ))
            weekly_section = ui.div(
                ui.h4(weekly_title, style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
                *weekly_cards,
                style="background: white; border-radius: 12px; border: 1px solid #E2E8F0; padding: 1.25rem; margin-bottom: 1.25rem;"
            )
        else:
            weekly_section = ui.div(
                ui.h4(weekly_title, style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.5rem;"),
                ui.p("Belum ada data target Weekly untuk ditampilkan.", style="color: #718096; font-style: italic; text-align: center; padding: 1.25rem;"),
                style="background: white; border-radius: 12px; border: 1px dashed #CBD5E0; padding: 1.25rem; margin-bottom: 1.25rem;"
            )

        # 2. Bagian Laporan Pure Monthly
        if monthly_targets:
            bobot_m = 100.0 / len(monthly_targets)
            m_rows = []
            for idx, t in enumerate(monthly_targets, start=1):
                t_id = t["id"]
                t_text = t.get("target_text", "-")
                entry = daily_map.get(f"{t_id}_1", {})
                raw_achieve = entry.get("achievement")
                achieve = safe_int(raw_achieve, 0) if raw_achieve is not None else 0
                note = entry.get("note", "-")
                deadline = entry.get("deadline", "-")
                just = str(entry.get("justifikasi", "-")).strip().upper()
                is_unconf = ("UNCONFIRMED" in just)
                is_conf = ("CONFIRMED" in just and not is_unconf)

                kontrib_m = round((achieve / 100.0) * bobot_m, 1)
                max_m = round(bobot_m, 1)

                if is_conf and achieve < 100:
                    ach_ui = ui.div(
                        ui.span(f"{achieve}% ➔ 100% ", style="color: #10B981; font-weight: 800;"),
                        ui.span(f"(Terkonfirmasi: +{max_m}%)", style="color: #047857; font-size: 11px; display: block;")
                    )
                elif 0 < achieve < 100:
                    ach_ui = ui.div(
                        ui.span(f"{achieve}% ", style="color: #DD6B20; font-weight: 800;"),
                        ui.span(f"(Kontribusi: +{kontrib_m}% / {max_m}%)", style="color: #C05621; font-size: 11px; display: block;")
                    )
                elif achieve == 100:
                    ach_ui = ui.div(
                        ui.span("100% ", style="color: #10B981; font-weight: 800;"),
                        ui.span(f"(Sempurna: +{max_m}%)", style="color: #047857; font-size: 11px; display: block;")
                    )
                else:
                    ach_ui = ui.span("0% (Belum Berjalan)", style="color: #A0AEC0; font-weight: 600;")

                m_rows.append(ui.tags.tr(
                    ui.tags.td(str(idx), style="text-align: center; font-weight: bold; width: 50px;"),
                    ui.tags.td(t_text, style="font-weight: 700; color: #1A202C;"),
                    ui.tags.td(ach_ui, style="text-align: center; width: 230px;"),
                    ui.tags.td(note if note else "-"),
                    ui.tags.td(deadline if deadline else "-", style="text-align: center; width: 110px;"),
                    ui.tags.td(_render_just_badge(is_conf, is_unconf), style="text-align: center; width: 150px;")
                ))

            monthly_section = ui.div(
                ui.h4(f"🎯 Laporan Target Pure Monthly ({state.target_month()} {state.target_year()}) — Read-Only", style="font-size: 15px; font-weight: 800; color: #065F46; margin-bottom: 0.75rem;"),
                ui.tags.table(
                    ui.tags.thead(ui.tags.tr(
                        ui.tags.th("NO", style="text-align: center;"),
                        ui.tags.th("DESKRIPSI TARGET BULANAN MURNI"),
                        ui.tags.th("CAPAIAN & KONTRIBUSI", style="text-align: center;"),
                        ui.tags.th("CATATAN KENDALA"),
                        ui.tags.th("DEADLINE", style="text-align: center;"),
                        ui.tags.th("JUSTIFIKASI", style="text-align: center;")
                    )),
                    ui.tags.tbody(*m_rows),
                    class_="custom-clean-table", style="width: 100%; border: 1px solid #A7F3D0; border-radius: 8px;"
                ),
                style="background: white; border-radius: 12px; border: 1.5px solid #A7F3D0; padding: 1.25rem;"
            )
        else:
            monthly_section = ui.div(
                ui.h4(f"🎯 Laporan Target Pure Monthly ({state.target_month()} {state.target_year()}) — Read-Only", style="font-size: 15px; font-weight: 800; color: #065F46; margin-bottom: 0.5rem;"),
                ui.p("Belum ada target Pure Monthly untuk bulan ini. Ubah Target Set ke 'TARGET MONTHLY (Bulanan Murni)' di atas untuk menambahkan.", style="color: #718096; font-style: italic; text-align: center; padding: 1.25rem;"),
                style="background: white; border-radius: 12px; border: 1px dashed #A7F3D0; padding: 1.25rem;"
            )

        # Tampilkan sesuai mode yang aktif di atas agar fokus tetap rapi (keduanya selalu tersedia)
        if mode == "MONTHLY":
            return ui.div(monthly_section, weekly_section)
        return ui.div(weekly_section, monthly_section)

# ==========================================================================
    # BANNER DOWNLOAD MASTER REPORT CYCLE COUNT (DILENGKAPI TOMBOL OVERVIEW)
    # ==========================================================================
    @render.ui
    def cca_master_report_banner_ui():
        is_ready = state.cca_report_ready()
        status_txt = state.cca_report_status()
        sheet_cnt = state.cca_saved_sheets_count()

        bg_color = "#D1FAE5" if is_ready else "#F8FAFC"
        border_color = "#6EE7B7" if is_ready else "#CBD5E0"
        title_color = "#065F46" if is_ready else "#2D3748"
        desc_color = "#047857" if is_ready else "#718096"

        btn_dl = ui.download_button(
            "btn_dl_cca_master_all",
            ui.tags.span(
                ui.tags.i(class_="fa-solid fa-cloud-arrow-down", style="margin-right: 8px; font-size: 14px;"),
                f"DOWNLOAD FULL REPORT ({sheet_cnt} SHEET)" if is_ready else "DOWNLOAD BELUM TERSEDIA"
            ),
            style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border-radius: 8px; border: none; padding: 10px 20px; cursor: pointer; box-shadow: 0 4px 12px rgba(16, 185, 129, 0.3); font-size: 13px;" if is_ready else "background: #A0AEC0; color: white; font-weight: 800; border-radius: 8px; border: none; padding: 10px 20px; cursor: not-allowed; font-size: 13px;"
        )

        btn_overview = ui.tags.button(
            ui.tags.span(
                ui.tags.i(class_="fa-solid fa-chart-pie", style="margin-right: 8px; font-size: 14px;"),
                "📊 OVERVIEW ALL HASIL (VISUAL)"
            ),
            onclick="Shiny.setInputValue('btn_open_cca_overview_modal', Math.random(), {priority: 'event'});",
            style="background: #1A202C; color: #FFFFFF; font-weight: 800; border-radius: 8px; border: 1.5px solid #4A5568; padding: 10px 20px; cursor: pointer; font-size: 13px; box-shadow: 0 4px 12px rgba(0,0,0,0.15); display: inline-flex; align-items: center;"
        )

        return ui.div(
            ui.div(
                ui.div(
                    ui.h4("🏆 Master Report & Executive Overview (Cycle Count)", style=f"font-size: 16px; font-weight: 800; color: {title_color}; margin: 0 0 4px 0;"),
                    ui.p(status_txt, style=f"color: {desc_color}; font-weight: 700; font-size: 13px; margin: 0;"),
                ),
                ui.div(
                    btn_overview,
                    btn_dl,
                    style="display: flex; gap: 10px; align-items: center; flex-wrap: wrap;"
                ),
                style="display: flex; justify-content: space-between; align-items: center; width: 100%; flex-wrap: wrap; gap: 12px;"
            ),
            style=f"background: {bg_color}; border: 1.5px solid {border_color}; padding: 1.25rem 1.5rem; border-radius: 12px; margin-top: 1rem; margin-bottom: 1.25rem; box-shadow: 0 2px 8px rgba(0,0,0,0.04);"
        )

    # ==========================================================================
    # BANNER DOWNLOAD MASTER REPORT STOCK OPNAME (DILENGKAPI TOMBOL OVERVIEW)
    # ==========================================================================
    @render.ui
    def so_master_report_banner_ui():
        is_ready = state.so_report_ready()
        status_txt = state.so_report_status()
        sheet_cnt = state.so_saved_sheets_count()

        bg_color = "#D1FAE5" if is_ready else "#F8FAFC"
        border_color = "#6EE7B7" if is_ready else "#CBD5E0"
        title_color = "#065F46" if is_ready else "#2D3748"
        desc_color = "#047857" if is_ready else "#718096"

        btn_dl = ui.download_button(
            "btn_dl_so_master_all",
            ui.tags.span(
                ui.tags.i(class_="fa-solid fa-cloud-arrow-down", style="margin-right: 8px; font-size: 14px;"),
                f"DOWNLOAD FULL REPORT ({sheet_cnt} SHEET)" if is_ready else "DOWNLOAD BELUM TERSEDIA"
            ),
            style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border-radius: 8px; border: none; padding: 10px 20px; cursor: pointer; box-shadow: 0 4px 12px rgba(16, 185, 129, 0.3); font-size: 13px;" if is_ready else "background: #A0AEC0; color: white; font-weight: 800; border-radius: 8px; border: none; padding: 10px 20px; cursor: not-allowed; font-size: 13px;"
        )

        btn_overview = ui.tags.button(
            ui.tags.span(
                ui.tags.i(class_="fa-solid fa-chart-pie", style="margin-right: 8px; font-size: 14px;"),
                "📊 OVERVIEW ALL HASIL (VISUAL)"
            ),
            onclick="Shiny.setInputValue('btn_open_so_overview_modal', Math.random(), {priority: 'event'});",
            style="background: #1A202C; color: #FFFFFF; font-weight: 800; border-radius: 8px; border: 1.5px solid #4A5568; padding: 10px 20px; cursor: pointer; font-size: 13px; box-shadow: 0 4px 12px rgba(0,0,0,0.15); display: inline-flex; align-items: center;"
        )

        return ui.div(
            ui.div(
                ui.div(
                    ui.h4("🏆 Master Report & Executive Overview (Stock Opname)", style=f"font-size: 16px; font-weight: 800; color: {title_color}; margin: 0 0 4px 0;"),
                    ui.p(status_txt, style=f"color: {desc_color}; font-weight: 700; font-size: 13px; margin: 0;"),
                ),
                ui.div(
                    btn_overview,
                    btn_dl,
                    style="display: flex; gap: 10px; align-items: center; flex-wrap: wrap;"
                ),
                style="display: flex; justify-content: space-between; align-items: center; width: 100%; flex-wrap: wrap; gap: 12px;"
            ),
            style=f"background: {bg_color}; border: 1.5px solid {border_color}; padding: 1.25rem 1.5rem; border-radius: 12px; margin-top: 1rem; margin-bottom: 1.25rem; box-shadow: 0 2px 8px rgba(0,0,0,0.04);"
        )

    # ==========================================================================
    # EVENT LISTENER: POP-UP EXECUTIVE VISUAL OVERVIEW
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.btn_open_cca_overview_modal)
    def _open_cca_overview():
        from views import render_executive_overview_modal
        
        # [KODE ASLI ANDA] Ambil Qty Miss Location Murni dari Setup Real+ (Rak ke Rak)
        df_setup = getattr(state, '_raw_df_cca_setup_real', pd.DataFrame())
        if hasattr(state, '_raw_df_cca_setup_real') and not state._raw_df_cca_setup_real.empty and 'QUANTITY' in state._raw_df_cca_setup_real.columns:
            q_miss = int(state._raw_df_cca_setup_real['QUANTITY'].sum())
            sku_miss = state._raw_df_cca_setup_real['SKU'].nunique()
        else:
            q_miss = state.cca_qty_miss_loc()
            sku_miss = state.cca_sku_miss_loc()

        # [DITAMBAHKAN] Poin 1 & 2: Hitung Total Unique BIN, Unique SKU, dan Total QTY Scan
        df_scan = getattr(state, '_raw_df_cca_scan', pd.DataFrame())
        scan_bin_count = 0
        scan_sku_count = 0
        scan_qty_total = 0
        if not df_scan.empty:
            col_b = df_scan.columns[0]
            col_s = df_scan.columns[1] if df_scan.shape[1] > 1 else df_scan.columns[0]
            col_q = 'QTY_SCAN' if 'QTY_SCAN' in df_scan.columns else (df_scan.columns[2] if df_scan.shape[1] > 2 else None)
            scan_bin_count = df_scan[col_b].nunique()
            scan_sku_count = df_scan[col_s].nunique()
            if col_q:
                scan_qty_total = int(pd.to_numeric(df_scan[col_q], errors='coerce').fillna(0).sum())

        # [DITAMBAHKAN] Poin 2: Total QTY System dari file Stock System (kolom J / index 9)
        df_stock = getattr(state, '_raw_df_cca_stock', pd.DataFrame())
        sys_qty_total = 0
        if not df_stock.empty:
            col_q_sys = next((c for c in df_stock.columns if any(k in str(c).upper() for k in ['QTY SYSTEM', 'QTY SYS', 'SYSTEM QTY'])), None)
            if col_q_sys is None and df_stock.shape[1] > 9:
                col_q_sys = df_stock.columns[9]
            if col_q_sys:
                sys_qty_total = int(pd.to_numeric(df_stock[col_q_sys], errors='coerce').fillna(0).sum())

        # [TAMBAHKAN] Analisa Penyebab Miss Location Khusus Surabaya (Cek Supabase)
        selected_branch = str(state.cca_branch_selected() or "").strip().upper()
        sby_root_cause = None
        if selected_branch == "SURABAYA":
            sby_root_cause = state.analyze_surabaya_missloc_root_cause()

        data_m = {
            # --- Key Asli Anda Tetap Utuh ---
            "q_real_init": state.cca_qty_real_plus(),
            "q_sys_init": state.cca_qty_sys_plus(),
            "q_miss_loc": q_miss,                   # <-- Murni Rak ke Rak
            "sku_miss_loc": sku_miss,               # <-- Murni SKU Rak ke Rak
            "q_need_adj": state.cca_qty_need_adj(),
            "sku_need_adj": state.cca_sku_need_adj(),
            "q_karantina": state.cca_qty_karantina(),
            "sku_karantina": state.cca_sku_karantina(),
            # --- Tambahan Baru ---
            "scan_bin_count": scan_bin_count,
            "scan_sku_count": scan_sku_count,
            "scan_qty_total": scan_qty_total,
            "sys_qty_total": sys_qty_total,
            "df_setup_real": df_setup,
            "sby_root_cause": sby_root_cause
        }
        modal_content = render_executive_overview_modal("Cycle Count", state.cca_branch_selected() or "SURABAYA", data_m)
        ui.modal_show(ui.modal(
            modal_content,
            title=ui.div(ui.tags.i(class_="fa-solid fa-chart-line", style="color: #C5A059; margin-right: 8px;"), "Executive Summary: Cycle Count Analyzer"),
            size="xl",
            easy_close=True,
            footer=ui.modal_button("Tutup", class_="btn-red-gradient")
        ))
    @reactive.Effect
    @reactive.event(input.btn_open_so_overview_modal)
    def _open_so_overview():
        from views import render_executive_overview_modal
        
        # [KODE ASLI ANDA]
        q_need_so = int(state._raw_df_so_mult['QTY SO'].sum()) if hasattr(state, '_raw_df_so_mult') and not state._raw_df_so_mult.empty and 'QTY SO' in state._raw_df_so_mult.columns else 0
        sku_need_so = state._raw_df_so_mult.shape[0] if hasattr(state, '_raw_df_so_mult') and not state._raw_df_so_mult.empty else 0

        val_adj_p = int(round(state.so_adj_val_p()))
        val_adj_m = int(round(abs(state.so_adj_val_m())))
        val_adj_net = int(round(state.so_adj_val_net()))

        if val_adj_p == 0 and not state._raw_df_so_mult.empty:
            col_hb = next((c for c in state._raw_df_so_mult.columns if any(k in str(c).upper() for k in ['HARGA BELI', 'COGS', 'BELI'])), None)
            col_q = next((c for c in state._raw_df_so_mult.columns if 'QTY' in str(c).upper()), None)
            if col_hb and col_q:
                val_adj_p = int((pd.to_numeric(state._raw_df_so_mult[col_q], errors='coerce').fillna(0) * pd.to_numeric(state._raw_df_so_mult[col_hb], errors='coerce').fillna(0)).sum())

        if val_adj_net == 0 and (val_adj_p > 0 or val_adj_m > 0):
            val_adj_net = val_adj_p - val_adj_m

        # [DITAMBAHKAN] Poin 1 & 2: Hitung Total Unique BIN, Unique SKU, dan Total QTY Scan SO
        df_scan = getattr(state, '_raw_df_so_scan', pd.DataFrame())
        scan_bin_count = 0
        scan_sku_count = 0
        scan_qty_total = 0
        if not df_scan.empty:
            col_b = df_scan.columns[0]
            col_s = df_scan.columns[1] if df_scan.shape[1] > 1 else df_scan.columns[0]
            col_q = 'QTY_SCAN' if 'QTY_SCAN' in df_scan.columns else (df_scan.columns[2] if df_scan.shape[1] > 2 else None)
            scan_bin_count = df_scan[col_b].nunique()
            scan_sku_count = df_scan[col_s].nunique()
            if col_q:
                scan_qty_total = int(pd.to_numeric(df_scan[col_q], errors='coerce').fillna(0).sum())

        # [DITAMBAHKAN] Poin 2: Total QTY System dari file Stock System SO
        df_stock = getattr(state, '_raw_df_so_stock', pd.DataFrame())
        sys_qty_total = 0
        if not df_stock.empty:
            col_q_sys = next((c for c in df_stock.columns if any(k in str(c).upper() for k in ['QTY SYSTEM', 'QTY SYS', 'SYSTEM QTY'])), None)
            if col_q_sys is None and df_stock.shape[1] > 9:
                col_q_sys = df_stock.columns[9]
            if col_q_sys:
                sys_qty_total = int(pd.to_numeric(df_stock[col_q_sys], errors='coerce').fillna(0).sum())

        # [DITAMBAHKAN] Poin 3: Ambil Setup Real + (Step 2)
        df_setup = getattr(state, '_raw_df_so_setup_real', pd.DataFrame())
        if df_setup.empty and hasattr(state, '_raw_df_so_setup4'):
            df_setup = getattr(state, '_raw_df_so_setup4', pd.DataFrame())

        data_m = {
            # --- Key Asli Anda Tetap Utuh ---
            "q_real_init": state.so_qty_real_plus(),
            "q_sys_init": state.so_qty_sys_plus(),
            "q_miss_loc": state.so_qty_miss_loc(),
            "sku_miss_loc": state.so_sku_miss_loc(),
            "q_need_adj": state.so_adj_qty_p() if state.so_adj_qty_p() > 0 else q_need_so,
            "sku_need_adj": sku_need_so,
            "q_karantina": state.so_qty_karantina(),
            "sku_karantina": state.so_sku_karantina(),
            "val_adj_p": val_adj_p,
            "val_adj_m": val_adj_m,
            "val_adj_net": val_adj_net,
            # --- Tambahan Baru ---
            "scan_bin_count": scan_bin_count,
            "scan_sku_count": scan_sku_count,
            "scan_qty_total": scan_qty_total,
            "sys_qty_total": sys_qty_total,
            "df_setup_real": df_setup
        }

        modal_content = render_executive_overview_modal("Stock Opname", input.so_branch() if "so_branch" in input else "SURABAYA", data_m)
        ui.modal_show(ui.modal(
            modal_content,
            title=ui.div(ui.tags.i(class_="fa-solid fa-chart-line", style="color: #C5A059; margin-right: 8px;"), "Executive Summary: Stock Opname Analyzer"),
            size="xl",
            easy_close=True,
            footer=ui.modal_button("Tutup", class_="btn-red-gradient")
        ))

    # ==========================================================================
    # FDR CONTROLLER & ACTION HANDLERS (2 TAB: TERLAMA->TERBARU & GABUNGAN MANIFEST)
    # ==========================================================================
    @render.ui
    def fdr_gsheet_status_ui():
        last_ts = state.fdr_last_sync_time()
        if last_ts == "-":
            return ui.div()
        return ui.span(
            f"Last Sync: {last_ts}",
            style="font-size: 11.5px; font-weight: 700; color: #718096;"
        )

    @render.ui
    def fdr_store_filter_ui():
        stores = state.fdr_store_list() or []
        with reactive.isolate():
            cur_store = state.fdr_filter_store()

        opts = [("SEMUA", "SEMUA STORE (GABUNGAN)")] + [(s, s) for s in stores]
        return ui.div(
            ui.span("🏪 Filter Store:", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 3px; display: block;"),
            ui.tags.select(
                *[ui.tags.option(lbl, value=val, selected=(val == cur_store)) for val, lbl in opts],
                id="fdr_store_select",
                onchange="Shiny.setInputValue('change_fdr_store', this.value, {priority: 'event'})",
                style="padding: 8px 12px; border-radius: 8px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12.5px; background: white; cursor: pointer; min-width: 280px; max-width: 420px;"
            ),
            style="display: flex; flex-direction: column;"
        )

    @reactive.Effect
    @reactive.event(input.btn_sync_fdr_spreadsheet)
    async def _sync_fdr_spreadsheet():
        succ, msg = await state.load_fdr_from_gsheet_async(force_refresh=True)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            state.show_success_modal.set(True)
            ui.notification_show(f"✅ {msg}", type="message", duration=4)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @reactive.Effect
    @reactive.event(input.change_fdr_store)
    def _on_fdr_store_change():
        state.fdr_filter_store.set(input.change_fdr_store() or "SEMUA")
        if state.fdr_processed():
            state.apply_fdr_filters()

    @render.ui
    def fdr_results_container():
        if not state.fdr_processed():
            return ui.div(
                ui.div(
                    ui.tags.i(class_="fa-solid fa-cloud-arrow-down", style="font-size: 32px; color: #10B981; margin-bottom: 10px;"),
                    ui.h4("Data FDR Belum Dimuat", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 6px 0;"),
                    ui.p("Klik tombol 'SYNC DATA SPREADSHEET' di atas untuk menarik data WAITING_ONLINE & DONE_ONLINE.", style="color: #718096; font-size: 13px; margin: 0;"),
                    style="text-align: center; padding: 3rem 1.5rem;"
                ),
                style="background: white; border-radius: 12px; border: 2px dashed #CBD5E0;"
            )

        tot_unique = state.fdr_total_unique()
        wait_cnt = state.fdr_total_order()
        done_cnt = state.fdr_done_online_cnt()
        due_today_cnt = state.fdr_due_today_cnt()

        # Baris Metrik Utama (Tanpa "Memenuhi FDR")
        summary_cards = ui.div(
            dark_metric_box("📦 TOTAL BELUM MANIFEST (GABUNGAN)", f"{tot_unique:,} ORDER", "#C5A059"),
            dark_metric_box("⏳ WAITING ONLINE (TAB 1)", f"{wait_cnt:,} ORDER", "#3182CE"),
            dark_metric_box("📦 DONE ONLINE (BELUM MANIFEST)", f"{done_cnt:,} ORDER", "#38BDF8"),
            dark_metric_box("⚡ WAJIB MANIFEST & DROP HARI INI", f"{due_today_cnt:,} ORDER", "#F59E0B"),
            style="display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
        )

        urgency_cards = ui.div(
            dark_metric_box("🚨 OVERDUE (LEWAT TARGET)", f"{state.fdr_overdue():,} ORDER", "#E53E3E"),
            dark_metric_box("🔥 KRITIS (< 1 JAM)", f"{state.fdr_critical():,} ORDER", "#DD6B20"),
            dark_metric_box("⚠️ MENENGAH (1-3 JAM)", f"{state.fdr_warning():,} ORDER", "#ECC94B"),
            dark_metric_box("🟢 NORMAL (> 3 JAM)", f"{state.fdr_normal():,} ORDER", "#10B981"),
            style="display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
        )

        # TAB 1: Pesanan Terlama -> Terbaru (KHUSUS WAITING ONLINE)
        tab1_timeline = ui.div(
            ui.div(
                ui.div(
                    ui.h4("📋 Daftar Pesanan Waiting Online (Terlama ➔ Terbaru)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 2px 0;"),
                    ui.p("Khusus pesanan yang masih WAITING_ONLINE diurutkan dari ORDER_TIME terlama ke terbaru. Jika pesanan sudah bergeser ke DONE_ONLINE, otomatis hilang dari daftar ini.", style="color: #718096; font-size: 12px; margin: 0;")
                ),
                ui.download_button(
                    "btn_dl_fdr_report",
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px;"), "DOWNLOAD EXCEL (.XLSX)"),
                    style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer; font-size: 12px; box-shadow: 0 2px 6px rgba(16,185,129,0.3);"
                ),
                style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem; flex-wrap: wrap; gap: 8px;"
            ),
            render_clean_table(state.df_fdr_timeline_headers(), state.df_fdr_timeline_rows(), "tbl_fdr_timeline"),
            style="padding: 0.5rem 0;"
        )

        # TAB 2: Target Manifest & Overdue (GABUNGAN WAITING + DONE ONLINE)
        tab2_manifest = ui.div(
            ui.div(
                ui.div(
                    ui.h4("⚡ Target Manifest & Overdue (Gabungan Waiting + Done Online)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 2px 0;"),
                    ui.p("Gabungan unik WAITING_ONLINE & DONE_ONLINE (jika order sama, otomatis diambil dari DONE_ONLINE). Diurutkan dari yang sudah OVERDUE dan yang paling cepat wajib di-manifest & drop hari ini.", style="color: #718096; font-size: 12px; margin: 0;")
                ),
                ui.download_button(
                    "btn_dl_fdr_report",
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px;"), "DOWNLOAD EXCEL (.XLSX)"),
                    style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer; font-size: 12px; box-shadow: 0 2px 6px rgba(16,185,129,0.3);"
                ),
                style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem; flex-wrap: wrap; gap: 8px;"
            ),
            render_clean_table(state.df_fdr_headers(), state.df_fdr_rows(), "tbl_fdr_manifest"),
            style="padding: 0.5rem 0;"
        )

        content_area = ui.div(
            ui.navset_card_tab(
                ui.nav_panel(f"📋 1. DAFTAR PESANAN (OLDEST TO NEWEST) ({wait_cnt:,})", tab1_timeline),
                ui.nav_panel(f"🚚 2. TARGET MANIFEST ({tot_unique:,})", tab2_manifest),
                id="fdr_results_navset"
            ),
            style="background: white; padding: 1.25rem; border-radius: 12px; border: 1px solid #E2E8F0;"
        )

        return ui.div(
            ui.hr(style="margin: 1.5rem 0; border-color: #CBD5E0;"),
            ui.h4("📋 MONITOR TARGET MANIFEST & ANTREAN ORDER", style="font-size: 16px; color: #010B13; font-weight: 800; margin-bottom: 1rem;"),
            summary_cards,
            urgency_cards,
            content_area,
            style="width: 100%;"
        )

    @render.download(
        filename=lambda: f"FDR_MANIFEST_MONITOR_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    )
    def btn_dl_fdr_report():
        sheets_list = [
            ("1_WAITING_TERLAMA_TERBARU", getattr(state, "_raw_df_fdr_timeline", pd.DataFrame())),
            ("2_TARGET_MANIFEST_GABUNGAN", getattr(state, "_raw_df_fdr", pd.DataFrame())),
        ]
        yield build_full_report_bytes(sheets_list)

    # ==========================================================================
    # CYCLE COUNT ANALYZER: EVENT DROPDOWN CABANG & TUJUAN BERTINGKAT
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.change_cca_branch)
    def _on_change_cca_branch():
        br = input.change_cca_branch()
        state.cca_branch_selected.set(br)
        if br and br != "":
            # Tarik unique BIN dari database untuk semua cabang termasuk Surabaya & Malang
            state.load_bins_from_stock_cache(br)

    @reactive.Effect
    @reactive.event(input.change_cca_tujuan)
    def _on_change_cca_tujuan():
        val = input.change_cca_tujuan()
        state.cca_tujuan.set(val)

    @render.ui
    def cca_dynamic_branch_options_ui():
        br = state.cca_branch_selected()
        
        list_sub_kat = [
            "BAG", "BALL", "BASELAYER", "BOTTLE", "CLEANNING & CARE", "EXTRA SHOES", 
            "HARDWARE", "JACKET", "JERSEY", "LOWER BODY", "NUTRITION", "OTHER", 
            "OTHERS", "PANTS", "RACKET", "SANDALS", "SET APPAREL", "SHIRT", 
            "SHOES", "SHORT", "SWLM", "UKNOWN SC", "UNDERLAYER", "UPPER BODY"
        ]
        list_brand = [
            "MILLS", "ORTUSEIGHT", "SPECS", "ARDILES", "NINETEN", "LYCAN", 
            "PATROBAS", "PIERO", "PORTO", "BRODO", "JACK IDN", "JOHNSON", 
            "NOIJ", "VENTELA", "DESLE", "LEAGUE", "UNERD", "CALCI", 
            "HUNDRED", "FIXCH", "YONEX", "NIKE", "AZA", "ASICS", 
            "EAGLE", "PUMA", "KARGE", "GUMI", "ZUMA", "MILESTONE", 
            "WEIDENMANN", "DIADORA", "HEIDEN HERITAGE", "LOTTO", "KRONIKEL", 
            "ADIDAS", "VOOLA", "RECOIR", "MIZUNO", "UNKNOWN", "WARRIOR", "AVO", "KANKY"
        ]

        # 🛑 Jika cabang belum dipilih sama sekali
        if not br or br == "":
            return ui.div(
                ui.p("⚠️ Silakan pilih Cabang di atas terlebih dahulu.", 
                     style="color: #DD6B20; font-weight: bold; font-style: italic; background: #FFFFF0; border: 1px solid #F6E05E; padding: 1rem; border-radius: 8px; text-align: center;")
            )

        # 🏢 SEMUA CABANG WAJIB PILIH TUJUAN (TIDAK ADA LAGI BYPASS SURABAYA/MALANG)
        tujuan_cur = state.cca_tujuan()
        
        tujuan_box = ui.div(
            ui.div(
                ui.span("🎯 Tujuan Cycle Count (Wajib):", style="font-weight: 800; color: #E50914; font-size: 13px; margin-bottom: 4px; display: block;"),
                ui.tags.select(
                    ui.tags.option("-- Silakan Pilih Tujuan Cycle Count --", value="", selected=(not tujuan_cur or tujuan_cur == "")),
                    ui.tags.option("TRIAL / LATIHAN", value="TRIAL / LATIHAN", selected=(tujuan_cur == "TRIAL / LATIHAN")),
                    ui.tags.option("ON SCHEDULE CC", value="ON SCHEDULE CC", selected=(tujuan_cur == "ON SCHEDULE CC")),
                    id="cca_tujuan_select_input",
                    onchange="Shiny.setInputValue('change_cca_tujuan', this.value, {priority: 'event'})",
                    style="padding: 10px 14px; border-radius: 8px; border: 2px solid #CBD5E0; font-weight: 800; font-size: 13px; background: white; cursor: pointer; width: 100%;"
                ),
                style="margin-bottom: 0.5rem;"
            )
        )

        # 🛑 Jika TUJUAN BELUM DIPILIH: Tahan di dropdown tujuan saja
        if not tujuan_cur or tujuan_cur == "":
            return ui.div(
                tujuan_box,
                ui.p("⚠️ Silakan tentukan Tujuan Cycle Count di atas untuk membuka filter dan uploader.", 
                     style="color: #DD6B20; font-weight: 600; font-size: 12px; margin-top: 6px; font-style: italic;")
            )

        # 🌟 JIKA TUJUAN SUDAH DIPILIH: Tampilkan filter lengkap
        schedule_bin_selector = ui.div()
        if tujuan_cur == "ON SCHEDULE CC":
            bins_from_db = state.cca_available_bins_from_db()
            schedule_bin_selector = ui.div(
                ui.span(f"🏭 Pilih BIN Yang Akan Di-Cycle Count (Ditarik dari database - {len(bins_from_db)} BIN ditemukan):", 
                        style="font-weight: 800; color: #10B981; font-size: 12px; margin-bottom: 4px; display: block;"),
                ui.input_selectize(
                    "cca_target_bins_select", None, 
                    choices=bins_from_db, 
                    multiple=True, 
                    width="100%"
                ),
                style="background: #F0FDF4; border: 1.5px dashed #86EFAC; padding: 1rem; border-radius: 8px; margin-bottom: 1rem;"
            )

        filter_sub_brand_bin = ui.div(
            ui.div(ui.input_selectize("cca_sub_kat", "📁 Sub Kategori:", choices=list_sub_kat, multiple=True, width="100%"), style="flex: 1; min-width: 180px;"),
            ui.div(ui.input_selectize("cca_brand", "🏷️ Brand:", choices=list_brand, multiple=True, width="100%"), style="flex: 1; min-width: 180px;"),
            ui.div(ui.output_ui("cca_bin_sys_ui"), style="flex: 1; min-width: 180px;"),
            style="display: flex; gap: 1rem; width: 100%; flex-wrap: wrap; margin-top: 0.5rem;"
        )

        return ui.div(
            tujuan_box,
            schedule_bin_selector,
            filter_sub_brand_bin
        )

    # Sinkronisasi BIN Terpilih
    @reactive.Effect
    def _on_cca_target_bins_change():
        if "cca_target_bins_select" in input and input.cca_target_bins_select() is not None:
            state.cca_target_bins_schedule.set(list(input.cca_target_bins_select()))

    # ==========================================================================
    # CYCLE COUNT MONITORING: CONTROLLER & EVENT LISTENERS
    # ==========================================================================

    # Auto-load saat menu Cycle Count Monitoring dibuka pertama kali
    @reactive.Effect
    def _auto_load_ccm_on_menu():
        if state.main_menu() in ["Cycle Count Monitoring", "cycle_count_monitoring", "cycle-count-monitoring"]:
            if not state.ccm_processed():
                state.load_cycle_count_monitoring_data()

    # 🔒 Handler PIN SPV Logistic untuk Upload & Hapus Jadwal
    @reactive.Effect
    @reactive.event(input.btn_verify_ccm_spv_pin)
    def _on_verify_ccm_spv_pin():
        pin_val = input.btn_verify_ccm_spv_pin()
        succ, msg = state.verify_ccm_spv_pin(pin_val)
        if succ:
            ui.notification_show(msg, type="message", duration=4)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @reactive.Effect
    @reactive.event(input.btn_lock_ccm_spv_pin)
    def _on_lock_ccm_spv_pin():
        state.lock_ccm_spv_upload()
        ui.notification_show("🔒 Akses Upload Jadwal SPV Logistic dikunci kembali.", type="warning", duration=3)

    @render.ui
    def ccm_spv_upload_gate_ui():
        if not state.ccm_upload_unlocked():
            return ui.div(
                ui.div(
                    ui.div(
                        ui.tags.i(class_="fa-solid fa-lock", style="color: #B7791F; font-size: 20px; margin-right: 12px;"),
                        ui.div(
                            ui.h5("🔒 Upload Jadwal Terkunci (Khusus Tim Logistik)", style="font-size: 14px; font-weight: 800; color: #744210; margin: 0 0 2px 0;"),
                            ui.p("Akses Khusus. Silahkan hubungi Logistik Area.", style="font-size: 12px; color: #975A16; margin: 0;")
                        ),
                        style="display: flex; align-items: center;"
                    ),
                    style="margin-bottom: 12px;"
                ),
                ui.div(
                    ui.tags.input(
                        id="ccm_spv_pin_input",
                        name="spv_logistic_pin_nocache",
                        type="password",
                        value="",
                        autocomplete="new-password",
                        data_lpignore="true",
                        readonly=True,
                        onfocus="this.removeAttribute('readonly');",
                        placeholder="Masukkan PIN ...",
                        onkeydown="if (event.key === 'Enter') { event.preventDefault(); document.getElementById('btn_unlock_ccm_spv').click(); }",
                        style="flex: 1; min-width: 220px; padding: 9px 14px; border-radius: 8px; border: 1.5px solid #D69E2E; font-size: 13px; font-weight: 700; background: #FFFFFF; outline: none;"
                    ),
                    ui.tags.button(
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-unlock-keyhole", style="margin-right: 6px;"), "BUKA AKSES UPLOAD"),
                        id="btn_unlock_ccm_spv",
                        type="button",
                        onclick="Shiny.setInputValue('btn_verify_ccm_spv_pin', document.getElementById('ccm_spv_pin_input').value, {priority: 'event'});",
                        class_="btn-red-gradient",
                        style="padding: 9px 18px; font-size: 12.5px; white-space: nowrap;"
                    ),
                    style="display: flex; gap: 10px; align-items: center; flex-wrap: wrap;"
                ),
                ui.tags.script("""
                    setTimeout(function() {
                        let el = document.getElementById('ccm_spv_pin_input');
                        if (el) el.value = '';
                    }, 50);
                """),
                style="background: #FEFCBF; border: 1.5px solid #F6E05E; border-radius: 10px; padding: 1.15rem 1.25rem;"
            )

        return ui.div(
            ui.div(
                ui.div(
                    ui.tags.i(class_="fa-solid fa-shield-check", style="color: #059669; font-size: 16px; margin-right: 8px;"),
                    ui.span("🔓 Mode SPV Logistic Aktif — Upload & Kelola Jadwal Terbuka", style="font-weight: 800; font-size: 12.5px; color: #065F46;"),
                    style="display: flex; align-items: center;"
                ),
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-lock", style="margin-right: 5px;"), "Kunci Kembali"),
                    type="button",
                    onclick="Shiny.setInputValue('btn_lock_ccm_spv_pin', Math.random(), {priority: 'event'});",
                    style="background: #FFFFFF; color: #065F46; border: 1.5px solid #6EE7B7; border-radius: 6px; padding: 5px 12px; font-size: 11.5px; font-weight: 800; cursor: pointer;"
                ),
                style="display: flex; justify-content: space-between; align-items: center; background: #D1FAE5; border: 1px solid #6EE7B7; padding: 8px 14px; border-radius: 8px; margin-bottom: 1rem; flex-wrap: wrap; gap: 8px;"
            ),
            custom_uploader_box("uploader_ccm_schedule", "Pilih File Jadwal (.xlsx / .csv)"),
            ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-cloud-arrow-up", style="margin-right: 6px;"), "SIMPAN JADWAL KE SUPABASE"),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_submit_ccm_schedule', Math.random(), {priority: 'event'})",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
            )
        )

    # 🌟 1. Menangani Tombol "SINKRONISASI MONITORING" di pojok kanan atas
    @reactive.Effect
    @reactive.event(input.btn_refresh_ccm_data)
    def _on_ccm_refresh_btn():
        succ, msg = state.load_cycle_count_monitoring_data()
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            state.show_success_modal.set(True)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)
    @reactive.Effect
    @reactive.event(input.change_ccm_branch)
    def _on_ccm_br_chg():
        state.ccm_branch.set(input.change_ccm_branch())
        state.load_cycle_count_monitoring_data()

    @reactive.Effect
    @reactive.event(input.change_ccm_month)
    def _on_ccm_mo_chg():
        state.ccm_month.set(input.change_ccm_month())
        state.load_cycle_count_monitoring_data()

    @reactive.Effect
    @reactive.event(input.change_ccm_year)
    def _on_ccm_yr_chg():
        state.ccm_year.set(input.change_ccm_year())
        state.load_cycle_count_monitoring_data()

    # 🌟 2. Menangani Filter Rentang Tanggal Net Sales (Cepat & Menjumlahkan Harian)
    @reactive.Effect
    @reactive.event(input.change_ccm_dates_range)
    def _on_ccm_dates_range():
        data = input.change_ccm_dates_range() or {}
        state.ccm_filter_tgl_start.set(data.get("start", ""))
        state.ccm_filter_tgl_end.set(data.get("end", ""))
        
        try:
            succ, msg = state.refresh_ccm_net_sales_only()
        except Exception as e:
            succ, msg = False, str(e)
        finally:
            # Jaminan spinner tertutup instan
            ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        
        ui.update_navs("ccm_navset_tab", selected="TAB_CCM_DASHBOARD")
        
        if succ:
            if data.get("start") and data.get("end"):
                ui.notification_show(f"📅 Net Sales: {data.get('start')} s/d {data.get('end')}", type="message", duration=3)
            else:
                ui.notification_show("🔄 Filter tanggal Net Sales direset.", type="message", duration=2)
        else:
            ui.notification_show(f"⚠️ {msg}", type="warning", duration=4)
    
    @reactive.Effect
    @reactive.event(input.btn_submit_ccm_schedule)
    def _on_ccm_upload_schedule():
        f = input.uploader_ccm_schedule() if "uploader_ccm_schedule" in input else None
        succ, msg = state.upload_cycle_count_schedule(f, state.ccm_branch(), state.ccm_month(), state.ccm_year())
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            state.show_success_modal.set(True)
            ui.notification_show(msg, type="message", duration=4)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)
    # ==========================================================================
    # MODAL & EKSEKUSI HAPUS JADWAL CYCLE COUNT PER BULAN (CONNECT SUPABASE)
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.btn_open_del_ccm_schedule_modal)
    def _open_del_ccm_schedule_modal():
        if not state.ccm_upload_unlocked():
            state.error_modal_message.set("🔒 Akses terkunci! Silahkan infokan ke Tim Logistik Area untuk Upload dan Menghapus Jadwal.")
            state.show_error_modal.set(True)
            return

        br = state.ccm_branch()
        mo = state.ccm_month()
        yr = state.ccm_year()

        # Cek apakah jadwalnya memang ada sebelum konfirmasi
        current_sched = state.ccm_schedule_data()
        if not current_sched:
            ui.notification_show(f"⚠️ Tidak ada jadwal tersimpan untuk {br} ({mo} {yr}) yang bisa dihapus.", type="warning", duration=4)
            return

        ui.modal_show(ui.modal(
            ui.div(
                ui.tags.i(class_="fa-solid fa-triangle-exclamation", style="font-size: 42px; color: #E53E3E; margin-bottom: 10px;"),
                ui.h4("Konfirmasi Hapus Seluruh Jadwal", style="font-weight: 800; color: #1A202C; margin: 0 0 8px 0;"),
                ui.p(
                    ui.HTML(f"Apakah Anda yakin ingin menghapus <b>SEMUA</b> jadwal Cycle Count untuk cabang <b>{br}</b> pada bulan <b>{mo} {yr}</b>?"),
                    style="color: #4A5568; font-size: 13.5px; margin-bottom: 8px;"
                ),
                ui.p(
                    "Tindakan ini akan menghapus jadwal secara permanen dari database Supabase dan tidak bisa dibatalkan.",
                    style="color: #E53E3E; font-size: 12px; font-weight: bold; margin: 0;"
                ),
                style="text-align: center; padding: 1rem 0.5rem;"
            ),
            title="🗑️ Hapus Jadwal Bulanan",
            easy_close=True,
            footer=ui.div(
                ui.modal_button("Batal"),
                ui.tags.button(
                    "Ya, Hapus Semua Jadwal",
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_confirm_del_ccm_schedule', Math.random(), {priority: 'event'});",
                    style="background: #E53E3E; color: white; border: none; padding: 7px 16px; border-radius: 6px; font-weight: bold; cursor: pointer; margin-left: 8px;"
                ),
                style="display: flex; justify-content: flex-end;"
            )
        ))

    @reactive.Effect
    @reactive.event(input.btn_confirm_del_ccm_schedule)
    def _confirm_del_ccm_schedule():
        ui.modal_remove()
        br = state.ccm_branch()
        mo = state.ccm_month()
        yr = state.ccm_year()

        succ, msg = state.delete_cycle_count_schedule(br, mo, yr)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        
        if succ:
            state.show_success_modal.set(True)
            ui.notification_show(msg, type="message", duration=4)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)
            
    # Status Cabang Upload Jadwal
    @render.ui
    def ccm_status_cabang_cards_ui():
        if not state.ccm_month() or not state.ccm_year():
            return ui.p(
                "Pilih Cabang, Bulan, dan Tahun di atas terlebih dahulu untuk melihat status kelengkapan jadwal.",
                style="color: #718096; font-style: italic; text-align: center; padding: 1rem; background: #F8FAFC; border-radius: 8px; border: 1px dashed #CBD5E0;"
            )
        stat_map = state.ccm_branches_status()
        cards = []
        for br, is_up in stat_map.items():
            if is_up:
                badge = ui.span("✅ SUDAH UPLOAD", style="background: #C6F6D5; color: #22543D; font-weight: 800; font-size: 11px; padding: 4px 8px; border-radius: 4px;")
            elif br == "SURABAYA":
                badge = ui.span("ℹ️ TANPA JADWAL", style="background: #EBF8FF; color: #2B6CB0; font-weight: 800; font-size: 11px; padding: 4px 8px; border-radius: 4px;")
            else:
                badge = ui.span("❌ BELUM UPLOAD", style="background: #FED7D7; color: #9B2C2C; font-weight: 800; font-size: 11px; padding: 4px 8px; border-radius: 4px;")

            cards.append(
                ui.div(
                    ui.strong(br, style="font-size: 13px; color: #1A202C; display: block; margin-bottom: 4px;"),
                    badge,
                    style="flex: 1; min-width: 170px; background: #F8FAFC; border: 1.5px solid #CBD5E0; border-radius: 8px; padding: 12px; text-align: center;"
                )
            )
        return ui.div(*cards, style="display: flex; gap: 10px; flex-wrap: wrap;")

    @reactive.Effect
    @reactive.event(input.change_ccm_tab1_status_filter)
    def _on_ccm_tab1_status_filter():
        state.ccm_tab1_filter_status.set(input.change_ccm_tab1_status_filter() or "SEMUA")

    # Preview Tabel Jadwal + Status Centang/Silang + Realisasi CC
    @render.ui
    def ccm_schedule_table_ui():
        from datetime import datetime, timedelta, timezone
        eval_rows = state.ccm_schedule_eval_rows()
        if not state.ccm_branch() or not state.ccm_month() or not state.ccm_year():
            return ui.p(
                "Silakan pilih Cabang, Bulan, dan Tahun di atas terlebih dahulu.",
                style="color: #DD6B20; font-weight: 700; font-style: italic; text-align: center; padding: 1.5rem; background: #FFFFF0; border: 1px solid #F6E05E; border-radius: 8px;"
            )
        if not eval_rows:
            return ui.p(
                "Belum ada jadwal yang diunggah untuk cabang dan periode ini.",
                style="color: #718096; font-style: italic; text-align: center; padding: 1.5rem;"
            )

        today_wib = datetime.now(timezone(timedelta(hours=7))).strftime("%Y-%m-%d")

        cnt_all = len(eval_rows)
        cnt_ontime = sum(1 for r in eval_rows if r.get("status_code") == "MATCH" and r.get("match_type") == "ON_TIME")
        cnt_early = sum(1 for r in eval_rows if r.get("status_code") == "MATCH" and r.get("match_type") == "EARLY")
        cnt_unmatch = sum(1 for r in eval_rows if r.get("status_code") == "UNMATCH")
        cnt_blank_past = sum(1 for r in eval_rows if r.get("status_code") == "BLANK" and r.get("tanggal", "") <= today_wib)
        cnt_upcoming = sum(1 for r in eval_rows if r.get("status_code") == "BLANK" and r.get("tanggal", "") > today_wib)

        flt = state.ccm_tab1_filter_status()
        if flt == "MATCH":
            shown = [r for r in eval_rows if r.get("status_code") == "MATCH"]
        elif flt == "ON_TIME":
            shown = [r for r in eval_rows if r.get("status_code") == "MATCH" and r.get("match_type") == "ON_TIME"]
        elif flt == "EARLY":
            shown = [r for r in eval_rows if r.get("status_code") == "MATCH" and r.get("match_type") == "EARLY"]
        elif flt == "TERLEWAT":
            shown = [
                r for r in eval_rows
                if r.get("status_code") == "UNMATCH" or (r.get("status_code") == "BLANK" and r.get("tanggal", "") <= today_wib)
            ]
        elif flt == "UNMATCH":
            shown = [r for r in eval_rows if r.get("status_code") == "UNMATCH"]
        elif flt == "BLANK":
            shown = [r for r in eval_rows if r.get("status_code") == "BLANK" and r.get("tanggal", "") <= today_wib]
        elif flt == "UPCOMING":
            shown = [r for r in eval_rows if r.get("status_code") == "BLANK" and r.get("tanggal", "") > today_wib]
        else:
            shown = eval_rows

        is_sby_no_sched = (str(state.ccm_branch() or "").strip().upper() == "SURABAYA" and not state.ccm_has_schedule())

        if is_sby_no_sched:
            summary_strip = ui.div(
                ui.span(f"ℹ️ Mode Tanpa Jadwal (SURABAYA) • Total BIN Done (Menu Cycle Count): {len(eval_rows)} BIN", style="background: #EBF8FF; color: #1E40AF; font-weight: 800; font-size: 12px; padding: 5px 12px; border-radius: 6px; border: 1px solid #BFDBFE;"),
                style="display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 0.75rem;"
            )
        else:
            summary_strip = ui.div(
                ui.span(f"📋 Total Jadwal: {cnt_all} BIN", style="background: #EDF2F7; color: #1A202C; font-weight: 800; font-size: 11.5px; padding: 4px 10px; border-radius: 6px;"),
                ui.span(f"✅ Tepat Jadwal: {cnt_ontime}", style="background: #D1FAE5; color: #065F46; font-weight: 800; font-size: 11.5px; padding: 4px 10px; border-radius: 6px;"),
                ui.span(f"✅ Early (Lebih Awal): {cnt_early}", style="background: #CCFBF1; color: #0F766E; font-weight: 800; font-size: 11.5px; padding: 4px 10px; border-radius: 6px;"),
                ui.span(f"❌ Terlewat (Unmatch): {cnt_unmatch}", style="background: #FEE2E2; color: #991B1B; font-weight: 800; font-size: 11.5px; padding: 4px 10px; border-radius: 6px;"),
                ui.span(f"❌ Terlewat (Belum CC): {cnt_blank_past}", style="background: #FCE7F3; color: #9D174D; font-weight: 800; font-size: 11.5px; padding: 4px 10px; border-radius: 6px;"),
                ui.span(f"⏳ Belum Jatuh Tempo: {cnt_upcoming}", style="background: #E0F2FE; color: #075985; font-weight: 800; font-size: 11.5px; padding: 4px 10px; border-radius: 6px;"),
                style="display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 0.75rem;"
            )
        rows = []
        for it in shown:
            st_code = it.get("status_code", "BLANK")
            st_badge_txt = it.get("status_badge", "-")
            real_txt = it.get("realisasi", "-")

            if st_code == "MATCH":
                if it.get("match_type") == "EARLY":
                    st_html = f'<span style="background:#CCFBF1; color:#0F766E; font-weight:800; font-size:11.5px; padding:3px 9px; border-radius:5px; border:1px solid #99F6E4;">{st_badge_txt}</span>'
                    real_html = f'<span style="color:#0F766E; font-weight:700;">{real_txt}</span>'
                else:
                    st_html = f'<span style="background:#D1FAE5; color:#065F46; font-weight:800; font-size:11.5px; padding:3px 9px; border-radius:5px; border:1px solid #A7F3D0;">{st_badge_txt}</span>'
                    real_html = f'<span style="color:#047857; font-weight:700;">{real_txt}</span>'
            elif st_code == "UNMATCH":
                st_html = f'<span style="background:#FEE2E2; color:#991B1B; font-weight:800; font-size:11.5px; padding:3px 9px; border-radius:5px; border:1px solid #FECACA;">{st_badge_txt}</span>'
                real_html = f'<span style="color:#B91C1C; font-weight:700;">{real_txt}</span>'
            elif "TERLEWAT" in st_badge_txt or "BELUM SCAN" in st_badge_txt:
                st_html = f'<span style="background:#FFF1F2; color:#BE123C; font-weight:800; font-size:11.5px; padding:3px 9px; border-radius:5px; border:1px solid #FECDD3;">{st_badge_txt}</span>'
                real_html = f'<span style="color:#718096; font-weight:600;">{real_txt}</span>'
            else:
                st_html = f'<span style="background:#EFF6FF; color:#1D4ED8; font-weight:700; font-size:11.5px; padding:3px 9px; border-radius:5px; border:1px solid #BFDBFE;">{st_badge_txt}</span>'
                real_html = f'<span style="color:#718096;">{real_txt}</span>'

            rows.append([
                str(it.get("tanggal", "-")),
                str(it.get("target_bin", "-")),
                str(it.get("note", "-")),
                st_html,
                real_html
            ])

        return ui.div(
            summary_strip,
            render_clean_table(
                ["TANGGAL JADWAL", "TARGET BIN", "NOTE / KETERANGAN", "STATUS CC", "REALISASI CC"],
                rows,
                "tbl_ccm_sched"
            ),
            style="width: 100%;"
        )

    # Template Download Jadwal
    @render.download(filename="TEMPLATE_JADWAL_CYCLE_COUNT_MATRIX.xlsx")
    def btn_dl_ccm_schedule_template():
        import io
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side

        wb = Workbook()
        ws = wb.active
        ws.title = "Jadwal_CC"
        ws.sheet_view.showGridLines = True

        # Styles Persis Foto
        gray_fill = PatternFill(start_color="A6A6A6", end_color="A6A6A6", fill_type="solid")
        peach_fill = PatternFill(start_color="F8CBAD", end_color="F8CBAD", fill_type="solid")
        font_title = Font(name="Calibri", size=13, bold=True, color="000000")
        font_header = Font(name="Calibri", size=10, bold=True, color="000000")
        font_body = Font(name="Calibri", size=10, color="000000")
        thin_border = Border(
            left=Side(style='thin', color='000000'), right=Side(style='thin', color='000000'),
            top=Side(style='thin', color='000000'), bottom=Side(style='thin', color='000000')
        )

        # 1. Judul Header Atas Abu-abu
        ws.merge_cells("A1:H1")
        cell_t = ws["A1"]
        br_lbl = state.ccm_branch().upper() or "CABANG"
        mo_lbl = state.ccm_month().upper() or "BULAN"
        yr_lbl = state.ccm_year() or "TAHUN"
        cell_t.value = f"JADWAL CYCLE COUNT {br_lbl} {mo_lbl} {yr_lbl}"
        cell_t.font = font_title
        cell_t.fill = gray_fill
        cell_t.alignment = Alignment(horizontal="center", vertical="center")
        ws.row_dimensions[1].height = 28

        days_header = ["Senin", "Selasa", "Rabu", "Kamis", "Jumat", "Sabtu", "Minggu"]

        sample_weeks = [
            ("WEEK 2", ["5 Oct 2026", "6 Oct 2026", "7 Oct 2026", "8 Oct 2026", "9 Oct 2026", "10 Oct 2026", "11 Oct 2026"],
             ["(GL3-SDA-A2-1)\n(GL3-SDA-A2-2)\n(GL3-SDA-A2-3)",
              "(GL3-SDA-A3-1)\n(GL3-SDA-A3-2)\n(GL3-SDA-A3-3)",
              "(GL3-SDA-B1-1)\n(GL3-SDA-B1-2)\n(GL3-SDA-B1-3)",
              "(GL3-SDA-B2-1)\n(GL3-SDA-B2-2)\n(GL3-SDA-B2-3)",
              "(GL3-SDA-B3-1)\n(GL3-SDA-B3-2)\n(GL3-SDA-B3-3)",
              "(GL3-SDA-B4-1)\n(GL3-SDA-B4-2)\n(GL3-SDA-B4-3)",
              "DISPLAY"]),

            ("WEEK 3", ["12 Oct 2026", "13 Oct 2026", "14 Oct 2026", "15 Oct 2026", "16 Oct 2026", "17 Oct 2026", "18 Oct 2026"],
             ["(GL3-SDA-B6-1)\n(GL3-SDA-B6-2)\n(GL3-SDA-B6-3)",
              "(GL3-SDA-C1-1)\n(GL3-SDA-C1-2)\n(GL3-SDA-C1-3)",
              "(GL3-SDA-C2-1)\n(GL3-SDA-C2-2)\n(GL3-SDA-C2-3)",
              "(GL3-SDA-C3-1)\n(GL3-SDA-C3-2)\n(GL3-SDA-C3-3)",
              "(GL3-SDA-C4-1)\n(GL3-SDA-C4-2)\n(GL3-SDA-C4-3)",
              "(GL3-SDA-C5-1)\n(GL3-SDA-C5-2)\n(GL3-SDA-C5-3)",
              "(GL3-SDA-C6-1)\n(GL3-SDA-C6-2)\n(GL3-SDA-C6-3)"]),

            ("WEEK 4", ["19 Oct 2026", "20 Oct 2026", "21 Oct 2026", "22 Oct 2026", "23 Oct 2026", "24 Oct 2026", "25 Oct 2026"],
             ["(GL3-SDA-D1-1)\n(GL3-SDA-D1-2)\n(GL3-SDA-D1-3)",
              "(GL3-SDA-D2-1)\n(GL3-SDA-D2-2)\n(GL3-SDA-D2-3)",
              "(GL3-SDA-D3-1)\n(GL3-SDA-D3-2)\n(GL3-SDA-D3-3)",
              "(GL3-SDA-D4-1)\n(GL3-SDA-D4-2)\n(GL3-SDA-D4-3)",
              "(GL3-SDA-D5-1)\n(GL3-SDA-D5-2)\n(GL3-SDA-D5-3)",
              "(GL3-SDA-D6-1)\n(GL3-SDA-D6-2)\n(GL3-SDA-D6-3)",
              "(BIN OFFLINE-1)\n(BIN OFFLINE-2)\n(BIN OFFLINE-3)"]),

            ("WEEK 5", ["26 Oct 2026", "27 Oct 2026", "28 Oct 2026", "29 Oct 2026", "30 Oct 2026", "31 Oct 2026", "1 Nov 2026"],
             ["GUDANG LT.2",
              "GUDANG LT.2",
              "GUDANG LT.2",
              "(GL2-SDA-RAK-1)\n(GL2-SDA-RAK-2)\n(GL2-SDA-RAK-3)",
              "(GL2-SDA-RAK-7)\n(GL2-SDA-RAK-8)\n(GL2-SDA-RAK-9)",
              "(GL2-SDA-RAK-13)\n(GL2-SDA-RAK-14)\n(GL2-SDA-RAK-15)",
              "(GL2-SDA-RAK-19)\n(GL2-SDA-RAK-20)\n(GL2-SDA-RAK-21)"])
        ]

        curr_r = 2
        for w_name, dates, bin_samples in sample_weeks:
            # Baris Nama Hari
            c_w = ws.cell(row=curr_r, column=1, value=w_name)
            c_w.font = font_header; c_w.fill = peach_fill; c_w.alignment = Alignment(horizontal="center", vertical="center")
            c_w.border = thin_border

            for c_i, d_name in enumerate(days_header, start=2):
                c = ws.cell(row=curr_r, column=c_i, value=d_name)
                c.font = font_header; c.fill = peach_fill; c.alignment = Alignment(horizontal="center", vertical="center")
                c.border = thin_border
            curr_r += 1

            # Baris Tanggal
            ws.cell(row=curr_r, column=1, value="").border = thin_border
            for c_i, d_str in enumerate(dates, start=2):
                c = ws.cell(row=curr_r, column=c_i, value=d_str)
                c.font = font_header; c.fill = peach_fill; c.alignment = Alignment(horizontal="center", vertical="center")
                c.border = thin_border
            curr_r += 1

            # Baris BIN
            c_bin_lbl = ws.cell(row=curr_r, column=1, value="BIN")
            c_bin_lbl.font = font_header; c_bin_lbl.alignment = Alignment(horizontal="center", vertical="center")
            c_bin_lbl.border = thin_border

            ws.row_dimensions[curr_r].height = 55
            for c_i, b_val in enumerate(bin_samples, start=2):
                c = ws.cell(row=curr_r, column=c_i, value=b_val)
                c.font = font_body
                c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                c.border = thin_border
            curr_r += 1

        ws.column_dimensions['A'].width = 12
        for c_letter in ['B', 'C', 'D', 'E', 'F', 'G', 'H']:
            ws.column_dimensions[c_letter].width = 19

        buf = io.BytesIO()
        wb.save(buf)
        buf.seek(0)
        yield buf.getvalue()
    # ==========================================================================
    # EVENT HANDLERS FILTER TANGGAL TAB 2
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.change_ccm_tgl_start)
    def _on_ccm_tgl_start():
        state.ccm_filter_tgl_start.set(input.change_ccm_tgl_start())
        state.load_cycle_count_monitoring_data()

    @reactive.Effect
    @reactive.event(input.change_ccm_tgl_end)
    def _on_ccm_tgl_end():
        state.ccm_filter_tgl_end.set(input.change_ccm_tgl_end())
        state.load_cycle_count_monitoring_data()

    @reactive.Effect
    @reactive.event(input.btn_reset_ccm_dates)
    def _on_ccm_reset_dates():
        state.ccm_filter_tgl_start.set("")
        state.ccm_filter_tgl_end.set("")
        ui.update_text("ccm_tab2_tgl_start", value="")
        ui.update_text("ccm_tab2_tgl_end", value="")
        state.load_cycle_count_monitoring_data()

    # ==========================================================================
    # RENDER 16 KPI METRICS MODERN (DARK THEME, ICON BADGE & ACCENT BORDER)
    # ==========================================================================
    @render.ui
    def ccm_16_metrics_grid_ui():
        if not state.ccm_processed():
            return ui.div(
                ui.tags.i(class_="fa-solid fa-filter", style="font-size: 28px; color: #C5A059; margin-bottom: 8px;"),
                ui.h4("Pilih Cabang, Bulan, dan Tahun Terlebih Dahulu", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 4px 0;"),
                ui.p("KPI Monitoring Cycle Count akan otomatis dihitung setelah Cabang, Bulan, dan Tahun dipilih.", style="color: #718096; font-size: 12.5px; margin: 0;"),
                style="background: #FFFFFF; border: 2px dashed #CBD5E0; border-radius: 12px; padding: 2.5rem 1.5rem; text-align: center;"
            )

        # Komponen Kartu Modern: Gradien Gelap, Icon Bulat & Glow Border
        def modern_kpi_box(title: str, val_str: str, sub_str: str, border_color: str, icon_class: str):
            badge_icon = ui.div(
                ui.tags.i(class_=icon_class, style=f"color: {border_color}; font-size: 13px;"),
                style=f"width: 28px; height: 28px; border-radius: 6px; background: {border_color}22; display: flex; align-items: center; justify-content: center;"
            )
            return ui.div(
                ui.div(
                    ui.span(title, style="font-size: 10.5px; font-weight: 800; color: #A0AEC0; text-transform: uppercase; letter-spacing: 0.5px; line-height: 1.2;"),
                    badge_icon,
                    style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 8px;"
                ),
                ui.div(val_str, style=f"font-size: 21px; font-weight: 900; color: #FFFFFF; line-height: 1.1; margin-bottom: 4px;"),
                ui.div(
                    ui.span(sub_str, style=f"font-size: 11.5px; font-weight: 700; color: {border_color};"),
                    style="min-height: 18px;"
                ) if sub_str else ui.div(style="height: 18px;"),
                style=f"""
                    background: linear-gradient(145deg, #1A1D24 0%, #111318 100%);
                    border-radius: 10px;
                    border: 1px solid #2D3748;
                    border-left: 4px solid {border_color};
                    box-shadow: 0 6px 16px rgba(0, 0, 0, 0.25);
                    padding: 1rem 1.15rem;
                    width: 100%;
                    min-height: 105px;
                    display: flex;
                    flex-direction: column;
                    justify-content: space-between;
                """
            )

        is_sby_no_sched = (str(state.ccm_branch() or "").strip().upper() == "SURABAYA" and not state.ccm_has_schedule())
        sub_done    = "Diambil dari Menu Cycle Count" if is_sby_no_sched else "Selesai Terverifikasi"
        sub_not     = "Tidak Menggunakan Jadwal" if is_sby_no_sched else "Menunggu Pelaksanaan"
        sub_prog    = "Tanpa Target Jadwal" if is_sby_no_sched else "Pencapaian Jadwal"
        sub_match   = "Tanpa Target Jadwal" if is_sby_no_sched else "Sesuai Jadwal Harian"
        sub_unmatch = "Tanpa Target Jadwal" if is_sby_no_sched else "Tidak Sesuai Rencana"
        sub_blank   = "Tanpa Target Jadwal" if is_sby_no_sched else "Jadwal Tanpa Realisasi"

        # Baris 1: Progress & Match Plan (Tema: Blue / Emerald / Cyan)
        row1 = ui.div(
            modern_kpi_box("TOTAL BIN DONE CYCLE COUNT", f"{state.ccm_m_bin_done():,} BIN", sub_done, "#38BDF8", "fa-solid fa-boxes-stacked"),
            modern_kpi_box("TOTAL BIN NOT CYCLE COUNT YET", f"{state.ccm_m_bin_not_yet():,} BIN", sub_not, "#FB923C", "fa-solid fa-hourglass-half"),
            modern_kpi_box("%PROGRESS CYCLE COUNT", f"{state.ccm_m_prog_cc():.1f}%", sub_prog, "#10B981", "fa-solid fa-chart-line"),
            modern_kpi_box("%MATCH PLAN Vs ACTION", f"{state.ccm_m_match_plan():.1f}%", sub_match, "#06B6D4", "fa-solid fa-circle-check"),
            style="display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
        )

        # Baris 2: Unmatch, Blank, Miss Location & Accuracy (Tema: Rose / Purple / Amber)
        row2 = ui.div(
            modern_kpi_box("%UNMATCH PLAN Vs ACTION", f"{state.ccm_m_unmatch_plan():.1f}%", sub_unmatch, "#F43F5E", "fa-solid fa-triangle-exclamation"),
            modern_kpi_box("%BLANK", f"{state.ccm_m_blank():.1f}%", sub_blank, "#A855F7", "fa-solid fa-calendar-xmark"),
            modern_kpi_box("TOTAL MISS LOCATION", f"{state.ccm_m_total_miss_loc():,} PCS", "Salah Letak Rak", "#EF4444", "fa-solid fa-people-carry-box"),
            modern_kpi_box("%ACCURACY to TOTAL STOCK", f"{state.ccm_m_accuracy_stock():.2f}%", "Rasio Miss vs Total Stok", "#F59E0B", "fa-solid fa-bullseye"),
            style="display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
        )

        # Baris 3: Adjustment Values (+, -, ABS, SUB) (Tema: Green / Red / Indigo)
        sub_sign = "+" if state.ccm_m_adj_sub_val() > 0 else ""
        row3 = ui.div(
            modern_kpi_box("TOTAL QTY & VALUE ADJ. +", f"{state.ccm_m_adj_plus_qty():,} PCS", f"Rp {state.ccm_m_adj_plus_val():,}", "#10B981", "fa-solid fa-circle-plus"),
            modern_kpi_box("TOTAL QTY & VALUE ADJ. -", f"-{state.ccm_m_adj_minus_qty():,} PCS", f"-Rp {state.ccm_m_adj_minus_val():,}", "#EF4444", "fa-solid fa-circle-minus"),
            modern_kpi_box("TOTAL QTY & VALUE ADJ. (ABS)", f"Rp {state.ccm_m_adj_abs_val():,}", "Total Nilai Kotor (Abs)", "#38BDF8", "fa-solid fa-scale-balanced"),
            modern_kpi_box("TOTAL QTY & VALUE ADJ. (SUB)", f"{sub_sign}Rp {state.ccm_m_adj_sub_val():,}", "Net Nilai Bersih", "#818CF8", "fa-solid fa-calculator"),
            style="display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
        )

        # Baris 4: Net Sales & BTSB (Tema: Teal / Gold / Rose)
        row4 = ui.div(
            modern_kpi_box("NET SALES", f"Rp {state.ccm_m_net_sales():,}", "Omzet Penjualan Cabang", "#10B981", "fa-solid fa-money-bill-wave"),
            modern_kpi_box("BTSB (0.15% SALES)", f"Rp {state.ccm_m_btsb():,.2f}", "Budget Toleransi Selisih", "#F59E0B", "fa-solid fa-shield-halved"),
            modern_kpi_box("%BTSB (ABS)", f"{state.ccm_m_btsb_abs_pct():.2f}%", "Rasio Absolut vs Sales", "#F43F5E", "fa-solid fa-percent"),
            modern_kpi_box("%BTSB (SUB)", f"{state.ccm_m_btsb_sub_pct():.2f}%", "Rasio Net vs Sales", "#0EA5E9", "fa-solid fa-chart-pie"),
            style="display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
        )

        return ui.div(row1, row2, row3, row4, style="width: 100%;")

    # ==========================================================================
    # PANEL KETERANGAN DETAIL PENJELASAN DI TAB 2 (Poin 4)
    # ==========================================================================
    # ==========================================================================
    # PANEL KETERANGAN DETAIL PENJELASAN DI TAB 2 (SUPER CLEAN & RAPI)
    # ==========================================================================
    @render.ui
    def ccm_explanation_panel_ui():
        if not state.ccm_processed():
            return ui.div()

        match_bins = state.ccm_match_bins_list()
        unmatch_bins = state.ccm_unmatch_bins_list()
        blank_bins = state.ccm_blank_bins_list()
        total_stk = state.ccm_total_stock_val()
        sales_period = state.ccm_sales_period_label()

        pct_match = state.ccm_m_match_plan()
        pct_unmatch = state.ccm_m_unmatch_plan()
        pct_blank = state.ccm_m_blank()
        total_miss = state.ccm_m_total_miss_loc()
        acc_stock = state.ccm_m_accuracy_stock()

        # Helper Chip BIN yang rapi dan konsisten
        def render_clean_chip_list(bin_list, bg_color, border_color, text_color, empty_text):
            if not bin_list:
                return ui.div(
                    ui.tags.i(class_="fa-regular fa-circle-check", style=f"color: {text_color}; font-size: 16px; margin-bottom: 4px;"),
                    ui.span(empty_text, style="color: #A0AEC0; font-size: 11.5px; font-weight: 600;"),
                    style="height: 115px; display: flex; flex-direction: column; align-items: center; justify-content: center;"
                )
            chips = [
                ui.span(
                    str(b),
                    style=f"""
                        background: {bg_color};
                        color: {text_color};
                        border: 1px solid {border_color};
                        font-weight: 700;
                        font-size: 11px;
                        font-family: monospace;
                        padding: 3px 8px;
                        border-radius: 5px;
                        display: inline-block;
                        white-space: nowrap;
                    """
                ) for b in bin_list
            ]
            return ui.div(
                *chips,
                style="display: flex; flex-wrap: wrap; gap: 6px; max-height: 115px; overflow-y: auto; padding: 4px 2px;"
            )

        # 1. Visual Ratio Progress Bar
        ratio_bar = ui.div(
            ui.div(
                style=f"width: {max(2.0, pct_match):.1f}%; background: #10B981; height: 10px; border-radius: 6px 0 0 6px;" if pct_match > 0 else "display: none;",
                title=f"Match: {pct_match:.1f}%"
            ),
            ui.div(
                style=f"width: {max(2.0, pct_unmatch):.1f}%; background: #F43F5E; height: 10px;" if pct_unmatch > 0 else "display: none;",
                title=f"Unmatch: {pct_unmatch:.1f}%"
            ),
            ui.div(
                style=f"width: {max(2.0, pct_blank):.1f}%; background: #8B5CF6; height: 10px; border-radius: {'0 6px 6px 0' if pct_match > 0 else '6px'};",
                title=f"Blank: {pct_blank:.1f}%"
            ),
            style="display: flex; width: 100%; background: #E2E8F0; border-radius: 6px; overflow: hidden; height: 10px; margin-bottom: 1rem;"
        )

        is_sby_no_sched = (str(state.ccm_branch() or "").strip().upper() == "SURABAYA" and not state.ccm_has_schedule())

        card_match = ui.div(
            ui.div(
                ui.div(
                    ui.tags.i(class_="fa-solid fa-circle-check", style="color: #10B981; font-size: 14px; margin-right: 6px;"),
                    ui.span("BIN DONE (TANPA JADWAL)" if is_sby_no_sched else "MATCH PLAN", style="font-weight: 800; font-size: 12px; color: #065F46;"),
                    style="display: flex; align-items: center;"
                ),
                ui.span(f"{len(match_bins)} BIN" if is_sby_no_sched else f"{pct_match:.1f}%", style="font-weight: 900; font-size: 13px; color: #10B981; background: #D1FAE5; padding: 2px 7px; border-radius: 4px;"),
                style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;"
            ),
            ui.p(
                f"{len(match_bins)} BIN telah di-running di menu Cycle Count." if is_sby_no_sched else f"{len(match_bins)} BIN selesai tepat tanggal jadwal.",
                style="font-size: 11.5px; color: #718096; margin: 0 0 8px 0;"
            ),
            render_clean_chip_list(match_bins, "#ECFDF5", "#A7F3D0", "#065F46", "Belum ada BIN di-running" if is_sby_no_sched else "Tidak ada BIN match"),
            style="flex: 1; min-width: 260px; background: #FFFFFF; border: 1.5px solid #E2E8F0; border-top: 3.5px solid #10B981; border-radius: 8px; padding: 12px; box-shadow: 0 2px 4px rgba(0,0,0,0.02);"
        )

        card_unmatch = ui.div(
            ui.div(
                ui.div(
                    ui.tags.i(class_="fa-solid fa-clock-rotate-left", style="color: #F43F5E; font-size: 14px; margin-right: 6px;"),
                    ui.span("UNMATCH PLAN", style="font-weight: 800; font-size: 12px; color: #9F1239;"),
                    style="display: flex; align-items: center;"
                ),
                ui.span(f"{pct_unmatch:.1f}%", style="font-weight: 900; font-size: 13px; color: #F43F5E; background: #FFE4E6; padding: 2px 7px; border-radius: 4px;"),
                style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;"
            ),
            ui.p(f"{len(unmatch_bins)} BIN bergeser hari dari rencana.", style="font-size: 11.5px; color: #718096; margin: 0 0 8px 0;"),
            render_clean_chip_list(unmatch_bins, "#FFF1F2", "#FECDD3", "#9F1239", "Nihil (Semua sesuai tanggal)"),
            style="flex: 1; min-width: 260px; background: #FFFFFF; border: 1.5px solid #E2E8F0; border-top: 3.5px solid #F43F5E; border-radius: 8px; padding: 12px; box-shadow: 0 2px 4px rgba(0,0,0,0.02);"
        )

        card_blank = ui.div(
            ui.div(
                ui.div(
                    ui.tags.i(class_="fa-solid fa-hourglass-start", style="color: #8B5CF6; font-size: 14px; margin-right: 6px;"),
                    ui.span("BLANK (BELUM TER-CC)", style="font-weight: 800; font-size: 12px; color: #5B21B6;"),
                    style="display: flex; align-items: center;"
                ),
                ui.span(f"{pct_blank:.1f}%", style="font-weight: 900; font-size: 13px; color: #8B5CF6; background: #EDE9FE; padding: 2px 7px; border-radius: 4px;"),
                style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 4px;"
            ),
            ui.p(f"{len(blank_bins)} BIN belum pernah di-cycle count.", style="font-size: 11.5px; color: #718096; margin: 0 0 8px 0;"),
            render_clean_chip_list(blank_bins, "#F5F3FF", "#DDD6FE", "#5B21B6", "Nihil (Semua sudah di-CC)"),
            style="flex: 1; min-width: 260px; background: #FFFFFF; border: 1.5px solid #E2E8F0; border-top: 3.5px solid #8B5CF6; border-radius: 8px; padding: 12px; box-shadow: 0 2px 4px rgba(0,0,0,0.02);"
        )

        grid_cards = ui.div(
            card_match, card_unmatch, card_blank,
            style="display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
        )

        # 3. Strip Bawah: Rincian Akurasi & Net Sales (Rapi & Sejajar)
        strip_akurasi = ui.div(
            ui.div(
                ui.tags.i(class_="fa-solid fa-bullseye", style="color: #3182CE; font-size: 15px; margin-right: 8px;"),
                ui.strong("Kalkulasi Akurasi Stok:", style="font-size: 12.5px; color: #1E3A8A;"),
                style="display: flex; align-items: center; margin-bottom: 4px;"
            ),
            ui.p(
                f"100% - ({total_miss:,} PCS Miss Location / {total_stk:,} PCS Total Stok) = {acc_stock:.2f}%",
                style="font-family: monospace; font-weight: 800; font-size: 13px; color: #1D4ED8; margin: 0 0 2px 0;"
            ),
            ui.span("Tingkat kesesuaian fisik terhadap master data sistem cabang.", style="font-size: 11px; color: #64748B;"),
            style="flex: 1; min-width: 300px; background: #EFF6FF; border: 1px solid #BFDBFE; border-left: 4px solid #3B82F6; padding: 12px 16px; border-radius: 8px;"
        )

        strip_sales = ui.div(
            ui.div(
                ui.tags.i(class_="fa-solid fa-wallet", style="color: #059669; font-size: 15px; margin-right: 8px;"),
                ui.strong(f"Omzet & BTSB ({sales_period}):", style="font-size: 12.5px; color: #064E3B;"),
                style="display: flex; align-items: center; margin-bottom: 4px;"
            ),
            ui.p(
                f"Net Sales: Rp {state.ccm_m_net_sales():,} • Toleransi (0.15%): Rp {state.ccm_m_btsb():,.2f}",
                style="font-family: monospace; font-weight: 800; font-size: 13px; color: #047857; margin: 0 0 2px 0;"
            ),
            ui.span("Batas budget toleransi selisih barang terhadap total penjualan cabang.", style="font-size: 11px; color: #64748B;"),
            style="flex: 1; min-width: 300px; background: #ECFDF5; border: 1px solid #A7F3D0; border-left: 4px solid #10B981; padding: 12px 16px; border-radius: 8px;"
        )

        strip_bawah = ui.div(
            strip_akurasi, strip_sales,
            style="display: flex; gap: 1rem; flex-wrap: wrap; width: 100%;"
        )

        return ui.div(
            ui.div(
                ui.div(
                    ui.tags.i(class_="fa-solid fa-chart-pie", style="color: #3182CE; font-size: 16px; margin-right: 8px;"),
                    ui.h4("Evaluasi & Rincian Kepatuhan Jadwal Cycle Count", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0;"),
                    style="display: flex; align-items: center;"
                ),
                ui.span("Pembaruan Terverifikasi Database", style="background: #F1F5F9; color: #475569; font-weight: 700; font-size: 11px; padding: 3px 8px; border-radius: 4px;"),
                style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px;"
            ),
            ratio_bar,
            grid_cards,
            strip_bawah,
            style="background: #FFFFFF; border: 1px solid #E2E8F0; border-radius: 12px; padding: 1.25rem 1.5rem; margin-top: 1rem; box-shadow: 0 4px 12px rgba(0, 0, 0, 0.03);"
        )

    # ==========================================================================
    # STORE LEADER RTO DECISION CONTROLLER
    # ==========================================================================
    @reactive.Effect
    @reactive.event(input.change_rto_dec_branch)
    def _on_change_rto_dec_branch():
        state.rto_dec_branch.set(input.change_rto_dec_branch())

    @render.ui
    def rto_dec_action_btn_ui():
        f = input.uploader_rto_toc() if "uploader_rto_toc" in input else None
        cur_br = state.rto_dec_branch()
        has_file = f and len(f) > 0
        has_branch = bool(cur_br and cur_br.strip() != "")

        # Tombol hanya menyala merah jika cabang SUDAH DIPILIH dan file SUDAH DIUPLOAD
        if has_file and has_branch:
            return ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-calculator", style="margin-right: 6px; font-size: 14px;"), "PROSES REKOMENDASI RTO"),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_process_rto_decision', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
            )
        
        # Pesan tombol sesuai kondisi yang belum lengkap
        if not has_branch and not has_file:
            btn_text = "PILIH CABANG DAN UPLOAD FILE TOC UNTUK MEMULAI"
        elif not has_branch:
            btn_text = "PILIH CABANG TUJUAN TERLEBIH DAHULU"
        else:
            btn_text = "UPLOAD FILE TOC UNTUK MEMULAI"

        return ui.div(
            ui.tags.button(
                ui.tags.i(class_="fa-solid fa-lock", style="margin-right: 6px; font-size: 14px;"),
                btn_text,
                disabled=True,
                class_="btn-locked"
            ),
            style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
        )

    @reactive.Effect
    @reactive.event(input.btn_process_rto_decision)
    def _proc_rto_decision():
        cur_br = state.rto_dec_branch()
        if not cur_br or cur_br.strip() == "":
            ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
            state.error_modal_message.set("Silakan pilih cabang tujuan RTO terlebih dahulu!")
            state.show_error_modal.set(True)
            return

        f = input.uploader_rto_toc()
        succ, msg = state.process_store_leader_rto_decision(f)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            state.show_success_modal.set(True)
            ui.notification_show(f"✅ {msg}", type="message", duration=4)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    @render.ui
    def rto_dec_results_container():
        if not state.rto_dec_processed():
            return ui.div()

        target_br = state.rto_dec_branch()

        return ui.div(
            ui.hr(style="margin: 1.5rem 0; border-color: #CBD5E0;"),
            ui.h4(f"📋 HASIL REKOMENDASI RTO UNTUK JEZ {target_br}", style="font-size: 16px; color: #010B13; font-weight: 800; margin-bottom: 1rem;"),
            
            # 3 Kotak Metrik Ringkasan
            ui.div(
                dark_metric_box("📦 TOTAL SKU REKOMENDASI", f"{state.rto_dec_total_sku():,} SKU", "#3182CE"),
                dark_metric_box("🔢 TOTAL REKOMENDASI RTO", f"{state.rto_dec_total_qty_rto():,} PCS", "#10B981"),
                dark_metric_box("🏭 TOTAL STOK SURABAYA", f"{state.rto_dec_total_qty_sby():,} PCS", "#C5A059"),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
            ),

            # Tabel Detail & Download Excel
            ui.div(
                ui.div(
                    ui.div(
                        ui.h4(f"📄 Rekomendasi Item Barang ke {target_br} (Proporsi 1:3)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 2px 0;"),
                        ui.p("Barang yang masuk daftar adalah barang yang stoknya < 2 di cabang target dan stok Surabaya minimal 3 pcs. Gunakan filter Sub Kategori dan ToC untuk menyaring data.", style="color: #718096; font-size: 12px; margin: 0;")
                    ),
                    ui.download_button(
                        "btn_dl_rto_decision",
                        ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px;"), f"DOWNLOAD REKOMENDASI RTO {target_br} (.XLSX)"),
                        style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer; font-size: 12px; box-shadow: 0 2px 6px rgba(16,185,129,0.3);"
                    ),
                    style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.75rem; flex-wrap: wrap; gap: 8px;"
                ),
                render_clean_table(state.df_rto_dec_headers(), state.df_rto_dec_rows(), "tbl_rto_decision"),
                style="background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0;"
            ),
            style="width: 100%;"
        )
    @render.download(
        filename=lambda: f"REKOMENDASI_RTO_{state.rto_dec_branch()}_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    )
    def btn_dl_rto_decision():
        buf = io.BytesIO()
        with pd.ExcelWriter(buf, engine='openpyxl') as writer:
            state._raw_df_rto_dec.to_excel(writer, sheet_name=f'RTO_{state.rto_dec_branch()}', index=False)
        buf.seek(0)
        yield buf.getvalue()
    
    # ==========================================================================
    # FILTER SUB KATEGORI & TOC: STORE LEADER RTO DECISION (ANTI-LOOP & ANTI-BUSY)
    # ==========================================================================
    @output
    @render.ui
    def rto_dec_sub_filter_ui():
        if not state.rto_dec_processed():
            return ui.div()

        subs = state.rto_dec_sub_list()
        tocs = state.rto_dec_toc_list()

        with reactive.isolate():
            current_selected_subs = state.rto_dec_selected_subs()
            current_selected_tocs = state.rto_dec_selected_tocs()

        return ui.div(
            # 1. Filter Sub Kategori
            ui.div(
                ui.span("🗂️ Filter Sub Kategori (Kosongkan untuk SEMUA):", 
                        style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 2px; display: block;"),
                ui.input_selectize(
                    "rto_dec_sub_select",
                    label=None,
                    choices=subs,
                    selected=current_selected_subs,
                    multiple=True,
                    options={
                        "placeholder": "🔍 Tampilkan SEMUA Sub Kategori...",
                        "plugins": ["remove_button"]
                    },
                    width="100%"
                ),
                style="flex: 1; min-width: 250px;"
            ),
            # 2. Filter ToC Class
            ui.div(
                ui.span("⚡ Filter ToC Class (Kosongkan untuk SEMUA):", 
                        style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 2px; display: block;"),
                ui.input_selectize(
                    "rto_dec_toc_select",
                    label=None,
                    choices=tocs,
                    selected=current_selected_tocs,
                    multiple=True,
                    options={
                        "placeholder": "🔍 Tampilkan SEMUA Kelas ToC...",
                        "plugins": ["remove_button"]
                    },
                    width="100%"
                ),
                style="flex: 1; min-width: 250px;"
            ),
            style="display: flex; gap: 15px; align-items: flex-end; margin-bottom: 1rem; width: 100%; flex-wrap: wrap;"
        )

    # 🌟 GABUNGKAN MENJADI SATU LISTENER TERISOLASI AGAR TIDAK LOOP
    @reactive.Effect
    def _on_rto_dec_combined_filter_change():
        if state.rto_dec_processed():
            subs = list(input.rto_dec_sub_select()) if "rto_dec_sub_select" in input and input.rto_dec_sub_select() is not None else []
            tocs = list(input.rto_dec_toc_select()) if "rto_dec_toc_select" in input and input.rto_dec_toc_select() is not None else []
            
            with reactive.isolate():
                curr_subs = state.rto_dec_selected_subs()
                curr_tocs = state.rto_dec_selected_tocs()
                # Hanya jalankan kalkulasi jika pilihan benar-benar berubah
                if subs != curr_subs or tocs != curr_tocs:
                    state.apply_rto_dec_combined_filter(subs, tocs)
                    

    # ==========================================================================
    # RELOC KOLI TO KOLI CONTROLLER (HANYA AMBIL SAAT KLIK TOMBOL SYNC)
    # ==========================================================================
    # ❌ Auto load on menu sudah dihapus: Halaman terbuka cepat tanpa loading otomatis.

    # 1. TRIGGER SYNC: Data hanya ditarik saat tombol ini diklik
    @reactive.Effect
    @reactive.event(input.btn_sync_reloc_koli)
    def _on_sync_reloc_koli():
        succ, msg = state.load_reloc_koli_from_gsheet(force_refresh=True)
        ui.insert_ui(ui.tags.script("if (window.hideGlobalSpinner) window.hideGlobalSpinner();"), selector="head", where="beforeEnd")
        if succ:
            state.show_success_modal.set(True)
            ui.notification_show(f"✅ {msg}", type="message", duration=4)
        else:
            state.error_modal_message.set(msg)
            state.show_error_modal.set(True)

    # 2. Filter dropdown hanya bekerja jika data sudah pernah di-sync
    @reactive.Effect
    @reactive.event(input.change_rk_branch)
    def _on_change_rk_branch():
        val = input.change_rk_branch()
        if state.rk_processed():
            state.apply_reloc_koli_filters(branch_filter=val)
        else:
            state.rk_filter_branch.set(val)

    @reactive.Effect
    @reactive.event(input.change_rk_type)
    def _on_change_rk_type():
        val = input.change_rk_type()
        if state.rk_processed():
            state.apply_reloc_koli_filters(type_filter=val)
        else:
            state.rk_filter_type.set(val)

    # 3. Kontainer Hasil: Menampilkan placeholder ramah sebelum tombol SYNC diklik
    @render.ui
    def reloc_koli_results_container():
        if not state.rk_processed():
            return ui.div(
                ui.div(
                    ui.tags.i(class_="fa-solid fa-cloud-arrow-down", style="font-size: 32px; color: #10B981; margin-bottom: 10px;"),
                    ui.h4("Data Reloc Koli Belum Dimuat", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 6px 0;"),
                    ui.p("Silakan klik tombol 'SYNC DATA SPREADSHEET' di pojok kanan atas untuk memuat data stok terbaru dan pembanding PREV.", style="color: #718096; font-size: 13px; margin: 0;"),
                    style="text-align: center; padding: 3rem 1.5rem;"
                ),
                style="background: white; border-radius: 12px; border: 2px dashed #CBD5E0; margin-top: 1rem;"
            )

        from views import dark_metric_box_with_delta

        tot_bin = state.rk_total_bin()
        genap_bin = state.rk_genap_bin()
        reloc_bin = state.rk_reloc_bin()
        pct_genap = state.rk_pct_genap()
        pct_reloc = state.rk_pct_reloc()

        kl1_tot = state.rk_kl1_total()
        kl1_gen = state.rk_kl1_genap()
        kl1_rel = state.rk_kl1_reloc()
        kl1_pct_ok = round((kl1_gen / kl1_tot * 100.0), 1) if kl1_tot > 0 else 0.0

        kl2_tot = state.rk_kl2_total()
        kl2_gen = state.rk_kl2_genap()
        kl2_rel = state.rk_kl2_reloc()
        kl2_pct_ok = round((kl2_gen / kl2_tot * 100.0), 1) if kl2_tot > 0 else 0.0

        other_cnt = state.rk_other_bin()
        delta_rows = state.df_rk_delta_rows()
        prev_lbl = f" • Pembanding: {state.rk_prev_label()}" if state.rk_has_prev() else " • (Belum ada sheet PREV)"

        proportion_bar = ui.div(
            ui.div(
                ui.span(f"Genap: {pct_genap:.1f}%  |  Perlu Reloc: {pct_reloc:.1f}%", style="font-size: 12px; font-weight: 800; color: #4A5568;"),
                style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px; flex-wrap: wrap; gap: 6px;"
            ),
            ui.div(
                ui.div(
                    style=f"width: {pct_genap:.1f}%; height: 16px; background: #10B981; transition: width 0.4s ease;" if pct_genap > 0 else "display: none;",
                    title=f"Sudah Genap: {pct_genap:.1f}%"
                ),
                ui.div(
                    style=f"width: {pct_reloc:.1f}%; height: 16px; background: #E53E3E; transition: width 0.4s ease;" if pct_reloc > 0 else "display: none;",
                    title=f"Perlu Reloc: {pct_reloc:.1f}%"
                ),
                style="display: flex; width: 100%; background: #E2E8F0; border-radius: 8px; overflow: hidden; height: 16px;"
            ),
            style="background: #F8FAFC; border: 1px solid #CBD5E0; padding: 1rem 1.25rem; border-radius: 10px; margin-bottom: 1.25rem;"
        )

        # 5 KPI Cards dengan Delta Kenaikan & Penurunan vs PREV
        kpi_row1 = ui.div(
            dark_metric_box_with_delta(
                "📦 TOTAL BIN KOLI (KL1 & KL2)", f"{tot_bin:,} BIN",
                state.rk_delta_total_bin(), " BIN", "#3182CE", vs_label="vs PREV"
            ),
            dark_metric_box_with_delta(
                "✅ BIN SUDAH GENAP", f"{genap_bin:,} BIN ({pct_genap:.1f}%)",
                state.rk_delta_pct_genap(), "%", "#10B981", vs_label="vs PREV"
            ),
            dark_metric_box_with_delta(
                "🚨 BIN PERLU RELOC", f"{reloc_bin:,} BIN ({pct_reloc:.1f}%)",
                state.rk_delta_pct_reloc(), "%", "#E53E3E", invert_color=True, vs_label="vs PREV"
            ),
            dark_metric_box_with_delta(
                "📦 KL1 (WAJIB GENAP 6)", f"{kl1_gen:,}/{kl1_tot:,} ({kl1_pct_ok:.1f}%)",
                state.rk_delta_kl1_pct_ok(), "%", "#C5A059", vs_label="vs PREV"
            ),
            dark_metric_box_with_delta(
                "📦 KL2 (WAJIB GENAP 12)", f"{kl2_gen:,}/{kl2_tot:,} ({kl2_pct_ok:.1f}%)",
                state.rk_delta_kl2_pct_ok(), "%", "#805AD5", vs_label="vs PREV"
            ),
            style="display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
        )

        sub_info_kl = ui.div(
            ui.span(
                f"• KL1 Perlu Reloc: {kl1_rel:,} BIN   |   • KL2 Perlu Reloc: {kl2_rel:,} BIN   |   "
                f"• BIN Genap Δ: {state.rk_delta_genap_bin():+d} BIN   |   • BIN Perlu Reloc Δ: {state.rk_delta_reloc_bin():+d} BIN   |   "
                f"• BIN KL/KOLI Lainnya: {other_cnt:,} BIN",
                style="font-size: 12px; font-weight: 700; color: #4A5568;"
            ),
            ui.download_button(
                "btn_dl_reloc_koli",
                ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px;"), "DOWNLOAD REPORT RELOC KOLI (.XLSX)"),
                style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border-radius: 6px; border: none; padding: 8px 16px; cursor: pointer; font-size: 12px; box-shadow: 0 2px 6px rgba(16,185,129,0.3);"
            ),
            style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem; flex-wrap: wrap; gap: 10px;"
        )

        return ui.div(
            kpi_row1,
            proportion_bar,
            sub_info_kl,
            ui.navset_card_tab(
                ui.nav_panel(
                    f"🚨 BIN PERLU RELOC ({reloc_bin})",
                    ui.div(
                        render_clean_table(state.df_rk_reloc_headers(), state.df_rk_reloc_rows(), "tbl_rk_reloc"),
                        style="padding: 0.75rem 0;"
                    )
                ),
                ui.nav_panel(
                    f"📦 DETAIL SKU DALAM BIN RELOC ({len(state.df_rk_detail_rows())})",
                    ui.div(
                        render_clean_table(state.df_rk_detail_headers(), state.df_rk_detail_rows(), "tbl_rk_detail"),
                        style="padding: 0.75rem 0;"
                    )
                ),
                ui.nav_panel(
                    f"✅ BIN SUDAH GENAP ({genap_bin})",
                    ui.div(
                        render_clean_table(state.df_rk_genap_headers(), state.df_rk_genap_rows(), "tbl_rk_genap"),
                        style="padding: 0.75rem 0;"
                    )
                ),
                ui.nav_panel(
                    f"ℹ️ KL / KOLI LAINNYA ({other_cnt})",
                    ui.div(
                        render_clean_table(state.df_rk_other_headers(), state.df_rk_other_rows(), "tbl_rk_other"),
                        style="padding: 0.75rem 0;"
                    )
                ),
                ui.nav_panel(
                    f"🔄 DELTA VS PREV ({len(delta_rows)})",
                    ui.div(
                        render_clean_table(state.df_rk_delta_headers(), delta_rows, "tbl_rk_delta"),
                        style="padding: 0.75rem 0;"
                    )
                )
            ),
            style="width: 100%; background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0;"
        )
    @render.download(
        filename=lambda: f"RELOC_KOLI_TO_KOLI_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"
    )
    def btn_dl_reloc_koli():
        sheets_list = [
            ("1_BIN_PERLU_RELOC", getattr(state, "_raw_df_rk_reloc", pd.DataFrame())),
            ("2_DETAIL_SKU_RELOC", getattr(state, "_raw_df_rk_detail", pd.DataFrame())),
            ("3_BIN_SUDAH_GENAP", getattr(state, "_raw_df_rk_genap", pd.DataFrame())),
            ("4_KL_KOLI_LAINNYA", getattr(state, "_raw_df_rk_other", pd.DataFrame())),
        ]
        yield build_full_report_bytes(sheets_list)
from pathlib import Path

app = App(app_ui, server)
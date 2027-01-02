import os
import json
import random
import base64
from datetime import datetime
import pandas as pd 
from shiny import ui, reactive
from state import AppState
from config import safe_int

# Helper membaca gambar otomatis agar tidak pernah broken
def get_image_base64(filename):
    try:
        if os.path.exists(filename):
            with open(filename, "rb") as f:
                encoded = base64.b64encode(f.read()).decode("utf-8")
                return f"data:image/png;base64,{encoded}"
    except Exception:
        pass
    return f"./{filename}"

# ==============================================================================
# CSS & JAVASCRIPT ASSETS (ZERO-GLITCH, ANTI-JUMP UPLOAD & FREE SCROLL)
# ==============================================================================
CUSTOM_HEAD = ui.head_content(
    # --- 1. HTML NATIVE TITLE & FAVICON ---
    ui.tags.title("ZKN WAREHOUSE ERP"),
    ui.tags.link(rel="icon", type="image/png", href="./image_981625.png?v=99"),

    # --- 2. SCRIPT UTAMA ---
    ui.tags.script("""
        // --- 1. DEFINISI ROUTING MENU DI PALING AWAL (ANTI-UNDEFINED) ---
        function getContainer() {
            return document.getElementById("main-scroll-container");
        }

        window.setMenuRoute = function(menuName, slug) {
            try {
                if (typeof userScrollTop !== 'undefined') userScrollTop = 0;
                let c = getContainer();
                if (c) c.scrollTop = 0;

                let basePath = window.location.pathname.replace(/index\\.html$/, '');
                if (!basePath.endsWith('/')) basePath += '/';
                if (window.history.pushState) window.history.pushState(null, '', basePath + '#' + slug);
                else window.location.hash = '#' + slug;
            } catch(e) {
                try { window.location.hash = '#' + slug; } catch(err) {}
            }
            if (window.Shiny && window.Shiny.setInputValue) {
                Shiny.setInputValue('select_menu_item', menuName, {priority: 'event'});
            }
        };

        window.updateUrlMenu = function(menuName) {
            try {
                let slug = menuName.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
                if (window.history.pushState) window.history.pushState(null, '', '#' + slug);
                else window.location.hash = '#' + slug;
            } catch(e) {}
        };
        
        // --- 2. GEMBOK OTOMATIS JUDUL & FAVICON ---
        function setBrandTab() {
            if (document.title !== "ZKN WAREHOUSE ERP") document.title = "ZKN WAREHOUSE ERP";
            let favicon = document.querySelector("link[rel~='icon']");
            if (!favicon) {
                favicon = document.createElement('link');
                favicon.rel = 'icon';
                favicon.type = 'image/png';
                document.head.appendChild(favicon);
            }
            if (!favicon.href.includes("image_981625.png")) favicon.href = './image_981625.png?v=99';
        }
        setBrandTab();
        setInterval(setBrandTab, 1000);

        // --- AMAN: JANGAN RELOAD HALAMAN AGAR SESI & DATA TIDAK HILANG ---
        document.addEventListener("visibilitychange", function() {
            if (!document.hidden && window.Shiny && window.Shiny.setInputValue) {
                // Cukup kirim ping ringan agar websocket bangun kembali tanpa merusak halaman
                Shiny.setInputValue('_app_heartbeat', Date.now());
            }
        });

        // Hapus reload otomatis saat disconnected; biarkan UI tetap utuh
        if (window.jQuery) {
            $(document).on('shiny:disconnected', function() {
                console.warn("Koneksi server sempat terputus, data di layar tetap dipertahankan.");
            });
        }

        // --- CLIENT-SIDE KEEPALIVE (Mencegah Browser/Nginx Memutus Koneksi) ---
        setInterval(function() {
            if (!document.hidden && window.Shiny && window.Shiny.setInputValue) {
                Shiny.setInputValue('_app_heartbeat', Date.now());
            }
        }, 25000); // Kirim sinyal setiap 25 detik

        // --- 3. ENGINE PAGINASI CEPAT (0ms) ---
        window.fastTables = window.fastTables || {};
        window.renderFastTablePage = function(tableId) {
            let tState = window.fastTables[tableId];
            if (!tState) return;
            let tbody = document.getElementById(tableId + "_tbody");
            if (!tbody) return;

            let total = tState.data.length;
            let size = tState.pageSize === -1 ? total : tState.pageSize;
            let maxPages = Math.max(1, Math.ceil(total / size));
            if (tState.currentPage > maxPages) tState.currentPage = maxPages;
            if (tState.currentPage < 1) tState.currentPage = 1;

            let start = (tState.currentPage - 1) * size;
            let end = Math.min(start + size, total);

            let htmlStr = "";
            for (let i = start; i < end; i++) {
                let row = tState.data[i];
                htmlStr += "<tr>";
                for (let j = 0; j < row.length; j++) {
                    let cell = row[j] !== null && row[j] !== undefined ? String(row[j]).trim() : "";
                    if (/^-?\\d+\\.0+$/.test(cell)) cell = cell.replace(/\\.0+$/, "");
                    htmlStr += "<td>" + cell + "</td>";
                }
                htmlStr += "</tr>";
            }
            tbody.innerHTML = htmlStr;

            let info = document.getElementById(tableId + "_info");
            let pageNum = document.getElementById(tableId + "_page_num");
            let prevBtn = document.getElementById(tableId + "_prev_btn");
            let nextBtn = document.getElementById(tableId + "_next_btn");

            if (info) {
                let dispStart = total > 0 ? (start + 1) : 0;
                info.innerText = "Menampilkan " + dispStart + " - " + end + " dari " + total.toLocaleString() + " baris";
            }
            if (pageNum) pageNum.innerText = "Hal " + tState.currentPage + " / " + maxPages;
            if (prevBtn) prevBtn.disabled = (tState.currentPage <= 1);
            if (nextBtn) nextBtn.disabled = (tState.currentPage >= maxPages);
        };

        window.changeFastPageSize = function(tableId, sizeVal) {
            if (window.fastTables[tableId]) {
                window.fastTables[tableId].pageSize = parseInt(sizeVal);
                window.fastTables[tableId].currentPage = 1;
                window.renderFastTablePage(tableId);
            }
        };

        window.navFastTablePage = function(tableId, delta) {
            if (window.fastTables[tableId]) {
                window.fastTables[tableId].currentPage += delta;
                window.renderFastTablePage(tableId);
            }
        };

        // --- 4. HUMAN-AWARE ZERO-GLITCH SCROLL ENGINE ---
        let userScrollTop = 0;
        let isHumanScrolling = false;
        let humanScrollTimer = null;
        let isFileInteracting = false;

        function markHumanScroll() {
            isHumanScrolling = true;
            clearTimeout(humanScrollTimer);
            humanScrollTimer = setTimeout(function() {
                isHumanScrolling = false;
            }, 250);
        }

        window.addEventListener('wheel', markHumanScroll, { passive: true, capture: true });
        window.addEventListener('touchmove', markHumanScroll, { passive: true, capture: true });
        window.addEventListener('keydown', function(e) {
            if ([32, 33, 34, 35, 36, 38, 40].includes(e.keyCode)) markHumanScroll();
        }, { passive: true, capture: true });
        
        document.addEventListener('mousedown', function(e) {
            let c = getContainer();
            if (c) {
                let rect = c.getBoundingClientRect();
                if (e.clientX >= rect.right - 25) markHumanScroll();
            }
        }, true);
        document.addEventListener('mousemove', function(e) {
            if (e.buttons === 1) markHumanScroll();
        }, true);

        document.addEventListener('scroll', function(e) {
            let c = getContainer();
            if (!c) return;

            if (e.target === c || e.target === document) {
                if (isHumanScrolling) {
                    userScrollTop = c.scrollTop;
                } else if (userScrollTop > 0 && c.scrollTop === 0) {
                    c.scrollTop = userScrollTop;
                }
            }
        }, true);

        // --- 5. SPINNER CONTROLLER (STABIL & TIDAK HILANG SEBELUM PROSES SELESAI) ---
        window.hideGlobalSpinner = function() {
            clearTimeout(window.spinnerSafetyTimer);
            if (document.body) document.body.classList.remove('process-running');
            let spinner = document.getElementById('global_reflex_loading');
            if (spinner) spinner.style.display = 'none';
        };

        window.showGlobalSpinner = function() {
            let spinner = document.getElementById('global_reflex_loading');
            if (spinner) spinner.style.display = 'flex';
            if (document.body) document.body.classList.add('process-running');

            clearTimeout(window.spinnerSafetyTimer);
            // Safety timeout 180 detik (3 menit) agar proses kalkulasi besar tidak diputus di tengah jalan
            window.spinnerSafetyTimer = setTimeout(function() {
                window.hideGlobalSpinner();
            }, 180000);
        };

        document.addEventListener("DOMContentLoaded", function() {
            let h = window.location.hash.replace('#', '').trim();
            if (h && window.Shiny) {
                setTimeout(function() { Shiny.setInputValue('initial_url_hash', h, {priority: 'event'}); }, 500);
            }
        });

        // --- 6. SHINY EVENT LISTENERS (HANYA TUTUP SAAT BENAR-BENAR SELESAI / IDLE) ---
        if (window.jQuery) {
            $(document).on('shiny:fileuploaded shiny:inputchanged', function() {
                let c = getContainer();
                if (c && userScrollTop > 0) {
                    c.scrollTop = userScrollTop;
                }
            });

            // HANYA tutup spinner ketika Shiny selesai memproses SEMUA kalkulasi (shiny:idle) atau terjadi error
            // (shiny:value sengaja dihapus agar spinner tidak menutup sebelum waktunya)
            $(document).on('shiny:idle shiny:error', function() {
                window.hideGlobalSpinner();
            });

            // Tutup spinner jika modal berhasil / modal error muncul di layar
            $(document).on('shiny:visualchange', function() {
                let hasModal = document.getElementById('success-modal-overlay') || 
                               document.getElementById('error-modal-overlay');
                if (hasModal) {
                    window.hideGlobalSpinner();
                }
            });
        }

        // --- 7. KEEPALIVE RINGAN (Mencegah Browser Memutus WebSocket Saat Tab Ditinggal) ---
        setInterval(function() {
            if (!document.hidden && window.Shiny && window.Shiny.setInputValue) {
                Shiny.setInputValue('_app_keepalive', Date.now());
            }
        }, 20000);
    """),

    # --- 3. FONT AWESOME ICONS ---
    ui.tags.link(rel="stylesheet", href="https://cdnjs.cloudflare.com/ajax/libs/font-awesome/6.4.0/css/all.min.css"),

    # --- 4. CSS STYLING LENGKAP ASLI (DILENGKAPI ANTI-REDUP RECONNECT) ---
    ui.tags.style("""
        /* BATAS KOTAK & HIGHLIGHT TAB PHYSICAL INVENTORY */
        .ppa-tabset-styled .card-header {
            background-color: #F1F5F9 !important;
            border-bottom: 2px solid #CBD5E0 !important;
            padding: 10px 12px !important;
        }
        .ppa-tabset-styled .card-header-tabs {
            margin: 0 !important;
            border-bottom: none !important;
            display: flex !important;
            flex-wrap: wrap !important;
            gap: 8px !important;
        }
        .ppa-tabset-styled .nav-tabs .nav-link {
            background-color: #FFFFFF !important;
            color: #334155 !important;
            border: 1.5px solid #CBD5E0 !important;
            border-radius: 8px !important;
            padding: 7px 12px !important;
            font-size: 12px !important;
            font-weight: 700 !important;
            transition: all 0.15s ease !important;
        }
        .ppa-tabset-styled .nav-tabs .nav-link:hover {
            background-color: #E2E8F0 !important;
            border-color: #94A3B8 !important;
            color: #0F172A !important;
        }
        .ppa-tabset-styled .nav-tabs .nav-link.active {
            background: linear-gradient(135deg, #E50914 0%, #B20710 100%) !important;
            color: #FFFFFF !important;
            border-color: #B20710 !important;
            font-weight: 800 !important;
            box-shadow: 0 3px 10px rgba(229, 9, 20, 0.28) !important;
        }

        * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
        body, html { height: 100%; width: 100%; overflow-x: hidden; background-color: #111318; margin: 0; padding: 0; }
        
        #main-scroll-container {
            overflow-y: auto !important;
            overflow-x: hidden !important;
            scroll-behavior: auto !important;
            overscroll-behavior: contain !important;
            -webkit-overflow-scrolling: touch;
        }

        /* 🌟 CEGAH LAYAR MENJADI ABU-ABU/REDUP SAAT WEBSOCKET RECONNECT */
        #shiny-disconnected-overlay {
            display: none !important;
            opacity: 0 !important;
            pointer-events: none !important;
        }
        
        .shiny-disconnected {
            opacity: 1 !important;
            filter: none !important;
        }

        /* POSISI INPUT FILE PERSIS DI DALAM TOMBOL (CEGAH LOMPATAN SAAT DIKLIK) */
        .btn-file {
            position: relative !important;
            overflow: hidden !important;
            cursor: pointer !important;
        }
        .btn-file input[type="file"],
        .reflex-upload-container input[type="file"] {
            position: absolute !important;
            top: 0 !important;
            left: 0 !important;
            width: 100% !important;
            height: 100% !important;
            opacity: 0 !important;
            cursor: pointer !important;
            margin: 0 !important;
            padding: 0 !important;
            display: block !important;
            z-index: 5 !important;
        }

        .reflex-upload-container {
            border: 2px dashed #000000 !important;
            border-radius: 8px;
            background: #F8FAFC;
            padding: 1.25rem 1.5rem;
            min-height: 85px;
            width: 100%;
            display: flex !important;
            align-items: center !important;
            justify-content: flex-start !important;
            position: relative !important;
            transition: border-color 0.15s ease, background-color 0.15s ease !important;
        }
        .reflex-upload-container:hover {
            border-color: #C5A059 !important;
            background-color: #FFFFFF !important;
        }
        .reflex-upload-container .shiny-input-container { margin-bottom: 0 !important; width: 100%; display: flex !important; align-items: center !important; }
        .reflex-upload-container .input-group { display: flex !important; align-items: center !important; width: 100% !important; margin-bottom: 0 !important; }
        .reflex-upload-container .input-group-prepend, .reflex-upload-container .input-group-btn { display: flex !important; align-items: center !important; margin: 0 !important; }
        .reflex-upload-container .btn-file {
            background-color: #C5A059 !important; color: white !important; font-weight: bold !important;
            border-radius: 6px !important; border: none !important; padding: 8px 18px !important;
            margin-right: 14px !important; display: inline-flex !important; align-items: center !important; height: 38px !important;
        }
        .reflex-upload-container input[type="text"].form-control {
            background-color: transparent !important; border: none !important; color: #38A169 !important;
            font-weight: 700 !important; font-size: 14px !important; box-shadow: none !important;
            padding: 0 !important; height: 38px !important; line-height: 38px !important; display: flex !important;
            align-items: center !important; width: 100% !important; flex: 1 1 auto !important;
            overflow: hidden !important; text-overflow: ellipsis !important; white-space: nowrap !important;
        }
        .reflex-upload-container input[type="text"].form-control::placeholder { color: #718096 !important; font-weight: normal !important; font-size: 13px !important; }

        .reflex-upload-container .shiny-file-input-progress,
        .reflex-upload-container .progress,
        .csv-batch-box .shiny-file-input-progress,
        .csv-batch-box .progress { display: none !important; visibility: hidden !important; height: 0 !important; margin: 0 !important; padding: 0 !important; opacity: 0 !important; }

        .csv-batch-box {
            border: 2px dashed #000000 !important; border-radius: 12px; background: #FFF5F5;
            padding: 2rem 1.5rem; width: 100%; text-align: center; margin-bottom: 1.25rem;
            display: flex; flex-direction: column; align-items: center; justify-content: center;
        }

        /* HILANGKAN LAYAR REDUP / BLUR BAWAAN SHINY SAAT REKALKULASI */
        .recalculating, 
        .shiny-output-binding-busy,
        .shiny-bound-output.recalculating {
            opacity: 1 !important;
            filter: none !important;
            transition: none !important;
        }

        /* Jaga input search tetap fokus dan tidak berkedip */
        #ll01_global_note:focus, 
        #ll01_global_tgl_start:focus, 
        #ll01_global_tgl_end:focus {
            outline: none;
            border-color: #3182CE !important;
        }
        .csv-batch-box .shiny-input-container { margin-bottom: 0 !important; width: 100%; }
        .csv-batch-box .input-group { display: flex !important; align-items: center !important; width: 100% !important; margin-bottom: 0 !important; }
        .csv-batch-box .btn-file { background: #1A202C !important; color: #FFFFFF !important; font-weight: 700 !important; border-radius: 6px !important; border: none !important; padding: 8px 16px !important; margin-right: 10px !important; }
        .csv-batch-box input[type="text"].form-control { background-color: transparent !important; border: none !important; color: #2D3748 !important; font-weight: 700 !important; font-size: 13px !important; box-shadow: none !important; }

        .selectize-control .selectize-input {
            background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%234A5568' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='6 9 12 15 18 9'%3E%3C/polyline%3E%3C/svg%3E") !important;
            background-repeat: no-repeat !important;
            background-position: right 0.75rem center !important;
            background-size: 14px 14px !important;
            padding-right: 2.25rem !important;
        }

        .selectize-control .selectize-input.dropdown-active {
            background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%23E50914' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='18 15 12 9 6 15'%3E%3C/polyline%3E%3C/svg%3E") !important;
        }

        select.form-control, select {
            background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='16' height='16' viewBox='0 0 24 24' fill='none' stroke='%234A5568' stroke-width='2.5' stroke-linecap='round' stroke-linejoin='round'%3E%3Cpolyline points='6 9 12 15 18 9'%3E%3C/polyline%3E%3C/svg%3E") !important;
            background-repeat: no-repeat !important;
            background-position: right 0.75rem center !important;
            background-size: 14px 14px !important;
            padding-right: 2.25rem !important;
            -webkit-appearance: none !important;
            -moz-appearance: none !important;
            appearance: none !important;
        }

        @keyframes blinkAnimation {
            0% { opacity: 1; transform: scale(1); }
            50% { opacity: 0.25; transform: scale(0.75); }
            100% { opacity: 1; transform: scale(1); }
        }
        .blink-online { animation: blinkAnimation 1.5s infinite ease-in-out; }

        .reflex-spinner-red {
            width: 38px; height: 38px;
            border: 3.5px solid rgba(229, 9, 20, 0.2);
            border-top-color: #E50914; border-radius: 50%;
            animation: reflexSpin 0.75s linear infinite;
        }
        @keyframes reflexSpin { 0% { transform: rotate(0deg); } 100% { transform: rotate(360deg); } }

        #global_reflex_loading { display: none; cursor: pointer; }
        body.process-running #global_reflex_loading {
            display: flex !important; position: fixed !important;
            top: 0 !important; left: 0 !important; width: 100vw !important; height: 100vh !important;
            background: rgba(0, 0, 0, 0.5) !important; z-index: 99990 !important;
            align-items: center !important; justify-content: center !important;
        }

        body:has(#success-modal-overlay) #global_reflex_loading,
        body:has(#error-modal-overlay) #global_reflex_loading { display: none !important; }

        #success-modal-overlay, #error-modal-overlay { z-index: 999999 !important; }

        @keyframes popIn { 0% { transform: scale(0.5); opacity: 0; } 70% { transform: scale(1.15); opacity: 1; } 100% { transform: scale(1); opacity: 1; } }
        .animate-pop { animation: popIn 0.45s cubic-bezier(0.175, 0.885, 0.32, 1.275) forwards; }
        
        #shiny-notification-panel { top: 25px !important; right: 25px !important; bottom: auto !important; left: auto !important; position: fixed !important; z-index: 999999 !important; width: 360px !important; }
        .shiny-notification { border-radius: 10px !important; box-shadow: 0 10px 25px rgba(0,0,0,0.18) !important; font-weight: 700 !important; font-size: 13px !important; padding: 14px 18px !important; margin-bottom: 10px !important; }
        .shiny-notification-message { background: linear-gradient(135deg, #10B981 0%, #059669 100%) !important; color: #FFFFFF !important; border: none !important; }
        .shiny-notification-error { background: linear-gradient(135deg, #E50914 0%, #B20710 100%) !important; color: #FFFFFF !important; border: none !important; }
        .shiny-notification-warning { background: linear-gradient(135deg, #DD6B20 0%, #C05621 100%) !important; color: #FFFFFF !important; border: none !important; }

        .custom-clean-table { width: 100%; border-collapse: collapse; font-size: 13px; text-align: left; }
        .custom-clean-table th { background: #EDF2F7; color: #1A202C; font-weight: bold; font-size: 12px; padding: 10px; white-space: nowrap; border-bottom: 1px solid #CBD5E0; }
        .custom-clean-table td { color: #2D3748; padding: 8px 10px; white-space: nowrap; border-bottom: 1px solid #EDF2F7; }
        .custom-clean-table tr:hover { background-color: #F8FAFC; }
        
        .btn-red-gradient {
            background: linear-gradient(135deg, #E50914 0%, #B20710 100%) !important;
            color: #FFFFFF !important; font-weight: 800 !important; border-radius: 6px !important;
            border: none !important; cursor: pointer; box-shadow: 0 4px 12px rgba(229, 9, 20, 0.25);
            padding: 0.75rem 1.5rem; transition: all 0.2s ease;
        }
        .btn-red-gradient:hover { filter: brightness(1.1); }
        .btn-locked { background-color: #E50914 !important; opacity: 0.5 !important; color: white !important; font-weight: bold !important; border-radius: 6px !important; cursor: not-allowed !important; border: none !important; padding: 0.75rem 1.5rem; }

        .btn-page-nav {
            background: #FFFFFF; border: 1.5px solid #CBD5E0; border-radius: 6px;
            padding: 4px 12px; font-weight: 700; font-size: 12px; color: #1A202C;
            cursor: pointer; transition: all 0.2s ease;
        }
        .btn-page-nav:hover:not(:disabled) { background: #EDF2F7; border-color: #A0AEC0; }
        .btn-page-nav:disabled { opacity: 0.35; cursor: not-allowed; }

        details { border: 1px solid #E2E8F0; border-radius: 6px; margin-bottom: 8px; background: #FFFFFF; }
        summary { font-weight: bold; padding: 10px 14px; cursor: pointer; color: #1A202C; background: #F8FAFC; border-radius: 6px; }
        details[open] summary { border-bottom: 1px solid #E2E8F0; border-radius: 6px 6px 0 0; }
        .accordion-content { padding: 14px; font-size: 13px; color: #4A5568; background: #F7FAFC; }
    """),

    # --- 5. SCRIPT LIVE TIMER ---
    ui.tags.script("""
        setInterval(function() {
            let elStore = document.getElementById('login-time-store');
            let elTimer = document.getElementById('live-timer');
            if (elStore && elTimer) {
                let loginTime = parseInt(elStore.innerText);
                if (loginTime && loginTime > 0) {
                    let now = new Date().getTime();
                    let diff = Math.floor((now - loginTime) / 1000);
                    let h = String(Math.floor(diff / 3600)).padStart(2, '0');
                    let m = String(Math.floor((diff % 3600) / 60)).padStart(2, '0');
                    let s = String(diff % 60).padStart(2, '0');
                    elTimer.innerText = h + ':' + m + ':' + s;
                } else { elTimer.innerText = "00:00:00"; }
            }
        }, 1000);
    """)
)


# ==============================================================================
# MAPPING CABANG & BIN
# ==============================================================================
BRANCH_BIN_MAPPING = {
    "SURABAYA": ["GUDANG LT.2", "LIVE", "GL1-DC-KL2", "GL1-DC-KL1", "GL2-STORE", "GL2-STR", "OFFLINE", "TOKO", "GL1-DC", "RAK ACC LT.1", "GL3-DC-A", "GL3-DC-B", "GL3-DC-C", "GL3-DC-D", "GL3-DC-E", "GL3-DC-F", "GL3-DC-G", "GL3-DC-H", "GL3-DC-I", "GL3-DC-J", "GL4-DC-KL", "GL3-DC-RAK", "GL4-DC-RAK", "PUTAWAY", "KEEP AMP", "MARKOM", "DEFECT", "REJECT", "INBOUND", "BANDING"],
    "MALANG": ["GL1-BACKLINE", "GL1-C1", "GL1-C2", "GL1-C3-CTN", "GL1-C4-KL3", "GL1-KAVLING2", "DAU", "KAV2", "KAV7", "KAV8", "KAV9", "KAV10", "GL1-C0", "OFFLINE", "TOKO", "PUTAWAY", "KEEP AMP", "MARKOM", "DEFECT", "REJECT", "INBOUND", "REFUND", "BANDING"],
    "JEMBER": ["GL2-JBR", "GUDANG", "GL2-JBR-KL1", "GL2-JBR-KL2", "GL2-JBR-CTN", "GL2-JBR-GKH", "GL2-JBR-KL3", "GL2-JBR-KOLI2", "EVENT", "GAGAL QC", "INBOUND", "PUTAWAY", "REFUND", "DEFECT", "REJECT", "OFFLINE", "TOKO", "BANDING"],
    "KEDIRI": ["GL1-KDR-BACKLINE", "GL1-KDR", "GL2-KDR", "GL2-KDR-CTN", "GL3-KDR-KL1", "GL3-KDR-KL2", "GL3-KDR-KL3", "GL3-KOLI", "EVENT", "GAGAL QC", "INBOUND", "PUTAWAY", "REFUND", "DEFECT", "REJECT", "OFFLINE", "TOKO", "BANDING"],
    "SIDOARJO": ["GL2-SDA-RAK", "GL3-SDA", "GL3-SDA-BIN OFFLINE", "INBOUND", "PUTAWAY", "REFUND", "DEFECT", "REJECT", "OFFLINE", "TOKO", "BANDING", "EVENT", "GAGAL QC"],
    "SEMARANG": ["GL2-SMG", "GL2-SMG-CTN-", "GUDANG LT 2", "INBOUND", "PUTAWAY", "REFUND", "DEFECT", "REJECT", "OFFLINE", "TOKO", "BANDING", "EVENT", "GAGAL QC"],
    "HUB JAKARTA": ["GL1-JKT-A", "GL1-JKT-B", "GL1-JKT-C", "GL1-JKT-D", "GL1-JKT-E", "INBOUND", "PUTAWAY", "REFUND", "GAGAL QC", "RU HUB"],
    "ONLINE HUB SURABAYA": ["ONL","HUB","ONL-KL1","ONL-KL2"],
    "ONLINE HUB MALANG": ["HUB"]
}

# Helper UI Components
def metric_box(title: str, val_str: str, text_color: str, bg_gradient: str):
    return ui.div(
        ui.div(title, style="color: #4A5568; font-size: 11px; font-weight: 800; text-transform: uppercase; margin-bottom: 4px;"),
        ui.div(val_str, style=f"color: {text_color}; font-size: 20px; font-weight: 800;"),
        style=f"background: {bg_gradient}; padding: 1rem; border-radius: 12px; border: 1px solid rgba(0,0,0,0.06); text-align: center; width: 100%; box-shadow: 0 2px 6px rgba(0,0,0,0.03);"
    )

def dark_metric_box(title: str, val_str: str, border_color: str):
    return ui.div(
        ui.div(title, style="color: #A0AEC0; font-size: 11px; font-weight: bold; margin-bottom: 4px;"),
        ui.div(val_str, style=f"color: {border_color}; font-size: 22px; font-weight: bold;"),
        style=f"background: #1A1A1A; padding: 1rem; border-radius: 8px; border-left: 4px solid {border_color}; width: 100%; text-align: center;"
    )
def ongkir_dark_card(title: str, val_str: str, border_color: str, text_color: str):
    return ui.div(
        ui.span(title, style="color: #A0AEC0; font-size: 0.85rem; font-weight: bold; display: block; margin-bottom: 4px;"),
        ui.span(val_str, style=f"color: {text_color}; font-size: 1.7rem; font-weight: 800;"),
        style=f"""
            background: linear-gradient(135deg, #1a1d2e 0%, #252a3d 100%);
            padding: 16px 18px;
            border-radius: 12px;
            border-left: 5px solid {border_color};
            box-shadow: 2px 4px 15px rgba(0,0,0,0.3);
            width: 100%;
        """
    )
def render_clean_table(headers: list, rows: list, table_id: str = None):
    if not rows or len(rows) == 0:
        return ui.div(
            ui.div("Tidak ada data untuk ditampilkan.", style="color: #718096; padding: 1.5rem; font-style: italic; text-align: center;"), 
            style="background: white; border-radius: 8px; border: 1px solid #E2E8F0; width: 100%;"
        )
    
    if not table_id:
        table_id = f"tbl_{random.randint(100000, 999999)}"

    th_cells = [ui.tags.th(str(h)) for h in headers]

    # 🌟 PROTEKSI: Batasi data preview di browser maksimal 250 baris agar browser tidak macet
    MAX_PREVIEW = 250
    total_asli = len(rows)
    display_rows = rows[:MAX_PREVIEW]
    is_truncated = total_asli > MAX_PREVIEW

    json_data = json.dumps(display_rows)

    warning_banner = ui.div()
    if is_truncated:
        warning_banner = ui.div(
            f"ℹ️ Menampilkan preview {MAX_PREVIEW:,} dari total {total_asli:,} baris. Silakan klik tombol Download Excel untuk mengunduh seluruh data lengkap.",
            style="background: #EBF8FF; color: #2B6CB0; font-size: 12px; font-weight: 600; padding: 6px 12px; border-radius: 6px; margin-bottom: 8px; border: 1px solid #BEE3F8;"
        )

    return ui.div(
        warning_banner,
        ui.div(
            ui.div(
                ui.span("Tampilkan", style="font-size: 13px; font-weight: 700; color: #4A5568;"),
                ui.tags.select(
                    ui.tags.option("10", value="10", selected=True),
                    ui.tags.option("25", value="25"),
                    ui.tags.option("50", value="50"),
                    ui.tags.option("100", value="100"),
                    ui.tags.option("Semua Preview", value="-1"),
                    onchange=f"window.changeFastPageSize('{table_id}', this.value)",
                    style="padding: 4px 10px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12px; outline: none; background: white; cursor: pointer;"
                ),
                ui.span("baris per halaman", style="font-size: 13px; font-weight: 700; color: #4A5568;"),
                style="display: flex; align-items: center; gap: 8px;"
            ),
            style="display: flex; justify-content: flex-start; align-items: center; width: 100%; margin-bottom: 0.6rem;"
        ),
        ui.div(
            ui.tags.table(
                ui.tags.thead(ui.tags.tr(*th_cells)),
                ui.tags.tbody(id=f"{table_id}_tbody"),
                id=table_id,
                class_="custom-clean-table"
            ),
            style="overflow-x: auto; width: 100%; background: white; border-radius: 8px; border: 1px solid #E2E8F0;"
        ),
        ui.div(
            ui.div(id=f"{table_id}_info", style="font-size: 12px; font-weight: 600; color: #718096;"),
            ui.div(
                ui.tags.button("❮ Prev", id=f"{table_id}_prev_btn", onclick=f"window.navFastTablePage('{table_id}', -1)", class_="btn-page-nav"),
                ui.span("Hal 1 / 1", id=f"{table_id}_page_num", style="font-weight: 800; font-size: 12px; color: #1A202C; padding: 0 6px;"),
                ui.tags.button("Next ❯", id=f"{table_id}_next_btn", onclick=f"window.navFastTablePage('{table_id}', 1)", class_="btn-page-nav"),
                style="display: flex; align-items: center; gap: 6px;"
            ),
            style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-top: 0.75rem; padding: 0 4px;"
        ),
        ui.tags.script(f"""
            (function() {{
                window.fastTables = window.fastTables || {{}};
                window.fastTables['{table_id}'] = {{
                    data: {json_data},
                    pageSize: 10,
                    currentPage: 1
                }};
                window.renderFastTablePage('{table_id}');
            }})();
        """),
        style="width: 100%; margin-bottom: 0.5rem;"
    )

def render_pil_editable_table(headers: list, rows: list, table_id: str, level_name: str, key_cols: list, soh_col_name: str):
    if not rows or len(rows) == 0:
        return ui.div(
            ui.div("Tidak ada data untuk ditampilkan.", style="color: #718096; padding: 1.5rem; font-style: italic; text-align: center;"),
            style="background: white; border-radius: 8px; border: 1px solid #E2E8F0; width: 100%;"
        )

    th_cells = [ui.tags.th(str(h)) for h in headers]

    real_idx = headers.index("REAL DITEMUKAN") if "REAL DITEMUKAN" in headers else -1
    sel_idx = headers.index("SELISIH") if "SELISIH" in headers else -1
    soh_idx = headers.index(soh_col_name) if soh_col_name in headers else -1
    key_indices = [headers.index(k) for k in key_cols if k in headers]

    row_keys = []
    for r in rows:
        row_keys.append("|".join(str(r[ki]) for ki in key_indices))

    json_data = json.dumps(rows)
    json_keys = json.dumps(row_keys)

    return ui.div(
        ui.div(
            ui.div(
                ui.span("Tampilkan", style="font-size: 13px; font-weight: 700; color: #4A5568;"),
                ui.tags.select(
                    ui.tags.option("10", value="10", selected=True),
                    ui.tags.option("25", value="25"),
                    ui.tags.option("50", value="50"),
                    ui.tags.option("100", value="100"),
                    ui.tags.option("Semua", value="-1"),
                    onchange=f"window.changePilPageSize('{table_id}', this.value)",
                    style="padding: 4px 10px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12px; outline: none; background: white; cursor: pointer;"
                ),
                ui.span("baris per halaman", style="font-size: 13px; font-weight: 700; color: #4A5568;"),
                style="display: flex; align-items: center; gap: 8px;"
            ),
            ui.span("💡 Isi angka pada kotak kuning kolom REAL DITEMUKAN (otomatis tersimpan ke Excel)", style="font-size: 12px; font-weight: 700; color: #059669;"),
            style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 0.6rem; flex-wrap: wrap; gap: 8px;"
        ),
        ui.div(
            ui.tags.table(
                ui.tags.thead(ui.tags.tr(*th_cells)),
                ui.tags.tbody(id=f"{table_id}_tbody"),
                id=table_id,
                class_="custom-clean-table"
            ),
            style="overflow-x: auto; width: 100%; background: white; border-radius: 8px; border: 1px solid #E2E8F0;"
        ),
        ui.div(
            ui.div(id=f"{table_id}_info", style="font-size: 12px; font-weight: 600; color: #718096;"),
            ui.div(
                ui.tags.button("❮ Prev", id=f"{table_id}_prev_btn", onclick=f"window.navPilTablePage('{table_id}', -1)", class_="btn-page-nav"),
                ui.span("Hal 1 / 1", id=f"{table_id}_page_num", style="font-weight: 800; font-size: 12px; color: #1A202C; padding: 0 6px;"),
                ui.tags.button("Next ❯", id=f"{table_id}_next_btn", onclick=f"window.navPilTablePage('{table_id}', 1)", class_="btn-page-nav"),
                style="display: flex; align-items: center; gap: 6px;"
            ),
            style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-top: 0.75rem; padding: 0 4px;"
        ),
        ui.tags.script(f"""
            (function() {{
                window.pilTables = window.pilTables || {{}};
                window.pilDebounce = window.pilDebounce || {{}};

                function escHtml(s) {{
                    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
                }}

                window.renderPilTablePage = function(tid) {{
                    let st = window.pilTables[tid];
                    if (!st) return;
                    let tbody = document.getElementById(tid + "_tbody");
                    if (!tbody) return;

                    let total = st.data.length;
                    let size = st.pageSize === -1 ? Math.max(1, total) : st.pageSize;
                    let maxPages = Math.max(1, Math.ceil(total / size));
                    if (st.currentPage > maxPages) st.currentPage = maxPages;
                    if (st.currentPage < 1) st.currentPage = 1;

                    let start = (st.currentPage - 1) * size;
                    let end = Math.min(start + size, total);
                    let html = "";

                    for (let i = start; i < end; i++) {{
                        let row = st.data[i];
                        html += "<tr>";
                        for (let j = 0; j < row.length; j++) {{
                            let val = row[j] !== null && row[j] !== undefined ? String(row[j]).trim() : "";
                            if (j === st.realIdx) {{
                                html += `<td style="text-align:center; background:#FFFDF0;"><input type="number" min="0" value="${{escHtml(val)}}" placeholder="0" oninput="window.onPilRealInput('${{tid}}', ${{i}}, this.value)" style="width:88px; text-align:right; font-weight:800; font-size:13px; padding:4px 8px; border-radius:6px; border:1.5px solid #CBD5E0; background:#FEFCBF; outline:none;"></td>`;
                            }} else if (j === st.selIdx) {{
                                let col = "#718096";
                                if (val !== "" && val !== "-") {{
                                    col = (parseInt(val, 10) === 0) ? "#10B981" : "#E53E3E";
                                }}
                                html += `<td id="${{tid}}_sel_${{i}}" style="text-align:right; font-weight:800; color:${{col}};">${{escHtml(val || "-")}}</td>`;
                            }} else {{
                                html += `<td>${{escHtml(val)}}</td>`;
                            }}
                        }}
                        html += "</tr>";
                    }}
                    tbody.innerHTML = html;

                    let info = document.getElementById(tid + "_info");
                    let pnum = document.getElementById(tid + "_page_num");
                    let prev = document.getElementById(tid + "_prev_btn");
                    let next = document.getElementById(tid + "_next_btn");
                    if (info) info.innerText = "Menampilkan " + (total > 0 ? start + 1 : 0) + " - " + end + " dari " + total.toLocaleString() + " baris";
                    if (pnum) pnum.innerText = "Hal " + st.currentPage + " / " + maxPages;
                    if (prev) prev.disabled = (st.currentPage <= 1);
                    if (next) next.disabled = (st.currentPage >= maxPages);
                }};

                window.onPilRealInput = function(tid, rowIdx, rawVal) {{
                    let st = window.pilTables[tid];
                    if (!st) return;
                    let valStr = String(rawVal || "").trim();
                    st.data[rowIdx][st.realIdx] = valStr;

                    let sohVal = parseInt(st.data[rowIdx][st.sohIdx], 10) || 0;
                    let selStr = "-";
                    let selCol = "#718096";
                    if (valStr !== "") {{
                        let diff = (parseInt(valStr, 10) || 0) - sohVal;
                        selStr = String(diff);
                        selCol = (diff === 0) ? "#10B981" : "#E53E3E";
                    }}
                    st.data[rowIdx][st.selIdx] = selStr;

                    let selCell = document.getElementById(tid + "_sel_" + rowIdx);
                    if (selCell) {{
                        selCell.innerText = selStr;
                        selCell.style.color = selCol;
                    }}

                    let rKey = st.keys[rowIdx];
                    let debKey = tid + "_" + rowIdx;
                    clearTimeout(window.pilDebounce[debKey]);
                    window.pilDebounce[debKey] = setTimeout(function() {{
                        if (window.Shiny && window.Shiny.setInputValue) {{
                            Shiny.setInputValue('pil_real_found_update', {{
                                level: st.level,
                                row_key: rKey,
                                real_val: valStr
                            }}, {{priority: 'event'}});
                        }}
                    }}, 300);
                }};

                window.changePilPageSize = function(tid, sz) {{
                    if (window.pilTables[tid]) {{
                        window.pilTables[tid].pageSize = parseInt(sz, 10);
                        window.pilTables[tid].currentPage = 1;
                        window.renderPilTablePage(tid);
                    }}
                }};

                window.navPilTablePage = function(tid, d) {{
                    if (window.pilTables[tid]) {{
                        window.pilTables[tid].currentPage += d;
                        window.renderPilTablePage(tid);
                    }}
                }};

                window.pilTables['{table_id}'] = {{
                    data: {json_data},
                    keys: {json_keys},
                    level: {json.dumps(level_name)},
                    realIdx: {real_idx},
                    selIdx: {sel_idx},
                    sohIdx: {soh_idx},
                    pageSize: 10,
                    currentPage: 1
                }};
                window.renderPilTablePage('{table_id}');
            }})();
        """),
        style="width: 100%; margin-bottom: 0.5rem;"
    )

def success_modal(show: bool):
    if not show: return ui.div()
    return ui.div(
        ui.div(
            ui.div(ui.tags.i(class_="fa-solid fa-check", style="font-size: 55px; color: white;"), class_="animate-pop", style="background: linear-gradient(135deg, #4ade80 0%, #16a34a 100%); border-radius: 50%; width: 95px; height: 95px; box-shadow: 0 10px 30px rgba(74, 222, 128, 0.5); margin-bottom: 10px; display: flex; align-items: center; justify-content: center;"),
            ui.h2("Success!", style="font-size: 32px; color: #1A202C; font-weight: 800; margin: 0;"),
            style="display: flex; flex-direction: column; align-items: center; justify-content: center; background: transparent;"
        ),
        ui.tags.script("""
            document.body.classList.remove('process-running');
            setTimeout(function() {
                let el = document.getElementById('success-modal-overlay');
                if (el) { el.remove(); Shiny.setInputValue('close_success_modal_event', Math.random(), {priority: 'event'}); }
            }, 1800);
        """),
        id="success-modal-overlay",
        onclick="document.body.classList.remove('process-running'); this.remove(); Shiny.setInputValue('close_success_modal_event', Math.random(), {priority: 'event'});",
        style="position: fixed; top: 0; left: 0; width: 100vw; height: 100vh; z-index: 99999; background: rgba(255, 255, 255, 0.7); backdrop-filter: blur(5px); display: flex; align-items: center; justify-content: center; cursor: pointer;"
    )

def error_modal(show: bool, message: str = ""):
    if not show: return ui.div()
    return ui.div(
        ui.div(
            ui.div(ui.tags.i(class_="fa-solid fa-xmark", style="font-size: 55px; color: white;"), class_="animate-pop", style="background: linear-gradient(135deg, #EF4444 0%, #B91C1C 100%); border-radius: 50%; width: 95px; height: 95px; box-shadow: 0 10px 30px rgba(239, 68, 68, 0.5); margin-bottom: 10px; display: flex; align-items: center; justify-content: center;"),
            ui.h2("Gagal / Error!", style="font-size: 30px; color: #E53E3E; font-weight: 800; margin: 0 0 6px 0;"),
            ui.p(message if message else "Terjadi kesalahan saat memproses data!", style="color: #2D3748; font-size: 15px; font-weight: 700; text-align: center; max-width: 450px; margin: 0;"),
            style="display: flex; flex-direction: column; align-items: center; justify-content: center; background: transparent;"
        ),
        ui.tags.script("""
            document.body.classList.remove('process-running');
            setTimeout(function() {
                let el = document.getElementById('error-modal-overlay');
                if (el) { el.remove(); Shiny.setInputValue('close_error_modal_event', Math.random(), {priority: 'event'}); }
            }, 2600);
        """),
        id="error-modal-overlay",
        onclick="document.body.classList.remove('process-running'); this.remove(); Shiny.setInputValue('close_error_modal_event', Math.random(), {priority: 'event'});",
        style="position: fixed; top: 0; left: 0; width: 100vw; height: 100vh; z-index: 99999; background: rgba(255, 255, 255, 0.7); backdrop-filter: blur(5px); display: flex; align-items: center; justify-content: center; cursor: pointer;"
    )

def static_loading_spinner():
    return ui.div(
        ui.div(
            ui.div(class_="reflex-spinner-red"),
            ui.span("Sedang memproses data, mohon tunggu...", style="font-weight: bold; color: #1A202C; font-size: 14px; text-align: center;"),
            style="background: white; padding: 2rem; border-radius: 12px; box-shadow: 0 10px 25px rgba(0, 0, 0, 0.25); display: flex; flex-direction: column; align-items: center; gap: 1rem; min-width: 280px;"
        ),
        id="global_reflex_loading",
        onclick="window.hideGlobalSpinner();"  # 👈 KLIK PADA LAYAR LANGSUNG MENUTUP TIRAI SPINNER
    )
# ==============================================================================
# HELPER KOMPONEN UPLOADER BOX
# ==============================================================================
def custom_uploader_box(id_str: str, title: str, placeholder: str = "200MB per file • XLSX, CSV"):
    return ui.div(
        ui.span(title, style="font-weight: bold; color: #1A202C; font-size: 14px; margin-bottom: 0.25rem; display: block;"),
        ui.div(
            ui.input_file(
                id_str, None, accept=[".xlsx", ".xls", ".csv"], multiple=False,
                button_label=ui.tags.span(ui.tags.i(class_="fa-solid fa-upload", style="margin-right: 6px; font-size: 14px;"), "Upload"),
                placeholder=placeholder
            ),
            class_="reflex-upload-container"
        ),
        style="flex: 1; min-width: 260px; margin-bottom: 0.5rem;"
    )

# ==============================================================================
# VIEW 1: COMPARE SYSTEM (OTOMATIS DARI GOOGLE SPREADSHEET 06.00 vs 23.00)
# ==============================================================================
def compare_system_view(state: AppState):
    branch_choices = [
        "JEZ SURABAYA",
        "JEZ SIDOARJO",
        "JEZ SEMARANG",
        "ONLINE HUB SURABAYA"
    ]

    with reactive.isolate():
        cur_branch = state.cs_selected_branch()
        if cur_branch not in branch_choices:
            cur_branch = "JEZ SURABAYA"
        cur_date = state.cs_selected_date()

    control_section = ui.div(
        ui.div(
            ui.div(
                ui.h4("🔄 Compare System Otomatis (Stock 06.00 vs 23.00)", style="font-size: 16px; font-weight: 800; color: #1A202C; margin: 0 0 4px 0;"),
                ui.p(
                    "Penarikan otomatis dari Google Spreadsheet (BEFORE 06.00 vs AFTER 23.00). "
                    "Route (+): PO ➔ TF IN ➔ MUTASI ➔ ADJ (+) | Route (-): TRACKING (DONE, DONE ONLINE, WAITING) ➔ TF OUT ➔ ADJ (-).",
                    style="color: #718096; font-size: 12.5px; margin: 0;"
                ),
            ),
            ui.tags.button(
                ui.tags.span(
                    ui.tags.i(class_="fa-solid fa-arrows-rotate", style="margin-right: 6px; font-size: 14px;"),
                    "UPDATE (COMPARE DATA KEMARIN)"
                ),
                onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_update_compare_system', Math.random(), {priority: 'event'});",
                class_="btn-red-gradient",
                style="padding: 10px 20px; font-size: 13px; white-space: nowrap;"
            ),
            style="display: flex; justify-content: space-between; align-items: center; width: 100%; flex-wrap: wrap; gap: 12px; margin-bottom: 1rem;"
        ),
        ui.div(
            ui.div(
                ui.span("🏢 Pilih Cabang:", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 3px; display: block;"),
                ui.tags.select(
                    *[ui.tags.option(b, value=b, selected=(b == cur_branch)) for b in branch_choices],
                    id="cs_branch_select",
                    onchange="Shiny.setInputValue('change_cs_branch', this.value, {priority: 'event'})",
                    style="width: 100%; padding: 8px 12px; border-radius: 8px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 13px; background: white; cursor: pointer;"
                ),
                style="flex: 1; min-width: 220px;"
            ),
            ui.div(
                ui.span("📅 Tanggal Compare (Default Kemarin / H-1):", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 3px; display: block;"),
                ui.tags.input(
                    type="date",
                    id="cs_date_input",
                    value=cur_date,
                    onchange="Shiny.setInputValue('change_cs_date', this.value, {priority: 'event'})",
                    style="width: 100%; padding: 7px 12px; border-radius: 8px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 13px; background: white;"
                ),
                style="flex: 1; min-width: 220px;"
            ),
            style="display: flex; gap: 1rem; flex-wrap: wrap; width: 100%; margin-bottom: 0.75rem;"
        ),
        ui.output_ui("cs_sync_status_ui"),
        style="width: 100%; background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.5rem; box-shadow: 0 2px 8px rgba(0,0,0,0.02);"
    )

    return ui.div(
        control_section,
        ui.output_ui("compare_system_results_container"),
        style="width: 100%; padding: 1rem;"
    )

# ==============================================================================
# VIEW 2: STOCK MINUS (OTOMATIS GOOGLE SPREADSHEET KOLOM A-K + FILTER CABANG)
# ==============================================================================
def stock_minus_view(state: AppState):
    branch_choices = [
        "JEZ SURABAYA",
        "JEZ SEMARANG",
        "JEZ SIDOARJO"
    ]

    with reactive.isolate():
        cur_branch = state.sm_selected_branch()
        if cur_branch not in branch_choices:
            cur_branch = "JEZ SURABAYA"

    header_section = ui.div(
        ui.div(
            ui.div(
                ui.span("Pilih Cabang / Store:", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 2px; display: block;"),
                ui.input_select(
                    "sm_branch_selector", None,
                    choices=branch_choices,
                    selected=cur_branch,
                    width="240px"
                ),
                style="display: flex; flex-direction: column;"
            ),
            ui.div(
                ui.output_ui("sm_header_status_ui"),
                ui.tags.button(
                    ui.tags.span(
                        ui.tags.i(class_="fa-solid fa-arrows-rotate", style="margin-right: 6px; font-size: 14px;"),
                        "SYNC DATA SPREADSHEET"
                    ),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_sync_stock_minus_gsheet', Math.random(), {priority: 'event'});",
                    style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border: none; padding: 10px 20px; border-radius: 8px; cursor: pointer; font-size: 13px; box-shadow: 0 4px 12px rgba(16, 185, 129, 0.3); white-space: nowrap;"
                ),
                style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap;"
            ),
            style="display: flex; justify-content: space-between; align-items: center; width: 100%; flex-wrap: wrap; gap: 12px;"
        ),
        style="background: white; padding: 1.25rem 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.5rem; box-shadow: 0 2px 8px rgba(0,0,0,0.02);"
    )

    return ui.div(
        header_section,
        ui.output_ui("stock_minus_results_container"),
        style="width: 100%; padding: 1rem;"
    )

# ==============================================================================
# VIEW 3: PUTAWAY SYSTEM
# ==============================================================================
def putaway_view(state: AppState):
    cur_area = state.area_putaway()
    if cur_area != "":
        area_content = ui.div(
            ui.div(ui.tags.i(class_="fa-solid fa-map-pin", style="color: #3182ce; font-size: 18px; margin-right: 8px;"), ui.span("Area Terpilih: ", style="font-weight: normal; color: #2c5282; font-size: 13px;"), ui.span(cur_area, style="font-weight: bold; color: #2c5282; font-size: 13px;"), style="background: #ebf8ff; border-left: 4px solid #3182ce; padding: 10px 16px; border-radius: 6px; width: 100%; display: flex; align-items: center; margin-bottom: 1rem;"),
            ui.div(custom_uploader_box("ds_putaway_file", "Upload DS PUTAWAY"), custom_uploader_box("asal_putaway_file", "Upload ASAL BIN"), style="display: flex; gap: 1rem; width: 100%; margin-bottom: 1rem; flex-wrap: wrap;"),
            ui.output_ui("putaway_action_btn_ui"), style="width: 100%;"
        )
    else:
        area_content = ui.div("⚠️ Silakan pilih Area Putaway di atas terlebih dahulu.", style="color: #DD6B20; font-weight: bold; font-style: italic; background: #FFFFF0; border: 1px solid #F6E05E; padding: 1rem; border-radius: 8px; width: 100%; text-align: center;")

    top_section = ui.div(
        ui.span("📍 Pilih Area Putaway", style="font-weight: bold; color: #1A202C; font-size: 14px; margin-bottom: 0.5rem; display: block;"),
        ui.tags.select(ui.tags.option("-- Pilih Area Putaway --", value=""), ui.tags.option("DC LANTAI 1", value="DC LANTAI 1"), ui.tags.option("DC LANTAI 2", value="DC LANTAI 2"), ui.tags.option("DC LANTAI 3", value="DC LANTAI 3"), ui.tags.option("JERSEY ZONE", value="JERSEY ZONE"), id="area_putaway_select", onchange="Shiny.setInputValue('select_area_putaway', this.value, {priority: 'event'})", style="width: 100%; padding: 10px 14px; background-color: #FFFFFF; color: #000000; font-weight: bold; font-size: 14px; border: 1.5px solid #CBD5E0; border-radius: 8px; outline: none; cursor: pointer; margin-bottom: 1rem;"),
        area_content, style="width: 100%; background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
    )
    return ui.div(top_section, ui.output_ui("putaway_results_container"), style="width: 100%; padding: 1rem;")

# ==============================================================================
# VIEW 4: DATABASE ONGKIR (MAIN DASHBOARD)
# ==============================================================================
def ongkir_tab2_view(state: AppState):
    filtered_data = state.get_filtered_ongkir()
    rto_ids = [
        str(r.get("id")) for r in filtered_data
        if r.get("id") is not None and r.get("_source") == "SUPABASE_RTO" and not str(r.get("id")).startswith("gsheet_")
    ]

    is_all_selected = len(rto_ids) > 0 and all(item_id in set(state.selected_ids()) for item_id in rto_ids)
    selected_count = len([x for x in state.selected_ids() if not str(x).startswith("gsheet_")])

    del_btn_ui = ui.tags.button(
        f"🗑️ HAPUS ({selected_count}) DATA RTO",
        onclick="Shiny.setInputValue('btn_open_delete_modal', Math.random(), {priority: 'event'})",
        style="background: #E53E3E; color: white; border: none; padding: 6px 14px; border-radius: 6px; font-weight: bold; cursor: pointer; font-size: 13px;"
    ) if selected_count > 0 else ui.div()

    btn_select_all_text = "☑️ Batal Pilih RTO" if is_all_selected else "☑️ Pilih Semua RTO"
    select_all_btn = ui.tags.button(
        btn_select_all_text,
        onclick="Shiny.setInputValue('btn_toggle_select_all', Math.random(), {priority: 'event'});",
        style="background: #EDF2F7; color: #2D3748; border: 1.5px solid #CBD5E0; border-radius: 6px; font-weight: 700; font-size: 12px; padding: 6px 12px; cursor: pointer;"
    ) if len(rto_ids) > 0 else ui.div()

    select_options = [ui.tags.option(opt, value=opt, selected=(opt == state.filter_ekspedisi())) for opt in state.get_list_ekspedisi_options()]

    table_rows = []
    for r in filtered_data:
        is_gsheet = (r.get("_source") == "GSHEET_BD") or str(r.get("id", "")).startswith("gsheet_")
        jenis = r.get("_jenis", "BARANG_DATANG" if is_gsheet else "RTO")

        chk_cell = (
            ui.tags.span("🔒", title="Data dari Google Spreadsheet (Read-Only)", style="font-size: 13px; color: #718096;")
            if is_gsheet else
            ui.tags.input(
                type="checkbox",
                checked=(str(r.get("id", "")) in set(state.selected_ids())),
                onchange=f"Shiny.setInputValue('toggle_row_id', '{r.get('id', '')}', {{priority: 'event'}})",
                style="cursor: pointer; transform: scale(1.15);"
            )
        )

        tipe_badge = (
            ui.span("📦 BARANG DATANG", style="background: #D1FAE5; color: #065F46; font-weight: 800; font-size: 10.5px; padding: 3px 8px; border-radius: 4px; border: 1px solid #A7F3D0;")
            if jenis == "BARANG_DATANG" else
            ui.span("🔄 RTO", style="background: #FEE2E2; color: #991B1B; font-weight: 800; font-size: 10.5px; padding: 3px 8px; border-radius: 4px; border: 1px solid #FECACA;")
        )

        table_rows.append(ui.tags.tr(
            ui.tags.td(chk_cell, style="text-align: center;"),
            ui.tags.td(tipe_badge, style="text-align: center;"),
            ui.tags.td(str(r.get("created_at", r.get("tanggal", "")))),
            ui.tags.td(str(r.get("supplier", ""))),
            ui.tags.td(str(r.get("ekspedisi", ""))),
            ui.tags.td(str(safe_int(r.get("total_koli", r.get("koli", 0)))), style="text-align: center; font-weight: 700;"),
            ui.tags.td(f"Rp {safe_int(r.get('total_ongkir', 0)):,}", style="text-align: right; font-weight: 700;")
        ))

    has_date_filter = bool(state.filter_tgl_start() or state.filter_tgl_end())
    reset_tgl_btn = ui.tags.button(
        "🔄 Reset Tgl",
        onclick="Shiny.setInputValue('btn_reset_filter_tgl', Math.random(), {priority: 'event'});",
        style="background: #EDF2F7; color: #4A5568; border: 1.5px solid #CBD5E0; border-radius: 8px; font-weight: 700; font-size: 12px; padding: 5px 10px; cursor: pointer; margin-left: 6px;"
    ) if has_date_filter else ui.div()

    sync_bar = ui.div(
        ui.div(
            ui.span("📦 Barang Datang: Google Spreadsheet (BARANG_DATANG_SURABAYA • Ongkir Kolom I) | 🔄 RTO: Upload/Input Supabase", style="font-size: 12px; font-weight: 800; color: #1A202C; display: block;"),
            ui.span(f"{state.ongkir_gsheet_status()} • Last Sync: {state.ongkir_gsheet_last_sync()}", style="font-size: 11.5px; font-weight: 600; color: #2B6CB0;")
        ),
        ui.tags.button(
            ui.tags.span(ui.tags.i(class_="fa-solid fa-arrows-rotate", style="margin-right: 6px; font-size: 13px;"), "SYNC BARANG DATANG (SPREADSHEET)"),
            onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_refresh_ongkir_gsheet', Math.random(), {priority: 'event'});",
            style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border: none; padding: 8px 16px; border-radius: 8px; cursor: pointer; font-size: 12px; box-shadow: 0 3px 10px rgba(16, 185, 129, 0.25); white-space: nowrap;"
        ),
        style="display: flex; justify-content: space-between; align-items: center; background: #F0FDF4; border: 1.5px solid #A7F3D0; border-radius: 10px; padding: 10px 14px; margin-top: 1.25rem; flex-wrap: wrap; gap: 10px;"
    )

    return ui.div(
        sync_bar,

        # --- KONTROL FILTER & BUTTONS ---
        ui.div(
            ui.div(
                ui.div(
                    ui.span("EKSPEDISI:", style="font-size: 12px; font-weight: 800; color: #111111; margin-right: 6px;"),
                    ui.tags.select(
                        *select_options,
                        id="select_filter_ekspedisi",
                        onchange="Shiny.setInputValue('change_filter_ekspedisi', this.value, {priority: 'event'})",
                        style="background-color: #FFFFFF !important; color: #000000 !important; border: 2px solid #1A202C !important; border-radius: 8px !important; font-weight: 800 !important; width: 150px; padding: 5px 8px; cursor: pointer; font-size: 12px;"
                    ),
                    style="display: flex; align-items: center;"
                ),
                ui.div(
                    ui.span("TGL AWAL:", style="font-size: 12px; font-weight: 800; color: #111111; margin-left: 10px; margin-right: 6px;"),
                    ui.tags.input(
                        type="date",
                        id="filter_tgl_start",
                        value=state.filter_tgl_start(),
                        onchange="Shiny.setInputValue('change_filter_tgl_start', this.value, {priority: 'event'})",
                        style="background-color: #FFFFFF !important; color: #000000 !important; border: 2px solid #1A202C !important; border-radius: 8px !important; font-weight: 700 !important; padding: 4px 8px; font-size: 12px; cursor: pointer;"
                    ),
                    style="display: flex; align-items: center;"
                ),
                ui.div(
                    ui.span("TGL AKHIR:", style="font-size: 12px; font-weight: 800; color: #111111; margin-left: 8px; margin-right: 6px;"),
                    ui.tags.input(
                        type="date",
                        id="filter_tgl_end",
                        value=state.filter_tgl_end(),
                        onchange="Shiny.setInputValue('change_filter_tgl_end', this.value, {priority: 'event'})",
                        style="background-color: #FFFFFF !important; color: #000000 !important; border: 2px solid #1A202C !important; border-radius: 8px !important; font-weight: 700 !important; padding: 4px 8px; font-size: 12px; cursor: pointer;"
                    ),
                    style="display: flex; align-items: center;"
                ),
                reset_tgl_btn,
                style="display: flex; align-items: center; flex-wrap: wrap; gap: 6px;"
            ),
            ui.div(
                select_all_btn,
                del_btn_ui,
                style="display: flex; align-items: center; gap: 8px;"
            ),
            style="display: flex; justify-content: space-between; align-items: center; width: 100%; margin-top: 1rem; margin-bottom: 1rem; flex-wrap: wrap; gap: 10px;"
        ),

        # --- 3 ROW METRIC BOXES LENGKAP ---
        ui.div(
            ui.div(
                ongkir_dark_card("💰 TOTAL BIAYA ALL", state.metric_total_biaya_all(), "#38BDF8", "#38BDF8"),
                ongkir_dark_card("📦 TOTAL KOLI ALL", state.metric_total_koli_all(), "#38BDF8", "#FFFFFF"),
                ongkir_dark_card("📊 AVG COST ALL", state.metric_avg_cost_all(), "#38BDF8", "#38BDF8"),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
            ),
            ui.div(
                ongkir_dark_card("🚚 BIAYA BARANG DATANG", state.metric_biaya_datang(), "#00EB93", "#00EB93"),
                ongkir_dark_card("📦 KOLI BARANG DATANG", state.metric_koli_datang(), "#00EB93", "#00EB93"),
                ongkir_dark_card("📊 AVG COST BARANG DATANG", state.metric_avg_datang(), "#00EB93", "#00EB93"),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1rem;"
            ),
            ui.div(
                ongkir_dark_card("🔄 BIAYA RTO", state.metric_biaya_rto(), "#FF4B4B", "#FF4B4B"),
                ongkir_dark_card("📦 KOLI RTO", state.metric_koli_rto(), "#FF4B4B", "#FF4B4B"),
                ongkir_dark_card("📊 AVG COST RTO", state.metric_avg_rto(), "#FF4B4B", "#FF4B4B"),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.5rem;"
            ),
            style="width: 100%;"
        ),

        # --- TABEL DATA ---
        ui.div(
            ui.tags.table(
                ui.tags.thead(
                    ui.tags.tr(
                        ui.tags.th(
                            ui.tags.input(
                                type="checkbox",
                                checked=is_all_selected,
                                onchange="Shiny.setInputValue('btn_toggle_select_all', Math.random(), {priority: 'event'});",
                                title="Pilih Semua Data RTO / Batal Semua",
                                style="cursor: pointer; transform: scale(1.2);"
                            ),
                            style="text-align: center; width: 45px;"
                        ),
                        ui.tags.th("TIPE", style="text-align: center;"),
                        ui.tags.th("TANGGAL"),
                        ui.tags.th("SUPPLIER"),
                        ui.tags.th("EKSPEDISI"),
                        ui.tags.th("KOLI", style="text-align: center;"),
                        ui.tags.th("TOTAL ONGKIR", style="text-align: right;")
                    ),
                    style="background-color: #CBD5E0 !important;"
                ),
                ui.tags.tbody(*table_rows) if len(table_rows) > 0 else ui.tags.tr(
                    ui.tags.td("Tidak ada transaksi ongkir.", colspan="7", style="text-align: center; color: #718096; padding: 2rem;")
                ),
                class_="custom-clean-table"
            ),
            style="background: #FFFFFF; border-radius: 16px; border: 2.5px solid #1A202C; padding: 1rem; width: 100%; box-shadow: 0 10px 25px rgba(0,0,0,0.04); overflow-x: auto;"
        ),
        style="width: 100%;"
    )

def main_dashboard_view(state: AppState):
    STYLE_LABEL_CSS = "font-size: 11px; font-weight: 800; color: #1A202C; margin-bottom: 2px; letter-spacing: 0.5px; display: block;"
    info_rto = ui.div(
        ui.span("ℹ️ Catatan: Form Input Manual & Batch CSV Upload di bawah digunakan khusus untuk data RTO (Barang Datang otomatis ditarik dari Google Spreadsheet).", style="font-size: 12.5px; font-weight: 700; color: #9B2C2C;"),
        style="background: #FFF5F5; border: 1.5px solid #FEB2B2; border-radius: 10px; padding: 10px 14px; margin-top: 1rem;"
    )
    tab1_content = ui.div(
        ui.div(
            ui.div(ui.span("📝", style="font-size: 20px; margin-right: 8px;"), ui.h4("Input Transaksi RTO Manual", style="font-size: 16px; font-weight: bold; color: #1A202C; margin: 0;"), style="display: flex; align-items: center; margin-bottom: 0.75rem;"),
            ui.hr(style="border-color: #CBD5E0; margin-bottom: 1rem;"),
            ui.div(ui.span("NAMA SUPPLIER / TUJUAN RTO", style=STYLE_LABEL_CSS), ui.tags.input(id="input_supplier", type="text", placeholder="Contoh: RTO SEMARANG...", style="background-color: #FFFFFF; color: #111111; border: 2px solid #4A5568; border-radius: 8px; font-weight: 600; padding: 0.6rem 0.8rem; width: 100%; outline: none;"), style="margin-bottom: 0.75rem; width: 100%;"),
            ui.div(ui.div(ui.span("EKSPEDISI", style=STYLE_LABEL_CSS), ui.tags.input(id="input_ekspedisi", type="text", placeholder="Nama Ekspedisi...", style="background-color: #FFFFFF; color: #111111; border: 2px solid #4A5568; border-radius: 8px; font-weight: 600; padding: 0.6rem 0.8rem; width: 100%; outline: none;"), style="flex: 1; margin-right: 8px;"), ui.div(ui.span("TOTAL KOLI", style=STYLE_LABEL_CSS), ui.tags.input(id="input_koli", type="number", value="1", placeholder="Jumlah Koli", style="background-color: #FFFFFF; color: #111111; border: 2px solid #4A5568; border-radius: 8px; font-weight: 600; padding: 0.6rem 0.8rem; width: 100%; outline: none;"), style="flex: 1;"), style="display: flex; width: 100%; margin-bottom: 0.75rem;"),
            ui.div(ui.div(ui.span("TOTAL ONGKIR (RP)", style=STYLE_LABEL_CSS), ui.tags.input(id="input_ongkir", type="number", value="0", placeholder="Rp 0", style="background-color: #FFFFFF; color: #111111; border: 2px solid #4A5568; border-radius: 8px; font-weight: 600; padding: 0.6rem 0.8rem; width: 100%; outline: none;"), style="flex: 1; margin-right: 8px;"), ui.div(ui.span("TANGGAL", style=STYLE_LABEL_CSS), ui.tags.input(id="input_tgl", type="date", value=datetime.now().strftime("%Y-%m-%d"), style="background-color: #FFFFFF; color: #111111; border: 2px solid #4A5568; border-radius: 8px; font-weight: 600; padding: 0.6rem 0.8rem; width: 100%; outline: none;"), style="flex: 1;"), style="display: flex; width: 100%; margin-bottom: 1.25rem;"),
            ui.tags.button("🚀 SIMPAN DATA ONGKIR RTO", onclick="document.body.classList.add('process-running'); Shiny.setInputValue('btn_save_ongkir_manual', {supplier: document.getElementById('input_supplier').value, ekspedisi: document.getElementById('input_ekspedisi').value, koli: document.getElementById('input_koli').value, ongkir: document.getElementById('input_ongkir').value, tgl: document.getElementById('input_tgl').value}, {priority: 'event'});", class_="btn-red-gradient", style="width: 100%; height: 48px; font-size: 14px;"),
            style="background: #FFFFFF; border-radius: 16px; border: 2px solid #CBD5E0; box-shadow: 0 10px 25px rgba(0,0,0,0.03); padding: 1.8rem; flex: 1; min-width: 320px;"
        ),
        ui.div(
            ui.div(ui.span("📁", style="font-size: 20px; margin-right: 8px;"), ui.h4("Batch CSV Upload (RTO)", style="font-size: 16px; font-weight: bold; color: #1A202C; margin: 0;"), style="display: flex; align-items: center; margin-bottom: 0.75rem;"),
            ui.hr(style="border-color: #CBD5E0; margin-bottom: 1rem;"),
            ui.div(ui.div(ui.span("☁️", style="font-size: 24px;"), style="padding: 10px; background: #E2E8F0; border-radius: 50%; width: 50px; height: 50px; display: flex; align-items: center; justify-content: center; margin-bottom: 8px;"), ui.span("atau tarik & lepaskan file CSV RTO di sini", style="font-size: 13px; color: #4A5568; font-weight: bold; margin-bottom: 10px;"), ui.input_file("upload_csv_batch", None, accept=[".csv"], multiple=False, button_label="Pilih File CSV", placeholder="Pilih file CSV..."), class_="csv-batch-box"),
            ui.tags.button("⚡ EXECUTE BATCH UPLOAD RTO", onclick="document.body.classList.add('process-running'); Shiny.setInputValue('btn_execute_batch_upload', Math.random(), {priority: 'event'});", style="background: #1A202C; color: #FFFFFF !important; font-weight: 800; border-radius: 10px; cursor: pointer; box-shadow: 0 4px 12px rgba(0, 0, 0, 0.15); width: 100%; height: 48px; border: none; font-size: 14px;"),
            style="background: #FFFFFF; border-radius: 16px; border: 2px solid #CBD5E0; box-shadow: 0 10px 25px rgba(0,0,0,0.03); padding: 1.8rem; flex: 1; min-width: 320px;"
        ), style="display: flex; flex-wrap: wrap; gap: 1.25rem; width: 100%; margin-top: 1rem;"
    )

    return ui.div(
        ui.navset_card_tab(
            ui.nav_panel("📥 INPUT & BATCH DATA (RTO)", ui.div(info_rto, tab1_content)),
            ui.nav_panel("📊 SUMMARY & HISTORY", ui.output_ui("ongkir_tab2_dynamic_ui"))
        ),
        style="width: 100%; background-color: #F7FAFC; min-height: 100vh; padding: 1rem;"
    )

# ==============================================================================
# VIEW 5: LIST BIN CYCLE COUNT (MENU: "List Bin Cycle Count")
# ==============================================================================
def cycle_count_view(state: AppState):
    uploader_ui = ui.div(
        ui.span("Upload File Multiple Adjustment", style="font-weight: bold; color: #1A202C; font-size: 14px; margin-bottom: 0.25rem; display: block;"),
        ui.div(
            ui.input_file(
                "upload_cycle_count_file", None, accept=[".xlsx", ".xls", ".csv"], multiple=False,
                button_label=ui.tags.span(ui.tags.i(class_="fa-solid fa-upload", style="margin-right: 6px; font-size: 14px;"), "Upload"),
                placeholder="200MB per file • XLSX, XLS, CSV"
            ),
            class_="reflex-upload-container"
        ),
        ui.output_ui("cycle_count_action_btn_ui"),
        style="width: 100%; background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
    )
    return ui.div(uploader_ui, ui.output_ui("cycle_count_results_container"), style="width: 100%; padding: 1rem;")

# ==============================================================================
# VIEW 6: PUTAWAY & PICKING AUDIT LIST (MENU: "Putaway & Picking Audit List")
# ==============================================================================
def ppa_audit_view(state: AppState):
    with reactive.isolate():
        cur_ppa_br = state.ppa_selected_branch()

    branch_opts = [
        ("JEZ SURABAYA", "JEZ SURABAYA"),
        ("ONLINE HUB SURABAYA", "ONLINE HUB SURABAYA"),
        ("SEMUA", "SEMUA (JEZ SURABAYA + ONLINE HUB SURABAYA)")
    ]

    upload_section = ui.div(
        ui.h4("📥 Putaway & Picking Audit (Auto Spreadsheet + Upload Data Stock)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.5rem;"),
        ui.div(
            ui.span("🏢 Pilih Cabang Data Spreadsheet (Tracking & Mutasi; RTO Out dikecualikan):", style="font-size: 12px; font-weight: 800; color: #1A202C; margin-bottom: 4px; display: block;"),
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
    )
    return ui.div(upload_section, ui.output_ui("ppa_results_container"), style="width: 100%; padding: 1rem;")
    
# ==============================================================================
# VIEW: CYCLE COUNT ANALYZER (STEP 1 TERKUNCI MENUNGGU PILIH CABANG)
# ==============================================================================
def cycle_count_analyzer_view(state: AppState):
    branch_choices = ["", "SURABAYA", "MALANG", "HUB JAKARTA", "SEMARANG", "SIDOARJO", "KEDIRI", "JEMBER"]
    
    # 🌟 1. SELECTOR CABANG (DEFAULT BLANK)
    branch_select_box = ui.div(
        ui.span("🏢 Pilih Cabang / Branch (Wajib):", style="font-weight: 800; color: #E50914; font-size: 13px; margin-bottom: 4px; display: block;"),
        ui.tags.select(
            ui.tags.option("-- Silakan Pilih Cabang Terlebih Dahulu --", value="", selected=(state.cca_branch_selected() == "")),
            *[ui.tags.option(b, value=b, selected=(b == state.cca_branch_selected())) for b in branch_choices if b != ""],
            id="cca_branch_select_input",
            onchange="Shiny.setInputValue('change_cca_branch', this.value, {priority: 'event'})",
            style="width: 100%; padding: 10px 14px; background: white; border: 2px solid #CBD5E0; border-radius: 8px; font-weight: 800; font-size: 13px; cursor: pointer;"
        ),
        style="width: 100%; margin-bottom: 0.5rem;"
    )

    # 🌟 2. WADAH TUJUAN & FILTER DINAMIS
    dynamic_branch_options = ui.output_ui("cca_dynamic_branch_options_ui")

    return ui.div(
        ui.div(
            branch_select_box,
            dynamic_branch_options,
            style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
        ),
        # 🌟 STEP 1 SEKARANG REAKTIF: Tidak akan muncul jika cabang masih blank
        ui.output_ui("cca_step1_card_ui"),
        ui.output_ui("cca_step2_card_ui"),
        ui.output_ui("cca_step4_card_ui"),
        ui.output_ui("cca_step5_card_ui"),
        ui.output_ui("cca_step6_card_ui"),
        style="width: 100%; padding: 1rem;"
    )
    

# ==============================================================================
# VIEW COMPARE RTO (RTO GATEWAY SYSTEM)
# ==============================================================================
def compare_rto_view(state: AppState):
    # Step 1: Upload DS RTO & AppSheet RTO
    step1_ui = ui.div(
        ui.h4("1️⃣ Upload Data Scan (DS RTO) & Spreadsheet RTO", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
        ui.div(
            custom_uploader_box("uploader_rto_ds", "1. DS RTO "),
            custom_uploader_box("uploader_rto_app", "2. APPSHEET RTO "),
            style="display: flex; gap: 1rem; flex-wrap: wrap; width: 100%; margin-bottom: 0.5rem;"
        ),
        ui.div(
            ui.tags.button(
                ui.tags.span(ui.tags.i(class_="fa-solid fa-play", style="margin-right: 6px; font-size: 14px;"), "JALANKAN PROSES"),
                onclick="document.body.classList.add('process-running'); Shiny.setInputValue('btn_run_rto_step1', Math.random(), {priority: 'event'});",
                class_="btn-red-gradient"
            ),
            style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
        ),
        ui.output_ui("rto_step1_results_ui"),
        style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
    )

    return ui.div(
        step1_ui,
        ui.output_ui("rto_step2_card_ui"),
        ui.output_ui("rto_step3_card_ui"),
        ui.output_ui("rto_step4_card_ui"),
        style="width: 100%; padding: 1rem;"
    )
# ==============================================================================
# VIEW STOCK OPNAME ANALYZER (LENGKAP 6 STEP)
# ==============================================================================
def stock_opname_view(state: AppState):
    list_sub_kat = ["BAG", "BALL", "BASELAYER", "BOTTLE", "CLEANNING & CARE", "EXTRA SHOES", "HARDWARE", "JACKET", "JERSEY", "LOWER BODY", "NUTRITION", "OTHER", "OTHERS", "PANTS", "RACKET", "SANDALS", "SET APPAREL", "SHIRT", "SHOES", "SHORT", "SWLM", "UKNOWN SC", "UNDERLAYER", "UPPER BODY"]
    list_bin_cov = ["KARANTINA", "STAGGING", "STAGING", "GUDANG LT.2", "TOKO", "GL1-DC", "RAK ACC LT.1", "GL3-DC-A", "GL3-DC-B", "GL3-DC-C", "GL3-DC-D", "GL3-DC-E", "GL3-DC-F", "GL3-DC-G", "GL3-DC-H", "GL3-DC-I", "GL3-DC-J", "GL4-DC-A", "GL4-DC-B", "GL4-DC-KL1", "GL4-DC-KL2", "GL3-DC-RAK", "GL4-DC-RAK", "LIVE", "MARKOM", "AMP", "GL2-STORE", "PUTAWAY", "OUT", "INB"]

    filter_section = ui.div(
        ui.div(
            ui.input_select("so_branch", "🏢 Pilih Cabang / Branch:", choices=list(BRANCH_BIN_MAPPING.keys()), selected="SURABAYA", width="100%"),
            style="width: 100%; margin-bottom: 1rem;"
        ),
        ui.div(
            ui.div(ui.input_selectize("so_sub_kat", "📁 Sub Kategori:", choices=list_sub_kat, multiple=True, width="100%"), style="flex: 1; min-width: 200px;"),
            ui.div(ui.output_ui("so_bin_sys_ui"), style="flex: 1; min-width: 200px;"),
            ui.div(ui.input_selectize("so_bin_cov", "📡 BIN Coverage :", choices=list_bin_cov, multiple=True, width="100%"), style="flex: 1; min-width: 200px;"),
            style="display: flex; gap: 1rem; width: 100%; flex-wrap: wrap;"
        ),
        style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
    )

    # Step 1 Stock Opname (Gunakan so_step1_btn_ui agar terkunci)
    step1_ui = ui.div(
        ui.h4("1️⃣ Upload Data Scan & All Data Stock", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
        ui.div(
            custom_uploader_box("so_up_scan", "📥 DATA SCAN"),
            custom_uploader_box("so_up_stock", "📥 STOCK SYSTEM"),
            style="display: flex; gap: 1rem; flex-wrap: wrap; width: 100%; margin-bottom: 0.5rem;"
        ),
        # --- TOMBOL DINAMIS TERKUNCI ---
        ui.output_ui("so_step1_btn_ui"),
        ui.output_ui("so_step1_results_ui"),
        style="background: white; padding: 1.25rem; border-radius: 10px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
    )

    return ui.div(
        filter_section,
        step1_ui,
        ui.output_ui("so_step2_card_ui"),
        ui.output_ui("so_step4_card_ui"),
        ui.output_ui("so_step5_card_ui"),
        ui.output_ui("so_step6_card_ui"),
        style="width: 100%; padding: 1rem;"
    )

# ==============================================================================
# VIEW JUSTIFICATION SO (DENGAN DROPDOWN MODE REVERSAL & NON REVERSAL)
# ==============================================================================
def justification_so_view(state: AppState):
    mode_selector = ui.div(
        ui.div(
            ui.span("🎯 PILIH METODE JUSTIFIKASI SO:", style="font-weight: 800; color: #1A202C; font-size: 13px; margin-bottom: 6px; display: block; letter-spacing: 0.5px;"),
            ui.tags.select(
                ui.tags.option("-- Pilih Mode Justifikasi SO --", value="", selected=(state.jso_mode() == "")),
                ui.tags.option("1. JUSTIFIKASI REVERSAL (CROSS-CHECK PBI HISTORY)", value="JUSTIFIKASI REVERSAL", selected=(state.jso_mode() == "JUSTIFIKASI REVERSAL")),
                ui.tags.option("2. JUSTIFIKASI NON REVERSAL (ANALISIS SYSTEM & STOCK)", value="JUSTIFIKASI NON REVERSAL", selected=(state.jso_mode() == "JUSTIFIKASI NON REVERSAL")),
                id="select_jso_mode_input",
                onchange="Shiny.setInputValue('change_jso_mode', this.value, {priority: 'event'})",
                style="width: 100%; padding: 10px 14px; background-color: #FFFFFF; color: #1A202C; font-weight: 800; font-size: 14px; border: 2px solid #CBD5E0; border-radius: 8px; outline: none; cursor: pointer;"
            ),
            style="width: 100%;"
        ),
        style="background: white; padding: 1.25rem 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem; box-shadow: 0 4px 12px rgba(0,0,0,0.03);"
    )

    dynamic_body = ui.output_ui("jso_dynamic_body_ui")

    return ui.div(
        mode_selector,
        dynamic_body,
        style="width: 100%; padding: 1rem;"
    )


# ==============================================================================
# VIEW: CROSS CHECK REAL & SYSTEM (MATCHING KARANTINA)
# ==============================================================================
def cross_check_real_system_view(state: AppState):
    upload_section = ui.div(
        ui.h4("📥 Upload Dokumen System & Real Aktual", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
        ui.div(
            custom_uploader_box("uploader_crs_sys", "1. Laporan System (+)"),
            custom_uploader_box("uploader_crs_real", "2. Laporan Real (+)"),
            style="display: flex; gap: 1rem; width: 100%; margin-bottom: 0.5rem; flex-wrap: wrap;"
        ),
        ui.output_ui("cross_check_action_btn_ui"),
        style="background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.5rem;"
    )

    results_section = ui.output_ui("cross_check_results_container")

    return ui.div(
        upload_section,
        results_section,
        style="width: 100%; padding: 1rem;"
    )

# ==============================================================================
# VIEW: BALANCING STOCK (2 TAB MURNI DATABASE SUPABASE - TANPA UPLOADER MANUAL)
# ==============================================================================
def balancing_stock_view(state: AppState):
    top_control_bar = ui.div(
        ui.div(
            ui.div(
                ui.output_ui("bs_category_filter_container_ui"),
                style="flex: 1; min-width: 280px;"
            ),
            ui.div(
                ui.output_ui("bs_header_status_ui"),
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-arrows-rotate", style="margin-right: 6px; font-size: 14px;"), "SYNC DATA SPREADSHEET"),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_sync_balancing_supabase', Math.random(), {priority: 'event'});",
                    style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border: none; padding: 10px 20px; border-radius: 8px; cursor: pointer; font-size: 13px; box-shadow: 0 4px 12px rgba(16, 185, 129, 0.3); white-space: nowrap;"
                ),
                style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap;"
            ),
            style="display: flex; justify-content: space-between; align-items: center; width: 100%; flex-wrap: wrap; gap: 12px;"
        ),
        style="background: white; padding: 1.25rem 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem; box-shadow: 0 2px 8px rgba(0,0,0,0.02);"
    )

    results_section = ui.output_ui("balancing_stock_results_container")

    return ui.div(
        top_control_bar,
        results_section,
        style="width: 100%; padding: 1rem;"
    )

# ==============================================================================
# VIEW: PHYSICAL INVENTORY LIST (UNIFIED 2-MODE: PUTAWAY & PICKING vs NON AUDIT)
# ==============================================================================
def physical_inventory_list_view(state: AppState):
    mode_selector = ui.div(
        ui.div(
            ui.span("🎯 PILIH METODE PENARIKAN DATA PHYSICAL INVENTORY:", style="font-weight: 800; color: #1A202C; font-size: 13px; margin-bottom: 6px; display: block; letter-spacing: 0.5px;"),
            ui.tags.select(
                ui.tags.option("-- Pilih Metode Penarikan Data Physical Inventory --", value="", selected=(state.pil_mode() == "")),
                ui.tags.option("1. TARIK BY PUTAWAY & PICKING AUDIT", value="PUTAWAY & PICKING AUDIT", selected=(state.pil_mode() == "PUTAWAY & PICKING AUDIT")),
                ui.tags.option("2. TARIK BY NON PUTAWAY & PICKING AUDIT", value="NON AUDIT (MULTIPLE ADJ)", selected=(state.pil_mode() == "NON AUDIT (MULTIPLE ADJ)")),
                id="select_pil_mode_input",
                onchange="Shiny.setInputValue('change_pil_mode', this.value, {priority: 'event'})",
                style="width: 100%; padding: 10px 14px; background-color: #FFFFFF; color: #1A202C; font-weight: 800; font-size: 14px; border: 2px solid #CBD5E0; border-radius: 8px; outline: none; cursor: pointer;"
            ),
            style="width: 100%;"
        ),
        style="background: white; padding: 1.25rem 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem; box-shadow: 0 4px 12px rgba(0,0,0,0.03);"
    )

    dynamic_body = ui.output_ui("pil_dynamic_body_ui")

    return ui.div(
        mode_selector,
        dynamic_body,
        ui.output_ui("pil_sync_scan_card_ui"),
        style="width: 100%; padding: 1rem;"
    )


# ==============================================================================
# VIEW: VALIDATION BARCODE SKU (2-STAGE VERIFICATION & PIVOT)
# ==============================================================================
def validation_barcode_sku_view(state: AppState):
    upload_section = ui.div(
        ui.h4("📥 Upload Dokumen Scan & List Perubahan SKU", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
        ui.div(
            custom_uploader_box("uploader_vbs_scan", "1. File Data Scan"),
            custom_uploader_box("uploader_vbs_list", "2. File List Perubahan SKU"),
            style="display: flex; gap: 1rem; width: 100%; margin-bottom: 0.5rem; flex-wrap: wrap;"
        ),
        ui.output_ui("vbs_action_btn_ui"),
        style="background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.5rem;"
    )

    results_section = ui.output_ui("vbs_results_container")

    return ui.div(
        upload_section,
        results_section,
        style="width: 100%; padding: 1rem;"
    )

# ==============================================================================
# VIEW: PERCENTAGE DISPLAY & REFILL TOKO (3 CABANG: SURABAYA, SIDOARJO, SEMARANG)
# ==============================================================================
def percentage_display_view(state: AppState):
    branch_choices = [
        "JEZ SURABAYA",
        "JEZ SIDOARJO",
        "JEZ SEMARANG"
    ]

    with reactive.isolate():
        cur_branch = state.pd_selected_branch()
        if cur_branch not in branch_choices:
            cur_branch = "JEZ SURABAYA"

    header_section = ui.div(
        ui.div(
            ui.div(
                ui.span("Pilih Cabang / Store:", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 2px; display: block;"),
                ui.input_select(
                    "pd_branch_selector", None,
                    choices=branch_choices,
                    selected=cur_branch,
                    width="220px"
                ),
                style="display: flex; flex-direction: column;"
            ),
            ui.div(
                ui.output_ui("pd_header_status_ui"),
                ui.tags.button(
                    ui.tags.span(
                        ui.tags.i(class_="fa-solid fa-arrows-rotate", style="margin-right: 6px; font-size: 14px;"),
                        "SYNC DATA SPREADSHEET"
                    ),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_fetch_stock_jezpro_pd', Math.random(), {priority: 'event'});",
                    style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border: none; padding: 10px 20px; border-radius: 8px; cursor: pointer; font-size: 13px; box-shadow: 0 4px 12px rgba(16, 185, 129, 0.3); white-space: nowrap;"
                ),
                style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap;"
            ),
            style="display: flex; justify-content: space-between; align-items: center; width: 100%; flex-wrap: wrap; gap: 12px;"
        ),
        style="background: white; padding: 1.25rem 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.5rem; box-shadow: 0 2px 8px rgba(0,0,0,0.02);"
    )

    results_section = ui.output_ui("percentage_display_results_container")

    return ui.div(
        header_section,
        results_section,
        style="width: 100%; padding: 1rem;"
    )
# ==============================================================================
# VIEW: LATIHAN FORMULA EXCEL (CLEAN & ON-DEMAND GENERATE)
# ==============================================================================
def excel_practice_view(state: AppState):
    return ui.div(
        # Header Banner
        ui.div(
            ui.div(
                ui.div(
                    ui.tags.i(class_="fa-solid fa-graduation-cap", style="color: #FFFFFF; font-size: 24px;"),
                    style="width: 44px; height: 44px; background: linear-gradient(135deg, #10B981 0%, #059669 100%); border-radius: 10px; display: flex; align-items: center; justify-content: center; margin-right: 12px;"
                ),
                ui.div(
                    ui.h3("E-Learning Excel Formula Logistic Retail (Auto-Grading)", style="font-size: 18px; font-weight: 800; color: #1A202C; margin: 0;"),
                    ui.p("Soal dibuat dinamis dengan berbagai variasi model tabel kerja (SUM, COUNT/COUNTA, SUMIF, COUNTIF, SUMIFS, COUNTIFS, IF, XLOOKUP).", style="font-size: 13px; color: #718096; margin: 0;")
                ),
                style="display: flex; align-items: center;"
            ),
            style="background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
        ),

        # TAHAP 1: DOWNLOAD SOAL (BERSIH - GENERATE ON-DEMAND SAAT KLIK)
        ui.div(
            ui.div(
                ui.div(
                    ui.h4("1️⃣ TAHAP 1: Download Lembar Kerja Excel", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 4px 0;"),
                    ui.p("Klik tombol di sebelah kanan untuk men-generate paket soal acak. Lengkapi seluruh sel/kolom berlatar belakang KUNING dengan formula Excel.", style="color: #718096; font-size: 13px; margin: 0;"),
                ),
                ui.download_button(
                    "btn_dl_excel_practice",
                    ui.tags.span(
                        ui.tags.i(class_="fa-solid fa-cloud-arrow-down", style="margin-right: 8px; font-size: 14px;"),
                        "GENERATE & DOWNLOAD PAKET SOAL (.XLSX)"
                    ),
                    onclick="window.hideGlobalSpinner(); document.body.classList.remove('process-running'); setTimeout(function() { window.hideGlobalSpinner(); }, 400);",
                    style="background: linear-gradient(135deg, #3182CE 0%, #2B6CB0 100%); color: white; font-weight: 800; border-radius: 8px; border: none; padding: 10px 22px; cursor: pointer; font-size: 13px; box-shadow: 0 4px 12px rgba(49, 130, 206, 0.3); white-space: nowrap;"
                ),
                style="display: flex; justify-content: space-between; align-items: center; width: 100%; flex-wrap: wrap; gap: 12px;"
            ),
            style="background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
        ),

        # TAHAP 2: UPLOAD JAWABAN & KOREKSI OTOMATIS
        ui.div(
            ui.h4("2️⃣ TAHAP 2: Upload File Excel yang Telah Diisi & Koreksi Otomatis", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
            custom_uploader_box("upload_exam_answer_file", "Upload File Excel Peserta yang Sudah Lengkap"),
            ui.output_ui("excel_practice_action_btn_ui"),
            style="background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
        ),

        # TAMPILAN SCORECARD & EVALUASI
        ui.output_ui("excel_practice_results_container"),
        style="width: 100%; padding: 1rem;"
    )


# ==============================================================================
# VIEW: FORM AUDITOR (5 TAB EXTENDED AUDIT PACK DENGAN DATABASE & TTD)
# ==============================================================================
def auditor_view(state: AppState):
    # KARTU ATAS: UPLOADER & FILTER DROPDOWN AUDITOR
    top_control = ui.div(
        ui.div(
            ui.h4("📥 1. Upload All Data Stock (Multiple Adjustment)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.5rem;"),
            custom_uploader_box("upload_auditor_file", "Upload File Stock (Otomatis Mengecualikan BIN Karantina)"),
            ui.div(
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-play", style="margin-right: 6px; font-size: 14px;"), "BACA FILE STOCK"),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_load_auditor_file', Math.random(), {priority: 'event'});",
                    class_="btn-red-gradient"
                ),
                style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
            ),
            style="flex: 1; min-width: 320px;"
        ),
        ui.div(
            ui.h4("🎯 2. Filter Dropdown Target Audit", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.5rem;"),
            ui.div(ui.input_selectize("aud_filter_brand", "🏷️ Brand (Kolom D):", choices=state.auditor_list_brand(), multiple=True, width="100%"), style="margin-bottom: 0.5rem;"),
            ui.div(ui.input_selectize("aud_filter_sub", "🗂️ Sub Kategori (Kolom G):", choices=state.auditor_list_sub(), multiple=True, width="100%"), style="margin-bottom: 0.5rem;"),
            ui.div(ui.input_selectize("aud_filter_bin", "🏭 BIN / Rak (Kolom B):", choices=state.auditor_list_bin(), multiple=True, width="100%")),
            style="flex: 1; min-width: 320px;"
        ),
        style="display: flex; gap: 1.5rem; flex-wrap: wrap; background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.5rem;"
    )

    # --------------------------------------------------------------------------
    # TAB 1: ENGAGEMENT DETAILS (DENGAN INPUT COUNTER SINKRON KE TAB 2)
    # --------------------------------------------------------------------------
    tab1_eng = ui.div(
        ui.h4("📋 Engagement Details (ISA 501 / PSAK 14)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 1rem;"),
        ui.div(
            ui.div(ui.span("🏢 Company Name:", style="font-size: 12px; font-weight: 800;"), ui.tags.input(id="aud_company", type="text", value="PT ZONA KARYA NUSANTARA", class_="form-control"), style="flex: 1; min-width: 220px;"),
            ui.div(ui.span("🏬 Warehouse Branch:", style="font-size: 12px; font-weight: 800;"), ui.tags.input(id="aud_branch", type="text", value="SZ SURABAYA", class_="form-control"), style="flex: 1; min-width: 180px;"),
            ui.div(ui.span("📅 Stock Count Date:", style="font-size: 12px; font-weight: 800;"), ui.tags.input(id="aud_date", type="text", value=datetime.now().strftime("%d %B %Y").upper(), class_="form-control"), style="flex: 1; min-width: 160px;"),
            style="display: flex; gap: 1rem; flex-wrap: wrap; margin-bottom: 1rem;"
        ),
        ui.div(
            ui.div(ui.span("⏰ Count Start Time:", style="font-size: 12px; font-weight: 800;"), ui.tags.input(id="aud_start_time", type="text", value="08:00", class_="form-control"), style="flex: 1; min-width: 160px;"),
            ui.div(ui.span("⏰ Count End Time:", style="font-size: 12px; font-weight: 800;"), ui.tags.input(id="aud_end_time", type="text", value="17:00", class_="form-control"), style="flex: 1; min-width: 160px;"),
            ui.div(
                ui.span("📋 Count Method:", style="font-size: 12px; font-weight: 800;"),
                ui.tags.select(
                    ui.tags.option("Full count (wall-to-wall)", value="Full count (wall-to-wall)"),
                    ui.tags.option("Cycle count", value="Cycle count"),
                    ui.tags.option("Sample count", value="Sample count"),
                    id="aud_method", class_="form-control"
                ), style="flex: 1; min-width: 200px;"
            ),
            style="display: flex; gap: 1rem; flex-wrap: wrap; margin-bottom: 1rem;"
        ),
        ui.div(
            ui.div(ui.span("👤 Lead Auditor:", style="font-size: 12px; font-weight: 800;"), ui.tags.input(id="aud_lead", type="text", placeholder="Nama Lead Auditor...", class_="form-control"), style="flex: 1; min-width: 200px;"),
            ui.div(ui.span("👤 Warehouse/Ops. Manager:", style="font-size: 12px; font-weight: 800;"), ui.tags.input(id="aud_manager", type="text", placeholder="Nama Manager Ops...", class_="form-control"), style="flex: 1; min-width: 200px;"),
            ui.div(ui.span("👤 Count Team Supervisor:", style="font-size: 12px; font-weight: 800;"), ui.tags.input(id="aud_supervisor", type="text", placeholder="Nama Supervisor...", class_="form-control"), style="flex: 1; min-width: 200px;"),
            # 👇 POIN 1: INPUT NAMA COUNTER DISINKRONKAN LANGSUNG KE TAB 2 👇
            ui.div(
                ui.span("📦 Counter Name / Tim Hitung (Sync ke Tab 2):", style="font-size: 12px; font-weight: 800; color: #E50914;"),
                ui.tags.input(
                    id="aud_counter", type="text", value="Counter A", placeholder="Contoh: Counter A / Budi...",
                    oninput="Shiny.setInputValue('change_auditor_counter_name', this.value, {priority: 'event'})",
                    class_="form-control", style="border: 1.5px solid #E50914;"
                ),
                style="flex: 1; min-width: 200px;"
            ),
            ui.div(ui.span("💵 Currency:", style="font-size: 12px; font-weight: 800;"), ui.tags.input(id="aud_currency", type="text", value="IDR", class_="form-control"), style="width: 100px;"),
            style="display: flex; gap: 1rem; flex-wrap: wrap;"
        ),
        style="padding: 1rem 0;"
    )

    # --------------------------------------------------------------------------
    # TAB 2: STOCK COUNT SHEET (BISA DIISI DI WEB & UPLOAD EXCEL YANG SUDAH DIISI)
    # --------------------------------------------------------------------------
    tab2_count = ui.div(
        # Kotak Upload Excel yang Sudah Diisi
        ui.div(
            ui.div(
                ui.h4("📥 Upload Hasil Count Sheet yang Telah Diisi (.xlsx)", style="font-size: 14px; font-weight: 800; color: #1A202C; margin: 0 0 4px 0;"),
                ui.p("Unduh format count sheet di bawah, isi kolom 'Physical Count', lalu upload kembali file tersebut ke sini untuk sinkronisasi otomatis.", style="color: #718096; font-size: 12px; margin: 0;"),
            ),
            ui.div(
                ui.input_file("upload_filled_count_sheet", None, accept=[".xlsx", ".xls"], button_label="Pilih File Terisi", placeholder="Upload file hasil hitung..."),
                ui.tags.button(
                    ui.tags.i(class_="fa-solid fa-cloud-arrow-up", style="margin-right: 6px;"), "SINKRONISASI HASIL",
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_execute_import_count_sheet', Math.random(), {priority: 'event'})",
                    style="background: #10B981; color: white; border: none; padding: 8px 16px; border-radius: 6px; font-weight: 800; font-size: 12px; cursor: pointer; white-space: nowrap;"
                ),
                style="display: flex; gap: 8px; align-items: center;"
            ),
            style="background: #F0FDF4; border: 1.5px dashed #86EFAC; padding: 1.25rem; border-radius: 10px; margin-bottom: 1.25rem; display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 1rem;"
        ),
        # Kontainer Hasil Tabel & Form Isi Web Langsung
        ui.output_ui("auditor_results_container"),
        style="padding: 0.5rem 0;"
    )

    # --------------------------------------------------------------------------
    # TAB 3: OBSERVATIONS & FINDINGS (DENGAN TOMBOL TAMBAH DINAMIS)
    # --------------------------------------------------------------------------
    tab3_obs = ui.div(
        ui.h4("🔍 Auditor Observations & Findings", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.5rem;"),
        ui.p("Catat seluruh temuan dan observasi fisik auditor. Gunakan tombol 'Tambah Temuan' untuk memasukkan banyak data.", style="color: #718096; font-size: 13px; margin-bottom: 1rem;"),
        # Form Input Temuan
        ui.div(
            ui.div(
                ui.div(ui.span("Area / Lokasi:", style="font-weight: 700; font-size: 12px;"), ui.tags.input(id="obs_area_in", type="text", value="Condition of stock", class_="form-control"), style="flex: 1; min-width: 160px;"),
                ui.div(ui.span("Kasus / Temuan Fisik:", style="font-weight: 700; font-size: 12px;"), ui.tags.input(id="obs_case_in", type="text", placeholder="Contoh: Kardus basah, barang tercecer...", class_="form-control"), style="flex: 2; min-width: 250px;"),
                ui.div(
                    ui.span("Tingkat Risiko:", style="font-weight: 700; font-size: 12px;"),
                    ui.tags.select(ui.tags.option("Medium", value="Medium"), ui.tags.option("High", value="High"), ui.tags.option("Low", value="Low"), id="obs_risk_in", class_="form-control"),
                    style="width: 130px;"
                ),
                style="display: flex; gap: 1rem; flex-wrap: wrap; margin-bottom: 0.75rem;"
            ),
            ui.div(
                ui.div(ui.span("Rekomendasi Auditor:", style="font-weight: 700; font-size: 12px;"), ui.tags.input(id="obs_recom_in", type="text", placeholder="Rekomendasi penanganan...", class_="form-control"), style="flex: 2; min-width: 250px;"),
                ui.div(ui.span("Status:", style="font-weight: 700; font-size: 12px;"), ui.tags.select(ui.tags.option("Open", value="Open"), ui.tags.option("Closed", value="Closed"), id="obs_status_in", class_="form-control"), style="width: 130px;"),
                ui.div(
                    ui.tags.button(
                        ui.tags.i(class_="fa-solid fa-plus", style="margin-right: 6px;"), "Tambah Temuan",
                        onclick="""
                            let a = document.getElementById('obs_area_in').value;
                            let c = document.getElementById('obs_case_in').value;
                            let r = document.getElementById('obs_risk_in').value;
                            let rec = document.getElementById('obs_recom_in').value;
                            let s = document.getElementById('obs_status_in').value;
                            if(!c.trim()) { alert('Kasus/Temuan tidak boleh kosong!'); return; }
                            Shiny.setInputValue('btn_add_obs_finding', {area: a, case: c, risk: r, recom: rec, status: s}, {priority: 'event'});
                            document.getElementById('obs_case_in').value = '';
                            document.getElementById('obs_recom_in').value = '';
                        """,
                        style="background: #E50914; color: white; border: none; padding: 8px 16px; border-radius: 6px; font-weight: 700; font-size: 12px; cursor: pointer; height: 38px; display: flex; align-items: center; margin-top: 18px;"
                    )
                ),
                style="display: flex; gap: 1rem; flex-wrap: wrap; align-items: flex-start;"
            ),
            style="background: #F8FAFC; border: 1.5px solid #E2E8F0; padding: 1.25rem; border-radius: 10px; margin-bottom: 1.5rem;"
        ),
        # Tabel List Temuan Dinamis
        ui.output_ui("auditor_findings_table_ui"),
        style="padding: 0.5rem 0;"
    )

    # --------------------------------------------------------------------------
    # TAB 4: SIGN-OFF (OTOMATIS SINKRON DARI TAB 1 - TIDAK PERLU ISI ULANG NAMA)
    # --------------------------------------------------------------------------
    def sign_box_synced(role_title, sync_lbl_id, canvas_id):
        return ui.div(
            ui.strong(role_title, style="font-size: 13px; color: #1A202C; display: block; margin-bottom: 4px;"),
            # Label Nama Otomatis dari Tab 1
            ui.tags.div(
                ui.tags.span("(Mengikuti Tab 1)", id=sync_lbl_id, style="font-weight: 700; color: #2B6CB0; font-size: 13px;"),
                style="background: #EDF2F7; padding: 6px 10px; border-radius: 6px; margin-bottom: 8px; min-height: 28px; display: flex; align-items: center;"
            ),
            ui.tags.canvas(id=canvas_id, width="240", height="90", style="border: 1px dashed #CBD5E0; border-radius: 6px; background: #FFF; cursor: crosshair; display: block; width: 100%;"),
            ui.tags.button("Bersihkan TTD", type="button", onclick=f"window.clearSignCanvas('{canvas_id}')", style="background: #EDF2F7; border: 1px solid #CBD5E0; font-size: 11px; padding: 2px 8px; border-radius: 4px; margin-top: 4px; cursor: pointer;"),
            style="flex: 1; min-width: 220px; background: #F8FAFC; padding: 1rem; border-radius: 8px; border: 1px solid #E2E8F0;"
        )

    tab4_sign = ui.div(
        ui.h4("✍️ Stock Count Sign-Off (Tanda Tangan Digital Resmi)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.5rem;"),
        ui.p("Nama penandatangan di bawah disinkronkan otomatis dari data Engagement Details (Tab 1). Silakan bubuhkan tanda tangan pada kotak.", style="color: #718096; font-size: 13px; margin-bottom: 1.25rem;"),
        
        ui.div(
            sign_box_synced("1. Counter (Penghitung)", "lbl_sync_counter", "canvas_sign_counter"),
            sign_box_synced("2. Count Supervisor", "lbl_sync_supervisor", "canvas_sign_spv"),
            sign_box_synced("3. Warehouse/Ops Manager", "lbl_sync_manager", "canvas_sign_mgr"),
            sign_box_synced("4. External Lead Auditor", "lbl_sync_lead", "canvas_sign_lead"),
            style="display: flex; gap: 1rem; flex-wrap: wrap; margin-bottom: 1.5rem;"
        ),
        ui.div(
            ui.tags.button(
                ui.tags.span(ui.tags.i(class_="fa-solid fa-floppy-disk", style="margin-right: 8px; font-size: 15px;"), "SIMPAN AUDIT KE DATABASE SUPABASE & GENERATE REPORT"),
                onclick="""
                    let getCanvasData = function(id) {
                        let c = document.getElementById(id);
                        return c ? c.toDataURL() : '';
                    };
                    let meta = {
                        company: document.getElementById('aud_company') ? document.getElementById('aud_company').value : '',
                        branch: document.getElementById('aud_branch') ? document.getElementById('aud_branch').value : '',
                        date: document.getElementById('aud_date') ? document.getElementById('aud_date').value : '',
                        start_time: document.getElementById('aud_start_time') ? document.getElementById('aud_start_time').value : '',
                        end_time: document.getElementById('aud_end_time') ? document.getElementById('aud_end_time').value : '',
                        method: document.getElementById('aud_method') ? document.getElementById('aud_method').value : '',
                        lead: document.getElementById('aud_lead') ? document.getElementById('aud_lead').value : '',
                        manager: document.getElementById('aud_manager') ? document.getElementById('aud_manager').value : '',
                        supervisor: document.getElementById('aud_supervisor') ? document.getElementById('aud_supervisor').value : '',
                        counter: document.getElementById('aud_counter') ? document.getElementById('aud_counter').value : 'Counter A',
                        currency: document.getElementById('aud_currency') ? document.getElementById('aud_currency').value : 'IDR',
                        sign_counter_name: document.getElementById('aud_counter') ? document.getElementById('aud_counter').value : '',
                        sign_counter_img: getCanvasData('canvas_sign_counter'),
                        sign_supervisor_name: document.getElementById('aud_supervisor') ? document.getElementById('aud_supervisor').value : '',
                        sign_supervisor_img: getCanvasData('canvas_sign_spv'),
                        sign_manager_name: document.getElementById('aud_manager') ? document.getElementById('aud_manager').value : '',
                        sign_manager_img: getCanvasData('canvas_sign_mgr'),
                        sign_lead_name: document.getElementById('aud_lead') ? document.getElementById('aud_lead').value : '',
                        sign_lead_img: getCanvasData('canvas_sign_lead')
                    };
                    window.showGlobalSpinner();
                    Shiny.setInputValue('btn_execute_save_audit_supabase', meta, {priority: 'event'});
                """,
                class_="btn-red-gradient",
                style="padding: 12px 24px; font-size: 14px; font-weight: 800; border-radius: 8px;"
            ),
            style="display: flex; justify-content: flex-end; width: 100%;"
        ),
        # JS untuk Sinkronisasi Nama Live & Canvas TTD
        ui.tags.script("""
            function syncAllAuditNames() {
                let c = document.getElementById('aud_counter');
                let s = document.getElementById('aud_supervisor');
                let m = document.getElementById('aud_manager');
                let l = document.getElementById('aud_lead');
                
                if (c && document.getElementById('lbl_sync_counter')) document.getElementById('lbl_sync_counter').innerText = c.value || '(Belum diisi)';
                if (s && document.getElementById('lbl_sync_supervisor')) document.getElementById('lbl_sync_supervisor').innerText = s.value || '(Belum diisi)';
                if (m && document.getElementById('lbl_sync_manager')) document.getElementById('lbl_sync_manager').innerText = m.value || '(Belum diisi)';
                if (l && document.getElementById('lbl_sync_lead')) document.getElementById('lbl_sync_lead').innerText = l.value || '(Belum diisi)';
            }
            document.addEventListener('input', function(e) {
                if (['aud_counter', 'aud_supervisor', 'aud_manager', 'aud_lead'].includes(e.target.id)) {
                    syncAllAuditNames();
                }
            });
            setTimeout(syncAllAuditNames, 300);

            function initSignCanvases() {
                ['canvas_sign_counter', 'canvas_sign_spv', 'canvas_sign_mgr', 'canvas_sign_lead'].forEach(function(id) {
                    let canvas = document.getElementById(id);
                    if (!canvas || canvas.dataset.initialized) return;
                    canvas.dataset.initialized = "true";
                    let ctx = canvas.getContext('2d');
                    ctx.lineWidth = 2;
                    ctx.lineCap = 'round';
                    ctx.strokeStyle = '#000000';
                    let drawing = false;

                    function getPos(e) {
                        let rect = canvas.getBoundingClientRect();
                        let clientX = e.clientX || (e.touches && e.touches[0].clientX);
                        let clientY = e.clientY || (e.touches && e.touches[0].clientY);
                        return { x: clientX - rect.left, y: clientY - rect.top };
                    }
                    function start(e) { drawing = true; let p = getPos(e); ctx.beginPath(); ctx.moveTo(p.x, p.y); }
                    function draw(e) { if (!drawing) return; let p = getPos(e); ctx.lineTo(p.x, p.y); ctx.stroke(); }
                    function stop() { drawing = false; }

                    canvas.addEventListener('mousedown', start);
                    canvas.addEventListener('mousemove', draw);
                    window.addEventListener('mouseup', stop);
                    canvas.addEventListener('touchstart', function(e) { e.preventDefault(); start(e); });
                    canvas.addEventListener('touchmove', function(e) { e.preventDefault(); draw(e); });
                    canvas.addEventListener('touchend', stop);
                });
            }
            window.clearSignCanvas = function(id) {
                let canvas = document.getElementById(id);
                if (canvas) {
                    let ctx = canvas.getContext('2d');
                    ctx.clearRect(0, 0, canvas.width, canvas.height);
                }
            };
            setTimeout(initSignCanvases, 600);
        """),
        style="padding: 0.5rem 0;"
    )
    # --------------------------------------------------------------------------
    # TAB 5: AUDIT HISTORY & DOWNLOAD PDF RESMI (POIN 5)
    # --------------------------------------------------------------------------
    tab5_history = ui.div(
        ui.div(
            ui.div(
                ui.h4("📂 Riwayat & Arsip Audit Pack (Tersimpan di Supabase)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 4px 0;"),
                ui.p("Auditor dapat meninjau hasil stock opname terdahulu dan mengunduh laporan PDF resmi.", style="color: #718096; font-size: 13px; margin: 0;"),
            ),
            ui.tags.button(
                ui.tags.i(class_="fa-solid fa-arrows-rotate", style="margin-right: 6px;"), "Refresh History",
                onclick="Shiny.setInputValue('btn_refresh_audit_history', Math.random(), {priority: 'event'})",
                style="background: #EDF2F7; color: #2D3748; border: 1.5px solid #CBD5E0; padding: 6px 14px; border-radius: 6px; font-weight: 700; font-size: 12px; cursor: pointer;"
            ),
            style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1.25rem; flex-wrap: wrap; gap: 8px;"
        ),
        ui.output_ui("auditor_history_cards_ui"),
        ui.output_ui("auditor_pdf_downloader_container_ui"),
        style="padding: 0.5rem 0;"
    )

    # CARD NAVSET UTAMA 5 TAB
    main_tabs = ui.div(
        ui.navset_card_tab(
            ui.nav_panel("📋 1. ENGAGEMENT DETAILS", tab1_eng),
            ui.nav_panel("📦 2. STOCK COUNT SHEET", tab2_count),
            ui.nav_panel("🔍 3. OBSERVATIONS & FINDINGS", tab3_obs),
            ui.nav_panel("✍️ 4. SIGN-OFF", tab4_sign),
            ui.nav_panel("📂 5. AUDIT HISTORY & PDF", tab5_history),
            id="auditor_navset_tab"
        ),
        style="width: 100%; background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0;"
    )

    return ui.div(
        top_control,
        main_tabs,
        style="width: 100%; padding: 1rem;"
    )

# ==============================================================================
# TABEL EDIT LANGSUNG DI WEB (INLINE EDITABLE - TANPA POP-UP)
# ==============================================================================
def render_auditor_editable_table(df_data, counter_name="Counter A"):
    if df_data is None or df_data.empty:
        return ui.div(
            ui.p("Tidak ada data. Muat file stock terlebih dahulu.", style="color: #718096; padding: 1.5rem; font-style: italic; text-align: center;"),
            style="background: white; border-radius: 8px; border: 1px solid #E2E8F0; width: 100%;"
        )

    headers = [
        "No.", "Bin Location", "SKU", "Description", "Category", 
        "UoM", "Harga Beli", "Qty System", "Physical Count (Ketik Disini)", "Variance Value (Rp)", 
        "Counter", "Auditor Verified", "Remarks"
    ]
    th_cells = [ui.tags.th(h, style="background: #1A365D; color: white; padding: 10px; font-size: 12px; white-space: nowrap; text-align: center;" if h in ["No.","UoM","Harga Beli","Qty System","Physical Count (Ketik Disini)","Variance Value (Rp)","Auditor Verified"] else "background: #1A365D; color: white; padding: 10px; font-size: 12px; white-space: nowrap;") for h in headers]

    tr_rows = []
    for idx, r in df_data.iterrows():
        sys_q = safe_int(r.get('Qty System', 0))
        harga_beli = safe_int(r.get('Harga Beli', 0))
        phys_val = r.get('Physical Count', '')
        phys_str = str(phys_val) if phys_val != '' and not pd.isna(phys_val) else ''
        
        var_val = r.get('Variance Value', '')
        if var_val != '' and not pd.isna(var_val):
            v_int = safe_int(var_val)
            v_text = f"Rp {v_int:+,}" if v_int != 0 else "Rp 0"
            v_color = "#10B981" if v_int == 0 else "#E53E3E"
        else:
            v_text = "-"
            v_color = "#718096"

        ver_val = str(r.get('Auditor Verified', 'No'))
        rem_val = str(r.get('Remarks', '')) if not pd.isna(r.get('Remarks', '')) else ''

        # Input Physical Count langsung di tabel (warna kuning Excel)
        input_phys = ui.tags.input(
            id=f"phys_in_{idx}",
            type="number",
            min="0",
            value=phys_str,
            placeholder="0",
            oninput=f"window.onAuditorRowChange({idx}, {sys_q}, {harga_beli})",
            style="width: 85px; text-align: right; font-weight: 800; font-size: 13px; padding: 5px 8px; border-radius: 6px; border: 1.5px solid #CBD5E0; background-color: #FEFCBF; outline: none;"
        )

        select_ver = ui.tags.select(
            ui.tags.option("No", value="No", selected=(ver_val == "No")),
            ui.tags.option("Yes", value="Yes", selected=(ver_val == "Yes")),
            id=f"ver_in_{idx}",
            onchange=f"window.onAuditorRowChange({idx}, {sys_q}, {harga_beli})",
            style="padding: 4px 8px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12px; background: white; cursor: pointer;"
        )

        input_rem = ui.tags.input(
            id=f"rem_in_{idx}",
            type="text",
            value=rem_val,
            placeholder="Catatan...",
            onchange=f"window.onAuditorRowChange({idx}, {sys_q}, {harga_beli})",
            style="width: 130px; font-size: 12px; padding: 4px 8px; border-radius: 6px; border: 1px solid #CBD5E0; background: white; outline: none;"
        )

        tr_rows.append(ui.tags.tr(
            ui.tags.td(str(idx + 1), style="text-align: center; font-weight: bold;"),
            ui.tags.td(str(r.get('Bin Location', ''))),
            ui.tags.td(str(r.get('SKU', '')), style="font-weight: 700; color: #2B6CB0;"),
            ui.tags.td(str(r.get('Description', ''))),
            ui.tags.td(str(r.get('Category', ''))),
            ui.tags.td(str(r.get('UoM (PAIR / PCS)', 'PCS')), style="text-align: center;"),
            ui.tags.td(f"Rp {harga_beli:,}", style="text-align: right; color: #4A5568; font-weight: 600;"),
            ui.tags.td(str(sys_q), id=f"sys_cell_{idx}", style="text-align: right; font-weight: 700;"),
            ui.tags.td(input_phys, style="text-align: center; background: #FFFDF0;"),
            ui.tags.td(
                ui.tags.span(v_text, id=f"var_cell_{idx}", style=f"font-weight: 800; font-size: 13px; color: {v_color};"),
                style="text-align: right; background: #F8FAFC;"
            ),
            ui.tags.td(counter_name, style="text-align: center; color: #4A5568; font-weight: 600;"),
            ui.tags.td(select_ver, style="text-align: center;"),
            ui.tags.td(input_rem)
        ))

    return ui.div(
        ui.div(
            ui.tags.table(
                ui.tags.thead(ui.tags.tr(*th_cells)),
                ui.tags.tbody(*tr_rows),
                class_="custom-clean-table",
                style="width: 100%; border-collapse: collapse;"
            ),
            style="overflow-x: auto; width: 100%; background: white; border-radius: 8px; border: 1px solid #E2E8F0;"
        ),
        ui.tags.script("""
            window.auditorDebounceTimers = window.auditorDebounceTimers || {};
            window.onAuditorRowChange = function(idx, sysQty, hargaBeli) {
                let physEl = document.getElementById('phys_in_' + idx);
                let verEl = document.getElementById('ver_in_' + idx);
                let remEl = document.getElementById('rem_in_' + idx);
                let varCell = document.getElementById('var_cell_' + idx);

                let physStr = physEl ? physEl.value.trim() : '';
                let verVal = verEl ? verEl.value : 'No';
                let remVal = remEl ? remEl.value : '';

                // Hitung Variance Value = (Physical - System) * Harga Beli
                if (varCell) {
                    if (physStr === '') {
                        varCell.innerText = '-';
                        varCell.style.color = '#718096';
                    } else {
                        let diffQty = parseInt(physStr) - parseInt(sysQty);
                        let diffVal = diffQty * parseInt(hargaBeli);
                        let formatted = (diffVal < 0 ? '-Rp ' : (diffVal > 0 ? '+Rp ' : 'Rp ')) + Math.abs(diffVal).toLocaleString('id-ID');
                        varCell.innerText = formatted;
                        varCell.style.color = (diffVal === 0) ? '#10B981' : '#E53E3E';
                    }
                }

                // Kirim perubahan ke backend Shiny
                clearTimeout(window.auditorDebounceTimers[idx]);
                window.auditorDebounceTimers[idx] = setTimeout(function() {
                    if (window.Shiny && Shiny.setInputValue) {
                        Shiny.setInputValue('auditor_row_inline_update', {
                            idx: idx,
                            phys: physStr,
                            ver: verVal,
                            rem: remVal
                        }, {priority: 'event'});
                    }
                }, 400);
            };
        """),
        style="width: 100%; margin-top: 0.5rem;"
    )

# ==============================================================================
# MODAL DETAIL HASIL AUDIT (AMAN DARI LAYAR GELAP / GLITCH)
# ==============================================================================
def show_audit_detail_modal(target: dict):
    a_id = target.get("id", "-")
    
    # 1. Tabel Findings / Temuan
    findings = target.get("findings", [])
    if findings:
        finding_rows = []
        for f_idx, fd in enumerate(findings, start=1):
            cur_stat = fd.get("status", "Open")
            is_closed = (cur_stat == "Closed")
            
            stat_badge_id = f"badge_stat_{a_id.replace('/', '_').replace('-', '_')}_{f_idx-1}"
            stat_badge_html = (
                f'<span id="{stat_badge_id}" style="background: #C6F6D5; color: #22543D; font-weight: 800; padding: 3px 8px; border-radius: 4px; font-size: 11px;">Closed</span>'
                if is_closed else 
                f'<span id="{stat_badge_id}" style="background: #FED7D7; color: #9B2C2C; font-weight: 800; padding: 3px 8px; border-radius: 4px; font-size: 11px;">Open</span>'
            )
            
            btn_id = f"btn_toggle_f_{a_id.replace('/', '_').replace('-', '_')}_{f_idx-1}"
            
            # Tombol aksi interaktif JavaScript (Aman, instan, dan mengirim data ke Python di background)
            btn_action_html = f"""
                <button id="{btn_id}" type="button" onclick="
                    let badge = document.getElementById('{stat_badge_id}');
                    let btn = document.getElementById('{btn_id}');
                    let isClosedNow = badge.innerText.trim() === 'Closed';
                    
                    if (isClosedNow) {{
                        badge.style.background = '#FED7D7';
                        badge.style.color = '#9B2C2C';
                        badge.innerText = 'Open';
                        btn.style.background = '#10B981';
                        btn.style.color = '#FFFFFF';
                        btn.style.border = 'none';
                        btn.innerHTML = '<i class=\\'fa-solid fa-check\\'></i> Selesaikan (Close)';
                    }} else {{
                        badge.style.background = '#C6F6D5';
                        badge.style.color = '#22543D';
                        badge.innerText = 'Closed';
                        btn.style.background = '#EDF2F7';
                        btn.style.color = '#4A5568';
                        btn.style.border = '1px solid #CBD5E0';
                        btn.innerHTML = '<i class=\\'fa-solid fa-arrow-rotate-left\\'></i> Buka Kembali';
                    }}
                    
                    if (window.Shiny && window.Shiny.setInputValue) {{
                        Shiny.setInputValue('btn_toggle_audit_finding_status', {{id: '{a_id}', idx: {f_idx-1}}}, {{priority: 'event'}});
                    }}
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
        for i_idx, it in enumerate(items[:300], start=1):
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


# ==============================================================================
# VIEW: MEMO PENGAJUAN (DENGAN SUB-TAB MARKOM & LOGISTIK DI TAB 2)
# ==============================================================================
def memo_pengajuan_view(state: AppState):
    # --- TAB 1: DETAIL SCRAPING SPREADSHEET ---
    tab1_scraping_detail = ui.div(
        ui.div(
            ui.div(
                ui.div(
                    ui.h4("Database From Spreadsheet, Please Sync to Update Data", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 4px 0;"),
                ),
                ui.tags.button(
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-arrows-rotate", style="margin-right: 6px;"), "SYNC SPREADSHEET"),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_trigger_sync_markom_event', Math.random(), {priority: 'event'});",
                    style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; border: none; padding: 10px 18px; border-radius: 8px; font-weight: 800; font-size: 12px; cursor: pointer; box-shadow: 0 4px 10px rgba(16, 185, 129, 0.3);"
                ),
                style="display: flex; justify-content: space-between; align-items: center; background: white; padding: 1.25rem 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem; flex-wrap: wrap; gap: 10px;"
            ),
            ui.output_ui("memo_scraped_items_detail_table_ui"),
            style="width: 100%;"
        ),
        style="padding: 0.5rem 0;"
    )

    # --- TAB 2: MEMO KAS (MEMILIKI 2 SUB-TAB: MARKOM & LOGISTIK) ---
    tab2_pending_memos = ui.div(
        ui.output_ui("memo_tab2_subtabs_container_ui"),
        style="padding: 0.5rem 0;"
    )

    # --- TAB 3: DONE ADJUSTMENT (HANYA DETAIL & BUKA KEMBALI, TANPA PDF) ---
    tab3_done_memos = ui.div(
        ui.output_ui("memo_done_table_ui"),
        style="padding: 0.5rem 0;"
    )

    return ui.div(
        ui.navset_card_tab(
            ui.nav_panel("📋 1. DETAIL PERMINTAAN HADIAH & EVENT (MARKOM)", tab1_scraping_detail, value="tab_memo_scraped"),
            ui.nav_panel("⏳ 2. MEMO KAS (NEED CONFIRMATION)", tab2_pending_memos, value="tab_memo_pending"),
            ui.nav_panel("✅ 3. DONE ADJUSTMENT", tab3_done_memos, value="tab_memo_done"),
            id="memo_navset"
        ),
        style="width: 100%; padding: 1rem;"
    )

# ==============================================================================
# VIEW: WAREHOUSE ACTIVITY MONITOR (3 TAB LENGKAP: STAGING, TF, & ADJUSTMENT)
# ==============================================================================
import re
from bs4 import BeautifulSoup

def clean_jezpro_card_text(raw_text):
    """Membersihkan kode HTML dari Jezpro menjadi teks artikel bersih"""
    if not raw_text or "<" not in str(raw_text):
        return str(raw_text).strip()
    
    soup = BeautifulSoup(str(raw_text), "html.parser")
    spans = soup.find_all("span")
    article_lines = []
    for s in spans:
        txt = s.get_text(" ", strip=True)
        if any(ign in txt for ign in ["REFUND", "WAITING", "TUKAR", "INV", "JEZ SURABAYA", "Bin Code"]):
            continue
        if "[" in txt or any(char.isdigit() for char in txt):
            cleaned = re.sub(r'\[.*?\]\s*-\s*\d+', '', txt)
            article_lines.append(cleaned.strip())
            
    if article_lines:
        clean_name = " ".join([l for l in article_lines if l])
        return re.sub(r'\s+', ' ', clean_name).strip()
        
    text_only = soup.get_text(" ", strip=True)
    text_only = re.sub(r'\b(REFUND|WAITING OFFLINE|JEZ SURABAYA|Jml\s*:\s*\d+)\b', '', text_only)
    return " ".join(text_only.split())

# ==============================================================================
# KOMPONEN TREE MONITOR WAREHOUSE (CLEAN & MODERN DESIGN)
# ==============================================================================
def render_sap_ll01_summary_tree(state: AppState):
    sel_store = state.ll01_global_store()
    sel_branch_tf = sel_store.replace("JEZ ", "").strip().upper()
    now_str = datetime.now().strftime("%d-%m-%Y %H:%M:%S")

    # --- 1. Kalkulasi Data: ALL WAITING (Rincian 7 Kategori Berdasarkan QTY) ---
    stg_items = state.get_filtered_ll01()
    
    qty_wait_receipt = 0   # 🌟 BARU: Variabel Khusus Waiting Receipt
    qty_wait_refund = 0
    qty_wait_offline = 0
    qty_wait_nameset = 0
    qty_wait_checkout = 0
    qty_wait_online = 0
    qty_done_online = 0

    for x in stg_items:
        q = safe_int(x.get("qty", 1))
        st = str(x.get("waiting_status", "")).upper()
        kat = str(x.get("kategori", "")).upper()

        # 🌟 Tangkap status RECEIPT sebelum jatuh ke else (Waiting Offline)
        if "RECEIPT" in st:
            qty_wait_receipt += q
        elif "REFUND" in st or kat == "REFUND":
            qty_wait_refund += q
        elif "DONE" in st and "ONLINE" in st:
            qty_done_online += q
        elif "NAMESET" in st:
            qty_wait_nameset += q
        elif "CHECKOUT" in st:
            qty_wait_checkout += q
        elif "ONLINE" in st and "WAITING" in st:
            qty_wait_online += q
        else:
            qty_wait_offline += q

    qty_wait_total = (
        qty_wait_receipt + qty_wait_refund + qty_wait_offline + qty_wait_nameset + 
        qty_wait_checkout + qty_wait_online + qty_done_online
    )

    # --- 2. Kalkulasi Data: TRANSFER ORDER (Berdasarkan JUMLAH BARIS / DOKUMEN) ---
    tf_headers = state.get_filtered_tf_headers()
    count_tf_in, count_tf_out = 0, 0
    for x in tf_headers:
        start_st = str(x.get("start_store", "")).upper()
        end_st = str(x.get("end_store", "")).upper()
        
        if sel_branch_tf != "SEMUA":
            if sel_branch_tf in end_st and sel_branch_tf not in start_st: 
                count_tf_in += 1
            elif sel_branch_tf in start_st and sel_branch_tf not in end_st: 
                count_tf_out += 1
            else:
                if sel_branch_tf in start_st: count_tf_out += 1
                if sel_branch_tf in end_st: count_tf_in += 1
        else:
            count_tf_out += 1
    
    count_tf_total = count_tf_in + count_tf_out

    # --- 3. Kalkulasi Data: ALL ADJUSTMENT (Berdasarkan JUMLAH BARIS/DOKUMEN) ---
    ma_items = state.get_filtered_ma_data()
    sa_items = state.get_filtered_single_adj_data()
    
    count_adj_appr = 0
    count_adj_exec = 0
    
    for x in ma_items:
        appr_stat = str(x.get("approve", "")).upper()
        if "APPROVAL" in appr_stat or "PENDING" in appr_stat or "NEED" in appr_stat:
            count_adj_appr += 1
        else:
            count_adj_exec += 1
            
    for x in sa_items:
        sa_stat = str(x.get("status", "")).upper()
        if "APPROVAL" in sa_stat or "PENDING" in sa_stat or "NEED" in sa_stat:
            count_adj_appr += 1
        else:
            count_adj_exec += 1
            
    count_adj_total = count_adj_appr + count_adj_exec

    # --- 4. Kalkulasi Data: OUTSTANDING ITEMS ---
    buffer_items = state.get_filtered_ll01_special_stock()
    qty_karantina = sum(safe_int(x.get("qty", 0)) for x in buffer_items if "KARANTINA" in str(x.get("tipe_bin", "")).upper())
    qty_inb = sum(safe_int(x.get("qty", 0)) for x in buffer_items if "INB" in str(x.get("tipe_bin", "")).upper())
    qty_out = sum(safe_int(x.get("qty", 0)) for x in buffer_items if "OUT" in str(x.get("tipe_bin", "")).upper())
    qty_put = sum(safe_int(x.get("qty", 0)) for x in buffer_items if "PUTAWAY" in str(x.get("tipe_bin", "")).upper())
    qty_qc = sum(safe_int(x.get("qty", 0)) for x in buffer_items if "QC" in str(x.get("tipe_bin", "")).upper())
    qty_ref_bin = sum(safe_int(x.get("qty", 0)) for x in buffer_items if "REFUND" in str(x.get("tipe_bin", "")).upper())
    
    qty_outstd_total = qty_karantina + qty_inb + qty_out + qty_put + qty_qc + qty_ref_bin

    # --- Helper UI untuk Visual Tree yang Clean & Zebra Striping ---
    def clean_tree_row(text, count, time_text, is_header=False, is_alt=False):
        inactive_style = "border: 1.5px solid #A0AEC0; background-color: transparent;"

        if count == 0:
            status_color = "#10B981" # Hijau
            style_r = inactive_style
            style_y = inactive_style
            style_g = f"background-color: {status_color}; border: 1.5px solid {status_color}; box-shadow: 0 0 6px {status_color};"
        elif count <= 5:
            status_color = "#D69E2E" # Kuning/Orange
            style_r = inactive_style
            style_y = f"background-color: {status_color}; border: 1.5px solid {status_color}; box-shadow: 0 0 6px {status_color};"
            style_g = inactive_style
        else:
            status_color = "#E53E3E" # Merah
            style_r = f"background-color: {status_color}; border: 1.5px solid {status_color}; box-shadow: 0 0 6px {status_color};"
            style_y = inactive_style
            style_g = inactive_style

        if is_header:
            bg_row = "#E2E8F0"
            font_weight = "900"
            text_color = "#1A202C"
            border_bottom = "border-bottom: 2px solid #CBD5E0;"
            tree_icon = ui.div(ui.tags.i(class_="fa-solid fa-folder-open", style="color: #4A5568; font-size: 14px; margin-right: 12px;"), style="display: flex; align-items: center;")
        else:
            bg_row = "#F7FAFC" if is_alt else "#FFFFFF" 
            font_weight = "700"
            text_color = "#2D3748"
            border_bottom = "border-bottom: 1px solid #E2E8F0;"
            tree_icon = ui.div(style="width: 14px; height: 22px; border-left: 2px solid #A0AEC0; border-bottom: 2px solid #A0AEC0; border-bottom-left-radius: 4px; margin-left: 6px; margin-right: 16px; margin-top: -12px;")

        indicator = ui.div(
            ui.div(style=f"width: 10px; height: 10px; border-radius: 50%; margin-right: 5px; {style_r}"),
            ui.div(style=f"width: 10px; height: 10px; border-radius: 50%; margin-right: 5px; {style_y}"),
            ui.div(style=f"width: 10px; height: 10px; border-radius: 50%; {style_g}"),
            style="display: flex; align-items: center; margin-right: 14px; flex-shrink: 0;"
        )

        badge = ui.div(
            str(count),
            style=f"background: {status_color}15; color: {status_color}; font-weight: 800; font-size: 12px; padding: 2px 8px; border-radius: 12px; min-width: 36px; text-align: center; margin-right: 14px; border: 1px solid {status_color}40;"
        )

        return ui.div(
            ui.div(
                tree_icon,
                indicator,
                badge,
                ui.span(text, style=f"font-weight: {font_weight}; color: {text_color}; font-size: 13px;"),
                style="display: flex; align-items: center;"
            ),
            ui.div(
                ui.span(time_text, style="font-size: 11px; color: #A0AEC0; font-weight: 600; font-family: monospace;"),
                style="display: flex; align-items: center;"
            ),
            style=f"display: flex; justify-content: space-between; align-items: center; background-color: {bg_row}; {border_bottom} padding: 10px 16px;"
        )

    store_name_label = f"📍 {sel_store}" if sel_store != "SEMUA" else "📍 ALL BRANCH"

    return ui.div(
        # --- Header Title Box ---
        ui.div(
            ui.div(
                ui.tags.i(class_="fa-solid fa-network-wired", style="color: #3182CE; font-size: 16px; margin-right: 8px;"),
                ui.span("Warehouse Activty Monitor", style="font-weight: 800; font-size: 14px; color: #1A202C;"),
                style="display: flex; align-items: center;"
            ),
            ui.span(store_name_label, style="background: #EBF8FF; color: #2B6CB0; font-weight: 800; font-size: 12px; padding: 4px 12px; border-radius: 6px; border: 1px solid #BEE3F8;"),
            style="display: flex; justify-content: space-between; align-items: center; padding-bottom: 12px; margin-bottom: 4px; border-bottom: 2px solid #E2E8F0;"
        ),
        
        # --- Tree List Structure ---
        ui.div(
            # TAB 1: ALL WAITING (Rincian 7 Kategori Berdasarkan QTY)
            clean_tree_row("ALL WAITING", qty_wait_total, now_str, is_header=True),
            clean_tree_row("WAITING RECEIPT", qty_wait_receipt, now_str, is_alt=False),  # 🌟 BARIS BARU
            clean_tree_row("WAITING REFUND", qty_wait_refund, now_str, is_alt=True),
            clean_tree_row("WAITING OFFLINE", qty_wait_offline, now_str, is_alt=False),
            clean_tree_row("WAITING FOR NAMESET", qty_wait_nameset, now_str, is_alt=True),
            clean_tree_row("WAITING FOR CHECKOUT", qty_wait_checkout, now_str, is_alt=False),
            clean_tree_row("WAITING ONLINE", qty_wait_online, now_str, is_alt=True),
            clean_tree_row("DONE ONLINE", qty_done_online, now_str, is_alt=False),

            # TAB 2: TRANSFER ORDER (Berdasarkan Jumlah Baris)
            clean_tree_row("TRANSFER ORDER", count_tf_total, now_str, is_header=True),
            clean_tree_row("OPEN TF IN", count_tf_in, now_str, is_alt=False),
            clean_tree_row("OPEN TF OUT", count_tf_out, now_str, is_alt=True),

            # TAB 3: ALL ADJUSTMENT (Berdasarkan Jumlah Baris)
            clean_tree_row("ALL ADJUSTMENT", count_adj_total, now_str, is_header=True),
            clean_tree_row("OUTSTANDING ADJUSTMENT (NEED APPROVAL)", count_adj_appr, now_str, is_alt=False),
            clean_tree_row("OUTSTANDING ADJUSTMENT (NEED EKSEKUSI)", count_adj_exec, now_str, is_alt=True),

            # TAB 4: OUTSTANDING ITEMS (Berdasarkan QTY)
            clean_tree_row("OUTSTANDING ITEMS", qty_outstd_total, now_str, is_header=True),
            clean_tree_row("KARANTINA AREA", qty_karantina, now_str, is_alt=False),
            clean_tree_row("INBOUND AREA", qty_inb, now_str, is_alt=True),
            clean_tree_row("OUTBOUND AREA", qty_out, now_str, is_alt=False),
            clean_tree_row("PUTAWAY AREA", qty_put, now_str, is_alt=True),
            clean_tree_row("GAGAL QC AREA", qty_qc, now_str, is_alt=False),
            clean_tree_row("REFUND AREA", qty_ref_bin, now_str, is_alt=True),

            style="border-radius: 8px; overflow: hidden; border: 1px solid #CBD5E0; margin-top: 8px;"
        ),
        style="background: #FFFFFF; border-radius: 12px; padding: 16px; margin-bottom: 1.5rem; box-shadow: 0 4px 15px rgba(0,0,0,0.03); border: 1px solid #E2E8F0;"
    )

# ==============================================================================
# VIEW: WAREHOUSE ACTIVITY MONITOR (DENGAN SAP LL01 TREE & 4 TAB BERGESER)
# ==============================================================================
def warehouse_activity_monitor_view(state: AppState):
    
    # 1. BARIS FILTER GLOBAL TUNGGAL (POSISI DI ATAS SEBELUM SUMMARY)
    global_filter_bar = ui.div(
        ui.div(
            ui.div(
                ui.span("Choose branch:", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 2px; display: block;"),
                ui.tags.select(
                    *[ui.tags.option(opt, value=opt, selected=(opt == state.ll01_global_store())) for opt in [
                        "SEMUA", 
                        "JEZ SURABAYA", "JEZ KEDIRI", "JEZ MALANG", 
                        "JEZ JEMBER", "JEZ SIDOARJO", "JEZ SEMARANG",
                        "HUB JAKARTA", "ONLINE HUB SURABAYA", "ONLINE HUB MALANG"
                    ]],
                    id="ll01_global_store",
                    onchange="Shiny.setInputValue('change_ll01_global_store', this.value, {priority: 'event'})",
                    style="padding: 6px 12px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12px; background: white; cursor: pointer; min-width: 180px;"
                ),
                style="display: flex; flex-direction: column;"
            ),
            ui.div(
                ui.span("Start Date:", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 2px; display: block;"),
                ui.tags.input(
                    type="date", 
                    id="ll01_global_tgl_start", 
                    value=state.ll01_global_tgl_start(),
                    onchange="""
                        let s = this.value;
                        let e = document.getElementById('ll01_global_tgl_end').value;
                        if (!s || e) {
                            Shiny.setInputValue('change_ll01_global_dates', {start: s, end: e}, {priority: 'event'});
                        }
                    """, 
                    style="padding: 5px 8px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12px; background: white;"
                ),
                style="display: flex; flex-direction: column;"
            ),
            ui.div(
                ui.span("End Date:", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 2px; display: block;"),
                ui.tags.input(
                    type="date", 
                    id="ll01_global_tgl_end", 
                    value=state.ll01_global_tgl_end(),
                    onchange="""
                        let s = document.getElementById('ll01_global_tgl_start').value;
                        let e = this.value;
                        Shiny.setInputValue('change_ll01_global_dates', {start: s, end: e}, {priority: 'event'});
                    """, 
                    style="padding: 5px 8px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12px; background: white;"
                ),
                style="display: flex; flex-direction: column;"
            ),
            style="display: flex; gap: 15px; align-items: flex-end; flex-wrap: wrap;"
        ),
        ui.div(
            ui.output_ui("ll01_last_sync_ui"),
            ui.tags.button(
                ui.tags.span(
                    ui.tags.i(class_="fa-solid fa-arrows-rotate", style="margin-right: 6px; font-size: 14px;"),
                    "SYNC DATA SPREADSHEET"
                ),
                onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_refresh_ll01_all', Math.random(), {priority: 'event'});",
                style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border: none; padding: 10px 20px; border-radius: 8px; cursor: pointer; font-size: 13px; box-shadow: 0 4px 12px rgba(16, 185, 129, 0.3); white-space: nowrap;"
            ),
            style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap;"
        ),
        style="display: flex; justify-content: space-between; align-items: flex-end; flex-wrap: wrap; gap: 12px; background: #FFFFFF; padding: 1.25rem 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem; width: 100%; box-shadow: 0 2px 8px rgba(0,0,0,0.02);"
    )
    # ==========================================================================
    # TAB 1: ALL WAITING (STAGING TRANSIT) - ACUAN STATUS JEZPRO
    # ==========================================================================
    filtered_items = state.get_filtered_ll01()
    table_rows = []
    for idx, r in enumerate(filtered_items, start=1):
        is_crit = "CRITICAL" in str(r.get("ll01_status", ""))
        status_badge = (
            ui.span("🚨 CRITICAL (>2J)", style="background: #FED7D7; color: #9B2C2C; font-weight: 800; font-size: 11px; padding: 3px 8px; border-radius: 4px;")
            if is_crit else
            ui.span("🟢 NORMAL", style="background: #C6F6D5; color: #22543D; font-weight: 800; font-size: 11px; padding: 3px 8px; border-radius: 4px;")
        )
        
        # 🌟 Acuan Tunggal: Status Jezpro Asli dengan Badge Warna Khusus
        raw_status = str(r.get("waiting_status", r.get("kategori", "-"))).upper()
        if "REFUND" in raw_status:
            badge_jezpro = ui.span("REFUND", style="background: #FED7D7; color: #E53E3E; font-weight: 800; font-size: 11.5px; padding: 3px 10px; border-radius: 4px; border: 1px solid #FEB2B2;")
        elif "DONE" in raw_status and "ONLINE" in raw_status:
            badge_jezpro = ui.span("DONE ONLINE", style="background: #C6F6D5; color: #22543D; font-weight: 800; font-size: 11.5px; padding: 3px 10px; border-radius: 4px; border: 1px solid #9AE6B4;")
        elif "NAMESET" in raw_status:
            badge_jezpro = ui.span(raw_status, style="background: #E9D8FD; color: #6B46C1; font-weight: 800; font-size: 11.5px; padding: 3px 10px; border-radius: 4px;")
        elif "CHECKOUT" in raw_status:
            badge_jezpro = ui.span(raw_status, style="background: #FEEBC8; color: #C05621; font-weight: 800; font-size: 11.5px; padding: 3px 10px; border-radius: 4px;")
        elif "ONLINE" in raw_status:
            badge_jezpro = ui.span(raw_status, style="background: #BEE3F8; color: #2B6CB0; font-weight: 800; font-size: 11.5px; padding: 3px 10px; border-radius: 4px;")
        else:
            badge_jezpro = ui.span(raw_status, style="background: #EDF2F7; color: #4A5568; font-weight: 800; font-size: 11.5px; padding: 3px 10px; border-radius: 4px;")

        clean_art = clean_jezpro_card_text(r.get("article_name", "-"))

        table_rows.append(ui.tags.tr(
            ui.tags.td(str(idx), style="text-align: center; font-weight: bold;"),
            ui.tags.td(status_badge, style="text-align: center;"),
            ui.tags.td(badge_jezpro, style="text-align: center;"),   # 🌟 Acuan utama menggantikan 2 kolom lama
            ui.tags.td(clean_art, style="font-weight: 700; color: #1A202C; max-width: 340px; white-space: normal;"),
            ui.tags.td(str(r.get("qty", 1)), style="text-align: center; font-weight: 800;"),
            ui.tags.td(ui.tags.code(str(r.get("bin_target", "-")), style="font-weight: bold; color: #2B6CB0;")),
            ui.tags.td(str(r.get("pic_name", "-")), style="color: #4A5568;"),
            ui.tags.td(str(r.get("waktu_scan_str", r.get("scanned_at", "-"))), style="font-size: 11.5px;"),
            ui.tags.td(str(r.get("durasi_aging", "-")), style=f"font-weight: 800; text-align: center; color: {'#E53E3E' if is_crit else '#2F855A'};")
        ))

    # 🌟 Header Baru: Kolom "KATEGORI" yang redundant resmi dihilangkan
    headers_stg = ["NO", "STATUS LL01", "STATUS JEZPRO", "NAMA ARTIKEL", "QTY", "BIN TUJUAN", "PIC SCAN", "WAKTU SCAN", "AGING"]
    th_stg = [ui.tags.th(h, style="text-align: center;" if h in ["NO", "STATUS LL01", "STATUS JEZPRO", "QTY", "AGING"] else "") for h in headers_stg]
    tab1_staging = ui.div(
        ui.div(
            dark_metric_box("📦 TOTAL WAITING STAGING", f"{state.ll01_metric_total_antrean():,} PCS", "#3182CE"),
            dark_metric_box("📥 MASUK RAK (PUTAWAY)", f"{state.ll01_metric_masuk_rak():,} PCS", "#C5A059"),
            dark_metric_box("🔄 REFUND STAGING", f"{state.ll01_metric_refund():,} PCS", "#D69E2E"),
            dark_metric_box("🚨 CRITICAL STUCK (>2 JAM)", f"{state.ll01_metric_critical():,} PCS", "#E53E3E"),
            style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
        ),
        ui.div(
            ui.tags.table(
                ui.tags.thead(ui.tags.tr(*th_stg)),
                ui.tags.tbody(*table_rows) if table_rows else ui.tags.tr(
                    ui.tags.td("Tidak ada antrean barang tertahan di staging.", colspan=10, style="text-align: center; color: #718096; padding: 2rem; font-style: italic;")
                ),
                class_="custom-clean-table", style="width: 100%;"
            ),
            style="background: white; border-radius: 12px; border: 1px solid #E2E8F0; padding: 1rem; overflow-x: auto;"
        ),
        style="padding: 1rem 0;"
    )

    # ==========================================================================
    # TAB 2: TRANSFER ORDER (METRIK DIKEMBALIKAN KE AWAL + STATUS SUPABASE)
    # ==========================================================================
    tf_headers = state.get_filtered_tf_headers()
    tf_rows = []
    
    for idx_tf, tf in enumerate(tf_headers, start=1):
        st = str(tf.get("stf_status", "DRAFT")).upper()
        code = tf.get("stf_code", "")
        start_st = str(tf.get("start_store", "")).upper()
        end_st = str(tf.get("end_store", "")).upper()
        aging = float(tf.get("aging_hours") or 0)
        is_crit = aging >= 24.0
        q_send = safe_int(tf.get("qty_send", 0))

        # Badge Status dari Supabase (stf_status)
        if "PROGRESS" in st or "IN PROGRESS" in st:
            status_badge = ui.span("IN PROGRESS", style="background: #FEFCBF; color: #744210; font-weight: 800; font-size: 11px; padding: 3px 8px; border-radius: 4px;")
        elif "DONE" in st or "FINISH" in st:
            status_badge = ui.span("DONE", style="background: #C6F6D5; color: #22543D; font-weight: 800; font-size: 11px; padding: 3px 8px; border-radius: 4px;")
        else:
            status_badge = ui.span(st if st else "DRAFT", style="background: #EDF2F7; color: #4A5568; font-weight: 800; font-size: 11px; padding: 3px 8px; border-radius: 4px;")

        btn_detail = ui.tags.button(
            ui.tags.i(class_="fa-solid fa-list-check", style="margin-right: 4px;"), "Lihat Item",
            onclick=f"Shiny.setInputValue('btn_open_tf_items_modal', '{code}', {{priority: 'event'}})",
            style="background: #3182CE; color: white; border: none; padding: 6px 12px; border-radius: 6px; font-weight: 700; font-size: 11px; cursor: pointer;"
        )

        tf_rows.append(ui.tags.tr(
            ui.tags.td(str(idx_tf), style="text-align: center; font-weight: bold;"),
            ui.tags.td(status_badge, style="text-align: center;"),
            ui.tags.td(ui.tags.b(code, style="color: #2D3748;")),
            ui.tags.td(f"{start_st} ➔ {end_st}", style="font-weight: 600;"),
            ui.tags.td(str(tf.get("u_name", tf.get("user_name", "-")))),
            ui.tags.td(f"{q_send:,} Pcs", style="text-align: right; font-weight: 800; color: #E50914;"),
            ui.tags.td(str(tf.get("stf_created", "-"))[:16]),
            ui.tags.td(f"{aging} Jam ({round(aging/24, 1)} Hari)", style=f"font-weight: 800; text-align: center; color: {'#E53E3E' if is_crit else '#2F855A'};"),
            ui.tags.td(btn_detail, style="text-align: center;")
        ))

    headers_tf = ["NO", "STATUS SUPABASE", "NOMOR TF", "RUTE TRANSFER", "USER PEMBUAT", "QTY KIRIM", "TANGGAL DIBUAT", "AGING TERTAHAN", "RINCIAN BARANG"]
    th_tf = [ui.tags.th(h, style="text-align: center;" if h in ["NO", "STATUS SUPABASE", "QTY KIRIM", "AGING TERTAHAN", "RINCIAN BARANG"] else "") for h in headers_tf]

    tab2_transfer = ui.div(
        ui.div(
            dark_metric_box("🚚 TOTAL DOKUMEN OPEN TF", f"{len(tf_headers):,} DOK", "#3182CE"),
            dark_metric_box("📦 TOTAL QTY KIRIM OPEN", f"{sum([safe_int(x.get('qty_send', 0)) for x in tf_headers]):,} PCS", "#10B981"),
            dark_metric_box("🚨 STUCK (>24 JAM)", f"{sum([1 for x in tf_headers if float(x.get('aging_hours') or 0) >= 24.0]):,} DOK", "#E53E3E"),
            style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
        ),
        ui.div(
            ui.tags.table(
                ui.tags.thead(ui.tags.tr(*th_tf)),
                ui.tags.tbody(*tf_rows) if tf_rows else ui.tags.tr(
                    ui.tags.td("Tidak ada data transfer order sesuai filter.", colspan=9, style="text-align: center; color: #718096; padding: 2rem; font-style: italic;")
                ),
                class_="custom-clean-table", style="width: 100%;"
            ),
            style="background: white; border-radius: 12px; border: 1px solid #E2E8F0; padding: 1rem; overflow-x: auto;"
        ),
        style="padding: 1rem 0;"
    )

    # ==========================================================================
    # TAB 3: ALL ADJUSTMENT (MULTIPLE & SINGLE ADJUSTMENT DIGABUNG)
    # ==========================================================================
    ma_headers = state.get_filtered_ma_data()
    ma_rows = []
    for idx_ma, ma in enumerate(ma_headers, start=1):
        ma_id = ma.get("ma_id", "")
        aging = float(ma.get("aging_hours") or 0)
        is_crit = aging >= 24.0

        badge_ma = ui.span("MENGGANTUNG", style="background: #FEFCBF; color: #744210; font-weight: 800; font-size: 11px; padding: 3px 8px; border-radius: 4px;")
        btn_detail = ui.tags.button(
            ui.tags.i(class_="fa-solid fa-list-check", style="margin-right: 4px;"), "Lihat Item",
            onclick=f"Shiny.setInputValue('btn_open_ma_items_modal', '{ma_id}', {{priority: 'event'}})",
            style="background: #3182CE; color: white; border: none; padding: 6px 12px; border-radius: 6px; font-weight: 700; font-size: 11px; cursor: pointer;"
        )

        ma_rows.append(ui.tags.tr(
            ui.tags.td(str(idx_ma), style="text-align: center; font-weight: bold;"),
            ui.tags.td(badge_ma, style="text-align: center;"),
            ui.tags.td(ui.tags.b(str(ma.get("ma_code", f"MADJ-{ma_id}")), style="color: #2D3748;")),
            ui.tags.td(str(ma.get("store_name", "-")), style="font-weight: 600;"),
            ui.tags.td(str(ma.get("u_name", "-"))),
            ui.tags.td(str(ma.get("approve", "-")), style="font-size: 11.5px; max-width: 200px; white-space: normal;"),
            ui.tags.td(str(ma.get("note", "-"))),
            ui.tags.td(str(ma.get("created_at", "-"))[:16]),
            ui.tags.td(f"{aging} Jam", style=f"font-weight: 800; text-align: center; color: {'#E53E3E' if is_crit else '#2F855A'};"),
            ui.tags.td(btn_detail, style="text-align: center;")
        ))

    headers_ma = ["NO", "STATUS", "KODE MADJ", "STORE", "DIBUAT OLEH", "APPROVAL", "NOTE", "TANGGAL", "AGING", "RINCIAN"]
    th_ma = [ui.tags.th(h, style="text-align: center;" if h in ["NO", "STATUS", "AGING", "RINCIAN"] else "") for h in headers_ma]

    # Single Adjustment Rows
    sa_headers = state.get_filtered_single_adj_data()
    sa_rows = []
    for idx_sa, sa in enumerate(sa_headers, start=1):
        q_adj = safe_int(sa.get("adjust_qty", 0))
        col_q = "#10B981" if q_adj > 0 else "#E53E3E"
        status_sa = str(sa.get("status", "PENDING")).upper()
        
        sa_rows.append(ui.tags.tr(
            ui.tags.td(str(idx_sa), style="text-align: center; font-weight: bold;"),
            ui.tags.td(ui.tags.b(str(sa.get("ba_code", "-")), style="color: #2D3748;")),
            ui.tags.td(str(sa.get("store_name", "-")), style="font-weight: 600;"),
            ui.tags.td(ui.tags.code(str(sa.get("bin_code", "-")), style="color: #2B6CB0;")),
            ui.tags.td(str(sa.get("barcode_sku", "-")), style="font-weight: 700;"),
            ui.tags.td(str(sa.get("article_name", "-")), style="max-width: 220px; white-space: normal;"),
            ui.tags.td(f"{q_adj:+d} Pcs", style=f"text-align: right; font-weight: 800; color: {col_q};"),
            ui.tags.td(status_sa, style="text-align: center; font-weight: 700;"),
            ui.tags.td(str(sa.get("note", "-"))),
            ui.tags.td(str(sa.get("updated_at", "-"))[:16])
        ))

    headers_sa = ["NO", "KODE BA", "STORE", "BIN", "SKU", "NAMA ARTIKEL", "QTY ADJ", "STATUS", "NOTE", "TANGGAL"]
    th_sa = [ui.tags.th(h, style="text-align: center;" if h in ["NO", "QTY ADJ", "STATUS"] else "") for h in headers_sa]

    tab3_adjustment = ui.div(
        ui.div(
            dark_metric_box("⚖️ MADJ MENGGANTUNG", f"{len(ma_headers):,} DOK", "#3182CE"),
            dark_metric_box("📋 SINGLE ADJUSTMENT", f"{len(sa_headers):,} DOK", "#C5A059"),
            dark_metric_box("🚨 MADJ STUCK (>24 JAM)", f"{sum([1 for x in ma_headers if float(x.get('aging_hours') or 0) >= 24.0]):,} DOK", "#E53E3E"),
            style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
        ),
        ui.h5("1. Multiple Adjustments (MADJ)", style="font-weight: 800; color: #1A202C; margin: 1rem 0 0.5rem 0; font-size: 14px;"),
        ui.div(
            ui.tags.table(
                ui.tags.thead(ui.tags.tr(*th_ma)),
                ui.tags.tbody(*ma_rows) if ma_rows else ui.tags.tr(
                    ui.tags.td("Tidak ada Multiple Adjustment sesuai filter.", colspan=10, style="text-align: center; color: #718096; padding: 1.5rem; font-style: italic;")
                ),
                class_="custom-clean-table", style="width: 100%;"
            ),
            style="background: white; border-radius: 10px; border: 1px solid #E2E8F0; padding: 1rem; overflow-x: auto; margin-bottom: 1.5rem;"
        ),
        ui.h5("2. Single Adjustments (ADJ)", style="font-weight: 800; color: #1A202C; margin: 1rem 0 0.5rem 0; font-size: 14px;"),
        ui.div(
            ui.tags.table(
                ui.tags.thead(ui.tags.tr(*th_sa)),
                ui.tags.tbody(*sa_rows) if sa_rows else ui.tags.tr(
                    ui.tags.td("Tidak ada Single Adjustment sesuai filter.", colspan=10, style="text-align: center; color: #718096; padding: 1.5rem; font-style: italic;")
                ),
                class_="custom-clean-table", style="width: 100%;"
            ),
            style="background: white; border-radius: 10px; border: 1px solid #E2E8F0; padding: 1rem; overflow-x: auto;"
        ),
        style="padding: 1rem 0;"
    )

    # ==========================================================================
    # TAB 4: OUTSTANDING ITEMS (BUFFER & TRANSIT STOCK)
    # ==========================================================================
    special_items = state.get_filtered_ll01_special_stock()
    stk_rows = []
    for idx_stk, it in enumerate(special_items, start=1):
        tipe = str(it.get("tipe_bin", "-"))
        if "KARANTINA" in tipe: badge_color = "#E53E3E"; badge_bg = "#FED7D7"
        elif "INBOUND" in tipe: badge_color = "#22543D"; badge_bg = "#C6F6D5"
        elif "PUTAWAY" in tipe: badge_color = "#2B6CB0"; badge_bg = "#EBF8FF"
        elif "GAGAL QC" in tipe: badge_color = "#C05621"; badge_bg = "#FEEBC8" # 🌟 Badge QC
        elif "REFUND" in tipe: badge_color = "#97266D"; badge_bg = "#FED7E2"   # 🌟 Badge Refund
        else: badge_color = "#744210"; badge_bg = "#FEFCBF"

        badge_tipe = ui.span(tipe, style=f"background: {badge_bg}; color: {badge_color}; font-weight: 800; font-size: 11px; padding: 3px 8px; border-radius: 4px;")

        stk_rows.append(ui.tags.tr(
            ui.tags.td(str(idx_stk), style="text-align: center; font-weight: bold;"),
            ui.tags.td(ui.tags.b(str(it.get("branch", "-"))), style="color: #2D3748; font-size: 12px;"),
            ui.tags.td(badge_tipe, style="text-align: center;"),
            ui.tags.td(ui.tags.code(str(it.get("bin", "-")), style="font-weight: bold; color: #2B6CB0;")),
            ui.tags.td(str(it.get("sku", "-")), style="font-weight: 700; color: #1A202C;"),
            ui.tags.td(str(it.get("item_name", "-")), style="max-width: 280px; white-space: normal; font-size: 12px;"),
            ui.tags.td(str(it.get("brand", "-")), style="font-size: 12px;"),
            ui.tags.td(str(it.get("variant", "-")), style="text-align: center; font-size: 12px;"),
            ui.tags.td(f"{it.get('qty', 0):,} Pcs", style="text-align: right; font-weight: 800; color: #E50914;")
        ))

    headers_stk = ["NO", "CABANG / STORE", "TIPE", "BIN LOKASI", "SKU", "NAMA ARTIKEL", "BRAND", "SIZE / VAR", "QTY SYSTEM"]
    th_stk = [ui.tags.th(h, style="text-align: center;" if h in ["NO", "TIPE", "SIZE / VAR", "QTY SYSTEM"] else "") for h in headers_stk]

    tab4_transit_stock = ui.div(
        ui.div(
            dark_metric_box("TOTAL QTY OUTSTANDING", f"{sum([safe_int(x.get('qty', 0)) for x in special_items]):,} PCS", "#3182CE"),
            dark_metric_box("KARANTINA", f"{sum([safe_int(x.get('qty', 0)) for x in special_items if 'KARANTINA' in str(x.get('tipe_bin', ''))]):,} PCS", "#E53E3E"),
            dark_metric_box("INBOUND", f"{sum([safe_int(x.get('qty', 0)) for x in special_items if 'INBOUND' in str(x.get('tipe_bin', ''))]):,} PCS", "#10B981"),
            dark_metric_box("PUTAWAY", f"{sum([safe_int(x.get('qty', 0)) for x in special_items if 'PUTAWAY' in str(x.get('tipe_bin', ''))]):,} PCS", "#38BDF8"),
            # 🌟 KOTAK METRIK BARU DI ATAS TABEL
            dark_metric_box("GAGAL QC", f"{sum([safe_int(x.get('qty', 0)) for x in special_items if 'QC' in str(x.get('tipe_bin', ''))]):,} PCS", "#DD6B20"),
            dark_metric_box("REFUND BIN", f"{sum([safe_int(x.get('qty', 0)) for x in special_items if 'REFUND' in str(x.get('tipe_bin', ''))]):,} PCS", "#D53F8C"),
            style="display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
        ),
        ui.div(
            ui.tags.table(
                ui.tags.thead(ui.tags.tr(*th_stk)),
                ui.tags.tbody(*stk_rows) if stk_rows else ui.tags.tr(
                    ui.tags.td("Tidak ada data outstanding items sesuai filter.", colspan=9, style="text-align: center; color: #718096; padding: 2rem; font-style: italic;")
                ),
                class_="custom-clean-table", style="width: 100%;"
            ),
            style="background: white; border-radius: 12px; border: 1px solid #E2E8F0; padding: 1rem; overflow-x: auto;"
        ),
        style="padding: 1rem 0;"
    )

    # ==========================================================================
    # RETURN UTAMA (Di bagian paling bawah fungsi warehouse_activity_monitor_view)
    # ==========================================================================
    return ui.div(
        global_filter_bar,
        render_sap_ll01_summary_tree(state),
        ui.navset_card_tab(
            ui.nav_panel("1. ALL WAITING", tab1_staging),
            ui.nav_panel("2. TRANSFER ORDER", tab2_transfer),
            ui.nav_panel("3. ALL ADJUSTMENT", tab3_adjustment),
            ui.nav_panel("4. OUTSTANDING ITEMS", tab4_transit_stock)
        ),
        style="width: 100%; padding: 1rem;"
    )

# ==============================================================================
# VIEW: WAREHOUSE COMPLIANCE AUDIT (WH-AUD-001) - TAMPILAN PERSIS SEPERTI FOTO
# ==============================================================================
def compliance_audit_view(state: AppState):
    # --- TAB 1: DATA AUDIT ---
    tab1_eng = ui.div(
        ui.h4("📋 Data Pelaksanaan Audit Kepatuhan Gudang (WH-AUD-001)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 1rem;"),
        ui.div(
            ui.div(ui.span("🏢 Perusahaan:", style="font-size: 12px; font-weight: 800;"), ui.tags.input(id="comp_company", type="text", value="PT ZONA KARYA NUSANTARA", class_="form-control"), style="flex: 1; min-width: 220px;"),
            ui.div(
                ui.span("🏬 Cabang / Toko / DC:", style="font-size: 12px; font-weight: 800;"),
                ui.tags.select(
                    *[ui.tags.option(c, value=c) for c in ["Surabaya", "Malang", "Sidoarjo", "Kediri", "Jember", "Semarang", "Hub Jakarta"]],
                    id="comp_branch", class_="form-control"
                ), style="flex: 1; min-width: 180px;"
            ),
            ui.div(ui.span("📍 Alamat / Area Gudang:", style="font-size: 12px; font-weight: 800;"), ui.tags.input(id="comp_address", type="text", value="Gudang Pusat Logistik Surabaya", class_="form-control"), style="flex: 2; min-width: 260px;"),
            style="display: flex; gap: 1rem; flex-wrap: wrap; margin-bottom: 1rem;"
        ),
        ui.div(
            ui.div(ui.span("👤 Auditor Utama:", style="font-size: 12px; font-weight: 800;"), ui.tags.input(id="comp_lead", type="text", placeholder="Nama Auditor Utama...", class_="form-control"), style="flex: 1; min-width: 200px;"),
            ui.div(ui.span("👤 Auditee / Kepala Gudang:", style="font-size: 12px; font-weight: 800;"), ui.tags.input(id="comp_auditee", type="text", placeholder="Nama Kepala Gudang...", class_="form-control"), style="flex: 1; min-width: 200px;"),
            ui.div(ui.span("📅 Tanggal Audit:", style="font-size: 12px; font-weight: 800;"), ui.tags.input(id="comp_date", type="date", value=datetime.now().strftime("%Y-%m-%d"), class_="form-control"), style="flex: 1; min-width: 160px;"),
            style="display: flex; gap: 1rem; flex-wrap: wrap; margin-bottom: 1rem;"
        ),
        ui.div(
            ui.div(
                ui.span("🔍 Jenis Audit:", style="font-size: 12px; font-weight: 800;"),
                ui.tags.select(
                    ui.tags.option("Internal", value="Internal"),
                    ui.tags.option("Eksternal", value="Eksternal"),
                    ui.tags.option("Pengawasan", value="Pengawasan"),
                    ui.tags.option("Tindak Lanjut", value="Tindak Lanjut"),
                    id="comp_type", class_="form-control"
                ), style="flex: 1; min-width: 160px;"
            ),
            ui.div(
                ui.span("🌐 Lingkup Audit:", style="font-size: 12px; font-weight: 800;"),
                ui.tags.select(
                    ui.tags.option("Gudang Pusat (DC)", value="Gudang Pusat (DC)"),
                    ui.tags.option("Stockroom Toko", value="Stockroom Toko"),
                    ui.tags.option("Gudang Online / E-commerce", value="Gudang Online / E-commerce"),
                    ui.tags.option("Gabungan (DC + Toko + Online)", value="Gabungan (DC + Toko + Online)"),
                    id="comp_scope", class_="form-control"
                ), style="flex: 1; min-width: 220px;"
            ),
            ui.div(ui.span("📄 No. Dokumen / Ref:", style="font-size: 12px; font-weight: 800;"), ui.tags.input(id="comp_doc_no", type="text", value="WH-AUD-001", class_="form-control"), style="flex: 1; min-width: 160px;"),
            ui.div(ui.span("⛅ Periode Trading / Musim:", style="font-size: 12px; font-weight: 800;"), ui.tags.input(id="comp_trading", type="text", value="Reguler", class_="form-control"), style="flex: 1; min-width: 160px;"),
            style="display: flex; gap: 1rem; flex-wrap: wrap;"
        ),
        style="padding: 1rem 0;"
    )

    # --- TAB 2: CHECKLIST (TAMPILAN DIJAMIN SAMA PERSIS SEPERTI FOTO) ---
    tab2_checklist = ui.div(
        ui.div(
            ui.div(
                ui.h4("📝 Pengisian Formulir Kepatuhan Gudang (27 Butir)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 4px 0;"),
                ui.p("Pilih status kepatuhan (Sesuai 100%, NC Minor 50%, NC Mayor 0%, atau N/A). Skor & total poin akan terkalkulasi secara otomatis.", style="color: #718096; font-size: 12px; margin: 0;"),
            ),
            ui.div(
                ui.download_button(
                    "btn_dl_comp_excel",
                    ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px;"), "DOWNLOAD EXCEL WH-AUD-001"),
                    style="background: #10B981; color: white; border: none; padding: 8px 14px; border-radius: 6px; font-weight: 800; font-size: 12px; cursor: pointer;"
                ),
                ui.tags.button(
                    ui.tags.i(class_="fa-solid fa-rotate-left", style="margin-right: 4px;"), "Reset Standar",
                    onclick="Shiny.setInputValue('btn_reset_comp_checklist', Math.random(), {priority: 'event'})",
                    style="background: #EDF2F7; color: #4A5568; border: 1.5px solid #CBD5E0; padding: 7px 12px; border-radius: 6px; font-weight: 700; font-size: 12px; cursor: pointer; margin-left: 6px;"
                ),
                style="display: flex; align-items: center;"
            ),
            style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem; flex-wrap: wrap; gap: 8px;"
        ),
        # 👇 Tabel persis foto di-render melalui output_ui ini agar tab terkunci dan tidak reload
        ui.output_ui("comp_checklist_container_ui"),
        ui.tags.details(
            ui.tags.summary("📥 Impor File Excel yang Sudah Diisi"),
            ui.div(
                ui.input_file("upload_filled_comp_excel", None, accept=[".xlsx", ".xls"], button_label="Pilih File Excel", placeholder="Upload file Excel WH-AUD-001..."),
                ui.tags.button(
                    "Sinkronkan Nilai ke Web",
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_import_comp_excel', Math.random(), {priority: 'event'})",
                    class_="btn-red-gradient", style="padding: 6px 14px; font-size: 12px; margin-top: 6px;"
                ),
                style="padding: 10px 0;"
            ),
            style="background: #F8FAFC; border: 1px dashed #CBD5E0; border-radius: 8px; padding: 8px 12px; margin-top: 1rem;"
        ),
        style="padding: 0.5rem 0;"
    )

    # --- TAB 3: LOG TEMUAN & CAPA ---
    tab3_capa = ui.div(
        ui.h4("🔍 Log Temuan & Corrective and Preventive Action (CAPA)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.5rem;"),
        ui.p("Catat setiap ketidaksesuaian (NC Mayor, NC Minor, atau Observasi) lengkap dengan batas waktu dan penanggung jawab.", style="color: #718096; font-size: 13px; margin-bottom: 1rem;"),
        ui.div(
            ui.div(
                ui.div(
                    ui.span("Butir Audit Terkait:", style="font-weight: 700; font-size: 12px;"),
                    ui.tags.select(*[ui.tags.option(f"{x['id']} - {x['kriteria'][:40]}...", value=x['id']) for x in state.COMPLIANCE_DEFAULT_ITEMS], id="capa_id_audit", class_="form-control"),
                    style="flex: 1; min-width: 200px;"
                ),
                ui.div(ui.span("Uraian Temuan / Bukti:", style="font-weight: 700; font-size: 12px;"), ui.tags.input(id="capa_uraian", type="text", placeholder="Jelaskan temuan...", class_="form-control"), style="flex: 2; min-width: 250px;"),
                ui.div(
                    ui.span("Tingkat:", style="font-weight: 700; font-size: 12px;"),
                    ui.tags.select(ui.tags.option("NC Minor", value="NC Minor"), ui.tags.option("NC Mayor", value="NC Mayor"), ui.tags.option("Observasi", value="Observasi"), id="capa_tingkat", class_="form-control"),
                    style="width: 140px;"
                ),
                style="display: flex; gap: 1rem; flex-wrap: wrap; margin-bottom: 0.75rem;"
            ),
            ui.div(
                ui.div(ui.span("Akar Masalah:", style="font-weight: 700; font-size: 12px;"), ui.tags.input(id="capa_akar", type="text", placeholder="Penyebab akar masalah...", class_="form-control"), style="flex: 1.5; min-width: 200px;"),
                ui.div(ui.span("Tindakan Korektif & Preventif:", style="font-weight: 700; font-size: 12px;"), ui.tags.input(id="capa_tindakan", type="text", placeholder="Solusi pencegahan...", class_="form-control"), style="flex: 1.5; min-width: 200px;"),
                ui.div(ui.span("PIC:", style="font-weight: 700; font-size: 12px;"), ui.tags.input(id="capa_pic", type="text", placeholder="Nama PIC...", class_="form-control"), style="width: 140px;"),
                ui.div(ui.span("Batas Waktu:", style="font-weight: 700; font-size: 12px;"), ui.tags.input(id="capa_due", type="date", value=datetime.now().strftime("%Y-%m-%d"), class_="form-control"), style="width: 150px;"),
                ui.div(
                    ui.tags.button(
                        ui.tags.i(class_="fa-solid fa-plus", style="margin-right: 4px;"), "Tambah CAPA",
                        onclick="""
                            let id_a = document.getElementById('capa_id_audit').value;
                            let ur = document.getElementById('capa_uraian').value;
                            let tk = document.getElementById('capa_tingkat').value;
                            let ak = document.getElementById('capa_akar').value;
                            let td = document.getElementById('capa_tindakan').value;
                            let pc = document.getElementById('capa_pic').value;
                            let due = document.getElementById('capa_due').value;
                            if(!ur.trim()) { alert('Uraian temuan wajib diisi!'); return; }
                            Shiny.setInputValue('btn_add_comp_capa', {id_audit: id_a, uraian: ur, tingkat: tk, akar: ak, tindakan: td, pic: pc, due: due}, {priority: 'event'});
                            document.getElementById('capa_uraian').value = '';
                            document.getElementById('capa_akar').value = '';
                            document.getElementById('capa_tindakan').value = '';
                        """,
                        style="background: #E50914; color: white; border: none; padding: 8px 16px; border-radius: 6px; font-weight: 800; font-size: 12px; cursor: pointer; height: 38px; margin-top: 18px;"
                    )
                ),
                style="display: flex; gap: 0.75rem; flex-wrap: wrap; align-items: flex-start;"
            ),
            style="background: #F8FAFC; border: 1.5px solid #E2E8F0; padding: 1.25rem; border-radius: 10px; margin-bottom: 1.25rem;"
        ),
        ui.output_ui("comp_capa_table_ui"),
        style="padding: 0.5rem 0;"
    )

    # --- TAB 4: SIGN-OFF & SUMMARY SKOR ---
    tab4_sign = ui.div(
        ui.h4("✍️ Hasil Audit & Tanda Tangan Pengesahan (Sign-Off)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.5rem;"),
        ui.output_ui("comp_scorecard_ui"),
        ui.div(
            # Kotak TTD 1: Auditor Utama
            ui.div(
                ui.strong("1. Auditor Utama", style="font-size: 13px; color: #1A202C; display: block; margin-bottom: 6px;"),
                ui.tags.canvas(
                    id="canvas_sign_comp_auditor", 
                    width="320", 
                    height="120", 
                    style="border: 1.5px dashed #CBD5E0; border-radius: 6px; background: #FFFFFF; width: 100%; height: 120px; cursor: crosshair; display: block; touch-action: none;"
                ),
                ui.tags.button("Bersihkan TTD", type="button", onclick="window.clearCompSign('canvas_sign_comp_auditor')", style="background: #EDF2F7; border: 1px solid #CBD5E0; font-size: 11px; padding: 4px 10px; border-radius: 4px; margin-top: 6px; cursor: pointer; font-weight: bold;"),
                style="flex: 1; min-width: 260px; background: #F8FAFC; padding: 1rem; border-radius: 8px; border: 1px solid #E2E8F0;"
            ),
            # Kotak TTD 2: Auditee / Kepala Gudang
            ui.div(
                ui.strong("2. Auditee / Kepala Gudang", style="font-size: 13px; color: #1A202C; display: block; margin-bottom: 6px;"),
                ui.tags.canvas(
                    id="canvas_sign_comp_auditee", 
                    width="320", 
                    height="120", 
                    style="border: 1.5px dashed #CBD5E0; border-radius: 6px; background: #FFFFFF; width: 100%; height: 120px; cursor: crosshair; display: block; touch-action: none;"
                ),
                ui.tags.button("Bersihkan TTD", type="button", onclick="window.clearCompSign('canvas_sign_comp_auditee')", style="background: #EDF2F7; border: 1px solid #CBD5E0; font-size: 11px; padding: 4px 10px; border-radius: 4px; margin-top: 6px; cursor: pointer; font-weight: bold;"),
                style="flex: 1; min-width: 260px; background: #F8FAFC; padding: 1rem; border-radius: 8px; border: 1px solid #E2E8F0;"
            ),
            style="display: flex; gap: 1rem; flex-wrap: wrap; margin-bottom: 1.5rem;"
        ),
        ui.div(
            ui.tags.button(
                ui.tags.span(ui.tags.i(class_="fa-solid fa-floppy-disk", style="margin-right: 8px; font-size: 15px;"), "SIMPAN LAPORAN AUDIT KEPATUHAN KE SUPABASE"),
                onclick="""
                    let getCanvasData = function(id) {
                        let c = document.getElementById(id);
                        if (!c) return '';
                        // Cek apakah canvas kosong atau sudah ada goresan
                        let blank = document.createElement('canvas');
                        blank.width = c.width;
                        blank.height = c.height;
                        if (c.toDataURL() === blank.toDataURL()) return '';
                        return c.toDataURL();
                    };

                    let meta = {
                        company: document.getElementById('comp_company') ? document.getElementById('comp_company').value : '',
                        branch: document.getElementById('comp_branch') ? document.getElementById('comp_branch').value : 'Surabaya',
                        address: document.getElementById('comp_address') ? document.getElementById('comp_address').value : '',
                        lead: document.getElementById('comp_lead') ? document.getElementById('comp_lead').value : '',
                        auditee: document.getElementById('comp_auditee') ? document.getElementById('comp_auditee').value : '',
                        date: document.getElementById('comp_date') ? document.getElementById('comp_date').value : '',
                        type: document.getElementById('comp_type') ? document.getElementById('comp_type').value : 'Internal',
                        scope: document.getElementById('comp_scope') ? document.getElementById('comp_scope').value : 'Gudang Pusat (DC)',
                        doc_no: document.getElementById('comp_doc_no') ? document.getElementById('comp_doc_no').value : 'WH-AUD-001',
                        trading_period: document.getElementById('comp_trading') ? document.getElementById('comp_trading').value : 'Reguler',
                        sign_auditor_img: getCanvasData('canvas_sign_comp_auditor'),
                        sign_auditee_img: getCanvasData('canvas_sign_comp_auditee')
                    };

                    if (window.showGlobalSpinner) window.showGlobalSpinner();
                    Shiny.setInputValue('btn_save_comp_audit_supabase', meta, {priority: 'event'});
                """,
                class_="btn-red-gradient", 
                style="padding: 12px 24px; font-size: 14px; font-weight: 800; border-radius: 8px;"
            ),
            style="display: flex; justify-content: flex-end; width: 100%;"
        ),
        # Skrip TTD Super Responsif & Bebas Macet
        ui.tags.script("""
            window.clearCompSign = function(id) {
                let canvas = document.getElementById(id);
                if (canvas) {
                    let ctx = canvas.getContext('2d');
                    ctx.clearRect(0, 0, canvas.width, canvas.height);
                }
            };

            function setupComplianceCanvas(canvasId) {
                let canvas = document.getElementById(canvasId);
                if (!canvas || canvas.dataset.ready === "true") return;
                canvas.dataset.ready = "true";

                // Sinkronkan resolusi canvas dengan CSS width
                let rect = canvas.getBoundingClientRect();
                if (rect.width > 0) {
                    canvas.width = rect.width;
                    canvas.height = 120;
                }

                let ctx = canvas.getContext('2d');
                ctx.lineWidth = 2.5;
                ctx.lineCap = 'round';
                ctx.lineJoin = 'round';
                ctx.strokeStyle = '#000000';

                let drawing = false;

                function getCoords(e) {
                    let box = canvas.getBoundingClientRect();
                    let clientX = e.clientX;
                    let clientY = e.clientY;
                    if (e.touches && e.touches.length > 0) {
                        clientX = e.touches[0].clientX;
                        clientY = e.touches[0].clientY;
                    }
                    return {
                        x: clientX - box.left,
                        y: clientY - box.top
                    };
                }

                function startDraw(e) {
                    drawing = true;
                    let pos = getCoords(e);
                    ctx.beginPath();
                    ctx.moveTo(pos.x, pos.y);
                }

                function moveDraw(e) {
                    if (!drawing) return;
                    let pos = getCoords(e);
                    ctx.lineTo(pos.x, pos.y);
                    ctx.stroke();
                }

                function stopDraw() {
                    drawing = false;
                }

                // Mouse events
                canvas.addEventListener('mousedown', startDraw);
                canvas.addEventListener('mousemove', moveDraw);
                window.addEventListener('mouseup', stopDraw);

                // Touch events (layar sentuh / iPad / HP)
                canvas.addEventListener('touchstart', function(e) { e.preventDefault(); startDraw(e); }, { passive: false });
                canvas.addEventListener('touchmove', function(e) { e.preventDefault(); moveDraw(e); }, { passive: false });
                window.addEventListener('touchend', stopDraw);
            }

            function initAllCompCanvases() {
                setupComplianceCanvas('canvas_sign_comp_auditor');
                setupComplianceCanvas('canvas_sign_comp_auditee');
            }

            // Inisialisasi berkala & saat tab diklik
            setTimeout(initAllCompCanvases, 400);
            setTimeout(initAllCompCanvases, 1000);
            document.addEventListener('click', function(e) {
                if (e.target && e.target.innerText && e.target.innerText.includes('SIGN-OFF')) {
                    setTimeout(initAllCompCanvases, 150);
                }
            });
        """),
        style="padding: 0.5rem 0;"
    )

    # --- TAB 5: HISTORY ---
    tab5_history = ui.div(
        ui.output_ui("comp_history_cards_ui"),
        style="padding: 0.5rem 0;"
    )

    return ui.div(
        ui.div(
            ui.navset_card_tab(
                ui.nav_panel("📋 1. DATA AUDIT", tab1_eng),
                ui.nav_panel("📑 2. CHECKLIST KEPATUHAN", tab2_checklist),
                ui.nav_panel("🔍 3. LOG TEMUAN & CAPA", tab3_capa),
                ui.nav_panel("✍️ 4. SIGN-OFF & SKOR", tab4_sign),
                ui.nav_panel("📂 5. RIWAYAT & ARSIP", tab5_history),
                id="comp_audit_navset_tab"
            ),
            style="width: 100%; background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0;"
        ),
        style="width: 100%; padding: 1rem;"
    )

# ==============================================================================
# VIEW: INSTOCK VALIDATION (DENGAN 2 TAB & TRACKING WAKTU NYATA)
# ==============================================================================
def instock_validation_view(state: AppState):
    header_section = ui.div(
        ui.div(
            ui.div(
                ui.h4("🔄 Instock Validation & Realtime Setup Tracking", style="font-size: 16px; font-weight: 800; color: #1A202C; margin: 0 0 4px 0;"),
                ui.p("Barang yang hilang dari Helper Jezpro otomatis masuk ke Tab 1 (List Setup). Begitu mutasi ke GL1-INSTOCK dieksekusi di Jezpro pada jam yang sesuai, barang otomatis pindah ke Tab 2 (Done Setup).", style="color: #718096; font-size: 12.5px; margin: 0;")
            ),
            ui.tags.button(
                ui.tags.i(class_="fa-solid fa-arrows-rotate", style="margin-right: 6px;"), "REFRESH SEKARANG",
                onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_run_transit_instock', Math.random(), {priority: 'event'});",
                style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border: none; padding: 8px 16px; border-radius: 6px; font-size: 12px; cursor: pointer; box-shadow: 0 2px 6px rgba(16,185,129,0.3);"
            ),
            style="display: flex; justify-content: space-between; align-items: center; width: 100%; flex-wrap: wrap; gap: 10px;"
        ),
        style="background: white; padding: 1.25rem 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem;"
    )

    return ui.div(
        header_section,
        ui.output_ui("instock_validation_results_container"),
        style="width: 100%; padding: 1rem;"
    )



def refill_shelving_view(state: AppState):
    upload_section = ui.div(
        ui.h4("📥 Upload Data Stock untuk Refill Shelving", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 0.75rem;"),
        custom_uploader_box("upload_refill_stock_file", "Upload File Stock (Excel / CSV)"),
        ui.div(
            ui.tags.button(
                ui.tags.span(ui.tags.i(class_="fa-solid fa-play", style="margin-right: 6px; font-size: 14px;"), "PROSES REFILL SHELVING"),
                onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_process_refill_shelving', Math.random(), {priority: 'event'});",
                class_="btn-red-gradient"
            ),
            style="display: flex; justify-content: flex-end; width: 100%; margin-top: 0.5rem;"
        ),
        style="background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.5rem;"
    )

    results_section = ui.output_ui("refill_shelving_results_container")

    return ui.div(
        upload_section,
        results_section,
        style="width: 100%; padding: 1rem;"
    )

    # ==============================================================================
# VIEW: TARGET PROGRESS (3 TAB LENGKAP: INPUT TARGET, PROGRESS DAILY, METRICS)
# ==============================================================================
def target_progress_view(state: AppState):
    from shiny import reactive

    MONTHS = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
    YEARS = [str(y) for y in range(2026, 2036)]
    DIVISI_LIST = ["INBOUND", "OUTBOUND", "INVENTORY"]
    TARGET_MODES = [("WEEKLY", "📅 TARGET WEEKLY (Mingguan)"), ("MONTHLY", "🗓️ TARGET MONTHLY (Bulanan Murni)")]

    with reactive.isolate():
        cur_mode = state.target_mode()
        cur_divisi = state.target_divisi()
        cur_month = state.target_month()
        cur_year = state.target_year()

    # --- BARIS FILTER UNIVERSAL ATAS ---
    filter_bar = ui.div(
        ui.div(
            ui.div(
                ui.span("🎯 Target Set:", style="font-size: 11px; font-weight: 800; color: #E50914; margin-bottom: 2px; display: block;"),
                ui.tags.select(
                    *[ui.tags.option(lbl, value=val, selected=(val == cur_mode)) for val, lbl in TARGET_MODES],
                    id="target_filter_mode",
                    onchange="Shiny.setInputValue('change_target_mode', this.value, {priority: 'event'})",
                    style="padding: 6px 12px; border-radius: 6px; border: 2px solid #E50914; font-weight: 800; font-size: 13px; background: #FFF5F5; color: #1A202C; cursor: pointer; min-width: 240px;"
                ),
                style="display: flex; flex-direction: column;"
            ),
            ui.div(
                ui.span("🏢 Sub Divisi:", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 2px; display: block;"),
                ui.tags.select(
                    *[ui.tags.option(d, value=d, selected=(d == cur_divisi)) for d in DIVISI_LIST],
                    id="target_filter_divisi",
                    onchange="Shiny.setInputValue('change_target_divisi', this.value, {priority: 'event'})",
                    style="padding: 6px 12px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 13px; background: white; cursor: pointer; min-width: 150px;"
                ),
                style="display: flex; flex-direction: column;"
            ),
            # Dinamis: Dropdown Week (Week 1-5 + ALL WEEK) saat WEEKLY, atau badge PURE MONTHLY saat MONTHLY
            ui.output_ui("target_week_selector_ui"),
            ui.div(
                ui.span("📆 Bulan:", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 2px; display: block;"),
                ui.tags.select(
                    *[ui.tags.option(m, value=m, selected=(m == cur_month)) for m in MONTHS],
                    id="target_filter_month",
                    onchange="Shiny.setInputValue('change_target_month', this.value, {priority: 'event'})",
                    style="padding: 6px 12px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 13px; background: white; cursor: pointer; min-width: 130px;"
                ),
                style="display: flex; flex-direction: column;"
            ),
            ui.div(
                ui.span("🗓️ Tahun:", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 2px; display: block;"),
                ui.tags.select(
                    *[ui.tags.option(y, value=y, selected=(y == cur_year)) for y in YEARS],
                    id="target_filter_year",
                    onchange="Shiny.setInputValue('change_target_year', this.value, {priority: 'event'})",
                    style="padding: 6px 12px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 13px; background: white; cursor: pointer; min-width: 105px;"
                ),
                style="display: flex; flex-direction: column;"
            ),
            style="display: flex; gap: 12px; align-items: flex-end; flex-wrap: wrap;"
        ),
        ui.tags.button(
            ui.tags.i(class_="fa-solid fa-arrows-rotate", style="margin-right: 6px;"), "SINKRONISASI DATA",
            onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_refresh_target_data', Math.random(), {priority: 'event'})",
            style="background: linear-gradient(135deg, #3182CE 0%, #2B6CB0 100%); color: white; border: none; padding: 8px 16px; border-radius: 6px; font-weight: 800; font-size: 12px; cursor: pointer;"
        ),
        style="display: flex; justify-content: space-between; align-items: center; background: white; padding: 1.25rem 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem; flex-wrap: wrap; gap: 10px;"
    )

    # --- TAB 1: INPUT TARGET ---
    tab1_content = ui.div(
        ui.div(
            ui.h4("➕ Tambah Target Kerja Baru", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 6px;"),
            ui.output_ui("target_tab1_subtitle_ui"),
            ui.output_ui("target_tab1_input_controls_ui"),
            style="background: #F8FAFC; border: 1.5px solid #CBD5E0; padding: 1.25rem; border-radius: 10px; margin-bottom: 1.25rem;"
        ),
        ui.output_ui("target_tab1_table_ui"),
        style="padding: 0.5rem 0;"
    )

    # --- TAB 2: PROGRESS DAILY / MONTHLY ---
    tab2_content = ui.div(
        ui.output_ui("target_tab2_header_ui"),
        ui.output_ui("target_tab2_progress_ui"),
        style="padding: 0.5rem 0;"
    )

    # --- TAB 3: METRIC CARDS & READ-ONLY REPORT ---
    tab3_content = ui.div(
        ui.output_ui("target_tab3_metrics_ui"),
        ui.output_ui("target_tab3_readonly_table_ui"),
        style="padding: 0.5rem 0;"
    )

    return ui.div(
        filter_bar,
        ui.navset_card_tab(
            ui.nav_panel("🎯 1. INPUT TARGET", tab1_content),
            ui.nav_panel("📈 2. PROGRESS TARGET", tab2_content),
            ui.nav_panel("📊 3. METRIC & REPORT (READ-ONLY)", tab3_content),
            id="target_main_navset"
        ),
        style="width: 100%; padding: 1rem;"
    )

def classify_storage_area(bin_str: str) -> str:
    """Mengelompokkan storage area berdasarkan aturan penamaan BIN Tujuan."""
    import re
    b = str(bin_str).strip().upper()
    
    # Kriteria GL1 - GL4 (tidak mengandung KL, DAU, KOLI, CTN, RSN, RAK)
    has_excl = any(k in b for k in ["KL", "DAU", "KOLI", "CTN", "RSN", "RAK"])
    
    if "GL1" in b and not has_excl:
        return "Gudang LT.1"
    if "GL2" in b and not has_excl:
        return "Gudang LT.2"
    if "GL3" in b and not has_excl:
        return "Gudang LT.3"
    if "GL4" in b and not has_excl:
        return "Gudang LT.4"
        
    if "TOKO" in b:
        return "Toko"
    if "KL" in b or "KOLI" in b:
        return "Area Koli"
    if "CTN" in b or "RAK" in b:
        return "Area Container"
    if "RSN" in b or re.search(r'(^|[^A-Z0-9])R(\d+|-|$)', b):
        return "Area Rak Susun / Lemari"
    if "DAU" in b:
        return "Area Dau"
        
    return "Default Area"


def render_executive_overview_modal(title_menu: str, branch: str, metrics: dict):
    # Cek apakah menu yang aktif adalah Stock Opname atau Cycle Count
    is_so = "STOCK OPNAME" in str(title_menu).upper()

    # --- [BARU DITAMBAHKAN] DATA SCAN & STOCK SYSTEM ---
    scan_bin_count = metrics.get("scan_bin_count", 0)
    scan_sku_count = metrics.get("scan_sku_count", 0)
    scan_qty_total = metrics.get("scan_qty_total", 0)
    sys_qty_total = metrics.get("sys_qty_total", 0)

    # --- [LAMA/ASLI] METRIK SELISIH & RESOLUSI ---
    q_real_init = metrics.get("q_real_init", 0)
    q_sys_init = metrics.get("q_sys_init", 0)
    q_miss_loc = metrics.get("q_miss_loc", 0)
    sku_miss_loc = metrics.get("sku_miss_loc", 0)
    q_need_adj = metrics.get("q_need_adj", 0)
    sku_need_adj = metrics.get("sku_need_adj", 0)
    q_karantina = metrics.get("q_karantina", 0)
    sku_karantina = metrics.get("sku_karantina", 0)

    # METRIK FINANSIAL KHUSUS STOCK OPNAME (LAMA/ASLI)
    val_adj_p = metrics.get("val_adj_p", 0)
    val_adj_m = abs(metrics.get("val_adj_m", 0))
    val_adj_net = metrics.get("val_adj_net", val_adj_p - val_adj_m)
    net_color = "#10B981" if val_adj_net >= 0 else "#EF4444"
    net_sign = "+" if val_adj_net > 0 else ""

    tot_resolusi = q_miss_loc + q_need_adj + q_karantina
    pct_miss = (q_miss_loc / tot_resolusi * 100) if tot_resolusi > 0 else 0.0
    pct_karan = (q_karantina / tot_resolusi * 100) if tot_resolusi > 0 else 0.0
    pct_adj = (q_need_adj / tot_resolusi * 100) if tot_resolusi > 0 else 0.0

    # 1. Subtitle Kartu 3 & Kartu 4 (LAMA/ASLI)
    sub_card_need_adj = f"🏷️ {sku_need_adj:,} SKU • Valuasi: Rp {val_adj_p:,}" if is_so else f"🏷️ {sku_need_adj:,} SKU • Perlu Tindak Lanjut"
    sub_card_karantina = f"☣️ {sku_karantina:,} SKU • Valuasi: Rp {val_adj_m:,}" if is_so else f"☣️ {sku_karantina:,} SKU • Not Found"

    # --- [BARU DITAMBAHKAN] SECTION STORAGE AREA BREAKDOWN DARI SET UP REAL + ---
    df_setup = metrics.get("df_setup_real", pd.DataFrame())
    storage_area_cards = []

    if df_setup is not None and isinstance(df_setup, pd.DataFrame) and not df_setup.empty:
        col_bin = df_setup.columns[1] if df_setup.shape[1] > 1 else 'BIN TUJUAN'
        col_sku = df_setup.columns[2] if df_setup.shape[1] > 2 else 'SKU'
        col_qty = df_setup.columns[3] if df_setup.shape[1] > 3 else 'QUANTITY'

        area_agg = {}
        for _, row in df_setup.iterrows():
            b_tgt = str(row[col_bin] if col_bin in row else row.iloc[1]).strip().upper()
            s_val = str(row[col_sku] if col_sku in row else row.iloc[2]).strip().upper()
            q_val = safe_int(row[col_qty] if col_qty in row else row.iloc[3], 0)

            if q_val <= 0:
                continue

            area_name = classify_storage_area(b_tgt)
            if area_name not in area_agg:
                area_agg[area_name] = {"total_qty": 0, "skus": set()}
            area_agg[area_name]["total_qty"] += q_val
            if s_val:
                area_agg[area_name]["skus"].add(s_val)

        # Hanya munculkan area yang hasilnya > 0
        for area_name, data in sorted(area_agg.items(), key=lambda x: x[1]["total_qty"], reverse=True):
            if data["total_qty"] > 0:
                storage_area_cards.append(
                    ui.div(
                        ui.div(
                            ui.span(area_name, style="font-size: 11px; font-weight: 800; color: #A0AEC0; letter-spacing: 0.5px; text-transform: uppercase;"),
                            ui.tags.i(class_="fa-solid fa-location-dot", style="color: #38BDF8; font-size: 13px;"),
                            style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;"
                        ),
                        ui.div(
                            ui.span(f"{data['total_qty']:,}", style="color: #FFFFFF; font-size: 20px; font-weight: 900; line-height: 1.1;"),
                            ui.span(" PCS", style="color: #38BDF8; font-size: 12px; font-weight: 700;"),
                            style="margin-bottom: 4px;"
                        ),
                        ui.span(f"📦 {len(data['skus']):,} Unique SKU", style="color: #718096; font-size: 11px; font-weight: 600; display: block;"),
                        style="background: #1A1D24; padding: 0.85rem 1rem; border-radius: 8px; border: 1px solid #2D3748; border-left: 3.5px solid #38BDF8;"
                    )
                )

    storage_area_section = ui.div()
    if storage_area_cards:
        storage_area_section = ui.div(
            ui.div(
                ui.div(
                    ui.tags.i(class_="fa-solid fa-map-location-dot", style="color: #38BDF8; font-size: 15px; margin-right: 8px;"),
                    ui.h4("Breakdown Miss Location per Storage Area (BIN Tujuan)", style="font-size: 13.5px; font-weight: 800; color: #FFFFFF; margin: 0;"),
                    style="display: flex; align-items: center;"
                ),
                ui.span(f"{len(storage_area_cards)} Area Ditemukan", style="background: rgba(56, 189, 248, 0.15); color: #38BDF8; font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 4px; border: 1px solid rgba(56, 189, 248, 0.3);"),
                style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 10px;"
            ),
            ui.div(
                *storage_area_cards,
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 0.75rem; width: 100%;"
            ),
            style="background: #161920; border: 1px solid #2D3748; padding: 1.15rem 1.25rem; border-radius: 12px; margin-bottom: 1.25rem;"
        )

    # 2. Kotak 3 Pilar Finansial (Hanya muncul jika Stock Opname) (LAMA/ASLI)
    financial_section = ui.div()
    if is_so:
        financial_section = ui.div(
            ui.div(
                ui.div(
                    ui.span("VALUE ADJUSTMENT (+)", style="color: #A0AEC0; font-size: 11px; font-weight: 800; display: block; margin-bottom: 4px;"),
                    ui.span(f"Rp {val_adj_p:,}", style="color: #10B981; font-size: 22px; font-weight: 900;"),
                    style="background: #161920; padding: 1rem; border-radius: 10px; border-left: 4px solid #10B981; border: 1px solid #2D3748; border-left-width: 4px; text-align: center; flex: 1; min-width: 220px;"
                ),
                ui.div(
                    ui.span("VALUE ADJUSTMENT (-)", style="color: #A0AEC0; font-size: 11px; font-weight: 800; display: block; margin-bottom: 4px;"),
                    ui.span(f"-Rp {val_adj_m:,}", style="color: #EF4444; font-size: 22px; font-weight: 900;"),
                    style="background: #161920; padding: 1rem; border-radius: 10px; border-left: 4px solid #EF4444; border: 1px solid #2D3748; border-left-width: 4px; text-align: center; flex: 1; min-width: 220px;"
                ),
                ui.div(
                    ui.span("NET VALUE IMPACT", style="color: #A0AEC0; font-size: 11px; font-weight: 800; display: block; margin-bottom: 4px;"),
                    ui.span(f"{net_sign}Rp {val_adj_net:,}", style=f"color: {net_color}; font-size: 22px; font-weight: 900;"),
                    style=f"background: #161920; padding: 1rem; border-radius: 10px; border-left: 4px solid {net_color}; border: 1px solid #2D3748; border-left-width: 4px; text-align: center; flex: 1; min-width: 220px;"
                ),
                style="display: flex; gap: 1rem; flex-wrap: wrap; width: 100%;"
            ),
            style="margin-bottom: 1.5rem;"
        )

    # 3. Label Rincian Legend Distribusi (LAMA/ASLI)
    legend_need_adj = f"{q_need_adj:,} PCS (Rp {val_adj_p:,})" if is_so else f"{q_need_adj:,} PCS"
    legend_karantina = f"{q_karantina:,} PCS (Rp {val_adj_m:,})" if is_so else f"{q_karantina:,} PCS"

    # --- [KHUSUS SURABAYA - CYCLE COUNT] ANALISA PENYEBAB MISS LOCATION ---
    sby_root_cause_section = ui.div()
    sby_rc = metrics.get("sby_root_cause")
    is_surabaya_cc = (not is_so) and (str(branch).strip().upper() == "SURABAYA")

    if is_surabaya_cc and isinstance(sby_rc, dict):
        rc_stats = sby_rc.get("stats", {})
        s_in = rc_stats.get("INSTOCK", {"qty": 0, "cases": 0, "pct": 0.0})
        s_mut = rc_stats.get("MUTASI", {"qty": 0, "cases": 0, "pct": 0.0})
        s_und = rc_stats.get("UNDEFINED", {"qty": 0, "cases": 0, "pct": 0.0})

        dom_cause = sby_rc.get("dominant_cause", "-")
        dom_pct = sby_rc.get("dominant_pct", 0.0)
        run_ts_lbl = sby_rc.get("run_ts_str", "-")
        rc_details = sby_rc.get("details", [])
        rc_err = sby_rc.get("error_msg", "")

        label_map = {
            "INSTOCK": "Aktivitas Instock",
            "MUTASI": "Aktivitas Mutasi",
            "UNDEFINED": "Undefined (Tanpa Jejak Log)"
        }
        dom_text = label_map.get(dom_cause, dom_cause)

        def rc_card(title, icon, pct_val, qty_val, case_val, color):
            return ui.div(
                ui.div(
                    ui.span(title, style="font-size: 11px; font-weight: 800; color: #A0AEC0; letter-spacing: 0.5px;"),
                    ui.tags.i(class_=icon, style=f"color: {color}; font-size: 15px;"),
                    style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;"
                ),
                ui.span(f"{pct_val:.1f}%", style=f"color: {color}; font-size: 24px; font-weight: 900; display: block; line-height: 1.1;"),
                ui.span(f"📦 {qty_val:,} PCS • {case_val:,} Case", style="color: #718096; font-size: 11px; font-weight: 600; margin-top: 4px; display: block;"),
                style=f"background: #1A1D24; padding: 0.95rem 1.1rem; border-radius: 10px; border: 1px solid #2D3748; border-left: 4px solid {color};"
            )

        detail_rows_ui = []
        for idx_d, d in enumerate(rc_details[:200], start=1):
            p_cat = d.get("PENYEBAB", "UNDEFINED")
            c_badge = "#38BDF8" if p_cat == "INSTOCK" else ("#A855F7" if p_cat == "MUTASI" else "#94A3B8")
            detail_rows_ui.append(ui.tags.tr(
                ui.tags.td(str(idx_d), style="text-align: center; color: #CBD5E0;"),
                ui.tags.td(str(d.get("SKU", "-")), style="font-weight: 700; color: #FFFFFF;"),
                ui.tags.td(str(d.get("BIN AWAL", "-")), style="font-weight: 700; color: #38BDF8;"),
                ui.tags.td(str(d.get("BIN TUJUAN", "-")), style="color: #A0AEC0;"),
                ui.tags.td(str(d.get("QTY", 0)), style="text-align: right; font-weight: 800; color: #FFFFFF;"),
                ui.tags.td(
                    ui.span(p_cat, style=f"background: {c_badge}22; color: {c_badge}; border: 1px solid {c_badge}55; padding: 2px 7px; border-radius: 4px; font-size: 10.5px; font-weight: 800;"),
                    style="text-align: center;"
                ),
                ui.tags.td(str(d.get("KETERANGAN", "-")), style="color: #CBD5E0; font-size: 11px; white-space: normal; min-width: 220px;")
            ))

        detail_panel = ui.tags.details(
            ui.tags.summary(
                f"📋 Lihat Rincian Analisa per Item ({len(rc_details):,} Case) — Filter Log < {run_ts_lbl}",
                style="background: #1A1D24; color: #E2E8F0; border: 1px solid #2D3748; font-size: 12px; padding: 8px 12px; border-radius: 6px; cursor: pointer;"
            ),
            ui.div(
                ui.tags.table(
                    ui.tags.thead(ui.tags.tr(
                        ui.tags.th("NO", style="background: #111318; color: #A0AEC0; padding: 6px 8px; font-size: 11px; text-align: center;"),
                        ui.tags.th("SKU", style="background: #111318; color: #A0AEC0; padding: 6px 8px; font-size: 11px;"),
                        ui.tags.th("BIN AWAL (ACUAN)", style="background: #111318; color: #A0AEC0; padding: 6px 8px; font-size: 11px;"),
                        ui.tags.th("BIN TUJUAN", style="background: #111318; color: #A0AEC0; padding: 6px 8px; font-size: 11px;"),
                        ui.tags.th("QTY", style="background: #111318; color: #A0AEC0; padding: 6px 8px; font-size: 11px; text-align: right;"),
                        ui.tags.th("PENYEBAB", style="background: #111318; color: #A0AEC0; padding: 6px 8px; font-size: 11px; text-align: center;"),
                        ui.tags.th("JEJAK LOG SUPABASE (< CC)", style="background: #111318; color: #A0AEC0; padding: 6px 8px; font-size: 11px;")
                    )),
                    ui.tags.tbody(*detail_rows_ui) if detail_rows_ui else ui.tags.tbody(
                        ui.tags.tr(ui.tags.td("Tidak ada kasus Miss Location untuk dianalisa.", colspan="7", style="text-align: center; color: #718096; padding: 12px;"))
                    ),
                    style="width: 100%; border-collapse: collapse; font-size: 11.5px;"
                ),
                style="max-height: 260px; overflow: auto; background: #14171F; padding: 8px; border-radius: 0 0 6px 6px;"
            ),
            style="border: 1px solid #2D3748; border-radius: 6px; margin-top: 12px; background: #14171F;"
        )

        err_banner = ui.div(
            f"⚠️ Catatan Query Log: {rc_err}",
            style="background: rgba(239,68,68,0.12); color: #FCA5A5; font-size: 11px; padding: 6px 10px; border-radius: 6px; margin-top: 8px;"
        ) if rc_err else ui.div()

        sby_root_cause_section = ui.div(
            ui.div(
                ui.div(
                    ui.tags.i(class_="fa-solid fa-magnifying-glass-chart", style="color: #38BDF8; font-size: 15px; margin-right: 8px;"),
                    ui.h4("Analisa Penyebab Miss Location (Khusus Surabaya)", style="font-size: 14px; font-weight: 800; color: #FFFFFF; margin: 0;"),
                    style="display: flex; align-items: center;"
                ),
                ui.div(
                    ui.span(
                        f"Dominan: {dom_text} ({dom_pct:.1f}%)" if sby_rc.get("total_qty", 0) > 0 else "0 Case Missloc",
                        style="background: rgba(56, 189, 248, 0.15); color: #38BDF8; border: 1px solid rgba(56, 189, 248, 0.35); font-size: 11px; font-weight: 800; padding: 3px 10px; border-radius: 6px; margin-right: 6px;"
                    ),
                    ui.span(
                        f"Cutoff < {run_ts_lbl}",
                        style="background: #1A1D24; color: #A0AEC0; border: 1px solid #2D3748; font-size: 10.5px; font-weight: 700; padding: 3px 8px; border-radius: 6px;"
                    ),
                    style="display: flex; align-items: center; flex-wrap: wrap; gap: 4px;"
                ),
                style="display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 8px; margin-bottom: 10px;"
            ),
            ui.p(
                f"Acuan BIN Awal Miss Location dicek terlebih dahulu ke Instock ({sby_rc.get('instock_rows_checked', 0):,} log) "
                f"lalu ke BIN Tujuan Mutasi non-Misslocation ({sby_rc.get('mutasi_rows_checked', 0):,} log) sebelum waktu running Cycle Count.",
                style="color: #A0AEC0; font-size: 11.5px; margin: 0 0 12px 0;"
            ),
            # 3 Kartu Persentase Penyebab (INSTOCK, MUTASI, UNDEFINED)
            ui.div(
                rc_card("KARENA INSTOCK", "fa-solid fa-dolly", s_in["pct"], s_in["qty"], s_in["cases"], "#38BDF8"),
                rc_card("KARENA MUTASI", "fa-solid fa-right-left", s_mut["pct"], s_mut["qty"], s_mut["cases"], "#A855F7"),
                rc_card("UNDEFINED", "fa-solid fa-circle-question", s_und["pct"], s_und["qty"], s_und["cases"], "#94A3B8"),
                style="display: grid; grid-template-columns: repeat(auto-fit, minmax(220px, 1fr)); gap: 0.85rem; width: 100%; margin-bottom: 12px;"
            ),
            # Bar Proporsi 3 Segmen
            ui.div(
                ui.div(style=f"width: {s_in['pct']:.1f}%; height: 14px; background: #38BDF8; transition: width 0.5s;" if s_in['pct'] > 0 else "display: none;", title=f"Instock: {s_in['pct']:.1f}%"),
                ui.div(style=f"width: {s_mut['pct']:.1f}%; height: 14px; background: #A855F7; transition: width 0.5s;" if s_mut['pct'] > 0 else "display: none;", title=f"Mutasi: {s_mut['pct']:.1f}%"),
                ui.div(style=f"width: {s_und['pct']:.1f}%; height: 14px; background: #94A3B8; transition: width 0.5s;" if s_und['pct'] > 0 else "display: none;", title=f"Undefined: {s_und['pct']:.1f}%"),
                style="display: flex; width: 100%; background: #2D3748; border-radius: 6px; overflow: hidden; height: 14px;"
            ),
            err_banner,
            detail_panel,
            style="background: #161920; border: 1px solid #2D3748; padding: 1.25rem 1.5rem; border-radius: 12px; margin-bottom: 1.25rem;"
        )
    # 4. Teks Insight Kesimpulan (LAMA/ASLI 100% PERSIS)
    if is_so:
        insight_title = "Executive Insight & Financial Impact (Stock Opname):"
        insight_desc = (
            f"Dari total {tot_resolusi:,} pcs kasus selisih, sebesar {pct_miss:.1f}% ({q_miss_loc:,} pcs) diselesaikan "
            f"lewat mutasi rak (Miss Location) tanpa proses adjustment. Nilai penambahan barang (Value Adj +) sebesar "
            f"Rp {val_adj_p:,}, nilai pengurangan/karantina (Value Adj -) sebesar Rp {val_adj_m:,}, sehingga dampak bersih "
            f"terhadap pembukuan stok adalah {net_sign}Rp {abs(val_adj_net):,}."
        )
    else:
        insight_title = "Executive Insight & Reconciliation (Cycle Count):"
        insight_desc = (
            f"Dari total {tot_resolusi:,} pcs kasus selisih fisik yang dianalisa, sebesar {pct_miss:.1f}% ({q_miss_loc:,} pcs) "
            f"berhasil diselesaikan lewat mutasi antar-rak (Miss Location). Sisa selisih fisik positif ({q_need_adj:,} pcs) "
            f"dan selisih belum ditemukan ({q_karantina:,} pcs) telah dipetakan untuk tindak lanjut verifikasi lapangan."
        )

    return ui.div(
        # 1. --- HEADER EXECUTIVE ---
        ui.div(
            ui.div(
                ui.span("EXECUTIVE AUDIT SUMMARY", style="font-size: 11px; font-weight: 900; letter-spacing: 2px; color: #C5A059; text-transform: uppercase; display: block; margin-bottom: 2px;"),
                ui.h3(f"{title_menu} Overview Dashboard", style="font-size: 20px; font-weight: 900; color: #FFFFFF; margin: 0;"),
                ui.p(f"Cabang: {branch} • Waktu Analisis: {datetime.now().strftime('%d %B %Y %H:%M')} WIB", style="font-size: 12px; color: #A0AEC0; margin: 4px 0 0 0;"),
            ),
            ui.div(
                ui.span("STATUS AUDIT:", style="font-size: 10px; font-weight: 800; color: #A0AEC0; margin-right: 6px;"),
                ui.span("COMPLETED & RECONCILED", style="background: rgba(16, 185, 129, 0.2); color: #10B981; border: 1px solid #10B981; font-weight: 800; font-size: 11px; padding: 4px 10px; border-radius: 6px;"),
                style="display: flex; align-items: center;"
            ),
            style="display: flex; justify-content: space-between; align-items: center; background: #1A1D24; padding: 1.25rem 1.5rem; border-radius: 12px; border: 1px solid #2D3748; margin-bottom: 1.25rem; flex-wrap: wrap; gap: 10px;"
        ),

        # 2. --- 4 KARTU METRIK SCAN & SYSTEM (TOTAL BIN, SKU, QTY SCAN & QTY SYS) ---
        ui.div(
            ui.div(
                ui.div(
                    ui.span("TOTAL BIN DI-SCAN", style="font-size: 11px; font-weight: 800; color: #A0AEC0; letter-spacing: 0.5px;"),
                    ui.tags.i(class_="fa-solid fa-boxes-stacked", style="color: #38BDF8; font-size: 15px;"),
                    style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;"
                ),
                ui.span(f"{scan_bin_count:,} BIN", style="color: #38BDF8; font-size: 22px; font-weight: 900; line-height: 1.1; display: block;"),
                ui.span("Unique BIN Data Scan (Kolom A)", style="color: #718096; font-size: 11px; margin-top: 4px; display: block;"),
                style="background: #161920; padding: 0.9rem 1.1rem; border-radius: 10px; border-left: 4px solid #38BDF8; border-top: 1px solid #2D3748; border-right: 1px solid #2D3748; border-bottom: 1px solid #2D3748;"
            ),
            ui.div(
                ui.div(
                    ui.span("UNIQUE SKU SCAN", style="font-size: 11px; font-weight: 800; color: #A0AEC0; letter-spacing: 0.5px;"),
                    ui.tags.i(class_="fa-solid fa-barcode", style="color: #C5A059; font-size: 15px;"),
                    style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;"
                ),
                ui.span(f"{scan_sku_count:,} SKU", style="color: #C5A059; font-size: 22px; font-weight: 900; line-height: 1.1; display: block;"),
                ui.span("Unique SKU Data Scan (Kolom B)", style="color: #718096; font-size: 11px; margin-top: 4px; display: block;"),
                style="background: #161920; padding: 0.9rem 1.1rem; border-radius: 10px; border-left: 4px solid #C5A059; border-top: 1px solid #2D3748; border-right: 1px solid #2D3748; border-bottom: 1px solid #2D3748;"
            ),
            ui.div(
                ui.div(
                    ui.span("TOTAL QTY SCAN", style="font-size: 11px; font-weight: 800; color: #A0AEC0; letter-spacing: 0.5px;"),
                    ui.tags.i(class_="fa-solid fa-clipboard-check", style="color: #10B981; font-size: 15px;"),
                    style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;"
                ),
                ui.span(f"{scan_qty_total:,} PCS", style="color: #10B981; font-size: 22px; font-weight: 900; line-height: 1.1; display: block;"),
                ui.span("Total Qty Fisik Scan (Kolom C)", style="color: #718096; font-size: 11px; margin-top: 4px; display: block;"),
                style="background: #161920; padding: 0.9rem 1.1rem; border-radius: 10px; border-left: 4px solid #10B981; border-top: 1px solid #2D3748; border-right: 1px solid #2D3748; border-bottom: 1px solid #2D3748;"
            ),
            ui.div(
                ui.div(
                    ui.span("TOTAL QTY SYSTEM", style="font-size: 11px; font-weight: 800; color: #A0AEC0; letter-spacing: 0.5px;"),
                    ui.tags.i(class_="fa-solid fa-desktop", style="color: #818CF8; font-size: 15px;"),
                    style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px;"
                ),
                ui.span(f"{sys_qty_total:,} PCS", style="color: #818CF8; font-size: 22px; font-weight: 900; line-height: 1.1; display: block;"),
                ui.span("Total Qty System (Kolom J)", style="color: #718096; font-size: 11px; margin-top: 4px; display: block;"),
                style="background: #161920; padding: 0.9rem 1.1rem; border-radius: 10px; border-left: 4px solid #818CF8; border-top: 1px solid #2D3748; border-right: 1px solid #2D3748; border-bottom: 1px solid #2D3748;"
            ),
            style="display: grid; grid-template-columns: repeat(auto-fit, minmax(210px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
        ),

        # 3. --- 4 PILAR UTAMA KPI CARDS (SELISIH AWAL REAL+/SYS+, MISS LOC, NEED ADJ, KARANTINA) ---
        ui.div(
            # Card 1: Selisih Awal (Real + & System +)
            ui.div(
                ui.div(
                    ui.span("1. SELISIH AWAL", style="font-size: 11px; font-weight: 800; color: #A0AEC0; letter-spacing: 0.5px;"),
                    ui.tags.i(class_="fa-solid fa-arrows-split-up-and-left", style="color: #38BDF8; font-size: 16px;"),
                    style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;"
                ),
                ui.div(
                    ui.div(
                        ui.span(f"{q_real_init:,}", style="color: #C5A059; font-size: 22px; font-weight: 900; display: block; line-height: 1.1;"),
                        ui.span("Total Real +", style="color: #718096; font-size: 11px; font-weight: 600;"),
                        style="flex: 1;"
                    ),
                    ui.div(style="width: 1px; height: 32px; background: #2D3748; margin: 0 10px;"),
                    ui.div(
                        ui.span(f"{q_sys_init:,}", style="color: #E53E3E; font-size: 22px; font-weight: 900; display: block; line-height: 1.1;"),
                        ui.span("Total System +", style="color: #718096; font-size: 11px; font-weight: 600;"),
                        style="flex: 1;"
                    ),
                    style="display: flex; align-items: center;"
                ),
                style="background: #161920; padding: 1rem 1.25rem; border-radius: 10px; border-left: 4px solid #38BDF8; border-top: 1px solid #2D3748; border-right: 1px solid #2D3748; border-bottom: 1px solid #2D3748;"
            ),
            # Card 2: Miss Lokasi Antar BIN
            ui.div(
                ui.div(
                    ui.span("2. MISS LOCATION", style="font-size: 11px; font-weight: 800; color: #A0AEC0; letter-spacing: 0.5px;"),
                    ui.tags.i(class_="fa-solid fa-people-carry-box", style="color: #10B981; font-size: 16px;"),
                    style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;"
                ),
                ui.span(f"{q_miss_loc:,} PCS", style="color: #10B981; font-size: 24px; font-weight: 900; display: block; line-height: 1.1;"),
                ui.span(f"📦 Total {sku_miss_loc:,} SKU • Mutasi antar rak (No Adj)", style="color: #718096; font-size: 11.5px; margin-top: 4px; display: block;"),
                style="background: #161920; padding: 1rem 1.25rem; border-radius: 10px; border-left: 4px solid #10B981; border-top: 1px solid #2D3748; border-right: 1px solid #2D3748; border-bottom: 1px solid #2D3748;"
            ),
            # Card 3: Real + Need Adjustment
            ui.div(
                ui.div(
                    ui.span("3. REAL + NEED ADJ", style="font-size: 11px; font-weight: 800; color: #A0AEC0; letter-spacing: 0.5px;"),
                    ui.tags.i(class_="fa-solid fa-circle-plus", style="color: #F59E0B; font-size: 16px;"),
                    style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;"
                ),
                ui.span(f"{q_need_adj:,} PCS", style="color: #F59E0B; font-size: 24px; font-weight: 900; display: block; line-height: 1.1;"),
                ui.span(sub_card_need_adj, style="color: #718096; font-size: 11.5px; margin-top: 4px; display: block;"),
                style="background: #161920; padding: 1rem 1.25rem; border-radius: 10px; border-left: 4px solid #F59E0B; border-top: 1px solid #2D3748; border-right: 1px solid #2D3748; border-bottom: 1px solid #2D3748;"
            ),
            # Card 4: Mutasi Karantina
            ui.div(
                ui.div(
                    ui.span("4. MUTASI KARANTINA", style="font-size: 11px; font-weight: 800; color: #A0AEC0; letter-spacing: 0.5px;"),
                    ui.tags.i(class_="fa-solid fa-shield-virus", style="color: #EF4444; font-size: 16px;"),
                    style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 8px;"
                ),
                ui.span(f"{q_karantina:,} PCS", style="color: #EF4444; font-size: 24px; font-weight: 900; display: block; line-height: 1.1;"),
                ui.span(sub_card_karantina, style="color: #718096; font-size: 11.5px; margin-top: 4px; display: block;"),
                style="background: #161920; padding: 1rem 1.25rem; border-radius: 10px; border-left: 4px solid #EF4444; border-top: 1px solid #2D3748; border-right: 1px solid #2D3748; border-bottom: 1px solid #2D3748;"
            ),
            style="display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 1rem; width: 100%; margin-bottom: 1.25rem;"
        ),

        # 4. --- 📍 BREAKDOWN STORAGE AREA MISS LOCATION (SEKARANG BERADA TEPAT DI BAWAH KARTU SELISIH AWAL) ---
        storage_area_section,

        # 5. --- PILAR VALUASI FINANSIAL ADJUSTMENT (RP) (HANYA STOCK OPNAME) ---
        financial_section,

        # 6B. --- ANALISA PENYEBAB MISS LOCATION (KHUSUS SURABAYA, SEBELUM INSIGHT) ---
        sby_root_cause_section,

        # 6. --- VISUAL BREAKDOWN & PROPORTION BAR ---
        ui.div(
            ui.div(
                ui.h4("📊 Distribusi Chart Bar Case to Case", style="font-size: 14px; font-weight: 800; color: #FFFFFF; margin: 0 0 6px 0;"),
                ui.p("Proporsi penanganan selisih: Miss Location vs Need Adj (+) vs Karantina (-).", style="color: #A0AEC0; font-size: 12px; margin: 0;"),
            ),
            ui.div(
                ui.div(style=f"width: {max(2.0, pct_miss):.1f}%; height: 18px; background: #10B981; border-radius: 4px 0 0 4px; transition: width 0.5s ease; position: relative;", title=f"Miss Location: {pct_miss:.1f}%"),
                ui.div(style=f"width: {max(2.0, pct_adj):.1f}%; height: 18px; background: #F59E0B; transition: width 0.5s ease; position: relative;", title=f"Need Adj (+): {pct_adj:.1f}%"),
                ui.div(style=f"width: {max(2.0, pct_karan):.1f}%; height: 18px; background: #EF4444; border-radius: 0 4px 4px 0; transition: width 0.5s ease; position: relative;", title=f"Karantina: {pct_karan:.1f}%"),
                style="display: flex; width: 100%; background: #2D3748; border-radius: 6px; overflow: hidden; height: 18px; margin: 12px 0 16px 0;"
            ),
            ui.div(
                ui.div(
                    ui.div(style="width: 12px; height: 12px; background: #10B981; border-radius: 3px; margin-right: 6px;"),
                    ui.span(f"Miss Location ({pct_miss:.1f}%) : ", style="color: #A0AEC0; font-size: 12px; font-weight: 600;"),
                    ui.strong(f"{q_miss_loc:,} PCS", style="color: #FFFFFF; font-size: 12px; margin-left: 4px;"),
                    style="display: flex; align-items: center;"
                ),
                ui.div(
                    ui.div(style="width: 12px; height: 12px; background: #F59E0B; border-radius: 3px; margin-right: 6px;"),
                    ui.span(f"Real + Need Adj ({pct_adj:.1f}%) : ", style="color: #A0AEC0; font-size: 12px; font-weight: 600;"),
                    ui.strong(legend_need_adj, style="color: #FFFFFF; font-size: 12px; margin-left: 4px;"),
                    style="display: flex; align-items: center;"
                ),
                ui.div(
                    ui.div(style="width: 12px; height: 12px; background: #EF4444; border-radius: 3px; margin-right: 6px;"),
                    ui.span(f"Karantina ({pct_karan:.1f}%) : ", style="color: #A0AEC0; font-size: 12px; font-weight: 600;"),
                    ui.strong(legend_karantina, style="color: #FFFFFF; font-size: 12px; margin-left: 4px;"),
                    style="display: flex; align-items: center;"
                ),
                style="display: flex; justify-content: space-around; width: 100%; flex-wrap: wrap; gap: 12px;"
            ),
            style="background: #161920; border: 1px solid #2D3748; padding: 1.25rem 1.5rem; border-radius: 12px; margin-bottom: 1.25rem;"
        ),

        # 7. --- INSIGHT KESIMPULAN AUDITOR ---
        ui.div(
            ui.div(
                ui.tags.i(class_="fa-solid fa-lightbulb", style="color: #C5A059; font-size: 18px; margin-right: 10px;"),
                ui.strong(insight_title, style="color: #C5A059; font-size: 13px;"),
                style="display: flex; align-items: center; margin-bottom: 6px;"
            ),
            ui.p(
                insight_desc,
                style="color: #1A202C; font-size: 12.5px; line-height: 1.5; margin: 0;"
            ),
            style="background: rgba(197, 160, 89, 0.12); border-left: 4px solid #C5A059; border-top: 1px solid rgba(197, 160, 89, 0.25); border-right: 1px solid rgba(197, 160, 89, 0.25); border-bottom: 1px solid rgba(197, 160, 89, 0.25); padding: 1rem 1.25rem; border-radius: 8px;"
        ),
        style="padding: 0.5rem 0; width: 100%;"
    )
    

def fdr_controller_view(state: AppState):
    control_section = ui.div(
        ui.div(
            ui.output_ui("fdr_store_filter_ui"),
            ui.div(
                ui.output_ui("fdr_gsheet_status_ui"),
                ui.tags.button(
                    ui.tags.span(
                        ui.tags.i(class_="fa-solid fa-arrows-rotate", style="margin-right: 6px; font-size: 14px;"),
                        "SYNC DATA SPREADSHEET"
                    ),
                    onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_sync_fdr_spreadsheet', Math.random(), {priority: 'event'});",
                    style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border: none; padding: 10px 20px; border-radius: 8px; cursor: pointer; font-size: 13px; box-shadow: 0 4px 12px rgba(16, 185, 129, 0.3); white-space: nowrap;"
                ),
                style="display: flex; align-items: center; gap: 12px; flex-wrap: wrap;"
            ),
            style="display: flex; justify-content: space-between; align-items: flex-end; width: 100%; flex-wrap: wrap; gap: 12px;"
        ),
        style="width: 100%; background: white; padding: 1.25rem 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.5rem; box-shadow: 0 2px 8px rgba(0,0,0,0.02);"
    )

    return ui.div(
        control_section,
        ui.output_ui("fdr_results_container"),
        style="width: 100%; padding: 1rem;"
    )


def dark_metric_box_with_delta(title: str, val_str: str, delta_val: float, unit_suffix: str, border_color: str, invert_color: bool = False, vs_label: str = "vs sync lalu"):
    """
    Kotak metrik modern dilengkapi indikator panah naik / turun.
    invert_color=True untuk metrik negatif (misal Defisit/Need Display: turun = hijau, naik = merah).
    """
    if delta_val > 0:
        arrow_icon = "fa-solid fa-arrow-trend-up"
        delta_text = f"+{delta_val:,.1f}{unit_suffix}" if isinstance(delta_val, float) else f"+{delta_val:,}{unit_suffix}"
        badge_color = "#E53E3E" if invert_color else "#10B981"
        badge_bg = "rgba(229, 62, 62, 0.15)" if invert_color else "rgba(16, 185, 129, 0.15)"
    elif delta_val < 0:
        arrow_icon = "fa-solid fa-arrow-trend-down"
        delta_text = f"{delta_val:,.1f}{unit_suffix}" if isinstance(delta_val, float) else f"{delta_val:,}{unit_suffix}"
        badge_color = "#10B981" if invert_color else "#E53E3E"
        badge_bg = "rgba(16, 185, 129, 0.15)" if invert_color else "rgba(229, 62, 62, 0.15)"
    else:
        arrow_icon = "fa-solid fa-minus"
        delta_text = f"0{unit_suffix}"
        badge_color = "#A0AEC0"
        badge_bg = "rgba(160, 174, 192, 0.15)"

    delta_badge = ui.div(
        ui.tags.i(class_=arrow_icon, style=f"margin-right: 4px; font-size: 11px; color: {badge_color};"),
        ui.span(delta_text, style=f"font-size: 11px; font-weight: 800; color: {badge_color};"),
        ui.span(f" {vs_label}", style="font-size: 10px; color: #718096; margin-left: 4px;"),
        style=f"display: inline-flex; align-items: center; background: {badge_bg}; padding: 2px 8px; border-radius: 6px; margin-top: 6px;"
    )

    return ui.div(
        ui.div(title, style="color: #A0AEC0; font-size: 11px; font-weight: bold; margin-bottom: 4px;"),
        ui.div(val_str, style=f"color: {border_color}; font-size: 22px; font-weight: bold; line-height: 1.1;"),
        delta_badge,
        style=f"background: #1A1A1A; padding: 1rem; border-radius: 8px; border-left: 4px solid {border_color}; width: 100%; text-align: center;"
    )

# ==============================================================================
# VIEW BARU: CYCLE COUNT MONITORING (TAB 1 UPLOAD JADWAL + TAB 2 16 METRICS)
# ==============================================================================
def cycle_count_monitoring_view(state: AppState):
    MONTHS = ["Januari", "Februari", "Maret", "April", "Mei", "Juni", "Juli", "Agustus", "September", "Oktober", "November", "Desember"]
    YEARS = [str(y) for y in range(2026, 2031)]
    BRANCHES = ["SURABAYA", "MALANG", "HUB JAKARTA", "SEMARANG", "SIDOARJO", "KEDIRI", "JEMBER"]

    # 🌟 KUNCI ANTI-LONCAT: Baca nilai reaktif secara terisolasi agar navset tab tidak ter-recreate
    with reactive.isolate():
        cur_branch = state.ccm_branch()
        cur_month = state.ccm_month()
        cur_year = state.ccm_year()
        cur_tab1_flt = state.ccm_tab1_filter_status()

    # Filter Global Baris Atas
    filter_bar = ui.div(
        ui.div(
            ui.div(
                ui.span("🏢 Cabang / Branch:", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 2px; display: block;"),
                ui.tags.select(
                    ui.tags.option("-- Pilih Cabang --", value="", selected=(not cur_branch)),
                    *[ui.tags.option(b, value=b, selected=(b == cur_branch)) for b in BRANCHES],
                    id="ccm_filter_branch",
                    onchange="Shiny.setInputValue('change_ccm_branch', this.value, {priority: 'event'})",
                    style="padding: 6px 12px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12px; background: white; cursor: pointer; min-width: 170px;"
                ),
                style="display: flex; flex-direction: column;"
            ),
            ui.div(
                ui.span("📆 Bulan:", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 2px; display: block;"),
                ui.tags.select(
                    ui.tags.option("-- Pilih Bulan --", value="", selected=(not cur_month)),
                    *[ui.tags.option(m, value=m, selected=(m == cur_month)) for m in MONTHS],
                    id="ccm_filter_month",
                    onchange="Shiny.setInputValue('change_ccm_month', this.value, {priority: 'event'})",
                    style="padding: 6px 12px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12px; background: white; cursor: pointer; min-width: 140px;"
                ),
                style="display: flex; flex-direction: column;"
            ),
            ui.div(
                ui.span("🗓️ Tahun:", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 2px; display: block;"),
                ui.tags.select(
                    ui.tags.option("-- Pilih Tahun --", value="", selected=(not cur_year)),
                    *[ui.tags.option(y, value=y, selected=(y == cur_year)) for y in YEARS],
                    id="ccm_filter_year",
                    onchange="Shiny.setInputValue('change_ccm_year', this.value, {priority: 'event'})",
                    style="padding: 6px 12px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12px; background: white; cursor: pointer; min-width: 120px;"
                ),
                style="display: flex; gap: 12px; align-items: flex-end; flex-wrap: wrap;"
            ),
            style="display: flex; gap: 12px; align-items: flex-end; flex-wrap: wrap;"
        ),
        ui.tags.button(
            ui.tags.i(class_="fa-solid fa-arrows-rotate", style="margin-right: 6px;"), "SINKRONISASI MONITORING",
            onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_refresh_ccm_data', Math.random(), {priority: 'event'})",
            style="background: linear-gradient(135deg, #3182CE 0%, #2B6CB0 100%); color: white; border: none; padding: 8px 16px; border-radius: 6px; font-weight: 800; font-size: 12px; cursor: pointer;"
        ),
        style="display: flex; justify-content: space-between; align-items: center; background: white; padding: 1.25rem 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem; flex-wrap: wrap; gap: 10px;"
    )

    # TAB 1: UPLOAD & VERIFIKASI JADWAL (DILENGKAPI PIN SPV LOGISTIC + STATUS ✅/❌ + REALISASI CC)
    tab1_upload = ui.div(
        ui.div(
            ui.div(
                ui.h4("📥 Upload Jadwal Cycle Count Bulanan (Khusus SPV Logistic)", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 4px 0;"),
                ui.p("Format file jadwal matriks kalender atau tabel tanggal target BIN. Akses upload dilindungi PIN SPV Logistic.", style="color: #718096; font-size: 12px; margin: 0;"),
            ),
            ui.download_button(
                "btn_dl_ccm_schedule_template",
                ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px;"), "DOWNLOAD TEMPLATE JADWAL"),
                style="background: #10B981; color: white; border: none; padding: 8px 14px; border-radius: 6px; font-weight: 800; font-size: 12px; cursor: pointer;"
            ),
            style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 1rem; flex-wrap: wrap; gap: 8px;"
        ),
        # 🔒 Gate PIN SPV Logistic (Menampilkan Input PIN jika terkunci, atau Uploader jika terbuka)
        ui.output_ui("ccm_spv_upload_gate_ui"),
        ui.hr(style="margin: 1.5rem 0; border-color: #E2E8F0;"),
        ui.h4("📊 Status Kelengkapan Upload Jadwal Seluruh Cabang", style="font-size: 15px; font-weight: 800; color: #1A202C; margin-bottom: 1rem;"),
        ui.output_ui("ccm_status_cabang_cards_ui"),
        ui.hr(style="margin: 1.5rem 0; border-color: #E2E8F0;"),
        ui.div(
            ui.div(
                ui.h4("📋 Jadwal & Realisasi Cycle Count per BIN", style="font-size: 15px; font-weight: 800; color: #1A202C; margin: 0 0 2px 0;"),
                ui.p("Menampilkan centang (✅) untuk BIN yang sudah di-CC tepat di hari jadwal, tanda silang (❌) untuk yang terlewat, beserta waktu realisasinya.", style="color: #718096; font-size: 12px; margin: 0;")
            ),
            ui.div(
                ui.div(
                    ui.span("🔍 Filter Status:", style="font-size: 11.5px; font-weight: 800; color: #4A5568; margin-right: 6px;"),
                    ui.tags.select(
                        ui.tags.option("SEMUA STATUS", value="SEMUA", selected=(cur_tab1_flt == "SEMUA")),
                        ui.tags.option("✅ SEMUA MATCH (TEPAT + EARLY)", value="MATCH", selected=(cur_tab1_flt == "MATCH")),
                        ui.tags.option("✅ TEPAT JADWAL", value="ON_TIME", selected=(cur_tab1_flt == "ON_TIME")),
                        ui.tags.option("✅ EARLY (LEBIH AWAL)", value="EARLY", selected=(cur_tab1_flt == "EARLY")),
                        ui.tags.option("❌ TERLEWAT (SEMUA)", value="TERLEWAT", selected=(cur_tab1_flt == "TERLEWAT")),
                        ui.tags.option("❌ TERLEWAT (UNMATCH / TELAT)", value="UNMATCH", selected=(cur_tab1_flt == "UNMATCH")),
                        ui.tags.option("❌ TERLEWAT (BELUM CC)", value="BLANK", selected=(cur_tab1_flt == "BLANK")),
                        ui.tags.option("⏳ BELUM JATUH TEMPO", value="UPCOMING", selected=(cur_tab1_flt == "UPCOMING")),
                        id="ccm_tab1_status_filter_select",
                        onchange="Shiny.setInputValue('change_ccm_tab1_status_filter', this.value, {priority: 'event'})",
                        style="padding: 6px 12px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12px; background: white; cursor: pointer;"
                    ),
                    style="display: flex; align-items: center;"
                ),
                ui.tags.button(
                    ui.tags.i(class_="fa-solid fa-trash-can", style="margin-right: 6px;"), 
                    "HAPUS JADWAL BULAN INI",
                    onclick="Shiny.setInputValue('btn_open_del_ccm_schedule_modal', Math.random(), {priority: 'event'})",
                    style="background: #FFF5F5; color: #E53E3E; border: 1.5px solid #FEB2B2; padding: 7px 14px; border-radius: 6px; font-weight: 800; font-size: 12px; cursor: pointer; transition: all 0.2s;"
                ),
                style="display: flex; align-items: center; gap: 10px; flex-wrap: wrap;"
            ),
            style="display: flex; justify-content: space-between; align-items: center; margin-bottom: 0.75rem; flex-wrap: wrap; gap: 8px;"
        ),
        ui.output_ui("ccm_schedule_table_ui"),
        style="padding: 0.5rem 0;"
    )

    # TAB 2: MONITORING DASHBOARD
    tab2_dashboard = ui.div(
        # 🌟 FILTER TANGGAL KHUSUS NET SALES (TRIGGER HANYA SAAT END DATE DIPILIH - Poin 6)
        ui.div(
            ui.div(
                ui.div(
                    ui.tags.i(class_="fa-solid fa-calendar-days", style="color: #3182CE; font-size: 15px; margin-right: 8px;"),
                    ui.span("Filter Periode Khusus Net Sales (Opsional):", style="font-weight: 800; font-size: 12.5px; color: #1A202C;"),
                    style="display: flex; align-items: center;"
                ),
                ui.div(
                    ui.div(
                        ui.span("Tanggal Awal:", style="font-size: 11px; font-weight: 700; color: #4A5568; margin-right: 6px;"),
                        ui.tags.input(
                            type="date", id="ccm_tab2_tgl_start",
                            style="padding: 5px 10px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12px; background: white;"
                        ),
                        style="display: flex; align-items: center;"
                    ),
                    ui.div(
                        ui.span("Tanggal Akhir:", style="font-size: 11px; font-weight: 700; color: #4A5568; margin-left: 10px; margin-right: 6px;"),
                        ui.tags.input(
                            type="date", id="ccm_tab2_tgl_end",
                            onchange="""
                                let s = document.getElementById('ccm_tab2_tgl_start').value;
                                let e = this.value;
                                if (s && e) {
                                    window.showGlobalSpinner();
                                    Shiny.setInputValue('change_ccm_dates_range', {start: s, end: e}, {priority: 'event'});
                                }
                            """,
                            style="padding: 5px 10px; border-radius: 6px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12px; background: white;"
                        ),
                        style="display: flex; align-items: center;"
                    ),
                    ui.tags.button(
                        "🔄 Reset Tanggal",
                        type="button",
                        onclick="""
                            document.getElementById('ccm_tab2_tgl_start').value = '';
                            document.getElementById('ccm_tab2_tgl_end').value = '';
                            window.showGlobalSpinner();
                            Shiny.setInputValue('change_ccm_dates_range', {start: '', end: ''}, {priority: 'event'});
                        """,
                        style="background: #EDF2F7; color: #4A5568; border: 1.5px solid #CBD5E0; border-radius: 6px; font-weight: 700; font-size: 12px; padding: 5px 12px; cursor: pointer; margin-left: 8px;"
                    ),
                    style="display: flex; align-items: center; flex-wrap: wrap; gap: 4px;"
                ),
                style="display: flex; justify-content: space-between; align-items: center; width: 100%; flex-wrap: wrap; gap: 10px;"
            ),
            style="background: #F8FAFC; border: 1.5px solid #CBD5E0; padding: 12px 18px; border-radius: 10px; margin-bottom: 1.25rem;"
        ),
        
        # 16 Metrics Grid
        ui.output_ui("ccm_16_metrics_grid_ui"),
        
        # 🌟 PANEL KETERANGAN DETAIL PENJELASAN (Poin 4)
        ui.output_ui("ccm_explanation_panel_ui"),
        
        style="padding: 0.5rem 0;"
    )

    return ui.div(
        filter_bar,
        ui.navset_card_tab(
            ui.nav_panel("📅 1. UPLOAD & VERIFIKASI JADWAL", tab1_upload, value="TAB_CCM_UPLOAD"),
            ui.nav_panel("📊 2. MONITORING & KPI METRICS", tab2_dashboard, value="TAB_CCM_DASHBOARD"),
            id="ccm_navset_tab"
        ),
        style="width: 100%; padding: 1rem;"
    )

# ==============================================================================
# VIEW: STORE LEADER RTO DECISION (AKUN TOKO)
# ==============================================================================
def store_leader_rto_decision_view(state: AppState):
    branch_choices = ["SEMARANG", "SIDOARJO"]
    cur_branch = state.rto_dec_branch()

    control_section = ui.div(
        ui.div(
            ui.div(
                ui.h4("🎯 Store Leader RTO Decision Maker", style="font-size: 16px; font-weight: 800; color: #1A202C; margin: 0 0 4px 0;"),
                ui.p("Rekomendasi replenishment/RTO otomatis: Membandingkan stok < 2 di cabang target dengan stok Surabaya, memvalidasi kelas perputaran barang (Fast Moving), dan menghitung alokasi proporsional 1:3.", style="color: #718096; font-size: 12.5px; margin: 0;"),
            ),
            style="margin-bottom: 1.25rem;"
        ),
        ui.div(
            # 1. Filter Cabang
            ui.div(
                ui.span("🏢 Pilih Cabang Tujuan RTO:", style="font-size: 12px; font-weight: 800; color: #1A202C; margin-bottom: 4px; display: block;"),
                ui.tags.select(
                    ui.tags.option("-- Silakan Pilih Cabang Tujuan --", value="", selected=(not cur_branch or cur_branch == "")),
                    *[ui.tags.option(b, value=b, selected=(b == cur_branch)) for b in branch_choices],
                    id="rto_dec_branch_select",
                    onchange="Shiny.setInputValue('change_rto_dec_branch', this.value, {priority: 'event'})",
                    style="width: 100%; padding: 10px 14px; background: white; border: 2px solid #CBD5E0; border-radius: 8px; font-weight: 800; font-size: 13px; cursor: pointer;"
                ),
                style="flex: 1; min-width: 220px;"
            ),
            # 2. Uploader File ToC
            custom_uploader_box("uploader_rto_toc", "📥 Upload File ToC (Kolom B: Last_ToC, Kolom G: Article Name)"),
            style="display: flex; gap: 1rem; width: 100%; flex-wrap: wrap; margin-bottom: 1rem;"
        ),
        # 🌟 DROPDOWN FILTER SUB KATEGORI (MUNCUL OTOMATIS SETELAH DIPROSES)
        ui.output_ui("rto_dec_sub_filter_ui"),
        ui.output_ui("rto_dec_action_btn_ui"),
        style="background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.5rem; box-shadow: 0 2px 8px rgba(0,0,0,0.02);"
    )

    return ui.div(
        control_section,
        ui.output_ui("rto_dec_results_container"),
        style="width: 100%; padding: 1rem;"
    )

# ==============================================================================
# VIEW: RELOC KOLI TO KOLI (GOOGLE SPREADSHEET + DELTA VS PREV)
# ==============================================================================
def reloc_koli_to_koli_view(state: AppState):
    with reactive.isolate():
        cur_branch = state.rk_filter_branch()
        cur_type = state.rk_filter_type()

    top_bar = ui.div(
        ui.div(
            ui.div(
                ui.h4("📦 Reloc Koli to Koli Analyzer", style="font-size: 16px; font-weight: 800; color: #1A202C; margin: 0 0 4px 0;"),
                ui.p(
                    "Sumber Data: Google Spreadsheet (STOCK SURABAYA, STOCK ONLINE HUB SBY & PREV). "
                    "Validasi BIN KL1 (Wajib Genap 6) & KL2 (Wajib Genap 12).",
                    style="color: #718096; font-size: 12.5px; margin: 0;"
                ),
            ),
            ui.tags.button(
                ui.tags.span(ui.tags.i(class_="fa-solid fa-file-excel", style="margin-right: 6px; font-size: 14px;"), "SYNC DATA SPREADSHEET"),
                onclick="window.showGlobalSpinner(); Shiny.setInputValue('btn_sync_reloc_koli', Math.random(), {priority: 'event'});",
                style="background: linear-gradient(135deg, #10B981 0%, #059669 100%); color: white; font-weight: 800; border: none; padding: 10px 18px; border-radius: 8px; cursor: pointer; font-size: 13px; box-shadow: 0 4px 12px rgba(16, 185, 129, 0.3);"
            ),
            style="display: flex; justify-content: space-between; align-items: center; width: 100%; flex-wrap: wrap; gap: 10px; margin-bottom: 1rem;"
        ),
        ui.div(
            ui.div(
                ui.span("🏢 Filter Cabang:", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 3px; display: block;"),
                ui.tags.select(
                    ui.tags.option("SEMUA (JEZ SBY + ONLINE HUB SBY)", value="SEMUA", selected=(cur_branch == "SEMUA")),
                    ui.tags.option("JEZ SURABAYA", value="JEZ SURABAYA", selected=(cur_branch == "JEZ SURABAYA")),
                    ui.tags.option("ONLINE HUB SURABAYA", value="ONLINE HUB SURABAYA", selected=(cur_branch == "ONLINE HUB SURABAYA")),
                    id="rk_filter_branch_select",
                    onchange="Shiny.setInputValue('change_rk_branch', this.value, {priority: 'event'})",
                    style="padding: 8px 12px; border-radius: 8px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12.5px; background: white; cursor: pointer; min-width: 240px;"
                ),
                style="flex: 1; min-width: 220px;"
            ),
            ui.div(
                ui.span("📦 Filter Tipe Koli:", style="font-size: 11px; font-weight: 800; color: #4A5568; margin-bottom: 3px; display: block;"),
                ui.tags.select(
                    ui.tags.option("SEMUA TIPE (KL1 & KL2)", value="SEMUA", selected=(cur_type == "SEMUA")),
                    ui.tags.option("KL1 (Wajib Genap 6)", value="KL1", selected=(cur_type == "KL1")),
                    ui.tags.option("KL2 (Wajib Genap 12)", value="KL2", selected=(cur_type == "KL2")),
                    id="rk_filter_type_select",
                    onchange="Shiny.setInputValue('change_rk_type', this.value, {priority: 'event'})",
                    style="padding: 8px 12px; border-radius: 8px; border: 1.5px solid #CBD5E0; font-weight: 700; font-size: 12.5px; background: white; cursor: pointer; min-width: 220px;"
                ),
                style="flex: 1; min-width: 220px;"
            ),
            style="display: flex; gap: 1rem; flex-wrap: wrap; width: 100%;"
        ),
        style="background: white; padding: 1.5rem; border-radius: 12px; border: 1px solid #E2E8F0; margin-bottom: 1.25rem; box-shadow: 0 2px 8px rgba(0,0,0,0.02);"
    )

    return ui.div(
        top_bar,
        ui.output_ui("reloc_koli_results_container"),
        style="width: 100%; padding: 1rem;"
    )

def menu_item(label: str, target_menu: str, current_menu: str):
    import re
    is_active = (current_menu == target_menu)
    bg_style = (
        "background: linear-gradient(135deg, #E50914 0%, #B20710 100%); color: #FFFFFF; font-weight: 700; box-shadow: 0 4px 12px rgba(229, 9, 20, 0.4);"
        if is_active else 
        "background: transparent; color: #CBD5E0; font-weight: 500;"
    )
    
    slug = re.sub(r'[^a-zA-Z0-9]+', '-', target_menu).strip('-').lower()
    
    # Panggil fungsi navigasi dengan fallback langsung ke Shiny jika fungsi JS belum ter-load
    onclick_js = f"""
        if (typeof window.setMenuRoute === 'function') {{
            window.setMenuRoute('{target_menu}', '{slug}');
        }} else if (window.Shiny) {{
            Shiny.setInputValue('select_menu_item', '{target_menu}', {{priority: 'event'}});
        }}
    """
    
    return ui.tags.button(
        label, 
        type="button",
        onclick=onclick_js, 
        style=f"width: 100%; text-align: left; padding: 0.5rem 0.75rem; margin-bottom: 3px; border-radius: 6px; font-size: 0.85rem; border: none; cursor: pointer; justify-content: flex-start; transition: all 0.2s ease; {bg_style}"
    )

def section_dropdown_header(title: str, dropdown_key: str, is_open: bool):
    icon_tag = "fa-chevron-down" if is_open else "fa-chevron-right"
    return ui.tags.div(ui.tags.span(title, style="font-size: 11px; font-weight: bold; color: #FFFFFF; letter-spacing: 0.05em;"), ui.tags.i(class_=f"fa-solid {icon_tag}", style="font-size: 12px; color: #FFFFFF;"), onclick=f"Shiny.setInputValue('toggle_dropdown_section', '{dropdown_key}', {{priority: 'event'}})", style="display: flex; justify-content: space-between; align-items: center; width: 100%; padding: 0.5rem 0.6rem; border-radius: 6px; cursor: pointer; background: rgba(255, 255, 255, 0.05); margin-top: 0.8rem; margin-bottom: 0.3rem;")

def sidebar(state: AppState):
    cur_menu = state.main_menu()
    if not state.sidebar_open():
        return ui.div(ui.tags.button(ui.tags.i(class_="fa-solid fa-bars", style="font-size: 18px; color: #FFFFFF;"), onclick="Shiny.setInputValue('btn_toggle_sidebar', Math.random(), {priority: 'event'})", style="background: transparent; border: none; cursor: pointer; padding: 0.5rem; border-radius: 6px;"), style="width: 60px; min-width: 60px; padding: 1rem 0.5rem; background: #111318; border-right: 1px solid #2D3748; height: 100vh; display: flex; flex-direction: column; align-items: center;")

    monitoring_items = state.get_menu_monitoring()
    target_items = state.get_menu_target()  # 👈 Otomatis [] jika bukan Admin/DC
    auditor_items = state.get_menu_auditor()
    operational_items = state.get_menu_operational()
    inventory_items = state.get_menu_inventory()
    extras_items = state.get_menu_extras()

    sections = []

    # 1. MONITORING TETAP PALING AWAL
    if monitoring_items:
        sections.append(
            ui.div(
                section_dropdown_header("WAREHOUSE MONITORING", "monitoring", state.dropdown_monitoring()), 
                ui.div(
                    *[menu_item(item, item, cur_menu) for item in monitoring_items], 
                    style="width: 100%; padding-left: 0.5rem; display: flex; flex-direction: column;" if state.dropdown_monitoring() else "display: none;"
                ), 
                style="width: 100%;"
            )
        )

    # 2. TARGET HANYA DITAMBAHKAN JIKA ADA AKSES (ADMIN / DC)
    if target_items:
        sections.append(
            ui.div(
                section_dropdown_header("TARGET", "target", state.dropdown_target()), 
                ui.div(
                    *[menu_item(item, item, cur_menu) for item in target_items], 
                    style="width: 100%; padding-left: 0.5rem; display: flex; flex-direction: column;" if state.dropdown_target() else "display: none;"
                ), 
                style="width: 100%;"
            )
        )

    if auditor_items:
        sections.append(
            ui.div(
                section_dropdown_header("WAREHOUSE AUDITOR", "auditor", state.dropdown_auditor()), 
                ui.div(
                    *[menu_item(item, item, cur_menu) for item in auditor_items], 
                    style="width: 100%; padding-left: 0.5rem; display: flex; flex-direction: column;" if state.dropdown_auditor() else "display: none;"
                ), 
                style="width: 100%;"
            )
        )

    if operational_items:
        sections.append(
            ui.div(
                section_dropdown_header("OPERATIONAL", "operational", state.dropdown_operational()), 
                ui.div(
                    *[menu_item(item, item, cur_menu) for item in operational_items], 
                    style="width: 100%; padding-left: 0.5rem; display: flex; flex-direction: column;" if state.dropdown_operational() else "display: none;"
                ), 
                style="width: 100%;"
            )
        )

    if inventory_items:
        sections.append(
            ui.div(
                section_dropdown_header("INVENTORY", "inventory", state.dropdown_inventory()), 
                ui.div(
                    *[menu_item(item, item, cur_menu) for item in inventory_items], 
                    style="width: 100%; padding-left: 0.5rem; display: flex; flex-direction: column;" if state.dropdown_inventory() else "display: none;"
                ), 
                style="width: 100%;"
            )
        )

    if extras_items:
        sections.append(
            ui.div(
                section_dropdown_header("EXTRAS", "extras", state.dropdown_extras()), 
                ui.div(
                    *[menu_item(item, item, cur_menu) for item in extras_items], 
                    style="width: 100%; padding-left: 0.5rem; display: flex; flex-direction: column;" if state.dropdown_extras() else "display: none;"
                ), 
                style="width: 100%;"
            )
        )

    return ui.div(
        ui.div(
            ui.div(
                ui.div(
                    ui.tags.i(class_="fa-solid fa-boxes-stacked", style="color: #FFFFFF; font-size: 18px;"),
                    style="""
                        width: 38px; height: 38px; 
                        background: linear-gradient(135deg, #E50914 0%, #B20710 100%); 
                        border-radius: 8px; display: flex; align-items: center; justify-content: center; 
                        box-shadow: 0 4px 12px rgba(229, 9, 20, 0.4); flex-shrink: 0;
                    """
                ),
                ui.div(ui.span("ZKN LOGISTIC", style="color: #E50914; font-weight: 900; font-size: 14px; letter-spacing: 0.5px; line-height: 1.2;"), ui.span("WAREHOUSE SYSTEM", style="color: #FFFFFF; font-weight: 700; font-size: 10px; letter-spacing: 1.5px; opacity: 0.9;"), style="display: flex; flex-direction: column; justify-content: center;"),
                style="display: flex; align-items: center; gap: 10px;"
            ),
            ui.tags.button(ui.tags.i(class_="fa-solid fa-angles-left", style="font-size: 14px; color: #CBD5E0;"), onclick="Shiny.setInputValue('btn_toggle_sidebar', Math.random(), {priority: 'event'})", style="background: transparent; border: none; cursor: pointer; padding: 6px; border-radius: 4px; display: flex; align-items: center;"),
            style="display: flex; justify-content: space-between; width: 100%; align-items: center; margin-bottom: 0.8rem; padding-bottom: 0.6rem; border-bottom: 1px solid rgba(255, 255, 255, 0.08);"
        ),
        ui.div(
            *sections,
            style="width: 100%; flex: 1; overflow-y: auto; padding-right: 4px;"
        ),
        ui.div(ui.tags.button(ui.tags.span(ui.tags.i(class_="fa-solid fa-right-from-bracket", style="margin-right: 8px; font-size: 14px;"), ui.span("Logout Sistem", style="font-weight: bold; font-size: 13px;")), onclick="Shiny.setInputValue('btn_execute_logout', Math.random(), {priority: 'event'})", class_="btn-red-gradient", style="width: 100%; padding: 0.5rem; border-radius: 6px; display: flex; align-items: center; justify-content: center;"), style="width: 100%; padding-top: 0.8rem; border-top: 1px solid rgba(255, 255, 255, 0.1); margin-top: auto;"),
        style="width: 280px; min-width: 280px; padding: 1rem; background: linear-gradient(180deg, #111318 0%, #1A1D24 50%, #0D0F12 100%); border-right: 1px solid #2D3748; height: 100vh; display: flex; flex-direction: column; align-items: flex-start;"
    )

def login_page():
    bg_img = "https://fanzsmghhbefhhaicrok.supabase.co/storage/v1/object/public/assets/login_bg.png"

    return ui.div(
        # ======================================================================
        # SISI KIRI: SHOWCASE GAMBAR (BERSIH DARI TULISAN PT DI ATAS)
        # ======================================================================
        ui.div(
            # Overlay Konten di Atas Gambar (Teks Tagline & Badges di Kiri Bawah)
            ui.div(
                ui.div(
                    ui.div(
                        ui.span("WAREHOUSE MANAGEMENT SYSTEM", style="color: #C5A059; font-size: 11px; font-weight: 800; letter-spacing: 2px; text-transform: uppercase; margin-bottom: 6px; display: block;"),
                        ui.h1("Warehouse Retail Supporting Tools", style="color: #FFFFFF; font-size: 32px; font-weight: 900; line-height: 1.2; margin-bottom: 12px; text-shadow: 0 2px 10px rgba(0,0,0,0.5);"),
                        style="margin-bottom: 1rem;"
                    ),
                    # Badges / Pill Tags
                    ui.div(
                        ui.span(ui.tags.i(class_="fa-solid fa-bolt", style="color: #10B981; margin-right: 6px;"), "Control Area", style="background: rgba(16, 185, 129, 0.15); border: 1px solid rgba(16, 185, 129, 0.3); color: #A7F3D0; font-size: 11.5px; font-weight: 700; padding: 6px 12px; border-radius: 20px;"),
                        ui.span(ui.tags.i(class_="fa-solid fa-chart-line", style="color: #38BDF8; margin-right: 6px;"), "Analytic Process", style="background: rgba(56, 189, 248, 0.15); border: 1px solid rgba(56, 189, 248, 0.3); color: #BAE6FD; font-size: 11.5px; font-weight: 700; padding: 6px 12px; border-radius: 20px;"),
                        ui.span(ui.tags.i(class_="fa-solid fa-shield-halved", style="color: #F59E0B; margin-right: 6px;"), "Operational Process", style="background: rgba(245, 158, 11, 0.15); border: 1px solid rgba(245, 158, 11, 0.3); color: #FDE68A; font-size: 11.5px; font-weight: 700; padding: 6px 12px; border-radius: 20px;"),
                        style="display: flex; gap: 10px; flex-wrap: wrap;"
                    )
                ),
                style="position: relative; z-index: 2; height: 100%; display: flex; flex-direction: column; padding: 3.5rem 3rem; justify-content: flex-end;"
            ),
            # Efek Gradasi (Menyatu Mulus ke #0E1015 di Sisi Kanan)
            style=f"""
                flex: 1.35;
                height: 100vh;
                position: relative;
                background-image: 
                    linear-gradient(to right, rgba(14, 16, 21, 0.25) 0%, rgba(14, 16, 21, 0.55) 60%, rgba(14, 16, 21, 0.95) 88%, #0E1015 100%),
                    linear-gradient(to top, rgba(14, 16, 21, 0.85) 0%, transparent 45%),
                    url('{bg_img}');
                background-size: cover;
                background-position: center;
                background-repeat: no-repeat;
                display: flex;
            """,
            class_="login-showcase-panel"
        ),

        # ======================================================================
        # SISI KANAN: DEDICATED AUTH PANEL (MEMUAT TULISAN PT ZONA KARYA NUSANTARA)
        # ======================================================================
        ui.div(
            ui.div(
                # 🌟 LOGO & BRANDING PT PINDAH KE SINI 🌟
                ui.div(
                    ui.div(
                        ui.tags.i(class_="fa-solid fa-boxes-stacked", style="color: #FFFFFF; font-size: 18px;"),
                        style="width: 42px; height: 42px; background: linear-gradient(135deg, #E50914 0%, #B20710 100%); border-radius: 10px; display: flex; align-items: center; justify-content: center; box-shadow: 0 4px 12px rgba(229, 9, 20, 0.4); margin-right: 12px; flex-shrink: 0;"
                    ),
                    ui.div(
                        ui.h4("PT ZONA KARYA NUSANTARA", style="color: #FFFFFF; font-weight: 900; font-size: 14px; margin: 0; letter-spacing: 0.8px; line-height: 1.2;"),
                        ui.span("LOGISTIC DISTRIBUTION CENTER", style="color: #E50914; font-weight: 800; font-size: 10px; letter-spacing: 1.5px; margin-top: 2px;"),
                        style="display: flex; flex-direction: column;"
                    ),
                    style="display: flex; align-items: center; margin-bottom: 1.25rem; padding-bottom: 1rem; border-bottom: 1px solid rgba(255, 255, 255, 0.08);"
                ),

                # Header Sub-Title Login
                ui.div(
                    ui.div(
                        ui.div(style="width: 6px; height: 26px; background: #E50914; border-radius: 4px; margin-right: 10px;"),
                        ui.div(
                            ui.h3("Welcome", style="color: #FFFFFF; font-size: 18px; font-weight: 800; margin: 0; line-height: 1.2;"),
                            ui.span("Login with your account", style="color: #A0AEC0; font-size: 12px; font-weight: 500;"),
                            style="display: flex; flex-direction: column;"
                        ),
                        style="display: flex; align-items: center; margin-bottom: 1.25rem;"
                    )
                ),

                # Form Input: Username
                ui.div(
                    ui.span("USERNAME", style="font-size: 11px; font-weight: 700; color: #CBD5E0; letter-spacing: 0.8px; margin-bottom: 6px; display: block;"),
                    ui.div(
                        ui.tags.i(class_="fa-solid fa-user", style="position: absolute; left: 14px; top: 14px; color: #718096; font-size: 14px;"),
                        ui.tags.input(
                            id="login_username_field",
                            type="text",
                            placeholder="Username...",
                            onkeydown="if (event.key === 'Enter') document.getElementById('btn_sign_in').click();",
                            style="background: #1A1D24; border: 1.5px solid #2D3748; color: #FFFFFF; border-radius: 8px; padding: 0.75rem 1rem 0.75rem 2.5rem; width: 100%; outline: none; font-size: 13.5px; transition: border-color 0.2s ease;"
                        ),
                        style="position: relative; width: 100%;"
                    ),
                    style="margin-bottom: 1.25rem;"
                ),

                # Form Input: Password
                ui.div(
                    ui.span("PASSWORD", style="font-size: 11px; font-weight: 700; color: #CBD5E0; letter-spacing: 0.8px; margin-bottom: 6px; display: block;"),
                    ui.div(
                        ui.tags.i(class_="fa-solid fa-lock", style="position: absolute; left: 14px; top: 14px; color: #718096; font-size: 14px;"),
                        ui.tags.input(
                            id="login_password_field",
                            type="password",
                            placeholder="Password...",
                            onkeydown="if (event.key === 'Enter') document.getElementById('btn_sign_in').click();",
                            style="background: #1A1D24; border: 1.5px solid #2D3748; color: #FFFFFF; border-radius: 8px; padding: 0.75rem 1rem 0.75rem 2.5rem; width: 100%; outline: none; font-size: 13.5px; transition: border-color 0.2s ease;"
                        ),
                        style="position: relative; width: 100%;"
                    ),
                    style="margin-bottom: 1.75rem;"
                ),

                # Tombol Masuk Red Gradient
                ui.tags.button(
                    ui.tags.span(
                        ui.span("SIGN IN TO SYSTEM", style="margin-right: 8px; letter-spacing: 0.5px;"),
                        ui.tags.i(class_="fa-solid fa-arrow-right")
                    ),
                    id="btn_sign_in",
                    onclick="Shiny.setInputValue('btn_submit_login', {user: document.getElementById('login_username_field').value, pass: document.getElementById('login_password_field').value}, {priority: 'event'})",
                    class_="btn-red-gradient",
                    style="width: 100%; height: 46px; font-size: 13.5px; font-weight: 800; border-radius: 8px; cursor: pointer; display: flex; align-items: center; justify-content: center; box-shadow: 0 4px 15px rgba(229, 9, 20, 0.4);"
                ),

                # Footer Bawah Card
                ui.div(
                    ui.span("• Warehouse Management Tools v2.0", style="color: #718096; font-size: 11px;"),
                    style="display: flex; align-items: center; justify-content: center; margin-top: 1.5rem;"
                ),
                style="""
                    width: 100%;
                    max-width: 420px;
                    background: #14161D;
                    border: 1px solid #282C37;
                    border-radius: 16px;
                    padding: 2.25rem 2rem;
                    box-shadow: 0 20px 40px rgba(0, 0, 0, 0.6);
                """
            ),
            # CSS Kontainer Sisi Kanan
            style="""
                flex: 1;
                min-width: 440px;
                max-width: 520px;
                height: 100vh;
                background-color: #0E1015;
                display: flex;
                align-items: center;
                justify-content: center;
                padding: 2rem;
                border-left: 1px solid #20242F;
                box-shadow: -10px 0 30px rgba(0,0,0,0.5);
                z-index: 5;
            """,
            class_="login-form-panel"
        ),
        # Wrapper Full Screen
        style="""
            display: flex;
            width: 100vw;
            height: 100vh;
            background-color: #0E1015;
            overflow: hidden;
            margin: 0;
            padding: 0;
        """
    )

def global_header(state: AppState):
    return ui.div(
        ui.div(ui.div(style="width: 10px; height: 32px; background: #E50914; border-radius: 4px; margin-right: 12px;"), ui.div(ui.h3(state.main_menu(), style="font-size: 18px; color: #111111; font-weight: 800; margin: 0; line-height: 1.2;"), ui.span(f"Logged in as: {state.user_display_name()} ({state.role()})", style="font-size: 12px; color: #4A5568;"), style="display: flex; flex-direction: column; align-items: flex-start;"), style="display: flex; align-items: center;"),
        ui.div(
            ui.tags.button(ui.tags.i(class_="fa-solid fa-bullhorn", style="margin-right: 6px; color: #1A202C; font-size: 14px;"), "Panduan & Logic", onclick="Shiny.setInputValue('btn_open_panduan_modal', Math.random(), {priority: 'event'})", style="background: #E2E8F0; color: #1A202C; border: none; padding: 6px 14px; border-radius: 6px; font-weight: bold; cursor: pointer; font-size: 13px;"
            ),
            ui.div(
                ui.div(
                    # --- TITIK HIJAU BERKEDIP ---
                    ui.div(
                        style="width: 8px; height: 8px; background: #10B981; border-radius: 50%; margin-right: 6px; animation: blinkAnimation 1.5s infinite ease-in-out;",
                        class_="blink-online"
                    ),
                    ui.span("ONLINE", style="font-size: 12px; font-weight: 800; color: #065F46;"),
                    style="display: flex; align-items: center;"
                ),
                ui.div(
                    ui.span(str(state.login_timestamp_ms()), id="login-time-store", style="display: none;"),
                    ui.tags.i(class_="fa-regular fa-clock", style="font-size: 12px; color: #4A5568; margin-right: 4px;"),
                    ui.span("00:00:00", id="live-timer", style="color: #4A5568; font-weight: bold; font-size: 12px; font-family: monospace;"),
                    style="display: flex; align-items: center; justify-content: center;"
                ),
                style="display: flex; flex-direction: column; align-items: center; gap: 2px;"
            ),
            style="display: flex; align-items: center; gap: 1.25rem;"
        ),
        style="padding: 12px 20px; background: #D1FAE5; border: 1.5px solid #A7F3D0; border-radius: 16px; display: flex; justify-content: space-between; align-items: center; width: 100%; margin-bottom: 1rem;"
    )
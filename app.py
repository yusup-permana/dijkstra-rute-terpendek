"""Aplikasi Web Interaktif Pencarian Rute Terpendek (Dijkstra vs BFS).

Tugas UAS Desain dan Analisis Algoritma:
- Antarmuka modern 2 kolom ala Google Maps: Panel kontrol & analisis di kiri,
  peta interaktif penuh di kanan.
- Mode Utama (Cari Lokasi): Ketik bebas Lokasi Awal & Lokasi Tujuan (atau pakai
  tombol Lokasi Saya), pilih moda kendaraan, lalu bandingkan Algoritma Dijkstra vs BFS.
- Mode Alternatif (Klik di Peta): Klik bebas 2 titik di mana saja pada peta (atau
  jadikan Lokasi Saya sebagai asal lalu klik tujuan) untuk menghitung rute secara otomatis.
"""

import html
import math

from branca.element import MacroElement, Template
import folium
from folium.plugins import LocateControl
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import streamlit as st
from streamlit_folium import st_folium
from streamlit_js_eval import get_geolocation
from streamlit_searchbox import st_searchbox

from algorithms.bfs import bfs
from algorithms.dijkstra import dijkstra
from utils.map_loader import (
    VEHICLE_MODES,
    estimate_duration_minutes,
    get_graph_stats,
    get_nearest_node,
    get_path_coords,
    get_route_scale_info,
    get_route_streets,
    haversine_distance_m,
    load_map_between_points,
    search_place,
)


# Konfigurasi halaman Streamlit (harus menjadi perintah Streamlit pertama)
st.set_page_config(
    page_title="Peta Rute Terpendek - Dijkstra vs BFS",
    page_icon="🗺️",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Koordinat default peta awal (Bandung, Indonesia) sebelum lokasi dipilih
DEFAULT_CENTER_LAT = -6.9147
DEFAULT_CENTER_LON = 107.6098

MODE_SEARCH = "Cari Lokasi"
MODE_CLICK = "Klik di Peta"

# Pilihan moda kendaraan compact bergaya Google Maps
VEHICLE_DISPLAY_LABELS = {
    "mobil": "🚗 Mobil",
    "motor": "🏍️ Motor",
    "sepeda": "🚲 Sepeda",
    "jalan_kaki": "🚶 Jalan Kaki",
}

VEHICLE_HINTS = {
    "mobil": "Jalur kendaraan • Termasuk jalan tol",
    "motor": "Rute non-tol",
    "sepeda": "Rute non-tol • Jalur sepeda",
    "jalan_kaki": "Rute non-tol • Pejalan kaki",
}


def inject_google_maps_css(ui_theme="Terang", panel_open=True):
    """Menyuntikkan CSS split-view menyatu ala Google Maps responsif 100vh untuk tema Terang & Gelap."""
    is_dark = ui_theme == "Gelap"
    map_card_height = "100vh" if panel_open else "calc(100vh - 48px)"
    map_iframe_height = "100vh" if panel_open else "calc(100vh - 48px)"
    t = (
        {
            "app_bg": "#131314",
            "card_bg": "#1E1F20",
            "surface_bg": "#242628",
            "surface_deep": "#18191A",
            "border": "#333538",
            "border_dashed": "#44474B",
            "divider": "#2D2F33",
            "text_primary": "#E8EAED",
            "text_secondary": "#9AA0A6",
            "field_label": "#DADCE0",
            "panel_shadow": "2px 0 12px rgba(0, 0, 0, 0.42)",
            "btn_disabled_bg": "#2B4366",
            "btn_disabled_text": "#9AA0A6",
            "sec_bg": "#282A2C",
            "sec_border": "#3C4043",
            "sec_text": "#E8EAED",
            "sec_hover_bg": "#33363A",
            "sec_hover_border": "#5F6368",
            "sec_hover_text": "#8AB4F8",
            "seg_bg": "#2A2B2E",
            "seg_border": "#3C4043",
            "seg_text": "#C4C7C5",
            "seg_hover_bg": "#33363A",
            "seg_hover_text": "#E8EAED",
            "seg_active_bg": "#1E3A5F",
            "seg_active_text": "#8AB4F8",
            "seg_active_border": "#4C8DF6",
            "tab_active": "#8AB4F8",
            "tab_highlight": "#4C8DF6",
            "tab_border": "#333538",
            "badge_bg": "#1E3A5F",
            "badge_text": "#8AB4F8",
            "savings_bg": "#173322",
            "savings_text": "#81C995",
            "savings_border": "#265338",
            "neutral_bg": "#1E3A5F",
            "neutral_text": "#8AB4F8",
            "neutral_border": "#2D5282",
            "algo_card_bg": "#242628",
            "dijk_tag_bg": "#1E3A5F",
            "dijk_tag_text": "#8AB4F8",
            "bfs_tag_bg": "#3D2614",
            "bfs_tag_text": "#FDBA74",
            "eta_dijk": "#8AB4F8",
            "eta_bfs": "#FB923C",
            "street_num_bg": "#1E3A5F",
            "street_num_text": "#8AB4F8",
        }
        if is_dark
        else {
            "app_bg": "#F8F9FA",
            "card_bg": "#FFFFFF",
            "surface_bg": "#F8F9FA",
            "surface_deep": "#F8F9FA",
            "border": "#E0E3E7",
            "border_dashed": "#DADCE0",
            "divider": "#ECEFF1",
            "text_primary": "#202124",
            "text_secondary": "#5F6368",
            "field_label": "#3C4043",
            "panel_shadow": "2px 0 10px rgba(0, 0, 0, 0.08)",
            "btn_disabled_bg": "#AECBFA",
            "btn_disabled_text": "#FFFFFF",
            "sec_bg": "#FFFFFF",
            "sec_border": "#DADCE0",
            "sec_text": "#202124",
            "sec_hover_bg": "#F1F3F4",
            "sec_hover_border": "#BDC1C6",
            "sec_hover_text": "#1A73E8",
            "seg_bg": "#FFFFFF",
            "seg_border": "#DADCE0",
            "seg_text": "#3C4043",
            "seg_hover_bg": "#F1F3F4",
            "seg_hover_text": "#202124",
            "seg_active_bg": "#E8F0FE",
            "seg_active_text": "#1A73E8",
            "seg_active_border": "#1A73E8",
            "tab_active": "#1A73E8",
            "tab_highlight": "#1A73E8",
            "tab_border": "#E0E3E7",
            "badge_bg": "#E8F0FE",
            "badge_text": "#1967D2",
            "savings_bg": "#E6F4EA",
            "savings_text": "#137333",
            "savings_border": "#CEEAD6",
            "neutral_bg": "#E8F0FE",
            "neutral_text": "#1967D2",
            "neutral_border": "#D2E3FC",
            "algo_card_bg": "#FFFFFF",
            "dijk_tag_bg": "#E8F0FE",
            "dijk_tag_text": "#1A73E8",
            "bfs_tag_bg": "#FFF7ED",
            "bfs_tag_text": "#C2410C",
            "eta_dijk": "#1A73E8",
            "eta_bfs": "#EA580C",
            "street_num_bg": "#E8F0FE",
            "street_num_text": "#1A73E8",
        }
    )

    dark_overrides = (
        """
        .stApp p, .stApp label, .stApp [data-testid="stCheckbox"] span,
        .stApp [data-testid="stCaptionContainer"] {
            color: #E8EAED !important;
        }
        .stApp [data-testid="stCaptionContainer"] p {
            color: #9AA0A6 !important;
        }
        /* Ikon bantuan (?) dan ikon sekunder terang agar mudah dibaca di Mode Gelap */
        [data-testid="stTooltipHoverTarget"] svg,
        [data-testid="stTooltipIcon"] svg,
        .stTooltipIcon svg {
            color: #9AA0A6 !important;
            fill: #9AA0A6 !important;
            stroke: #9AA0A6 !important;
        }
        [data-testid="stTooltipHoverTarget"]:hover svg {
            color: #E8EAED !important;
            fill: #E8EAED !important;
            stroke: #E8EAED !important;
        }
        /* Checkbox aksen biru Google Maps (bukan merah bawaan Streamlit) */
        [data-testid="stCheckbox"] label span[data-checked="true"],
        [data-testid="stCheckbox"] [aria-checked="true"] {
            background-color: #1A73E8 !important;
            border-color: #1A73E8 !important;
        }
        /* Latar iframe searchbox menyatu dengan kartu gelap */
        iframe[title*="streamlit_searchbox"],
        iframe[title*="searchbox"] {
            background-color: #1E1F20 !important;
            border-radius: 8px !important;
        }
        div[data-testid="stExpander"] {
            background-color: #242628 !important;
            border-color: #333538 !important;
            color: #E8EAED !important;
        }
        """
        if is_dark
        else ""
    )

    st.markdown(
        f"""
        <style>
        /* Latar halaman sesuai tema aktif & cegah scrollbar ganda pada halaman utama */
        html, body, .stApp, [data-testid="stAppViewContainer"] {{
            background-color: {t["app_bg"]};
            color: {t["text_primary"]};
            height: 100vh !important;
            max-height: 100vh !important;
            overflow: hidden !important;
        }}

        /* Sembunyikan ruang header kosong, toolbar deploy, dekorasi, footer bawaan, & sidebar */
        [data-testid="stHeader"],
        header[data-testid="stHeader"],
        [data-testid="stToolbar"],
        [data-testid="stDecoration"] {{
            display: none !important;
            height: 0 !important;
        }}
        [data-testid="stStatusWidget"],
        [data-testid="stSidebar"],
        [data-testid="collapsedControl"],
        [data-testid="stSidebarCollapsedControl"],
        #MainMenu,
        footer {{
            display: none !important;
        }}

        /* Paksa nol padding & margin penuh edge-to-edge untuk split-view Google Maps */
        .stMainBlockContainer,
        [data-testid="stMainBlockContainer"],
        .block-container {{
            max-width: 100% !important;
            width: 100% !important;
            padding: 0 !important;
            margin: 0 !important;
        }}
        [data-testid="stMainBlockContainer"] > div[data-testid="stVerticalBlock"],
        [data-testid="stMainBlockContainer"] > div > div[data-testid="stVerticalBlock"] {{
            gap: 0 !important;
            padding: 0 !important;
            margin: 0 !important;
        }}
        .st-key-gm_left_panel [data-testid="stVerticalBlock"] {{
            gap: 0.5rem;
        }}

        /* Satukan panel kiri & peta kanan tanpa celah/gap/padding di antara keduanya */
        div[data-testid="stHorizontalBlock"]:has(.st-key-gm_left_panel) {{
            gap: 0 !important;
            column-gap: 0 !important;
            row-gap: 0 !important;
            padding: 0 !important;
            margin: 0 !important;
            width: 100% !important;
        }}
        div[data-testid="stHorizontalBlock"]:has(.st-key-gm_left_panel) > div[data-testid="stColumn"] {{
            padding: 0 !important;
            margin: 0 !important;
        }}
        div[data-testid="stHorizontalBlock"]:has(.st-key-gm_left_panel) > div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"],
        div[data-testid="stHorizontalBlock"]:has(.st-key-gm_left_panel) > div[data-testid="stColumn"] > div[data-testid="stLayoutWrapper"],
        div[data-testid="stHorizontalBlock"]:has(.st-key-gm_left_panel) > div[data-testid="stColumn"] > div[data-testid="stVerticalBlock"] > div[data-testid="stElementContainer"] {{
            padding: 0 !important;
            margin: 0 !important;
            gap: 0 !important;
        }}

        /* Nol-kan ruang vertikal untuk blok style & iframe geolocation agar nol celah di atas/bawah */
        div[data-testid="stElementContainer"]:has(style),
        div.element-container:has(style),
        div[data-testid="stElementContainer"]:has(iframe[title*="streamlit_js_eval"]),
        div.element-container:has(iframe[title*="streamlit_js_eval"]) {{
            position: fixed !important;
            width: 0 !important;
            height: 0 !important;
            overflow: hidden !important;
            opacity: 0 !important;
            pointer-events: none !important;
            margin: 0 !important;
            padding: 0 !important;
        }}
        iframe[title*="streamlit_js_eval"] {{
            width: 0 !important;
            height: 0 !important;
            min-height: 0 !important;
            border: 0 !important;
            display: block !important;
        }}

        /* Panel kiri split-view: tanpa radius/border luar, hanya garis pemisah + bayangan kanan */
        .st-key-gm_left_panel,
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.gm-header) {{
            background-color: {t["card_bg"]} !important;
            border: none !important;
            border-right: 1px solid {t["border"]} !important;
            border-radius: 0 !important;
            box-shadow: {t["panel_shadow"]} !important;
            position: relative !important;
            z-index: 2 !important;
            height: 100vh !important;
            max-height: 100vh !important;
            min-height: 560px !important;
            padding: 14px 16px 12px 16px !important;
            margin: 0 !important;
            overflow-y: auto !important;
            overflow-x: hidden !important;
            display: flex !important;
            flex-direction: column !important;
            box-sizing: border-box !important;
        }}
        .st-key-gm_left_panel > div[data-testid="stElementContainer"]:has(.gm-footer),
        div[data-testid="stVerticalBlockBorderWrapper"]:has(.gm-header) div[data-testid="stElementContainer"]:has(.gm-footer) {{
            margin-top: auto !important;
        }}

        /* Bar atas compact saat panel dilipat (fullscreen peta) */
        .st-key-gm_open_panel_bar {{
            background-color: {t["card_bg"]} !important;
            border: none !important;
            border-bottom: 1px solid {t["border"]} !important;
            border-radius: 0 !important;
            height: 48px !important;
            padding: 6px 12px !important;
            margin: 0 !important;
            box-sizing: border-box !important;
            display: flex !important;
            align-items: center !important;
            position: relative !important;
            z-index: 2 !important;
        }}

        /* Peta kanan / fullscreen menyatu tanpa radius, tanpa border luar, penuh top:0 s.d. bottom:0 */
        .st-key-gm_map_card,
        div[data-testid="stVerticalBlockBorderWrapper"]:has(iframe[title*="st_folium"]),
        div[data-testid="stVerticalBlockBorderWrapper"]:has(iframe[title*="streamlit_folium"]) {{
            background-color: {t["card_bg"]} !important;
            border: none !important;
            border-radius: 0 !important;
            box-shadow: none !important;
            position: relative !important;
            z-index: 1 !important;
            height: {map_card_height} !important;
            max-height: {map_card_height} !important;
            min-height: 560px !important;
            overflow: hidden !important;
            padding: 0 !important;
            margin: 0 !important;
            box-sizing: border-box !important;
        }}
        .st-key-gm_map_card > div,
        .st-key-gm_map_card [data-testid="stVerticalBlock"],
        .st-key-gm_map_card [data-testid="stLayoutWrapper"],
        .st-key-gm_map_card [data-testid="stElementContainer"],
        .st-key-gm_map_card [data-testid="stCustomComponentV1"],
        div[data-testid="stVerticalBlockBorderWrapper"]:has(iframe[title*="st_folium"]) > div {{
            height: {map_iframe_height} !important;
            min-height: 560px !important;
            width: 100% !important;
            margin: 0 !important;
            padding: 0 !important;
            gap: 0 !important;
            border: none !important;
            border-radius: 0 !important;
        }}

        /* Tombol utama biru Google Maps */
        button[kind="primary"],
        div.stButton > button[data-testid="stBaseButton-primary"] {{
            background-color: #1A73E8 !important;
            border: 1px solid #1A73E8 !important;
            color: #FFFFFF !important;
            border-radius: 10px !important;
            font-weight: 600 !important;
            letter-spacing: 0.01em;
            box-shadow: 0 1px 3px rgba(26, 115, 232, 0.28);
            transition: background-color 0.15s ease, box-shadow 0.15s ease;
        }}
        button[kind="primary"]:hover,
        div.stButton > button[data-testid="stBaseButton-primary"]:hover {{
            background-color: #1557B0 !important;
            border-color: #1557B0 !important;
            box-shadow: 0 2px 6px rgba(21, 87, 176, 0.35);
        }}
        button[kind="primary"]:disabled,
        div.stButton > button[data-testid="stBaseButton-primary"]:disabled {{
            background-color: {t["btn_disabled_bg"]} !important;
            border-color: {t["btn_disabled_bg"]} !important;
            color: {t["btn_disabled_text"]} !important;
            box-shadow: none !important;
        }}

        /* Tombol sekunder bersih (teks tidak terpotong di zoom 100%) */
        button[kind="secondary"],
        div.stButton > button[data-testid="stBaseButton-secondary"] {{
            background-color: {t["sec_bg"]} !important;
            border: 1px solid {t["sec_border"]} !important;
            color: {t["sec_text"]} !important;
            border-radius: 10px !important;
            font-weight: 500 !important;
            font-size: 0.80rem !important;
            padding: 0.35rem 0.5rem !important;
            white-space: nowrap !important;
            transition: background-color 0.15s ease, border-color 0.15s ease;
        }}
        button[kind="secondary"] p,
        div.stButton > button[data-testid="stBaseButton-secondary"] p {{
            font-size: 0.80rem !important;
            white-space: nowrap !important;
            margin: 0 !important;
        }}
        button[kind="secondary"]:hover,
        div.stButton > button[data-testid="stBaseButton-secondary"]:hover {{
            background-color: {t["sec_hover_bg"]} !important;
            border-color: {t["sec_hover_border"]} !important;
            color: {t["sec_hover_text"]} !important;
        }}

        /* Styling segmented control compact & seragam (muat 1 baris rapi di zoom 100%) */
        div[data-baseweb="button-group"],
        [data-testid="stButtonGroup"] {{
            flex-wrap: nowrap !important;
        }}
        div[data-baseweb="button-group"] button,
        [data-testid="stButtonGroup"] button,
        [data-testid="stSegmentedControl"] button,
        button[kind="segmented_control"],
        button[data-testid="stBaseButton-segmented_control"],
        [data-testid="stBaseButton-segmented_control"] {{
            background-color: {t["seg_bg"]} !important;
            border: 1px solid {t["seg_border"]} !important;
            color: {t["seg_text"]} !important;
            font-size: 0.74rem !important;
            padding: 0.22rem 0.40rem !important;
            white-space: nowrap !important;
            min-height: 2rem !important;
            box-shadow: none !important;
        }}
        div[data-baseweb="button-group"] button:hover,
        [data-testid="stButtonGroup"] button:hover,
        button[kind="segmented_control"]:hover,
        button[data-testid="stBaseButton-segmented_control"]:hover {{
            background-color: {t["seg_hover_bg"]} !important;
            color: {t["seg_hover_text"]} !important;
            border-color: {t["sec_hover_border"]} !important;
        }}
        div[data-baseweb="button-group"] button[aria-pressed="true"],
        div[data-baseweb="button-group"] button[aria-checked="true"],
        [data-testid="stButtonGroup"] button[aria-pressed="true"],
        [data-testid="stButtonGroup"] button[aria-checked="true"],
        button[kind="segmented_controlActive"],
        button[data-testid="stBaseButton-segmented_controlActive"],
        [data-testid="stBaseButton-segmented_controlActive"] {{
            background-color: {t["seg_active_bg"]} !important;
            color: {t["seg_active_text"]} !important;
            border: 1px solid {t["seg_active_border"]} !important;
            font-weight: 600 !important;
            font-size: 0.74rem !important;
            padding: 0.22rem 0.40rem !important;
            white-space: nowrap !important;
            min-height: 2rem !important;
            box-shadow: none !important;
        }}
        div[data-baseweb="button-group"] button p,
        [data-testid="stButtonGroup"] button p,
        [data-testid="stSegmentedControl"] button p,
        [data-testid="stBaseButton-segmented_control"] p,
        [data-testid="stBaseButton-segmented_controlActive"] p {{
            font-size: 0.74rem !important;
            white-space: nowrap !important;
            margin: 0 !important;
            color: inherit !important;
        }}

        /* Tab hasil rapi ala Google Maps (4 tab terbaca utuh di zoom 100%) */
        div[data-baseweb="tab-list"] {{
            gap: 0.55rem !important;
        }}
        button[data-baseweb="tab"],
        button[data-baseweb="tab"] p {{
            font-weight: 600 !important;
            font-size: 0.80rem !important;
            color: {t["text_secondary"]} !important;
            padding: 6px 3px !important;
            white-space: nowrap !important;
        }}
        button[data-baseweb="tab"][aria-selected="true"],
        button[data-baseweb="tab"][aria-selected="true"] p {{
            color: {t["tab_active"]} !important;
        }}
        div[data-baseweb="tab-highlight"] {{
            background-color: {t["tab_highlight"]} !important;
        }}
        div[data-baseweb="tab-border"] {{
            background-color: {t["tab_border"]} !important;
        }}

        /* Iframe peta Folium dipaksa memakai tinggi viewport penuh tanpa radius (split-view menyatu) */
        .st-key-gm_map_card iframe,
        iframe[title*="st_folium"],
        iframe[title*="streamlit_folium"] {{
            height: {map_iframe_height} !important;
            min-height: 560px !important;
            width: 100% !important;
            border: 0 !important;
            border-radius: 0 !important;
            display: block !important;
        }}

        /* Komponen HTML kustom panel kiri */
        .gm-header {{
            padding-bottom: 6px;
            margin-bottom: 10px;
        }}
        .gm-title {{
            font-size: 1.32rem;
            font-weight: 700;
            color: {t["text_primary"]};
            margin: 0 0 4px 0;
            line-height: 1.3;
            letter-spacing: -0.01em;
        }}
        .gm-subtitle {{
            font-size: 0.80rem;
            color: {t["text_secondary"]};
            margin: 2px 0 10px 0;
            line-height: 1.35;
        }}
        .gm-field-label {{
            display: block;
            font-size: 0.78rem;
            font-weight: 600;
            color: {t["field_label"]};
            margin: 6px 0 6px 2px;
            padding-bottom: 2px;
            line-height: 1.3;
        }}
        .gm-dot-green {{
            width: 9px;
            height: 9px;
            border-radius: 50%;
            background-color: #16A34A;
            display: inline-block;
            vertical-align: middle;
            margin-right: 6px;
            flex-shrink: 0;
        }}
        .gm-dot-red {{
            width: 9px;
            height: 9px;
            border-radius: 50%;
            background-color: #DC2626;
            display: inline-block;
            vertical-align: middle;
            margin-right: 6px;
            flex-shrink: 0;
        }}
        .gm-mode-badge-wrap {{
            padding-bottom: 4px;
        }}
        .gm-mode-badge {{
            display: inline-block;
            background-color: {t["badge_bg"]};
            color: {t["badge_text"]};
            font-size: 0.74rem;
            font-weight: 600;
            padding: 3px 10px;
            border-radius: 999px;
            margin-top: 4px;
            margin-bottom: 10px;
            line-height: 1.3;
        }}
        .gm-selected-caption {{
            display: block;
            font-size: 0.74rem;
            color: {t["text_secondary"]};
            margin: 2px 0 10px 2px;
            padding-bottom: 2px;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }}
        .gm-savings-badge {{
            background-color: {t["savings_bg"]};
            color: {t["savings_text"]};
            border: 1px solid {t["savings_border"]};
            border-radius: 10px;
            padding: 9px 12px;
            font-size: 0.83rem;
            font-weight: 600;
            margin-bottom: 10px;
            line-height: 1.35;
        }}
        .gm-neutral-badge {{
            background-color: {t["neutral_bg"]};
            color: {t["neutral_text"]};
            border: 1px solid {t["neutral_border"]};
            border-radius: 10px;
            padding: 9px 12px;
            font-size: 0.83rem;
            font-weight: 600;
            margin-bottom: 10px;
            line-height: 1.35;
        }}
        .gm-algo-card {{
            background-color: {t["surface_bg"]};
            border: 1px solid {t["border"]};
            border-radius: 11px;
            padding: 11px 13px;
            margin-bottom: 10px;
        }}
        .gm-algo-card.dijkstra {{
            border-left: 4px solid #1A73E8;
            background-color: {t["algo_card_bg"]};
        }}
        .gm-algo-card.bfs {{
            border-left: 4px solid #F97316;
            background-color: {t["algo_card_bg"]};
        }}
        .gm-algo-top {{
            display: flex;
            justify-content: space-between;
            align-items: baseline;
            gap: 8px;
            margin-bottom: 6px;
        }}
        .gm-algo-name {{
            font-size: 0.84rem;
            font-weight: 700;
            color: {t["text_primary"]};
        }}
        .gm-algo-tag {{
            font-size: 0.72rem;
            font-weight: 600;
            padding: 2px 7px;
            border-radius: 999px;
        }}
        .gm-algo-tag.dijkstra {{
            background-color: {t["dijk_tag_bg"]};
            color: {t["dijk_tag_text"]};
        }}
        .gm-algo-tag.bfs {{
            background-color: {t["bfs_tag_bg"]};
            color: {t["bfs_tag_text"]};
        }}
        .gm-algo-primary {{
            display: flex;
            justify-content: space-between;
            align-items: baseline;
            margin-bottom: 8px;
        }}
        .gm-distance-val {{
            font-size: 1.25rem;
            font-weight: 700;
            color: {t["text_primary"]};
            line-height: 1.15;
        }}
        .gm-distance-sub {{
            font-size: 0.76rem;
            color: {t["text_secondary"]};
            margin-left: 5px;
            font-weight: 500;
        }}
        .gm-eta-val {{
            font-size: 0.92rem;
            font-weight: 700;
            color: {t["eta_dijk"]};
        }}
        .gm-eta-val.bfs {{
            color: {t["eta_bfs"]};
        }}
        .gm-stats-grid {{
            display: grid;
            grid-template-columns: repeat(3, 1fr);
            gap: 6px;
            padding-top: 7px;
            border-top: 1px solid {t["divider"]};
        }}
        .gm-stat-item {{
            background-color: {t["surface_deep"]};
            border-radius: 7px;
            padding: 5px 7px;
        }}
        .gm-stat-label {{
            font-size: 0.68rem;
            color: {t["text_secondary"]};
            display: block;
        }}
        .gm-stat-value {{
            font-size: 0.82rem;
            font-weight: 700;
            color: {t["text_primary"]};
        }}
        .gm-empty-card {{
            background-color: {t["surface_deep"]};
            border: 1px dashed {t["border_dashed"]};
            border-radius: 11px;
            padding: 16px 14px;
            text-align: center;
            color: {t["text_secondary"]};
            font-size: 0.84rem;
            line-height: 1.45;
            margin-top: 4px;
        }}
        .gm-empty-title {{
            font-weight: 600;
            color: {t["text_primary"]};
            margin-bottom: 4px;
            font-size: 0.90rem;
        }}
        .gm-street-list {{
            max-height: 280px;
            overflow-y: auto;
            border: 1px solid {t["border"]};
            border-radius: 10px;
            background-color: {t["algo_card_bg"]};
            padding: 4px 0;
        }}
        .gm-street-item {{
            display: flex;
            align-items: flex-start;
            gap: 10px;
            padding: 7px 12px;
            border-bottom: 1px solid {t["divider"]};
            font-size: 0.83rem;
            color: {t["text_primary"]};
        }}
        .gm-street-item:last-child {{
            border-bottom: none;
        }}
        .gm-street-num {{
            min-width: 22px;
            height: 22px;
            border-radius: 50%;
            background-color: {t["street_num_bg"]};
            color: {t["street_num_text"]};
            font-size: 0.72rem;
            font-weight: 700;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
        }}
        .gm-info-grid {{
            display: grid;
            grid-template-columns: repeat(2, 1fr);
            gap: 8px;
            margin-top: 4px;
        }}
        .gm-info-box {{
            background-color: {t["surface_bg"]};
            border: 1px solid {t["border"]};
            border-radius: 9px;
            padding: 8px 10px;
        }}
        .gm-info-box.full {{
            grid-column: span 2;
        }}
        .gm-info-label {{
            font-size: 0.70rem;
            color: {t["text_secondary"]};
            display: block;
            margin-bottom: 2px;
        }}
        .gm-info-value {{
            font-size: 0.88rem;
            font-weight: 700;
            color: {t["text_primary"]};
        }}
        .gm-click-coord {{
            background-color: {t["surface_bg"]};
            border: 1px solid {t["border"]};
            border-radius: 9px;
            padding: 7px 10px;
            font-size: 0.80rem;
            color: {t["text_primary"]};
            margin-bottom: 6px;
        }}
        .gm-footer {{
            text-align: center;
            font-size: 0.74rem;
            color: {t["text_secondary"]};
            border-top: 1px solid {t["divider"]};
            padding-top: 10px;
            margin-top: 14px;
        }}
        {dark_overrides}
        </style>
        """,
        unsafe_allow_html=True,
    )


def init_session_state():
    """Menginisialisasi variabel session_state agar data tetap tersimpan antar interaksi."""
    defaults = {
        "graph": None,
        "graph_stats": None,
        "place_label": None,
        "map_source": None,
        "map_scale_label": None,
        "map_vehicle_label": None,
        "map_style": "Peta Standar",
        "panel_open": True,
        "ui_theme": "Terang",
        "saved_input_mode": MODE_SEARCH,
        "saved_vehicle_mode": "mobil",
        "saved_show_bfs": True,
        # State untuk deteksi lokasi terkini user (browser geolocation)
        "user_coords": None,
        "user_accuracy": None,
        "geo_status": "waiting",
        # State untuk mode pencarian nama lokasi (Google Maps autocomplete)
        "start_box_version": 0,
        "end_box_version": 0,
        "start_default_place": None,
        "start_default_text": "",
        "end_default_place": None,
        "end_default_text": "",
        "saved_search_start": None,
        "saved_search_end": None,
        "search_route_results": None,
        "last_load_info": None,
        "benchmark_history": [],
        # State untuk mode klik peta manual
        "manual_graph": None,
        "manual_graph_stats": None,
        "manual_place_label": None,
        "manual_map_source": None,
        "manual_map_scale_label": None,
        "manual_map_vehicle_label": None,
        "manual_start_coords": None,
        "manual_start_name": None,
        "manual_end_coords": None,
        "manual_route_results": None,
        "last_processed_click": None,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def reset_manual_points():
    """Menghapus titik asal, titik tujuan, dan hasil rute pada mode klik manual."""
    st.session_state.manual_start_coords = None
    st.session_state.manual_start_name = None
    st.session_state.manual_end_coords = None
    st.session_state.manual_route_results = None
    st.session_state.last_processed_click = None


def reset_search_state():
    """Menghapus pilihan lokasi, reset searchbox, dan hasil rute pada mode pencarian otomatis."""
    st.session_state.start_default_place = None
    st.session_state.start_default_text = ""
    st.session_state.end_default_place = None
    st.session_state.end_default_text = ""
    st.session_state.saved_search_start = None
    st.session_state.saved_search_end = None
    st.session_state.start_box_version += 1
    st.session_state.end_box_version += 1
    st.session_state.search_route_results = None
    st.session_state.last_load_info = None


@st.cache_data(ttl=300, show_spinner=False)
def cached_search_place(query, limit=6):
    """Membungkus `search_place` dengan cache 5 menit untuk menghemat kuota Nominatim."""
    return search_place(query, limit=limit)


def _shorten_display_name(display_name, max_parts=4):
    """Meringkas alamat panjang dari Nominatim agar rapi tampil di dropdown saran."""
    parts = [p.strip() for p in str(display_name).split(",") if p.strip()]
    filtered = []
    for idx, part in enumerate(parts):
        if idx >= 2 and (part.lower() == "indonesia" or (part.isdigit() and len(part) == 5)):
            continue
        filtered.append(part)

    chosen = (filtered or parts)[:max_parts]
    short = ", ".join(chosen)
    if len(short) > 90:
        return short[:87].rstrip() + "..."
    return short


def autocomplete_places(searchterm: str):
    """Callback live autocomplete untuk `st_searchbox` dengan prioritas lokasi terdekat user."""
    if not searchterm or len(searchterm.strip()) < 3:
        return []

    try:
        results = list(cached_search_place(searchterm.strip(), limit=6))
    except (ConnectionError, RuntimeError):
        return []

    if not results:
        return []

    user_coords = st.session_state.get("user_coords")
    if user_coords is not None:
        results.sort(
            key=lambda item: haversine_distance_m(
                user_coords, (item["lat"], item["lon"])
            )
        )

    options = []
    seen_labels = set()
    for item in results:
        label = _shorten_display_name(item["display_name"], max_parts=4)
        if label in seen_labels:
            label = f"{label} ({item['lat']:.4f}, {item['lon']:.4f})"
        seen_labels.add(label)
        options.append((label, item))

    return options


def detect_user_location():
    """Meminta izin dan membaca lokasi terkini user dari browser secara aman.

    Menyimpan hasil ke `st.session_state["user_coords"]` berupa `(lat, lon)` dan
    `st.session_state["user_accuracy"]` (meter) jika tersedia. Tidak akan
    menyebabkan error apabila user menolak izin atau browser belum merespons.
    """
    try:
        geo = get_geolocation(component_key="user_geolocation")
    except Exception:
        if st.session_state.user_coords is None:
            st.session_state.geo_status = "denied"
        return

    if not geo:
        if st.session_state.user_coords is None:
            st.session_state.geo_status = "waiting"
        return

    if isinstance(geo, dict):
        coords = geo.get("coords")
        if isinstance(coords, dict) and "latitude" in coords and "longitude" in coords:
            try:
                lat = float(coords["latitude"])
                lon = float(coords["longitude"])
                raw_acc = coords.get("accuracy")
                prev_coords = st.session_state.user_coords
                st.session_state.user_coords = (lat, lon)
                st.session_state.user_accuracy = (
                    float(raw_acc) if raw_acc is not None else None
                )
                st.session_state.geo_status = "detected"
                return prev_coords != (lat, lon)
            except (TypeError, ValueError):
                pass

        if "code" in geo or "error" in geo or "message" in geo:
            if st.session_state.user_coords is None:
                st.session_state.geo_status = "denied"
            return False

    if st.session_state.user_coords is None:
        st.session_state.geo_status = "denied"
    return False


def format_distance_km(distance_m):
    """Memformat jarak ringkas dalam satuan km."""
    if math.isinf(distance_m):
        return "Tidak ada"
    return f"{distance_m / 1000.0:.2f} km"


def format_distance_meter_short(distance_m):
    """Memformat jarak ringkas dalam satuan meter."""
    if math.isinf(distance_m):
        return "-"
    return f"{distance_m:,.0f} m"


def format_distance_tooltip(distance_m):
    """Memformat jarak lengkap (km dan meter) untuk tooltip peta Folium."""
    if math.isinf(distance_m):
        return "Tidak terhubung"
    return f"{distance_m / 1000.0:.2f} km ({distance_m:,.0f} m)"


def format_map_source_label(source):
    """Mengonversi label sumber graf internal menjadi label UI yang ramah pengguna."""
    if source and "cache" in source.lower():
        return "Tersedia (Cepat)"
    return "OpenStreetMap"


def compute_routes(
    graph,
    start_coords,
    end_coords,
    start_name=None,
    end_name=None,
    vehicle_mode="mobil",
    tier="local",
):
    """Mencari node terdekat lalu menjalankan Dijkstra dan BFS buatan sendiri."""
    start_node = get_nearest_node(graph, start_coords[0], start_coords[1])
    end_node = get_nearest_node(graph, end_coords[0], end_coords[1])

    dijk_res = dijkstra(graph, start_node, end_node, weight="length")
    bfs_res = bfs(graph, start_node, end_node, weight="length")

    start_node_coords = (
        float(graph.nodes[start_node]["y"]),
        float(graph.nodes[start_node]["x"]),
    )
    end_node_coords = (
        float(graph.nodes[end_node]["y"]),
        float(graph.nodes[end_node]["x"]),
    )

    return {
        "input_pair": (start_coords, end_coords, vehicle_mode),
        "start_input_coords": start_coords,
        "end_input_coords": end_coords,
        "start_snap_dist_m": haversine_distance_m(start_coords, start_node_coords),
        "end_snap_dist_m": haversine_distance_m(end_coords, end_node_coords),
        "start_node": start_node,
        "end_node": end_node,
        "start_marker_coords": start_node_coords,
        "end_marker_coords": end_node_coords,
        "start_name": start_name,
        "end_name": end_name,
        "vehicle_mode": vehicle_mode,
        "vehicle_label": VEHICLE_MODES.get(vehicle_mode, "Mobil"),
        "tier": tier,
        "dijkstra": dijk_res,
        "bfs": bfs_res,
        "dijkstra_duration": estimate_duration_minutes(
            dijk_res["distance_m"], vehicle_mode=vehicle_mode, tier=tier
        ),
        "bfs_duration": estimate_duration_minutes(
            bfs_res["distance_m"], vehicle_mode=vehicle_mode, tier=tier
        ),
        "dijkstra_coords": get_path_coords(graph, dijk_res["path"]),
        "bfs_coords": get_path_coords(graph, bfs_res["path"]),
        "dijkstra_streets": get_route_streets(graph, dijk_res["path"]),
    }


def build_legend_html(show_bfs, ui_theme="Terang"):
    """Membuat elemen legenda warna HTML yang tampil di pojok kiri bawah peta Folium."""
    is_dark = ui_theme == "Gelap"
    bg_color = "#1E1F20" if is_dark else "rgba(255, 255, 255, 0.96)"
    border_color = "#3C4043" if is_dark else "#E0E3E7"
    text_color = "#E8EAED" if is_dark else "#202124"
    shadow = "0 2px 10px rgba(0, 0, 0, 0.45)" if is_dark else "0 2px 8px rgba(32, 33, 36, 0.16)"

    bfs_row = ""
    if show_bfs:
        bfs_row = """
        <div style="display:flex; align-items:center; gap:8px; margin-top:4px;">
            <span style="display:inline-block; width:22px; height:0; border-top:3px dashed #F97316;"></span>
            <span>Rute BFS (Tanpa Bobot)</span>
        </div>
        """

    return f"""
    <div style="
        position: fixed;
        bottom: 20px;
        left: 20px;
        z-index: 9999;
        background-color: {bg_color};
        border: 1px solid {border_color};
        border-radius: 10px;
        padding: 10px 14px;
        font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
        font-size: 12.5px;
        color: {text_color};
        box-shadow: {shadow};
        line-height: 1.45;
    ">
        <div style="font-weight: 700; margin-bottom: 6px; color: {text_color};">Legenda Peta</div>
        <div style="display:flex; align-items:center; gap:8px;">
            <span style="display:inline-block; width:11px; height:11px; border-radius:50%; background:#1A73E8; border:2px solid #FFFFFF; box-shadow:0 0 0 2px rgba(26,115,232,0.32);"></span>
            <span>Lokasi Anda</span>
        </div>
        <div style="display:flex; align-items:center; gap:8px; margin-top:4px;">
            <span style="display:inline-block; width:11px; height:11px; border-radius:50%; background:#16A34A;"></span>
            <span>Titik Asal</span>
        </div>
        <div style="display:flex; align-items:center; gap:8px; margin-top:4px;">
            <span style="display:inline-block; width:11px; height:11px; border-radius:50%; background:#DC2626;"></span>
            <span>Titik Tujuan</span>
        </div>
        <div style="display:flex; align-items:center; gap:8px; margin-top:6px;">
            <span style="display:inline-block; width:22px; height:4px; background:#1A73E8; border-radius:2px;"></span>
            <span>Rute Dijkstra (Terpendek)</span>
        </div>
        {bfs_row}
    </div>
    """


def _build_marker_popup(title, coords, location_name=None):
    """Menyusun teks popup HTML yang aman untuk marker Folium."""
    lines = [f"<b>{html.escape(title)}</b>"]
    if location_name:
        lines.append(html.escape(location_name))
    lines.append(f"<small>{coords[0]:.5f}, {coords[1]:.5f}</small>")
    return folium.Popup("<br>".join(lines), max_width=280)


def _anchor_route_coords(path_coords, start_pt, end_pt):
    """Menyambungkan ujung garis rute langsung ke koordinat asli asal & tujuan tanpa duplikasi."""
    if not path_coords:
        return []

    raw_coords = []
    if start_pt is not None:
        raw_coords.append((float(start_pt[0]), float(start_pt[1])))
    raw_coords.extend((float(pt[0]), float(pt[1])) for pt in path_coords)
    if end_pt is not None:
        raw_coords.append((float(end_pt[0]), float(end_pt[1])))

    anchored = []
    for pt in raw_coords:
        if not anchored or (
            abs(anchored[-1][0] - pt[0]) > 1e-9 or abs(anchored[-1][1] - pt[1]) > 1e-9
        ):
            anchored.append(pt)
    return anchored


class _AutoResizeLeaflet(MacroElement):
    """MacroElement Folium yang menyuntikkan ResizeObserver & listener resize ke script st_folium."""

    _template = Template(
        """
        {% macro script(this, kwargs) %}
        (function() {
            function syncLeafletSize() {
                var target = document.getElementById("map_div");
                if (target) {
                    target.style.height = "100vh";
                    target.style.width = "100%";
                }
                var m = (typeof {{ this._parent.get_name() }} !== "undefined")
                    ? {{ this._parent.get_name() }}
                    : window.map;
                if (m && typeof m.invalidateSize === "function") {
                    m.invalidateSize(true);
                }
            }
            window.addEventListener("resize", syncLeafletSize);
            setTimeout(syncLeafletSize, 80);
            setTimeout(syncLeafletSize, 250);
            setTimeout(syncLeafletSize, 600);
            if (typeof ResizeObserver !== "undefined") {
                var ro = new ResizeObserver(function() {
                    syncLeafletSize();
                });
                ro.observe(document.documentElement);
                var mapEl = document.getElementById("map_div");
                if (mapEl) {
                    ro.observe(mapEl);
                }
            }
        })();
        {% endmacro %}
        """
    )


def build_folium_map(
    center_lat,
    center_lon,
    start_coords=None,
    end_coords=None,
    start_name=None,
    end_name=None,
    route_results=None,
    show_bfs=True,
    zoom_start=13,
    user_coords=None,
    user_accuracy=None,
    center_on_user=True,
    map_style="Peta Standar",
    ui_theme="Terang",
):
    """Membangun peta Folium bersih ala Google Maps dengan titik biru GPS, marker asli, & kurva rute."""
    # Marker Titik Asal & Titik Tujuan WAJIB selalu berada pada koordinat asli pilihan user
    if route_results is not None:
        marker_start = (
            start_coords
            if start_coords is not None
            else route_results.get("start_input_coords")
        )
        marker_end = (
            end_coords
            if end_coords is not None
            else route_results.get("end_input_coords")
        )
        label_start = route_results.get("start_name") or start_name
        label_end = route_results.get("end_name") or end_name
    else:
        marker_start = start_coords
        marker_end = end_coords
        label_start = start_name
        label_end = end_name

    init_lat, init_lon, init_zoom = center_lat, center_lon, zoom_start
    if route_results is None:
        if marker_start is None and marker_end is None:
            if center_on_user and user_coords is not None:
                init_lat, init_lon, init_zoom = user_coords[0], user_coords[1], 15
        elif marker_start is not None and marker_end is None:
            init_lat, init_lon, init_zoom = marker_start[0], marker_start[1], 15
        elif marker_end is not None and marker_start is None:
            init_lat, init_lon, init_zoom = marker_end[0], marker_end[1], 15

    # Pilih basemap aktif sesuai state `map_style` (persist antar interaksi Streamlit)
    fmap = folium.Map(
        location=[init_lat, init_lon],
        zoom_start=init_zoom,
        tiles=None,
    )
    if map_style == "Satelit":
        folium.TileLayer(
            tiles="https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
            attr="Tiles © Esri",
            name="Satelit (Esri World Imagery)",
        ).add_to(fmap)
        folium.TileLayer(
            tiles="https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}",
            attr="Tiles © Esri",
            name="Jaringan & Nama Jalan (Esri)",
            overlay=True,
            opacity=0.85,
        ).add_to(fmap)
        folium.TileLayer(
            tiles="https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}",
            attr="Tiles © Esri",
            name="Nama Tempat & Batas Wilayah (Esri)",
            overlay=True,
            opacity=0.95,
        ).add_to(fmap)
    else:
        folium.TileLayer(
            tiles="OpenStreetMap",
            name="OpenStreetMap (Standar)",
        ).add_to(fmap)

    LocateControl(
        auto_start=False,
        flyTo=False,
        keepCurrentZoomLevel=True,
    ).add_to(fmap)

    # Titik bulat biru ala Google Maps + lingkaran akurasi jika lokasi user tersedia
    if user_coords is not None:
        raw_acc = float(user_accuracy) if user_accuracy is not None else 80.0
        acc_radius = min(max(raw_acc, 50.0), 300.0)

        folium.Circle(
            location=list(user_coords),
            radius=acc_radius,
            color="#1A73E8",
            weight=1,
            opacity=0.45,
            fill=True,
            fill_color="#1A73E8",
            fill_opacity=0.16,
        ).add_to(fmap)

        user_acc_note = (
            f"Akurasi sekitar ±{user_accuracy:.0f} m"
            if user_accuracy is not None
            else None
        )
        folium.CircleMarker(
            location=list(user_coords),
            radius=8,
            color="#FFFFFF",
            weight=3,
            fill=True,
            fill_color="#1A73E8",
            fill_opacity=1.0,
            tooltip="Lokasi Anda Saat Ini",
            popup=_build_marker_popup("Lokasi Anda Saat Ini", user_coords, user_acc_note),
        ).add_to(fmap)

    bounds_points = []

    # Gambar garis rute lebih dulu agar marker tetap jelas di lapisan atas
    if route_results is not None:
        dijk_res = route_results["dijkstra"]
        bfs_res = route_results["bfs"]
        dijk_coords = route_results["dijkstra_coords"]
        bfs_coords = route_results["bfs_coords"]

        dijk_line_coords = _anchor_route_coords(dijk_coords, marker_start, marker_end)
        bfs_line_coords = _anchor_route_coords(bfs_coords, marker_start, marker_end)

        # Garis rute BFS (oranye putus-putus) tersambung langsung dari asal ke tujuan
        if show_bfs and len(bfs_line_coords) >= 2:
            folium.PolyLine(
                locations=bfs_line_coords,
                color="#F97316",
                weight=4,
                opacity=0.85,
                dash_array="10, 8",
                tooltip=(
                    f"BFS (Tanpa Bobot): {format_distance_tooltip(bfs_res['distance_m'])} | "
                    f"{bfs_res['hops']} persimpangan"
                ),
            ).add_to(fmap)
            bounds_points.extend(bfs_line_coords)

        # Garis rute Dijkstra (biru tebal) tersambung langsung dari asal ke tujuan
        if len(dijk_line_coords) >= 2:
            folium.PolyLine(
                locations=dijk_line_coords,
                color="#1A73E8",
                weight=6,
                opacity=0.94,
                tooltip=(
                    f"Dijkstra: {format_distance_tooltip(dijk_res['distance_m'])} | "
                    f"{dijk_res['hops']} persimpangan"
                ),
            ).add_to(fmap)
            bounds_points.extend(dijk_line_coords)

    # Marker Titik Asal (hijau) tepat pada koordinat asli pilihan user
    if marker_start is not None:
        folium.Marker(
            location=list(marker_start),
            popup=_build_marker_popup("Titik Asal", marker_start, label_start),
            tooltip=f"Titik Asal: {label_start}" if label_start else "Titik Asal",
            icon=folium.Icon(color="green", icon="play", prefix="fa"),
        ).add_to(fmap)
        bounds_points.append(marker_start)

    # Marker Titik Tujuan (merah) tepat pada koordinat asli pilihan user
    if marker_end is not None:
        folium.Marker(
            location=list(marker_end),
            popup=_build_marker_popup("Titik Tujuan", marker_end, label_end),
            tooltip=f"Titik Tujuan: {label_end}" if label_end else "Titik Tujuan",
            icon=folium.Icon(color="red", icon="flag", prefix="fa"),
        ).add_to(fmap)
        bounds_points.append(marker_end)

    if len(bounds_points) >= 2:
        lats = [pt[0] for pt in bounds_points]
        lons = [pt[1] for pt in bounds_points]
        if (max(lats) - min(lats)) > 1e-6 or (max(lons) - min(lons)) > 1e-6:
            fmap.fit_bounds(bounds_points, padding=(45, 45))

    # Pastikan seluruh wrapper internal st_folium & kanvas Leaflet mengisi penuh 100% tinggi iframe
    fmap.get_root().header.add_child(
        folium.Element(
            """
            <style>
            html, body, #root, #parent, .float-container, .float-child, #map_div, .folium-map, .leaflet-container {
                width: 100% !important;
                height: 100% !important;
                min-height: 100vh !important;
                margin: 0 !important;
                padding: 0 !important;
                box-sizing: border-box !important;
            }
            body {
                overflow: hidden !important;
            }
            body > span {
                display: none !important;
            }
            </style>
            """
        )
    )

    # Tambahkan MacroElement langsung ke fmap agar dieksekusi oleh script Leaflet milik st_folium
    _AutoResizeLeaflet().add_to(fmap)

    # Terapkan filter peta gelap otomatis pada layer tile Leaflet saat tema Gelap + Peta Standar
    # (tidak diterapkan pada Satelit agar foto satelit tetap berwarna asli)
    if ui_theme == "Gelap" and map_style == "Peta Standar":
        fmap.get_root().header.add_child(
            folium.Element(
                """
                <style>
                .leaflet-tile-pane {
                    filter: invert(90%) hue-rotate(180deg) brightness(92%) contrast(90%);
                }
                .leaflet-container { background: #131314 !important; }
                </style>
                """
            )
        )

    fmap.get_root().html.add_child(
        folium.Element(build_legend_html(show_bfs, ui_theme=ui_theme))
    )
    return fmap


def _render_algo_card_html(
    title,
    tag_text,
    variant,
    distance_m,
    eta_text,
    hops,
    nodes_visited,
    time_ms,
):
    """Menyusun kartu HTML perbandingan performa algoritma yang bersih dan padat."""
    dist_km = html.escape(format_distance_km(distance_m))
    dist_m = html.escape(format_distance_meter_short(distance_m))
    eta_safe = html.escape(str(eta_text))
    return f"""
    <div class="gm-algo-card {variant}">
        <div class="gm-algo-top">
            <span class="gm-algo-name">{html.escape(title)}</span>
            <span class="gm-algo-tag {variant}">{html.escape(tag_text)}</span>
        </div>
        <div class="gm-algo-primary">
            <div>
                <span class="gm-distance-val">{dist_km}</span>
                <span class="gm-distance-sub">({dist_m})</span>
            </div>
            <span class="gm-eta-val {variant}">{eta_safe}</span>
        </div>
        <div class="gm-stats-grid">
            <div class="gm-stat-item">
                <span class="gm-stat-label">Hops</span>
                <span class="gm-stat-value">{hops:,}</span>
            </div>
            <div class="gm-stat-item">
                <span class="gm-stat-label">Node Dikunjungi</span>
                <span class="gm-stat-value">{nodes_visited:,}</span>
            </div>
            <div class="gm-stat-item">
                <span class="gm-stat-label">Waktu Eksekusi</span>
                <span class="gm-stat-value">{time_ms:.2f} ms</span>
            </div>
        </div>
    </div>
    """


def _get_chart_palette(ui_theme="Terang"):
    """Mengembalikan palet warna Matplotlib yang adaptif terhadap tema Terang & Gelap."""
    if ui_theme == "Gelap":
        return {
            "bg": "#242628",
            "text": "#E8EAED",
            "muted": "#9AA0A6",
            "grid": "#3C4043",
            "spine": "#3C4043",
            "legend_bg": "#1E1F20",
            "legend_edge": "#3C4043",
            "dijk_label": "#8AB4F8",
            "bfs_label": "#FDBA74",
        }
    return {
        "bg": "#FFFFFF",
        "text": "#202124",
        "muted": "#5F6368",
        "grid": "#E2E8F0",
        "spine": "#CBD5E1",
        "legend_bg": "#F8F9FA",
        "legend_edge": "#E0E3E7",
        "dijk_label": "#1557B0",
        "bfs_label": "#C2410C",
    }


def _build_live_grouped_bar_chart(
    title,
    y_label,
    labels,
    dijk_vals,
    bfs_vals,
    fmt_fn,
    ui_theme="Terang",
):
    """Grafik batang berdampingan live Dijkstra (biru) vs BFS (oranye) untuk riwayat sesi."""
    p = _get_chart_palette(ui_theme)
    n = len(labels)
    width = 0.34 if n > 1 else 0.28
    xs = list(range(n))

    fig, ax = plt.subplots(figsize=(5.0, 2.55), dpi=150)
    fig.patch.set_facecolor(p["bg"])
    ax.set_facecolor(p["bg"])

    bars_d = ax.bar(
        [x - width / 2.0 for x in xs],
        dijk_vals,
        width=width,
        color="#1A73E8",
        edgecolor=p["bg"],
        linewidth=0.5,
        label="Dijkstra (Berbobot)",
        zorder=3,
    )
    bars_b = ax.bar(
        [x + width / 2.0 for x in xs],
        bfs_vals,
        width=width,
        color="#F97316",
        edgecolor=p["bg"],
        linewidth=0.5,
        label="BFS (Tanpa Bobot)",
        zorder=3,
    )

    max_v = max(max(dijk_vals, default=0.0), max(bfs_vals, default=0.0))
    if max_v <= 0:
        max_v = 1.0
    ax.set_ylim(0, max_v * 1.36)

    val_font = 7.6 if n <= 4 else (6.8 if n <= 7 else 6.0)
    for bar, val in zip(bars_d, dijk_vals):
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            val + max_v * 0.035,
            fmt_fn(val),
            ha="center",
            va="bottom",
            fontsize=val_font,
            fontweight="bold",
            color=p["dijk_label"],
        )
    for bar, val in zip(bars_b, bfs_vals):
        ax.text(
            bar.get_x() + bar.get_width() / 2.0,
            val + max_v * 0.035,
            fmt_fn(val),
            ha="center",
            va="bottom",
            fontsize=val_font,
            fontweight="bold",
            color=p["bfs_label"],
        )

    ax.set_title(title, fontsize=9.6, fontweight="bold", color=p["text"], pad=10)
    ax.set_ylabel(y_label, fontsize=8.0, color=p["muted"])
    ax.set_xticks(xs)
    ax.set_xticklabels(labels, fontsize=8.0, color=p["text"])
    if n == 1:
        ax.set_xlim(-0.7, 0.7)
    ax.tick_params(axis="y", colors=p["muted"], labelsize=7.5)
    ax.grid(axis="y", linestyle="--", alpha=0.55, color=p["grid"], zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(p["spine"])
    ax.spines["bottom"].set_color(p["spine"])
    leg = ax.legend(
        frameon=True,
        facecolor=p["legend_bg"],
        edgecolor=p["legend_edge"],
        fontsize=7.4,
        loc="upper right",
    )
    for txt in leg.get_texts():
        txt.set_color(p["text"])

    fig.tight_layout(pad=0.65)
    return fig


def _build_live_scalability_chart(history, ui_theme="Terang"):
    """Grafik garis ber-marker Skalabilitas Kompleksitas Waktu (ms) terurut menurut V (node)."""
    p = _get_chart_palette(ui_theme)

    # Kelompokkan & urutkan berdasarkan ukuran graf V (node) dari kecil ke besar
    grouped = {}
    for item in history:
        v = int(item["nodes_v"])
        grouped.setdefault(v, {"d": [], "b": []})
        grouped[v]["d"].append(float(item["dijkstra_ms"]))
        grouped[v]["b"].append(float(item["bfs_ms"]))

    sorted_v = sorted(grouped.keys())
    dijk_ms = [sum(grouped[v]["d"]) / len(grouped[v]["d"]) for v in sorted_v]
    bfs_ms = [sum(grouped[v]["b"]) / len(grouped[v]["b"]) for v in sorted_v]

    n = len(sorted_v)
    xs = list(range(n))

    fig, ax = plt.subplots(figsize=(5.0, 2.75), dpi=150)
    fig.patch.set_facecolor(p["bg"])
    ax.set_facecolor(p["bg"])

    ax.plot(
        xs,
        dijk_ms,
        marker="o",
        linewidth=2.1,
        markersize=6.2,
        color="#1A73E8",
        label="Dijkstra Min-Heap — O((V + E) log V)",
        zorder=4,
    )
    ax.plot(
        xs,
        bfs_ms,
        marker="s",
        linewidth=2.1,
        markersize=6.0,
        linestyle="--",
        color="#F97316",
        label="BFS Tanpa Bobot — O(V + E)",
        zorder=4,
    )

    max_y = max(max(dijk_ms, default=0.0), max(bfs_ms, default=0.0))
    if max_y <= 0:
        max_y = 1.0
    ax.set_ylim(-max_y * 0.14, max_y * 1.48)

    ann_font = 7.4 if n <= 5 else 6.6
    for x, dt, bt in zip(xs, dijk_ms, bfs_ms):
        d_offset = 7 if dt >= bt else -12
        b_offset = -12 if dt >= bt else 7
        ax.annotate(
            f"{dt:.2f} ms",
            (x, dt),
            textcoords="offset points",
            xytext=(0, d_offset),
            ha="center",
            fontsize=ann_font,
            fontweight="bold",
            color=p["dijk_label"],
        )
        ax.annotate(
            f"{bt:.2f} ms",
            (x, bt),
            textcoords="offset points",
            xytext=(0, b_offset),
            ha="center",
            fontsize=ann_font,
            fontweight="bold",
            color=p["bfs_label"],
        )

    ax.set_title(
        "Skalabilitas Kompleksitas Waktu (ms)",
        fontsize=9.6,
        fontweight="bold",
        color=p["text"],
        pad=10,
    )
    ax.set_xlabel("Ukuran Graf — Jumlah Node (V)", fontsize=8.0, color=p["muted"])
    ax.set_ylabel("Waktu Eksekusi (ms)", fontsize=8.0, color=p["muted"])
    ax.set_xticks(xs)
    ax.set_xticklabels([f"{v:,}" for v in sorted_v], fontsize=7.8, color=p["text"])
    if n == 1:
        ax.set_xlim(-0.6, 0.6)
    ax.tick_params(axis="y", colors=p["muted"], labelsize=7.5)
    ax.grid(True, linestyle="--", alpha=0.55, color=p["grid"], zorder=0)
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.spines["left"].set_color(p["spine"])
    ax.spines["bottom"].set_color(p["spine"])
    leg = ax.legend(
        frameon=True,
        facecolor=p["legend_bg"],
        edgecolor=p["legend_edge"],
        fontsize=7.0,
        loc="upper left",
    )
    for txt in leg.get_texts():
        txt.set_color(p["text"])

    fig.tight_layout(pad=0.65)
    return fig


def _record_benchmark_history(results, stats):
    """Menyimpan hasil pencarian rute valid ke `st.session_state['benchmark_history']`."""
    dijk_res = results["dijkstra"]
    bfs_res = results["bfs"]
    if not dijk_res["path"] or not bfs_res["path"]:
        return
    if math.isinf(dijk_res["distance_m"]) or math.isinf(bfs_res["distance_m"]):
        return

    history = st.session_state.benchmark_history
    nodes_v = int(stats["nodes"])
    signature = (
        results["start_node"],
        results["end_node"],
        results.get("vehicle_mode", "mobil"),
        nodes_v,
    )

    # Lewati duplikasi identik berturut-turut
    if history and history[-1].get("signature") == signature:
        return

    s_label = _shorten_display_name(results.get("start_name") or "Asal", max_parts=1)
    e_label = _shorten_display_name(results.get("end_name") or "Tujuan", max_parts=1)
    v_label = results.get("vehicle_label", "Mobil")

    history.append(
        {
            "label": f"Uji {len(history) + 1}",
            "route_note": f"{s_label} → {e_label} ({v_label})",
            "nodes_v": nodes_v,
            "dijkstra_km": round(dijk_res["distance_m"] / 1000.0, 3),
            "bfs_km": round(bfs_res["distance_m"] / 1000.0, 3),
            "dijkstra_nodes": int(dijk_res["nodes_visited"]),
            "bfs_nodes": int(bfs_res["nodes_visited"]),
            "dijkstra_ms": round(float(dijk_res["time_ms"]), 3),
            "bfs_ms": round(float(bfs_res["time_ms"]), 3),
            "signature": signature,
        }
    )


def render_results_tabs(
    results,
    graph_stats=None,
    scale_label=None,
    vehicle_label=None,
    map_source=None,
    place_label=None,
    ui_theme="Terang",
):
    """Merender tab hasil Ringkasan, Langkah Jalan, Info Graf, dan Benchmark live di panel kiri."""
    tab_summary, tab_steps, tab_graph, tab_benchmark = st.tabs(
        ["Ringkasan", "Langkah Jalan", "Info Graf", "Benchmark"]
    )

    # ==================== TAB 1: RINGKASAN ====================
    with tab_summary:
        if results is None:
            st.markdown(
                """
                <div class="gm-empty-card">
                    <div class="gm-empty-title">Belum ada rute dihitung</div>
                    Pilih <b>Lokasi Awal</b> dan <b>Lokasi Tujuan</b> di atas,
                    lalu klik <b>Cari Rute Terpendek</b> untuk melihat perbandingan Dijkstra vs BFS.
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            dijk_res = results["dijkstra"]
            bfs_res = results["bfs"]

            if not dijk_res["path"] and not bfs_res["path"]:
                st.warning(
                    "Tidak ditemukan rute jalan yang menghubungkan kedua lokasi. "
                    "Coba pilih pasangan titik lain."
                )
            else:
                if results["start_node"] == results["end_node"]:
                    st.info(
                        "Titik Asal dan Titik Tujuan berada pada persimpangan yang sama (0 km)."
                    )

                # Badge efisiensi hijau sorotan selisih jarak Dijkstra vs BFS
                if dijk_res["path"] and bfs_res["path"]:
                    diff_m = bfs_res["distance_m"] - dijk_res["distance_m"]
                    if bfs_res["distance_m"] > 0 and diff_m > 0.01:
                        pct_saved = (diff_m / bfs_res["distance_m"]) * 100.0
                        st.markdown(
                            f'<div class="gm-savings-badge">'
                            f"✓ Dijkstra {diff_m:,.0f} m ({pct_saved:.2f}%) lebih pendek dari BFS"
                            f"</div>",
                            unsafe_allow_html=True,
                        )
                    elif abs(diff_m) <= 0.01:
                        st.markdown(
                            '<div class="gm-neutral-badge">'
                            "Dijkstra dan BFS menghasilkan jarak total yang sama (selisih 0 m)"
                            "</div>",
                            unsafe_allow_html=True,
                        )
                    else:
                        st.markdown(
                            f'<div class="gm-neutral-badge">'
                            f"Selisih jarak Dijkstra terhadap BFS: {diff_m:,.0f} m"
                            f"</div>",
                            unsafe_allow_html=True,
                        )

                # Kartu Dijkstra (biru)
                st.markdown(
                    _render_algo_card_html(
                        title="Algoritma Dijkstra",
                        tag_text="Terpendek • Berbobot",
                        variant="dijkstra",
                        distance_m=dijk_res["distance_m"],
                        eta_text=results.get("dijkstra_duration", "-"),
                        hops=dijk_res["hops"],
                        nodes_visited=dijk_res["nodes_visited"],
                        time_ms=dijk_res["time_ms"],
                    ),
                    unsafe_allow_html=True,
                )

                # Kartu BFS (oranye)
                st.markdown(
                    _render_algo_card_html(
                        title="Algoritma BFS",
                        tag_text="Pembanding • Tanpa Bobot",
                        variant="bfs",
                        distance_m=bfs_res["distance_m"],
                        eta_text=results.get("bfs_duration", "-"),
                        hops=bfs_res["hops"],
                        nodes_visited=bfs_res["nodes_visited"],
                        time_ms=bfs_res["time_ms"],
                    ),
                    unsafe_allow_html=True,
                )

    # ==================== TAB 2: LANGKAH JALAN ====================
    with tab_steps:
        if results is None:
            st.markdown(
                """
                <div class="gm-empty-card">
                    <div class="gm-empty-title">Daftar jalan belum tersedia</div>
                    Urutan nama jalan yang dilalui rute Dijkstra akan muncul di sini setelah pencarian selesai.
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            streets = results.get("dijkstra_streets", [])
            if streets:
                st.caption(f"Rute Dijkstra melewati **{len(streets)} ruas jalan bernama**:")
                items_html = "".join(
                    f'<div class="gm-street-item">'
                    f'<span class="gm-street-num">{idx}</span>'
                    f"<span>{html.escape(name)}</span>"
                    f"</div>"
                    for idx, name in enumerate(streets, start=1)
                )
                st.markdown(
                    f'<div class="gm-street-list">{items_html}</div>',
                    unsafe_allow_html=True,
                )
            else:
                st.markdown(
                    """
                    <div class="gm-empty-card">
                        Nama ruas jalan tidak tersedia di data OpenStreetMap untuk segmen rute ini.
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    # ==================== TAB 3: INFO GRAF ====================
    with tab_graph:
        if graph_stats is None:
            st.markdown(
                """
                <div class="gm-empty-card">
                    <div class="gm-empty-title">Belum ada jaringan jalan aktif</div>
                    Statistik graf (skala peta, jumlah node, dan edge) akan tampil setelah rute atau wilayah dimuat.
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            safe_area = html.escape(place_label or "-")
            safe_scale = html.escape(scale_label or "Lokal")
            safe_vehicle = html.escape(vehicle_label or "Mobil")
            safe_source = html.escape(format_map_source_label(map_source))
            st.markdown(
                f"""
                <div class="gm-info-grid">
                    <div class="gm-info-box full">
                        <span class="gm-info-label">Cakupan Area</span>
                        <span class="gm-info-value">{safe_area}</span>
                    </div>
                    <div class="gm-info-box">
                        <span class="gm-info-label">Skala Peta</span>
                        <span class="gm-info-value">{safe_scale}</span>
                    </div>
                    <div class="gm-info-box">
                        <span class="gm-info-label">Moda Kendaraan</span>
                        <span class="gm-info-value">{safe_vehicle}</span>
                    </div>
                    <div class="gm-info-box">
                        <span class="gm-info-label">Jumlah Node (V)</span>
                        <span class="gm-info-value">{graph_stats["nodes"]:,}</span>
                    </div>
                    <div class="gm-info-box">
                        <span class="gm-info-label">Jumlah Edge (E)</span>
                        <span class="gm-info-value">{graph_stats["edges"]:,}</span>
                    </div>
                    <div class="gm-info-box full">
                        <span class="gm-info-label">Status Sumber Data</span>
                        <span class="gm-info-value">{safe_source}</span>
                    </div>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # ==================== TAB 4: BENCHMARK LIVE ====================
    with tab_benchmark:
        history = st.session_state.get("benchmark_history", [])
        if not history:
            st.markdown(
                """
                <div class="gm-empty-card">
                    <div class="gm-empty-title">Belum ada data benchmark</div>
                    Belum ada data benchmark. Cari rute terlebih dahulu untuk melihat
                    ketiga grafik live Dijkstra vs BFS.
                </div>
                """,
                unsafe_allow_html=True,
            )
        else:
            labels = [item["label"] for item in history]
            dijk_kms = [item["dijkstra_km"] for item in history]
            bfs_kms = [item["bfs_km"] for item in history]
            dijk_nodes = [item["dijkstra_nodes"] for item in history]
            bfs_nodes = [item["bfs_nodes"] for item in history]

            # Keterangan singkat daftar pengujian sesi ini
            notes_html = " • ".join(
                f"<b>{html.escape(item['label'])}</b>: {html.escape(item['route_note'])}"
                for item in history[-3:]
            )
            st.markdown(
                f'<div class="gm-selected-caption" style="white-space: normal; margin: 0 0 8px 0;">'
                f"Total <b>{len(history)}</b> pengujian sesi ini ({notes_html})</div>",
                unsafe_allow_html=True,
            )

            # Grafik 1 — Perbandingan Jarak (km)
            fig_dist = _build_live_grouped_bar_chart(
                title="Perbandingan Jarak Total (km)",
                y_label="Jarak (km)",
                labels=labels,
                dijk_vals=dijk_kms,
                bfs_vals=bfs_kms,
                fmt_fn=lambda v: f"{v:.2f}",
                ui_theme=ui_theme,
            )
            st.pyplot(fig_dist, use_container_width=True)
            plt.close(fig_dist)

            # Grafik 2 — Jumlah Node Dikunjungi
            fig_nodes = _build_live_grouped_bar_chart(
                title="Jumlah Node Dikunjungi",
                y_label="Node",
                labels=labels,
                dijk_vals=dijk_nodes,
                bfs_vals=bfs_nodes,
                fmt_fn=lambda v: f"{int(round(v)):,}",
                ui_theme=ui_theme,
            )
            st.pyplot(fig_nodes, use_container_width=True)
            plt.close(fig_nodes)

            # Grafik 3 — Skalabilitas Kompleksitas Waktu (ms)
            fig_time = _build_live_scalability_chart(
                history=history,
                ui_theme=ui_theme,
            )
            st.pyplot(fig_time, use_container_width=True)
            plt.close(fig_time)

            if st.button(
                "Hapus Riwayat Grafik",
                key="btn_clear_benchmark_history",
                use_container_width=True,
                help="Kosongkan riwayat grafik benchmark sesi ini untuk mulai uji baru.",
            ):
                st.session_state.benchmark_history = []
                st.rerun()


def _run_route_pipeline(
    start_coords,
    end_coords,
    vehicle_mode,
    start_name=None,
    end_name=None,
    is_manual=False,
):
    """Menjalankan alur lengkap muat jaringan jalan + local patch + edge splitting + Dijkstra & BFS."""
    straight_dist_m = haversine_distance_m(start_coords, end_coords)
    distance_km = straight_dist_m / 1000.0
    scale_info = get_route_scale_info(
        start_coords, end_coords, vehicle_mode=vehicle_mode
    )

    if scale_info["tier"] == "national":
        st.warning(
            f"Jarak antar lokasi cukup jauh ({distance_km:.1f} km). "
            "Jaringan jalan disesuaikan otomatis agar tetap cepat."
        )

    with st.status("Menganalisis rute optimal...", expanded=True) as status:
        try:
            status.write("Menyiapkan jaringan jalan untuk perjalanan Anda...")
            graph, source = load_map_between_points(
                start_coords,
                end_coords,
                vehicle_mode=vehicle_mode,
            )

            status.write("Menghitung rute dengan Dijkstra dan BFS...")
            stats = get_graph_stats(graph)
            area_label = f"Area Perjalanan ({distance_km:.1f} km)"
            results = compute_routes(
                graph,
                start_coords,
                end_coords,
                start_name=start_name,
                end_name=end_name,
                vehicle_mode=vehicle_mode,
                tier=scale_info["tier"],
            )
            _record_benchmark_history(results, stats)

            if is_manual:
                st.session_state.manual_graph = graph
                st.session_state.manual_graph_stats = stats
                st.session_state.manual_map_source = source
                st.session_state.manual_map_scale_label = scale_info["label"]
                st.session_state.manual_map_vehicle_label = scale_info["vehicle_label"]
                st.session_state.manual_place_label = area_label
                st.session_state.manual_route_results = results
            else:
                st.session_state.graph = graph
                st.session_state.graph_stats = stats
                st.session_state.map_source = source
                st.session_state.map_scale_label = scale_info["label"]
                st.session_state.map_vehicle_label = scale_info["vehicle_label"]
                st.session_state.place_label = area_label
                st.session_state.last_load_info = {
                    "scale": scale_info["label"],
                    "source": source,
                }
                st.session_state.search_route_results = results

            status.update(
                label="Rute optimal ditemukan!",
                state="complete",
                expanded=False,
            )
            st.rerun()
        except (ValueError, ConnectionError, RuntimeError) as exc:
            status.update(
                label="Gagal menyiapkan rute",
                state="error",
                expanded=True,
            )
            st.error(str(exc))


def _sync_state(widget_key, target_key, fallback=None):
    """Menyinkronkan nilai widget ke state kanonik agar tetap tersimpan saat panel dilipat."""
    val = st.session_state.get(widget_key)
    if val is not None:
        st.session_state[target_key] = val
    elif fallback is not None:
        st.session_state[target_key] = fallback


def _get_searchbox_style_overrides(ui_theme="Terang"):
    """Menyesuaikan tampilan `st_searchbox` agar menyatu bernuansa gelap saat Mode Gelap."""
    if ui_theme != "Gelap":
        return None
    return {
        "wrapper": {
            "backgroundColor": "#1E1F20",
        },
        "clear": {
            "fill": "#9AA0A6",
            "stroke": "#9AA0A6",
        },
        "dropdown": {
            "fill": "#9AA0A6",
        },
        "searchbox": {
            "control": {
                "backgroundColor": "#2A2B2E",
                "borderColor": "#3C4043",
                "borderRadius": "8px",
                "color": "#E8EAED",
            },
            "input": {
                "color": "#E8EAED",
            },
            "singleValue": {
                "color": "#E8EAED",
            },
            "placeholder": {
                "color": "#9AA0A6",
            },
            "menuList": {
                "backgroundColor": "#242628",
                "borderColor": "#3C4043",
                "color": "#E8EAED",
            },
            "option": {
                "color": "#E8EAED",
                "backgroundColor": "#242628",
                "highlightColor": "#1E3A5F",
            },
        },
    }


def _render_display_toggles():
    """Merender baris pemilih Tampilan Peta (Standar/Satelit) & Tema (☀️/🌙) sejajar rapi."""
    with st.container(
        horizontal=True,
        horizontal_alignment="distribute",
        vertical_alignment="center",
        gap="small",
    ):
        st.segmented_control(
            "Tampilan Peta",
            options=["Peta Standar", "Satelit"],
            default=st.session_state.map_style,
            selection_mode="single",
            required=True,
            label_visibility="collapsed",
            key="_w_map_style",
            on_change=_sync_state,
            args=("_w_map_style", "map_style", "Peta Standar"),
        )
        st.segmented_control(
            "Tema Antarmuka",
            options=["Terang", "Gelap"],
            format_func=lambda mode: "☀️" if mode == "Terang" else "🌙",
            default=st.session_state.ui_theme,
            selection_mode="single",
            required=True,
            label_visibility="collapsed",
            help="Ubah tema tampilan (Terang / Gelap)",
            key="_w_ui_theme",
            on_change=_sync_state,
            args=("_w_ui_theme", "ui_theme", "Terang"),
        )


def _render_map_container(
    center_lat,
    center_lon,
    start_coords,
    end_coords,
    start_name,
    end_name,
    active_results,
    show_bfs,
    map_zoom,
    user_coords,
    user_accuracy,
    center_on_user,
    input_mode,
    map_style,
    ui_theme,
    panel_open=True,
    map_height=820,
):
    """Merender peta Folium penuh (baik di kolom kanan maupun mode layar penuh saat panel dilipat)."""
    with st.container(border=True, key="gm_map_card"):
        fmap = build_folium_map(
            center_lat=center_lat,
            center_lon=center_lon,
            start_coords=start_coords,
            end_coords=end_coords,
            start_name=start_name,
            end_name=end_name,
            route_results=active_results,
            show_bfs=show_bfs,
            zoom_start=map_zoom,
            user_coords=user_coords,
            user_accuracy=user_accuracy,
            center_on_user=center_on_user,
            map_style=map_style,
            ui_theme=ui_theme,
        )

        map_key = f"route_map_{ui_theme}_{map_style}_{panel_open}"
        if input_mode == MODE_SEARCH:
            st_folium(
                fmap,
                height=map_height,
                use_container_width=True,
                returned_objects=[],
                key=map_key,
            )
        else:
            map_output = st_folium(
                fmap,
                height=map_height,
                use_container_width=True,
                returned_objects=["last_clicked"],
                key=map_key,
            )

            if map_output and map_output.get("last_clicked"):
                clicked_data = map_output["last_clicked"]
                clicked_coords = (
                    float(clicked_data["lat"]),
                    float(clicked_data["lng"]),
                )

                if clicked_coords != st.session_state.last_processed_click:
                    st.session_state.last_processed_click = clicked_coords
                    if st.session_state.manual_start_coords is None:
                        st.session_state.manual_start_coords = clicked_coords
                        st.session_state.manual_start_name = None
                        st.session_state.manual_route_results = None
                        st.rerun()
                    elif st.session_state.manual_end_coords is None:
                        st.session_state.manual_end_coords = clicked_coords
                        st.session_state.manual_route_results = None
                        st.rerun()


def main():
    """Fungsi utama untuk merender antarmuka 2 kolom / fullscreen peta ala Google Maps."""
    init_session_state()

    ui_theme = st.session_state.get("ui_theme") or "Terang"
    map_style = st.session_state.get("map_style") or "Peta Standar"
    panel_open = bool(st.session_state.get("panel_open", True))

    inject_google_maps_css(ui_theme=ui_theme, panel_open=panel_open)

    user_coords = st.session_state.user_coords
    user_accuracy = st.session_state.user_accuracy

    # Nilai awal konteks peta diambil dari state tersimpan agar tetap utuh saat panel dilipat
    input_mode = st.session_state.saved_input_mode
    vehicle_mode = st.session_state.saved_vehicle_mode
    show_bfs = st.session_state.saved_show_bfs
    start_coords = None
    end_coords = None
    start_name = None
    end_name = None
    active_results = None
    center_lat, center_lon = DEFAULT_CENTER_LAT, DEFAULT_CENTER_LON
    map_zoom = 13
    center_on_user = True

    if panel_open:
        # Bagi halaman utama menjadi 2 kolom split-view menyatu tanpa celah (ala Google Maps)
        panel_col, map_col = st.columns([1.22, 2.78], gap=None)

        # ==================== PANEL KIRI: KONTROL & HASIL DATA ====================
        with panel_col:
            with st.container(border=True, key="gm_left_panel"):
                # Header ringkas + tombol kecil « untuk melipat panel
                hdr_col, collapse_col = st.columns([5.2, 1.0], vertical_alignment="top")
                with hdr_col:
                    st.markdown(
                        """
                        <div class="gm-header">
                            <div class="gm-title">Peta Rute Terpendek</div>
                            <div class="gm-subtitle">Algoritma Dijkstra vs BFS • OpenStreetMap</div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )
                with collapse_col:
                    if st.button(
                        "«",
                        key="btn_collapse_panel",
                        help="Sembunyikan panel",
                        use_container_width=True,
                    ):
                        # Simpan nilai searchbox aktif sebelum melipat panel
                        if st.session_state.saved_search_start is not None:
                            s_item = st.session_state.saved_search_start
                            st.session_state.start_default_place = s_item
                            st.session_state.start_default_text = _shorten_display_name(
                                s_item["display_name"], max_parts=3
                            )
                        if st.session_state.saved_search_end is not None:
                            e_item = st.session_state.saved_search_end
                            st.session_state.end_default_place = e_item
                            st.session_state.end_default_text = _shorten_display_name(
                                e_item["display_name"], max_parts=3
                            )
                        st.session_state.panel_open = False
                        st.rerun()

                # Switch ringkas Mode Input (horizontal, tanpa label)
                input_mode = (
                    st.segmented_control(
                        "Mode Input",
                        options=[MODE_SEARCH, MODE_CLICK],
                        default=st.session_state.saved_input_mode,
                        selection_mode="single",
                        required=True,
                        label_visibility="collapsed",
                        key="_w_input_mode",
                        on_change=_sync_state,
                        args=("_w_input_mode", "saved_input_mode", MODE_SEARCH),
                    )
                    or st.session_state.saved_input_mode
                )

                # Moda Kendaraan horizontal compact
                vehicle_mode = (
                    st.segmented_control(
                        "Moda Kendaraan",
                        options=list(VEHICLE_DISPLAY_LABELS.keys()),
                        format_func=lambda key: VEHICLE_DISPLAY_LABELS[key],
                        default=st.session_state.saved_vehicle_mode,
                        selection_mode="single",
                        required=True,
                        label_visibility="collapsed",
                        key="_w_vehicle_mode",
                        on_change=_sync_state,
                        args=("_w_vehicle_mode", "saved_vehicle_mode", "mobil"),
                    )
                    or st.session_state.saved_vehicle_mode
                )

                # Badge keterangan untuk semua moda kendaraan dengan jarak bawah rapi
                mode_hint = html.escape(VEHICLE_HINTS.get(vehicle_mode, ""))
                st.markdown(
                    f'<div class="gm-mode-badge-wrap"><span class="gm-mode-badge">{mode_hint}</span></div>',
                    unsafe_allow_html=True,
                )

                # -------------------- INPUT BERDASARKAN MODE --------------------
                if input_mode == MODE_SEARCH:
                    # Baris Lokasi Awal: st_searchbox + tombol ringkas "Lokasi Saya"
                    st.markdown(
                        '<div class="gm-field-label"><span class="gm-dot-green"></span>Lokasi Awal</div>',
                        unsafe_allow_html=True,
                    )
                    searchbox_styles = _get_searchbox_style_overrides(ui_theme)
                    sb_col, btn_loc_col = st.columns([1.85, 1.15], vertical_alignment="top")
                    with sb_col:
                        picked_start = st_searchbox(
                            autocomplete_places,
                            placeholder="Ketik lokasi awal...",
                            default=st.session_state.start_default_place,
                            default_searchterm=st.session_state.start_default_text,
                            edit_after_submit="option",
                            style_overrides=searchbox_styles,
                            debounce=400,
                            key=f"searchbox_start_{st.session_state.start_box_version}",
                        )
                    with btn_loc_col:
                        use_my_loc_clicked = st.button(
                            "📍 Lokasi Saya",
                            disabled=user_coords is None,
                            use_container_width=True,
                            key="btn_use_my_location",
                            help=(
                                "Gunakan lokasi GPS Anda saat ini sebagai Lokasi Awal."
                                if user_coords is not None
                                else "Aktif otomatis setelah izin lokasi browser diberikan."
                            ),
                        )

                    if use_my_loc_clicked and user_coords is not None:
                        u_lat, u_lon = user_coords
                        loc_item = {
                            "display_name": f"Lokasi Anda Saat Ini ({u_lat:.5f}, {u_lon:.5f})",
                            "lat": u_lat,
                            "lon": u_lon,
                        }
                        st.session_state.start_default_place = loc_item
                        st.session_state.start_default_text = "Lokasi Anda Saat Ini"
                        st.session_state.saved_search_start = loc_item
                        st.session_state.start_box_version += 1
                        st.session_state.search_route_results = None
                        st.rerun()

                    selected_start = picked_start if isinstance(picked_start, dict) else None
                    st.session_state.saved_search_start = selected_start
                    if selected_start is not None:
                        short_start = html.escape(
                            _shorten_display_name(selected_start["display_name"], max_parts=3)
                        )
                        st.markdown(
                            f'<div class="gm-selected-caption" title="{html.escape(selected_start["display_name"])}">'
                            f"{short_start}</div>",
                            unsafe_allow_html=True,
                        )

                    # Baris Lokasi Tujuan: st_searchbox lebar penuh
                    st.markdown(
                        '<div class="gm-field-label"><span class="gm-dot-red"></span>Lokasi Tujuan</div>',
                        unsafe_allow_html=True,
                    )
                    picked_end = st_searchbox(
                        autocomplete_places,
                        placeholder="Ketik lokasi tujuan...",
                        default=st.session_state.end_default_place,
                        default_searchterm=st.session_state.end_default_text,
                        edit_after_submit="option",
                        style_overrides=searchbox_styles,
                        debounce=400,
                        key=f"searchbox_end_{st.session_state.end_box_version}",
                    )
                    selected_end = picked_end if isinstance(picked_end, dict) else None
                    st.session_state.saved_search_end = selected_end
                    if selected_end is not None:
                        short_end = html.escape(
                            _shorten_display_name(selected_end["display_name"], max_parts=3)
                        )
                        st.markdown(
                            f'<div class="gm-selected-caption" title="{html.escape(selected_end["display_name"])}">'
                            f"{short_end}</div>",
                            unsafe_allow_html=True,
                        )

                    start_coords = (
                        (selected_start["lat"], selected_start["lon"])
                        if selected_start
                        else None
                    )
                    end_coords = (
                        (selected_end["lat"], selected_end["lon"])
                        if selected_end
                        else None
                    )
                    start_name = selected_start["display_name"] if selected_start else None
                    end_name = selected_end["display_name"] if selected_end else None

                    # Bersihkan hasil lama bila user mengubah titik atau moda kendaraan
                    active_results = st.session_state.search_route_results
                    if active_results is not None and active_results.get("input_pair") != (
                        start_coords,
                        end_coords,
                        vehicle_mode,
                    ):
                        st.session_state.search_route_results = None
                        active_results = None

                    # Tombol utama Cari Rute Terpendek
                    can_route = start_coords is not None and end_coords is not None
                    if st.button(
                        "Cari Rute Terpendek",
                        type="primary",
                        use_container_width=True,
                        disabled=not can_route,
                        key="btn_find_route_search",
                    ):
                        _run_route_pipeline(
                            start_coords,
                            end_coords,
                            vehicle_mode=vehicle_mode,
                            start_name=start_name,
                            end_name=end_name,
                            is_manual=False,
                        )

                    # Baris aksi kecil: Tampilkan BFS (kiri) + Reset (kanan)
                    act_left, act_right = st.columns([1.45, 1.0], vertical_alignment="center")
                    with act_left:
                        show_bfs = st.checkbox(
                            "Tampilkan BFS",
                            value=st.session_state.saved_show_bfs,
                            key="_w_show_bfs",
                            on_change=_sync_state,
                            args=("_w_show_bfs", "saved_show_bfs", True),
                            help="Tampilkan garis oranye putus-putus rute BFS di peta.",
                        )
                    with act_right:
                        if st.button("Reset", use_container_width=True, key="btn_reset_search"):
                            reset_search_state()
                            st.rerun()

                    # Baris Tampilan Peta (Standar | Satelit) & Tema (Terang | Gelap)
                    _render_display_toggles()

                    if st.session_state.graph_stats is not None:
                        center_lat = st.session_state.graph_stats["center_lat"]
                        center_lon = st.session_state.graph_stats["center_lon"]
                    map_zoom = 13
                    center_on_user = True

                    # Tab hasil data (Ringkasan, Langkah Jalan, Info Graf, Benchmark live)
                    render_results_tabs(
                        results=active_results,
                        graph_stats=st.session_state.graph_stats,
                        scale_label=st.session_state.map_scale_label,
                        vehicle_label=st.session_state.map_vehicle_label,
                        map_source=st.session_state.map_source,
                        place_label=st.session_state.place_label,
                        ui_theme=ui_theme,
                    )

                else:
                    # ==================== MODE KLIK DI PETA ====================
                    st.caption(
                        "Klik bebas 2 titik langsung pada peta kanan "
                        "(klik ke-1: Asal hijau, klik ke-2: Tujuan merah), "
                        "lalu klik Cari Rute Terpendek."
                    )

                    start_coords = st.session_state.manual_start_coords
                    end_coords = st.session_state.manual_end_coords
                    start_name = st.session_state.manual_start_name
                    end_name = (
                        f"Titik Tujuan ({end_coords[0]:.5f}, {end_coords[1]:.5f})"
                        if end_coords is not None
                        else None
                    )

                    start_text = (
                        f"{start_coords[0]:.5f}, {start_coords[1]:.5f}"
                        if start_coords is not None
                        else "Belum dipilih (klik di peta)"
                    )
                    end_text = (
                        f"{end_coords[0]:.5f}, {end_coords[1]:.5f}"
                        if end_coords is not None
                        else "Belum dipilih (klik di peta)"
                    )

                    # Kartu Asal + tombol ringkas "Lokasi Saya" di sebelahnya
                    m_start_col, m_loc_col = st.columns([1.85, 1.15], vertical_alignment="center")
                    with m_start_col:
                        st.markdown(
                            f"""
                            <div class="gm-click-coord" style="margin-bottom: 8px;">
                                <span class="gm-dot-green"></span> <b>Asal:</b> {html.escape(start_text)}
                            </div>
                            """,
                            unsafe_allow_html=True,
                        )
                    with m_loc_col:
                        manual_use_loc = st.button(
                            "📍 Lokasi Saya",
                            disabled=user_coords is None,
                            use_container_width=True,
                            key="btn_manual_use_my_location",
                            help=(
                                "Jadikan lokasi GPS Anda saat ini sebagai Titik Asal, lalu tinggal klik tujuan di peta."
                                if user_coords is not None
                                else "Aktif otomatis setelah izin lokasi browser diberikan."
                            ),
                        )

                    if manual_use_loc and user_coords is not None:
                        u_lat, u_lon = user_coords
                        st.session_state.manual_start_coords = (u_lat, u_lon)
                        st.session_state.manual_start_name = (
                            f"Lokasi Anda Saat Ini ({u_lat:.5f}, {u_lon:.5f})"
                        )
                        st.session_state.manual_route_results = None
                        st.rerun()

                    # Kartu Tujuan lebar penuh dengan jarak bawah lega sebelum tombol aksi utama
                    st.markdown(
                        f"""
                        <div style="padding-bottom: 2px;">
                            <div class="gm-click-coord" style="margin-bottom: 10px;">
                                <span class="gm-dot-red"></span> <b>Tujuan:</b> {html.escape(end_text)}
                            </div>
                        </div>
                        """,
                        unsafe_allow_html=True,
                    )

                    # Bersihkan hasil rute lama otomatis jika titik atau moda kendaraan berubah
                    active_results = st.session_state.manual_route_results
                    if active_results is not None and active_results.get("input_pair") != (
                        start_coords,
                        end_coords,
                        vehicle_mode,
                    ):
                        st.session_state.manual_route_results = None
                        active_results = None

                    can_manual_route = start_coords is not None and end_coords is not None
                    if st.button(
                        "Cari Rute Terpendek",
                        type="primary",
                        use_container_width=True,
                        disabled=not can_manual_route,
                        key="btn_find_route_manual",
                    ):
                        _run_route_pipeline(
                            start_coords,
                            end_coords,
                            vehicle_mode=vehicle_mode,
                            start_name=start_name
                            or f"Titik Asal ({start_coords[0]:.5f}, {start_coords[1]:.5f})",
                            end_name=end_name,
                            is_manual=True,
                        )

                    act_left, act_right = st.columns([1.45, 1.0], vertical_alignment="center")
                    with act_left:
                        show_bfs = st.checkbox(
                            "Tampilkan BFS",
                            value=st.session_state.saved_show_bfs,
                            key="_w_show_bfs",
                            on_change=_sync_state,
                            args=("_w_show_bfs", "saved_show_bfs", True),
                            help="Tampilkan garis oranye putus-putus rute BFS di peta.",
                        )
                    with act_right:
                        if st.button("Reset", use_container_width=True, key="btn_reset_manual"):
                            reset_manual_points()
                            st.rerun()

                    # Baris Tampilan Peta (Standar | Satelit) & Tema (Terang | Gelap)
                    _render_display_toggles()

                    if st.session_state.manual_graph_stats is not None:
                        center_lat = st.session_state.manual_graph_stats["center_lat"]
                        center_lon = st.session_state.manual_graph_stats["center_lon"]
                    map_zoom = 13
                    center_on_user = True

                    render_results_tabs(
                        results=active_results,
                        graph_stats=st.session_state.manual_graph_stats,
                        scale_label=st.session_state.manual_map_scale_label,
                        vehicle_label=st.session_state.manual_map_vehicle_label,
                        map_source=st.session_state.manual_map_source,
                        place_label=st.session_state.manual_place_label,
                        ui_theme=ui_theme,
                    )

                # Footer kecil rapi di paling bawah panel kiri
                st.markdown(
                    '<div class="gm-footer">© 2026 Yusup Aulia Permana - 240621005 • UAS DAA</div>',
                    unsafe_allow_html=True,
                )

        # ==================== AREA KANAN: PETA BESAR PENUH ====================
        with map_col:
            _render_map_container(
                center_lat=center_lat,
                center_lon=center_lon,
                start_coords=start_coords,
                end_coords=end_coords,
                start_name=start_name,
                end_name=end_name,
                active_results=active_results,
                show_bfs=show_bfs,
                map_zoom=map_zoom,
                user_coords=user_coords,
                user_accuracy=user_accuracy,
                center_on_user=center_on_user,
                input_mode=input_mode,
                map_style=st.session_state.map_style,
                ui_theme=st.session_state.ui_theme,
                panel_open=True,
                map_height=820,
            )

    else:
        # ==================== MODE FULLSCREEN PETA (PANEL DILIPAT) ====================
        if input_mode == MODE_SEARCH:
            s_item = st.session_state.saved_search_start
            e_item = st.session_state.saved_search_end
            start_coords = (s_item["lat"], s_item["lon"]) if isinstance(s_item, dict) else None
            end_coords = (e_item["lat"], e_item["lon"]) if isinstance(e_item, dict) else None
            start_name = s_item["display_name"] if isinstance(s_item, dict) else None
            end_name = e_item["display_name"] if isinstance(e_item, dict) else None
            active_results = st.session_state.search_route_results
            if st.session_state.graph_stats is not None:
                center_lat = st.session_state.graph_stats["center_lat"]
                center_lon = st.session_state.graph_stats["center_lon"]
        else:
            start_coords = st.session_state.manual_start_coords
            end_coords = st.session_state.manual_end_coords
            start_name = st.session_state.manual_start_name
            end_name = (
                f"Titik Tujuan ({end_coords[0]:.5f}, {end_coords[1]:.5f})"
                if end_coords is not None
                else None
            )
            active_results = st.session_state.manual_route_results
            if st.session_state.manual_graph_stats is not None:
                center_lat = st.session_state.manual_graph_stats["center_lat"]
                center_lon = st.session_state.manual_graph_stats["center_lon"]

        with st.container(border=False, key="gm_open_panel_bar"):
            open_col, _ = st.columns([1.25, 8.75])
            with open_col:
                if st.button(
                    "» Buka Panel",
                    key="btn_open_panel",
                    help="Tampilkan kembali panel kontrol & hasil rute",
                    use_container_width=True,
                ):
                    st.session_state.panel_open = True
                    st.rerun()

        _render_map_container(
            center_lat=center_lat,
            center_lon=center_lon,
            start_coords=start_coords,
            end_coords=end_coords,
            start_name=start_name,
            end_name=end_name,
            active_results=active_results,
            show_bfs=show_bfs,
            map_zoom=map_zoom,
            user_coords=user_coords,
            user_accuracy=user_accuracy,
            center_on_user=center_on_user,
            input_mode=input_mode,
            map_style=map_style,
            ui_theme=ui_theme,
            panel_open=False,
            map_height=820,
        )

    # Jalankan deteksi lokasi GPS di paling bawah setelah tampilan utama dirender
    # agar iframe geolocation tidak pernah menciptakan celah kosong di bagian atas layar
    if detect_user_location():
        st.rerun()


if __name__ == "__main__":
    main()

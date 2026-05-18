#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Kael-Delivery Pro
"""

import sys
import os
import json
import sqlite3
import datetime
import requests
import shutil
import threading
import winreg
from pathlib import Path
from math import radians, sin, cos, sqrt, atan2

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QFont, QPixmap
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
                               QStackedWidget, QPushButton, QLabel, QLineEdit, QDateTimeEdit,
                               QTableWidget, QTableWidgetItem, QHeaderView,
                               QFileDialog, QMessageBox, QInputDialog, QSplitter, QDialog,
                               QDialogButtonBox, QFormLayout, QFrame)
from PySide6.QtWebEngineWidgets import QWebEngineView

# ========== APPLICATION DATA DIRECTORY ==========
def get_app_data_dir():
    if getattr(sys, 'frozen', False):
        # Running as compiled executable (PyInstaller)
        base_dir = Path(os.environ.get('APPDATA', os.path.expanduser('~'))) / 'KaelDeliveryPro'
    else:
        # Running as script
        base_dir = Path(__file__).parent
    base_dir.mkdir(exist_ok=True)
    return base_dir

APP_DATA_DIR = get_app_data_dir()
DB_PATH = str(APP_DATA_DIR / 'delivery_pro.db')
PHOTOS_DIR = APP_DATA_DIR / 'delivery_photos'
PHOTOS_DIR.mkdir(exist_ok=True)

# ========== REGISTRY & CONFIG ==========
CONFIG_FILE = APP_DATA_DIR / 'config.json'

def get_api_key_from_registry():
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\KaelDeliveryPro")
        value, _ = winreg.QueryValueEx(key, "TomTomAPIKey")
        winreg.CloseKey(key)
        return value
    except WindowsError:
        return None

def save_api_key_to_registry(api_key):
    try:
        key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\KaelDeliveryPro")
        winreg.SetValueEx(key, "TomTomAPIKey", 0, winreg.REG_SZ, api_key)
        winreg.CloseKey(key)
        return True
    except:
        return False

def load_config():
    key = get_api_key_from_registry()
    if key:
        return key
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r") as f:
                config = json.load(f)
                return config.get("tomtom_api_key")
        except:
            pass
    return None

def save_config(api_key):
    save_api_key_to_registry(api_key)
    with open(CONFIG_FILE, "w") as f:
        json.dump({"tomtom_api_key": api_key}, f)

# ========== DATABASE ==========
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS deliveries (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        address TEXT,
        lat REAL,
        lon REAL,
        time_start TEXT,
        time_end TEXT,
        notes TEXT,
        photo_path TEXT,
        completed INTEGER DEFAULT 0
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS fuel (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        date TEXT,
        odometer REAL,
        liters REAL,
        cost REAL,
        notes TEXT
    )''')
    conn.commit()
    conn.close()

def haversine(lat1, lon1, lat2, lon2):
    R = 6371000
    phi1 = radians(lat1); phi2 = radians(lat2)
    dphi = radians(lat2 - lat1); dlambda = radians(lon2 - lon1)
    a = sin(dphi/2)**2 + cos(phi1)*cos(phi2)*sin(dlambda/2)**2
    return R * 2 * atan2(sqrt(a), sqrt(1-a))

# ========== API KEY DIALOG ==========
class ApiKeyDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Welcome to Kael-Delivery Pro")
        self.setModal(True)
        self.setMinimumWidth(500)
        layout = QVBoxLayout(self)
        layout.setSpacing(15)

        info = QLabel(
            "🚚 To use the map and traffic features, please enter your free TomTom API key.\n\n"
            "🔑 Get your key at: https://developer.tomtom.com/\n"
            "✅ No credit card required – free tier (2,500 requests/day) is enough.\n\n"
            "The key will be stored in Windows Registry and on your computer."
        )
        info.setWordWrap(True)
        info.setStyleSheet("font-size: 12px; color: #cdd6f4;")
        layout.addWidget(info)

        form = QFormLayout()
        self.key_edit = QLineEdit()
        self.key_edit.setPlaceholderText("Paste your TomTom API key here")
        self.key_edit.setMinimumHeight(35)
        form.addRow("API Key:", self.key_edit)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_key(self):
        return self.key_edit.text().strip()

# ========== MAIN WINDOW ==========
class DeliveryApp(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Kael-Delivery Pro")
        self.setGeometry(100, 100, 1400, 850)
        self.setMinimumSize(1200, 700)

        # Load API key
        self.api_key = load_config()
        if not self.api_key:
            dialog = ApiKeyDialog(self)
            if dialog.exec() == QDialog.Accepted:
                self.api_key = dialog.get_key()
                if self.api_key:
                    save_config(self.api_key)
                else:
                    QMessageBox.critical(self, "Error", "API key is required to run the app.")
                    sys.exit(1)
            else:
                sys.exit(0)

        init_db()
        self.stops = []
        self.fuel_entries = []
        self.current_order = []

        # Central widget
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QVBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Content area (sidebar + stack)
        content_widget = QWidget()
        content_layout = QHBoxLayout(content_widget)
        content_layout.setContentsMargins(0, 0, 0, 0)
        content_layout.setSpacing(0)

        # Sidebar
        self.setup_sidebar()
        content_layout.addWidget(self.sidebar)

        # Stacked pages
        self.stack = QStackedWidget()
        content_layout.addWidget(self.stack, 1)

        self.setup_deliveries_page()
        self.setup_fuel_page()
        self.setup_reports_page()
        self.setup_settings_page()

        self.stack.addWidget(self.deliveries_page)
        self.stack.addWidget(self.fuel_page)
        self.stack.addWidget(self.reports_page)
        self.stack.addWidget(self.settings_page)

        self.stack.setCurrentIndex(0)
        self.update_sidebar_selection(0)

        main_layout.addWidget(content_widget, 1)

        # Animated footer
        self.footer = QLabel()
        self.footer.setAlignment(Qt.AlignCenter)
        self.footer.setFixedHeight(35)
        self.footer.setStyleSheet("background-color: #11111b; font-size: 11px; font-weight: bold;")
        self.footer_text = "Developed By : Kaelion (Kyaw Wai Yan Naing)   |   Powered By : Kael- Private Research Core"
        self.footer.setText(self.footer_text)
        self.colors = ["#f38ba8", "#a6e3a1", "#89b4fa", "#f9e2af", "#cba6f7", "#94e2d5", "#fab387", "#f2cdcd"]
        self.color_index = 0
        self.timer = QTimer()
        self.timer.timeout.connect(self.animate_footer)
        self.timer.start(500)
        main_layout.addWidget(self.footer)

        self.apply_stylesheet()
        self.load_data()

        self.status_label = QLabel("Ready")
        self.statusBar().addWidget(self.status_label)
        self.statusBar().setStyleSheet("background-color: #11111b; color: #a6adc8;")

    def animate_footer(self):
        self.color_index = (self.color_index + 1) % len(self.colors)
        self.footer.setStyleSheet(f"""
            background-color: #11111b;
            font-size: 11px;
            font-weight: bold;
            color: {self.colors[self.color_index]};
        """)
        self.footer.setText(self.footer_text)

    # -------------------- SIDEBAR --------------------
    def setup_sidebar(self):
        self.sidebar = QFrame()
        self.sidebar.setFixedWidth(240)
        self.sidebar.setProperty("class", "sidebar")
        layout = QVBoxLayout(self.sidebar)
        layout.setContentsMargins(16, 32, 16, 32)
        layout.setSpacing(8)

        title = QLabel("🚚 Kael-Delivery Pro")
        title.setProperty("class", "sidebar-title")
        layout.addWidget(title)
        layout.addSpacing(24)

        self.btn_deliveries = QPushButton("📦 Deliveries")
        self.btn_deliveries.setProperty("class", "sidebar-btn")
        self.btn_deliveries.clicked.connect(lambda: self.switch_page(0))
        layout.addWidget(self.btn_deliveries)

        self.btn_fuel = QPushButton("⛽ Fuel Tracking")
        self.btn_fuel.setProperty("class", "sidebar-btn")
        self.btn_fuel.clicked.connect(lambda: self.switch_page(1))
        layout.addWidget(self.btn_fuel)

        self.btn_reports = QPushButton("📊 Reports")
        self.btn_reports.setProperty("class", "sidebar-btn")
        self.btn_reports.clicked.connect(lambda: self.switch_page(2))
        layout.addWidget(self.btn_reports)

        self.btn_settings = QPushButton("⚙️ Settings")
        self.btn_settings.setProperty("class", "sidebar-btn")
        self.btn_settings.clicked.connect(lambda: self.switch_page(3))
        layout.addWidget(self.btn_settings)

        layout.addStretch()
        version = QLabel("v2.0 | TomTom Traffic")
        version.setProperty("class", "sidebar-version")
        layout.addWidget(version)

    def switch_page(self, index):
        self.stack.setCurrentIndex(index)
        self.update_sidebar_selection(index)

    def update_sidebar_selection(self, index):
        btns = [self.btn_deliveries, self.btn_fuel, self.btn_reports, self.btn_settings]
        for i, btn in enumerate(btns):
            if i == index:
                btn.setProperty("class", "sidebar-btn active")
            else:
                btn.setProperty("class", "sidebar-btn")
            btn.style().unpolish(btn)
            btn.style().polish(btn)

    # -------------------- STYLESHEET --------------------
    def apply_stylesheet(self):
        self.setStyleSheet("""
            QMainWindow { background-color: #1e1e2e; }
            .sidebar { background-color: #181825; border-right: 1px solid #2a2a3e; }
            .sidebar-title { font-size: 20px; font-weight: bold; color: #cba6f7; letter-spacing: 0.5px; }
            .sidebar-btn {
                background-color: transparent; color: #cdd6f4; border: none;
                padding: 12px 16px; text-align: left; font-size: 14px;
                font-weight: 500; border-radius: 12px; transition: all 0.2s ease;
            }
            .sidebar-btn:hover { background-color: #313244; }
            .sidebar-btn.active { background-color: #89b4fa; color: #1e1e2e; }
            .sidebar-version { color: #6c7086; font-size: 10px; padding-top: 20px; }
            QStackedWidget { background-color: #1e1e2e; }
            QTableWidget {
                background-color: #181825; alternate-background-color: #1a1a2e;
                gridline-color: #2a2a3e; color: #cdd6f4;
                selection-background-color: #45475a; border: none; font-size: 12px;
                border-radius: 12px;
            }
            QTableWidget::item { padding: 8px; }
            QHeaderView::section {
                background-color: #11111b; color: #a6adc8; padding: 10px;
                border: none; border-bottom: 1px solid #2a2a3e; font-weight: 600;
            }
            QPushButton {
                background-color: #89b4fa; color: #1e1e2e; border: none;
                padding: 8px 16px; border-radius: 10px; font-weight: 600; font-size: 12px;
            }
            QPushButton:hover { background-color: #b4befe; }
            QPushButton:disabled { background-color: #45475a; color: #6c7086; }
            QLineEdit, QDateTimeEdit {
                background-color: #181825; border: 1px solid #313244;
                border-radius: 8px; padding: 6px 10px; color: #cdd6f4; font-size: 12px;
            }
            QLineEdit:focus, QDateTimeEdit:focus { border: 1px solid #89b4fa; }
            QLabel { color: #cdd6f4; font-size: 12px; }
            QStatusBar { background-color: #11111b; color: #a6adc8; }
            .card { background-color: #181825; border-radius: 16px; padding: 12px; }
            .fuel-summary {
                background-color: #1e1e2e; border-left: 4px solid #89b4fa;
                padding: 10px; font-weight: 600; font-size: 13px; border-radius: 8px;
            }
        """)

    # -------------------- SHARP MAP --------------------
    def load_map_html(self):
        return f"""
        <!DOCTYPE html>
        <html>
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0, user-scalable=no">
            <link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css" />
            <script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
            <style>
                html, body {{ margin:0; padding:0; width:100%; height:100%; overflow:hidden; }}
                #map {{ width:100%; height:100%; background-color:#1e1e2e; }}
            </style>
        </head>
        <body>
            <div id="map"></div>
            <script>
                var map = L.map('map', {{
                    zoomSnap: 0.5, zoomDelta: 0.5, wheelPxPerZoomLevel: 120, preferCanvas: true
                }}).setView([52.4068, -1.5197], 14);
                L.tileLayer('https://api.tomtom.com/map/1/tile/basic/main/{{z}}/{{x}}/{{y}}.png?key={self.api_key}', {{
                    attribution: '&copy; TomTom', maxZoom: 19, tileSize: 512, zoomOffset: -1, detectRetina: true
                }}).addTo(map);
                L.tileLayer('https://api.tomtom.com/traffic/map/4/tile/flow/{{z}}/{{x}}/{{y}}.png?key={self.api_key}', {{
                    attribution: '&copy; TomTom Traffic', opacity: 0.7, maxZoom: 19,
                    tileSize: 512, zoomOffset: -1, detectRetina: true
                }}).addTo(map);
            </script>
        </body>
        </html>
        """

    def reload_map(self):
        if hasattr(self, 'map_view'):
            self.map_view.setHtml(self.load_map_html())

    # -------------------- DELIVERIES PAGE --------------------
    def setup_deliveries_page(self):
        self.deliveries_page = QWidget()
        layout = QVBoxLayout(self.deliveries_page)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(16)

        form_card = QFrame()
        form_card.setProperty("class", "card")
        form_layout = QHBoxLayout(form_card)
        form_layout.setContentsMargins(12, 8, 12, 8)
        form_layout.setSpacing(8)

        self.address_edit = QLineEdit()
        self.address_edit.setPlaceholderText("Delivery address...")
        self.time_start_edit = QDateTimeEdit()
        self.time_start_edit.setDisplayFormat("HH:mm")
        self.time_start_edit.setTime(datetime.time(9,0))
        self.time_end_edit = QDateTimeEdit()
        self.time_end_edit.setDisplayFormat("HH:mm")
        self.time_end_edit.setTime(datetime.time(10,0))
        self.notes_edit = QLineEdit()
        self.notes_edit.setPlaceholderText("Notes")
        self.add_stop_btn = QPushButton("➕ Add")
        self.clear_btn = QPushButton("Clear")

        form_layout.addWidget(QLabel("Address:"), 2)
        form_layout.addWidget(self.address_edit, 4)
        form_layout.addWidget(QLabel("Time:"), 1)
        form_layout.addWidget(self.time_start_edit, 1)
        form_layout.addWidget(QLabel("-"), 0)
        form_layout.addWidget(self.time_end_edit, 1)
        form_layout.addWidget(QLabel("Notes:"), 1)
        form_layout.addWidget(self.notes_edit, 2)
        form_layout.addWidget(self.add_stop_btn, 1)
        form_layout.addWidget(self.clear_btn, 1)
        layout.addWidget(form_card)

        splitter = QSplitter(Qt.Horizontal)
        layout.addWidget(splitter, 1)

        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(12)

        self.stop_table = QTableWidget()
        self.stop_table.setColumnCount(6)
        self.stop_table.setHorizontalHeaderLabels(["ID", "Address", "Time", "Notes", "Photo", "Done"])
        self.stop_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.stop_table.setSelectionBehavior(QTableWidget.SelectRows)
        self.stop_table.setAlternatingRowColors(True)
        left_layout.addWidget(self.stop_table)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        self.edit_btn = QPushButton("✏️ Edit")
        self.delete_btn = QPushButton("🗑️ Delete")
        self.photo_btn = QPushButton("📸 Add Photo")
        self.optimize_btn = QPushButton("⚡ Optimise")
        btn_row.addWidget(self.edit_btn)
        btn_row.addWidget(self.delete_btn)
        btn_row.addWidget(self.photo_btn)
        btn_row.addWidget(self.optimize_btn)
        left_layout.addLayout(btn_row)

        photo_card = QFrame()
        photo_card.setProperty("class", "card")
        photo_layout = QVBoxLayout(photo_card)
        photo_layout.setContentsMargins(8, 8, 8, 8)
        self.photo_label = QLabel("No photo")
        self.photo_label.setAlignment(Qt.AlignCenter)
        self.photo_label.setMinimumHeight(80)
        self.photo_label.setStyleSheet("border: 1px solid #313244; border-radius: 8px; background-color: #1e1e2e;")
        photo_layout.addWidget(self.photo_label)
        left_layout.addWidget(photo_card)

        splitter.addWidget(left_panel)

        map_panel = QWidget()
        map_layout = QVBoxLayout(map_panel)
        map_layout.setContentsMargins(0, 0, 0, 0)
        self.map_view = QWebEngineView()
        self.map_view.setHtml(self.load_map_html())
        map_layout.addWidget(self.map_view)
        splitter.addWidget(map_panel)

        splitter.setSizes([300, 1000])

        self.add_stop_btn.clicked.connect(self.add_stop)
        self.clear_btn.clicked.connect(self.clear_form)
        self.edit_btn.clicked.connect(self.edit_stop)
        self.delete_btn.clicked.connect(self.delete_stop)
        self.photo_btn.clicked.connect(self.add_photo)
        self.optimize_btn.clicked.connect(self.optimize_route)

    # -------------------- FUEL PAGE --------------------
    def setup_fuel_page(self):
        self.fuel_page = QWidget()
        layout = QVBoxLayout(self.fuel_page)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(20)

        form_card = QFrame()
        form_card.setProperty("class", "card")
        form_layout = QHBoxLayout(form_card)
        form_layout.setContentsMargins(12, 10, 12, 10)
        form_layout.setSpacing(10)

        self.fuel_date_edit = QDateTimeEdit()
        self.fuel_date_edit.setDisplayFormat("yyyy-MM-dd")
        self.fuel_date_edit.setDate(datetime.date.today())
        self.odometer_edit = QLineEdit()
        self.odometer_edit.setPlaceholderText("Odometer (km)")
        self.liters_edit = QLineEdit()
        self.liters_edit.setPlaceholderText("Liters")
        self.cost_edit = QLineEdit()
        self.cost_edit.setPlaceholderText("Cost (£)")
        self.fuel_notes_edit = QLineEdit()
        self.fuel_notes_edit.setPlaceholderText("Notes")
        self.add_fuel_btn = QPushButton("➕ Add Fuel Entry")
        self.add_fuel_btn.setFixedHeight(32)

        form_layout.addWidget(QLabel("Date:"))
        form_layout.addWidget(self.fuel_date_edit)
        form_layout.addWidget(QLabel("Odo:"))
        form_layout.addWidget(self.odometer_edit)
        form_layout.addWidget(QLabel("Liters:"))
        form_layout.addWidget(self.liters_edit)
        form_layout.addWidget(QLabel("Cost:"))
        form_layout.addWidget(self.cost_edit)
        form_layout.addWidget(QLabel("Notes:"))
        form_layout.addWidget(self.fuel_notes_edit)
        form_layout.addWidget(self.add_fuel_btn)
        layout.addWidget(form_card)

        self.fuel_table = QTableWidget()
        self.fuel_table.setColumnCount(5)
        self.fuel_table.setHorizontalHeaderLabels(["ID", "Date", "Odometer", "Liters", "Cost"])
        self.fuel_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.fuel_table.setAlternatingRowColors(True)
        layout.addWidget(self.fuel_table)

        summary_card = QFrame()
        summary_card.setProperty("class", "card")
        summary_layout = QHBoxLayout(summary_card)
        self.total_cost_label = QLabel("Total Fuel Cost: £0.00")
        self.total_cost_label.setProperty("class", "fuel-summary")
        self.avg_cons_label = QLabel("Average Consumption: -- L/100km")
        self.avg_cons_label.setProperty("class", "fuel-summary")
        summary_layout.addWidget(self.total_cost_label)
        summary_layout.addWidget(self.avg_cons_label)
        layout.addWidget(summary_card)

        self.del_fuel_btn = QPushButton("🗑️ Delete Selected Fuel Entry")
        self.del_fuel_btn.clicked.connect(self.delete_fuel)
        layout.addWidget(self.del_fuel_btn)

        self.add_fuel_btn.clicked.connect(self.add_fuel)

    # -------------------- REPORTS PAGE --------------------
    def setup_reports_page(self):
        self.reports_page = QWidget()
        layout = QVBoxLayout(self.reports_page)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(15)

        del_label = QLabel("📦 Deliveries")
        del_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #cba6f7;")
        layout.addWidget(del_label)

        del_btn_layout = QHBoxLayout()
        export_del_csv = QPushButton("📄 Export Deliveries (CSV)")
        export_del_csv.clicked.connect(self.export_deliveries_csv)
        export_del_txt = QPushButton("📄 Export Deliveries (TXT)")
        export_del_txt.clicked.connect(self.export_deliveries_txt)
        del_btn_layout.addWidget(export_del_csv)
        del_btn_layout.addWidget(export_del_txt)
        layout.addLayout(del_btn_layout)

        fuel_label = QLabel("⛽ Fuel")
        fuel_label.setStyleSheet("font-size: 14px; font-weight: bold; color: #cba6f7; margin-top: 10px;")
        layout.addWidget(fuel_label)

        fuel_btn_layout = QHBoxLayout()
        export_fuel_csv = QPushButton("⛽ Export Fuel (CSV)")
        export_fuel_csv.clicked.connect(self.export_fuel_csv)
        export_fuel_txt = QPushButton("⛽ Export Fuel (TXT)")
        export_fuel_txt.clicked.connect(self.export_fuel_txt)
        fuel_btn_layout.addWidget(export_fuel_csv)
        fuel_btn_layout.addWidget(export_fuel_txt)
        layout.addLayout(fuel_btn_layout)

        export_excel_btn = QPushButton("📊 Full Excel Report (Deliveries + Fuel)")
        export_excel_btn.setFixedHeight(45)
        export_excel_btn.clicked.connect(self.export_excel)
        layout.addWidget(export_excel_btn)

        layout.addStretch()

        clear_all_btn = QPushButton("⚠️ Delete All Data (Stops, Fuel, Photos)")
        clear_all_btn.setFixedHeight(45)
        clear_all_btn.setStyleSheet("background-color: #f38ba8; color: #1e1e2e;")
        clear_all_btn.clicked.connect(self.clear_all_data)
        layout.addWidget(clear_all_btn)

    # -------------------- SETTINGS PAGE --------------------
    def setup_settings_page(self):
        self.settings_page = QWidget()
        layout = QVBoxLayout(self.settings_page)
        layout.setContentsMargins(30, 30, 30, 30)
        layout.setSpacing(20)

        card = QFrame()
        card.setProperty("class", "card")
        card_layout = QVBoxLayout(card)
        card_layout.setSpacing(20)

        title = QLabel("⚙️ Application Settings")
        title.setStyleSheet("font-size: 18px; font-weight: bold;")
        card_layout.addWidget(title)

        key_layout = QHBoxLayout()
        key_layout.addWidget(QLabel("TomTom API Key:"))
        self.api_key_edit = QLineEdit()
        self.api_key_edit.setText(self.api_key)
        self.api_key_edit.setMinimumWidth(400)
        key_layout.addWidget(self.api_key_edit)
        self.save_key_btn = QPushButton("Save & Reload Map")
        self.save_key_btn.clicked.connect(self.save_api_key)
        key_layout.addWidget(self.save_key_btn)
        card_layout.addLayout(key_layout)

        info = QLabel(
            "🔑 You can get a free TomTom API key at https://developer.tomtom.com/\n"
            "Free tier: 2,500 map tile requests per day – more than enough for daily delivery routes."
        )
        info.setWordWrap(True)
        info.setStyleSheet("color: #a6adc8; font-size: 11px;")
        card_layout.addWidget(info)

        layout.addWidget(card)
        layout.addStretch()

    # -------------------- DATABASE OPERATIONS --------------------
    def load_data(self):
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("SELECT id, address, lat, lon, time_start, time_end, notes, photo_path, completed FROM deliveries")
        self.stops = []
        for row in c.fetchall():
            self.stops.append({
                "id": row[0], "address": row[1], "lat": row[2], "lon": row[3],
                "time_start": row[4], "time_end": row[5], "notes": row[6],
                "photo_path": row[7], "completed": bool(row[8])
            })
        c.execute("SELECT id, date, odometer, liters, cost, notes FROM fuel")
        self.fuel_entries = []
        for row in c.fetchall():
            self.fuel_entries.append({
                "id": row[0], "date": row[1], "odometer": row[2],
                "liters": row[3], "cost": row[4], "notes": row[5]
            })
        conn.close()
        self.current_order = [s["id"] for s in self.stops]
        self.refresh_tables()
        self.update_fuel_summary()

    def refresh_tables(self):
        if hasattr(self, 'stop_table'):
            self.stop_table.setRowCount(len(self.stops))
            for i, s in enumerate(self.stops):
                self.stop_table.setItem(i, 0, QTableWidgetItem(str(s["id"])))
                self.stop_table.setItem(i, 1, QTableWidgetItem(s["address"]))
                time_win = f"{s['time_start']} - {s['time_end']}" if s['time_start'] else ""
                self.stop_table.setItem(i, 2, QTableWidgetItem(time_win))
                self.stop_table.setItem(i, 3, QTableWidgetItem(s["notes"] or ""))
                photo_icon = "📷" if s["photo_path"] and os.path.exists(s["photo_path"]) else ""
                self.stop_table.setItem(i, 4, QTableWidgetItem(photo_icon))
                done = "✓" if s["completed"] else ""
                self.stop_table.setItem(i, 5, QTableWidgetItem(done))
            self.stop_table.resizeRowsToContents()

        if hasattr(self, 'fuel_table'):
            self.fuel_table.setRowCount(len(self.fuel_entries))
            for i, f in enumerate(self.fuel_entries):
                self.fuel_table.setItem(i, 0, QTableWidgetItem(str(f["id"])))
                self.fuel_table.setItem(i, 1, QTableWidgetItem(f["date"]))
                self.fuel_table.setItem(i, 2, QTableWidgetItem(str(f["odometer"])))
                self.fuel_table.setItem(i, 3, QTableWidgetItem(str(f["liters"])))
                self.fuel_table.setItem(i, 4, QTableWidgetItem(str(f["cost"])))
            self.fuel_table.resizeRowsToContents()

    def update_fuel_summary(self):
        total = sum(f["cost"] for f in self.fuel_entries)
        self.total_cost_label.setText(f"Total Fuel Cost: £{total:.2f}")
        if len(self.fuel_entries) >= 2:
            sorted_f = sorted(self.fuel_entries, key=lambda x: x["date"])
            km = sorted_f[-1]["odometer"] - sorted_f[0]["odometer"]
            liters = sum(f["liters"] for f in sorted_f)
            if km > 0:
                avg = (liters / km) * 100
                self.avg_cons_label.setText(f"Average Consumption: {avg:.1f} L/100km")
            else:
                self.avg_cons_label.setText("Average Consumption: N/A (insufficient km)")
        else:
            self.avg_cons_label.setText("Average Consumption: need 2+ fill-ups")

    # -------------------- ACTIONS --------------------
    def geocode_tomtom(self, address):
        url = f"https://api.tomtom.com/search/2/geocode/{address}.json?key={self.api_key}&limit=1"
        try:
            resp = requests.get(url, timeout=5)
            data = resp.json()
            if data.get('results'):
                pos = data['results'][0]['position']
                return pos['lat'], pos['lon']
        except:
            pass
        return None, None

    def add_stop(self):
        addr = self.address_edit.text().strip()
        if not addr:
            QMessageBox.warning(self, "Missing", "Address is required.")
            return
        start = self.time_start_edit.time().toString("HH:mm")
        end = self.time_end_edit.time().toString("HH:mm")
        notes = self.notes_edit.text().strip()
        self.status_label.setText("Geocoding address...")
        def run():
            lat, lon = self.geocode_tomtom(addr)
            if lat is None:
                lat, lon = 52.4068, -1.5197
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute("INSERT INTO deliveries (address, lat, lon, time_start, time_end, notes) VALUES (?,?,?,?,?,?)",
                      (addr, lat, lon, start, end, notes))
            conn.commit()
            conn.close()
            self.load_data()
            self.clear_form()
            self.status_label.setText("Stop added.")
        threading.Thread(target=run).start()

    def clear_form(self):
        self.address_edit.clear()
        self.notes_edit.clear()
        self.time_start_edit.setTime(datetime.time(9,0))
        self.time_end_edit.setTime(datetime.time(10,0))

    def edit_stop(self):
        selected = self.stop_table.currentRow()
        if selected < 0:
            QMessageBox.warning(self, "Select", "Select a stop to edit.")
            return
        sid = int(self.stop_table.item(selected, 0).text())
        stop = next(s for s in self.stops if s["id"] == sid)
        new_addr, ok = QInputDialog.getText(self, "Edit", "Address:", text=stop["address"])
        if not ok or not new_addr:
            return
        new_start, ok = QInputDialog.getText(self, "Edit", "Start time (HH:MM):", text=stop["time_start"])
        if not ok:
            return
        new_end, ok = QInputDialog.getText(self, "Edit", "End time (HH:MM):", text=stop["time_end"])
        if not ok:
            return
        new_notes, ok = QInputDialog.getText(self, "Edit", "Notes:", text=stop["notes"])
        if not ok:
            return
        self.status_label.setText("Updating geocoding...")
        def run():
            lat, lon = self.geocode_tomtom(new_addr)
            if lat is None:
                lat, lon = stop["lat"], stop["lon"]
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute("UPDATE deliveries SET address=?, lat=?, lon=?, time_start=?, time_end=?, notes=? WHERE id=?",
                      (new_addr, lat, lon, new_start, new_end, new_notes, sid))
            conn.commit()
            conn.close()
            self.load_data()
            self.status_label.setText("Stop updated.")
        threading.Thread(target=run).start()

    def delete_stop(self):
        selected = self.stop_table.currentRow()
        if selected < 0:
            return
        sid = int(self.stop_table.item(selected, 0).text())
        if QMessageBox.question(self, "Confirm", "Delete this stop?", QMessageBox.Yes|QMessageBox.No) == QMessageBox.Yes:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute("DELETE FROM deliveries WHERE id=?", (sid,))
            conn.commit()
            conn.close()
            self.load_data()
            self.status_label.setText("Stop deleted.")

    def add_photo(self):
        selected = self.stop_table.currentRow()
        if selected < 0:
            QMessageBox.warning(self, "Select", "Select a stop first.")
            return
        sid = int(self.stop_table.item(selected, 0).text())
        file_path, _ = QFileDialog.getOpenFileName(self, "Select Photo", "", "Images (*.png *.jpg *.jpeg)")
        if file_path:
            dest = PHOTOS_DIR / f"stop_{sid}_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}{os.path.splitext(file_path)[1]}"
            shutil.copy2(file_path, str(dest))
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute("UPDATE deliveries SET photo_path=? WHERE id=?", (str(dest), sid))
            conn.commit()
            conn.close()
            self.load_data()
            self.status_label.setText("Photo added.")
            pixmap = QPixmap(str(dest))
            if not pixmap.isNull():
                scaled = pixmap.scaled(100, 100, Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self.photo_label.setPixmap(scaled)

    def optimize_route(self):
        if not self.stops:
            QMessageBox.information(self, "Info", "No stops to optimise.")
            return
        unoptimized = [s for s in self.stops if not s["completed"]]
        if len(unoptimized) < 2:
            QMessageBox.information(self, "Info", "Need at least 2 pending stops.")
            return
        start = (unoptimized[0]["lat"], unoptimized[0]["lon"])
        ordered = []
        remaining = unoptimized.copy()
        while remaining:
            nearest = min(remaining, key=lambda s: haversine(start[0], start[1], s["lat"], s["lon"]))
            ordered.append(nearest)
            start = (nearest["lat"], nearest["lon"])
            remaining.remove(nearest)
        self.current_order = [s["id"] for s in ordered]
        new_stops = []
        for sid in self.current_order:
            new_stops.append(next(s for s in self.stops if s["id"] == sid))
        self.stops = new_stops
        self.refresh_tables()
        self.status_label.setText("Route optimised (nearest neighbour).")
        QMessageBox.information(self, "Route", "Stops reordered for optimal route.")

    def add_fuel(self):
        try:
            date = self.fuel_date_edit.date().toString("yyyy-MM-dd")
            odo = float(self.odometer_edit.text())
            liters = float(self.liters_edit.text())
            cost = float(self.cost_edit.text())
            notes = self.fuel_notes_edit.text()
        except ValueError:
            QMessageBox.warning(self, "Invalid", "Please enter valid numbers.")
            return
        conn = sqlite3.connect(DB_PATH)
        c = conn.cursor()
        c.execute("INSERT INTO fuel (date, odometer, liters, cost, notes) VALUES (?,?,?,?,?)",
                  (date, odo, liters, cost, notes))
        conn.commit()
        conn.close()
        self.load_data()
        self.status_label.setText("Fuel entry added.")
        self.odometer_edit.clear()
        self.liters_edit.clear()
        self.cost_edit.clear()
        self.fuel_notes_edit.clear()

    def delete_fuel(self):
        selected = self.fuel_table.currentRow()
        if selected < 0:
            return
        fid = int(self.fuel_table.item(selected, 0).text())
        if QMessageBox.question(self, "Confirm", "Delete this fuel entry?", QMessageBox.Yes|QMessageBox.No) == QMessageBox.Yes:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute("DELETE FROM fuel WHERE id=?", (fid,))
            conn.commit()
            conn.close()
            self.load_data()
            self.status_label.setText("Fuel entry deleted.")

    # -------------------- EXPORTS --------------------
    def export_deliveries_txt(self):
        filename, _ = QFileDialog.getSaveFileName(self, "Save Deliveries as Text", "deliveries.txt", "Text Files (*.txt)")
        if filename:
            with open(filename, 'w', encoding='utf-8') as f:
                f.write("DELIVERY REPORT\n")
                f.write("=" * 60 + "\n")
                f.write(f"Generated: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write("=" * 60 + "\n\n")
                for s in self.stops:
                    f.write(f"ID: {s['id']}\n")
                    f.write(f"Address: {s['address']}\n")
                    f.write(f"Time Window: {s['time_start']} - {s['time_end']}\n")
                    f.write(f"Notes: {s['notes'] or '—'}\n")
                    f.write(f"Photo: {'Yes' if s['photo_path'] and os.path.exists(s['photo_path']) else 'No'}\n")
                    f.write(f"Completed: {'✓' if s['completed'] else '✗'}\n")
                    f.write("-" * 40 + "\n")
            self.status_label.setText(f"Deliveries exported to {filename}")

    def export_fuel_txt(self):
        filename, _ = QFileDialog.getSaveFileName(self, "Save Fuel as Text", "fuel.txt", "Text Files (*.txt)")
        if filename:
            with open(filename, 'w', encoding='utf-8') as f:
                f.write("FUEL LOG REPORT\n")
                f.write("=" * 60 + "\n")
                f.write(f"Generated: {datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write("=" * 60 + "\n\n")
                total_cost = 0.0
                for fe in self.fuel_entries:
                    f.write(f"ID: {fe['id']}\n")
                    f.write(f"Date: {fe['date']}\n")
                    f.write(f"Odometer: {fe['odometer']} km\n")
                    f.write(f"Liters: {fe['liters']}\n")
                    f.write(f"Cost: £{fe['cost']:.2f}\n")
                    f.write(f"Notes: {fe['notes'] or '—'}\n")
                    f.write("-" * 40 + "\n")
                    total_cost += fe['cost']
                f.write("\n" + "=" * 60 + "\n")
                f.write(f"TOTAL FUEL COST: £{total_cost:.2f}\n")
            self.status_label.setText(f"Fuel log exported to {filename}")

    def export_deliveries_csv(self):
        import csv
        filename, _ = QFileDialog.getSaveFileName(self, "Save Deliveries CSV", "deliveries.csv", "CSV (*.csv)")
        if filename:
            with open(filename, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(["ID", "Address", "Time Start", "Time End", "Notes", "Photo Path", "Completed"])
                for s in self.stops:
                    writer.writerow([s["id"], s["address"], s["time_start"], s["time_end"], s["notes"], s["photo_path"], s["completed"]])
            self.status_label.setText(f"Exported to {filename}")

    def export_fuel_csv(self):
        import csv
        filename, _ = QFileDialog.getSaveFileName(self, "Save Fuel CSV", "fuel.csv", "CSV (*.csv)")
        if filename:
            with open(filename, 'w', newline='', encoding='utf-8') as f:
                writer = csv.writer(f)
                writer.writerow(["ID", "Date", "Odometer", "Liters", "Cost", "Notes"])
                for f_e in self.fuel_entries:
                    writer.writerow([f_e["id"], f_e["date"], f_e["odometer"], f_e["liters"], f_e["cost"], f_e["notes"]])
            self.status_label.setText(f"Exported to {filename}")

    def export_excel(self):
        try:
            import openpyxl
        except ImportError:
            QMessageBox.warning(self, "Missing", "Install openpyxl: pip install openpyxl")
            return
        filename, _ = QFileDialog.getSaveFileName(self, "Save Excel Report", "report.xlsx", "Excel (*.xlsx)")
        if filename:
            wb = openpyxl.Workbook()
            ws_del = wb.active
            ws_del.title = "Deliveries"
            ws_del.append(["ID", "Address", "Time Start", "Time End", "Notes", "Completed"])
            for s in self.stops:
                ws_del.append([s["id"], s["address"], s["time_start"], s["time_end"], s["notes"], s["completed"]])
            ws_fuel = wb.create_sheet("Fuel")
            ws_fuel.append(["ID", "Date", "Odometer", "Liters", "Cost", "Notes"])
            for f_e in self.fuel_entries:
                ws_fuel.append([f_e["id"], f_e["date"], f_e["odometer"], f_e["liters"], f_e["cost"], f_e["notes"]])
            wb.save(filename)
            self.status_label.setText(f"Excel report saved to {filename}")

    def clear_all_data(self):
        reply = QMessageBox.question(self, "Confirm Delete", "Delete ALL stops, fuel, and photos?", QMessageBox.Yes|QMessageBox.No)
        if reply == QMessageBox.Yes:
            conn = sqlite3.connect(DB_PATH)
            c = conn.cursor()
            c.execute("DELETE FROM deliveries")
            c.execute("DELETE FROM fuel")
            conn.commit()
            conn.close()
            if PHOTOS_DIR.exists():
                shutil.rmtree(PHOTOS_DIR)
                PHOTOS_DIR.mkdir(exist_ok=True)
            self.load_data()
            self.photo_label.clear()
            self.status_label.setText("All data cleared.")

    def save_api_key(self):
        new_key = self.api_key_edit.text().strip()
        if not new_key:
            QMessageBox.warning(self, "Warning", "API key cannot be empty.")
            return
        self.api_key = new_key
        save_config(self.api_key)
        self.reload_map()
        QMessageBox.information(self, "Success", "API key updated and map reloaded.")

if __name__ == "__main__":
    app = QApplication(sys.argv)
    app.setFont(QFont("Segoe UI", 10))
    window = DeliveryApp()
    window.show()
    sys.exit(app.exec())
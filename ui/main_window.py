"""Main Window — Sidebar navigation + stacked panels."""
import logging

log = logging.getLogger("main_window")
from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QIcon, QPixmap, QPainter, QColor, QFont
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QStackedWidget, QLabel, QPushButton, QStatusBar, QFrame,
)

from config import (
    APP_NAME, APP_VERSION, THEME, STYLESHEET,
    load_config, save_config,
)
from figma_api import FigmaAPI
from ui.file_panel import FilePanel
from ui.tree_panel import TreePanel
from ui.extraction_panel import ExtractionPanel
from ui.history_panel import HistoryPanel


class SidebarButton(QPushButton):
    """Custom sidebar navigation button."""

    def __init__(self, text, icon_char="", parent=None):
        super().__init__(parent)
        self.setText(f"  {icon_char}  {text}" if icon_char else f"  {text}")
        self.setCheckable(True)
        self.setFixedHeight(44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(f"""
            QPushButton {{
                background-color: transparent;
                color: {THEME['text_secondary']};
                border: none;
                border-radius: 6px;
                text-align: left;
                padding: 0 12px;
                font-size: 13px;
                font-weight: normal;
                min-width: 0;
                min-height: 40px;
            }}
            QPushButton:hover {{
                background-color: {THEME['sidebar_hover']};
                color: #ffffff;
            }}
            QPushButton:checked {{
                background-color: {THEME['sidebar_active']};
                color: {THEME['accent_teal']};
                font-weight: bold;
            }}
        """)


class MainWindow(QMainWindow):
    """Figma Mapper main window."""

    def __init__(self):
        super().__init__()
        self.config = load_config()
        self.api = None
        self._setup_window()
        self._setup_ui()
        self._connect_signals()
        self._restore_geometry()
        log.info("MainWindow initialized")

    def _setup_window(self):
        self.setWindowTitle(APP_NAME)
        self.setMinimumSize(900, 600)
        self.setStyleSheet(STYLESHEET)

        # Create app icon (teal square with FM)
        icon_pixmap = QPixmap(64, 64)
        icon_pixmap.fill(QColor(THEME['accent_teal']))
        painter = QPainter(icon_pixmap)
        painter.setPen(QColor(THEME['bg_primary']))
        painter.setFont(QFont("Segoe UI", 24, QFont.Weight.Bold))
        painter.drawText(icon_pixmap.rect(), Qt.AlignmentFlag.AlignCenter, "FM")
        painter.end()
        self.setWindowIcon(QIcon(icon_pixmap))

    def _setup_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Sidebar
        sidebar = QFrame()
        sidebar.setFixedWidth(200)
        sidebar.setObjectName("sidebar")
        sidebar.setStyleSheet(f"""
            QFrame#sidebar {{
                background-color: {THEME['sidebar_bg']};
                border-right: 1px solid {THEME['border']};
            }}
        """)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(8, 16, 8, 16)
        sidebar_layout.setSpacing(4)

        # App title in sidebar
        app_label = QLabel(APP_NAME)
        app_label.setStyleSheet(f"""
            color: {THEME['accent_teal']};
            font-size: 16px;
            font-weight: bold;
            padding: 8px 12px;
        """)
        sidebar_layout.addWidget(app_label)

        version_label = QLabel(f"v{APP_VERSION}")
        version_label.setStyleSheet(f"""
            color: {THEME['text_muted']};
            font-size: 10px;
            padding: 0 12px 12px 12px;
        """)
        sidebar_layout.addWidget(version_label)

        # Navigation buttons
        self.nav_buttons = []
        nav_items = [
            ("Arquivo", "\U0001F4C1"),
            ("Paginas", "\U0001F4C4"),
            ("Extracao", "\U0001F4CA"),
            ("Historico", "\U0001F4DC"),
            ("Config", "\u2699"),
        ]
        for text, icon in nav_items:
            btn = SidebarButton(text, icon)
            btn.clicked.connect(lambda checked, t=text: self._navigate(t))
            sidebar_layout.addWidget(btn)
            self.nav_buttons.append((text, btn))

        sidebar_layout.addStretch()

        # Token status in sidebar
        self.sidebar_status = QLabel("Token: nao configurado")
        self.sidebar_status.setStyleSheet(f"""
            color: {THEME['text_muted']};
            font-size: 11px;
            padding: 8px 12px;
        """)
        self.sidebar_status.setWordWrap(True)
        sidebar_layout.addWidget(self.sidebar_status)

        main_layout.addWidget(sidebar)

        # Stacked panels
        self.stack = QStackedWidget()
        self.stack.setStyleSheet(f"background-color: {THEME['bg_primary']};")

        # Panel 0: File (token + URL)
        self.file_panel = FilePanel(self.config, lambda token: FigmaAPI(token))
        self.stack.addWidget(self.file_panel)

        # Panel 1: Tree (pages)
        self.tree_panel = TreePanel()
        self.stack.addWidget(self.tree_panel)

        # Panel 2: Extraction (real)
        self.extraction_panel = ExtractionPanel()
        self.stack.addWidget(self.extraction_panel)

        # Panel 3: History (real)
        self.history_panel = HistoryPanel()
        self.stack.addWidget(self.history_panel)

        # Panel 4: Config (placeholder)
        config_placeholder = QLabel("Configuracoes\n(em desenvolvimento)")
        config_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
        config_placeholder.setStyleSheet(f"color: {THEME['text_muted']}; font-size: 16px;")
        self.stack.addWidget(config_placeholder)

        main_layout.addWidget(self.stack, 1)

        # Status bar
        self.status = QStatusBar()
        self.setStatusBar(self.status)
        self.status.showMessage("Pronto")

        # Start on file panel
        self._navigate("Arquivo")

    def _connect_signals(self):
        self.file_panel.token_validated.connect(self._on_token_validated)
        self.file_panel.file_loaded.connect(self._on_file_loaded)
        self.file_panel.status_message.connect(self.status.showMessage)
        self.tree_panel.status_message.connect(self.status.showMessage)
        self.tree_panel.extract_requested.connect(self._on_extract_requested)

    def _navigate(self, name):
        panel_map = {
            "Arquivo": 0, "Paginas": 1, "Extracao": 2,
            "Historico": 3, "Config": 4,
        }
        idx = panel_map.get(name, 0)
        self.stack.setCurrentIndex(idx)

        for btn_name, btn in self.nav_buttons:
            btn.setChecked(btn_name == name)

    def _on_token_validated(self, handle):
        self.sidebar_status.setText(f"Token OK: {handle}")
        self.sidebar_status.setStyleSheet(f"""
            color: {THEME['success']};
            font-size: 11px;
            padding: 8px 12px;
        """)
        save_config(self.config)

    def _on_file_loaded(self, file_data):
        log.info(f"File loaded: {file_data.get('name', '?')}, {len(file_data.get('pages', []))} pages")
        self.tree_panel.load_file(file_data)
        self._navigate("Paginas")
        self.setWindowTitle(f"{APP_NAME} — {file_data.get('name', '')}")

        # Update recent files
        recent = self.config.get("recent_files", [])
        entry = {
            "key": file_data.get("file_key", ""),
            "name": file_data.get("name", ""),
            "url": file_data.get("url", ""),
            "last_extracted": "",
            "pages_extracted": 0,
            "total_frames": sum(p["child_count"] for p in file_data.get("pages", [])),
        }
        recent = [r for r in recent if r.get("key") != entry["key"]]
        recent.insert(0, entry)
        self.config["recent_files"] = recent[:10]
        save_config(self.config)

    def _on_extract_requested(self, selected):
        import os, re
        from datetime import datetime
        self._navigate("Extracao")

        file_data = self.tree_panel.file_data
        if not file_data:
            self.status.showMessage("Erro: nenhum arquivo carregado")
            return

        file_key = file_data.get("file_key", "unknown")
        file_name = file_data.get("name", "Unknown")

        # Cache path
        from config import APP_DIR
        cache_path = os.path.join(APP_DIR, "_cache", f"{file_key}.json")
        if not os.path.exists(cache_path):
            self.status.showMessage("Erro: cache nao encontrado. Recarregue o arquivo.")
            return

        # Output directory
        safe_name = re.sub(r'[^\w\s-]', '', file_name).strip().replace(' ', '_')
        date_str = datetime.now().strftime("%Y-%m-%d")
        output_dir = os.path.join(
            self.config.get("output_dir", os.path.join(APP_DIR, "Figma_Mapper_Output")),
            f"{safe_name}_{date_str}",
        )

        file_meta = {
            "key": file_key,
            "name": file_name,
            "version": file_data.get("version", ""),
            "lastModified": file_data.get("lastModified", ""),
        }

        self.status.showMessage(f"Extraindo {len(selected)} paginas...")
        token = self.config.get("token", "")
        self.extraction_panel.start_extraction(
            cache_path, selected, file_meta, output_dir,
            token=token, file_key=file_key,
        )

    def _restore_geometry(self):
        geo = self.config.get("window_geometry", {})
        self.setGeometry(
            geo.get("x", 100), geo.get("y", 100),
            geo.get("w", 1100), geo.get("h", 750),
        )

    def closeEvent(self, event):
        geo = self.geometry()
        self.config["window_geometry"] = {
            "x": geo.x(), "y": geo.y(),
            "w": geo.width(), "h": geo.height(),
        }
        save_config(self.config)
        super().closeEvent(event)

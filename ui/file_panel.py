"""File Panel — Token input + URL loading."""
import logging

log = logging.getLogger("file_panel")

from PyQt6.QtCore import Qt, pyqtSignal, QThread
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QFrame,
)

from config import THEME
from figma_api import FigmaAPI


class TokenValidator(QThread):
    """Background thread to validate Figma token."""
    finished = pyqtSignal(bool, str)  # success, message

    def __init__(self, api):
        super().__init__()
        self.api = api

    def run(self):
        try:
            log.debug("TokenValidator: starting validation...")
            result = self.api.validate_token_sync()
            email = result.get("email", "unknown")
            handle = result.get("handle", email)
            log.info(f"TokenValidator: success - {handle}")
            self.finished.emit(True, f"{handle}")
        except Exception as e:
            log.error(f"TokenValidator: failed - {e}")
            self.finished.emit(False, str(e))


class FileLoader(QThread):
    """Background thread to load Figma file pages."""
    finished = pyqtSignal(bool, object)  # success, pages_list or error_msg

    def __init__(self, api, file_key):
        super().__init__()
        self.api = api
        self.file_key = file_key

    def run(self):
        try:
            log.debug(f"FileLoader: loading file_key={self.file_key}")
            file_meta, pages = self.api.get_file_pages_sync(self.file_key)
            result = {
                "pages": pages,
                "name": file_meta.get("name", "Unknown"),
                "version": file_meta.get("version", ""),
                "lastModified": file_meta.get("lastModified", ""),
            }
            result["cache_status"] = file_meta.get("cache_status", "fresh")
            log.info(f"FileLoader: success - {result['name']}, {len(pages)} pages (status: {result['cache_status']})")
            self.finished.emit(True, result)
        except Exception as e:
            log.error(f"FileLoader: failed - {e}", exc_info=True)
            self.finished.emit(False, str(e))


class FilePanel(QWidget):
    """Panel for token and URL input."""
    token_validated = pyqtSignal(str)  # user handle
    file_loaded = pyqtSignal(dict)    # file data with pages
    status_message = pyqtSignal(str)  # status bar message

    def __init__(self, config, api_factory):
        super().__init__()
        self.config = config
        self.api_factory = api_factory  # callable(token) -> FigmaAPI
        self.api = None
        self._validator = None
        self._loader = None
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(24, 24, 24, 24)

        # Title
        title = QLabel("Figma Mapper")
        title.setObjectName("title")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        subtitle = QLabel("Extraia tudo de qualquer arquivo Figma")
        subtitle.setObjectName("subtitle")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(subtitle)

        layout.addSpacing(16)

        # Token section
        token_frame = QFrame()
        token_frame.setObjectName("card")
        token_frame.setStyleSheet(f"""
            QFrame#card QLabel {{ background-color: transparent; }}
            QFrame#card {{
                background-color: {THEME['bg_secondary']};
                border: 1px solid {THEME['border']};
                border-radius: 8px;
                padding: 16px;
            }}
        """)
        token_layout = QVBoxLayout(token_frame)

        token_label = QLabel("Token Pessoal Figma")
        token_label.setStyleSheet(f"color: {THEME['text_secondary']}; font-size: 12px;")
        token_layout.addWidget(token_label)

        token_row = QHBoxLayout()
        self.token_input = QLineEdit()
        self.token_input.setPlaceholderText("figd_...")
        self.token_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.token_input.setText(self.config.get("token", ""))
        token_row.addWidget(self.token_input)

        self.token_toggle = QPushButton("Mostrar")
        self.token_toggle.setObjectName("secondary")
        self.token_toggle.setMinimumWidth(80)
        self.token_toggle.clicked.connect(self._toggle_token_visibility)
        token_row.addWidget(self.token_toggle)

        self.validate_btn = QPushButton("Validar")
        self.validate_btn.setMinimumWidth(90)
        self.validate_btn.clicked.connect(self._validate_token)
        token_row.addWidget(self.validate_btn)

        token_layout.addLayout(token_row)

        self.token_status = QLabel("")
        self.token_status.setStyleSheet(f"font-size: 12px; color: {THEME['text_muted']};")
        token_layout.addWidget(self.token_status)

        layout.addWidget(token_frame)

        # URL section
        url_frame = QFrame()
        url_frame.setObjectName("card")
        url_frame.setStyleSheet(f"""
            QFrame#card QLabel {{ background-color: transparent; }}
            QFrame#card {{
                background-color: {THEME['bg_secondary']};
                border: 1px solid {THEME['border']};
                border-radius: 8px;
                padding: 16px;
            }}
        """)
        url_layout = QVBoxLayout(url_frame)

        url_label = QLabel("URL do Arquivo Figma")
        url_label.setStyleSheet(f"color: {THEME['text_secondary']}; font-size: 12px;")
        url_layout.addWidget(url_label)

        url_row = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://www.figma.com/design/...")
        self.url_input.returnPressed.connect(self._load_file)
        url_row.addWidget(self.url_input)

        self.load_btn = QPushButton("Carregar")
        self.load_btn.setMinimumWidth(100)
        self.load_btn.clicked.connect(self._load_file)
        self.load_btn.setEnabled(False)
        url_row.addWidget(self.load_btn)

        url_layout.addLayout(url_row)

        self.url_status = QLabel("")
        self.url_status.setStyleSheet(f"font-size: 12px; color: {THEME['text_muted']};")
        url_layout.addWidget(self.url_status)

        layout.addWidget(url_frame)

        # Recent files section
        self.recent_frame = QFrame()
        self.recent_frame.setObjectName("card")
        self.recent_frame.setStyleSheet(f"""
            QFrame#card QLabel {{ background-color: transparent; }}
            QFrame#card {{
                background-color: {THEME['bg_secondary']};
                border: 1px solid {THEME['border']};
                border-radius: 8px;
                padding: 16px;
            }}
        """)
        recent_layout = QVBoxLayout(self.recent_frame)
        recent_label = QLabel("Arquivos Recentes")
        recent_label.setStyleSheet(f"color: {THEME['text_secondary']}; font-size: 12px;")
        recent_layout.addWidget(recent_label)

        self.recent_list_layout = QVBoxLayout()
        recent_layout.addLayout(self.recent_list_layout)
        layout.addWidget(self.recent_frame)

        self._populate_recent()

        layout.addStretch()

        # Auto-validate if token is saved
        if self.config.get("token", ""):
            self._validate_token()

    def _toggle_token_visibility(self):
        if self.token_input.echoMode() == QLineEdit.EchoMode.Password:
            self.token_input.setEchoMode(QLineEdit.EchoMode.Normal)
            self.token_toggle.setText("Ocultar")
        else:
            self.token_input.setEchoMode(QLineEdit.EchoMode.Password)
            self.token_toggle.setText("Mostrar")

    def _validate_token(self):
        token = self.token_input.text().strip()
        if not token:
            self.token_status.setText("Token vazio")
            self.token_status.setStyleSheet(f"font-size: 12px; color: {THEME['error']};")
            return

        self.validate_btn.setEnabled(False)
        self.token_status.setText("Validando...")
        self.token_status.setStyleSheet(f"font-size: 12px; color: {THEME['warning']};")

        self.api = self.api_factory(token)
        self._validator = TokenValidator(self.api)
        self._validator.finished.connect(self._on_token_validated)
        self._validator.start()

    def _on_token_validated(self, success, message):
        self.validate_btn.setEnabled(True)
        if success:
            self.token_status.setText(f"Conectado como {message}")
            self.token_status.setStyleSheet(f"font-size: 12px; color: {THEME['success']};")
            self.load_btn.setEnabled(True)
            self.config["token"] = self.token_input.text().strip()
            self.token_validated.emit(message)
            self.status_message.emit(f"Token OK | {message}")
        else:
            self.token_status.setText(f"Falha: {message[:80]}")
            self.token_status.setStyleSheet(f"font-size: 12px; color: {THEME['error']};")
            self.load_btn.setEnabled(False)
            self.status_message.emit("Token invalido")

    def _load_file(self):
        url = self.url_input.text().strip()
        if not url or not self.api:
            return

        # Validate it's a Figma URL
        if "figma.com" not in url and len(url) < 20:
            self.url_status.setText("URL invalida — cole uma URL do Figma (figma.com/design/...)")
            self.url_status.setStyleSheet(f"font-size: 12px; color: {THEME['error']};")
            return
        if "figma.com" not in url and "/" in url:
            self.url_status.setText("Isso nao parece ser uma URL do Figma")
            self.url_status.setStyleSheet(f"font-size: 12px; color: {THEME['error']};")
            return

        file_key = FigmaAPI.extract_file_key(url)

        self.load_btn.setEnabled(False)
        self.url_status.setText(f"Carregando {file_key[:12]}...")
        self.url_status.setStyleSheet(f"font-size: 12px; color: {THEME['warning']};")
        self.status_message.emit(f"Carregando arquivo {file_key[:12]}...")

        self._loader = FileLoader(self.api, file_key)
        self._loader.finished.connect(self._on_file_loaded)
        self._loader.start()

    def _on_file_loaded(self, success, result):
        log.debug(f"_on_file_loaded: success={success}")
        self.load_btn.setEnabled(True)
        if success:
            name = result["name"]
            page_count = len(result["pages"])
            total_frames = sum(p["child_count"] for p in result["pages"])
            self.url_status.setText(f"{name} — {page_count} paginas, {total_frames} frames")
            self.url_status.setStyleSheet(f"font-size: 12px; color: {THEME['success']};")
            cache_st = result.get("cache_status", "fresh")
            status_map = {"cached": "do cache (sem mudancas)", "updated": "ATUALIZADO", "fresh": "baixado"}
            self.status_message.emit(f"{name} | {page_count} paginas | {total_frames} frames | {status_map.get(cache_st, cache_st)}")

            result["file_key"] = FigmaAPI.extract_file_key(self.url_input.text().strip())
            result["url"] = self.url_input.text().strip()
            self.file_loaded.emit(result)
        else:
            self.url_status.setText(f"Erro: {result[:80]}")
            self.url_status.setStyleSheet(f"font-size: 12px; color: {THEME['error']};")
            self.status_message.emit("Erro ao carregar arquivo")

    def _populate_recent(self):
        # Clear existing
        while self.recent_list_layout.count():
            child = self.recent_list_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()

        recent = self.config.get("recent_files", [])
        if not recent:
            empty = QLabel("Nenhum arquivo recente")
            empty.setStyleSheet(f"color: {THEME['text_muted']}; font-size: 12px;")
            self.recent_list_layout.addWidget(empty)
            return

        for entry in recent[:5]:
            row = QHBoxLayout()
            name_label = QLabel(f"{entry.get('name', 'Unknown')}")
            name_label.setStyleSheet(f"color: {THEME['text_primary']};")
            row.addWidget(name_label)

            date_label = QLabel(entry.get("last_extracted", "")[:10])
            date_label.setStyleSheet(f"color: {THEME['text_muted']}; font-size: 11px;")
            row.addWidget(date_label)

            btn = QPushButton("Abrir")
            btn.setObjectName("secondary")
            btn.setMinimumWidth(60)
            btn.setFixedHeight(28)
            url = entry.get("url", "")
            btn.clicked.connect(lambda _, u=url: self._open_recent(u))
            row.addWidget(btn)

            container = QWidget()
            container.setLayout(row)
            self.recent_list_layout.addWidget(container)

    def _open_recent(self, url):
        self.url_input.setText(url)
        self._load_file()

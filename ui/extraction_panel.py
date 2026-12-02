"""Extraction Panel — Progress bars, log, and results."""
import json
import os
import re
import time
import logging

from PyQt6.QtCore import Qt, pyqtSignal, QThread
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QProgressBar,
    QPushButton, QTextEdit, QFrame, QScrollArea, QCheckBox,
)

from config import THEME, DEFAULT_OUTPUT_DIR
from extractors.tree_walker import (
    walk_page, build_page_json, save_page_json, save_manifest,
    export_screen_images,
)
from figma_api import FigmaAPI

log = logging.getLogger("extraction_panel")


class ExtractionWorker(QThread):
    """Background thread for extraction."""
    page_started = pyqtSignal(str, int, int)       # page_name, page_idx, total_pages
    page_progress = pyqtSignal(str, int, int, int)  # page_name, pct, processed, total
    page_finished = pyqtSignal(str, dict)           # page_name, summary_dict
    all_finished = pyqtSignal(dict)                  # final_summary
    log_message = pyqtSignal(str)                    # log line
    error = pyqtSignal(str)                          # error message

    def __init__(self, cache_path, selected_pages, file_meta, output_dir,
                 token=None, file_key=None, export_screens=False):
        super().__init__()
        self.cache_path = cache_path
        self.selected_pages = selected_pages
        self.file_meta = file_meta
        self.output_dir = output_dir
        self.token = token
        self.file_key = file_key
        self.export_screens = export_screens
        self._cancelled = False

    def cancel(self):
        self._cancelled = True

    def run(self):
        try:
            self.log_message.emit("Carregando arvore do cache...")
            with open(self.cache_path, "r", encoding="utf-8") as f:
                file_data = json.load(f)
            self.log_message.emit(f"Cache carregado ({os.path.getsize(self.cache_path) / 1024 / 1024:.1f} MB)")

            document = file_data.get("document", {})
            all_pages = {child["id"]: child for child in document.get("children", [])}

            os.makedirs(self.output_dir, exist_ok=True)
            pages_info = []
            total_pages = len(self.selected_pages)
            start_time = time.time()

            for idx, sel in enumerate(self.selected_pages):
                if self._cancelled:
                    self.log_message.emit("Extracao cancelada pelo usuario.")
                    break

                page_data = sel["page"]
                page_name = page_data["name"]
                page_id = page_data["id"]
                self.page_started.emit(page_name, idx, total_pages)
                self.log_message.emit(f"[{idx+1}/{total_pages}] Extraindo: {page_name}")

                page_node = all_pages.get(page_id)
                if not page_node:
                    self.log_message.emit(f"  AVISO: pagina {page_id} nao encontrada no cache")
                    continue

                def progress_cb(pct, processed, total):
                    self.page_progress.emit(page_name, pct, processed, total)

                result = walk_page(page_node, progress_cb)

                page_json = build_page_json(self.file_meta, page_node, result)
                filepath, size = save_page_json(page_json, self.output_dir, page_name)

                summary = page_json["summary"]
                summary["file"] = os.path.basename(filepath)
                summary["size_bytes"] = size
                pages_info.append({
                    "name": page_name,
                    "file": os.path.basename(filepath),
                    "frames": summary["total_frames"],
                    "texts": summary["total_texts"],
                    "connections": summary["total_connections"],
                    "components": summary["total_components"],
                    "size_bytes": size,
                })
                # Export screen images if enabled
                if self.export_screens and self.token and self.file_key:
                    screen_count = summary.get('total_screens', 0)
                    if screen_count > 0:
                        self.log_message.emit(f"  Exportando {screen_count} screenshots...")
                        try:
                            api = FigmaAPI(self.token)
                            def img_progress(pct, done, total):
                                self.log_message.emit(f"    Screenshots: {done}/{total}")
                            image_map = export_screen_images(
                                api, self.file_key, page_json,
                                self.output_dir, img_progress,
                            )
                            self.log_message.emit(f"  {len(image_map)} screenshots salvos")
                        except Exception as e:
                            self.log_message.emit(f"  AVISO screenshots: {e}")

                self.page_finished.emit(page_name, summary)
                screens = summary.get('total_screens', 0)
                self.log_message.emit(
                    f"  {page_name}: {screens} telas ({summary['total_frames']} frames), "
                    f"{summary['total_texts']} textos, "
                    f"{summary['total_connections']} connections, "
                    f"{size/1024:.1f} KB"
                )

            save_manifest(self.file_meta, pages_info, self.output_dir)
            elapsed = time.time() - start_time

            final = {
                "pages": len(pages_info),
                "output_dir": self.output_dir,
                "elapsed": elapsed,
                "pages_info": pages_info,
                "totals": {
                    "frames": sum(p["frames"] for p in pages_info),
                    "texts": sum(p["texts"] for p in pages_info),
                    "connections": sum(p["connections"] for p in pages_info),
                    "components": sum(p["components"] for p in pages_info),
                },
            }
            self.all_finished.emit(final)
        except Exception as e:
            log.error(f"Extraction failed: {e}", exc_info=True)
            self.error.emit(str(e))


class ExtractionPanel(QWidget):
    """Panel showing extraction progress and results."""
    extraction_done = pyqtSignal(dict)

    def __init__(self):
        super().__init__()
        self._worker = None
        self._page_bars = {}
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(24, 16, 24, 16)

        # Header
        self.header = QLabel("Extracao")
        self.header.setObjectName("title")
        layout.addWidget(self.header)

        # Global progress
        global_frame = QFrame()
        global_frame.setObjectName("card")
        global_frame.setStyleSheet(f"""
            QFrame#card QLabel {{ background-color: transparent; }}
            QFrame#card {{
                background-color: {THEME['bg_secondary']};
                border: 1px solid {THEME['border']};
                border-radius: 8px;
                padding: 12px 16px;
            }}
        """)
        gl = QVBoxLayout(global_frame)

        grow = QHBoxLayout()
        self.global_label = QLabel("Aguardando...")
        self.global_label.setStyleSheet(f"color: {THEME['text_primary']}; font-size: 14px; font-weight: bold;")
        grow.addWidget(self.global_label)
        self.time_label = QLabel("")
        self.time_label.setStyleSheet(f"color: {THEME['text_muted']}; font-size: 12px;")
        grow.addStretch()
        grow.addWidget(self.time_label)
        gl.addLayout(grow)

        self.global_bar = QProgressBar()
        self.global_bar.setRange(0, 100)
        self.global_bar.setValue(0)
        self.global_bar.setFixedHeight(12)
        gl.addWidget(self.global_bar)

        layout.addWidget(global_frame)

        # Per-page progress (scrollable)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet(f"QScrollArea {{ border: none; background: transparent; }}")
        self.pages_container = QWidget()
        self.pages_layout = QVBoxLayout(self.pages_container)
        self.pages_layout.setSpacing(8)
        self.pages_layout.setContentsMargins(0, 0, 0, 0)
        self.pages_layout.addStretch()
        scroll.setWidget(self.pages_container)
        layout.addWidget(scroll, 1)

        # Log
        self.log_box = QTextEdit()
        self.log_box.setReadOnly(True)
        self.log_box.setMaximumHeight(150)
        layout.addWidget(self.log_box)

        # Cancel button
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.export_screens_cb = QCheckBox("Exportar screenshots das telas")
        self.export_screens_cb.setChecked(True)
        self.export_screens_cb.setStyleSheet(f"color: {THEME['text_primary']}; font-size: 12px;")
        btn_row.addWidget(self.export_screens_cb)
        btn_row.addStretch()

        self.cancel_btn = QPushButton("Cancelar")
        self.cancel_btn.setObjectName("secondary")
        self.cancel_btn.clicked.connect(self._cancel)
        btn_row.addWidget(self.cancel_btn)

        self.open_btn = QPushButton("Abrir Pasta")
        self.open_btn.clicked.connect(self._open_folder)
        self.open_btn.setVisible(False)
        btn_row.addWidget(self.open_btn)
        layout.addLayout(btn_row)

    def start_extraction(self, cache_path, selected_pages, file_meta, output_dir,
                         token=None, file_key=None):
        """Begin extraction in background thread."""
        self._clear()
        self.header.setText("Extraindo...")
        self.global_label.setText(f"0/{len(selected_pages)} paginas")
        self.global_bar.setRange(0, len(selected_pages))
        self.global_bar.setValue(0)
        self._output_dir = output_dir

        export_screens = self.export_screens_cb.isChecked()
        self._worker = ExtractionWorker(
            cache_path, selected_pages, file_meta, output_dir,
            token=token, file_key=file_key, export_screens=export_screens,
        )
        self._worker.page_started.connect(self._on_page_started)
        self._worker.page_progress.connect(self._on_page_progress)
        self._worker.page_finished.connect(self._on_page_finished)
        self._worker.all_finished.connect(self._on_all_finished)
        self._worker.log_message.connect(self._on_log)
        self._worker.error.connect(self._on_error)
        self._worker.start()
        log.info(f"Extraction started: {len(selected_pages)} pages -> {output_dir}")

    def _on_page_started(self, name, idx, total):
        self.global_label.setText(f"{idx}/{total} paginas")
        bar_frame = QFrame()
        bar_frame.setObjectName("card")
        bar_frame.setStyleSheet(f"""
            QFrame#card QLabel {{ background-color: transparent; }}
            QFrame#card {{
                background-color: {THEME['bg_secondary']};
                border: 1px solid {THEME['border']};
                border-radius: 6px;
                padding: 8px 12px;
            }}
        """)
        bl = QVBoxLayout(bar_frame)
        bl.setSpacing(4)
        label = QLabel(f"{name}")
        label.setStyleSheet(f"color: {THEME['accent_teal']}; font-weight: bold;")
        bl.addWidget(label)
        bar = QProgressBar()
        bar.setRange(0, 100)
        bar.setValue(0)
        bar.setFixedHeight(8)
        bl.addWidget(bar)
        detail = QLabel("Iniciando...")
        detail.setStyleSheet(f"color: {THEME['text_muted']}; font-size: 11px;")
        bl.addWidget(detail)

        self._page_bars[name] = {"frame": bar_frame, "bar": bar, "detail": detail}
        self.pages_layout.insertWidget(self.pages_layout.count() - 1, bar_frame)

    def _on_page_progress(self, name, pct, processed, total):
        if name in self._page_bars:
            self._page_bars[name]["bar"].setValue(pct)
            self._page_bars[name]["detail"].setText(f"{processed}/{total} nos processados ({pct}%)")

    def _on_page_finished(self, name, summary):
        self.global_bar.setValue(self.global_bar.value() + 1)
        if name in self._page_bars:
            self._page_bars[name]["bar"].setValue(100)
            screens = summary.get('total_screens', 0)
            self._page_bars[name]["detail"].setText(
                f"{screens} telas ({summary['total_frames']} frames) | "
                f"{summary['total_texts']} textos | "
                f"{summary['total_connections']} conn | "
                f"{summary.get('size_bytes', 0) / 1024:.0f} KB"
            )
            self._page_bars[name]["detail"].setStyleSheet(f"color: {THEME['success']}; font-size: 11px;")

    def _on_all_finished(self, final):
        elapsed = final["elapsed"]
        t = final["totals"]
        self.header.setText("Extracao Completa")
        self.global_label.setText(f"{final['pages']} paginas extraidas")
        self.time_label.setText(f"{elapsed:.1f}s")
        self.global_bar.setValue(self.global_bar.maximum())

        self._on_log(
            f"\n{'='*50}\n"
            f"COMPLETO: {final['pages']} paginas\n"
            f"  Frames: {t['frames']} total | Textos: {t['texts']} | "
            f"Connections: {t['connections']}\n"
            f"Output: {final['output_dir']}\n"
            f"Tempo: {elapsed:.1f}s\n"
            f"{'='*50}"
        )

        self.cancel_btn.setVisible(False)
        self.open_btn.setVisible(True)
        self.extraction_done.emit(final)
        log.info(f"Extraction complete: {final['pages']} pages in {elapsed:.1f}s")

    def _on_log(self, msg):
        self.log_box.append(msg)
        self.log_box.verticalScrollBar().setValue(self.log_box.verticalScrollBar().maximum())

    def _on_error(self, msg):
        self.header.setText("Erro na Extracao")
        self._on_log(f"ERRO: {msg}")
        self.cancel_btn.setText("Fechar")
        log.error(f"Extraction error: {msg}")

    def _cancel(self):
        if self._worker and self._worker.isRunning():
            self._worker.cancel()
            self._on_log("Cancelando...")

    def _open_folder(self):
        if hasattr(self, '_output_dir'):
            os.startfile(self._output_dir)

    def _clear(self):
        self._page_bars.clear()
        while self.pages_layout.count() > 1:
            child = self.pages_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        self.log_box.clear()
        self.cancel_btn.setVisible(True)
        self.cancel_btn.setText("Cancelar")
        self.open_btn.setVisible(False)

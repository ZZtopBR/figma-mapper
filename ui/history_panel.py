"""History Panel — List past extractions and run diffs."""
import json
import os
import logging

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QTreeWidget, QTreeWidgetItem, QTextEdit, QFrame,
)

from config import THEME, APP_DIR
from extractors.diff_engine import diff_extractions, diff_manifests, format_diff_report


def _load_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


log = logging.getLogger("history_panel")

OUTPUT_ROOT = os.path.join(APP_DIR, "Figma_Mapper_Output")


class HistoryPanel(QWidget):
    """Lists past extractions and allows diffing two versions."""

    def __init__(self):
        super().__init__()
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(24, 16, 24, 16)

        header = QLabel("Historico de Extracoes")
        header.setObjectName("title")
        layout.addWidget(header)

        controls = QHBoxLayout()
        self.refresh_btn = QPushButton("Atualizar")
        self.refresh_btn.setObjectName("secondary")
        self.refresh_btn.clicked.connect(self.refresh)
        controls.addWidget(self.refresh_btn)

        self.diff_btn = QPushButton("Comparar Selecionados")
        self.diff_btn.setEnabled(False)
        self.diff_btn.clicked.connect(self._run_diff)
        controls.addWidget(self.diff_btn)

        self.open_btn = QPushButton("Abrir Pasta")
        self.open_btn.setObjectName("secondary")
        self.open_btn.clicked.connect(self._open_selected)
        controls.addWidget(self.open_btn)

        controls.addStretch()
        layout.addLayout(controls)

        # Extraction list
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Extracao", "Paginas", "Frames", "Textos", "Conn", "Tamanho"])
        self.tree.setRootIsDecorated(False)
        self.tree.setSelectionMode(QTreeWidget.SelectionMode.ExtendedSelection)
        self.tree.itemSelectionChanged.connect(self._on_selection_changed)
        self.tree.setColumnWidth(0, 320)
        self.tree.setColumnWidth(1, 60)
        self.tree.setColumnWidth(2, 70)
        self.tree.setColumnWidth(3, 70)
        self.tree.setColumnWidth(4, 50)
        layout.addWidget(self.tree, 1)

        # Diff output
        self.diff_label = QLabel("Selecione 2 extracoes para comparar")
        self.diff_label.setStyleSheet(f"color: {THEME['text_muted']}; font-size: 12px;")
        layout.addWidget(self.diff_label)

        self.diff_output = QTextEdit()
        self.diff_output.setReadOnly(True)
        self.diff_output.setMaximumHeight(250)
        self.diff_output.setVisible(False)
        layout.addWidget(self.diff_output)

    def showEvent(self, event):
        super().showEvent(event)
        self.refresh()

    def refresh(self):
        self.tree.clear()
        if not os.path.exists(OUTPUT_ROOT):
            return

        dirs = []
        for name in sorted(os.listdir(OUTPUT_ROOT), reverse=True):
            dirpath = os.path.join(OUTPUT_ROOT, name)
            manifest_path = os.path.join(dirpath, "_manifest.json")
            if os.path.isdir(dirpath) and os.path.exists(manifest_path):
                try:
                    manifest = _load_json(manifest_path)
                    dirs.append((name, dirpath, manifest))
                except Exception:
                    pass

        for name, dirpath, manifest in dirs:
            totals = manifest.get("totals", {})
            date = manifest.get("extraction_date", "")[:19]
            file_name = manifest.get("file", {}).get("name", "")

            # Calculate total size
            total_size = sum(
                os.path.getsize(os.path.join(dirpath, f))
                for f in os.listdir(dirpath) if f.endswith(".json")
            )

            item = QTreeWidgetItem(self.tree)
            item.setText(0, f"{file_name}  ({date})")
            item.setText(1, str(totals.get("pages", 0)))
            item.setText(2, str(totals.get("frames", 0)))
            item.setText(3, str(totals.get("texts", 0)))
            item.setText(4, str(totals.get("connections", 0)))
            item.setText(5, f"{total_size / 1024:.0f} KB")
            item.setData(0, Qt.ItemDataRole.UserRole, dirpath)

        log.info(f"History: {len(dirs)} extractions found")

    def _on_selection_changed(self):
        count = len(self.tree.selectedItems())
        self.diff_btn.setEnabled(count == 2)
        if count == 2:
            self.diff_label.setText("Clique 'Comparar' para ver diferencas")
        elif count == 1:
            self.diff_label.setText("Selecione mais 1 para comparar (Ctrl+click)")
        else:
            self.diff_label.setText("Selecione 2 extracoes para comparar")

    def _run_diff(self):
        selected = self.tree.selectedItems()
        if len(selected) != 2:
            return

        old_dir = selected[1].data(0, Qt.ItemDataRole.UserRole)
        new_dir = selected[0].data(0, Qt.ItemDataRole.UserRole)

        self.diff_output.clear()
        self.diff_output.setVisible(True)

        try:
            manifest_diff = diff_manifests(old_dir, new_dir)
            lines = [f"=== COMPARACAO DE EXTRACOES ==="]
            lines.append(f"Anterior: {manifest_diff['old_date'][:19]}")
            lines.append(f"Nova: {manifest_diff['new_date'][:19]}")

            if not manifest_diff["has_changes"]:
                lines.append("\nNenhuma mudanca nas paginas extraidas.")
            else:
                if manifest_diff["pages_added"]:
                    lines.append(f"\nPaginas adicionadas: {len(manifest_diff['pages_added'])}")
                    for p in manifest_diff["pages_added"]:
                        lines.append(f"  + {p['name']}")
                if manifest_diff["pages_removed"]:
                    lines.append(f"\nPaginas removidas: {len(manifest_diff['pages_removed'])}")
                    for p in manifest_diff["pages_removed"]:
                        lines.append(f"  - {p['name']}")
                if manifest_diff["pages_changed"]:
                    lines.append(f"\nPaginas com mudancas: {len(manifest_diff['pages_changed'])}")
                    for p in manifest_diff["pages_changed"]:
                        deltas = ", ".join(f"{k}: {'+' if v > 0 else ''}{v}" for k, v in p["deltas"].items())
                        lines.append(f"  ~ {p['name']}: {deltas}")

            # Per-page diffs for matching pages
            old_files = {f: os.path.join(old_dir, f) for f in os.listdir(old_dir) if f.endswith(".json") and f != "_manifest.json"}
            new_files = {f: os.path.join(new_dir, f) for f in os.listdir(new_dir) if f.endswith(".json") and f != "_manifest.json"}

            common_files = set(old_files.keys()) & set(new_files.keys())
            for fname in sorted(common_files):
                page_diff = diff_extractions(old_files[fname], new_files[fname])
                if page_diff["has_changes"]:
                    lines.append("")
                    lines.append(format_diff_report(page_diff))

            self.diff_output.setText("\n".join(lines))
            self.diff_label.setText(f"Comparacao completa — {len(common_files)} paginas analisadas")
            log.info(f"Diff complete: {old_dir} vs {new_dir}")

        except Exception as e:
            self.diff_output.setText(f"Erro ao comparar: {e}")
            log.error(f"Diff error: {e}", exc_info=True)

    def _open_selected(self):
        selected = self.tree.selectedItems()
        if selected:
            dirpath = selected[0].data(0, Qt.ItemDataRole.UserRole)
            if dirpath and os.path.exists(dirpath):
                os.startfile(dirpath)

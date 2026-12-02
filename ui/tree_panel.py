"""Tree Panel — Page tree with checkboxes for selection."""
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTreeWidget,
    QTreeWidgetItem, QPushButton, QFrame,
)

from config import THEME, FIGMA_RATE_LIMIT, FIGMA_BATCH_SIZE


class TreePanel(QWidget):
    """Displays the Figma file page tree with checkboxes."""
    extract_requested = pyqtSignal(list)   # list of selected page/section dicts
    status_message = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.file_data = None
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(12)
        layout.setContentsMargins(24, 16, 24, 16)

        # Header
        header = QHBoxLayout()
        self.file_title = QLabel("Nenhum arquivo carregado")
        self.file_title.setObjectName("title")
        header.addWidget(self.file_title)

        self.file_meta = QLabel("")
        self.file_meta.setObjectName("subtitle")
        header.addStretch()
        header.addWidget(self.file_meta)
        layout.addLayout(header)

        # Controls row
        controls = QHBoxLayout()
        self.select_all_btn = QPushButton("Selecionar Tudo")
        self.select_all_btn.setObjectName("secondary")
        self.select_all_btn.setFixedHeight(32)
        self.select_all_btn.clicked.connect(self._select_all)
        controls.addWidget(self.select_all_btn)

        self.deselect_all_btn = QPushButton("Desmarcar Tudo")
        self.deselect_all_btn.setObjectName("secondary")
        self.deselect_all_btn.setFixedHeight(32)
        self.deselect_all_btn.clicked.connect(self._deselect_all)
        controls.addWidget(self.deselect_all_btn)

        controls.addStretch()
        layout.addLayout(controls)

        # Tree
        self.tree = QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setRootIsDecorated(True)
        self.tree.setAnimated(True)
        self.tree.setIndentation(24)
        self.tree.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.tree, 1)

        # Summary bar
        summary_frame = QFrame()
        summary_frame.setObjectName("card")
        summary_frame.setStyleSheet(f"""
            QFrame#card QLabel {{ background-color: transparent; }}
            QFrame#card {{
                background-color: {THEME['bg_secondary']};
                border: 1px solid {THEME['border']};
                border-radius: 8px;
                padding: 12px 16px;
            }}
        """)
        summary_layout = QHBoxLayout(summary_frame)
        summary_layout.setContentsMargins(0, 0, 0, 0)

        self.selection_label = QLabel("Selecione paginas para extrair")
        self.selection_label.setStyleSheet(f"color: {THEME['text_secondary']};")
        summary_layout.addWidget(self.selection_label)

        self.estimate_label = QLabel("")
        self.estimate_label.setStyleSheet(f"color: {THEME['text_muted']}; font-size: 12px;")
        summary_layout.addStretch()
        summary_layout.addWidget(self.estimate_label)

        layout.addWidget(summary_frame)

        # Extract button
        self.extract_btn = QPushButton("EXTRAIR")
        self.extract_btn.setFixedHeight(48)
        self.extract_btn.setStyleSheet(f"""
            QPushButton {{
                background-color: {THEME['accent_teal']};
                color: #ffffff;
                font-size: 16px;
                font-weight: bold;
                border-radius: 8px;
            }}
            QPushButton:hover {{
                background-color: {THEME['button_hover']};
                color: #ffffff;
            }}
            QPushButton:disabled {{
                background-color: {THEME['border']};
                color: {THEME['text_muted']};
            }}
        """)
        self.extract_btn.setEnabled(False)
        self.extract_btn.clicked.connect(self._on_extract)
        layout.addWidget(self.extract_btn)

    def load_file(self, file_data: dict):
        """Populate tree from file data returned by FilePanel."""
        self.file_data = file_data
        self.file_title.setText(file_data.get("name", "Unknown"))
        version = file_data.get("version", "")
        modified = file_data.get("lastModified", "")[:10]
        self.file_meta.setText(f"v{version[:8]}  |  {modified}")

        self.tree.blockSignals(True)
        self.tree.clear()

        pages = file_data.get("pages", [])
        # Detect header pages (empty pages that serve as group labels)
        # like "Fluxo de telas", "DISCOVERY", "DESIGN", "HANDOFF"
        current_group = None

        for page in pages:
            children = page.get("children", [])
            child_count = page.get("child_count", 0)
            n_sections = len(children)
            name = page.get("name", "").strip()

            # Skip pure separators (pages named "-" or empty)
            if name in ("-", "", "—"):
                continue

            # Empty page with emoji or caps = group header
            is_header = (n_sections == 0 and child_count == 0)

            if is_header:
                # Create non-checkable group header
                current_group = QTreeWidgetItem(self.tree)
                current_group.setText(0, name)
                current_group.setFlags(Qt.ItemFlag.ItemIsEnabled)
                current_group.setExpanded(True)
                font = current_group.font(0)
                font.setBold(True)
                current_group.setFont(0, font)
                continue

            # Content page — add under current group or root
            parent = current_group if current_group else self.tree
            page_item = QTreeWidgetItem(parent)
            page_item.setText(0, f"{name}  ({n_sections} secoes, {child_count} frames)")
            page_item.setFlags(page_item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            page_item.setCheckState(0, Qt.CheckState.Unchecked)
            page_item.setData(0, Qt.ItemDataRole.UserRole, page)

            for section in children:
                sec_count = section.get("child_count", 0)
                sec_item = QTreeWidgetItem(page_item)
                sec_item.setText(0, f"{section['name']}  ({sec_count})" if sec_count else section['name'])
                sec_item.setFlags(sec_item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                sec_item.setCheckState(0, Qt.CheckState.Unchecked)
                sec_item.setData(0, Qt.ItemDataRole.UserRole, section)

        self.tree.expandAll()
        self.tree.blockSignals(False)
        self._update_summary()

    def _on_item_changed(self, item, column):
        """Propagate check state to children and update parent."""
        self.tree.blockSignals(True)
        state = item.checkState(0)

        # Propagate to children
        for i in range(item.childCount()):
            item.child(i).setCheckState(0, state)

        # Update parent based on children
        parent = item.parent()
        if parent:
            checked = sum(1 for i in range(parent.childCount())
                         if parent.child(i).checkState(0) == Qt.CheckState.Checked)
            if checked == 0:
                parent.setCheckState(0, Qt.CheckState.Unchecked)
            elif checked == parent.childCount():
                parent.setCheckState(0, Qt.CheckState.Checked)
            else:
                parent.setCheckState(0, Qt.CheckState.PartiallyChecked)

        self.tree.blockSignals(False)
        self._update_summary()

    def _set_all_checks(self, state):
        """Recursively set check state on all checkable items."""
        def _recurse(parent):
            for i in range(parent.childCount()):
                item = parent.child(i)
                if item.flags() & Qt.ItemFlag.ItemIsUserCheckable:
                    item.setCheckState(0, state)
                _recurse(item)
        self.tree.blockSignals(True)
        _recurse(self.tree.invisibleRootItem())
        self.tree.blockSignals(False)
        self._update_summary()

    def _select_all(self):
        self._set_all_checks(Qt.CheckState.Checked)

    def _deselect_all(self):
        self._set_all_checks(Qt.CheckState.Unchecked)

    def _get_selected(self) -> list[dict]:
        """Get list of selected pages with their sections."""
        selected = []

        def _collect_from(parent_item):
            for i in range(parent_item.childCount()):
                item = parent_item.child(i)
                item_data = item.data(0, Qt.ItemDataRole.UserRole)

                # If no data, it's a group header — recurse into its children
                if item_data is None:
                    _collect_from(item)
                    continue

                # Skip unchecked
                if not (item.flags() & Qt.ItemFlag.ItemIsUserCheckable):
                    _collect_from(item)
                    continue
                if item.checkState(0) == Qt.CheckState.Unchecked:
                    continue

                page_data = item_data
                sel_sections = []
                for j in range(item.childCount()):
                    sec_item = item.child(j)
                    sec_data = sec_item.data(0, Qt.ItemDataRole.UserRole)
                    if sec_data and sec_item.checkState(0) == Qt.CheckState.Checked:
                        sel_sections.append(sec_data)
                selected.append({
                    "page": page_data,
                    "sections": sel_sections if sel_sections else page_data.get("children", []),
                    "all_selected": item.checkState(0) == Qt.CheckState.Checked,
                })

        _collect_from(self.tree.invisibleRootItem())
        return selected

    def _update_summary(self):
        selected = self._get_selected()
        if not selected:
            self.selection_label.setText("Selecione paginas para extrair")
            self.estimate_label.setText("")
            self.extract_btn.setEnabled(False)
            return

        total_pages = len(selected)
        total_frames = sum(
            sum(s.get("child_count", 0) for s in sel["sections"])
            for sel in selected
        )
        self.selection_label.setText(
            f"{total_pages} pagina{'s' if total_pages != 1 else ''} | "
            f"~{total_frames} frames"
        )

        # Estimate time: frames / batch_size requests, rate limited
        total_requests = max(1, (total_frames + FIGMA_BATCH_SIZE - 1) // FIGMA_BATCH_SIZE)
        # Add overhead requests (styles, components, etc.)
        total_requests += total_pages * 2
        est_seconds = max(5, int(total_requests * (60 / FIGMA_RATE_LIMIT)))
        minutes = est_seconds // 60
        seconds = est_seconds % 60
        if minutes:
            est_str = f"~{minutes}m {seconds}s"
        else:
            est_str = f"~{seconds}s"
        self.estimate_label.setText(est_str)
        self.extract_btn.setEnabled(True)

    def _on_extract(self):
        selected = self._get_selected()
        if selected:
            self.extract_requested.emit(selected)

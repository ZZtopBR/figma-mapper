"""Figma Mapper — Configuration & Theme."""
import json
import os
import sys

APP_NAME = "Figma Mapper"
APP_VERSION = "1.0.0"
APP_USER_MODEL_ID = "trustforge.figmamapper.1.0"

# Where the config, cache and output live: FIGMA_MAPPER_HOME if set; else next to
# the .exe, or next to this source folder when running from a clone.
if os.environ.get("FIGMA_MAPPER_HOME"):
    APP_DIR = os.environ["FIGMA_MAPPER_HOME"]
elif getattr(sys, 'frozen', False):
    APP_DIR = os.path.dirname(sys.executable)
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))

CONFIG_FILE = os.path.join(APP_DIR, "mapper_config.json")
DEFAULT_OUTPUT_DIR = os.path.join(APP_DIR, "Figma_Mapper_Output")

# Figma API
FIGMA_API_BASE = "https://api.figma.com/v1"
FIGMA_BATCH_SIZE = 15
FIGMA_DEPTH = 15
FIGMA_RATE_LIMIT = 30  # requests per minute

# Theme colors
THEME = {
    "bg_primary": "#1a1a2e",
    "bg_secondary": "#16213e",
    "bg_panel": "#0f3460",
    "bg_input": "#1a1a3e",
    "accent_teal": "#00d4aa",
    "accent_purple": "#a259ff",
    "text_primary": "#e0e0e0",
    "text_secondary": "#8a8a9a",
    "text_muted": "#5a5a6a",
    "success": "#4caf50",
    "warning": "#ff9800",
    "error": "#ff5252",
    "border": "#2a2a4e",
    "sidebar_bg": "#12122a",
    "sidebar_hover": "#1e1e3e",
    "sidebar_active": "#0f3460",
    "button_bg": "#00d4aa",
    "button_text": "#1a1a2e",
    "button_hover": "#00e4ba",
    "progress_bg": "#2a2a4e",
    "progress_fill": "#00d4aa",
}

# Stylesheet
STYLESHEET = f"""
QMainWindow, QWidget {{
    background-color: {THEME['bg_primary']};
    color: {THEME['text_primary']};
    font-family: 'Segoe UI', sans-serif;
    font-size: 13px;
}}
QLabel {{
    background-color: transparent;
}}

/* --- Inputs --- */
QLineEdit {{
    background-color: {THEME['bg_input']};
    color: {THEME['text_primary']};
    border: 1px solid {THEME['border']};
    border-radius: 6px;
    padding: 8px 12px;
    font-size: 13px;
    min-height: 20px;
}}
QLineEdit:focus {{
    border-color: {THEME['accent_teal']};
}}

/* --- Primary Buttons: teal bg, white text --- */
QPushButton {{
    background-color: {THEME['accent_teal']};
    color: #ffffff;
    border: none;
    border-radius: 6px;
    padding: 8px 20px;
    font-size: 13px;
    font-weight: bold;
    min-height: 28px;
    min-width: 60px;
}}
QPushButton:hover {{
    background-color: {THEME['button_hover']};
    color: #ffffff;
}}
QPushButton:disabled {{
    background-color: {THEME['border']};
    color: {THEME['text_muted']};
}}

/* --- Secondary Buttons: outline style --- */
QPushButton[objectName="secondary"] {{
    background-color: transparent;
    color: {THEME['accent_teal']};
    border: 1px solid {THEME['accent_teal']};
    font-weight: normal;
    padding: 6px 16px;
}}
QPushButton[objectName="secondary"]:hover {{
    background-color: {THEME['accent_teal']};
    color: #ffffff;
}}
QPushButton[objectName="secondary"]:disabled {{
    border-color: {THEME['text_muted']};
    color: {THEME['text_muted']};
}}

/* --- Tree --- */
QTreeWidget {{
    background-color: {THEME['bg_secondary']};
    color: {THEME['text_primary']};
    border: 1px solid {THEME['border']};
    border-radius: 6px;
    padding: 4px;
    outline: none;
    font-size: 13px;
}}
QTreeWidget::item {{
    padding: 6px 4px;
    border-radius: 4px;
    min-height: 22px;
}}
QTreeWidget::item:hover {{
    background-color: {THEME['sidebar_hover']};
}}
QTreeWidget::item:selected {{
    background-color: {THEME['sidebar_active']};
}}
QTreeWidget::indicator {{
    width: 18px;
    height: 18px;
}}

/* --- Progress --- */
QProgressBar {{
    background-color: {THEME['progress_bg']};
    border: none;
    border-radius: 4px;
    height: 8px;
    text-align: center;
}}
QProgressBar::chunk {{
    background-color: {THEME['progress_fill']};
    border-radius: 4px;
}}

/* --- Labels --- */
QLabel#title {{
    font-size: 18px;
    font-weight: bold;
    color: {THEME['accent_teal']};
}}
QLabel#subtitle {{
    font-size: 14px;
    color: {THEME['text_secondary']};
}}
QLabel#status_ok {{
    color: {THEME['success']};
}}
QLabel#status_error {{
    color: {THEME['error']};
}}

/* --- Text areas --- */
QTextEdit {{
    background-color: {THEME['bg_secondary']};
    color: {THEME['text_secondary']};
    border: 1px solid {THEME['border']};
    border-radius: 6px;
    padding: 8px;
    font-family: 'Cascadia Code', 'Consolas', monospace;
    font-size: 11px;
}}

/* --- Status & Menu --- */
QStatusBar {{
    background-color: {THEME['sidebar_bg']};
    color: {THEME['text_secondary']};
    font-size: 12px;
    min-height: 24px;
}}
QMenuBar {{
    background-color: {THEME['sidebar_bg']};
    color: {THEME['text_primary']};
}}
QMenuBar::item:selected {{
    background-color: {THEME['sidebar_hover']};
}}
QMenu {{
    background-color: {THEME['bg_secondary']};
    color: {THEME['text_primary']};
    border: 1px solid {THEME['border']};
}}
QMenu::item:selected {{
    background-color: {THEME['sidebar_active']};
}}
"""


def load_config():
    """Load config from disk, return defaults if not found."""
    defaults = {
        "token": os.environ.get("FIGMA_TOKEN", ""),
        "output_dir": DEFAULT_OUTPUT_DIR,
        "window_geometry": {"x": 100, "y": 100, "w": 1100, "h": 750},
        "recent_files": [],
        "extraction_defaults": {
            "depth": FIGMA_DEPTH,
            "batch_size": FIGMA_BATCH_SIZE,
            "include_texts": True,
            "include_connections": True,
            "include_metadata": True,
            "include_components": True,
            "include_styles": True,
            "classify_texts": True,
        },
    }
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
            for k, v in defaults.items():
                if k not in saved:
                    saved[k] = v
            if not saved.get("token") and os.environ.get("FIGMA_TOKEN"):
                saved["token"] = os.environ["FIGMA_TOKEN"]
            return saved
        except Exception:
            pass
    return defaults


def save_config(config):
    """Save config to disk."""
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print(f"[config] Failed to save: {e}")

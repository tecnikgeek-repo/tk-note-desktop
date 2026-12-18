"""Grafica comune di tk-clienti, tk-note e tk-acconti per computer (FILE IDENTICO nei tre: i colori
vengono da __init__.py): colori, foglio di stile, icone a tratto, finestre TK (stesso stile degli altri
software TK: scheda navy arrotondata, senza barra di sistema)."""
import os

from PySide6.QtCore import QDate, QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QTextCharFormat
from PySide6.QtWidgets import (QCalendarWidget, QDialog, QFrame, QGraphicsDropShadowEffect, QHBoxLayout, QLabel, QLayout, QLineEdit,
                               QPushButton, QScrollArea, QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from . import ACCENTO, ACCENTO_2, ACCENTO_CHIARO, ACCENTO_SCURO, ACCENTO_TENUE, APP_NAME
from tknote.lingua import T

NAVY = "#0f172a"
NAVY_2 = "#1e293b"
NAVY_3 = "#334155"
GRIGIO_50 = "#f8fafc"
GRIGIO_100 = "#f1f5f9"
GRIGIO_200 = "#e2e8f0"
GRIGIO_300 = "#cbd5e1"
GRIGIO_400 = "#94a3b8"
GRIGIO_500 = "#64748b"
ROSSO = "#dc2626"

# colori delle note: fondo, striscia (uguali all'app per telefono)
COLORI_NOTA = [
    (T("Rosso"), "#fee2e2", "#dc2626"), (T("Arancione"), "#ffedd5", "#ea580c"), (T("Giallo"), "#fef9c3", "#eab308"),
    (T("Verde"), "#dcfce7", "#16a34a"), (T("Azzurro"), "#cffafe", "#0891b2"), (T("Blu"), "#dbeafe", "#2563eb"),
    (T("Viola"), "#f3e8ff", "#9333ea"), (T("Grigio"), "#e2e8f0", "#475569"), (T("Bianco"), "#ffffff", "#94a3b8"),
]


def colore_nota(i):
    return COLORI_NOTA[max(0, min(i, len(COLORI_NOTA) - 1))]


ASPETTO_DOC = {"pdf": ("pdf", "#dc2626"), "excel": ("tabella", "#16a34a"), "word": ("doc", "#2563eb"),
               "immagine": ("immagine", "#9333ea"), "altro": ("file", GRIGIO_500)}

_A = QColor(ACCENTO)
TENUE = f"rgba({_A.red()},{_A.green()},{_A.blue()},.11)"

STILE = f"""
QMainWindow {{ background:#f4f5f7; }}
QWidget {{ font-size:13px; color:{NAVY}; }}
QWidget#tela, QWidget#pagina {{ background:transparent; }}
QScrollArea {{ background:transparent; border:0; }}
QFrame#testata, QFrame#riepilogo {{ background:{NAVY}; border-radius:16px; }}
QFrame#rcifra {{ background:transparent; border:0; }}
QLabel#rnome {{ color:{GRIGIO_400}; font-size:11px; font-weight:700; }}
QLabel#rprimo {{ color:#fff; font-size:34px; font-weight:800; }}
QLabel#rvalore {{ color:#fff; font-size:21px; font-weight:800; }}
QLabel#rsotto {{ color:{GRIGIO_300}; font-size:12px; font-weight:600; }}
QFrame#barra {{ background:#ffffff; border-radius:16px; }}
QFrame#card {{ background:#ffffff; border-radius:16px; }}
QFrame#card:hover {{ background:{GRIGIO_50}; }}
QFrame#cardfissa {{ background:#ffffff; border-radius:16px; }}
QLabel#marchio {{ color:#fff; font-size:19px; font-weight:800; }}
QLabel#sotto {{ color:{GRIGIO_300}; font-size:12px; font-weight:600; }}
QLabel#titolosezione {{ color:{GRIGIO_500}; font-size:11px; font-weight:800; letter-spacing:1.5px; }}
QLabel#titolopagina {{ color:{NAVY}; font-size:22px; font-weight:800; }}
QLabel#nome {{ color:{NAVY}; font-size:14px; font-weight:800; }}
QLabel#piccolo {{ color:{GRIGIO_500}; font-size:12px; font-weight:600; }}
QLabel#vuototitolo {{ color:{NAVY}; font-size:16px; font-weight:800; }}
QPushButton {{ background:#fff; border:1px solid {GRIGIO_300}; border-radius:10px; padding:0 14px; min-height:36px;
  color:{NAVY}; font-weight:700; }}
QPushButton:hover {{ background:{GRIGIO_100}; border-color:{GRIGIO_400}; }}
QPushButton:disabled {{ color:{GRIGIO_300}; background:{GRIGIO_50}; }}
QPushButton#ghost {{ background:rgba(255,255,255,.08); border:1px solid rgba(255,255,255,.14); color:#fff; }}
QPushButton#ghost:hover {{ background:rgba(255,255,255,.18); }}
QPushButton#accento {{ background:{ACCENTO};
  border:0; color:#fff; font-weight:800; padding:0 18px; }}
QPushButton#accento:hover {{ background:{ACCENTO_SCURO}; }}
QPushButton#mini {{ min-width:34px; max-width:34px; min-height:34px; max-height:34px; padding:0; border-radius:10px; }}
QPushButton#miniscuro {{ min-width:36px; max-width:36px; min-height:36px; max-height:36px; padding:0; border-radius:10px;
  background:rgba(255,255,255,.08); border:1px solid rgba(255,255,255,.14); }}
QPushButton#miniscuro:hover {{ background:rgba(255,255,255,.2); }}
QPushButton#nav {{ background:transparent; border:0; border-radius:10px; text-align:left; padding:0 12px;
  min-height:42px; color:{GRIGIO_500}; font-weight:700; font-size:13.5px; }}
QPushButton#nav:hover {{ background:{GRIGIO_100}; }}
QPushButton#nav:checked {{ background:{TENUE}; color:{ACCENTO_SCURO}; font-weight:800; }}
QPushButton#pastiglia {{ background:#fff; border:1px solid {GRIGIO_200}; border-radius:15px; min-height:30px;
  padding:0 9px; color:{GRIGIO_500}; font-weight:800; font-size:12px; }}
QPushButton#pastiglia:checked {{ background:{NAVY}; border-color:{NAVY}; color:#fff; }}
QPushButton#link {{ background:transparent; border:0; color:{ACCENTO_SCURO}; font-weight:800; padding:0 4px;
  min-height:24px; }}
QPushButton#link:hover {{ text-decoration:underline; }}
QLineEdit {{ background:{GRIGIO_50}; border:1px solid {GRIGIO_200}; border-radius:10px; padding:0 12px; min-height:36px;
  selection-background-color:{ACCENTO}; }}
QLineEdit:focus {{ background:#fff; border:1px solid {ACCENTO}; }}
QDateEdit, QDateTimeEdit {{ background:{GRIGIO_50}; border:1px solid {GRIGIO_200}; border-radius:10px;
  padding:0 12px; min-height:36px; font-weight:700; selection-background-color:{ACCENTO}; }}
QDateEdit:focus, QDateTimeEdit:focus {{ background:#fff; border:1px solid {ACCENTO}; }}
QPlainTextEdit#campolungo {{ background:{GRIGIO_50}; border:1px solid {GRIGIO_200}; border-radius:10px; padding:4px 6px;
  selection-background-color:{ACCENTO}; }}
QPlainTextEdit#campolungo:focus {{ background:#fff; border:1px solid {ACCENTO}; }}
QComboBox {{ background:#fff; border:1px solid {GRIGIO_200}; border-radius:10px; padding:0 12px; min-height:34px;
  font-weight:700; }}
QComboBox QAbstractItemView {{ background:#fff; selection-background-color:{ACCENTO_CHIARO};
  selection-color:{NAVY}; border:1px solid {GRIGIO_200}; }}
QCheckBox {{ color:{NAVY_3}; spacing:8px; }}
QScrollBar:vertical {{ background:transparent; width:12px; margin:2px; }}
QScrollBar::handle:vertical {{ background:{GRIGIO_300}; border-radius:5px; min-height:30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height:0; width:0; }}
QScrollBar:horizontal {{ background:transparent; height:12px; margin:2px; }}
QScrollBar::handle:horizontal {{ background:{GRIGIO_300}; border-radius:5px; min-width:30px; }}
QProgressBar#sync {{ background:transparent; border:0; max-height:3px; min-height:3px; }}
QProgressBar#sync::chunk {{ background:{ACCENTO}; }}
QToolTip {{ background:{NAVY}; color:#fff; border:0; padding:5px 8px; }}
QMenu {{ background:#fff; border:1px solid {GRIGIO_200}; border-radius:10px; padding:6px; }}
QMenu::item {{ padding:8px 18px 8px 10px; border-radius:8px; color:{NAVY}; font-weight:600; }}
QMenu::item:selected {{ background:{ACCENTO_CHIARO}; color:{NAVY}; }}
QMenu::separator {{ height:1px; background:{GRIGIO_200}; margin:4px 8px; }}
QTableWidget {{ background:#fff; border:0; gridline-color:{GRIGIO_200}; selection-background-color:{ACCENTO_CHIARO};
  selection-color:{NAVY}; }}
QHeaderView::section {{ background:{GRIGIO_100}; border:0; border-right:1px solid {GRIGIO_200};
  border-bottom:1px solid {GRIGIO_200}; padding:4px 8px; color:{GRIGIO_500}; font-weight:800; }}
QTabBar::tab {{ background:#fff; border:1px solid {GRIGIO_200}; border-bottom:0; border-top-left-radius:8px;
  border-top-right-radius:8px; padding:6px 14px; margin-right:3px; font-weight:700; color:{GRIGIO_500}; }}
QTabBar::tab:selected {{ background:{NAVY}; color:#fff; border-color:{NAVY}; }}
QTabWidget::pane {{ border:0; }}
QDialog#tk {{ background:transparent; }}
QFrame#tkcarta {{ background:{NAVY}; border-radius:20px; border:1px solid {NAVY_3}; }}
QDialog#tk QLabel {{ color:#fff; }}
QDialog#tk QLabel#asotto {{ color:{GRIGIO_300}; }}
QDialog#tk QLabel#errore {{ color:#fca5a5; font-weight:600; }}
QDialog#tk QFrame#acard {{ background:{NAVY_2}; border-radius:14px; }}
QDialog#tk QLabel#atitolo {{ color:{ACCENTO_TENUE}; font-size:11px; font-weight:800; letter-spacing:1.5px; }}
QDialog#tk QLineEdit, QDialog#tk QComboBox, QDialog#tk QDateTimeEdit, QDialog#tk QDateEdit {{ background:{NAVY_2};
  border:1px solid {NAVY_3}; color:#fff; border-radius:10px; padding:0 12px; min-height:38px;
  selection-background-color:{ACCENTO}; }}
QDialog#tk QLineEdit:focus, QDialog#tk QComboBox:focus {{ border-color:{ACCENTO_2}; }}
QDialog#tk QComboBox QAbstractItemView {{ background:{NAVY_2}; color:#fff; selection-background-color:{ACCENTO}; }}
QDialog#tk QCheckBox {{ color:#fff; }}
QDialog#tk QPushButton#voce {{ background:{NAVY_2}; border:1px solid {NAVY_3}; color:#fff; text-align:left;
  padding:0 14px; min-height:40px; }}
QDialog#tk QPushButton#voce:hover {{ background:{NAVY_3}; }}
QDialog#tk QPushButton#ghost {{ background:rgba(255,255,255,.08); border:1px solid rgba(255,255,255,.14); color:#fff; }}
QDialog#tk QTreeWidget {{ background:{NAVY_2}; border:1px solid {NAVY_3}; border-radius:12px; color:#fff;
  padding:4px; outline:0; show-decoration-selected:0; selection-background-color:transparent; }}
QDialog#tk QTreeWidget::item {{ padding:7px 4px; border-radius:8px; }}
QDialog#tk QTreeWidget::item:selected {{ background:{ACCENTO}; color:#fff; }}
QDialog#tk QTreeWidget::item:hover {{ background:{NAVY_3}; }}
QDialog#tk QTreeWidget::branch, QDialog#tk QTreeWidget::branch:selected,
QDialog#tk QTreeWidget::branch:hover {{ background:{NAVY_2}; }}
QLineEdit#titolonota {{ background:transparent; border:0; font-size:21px; font-weight:800; padding:0; min-height:36px; }}
QPlainTextEdit#testonota {{ background:transparent; border:0; font-size:15px; selection-background-color:{ACCENTO};
  selection-color:#fff; }}
QLineEdit#voce {{ background:transparent; border:0; border-bottom:1px solid rgba(15,23,42,.08); border-radius:0;
  padding:0 4px; font-size:14.5px; min-height:34px; }}
QLineEdit#voce:focus {{ background:rgba(255,255,255,.55); border-bottom:1px solid {ACCENTO}; }}
QPushButton#chip {{ background:rgba(255,255,255,.8); border:1px solid rgba(15,23,42,.12); border-radius:14px;
  min-height:28px; padding:0 11px; font-weight:700; font-size:12px; }}
QPushButton#chip:hover {{ background:#fff; border-color:{ACCENTO}; }}
QPushButton#trasp {{ background:transparent; border:0; border-radius:8px; min-width:28px; max-width:28px;
  min-height:28px; max-height:28px; padding:0; }}
QPushButton#trasp:hover {{ background:rgba(15,23,42,.08); }}
QFrame#toast {{ background:{NAVY}; border-radius:12px; }}
QFrame#toast QLabel {{ color:#fff; font-weight:700; }}
QFrame#toast QPushButton {{ background:transparent; border:0; color:{ACCENTO_TENUE}; font-weight:800; min-height:28px; }}
QPlainTextEdit#lettura {{ background:#fff; border:0; border-radius:14px; padding:14px;
  selection-background-color:{ACCENTO}; }}
QFrame#contatto {{ background:#fff; border-radius:14px; }}
"""


# ───────────────────────── icone ─────────────────────────

def ic(nome, colore=NAVY, lato=20):
    """Icone a tratto disegnate qui (niente emoji: restano uguali su Windows, Mac e Linux)."""
    pm = QPixmap(lato * 2, lato * 2)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(lato * 2 / 24, lato * 2 / 24)
    penna = QPen(QColor(colore), 2)
    penna.setCapStyle(Qt.PenCapStyle.RoundCap)
    penna.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    p.setPen(penna)
    p.setBrush(Qt.BrushStyle.NoBrush)
    L = lambda *a: p.drawLine(QPointF(a[0], a[1]), QPointF(a[2], a[3]))
    R = lambda x, y, w, h, r=2: p.drawRoundedRect(QRectF(x, y, w, h), r, r)
    C = lambda x, y, r: p.drawEllipse(QPointF(x, y), r, r)

    def poly(*pts, chiudi=False):
        path = QPainterPath(QPointF(*pts[0]))
        for pt in pts[1:]:
            path.lineTo(QPointF(*pt))
        if chiudi:
            path.closeSubpath()
        p.drawPath(path)

    n = nome
    if n == "piu":
        L(12, 5, 12, 19); L(5, 12, 19, 12)
    elif n == "nota":
        poly((5, 4), (19, 4), (19, 14), (14, 20), (5, 20), chiudi=True); poly((14, 20), (14, 14), (19, 14))
        L(8, 9, 16, 9)
    elif n == "numero":  # cancelletto
        L(10, 4, 8, 20); L(16, 4, 14, 20); L(5, 9, 20, 9); L(4, 15, 19, 15)
    elif n == "lista":
        poly((4, 7), (5.5, 8.5), (8, 6)); L(11, 7, 20, 7); poly((4, 13), (5.5, 14.5), (8, 12)); L(11, 13, 20, 13)
        L(11, 19, 20, 19); C(6, 19, 1)
    elif n == "cartella":
        poly((3, 7), (3, 19), (21, 19), (21, 9), (11, 9), (9, 6), (3, 6), chiudi=True)
    elif n == "persona":
        C(12, 8, 4); poly((4, 20), (5, 16), (12, 13.5), (19, 16), (20, 20))
    elif n == "calendario":
        R(3, 5, 18, 16, 3); L(3, 10, 21, 10); L(8, 3, 8, 7); L(16, 3, 16, 7)
    elif n == "cerca":
        C(10.5, 10.5, 6.5); L(15.5, 15.5, 20, 20)
    elif n == "impostazioni":
        C(12, 12, 3)
        for k in range(8):
            import math
            a = k * math.pi / 4
            L(12 + 6.5 * math.cos(a), 12 + 6.5 * math.sin(a), 12 + 9 * math.cos(a), 12 + 9 * math.sin(a))
        C(12, 12, 6.5)
    elif n == "info":
        C(12, 12, 9); L(12, 11, 12, 17); L(12, 7.5, 12, 7.6)
    elif n == "griglia":
        R(4, 4, 7, 7, 1.5); R(13, 4, 7, 7, 1.5); R(4, 13, 7, 7, 1.5); R(13, 13, 7, 7, 1.5)
    elif n == "righe":
        R(4, 4, 16, 6, 1.5); R(4, 14, 16, 6, 1.5)
    elif n == "indietro":
        poly((14, 5), (7, 12), (14, 19))
    elif n == "avanti":
        poly((10, 5), (17, 12), (10, 19))
    elif n == "colore":
        C(12, 12, 9); C(8, 10, 1.3); C(12, 7.5, 1.3); C(16, 10, 1.3); poly((12, 21), (12, 16), (15, 15))
    elif n == "sveglia":
        C(12, 13, 7.5); poly((12, 9), (12, 13), (15, 15)); L(4, 5, 7, 3); L(20, 5, 17, 3)
    elif n == "altro":
        C(6, 12, 1); C(12, 12, 1); C(18, 12, 1)
    elif n == "spunta":
        poly((5, 12), (10, 17), (19, 7))
    elif n == "lucchetto":
        R(5, 11, 14, 10, 3); p.drawArc(QRectF(8, 4, 8, 12), 0, 180 * 16); L(8, 10, 8, 11); L(16, 10, 16, 11)
    elif n == "lucchetto-aperto":
        R(5, 11, 14, 10, 3); p.drawArc(QRectF(8, 3, 8, 12), 20 * 16, 160 * 16); L(8, 9, 8, 11)
    elif n == "cestino":
        L(5, 7, 19, 7); R(7, 7, 10, 13); poly((9, 7), (9, 4), (15, 4), (15, 7)); L(10, 11, 10, 17); L(14, 11, 14, 17)
    elif n == "archivio":
        R(3, 4, 18, 5, 1.5); poly((5, 9), (5, 20), (19, 20), (19, 9)); L(10, 13, 14, 13)
    elif n == "nuvola":
        path = QPainterPath(QPointF(7, 18))
        path.cubicTo(QPointF(2, 18), QPointF(2, 11), QPointF(7, 11))
        path.cubicTo(QPointF(8, 5), QPointF(16, 5), QPointF(17, 10))
        path.cubicTo(QPointF(22, 10), QPointF(22, 18), QPointF(17, 18))
        path.closeSubpath()
        p.drawPath(path)
    elif n == "doc":
        poly((6, 3), (14, 3), (19, 8), (19, 21), (6, 21), chiudi=True); poly((14, 3), (14, 8), (19, 8))
        L(9, 13, 16, 13); L(9, 17, 16, 17)
    elif n == "pdf":
        poly((6, 3), (14, 3), (19, 8), (19, 21), (6, 21), chiudi=True); poly((14, 3), (14, 8), (19, 8))
        p.setFont(p.font()); f = p.font(); f.setPixelSize(6); f.setBold(True); p.setFont(f)
        p.drawText(QRectF(5, 11, 15, 8), Qt.AlignmentFlag.AlignCenter, "PDF")
    elif n == "tabella":
        R(3, 4, 18, 16, 2); L(3, 9, 21, 9); L(3, 14.5, 21, 14.5); L(9, 4, 9, 20); L(15, 4, 15, 20)
    elif n == "immagine":
        R(3, 5, 18, 14, 2); C(8.5, 9.5, 1.5); poly((4, 17), (10, 12), (14, 15), (17, 12), (20, 16))
    elif n == "file":
        poly((6, 3), (14, 3), (19, 8), (19, 21), (6, 21), chiudi=True); poly((14, 3), (14, 8), (19, 8))
    elif n == "telefono":
        path = QPainterPath(QPointF(6, 3))
        path.lineTo(9, 3); path.lineTo(11, 8); path.lineTo(8.5, 9.5)
        path.cubicTo(QPointF(10, 12.5), QPointF(11.5, 14), QPointF(14.5, 15.5))
        path.lineTo(16, 13); path.lineTo(21, 15); path.lineTo(21, 18)
        path.cubicTo(QPointF(21, 20), QPointF(19, 21), QPointF(17, 21))
        path.cubicTo(QPointF(9, 20), QPointF(4, 15), QPointF(3, 7))
        path.cubicTo(QPointF(3, 5), QPointF(4, 3), QPointF(6, 3))
        p.drawPath(path)
    elif n == "posta":
        R(3, 5, 18, 14, 3); poly((4, 7), (12, 13), (20, 7))
    elif n == "mappa":
        path = QPainterPath(QPointF(12, 21))
        path.cubicTo(QPointF(5, 14), QPointF(5, 10), QPointF(5, 9.5))
        path.cubicTo(QPointF(5, 5.5), QPointF(8, 3), QPointF(12, 3))
        path.cubicTo(QPointF(16, 3), QPointF(19, 5.5), QPointF(19, 9.5))
        path.cubicTo(QPointF(19, 10), QPointF(19, 14), QPointF(12, 21))
        p.drawPath(path); C(12, 9.5, 2.5)
    elif n == "sito":
        C(12, 12, 9); L(3, 12, 21, 12); p.drawEllipse(QPointF(12, 12), 4, 9)
    elif n == "ripristina":
        p.drawArc(QRectF(4, 4, 16, 16), 90 * 16, 270 * 16); poly((12, 1), (12, 4), (15, 4))
    elif n == "lente+":
        C(10.5, 10.5, 6.5); L(15.5, 15.5, 20, 20); L(10.5, 7.5, 10.5, 13.5); L(7.5, 10.5, 13.5, 10.5)
    elif n == "lente-":
        C(10.5, 10.5, 6.5); L(15.5, 15.5, 20, 20); L(7.5, 10.5, 13.5, 10.5)
    elif n == "esterno":
        poly((14, 4), (20, 4), (20, 10)); L(20, 4, 11, 13); poly((17, 14), (17, 20), (4, 20), (4, 7), (10, 7))
    elif n == "modifica":
        poly((4, 20), (5, 15), (16, 4), (20, 8), (9, 19), chiudi=True); L(14, 6, 18, 10)
    elif n == "sposta":
        poly((3, 7), (3, 19), (21, 19), (21, 9), (11, 9), (9, 6), (3, 6), chiudi=True); poly((10, 14), (15, 14))
        poly((13, 12), (15, 14), (13, 16))
    elif n == "aggiorna":
        p.drawArc(QRectF(4, 4, 16, 16), 40 * 16, 270 * 16); poly((17, 3), (19, 8), (14, 9))
    elif n == "copia":
        R(8, 8, 12, 12, 2); poly((16, 8), (16, 4), (4, 4), (4, 16), (8, 16))
    elif n == "chiudi":
        L(6, 6, 18, 18); L(18, 6, 6, 18)
    elif n == "su":
        poly((6, 15), (12, 9), (18, 15))
    elif n == "giu":
        poly((6, 9), (12, 15), (18, 9))
    elif n == "attrezzi":
        L(4, 20, 12.5, 11.5); C(15.5, 8.5, 4.2); L(4, 20, 6, 18)
    elif n == "stampa":
        R(7, 3, 10, 5, 1); R(3, 8, 18, 9, 2); R(7, 13, 10, 8, 1); L(9, 16, 15, 16)
    elif n == "salva":
        poly((4, 4), (17, 4), (20, 7), (20, 20), (4, 20), chiudi=True); R(8, 4, 8, 5, 1); R(7, 13, 10, 7, 1)
    elif n == "esci":
        poly((10, 4), (4, 4), (4, 20), (10, 20)); L(9, 12, 20, 12); poly((16, 8), (20, 12), (16, 16))
    elif n == "allegato":
        path = QPainterPath(QPointF(17, 11))
        path.lineTo(11, 17)
        path.cubicTo(QPointF(8, 20), QPointF(4, 16), QPointF(7, 13))
        path.lineTo(14, 6)
        path.cubicTo(QPointF(16, 4), QPointF(19, 7), QPointF(17, 9))
        path.lineTo(10.5, 15.5)
        path.cubicTo(QPointF(9.5, 16.5), QPointF(8, 15), QPointF(9, 14))
        path.lineTo(14, 9)
        p.drawPath(path)
    elif n == "pin":
        R(4, 7, 16, 10, 3); C(8.5, 12, .6); C(12, 12, .6); C(15.5, 12, .6)
    elif n == "trascina":
        for y in (7, 12, 17):
            C(9, y, .8); C(15, y, .8)
    elif n == "persone":
        C(9, 8, 3.5); poly((2.5, 20), (3.5, 16), (9, 13.5), (14.5, 16), (15.5, 20))
        C(17, 7.5, 2.8); poly((16.5, 13), (20, 14.5), (21.5, 18.5))
    elif n == "persona+":
        C(10, 8, 4); poly((2.5, 20), (3.5, 16), (10, 13.5), (15, 15.5)); L(19, 13, 19, 21); L(15, 17, 23, 17)
    elif n == "magazzino":
        poly((12, 3), (20, 7.5), (20, 16.5), (12, 21), (4, 16.5), (4, 7.5), chiudi=True)
        poly((4, 7.5), (12, 12), (20, 7.5)); L(12, 12, 12, 21)
    elif n == "preventivo":
        poly((6, 3), (18, 3), (18, 21), (15.5, 19.5), (13.5, 21), (11.5, 19.5), (9.5, 21), (6, 19.5), chiudi=True)
        L(9, 8, 15, 8); L(9, 12, 15, 12); L(9, 16, 13, 16)
    elif n == "preventivo+":
        poly((13, 21), (5, 21), (5, 3), (17, 3), (17, 11)); L(8, 8, 14, 8); L(8, 12, 12, 12)
        L(18, 14, 18, 22); L(14, 18, 22, 18)
    elif n == "articolo+":
        R(3, 3, 13, 13, 2.5); L(9.5, 6.5, 9.5, 12.5); L(6.5, 9.5, 12.5, 9.5); poly((19, 8), (21, 8), (21, 21), (8, 21), (8, 19))
    elif n == "grafico":
        L(4, 20, 20, 20); R(5.5, 12, 3, 8, .8); R(10.5, 7, 3, 13, .8); R(15.5, 4, 3, 16, .8)
    elif n == "euro":
        path = QPainterPath(QPointF(18, 6.5))
        path.cubicTo(QPointF(13, 2), QPointF(6, 5.5), QPointF(6, 12))
        path.cubicTo(QPointF(6, 18.5), QPointF(13, 22), QPointF(18, 17.5))
        p.drawPath(path)
        L(3.5, 10, 13, 10); L(3.5, 14, 13, 14)
    elif n == "condividi":
        C(17, 5.5, 2.5); C(6.5, 12, 2.5); C(17, 18.5, 2.5); L(9, 10.7, 14.6, 7); L(9, 13.3, 14.6, 17)
    elif n == "chat":
        path = QPainterPath(QPointF(12, 3.5))
        path.cubicTo(QPointF(5.5, 3.5), QPointF(3, 7.5), QPointF(3, 11.5))
        path.cubicTo(QPointF(3, 13.5), QPointF(3.6, 15), QPointF(4.6, 16.3))
        path.lineTo(3.5, 20.5)
        path.lineTo(8, 19.2)
        path.cubicTo(QPointF(9.2, 19.7), QPointF(10.5, 20), QPointF(12, 20))
        path.cubicTo(QPointF(18.5, 20), QPointF(21, 16), QPointF(21, 11.7))
        path.cubicTo(QPointF(21, 7.5), QPointF(18.5, 3.5), QPointF(12, 3.5))
        p.drawPath(path)
    elif n == "valigetta":
        R(3, 7.5, 18, 12.5, 2.5); poly((9, 7.5), (9, 4.5), (15, 4.5), (15, 7.5)); L(3, 13, 21, 13); L(12, 12, 12, 14.5)
    elif n == "occhio":
        path = QPainterPath(QPointF(2.5, 12))
        path.cubicTo(QPointF(6, 5.5), QPointF(18, 5.5), QPointF(21.5, 12))
        path.cubicTo(QPointF(18, 18.5), QPointF(6, 18.5), QPointF(2.5, 12))
        p.drawPath(path)
        C(12, 12, 3)
    elif n == "occhio-chiuso":
        path = QPainterPath(QPointF(2.5, 12))
        path.cubicTo(QPointF(6, 5.5), QPointF(18, 5.5), QPointF(21.5, 12))
        path.cubicTo(QPointF(18, 18.5), QPointF(6, 18.5), QPointF(2.5, 12))
        p.drawPath(path)
        L(4, 4, 20, 20)
    elif n == "scambia":
        poly((16, 3.5), (20, 7.5), (16, 11.5)); L(4, 7.5, 20, 7.5); poly((8, 12.5), (4, 16.5), (8, 20.5)); L(4, 16.5, 20, 16.5)
    elif n == "carica":
        poly((12, 15), (12, 4)); poly((7.5, 8.5), (12, 4), (16.5, 8.5)); poly((4, 15), (4, 20), (20, 20), (20, 15))
    elif n == "scarica":
        poly((12, 4), (12, 15)); poly((7.5, 10.5), (12, 15), (16.5, 10.5)); poly((4, 15), (4, 20), (20, 20), (20, 15))
    elif n == "collega":
        path = QPainterPath(QPointF(10, 13.5))
        path.cubicTo(QPointF(11.5, 15.5), QPointF(14.5, 15.5), QPointF(16, 14))
        path.lineTo(19, 11)
        path.cubicTo(QPointF(21, 9), QPointF(21, 6), QPointF(19, 4.5))
        path.cubicTo(QPointF(17.5, 3), QPointF(14.5, 3), QPointF(13, 5))
        path.lineTo(11.5, 6.5)
        p.drawPath(path)
        path = QPainterPath(QPointF(14, 10.5))
        path.cubicTo(QPointF(12.5, 8.5), QPointF(9.5, 8.5), QPointF(8, 10))
        path.lineTo(5, 13)
        path.cubicTo(QPointF(3, 15), QPointF(3, 18), QPointF(5, 19.5))
        path.cubicTo(QPointF(6.5, 21), QPointF(9.5, 21), QPointF(11, 19))
        path.lineTo(12.5, 17.5)
        p.drawPath(path)
    elif n == "percentuale":
        L(18.5, 5.5, 5.5, 18.5); C(7, 7, 2.3); C(17, 17, 2.3)
    p.end()
    pm.setDevicePixelRatio(2)
    return QIcon(pm)


def ombra(w, sfocatura=26, giu=5, alfa=38):
    e = QGraphicsDropShadowEffect(w)
    e.setBlurRadius(sfocatura)
    e.setOffset(0, giu)
    e.setColor(QColor(15, 23, 42, alfa))
    w.setGraphicsEffect(e)


def pulsante(testo, al_clic=None, icona="", stile="", colore_icona=NAVY, tip=""):
    b = QPushButton(testo)
    if stile:
        b.setObjectName(stile)
    if icona:
        b.setIcon(ic(icona, colore_icona, 18))
        b.setIconSize(QSize(18, 18))
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if tip:
        b.setToolTip(tip)
    if al_clic:
        b.clicked.connect(al_clic)
    return b


def mini(icona, tip, al_clic, colore=NAVY, stile="mini"):
    b = QPushButton()
    b.setObjectName(stile)
    b.setIcon(ic(icona, colore, 18))
    b.setIconSize(QSize(18, 18))
    b.setToolTip(tip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.clicked.connect(al_clic)
    return b


def riquadro_icona(icona, colore, lato=44):
    """Riquadro con icona, a sinistra nelle righe (come IconaRiga del telefono)."""
    l = QLabel()
    l.setFixedSize(lato, lato)
    l.setAlignment(Qt.AlignmentFlag.AlignCenter)
    c = QColor(colore)
    l.setStyleSheet(f"background:rgba({c.red()},{c.green()},{c.blue()},31); border-radius:{lato // 3}px;")
    l.setPixmap(ic(icona, colore, lato // 2).pixmap(lato // 2, lato // 2))
    return l


def etichetta(testo, nome="", a_capo=False):
    l = QLabel(testo)
    if nome:
        l.setObjectName(nome)
    l.setWordWrap(a_capo)
    return l


# ───────────────────────── disposizione a scorrimento (note in griglia) ─────────────────────────

class LayoutFluido(QLayout):
    """Elementi uno accanto all'altro che vanno a capo (esempio «Flow layout» di Qt)."""

    def __init__(self, parent=None, spazio=10):
        super().__init__(parent)
        self._el = []
        self._spazio = spazio
        self.setContentsMargins(0, 0, 0, 0)

    def addItem(self, item):
        self._el.append(item)

    def count(self):
        return len(self._el)

    def itemAt(self, i):
        return self._el[i] if 0 <= i < len(self._el) else None

    def takeAt(self, i):
        return self._el.pop(i) if 0 <= i < len(self._el) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, w):
        return self._disponi(QRect(0, 0, w, 0), prova=True)

    def setGeometry(self, r):
        super().setGeometry(r)
        self._disponi(r, prova=False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        s = QSize()
        for it in self._el:
            s = s.expandedTo(it.minimumSize())
        return s

    def _disponi(self, r, prova):
        x, y, alto = r.x(), r.y(), 0
        for it in self._el:
            hint = it.sizeHint()
            if x + hint.width() > r.right() + 1 and alto > 0:
                x, y, alto = r.x(), y + alto + self._spazio, 0
            if not prova:
                it.setGeometry(QRect(QPoint(x, y), hint))
            x += hint.width() + self._spazio
            alto = max(alto, hint.height())
        return y + alto - r.y()


# ───────────────────────── finestre TK ─────────────────────────

class TkDialog(QDialog):
    """Scheda navy arrotondata con ombra, senza la barra di sistema; si trascina dal fondo."""

    def __init__(self, parent, larghezza=460):
        super().__init__(parent)
        self.setObjectName("tk")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setModal(True)
        fuori = QVBoxLayout(self)
        fuori.setContentsMargins(28, 22, 28, 34)
        fuori.setSizeConstraint(QLayout.SizeConstraint.SetFixedSize)
        self.carta = QFrame(objectName="tkcarta")
        self.carta.setFixedWidth(larghezza)
        ombra(self.carta, 44, 12, 110)
        fuori.addWidget(self.carta)
        self.corpo = QVBoxLayout(self.carta)
        self.corpo.setContentsMargins(26, 24, 26, 24)
        self.corpo.setSpacing(12)
        self._drag = None

    def testa(self, pixmap, titolo, sotto=""):
        riga = QHBoxLayout()
        riga.setSpacing(14)
        if pixmap is not None:
            ico = QLabel()
            ico.setPixmap(pixmap)
            ico.setAlignment(Qt.AlignmentFlag.AlignTop)
            riga.addWidget(ico)
        col = QVBoxLayout()
        col.setSpacing(3)
        t = QLabel(titolo)
        t.setWordWrap(True)
        t.setStyleSheet("font-size:19px; font-weight:800; color:#ffffff;")
        col.addWidget(t)
        if sotto:
            s = QLabel(sotto)
            s.setObjectName("asotto")
            s.setWordWrap(True)
            col.addWidget(s)
        riga.addLayout(col, 1)
        self.corpo.addLayout(riga)

    def pulsanti(self, voci):
        """voci = [(testo, stile, funzione)] — stile «accento» o «ghost»."""
        riga = QHBoxLayout()
        riga.setSpacing(8)
        riga.addStretch(1)
        for testo, stile, f in voci:
            b = QPushButton(testo)
            b.setObjectName(stile)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(f)
            if stile == "accento":
                b.setDefault(True)
            riga.addWidget(b)
        self.corpo.addLayout(riga)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.MouseButton.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None


def _icona_tipo(tipo):
    nomi = {"info": ("info", "#7dd3fc"), "avviso": ("info", "#fbbf24"), "domanda": ("info", ACCENTO_TENUE),
            "ok": ("spunta", "#86efac"), "cestino": ("cestino", "#fca5a5"), "errore": ("chiudi", "#fca5a5")}
    nome, colore = nomi.get(tipo, nomi["info"])
    box = QPixmap(52, 52)
    box.fill(Qt.GlobalColor.transparent)
    p = QPainter(box)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(255, 255, 255, 22))
    p.drawRoundedRect(0, 0, 52, 52, 16, 16)
    p.drawPixmap(10, 10, ic(nome, colore, 32).pixmap(32, 32))
    p.end()
    return box


def scelta(parent, titolo, testo, voci, tipo="domanda"):
    """Domanda con più pulsanti [(testo, 'accento'|'ghost')]. Indice scelto, -1 se chiusa."""
    d = TkDialog(parent, 440)
    d.testa(_icona_tipo(tipo), titolo)
    if testo:
        l = QLabel(testo)
        l.setWordWrap(True)
        l.setTextFormat(Qt.TextFormat.PlainText)
        l.setStyleSheet("font-size:14px; color:#e2e8f0;")
        d.corpo.addWidget(l)
    esito = {"i": -1}
    d.pulsanti([(t, s, (lambda _=False, k=i: (esito.__setitem__("i", k), d.accept()))) for i, (t, s) in
                enumerate(voci)])
    d.exec()
    return esito["i"]


def avviso(parent, testo, titolo=APP_NAME, tipo="info"):
    scelta(parent, titolo, testo, [("OK", "accento")], tipo)


def conferma(parent, titolo, testo, si=T("Elimina"), tipo="domanda"):
    return scelta(parent, titolo, testo, [(T("Annulla"), "ghost"), (si, "accento")], tipo) == 1


def chiedi_testo(parent, titolo, iniziale="", etichetta_campo="", password=False, sotto=""):
    """Un campo di testo; None se annullato."""
    d = TkDialog(parent, 440)
    d.testa(None, titolo, sotto)
    campo = QLineEdit(iniziale)
    if etichetta_campo:
        campo.setPlaceholderText(etichetta_campo)
    if password:
        campo.setEchoMode(QLineEdit.EchoMode.Password)
    campo.selectAll()
    d.corpo.addWidget(campo)
    esito = {"v": None}

    def ok():
        esito["v"] = campo.text().strip()
        d.accept()
    campo.returnPressed.connect(ok)
    d.pulsanti([(T("Annulla"), "ghost", d.reject), ("OK", "accento", ok)])
    d.exec()
    return esito["v"]


def scegli(parent, titolo, voci, attuale=None):
    """Elenco di scelte come il foglio dal basso del telefono: voci = [(valore, icona, testo)]."""
    d = TkDialog(parent, 400)
    d.testa(None, titolo)
    esito = {"v": None}
    largo = 0
    for valore, icona, testo in voci:
        b = QPushButton("  " + testo)
        b.setObjectName("voce")
        b.setIcon(ic(icona, ACCENTO_TENUE if valore == attuale else "#cbd5e1", 18))
        b.setIconSize(QSize(18, 18))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda _=False, v=valore: (esito.__setitem__("v", v), d.accept()))
        d.corpo.addWidget(b)
        largo = max(largo, b.sizeHint().width())
    if largo > 346:  # una voce lunga non si taglia: la finestra si allarga
        d.carta.setFixedWidth(400 + min(largo, 520) - 346)
    d.pulsanti([(T("Annulla"), "ghost", d.reject)])
    d.exec()
    return esito["v"]


class StatoVuoto(QWidget):
    """Riquadro «niente da mostrare» con icona."""

    def __init__(self, icona, titolo, sotto):
        super().__init__()
        v = QVBoxLayout(self)
        v.setContentsMargins(24, 40, 24, 40)
        v.setSpacing(6)
        box = QLabel()
        box.setFixedSize(64, 64)
        box.setAlignment(Qt.AlignmentFlag.AlignCenter)
        box.setStyleSheet(f"background:{ACCENTO_CHIARO}; border-radius:20px;")
        box.setPixmap(ic(icona, ACCENTO_SCURO, 32).pixmap(32, 32))
        v.addWidget(box, 0, Qt.AlignmentFlag.AlignHCenter)
        t = etichetta(titolo, "vuototitolo")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(t)
        s = etichetta(sotto, "piccolo", True)
        s.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(s)


class Cliccabile(QFrame):
    """Card che risponde al clic sinistro (apre) e al destro (menu)."""
    clic = Signal()
    menu = Signal(QPoint)

    def __init__(self, nome="card"):
        super().__init__()
        self.setObjectName(nome)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clic.emit()
        super().mouseReleaseEvent(e)

    def contextMenuEvent(self, e):
        self.menu.emit(e.globalPos())


# ───────────────────────── calendario ─────────────────────────

class CalendarioTk(QCalendarWidget):
    """Calendario TK (uguale nei due programmi): giorni tondi, oggi cerchiato, il giorno scelto pieno nel colore
    del programma, un puntino sotto i giorni in `segnati` (insieme di QDate). Serve anche da tendina dei campi data."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.segnati = set()
        self.setGridVisible(False)
        self.setFirstDayOfWeek(Qt.DayOfWeek.Monday)
        self.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        self.setHorizontalHeaderFormat(QCalendarWidget.HorizontalHeaderFormat.ShortDayNames)
        self.setMinimumSize(312, 306)
        # margini veri, non «padding»: le frecce e l'ultima riga non toccano mai gli angoli tondi
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.layout().setContentsMargins(12, 12, 12, 10)
        self.layout().setSpacing(6)
        testa = QTextCharFormat()
        testa.setForeground(QColor(GRIGIO_400))
        testa.setBackground(QColor("#ffffff"))
        testa.setFontWeight(QFont.Weight.ExtraBold)
        testa.setFontCapitalization(QFont.Capitalization.AllUppercase)
        testa.setFontPointSize(8)
        self.setHeaderTextFormat(testa)
        # i giorni li disegna paintCell: il formato dei giorni della settimana conta solo per la testata
        for g in (Qt.DayOfWeek.Saturday, Qt.DayOfWeek.Sunday):
            self.setWeekdayTextFormat(g, testa)
        for nome, icona in (("qt_calendar_prevmonth", "indietro"), ("qt_calendar_nextmonth", "avanti")):
            b = self.findChild(QToolButton, nome)
            if b is not None:
                b.setIcon(ic(icona, NAVY, 18))
                b.setIconSize(QSize(18, 18))
                b.setToolTip(T("Mese prima") if icona == "indietro" else T("Mese dopo"))
        self.setStyleSheet(
            "QCalendarWidget { background:#fff; border-radius:14px; }"
            " QCalendarWidget QWidget#qt_calendar_navigationbar { background:#fff; }"
            f" QCalendarWidget QToolButton {{ color:{NAVY}; font-size:15px; font-weight:800; background:transparent;"
            " border:0; border-radius:9px; padding:0 5px; min-height:32px; max-height:32px; }"
            f" QCalendarWidget QToolButton:hover {{ background:{GRIGIO_100}; }}"
            " QCalendarWidget QToolButton::menu-indicator { image:none; width:0; }"
            " QCalendarWidget QToolButton#qt_calendar_prevmonth, QCalendarWidget QToolButton#qt_calendar_nextmonth"
            f" {{ min-width:32px; max-width:32px; padding:0; background:{GRIGIO_100}; }}"
            " QCalendarWidget QToolButton#qt_calendar_prevmonth:hover, QCalendarWidget QToolButton#qt_calendar_nextmonth:hover"
            f" {{ background:{GRIGIO_200}; }}"
            f" QCalendarWidget QSpinBox {{ background:#fff; border:1px solid {GRIGIO_200}; border-radius:8px;"
            f" color:{NAVY}; font-size:15px; font-weight:800; padding:2px 6px; selection-background-color:{ACCENTO}; }}"
            " QCalendarWidget QMenu { background:#fff; }"
            " QCalendarWidget QAbstractItemView { background:#fff; outline:0; border:0;"
            " selection-background-color:transparent; selection-color:" + NAVY + "; }")

    def segna(self, date):
        """I giorni col puntino (QDate o datetime.date)."""
        self.segnati = {d if isinstance(d, QDate) else QDate(d.year, d.month, d.day) for d in date}
        self.updateCells()

    def paintCell(self, p, rect, d):
        p.save()
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(rect, QColor("#ffffff"))
        lato = min(rect.width(), rect.height(), 40) - 4
        r = QRectF(rect.center().x() - lato / 2 + 1, rect.center().y() - lato / 2 + 1, lato, lato)
        scelto = d == self.selectedDate()
        oggi = d == QDate.currentDate()
        del_mese = d.month() == self.monthShown()
        if scelto:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(ACCENTO))
            p.drawRoundedRect(r, 12, 12)
            colore = "#ffffff"
        else:
            if oggi:
                p.setPen(QPen(QColor(ACCENTO), 1.6))
                p.setBrush(QColor(ACCENTO_CHIARO))
                p.drawRoundedRect(r.adjusted(1, 1, -1, -1), 11, 11)
            colore = ACCENTO_SCURO if oggi else (NAVY if del_mese else GRIGIO_300)
        f = QFont(p.font())
        f.setPointSizeF(10)
        f.setBold(scelto or oggi or del_mese)
        p.setFont(f)
        p.setPen(QColor(colore))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, str(d.day()))
        if d in self.segnati:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#ffffff" if scelto else ACCENTO))
            p.drawEllipse(QPointF(r.center().x(), r.bottom() - 6), 2.4, 2.4)
        p.restore()


def campo_data(campo):
    """Un QDateEdit / QDateTimeEdit con la tendina del calendario TK al posto di quella di Qt."""
    campo.setCalendarPopup(True)
    c = CalendarioTk()
    campo.setCalendarWidget(c)
    c.setStyleSheet(c.styleSheet().replace("border-radius:14px;", f"border-radius:14px; border:1px solid {GRIGIO_200};", 1))
    # la finestrella di Qt è un rettangolo con l'ombra di Windows: trasparente, resta solo la scheda tonda
    f = c.window()
    if f is not campo.window():
        f.setWindowFlags(f.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        f.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        f.setStyleSheet("QCalendarPopup { background:transparent; border:0; }")
        f.layout().setContentsMargins(0, 6, 0, 6)
    return campo


# ───────────────────────── pagine: base, card, titoli, colonne (uguali nei due programmi) ─────────────────────────

def svuota(layout):
    while layout.count():
        it = layout.takeAt(0)
        w = it.widget()
        if w is not None:
            w.hide()
            w.deleteLater()
        elif it.layout() is not None:
            svuota(it.layout())


def apri_url(url):
    QDesktopServices.openUrl(QUrl(url))


def card(cliccabile=False, margini=(18, 16, 18, 16), spazio=8):
    """Card bianca; restituisce (card, layout verticale interno)."""
    c = Cliccabile("card") if cliccabile else QFrame(objectName="cardfissa")
    c.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)  # mai tagliata
    v = QVBoxLayout(c)
    v.setContentsMargins(*margini)
    v.setSpacing(spazio)
    return c, v


def titolo_card(testo, icona, colore=None, destra=None):
    """Titolo della card con il riquadro dell'icona (come TitoloCard del telefono)."""
    colore = colore or ACCENTO
    h = QHBoxLayout()
    h.setSpacing(10)
    box = QLabel()
    box.setFixedSize(30, 30)
    box.setAlignment(Qt.AlignmentFlag.AlignCenter)
    c = QColor(colore)
    box.setStyleSheet(f"background:rgba({c.red()},{c.green()},{c.blue()},28); border-radius:9px;")
    box.setPixmap(ic(icona, colore, 16).pixmap(16, 16))
    h.addWidget(box)
    t = QLabel(testo)
    t.setStyleSheet(f"color:{NAVY}; font-size:14.5px; font-weight:800;")
    h.addWidget(t, 1)
    if destra is not None:
        h.addWidget(destra)
    return h


def titolo_sezione(testo):
    l = etichetta(testo.upper(), "titolosezione")
    l.setContentsMargins(6, 10, 0, 2)
    return l



def descrizione(testo):
    """Il testo grigio sotto il titolo di una card."""
    l = QLabel(testo)
    l.setWordWrap(True)
    l.setStyleSheet(f"color:{GRIGIO_500}; font-size:12.5px; font-weight:600;")
    return l

def info_riga(etichetta_, valore, colore=NAVY, grande=False):
    """Riga «etichetta ....... valore» (come InfoRiga del telefono)."""
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 3, 0, 3)
    l = QLabel(etichetta_)
    l.setStyleSheet(f"color:{NAVY if grande else GRIGIO_500}; font-size:{14 if grande else 13}px; "
                    f"font-weight:{800 if grande else 600};")
    h.addWidget(l)
    h.addStretch(1)
    v = QLabel(valore)
    v.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
    v.setStyleSheet(f"color:{colore}; font-size:{19 if grande else 13.5}px; font-weight:800;")
    v.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    v.setWordWrap(True)
    h.addWidget(v, 3)
    return w


class Pagina(QWidget):
    """Testata (indietro, titolo, sottotitolo, azioni) e contenuto che scorre; riempi() lo ricostruisce."""

    def __init__(self, ctx, titolo, indietro=False, scorre=True):
        super().__init__()
        self.setObjectName("pagina")
        self.ctx = ctx
        self.sporca = False
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(14)
        self.testa = QHBoxLayout()
        self.testa.setSpacing(10)
        if indietro:
            self.testa.addWidget(mini("indietro", T("Indietro (Esc)"), ctx.indietro))
        col = QVBoxLayout()
        col.setSpacing(0)
        self.l_titolo = etichetta(titolo, "titolopagina")
        self.l_titolo.setTextFormat(Qt.TextFormat.PlainText)
        self.l_sotto = etichetta("", "piccolo")
        self.l_sotto.setTextFormat(Qt.TextFormat.PlainText)
        col.addWidget(self.l_titolo)
        col.addWidget(self.l_sotto)
        self.testa.addLayout(col, 1)
        self.azioni = QHBoxLayout()
        self.azioni.setSpacing(8)
        self.testa.addLayout(self.azioni)
        v.addLayout(self.testa)
        self.sopra = QVBoxLayout()  # sotto la testata, fuori dallo scorrimento (es. ricerca)
        self.sopra.setSpacing(8)
        v.addLayout(self.sopra)
        if scorre:
            self.scroll = QScrollArea()
            self.scroll.setWidgetResizable(True)
            self.scroll.setFrameShape(QFrame.Shape.NoFrame)
            self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            w = QWidget()
            w.setObjectName("pagina")
            self.corpo = QVBoxLayout(w)
            self.corpo.setContentsMargins(2, 2, 10, 16)
            self.corpo.setSpacing(10)
            self.scroll.setWidget(w)
            v.addWidget(self.scroll, 1)
        else:
            self.scroll = None
            self.corpo = QVBoxLayout()
            self.corpo.setSpacing(10)
            v.addLayout(self.corpo, 1)

    def riempi(self):
        pass

    def aggiorna(self):
        barra = self.scroll.verticalScrollBar() if self.scroll else None
        y = barra.value() if barra else 0
        svuota(self.corpo)
        self.riempi()
        if self.scroll:
            self.corpo.addStretch(1)
            QTimer.singleShot(0, lambda: barra.setValue(y))
        self.sporca = False

    def lascia(self):
        """La pagina esce di scena (indietro o cambio di sezione)."""

    def esc(self):
        return False


def stato_coppia(accoppiate):
    """Il riquadro «Accoppiate» / «Non ancora accoppiate» della card In coppia (come nel telefono)."""
    colore = "#16a34a" if accoppiate else GRIGIO_500
    w = QFrame()
    c = QColor(colore)
    w.setStyleSheet(f"QFrame{{background:rgba({c.red()},{c.green()},{c.blue()},26); border-radius:12px;}}")
    h = QHBoxLayout(w)
    h.setContentsMargins(12, 10, 12, 10)
    h.setSpacing(10)
    i = QLabel()
    i.setPixmap(ic("spunta" if accoppiate else "collega", colore, 22).pixmap(22, 22))
    i.setStyleSheet("background:transparent;")
    h.addWidget(i)
    t = QLabel(T("Accoppiate") if accoppiate else T("Non ancora accoppiate"))
    t.setStyleSheet(f"background:transparent; color:{colore}; font-size:15px; font-weight:800;")
    h.addWidget(t, 1)
    return w


def casella_ricerca(segnaposto, al_cambio, ritardo=0):
    e = QLineEdit()
    e.setPlaceholderText(segnaposto)
    e.addAction(ic("cerca", GRIGIO_400, 16), QLineEdit.ActionPosition.LeadingPosition)
    e.setClearButtonEnabled(True)
    e.setMinimumHeight(40)
    if ritardo:
        t = QTimer(e, singleShot=True, interval=ritardo)
        t.timeout.connect(lambda: al_cambio(e.text()))
        e.textChanged.connect(lambda _: t.start())
    else:
        e.textChanged.connect(al_cambio)
    return e


def colonne(*larghezze):
    """Due o più colonne affiancate; restituisce (widget, [layout di ogni colonna])."""
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    h.setSpacing(16)
    cols = []
    for f in larghezze or (1, 1):
        v = QVBoxLayout()
        v.setSpacing(12)
        v.setAlignment(Qt.AlignmentFlag.AlignTop)
        h.addLayout(v, f)
        cols.append(v)
    return w, cols


class Barre(QWidget):
    """Grafico a barre piccolo per il fondo scuro: voci = [(etichetta, valore)], `viva` = indice della barra in evidenza."""

    def __init__(self, titolo, voci, viva=-1):
        super().__init__()
        self.titolo, self.voci, self.viva = titolo, voci, viva % len(voci)
        self.setFixedHeight(92)
        self.setMinimumWidth(170)
        self.setMaximumWidth(320)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(titolo)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h, n = self.width(), self.height(), len(self.voci)
        f = QFont(self.font())
        f.setPixelSize(10)
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(QColor(GRIGIO_400))
        p.drawText(QRectF(0, 0, w, 14), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, self.titolo.upper())
        massimo, passo = max([v for _, v in self.voci] + [.01]), w / n
        for k, (nome, v) in enumerate(self.voci):
            alto = max(3.0, 50 * v / massimo)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(ACCENTO_2 if k == self.viva else "#475569" if v else NAVY_3))
            p.drawRoundedRect(QRectF(k * passo + passo * .2, 74 - alto, passo * .6, alto), 3, 3)
            p.setPen(QColor("#ffffff" if k == self.viva else GRIGIO_400))
            p.drawText(QRectF(k * passo - 4, h - 15, passo + 8, 14), Qt.AlignmentFlag.AlignCenter, nome)


class _Riepilogo(QFrame):
    """Il grafico è un di più: se i numeri non ci stanno sparisce lui, senza allargare la pagina."""

    def __init__(self, grafico):
        super().__init__(objectName="riepilogo")
        self.grafico = grafico

    def _serve(self):
        h = self.layout()
        m, voci = h.contentsMargins(), [h.itemAt(i) for i in range(h.count())]
        voci = [i for i in voci if i.widget() and i.widget() is not self.grafico]
        return m.left() + m.right() + sum(i.sizeHint().width() for i in voci) + h.spacing() * (len(voci) - 1)

    def minimumSizeHint(self):  # noqa: N802
        return QSize(self._serve(), super().minimumSizeHint().height())

    def resizeEvent(self, e):  # noqa: N802
        if self.grafico:
            self.grafico.setVisible(e.size().width() >= self._serve() + 2 * self.layout().spacing() + 170)
        super().resizeEvent(e)


def riepilogo(voci, grafico=None):
    """Fascia scura coi numeri che contano: voci = [(nome, valore, sotto, al clic)]; la prima è quella principale."""
    c = _Riepilogo(grafico)
    h = QHBoxLayout(c)
    h.setContentsMargins(22, 16, 22, 14)
    h.setSpacing(30)
    for k, (nome, valore, sotto, al_clic) in enumerate(voci):
        q = Cliccabile("rcifra") if al_clic else QWidget()
        if al_clic:
            q.clic.connect(al_clic)
        v = QVBoxLayout(q)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(2)
        v.addWidget(etichetta(nome.upper(), "rnome"))
        v.addWidget(etichetta(str(valore), "rvalore" if k else "rprimo"))
        if sotto:
            v.addWidget(etichetta(sotto, "rsotto"))
        h.addWidget(q, 0, Qt.AlignmentFlag.AlignVCenter)
    h.addStretch(1)
    if grafico:
        h.addWidget(grafico, 1000)  # si stringe lui, i numeri restano interi
    return c


def stile_completo():
    """Foglio di stile con la freccia delle tendine (un'immagine disegnata qui: serve un file, Qt non legge icone)."""
    import tempfile
    percorso = os.path.join(tempfile.gettempdir(), f"{APP_NAME}-freccia.png")
    try:
        ic("giu", GRIGIO_500, 14).pixmap(28, 28).save(percorso)
        url = percorso.replace("\\", "/")
        chiara = os.path.join(tempfile.gettempdir(), f"{APP_NAME}-freccia-chiara.png")
        ic("giu", GRIGIO_300, 14).pixmap(28, 28).save(chiara)
        url2 = chiara.replace("\\", "/")
        freccia = (f"QComboBox::drop-down, QDateEdit::drop-down, QDateTimeEdit::drop-down"
                   f" {{ border:0; width:30px; background:transparent; }}"
                   f" QComboBox::down-arrow, QDateEdit::down-arrow, QDateTimeEdit::down-arrow"
                   f" {{ image:url({url}); width:14px; height:14px; }}"
                   f" QDialog#tk QComboBox::down-arrow, QDialog#tk QDateEdit::down-arrow,"
                   f" QDialog#tk QDateTimeEdit::down-arrow {{ image:url({url2}); }}")
    except Exception:  # noqa: BLE001
        freccia = ""
    return STILE + freccia

"""
UnMusic Qt6 (PySide6) Stylesheets for Windows and macOS (Light Ivory + Dark Emerald).
"""

LIGHT_QSS = """
QMainWindow, QWidget#root {
    background-color: #f6f4ef;
    color: #162621;
    font-family: -apple-system, "SF Pro Text", "Segoe UI", sans-serif;
}
QLabel#title {
    font-size: 15px;
    font-weight: 700;
    color: #0d6b50;
}
QLabel#statusPill {
    font-size: 11px;
    font-weight: 600;
    color: #0d6b50;
    background-color: #eae5da;
    border: 1px solid #0d6b50;
    border-radius: 12px;
    padding: 4px 10px;
}
QPushButton#themeBtn {
    background-color: #eae5da;
    color: #162621;
    border: 1px solid #d5cfc2;
    border-radius: 12px;
    font-size: 13px;
    min-width: 28px;
    max-width: 28px;
    min-height: 24px;
    max-height: 24px;
}
QPushButton#orbOff {
    background-color: #ebe6db;
    color: #0d6b50;
    border: 2px solid #0d6b50;
    border-radius: 78px;
    font-size: 15px;
    font-weight: 700;
}
QPushButton#orbOff:hover {
    background-color: #e2dcd0;
}
QPushButton#orbOn {
    background-color: #0d6b50;
    color: #ffffff;
    border: 2px solid #0a523d;
    border-radius: 78px;
    font-size: 15px;
    font-weight: 700;
}
QLabel#subtitle {
    color: #5d6d66;
    font-size: 12px;
}
QFrame#card {
    background-color: #efece4;
    border: 1px solid #dfd9cb;
    border-radius: 14px;
}
QLabel#sectionLabel {
    color: #3d4f48;
    font-size: 12px;
    font-weight: 600;
}
QLabel#valLabel {
    color: #0d6b50;
    font-size: 12px;
    font-weight: 700;
}
QPushButton#segActive {
    background-color: #0d6b50;
    color: #ffffff;
    border: none;
    border-radius: 8px;
    padding: 5px 14px;
    font-weight: 600;
    font-size: 12px;
}
QPushButton#segIdle {
    background-color: transparent;
    color: #4f615a;
    border: 1px solid #d5cfc2;
    border-radius: 8px;
    padding: 5px 14px;
    font-weight: 600;
    font-size: 12px;
}
QFrame#banner {
    background-color: #e8f3ee;
    border: 1px solid #b8d9ca;
    border-radius: 12px;
}
QPushButton#linkBtn {
    background-color: #0d6b50;
    color: #ffffff;
    border: none;
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 600;
}
"""

DARK_QSS = """
QMainWindow, QWidget#root {
    background-color: #071310;
    color: #f0f5f2;
    font-family: -apple-system, "SF Pro Text", "Segoe UI", sans-serif;
}
QLabel#title {
    font-size: 15px;
    font-weight: 700;
    color: #d4af37;
}
QLabel#statusPill {
    font-size: 11px;
    font-weight: 600;
    color: #d4af37;
    background-color: #0f241e;
    border: 1px solid #d4af37;
    border-radius: 12px;
    padding: 4px 10px;
}
QPushButton#themeBtn {
    background-color: #0f241e;
    color: #d4af37;
    border: 1px solid #1e3d33;
    border-radius: 12px;
    font-size: 13px;
    min-width: 28px;
    max-width: 28px;
    min-height: 24px;
    max-height: 24px;
}
QPushButton#orbOff {
    background-color: #0d211b;
    color: #d4af37;
    border: 2px solid #d4af37;
    border-radius: 78px;
    font-size: 15px;
    font-weight: 700;
}
QPushButton#orbOff:hover {
    background-color: #132e26;
}
QPushButton#orbOn {
    background-color: #0d6b50;
    color: #ffffff;
    border: 2px solid #d4af37;
    border-radius: 78px;
    font-size: 15px;
    font-weight: 700;
}
QLabel#subtitle {
    color: #8aa097;
    font-size: 12px;
}
QFrame#card {
    background-color: #0d1f1a;
    border: 1px solid #1a352c;
    border-radius: 14px;
}
QLabel#sectionLabel {
    color: #b7c9c1;
    font-size: 12px;
    font-weight: 600;
}
QLabel#valLabel {
    color: #d4af37;
    font-size: 12px;
    font-weight: 700;
}
QPushButton#segActive {
    background-color: #d4af37;
    color: #071310;
    border: none;
    border-radius: 8px;
    padding: 5px 14px;
    font-weight: 700;
    font-size: 12px;
}
QPushButton#segIdle {
    background-color: transparent;
    color: #8aa097;
    border: 1px solid #1f3c32;
    border-radius: 8px;
    padding: 5px 14px;
    font-weight: 600;
    font-size: 12px;
}
QFrame#banner {
    background-color: #10261f;
    border: 1px solid #2b5446;
    border-radius: 12px;
}
QPushButton#linkBtn {
    background-color: #d4af37;
    color: #071310;
    border: none;
    border-radius: 8px;
    padding: 6px 12px;
    font-size: 12px;
    font-weight: 700;
}
"""

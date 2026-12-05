"""
UnMusic Linux GTK4 + Libadwaita Themes (Light Ivory default + Dark Emerald).
"""

THEMES = {
    "ivory": {
        "name": "Light",
        "dark": False,
        "bg": "#f6f4ef",
        "surface": "#eae6dc",
        "surface_hi": "#dfd9cc",
        "border": "rgba(15, 45, 34, 0.12)",
        "text": "#12241d",
        "muted": "#556b61",
        "accent": "#0d6b50",
        "accent_dark": "#09523d",
        "accent_fg": "#ffffff",
        "on_a": "#0d6b50",
        "on_b": "#084d39",
        "on_border": "#10b981",
        "on_glow": "rgba(13, 107, 80, 0.28)",
        "on_fg": "#ffffff",
        "trough": "#d4cec0",
    },
    "emerald": {
        "name": "Dark",
        "dark": True,
        "bg": "#071310",
        "surface": "#0c1f1a",
        "surface_hi": "#133028",
        "border": "rgba(255, 255, 255, 0.08)",
        "text": "#f3f6f4",
        "muted": "#90aba0",
        "accent": "#d4af37",
        "accent_dark": "#b99324",
        "accent_fg": "#071310",
        "on_a": "#10b981",
        "on_b": "#059669",
        "on_border": "#6ee7b7",
        "on_glow": "rgba(16, 185, 129, 0.40)",
        "on_fg": "#05120e",
        "trough": "#17332a",
    },
}


def build_css(t):
    return f"""
window, .background {{
    background-color: {t['bg']};
    color: {t['text']};
    font-family: "Inter", "Ubuntu", "Cantarell", sans-serif;
}}

headerbar {{
    background-color: {t['bg']};
    box-shadow: none;
    border-bottom: none;
    min-height: 44px;
}}

headerbar windowcontrols button {{
    min-width: 26px;
    min-height: 26px;
    padding: 0;
}}

.brand-title {{
    color: {t['accent']};
    font-weight: 700;
    font-size: 14.5px;
    letter-spacing: 0.4px;
}}

.theme-btn {{
    background-color: {t['surface']};
    color: {t['muted']};
    border: 1px solid {t['border']};
    border-radius: 999px;
    min-width: 26px;
    min-height: 26px;
    padding: 0;
    font-size: 12px;
    box-shadow: none;
}}

.theme-btn:hover {{
    color: {t['accent']};
    border-color: {t['accent']};
}}

.status-pill {{
    background-color: {t['surface']};
    color: {t['accent']};
    border: 1px solid {t['border']};
    border-radius: 999px;
    min-height: 26px;
    padding: 0 10px;
    font-size: 11px;
    font-weight: 600;
}}

.status-pill.ready {{
    color: {t['on_a']};
    border-color: {t['on_a']};
}}

.status-pill.active {{
    background-color: {t['on_a']};
    color: {t['on_fg']};
    border-color: {t['on_a']};
}}

.status-pill.error {{
    background-color: rgba(244, 63, 94, 0.16);
    color: #f43f5e;
    border-color: rgba(244, 63, 94, 0.45);
}}

.power-orb {{
    min-width: 124px;
    min-height: 124px;
    padding: 0;
    border-radius: 999px;
    background-image: linear-gradient(145deg, {t['surface_hi']}, {t['surface']});
    border: 2px solid {t['accent']};
    color: {t['text']};
    font-size: 20px;
    font-weight: 700;
    letter-spacing: 1px;
    box-shadow: 0 10px 26px rgba(0, 0, 0, 0.20);
    transition: all 180ms ease;
}}

.power-orb:hover {{
    background-image: linear-gradient(145deg, {t['surface_hi']}, {t['surface_hi']});
}}

.power-orb.on {{
    background-image: linear-gradient(145deg, {t['on_a']}, {t['on_b']});
    border: 2px solid {t['on_border']};
    color: {t['on_fg']};
    box-shadow: 0 0 32px {t['on_glow']}, 0 8px 20px rgba(0, 0, 0, 0.22);
}}

.power-orb:disabled {{
    opacity: 0.55;
}}

.section-label {{
    color: {t['muted']};
    font-size: 12px;
    font-weight: 600;
}}

.caption-label {{
    color: {t['muted']};
    font-size: 11.5px;
}}

.value-label {{
    color: {t['accent']};
    font-size: 12px;
    font-weight: 700;
}}

.segment-box {{
    background-color: {t['surface']};
    border: 1px solid {t['border']};
    border-radius: 12px;
    padding: 4px;
}}

.segment-btn {{
    background: transparent;
    border: none;
    border-radius: 8px;
    color: {t['muted']};
    font-size: 12.5px;
    font-weight: 600;
    padding: 7px 6px;
    min-height: 0;
    box-shadow: none;
    transition: all 150ms ease;
}}

.segment-btn:hover {{
    color: {t['text']};
}}

.segment-btn.selected {{
    background-image: linear-gradient(135deg, {t['accent']}, {t['accent_dark']});
    color: {t['accent_fg']};
    font-weight: 700;
}}

.control-card {{
    background-color: {t['surface']};
    border: 1px solid {t['border']};
    border-radius: 14px;
    padding: 14px 16px;
}}

.setup-bar trough {{
    min-height: 6px;
    border-radius: 999px;
    background-color: {t['trough']};
}}

.setup-bar progress {{
    min-height: 6px;
    border-radius: 999px;
    background-color: {t['accent']};
}}

.banner {{
    background-color: {t['surface']};
    border: 1px solid {t['border']};
    border-radius: 12px;
    padding: 10px 12px;
}}

.error-banner {{
    background-color: rgba(244, 63, 94, 0.12);
    border: 1px solid rgba(244, 63, 94, 0.35);
    border-radius: 12px;
    padding: 10px 12px;
}}

.error-text {{
    color: #f43f5e;
    font-size: 11.5px;
}}

.small-btn {{
    background-color: {t['accent']};
    color: {t['accent_fg']};
    border: none;
    border-radius: 8px;
    padding: 4px 10px;
    font-size: 11.5px;
    font-weight: 600;
}}

scale trough {{
    min-height: 5px;
    border-radius: 999px;
    background-color: {t['trough']};
}}

scale highlight {{
    border-radius: 999px;
    background-image: linear-gradient(90deg, {t['on_a']}, {t['accent']});
}}

scale slider {{
    min-width: 16px;
    min-height: 16px;
    border-radius: 999px;
    background-color: #ffffff;
    border: 2px solid {t['accent']};
    box-shadow: 0 2px 6px rgba(0, 0, 0, 0.28);
}}

.seg-btn.gpu-locked {{
    color: {t['accent']};
    font-weight: 600;
}}

button.suggested, .suggested-action {{
    background-color: {t['accent']};
    color: {t['accent_fg']};
}}

button.suggested:hover, .suggested-action:hover {{
    background-color: {t['accent_dark']};
}}
"""

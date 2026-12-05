#!/usr/bin/env python3
"""
Native GNOME Top-Bar Tray Helper for UnMusic (AyatanaAppIndicator3).
Uses custom razor-sharp Logo B SVGs (unmusic-off.svg / unmusic-on.svg).
"""

import os
import signal
import sys
import threading

import gi

gi.require_version("AyatanaAppIndicator3", "0.1")
from gi.repository import AyatanaAppIndicator3 as AppIndicator
from gi.repository import GLib, Gtk

ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")


def send(cmd):
    print(cmd, flush=True)


def main():
    signal.signal(signal.SIGINT, signal.SIG_DFL)

    indicator = AppIndicator.Indicator.new(
        "unmusic-tray",
        "unmusic-off",
        AppIndicator.IndicatorCategory.APPLICATION_STATUS,
    )
    indicator.set_icon_theme_path(ICON_DIR)
    indicator.set_icon_full("unmusic-off", "UnMusic OFF")
    indicator.set_status(AppIndicator.IndicatorStatus.ACTIVE)
    indicator.set_title("UnMusic")

    menu = Gtk.Menu()

    item_toggle = Gtk.MenuItem(label="Turn ON  (UnMusic)")
    item_toggle.connect("activate", lambda _: send("TOGGLE"))
    menu.append(item_toggle)

    item_vol = Gtk.MenuItem(label="Volume")
    vol_menu = Gtk.Menu()
    for lbl, pct in (
        ("Mute (0%)", 0),
        ("50%", 50),
        ("100%", 100),
        ("115% (Default)", 115),
        ("150%", 150),
        ("200%", 200),
    ):
        v_item = Gtk.MenuItem(label=lbl)
        v_item.connect("activate", lambda _w, p=pct: send(f"VOLUME:{p}"))
        vol_menu.append(v_item)
    item_vol.set_submenu(vol_menu)
    menu.append(item_vol)

    menu.append(Gtk.SeparatorMenuItem())

    item_show = Gtk.MenuItem(label="Show / Hide Window")
    item_show.connect("activate", lambda _: send("SHOW_HIDE"))
    menu.append(item_show)

    item_autostart = Gtk.CheckMenuItem(label="Start on Startup")
    autostart_guard = [False]

    def on_autostart_toggled(w):
        if autostart_guard[0]:
            return
        send("AUTOSTART:ON" if w.get_active() else "AUTOSTART:OFF")

    item_autostart.connect("toggled", on_autostart_toggled)
    menu.append(item_autostart)

    menu.append(Gtk.SeparatorMenuItem())

    item_quit = Gtk.MenuItem(label="Quit UnMusic")
    item_quit.connect("activate", lambda _: send("QUIT"))
    menu.append(item_quit)

    menu.show_all()
    indicator.set_menu(menu)

    def apply_state(line):
        if line == "STATE:ON":
            item_toggle.set_label("Turn OFF  (Active)")
            indicator.set_icon_full("unmusic-on", "UnMusic ON")
        elif line == "STATE:OFF":
            item_toggle.set_label("Turn ON  (UnMusic)")
            indicator.set_icon_full("unmusic-off", "UnMusic OFF")
        elif line == "AUTOSTART:1":
            autostart_guard[0] = True
            item_autostart.set_active(True)
            autostart_guard[0] = False
        elif line == "AUTOSTART:0":
            autostart_guard[0] = True
            item_autostart.set_active(False)
            autostart_guard[0] = False
        elif line == "QUIT":
            Gtk.main_quit()
        return False

    def stdin_loop():
        try:
            for raw in sys.stdin:
                line = raw.strip()
                if line:
                    GLib.idle_add(apply_state, line)
        except Exception:
            pass
        GLib.idle_add(Gtk.main_quit)

    threading.Thread(target=stdin_loop, daemon=True).start()
    Gtk.main()


if __name__ == "__main__":
    main()

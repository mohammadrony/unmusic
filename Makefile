PREFIX ?= $(HOME)/.local
DESTDIR ?=
PYTHON ?= python3
VERSION := $(shell ./scripts/get-version.sh)
UNAME_S := $(shell uname -s 2>/dev/null || echo Windows)

INSTALL_DIR := $(DESTDIR)$(PREFIX)/share/unmusic
BIN_DIR := $(DESTDIR)$(PREFIX)/bin
APP_DIR := $(DESTDIR)$(PREFIX)/share/applications
ICON_DIR := $(DESTDIR)$(PREFIX)/share/icons/hicolor/512x512/apps

.PHONY: help install uninstall run deps deb rpm macos clean

help:
	@echo "UnMusic $(VERSION) ($(UNAME_S)) - Makefile targets:"
	@echo "  make install      Install UnMusic to $(PREFIX) (auto-detects Linux/macOS/Windows)"
	@echo "  make uninstall    Remove installed UnMusic files from $(PREFIX)"
	@echo "  make deps         Install required OS dependencies"
	@echo "  make run          Run UnMusic directly from this repo"
	@echo "  make deb | rpm | macos   Build platform installer in dist/"
	@echo "  make clean        Remove build artifacts in dist/"

install:
ifeq ($(UNAME_S),Linux)
	@echo "Installing UnMusic $(VERSION) for Linux to $(PREFIX)..."
	@mkdir -p "$(INSTALL_DIR)/apps/desktop-linux/icons" "$(INSTALL_DIR)/packages/engine-core" "$(BIN_DIR)" "$(APP_DIR)" "$(ICON_DIR)"
	@cp apps/desktop-linux/*.py "$(INSTALL_DIR)/apps/desktop-linux/"
	@cp apps/desktop-linux/icons/* "$(INSTALL_DIR)/apps/desktop-linux/icons/"
	@cp packages/engine-core/*.py packages/engine-core/requirements.txt "$(INSTALL_DIR)/packages/engine-core/"
	@printf '%s\n' "$(VERSION)" > "$(INSTALL_DIR)/packages/engine-core/VERSION"
	@cp apps/desktop-linux/icons/unmusic.png "$(ICON_DIR)/unmusic.png"
	@printf '#!/usr/bin/env bash\nexec /usr/bin/python3 "%s/share/unmusic/apps/desktop-linux/unmusic_app.py" "$$@"\n' "$(PREFIX)" > "$(BIN_DIR)/unmusic"
	@chmod 0755 "$(BIN_DIR)/unmusic"
	@printf '[Desktop Entry]\nName=UnMusic\nComment=Pure human voice, free from instruments\nExec=%s/bin/unmusic\nIcon=%s/share/icons/hicolor/512x512/apps/unmusic.png\nTerminal=false\nType=Application\nCategories=AudioVideo;Audio;\nStartupWMClass=app.unmusic.desktop\n' "$(PREFIX)" "$(PREFIX)" > "$(APP_DIR)/unmusic.desktop"
	@command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$(APP_DIR)" 2>/dev/null || true
	@command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -f -t "$(DESTDIR)$(PREFIX)/share/icons/hicolor" 2>/dev/null || true
	@echo "Installed! Launch UnMusic from your app menu or run: $(PREFIX)/bin/unmusic"
	@/usr/bin/python3 -c "import gi; gi.require_version('Gtk', '4.0'); gi.require_version('Adw', '1')" 2>/dev/null || \
	  echo "Note: Missing GTK4/Libadwaita bindings. Run 'make deps' first."
else ifeq ($(UNAME_S),Darwin)
	@echo "Installing UnMusic $(VERSION) for macOS..."
	@mkdir -p "$(INSTALL_DIR)/apps/desktop-cross" "$(INSTALL_DIR)/apps/desktop-linux/icons" "$(INSTALL_DIR)/packages/engine-core" "$(BIN_DIR)"
	@cp apps/desktop-cross/*.py apps/desktop-cross/requirements.txt "$(INSTALL_DIR)/apps/desktop-cross/"
	@cp apps/desktop-linux/icons/* "$(INSTALL_DIR)/apps/desktop-linux/icons/"
	@cp packages/engine-core/*.py packages/engine-core/requirements.txt "$(INSTALL_DIR)/packages/engine-core/"
	@printf '%s\n' "$(VERSION)" > "$(INSTALL_DIR)/packages/engine-core/VERSION"
	@$(PYTHON) -m pip install --quiet "PySide6>=6.10.0"
	@PY_BIN="$$(command -v $(PYTHON))"; \
	printf '#!/usr/bin/env bash\nexec "%s" "%s/share/unmusic/apps/desktop-cross/unmusic_desktop.py" "$$@"\n' "$$PY_BIN" "$(PREFIX)" > "$(BIN_DIR)/unmusic"; \
	chmod 0755 "$(BIN_DIR)/unmusic"; \
	APP_TARGET="/Applications/UnMusic.app"; \
	[ -w /Applications ] || APP_TARGET="$(HOME)/Applications/UnMusic.app"; \
	mkdir -p "$$APP_TARGET/Contents/MacOS" "$$APP_TARGET/Contents/Resources"; \
	cp "$(BIN_DIR)/unmusic" "$$APP_TARGET/Contents/MacOS/UnMusic"; \
	chmod 0755 "$$APP_TARGET/Contents/MacOS/UnMusic"; \
	cp apps/desktop-linux/icons/unmusic.png "$$APP_TARGET/Contents/Resources/unmusic.png"; \
	printf '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">\n<plist version="1.0"><dict>\n<key>CFBundleName</key><string>UnMusic</string>\n<key>CFBundleDisplayName</key><string>UnMusic</string>\n<key>CFBundleIdentifier</key><string>app.unmusic.desktop</string>\n<key>CFBundleVersion</key><string>$(VERSION)</string>\n<key>CFBundleExecutable</key><string>UnMusic</string>\n<key>CFBundlePackageType</key><string>APPL</string>\n<key>CFBundleIconFile</key><string>unmusic.png</string>\n</dict></plist>\n' > "$$APP_TARGET/Contents/Info.plist"; \
	echo "Installed to $$APP_TARGET and $(BIN_DIR)/unmusic!"; \
	echo "Next: Set System Settings -> Sound -> Output to 'BlackHole 2ch', then open UnMusic."
else
	@echo "Installing UnMusic $(VERSION) for Windows..."
	@mkdir -p "$(INSTALL_DIR)/apps/desktop-cross" "$(INSTALL_DIR)/apps/desktop-linux/icons" "$(INSTALL_DIR)/packages/engine-core" "$(BIN_DIR)"
	@cp apps/desktop-cross/*.py apps/desktop-cross/requirements.txt "$(INSTALL_DIR)/apps/desktop-cross/"
	@cp apps/desktop-linux/icons/* "$(INSTALL_DIR)/apps/desktop-linux/icons/"
	@cp packages/engine-core/*.py packages/engine-core/requirements.txt "$(INSTALL_DIR)/packages/engine-core/"
	@printf '%s\n' "$(VERSION)" > "$(INSTALL_DIR)/packages/engine-core/VERSION"
	@$(PYTHON) -m pip install --quiet "PySide6>=6.10.0"
	@printf '#!/usr/bin/env bash\nexec %s "%s/share/unmusic/apps/desktop-cross/unmusic_desktop.py" "$$@"\n' "$(PYTHON)" "$(PREFIX)" > "$(BIN_DIR)/unmusic"
	@chmod 0755 "$(BIN_DIR)/unmusic"
	@command -v powershell.exe >/dev/null 2>&1 && \
	  SCRIPT_WIN="$$(cygpath -w "$(INSTALL_DIR)/apps/desktop-cross/unmusic_desktop.py" 2>/dev/null || echo "$(INSTALL_DIR)/apps/desktop-cross/unmusic_desktop.py")"; \
	  PYW="$$(command -v pythonw.exe 2>/dev/null || command -v $(PYTHON))"; \
	  PYW_WIN="$$(cygpath -w "$$PYW" 2>/dev/null || echo "$$PYW")"; \
	  powershell.exe -NoProfile -Command '$$s=(New-Object -ComObject WScript.Shell).CreateShortcut("$$env:APPDATA\Microsoft\Windows\Start Menu\Programs\UnMusic.lnk"); $$s.TargetPath="'"$$PYW_WIN"'"; $$s.Arguments="\"'"$$SCRIPT_WIN"'\"" ; $$s.Save()' 2>/dev/null || true
	@echo "Installed! Launch UnMusic from Start Menu or run: $(BIN_DIR)/unmusic"
	@echo "Next: Make sure VB-Cable is installed (https://vb-audio.com/Cable/), reboot, set Sound Output to 'CABLE Input (VB-Audio Virtual Cable)', and open UnMusic."
endif

uninstall:
	@echo "Removing UnMusic from $(PREFIX)..."
	@rm -rf "$(INSTALL_DIR)"
	@rm -f "$(BIN_DIR)/unmusic" "$(APP_DIR)/unmusic.desktop" "$(ICON_DIR)/unmusic.png"
ifeq ($(UNAME_S),Darwin)
	@rm -rf "/Applications/UnMusic.app" "$(HOME)/Applications/UnMusic.app"
else ifneq ($(UNAME_S),Linux)
	@command -v powershell.exe >/dev/null 2>&1 && powershell.exe -NoProfile -Command 'Remove-Item -Force -ErrorAction SilentlyContinue "$$env:APPDATA\Microsoft\Windows\Start Menu\Programs\UnMusic.lnk"' 2>/dev/null || true
endif
	@command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$(APP_DIR)" 2>/dev/null || true
	@echo "UnMusic uninstalled."

deps:
ifeq ($(UNAME_S),Linux)
	@if command -v apt-get >/dev/null 2>&1; then \
	  sudo apt-get update && sudo apt-get install -y python3 python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 gir1.2-ayatanaappindicator3-0.1 pipewire-bin wireplumber curl; \
	elif command -v dnf >/dev/null 2>&1; then \
	  sudo dnf install -y python3 python3-gobject gtk4 libadwaita pipewire-utils wireplumber curl libayatana-appindicator-gtk3; \
	elif command -v pacman >/dev/null 2>&1; then \
	  sudo pacman -S --needed python python-gobject gtk4 libadwaita pipewire wireplumber curl libayatana-appindicator; \
	else \
	  echo "Install: python3, pygobject, gtk4, libadwaita, pipewire, wireplumber, curl"; exit 1; \
	fi
else ifeq ($(UNAME_S),Darwin)
	@command -v brew >/dev/null 2>&1 && brew install blackhole-2ch || echo "Install BlackHole 2ch from https://existential.audio/blackhole/"
	@$(PYTHON) -m pip install "PySide6>=6.10.0"
else
	@$(PYTHON) -m pip install "PySide6>=6.10.0"
	@if command -v winget.exe >/dev/null 2>&1; then \
	  winget.exe install --id VB-Audio.Cable --exact --accept-source-agreements --accept-package-agreements --silent || echo "Install VB-Cable from https://vb-audio.com/Cable/ (run as Administrator)."; \
	else \
	  echo "Install VB-Cable from https://vb-audio.com/Cable/ if not already installed."; \
	fi
endif

run:
ifeq ($(UNAME_S),Linux)
	@/usr/bin/python3 apps/desktop-linux/unmusic_app.py
else
	@$(PYTHON) apps/desktop-cross/unmusic_desktop.py
endif

deb:
	@./scripts/build-deb.sh

rpm:
	@./scripts/build-rpm.sh

macos:
	@./scripts/build-macos.sh

clean:
	@rm -rf dist

Name:           unmusic
Version:        1.0.1
Release:        1%{?dist}
Summary:        Pure human voice, free from instruments
License:        MIT
URL:            https://github.com/mohammadrony/unmusic
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

Requires:       python3
Requires:       python3-gobject
Requires:       gtk4
Requires:       libadwaita
Requires:       pipewire-utils
Requires:       wireplumber
Requires:       curl
Recommends:     libayatana-appindicator-gtk3

%description
Removes background music in real time from any app, leaving only the human
voice. Free, open source, and runs locally on your GPU or CPU.

%prep
%setup -q

%build
# Pure Python application; no compilation required.

%install
mkdir -p %{buildroot}/usr/share/unmusic/apps/desktop-linux/icons
mkdir -p %{buildroot}/usr/share/unmusic/packages/engine-core
mkdir -p %{buildroot}/usr/bin
mkdir -p %{buildroot}/usr/share/applications
mkdir -p %{buildroot}/usr/share/icons/hicolor/512x512/apps

cp apps/desktop-linux/*.py %{buildroot}/usr/share/unmusic/apps/desktop-linux/
cp apps/desktop-linux/icons/* %{buildroot}/usr/share/unmusic/apps/desktop-linux/icons/
cp packages/engine-core/*.py %{buildroot}/usr/share/unmusic/packages/engine-core/
cp packages/engine-core/requirements.txt %{buildroot}/usr/share/unmusic/packages/engine-core/
printf '%s\n' "%{version}" > %{buildroot}/usr/share/unmusic/packages/engine-core/VERSION
cp apps/desktop-linux/icons/unmusic.png %{buildroot}/usr/share/icons/hicolor/512x512/apps/unmusic.png

cat > %{buildroot}/usr/bin/unmusic <<'BIN'
#!/usr/bin/env bash
exec /usr/bin/python3 /usr/share/unmusic/apps/desktop-linux/unmusic_app.py "$@"
BIN
chmod 0755 %{buildroot}/usr/bin/unmusic

cat > %{buildroot}/usr/share/applications/unmusic.desktop <<'DESK'
[Desktop Entry]
Name=UnMusic
Comment=Pure human voice, free from instruments
Exec=/usr/bin/unmusic
Icon=/usr/share/icons/hicolor/512x512/apps/unmusic.png
Terminal=false
Type=Application
Categories=AudioVideo;Audio;
StartupWMClass=app.unmusic.desktop
DESK

%files
%license LICENSE
%doc README.md
/usr/bin/unmusic
/usr/share/unmusic
/usr/share/applications/unmusic.desktop
/usr/share/icons/hicolor/512x512/apps/unmusic.png

%changelog
* Fri Dec 04 2026 Mohammad Rony <mohammadronyku@gmail.com> - 1.0.1-1
- Initial Fedora Copr / EPEL RPM release of UnMusic

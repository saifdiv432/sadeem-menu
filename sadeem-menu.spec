Name:           sadeem-menu
Version:        %{?pkg_version}%{!?pkg_version:1.0.0}
Release:        1
Summary:        Sadeem Menu — Unified 2D Free-Board & Compact Group Application Menu for GNOME Shell
License:        GPL-3.0-or-later
URL:            https://github.com/saifdiv432/sadeem-menu
Source0:        %{name}-%{version}.tar.gz
BuildArch:      noarch

Requires:       gnome-shell
Requires:       glib2

%description
Sadeem Menu (sadeem-menu@sadeem.os) is a native GNOME Shell application
launcher featuring a unified 2D free board, compact foldable smart groups,
live drag-and-drop reordering, RTL-safe resizing, 10-language i18n, and
Super_L key binding.

%prep
%setup -q

%build
# Pure GJS ESM extension + GSettings schema.

%install
EXTDIR="%{buildroot}%{_datadir}/gnome-shell/extensions/sadeem-menu@sadeem.os"
install -d -m 0755 "${EXTDIR}"
for f in \
  appData.js \
  boardView.js \
  bottomStrip.js \
  contextMenu.js \
  dragManager.js \
  extension.js \
  groupModal.js \
  i18n.js \
  menuUI.js \
  metadata.json \
  resizeManager.js \
  searchEngine.js \
  sidebarView.js \
  stylesheet.css \
  tileLayout.js
do
  install -m 0644 "usr/share/gnome-shell/extensions/sadeem-menu@sadeem.os/${f}" "${EXTDIR}/${f}"
done

install -D -m 0644 usr/share/glib-2.0/schemas/org.sadeem.menu.gschema.xml \
  %{buildroot}%{_datadir}/glib-2.0/schemas/org.sadeem.menu.gschema.xml

%files
%license LICENSE
%doc README.md
%{_datadir}/gnome-shell/extensions/sadeem-menu@sadeem.os/
%{_datadir}/glib-2.0/schemas/org.sadeem.menu.gschema.xml

%changelog
* Sun Nov 29 2026 Sadeem OS <saifdiv432@users.noreply.github.com> - 1.0.0-1
- Initial standalone RPM release (v1.0.0) split from Sadeem OS

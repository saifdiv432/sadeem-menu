Name:           sadeem-menu
Version:        %{?pkg_version}%{!?pkg_version:1.2.13}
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
live drag-and-drop reordering, RTL-safe resizing, 18-language i18n, and
Super_L key binding.

%prep
%setup -q

%build
# Pure GJS ESM extension + GSettings schema.

%install
EXTDIR="%{buildroot}%{_datadir}/gnome-shell/extensions/sadeem-menu@sadeem.os"
install -d -m 0755 "${EXTDIR}/schemas"
for f in \
  appData.js \
  boardView.js \
  bottomStrip.js \
  contextMenu.js \
  dragManager.js \
  extension.js \
  groupModal.js \
  i18n.js \
  layoutViews.js \
  menuUI.js \
  metadata.json \
  motion.js \
  resizeManager.js \
  searchEngine.js \
  sidebarView.js \
  stylesheet.css \
  tileLayout.js
do
  install -m 0644 "usr/share/gnome-shell/extensions/sadeem-menu@sadeem.os/${f}" "${EXTDIR}/${f}"
done
install -m 0644 usr/share/glib-2.0/schemas/org.sadeem.menu.gschema.xml "${EXTDIR}/schemas/org.sadeem.menu.gschema.xml"
glib-compile-schemas --strict "${EXTDIR}/schemas"

install -D -m 0644 usr/share/glib-2.0/schemas/org.sadeem.menu.gschema.xml \
  %{buildroot}%{_datadir}/glib-2.0/schemas/org.sadeem.menu.gschema.xml

%files
%license LICENSE
%doc README.md
%{_datadir}/gnome-shell/extensions/sadeem-menu@sadeem.os/
%{_datadir}/glib-2.0/schemas/org.sadeem.menu.gschema.xml

%changelog
* Sun Dec 27 2026 Sadeem OS <saifdiv432@users.noreply.github.com> - 1.2.11-1
- Fix GNOME 51 BoxPointer._reposition(allocationBox) signature mismatch that corrupted externalRef with Clutter.ActorBox and shifted Grid/Compact menus off-center onto the S button in LTR/English
- Compute exact stage-to-parent origin directly inside _reposition(allocationBox) for all 5 layouts across LTR & RTL, top & bottom bars
- Rename _onMenuKeyPress to _onSadeemMenuKeyPress to prevent collision with PanelMenu.Button._onMenuKeyPress() in GNOME 51

* Fri Dec 04 2026 Sadeem OS <saifdiv432@users.noreply.github.com> - 1.1.1-1
- Sync All Apps sidebar explicit show/hide state cleanly when returning to board layout and update toggle button on first click
- Remove permanent boxes/borders around grid icons, compact cell spacing to 6-8 columns, fix fullscreen full-monitor bounds & safe bottom padding
- Populate Compact pinned apps with ordered installed core apps, GNOME favorite-apps, and most-used when empty
- Keep Sadeem Store & Sadeem Settings at top level alongside Files/Firefox and exclude/promote them out of the Sadeem smart folder

* Fri Dec 04 2026 Sadeem OS <saifdiv432@users.noreply.github.com> - 1.1.0-1
- Add 5 switchable menu layouts via menu-layout GSettings key (board, grid, classic, compact, fullscreen) in layoutViews.js with live instant switching and full search/context/RTL support
- Expand app uninstall detection in contextMenu.js to Distrobox containers, Windows (Bottles/sadeem-windows-exe-handler/X-Sadeem-Windows-App), and user-space ~/.local/share/sadeem-store/apps/ GitHub apps invoking /usr/bin/sadeem-uninstaller <desktop_path>

* Thu Dec 03 2026 Sadeem OS <saifdiv432@users.noreply.github.com> - 1.0.2-1
- Allow Shell.ActionMode.POPUP in Super overlay-key binding so pressing Super closes the open menu while keeping lockscreen/system modal blocked
- Guard Super menu toggle handler against Main.sessionMode?.isLocked and Main.screenShield?.locked

* Wed Dec 02 2026 Sadeem OS <saifdiv432@users.noreply.github.com> - 1.0.1-1
- Restrict Super overlay-key binding to NORMAL | OVERVIEW, block/unblock all overlay-key handlers, and reset _layeredPackages on disable
- Guard async .then()/.catch() and idle callbacks in menuUI.js against post-destroy access
- Support top-anchored bottom resize handle with inverted dy, restore dimensions on ResizeOverlay.cancel(), and batch resize GSettings writes
- Clear stuck St.Button :active/hover state after drag release, exclude disabled-smart-groups from board materialization/collisions, add in-flight lock to refreshSeenAppsAsync, unify GroupModal close/rename, flip topbar tooltips below, and expand I18n.isRtl() for Clutter RTL and ar/he/fa/ur
- Package and strictly compile extension schemas under ${EXTDIR}/schemas in sadeem-menu.spec

* Sun Nov 29 2026 Sadeem OS <saifdiv432@users.noreply.github.com> - 1.0.0-1
- Initial standalone RPM release (v1.0.0) split from Sadeem OS

#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Automated Test Suite for Sadeem Menu (sadeem-menu@sadeem.os) - Unified 2D Free Board & Compact Foldable Groups.
Verifies:
1. metadata.json validity and GNOME 50/51 compatibility.
2. GJS ESM syntax for all extension JS files + GNOME 51 GIRepository St/Clutter property &
   Clutter.CursorType enum validation + Step 1 input/overlay/scroll fixes.
3. GSettings schema org.sadeem.menu strict compilation & defaults
   (menu-width=1140, menu-height=680, icon-size-level=2 [64x70..98x104], etc.).
4. Complete 18-language i18n coverage across all keys referenced in code.
5. Live GJS execution of tileLayout.js (cell presets 0..4 default 78x84, compact foldable group
   slots <=capacity and >capacity with 2x2 overflow mosaic cluster, computeUnifiedBoardRects,
   placeBoardItemAt collision pushdown, hitTestUnifiedBoard, detectResizeEdge, computeSurfacePosition,
   clampContextMenuPosition, and free pixel computeMenuGeometry).
6. Live GJS execution of appData.js (default 1x1 loose core apps + non-empty 2x2 smart groups,
   merging two apps into a group, adding app to group, extracting app to free board with smart exclusion,
   resizing/moving/renaming/deleting groups, strict Games exclusion filter, user-only seen-apps) & searchEngine.js.
7. Coexistence check: ArcMenu defaults preserved & recipe.yml schema compilation intact.
"""

import json
import os
import glob
import re
import subprocess
import tempfile
import unittest

import gi

gi.require_version("Gio", "2.0")
gi.require_version("GLib", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
MENU_DIR = os.path.join(
    REPO_ROOT,
    "usr/share/gnome-shell/extensions/sadeem-menu@sadeem.os",
)
SCHEMA_FILE = os.path.join(
    REPO_ROOT,
    "usr/share/glib-2.0/schemas/org.sadeem.menu.gschema.xml",
)


def _gjs_env():
    env = os.environ.copy()
    typelib_paths = ":".join(sorted(glob.glob("/usr/lib64/mutter-*")) + ["/usr/lib64/gnome-shell"])
    env["GI_TYPELIB_PATH"] = typelib_paths + (
        ":" + env["GI_TYPELIB_PATH"] if env.get("GI_TYPELIB_PATH") else ""
    )
    env["LD_LIBRARY_PATH"] = typelib_paths + (
        ":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else ""
    )
    return env


def _run_gjs_script(script_body):
    with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
        tf.write(script_body)
        temp_path = tf.name
    try:
        return subprocess.run(
            ["gjs", "-m", temp_path],
            capture_output=True,
            text=True,
            env=_gjs_env(),
            timeout=15,
        )
    finally:
        if os.path.exists(temp_path):
            os.unlink(temp_path)


class TestSadeemMenuTileBoard(unittest.TestCase):
    def test_metadata_json_and_extension_files(self):
        meta_path = os.path.join(MENU_DIR, "metadata.json")
        self.assertTrue(os.path.isfile(meta_path))
        with open(meta_path, "r", encoding="utf-8") as f:
            meta = json.load(f)

        self.assertEqual(meta.get("uuid"), "sadeem-menu@sadeem.os")
        self.assertEqual(meta.get("settings-schema"), "org.sadeem.menu")
        self.assertIn("51", meta.get("shell-version", []))

        for fname in (
            "extension.js",
            "menuUI.js",
            "contextMenu.js",
            "groupModal.js",
            "boardView.js",
            "sidebarView.js",
            "bottomStrip.js",
            "dragManager.js",
            "resizeManager.js",
            "tileLayout.js",
            "appData.js",
            "searchEngine.js",
            "i18n.js",
            "layoutViews.js",
            "stylesheet.css",
        ):
            self.assertTrue(
                os.path.isfile(os.path.join(MENU_DIR, fname)),
                f"Missing extension file: {fname}",
            )

    def test_gjs_syntax_gnome51_properties_cursor_enums_and_input_fixes(self):
        js_files = sorted(f for f in os.listdir(MENU_DIR) if f.endswith(".js"))
        self.assertGreaterEqual(len(js_files), 6)

        env = _gjs_env()
        pure_files = {"i18n.js", "tileLayout.js", "appData.js", "searchEngine.js"}

        for f in js_files:
            path = os.path.join(MENU_DIR, f)
            res = subprocess.run(["gjs", "-m", path], capture_output=True, text=True, env=env, timeout=10)
            out = (res.stderr + "\n" + res.stdout).strip()
            self.assertNotIn("SyntaxError", out, f"GJS syntax error in {f}:\n{out}")
            if f in pure_files:
                self.assertEqual(res.returncode, 0, f"Pure module {f} failed under gjs -m:\n{out}")
            elif res.returncode != 0:
                self.assertIn(
                    "resource:///org/gnome/shell/",
                    out,
                    f"Unexpected non-shell import error in {f}:\n{out}",
                )

            with open(path, "r", encoding="utf-8") as fp:
                code = fp.read()
            self.assertNotIn("add_actor", code, f"{f} must not use deprecated add_actor")
            self.assertNotIn("remove_actor", code, f"{f} must not use deprecated remove_actor")
            self.assertNotIn("vertical:", code, f"{f} must not use removed 'vertical' on St.BoxLayout")
            self.assertNotIn("pointerWatcher.js", code, f"{f} must not import removed pointerWatcher.js")
            self.assertNotIn("ButtonMask.ONE", code)
            self.assertNotIn("homogeneous:", code, f"{f} must not pass removed 'homogeneous' constructor prop on St.BoxLayout")
            self.assertNotIn("enter-event", code, f"{f} must use notify::hover via bindTooltip instead of enter-event")
            self.assertNotIn("leave-event", code, f"{f} must use notify::hover via bindTooltip instead of leave-event")

            if f == "menuUI.js":
                self.assertLess(len(code.splitlines()), 450, "menuUI.js orchestrator must remain < 450 lines")
                self.assertIn("extends PanelMenu.Button", code)
                self.assertIn("super(0.0, I18n.t('menu_title'), false)", code)
                self.assertIn("popupMenu.js", code)
                self.assertIn("boxpointer.js", code)
                self.assertIn("PopupMenu.PopupMenuSection", code)
                self.assertIn("this._boardDirty", code)
                self.assertIn("this._sidebarDirty", code)
                self.assertIn("this._stripKey", code)
                self.assertIn("markInstalledChanged()", code)
                self.assertIn("refreshStripOnly()", code)
                self.assertIn("BoxPointer.PopupAnimation.NONE", code)
                self.assertIn("rec.shellApp.activate()", code)
                self.assertIn("global.get_current_time()", code)
                self.assertIn("launchUninstaller", code)
                self.assertIn("bindTooltip", code)
                self.assertIn("_menuRootStack.set_child_above_sibling(this._contextMenu, null)", code)
                self.assertIn("refreshSeenAppsAsync().then(() => { if (this._destroyed || !this.menu) return; this.refreshStripOnly(); })", code)
                self.assertIn("DragManager", code)
                self.assertIn("ResizeOverlay", code)
                self.assertIn("this._resizeOverlay.syncBounds(geom.totalWidth, geom.totalHeight)", code)
                self.assertIn("this._boardView?.beginResizeAnchor()", code)
                self.assertIn("this._boardView?.syncResizeAnchor()", code)
                self.assertIn("this._boardView?.endResizeAnchor()", code)
                self.assertIn("onResizeMotion:", code)
                self.assertIn("onResizeCancelled:", code)
                m_committed = re.search(r"onResizeCommitted:\s*\(\)\s*=>\s*\{([^}]*)\}", code)
                self.assertIsNotNone(m_committed, "onResizeCommitted callback missing in menuUI.js")
                self.assertLess(
                    m_committed.group(1).find("endResizeAnchor()"),
                    m_committed.group(1).find("this.renderCurrentView()"),
                    "onResizeCommitted must call endResizeAnchor() before renderCurrentView()",
                )
                self.assertIn("pinLooseApp(id, null, null", code)
                self.assertIn("changed::menu-opacity", code)
                self.assertIn("_syncSurfaceOpacity()", code)
                self.assertIn("mostCount, recentCount", code)
                self.assertIn("most-used-count", code)
                self.assertIn("recently-installed-count", code)
                self.assertIn("k === 'auto-categorize'", code)
                self.assertIn("disabled-smart-groups", code)
                self.assertIn("_syncRestoredSmartGroups", code)
                self.assertNotIn("this.menu.actor.opacity", code, "Opacity must apply to background alpha only, not actor.opacity")
                self.assertNotIn("this._menuRootStack.opacity", code, "Opacity must apply to background alpha only, not actor.opacity")
                m_opacity = re.search(r"_syncSurfaceOpacity\(\)\s*\{([\s\S]*?)\n    \}", code)
                self.assertIsNotNone(m_opacity, "_syncSurfaceOpacity missing in menuUI.js")
                self.assertIn("background-color: rgba(", m_opacity.group(1))
                self.assertIn("this.menu?.box", m_opacity.group(1))
                self.assertIn("55, 100", m_opacity.group(1))
                m_theme = re.search(r"_syncTheme\(\)\s*\{([\s\S]*?)\n    \}", code)
                self.assertIsNotNone(m_theme)
                self.assertIn("this._syncSurfaceOpacity()", m_theme.group(1))
                self.assertNotIn("_menuRootStack.style =", code, "menuUI must resize via set_size(), not inline .style")
                for forbidden in (
                    "Main.pushModal",
                    "Main.popModal",
                    "set_cursor_type",
                    "DirectStageDragController",
                    "_stageHost",
                    "captured-event",
                    "pointerWatcher",
                ):
                    self.assertNotIn(forbidden, code, f"Phase A/B menuUI.js must not contain {forbidden}")

            if f == "dragManager.js":
                self.assertNotIn("Main.pushModal", code)
                self.assertIn("DRAG_THRESHOLD_PX = 8", code)
                self.assertIn("transform_stage_point", code)
                self.assertIn("hitTestUnifiedBoard", code)
                self.assertIn("visualActor", code)
                self.assertIn("const boundsActor = ctx.boardScroll || ctx.boardView", code)
                self.assertIn("beginDragSession?.()", code)
                self.assertIn("endDragSession?.()", code)
                self.assertIn("setDragPreviewExtent?.(res.previewRect", code)
                self.assertIn("this._makeDropKey(res)", code)
                self.assertIn("if (nextKey === this._lastDropKey)", code)
                self.assertIn("this._clearDropVisuals(false)", code)
                m_bp = re.search(r"actor\.connect\('button-press-event',\s*\([^\)]*\)\s*=>\s*\{([\s\S]*?)\}\);", code)
                self.assertIsNotNone(m_bp)
                self.assertNotIn("EVENT_STOP", m_bp.group(1), "dragManager button-press-event must never return EVENT_STOP")
                self.assertIn("return Clutter.EVENT_PROPAGATE", m_bp.group(1))

            if f == "resizeManager.js":
                self.assertNotIn("Main.pushModal", code)
                self.assertNotIn("global.stage", code)
                self.assertNotIn("global.display", code)
                self.assertNotIn("_menuActor.set_cursor_type", code)
                self.assertNotIn("_rootStack.set_cursor_type", code)
                self.assertNotIn("BinLayout", code, "resizeManager.js must use Clutter.FixedLayout, not BinLayout")
                self.assertIn("Clutter.FixedLayout", code)
                self.assertIn("computeResizeHandleBounds", code)
                self.assertIn("syncBounds(width, height)", code)
                self.assertIn("this._topHandle.set_cursor_type(Clutter.CursorType.N_RESIZE)", code)
                self.assertIn("this._sideHandle.set_cursor_type(sideCursor)", code)
                self.assertIn("this._cornerHandle.set_cursor_type(cornerCursor)", code)
                self.assertIn("this._settings.set_int('menu-width', finalW)", code)
                self.assertIn("this._settings.set_int('menu-height', finalH)", code)
                self.assertIn("onResizeMotion", code)
                self.assertIn("onResizeCancelled", code)
                self.assertNotIn("this._onResizeMotion =", code, "this._onResizeMotion must not shadow ResizeOverlay._onResizeMotion(ev)")
                self.assertIn("this._onResizeMotionCb = onResizeMotion || null;", code)
                m_motion = re.search(r"_onResizeMotion\(ev\)\s*\{([\s\S]*?)\n    \}", code)
                self.assertIsNotNone(m_motion, "_onResizeMotion missing in resizeManager.js")
                self.assertNotIn(".style =", m_motion.group(1), "resize MOTION must never mutate .style")
                self.assertIn("this._rootStack.set_size(activeW, activeH)", m_motion.group(1))
                self.assertIn("this.syncBounds(activeW, activeH)", m_motion.group(1))
                self.assertIn("this._onResizeMotionCb?.(activeW, activeH)", m_motion.group(1))
                m_cancel = re.search(r"cancel\(\)\s*\{([\s\S]*?)\n    \}", code)
                self.assertIsNotNone(m_cancel, "cancel() missing in resizeManager.js")
                self.assertIn("this._onResizeCancelled?.()", m_cancel.group(1))
                m_cap = re.search(r"_onCapturedEvent\(ev\)\s*\{([\s\S]*?)\n    \}", code)
                self.assertIsNotNone(m_cap)
                self.assertNotIn(".style =", m_cap.group(1), "resize captured-event must never mutate .style")
                self.assertIn("this._onResizeMotion(ev)", m_cap.group(1))

            if f == "contextMenu.js":
                self.assertIn("ctx_uninstall", code)
                self.assertIn("ctx_new_window", code)
                self.assertIn("sadeem-uninstaller", code)
                self.assertIn("CORE_CRITICAL_EXCLUSIONS", code)
                self.assertIn("sadeem-context-size-grid", code)
                self.assertIn("options.slice(i, i + 2)", code)
                self.assertIn("row.layout_manager.homogeneous = true", code)
                self.assertIn("Pango.EllipsizeMode.END", code)
                self.assertIn("GLib.idle_add", code)
                self.assertNotIn("captured-event", code, "contextMenu.js must not use captured-event")
                self.assertIn("this.set_child_above_sibling(this._menuBox, this._dismissBackdrop)", code)
                self.assertIn("transform_stage_point(", code)
                self.assertNotIn("this._menuBox.connect('button-press-event'", code, "contextMenu._menuBox must never intercept button-press-event")
                self.assertIn("_cleanupIdleId", code)
                self.assertGreaterEqual(code.count("button_mask: St.ButtonMask.PRIMARY"), 3)
                self.assertGreaterEqual(code.count("track_hover: true"), 3)
                self.assertNotIn("_menuBox.set_size(", code, "contextMenu.js must never call fixed set_size() on _menuBox")

            if f == "bottomStrip.js":
                self.assertIn("notify::hover", code)
                self.assertIn("button-press-event", code)
                self.assertIn("mostLimit", code)
                self.assertIn("recentLimit", code)
                self.assertIn("apps.slice(0, limit)", code)
                self.assertIn("1, 4", code)
                self.assertNotIn("apps.slice(0, 3)", code, "bottomStrip.js must respect dynamic maxCount instead of slicing to 3")

            if f == "groupModal.js":
                self.assertIn("Math.ceil(apps.length / cols)", code)
                self.assertIn("Math.max(185, contentH)", code)
                self.assertNotIn("Math.min(400, Math.max(240, containerH - 48))", code)
                self.assertNotIn("this._card.connect('button-press-event'", code, "groupModal._card must never intercept button-press-event")
                self.assertIn("attachDraggable(tile, 'group-modal-app'", code, "groupModal app tiles allow drag-out while open")
                self.assertIn("_cleanupIdleId", code)

            if f == "boardView.js":
                self.assertIn("export function computeRtlAnchoredScrollValue", code)
                self.assertIn("beginResizeAnchor()", code)
                self.assertIn("syncResizeAnchor()", code)
                self.assertIn("endResizeAnchor()", code)
                self.assertIn("notify::page-size", code)
                self.assertIn("notify::upper", code)
                self.assertIn("notify::allocation", code)
                self.assertIn("_scrollAllocSigId", code)
                self.assertIn("_disconnectHAdjSignals()", code)
                self.assertIn("boardScroll.hadjustment || viewport.hadjustment", code)
                self.assertIn("orientation: Clutter.Orientation.HORIZONTAL", code)
                self.assertIn("boardScroll.set_text_direction(Clutter.TextDirection.LTR)", code)
                self.assertIn("viewport.set_text_direction(Clutter.TextDirection.LTR)", code)
                self.assertIn("boardCanvas.set_text_direction(textDir)", code)
                self.assertNotIn("text_direction:", code, "boardView.js must call .set_text_direction(), not pass text_direction in constructors")
                self.assertIn("leftSpacer.set_width(0)", code)
                self.assertIn("syncRestBoardHeight()", code)
                self.assertIn("beginDragSession()", code)
                self.assertIn("endDragSession()", code)
                self.assertIn("setDragPreviewExtent(", code)
                self.assertIn("Math.max(floorH, neededH)", code)
                self.assertIn("computeBoardRestHeight", code)
                self.assertIn("computeDragExpandedBoardHeight", code)
                self.assertNotIn("height: ${packed.totalHeight}px;", code, "boardCanvas inline style must not lock height below expanded drop area")
                self.assertIn("x_align: Clutter.ActorAlign.FILL", code)
                self.assertIn("x_align: Clutter.ActorAlign.START", code)
                self.assertIn("y_align: Clutter.ActorAlign.START", code)
                self.assertIn("leftSpacer", code)
                m_home = re.search(r"renderHome\([^\)]*\)\s*\{([\s\S]*?)\n    \}", code)
                self.assertIsNotNone(m_home, "renderHome missing in boardView.js")
                self.assertNotIn("Clutter.ActorAlign.END", m_home.group(1), "renderHome must never rely on ActorAlign.END on RTL boardCanvas")
                self.assertLess(
                    m_home.group(1).find("viewport.add_child(leftSpacer)"),
                    m_home.group(1).find("viewport.add_child(boardCanvas)"),
                    "leftSpacer must precede boardCanvas in RTL viewport",
                )
                self.assertIn("hscrollbar_policy: St.PolicyType.AUTOMATIC", code)
                self.assertIn("vscrollbar_policy: St.PolicyType.AUTOMATIC", code)
                self.assertIn("getLooseAppIconSize", code)
                self.assertIn("getCompactGroupIconSize", code)
                self.assertIn("bindTooltip", code)
                self.assertIn(".length > 18", code)
                m_slot = re.search(r"_createGroupSlotButton\([^\)]*\)\s*\{([\s\S]*?)\n    \}", code)
                self.assertIsNotNone(m_slot, "_createGroupSlotButton missing in boardView.js")
                self.assertIn("attachDraggable(slotBtn, 'board-group', groupDragPayload", m_slot.group(1))
                self.assertNotIn("'board-app'", m_slot.group(1), "Group slot buttons must drag whole group, not individual app")
                self.assertIn("onLaunchApp?.(rec, false)", m_slot.group(1))
                self.assertIn("onGroupAppContext?.(group, rec", m_slot.group(1))
                m_over = re.search(r"_createOverflowSlotButton\([^\)]*\)\s*\{([\s\S]*?)\n    \}", code)
                self.assertIsNotNone(m_over)
                self.assertIn("attachDraggable(btn, 'board-group', groupDragPayload", m_over.group(1))
                m_card = re.search(r"_createGroupCard\([^\)]*\)\s*\{([\s\S]*?)\n    \}", code)
                self.assertIsNotNone(m_card, "_createGroupCard missing in boardView.js")
                self.assertIn("new St.BoxLayout(", m_card.group(1))
                self.assertIn("sadeem-group-title-btn", m_card.group(1))
                self.assertIn("sadeem-group-action-btn", m_card.group(1))
                self.assertIn("sadeem-group-empty-slot-btn", m_card.group(1))
                m_card_press = re.search(r"card\.connect\('button-press-event',\s*\([^\)]*\)\s*=>\s*\{([\s\S]*?)\}\);", m_card.group(1))
                self.assertIsNotNone(m_card_press, "card.connect('button-press-event') missing")
                self.assertNotIn("BUTTON_PRIMARY", m_card_press.group(1), "card parent must never intercept BUTTON_PRIMARY")

            if "get_scroll_delta" in code:
                self.assertIn("Clutter.ScrollDirection.SMOOTH", code, f"{f} must guard get_scroll_delta behind SMOOTH")

        css_path = os.path.join(MENU_DIR, "stylesheet.css")
        with open(css_path, "r", encoding="utf-8") as cf:
            css = cf.read()
        self.assertIn(".sadeem-popup-menu", css)
        self.assertIn("border-radius: 20px;", css)
        self.assertIn("background-color: transparent;", css)
        self.assertIn(".sadeem-tile-btn", css)
        self.assertIn(".sadeem-group-card", css)
        m_slot_css = re.search(r"\.sadeem-group-slot-app\s*\{([^\}]*)\}", css)
        self.assertIsNotNone(m_slot_css)
        self.assertIn("background-color: transparent;", m_slot_css.group(1))
        m_empty_css = re.search(r"\.sadeem-group-empty-slot-btn,\s*\.sadeem-group-empty-slot-btn:hover,\s*\.sadeem-group-empty-slot-btn:focus,\s*\.sadeem-group-empty-slot-btn:active\s*\{([^\}]*)\}", css)
        self.assertIsNotNone(m_empty_css, "Explicit transparent hover/focus/active rule missing for .sadeem-group-empty-slot-btn")
        self.assertIn("background-color: transparent;", m_empty_css.group(1))
        self.assertIn("border: none;", m_empty_css.group(1))
        self.assertIn("box-shadow: none;", m_empty_css.group(1))
        self.assertIn("outline: none;", m_empty_css.group(1))
        m_chip_css = re.search(r"\.sadeem-context-size-chip\s*\{([^\}]*)\}", css)
        self.assertIsNotNone(m_chip_css)
        self.assertIn("min-width: 0px;", m_chip_css.group(1))
        self.assertIn(".sadeem-group-overflow-slot", css)
        self.assertIn(".sadeem-group-modal", css)
        self.assertIn(".sadeem-group-modal-backdrop", css)
        self.assertIn(".sadeem-menu-main-body-no-sidebar", css)
        self.assertIn(".sadeem-context-item-danger", css)
        self.assertIn("min-width: 240px;", css)
        self.assertIn("width: 138px;", css)
        self.assertIn("min-height: 0px;", css)
        self.assertIn(".sadeem-drop-preview-slot", css)
        self.assertIn(".sadeem-tile-drop-folder", css)
        self.assertIn(".sadeem-resize-handle-top", css)
        self.assertIn(".sadeem-resize-handle-side", css)
        self.assertIn(".sadeem-resize-handle-corner", css)
        self.assertNotIn("max-width: none", css)

        gi.require_version("GIRepository", "3.0")
        from gi.repository import GIRepository

        repo = GIRepository.Repository.new()
        mutter_dirs = sorted(glob.glob("/usr/lib64/mutter-*"))
        for md in mutter_dirs:
            repo.prepend_search_path(md)
        repo.prepend_search_path("/usr/lib64/gnome-shell")
        st_typelibs = sorted(glob.glob("/usr/lib64/gnome-shell/St-*.typelib"))
        cl_typelibs = sorted(glob.glob("/usr/lib64/mutter-*/Clutter-*.typelib"))
        st_ver = os.path.basename(st_typelibs[-1]).split("-", 1)[1].rsplit(".", 1)[0] if st_typelibs else "51"
        cl_ver = os.path.basename(cl_typelibs[-1]).split("-", 1)[1].rsplit(".", 1)[0] if cl_typelibs else "51"
        repo.require("St", st_ver, 0)
        repo.require("Clutter", cl_ver, 0)

        def get_props(ns, cls_name):
            curr = repo.find_by_name(ns, cls_name)
            if not curr:
                return None
            props = set()
            while curr:
                for i in range(curr.get_n_properties()):
                    name = curr.get_property(i).get_name()
                    props.add(name)
                    props.add(name.replace("-", "_"))
                    parts = name.split("-")
                    props.add(parts[0] + "".join(x.capitalize() for x in parts[1:]))
                curr = curr.get_parent() if hasattr(curr, "get_parent") else None
            return props

        cursor_enum = repo.find_by_name("Clutter", "CursorType")
        self.assertIsNotNone(cursor_enum, "Clutter.CursorType enum missing in Clutter-51")
        valid_cursors = {
            cursor_enum.get_value(i).get_name().upper()
            for i in range(cursor_enum.get_n_values())
        }

        def strip_strings_and_comments(src):
            out, i, n = [], 0, len(src)
            while i < n:
                if src[i : i + 2] == "//":
                    end = src.find("\n", i)
                    i = n if end == -1 else end
                elif src[i : i + 2] == "/*":
                    end = src.find("*/", i + 2)
                    i = n if end == -1 else end + 2
                elif src[i] in ('"', "'", "`"):
                    q = src[i]
                    i += 1
                    while i < n:
                        if src[i] == "\\":
                            i += 2
                        elif src[i] == q:
                            i += 1
                            break
                        else:
                            i += 1
                    out.append('""')
                else:
                    out.append(src[i])
                    i += 1
            return "".join(out)

        pattern = re.compile(r"new\s+(St|Clutter)\.([A-Za-z0-9_]+)\s*\(\s*\{([^}]*)\}\s*\)")
        cursor_pattern = re.compile(r"Clutter\.CursorType\.([A-Z0-9_]+)")
        invalid = []
        invalid_cursors = []
        for f in js_files:
            with open(os.path.join(MENU_DIR, f), "r", encoding="utf-8") as fp:
                clean = strip_strings_and_comments(fp.read())
            self.assertNotIn("makeDraggable", clean, f"{f} must not call DND.makeDraggable")
            self.assertNotIn("GridLayout", clean, f"{f} must not use GridLayout in code")
            for ns, cls_name, block in pattern.findall(clean):
                valid = get_props(ns, cls_name)
                self.assertIsNotNone(valid, f"Unknown class {ns}.{cls_name} in {f}")
                for k in re.findall(r"([a-zA-Z0-9_\-]+)\s*:", block):
                    if k not in valid:
                        invalid.append(f"{f}: new {ns}.{cls_name}({{ {k}: ... }})")
            for c_name in cursor_pattern.findall(clean):
                if c_name not in valid_cursors:
                    invalid_cursors.append(f"{f}: Clutter.CursorType.{c_name}")

        self.assertEqual(invalid, [], f"Invalid GNOME 51 properties detected: {invalid}")
        self.assertEqual(invalid_cursors, [], f"Invalid Clutter.CursorType enums: {invalid_cursors}")

    def test_gsettings_schema_strict_compile_and_defaults(self):
        self.assertTrue(os.path.isfile(SCHEMA_FILE))
        with tempfile.TemporaryDirectory() as tmpdir:
            dest_xml = os.path.join(tmpdir, os.path.basename(SCHEMA_FILE))
            with open(SCHEMA_FILE, "rb") as src, open(dest_xml, "wb") as dst:
                dst.write(src.read())

            dry = subprocess.run(
                ["glib-compile-schemas", "--strict", "--dry-run", tmpdir],
                capture_output=True,
                text=True,
            )
            self.assertEqual(dry.returncode, 0, f"Schema validation failed:\n{dry.stderr}")

            comp = subprocess.run(
                ["glib-compile-schemas", "--strict", tmpdir],
                capture_output=True,
                text=True,
            )
            self.assertEqual(comp.returncode, 0, f"Schema compile failed:\n{comp.stderr}")

            source = Gio.SettingsSchemaSource.new_from_directory(tmpdir, None, False)
            schema = source.lookup("org.sadeem.menu", False)
            self.assertIsNotNone(schema)
            backend = Gio.memory_settings_backend_new()
            settings = Gio.Settings.new_full(schema, backend, None)

            self.assertEqual(settings.get_int("tile-columns"), 3)
            self.assertEqual(settings.get_string("menu-layout"), "board")
            for mode in ("board", "grid", "classic", "compact", "fullscreen"):
                self.assertTrue(settings.set_string("menu-layout", mode))
                self.assertEqual(settings.get_string("menu-layout"), mode)
            self.assertEqual(settings.get_int("menu-width"), 1140)
            self.assertEqual(settings.get_int("menu-height"), 680)
            self.assertEqual(settings.get_int("icon-size-level"), 2)
            self.assertEqual(settings.get_int("menu-opacity"), 96)
            self.assertTrue(settings.get_boolean("show-all-apps-sidebar"))
            self.assertTrue(settings.get_boolean("show-most-used"))
            self.assertEqual(settings.get_int("most-used-count"), 3)
            self.assertTrue(settings.get_boolean("show-recently-installed"))
            self.assertEqual(settings.get_int("recently-installed-count"), 3)
            self.assertEqual(settings.get_int("bottom-section-count"), 3)
            self.assertTrue(settings.get_boolean("auto-categorize"))
            self.assertEqual(settings.get_strv("disabled-smart-groups"), [])
            self.assertFalse(settings.get_boolean("show-power-buttons"))
            self.assertTrue(settings.get_boolean("bind-super-key"))
            self.assertEqual(settings.get_string("layout-config"), "{}")

            self.assertTrue(settings.set_strv("disabled-smart-groups", ["games"]))
            self.assertEqual(settings.get_strv("disabled-smart-groups"), ["games"])

            self.assertTrue(settings.set_int("menu-width", 440))
            self.assertTrue(settings.set_int("menu-width", 1800))
            self.assertTrue(settings.set_int("menu-height", 380))
            self.assertTrue(settings.set_int("menu-height", 1020))
            self.assertTrue(settings.set_int("menu-opacity", 10))
            self.assertTrue(settings.set_int("menu-opacity", 100))
            self.assertTrue(settings.set_int("most-used-count", 1))
            self.assertTrue(settings.set_int("most-used-count", 4))
            self.assertTrue(settings.set_int("recently-installed-count", 1))
            self.assertTrue(settings.set_int("recently-installed-count", 4))

    def test_i18n_eighteen_languages_and_used_keys(self):
        used_keys = set()
        for f in os.listdir(MENU_DIR):
            if not f.endswith(".js"):
                continue
            with open(os.path.join(MENU_DIR, f), "r", encoding="utf-8") as fp:
                used_keys.update(re.findall(r"I18n\.t\(\s*['\"]([a-zA-Z0-9_]+)['\"]", fp.read()))
        required_new = {
            "group_size_2x2",
            "group_size_3x2",
            "group_size_3x3",
            "group_size_4x3",
            "ctx_open_group",
            "ctx_new_window",
            "ctx_uninstall",
            "ctx_extract_to_board",
            "ctx_remove_from_board",
            "ctx_remove_from_group",
            "default_user",
        }
        self.assertTrue(required_new.issubset(used_keys), f"Missing code usage of keys: {required_new - used_keys}")

        used_keys_json = json.dumps(sorted(used_keys))
        i18n_uri = f"file://{os.path.join(MENU_DIR, 'i18n.js')}"
        script = f"""
        import * as I18n from '{i18n_uri}';
        const expectedLangs = [
            'en', 'ar', 'fr', 'es', 'de', 'tr', 'ru', 'pt', 'it', 'zh',
            'hi', 'ur', 'ms', 'id', 'fa', 'ps', 'uz', 'tk',
        ];
        if (I18n.SUPPORTED_LANGUAGES.length !== 18)
            throw new Error('Expected 18 supported languages, got ' + I18n.SUPPORTED_LANGUAGES.length);
        for (const lang of expectedLangs) {{
            if (!I18n.SUPPORTED_LANGUAGES.includes(lang) || !I18n.STRINGS[lang])
                throw new Error('Missing lang: ' + lang);
        }}
        const enKeys = Object.keys(I18n.STRINGS.en).sort();
        const usedKeys = {used_keys_json};
        for (const uk of usedKeys) {{
            if (!enKeys.includes(uk))
                throw new Error('Used key missing from en: ' + uk);
        }}
        for (const lang of expectedLangs) {{
            const langKeys = Object.keys(I18n.STRINGS[lang]).sort();
            if (JSON.stringify(langKeys) !== JSON.stringify(enKeys))
                throw new Error(`Key parity mismatch in ${{lang}}`);
            for (const key of enKeys) {{
                const val = I18n.STRINGS[lang]?.[key];
                if (!val || typeof val !== 'string' || !val.trim())
                    throw new Error(`Missing translation key ${{key}} in ${{lang}}`);
            }}
            const delMsg = I18n.t('confirm_delete_group', {{ name: 'TestGrp' }}, lang);
            if (!delMsg.includes('TestGrp'))
                throw new Error(`Missing {{name}} placeholder in confirm_delete_group for ${{lang}}: ${{delMsg}}`);
        }}
        for (const rtl of ['ar', 'ur', 'fa', 'ps', 'he', 'prs', 'fa_AF', 'ps_AF.UTF-8', 'ur_PK']) {{
            if (!I18n.isRtl(rtl))
                throw new Error('Expected isRtl=true for ' + rtl);
        }}
        for (const ltr of ['en', 'fr', 'es', 'de', 'tr', 'ru', 'pt', 'it', 'zh', 'hi', 'ms', 'id', 'uz', 'tk']) {{
            if (I18n.isRtl(ltr))
                throw new Error('Expected isRtl=false for ' + ltr);
        }}
        if (I18n.t('menu_title', {{}}, 'prs') !== I18n.STRINGS.fa.menu_title)
            throw new Error('prs must map to fa');
        if (I18n.t('menu_title', {{}}, 'fa_AF') !== I18n.STRINGS.fa.menu_title)
            throw new Error('fa_AF must map to fa');
        print('I18N_ALL_EIGHTEEN_OK:' + enKeys.length);
        """
        res = _run_gjs_script(script)
        self.assertEqual(res.returncode, 0, f"GJS i18n check failed:\n{res.stderr}\n{res.stdout}")
        self.assertIn("I18N_ALL_EIGHTEEN_OK:", res.stdout)

        # Verify environment locale resolution & RTL detection for all 4 RTL languages + prs/fa_AF + fallback
        env_cases = [
            ({"LC_ALL": "prs_AF.UTF-8"}, "fa", True),
            ({"LC_ALL": "fa_AF.UTF-8"}, "fa", True),
            ({"LC_ALL": "ps_AF.UTF-8"}, "ps", True),
            ({"LC_ALL": "ur_PK.UTF-8"}, "ur", True),
            ({"LC_ALL": "ar_EG.UTF-8"}, "ar", True),
            ({"LC_MESSAGES": "uz_UZ@latin"}, "uz", False),
            ({"LANGUAGE": "ja:prs:en", "LANG": "en_US.UTF-8"}, "fa", True),
            ({"LANG": "tk_TM.UTF-8"}, "tk", False),
            ({"LC_ALL": "hi_IN.UTF-8"}, "hi", False),
            ({"LC_ALL": "ms_MY.UTF-8"}, "ms", False),
            ({"LC_ALL": "id_ID.UTF-8"}, "id", False),
            ({"LC_ALL": "xx_ZZ.UTF-8"}, "en", False),
            ({"LC_ALL": "C"}, "en", False),
        ]
        probe = f"""
        import * as I18n from '{i18n_uri}';
        print(JSON.stringify({{ lang: I18n.getCurrentLang(), rtl: I18n.isRtl(), title: I18n.t('menu_title') }}));
        """
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as tf:
            tf.write(probe)
            ppath = tf.name
        try:
            for overrides, exp_lang, exp_rtl in env_cases:
                env = _gjs_env()
                for k in ("LC_ALL", "LC_MESSAGES", "LANGUAGE", "LANG"):
                    env.pop(k, None)
                env.update(overrides)
                r = subprocess.run(["gjs", "-m", ppath], capture_output=True, text=True, env=env, timeout=10)
                self.assertEqual(r.returncode, 0, f"Env case {overrides} failed: {r.stderr}")
                out = json.loads(r.stdout.strip().splitlines()[-1])
                self.assertEqual(out["lang"], exp_lang, f"Env {overrides} got {out}")
                self.assertEqual(out["rtl"], exp_rtl, f"Env {overrides} RTL mismatch: {out}")
                self.assertTrue(bool(out["title"].strip()))
        finally:
            if os.path.exists(ppath):
                os.unlink(ppath)

    def test_unified_2d_board_geometry_slots_and_hit_testing_in_gjs(self):
        script = f"""
        import * as TileLayout from 'file://{os.path.join(MENU_DIR, "tileLayout.js")}';

        // 1. Cell presets 0..4 and default 72x82px (distinct loose vs compact hierarchy)
        const cDef = TileLayout.getCellDimensions(2);
        if (cDef.w !== 72 || cDef.h !== 82 || TileLayout.CELL_GAP !== 10)
            throw new Error('Default level 2 cell mismatch: ' + JSON.stringify(cDef));
        if (TileLayout.getCellDimensions(0).w !== 58 || TileLayout.getCellDimensions(4).w !== 90)
            throw new Error('Cell preset bounds mismatch');
        if (TileLayout.getLooseAppIconSize(72) !== 46)
            throw new Error('Loose app icon size mismatch');
        const gIcon = TileLayout.getCompactGroupIconSize(67, 63);
        if (gIcon < 30 || gIcon > 34)
            throw new Error('Compact group icon size out of 30..34 range: ' + gIcon);

        const dLoose = TileLayout.getBoardItemDimensions('app', '1x1', 72, 82, 10);
        const d2x2 = TileLayout.getBoardItemDimensions('group', '2x2', 72, 82, 10);
        const d3x3 = TileLayout.getBoardItemDimensions('group', '3x3', 72, 82, 10);
        const d4x3 = TileLayout.getBoardItemDimensions('group', '4x3', 72, 82, 10);
        if (dLoose.width !== 72 || dLoose.height !== 82 ||
            d2x2.width !== 154 || d2x2.height !== 174 ||
            d3x3.width !== 236 || d3x3.height !== 266 ||
            d4x3.width !== 318 || d4x3.height !== 266)
            throw new Error('Board item dimension mismatch');

        // 2. computeCompactGroupSlots <= capacity vs > capacity (2x2 capacity=4)
        const apps4 = [{{ id: 'a1' }}, {{ id: 'a2' }}, {{ id: 'a3' }}, {{ id: 'a4' }}];
        const sUnder = TileLayout.computeCompactGroupSlots(apps4, '2x2');
        if (sUnder.capacity !== 4 || sUnder.hasOverflowCluster || sUnder.directApps.length !== 4 || sUnder.overflowApps.length !== 0)
            throw new Error('<=capacity slots mismatch: ' + JSON.stringify(sUnder));

        const apps7 = [{{ id: 'a1' }}, {{ id: 'a2' }}, {{ id: 'a3' }}, {{ id: 'a4' }}, {{ id: 'a5' }}, {{ id: 'a6' }}, {{ id: 'a7' }}];
        const sOver = TileLayout.computeCompactGroupSlots(apps7, '2x2');
        if (!sOver.hasOverflowCluster || sOver.directApps.length !== 3 || sOver.overflowCount !== 4 || sOver.clusterApps.length !== 4)
            throw new Error('>capacity slots mismatch: ' + JSON.stringify(sOver));

        const apps10 = [...apps7, {{ id: 'a8' }}, {{ id: 'a9' }}, {{ id: 'a10' }}];
        const s3x3 = TileLayout.computeCompactGroupSlots(apps10, '3x3');
        if (!s3x3.hasOverflowCluster || s3x3.directApps.length !== 8 || s3x3.overflowCount !== 2)
            throw new Error('3x3 overflow slots mismatch: ' + JSON.stringify(s3x3));

        // 3. computeUnifiedBoardRects + placeBoardItemAt free 2D moves with downward push
        const initialItems = [
            {{ type: 'app', id: 'app1', col: 0, row: 0 }},
            {{ type: 'app', id: 'app2', col: 1, row: 0 }},
            {{ type: 'group', id: 'games', cardSize: '2x2', col: 0, row: 1, apps: [] }},
            {{ type: 'group', id: 'office', cardSize: '2x2', col: 2, row: 1, apps: [] }},
        ];
        const packedRtl = TileLayout.computeUnifiedBoardRects(initialItems, 78, 84, 10, 10, true);
        const app1Rtl = packedRtl.rects.find(r => r.item.id === 'app1');
        if (app1Rtl.width !== 78 || app1Rtl.height !== 84 || app1Rtl.x !== (packedRtl.totalWidth - 78))
            throw new Error('RTL col 0 loose app position wrong: ' + JSON.stringify(app1Rtl));

        const movedItems = TileLayout.placeBoardItemAt(initialItems, 'app:app1', 0, 1, 10);
        const movedApp1 = movedItems.find(it => it.id === 'app1');
        const pushedGames = movedItems.find(it => it.id === 'games');
        const untouchedOffice = movedItems.find(it => it.id === 'office');
        if (movedApp1.col !== 0 || movedApp1.row !== 1 || pushedGames.row < 2 || untouchedOffice.col !== 2 || untouchedOffice.row !== 1)
            throw new Error('placeBoardItemAt must push only colliding items downward: ' + JSON.stringify(movedItems));

        // Ensure expanding horizontally beyond column 9 grows totalCols without overlap
        const grown = TileLayout.placeBoardItemAt(initialItems, 'group:games', 10, 0, 10);
        const packedGrown = TileLayout.computeUnifiedBoardRects(grown, 78, 84, 10, 10, false);
        if (packedGrown.totalCols < 12)
            throw new Error('Unified board must expand horizontally when placing beyond minCols: ' + packedGrown.totalCols);

        // 4. hitTestUnifiedBoard: merge apps, add to group, place empty 2D cell
        const packedLtr = TileLayout.computeUnifiedBoardRects(initialItems, 78, 84, 10, 10, false);
        const hitMerge = TileLayout.hitTestUnifiedBoard({{
            localX: 127,
            localY: 42,
            boardCols: packedLtr.totalCols,
            totalWidth: packedLtr.totalWidth,
            cellW: 78,
            cellH: 84,
            gap: 10,
            itemRects: packedLtr.rects,
            dragKind: 'board-app',
            dragPayload: {{ itemType: 'app', itemId: 'app1' }},
            isRtl: false,
        }});
        if (!hitMerge || hitMerge.action !== 'merge-apps-into-group' || hitMerge.targetAppId !== 'app2')
            throw new Error('hitTestUnifiedBoard failed center merge detection: ' + JSON.stringify(hitMerge));

        const hitAddGrp = TileLayout.hitTestUnifiedBoard({{
            localX: 40,
            localY: 140,
            boardCols: packedLtr.totalCols,
            totalWidth: packedLtr.totalWidth,
            cellW: 78,
            cellH: 84,
            gap: 10,
            itemRects: packedLtr.rects,
            dragKind: 'board-app',
            dragPayload: {{ itemType: 'app', itemId: 'app1' }},
            isRtl: false,
        }});
        if (!hitAddGrp || hitAddGrp.action !== 'add-to-group' || hitAddGrp.targetGroupId !== 'games')
            throw new Error('hitTestUnifiedBoard failed add-to-group detection: ' + JSON.stringify(hitAddGrp));

        const hitEmpty = TileLayout.hitTestUnifiedBoard({{
            localX: 460,
            localY: 30,
            boardCols: packedLtr.totalCols,
            totalWidth: packedLtr.totalWidth,
            cellW: 78,
            cellH: 84,
            gap: 10,
            itemRects: packedLtr.rects,
            dragKind: 'board-app',
            dragPayload: {{ itemType: 'app', itemId: 'app1' }},
            isRtl: false,
        }});
        if (!hitEmpty || hitEmpty.action !== 'place-board-item' || hitEmpty.targetCol !== 5 || hitEmpty.targetRow !== 0 || !hitEmpty.previewRect)
            throw new Error('hitTestUnifiedBoard failed empty cell snap: ' + JSON.stringify(hitEmpty));

        // 5. Edge resize (12px inner / 6px outer rim) & window clamping math
        const pr = {{ x: 100, y: 80, width: 1140, height: 680 }};
        if (TileLayout.detectResizeEdge(104, 84, pr, true, 12, 6) !== 'corner')
            throw new Error('RTL corner detection failed');
        if (TileLayout.detectResizeEdge(95, 400, pr, true, 12, 6) !== 'side')
            throw new Error('Outer 5px glow rim must still trigger side resize edge cleanly');
        if (TileLayout.detectResizeEdge(111, 400, pr, true, 12, 6) !== 'side')
            throw new Error('Inner 11px edge must trigger side resize edge cleanly');
        if (TileLayout.detectResizeEdge(120, 400, pr, true, 12, 6) !== null)
            throw new Error('Interior area outside edgePx must return null');
        const freeGeom = TileLayout.computeMenuGeometry({{ workAreaWidth: 1366, workAreaHeight: 768, showAllAppsSidebar: true, desiredWidth: 743, desiredHeight: 591 }});
        if (freeGeom.totalWidth !== 743 || freeGeom.totalHeight !== 591)
            throw new Error('Free pixel resize snapped unexpectedly');

        print('UNIFIED_2D_BOARD_GEOMETRY_OK');
        """
        res = _run_gjs_script(script)
        self.assertEqual(res.returncode, 0, f"GJS tileLayout test failed:\n{res.stderr}\n{res.stdout}")
        self.assertIn("UNIFIED_2D_BOARD_GEOMETRY_OK", res.stdout)

    def test_unified_board_appdata_groups_filter_and_search_in_gjs(self):
        script = f"""
        import GLib from 'gi://GLib';
        import * as Search from 'file://{os.path.join(MENU_DIR, "searchEngine.js")}';
        import * as AppData from 'file://{os.path.join(MENU_DIR, "appData.js")}';

        // 1. Multilingual Search
        const searchApps = [
            {{
                id: 'org.gnome.Settings.desktop',
                name: 'إعدادات النظام',
                untranslatedName: 'Settings',
                description: 'Configure your desktop',
                keywords: ['preferences', 'تحكم'],
                exec: 'gnome-control-center',
            }},
            {{
                id: 'com.example.Cafe.desktop',
                name: 'Café Résumé',
                untranslatedName: 'Café Résumé',
                description: 'French diacritics + C++',
                keywords: ['cpp'],
                exec: 'cafe-app',
            }},
            {{
                id: 'com.tencent.WeChat.desktop',
                name: '微信 WeChat',
                untranslatedName: 'WeChat',
                description: 'ёжик чат',
                keywords: [],
                exec: 'wechat',
            }},
        ];
        if (Search.searchAppRecords(searchApps, 'اعدادات')[0]?.id !== 'org.gnome.Settings.desktop')
            throw new Error('Arabic hamza search failed');
        if (Search.searchAppRecords(searchApps, 'cafe resume')[0]?.id !== 'com.example.Cafe.desktop')
            throw new Error('Latin diacritic stripping failed');
        if (Search.searchAppRecords(searchApps, '微信')[0]?.id !== 'com.tencent.WeChat.desktop')
            throw new Error('Chinese search failed');

        // 2. Strict Games Exclusion Filter & Unified Default Board
        const testApps = [
            {{ id: 'org.mozilla.firefox.desktop', name: 'Firefox', untranslatedName: 'Firefox', categories: ['Network', 'WebBrowser'], exec: 'firefox' }},
            {{ id: 'org.gnome.Nautilus.desktop', name: 'Files', untranslatedName: 'Files', categories: ['System'], exec: 'nautilus' }},
            {{ id: 'org.gnome.Software.desktop', name: 'Software', untranslatedName: 'Software', categories: ['PackageManager'], exec: 'gnome-software' }},
            {{ id: 'org.gnome.TextEditor.desktop', name: 'Text Editor', untranslatedName: 'Text Editor', categories: ['Utility'], exec: 'gnome-text-editor' }},
            {{ id: 'com.usebottles.bottles.desktop', name: 'القوارير (Bottles)', untranslatedName: 'Bottles', categories: ['Utility', 'Game'], exec: 'bottles' }},
            {{ id: 'net.davidotek.pupgui2.desktop', name: 'ProtonUp-Qt', untranslatedName: 'ProtonUp-Qt', categories: ['Utility', 'Game'], exec: 'pupgui2' }},
            {{ id: 'io.github.dvlv.boxbuddyrs.desktop', name: 'BoxBuddy', untranslatedName: 'BoxBuddy', categories: ['System', 'Game'], exec: 'boxbuddy' }},
            {{ id: 'net.lutris.Lutris.desktop', name: 'Lutris', untranslatedName: 'Lutris', categories: ['Game'], exec: 'lutris' }},
            {{ id: 'com.heroicgameslauncher.hgl.desktop', name: 'Heroic', untranslatedName: 'Heroic Games Launcher', categories: ['Game'], exec: 'heroic' }},
            {{ id: 'sadeem-windows-exe-handler.desktop', name: 'مشغّل برامج ويندوز', untranslatedName: 'Sadeem Windows Runner', categories: ['System', 'Game'], exec: 'sadeem-windows-exe-handler' }},
            {{ id: 'sadeem-win-4976f9252979.desktop', name: 'Generals Zero Hour', untranslatedName: 'Generals Zero Hour', categories: ['Game'], exec: '/usr/bin/sadeem-windows-exe-handler --launch-installed "game.exe"' }},
            {{ id: 'net.supertuxkart.SuperTuxKart.desktop', name: 'SuperTuxKart', untranslatedName: 'SuperTuxKart', categories: ['Game', 'RacingGame'], exec: 'supertuxkart' }},
            {{ id: 'libreoffice-writer.desktop', name: 'LibreOffice Writer', untranslatedName: 'LibreOffice Writer', categories: ['Office'], exec: 'libreoffice --writer' }},
            {{ id: 'org.telegram.desktop.desktop', name: 'Telegram', untranslatedName: 'Telegram', categories: ['InstantMessaging'], exec: 'telegram' }},
        ];

        const initBoard = AppData.computeTileBoardModel({{ records: testApps, layoutJson: '{{}}', autoCategorize: true }});
        const loose = initBoard.items.filter(it => it.type === 'app');
        if (loose.length !== 4 || loose[0].id !== 'org.mozilla.firefox.desktop')
            throw new Error('Default 4 loose core apps mismatch: ' + JSON.stringify(loose));

        // Smart group 'sadeem' has 0 apps -> omitted cleanly; office/games/social should be '2x2' foldable cards
        if (initBoard.groups.some(g => g.id === 'sadeem'))
            throw new Error('Empty smart group should be hidden');
        const gamesGrp = initBoard.groups.find(g => g.id === 'games');
        if (!gamesGrp || gamesGrp.cardSize !== '2x2')
            throw new Error('Games 2x2 foldable group card missing');

        const gameIds = new Set(gamesGrp.apps.map(a => a.id));
        if (gameIds.has('com.usebottles.bottles.desktop') ||
            gameIds.has('net.davidotek.pupgui2.desktop') ||
            gameIds.has('io.github.dvlv.boxbuddyrs.desktop') ||
            gameIds.has('net.lutris.Lutris.desktop') ||
            gameIds.has('com.heroicgameslauncher.hgl.desktop') ||
            gameIds.has('sadeem-windows-exe-handler.desktop'))
            throw new Error('Game utility launchers leaked into games: ' + JSON.stringify([...gameIds]));

        if (!gameIds.has('sadeem-win-4976f9252979.desktop') || !gameIds.has('net.supertuxkart.SuperTuxKart.desktop'))
            throw new Error('Real games missing from games: ' + JSON.stringify([...gameIds]));

        // 3. Merge two loose apps into a new foldable 2x2 group
        const merged = AppData.mutateLayoutMergeAppsIntoGroup('{{}}', {{
            targetAppId: 'org.gnome.Nautilus.desktop',
            sourceAppId: 'org.gnome.Software.desktop',
            targetCol: 1,
            targetRow: 0,
            name: 'النظام',
            records: testApps,
            autoCategorize: true,
        }});
        if (!merged.groupId)
            throw new Error('Merge two apps failed to create group');

        let lay = AppData.mutateLayoutAddAppToGroupItem(merged.layoutJson, {{
            targetGroupId: merged.groupId,
            appId: 'org.gnome.TextEditor.desktop',
            removeLoose: true,
            records: testApps,
        }});
        let board = AppData.computeTileBoardModel({{ records: testApps, layoutJson: lay, autoCategorize: true }});
        const customGrp = board.groups.find(g => g.id === merged.groupId);
        if (!customGrp || customGrp.name !== 'النظام' || customGrp.apps.length !== 3)
            throw new Error('Merged + added app group state invalid: ' + JSON.stringify(customGrp));
        if (board.items.some(it => it.type === 'app' && it.id === 'org.gnome.TextEditor.desktop'))
            throw new Error('TextEditor should be removed from loose items after dropping into group');

        // 4. Resize group card 2x2 -> 3x3 & extract app from smart group back to free board
        lay = AppData.mutateLayoutSetGroupCardSize(lay, {{
            groupId: merged.groupId,
            cardSize: '3x3',
            records: testApps,
        }});
        lay = AppData.mutateLayoutExtractAppToBoard(lay, {{
            groupId: 'games',
            appId: 'net.supertuxkart.SuperTuxKart.desktop',
            targetCol: 5,
            targetRow: 0,
            records: testApps,
        }});
        board = AppData.computeTileBoardModel({{ records: testApps, layoutJson: lay, autoCategorize: true }});
        const resizedCustom = board.groups.find(g => g.id === merged.groupId);
        const gamesAfterExtract = board.groups.find(g => g.id === 'games');
        const extractedLoose = board.items.find(it => it.type === 'app' && it.id === 'net.supertuxkart.SuperTuxKart.desktop');
        if (resizedCustom?.cardSize !== '3x3')
            throw new Error('Group card resize to 3x3 failed');
        if (!extractedLoose || extractedLoose.col !== 5 || extractedLoose.row !== 0)
            throw new Error('Extracted app missing on free board at (5,0): ' + JSON.stringify(extractedLoose));
        if (gamesAfterExtract.apps.some(a => a.id === 'net.supertuxkart.SuperTuxKart.desktop'))
            throw new Error('Smart group re-added extracted app despite autoCategorize=true');

        // 5. pinLooseApp auto-placement (targetCol=null, targetRow=null) finds first empty 1x1 cell (4, 0) without shifting Firefox or sadeem
        const ptyxisApp = {{ id: 'org.gnome.Ptyxis.desktop', name: 'Ptyxis', untranslatedName: 'Ptyxis', categories: ['System', 'TerminalEmulator'], exec: 'ptyxis' }};
        const sadeemApp = {{ id: 'sadeem-welcome.desktop', name: 'Sadeem Welcome', untranslatedName: 'Sadeem Welcome', categories: ['System'], exec: 'sadeem-welcome' }};
        const pinApps = [...testApps, sadeemApp, ptyxisApp];
        const pinnedLay = AppData.mutateLayoutPlaceBoardItem('{{}}', {{
            itemType: 'app',
            itemId: 'org.gnome.Ptyxis.desktop',
            targetCol: null,
            targetRow: null,
            records: pinApps,
            autoCategorize: true,
        }});
        const pinnedBoard = AppData.computeTileBoardModel({{ records: pinApps, layoutJson: pinnedLay, autoCategorize: true }});
        const ptyxisLoose = pinnedBoard.items.find(it => it.type === 'app' && it.id === 'org.gnome.Ptyxis.desktop');
        const firefoxLoose = pinnedBoard.items.find(it => it.type === 'app' && it.id === 'org.mozilla.firefox.desktop');
        const sadeemGrpAfterPin = pinnedBoard.items.find(it => it.type === 'group' && it.id === 'sadeem');
        if (!ptyxisLoose || ptyxisLoose.col !== 4 || ptyxisLoose.row !== 0)
            throw new Error('Auto-pinned app expected at first free cell (4,0), got: ' + JSON.stringify(ptyxisLoose));
        if (!firefoxLoose || firefoxLoose.col !== 0 || firefoxLoose.row !== 0)
            throw new Error('Firefox shifted unexpectedly after auto-pin: ' + JSON.stringify(firefoxLoose));
        if (!sadeemGrpAfterPin || sadeemGrpAfterPin.col !== 0 || sadeemGrpAfterPin.row !== 1)
            throw new Error('Sadeem group shifted unexpectedly after auto-pin: ' + JSON.stringify(sadeemGrpAfterPin));

        // 6. Disabling autoCategorize hides smart groups even after saving layout-config, preserves custom groups & restores positions on re-enable
        const gamesBeforeOff = board.groups.find(g => g.id === 'games');
        if (!gamesBeforeOff)
            throw new Error('Expected games smart group before disabling autoCategorize');
        const hiddenBoard = AppData.computeTileBoardModel({{ records: testApps, layoutJson: lay, autoCategorize: false }});
        if (hiddenBoard.items.some(it => it.type === 'group' && it.isSmart) ||
            hiddenBoard.groups.some(g => g.isSmart) ||
            hiddenBoard.allGroups.some(g => g.isSmart))
            throw new Error('Smart groups must be hidden across items/groups/allGroups when autoCategorize=false');
        if (!hiddenBoard.groups.some(g => g.id === merged.groupId && !g.isSmart))
            throw new Error('Custom user groups must remain visible when autoCategorize=false');
        const restoredBoard = AppData.computeTileBoardModel({{ records: testApps, layoutJson: lay, autoCategorize: true }});
        const gamesRestored = restoredBoard.groups.find(g => g.id === 'games');
        if (!gamesRestored || gamesRestored.col !== gamesBeforeOff.col || gamesRestored.row !== gamesBeforeOff.row)
            throw new Error('Smart groups must restore at their exact saved coordinates when autoCategorize is re-enabled');

        // 6b. disabledSmartGroups hides only specified smart group(s) and restores at exact saved coordinates + clears removed_groups on restore
        const oneDisabled = AppData.computeTileBoardModel({{ records: testApps, layoutJson: lay, autoCategorize: true, disabledSmartGroups: ['games'] }});
        if (oneDisabled.groups.some(g => g.id === 'games'))
            throw new Error('Disabled smart group games must be hidden');
        if (!oneDisabled.groups.some(g => g.id === 'office'))
            throw new Error('Non-disabled smart group office must remain visible');
        const restoredOne = AppData.computeTileBoardModel({{ records: testApps, layoutJson: lay, autoCategorize: true, disabledSmartGroups: [] }});
        const gamesReEnabled = restoredOne.groups.find(g => g.id === 'games');
        if (!gamesReEnabled || gamesReEnabled.col !== gamesBeforeOff.col || gamesReEnabled.row !== gamesBeforeOff.row)
            throw new Error('Individually re-enabled smart group must restore at exact saved coordinates');
        const deletedGamesLay = AppData.mutateLayoutDeleteGroup(lay, 'games', testApps, true);
        const restoredGamesLay = AppData.mutateLayoutRestoreSmartGroup(deletedGamesLay, 'games', testApps, true);
        const restoredFromRemoved = AppData.computeTileBoardModel({{ records: testApps, layoutJson: restoredGamesLay, autoCategorize: true }});
        if (!restoredFromRemoved.groups.some(g => g.id === 'games'))
            throw new Error('mutateLayoutRestoreSmartGroup failed to restore manually removed smart group');

        // 7. Seen apps user-scoped isolation check
        const seenRes = AppData.reconcileSeenApps([
            {{ id: 'sys.desktop', filename: '/usr/share/applications/sys.desktop', homeDir: '/home/u', mtimeSec: 100 }},
            {{ id: 'user.desktop', filename: '/home/u/.local/share/applications/user.desktop', homeDir: '/home/u', mtimeSec: 200 }},
        ], null, 500);
        if (Object.keys(seenRes.state.apps).length !== 1 || seenRes.state.apps['user.desktop'] !== 200)
            throw new Error('reconcileSeenApps isolation failed');

        // 8. Independent most-used-count & recently-installed-count (1..4) in AppDataManager
        const homeDir = GLib.get_home_dir();
        const fiveApps = [
            {{ id: 'a1.desktop', get_id: () => 'a1.desktop', get_name: () => 'A1', get_display_name: () => 'A1', get_description: () => '', get_categories: () => 'Utility;', get_executable: () => 'a1', get_filename: () => homeDir + '/.local/share/applications/a1.desktop', should_show: () => true }},
            {{ id: 'a2.desktop', get_id: () => 'a2.desktop', get_name: () => 'A2', get_display_name: () => 'A2', get_description: () => '', get_categories: () => 'Utility;', get_executable: () => 'a2', get_filename: () => homeDir + '/.local/share/applications/a2.desktop', should_show: () => true }},
            {{ id: 'a3.desktop', get_id: () => 'a3.desktop', get_name: () => 'A3', get_display_name: () => 'A3', get_description: () => '', get_categories: () => 'Utility;', get_executable: () => 'a3', get_filename: () => homeDir + '/.local/share/applications/a3.desktop', should_show: () => true }},
            {{ id: 'a4.desktop', get_id: () => 'a4.desktop', get_name: () => 'A4', get_display_name: () => 'A4', get_description: () => '', get_categories: () => 'Utility;', get_executable: () => 'a4', get_filename: () => homeDir + '/.local/share/applications/a4.desktop', should_show: () => true }},
            {{ id: 'a5.desktop', get_id: () => 'a5.desktop', get_name: () => 'A5', get_display_name: () => 'A5', get_description: () => '', get_categories: () => 'Utility;', get_executable: () => 'a5', get_filename: () => homeDir + '/.local/share/applications/a5.desktop', should_show: () => true }},
        ];
        const mgrCounts = new AppData.AppDataManager({{
            settings: {{
                get_string: () => '{{}}',
                set_string: () => true,
                get_boolean: () => true,
                get_int: k => (k === 'most-used-count' ? 2 : (k === 'recently-installed-count' ? 4 : 3)),
            }},
            appSystem: {{ get_installed: () => fiveApps, lookup_app: () => null }},
            appUsage: {{ get_most_used: () => fiveApps }},
        }});
        mgrCounts._seenState = {{ apps: {{ 'a1.desktop': 10, 'a2.desktop': 20, 'a3.desktop': 30, 'a4.desktop': 40, 'a5.desktop': 50 }} }};
        const mostRes = mgrCounts.getMostUsedRecords();
        const recentRes = mgrCounts.getRecentlyInstalledRecords();
        if (mostRes.length !== 2)
            throw new Error('Expected most-used-count=2 to limit to 2, got ' + mostRes.length);
        if (recentRes.length !== 4)
            throw new Error('Expected recently-installed-count=4 to limit to 4, got ' + recentRes.length);
        mgrCounts.destroy();

        print('GJS_UNIFIED_APPDATA_OK');
        """
        res = _run_gjs_script(script)
        self.assertEqual(res.returncode, 0, f"GJS unified board test failed:\n{res.stderr}\n{res.stdout}")
        self.assertIn("GJS_UNIFIED_APPDATA_OK", res.stdout)

    def test_extension_app_data_manager_signature_and_open_resilience(self):
        ext_path = os.path.join(MENU_DIR, "extension.js")
        with open(ext_path, "r", encoding="utf-8") as f:
            ext_code = f.read()

        m_call = re.search(r"new\s+AppDataManager\s*\(([\s\S]*?)\);", ext_code)
        self.assertIsNotNone(m_call, "AppDataManager instantiation missing in extension.js")
        call_args = m_call.group(1).strip()
        self.assertTrue(call_args.startswith("{"), f"extension.js must pass a single options object to AppDataManager, got: {call_args}")
        self.assertIn("settings:", call_args)
        self.assertIn("appSystem:", call_args)
        self.assertIn("appUsage:", call_args)

        ui_path = os.path.join(MENU_DIR, "menuUI.js")
        with open(ui_path, "r", encoding="utf-8") as f:
            ui_code = f.read()
        m_open = re.search(r"_onMenuOpened\(\)\s*\{([\s\S]*?)\n    \}", ui_code)
        self.assertIsNotNone(m_open, "_onMenuOpened() method missing in menuUI.js")
        open_body = m_open.group(1)
        idx_theme = open_body.find("this._syncTheme()")
        idx_geom = open_body.find("this._applyGeometry()")
        idx_render = open_body.find("this.renderCurrentView()")
        self.assertGreater(idx_theme, 0)
        self.assertGreater(idx_geom, idx_theme)
        self.assertGreater(idx_render, idx_geom, "_syncTheme and _applyGeometry must run before renderCurrentView()")
        self.assertIn("console.error('[SadeemMenu] renderCurrentView failed:'", open_body)

        script = f"""
        import * as AppData from 'file://{os.path.join(MENU_DIR, "appData.js")}';

        const mockSettings = {{
            get_string: () => '{{}}',
            set_string: () => true,
            get_boolean: () => true,
            get_int: () => 3,
        }};
        const fakeAppInfo = {{
            get_id: () => 'org.example.Demo.desktop',
            get_name: () => 'Demo App',
            get_display_name: () => 'Demo App',
            get_description: () => 'Demo description',
            get_categories: () => 'Utility;',
            get_executable: () => 'demo-app',
            get_filename: () => '/usr/share/applications/org.example.Demo.desktop',
            should_show: () => true,
        }};
        const mockAppSystem = {{
            get_installed: () => [fakeAppInfo],
            lookup_app: id => id === 'org.example.Demo.desktop' ? {{
                get_id: () => id,
                get_name: () => 'Demo App',
                get_app_info: () => fakeAppInfo,
                launch: () => true,
            }} : null,
        }};
        const mockAppUsage = {{ get_most_used: () => [] }};

        // 1. Options-object constructor signature (extension.js)
        const mgrOpts = new AppData.AppDataManager({{
            settings: mockSettings,
            appSystem: mockAppSystem,
            appUsage: mockAppUsage,
        }});
        const recsOpts = mgrOpts.getInstalledRecords();
        if (recsOpts.length !== 1 || recsOpts[0].id !== 'org.example.Demo.desktop')
            throw new Error('AppDataManager({{ settings, appSystem, appUsage }}) getInstalledRecords failed');

        // 2. Legacy 2-arg constructor signature compatibility
        const mgrLegacy = new AppData.AppDataManager(mockSettings, {{
            appSystem: mockAppSystem,
            appUsage: mockAppUsage,
        }});
        const recsLegacy = mgrLegacy.getInstalledRecords();
        if (recsLegacy.length !== 1 || recsLegacy[0].id !== 'org.example.Demo.desktop')
            throw new Error('Legacy AppDataManager(settings, opts) compatibility failed');

        // 3. Fallback when appSystem is null/undefined (Gio.AppInfo.get_all)
        const mgrFallback = new AppData.AppDataManager({{ settings: mockSettings }});
        const recsFallback = mgrFallback.getInstalledRecords();
        if (!Array.isArray(recsFallback))
            throw new Error('AppDataManager fallback getInstalledRecords must return an array');

        mgrOpts.destroy();
        mgrLegacy.destroy();
        mgrFallback.destroy();
        print('APPDATA_MANAGER_CONSTRUCTOR_OK');
        """
        res = _run_gjs_script(script)
        self.assertEqual(res.returncode, 0, f"GJS AppDataManager constructor check failed:\n{res.stderr}\n{res.stdout}")
        self.assertIn("APPDATA_MANAGER_CONSTRUCTOR_OK", res.stdout)

    def test_resize_handle_fixed_layout_bounds_in_gjs(self):
        script = f"""
        import * as ResizeMgr from 'file://{os.path.join(MENU_DIR, "resizeManager.js")}';

        const rtl = ResizeMgr.computeResizeHandleBounds(1140, 680, true);
        if (rtl.side.x !== 0 || rtl.corner.x !== 0 || rtl.top.y !== 0 || rtl.corner.y !== 0)
            throw new Error('RTL resize handle bounds mismatch: ' + JSON.stringify(rtl));
        if (rtl.top.x !== 14 || rtl.top.width !== 1126 || rtl.top.height !== 6 ||
            rtl.side.y !== 14 || rtl.side.width !== 6 || rtl.side.height !== 666 ||
            rtl.corner.width !== 14 || rtl.corner.height !== 14)
            throw new Error('RTL resize handle dimensions mismatch: ' + JSON.stringify(rtl));

        const ltr = ResizeMgr.computeResizeHandleBounds(1140, 680, false);
        if (ltr.side.x !== 1134 || ltr.corner.x !== 1126 || ltr.top.y !== 0 || ltr.corner.y !== 0)
            throw new Error('LTR resize handle bounds mismatch: ' + JSON.stringify(ltr));
        if (ltr.top.x !== 0 || ltr.top.width !== 1126 || ltr.top.height !== 6 ||
            ltr.side.y !== 14 || ltr.side.width !== 6 || ltr.side.height !== 666 ||
            ltr.corner.width !== 14 || ltr.corner.height !== 14)
            throw new Error('LTR resize handle dimensions mismatch: ' + JSON.stringify(ltr));

        print('RESIZE_FIXED_LAYOUT_BOUNDS_OK');
        """
        res = _run_gjs_script(script)
        self.assertEqual(res.returncode, 0, f"GJS resize handle bounds test failed:\n{res.stderr}\n{res.stdout}")
        self.assertIn("RESIZE_FIXED_LAYOUT_BOUNDS_OK", res.stdout)

    def test_rtl_live_resize_board_anchoring_and_dnd_in_gjs(self):
        script = f"""
        import * as TileLayout from 'file://{os.path.join(MENU_DIR, "tileLayout.js")}';

        // 1. computeRtlAnchoredScrollValue: upper > pageSize (scroll pinned to right edge)
        if (TileLayout.computeRtlAnchoredScrollValue(1000, 700, 0, 0) !== 300)
            throw new Error('upper > pageSize must anchor to max horizontal scroll');

        // 2. upper <= pageSize (clamped to lower=0, no overflow)
        if (TileLayout.computeRtlAnchoredScrollValue(700, 900, 0, 0) !== 0)
            throw new Error('upper <= pageSize must return lower=0');

        // 3. rightOffset > 0 (preserves user scroll offset from right edge across live narrow/widen)
        if (TileLayout.computeRtlAnchoredScrollValue(1000, 700, 120, 0) !== 180)
            throw new Error('rightOffset=120 at pageSize=700 expected 180');
        if (TileLayout.computeRtlAnchoredScrollValue(1000, 550, 120, 0) !== 330)
            throw new Error('rightOffset=120 during narrowing (pageSize=550) expected 330');
        if (TileLayout.computeRtlAnchoredScrollValue(1000, 940, 120, 0) !== 0)
            throw new Error('rightOffset=120 during widening past left edge (pageSize=940) must clamp to 0');

        // 4. Non-zero lower adjustment bound
        if (TileLayout.computeRtlAnchoredScrollValue(1020, 700, 0, 20) !== 320)
            throw new Error('Non-zero lower bound upper > pageSize mismatch');
        if (TileLayout.computeRtlAnchoredScrollValue(500, 700, 0, 20) !== 20)
            throw new Error('Non-zero lower bound upper <= pageSize mismatch');

        // 5. RTL & LTR empty-cell DnD math remains aligned with boardCanvas local space
        const items = [{{ type: 'app', id: 'app1', col: 0, row: 0 }}];
        const packedRtl = TileLayout.computeUnifiedBoardRects(items, 72, 82, 10, 10, true);
        const dropRtl = TileLayout.hitTestUnifiedBoard({{
            localX: packedRtl.totalWidth - 36,
            localY: 130,
            boardCols: packedRtl.totalCols,
            totalWidth: packedRtl.totalWidth,
            cellW: 72,
            cellH: 82,
            gap: 10,
            itemRects: packedRtl.rects,
            dragKind: 'board-app',
            dragPayload: {{ itemType: 'app', itemId: 'app1' }},
            isRtl: true,
        }});
        if (!dropRtl || dropRtl.action !== 'place-board-item' || dropRtl.targetCol !== 0 || dropRtl.targetRow !== 1)
            throw new Error('RTL hitTestUnifiedBoard col 0 drop mismatch: ' + JSON.stringify(dropRtl));

        // 6. Downward drag height expansion without unnecessary rest vertical scrollbar
        if (TileLayout.computeBoardRestHeight(174, 500, 14) !== 486)
            throw new Error('computeBoardRestHeight must cover visible board area cleanly without overflow');
        if (TileLayout.computeBoardRestHeight(700, 500, 14) !== 700)
            throw new Error('computeBoardRestHeight must preserve taller packed height');
        const expandedH = TileLayout.computeDragExpandedBoardHeight(486, {{ y: 420, height: 82 }}, 82, 10);
        if (expandedH < 594)
            throw new Error('computeDragExpandedBoardHeight must expand canvas for downward drop preview, got: ' + expandedH);
        if (TileLayout.computeDragExpandedBoardHeight(486, {{ y: 200, height: 82 }}, 82, 10) !== 486)
            throw new Error('computeDragExpandedBoardHeight must not expand when drop preview fits in rest height');

        print('RTL_LIVE_RESIZE_ANCHORING_OK');
        """
        res = _run_gjs_script(script)
        self.assertEqual(res.returncode, 0, f"GJS RTL live resize anchoring test failed:\n{res.stderr}\n{res.stdout}")
        self.assertIn("RTL_LIVE_RESIZE_ANCHORING_OK", res.stdout)


    def test_v101_wave2_fixes_and_live_gjs_checks(self):
        with open(os.path.join(MENU_DIR, "extension.js"), "r", encoding="utf-8") as f:
            ext_src = f.read()
        with open(os.path.join(MENU_DIR, "contextMenu.js"), "r", encoding="utf-8") as f:
            ctx_src = f.read()
        with open(os.path.join(MENU_DIR, "menuUI.js"), "r", encoding="utf-8") as f:
            ui_src = f.read()
        with open(os.path.join(MENU_DIR, "resizeManager.js"), "r", encoding="utf-8") as f:
            rm_src = f.read()
        with open(os.path.join(MENU_DIR, "dragManager.js"), "r", encoding="utf-8") as f:
            dm_src = f.read()
        with open(os.path.join(MENU_DIR, "groupModal.js"), "r", encoding="utf-8") as f:
            gm_src = f.read()
        with open(os.path.join(MENU_DIR, "bottomStrip.js"), "r", encoding="utf-8") as f:
            bs_src = f.read()
        with open(os.path.join(MENU_DIR, "i18n.js"), "r", encoding="utf-8") as f:
            i18n_src = f.read()
        with open(os.path.join(MENU_DIR, "appData.js"), "r", encoding="utf-8") as f:
            ad_src = f.read()

        # 1. Lockscreen protection, POPUP toggle via Super, multi-handler overlay-key block/unblock, resetLayeredPackages
        self.assertNotIn("Shell.ActionMode.ALL", ext_src)
        self.assertIn("Shell.ActionMode.NORMAL | Shell.ActionMode.OVERVIEW | Shell.ActionMode.POPUP", ext_src)
        self.assertIn("Shell.ActionMode.POPUP", ext_src)
        self.assertIn("Main.sessionMode?.isLocked || Main.screenShield?.locked", ext_src)
        self.assertIn("SignalMatchType.UNBLOCKED", ext_src)
        self.assertIn("_blockedHandlerIds", ext_src)
        self.assertIn("resetLayeredPackages", ctx_src)
        self.assertIn("resetLayeredPackages()", ext_src)

        # 2. Post-destroy async guards in menuUI.js
        self.assertIn("this._destroyed = true", ui_src)
        self.assertIn("if (this._destroyed || !this.menu) return;", ui_src)
        self.assertIn("if (!this._destroyed && this.menu && this._viewMode === 'search'", ui_src)

        # 3. Top-anchored resize handle, cancel restore, batched settings commit
        self.assertIn("openFromTop", rm_src)
        self.assertIn("Clutter.CursorType.S_RESIZE", rm_src)
        self.assertIn("this._rootStack?.set_size?.(s.startW, s.startH)", rm_src)
        self.assertIn("_commitResizedDimensions", ui_src)
        self.assertIn("_suppressResizeSettings", ui_src)

        # 4. Drag state reset, in-flight lock, GroupModal commitAndClose, tooltip flip, RTL langs
        self.assertIn("_resetActorButtonState", dm_src)
        self.assertIn("remove_style_pseudo_class?.('active')", dm_src)
        self.assertIn("_refreshSeenPromise", ad_src)
        self.assertIn("_commitAndClose", gm_src)
        self.assertLess(gm_src.index("this.close();\n            if (needsRename)"), gm_src.index("onRename?.(group.id, pendingText);"))
        self.assertIn("belowY", bs_src)
        self.assertIn("Clutter.get_default_text_direction() === Clutter.TextDirection.RTL", i18n_src)

        # 5. Spec compiles schemas inside ${EXTDIR}/schemas and uses '* ' changelog headers
        with open(os.path.join(REPO_ROOT, "sadeem-menu.spec"), "r", encoding="utf-8") as f:
            spec = f.read()
        self.assertIn('glib-compile-schemas --strict "${EXTDIR}/schemas"', spec)
        self.assertIn('"${EXTDIR}/schemas/org.sadeem.menu.gschema.xml"', spec)
        changelog = spec.split("%changelog", 1)[1]
        for line in changelog.splitlines():
            if re.match(r"^[-*]\s+(Mon|Tue|Wed|Thu|Fri|Sat|Sun)\s+", line):
                self.assertTrue(line.startswith("* "), f"Invalid %changelog header prefix: {line}")

        # Live GJS behavioral checks for top-anchored resize, disabledSmartGroups collision exclusion, in-flight lock, and I18n.isRtl
        script = f"""
        import * as ResizeMgr from 'file://{os.path.join(MENU_DIR, "resizeManager.js")}';
        import * as AppData from 'file://{os.path.join(MENU_DIR, "appData.js")}';
        import * as I18n from 'file://{os.path.join(MENU_DIR, "i18n.js")}';

        // Top-anchored resize handle bounds (openFromTop = true)
        const topLtr = ResizeMgr.computeResizeHandleBounds(1140, 680, false, 6, 14, true);
        if (topLtr.top.y !== 674 || topLtr.side.y !== 0 || topLtr.corner.y !== 666 || topLtr.corner.x !== 1126)
            throw new Error('Top-anchored LTR handle bounds mismatch: ' + JSON.stringify(topLtr));
        const topRtl = ResizeMgr.computeResizeHandleBounds(1140, 680, true, 6, 14, true);
        if (topRtl.top.y !== 674 || topRtl.top.x !== 14 || topRtl.side.x !== 0 || topRtl.side.y !== 0 || topRtl.corner.x !== 0 || topRtl.corner.y !== 666)
            throw new Error('Top-anchored RTL handle bounds mismatch: ' + JSON.stringify(topRtl));

        // I18n.isRtl supports ar/ur/fa/ps/he/prs and rejects LTR languages
        for (const rtlLang of ['ar', 'ur', 'fa', 'ps', 'he', 'prs', 'fa_AF', 'ps_AF.UTF-8', 'he_IL.UTF-8']) {{
            if (!I18n.isRtl(rtlLang))
                throw new Error('Expected isRtl=true for ' + rtlLang);
        }}
        if (I18n.isRtl('en') || I18n.isRtl('fr') || I18n.isRtl('hi') || I18n.isRtl('uz') || I18n.isRtl('tk'))
            throw new Error('Expected isRtl=false for LTR language');

        // Disabled smart groups must not reserve invisible cells during auto-placement
        const apps = [
            {{ id: 'org.mozilla.firefox.desktop', name: 'Firefox', untranslatedName: 'Firefox', categories: ['Network'], exec: 'firefox' }},
            {{ id: 'org.gnome.Nautilus.desktop', name: 'Files', untranslatedName: 'Files', categories: ['System'], exec: 'nautilus' }},
            {{ id: 'org.gnome.Software.desktop', name: 'Software', untranslatedName: 'Software', categories: ['PackageManager'], exec: 'gnome-software' }},
            {{ id: 'org.gnome.TextEditor.desktop', name: 'Text Editor', untranslatedName: 'Text Editor', categories: ['Utility'], exec: 'gnome-text-editor' }},
            {{ id: 'net.supertuxkart.SuperTuxKart.desktop', name: 'SuperTuxKart', untranslatedName: 'SuperTuxKart', categories: ['Game'], exec: 'supertuxkart' }},
            {{ id: 'org.gnome.Ptyxis.desktop', name: 'Ptyxis', untranslatedName: 'Ptyxis', categories: ['System'], exec: 'ptyxis' }},
        ];
        const layDisabled = AppData.mutateLayoutPlaceBoardItem('{{}}', {{
            itemType: 'app',
            itemId: 'org.gnome.Ptyxis.desktop',
            targetCol: null,
            targetRow: null,
            records: apps,
            autoCategorize: true,
            disabledSmartGroups: ['games'],
        }});
        const parsedDisabled = JSON.parse(layDisabled);
        if (parsedDisabled.board_items.some(it => it.type === 'group' && it.id === 'games'))
            throw new Error('Disabled smart group games must not be materialized into layout');

        // Concurrent refreshSeenAppsAsync calls share in-flight promise
        const mgr = new AppData.AppDataManager({{
            settings: {{ get_string: () => '{{}}', set_string: () => true, get_boolean: () => true, get_int: () => 3, get_strv: () => [] }},
            appSystem: {{ get_installed: () => [], lookup_app: () => null }},
            appUsage: {{ get_most_used: () => [] }},
        }});
        mgr._seenState = {{ version: 1, apps: {{}} }};
        const p1 = mgr.refreshSeenAppsAsync([]);
        const p2 = mgr.refreshSeenAppsAsync([]);
        if (mgr._refreshSeenPromise === null)
            throw new Error('Expected in-flight _refreshSeenPromise to be active');
        await Promise.all([p1, p2]);
        if (mgr._refreshSeenPromise !== null)
            throw new Error('Expected _refreshSeenPromise to clear after completion');
        mgr.destroy();

        print('SADEEM_MENU_WAVE2_OK');
        """
        res = _run_gjs_script(script)
        self.assertEqual(res.returncode, 0, f"GJS Wave 2 check failed:\n{res.stderr}\n{res.stdout}")
        self.assertIn("SADEEM_MENU_WAVE2_OK", res.stdout)

    def test_v110_layouts_and_expanded_uninstall_detection(self):
        with open(os.path.join(MENU_DIR, "extension.js"), "r", encoding="utf-8") as f:
            ext_src = f.read()
        with open(os.path.join(MENU_DIR, "menuUI.js"), "r", encoding="utf-8") as f:
            ui_src = f.read()
        with open(os.path.join(MENU_DIR, "layoutViews.js"), "r", encoding="utf-8") as f:
            lv_src = f.read()
        with open(os.path.join(MENU_DIR, "contextMenu.js"), "r", encoding="utf-8") as f:
            ctx_src = f.read()

        # Super key POPUP & lockscreen guards remain intact
        self.assertIn("Shell.ActionMode.NORMAL | Shell.ActionMode.OVERVIEW | Shell.ActionMode.POPUP", ext_src)
        self.assertIn("Main.sessionMode?.isLocked || Main.screenShield?.locked", ext_src)

        # Live menu-layout wiring across menuUI.js & layoutViews.js
        self.assertIn("'menu-layout'", ui_src)
        self.assertIn("LayoutViewsContainer", ui_src)
        for layout_name in ("board", "grid", "classic", "compact", "fullscreen"):
            self.assertIn(f"'{layout_name}'", lv_src)
        for place in ("folder_home", "folder_documents", "folder_downloads", "folder_pictures", "folder_music", "folder_videos"):
            self.assertIn(place, lv_src)
        self.assertIn("sadeem-store", lv_src)
        self.assertIn("sadeem-system", lv_src)
        self.assertIn("onRequestClose", lv_src)

        # Expanded Distrobox / Windows / GitHub uninstall detection & launcher
        self.assertIn("classifyUninstallableDesktop", ctx_src)
        self.assertIn("resolveDesktopPath", ctx_src)
        self.assertIn("/usr/bin/sadeem-uninstaller", ctx_src)
        self.assertIn('sadeem-win-', ctx_src)

        # Check sadeem-menu.spec lists layoutViews.js and Version 1.1.0
        with open(os.path.join(REPO_ROOT, "sadeem-menu.spec"), "r", encoding="utf-8") as f:
            spec = f.read()
        self.assertIn("layoutViews.js", spec)
        self.assertIn("1.1.0", spec)

        # Live GJS tests for classifyUninstallableDesktop & menu layout normalization
        script = f"""
        import * as AppData from 'file://{os.path.join(MENU_DIR, "appData.js")}';
        const home = '/home/tester';

        if (JSON.stringify(AppData.VALID_MENU_LAYOUTS) !== JSON.stringify(['board', 'grid', 'classic', 'compact', 'fullscreen']))
            throw new Error('Unexpected VALID_MENU_LAYOUTS');
        if (AppData.normalizeMenuLayout('fullscreen') !== 'fullscreen' || AppData.normalizeMenuLayout('unknown') !== 'board')
            throw new Error('normalizeMenuLayout mismatch');

        // Distrobox desktop in ~/.local/share/applications/
        const db1 = AppData.classifyUninstallableDesktop({{
            cleanId: 'ubuntu-firefox',
            filename: `${{home}}/.local/share/applications/ubuntu-firefox.desktop`,
            content: '[Desktop Entry]\\nName=Firefox\\nExec=distrobox-enter -n ubuntu -- firefox %u\\n',
            homeDir: home,
        }});
        if (db1 !== 'distrobox') throw new Error('Expected distrobox for distrobox-enter, got ' + db1);

        const db2 = AppData.classifyUninstallableDesktop({{
            cleanId: 'fedora-gimp',
            filename: `${{home}}/.local/share/applications/fedora-gimp.desktop`,
            content: '[Desktop Entry]\\nName=GIMP\\nExec=/usr/bin/distrobox enter fedora -- gimp\\n',
            homeDir: home,
        }});
        if (db2 !== 'distrobox') throw new Error('Expected distrobox for distrobox enter, got ' + db2);

        // Windows apps (sadeem-windows-exe-handler, bottles-cli, X-Sadeem-Windows-App=true)
        const w1 = AppData.classifyUninstallableDesktop({{
            cleanId: 'sadeem-win-notepadpp',
            filename: `${{home}}/.local/share/applications/sadeem-win-notepadpp.desktop`,
            content: '[Desktop Entry]\\nName=Notepad++\\nExec=sadeem-windows-exe-handler "/path/app.exe"\\nX-Sadeem-Windows-App=true\\n',
            homeDir: home,
        }});
        if (w1 !== 'windows') throw new Error('Expected windows for sadeem-win-*, got ' + w1);

        const w2 = AppData.classifyUninstallableDesktop({{
            cleanId: 'custom-bottle-app',
            filename: '/usr/local/share/applications/custom-bottle-app.desktop',
            content: '[Desktop Entry]\\nExec=bottles-cli run -b Games -p App\\n',
            homeDir: home,
        }});
        if (w2 !== 'windows') throw new Error('Expected windows for bottles-cli, got ' + w2);

        const w3 = AppData.classifyUninstallableDesktop({{
            cleanId: 'win-attr-app',
            filename: `${{home}}/.local/share/applications/win-attr-app.desktop`,
            content: '[Desktop Entry]\\nExec=/usr/bin/env wine app.exe\\nX-Sadeem-Windows-App=true\\n',
            homeDir: home,
        }});
        if (w3 !== 'windows') throw new Error('Expected windows for X-Sadeem-Windows-App=true, got ' + w3);

        // GitHub / Sadeem Store user-space apps (~/.local/share/sadeem-store/apps/)
        const gh1 = AppData.classifyUninstallableDesktop({{
            cleanId: 'zapfast',
            filename: `${{home}}/.local/share/applications/zapfast.desktop`,
            content: `[Desktop Entry]\\nExec=${{home}}/.local/share/sadeem-store/apps/zapfast/zapfast\\n`,
            homeDir: home,
        }});
        if (gh1 !== 'sadeem-store-user') throw new Error('Expected sadeem-store-user, got ' + gh1);

        // Core excluded OS components must return null
        for (const coreId of ['sadeem-system', 'sadeem-store', 'org.gnome.Settings']) {{
            if (AppData.classifyUninstallableDesktop({{ cleanId: coreId, filename: `/usr/share/applications/${{coreId}}.desktop`, content: '[Desktop Entry]\\nExec=foo\\n', homeDir: home }}) !== null)
                throw new Error('Core app should not be uninstallable: ' + coreId);
        }}

        print('V110_MENU_GJS_OK');
        """
        res = _run_gjs_script(script)
        self.assertEqual(res.returncode, 0, f"v1.1.0 GJS test failed:\n{res.stderr}\n{res.stdout}")
        self.assertIn("V110_MENU_GJS_OK", res.stdout)

    def test_v111_sidebar_grid_compact_fullscreen_and_store_settings_separation(self):
        with open(os.path.join(MENU_DIR, "menuUI.js"), "r", encoding="utf-8") as f:
            ui_src = f.read()
        with open(os.path.join(MENU_DIR, "layoutViews.js"), "r", encoding="utf-8") as f:
            lv_src = f.read()
        with open(os.path.join(MENU_DIR, "stylesheet.css"), "r", encoding="utf-8") as f:
            css_src = f.read()

        # Sidebar visibility sync + full monitor fullscreen coverage
        self.assertLess(len(ui_src.splitlines()), 450)
        self.assertIn("_syncSidebarVisibility", ui_src)
        self.assertIn("this._sidebar.show()", ui_src)
        self.assertIn("this._sidebar.hide()", ui_src)
        self.assertIn("this._sidebar.visible", ui_src)
        self.assertIn("this._sidebarVisible", ui_src)
        self.assertIn("_syncFullscreenPlacement", ui_src)
        self.assertIn("_getMonitorRect", ui_src)

        # Clean borderless grid (6..8 cols), fullscreen 96px safe bottom margin, compact default filler
        self.assertIn("minCols: isFullscreen ? 5 : 4", lv_src)
        self.assertIn("horizontalReserve: isFullscreen ? 96 : 84", lv_src)
        self.assertIn("maxCols: isFullscreen ? 10 : 8", lv_src)
        self.assertIn("padding: 12px 24px 96px 24px;", lv_src)
        self.assertIn("buildCompactDefaultPinnedApps", lv_src)
        tile_css = css_src.split(".sadeem-layout-tile {", 1)[1].split("}", 1)[0]
        self.assertIn("background-color: transparent;", tile_css)
        self.assertIn("border: none;", tile_css)
        self.assertIn(".sadeem-menu-topbar-fullscreen", css_src)

        # Zero Zorin mentions across all 10 languages
        script = f"""
        import * as I18n from 'file://{os.path.join(MENU_DIR, "i18n.js")}';
        import * as AppData from 'file://{os.path.join(MENU_DIR, "appData.js")}';

        for (const lang of I18n.SUPPORTED_LANGUAGES) {{
            for (const [k, v] of Object.entries(I18n.STRINGS[lang])) {{
                if (/zorin/i.test(String(v)))
                    throw new Error(`Found Zorin string in ${{lang}}.${{k}}: ${{v}}`);
            }}
        }}

        // Separation of Sadeem Store & Settings from 'sadeem' smart group
        const installed = [
            {{ id: 'org.sadeem.Store.desktop', name: 'متجر سديم', categories: ['System'], exec: 'sadeem-store' }},
            {{ id: 'org.sadeem.System.desktop', name: 'إعدادات سديم', categories: ['Settings'], exec: 'sadeem-system' }},
            {{ id: 'org.sadeem.Video.desktop', name: 'Sadeem Video', categories: ['AudioVideo'], exec: 'sadeem-video' }},
            {{ id: 'org.gnome.Nautilus.desktop', name: 'Files', categories: ['System'], exec: 'nautilus' }},
            {{ id: 'org.mozilla.firefox.desktop', name: 'Firefox', categories: ['Network'], exec: 'firefox' }},
            {{ id: 'org.gnome.Ptyxis.desktop', name: 'Terminal', categories: ['System'], exec: 'ptyxis' }},
            {{ id: 'org.gnome.Calculator.desktop', name: 'Calc', categories: ['Utility'], exec: 'gnome-calculator' }},
            {{ id: 'org.gnome.TextEditor.desktop', name: 'Editor', categories: ['Utility'], exec: 'gnome-text-editor' }},
            {{ id: 'org.gimp.GIMP.desktop', name: 'GIMP', categories: ['Graphics'], exec: 'gimp' }},
            {{ id: 'org.libreoffice.Writer.desktop', name: 'Writer', categories: ['Office'], exec: 'libreoffice --writer' }},
            {{ id: 'org.telegram.desktop.desktop', name: 'Telegram', categories: ['InstantMessaging'], exec: 'telegram-desktop' }},
            {{ id: 'org.videolan.VLC.desktop', name: 'VLC', categories: ['AudioVideo'], exec: 'vlc' }},
            {{ id: 'com.obsproject.Studio.desktop', name: 'OBS', categories: ['AudioVideo'], exec: 'obs' }},
        ];

        const fresh = AppData.computeTileBoardModel({{ records: installed, layoutJson: '{{}}', autoCategorize: true }});
        const looseIds = fresh.items.filter(it => it.type === 'app').map(it => it.id);
        if (!looseIds.includes('org.sadeem.Store.desktop') || !looseIds.includes('org.sadeem.System.desktop'))
            throw new Error('Store and Settings must appear as top-level loose apps: ' + JSON.stringify(looseIds));
        const sadeemGrp = fresh.groups.find(g => g.id === 'sadeem');
        if (!sadeemGrp || sadeemGrp.apps.some(a => AppData.isTopLevelSadeemCoreApp(a.id)))
            throw new Error('Sadeem smart group must not include Store or Settings: ' + JSON.stringify(sadeemGrp));

        // Legacy saved config that had Store/Settings inside 'sadeem' smart group gets cleaned & promoted
        const legacySaved = JSON.stringify({{
            version: 2,
            board_initialized: true,
            board_items: [
                {{ type: 'app', id: 'org.mozilla.firefox.desktop', col: 0, row: 0 }},
                {{ type: 'group', id: 'sadeem', col: 0, row: 1, cardSize: '2x2', apps: ['org.sadeem.Store.desktop', 'org.sadeem.System.desktop', 'org.sadeem.Video.desktop'] }},
            ],
        }});
        const migrated = AppData.computeTileBoardModel({{ records: installed, layoutJson: legacySaved, autoCategorize: true }});
        const migLoose = migrated.items.filter(it => it.type === 'app').map(it => it.id);
        const migSadeem = migrated.groups.find(g => g.id === 'sadeem');
        if (!migLoose.includes('org.sadeem.Store.desktop') || !migLoose.includes('org.sadeem.System.desktop'))
            throw new Error('Legacy Store/Settings must be promoted to top-level: ' + JSON.stringify(migLoose));
        if (!migSadeem || migSadeem.apps.some(a => AppData.isTopLevelSadeemCoreApp(a.id)))
            throw new Error('Legacy Sadeem smart group still contains Store/Settings');

        // Compact default pinned filler starts with Store, Settings, Files, Firefox, Terminal and reaches >= 12 items
        const compactPinned = AppData.buildCompactDefaultPinnedApps(installed, {{
            favoriteIds: ['org.gimp.GIMP.desktop'],
            mostUsedIds: ['org.videolan.VLC.desktop'],
            maxCount: 18,
        }});
        const compactIds = compactPinned.map(r => r.id);
        if (compactIds.slice(0, 5).join(',') !== 'org.sadeem.Store.desktop,org.sadeem.System.desktop,org.gnome.Nautilus.desktop,org.mozilla.firefox.desktop,org.gnome.Ptyxis.desktop')
            throw new Error('Unexpected compact core pin order: ' + JSON.stringify(compactIds.slice(0, 6)));
        if (compactPinned.length < 12 || compactPinned.length > 18)
            throw new Error('Compact pinned length out of [12..18]: ' + compactPinned.length);

        print('V111_MENU_ALL_OK');
        """
        res = _run_gjs_script(script)
        self.assertEqual(res.returncode, 0, f"v1.1.1 GJS test failed:\n{res.stderr}\n{res.stdout}")
        self.assertIn("V111_MENU_ALL_OK", res.stdout)

    def test_spec_and_license(self):
        with open(os.path.join(REPO_ROOT, "sadeem-menu.spec"), "r", encoding="utf-8") as f:
            spec = f.read()
        for tok in ("GPL-3.0-or-later", "Requires:       gnome-shell", "org.sadeem.menu.gschema.xml", "%license LICENSE"):
            self.assertIn(tok, spec)
        with open(os.path.join(REPO_ROOT, "LICENSE"), "r", encoding="utf-8") as f:
            self.assertIn("Version 3, 29 June 2007", f.read())



    def test_v119_boxpointer_centering_and_grid_scrollbar_reserve(self):
        from pathlib import Path
        import re, subprocess, tempfile
        ext_dir = Path(__file__).resolve().parent.parent / "usr/share/gnome-shell/extensions/sadeem-menu@sadeem.os"
        lv_src = (ext_dir / "layoutViews.js").read_text(encoding="utf-8")
        mu_src = (ext_dir / "menuUI.js").read_text(encoding="utf-8")

        self.assertIn("export function installBoxPointerPlacementHook", lv_src)
        self.assertIn("installBoxPointerPlacementHook", mu_src)
        self.assertIn("this._restoreBoxPointer?.()", mu_src)
        self.assertNotIn("const catsScroll =", lv_src)
        self.assertLess(len(mu_src.splitlines()), 450)

        m = re.search(r"export (function installBoxPointerPlacementHook\([\s\S]*?\n\})", lv_src)
        self.assertIsNotNone(m, "installBoxPointerPlacementHook body not found")
        hook_fn = m.group(1)

        js_code = hook_fn + """
let mode = 'board';
let isRtl = false;
let lastSrc = null, lastAlign = null, anchorDestroyed = false;
const fakeUiGroup = { children: [], add_child(c) { this.children.push(c); }, remove_child(c) { this.children = this.children.filter(x => x !== c); } };
const makeAnchor = () => ({
    x: 0, y: 0, w: 1, h: 1,
    set_position(x, y) { this.x = x; this.y = y; },
    set_size(w, h) { this.w = w; this.h = h; },
    get_parent() { return fakeUiGroup; },
    destroy() { anchorDestroyed = true; },
});
let pillX = 900;
const pill = {
    has_style_class_name(cls) { return cls === 'sadeem-bar-start-pill'; },
    get_transformed_position() { return [pillX, 720]; },
    get_transformed_size() { return [48, 48]; },
};
const sButton = {
    get_parent() { return pill; },
    get_transformed_position() { return [pillX + 11, 731]; },
    get_transformed_size() { return [26, 26]; },
};
const bp = {
    x: 0, y: 0, w: 0, h: 0,
    set_position(x, y) { this.x = x; this.y = y; },
    set_size(w, h) { this.w = w; this.h = h; },
    setPosition(src, align) { lastSrc = src; lastAlign = align; },
};
const orig = bp.setPosition;
const restore = installBoxPointerPlacementHook(bp, () => ({
    mode,
    isRtl,
    monitor: { x: 0, y: 0, width: 1366, height: 768 },
    menuW: mode === 'classic' ? 700 : 860,
}), sButton, fakeUiGroup, makeAnchor);

for (const m of ['grid', 'compact']) {
    mode = m;
    isRtl = false;
    bp.setPosition(sButton, 0.0);
    if (lastSrc === sButton || lastAlign !== 0.5 || lastSrc.x !== 683 || lastSrc.y !== 720)
        throw new Error(`Center anchor mismatch for ${m}: x=${lastSrc?.x}, y=${lastSrc?.y}, align=${lastAlign}`);
}
for (const m of ['board', 'classic']) {
    mode = m;
    const menuW = m === 'classic' ? 700 : 860;
    pillX = 900;
    isRtl = true;
    bp.setPosition(sButton, 0.0);
    const expectedRtlX = Math.round(900 + 48 - menuW / 2);
    if (lastSrc === sButton || lastAlign !== 0.5 || lastSrc.x !== expectedRtlX || lastSrc.y !== 720)
        throw new Error(`RTL corner anchor mismatch for ${m}: x=${lastSrc?.x} expected=${expectedRtlX}, y=${lastSrc?.y}, align=${lastAlign}`);

    pillX = 100;
    isRtl = false;
    bp.setPosition(pill, 0.0);
    const expectedLtrX = Math.round(100 + menuW / 2);
    if (lastSrc === pill || lastAlign !== 0.5 || lastSrc.x !== expectedLtrX || lastSrc.y !== 720)
        throw new Error(`LTR corner anchor mismatch for ${m}: x=${lastSrc?.x} expected=${expectedLtrX}, y=${lastSrc?.y}, align=${lastAlign}`);
}
// Monitor-edge clamp keeps anchor inside [m.x + menuW/2, m.x + m.width - menuW/2]
mode = 'board';
pillX = 800;
isRtl = true;
bp.setPosition(sButton, 0.0);
if (lastSrc.x !== 430)
    throw new Error(`RTL monitor clamp mismatch: x=${lastSrc.x} expected=430`);
mode = 'fullscreen';
bp.setPosition(sButton, 0.5);
if (lastAlign !== 0.0 || bp.w !== 1366)
    throw new Error(`Fullscreen mismatch: align=${lastAlign}, w=${bp.w}`);
restore();
if (bp.setPosition !== orig || !anchorDestroyed)
    throw new Error('BoxPointer setPosition or anchor was not cleaned up');
print('OK_V120_ANCHOR');
"""
        with tempfile.NamedTemporaryFile("w", suffix=".mjs", delete=False, encoding="utf-8") as tf:
            tf.write(js_code)
            tmp_mjs = tf.name
        try:
            out = subprocess.check_output(["gjs", "-m", tmp_mjs], text=True)
        finally:
            Path(tmp_mjs).unlink(missing_ok=True)
        self.assertIn("OK_V120_ANCHOR", out)

        usable = 860 - 84
        tile_w, gap = 94, 6
        cols = max(4, min(8, (usable + gap) // (tile_w + gap)))
        self.assertEqual(cols, 7)
        self.assertLessEqual(cols * tile_w + (cols - 1) * gap + 32, 860 - 60)

    def test_phase1_critical_and_high_fixes(self):
        from pathlib import Path
        ext_dir = Path(__file__).resolve().parent.parent / "usr/share/gnome-shell/extensions/sadeem-menu@sadeem.os"
        mu_src = (ext_dir / "menuUI.js").read_text(encoding="utf-8")
        lv_src = (ext_dir / "layoutViews.js").read_text(encoding="utf-8")
        rm_src = (ext_dir / "resizeManager.js").read_text(encoding="utf-8")
        ctx_src = (ext_dir / "contextMenu.js").read_text(encoding="utf-8")

        # 1. menuUI.js strict line budget & Phase 1 state fixes
        self.assertLess(len(mu_src.splitlines()), 450)
        m_search = re.search(r"    _onSearchChanged\(overrideText[\s\S]*?\n    \}", mu_src)
        self.assertIsNotNone(m_search)
        self.assertIn("this._layoutDirty = true;", m_search.group(0))
        self.assertIn("this._activeSearchText === trimmed", m_search.group(0).split(".catch(")[1])

        m_inst = re.search(r"markInstalledChanged\(\)\s*\{([\s\S]*?)\n    \}", mu_src)
        self.assertIsNotNone(m_inst)
        self.assertIn("this._layoutDirty = true;", m_inst.group(1))
        self.assertIn("this._layeredQueried = false;", m_inst.group(1))

        m_open = re.search(r"_onMenuOpened\(\)\s*\{([\s\S]*?)\n    \}", mu_src)
        self.assertIsNotNone(m_open)
        self.assertIn("wa.width", m_open.group(1))
        self.assertIn("wa.height", m_open.group(1))

        m_close = re.search(r"_onMenuClosed\(\)\s*\{([\s\S]*?)\n    \}", mu_src)
        self.assertIsNotNone(m_close)
        self.assertIn("this._focusIdleId", m_close.group(1))

        self.assertIn("getLayoutMode: () => this._getMenuLayout()", mu_src)
        self.assertIn("getResizeLimitsForLayout", mu_src)

        # 2. layoutViews.js uses fRes.gicon || fRes.icon for file search icons
        self.assertIn("fRes.gicon || fRes.icon", lv_src)
        self.assertNotIn("gicon: fRes.icon", lv_src)

        # 3. contextMenu.js picks booted deployment and verifies uninstaller binary
        self.assertIn("data?.deployments?.find(d => d?.booted) || data?.deployments?.[0]", ctx_src)
        self.assertIn("hasUninstallerBinary", ctx_src)
        self.assertIn("GLib.FileTest.IS_EXECUTABLE", ctx_src)
        m_can = re.search(r"export function canUninstallApp\([\s\S]*?\n\}", ctx_src)
        self.assertIsNotNone(m_can)
        self.assertIn("!hasUninstallerBinary()", m_can.group(0))

        # 4. Live GJS checks for resizeManager grid/board limits & appData Store/Settings fixes
        self.assertIn("getResizeLimitsForLayout", rm_src)
        gjs_script = f"""
        import * as ResizeMgr from 'file://{os.path.join(MENU_DIR, "resizeManager.js")}';
        import * as AppData from 'file://{os.path.join(MENU_DIR, "appData.js")}';
        import * as TileLayout from 'file://{os.path.join(MENU_DIR, "tileLayout.js")}';

        // Resize limits match GSettings schema for grid vs board
        const gridFull = ResizeMgr.getResizeLimitsForLayout('grid', null);
        if (gridFull.minW !== 480 || gridFull.maxW !== 1800 || gridFull.minH !== 360 || gridFull.maxH !== 1100 ||
            gridFull.widthKey !== 'grid-width' || gridFull.heightKey !== 'grid-height')
            throw new Error('Grid schema bounds mismatch: ' + JSON.stringify(gridFull));

        const gridWa = ResizeMgr.getResizeLimitsForLayout('grid', {{ width: 1366, height: 768 }});
        if (gridWa.minW !== 480 || gridWa.maxW !== 1346 || gridWa.minH !== 360 || gridWa.maxH !== 748)
            throw new Error('Grid workArea bounds mismatch: ' + JSON.stringify(gridWa));

        const boardFull = ResizeMgr.getResizeLimitsForLayout('board', null);
        if (boardFull.minW !== 440 || boardFull.maxW !== 1800 || boardFull.minH !== 380 || boardFull.maxH !== 1020 ||
            boardFull.widthKey !== 'menu-width' || boardFull.heightKey !== 'menu-height')
            throw new Error('Board schema bounds mismatch: ' + JSON.stringify(boardFull));

        // appData: removing Store/Settings persists in excluded_apps and does not re-pin
        const records = [
            {{ id: 'org.sadeem.Store.desktop', name: 'Sadeem Store', categories: ['System'] }},
            {{ id: 'org.sadeem.System.desktop', name: 'Sadeem Settings', categories: ['Settings'] }},
            {{ id: 'org.gnome.Nautilus.desktop', name: 'Files', categories: ['System'] }},
        ];
        let json = AppData.mutateLayoutRemoveLooseApp('{{}}', {{
            appId: 'org.sadeem.Store.desktop',
            records,
            autoCategorize: true,
        }});
        let model = AppData.computeTileBoardModel({{ records, layoutJson: json, autoCategorize: true }});
        if (model.items.some(it => it.type === 'app' && it.id === 'org.sadeem.Store.desktop'))
            throw new Error('Removed Store app was re-injected on materializeBoardConfig');
        if (!model.config.excluded_apps.includes('org.sadeem.Store.desktop'))
            throw new Error('Removed Store app missing from excluded_apps');

        // Re-pinning clears excluded_apps
        json = AppData.mutateLayoutPlaceBoardItem(json, {{
            itemType: 'app',
            itemId: 'org.sadeem.Store.desktop',
            targetCol: 0,
            targetRow: 0,
            records,
            autoCategorize: true,
        }});
        model = AppData.computeTileBoardModel({{ records, layoutJson: json, autoCategorize: true }});
        if (!model.items.some(it => it.type === 'app' && it.id === 'org.sadeem.Store.desktop'))
            throw new Error('Re-pinned Store app did not reappear');

        // appData: firstFreeRow0Col skips group cards occupying Row 0 (e.g. 2x2 group at col=0, row=0)
        const groupRow0Layout = JSON.stringify({{
            version: 2,
            board_initialized: true,
            board_items: [
                {{ type: 'group', id: 'custom_1', name: 'Custom', cardSize: '2x2', col: 0, row: 0, apps: [{{ id: 'org.gnome.Nautilus.desktop' }}] }},
            ],
            removed_groups: [],
            excluded_apps: [],
            excluded_from_group: {{}},
            next_group_counter: 2,
        }});
        const row0Model = AppData.computeTileBoardModel({{ records, layoutJson: groupRow0Layout, autoCategorize: false }});
        const storeItem = row0Model.items.find(it => it.type === 'app' && it.id === 'org.sadeem.Store.desktop');
        const sysItem = row0Model.items.find(it => it.type === 'app' && it.id === 'org.sadeem.System.desktop');
        if (!storeItem || !sysItem || storeItem.col < 2 || sysItem.col < 2 || storeItem.col === sysItem.col)
            throw new Error('Row 0 group card collision detected: ' + JSON.stringify({{ storeItem, sysItem }}));

        // Moving Store into a custom group must not duplicate it back as a loose row-0 app
        const groupedStoreJson = AppData.mutateLayoutAddAppToGroupItem(groupRow0Layout, {{
            targetGroupId: 'custom_1',
            appId: 'org.sadeem.Store.desktop',
            removeLoose: true,
            records,
            autoCategorize: false,
        }});
        const groupedModel = AppData.computeTileBoardModel({{ records, layoutJson: groupedStoreJson, autoCategorize: false }});
        if (groupedModel.items.some(it => it.type === 'app' && it.id === 'org.sadeem.Store.desktop'))
            throw new Error('Store moved into group was duplicated as loose app');

        print('PHASE1_FIXES_OK');
        """
        res = _run_gjs_script(gjs_script)
        self.assertEqual(res.returncode, 0, f"GJS Phase 1 test failed:\n{res.stderr}\n{res.stdout}")
        self.assertIn("PHASE1_FIXES_OK", res.stdout)

    def test_phase2_search_arabic_rtl_and_light_surface_fixes(self):
        from pathlib import Path
        ext_dir = Path(__file__).resolve().parent.parent / "usr/share/gnome-shell/extensions/sadeem-menu@sadeem.os"
        mu_src = (ext_dir / "menuUI.js").read_text(encoding="utf-8")
        lv_src = (ext_dir / "layoutViews.js").read_text(encoding="utf-8")
        bs_src = (ext_dir / "bottomStrip.js").read_text(encoding="utf-8")
        css_src = (ext_dir / "stylesheet.css").read_text(encoding="utf-8")

        # 1. layoutViews.js: ellipsize & single_line_mode for app & file labels + vadjustment scroll
        m_rsearch = re.search(r"    renderSearch\([\s\S]*?\n    \}", lv_src)
        self.assertIsNotNone(m_rsearch)
        self.assertGreaterEqual(m_rsearch.group(0).count("Pango.EllipsizeMode.END"), 3)
        self.assertGreaterEqual(m_rsearch.group(0).count("single_line_mode = true"), 3)
        m_sel = re.search(r"    _setSelectedSearchIndex\([\s\S]*?\n    \}", lv_src)
        self.assertIsNotNone(m_sel)
        self.assertIn("vadjustment", m_sel.group(0))
        self.assertIn("adj.value", m_sel.group(0))

        # 2. menuUI.js: < 450 lines, clear _searchEntry on menu-layout change, watch favorite-apps
        self.assertLess(len(mu_src.splitlines()), 450)
        self.assertIn("if (k === 'menu-layout')", mu_src)
        self.assertIn("this._searchEntry?.get_text()) this._searchEntry.set_text('')", mu_src)
        self.assertIn("changed::favorite-apps", mu_src)
        self.assertIn("this._shellFavSettings.disconnect(this._favSigId)", mu_src)

        # 3. bottomStrip.js: RTL scroll anchoring + cleanup
        self.assertIn("_anchorStripRtl", bs_src)
        self.assertIn("computeRtlAnchoredScrollValue", bs_src)
        self.assertIn("_clearRtlScrollIdle", bs_src)

        # 4. stylesheet.css: light-surface overrides for transparent-white elements
        for cls in [
            ".sadeem-empty-group-dropzone",
            ".sadeem-context-sep",
            ".sadeem-context-sub-box",
            ".sadeem-context-size-chip",
            ".sadeem-menu-prompt-bar",
            ".sadeem-menu-power-btn",
        ]:
            self.assertIn(f".sadeem-surface-light {cls}", css_src)

        # 5. Live GJS checks for Arabic normalization in sidebarView & searchEngine + XBEL merge
        gjs_script = f"""
        import * as Sidebar from 'file://{os.path.join(MENU_DIR, "sidebarView.js")}';
        import * as SearchEngine from 'file://{os.path.join(MENU_DIR, "searchEngine.js")}';

        if (Sidebar.normalizeLetterBucket('ٱلبرنامج') !== 'أ')
            throw new Error('Alef wasla bucket mismatch');
        if (Sidebar.normalizeLetterBucket('ءشي') !== 'أ')
            throw new Error('Standalone hamza bucket mismatch');
        if (Sidebar.normalizeLetterBucket('ؤمن') !== 'و')
            throw new Error('Waw hamza bucket mismatch');
        if (Sidebar.normalizeLetterBucket('ئيم') !== 'ي')
            throw new Error('Yeh hamza bucket mismatch');

        if (SearchEngine.normalizeSearchText('سؤال') !== 'سوال')
            throw new Error('normalizeSearchText failed on ؤ');
        if (SearchEngine.normalizeSearchText('طائرة') !== 'طايره')
            throw new Error('normalizeSearchText failed on ئ/ة');
        if (SearchEngine.normalizeSearchText('قراءة') !== SearchEngine.normalizeSearchText('قراة'))
            throw new Error('normalizeSearchText failed on ء');

        const recs = [
            {{ id: 'calc.desktop', name: 'حاسبة', description: 'آلة حاسبة' }},
            {{ id: 'q.desktop', name: 'سؤال وجواب', description: '' }},
            {{ id: 'addr.desktop', name: 'العنوان الرئيسي', description: '' }},
        ];
        const calcRes = SearchEngine.searchAppRecords(recs, 'الحاسبة', 10);
        if (calcRes.length !== 1 || calcRes[0].id !== 'calc.desktop')
            throw new Error('Definite article ال search failed: ' + JSON.stringify(calcRes));

        const qRes = SearchEngine.searchAppRecords(recs, 'سوال', 10);
        if (qRes.length !== 1 || qRes[0].id !== 'q.desktop')
            throw new Error('Hamza variant search failed: ' + JSON.stringify(qRes));

        const falsePos = SearchEngine.searchAppRecords(recs, 'ألوان', 10);
        if (falsePos.length !== 0)
            throw new Error('Definite article search caused false positive: ' + JSON.stringify(falsePos));

        const merged = SearchEngine.mergeFileSearchResults(
            [{{ uri: 'file:///home/u/doc.pdf', id: 'file:///home/u/doc.pdf', name: 'doc.pdf', source: 'nautilus' }}],
            [
                {{ uri: 'file:///home/u/doc.pdf', id: 'file:///home/u/doc.pdf', name: 'doc.pdf', source: 'recent' }},
                {{ uri: 'file:///home/u/notes.txt', id: 'file:///home/u/notes.txt', name: 'notes.txt', source: 'recent' }},
            ],
            6
        );
        if (merged.length !== 2 || merged[0].source !== 'nautilus' || merged[1].name !== 'notes.txt')
            throw new Error('mergeFileSearchResults deduplication mismatch: ' + JSON.stringify(merged));

        print('PHASE2_FIXES_OK');
        """
        res = _run_gjs_script(gjs_script)
        self.assertEqual(res.returncode, 0, f"GJS Phase 2 test failed:\n{res.stderr}\n{res.stdout}")
        self.assertIn("PHASE2_FIXES_OK", res.stdout)

    def test_v126_external_app_grouping_modal_drag_fullscreen_and_classic_search(self):
        ext_dir = os.path.join(REPO_ROOT, "usr/share/gnome-shell/extensions/sadeem-menu@sadeem.os")
        with open(os.path.join(ext_dir, "menuUI.js"), "r", encoding="utf-8") as f:
            ui_src = f.read()
        with open(os.path.join(ext_dir, "groupModal.js"), "r", encoding="utf-8") as f:
            gm_src = f.read()
        with open(os.path.join(ext_dir, "layoutViews.js"), "r", encoding="utf-8") as f:
            lv_src = f.read()
        with open(os.path.join(ext_dir, "resizeManager.js"), "r", encoding="utf-8") as f:
            rm_src = f.read()

        # Keep menuUI.js under 450 lines & verify gKey arrowSide, theme parity, classic search restore, layoutView destroy
        self.assertLess(len(ui_src.splitlines()), 450)
        self.assertIn("St.Side.TOP ? 1 : 0", ui_src)
        self.assertIn("s === 'prefer-light' || s === 'default'", ui_src)
        self.assertIn("restoreClassicAppsList", ui_src)
        self.assertIn("this._layoutView, this._resizeOverlay", ui_src)
        self.assertIn("dragManager = null", gm_src)
        self.assertIn("'group-modal-app'", gm_src)
        self.assertIn("widthMult = layoutMode === 'grid' ? 2 : 1", rm_src)
        self.assertIn("restoreClassicAppsList(", lv_src)

        with open(os.path.join(ext_dir, "contextMenu.js"), "r", encoding="utf-8") as f:
            ctx_src = f.read()
        self.assertIn("low.startsWith('sadeem-box-')", ctx_src)
        self.assertIn("low.startsWith('sadeem-ubuntu-')", ctx_src)
        self.assertIn("low.startsWith('sadeem-davinci-')", ctx_src)

        gjs_script = f"""
        import * as AppData from 'file://{os.path.join(MENU_DIR, "appData.js")}';
        import * as TileLayout from 'file://{os.path.join(MENU_DIR, "tileLayout.js")}';

        // 1. OpenCode (sadeem-box-*) and Sadeem Store user apps MUST NOT enter 'sadeem' smart group or classic category
        const opencode = {{
            id: 'sadeem-box-ai.opencode.desktop.desktop',
            name: 'OpenCode',
            untranslatedName: 'OpenCode',
            categories: ['Development'],
            exec: '/usr/bin/distrobox-enter -n sadeem-box -- /opt/OpenCode/ai.opencode %U',
            filename: '/home/u/.local/share/applications/sadeem-box-ai.opencode.desktop.desktop',
        }};
        const artcraft = {{
            id: 'artcraft-launcher.desktop',
            name: 'ArtCraft',
            untranslatedName: 'ArtCraft',
            categories: ['Graphics'],
            exec: '/home/u/.local/share/sadeem-store/apps/artcraft/ArtCraft.AppImage',
            filename: '/home/u/.local/share/applications/artcraft-launcher.desktop',
        }};
        const gallery = {{
            id: 'org.sadeem.Gallery.desktop',
            name: 'Sadeem Gallery',
            untranslatedName: 'Sadeem Gallery',
            categories: ['Graphics'],
            exec: '/usr/bin/sadeem-gallery',
            filename: '/usr/share/applications/org.sadeem.Gallery.desktop',
        }};
        if (AppData.classifySmartGroup(opencode).includes('sadeem'))
            throw new Error('OpenCode must not be classified into sadeem smart group');
        if (AppData.classifySmartGroup(artcraft).includes('sadeem'))
            throw new Error('Store external app must not be classified into sadeem smart group');
        if (!AppData.classifySmartGroup(gallery).includes('sadeem'))
            throw new Error('Native Sadeem Gallery must stay in sadeem smart group');
        if (AppData.classifyClassicCategory(opencode) !== 'development')
            throw new Error('OpenCode classic category should be development, got ' + AppData.classifyClassicCategory(opencode));

        // Reconcile evicts previously saved OpenCode from 'sadeem' group
        const cfg = {{
            version: 2,
            board_items: [{{
                type: 'group',
                id: 'sadeem',
                name: null,
                cardSize: '2x2',
                col: 0,
                row: 0,
                apps: [{{ id: gallery.id }}, {{ id: opencode.id }}, {{ id: artcraft.id }}],
            }}],
            excluded_smart_apps: {{}},
            excluded_global_apps: [],
        }};
        const model = AppData.computeTileBoardModel({{
            records: [gallery, opencode, artcraft],
            layoutJson: JSON.stringify(cfg),
            autoCategorize: true,
            disabledSmartGroups: [],
        }});
        const sGrp = model.allGroups.find(g => g.id === 'sadeem');
        const sIds = (sGrp?.apps || []).map(a => a.id);
        if (sIds.includes(opencode.id) || sIds.includes(artcraft.id) || !sIds.includes(gallery.id))
            throw new Error('computeTileBoardModel failed to evict external apps from sadeem group: ' + JSON.stringify(sIds));

        print('V126_MENU_FIXES_OK');
        """
        res = _run_gjs_script(gjs_script)
        self.assertEqual(res.returncode, 0, f"GJS v1.2.6 test failed:\n{res.stderr}\n{res.stdout}")
        self.assertIn("V126_MENU_FIXES_OK", res.stdout)

        # 2. Fullscreen uses full 100% monitor height (Option B) & top-edge ty===0 does NOT fall back to bottom
        self.assertIn("totalHeight: Math.max(480, monH),", lv_src)
        self.assertIn("this.set_size?.(res.monitor.width, Math.max(480, res.monitor.height));", lv_src)
        self.assertIn("this.menu.actor.set_size?.(m.width, Math.max(480, m.height));", ui_src)
        patch_src = lv_src[lv_src.index("export function installBoxPointerPlacementHook"):lv_src.index("export function computeLayoutGeometry")].replace("export function ", "function ")
        top_js = patch_src + """
let lastSrc = null;
const bp = {
    _arrowSide: 0,
    setPosition(src, align) { lastSrc = src; },
    get_preferred_size() { return [0, 0, 700, 600]; },
};
const topBtn = {
    mapped: true,
    get_transformed_position() { return [120, 0]; },
    get_transformed_size() { return [48, 0]; },
};
const restore = installBoxPointerPlacementHook(
    bp,
    () => ({ mode: 'classic', menuW: 700, isRtl: false, monitor: { x: 0, y: 0, width: 1920, height: 1080 } }),
    topBtn,
    { add_child() {}, remove_child() {} },
    () => ({
        x: 0, y: 0, w: 0, h: 0,
        set_position(x, y) { this.x = x; this.y = y; },
        set_size(w, h) { this.w = w; this.h = h; },
        destroy() {},
    }),
);
bp.setPosition(topBtn, 0.0);
if (!lastSrc || lastSrc.y !== 0)
    throw new Error('Top-edge ty===0 fell back away from y=0: ' + JSON.stringify(lastSrc));
restore();
print('TOP_EDGE_ANCHOR_OK');
"""
        top_res = _run_gjs_script(top_js)
        self.assertEqual(top_res.returncode, 0, f"Top-edge anchor GJS test failed:\n{top_res.stderr}\n{top_res.stdout}")
        self.assertIn("TOP_EDGE_ANCHOR_OK", top_res.stdout)

    def test_v128_fullscreen_reposition_hook_prevents_offscreen_shift(self):
        from pathlib import Path
        ext_dir = Path(__file__).resolve().parent.parent / "usr/share/gnome-shell/extensions/sadeem-menu@sadeem.os"
        lv_src = (ext_dir / "layoutViews.js").read_text(encoding="utf-8")
        ui_src = (ext_dir / "menuUI.js").read_text(encoding="utf-8")

        self.assertLess(len(ui_src.splitlines()), 450)
        self.assertIn("_sadeemOrigReposition", lv_src)
        self.assertIn("set_child_above_sibling?.(this.menu.actor, null)", ui_src)

        patch_src = lv_src[lv_src.index("export function installBoxPointerPlacementHook"):lv_src.index("export function computeLayoutGeometry")].replace("export function ", "function ")
        fs_js = patch_src + """
let pos = { x: -999, y: -999, w: 0, h: 0 };
let lastAnchor = null;
const bp = {
    _arrowSide: 2, // St.Side.BOTTOM
    translation_x: 12,
    translation_y: -40,
    set_position(x, y) { pos.x = x; pos.y = y; },
    set_size(w, h) { pos.w = w; pos.h = h; },
    _reposition(src, align) {
        // Simulate GNOME BoxPointer shoving BOTTOM-anchored popup off-screen above y=0 if anchor was (0,0)
        pos.x = src.x;
        pos.y = src.y - 1080;
    },
    setPosition(src, align) {
        lastAnchor = src;
        this._reposition(src, align);
    },
};
const restore = installBoxPointerPlacementHook(
    bp,
    () => ({ mode: 'fullscreen', menuW: 1920, isRtl: true, monitor: { x: 0, y: 0, width: 1920, height: 1080 } }),
    null,
    { add_child() {}, remove_child() {} },
    () => ({
        x: 0, y: 0, w: 0, h: 0,
        set_position(x, y) { this.x = x; this.y = y; },
        set_size(w, h) { this.w = w; this.h = h; },
        destroy() {},
    }),
);
bp.setPosition(null, 0.0);
if (pos.x !== 0 || pos.y !== 0 || pos.w !== 1920 || pos.h !== 1080 || bp.translation_y !== 0)
    throw new Error('Fullscreen setPosition failed: ' + JSON.stringify({ pos, ty: bp.translation_y, lastAnchor }));
if (!lastAnchor || lastAnchor.y !== 1080 || lastAnchor.h !== 0)
    throw new Error('Fullscreen BOTTOM anchor wrong: ' + JSON.stringify(lastAnchor));
// Simulate subsequent allocation calling _reposition directly
bp._reposition(lastAnchor, 0.0);
if (pos.x !== 0 || pos.y !== 0 || pos.w !== 1920 || pos.h !== 1080)
    throw new Error('Fullscreen _reposition drifted offscreen: ' + JSON.stringify(pos));
restore();
if (bp._sadeemOrigReposition || bp._sadeemOrigSetPosition)
    throw new Error('Hook cleanup left patched refs');
print('FULLSCREEN_REPOSITION_OK');
"""
        fs_res = _run_gjs_script(fs_js)
        self.assertEqual(fs_res.returncode, 0, f"Fullscreen reposition GJS test failed:\n{fs_res.stderr}\n{fs_res.stdout}")
        self.assertIn("FULLSCREEN_REPOSITION_OK", fs_res.stdout)

    def test_v129_layout_switch_rejects_stale_preferred_width_and_resyncs_reposition(self):
        from pathlib import Path
        ext_dir = Path(__file__).resolve().parent.parent / "usr/share/gnome-shell/extensions/sadeem-menu@sadeem.os"
        lv_src = (ext_dir / "layoutViews.js").read_text(encoding="utf-8")
        ui_src = (ext_dir / "menuUI.js").read_text(encoding="utf-8")

        self.assertLess(len(ui_src.splitlines()), 450)
        self.assertIn("Math.abs(natW - targetW) <= 56", lv_src)

        patch_src = lv_src[lv_src.index("export function installBoxPointerPlacementHook"):lv_src.index("export function computeLayoutGeometry")].replace("export function ", "function ")
        sw_js = patch_src + """
let stalePrefW = 1920; // Stale width left over from fullscreen before board renders
let lastRepositionSrc = null;
const pill = {
    has_style_class_name(cls) { return cls === 'sadeem-bar-start-pill'; },
    get_transformed_position() { return [1250, 816]; },
    get_transformed_size() { return [48, 48]; },
};
const bp = {
    _arrowSide: 2,
    get_preferred_size() { return [0, 0, stalePrefW, 765]; },
    _reposition(src, align) { lastRepositionSrc = src; },
    setPosition(src, align) { this._reposition(src, align); },
};
const restore = installBoxPointerPlacementHook(
    bp,
    () => ({ mode: 'board', menuW: 1140, isRtl: true, monitor: { x: 0, y: 0, width: 1536, height: 864 } }),
    pill,
    { add_child() {}, remove_child() {} },
    () => ({
        x: 0, y: 0, w: 0, h: 0,
        set_position(x, y) { this.x = x; this.y = y; },
        set_size(w, h) { this.w = w; this.h = h; },
        destroy() {},
    }),
);
// 1. First open right after switching from fullscreen (stalePrefW = 1920): must reject 1920 and use menuW=1140!
bp.setPosition(pill, 0.0);
const expectedFirstX = Math.round(1250 + 48 - 1140 / 2); // 728
if (!lastRepositionSrc || lastRepositionSrc.x !== expectedFirstX)
    throw new Error('Stale fullscreen width leaked into board anchor: got ' + lastRepositionSrc?.x + ' expected ' + expectedFirstX);
// 2. Next allocation pass once real BoxPointer preferred width (1164) is ready: _reposition resyncs anchor cleanly!
stalePrefW = 1164;
bp._reposition(lastRepositionSrc, 0.5);
const expectedSettledX = Math.round(1250 + 48 - 1164 / 2); // 716
if (lastRepositionSrc.x !== expectedSettledX)
    throw new Error('Board _reposition failed to resync anchor: got ' + lastRepositionSrc.x + ' expected ' + expectedSettledX);
restore();
print('LAYOUT_SWITCH_ANCHOR_OK');
"""
        sw_res = _run_gjs_script(sw_js)
        self.assertEqual(sw_res.returncode, 0, f"Layout-switch anchor GJS test failed:\n{sw_res.stderr}\n{sw_res.stdout}")
        self.assertIn("LAYOUT_SWITCH_ANCHOR_OK", sw_res.stdout)

    def test_v1211_gnome51_allocation_box_reposition_ltr_rtl_all_layouts_and_keypress_safety(self):
        from pathlib import Path
        ext_dir = Path(__file__).resolve().parent.parent / "usr/share/gnome-shell/extensions/sadeem-menu@sadeem.os"
        lv_src = (ext_dir / "layoutViews.js").read_text(encoding="utf-8")
        ui_src = (ext_dir / "menuUI.js").read_text(encoding="utf-8")

        self.assertLess(len(ui_src.splitlines()), 450)
        self.assertIn("_onSadeemMenuKeyPress(", ui_src)
        self.assertNotIn("_onMenuKeyPress(", ui_src)

        patch_src = lv_src[lv_src.index("export function installBoxPointerPlacementHook"):lv_src.index("export function computeLayoutGeometry")].replace("export function ", "function ")
        g51_js = patch_src + """
// Simulate REAL GNOME 51 Clutter.ActorBox where .contains(x, y) THROWS when called with 1 arg!
class FakeActorBox {
    constructor() { this.x1 = 0; this.y1 = 0; this.w = 0; this.h = 0; }
    set_origin(x, y) { this.x1 = x; this.y1 = y; }
    set_size(w, h) { this.w = w; this.h = h; }
    contains(x, y) {
        if (arguments.length < 2)
            throw new Error('Too few arguments to method Clutter.ActorBox.contains: expected 2, got ' + arguments.length);
        return false;
    }
}
let mode = 'grid';
let isRtl = false;
let menuW = 860, menuH = 540;
let pillX = 584, pillY = 1020; // English LTR Archipelago S-button on 1920x1080
let lastSetPosSrc = null, lastSetPosAlign = null;
const pill = {
    mapped: true,
    has_style_class_name(cls) { return cls === 'sadeem-bar-start-pill'; },
    contains(c) { return c === sButton; },
    get_transformed_position() { return [pillX, pillY]; },
    get_transformed_size() { return [32, 44]; },
};
const sButton = {
    mapped: true,
    get_parent() { return pill; },
    get_transformed_position() { return [pillX, pillY]; },
    get_transformed_size() { return [32, 44]; },
};
const fakeParent = {
    transform_stage_point(sx, sy) { return [true, sx, sy]; },
    get_parent() { return null; },
};
const bp = {
    _arrowSide: 2, // St.Side.BOTTOM
    _sourceActor: sButton,
    _arrowAlignment: 0.0,
    translation_x: 0,
    translation_y: 0,
    get_parent() { return fakeParent; },
    get_theme_node() { return { get_length(n) { return n === '-boxpointer-gap' ? 6 : 0; } }; },
    get_preferred_size() { return [0, 0, menuW, menuH]; },
    set_position() {},
    set_size() {},
    setPosition(src, align) {
        this._sourceActor = src;
        this._arrowAlignment = align;
        lastSetPosSrc = src;
        lastSetPosAlign = align;
    },
    _reposition(allocationBox) {
        // Real GNOME 51 _reposition takes ONLY allocationBox!
        if (!(allocationBox instanceof FakeActorBox))
            throw new Error('Expected FakeActorBox in origReposition, got ' + typeof allocationBox);
        // Simulate stale BoxPointer calculation before our override
        allocationBox.set_origin(168, 470);
    },
};
const restore = installBoxPointerPlacementHook(
    bp,
    () => ({ mode, isRtl, menuW, menuH, monitor: { x: 0, y: 0, width: 1920, height: 1080 } }),
    sButton,
    { add_child() {}, remove_child() {} },
    () => ({
        x: 0, y: 0, w: 1, h: 1,
        set_position(x, y) { this.x = x; this.y = y; },
        set_size(w, h) { this.w = w; this.h = h; },
        destroy() {},
    }),
);

// 1. Reproduce the EXACT bug sequence: _reposition(FakeActorBox) -> then setPosition(sButton, 0.5) -> then _reposition(FakeActorBox)!
for (const rtl of [false, true]) {
    isRtl = rtl;
    pillX = rtl ? 1304 : 584;
    for (const m of ['grid', 'compact']) {
        mode = m;
        menuW = m === 'grid' ? 860 : 660;
        menuH = 540;
        bp.setPosition(pill, 0.0);
        const box1 = new FakeActorBox();
        bp._reposition(box1);
        // Now mimic menuUI._syncFullscreenPlacement calling setPosition(sButton, 0.5) AFTER _reposition!
        bp.setPosition(sButton, 0.5);
        if (lastSetPosSrc === sButton)
            throw new Error(`externalRef corrupted by ActorBox! Fell back to sButton in ${m} rtl=${rtl}`);
        const box2 = new FakeActorBox();
        bp._reposition(box2);
        const expectedCenterX = Math.round((1920 - menuW) / 2);
        const expectedY = 1020 - menuH - 6;
        if (box2.x1 !== expectedCenterX || box2.y1 !== expectedY)
            throw new Error(`Centered layout ${m} (rtl=${rtl}) drifted: got (${box2.x1},${box2.y1}) expected (${expectedCenterX},${expectedY})`);
    }
    for (const m of ['board', 'classic']) {
        mode = m;
        menuW = m === 'board' ? 1140 : 680;
        menuH = 600;
        bp.setPosition(pill, 0.0);
        const box = new FakeActorBox();
        bp._reposition(box);
        const expectedX = rtl ? (pillX + 32 - menuW) : pillX;
        if (box.x1 !== expectedX)
            throw new Error(`Anchored layout ${m} (rtl=${rtl}) misaligned: got ${box.x1} expected ${expectedX}`);
    }
    // Fullscreen covers full monitor at (0,0)
    mode = 'fullscreen';
    menuW = 1920; menuH = 1080;
    const fsBox = new FakeActorBox();
    bp._reposition(fsBox);
    if (fsBox.x1 !== 0 || fsBox.y1 !== 0 || fsBox.w !== 1920 || fsBox.h !== 1080)
        throw new Error(`Fullscreen allocation mismatch (rtl=${rtl}): ` + JSON.stringify(fsBox));
}

// 2. Top bar positioning places menu cleanly below top bar!
bp._arrowSide = 0; // St.Side.TOP
pillY = 0;
isRtl = false;
mode = 'grid';
menuW = 860; menuH = 540;
const topBox = new FakeActorBox();
bp._reposition(topBox);
if (topBox.x1 !== 530 || topBox.y1 !== 50)
    throw new Error(`Top-bar grid mismatch: got (${topBox.x1},${topBox.y1}) expected (530,50)`);

restore();
print('GNOME51_ALLOCBOX_ALL_LAYOUTS_OK');
"""
        g51_res = _run_gjs_script(g51_js)
        self.assertEqual(g51_res.returncode, 0, f"GNOME 51 ActorBox test failed:\n{g51_res.stderr}\n{g51_res.stdout}")
        self.assertIn("GNOME51_ALLOCBOX_ALL_LAYOUTS_OK", g51_res.stdout)

    def test_phase_d2_unified_menu_motion(self):
        motion_path = os.path.join(MENU_DIR, "motion.js")
        self.assertTrue(os.path.isfile(motion_path), "motion.js must exist in sadeem-menu")

        with open(os.path.join(REPO_ROOT, "sadeem-menu.spec"), "r", encoding="utf-8") as f:
            self.assertIn("motion.js", f.read(), "sadeem-menu.spec must package motion.js")

        with open(os.path.join(MENU_DIR, "menuUI.js"), "r", encoding="utf-8") as f:
            ui_src = f.read()
        self.assertIn("Motion.installMenuPopupMotion", ui_src)
        self.assertIn("Motion.crossfadeViewActor", ui_src)
        self.assertIn("_restorePopupMotion", ui_src)

        with open(os.path.join(MENU_DIR, "groupModal.js"), "r", encoding="utf-8") as f:
            gm_src = f.read()
        self.assertIn("Motion.animateModalEnter", gm_src)
        self.assertIn("Motion.animateModalExit", gm_src)

        with open(os.path.join(MENU_DIR, "contextMenu.js"), "r", encoding="utf-8") as f:
            cm_src = f.read()
        self.assertIn("Motion.animateContextEnter", cm_src)
        self.assertIn("Motion.animateContextExit", cm_src)

        motion_uri = "file://" + os.path.abspath(motion_path)
        js = f"""
import Clutter from 'gi://Clutter';
import * as M from '{motion_uri}';

function assert(c, m) {{ if (!c) throw new Error(m); }}

assert(M.SHOW_DURATION_MS === 260, 'show must be 260ms');
assert(M.HIDE_DURATION_MS === 180, 'hide must be 180ms');
assert(M.MORPH_DURATION_MS === 360, 'morph must be 360ms');
assert(M.SHOW_MODE === Clutter.AnimationMode.EASE_OUT_QUINT, 'show mode must be EASE_OUT_QUINT');
assert(M.HIDE_MODE === Clutter.AnimationMode.EASE_IN_QUAD, 'hide mode must be ease-in');
assert(Math.abs(M.MENU_ORIGIN_SCALE - 0.92) < 0.0001, 'origin scale must be 0.92');

// Edge pivot computation: bottom bar vs top bar vs fullscreen
const botOrigin = M.computeMenuEdgeOrigin({{ isTopAnchored: false, isRtl: false, mode: 'board', buttonCenterX: 140, menuX: 40, menuW: 1000 }});
assert(botOrigin.pivotY === 1.0 && Math.abs(botOrigin.pivotX - 0.10) < 0.001 && botOrigin.offsetY > 0, 'bottom board pivot');

const topOrigin = M.computeMenuEdgeOrigin({{ isTopAnchored: true, isRtl: true, mode: 'board', buttonCenterX: 980, menuX: 80, menuW: 1000 }});
assert(topOrigin.pivotY === 0.0 && Math.abs(topOrigin.pivotX - 0.90) < 0.001 && topOrigin.offsetY < 0, 'top rtl board pivot');

const fsOrigin = M.computeMenuEdgeOrigin({{ mode: 'fullscreen' }});
assert(fsOrigin.pivotX === 0.5 && fsOrigin.pivotY === 0.5 && fsOrigin.offsetY === 0, 'fullscreen pivot');

// Popup open/close motion hook + interrupt reversal + reduced motion
M.setAnimationsOverrideForTest(true);
let origOpened = 0;
let origClosed = 0;
const fakeBp = {{
    visible: false,
    scale_x: 1,
    scale_y: 1,
    opacity: 255,
    translation_y: 0,
    pivot: null,
    lastEase: null,
    removed: 0,
    get_transformed_position() {{ return [100, 300]; }},
    get_transformed_size() {{ return [1000, 600]; }},
    set_pivot_point(x, y) {{ this.pivot = [x, y]; }},
    remove_all_transitions() {{ this.removed++; }},
    ease(p) {{ this.lastEase = p; }},
    open(anim, cb) {{ origOpened++; this.visible = true; cb?.(); }},
    close(anim, cb) {{ origClosed++; this.visible = false; cb?.(); }},
}};
const fakeBtn = {{
    get_transformed_position() {{ return [120, 960]; }},
    get_transformed_size() {{ return [48, 48]; }},
}};
const restore = M.installMenuPopupMotion(fakeBp, () => ({{
    isTopAnchored: false,
    isRtl: false,
    mode: 'board',
    menuW: 1000,
    buttonActor: fakeBtn,
}}));

fakeBp.open(1);
assert(origOpened === 1 && fakeBp.pivot[1] === 1.0, 'open sets bottom edge pivot');
assert(Math.abs(fakeBp.scale_x - 0.92) < 0.001 && fakeBp.opacity === 0, 'open starts from scale 0.92 + opacity 0');
assert(fakeBp.lastEase.duration === 260 && fakeBp.lastEase.mode === M.SHOW_MODE && fakeBp.lastEase.scale_x === 1.0 && fakeBp.lastEase.opacity === 255, 'open eases 260ms EASE_OUT_QUINT');

fakeBp.close(1);
assert(fakeBp.lastEase.duration === 180 && fakeBp.lastEase.mode === M.HIDE_MODE && fakeBp.lastEase.scale_x === 0.92 && fakeBp.lastEase.opacity === 0, 'close eases 180ms ease-in back to 0.92');
fakeBp.lastEase.onComplete();
assert(origClosed === 1 && fakeBp.scale_x === 1.0 && fakeBp.opacity === 255, 'close resets transforms and calls origClose');

// Group modal enter/exit & Context menu enter/exit with disabled animations
M.setAnimationsOverrideForTest(false);
const ov = {{ visible: false }};
const bd = {{ opacity: 255, remove_all_transitions() {{}} }};
const card = {{ scale_x: 1, scale_y: 1, opacity: 255, set_pivot_point() {{}}, remove_all_transitions() {{}} }};
M.animateModalEnter(ov, bd, card);
assert(ov.visible === true && card.scale_x === 1.0 && card.opacity === 255, 'modal enter sync when motion off');
let modalHidden = 0;
M.animateModalExit(ov, bd, card, () => {{ modalHidden++; }});
assert(ov.visible === false && modalHidden === 1, 'modal exit sync when motion off');

const ctxOv = {{ visible: true }};
const ctxBox = {{ scale_x: 1, scale_y: 1, opacity: 255, set_pivot_point() {{}}, remove_all_transitions() {{}} }};
M.animateContextEnter(ctxBox, {{ pivotX: 0, pivotY: 0 }});
assert(ctxBox.scale_x === 1.0 && ctxBox.opacity === 255, 'ctx enter sync when motion off');
let ctxHidden = 0;
M.animateContextExit(ctxOv, ctxBox, () => {{ ctxHidden++; }});
assert(ctxOv.visible === false && ctxHidden === 1, 'ctx exit sync when motion off');

restore();
M.setAnimationsOverrideForTest(null);
print('MENU_MOTION_D2_OK');
"""
        res = _run_gjs_script(js)
        self.assertEqual(res.returncode, 0, f"Phase D2 motion test failed:\n{res.stderr}\n{res.stdout}")
        self.assertIn("MENU_MOTION_D2_OK", res.stdout)


if __name__ == "__main__":
    unittest.main()

// layoutViews.js - 4 additional switchable Sadeem Menu layouts (grid, classic, compact, fullscreen) + shared geometry
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Pango from 'gi://Pango';
import St from 'gi://St';

import * as SystemActions from 'resource:///org/gnome/shell/misc/systemActions.js';

import { buildCompactDefaultPinnedApps, classifyClassicCategory } from './appData.js';
import { bindTooltip } from './bottomStrip.js';
import * as I18n from './i18n.js';
import * as TileLayout from './tileLayout.js';

function getAppGicon(appRecord) {
    try {
        const icon = appRecord?.appInfo?.get_icon?.();
        if (icon)
            return icon;
    } catch (_e) {}
    return Gio.Icon.new_for_string('application-x-executable');
}

function getCurrentUserDisplayName() {
    try {
        const real = GLib.get_real_name?.();
        if (real && real !== 'Unknown' && real.trim())
            return real.trim();
        return GLib.get_user_name?.() || I18n.t('default_user');
    } catch (_e) {
        return I18n.t('default_user');
    }
}

function getUserPlaces() {
    const home = GLib.get_home_dir();
    const resolveDir = (dirEnum, fallbackSub) => {
        try {
            const p = GLib.get_user_special_dir(dirEnum);
            if (p && GLib.file_test(p, GLib.FileTest.IS_DIR))
                return p;
        } catch (_e) {}
        return `${home}/${fallbackSub}`;
    };
    return [
        { key: 'folder_home', icon: 'user-home-symbolic', path: home },
        { key: 'folder_documents', icon: 'folder-documents-symbolic', path: resolveDir(GLib.UserDirectory.DIRECTORY_DOCUMENTS, 'Documents') },
        { key: 'folder_downloads', icon: 'folder-download-symbolic', path: resolveDir(GLib.UserDirectory.DIRECTORY_DOWNLOAD, 'Downloads') },
        { key: 'folder_pictures', icon: 'folder-pictures-symbolic', path: resolveDir(GLib.UserDirectory.DIRECTORY_PICTURES, 'Pictures') },
        { key: 'folder_music', icon: 'folder-music-symbolic', path: resolveDir(GLib.UserDirectory.DIRECTORY_MUSIC, 'Music') },
        { key: 'folder_videos', icon: 'folder-videos-symbolic', path: resolveDir(GLib.UserDirectory.DIRECTORY_VIDEOS, 'Videos') },
    ];
}

function openFolderPath(path) {
    if (!path) return;
    try {
        const uri = GLib.filename_to_uri(path, null);
        Gio.AppInfo.launch_default_for_uri(uri, null);
    } catch (_e) {}
}

function spawnCommandSafe(cmd) {
    try {
        if (GLib.find_program_in_path(cmd)) {
            GLib.spawn_command_line_async(cmd);
            return true;
        }
    } catch (_e) {}
    return false;
}

export function collectPinnedRecords(boardItems) {
    const seen = new Set();
    const out = [];
    for (const item of (boardItems || [])) {
        const list = item.type === 'app' ? [item.record] : (item.apps || []);
        for (const r of list) {
            if (r && !seen.has(r.id)) {
                seen.add(r.id);
                out.push(r);
            }
        }
    }
    return out;
}

export function installBoxPointerPlacementHook(boxPointer, getPlacement, buttonActor = null, uiGroup = null, createAnchor = null) {
    if (!boxPointer || typeof boxPointer.setPosition !== 'function' || boxPointer._sadeemOrigSetPosition)
        return () => {};
    const origSetPosition = boxPointer.setPosition;
    boxPointer._sadeemOrigSetPosition = origSetPosition;
    let anchor = null;
    let externalRef = null;
    const isActorLike = (obj) => Boolean(obj && typeof obj.get_transformed_position === 'function' && !obj.is_destroyed?.());
    const ensureAnchor = () => {
        if (anchor)
            return anchor;
        try {
            anchor = typeof createAnchor === 'function'
                ? createAnchor()
                : new St.Widget({ width: 1, height: 1, opacity: 0, reactive: false });
            uiGroup?.add_child?.(anchor);
        } catch (_e) {
            anchor = null;
        }
        return anchor;
    };
    const readRefBounds = (ref, m, isTopAnchored = false) => {
        let anchorY = isTopAnchored ? Math.floor(m.y) : Math.floor(m.y + m.height - 56);
        let anchorH = 48;
        let tx = NaN;
        let tw = 0;
        let hasPos = false;
        try {
            if (isActorLike(ref)) {
                const [px, ty] = ref.get_transformed_position();
                const [pw, th] = typeof ref.get_transformed_size === 'function' ? ref.get_transformed_size() : [ref.width || 0, ref.height || 40];
                if (Number.isFinite(ty) && (th > 0 || ty > 0 || (isTopAnchored && ty >= m.y))) {
                    anchorH = Math.max(1, Math.min(80, Math.round(th || 40)));
                    const minY = Math.floor(m.y);
                    const maxY = Math.floor(m.y + m.height - anchorH);
                    anchorY = Math.max(minY, Math.min(maxY, Math.round(ty)));
                }
                if (Number.isFinite(px) && Number.isFinite(pw) && (pw > 0 || px > 0 || (ref.mapped && px >= m.x))) {
                    tx = px;
                    tw = Math.max(0, pw);
                    hasPos = true;
                }
            }
        } catch (_e) {}
        return { anchorY, anchorH, tx, tw, hasPos };
    };
    const readEffSize = (p, m) => {
        const targetW = Math.round(Number(p.menuW) || 0);
        const targetH = Math.round(Number(p.menuH) || 0);
        let natW = 0;
        let natH = 0;
        try {
            const pref = typeof boxPointer.get_preferred_size === 'function' ? boxPointer.get_preferred_size() : null;
            if (pref) {
                if (Number.isFinite(pref[2]) && pref[2] > 0) natW = Math.round(pref[2]);
                if (Number.isFinite(pref[3]) && pref[3] > 0) natH = Math.round(pref[3]);
            }
        } catch (_e) {}
        const validNatW = (natW > 0 && (targetW <= 0 || Math.abs(natW - targetW) <= 56)) ? natW : 0;
        const validNatH = (natH > 0 && (targetH <= 0 || Math.abs(natH - targetH) <= 56)) ? natH : 0;
        const effW = Math.max(1, Math.min(m.width, validNatW || targetW || natW || 860));
        const effH = Math.max(1, Math.min(m.height, validNatH || targetH || natH || 540));
        return { effW, effH };
    };
    const syncAnchor = (srcActor) => {
        const a = ensureAnchor();
        const p = getPlacement?.();
        if (!a || !p || !p.monitor)
            return null;
        const m = p.monitor;
        const topSide = (typeof St !== 'undefined' && St?.Side) ? St.Side.TOP : 0;
        const isTopAnchored = boxPointer?._arrowSide === topSide;
        if (p.mode === 'fullscreen') {
            a.set_position?.(Math.floor(m.x), isTopAnchored ? Math.floor(m.y) : Math.floor(m.y + m.height));
            a.set_size?.(1, 0);
            return {
                anchor: a, alignment: 0.0, isFullscreen: true, monitor: m,
                resX: Math.floor(m.x), resY: Math.floor(m.y), effW: m.width, effH: Math.max(480, m.height),
            };
        }
        // Only accept genuine Clutter.Actor refs (never Clutter.ActorBox passed by GNOME 51 _reposition!)
        if (isActorLike(srcActor) && srcActor !== a && srcActor !== buttonActor)
            externalRef = srcActor;
        else if (!isActorLike(externalRef) || (buttonActor && typeof externalRef.contains === 'function' && !externalRef.contains(buttonActor)))
            externalRef = null;
        let ref = (isActorLike(srcActor) && srcActor !== a) ? srcActor : (externalRef || buttonActor);
        if (ref === buttonActor) {
            if (isActorLike(externalRef))
                ref = externalRef;
            else if (buttonActor?.get_parent?.()?.has_style_class_name?.('sadeem-bar-start-pill'))
                ref = buttonActor.get_parent();
        }
        let gap = 6;
        try {
            const g = boxPointer.get_theme_node?.()?.get_length?.('-boxpointer-gap');
            if (Number.isFinite(g) && g >= 0) gap = g;
        } catch (_e) {}
        const computeResY = (anchorY, anchorH, effH) => {
            const rawY = isTopAnchored ? (anchorY + anchorH + gap) : (anchorY - effH - gap);
            return Math.round(Math.max(m.y + 4, Math.min(m.y + m.height - effH - 4, rawY)));
        };
        if (p.mode === 'grid' || p.mode === 'compact') {
            const { anchorY, anchorH } = readRefBounds(ref, m, isTopAnchored);
            const { effW, effH } = readEffSize(p, m);
            const anchorX = Math.floor(m.x + m.width / 2);
            const resX = Math.round(Math.max(m.x + 8, Math.min(m.x + m.width - 8 - effW, m.x + (m.width - effW) / 2)));
            const resY = computeResY(anchorY, anchorH, effH);
            a.set_position?.(anchorX, anchorY);
            a.set_size?.(1, anchorH);
            return { anchor: a, alignment: 0.5, isFullscreen: false, monitor: m, resX, resY, effW, effH };
        }
        if (p.mode === 'board' || p.mode === 'classic') {
            const { anchorY, anchorH, tx, tw, hasPos } = readRefBounds(ref, m, isTopAnchored);
            if (!hasPos)
                return null;
            const { effW, effH } = readEffSize(p, m);
            const isRtl = Boolean(p.isRtl ?? (boxPointer.text_direction === 2 || boxPointer.get_text_direction?.() === 2));
            const rawCenterX = isRtl ? (tx + tw - effW / 2) : (tx + effW / 2);
            const halfW = Math.min(effW / 2, m.width / 2);
            const minCenter = m.x + halfW;
            const maxCenter = m.x + m.width - halfW;
            const anchorX = Math.round(Math.max(minCenter, Math.min(maxCenter, rawCenterX)));
            const rawX = isRtl ? (tx + tw - effW) : tx;
            const resX = Math.round(Math.max(m.x + 8, Math.min(m.x + m.width - 8 - effW, rawX)));
            const resY = computeResY(anchorY, anchorH, effH);
            a.set_position?.(anchorX, anchorY);
            a.set_size?.(1, anchorH);
            return { anchor: a, alignment: 0.5, isFullscreen: false, monitor: m, resX, resY, effW, effH };
        }
        return null;
    };
    const stageToParentOrigin = (bp, resX, resY) => {
        try {
            let parent = bp.get_parent?.();
            let guard = 0;
            while (parent && guard++ < 16) {
                if (typeof parent.transform_stage_point === 'function') {
                    const [ok, px, py] = parent.transform_stage_point(resX, resY);
                    if (ok && Number.isFinite(px) && Number.isFinite(py))
                        return [Math.floor(px), Math.floor(py)];
                }
                parent = parent.get_parent?.();
            }
        } catch (_e) {}
        return [Math.floor(resX), Math.floor(resY)];
    };
    ensureAnchor();
    const origReposition = typeof boxPointer._reposition === 'function' ? boxPointer._reposition : null;
    let inReposition = false;
    if (origReposition && !boxPointer._sadeemOrigReposition) {
        boxPointer._sadeemOrigReposition = origReposition;
        boxPointer._reposition = function (arg0, arg1) {
            if (inReposition) {
                origReposition.call(this, arg0, arg1);
                return;
            }
            inReposition = true;
            const isAllocBox = Boolean(arg0 && typeof arg0.set_origin === 'function');
            try {
                const p = getPlacement?.();
                if (p?.mode === 'fullscreen' && p.monitor) {
                    const m = p.monitor;
                    const [fx, fy] = stageToParentOrigin(this, Math.floor(m.x), Math.floor(m.y));
                    if (isAllocBox) {
                        arg0.set_origin(fx, fy);
                        arg0.set_size?.(m.width, Math.max(480, m.height));
                    }
                    this.set_position?.(Math.floor(m.x), Math.floor(m.y));
                    this.set_size?.(m.width, Math.max(480, m.height));
                    if ('translation_x' in this) this.translation_x = 0;
                    if ('translation_y' in this) this.translation_y = 0;
                    return;
                }
                if (isAllocBox) {
                    // GNOME 51 real BoxPointer._reposition(allocationBox): never pass allocationBox as sourceActor!
                    const res = syncAnchor(null);
                    if (res) {
                        this._sourceActor = res.anchor;
                        this._arrowAlignment = res.alignment;
                    }
                    origReposition.call(this, arg0);
                    if (res && Number.isFinite(res.resX) && Number.isFinite(res.resY)) {
                        const [ox, oy] = stageToParentOrigin(this, res.resX, res.resY);
                        arg0.set_origin(ox, oy);
                    }
                    return;
                }
                // Legacy 2-arg mock path: _reposition(sourceActor, alignment)
                const res = syncAnchor(arg0);
                if (res && !res.isFullscreen) {
                    origReposition.call(this, res.anchor, res.alignment);
                    return;
                }
            } catch (_e) {}
            finally {
                inReposition = false;
            }
            origReposition.call(this, arg0, arg1);
        };
    }
    boxPointer.setPosition = function (sourceActor, alignment) {
        try {
            const res = syncAnchor(sourceActor);
            if (res) {
                origSetPosition.call(this, res.anchor, res.alignment);
                if (res.isFullscreen) {
                    this.set_position?.(Math.floor(res.monitor.x), Math.floor(res.monitor.y));
                    this.set_size?.(res.monitor.width, Math.max(480, res.monitor.height));
                    if ('translation_x' in this) this.translation_x = 0;
                    if ('translation_y' in this) this.translation_y = 0;
                }
                return;
            }
        } catch (_e) {}
        origSetPosition.call(this, sourceActor, alignment);
    };
    return () => {
        externalRef = null;
        if (boxPointer && boxPointer._sadeemOrigSetPosition) {
            boxPointer.setPosition = boxPointer._sadeemOrigSetPosition;
            delete boxPointer._sadeemOrigSetPosition;
        }
        if (boxPointer && boxPointer._sadeemOrigReposition) {
            boxPointer._reposition = boxPointer._sadeemOrigReposition;
            delete boxPointer._sadeemOrigReposition;
        }
        if (anchor) {
            try { anchor.get_parent?.()?.remove_child?.(anchor); } catch (_e) {}
            try { anchor.destroy?.(); } catch (_e) {}
            anchor = null;
        }
    };
}

export function computeLayoutGeometry(layoutMode, {
    workAreaWidth = 1916,
    workAreaHeight = 1040,
    monitorWidth = null,
    monitorHeight = null,
    showAllAppsSidebar = true,
    desiredWidth = 1140,
    desiredHeight = 680,
} = {}) {
    const mode = layoutMode || 'board';
    const waW = Math.max(360, Math.round(workAreaWidth || 1916));
    const waH = Math.max(360, Math.round(workAreaHeight || 1040));
    const monW = Math.max(640, Math.round(monitorWidth || waW));
    const monH = Math.max(480, Math.round(monitorHeight || waH));

    if (mode === 'fullscreen') {
        return {
            layoutMode: 'fullscreen',
            totalWidth: monW,
            totalHeight: Math.max(480, monH),
            boardWidth: Math.max(560, monW - 48),
            showTopBar: true,
            showSidebarToggle: false,
            showBottomStrip: false,
            resizable: false,
            isFullscreen: true,
        };
    }
    if (mode === 'compact') {
        const totalWidth = TileLayout.clampNumber(660, 480, Math.max(480, waW - 8));
        const totalHeight = TileLayout.clampNumber(540, 420, Math.max(420, waH - 8));
        return {
            layoutMode: 'compact',
            totalWidth,
            totalHeight,
            boardWidth: totalWidth - 28,
            showTopBar: true,
            showSidebarToggle: false,
            showBottomStrip: false,
            resizable: false,
            isFullscreen: false,
        };
    }
    if (mode === 'classic') {
        const totalWidth = TileLayout.clampNumber(700, 540, Math.max(540, waW - 8));
        const totalHeight = TileLayout.clampNumber(600, 480, Math.max(480, waH - 8));
        return {
            layoutMode: 'classic',
            totalWidth,
            totalHeight,
            boardWidth: totalWidth - 28,
            showTopBar: false,
            showSidebarToggle: false,
            showBottomStrip: false,
            resizable: false,
            isFullscreen: false,
        };
    }
    if (mode === 'grid') {
        const totalWidth = TileLayout.clampNumber(desiredWidth || 860, 480, Math.max(480, waW - 4));
        const totalHeight = TileLayout.clampNumber(desiredHeight || 540, 360, Math.max(360, waH - 4));
        return {
            layoutMode: 'grid',
            totalWidth,
            totalHeight,
            boardWidth: totalWidth - 28,
            showTopBar: true,
            showSidebarToggle: false,
            showBottomStrip: false,
            resizable: true,
            isFullscreen: false,
        };
    }

    const baseGeom = TileLayout.computeMenuGeometry({
        workAreaWidth: waW,
        workAreaHeight: waH,
        showAllAppsSidebar,
        desiredWidth,
        desiredHeight,
    });
    return {
        ...baseGeom,
        layoutMode: 'board',
        showTopBar: true,
        showSidebarToggle: true,
        showBottomStrip: true,
        resizable: true,
        isFullscreen: false,
    };
}

export class LayoutViewsContainer extends St.BoxLayout {
    static {
        GObject.registerClass(this);
    }

    constructor() {
        super({
            orientation: Clutter.Orientation.VERTICAL,
            style_class: 'sadeem-menu-layout-host',
            style: 'min-width: 0px; min-height: 0px; spacing: 8px;',
            x_expand: true,
            y_expand: true,
            reactive: true,
        });
        this.clip_to_allocation = true;

        this._layoutMode = 'board';
        this._isRtl = false;
        this._compactAllApps = false;
        this._classicCategory = 'all';
        this._classicSearchEntry = null;
        this._classicClearIcon = null;
        this._searchListHost = null;
        this._searchScroll = null;
        this._searchResults = [];
        this._searchButtons = [];
        this._selectedSearchIndex = -1;
        this._lastOpts = null;
        this._lastRecords = [];
        this._suppressClassicSearchSig = false;
    }

    resetTransientState() {
        this._compactAllApps = false;
        this._classicCategory = 'all';
        this._searchScroll = null;
        try {
            if (this._classicSearchEntry?.get_stage?.() && this._classicSearchEntry.get_text()) {
                this._suppressClassicSearchSig = true;
                try { this._classicSearchEntry.set_text(''); } finally { this._suppressClassicSearchSig = false; }
            }
            if (this._classicClearIcon?.get_stage?.())
                this._classicClearIcon.visible = false;
        } catch (_e) {
            this._classicSearchEntry = null;
            this._classicClearIcon = null;
        }
    }

    setClassicSearchText(text) {
        try {
            if (!this._classicSearchEntry?.get_stage?.()) return;
            this._suppressClassicSearchSig = true;
            try { this._classicSearchEntry.set_text(text || ''); } finally { this._suppressClassicSearchSig = false; }
            if (this._classicClearIcon?.get_stage?.())
                this._classicClearIcon.visible = Boolean(text && text.length > 0);
        } catch (_e) {
            this._classicSearchEntry = null;
            this._classicClearIcon = null;
        }
    }

    focusClassicSearch() {
        try {
            if (this._classicSearchEntry?.get_stage?.())
                this._classicSearchEntry.grab_key_focus?.();
        } catch (_e) {
            this._classicSearchEntry = null;
        }
    }

    renderLayout(layoutMode, records, opts) {
        this._layoutMode = layoutMode || 'grid';
        this._isRtl = Boolean(opts?.isRtl);
        this._lastOpts = opts;
        this._lastRecords = Array.isArray(records) ? records : [];
        this._searchResults = [];
        this._searchButtons = [];
        this._selectedSearchIndex = -1;
        this._classicSearchEntry = null;
        this._classicClearIcon = null;
        this._searchListHost = null;
        this.destroy_all_children();

        const dir = this._isRtl ? Clutter.TextDirection.RTL : Clutter.TextDirection.LTR;
        this.set_text_direction(dir);

        const sorted = this._lastRecords.slice().sort((a, b) => a.name.localeCompare(b.name));
        if (this._layoutMode === 'grid')
            this._renderGrid(sorted, opts, false);
        else if (this._layoutMode === 'fullscreen')
            this._renderGrid(sorted, opts, true);
        else if (this._layoutMode === 'compact')
            this._renderCompact(sorted, opts);
        else if (this._layoutMode === 'classic')
            this._renderClassic(sorted, opts);
    }

    _makeAppTileButton(rec, { tileW = 104, tileH = 98, iconSize = 42, large = false } = {}, opts) {
        const box = new St.BoxLayout({
            orientation: Clutter.Orientation.VERTICAL,
            style_class: large ? 'sadeem-layout-tile-inner sadeem-layout-tile-large' : 'sadeem-layout-tile-inner',
            x_expand: true,
            y_expand: true,
            x_align: Clutter.ActorAlign.CENTER,
            y_align: Clutter.ActorAlign.CENTER,
            reactive: false,
        });
        const icon = new St.Icon({
            gicon: getAppGicon(rec),
            icon_size: iconSize,
            x_align: Clutter.ActorAlign.CENTER,
            y_align: Clutter.ActorAlign.CENTER,
            reactive: false,
        });
        const lbl = new St.Label({
            text: rec.name,
            style_class: large ? 'sadeem-layout-tile-label sadeem-layout-tile-label-lg' : 'sadeem-layout-tile-label',
            x_expand: true,
            x_align: Clutter.ActorAlign.CENTER,
            reactive: false,
        });
        lbl.clutter_text.ellipsize = Pango.EllipsizeMode.END;
        lbl.clutter_text.single_line_mode = true;
        // Vertical box: icon is ALWAYS on top and label below (RTL only mirrors horizontal axes, never vertical)
        box.add_child(icon);
        box.add_child(lbl);

        const btn = new St.Button({
            style_class: large ? 'sadeem-layout-tile sadeem-layout-tile-fullscreen' : 'sadeem-layout-tile',
            button_mask: St.ButtonMask.PRIMARY,
            style: `width: ${tileW}px; min-width: ${tileW}px; height: ${tileH}px;`,
            can_focus: true,
            reactive: true,
            track_hover: true,
            child: box,
        });
        btn.accessible_name = rec.name;
        btn.connect('clicked', () => {
            opts?.onHideTooltip?.(btn);
            opts?.onLaunchApp?.(rec, false);
        });
        btn.connect('button-press-event', (_b, ev) => {
            opts?.onHideTooltip?.(btn);
            if (ev.get_button() === Clutter.BUTTON_SECONDARY && opts?.onAppContext) {
                const [sx, sy] = ev.get_coords();
                opts.onAppContext(rec, sx, sy);
                return Clutter.EVENT_STOP;
            }
            return Clutter.EVENT_PROPAGATE;
        });
        bindTooltip(btn, rec.name, opts?.onShowTooltip, opts?.onHideTooltip);
        return btn;
    }

    _makeAppListRow(rec, opts, iconSize = 26) {
        const inner = new St.BoxLayout({
            orientation: Clutter.Orientation.HORIZONTAL,
            style_class: 'sadeem-layout-list-inner',
            x_expand: true,
            y_align: Clutter.ActorAlign.CENTER,
            reactive: false,
        });
        inner.add_child(new St.Icon({
            gicon: getAppGicon(rec),
            icon_size: iconSize,
            y_align: Clutter.ActorAlign.CENTER,
            reactive: false,
        }));
        const lbl = new St.Label({
            text: rec.name,
            style_class: 'sadeem-layout-list-label',
            x_expand: true,
            y_align: Clutter.ActorAlign.CENTER,
            reactive: false,
        });
        lbl.clutter_text.ellipsize = Pango.EllipsizeMode.END;
        lbl.clutter_text.single_line_mode = true;
        inner.add_child(lbl);

        const row = new St.Button({
            style_class: 'sadeem-layout-list-row',
            button_mask: St.ButtonMask.PRIMARY,
            can_focus: true,
            reactive: true,
            track_hover: true,
            x_expand: true,
            x_align: Clutter.ActorAlign.FILL,
            child: inner,
        });
        row.accessible_name = rec.name;
        row.connect('clicked', () => opts?.onLaunchApp?.(rec, false));
        row.connect('button-press-event', (_b, ev) => {
            if (ev.get_button() === Clutter.BUTTON_SECONDARY && opts?.onAppContext) {
                const [sx, sy] = ev.get_coords();
                opts.onAppContext(rec, sx, sy);
                return Clutter.EVENT_STOP;
            }
            return Clutter.EVENT_PROPAGATE;
        });
        return row;
    }

    _buildIconGridBox(records, { containerW = 860, tileW = 88, tileH = 84, iconSize = 40, gap = 6, large = false, minCols = 2, maxCols = 16, horizontalReserve = null } = {}, opts) {
        const reserve = Number.isFinite(horizontalReserve) ? horizontalReserve : (large ? 96 : 44);
        const usableW = Math.max(tileW + 16, containerW - reserve);
        const rawCols = Math.floor((usableW + gap) / (tileW + gap));
        const cols = TileLayout.clampNumber(rawCols, minCols, maxCols);
        const grid = new St.BoxLayout({
            orientation: Clutter.Orientation.VERTICAL,
            style: large ? `spacing: ${gap}px; padding: 12px 24px 96px 24px;` : `spacing: ${gap}px; padding: 4px 16px;`,
            x_expand: true,
            x_align: Clutter.ActorAlign.CENTER,
            reactive: true,
        });
        if (large && opts?.onRequestClose) {
            grid.connect('button-press-event', (a, ev) => {
                if (ev.get_source?.() === a && ev.get_button() === Clutter.BUTTON_PRIMARY) {
                    opts.onRequestClose();
                    return Clutter.EVENT_STOP;
                }
                return Clutter.EVENT_PROPAGATE;
            });
        }
        const dir = this._isRtl ? Clutter.TextDirection.RTL : Clutter.TextDirection.LTR;
        for (let i = 0; i < records.length; i += cols) {
            const row = new St.BoxLayout({
                orientation: Clutter.Orientation.HORIZONTAL,
                style: `spacing: ${gap}px;`,
                x_expand: false,
                x_align: Clutter.ActorAlign.START,
                reactive: false,
            });
            row.set_text_direction(dir);
            for (const rec of records.slice(i, i + cols))
                row.add_child(this._makeAppTileButton(rec, { tileW, tileH, iconSize, large }, opts));
            grid.add_child(row);
        }
        return grid;
    }

    _buildCleanFooter(opts, { includeUser = false, includeSettings = true } = {}) {
        const footer = new St.BoxLayout({
            orientation: Clutter.Orientation.HORIZONTAL,
            style_class: 'sadeem-menu-footer sadeem-layout-footer',
            x_expand: true,
            y_align: Clutter.ActorAlign.CENTER,
        });

        if (includeUser) {
            const userBox = new St.BoxLayout({
                orientation: Clutter.Orientation.HORIZONTAL,
                style_class: 'sadeem-layout-user-chip',
                style: 'spacing: 8px;',
                y_align: Clutter.ActorAlign.CENTER,
            });
            userBox.add_child(new St.Icon({ icon_name: 'avatar-default-symbolic', icon_size: 20, y_align: Clutter.ActorAlign.CENTER, reactive: false }));
            userBox.add_child(new St.Label({ text: getCurrentUserDisplayName(), style_class: 'sadeem-layout-user-name', y_align: Clutter.ActorAlign.CENTER, reactive: false }));
            footer.add_child(userBox);
        }

        if (includeSettings) {
            const sBox = new St.BoxLayout({ orientation: Clutter.Orientation.HORIZONTAL, style: 'spacing: 6px;', reactive: false });
            sBox.add_child(new St.Icon({ icon_name: 'emblem-system-symbolic', icon_size: 15, y_align: Clutter.ActorAlign.CENTER, reactive: false }));
            sBox.add_child(new St.Label({ text: I18n.t('ctx_menu_settings'), y_align: Clutter.ActorAlign.CENTER, reactive: false }));
            const sBtn = new St.Button({ style_class: 'sadeem-menu-footer-btn', can_focus: true, reactive: true, child: sBox });
            sBtn.connect('clicked', () => opts?.onOpenSettings?.());
            footer.add_child(sBtn);
        }

        footer.add_child(new St.Widget({ x_expand: true }));

        if (opts?.showPowerButtons || includeUser) {
            const powerBox = new St.BoxLayout({ orientation: Clutter.Orientation.HORIZONTAL, style_class: 'sadeem-menu-power-box' });
            const sysActions = SystemActions.getDefault();
            for (const d of [
                { icon: 'system-lock-screen-symbolic', labelKey: 'power_lock', fn: () => sysActions.activateLockScreen() },
                { icon: 'system-reboot-symbolic', labelKey: 'power_restart', fn: () => sysActions.activateRestart() },
                { icon: 'system-shutdown-symbolic', labelKey: 'power_shutdown', fn: () => sysActions.activatePowerOff() },
            ]) {
                const pIcon = new St.Icon({ icon_name: d.icon, icon_size: 16, reactive: false });
                const btn = new St.Button({
                    style_class: 'sadeem-menu-power-btn',
                    can_focus: true,
                    reactive: true,
                    child: pIcon,
                });
                btn.accessible_name = I18n.t(d.labelKey);
                btn.connect('clicked', () => {
                    opts?.onHideTooltip?.(btn);
                    opts?.onPowerAction?.();
                    d.fn();
                });
                bindTooltip(btn, I18n.t(d.labelKey), opts?.onShowTooltip, opts?.onHideTooltip);
                powerBox.add_child(btn);
            }
            footer.add_child(powerBox);
        }
        return footer;
    }

    _renderGrid(records, opts, isFullscreen) {
        const containerW = opts?.containerW || 920;
        const iconLevel = TileLayout.clampNumber(opts?.iconSizeLevel ?? 2, 0, 4);
        const iconSize = isFullscreen ? (48 + iconLevel * 6) : (34 + iconLevel * 3);
        const tileW = isFullscreen ? (126 + iconLevel * 10) : (82 + iconLevel * 6);
        const tileH = isFullscreen ? (116 + iconLevel * 8) : (78 + iconLevel * 5);

        const gridBox = this._buildIconGridBox(records, {
            containerW,
            tileW,
            tileH,
            iconSize,
            gap: isFullscreen ? 18 : 6,
            large: isFullscreen,
            minCols: isFullscreen ? 5 : 4,
            maxCols: isFullscreen ? 10 : 8,
            horizontalReserve: isFullscreen ? 96 : 84,
        }, opts);

        const scroll = new St.ScrollView({
            style_class: 'sadeem-layout-grid-scroll',
            style: 'min-width: 0px; min-height: 0px;',
            overlay_scrollbars: true,
            hscrollbar_policy: St.PolicyType.NEVER,
            vscrollbar_policy: St.PolicyType.AUTOMATIC,
            enable_mouse_scrolling: true,
            x_expand: true,
            y_expand: true,
            child: gridBox,
        });
        scroll.clip_to_allocation = true;
        if (isFullscreen && opts?.onRequestClose) {
            scroll.connect('button-press-event', (a, ev) => {
                if (ev.get_source?.() === a && ev.get_button() === Clutter.BUTTON_PRIMARY) {
                    opts.onRequestClose();
                    return Clutter.EVENT_STOP;
                }
                return Clutter.EVENT_PROPAGATE;
            });
        }
        this.add_child(scroll);
        if (!isFullscreen)
            this.add_child(this._buildCleanFooter(opts, { includeUser: false, includeSettings: true }));
    }

    _renderCompact(records, opts) {
        const containerW = opts?.containerW || 660;
        const header = new St.BoxLayout({
            orientation: Clutter.Orientation.HORIZONTAL,
            style_class: 'sadeem-layout-compact-header',
            x_expand: true,
            y_align: Clutter.ActorAlign.CENTER,
        });
        header.add_child(new St.Label({
            text: this._compactAllApps ? I18n.t('all_apps') : I18n.t('pinned_apps'),
            style_class: 'sadeem-layout-section-heading',
            x_expand: true,
            x_align: Clutter.ActorAlign.START,
            y_align: Clutter.ActorAlign.CENTER,
            reactive: false,
        }));

        const chevronRight = this._isRtl ? '‹' : '›';
        const chevronBack = this._isRtl ? '›' : '‹';
        const toggleText = this._compactAllApps
            ? `${chevronBack} ${I18n.t('back_label')}`
            : `${I18n.t('all_apps')} ${chevronRight}`;
        const toggleLbl = new St.Label({ text: toggleText, y_align: Clutter.ActorAlign.CENTER, reactive: false });
        const toggleBtn = new St.Button({
            style_class: 'sadeem-layout-toggle-pill',
            can_focus: true,
            reactive: true,
            track_hover: true,
            child: toggleLbl,
        });
        toggleBtn.connect('clicked', () => {
            this._compactAllApps = !this._compactAllApps;
            this._renderCompactBodyOnly(records, opts);
        });
        header.add_child(toggleBtn);

        this._compactHeaderHost = header;
        const compactPlaceholder = new St.BoxLayout({ orientation: Clutter.Orientation.VERTICAL, x_expand: true });
        this._compactScrollHost = new St.ScrollView({
            style_class: 'sadeem-layout-grid-scroll',
            style: 'min-width: 0px; min-height: 0px;',
            overlay_scrollbars: true,
            hscrollbar_policy: St.PolicyType.NEVER,
            vscrollbar_policy: St.PolicyType.AUTOMATIC,
            enable_mouse_scrolling: true,
            x_expand: true,
            y_expand: true,
            child: compactPlaceholder,
        });
        this._compactScrollHost.clip_to_allocation = true;

        this.add_child(header);
        this.add_child(this._compactScrollHost);
        this.add_child(this._buildCleanFooter(opts, { includeUser: true, includeSettings: true }));
        this._populateCompactContent(records, opts, containerW);
    }

    _renderCompactBodyOnly(records, opts) {
        this.renderLayout('compact', records, opts);
    }

    _populateCompactContent(records, opts, containerW) {
        if (!this._compactScrollHost) return;
        if (this._compactAllApps) {
            const listBox = new St.BoxLayout({
                orientation: Clutter.Orientation.VERTICAL,
                style: 'spacing: 3px; padding: 2px 6px;',
                x_expand: true,
            });
            for (const rec of records)
                listBox.add_child(this._makeAppListRow(rec, opts, 24));
            this._compactScrollHost.set_child(listBox);
            return;
        }
        const pinned = (Array.isArray(opts?.pinnedRecords) && opts.pinnedRecords.length > 0)
            ? opts.pinnedRecords
            : buildCompactDefaultPinnedApps(records, {
                favoriteIds: opts?.favoriteIds || [],
                mostUsedIds: opts?.mostUsedIds || [],
                maxCount: 18,
            });
        const grid = this._buildIconGridBox(pinned, {
            containerW,
            tileW: 90,
            tileH: 84,
            iconSize: 38,
            gap: 6,
            large: false,
            minCols: 4,
            maxCols: 6,
        }, opts);
        this._compactScrollHost.set_child(grid);
    }

    restoreClassicAppsList(records = null, opts = null) {
        if (this._layoutMode !== 'classic' || !this._searchListHost)
            return false;
        const recs = Array.isArray(records) ? records : (this._classicRecords || []);
        const useOpts = opts || this._classicOpts || this._lastOpts || {};
        this._searchResults = [];
        this._searchButtons = [];
        this._selectedSearchIndex = -1;
        this._searchScroll = null;
        const appsListBox = new St.BoxLayout({ orientation: Clutter.Orientation.VERTICAL, style: 'spacing: 2px; padding: 2px 4px;', x_expand: true });
        for (const rec of recs)
            appsListBox.add_child(this._makeAppListRow(rec, useOpts, 24));
        this._searchListHost.set_child(appsListBox);
        return true;
    }

    _renderClassic(records, opts) {
        this._classicRecords = records;
        this._classicOpts = opts;
        const columns = new St.BoxLayout({
            orientation: Clutter.Orientation.HORIZONTAL,
            style_class: 'sadeem-layout-classic-cols',
            style: 'spacing: 12px; min-width: 0px; min-height: 0px;',
            x_expand: true,
            y_expand: true,
        });

        // Column 1 (Start): Category chips + Scrollable Apps List + Bottom Search Entry
        const appsCol = new St.BoxLayout({
            orientation: Clutter.Orientation.VERTICAL,
            style_class: 'sadeem-layout-classic-apps-col',
            style: 'spacing: 8px; min-width: 0px; min-height: 0px;',
            x_expand: true,
            y_expand: true,
        });

        const appsListBox = new St.BoxLayout({ orientation: Clutter.Orientation.VERTICAL, style: 'spacing: 2px; padding: 2px 4px;', x_expand: true });
        for (const rec of records)
            appsListBox.add_child(this._makeAppListRow(rec, opts, 24));
        const appsScroll = new St.ScrollView({
            style_class: 'sadeem-layout-classic-scroll',
            style: 'min-width: 0px; min-height: 0px;',
            overlay_scrollbars: true,
            hscrollbar_policy: St.PolicyType.NEVER,
            vscrollbar_policy: St.PolicyType.AUTOMATIC,
            enable_mouse_scrolling: true,
            x_expand: true,
            y_expand: true,
            child: appsListBox,
        });
        appsScroll.clip_to_allocation = true;
        this._searchListHost = appsScroll;

        this._classicClearIcon = new St.Icon({ icon_name: 'edit-clear-symbolic', style_class: 'sadeem-menu-search-icon', reactive: true, visible: false });
        this._classicSearchEntry = new St.Entry({
            hint_text: I18n.t('search_placeholder'),
            style_class: 'sadeem-menu-search-entry',
            can_focus: true,
            reactive: true,
            x_expand: true,
        });
        this._classicSearchEntry.set_primary_icon(new St.Icon({ icon_name: 'edit-find-symbolic', style_class: 'sadeem-menu-search-icon', reactive: false }));
        this._classicSearchEntry.set_secondary_icon(this._classicClearIcon);
        this._classicSearchEntry.connect('secondary-icon-clicked', () => {
            this._classicSearchEntry.set_text('');
            this._classicSearchEntry.grab_key_focus();
        });
        this._classicSearchEntry.get_clutter_text().connect('text-changed', () => {
            if (this._suppressClassicSearchSig) return;
            const txt = this._classicSearchEntry.get_text() || '';
            this._classicClearIcon.visible = txt.length > 0;
            opts?.onClassicSearchChanged?.(txt);
        });
        this._classicSearchEntry.get_clutter_text().connect('activate', () => opts?.onActivateSearch?.());

        appsCol.add_child(appsScroll);
        appsCol.add_child(this._classicSearchEntry);

        // Column 2 (End): User Card + Quick Places + Store / Settings + Power Controls
        const placesCol = new St.BoxLayout({
            orientation: Clutter.Orientation.VERTICAL,
            style_class: 'sadeem-layout-classic-places-col',
            style: 'width: 248px; min-width: 248px; max-width: 248px; spacing: 6px;',
            x_expand: false,
            y_expand: true,
        });

        const userCard = new St.BoxLayout({
            orientation: Clutter.Orientation.HORIZONTAL,
            style_class: 'sadeem-layout-classic-user-card',
            style: 'spacing: 10px;',
            y_align: Clutter.ActorAlign.CENTER,
        });
        userCard.add_child(new St.Icon({ icon_name: 'avatar-default-symbolic', icon_size: 28, y_align: Clutter.ActorAlign.CENTER, reactive: false }));
        userCard.add_child(new St.Label({ text: getCurrentUserDisplayName(), style_class: 'sadeem-layout-user-name', y_align: Clutter.ActorAlign.CENTER, reactive: false }));
        placesCol.add_child(userCard);

        const makePlaceBtn = (iconName, labelText, onClick) => {
            const inner = new St.BoxLayout({ orientation: Clutter.Orientation.HORIZONTAL, style: 'spacing: 8px;', x_expand: true, y_align: Clutter.ActorAlign.CENTER, reactive: false });
            inner.add_child(new St.Icon({ icon_name: iconName, icon_size: 16, y_align: Clutter.ActorAlign.CENTER, reactive: false }));
            const lbl = new St.Label({ text: labelText, x_expand: true, y_align: Clutter.ActorAlign.CENTER, reactive: false });
            lbl.clutter_text.ellipsize = Pango.EllipsizeMode.END;
            lbl.clutter_text.single_line_mode = true;
            inner.add_child(lbl);
            const btn = new St.Button({
                style_class: 'sadeem-layout-place-btn',
                button_mask: St.ButtonMask.PRIMARY,
                can_focus: true,
                reactive: true,
                track_hover: true,
                x_expand: true,
                x_align: Clutter.ActorAlign.FILL,
                child: inner,
            });
            btn.connect('clicked', onClick);
            return btn;
        };

        for (const pl of getUserPlaces()) {
            placesCol.add_child(makePlaceBtn(pl.icon, I18n.t(pl.key), () => {
                opts?.onRequestClose?.();
                openFolderPath(pl.path);
            }));
        }

        placesCol.add_child(new St.Widget({ style_class: 'sadeem-layout-classic-sep', x_expand: true, reactive: false }));
        placesCol.add_child(makePlaceBtn('system-software-install-symbolic', I18n.t('shortcut_store'), () => {
            opts?.onRequestClose?.();
            spawnCommandSafe('sadeem-store');
        }));
        placesCol.add_child(makePlaceBtn('preferences-system-symbolic', I18n.t('shortcut_settings'), () => {
            opts?.onRequestClose?.();
            spawnCommandSafe('sadeem-system');
        }));
        placesCol.add_child(makePlaceBtn('emblem-system-symbolic', I18n.t('ctx_menu_settings'), () => opts?.onOpenSettings?.()));

        placesCol.add_child(new St.Widget({ y_expand: true }));
        placesCol.add_child(this._buildCleanFooter({ ...opts, showPowerButtons: true }, { includeUser: false, includeSettings: false }));

        // Clutter.TextDirection.RTL on this container already mirrors horizontal child order automatically;
        // do not manually swap columns in RTL (which caused double-reversal back to LTR).
        columns.add_child(appsCol);
        columns.add_child(placesCol);
        this.add_child(columns);
    }

    renderSearch(appResults, fileResults, filesPending, opts) {
        this._searchResults = [];
        this._searchButtons = [];
        this._selectedSearchIndex = -1;
        this._lastOpts = opts;

        const resultsBox = new St.BoxLayout({
            orientation: Clutter.Orientation.VERTICAL,
            style_class: 'sadeem-menu-search-results',
            x_expand: true,
        });

        const addSection = (title) => resultsBox.add_child(new St.Label({
            text: title,
            style_class: 'sadeem-menu-search-section-label',
            x_align: Clutter.ActorAlign.START,
            reactive: false,
        }));

        if (appResults.length > 0) {
            addSection(I18n.t('section_apps'));
            for (const rec of appResults) {
                const idx = this._searchResults.length;
                this._searchResults.push({ type: 'app', record: rec });
                const itemInner = new St.BoxLayout({ orientation: Clutter.Orientation.HORIZONTAL, style: 'spacing: 10px;', x_expand: true, y_align: Clutter.ActorAlign.CENTER, reactive: false });
                itemInner.add_child(new St.Icon({ gicon: getAppGicon(rec), icon_size: 28, y_align: Clutter.ActorAlign.CENTER, reactive: false }));
                const txtCol = new St.BoxLayout({ orientation: Clutter.Orientation.VERTICAL, x_expand: true, y_align: Clutter.ActorAlign.CENTER, reactive: false });
                const titleLbl = new St.Label({ text: rec.name, y_align: Clutter.ActorAlign.CENTER, reactive: false });
                titleLbl.clutter_text.ellipsize = Pango.EllipsizeMode.END;
                titleLbl.clutter_text.single_line_mode = true;
                txtCol.add_child(titleLbl);
                if (rec.description) {
                    const desc = new St.Label({ text: rec.description, style_class: 'sadeem-menu-search-desc', reactive: false });
                    desc.clutter_text.ellipsize = Pango.EllipsizeMode.END;
                    desc.clutter_text.single_line_mode = true;
                    txtCol.add_child(desc);
                }
                itemInner.add_child(txtCol);
                const btn = new St.Button({
                    style_class: 'sadeem-menu-search-row-item',
                    button_mask: St.ButtonMask.PRIMARY,
                    can_focus: true,
                    reactive: true,
                    track_hover: true,
                    x_expand: true,
                    x_align: Clutter.ActorAlign.FILL,
                    child: itemInner,
                });
                btn.connect('clicked', () => opts?.onLaunchApp?.(rec, false));
                btn.connect('button-press-event', (_b, ev) => {
                    if (ev.get_button() === Clutter.BUTTON_SECONDARY && opts?.onAppContext) {
                        const [sx, sy] = ev.get_coords();
                        opts.onAppContext(rec, sx, sy);
                        return Clutter.EVENT_STOP;
                    }
                    return Clutter.EVENT_PROPAGATE;
                });
                this._searchButtons.push(btn);
                resultsBox.add_child(btn);
                if (idx === 0) this._setSelectedSearchIndex(0);
            }
        }

        if (filesPending) {
            addSection(I18n.t('section_files'));
            resultsBox.add_child(new St.Label({ text: I18n.t('searching'), style_class: 'sadeem-menu-empty-status', reactive: false }));
        } else if (fileResults.length > 0) {
            addSection(I18n.t('section_files'));
            for (const fRes of fileResults) {
                const idx = this._searchResults.length;
                this._searchResults.push({ type: 'file', fileResult: fRes });
                const rowBox = new St.BoxLayout({ orientation: Clutter.Orientation.HORIZONTAL, style: 'spacing: 10px;', x_expand: true, y_align: Clutter.ActorAlign.CENTER, reactive: false });
                const fIcon = fRes.gicon || fRes.icon;
                if (fIcon) rowBox.add_child(new St.Icon({ gicon: fIcon, icon_size: 24, y_align: Clutter.ActorAlign.CENTER, reactive: false }));
                const fileLbl = new St.Label({ text: fRes.name || '', x_expand: true, y_align: Clutter.ActorAlign.CENTER, reactive: false });
                fileLbl.clutter_text.ellipsize = Pango.EllipsizeMode.END;
                fileLbl.clutter_text.single_line_mode = true;
                rowBox.add_child(fileLbl);
                const fBtn = new St.Button({
                    style_class: 'sadeem-menu-search-row-item',
                    button_mask: St.ButtonMask.PRIMARY,
                    can_focus: true,
                    reactive: true,
                    track_hover: true,
                    x_expand: true,
                    x_align: Clutter.ActorAlign.FILL,
                    child: rowBox,
                });
                fBtn.connect('clicked', () => opts?.onActivateFile?.(fRes));
                this._searchButtons.push(fBtn);
                resultsBox.add_child(fBtn);
                if (idx === 0 && this._selectedSearchIndex < 0) this._setSelectedSearchIndex(0);
            }
        } else if (appResults.length === 0) {
            resultsBox.add_child(new St.Label({ text: I18n.t('no_results'), style_class: 'sadeem-menu-empty-status', reactive: false }));
        }

        if (this._layoutMode === 'classic' && this._searchListHost) {
            this._searchScroll = this._searchListHost;
            this._searchListHost.set_child(resultsBox);
            return;
        }
        this._classicSearchEntry = null;
        this._classicClearIcon = null;
        this._searchListHost = null;
        this.destroy_all_children();
        const scroll = new St.ScrollView({
            style_class: 'sadeem-menu-search-scroll',
            style: 'min-width: 0px; min-height: 0px;',
            overlay_scrollbars: true,
            hscrollbar_policy: St.PolicyType.NEVER,
            vscrollbar_policy: St.PolicyType.AUTOMATIC,
            enable_mouse_scrolling: true,
            x_expand: true,
            y_expand: true,
            child: resultsBox,
        });
        scroll.clip_to_allocation = true;
        this._searchScroll = scroll;
        this.add_child(scroll);
    }

    _setSelectedSearchIndex(idx) {
        if (this._selectedSearchIndex >= 0 && this._searchButtons[this._selectedSearchIndex])
            this._searchButtons[this._selectedSearchIndex].remove_style_class_name('sadeem-menu-result-selected');
        this._selectedSearchIndex = idx;
        const activeBtn = idx >= 0 ? this._searchButtons[idx] : null;
        if (activeBtn) {
            activeBtn.add_style_class_name('sadeem-menu-result-selected');
            try {
                const sv = (this._layoutMode === 'classic' && this._searchListHost) ? this._searchListHost : this._searchScroll;
                const adj = sv?.vadjustment;
                const box = activeBtn.get_allocation_box?.();
                if (adj && box) {
                    if (box.y1 < adj.value)
                        adj.value = box.y1;
                    else if (box.y2 > adj.value + adj.page_size)
                        adj.value = Math.max(0, box.y2 - adj.page_size);
                }
            } catch (_e) {}
        }
    }

    moveSearchSelection(delta) {
        if (this._searchResults.length === 0) return false;
        const cur = this._selectedSearchIndex < 0 ? 0 : this._selectedSearchIndex;
        const next = Math.max(0, Math.min(this._searchResults.length - 1, cur + delta));
        this._setSelectedSearchIndex(next);
        return true;
    }

    getSelectedSearchItem() {
        return this._selectedSearchIndex >= 0 ? (this._searchResults[this._selectedSearchIndex] || null) : null;
    }
}

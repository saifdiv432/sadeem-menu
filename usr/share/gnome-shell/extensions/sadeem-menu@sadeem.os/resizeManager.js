// resizeManager.js - Smooth 60fps Edge Resize Overlay (handle-only cursor & set_size during MOTION)
import Clutter from 'gi://Clutter';
import GObject from 'gi://GObject';
import St from 'gi://St';

import * as TileLayout from './tileLayout.js';

export function getResizeLimitsForLayout(layoutMode = 'board', workArea = null) {
    const waW = workArea?.width > 0 ? Math.round(workArea.width) : null;
    const waH = workArea?.height > 0 ? Math.round(workArea.height) : null;
    if (layoutMode === 'grid') {
        const minW = 480;
        const minH = 360;
        return {
            minW,
            maxW: waW ? Math.min(1800, Math.max(minW, waW - 20)) : 1800,
            minH,
            maxH: waH ? Math.min(1100, Math.max(minH, waH - 20)) : 1100,
            widthKey: 'grid-width',
            heightKey: 'grid-height',
        };
    }
    const minW = TileLayout.MIN_MENU_WIDTH;
    const minH = TileLayout.MIN_MENU_HEIGHT;
    return {
        minW,
        maxW: waW ? Math.min(TileLayout.MAX_MENU_WIDTH, Math.max(minW, waW - 20)) : TileLayout.MAX_MENU_WIDTH,
        minH,
        maxH: waH ? Math.min(TileLayout.MAX_MENU_HEIGHT, Math.max(minH, waH - 20)) : TileLayout.MAX_MENU_HEIGHT,
        widthKey: 'menu-width',
        heightKey: 'menu-height',
    };
}

export function computeResizeHandleBounds(width, height, isRtl, edgePx = 6, cornerPx = 14, openFromTop = false) {
    const w = Math.max(0, Math.round(Number(width) || 0));
    const h = Math.max(0, Math.round(Number(height) || 0));
    const rtl = Boolean(isRtl);
    const fromTop = Boolean(openFromTop);
    return {
        top: {
            x: rtl ? cornerPx : 0,
            y: fromTop ? Math.max(0, h - edgePx) : 0,
            width: Math.max(1, w - cornerPx),
            height: edgePx,
        },
        side: {
            x: rtl ? 0 : Math.max(0, w - edgePx),
            y: fromTop ? 0 : cornerPx,
            width: edgePx,
            height: Math.max(1, h - cornerPx),
        },
        corner: {
            x: rtl ? 0 : Math.max(0, w - cornerPx),
            y: fromTop ? Math.max(0, h - cornerPx) : 0,
            width: cornerPx,
            height: cornerPx,
        },
    };
}

export class ResizeOverlay extends St.Widget {
    static {
        GObject.registerClass(this);
    }

    constructor({ menuActor, rootStack, rootContainer, settings, getWorkArea, getIsTopAnchored, getLayoutMode, isRtl, isBlocked, onBeforeStart, onResizeMotion, onResizeCancelled, onCommitSize, onResizeCommitted }) {
        super({
            layout_manager: new Clutter.FixedLayout(),
            reactive: false,
            x_expand: true,
            y_expand: true,
        });
        this.set_text_direction(Clutter.TextDirection.LTR);

        this._menuActor = menuActor;
        this._rootStack = rootStack;
        this._rootContainer = rootContainer;
        this._settings = settings;
        this._getWorkArea = getWorkArea;
        this._getIsTopAnchored = getIsTopAnchored || (() => false);
        this._getLayoutMode = getLayoutMode || (() => 'board');
        this._isRtl = Boolean(isRtl);
        this._openFromTop = Boolean(this._getIsTopAnchored());
        this._isBlocked = isBlocked || (() => false);
        this._onBeforeStart = onBeforeStart || null;
        this._onResizeMotionCb = onResizeMotion || null;
        this._onResizeCancelled = onResizeCancelled || null;
        this._onCommitSize = onCommitSize || null;
        this._onResizeCommitted = onResizeCommitted || null;

        this._session = null;
        this._captureSigId = null;

        const sideCursor = this._isRtl ? Clutter.CursorType.W_RESIZE : Clutter.CursorType.E_RESIZE;
        const cornerCursor = this._isRtl ? Clutter.CursorType.NW_RESIZE : Clutter.CursorType.NE_RESIZE;

        this._topHandle = new St.Widget({
            style_class: 'sadeem-resize-handle-top',
            reactive: true,
            track_hover: true,
        });
        this._topHandle.set_cursor_type(Clutter.CursorType.N_RESIZE);

        this._sideHandle = new St.Widget({
            style_class: 'sadeem-resize-handle-side',
            reactive: true,
            track_hover: true,
        });
        this._sideHandle.set_cursor_type(sideCursor);

        this._cornerHandle = new St.Widget({
            style_class: 'sadeem-resize-handle-corner',
            reactive: true,
            track_hover: true,
        });
        this._cornerHandle.set_cursor_type(cornerCursor);
        this._syncHandleCursors();

        this.add_child(this._topHandle);
        this.add_child(this._sideHandle);
        this.add_child(this._cornerHandle);
        this.set_child_above_sibling(this._cornerHandle, null);

        const initLimits = getResizeLimitsForLayout(this._getLayoutMode?.());
        this.syncBounds(
            this._settings?.get_int?.(initLimits.widthKey) || TileLayout.DEFAULT_MENU_WIDTH,
            this._settings?.get_int?.(initLimits.heightKey) || TileLayout.DEFAULT_MENU_HEIGHT,
        );

        this._bindHandle(this._topHandle, 'top');
        this._bindHandle(this._sideHandle, 'side');
        this._bindHandle(this._cornerHandle, 'corner');
    }

    get isResizing() {
        return Boolean(this._session);
    }

    _syncHandleCursors() {
        const topCursor = this._openFromTop ? Clutter.CursorType.S_RESIZE : Clutter.CursorType.N_RESIZE;
        const cornerCursor = this._openFromTop
            ? (this._isRtl ? Clutter.CursorType.SW_RESIZE : Clutter.CursorType.SE_RESIZE)
            : (this._isRtl ? Clutter.CursorType.NW_RESIZE : Clutter.CursorType.NE_RESIZE);
        this._topHandle?.set_cursor_type(topCursor);
        this._cornerHandle?.set_cursor_type(cornerCursor);
    }

    syncBounds(width, height) {
        const w = Math.max(1, Math.round(Number(width) || 0));
        const h = Math.max(1, Math.round(Number(height) || 0));
        const nextTop = this._session ? this._session.openFromTop : Boolean(this._getIsTopAnchored?.());
        if (nextTop !== this._openFromTop) {
            this._openFromTop = nextTop;
            this._syncHandleCursors();
        }
        const bounds = computeResizeHandleBounds(w, h, this._isRtl, 6, 14, this._openFromTop);
        this.set_size(w, h);
        this._topHandle.set_position(bounds.top.x, bounds.top.y);
        this._topHandle.set_size(bounds.top.width, bounds.top.height);
        this._sideHandle.set_position(bounds.side.x, bounds.side.y);
        this._sideHandle.set_size(bounds.side.width, bounds.side.height);
        this._cornerHandle.set_position(bounds.corner.x, bounds.corner.y);
        this._cornerHandle.set_size(bounds.corner.width, bounds.corner.height);
    }

    _bindHandle(handle, edge) {
        handle.connect('button-press-event', (_h, ev) => {
            if (ev.get_button() !== Clutter.BUTTON_PRIMARY || this._isBlocked() || this._session)
                return Clutter.EVENT_PROPAGATE;
            this._onBeforeStart?.();
            const [startX, startY] = ev.get_coords();
            const [w, h] = this._rootStack.get_transformed_size();
            const workArea = this._getWorkArea?.() || { width: 1920, height: 1040 };
            const layoutMode = this._getLayoutMode?.() || 'board';
            const bounds = getResizeLimitsForLayout(layoutMode, workArea);
            const startW = Math.round(w || this._settings.get_int(bounds.widthKey));
            const startH = Math.round(h || this._settings.get_int(bounds.heightKey));
            const openFromTop = Boolean(this._getIsTopAnchored?.());
            this._session = {
                edge,
                openFromTop,
                startX,
                startY,
                startW,
                startH,
                activeW: startW,
                activeH: startH,
                workArea,
                bounds,
            };
            this._disconnectCapture();
            this._captureSigId = this._menuActor.connect('captured-event', (_m, e) => this._onCapturedEvent(e));
            return Clutter.EVENT_STOP;
        });
    }

    _disconnectCapture() {
        if (this._captureSigId && this._menuActor) {
            try {
                this._menuActor.disconnect(this._captureSigId);
            } catch (_e) {}
        }
        this._captureSigId = null;
    }

    _onResizeMotion(ev) {
        const s = this._session;
        if (!s)
            return Clutter.EVENT_PROPAGATE;
        const [sx, sy] = ev.get_coords();
        const dx = sx - s.startX;
        const dy = sy - s.startY;
        const layoutMode = this._getLayoutMode?.() || 'board';
        const { minW, minH, maxW, maxH } = s.bounds || getResizeLimitsForLayout(layoutMode, s.workArea);

        if (s.edge === 'side' || s.edge === 'corner') {
            const signedDx = this._isRtl ? -dx : dx;
            const widthMult = layoutMode === 'grid' ? 2 : 1;
            s.activeW = Math.round(TileLayout.clampNumber(s.startW + signedDx * widthMult, minW, maxW));
        }
        if (s.edge === 'top' || s.edge === 'corner') {
            const signedDy = s.openFromTop ? dy : -dy;
            s.activeH = Math.round(TileLayout.clampNumber(s.startH + signedDy, minH, maxH));
        }

        const activeW = s.activeW;
        const activeH = s.activeH;
        this._rootStack.set_size(activeW, activeH);
        this._rootContainer.set_size(activeW, activeH);
        this.syncBounds(activeW, activeH);
        this._onResizeMotionCb?.(activeW, activeH);
        return Clutter.EVENT_STOP;
    }

    _onCapturedEvent(ev) {
        const s = this._session;
        if (!s) {
            this._disconnectCapture();
            return Clutter.EVENT_PROPAGATE;
        }

        const type = ev.type();
        if (type === Clutter.EventType.KEY_PRESS && ev.get_key_symbol() === Clutter.KEY_Escape) {
            this.cancel();
            return Clutter.EVENT_STOP;
        }

        if (type === Clutter.EventType.MOTION)
            return this._onResizeMotion(ev);

        if (type === Clutter.EventType.BUTTON_RELEASE) {
            const finalW = s.activeW;
            const finalH = s.activeH;
            const widthKey = s.bounds?.widthKey || 'menu-width';
            const heightKey = s.bounds?.heightKey || 'menu-height';
            this._disconnectCapture();
            this._session = null;
            this.syncBounds(finalW, finalH);
            if (typeof this._onCommitSize === 'function') {
                this._onCommitSize(finalW, finalH);
            } else if (widthKey === 'grid-width') {
                this._settings.set_int('grid-width', finalW);
                this._settings.set_int('grid-height', finalH);
            } else {
                this._settings.set_int('menu-width', finalW);
                this._settings.set_int('menu-height', finalH);
            }
            this._onResizeCommitted?.(finalW, finalH);
            return Clutter.EVENT_STOP;
        }

        return Clutter.EVENT_PROPAGATE;
    }

    cancel() {
        const s = this._session;
        this._disconnectCapture();
        this._session = null;
        if (s) {
            this._rootStack?.set_size?.(s.startW, s.startH);
            this._rootContainer?.set_size?.(s.startW, s.startH);
            this.syncBounds(s.startW, s.startH);
            this._onResizeMotionCb?.(s.startW, s.startH);
        }
        this._onResizeCancelled?.();
    }

    destroy() {
        this._onBeforeStart = null;
        this._onResizeMotionCb = null;
        this._onResizeCancelled = null;
        this._onCommitSize = null;
        this._onResizeCommitted = null;
        this.cancel();
        this._menuActor = null;
        this._rootStack = null;
        this._rootContainer = null;
        this._settings = null;
        this._getWorkArea = null;
        this._getIsTopAnchored = null;
        this._getLayoutMode = null;
        super.destroy();
    }
}

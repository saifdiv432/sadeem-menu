// motion.js - Unified GPU-accelerated motion primitives for Sadeem Menu
// Unified Sadeem OS timings: show 260ms (EASE_OUT_QUINT), hide 180ms (EASE_IN_QUAD), morph 360ms (EASE_OUT_QUINT).
// Zero idle timers; respects St.Settings.get().enable_animations; always calls remove_all_transitions() from current state.

import Clutter from 'gi://Clutter';
import St from 'gi://St';

export const SHOW_DURATION_MS = 260;
export const HIDE_DURATION_MS = 180;
export const MORPH_DURATION_MS = 360;

export const SHOW_MODE = Clutter.AnimationMode.EASE_OUT_QUINT;
export const HIDE_MODE = Clutter.AnimationMode.EASE_IN_QUAD;
export const MORPH_MODE = Clutter.AnimationMode.EASE_OUT_QUINT;
export const MENU_ORIGIN_SCALE = 0.92;

let _animationsOverride = null;

export function setAnimationsOverrideForTest(enabledOrNull) {
    _animationsOverride = enabledOrNull === null ? null : Boolean(enabledOrNull);
}

export function isMotionEnabled() {
    if (_animationsOverride !== null)
        return _animationsOverride;
    try {
        const stSettings = St.Settings.get();
        if (stSettings && typeof stSettings.enable_animations === 'boolean')
            return stSettings.enable_animations;
    } catch (_e) {}
    return true;
}

export function effectiveDuration(durationMs, immediate = false) {
    if (immediate || !isMotionEnabled())
        return 0;
    return Math.max(0, Math.round(durationMs));
}

export function easeActor(actor, props, options = {}) {
    if (!actor || actor.is_destroyed?.())
        return false;

    const {
        duration = SHOW_DURATION_MS,
        mode = SHOW_MODE,
        immediate = false,
        onComplete = null,
    } = options;

    try {
        actor.remove_all_transitions?.();
    } catch (_e) {}

    const ms = effectiveDuration(duration, immediate);
    if (ms <= 0 || typeof actor.ease !== 'function') {
        for (const [k, v] of Object.entries(props || {})) {
            try {
                actor[k] = v;
            } catch (_e) {}
        }
        if (typeof onComplete === 'function')
            onComplete();
        return false;
    }

    const easeParams = { ...props, duration: ms, mode };
    if (typeof onComplete === 'function')
        easeParams.onComplete = onComplete;
    actor.ease(easeParams);
    return true;
}

/**
 * Pure helper computing edge pivot (pivotX, pivotY) and slide offset so the menu emerges from
 * its launcher button edge (scale 0.92 -> 1.0 + fade) and returns into it on close.
 */
export function computeMenuEdgeOrigin({
    isTopAnchored = false,
    isRtl = false,
    mode = 'board',
    buttonCenterX = NaN,
    menuX = NaN,
    menuW = 0,
} = {}) {
    if (mode === 'fullscreen')
        return { pivotX: 0.5, pivotY: 0.5, offsetY: 0 };

    const pivotY = isTopAnchored ? 0.0 : 1.0;
    const offsetY = isTopAnchored ? -10 : 10;
    let pivotX = (mode === 'grid' || mode === 'compact') ? 0.5 : (isRtl ? 0.92 : 0.08);
    if (Number.isFinite(buttonCenterX) && Number.isFinite(menuX) && menuW > 40) {
        const rel = (buttonCenterX - menuX) / menuW;
        if (Number.isFinite(rel))
            pivotX = Math.max(0.06, Math.min(0.94, rel));
    }
    return { pivotX, pivotY, offsetY };
}

/**
 * Hooks BoxPointer.open / BoxPointer.close so Sadeem Menu emerges from its launcher button
 * (pivot at button edge, scale 0.92 -> 1.0 + opacity fade over 260ms EASE_OUT_QUINT)
 * and returns to it on close (180ms EASE_IN_QUAD). Respects disabled animations & interrupts cleanly.
 */
export function installMenuPopupMotion(boxPointer, getOriginCtx) {
    if (!boxPointer || typeof boxPointer.open !== 'function' || boxPointer._sadeemMotionInstalled)
        return () => {};

    const origOpen = boxPointer.open;
    const origClose = boxPointer.close;
    boxPointer._sadeemMotionInstalled = true;
    let closingSeq = 0;

    const readOrigin = () => {
        const ctx = getOriginCtx?.() || {};
        let buttonCenterX = NaN;
        let menuX = NaN;
        let menuW = ctx.menuW || 0;
        try {
            if (ctx.buttonActor && !ctx.buttonActor.is_destroyed?.()) {
                const [bx] = ctx.buttonActor.get_transformed_position();
                const [bw] = ctx.buttonActor.get_transformed_size();
                if (Number.isFinite(bx) && Number.isFinite(bw) && bw > 0)
                    buttonCenterX = bx + bw * 0.5;
            }
            const [mx] = boxPointer.get_transformed_position();
            const [mw] = boxPointer.get_transformed_size();
            if (Number.isFinite(mx))
                menuX = mx;
            if (Number.isFinite(mw) && mw > 40)
                menuW = mw;
        } catch (_e) {}
        return computeMenuEdgeOrigin({
            isTopAnchored: Boolean(ctx.isTopAnchored),
            isRtl: Boolean(ctx.isRtl),
            mode: ctx.mode || 'board',
            buttonCenterX,
            menuX,
            menuW,
        });
    };

    boxPointer.open = function (animate, onComplete) {
        closingSeq += 1;
        const wasClosing = Boolean(boxPointer._sadeemClosing);
        boxPointer._sadeemClosing = false;
        boxPointer.remove_all_transitions?.();

        origOpen.call(this, 0);
        const { pivotX, pivotY, offsetY } = readOrigin();
        this.set_pivot_point?.(pivotX, pivotY);

        const immediate = (animate === 0) || !isMotionEnabled();
        if (immediate) {
            this.scale_x = 1.0;
            this.scale_y = 1.0;
            this.translation_y = 0;
            this.opacity = 255;
            onComplete?.();
            return;
        }

        if (!wasClosing) {
            this.scale_x = MENU_ORIGIN_SCALE;
            this.scale_y = MENU_ORIGIN_SCALE;
            this.translation_y = offsetY;
            this.opacity = 0;
        }
        easeActor(this, {
            scale_x: 1.0,
            scale_y: 1.0,
            translation_y: 0,
            opacity: 255,
        }, {
            duration: SHOW_DURATION_MS,
            mode: SHOW_MODE,
            onComplete: () => onComplete?.(),
        });
    };

    boxPointer.close = function (animate, onComplete) {
        const immediate = (animate === 0) || !isMotionEnabled() || !this.visible;
        closingSeq += 1;
        const mySeq = closingSeq;
        boxPointer.remove_all_transitions?.();

        if (immediate) {
            boxPointer._sadeemClosing = false;
            this.scale_x = 1.0;
            this.scale_y = 1.0;
            this.translation_y = 0;
            this.opacity = 255;
            origClose.call(this, 0, onComplete);
            return;
        }

        boxPointer._sadeemClosing = true;
        const { pivotX, pivotY, offsetY } = readOrigin();
        this.set_pivot_point?.(pivotX, pivotY);
        easeActor(this, {
            scale_x: MENU_ORIGIN_SCALE,
            scale_y: MENU_ORIGIN_SCALE,
            translation_y: offsetY,
            opacity: 0,
        }, {
            duration: HIDE_DURATION_MS,
            mode: HIDE_MODE,
            onComplete: () => {
                if (closingSeq !== mySeq)
                    return;
                boxPointer._sadeemClosing = false;
                this.scale_x = 1.0;
                this.scale_y = 1.0;
                this.translation_y = 0;
                this.opacity = 255;
                origClose.call(this, 0, onComplete);
            },
        });
    };

    return () => {
        try {
            boxPointer.remove_all_transitions?.();
            boxPointer.open = origOpen;
            boxPointer.close = origClose;
            delete boxPointer._sadeemMotionInstalled;
            delete boxPointer._sadeemClosing;
        } catch (_e) {}
    };
}

/**
 * Crossfade between views (e.g. Home <-> Search or Board <-> Grid/Classic/Compact/Fullscreen).
 */
export function crossfadeViewActor(actor, immediate = false) {
    if (!actor || actor.is_destroyed?.())
        return;
    const ms = effectiveDuration(SHOW_DURATION_MS, immediate);
    actor.remove_all_transitions?.();
    if (ms <= 0) {
        actor.opacity = 255;
        return;
    }
    actor.opacity = 0;
    easeActor(actor, { opacity: 255 }, {
        duration: SHOW_DURATION_MS,
        mode: SHOW_MODE,
    });
}

/**
 * Group modal enter (260ms EASE_OUT_QUINT, scale 0.92 -> 1.0 + fade) & exit (180ms EASE_IN_QUAD).
 */
export function animateModalEnter(overlay, backdrop, card, immediate = false) {
    if (!overlay || overlay.is_destroyed?.())
        return;
    overlay.visible = true;
    card?.set_pivot_point?.(0.5, 0.5);
    const ms = effectiveDuration(SHOW_DURATION_MS, immediate);
    backdrop?.remove_all_transitions?.();
    card?.remove_all_transitions?.();
    if (ms <= 0) {
        if (backdrop) backdrop.opacity = 255;
        if (card) {
            card.scale_x = 1.0;
            card.scale_y = 1.0;
            card.opacity = 255;
        }
        return;
    }
    if (backdrop) {
        backdrop.opacity = 0;
        easeActor(backdrop, { opacity: 255 }, { duration: SHOW_DURATION_MS, mode: SHOW_MODE });
    }
    if (card) {
        card.scale_x = MENU_ORIGIN_SCALE;
        card.scale_y = MENU_ORIGIN_SCALE;
        card.opacity = 0;
        easeActor(card, { scale_x: 1.0, scale_y: 1.0, opacity: 255 }, {
            duration: SHOW_DURATION_MS,
            mode: SHOW_MODE,
        });
    }
}

export function animateModalExit(overlay, backdrop, card, onHidden, immediate = false) {
    if (!overlay || overlay.is_destroyed?.()) {
        onHidden?.();
        return;
    }
    const ms = effectiveDuration(HIDE_DURATION_MS, immediate || !overlay.visible);
    backdrop?.remove_all_transitions?.();
    card?.remove_all_transitions?.();
    if (ms <= 0) {
        overlay.visible = false;
        if (backdrop) backdrop.opacity = 255;
        if (card) {
            card.scale_x = 1.0;
            card.scale_y = 1.0;
            card.opacity = 255;
        }
        onHidden?.();
        return;
    }
    card?.set_pivot_point?.(0.5, 0.5);
    if (backdrop)
        easeActor(backdrop, { opacity: 0 }, { duration: HIDE_DURATION_MS, mode: HIDE_MODE });
    easeActor(card, { scale_x: MENU_ORIGIN_SCALE, scale_y: MENU_ORIGIN_SCALE, opacity: 0 }, {
        duration: HIDE_DURATION_MS,
        mode: HIDE_MODE,
        onComplete: () => {
            if (!overlay.is_destroyed?.())
                overlay.visible = false;
            if (backdrop && !backdrop.is_destroyed?.())
                backdrop.opacity = 255;
            if (card && !card.is_destroyed?.()) {
                card.scale_x = 1.0;
                card.scale_y = 1.0;
                card.opacity = 255;
            }
            onHidden?.();
        },
    });
}

/**
 * Context menu enter (260ms EASE_OUT_QUINT from click pivot, scale 0.92 -> 1.0 + fade)
 * and exit (180ms EASE_IN_QUAD back to 0.92 + fade).
 */
export function animateContextEnter(menuBox, { pivotX = 0.0, pivotY = 0.0, immediate = false } = {}) {
    if (!menuBox || menuBox.is_destroyed?.())
        return;
    menuBox.set_pivot_point?.(pivotX, pivotY);
    const ms = effectiveDuration(SHOW_DURATION_MS, immediate);
    menuBox.remove_all_transitions?.();
    if (ms <= 0) {
        menuBox.scale_x = 1.0;
        menuBox.scale_y = 1.0;
        menuBox.opacity = 255;
        return;
    }
    menuBox.scale_x = MENU_ORIGIN_SCALE;
    menuBox.scale_y = MENU_ORIGIN_SCALE;
    menuBox.opacity = 0;
    easeActor(menuBox, { scale_x: 1.0, scale_y: 1.0, opacity: 255 }, {
        duration: SHOW_DURATION_MS,
        mode: SHOW_MODE,
    });
}

export function animateContextExit(overlay, menuBox, onHidden, immediate = false) {
    if (!overlay || overlay.is_destroyed?.()) {
        onHidden?.();
        return;
    }
    const ms = effectiveDuration(HIDE_DURATION_MS, immediate || !overlay.visible);
    menuBox?.remove_all_transitions?.();
    if (ms <= 0) {
        overlay.visible = false;
        if (menuBox) {
            menuBox.scale_x = 1.0;
            menuBox.scale_y = 1.0;
            menuBox.opacity = 255;
        }
        onHidden?.();
        return;
    }
    easeActor(menuBox, { scale_x: MENU_ORIGIN_SCALE, scale_y: MENU_ORIGIN_SCALE, opacity: 0 }, {
        duration: HIDE_DURATION_MS,
        mode: HIDE_MODE,
        onComplete: () => {
            if (!overlay.is_destroyed?.())
                overlay.visible = false;
            if (menuBox && !menuBox.is_destroyed?.()) {
                menuBox.scale_x = 1.0;
                menuBox.scale_y = 1.0;
                menuBox.opacity = 255;
            }
            onHidden?.();
        },
    });
}

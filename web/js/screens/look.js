/* Her look, and yours.
 *
 * The companion's face is four ids (hair, hair colour, skin, background) that
 * every screen draws from. This file is where they are chosen: pick a swatch,
 * see it on the portrait immediately, and the change is saved a moment later.
 *
 * Your own avatar has a third option the companion does not: a photo. It is
 * downscaled to 512px here before upload — a phone camera writes megabytes for
 * something shown at 96px, and the server stores what it is given.
 *
 * Routes:
 *   #/look     the companion (reachable from Space and Profile)
 *   #/me-look  your own avatar
 */
import { api } from '../api.js';
import { html, toast } from '../dom.js';
import { state, route, go, loadSession, mountGuard } from '../state.js';
import { topbar, loadingBlock } from '../ui.js';
import { t } from '../i18n.js';
import {
  options, DEFAULT_AVATAR, companionPortrait, userAvatar, lookGroups,
  preparePhoto, uploadAvatar, avatarStyle, hairClass,
} from '../avatar.js';

function swatchRows(av) {
  return lookGroups(av);
}

/** Repaint a portrait element in place, so a tap shows up before the network. */
function repaint(box, av, kind) {
  if (!box) return;
  if (kind === 'user') {
    box.className = `user-avatar xl user-drawn ${hairClass(av)}`;
    box.setAttribute('style', avatarStyle(av));
  } else {
    const p = box.querySelector('.portrait');
    if (p) {
      p.className = `portrait ${hairClass(av)}`;
      p.setAttribute('style', avatarStyle(av));
    }
    // The stage behind her is the background choice — without this the
    // background swatch looks like a no-op, because only the 30px thumbnails
    // inside the picker ever moved.
    box.setAttribute('style', avatarStyle(av));
  }
}

/* --------------------------------------------------------------- companion */

route('look', () => {
  if (!state.me || !state.companion) return html`<div class="screen">${loadingBlock()}</div>`;
  const name = state.companion.name;
  const av = { ...DEFAULT_AVATAR, ...(state.companion.avatar || {}) };

  return html`
  <div class="screen">
    <div class="scroll no-nav">
      ${topbar({ back: 'profile', eyebrow: t('look.eyebrow', { name }), title: t('look.title') })}
      <p class="sub">${t('look.sub', { name })}</p>

      <div class="portrait-stage look-stage" id="look-stage">
        ${companionPortrait(av, { spark: true })}
      </div>

      <div class="look-list" id="look-list">${swatchRows(av, 'cmp')}</div>

      <div class="row mt-24" style="gap:8px;flex-wrap:wrap">
        <button class="btn accent block" type="button" id="look-done">${t('common.done')}</button>
        <button class="btn ghost" type="button" id="look-reset">${t('look.reset')}</button>
      </div>
      <p class="tiny mt-12" id="look-status">${t('look.savedAuto')}</p>
      <div style="height:12px"></div>
    </div>
  </div>`;
}, {
  onMount: (root) => {
    const stillHere = mountGuard();
    let av = { ...DEFAULT_AVATAR, ...(state.companion.avatar || {}) };
    const stage = root.querySelector('#look-stage');
    const status = root.querySelector('#look-status');
    let timer = null;
    let inflight = false;
    let dirty = false;

    const save = async () => {
      if (inflight) { dirty = true; return; }
      inflight = true;
      try {
        await api.patch(`/companions/${state.companion.id}`, { avatar: av });
        // Keep the local copy in step so going back does not show the old face
        // for one frame before `/auth/me` lands.
        state.companion.avatar = { ...av };
        if (status) status.textContent = t('look.saved');
      } catch (err) {
        if (status) status.textContent = err.display || err.message || t('look.saveFail');
      } finally {
        inflight = false;
        if (dirty) { dirty = false; save(); }
      }
    };

    root.querySelectorAll('[data-pick]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const field = btn.getAttribute('data-pick');
        const value = btn.getAttribute('data-value');
        av = { ...av, [field]: value };
        root.querySelectorAll(`[data-pick="${field}"]`).forEach((x) => {
          const on = x === btn;
          x.classList.toggle('on', on);
          x.setAttribute('aria-pressed', String(on));
        });
        repaint(stage, av, 'cmp');
        if (status) status.textContent = t('look.saving');
        // 400ms is long enough to coalesce a burst of taps on one row and
        // short enough that letting go of the phone saves it.
        clearTimeout(timer);
        timer = setTimeout(save, 400);
      });
    });

    root.querySelector('#look-reset').addEventListener('click', () => {
      av = { ...DEFAULT_AVATAR };
      Object.keys(DEFAULT_AVATAR).forEach((field) => {
        root.querySelectorAll(`[data-pick="${field}"]`).forEach((x) => {
          const on = x.getAttribute('data-value') === av[field];
          x.classList.toggle('on', on);
          x.setAttribute('aria-pressed', String(on));
        });
      });
      repaint(stage, av, 'cmp');
      clearTimeout(timer);
      timer = setTimeout(save, 200);
    });

    root.querySelector('#look-done').addEventListener('click', async () => {
      clearTimeout(timer);
      await save();
      if (stillHere()) go('profile');
    });
  },
});

/* ------------------------------------------------------------------- yours */

function drawnUserAvatar(av) {
  return html`<span class="user-avatar xl user-drawn ${hairClass(av)}"
    data-avatar-kind="drawn" style="${avatarStyle(av)}">
    <span class="mini"><i class="hair"></i><i class="face"></i></span>
  </span>`;
}

route('me-look', () => {
  if (!state.me) return html`<div class="screen">${loadingBlock()}</div>`;
  const me = state.me;
  const current = me.avatar || { kind: 'initials' };
  const av = { ...DEFAULT_AVATAR, ...(current.kind === 'drawn' ? current : {}) };

  return html`
  <div class="screen">
    <div class="scroll no-nav">
      ${topbar({ back: 'profile', eyebrow: t('meLook.eyebrow'), title: t('meLook.title') })}
      <p class="sub">${t('meLook.sub')}</p>

      <div class="me-avatar-stage" id="me-stage">
        ${current.kind === 'photo'
          ? userAvatar(me, { size: 'xl' })
          : current.kind === 'drawn'
            ? drawnUserAvatar(av)
            : userAvatar(me, { size: 'xl' })}
      </div>

      <div class="card mt-16">
        <div class="card-title">${t('meLook.photoTitle')}</div>
        <p class="card-desc">${t('meLook.photoDesc')}</p>
        <div class="row mt-12" style="gap:8px;flex-wrap:wrap">
          <button class="btn sm accent" type="button" id="me-photo">${t('meLook.upload')}</button>
          <button class="btn sm ghost" type="button" id="me-initials">${t('meLook.useInitials')}</button>
        </div>
        <input id="me-file" type="file" accept="image/*" hidden>
        <p class="tiny mt-8" id="me-photo-status"></p>
      </div>

      <div class="section-head mt-24"><h2>${t('meLook.drawnTitle')}</h2></div>
      <p class="sub">${t('meLook.drawnSub')}</p>
      <div class="look-list" id="me-list">${swatchRows(av, 'me')}</div>

      <button class="btn block mt-24" type="button" id="me-drawn">${t('meLook.useDrawn')}</button>
      <div style="height:12px"></div>
    </div>
  </div>`;
}, {
  onMount: (root) => {
    const stillHere = mountGuard();
    const stage = root.querySelector('#me-stage');
    const list = root.querySelector('#me-list');
    const status = root.querySelector('#me-photo-status');
    const file = root.querySelector('#me-file');
    let av = { ...DEFAULT_AVATAR, ...(state.me.avatar && state.me.avatar.kind === 'drawn'
      ? state.me.avatar : {}) };

    const setMeAvatar = (payload) => {
      if (state.me) state.me.avatar = payload;
    };

    root.querySelectorAll('[data-pick]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const field = btn.getAttribute('data-pick');
        av = { ...av, [field]: btn.getAttribute('data-value') };
        root.querySelectorAll(`[data-pick="${field}"]`).forEach((x) => {
          const on = x === btn;
          x.classList.toggle('on', on);
          x.setAttribute('aria-pressed', String(on));
        });
        repaint(stage, av, 'user');
      });
    });

    const applyDrawn = async () => {
      try {
        const data = await api.patch('/auth/avatar', { kind: 'drawn', ...av });
        setMeAvatar(data.avatar);
        toast(t('meLook.savedDrawn'), 'good');
        if (stillHere()) go('profile');
      } catch (err) {
        toast(err.display || err.message || t('meLook.saveFail'), 'error');
      }
    };
    root.querySelector('#me-drawn').addEventListener('click', applyDrawn);

    root.querySelector('#me-initials').addEventListener('click', async () => {
      try {
        const data = await api.patch('/auth/avatar', { kind: 'initials' });
        setMeAvatar(data.avatar);
        toast(t('meLook.savedInitials'), 'good');
        if (stillHere()) go('profile');
      } catch (err) {
        toast(err.display || err.message || t('meLook.saveFail'), 'error');
      }
    });

    root.querySelector('#me-photo').addEventListener('click', () => file.click());
    file.addEventListener('change', async () => {
      const chosen = file.files && file.files[0];
      if (!chosen) return;
      if (status) status.textContent = t('meLook.uploading');
      try {
        const blob = await preparePhoto(chosen);
        const data = await uploadAvatar(blob);
        setMeAvatar(data.avatar);
        if (status) status.textContent = t('meLook.uploaded');
        toast(t('meLook.savedPhoto'), 'good');
        // Show the new photo right away rather than waiting for the round trip
        // back through `/auth/me`.
        if (stillHere() && stage) {
          stage.innerHTML = userAvatar({ ...state.me, avatar: data.avatar }, { size: 'xl' });
        }
      } catch (err) {
        if (status) status.textContent = t('meLook.uploadFail');
        toast(err.display || err.message || t('meLook.uploadFail'), 'error');
      } finally {
        file.value = '';
      }
    });

    // The list only matters for the drawn look; dim it while a photo is shown
    // so it does not read as "this is what you look like now".
    if (state.me.avatar && state.me.avatar.kind === 'photo' && list) {
      list.classList.add('muted');
    }
  },
});

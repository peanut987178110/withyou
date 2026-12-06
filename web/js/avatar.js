/* One avatar, drawn everywhere.
 *
 * The companion and the person are both drawn from the same four ids — hair
 * shape, hair colour, skin, background — which the server validates and the
 * `/meta` payload describes. Nothing here ships an image: the face is four
 * `div`s and a handful of gradients, so it scales to a 28px chat chip and a
 * 292px wardrobe stage from the same markup.
 *
 * The person may also use a photo. That is the one case with a real file; it
 * lives behind an unguessable URL (`GET /avatars/<key>`) and arrives here as
 * `{kind:'photo', url}`.
 */
import { html, raw } from './dom.js';
import { state } from './state.js';
import { api } from './api.js';
import { t } from './i18n.js';

const FALLBACK = {
  hair: ['bob', 'long', 'bun', 'curls', 'short'],
  hair_color: [
    { id: 'espresso', from: '#3a2b33', to: '#86586a' },
    { id: 'ink', from: '#20222c', to: '#4c5268' },
    { id: 'auburn', from: '#6d3b2a', to: '#a9603f' },
    { id: 'plum', from: '#4b2a4e', to: '#8a5a86' },
    { id: 'sand', from: '#8a6b45', to: '#c9a271' },
    { id: 'silver', from: '#8f8f9c', to: '#d2d3dc' },
  ],
  skin: [
    { id: 'warm', from: '#f0c4ac', to: '#d99d84' },
    { id: 'light', from: '#f7dac6', to: '#e2b39b' },
    { id: 'tan', from: '#dba173', to: '#b97a52' },
    { id: 'deep', from: '#9a6242', to: '#6f4229' },
    { id: 'olive', from: '#e0b98f', to: '#bd9166' },
  ],
  bg: [
    { id: 'peach', from: '#f6e3d4', mid: '#e8d6e2', to: '#b9c1f5' },
    { id: 'lilac', from: '#eee7fb', mid: '#d9d2f2', to: '#a9a8ef' },
    { id: 'mint', from: '#eaf4ee', mid: '#cfe6da', to: '#a9cfc4' },
    { id: 'dusk', from: '#e6e2f2', mid: '#c3bfe0', to: '#8e8cc7' },
    { id: 'sand', from: '#f7efe2', mid: '#ecdcc4', to: '#c8ae8b' },
    { id: 'rose', from: '#fbe9ec', mid: '#f2d3dc', to: '#d9a9bf' },
  ],
};

export const DEFAULT_AVATAR = { hair: 'bob', hair_color: 'espresso', skin: 'warm', bg: 'peach' };

/** The catalogue, from `/meta` when the server provided one. */
export function options() {
  const fromMeta = state.meta && state.meta.avatar_options;
  return fromMeta && fromMeta.hair ? fromMeta : FALLBACK;
}

function find(list, id) {
  return (list || []).find((o) => o.id === id) || null;
}

function sets(list) {
  return Array.isArray(list) ? list.length : Object.keys(list || {}).length;
}

/** Turn four ids into the CSS custom properties the portrait reads. */
export function avatarStyle(av) {
  const o = options();
  const hairList = Array.isArray(o.hair)
    ? o.hair.map((h) => (typeof h === 'string' ? { id: h } : h))
    : [];
  const hairId = (av && av.hair) || DEFAULT_AVATAR.hair;
  // Hair shapes are ids only; colour comes from its own list.
  if (hairList.length && !hairList.some((h) => h.id === hairId)) {
    // Unknown id (older client): keep the class harmless.
  }
  const hc = find(o.hair_color, (av && av.hair_color) || DEFAULT_AVATAR.hair_color) || o.hair_color[0];
  const sk = find(o.skin, (av && av.skin) || DEFAULT_AVATAR.skin) || o.skin[0];
  const bg = find(o.bg, (av && av.bg) || DEFAULT_AVATAR.bg) || o.bg[0];
  return [
    `--hair-a:${hc.from}`, `--hair-b:${hc.to}`,
    `--skin-a:${sk.from}`, `--skin-b:${sk.to}`,
    `--bg-a:${bg.from}`, `--bg-b:${bg.mid}`, `--bg-c:${bg.to}`,
  ].join(';');
}

export function hairClass(av) {
  const o = options();
  const ids = Array.isArray(o.hair)
    ? o.hair.map((h) => (typeof h === 'string' ? h : h.id))
    : FALLBACK.hair;
  const id = (av && av.hair) || DEFAULT_AVATAR.hair;
  return ids.includes(id) ? `p-hair-${id}` : `p-hair-${DEFAULT_AVATAR.hair}`;
}

/**
 * The full portrait. Sized by whatever container it lands in — the wardrobe
 * stage and the look picker both use it, at different heights.
 */
export function companionPortrait(av, opts = {}) {
  const a = { ...DEFAULT_AVATAR, ...(av || {}) };
  const cls = ['portrait', hairClass(a), opts.cls || ''].filter(Boolean).join(' ');
  return html`<div class="${cls}" style="${avatarStyle(a)}">
    <div class="hair"></div><div class="face"></div>
    <div class="body"></div><div class="collar"></div>
    ${opts.spark ? html`<span class="spark">✦</span>` : ''}
  </div>`;
}

/**
 * Her face at chip size — the chat header, and anywhere a 38px circle is all
 * the room there is. Same four variables, same hair class, so the chip and the
 * wardrobe are recognisably the same person.
 */
export function companionChip(av, cls = '') {
  const a = { ...DEFAULT_AVATAR, ...(av || {}) };
  return html`<span class="avatar avatar-drawn ${hairClass(a)} ${cls}"
    data-avatar-kind="drawn" style="${avatarStyle(a)}">
    <span class="mini"><i class="hair"></i><i class="face"></i></span>
  </span>`;
}

/**
 * The person's own avatar.
 *
 * Three kinds, one component: a photo if they uploaded one, a drawn face if
 * they picked one, their initials otherwise — which is what every account had
 * before this existed, so nobody's name disappears from their own profile.
 */
export function userAvatar(me, opts = {}) {
  const kind = opts.size || 'md';
  const av = (me && me.avatar) || {};
  if (av.kind === 'photo' && av.url) {
    return html`<span class="user-avatar ${kind}" data-avatar-kind="photo">
      <img src="${av.url}" alt="" loading="lazy" decoding="async">
    </span>`;
  }
  if (av.kind === 'drawn') {
    const a = { ...DEFAULT_AVATAR, ...av };
    return html`<span class="user-avatar ${kind} user-drawn ${hairClass(a)}"
      data-avatar-kind="drawn" style="${avatarStyle(a)}">
      <span class="mini"><i class="hair"></i><i class="face"></i></span>
    </span>`;
  }
  const name = (me && (me.display_name || me.email)) || '';
  return html`<span class="user-avatar ${kind}" data-avatar-kind="initials">${initialsOf(name)}</span>`;
}

export function initialsOf(name) {
  const parts = String(name || '').trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return '?';
  return (parts[0][0] + (parts[1] ? parts[1][0] : '')).toUpperCase();
}

/** Small circular preview used in the picker's swatch grid. */
export function swatch(kind, id, selected) {
  const o = options();
  if (kind === 'hair') {
    return html`<button class="look-swatch hair-swatch ${selected ? 'on' : ''}" type="button"
      data-pick="hair" data-value="${id}" aria-pressed="${selected ? 'true' : 'false'}">
      <span class="thumb ${'p-hair-' + id}"><i class="th-hair"></i><i class="th-face"></i></span>
    </button>`;
  }
  if (kind === 'hair_color') {
    const c = find(o.hair_color, id) || o.hair_color[0];
    return html`<button class="look-swatch color-swatch ${selected ? 'on' : ''}" type="button"
      data-pick="hair_color" data-value="${id}" aria-pressed="${selected ? 'true' : 'false'}"
      style="--sw-a:${c.from};--sw-b:${c.to}" aria-label="${id}"></button>`;
  }
  if (kind === 'skin') {
    const c = find(o.skin, id) || o.skin[0];
    return html`<button class="look-swatch color-swatch ${selected ? 'on' : ''}" type="button"
      data-pick="skin" data-value="${id}" aria-pressed="${selected ? 'true' : 'false'}"
      style="--sw-a:${c.from};--sw-b:${c.to}" aria-label="${id}"></button>`;
  }
  const c = find(o.bg, id) || o.bg[0];
  return html`<button class="look-swatch bg-swatch ${selected ? 'on' : ''}" type="button"
    data-pick="bg" data-value="${id}" aria-pressed="${selected ? 'true' : 'false'}"
    style="--sw-a:${c.from};--sw-b:${c.mid};--sw-c:${c.to}" aria-label="${id}"></button>`;
}

/**
 * All four swatch rows, for the picker and for the create screen.
 *
 * Rendered from the catalogue rather than a fixed list, so adding a hair
 * colour on the server shows up in both places without a client change.
 */
export function lookGroups(av) {
  const o = options();
  const fields = [
    { key: 'hair', labelKey: 'look.hair' },
    { key: 'hair_color', labelKey: 'look.hairColor' },
    { key: 'skin', labelKey: 'look.skin' },
    { key: 'bg', labelKey: 'look.background' },
  ];
  return fields.map((g) => {
    const ids = (o[g.key] || []).map((entry) => (typeof entry === 'string' ? entry : entry.id));
    return html`
      <div class="look-group">
        <div class="look-label">${t(g.labelKey)}</div>
        <div class="look-swatches" role="group" aria-label="${t(g.labelKey)}">
          ${ids.map((id) => swatch(g.key, id, av[g.key] === id))}
        </div>
      </div>`;
  });
}

/** Shrink a chosen photo to something worth storing.
 *
 * A modern phone camera writes 4–8 MB for a picture that will be shown at 96px.
 * The crop is square (cover) because every place this is displayed is a circle;
 * keeping the full frame would mean the face sits off-centre in the chip.
 */
export async function preparePhoto(file) {
  if (!file) throw new Error('no file');
  if (!/^image\//.test(file.type || '')) throw new Error('not an image');
  const URL_ = window.URL || window.webkitURL;
  const url = URL_.createObjectURL(file);
  try {
    const img = await new Promise((resolve, reject) => {
      const el = new Image();
      el.onload = () => resolve(el);
      el.onerror = () => reject(new Error('decode failed'));
      el.src = url;
    });
    const side = Math.min(img.naturalWidth || 0, img.naturalHeight || 0);
    if (!side) throw new Error('empty image');
    const target = 512;
    const canvas = document.createElement('canvas');
    canvas.width = target;
    canvas.height = target;
    const ctx = canvas.getContext('2d');
    ctx.imageSmoothingQuality = 'high';
    const sx = (img.naturalWidth - side) / 2;
    const sy = (img.naturalHeight - side) / 2;
    ctx.drawImage(img, sx, sy, side, side, 0, 0, target, target);
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, 'image/jpeg', 0.86));
    if (!blob) throw new Error('encode failed');
    return blob;
  } finally {
    URL_.revokeObjectURL(url);
  }
}

export async function uploadAvatar(blob) {
  return api.upload('/auth/avatar', blob, {
    contentType: 'image/jpeg',
    expect: 'json',
  });
}

/**
 * Crisp inline SVG sprites for Mario-inspired characters, items, and badges.
 */
(function () {
  const AVATARS = {
    mario: `
      <svg viewBox="0 0 32 32" class="sprite-svg" aria-hidden="true">
        <rect x="6" y="4" width="20" height="8" rx="3" fill="#E52521"/>
        <rect x="4" y="10" width="24" height="4" rx="2" fill="#B71C1C"/>
        <circle cx="16" cy="8" r="3.2" fill="#FFFFFF"/>
        <path d="M14.3 9.5V6.5l1.7 1.7 1.7-1.7v3" stroke="#E52521" stroke-width="1.2" fill="none" stroke-linecap="round"/>
        <rect x="7" y="14" width="18" height="12" rx="4" fill="#FCD5B5"/>
        <rect x="10" y="17" width="3" height="4" rx="1" fill="#1F2937"/>
        <rect x="19" y="17" width="3" height="4" rx="1" fill="#1F2937"/>
        <rect x="9" y="22" width="14" height="3.2" rx="1.5" fill="#4B2C20"/>
      </svg>`,
    luigi: `
      <svg viewBox="0 0 32 32" class="sprite-svg" aria-hidden="true">
        <rect x="6" y="4" width="20" height="8" rx="3" fill="#43B047"/>
        <rect x="4" y="10" width="24" height="4" rx="2" fill="#2E7D32"/>
        <circle cx="16" cy="8" r="3.2" fill="#FFFFFF"/>
        <path d="M14.8 6.4v3h2.6" stroke="#43B047" stroke-width="1.3" fill="none" stroke-linecap="round"/>
        <rect x="7" y="14" width="18" height="12" rx="4" fill="#FCD5B5"/>
        <rect x="10" y="17" width="3" height="4" rx="1" fill="#1F2937"/>
        <rect x="19" y="17" width="3" height="4" rx="1" fill="#1F2937"/>
        <rect x="9" y="22" width="14" height="3.2" rx="1.5" fill="#4B2C20"/>
      </svg>`,
    toad: `
      <svg viewBox="0 0 32 32" class="sprite-svg" aria-hidden="true">
        <ellipse cx="16" cy="12" rx="13" ry="9" fill="#FFFFFF" stroke="#1E293B" stroke-width="1.5"/>
        <circle cx="16" cy="9" r="3.5" fill="#E52521"/>
        <circle cx="7.5" cy="12" r="2.6" fill="#E52521"/>
        <circle cx="24.5" cy="12" r="2.6" fill="#E52521"/>
        <rect x="8" y="17" width="16" height="10" rx="4" fill="#FDE0C6" stroke="#1E293B" stroke-width="1.3"/>
        <rect x="11" y="20" width="2.5" height="3.5" rx="1" fill="#1F2937"/>
        <rect x="18.5" y="20" width="2.5" height="3.5" rx="1" fill="#1F2937"/>
      </svg>`,
    yoshi: `
      <svg viewBox="0 0 32 32" class="sprite-svg" aria-hidden="true">
        <circle cx="16" cy="16" r="12" fill="#43B047" stroke="#1E293B" stroke-width="1.5"/>
        <circle cx="20" cy="17" r="7" fill="#7AD957"/>
        <circle cx="13" cy="11" r="4" fill="#FFFFFF" stroke="#1E293B" stroke-width="1.2"/>
        <circle cx="13.5" cy="11.5" r="1.7" fill="#111827"/>
        <circle cx="20" cy="21" r="1.3" fill="#2E7D32"/>
        <path d="M5 10l3-2v4zM6 16l3-2v4z" fill="#E52521"/>
      </svg>`,
    peach: `
      <svg viewBox="0 0 32 32" class="sprite-svg" aria-hidden="true">
        <path d="M6 14L8 5l5 5 3-6 3 6 5-5 2 9z" fill="#FBD000" stroke="#92400E" stroke-width="1.4" stroke-linejoin="round"/>
        <circle cx="16" cy="10" r="1.7" fill="#E52521"/>
        <circle cx="10.5" cy="11" r="1.3" fill="#2563EB"/>
        <circle cx="21.5" cy="11" r="1.3" fill="#2563EB"/>
        <rect x="8" y="15" width="16" height="12" rx="5" fill="#FDE0C6" stroke="#92400E" stroke-width="1.2"/>
        <circle cx="13" cy="20" r="1.5" fill="#1D4ED8"/>
        <circle cx="19" cy="20" r="1.5" fill="#1D4ED8"/>
        <path d="M14 23.5q2 1.5 4 0" stroke="#E11D48" stroke-width="1.4" fill="none" stroke-linecap="round"/>
      </svg>`,
    star: `
      <svg viewBox="0 0 32 32" class="sprite-svg" aria-hidden="true">
        <polygon points="16,2 20.3,10.8 30,12.2 23,19 24.7,28.7 16,24.1 7.3,28.7 9,19 2,12.2 11.7,10.8"
                 fill="#FBD000" stroke="#92400E" stroke-width="1.6" stroke-linejoin="round"/>
        <rect x="12.5" y="13" width="2.2" height="5" rx="1" fill="#111827"/>
        <rect x="17.3" y="13" width="2.2" height="5" rx="1" fill="#111827"/>
      </svg>`,
  };

  const ICONS = {
    coin: `
      <svg viewBox="0 0 24 24" class="sprite-svg" aria-hidden="true">
        <ellipse cx="12" cy="12" rx="8.5" ry="10" fill="#FBD000" stroke="#92400E" stroke-width="1.8"/>
        <ellipse cx="12" cy="12" rx="5.5" ry="7.2" fill="#FDE047"/>
        <rect x="10.6" y="7.2" width="2.8" height="9.6" rx="1.2" fill="#B45309"/>
      </svg>`,
    mushroom: `
      <svg viewBox="0 0 24 24" class="sprite-svg" aria-hidden="true">
        <path d="M3 13a9 9 0 0 1 18 0z" fill="#E52521" stroke="#1E293B" stroke-width="1.5"/>
        <circle cx="12" cy="8.5" r="2.6" fill="#FFFFFF"/>
        <circle cx="6.8" cy="10.8" r="1.7" fill="#FFFFFF"/>
        <circle cx="17.2" cy="10.8" r="1.7" fill="#FFFFFF"/>
        <rect x="7" y="13" width="10" height="8" rx="3" fill="#FDE0C6" stroke="#1E293B" stroke-width="1.5"/>
        <rect x="9.5" y="15.2" width="1.6" height="3" rx="0.7" fill="#1E293B"/>
        <rect x="12.9" y="15.2" width="1.6" height="3" rx="0.7" fill="#1E293B"/>
      </svg>`,
    star: AVATARS.star,
    flower: `
      <svg viewBox="0 0 24 24" class="sprite-svg" aria-hidden="true">
        <rect x="10.8" y="13" width="2.4" height="8" fill="#43B047"/>
        <ellipse cx="12" cy="9" rx="8" ry="5.5" fill="#E52521" stroke="#1E293B" stroke-width="1.4"/>
        <ellipse cx="12" cy="9" rx="5" ry="3.5" fill="#FBD000"/>
        <ellipse cx="12" cy="9" rx="2.5" ry="1.8" fill="#FFFFFF"/>
      </svg>`,
    pipe: `
      <svg viewBox="0 0 24 24" class="sprite-svg" aria-hidden="true">
        <rect x="3" y="4" width="18" height="5" rx="1" fill="#43B047" stroke="#14532D" stroke-width="1.5"/>
        <rect x="5" y="9" width="14" height="12" fill="#2E9D3B" stroke="#14532D" stroke-width="1.5"/>
        <rect x="6" y="5" width="3" height="3" fill="#86EFAC" opacity="0.7"/>
        <rect x="7" y="10" width="2.5" height="10" fill="#86EFAC" opacity="0.5"/>
      </svg>`,
    crown: `
      <svg viewBox="0 0 24 24" class="sprite-svg" aria-hidden="true">
        <path d="M3 18L4.5 7l5 5 2.5-6 2.5 6 5-5L21 18z" fill="#FBD000" stroke="#92400E" stroke-width="1.6" stroke-linejoin="round"/>
        <rect x="3" y="18" width="18" height="3" rx="1" fill="#D97706"/>
      </svg>`,
    flag: `
      <svg viewBox="0 0 24 24" class="sprite-svg" aria-hidden="true">
        <rect x="5" y="4" width="2.4" height="18" fill="#E2E8F0" stroke="#1E293B" stroke-width="1.2"/>
        <circle cx="6.2" cy="4" r="2.2" fill="#FBD000" stroke="#92400E" stroke-width="1.2"/>
        <polygon points="7.4,5 20,8.5 7.4,12.5" fill="#E52521" stroke="#1E293B" stroke-width="1.2"/>
      </svg>`,
    castle: `
      <svg viewBox="0 0 24 24" class="sprite-svg" aria-hidden="true">
        <path d="M4 21V9h3v2h2V6h6v5h2V9h3v12z" fill="#CBD5E1" stroke="#1E293B" stroke-width="1.4"/>
        <path d="M10 21v-5a2 2 0 0 1 4 0v5z" fill="#1E293B"/>
        <rect x="11" y="2" width="2" height="4" fill="#E52521"/>
      </svg>`,
  };

  window.MarioSprites = {
    AVATARS,
    ICONS,
    avatar(name) {
      return AVATARS[name] || AVATARS.mario;
    },
    icon(name) {
      return ICONS[name] || ICONS.coin;
    },
  };
})();

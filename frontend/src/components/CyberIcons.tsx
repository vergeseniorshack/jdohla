// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
interface IconProps {
  size?: number;
  className?: string;
}

export function IconBoosterPack({ size = 22, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 28 28" fill="none" className={className} aria-hidden="true">
      <rect x="5" y="3" width="18" height="22" rx="2.5" stroke="currentColor" strokeWidth="1.9" fill="rgba(56,189,248,0.14)" />
      <path d="M5 6.5h18M5 21.5h18" stroke="currentColor" strokeWidth="1.6" />
      <path d="M8 3v3.5M12 3v3.5M16 3v3.5M20 3v3.5" stroke="currentColor" strokeWidth="1.3" opacity="0.8" />
      <path d="M14 9.5l1.6 3.1 3.4.5-2.5 2.4.6 3.4L14 17.3l-3.1 1.6.6-3.4-2.5-2.4 3.4-.5L14 9.5z" fill="currentColor" />
    </svg>
  );
}

export function IconDeckCards({ size = 26, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 28 28" fill="none" className={className} aria-hidden="true">
      <rect x="4" y="6" width="13" height="18" rx="2" transform="rotate(-10 4 6)" stroke="currentColor" strokeWidth="1.8" fill="rgba(168,85,247,0.18)" />
      <rect x="9" y="4" width="14" height="19" rx="2.2" stroke="currentColor" strokeWidth="1.9" fill="rgba(14,22,45,0.85)" />
      <circle cx="16" cy="13.5" r="3.2" stroke="#facc15" strokeWidth="1.7" />
      <path d="M16 8.5v2M16 16.5v2" stroke="#38bdf8" strokeWidth="1.5" strokeLinecap="round" />
    </svg>
  );
}

export function IconAvatarShield({ size = 26, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 28 28" fill="none" className={className} aria-hidden="true">
      <path d="M14 3l9 3.6v6.8c0 5.6-3.8 10.3-9 11.6-5.2-1.3-9-6-9-11.6V6.6L14 3z" stroke="currentColor" strokeWidth="1.9" fill="rgba(56,189,248,0.16)" />
      <circle cx="14" cy="11.2" r="2.7" stroke="#facc15" strokeWidth="1.7" />
      <path d="M9.5 18.5c1.1-2.3 2.7-3.4 4.5-3.4s3.4 1.1 4.5 3.4" stroke="#facc15" strokeWidth="1.7" strokeLinecap="round" />
    </svg>
  );
}

export function IconCampaign({ size = 26, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 28 28" fill="none" className={className} aria-hidden="true">
      <path d="M7 4.5h12.5a2.5 2.5 0 0 1 2.5 2.5v14a2.5 2.5 0 0 1-2.5 2.5H7A2.5 2.5 0 0 1 4.5 21V7A2.5 2.5 0 0 1 7 4.5z" stroke="currentColor" strokeWidth="1.9" fill="rgba(250,204,21,0.14)" />
      <path d="M9 10h8.5M9 14h8.5M9 18h5.5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      <circle cx="20.5" cy="7.5" r="3.2" fill="#facc15" />
    </svg>
  );
}

export function IconArenaSwords({ size = 28, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 28 28" fill="none" className={className} aria-hidden="true">
      <path d="M5 23l5.5-5.5M6.5 16l5.5 5.5M21.5 4.5l-11 11 2 2 11-11V4.5h-2z" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M23 23l-5.5-5.5M21.5 16L16 21.5M6.5 4.5l11 11-2 2-11-11V4.5h2z" stroke="#38bdf8" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function IconInbox({ size = 22, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <rect x="3" y="8" width="18" height="13" rx="2.2" stroke="currentColor" strokeWidth="1.8" fill="rgba(250,204,21,0.14)" />
      <path d="M3 12h18M12 8v13" stroke="#facc15" strokeWidth="1.8" />
      <path d="M12 8c-1.8-3.2-5-3.2-5-1s2.5 1 5 1zm0 0c1.8-3.2 5-3.2 5-1s-2.5 1-5 1z" stroke="#38bdf8" strokeWidth="1.7" />
    </svg>
  );
}

export function IconNews({ size = 22, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <rect x="3" y="4" width="18" height="16" rx="2.5" stroke="currentColor" strokeWidth="1.8" fill="rgba(56,189,248,0.14)" />
      <rect x="6.5" y="7.5" width="5" height="4.5" rx="1" fill="#38bdf8" />
      <path d="M14 8h3.5M14 11.5h3.5M6.5 15.5h11" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
    </svg>
  );
}

export function IconSocial({ size = 22, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <circle cx="9" cy="8.5" r="3.2" stroke="#38bdf8" strokeWidth="1.8" />
      <path d="M3.5 19c1-3.3 3-5 5.5-5s4.5 1.7 5.5 5" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      <circle cx="16.8" cy="9.2" r="2.4" stroke="#c084fc" strokeWidth="1.7" />
      <path d="M15.8 14.5c2 .3 3.6 1.7 4.4 4.3" stroke="#c084fc" strokeWidth="1.7" strokeLinecap="round" />
    </svg>
  );
}

export function IconProfile({ size = 22, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <polygon points="12,2.5 20.5,7.2 20.5,16.8 12,21.5 3.5,16.8 3.5,7.2" stroke="#38bdf8" strokeWidth="1.8" fill="rgba(56,189,248,0.14)" />
      <circle cx="12" cy="9.5" r="2.8" stroke="#facc15" strokeWidth="1.7" />
      <path d="M7.5 17c1-2.3 2.5-3.4 4.5-3.4s3.5 1.1 4.5 3.4" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" />
    </svg>
  );
}

export function IconSettings({ size = 22, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <circle cx="12" cy="12" r="3.4" stroke="#facc15" strokeWidth="1.9" />
      <path d="M12 2.8v2.4M12 18.8v2.4M2.8 12h2.4M18.8 12h2.4M5.5 5.5l1.7 1.7M16.8 16.8l1.7 1.7M18.5 5.5l-1.7 1.7M7.2 16.8l-1.7 1.7" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" />
    </svg>
  );
}

export function IconGold({ size = 18, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <circle cx="12" cy="12" r="9" stroke="#facc15" strokeWidth="2" fill="rgba(250,204,21,0.22)" />
      <polygon points="12,6.5 16.5,12 12,17.5 7.5,12" fill="#facc15" />
    </svg>
  );
}

export function IconGem({ size = 18, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <polygon points="12,2.5 20,8.5 16.5,20.5 7.5,20.5 4,8.5" stroke="#38bdf8" strokeWidth="1.9" fill="rgba(56,189,248,0.26)" />
      <path d="M4 8.5h16M12 2.5l-3.5 6 3.5 12 3.5-12-3.5-6z" stroke="#bae6fd" strokeWidth="1.3" />
    </svg>
  );
}

export function IconCodex({ size = 18, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <rect x="5" y="3.5" width="14" height="17" rx="2" stroke="#c084fc" strokeWidth="1.9" fill="rgba(192,132,252,0.2)" />
      <path d="M9 8h6M9 12h6M9 16h4" stroke="#f3e8ff" strokeWidth="1.6" strokeLinecap="round" />
    </svg>
  );
}

export function IconSearch({ size = 18, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <circle cx="10.5" cy="10.5" r="6.5" stroke="#38bdf8" strokeWidth="2" />
      <path d="M15.5 15.5L21 21" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
    </svg>
  );
}

export function IconSync({ size = 17, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <path d="M20 11a8 8 0 0 0-14.3-4.8M4 6v4h4M4 13a8 8 0 0 0 14.3 4.8M20 18v-4h-4" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function IconReset({ size = 16, className }: IconProps) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" className={className} aria-hidden="true">
      <path d="M4 12a8 8 0 1 0 2.3-5.6L4 8.5M4 4v4.5h4.5" stroke="currentColor" strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
// Outlined SVG logo files (see /brand in the project root for every variant).
const VARIANTS = {
  full: { src: '/brand/logo.svg', width: 613, height: 136 },
  reverse: { src: '/brand/logo-reverse.svg', width: 613, height: 136 },
  mark: { src: '/brand/mark.svg', width: 112, height: 132 },
} as const;

export default function Logo({ variant = 'full', className = '' }: { variant?: keyof typeof VARIANTS; className?: string }) {
  const v = VARIANTS[variant];
  // Intrinsic width/height reserve space before the file loads, so nothing jumps.
  return <img className={`logo-img ${className}`} src={v.src} width={v.width} height={v.height} alt="Rooh & Clay" decoding="async" />;
}

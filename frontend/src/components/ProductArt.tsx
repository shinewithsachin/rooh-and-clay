import { memo, useId, type ReactElement } from 'react';
import type { ArtKind, Palette } from '../types';

/** Lightens (amt > 0) or darkens (amt < 0) a #rrggbb colour. */
function shade(hex: string, amt: number): string {
  const n = parseInt(hex.slice(1), 16);
  const ch = (v: number) => Math.max(0, Math.min(255, Math.round(amt < 0 ? v * (1 + amt) : v + (255 - v) * amt)));
  const r = ch(n >> 16);
  const g = ch((n >> 8) & 255);
  const b = ch(n & 255);
  return `#${((1 << 24) | (r << 16) | (g << 8) | b).toString(16).slice(1)}`;
}

function rng(seedText: string): () => number {
  let h = 2166136261;
  for (const c of seedText) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  return () => {
    h = Math.imul(h ^ (h >>> 15), 2246822507);
    h = Math.imul(h ^ (h >>> 13), 3266489909);
    return ((h ^= h >>> 16) >>> 0) / 4294967296;
  };
}

/** Terrazzo-style speckles scattered inside an ellipse. */
interface SpeckleProps { seed: string; cx: number; cy: number; rx: number; ry: number; colors: string[]; count?: number; size?: number }

function Speckles({ seed, cx, cy, rx, ry, colors, count = 40, size = 6 }: SpeckleProps) {
  const rand = rng(seed);
  const dots: ReactElement[] = [];
  while (dots.length < count) {
    const x = cx + (rand() * 2 - 1) * rx;
    const y = cy + (rand() * 2 - 1) * ry;
    if (((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 > 0.85) continue;
    dots.push(
      <ellipse
        key={dots.length}
        cx={x.toFixed(1)}
        cy={y.toFixed(1)}
        rx={(1 + rand() * size).toFixed(1)}
        ry={(1 + rand() * size * 0.6).toFixed(1)}
        transform={`rotate(${Math.round(rand() * 180)} ${x.toFixed(1)} ${y.toFixed(1)})`}
        fill={colors[Math.floor(rand() * colors.length)]}
        opacity={0.55 + rand() * 0.4}
      />,
    );
  }
  return <g>{dots}</g>;
}

function Flame({ x, y, id, scale = 1 }: { x: number; y: number; id: string; scale?: number }) {
  return (
    <g transform={`translate(${x} ${y}) scale(${scale})`}>
      <circle r="34" cy="-14" fill={`url(#${id}-glow)`} />
      <line x1="0" y1="0" x2="0" y2="-9" stroke="#2b211b" strokeWidth="2.5" strokeLinecap="round" />
      <g className="flame">
        <path d="M0 -52 C13 -34 15 -22 0 -8 C-15 -22 -13 -34 0 -52Z" fill={`url(#${id}-flame)`} />
        <path d="M0 -30 C5 -24 5 -18 0 -12 C-5 -18 -5 -24 0 -30Z" fill="#fff7e0" opacity="0.9" />
      </g>
    </g>
  );
}

function Cylinder({ x, y, w, h, color, id }: { x: number; y: number; w: number; h: number; color: string; id: string }) {
  return (
    <g>
      <ellipse cx={x + w / 2} cy={y + h} rx={w / 2} ry={w * 0.12} fill={shade(color, -0.12)} />
      <rect x={x} y={y} width={w} height={h} fill={`url(#${id})`} />
      <ellipse cx={x + w / 2} cy={y} rx={w / 2} ry={w * 0.12} fill={shade(color, 0.12)} />
    </g>
  );
}

interface ShapeProps { art: ArtKind; c0: string; c1: string; c2: string; uid: string; seed: string; label: string | undefined }

function Shapes({ art, c0, c1, c2, uid, seed, label }: ShapeProps) {
  const speck = [c1, c2, shade(c1, 0.3)];
  switch (art) {
    case 'tray':
      return (
        <g>
          <path d="M50 240 v20 a150 52 0 0 0 300 0 v-20" fill={shade(c0, -0.14)} />
          <ellipse cx="200" cy="240" rx="150" ry="52" fill={c0} />
          <ellipse cx="200" cy="244" rx="128" ry="42" fill={shade(c0, -0.04)} />
          <Speckles seed={seed} cx={200} cy={242} rx={140} ry={47} colors={speck} count={70} />
        </g>
      );
    case 'coaster': {
      const disc = (cx: number, cy: number, c: string, k: string) => (
        <g key={k}>
          <path d={`M${cx - 95} ${cy} v14 a95 30 0 0 0 190 0 v-14`} fill={shade(c, -0.15)} />
          <ellipse cx={cx} cy={cy} rx="95" ry="30" fill={c} />
          {[70, 48, 26].map((r) => (
            <ellipse key={r} cx={cx} cy={cy} rx={r} ry={r * 0.32} fill="none" stroke={shade(c, -0.12)} strokeWidth="3" />
          ))}
        </g>
      );
      return <g>{[disc(165, 290, c2, 'a'), disc(235, 262, c1, 'b'), disc(190, 228, c0, 'c')]}</g>;
    }
    case 'vase':
      return (
        <g>
          <path d="M200 112 C198 80 204 60 200 38" stroke="#6f7f5f" strokeWidth="3" fill="none" />
          {[44, 56, 68, 80].map((yy, i) => (
            <ellipse key={yy} cx={i % 2 ? 207 : 193} cy={yy} rx="6" ry="10" fill="#fbf7ef" stroke="#d9cfc0" />
          ))}
          <path d="M172 120 C172 106 228 106 228 120 L224 150 C292 190 292 300 242 322 L158 322 C108 300 108 190 176 150 Z" fill={c0} />
          <path d="M242 322 C292 300 292 190 224 150 L228 120 C246 190 262 280 220 322Z" fill={shade(c0, -0.1)} />
          <Speckles seed={seed} cx={200} cy={250} rx={70} ry={60} colors={speck} count={45} size={4} />
          <ellipse cx="200" cy="118" rx="28" ry="7" fill={shade(c0, -0.35)} />
        </g>
      );
    case 'bookend': {
      const arch = (x: number, k: string) => (
        <g key={k}>
          <path d={`M${x + 90} 320 V210 A45 45 0 0 0 ${x} 210 V320Z`} transform="translate(12 -8)" fill={shade(c0, -0.18)} />
          <path d={`M${x + 90} 320 V210 A45 45 0 0 0 ${x} 210 V320Z`} fill={c0} />
          <Speckles seed={seed + k} cx={x + 45} cy={262} rx={38} ry={50} colors={speck} count={22} size={3} />
        </g>
      );
      return (
        <g>
          {arch(56, 'l')}
          <rect x="158" y="196" width="26" height="124" rx="3" fill={c1} />
          <rect x="186" y="214" width="22" height="106" rx="3" fill={shade(c2, 0.25)} />
          <rect x="210" y="186" width="28" height="134" rx="3" transform="rotate(-6 224 320)" fill="#b5532f" />
          {arch(254, 'r')}
        </g>
      );
    }
    case 'bowl':
      return (
        <g>
          <path d="M70 220 A130 105 0 0 0 330 220 Z" fill={c0} />
          <path d="M330 220 A130 105 0 0 1 230 318 C290 290 316 250 318 220Z" fill={shade(c0, -0.1)} />
          <ellipse cx="200" cy="220" rx="130" ry="32" fill={shade(c0, -0.18)} />
          <ellipse cx="200" cy="224" rx="116" ry="25" fill={shade(c0, -0.08)} />
          <Speckles seed={seed} cx={200} cy={262} rx={110} ry={44} colors={speck} count={40} size={4} />
        </g>
      );
    case 'pillar':
      return (
        <g>
          <Cylinder x={150} y={148} w={100} h={172} color={c0} id={`${uid}-cyl`} />
          <Flame x={200} y={150} id={uid} />
        </g>
      );
    case 'cube':
      return (
        <g>
          <rect x="125" y="175" width="150" height="145" rx="18" fill={shade(c0, -0.1)} />
          {[0, 1, 2].flatMap((r) =>
            [0, 1, 2].map((c) => (
              <circle key={`${r}${c}`} cx={150 + c * 50} cy={200 + r * 48} r="25" fill={`url(#${uid}-bubble)`} />
            )),
          )}
          <Flame x={200} y={178} id={uid} scale={0.85} />
        </g>
      );
    case 'diya': {
      const diya = (tx: number, ty: number, s: number, k: string) => (
        <g key={k} transform={`translate(${tx} ${ty}) scale(${s})`}>
          <path d="M-100 0 C-90 70 90 70 100 0 C120 -6 138 -14 150 -20 C132 2 116 12 96 18 C70 58 -70 58 -100 0Z" fill={c0} />
          <ellipse cx="0" cy="0" rx="100" ry="22" fill={shade(c0, -0.25)} />
          <ellipse cx="0" cy="2" rx="88" ry="17" fill={c1} />
          <Flame x={0} y={-2} id={uid} scale={0.9} />
        </g>
      );
      return <g>{[diya(128, 222, 0.55, 'b'), diya(200, 262, 1, 'f')]}</g>;
    }
    case 'taper':
      return (
        <g>
          <ellipse cx="205" cy="318" rx="70" ry="14" fill="#c9a25a" />
          {([
            [168, 118, c0],
            [214, 148, c1],
          ] as [number, number, string][]).map(([x, y, c]) => (
            <g key={x}>
              <rect x={x} y={y} width="24" height={318 - y} rx="4" fill={c} />
              {[5, 12, 19].map((o) => (
                <line key={o} x1={x + o} y1={y + 6} x2={x + o} y2="316" stroke={shade(c, -0.12)} strokeWidth="2" />
              ))}
              <Flame x={x + 12} y={y + 2} id={uid} scale={0.65} />
            </g>
          ))}
        </g>
      );
    case 'handi':
      return (
        <g>
          <path d="M118 205 C84 255 108 322 200 324 C292 322 316 255 282 205 Z" fill={c0} />
          <path d="M282 205 C316 255 292 322 200 324 C262 312 286 262 262 205Z" fill={shade(c0, -0.12)} />
          <path d="M150 205 C150 190 160 178 166 172 L234 172 C240 178 250 190 250 205Z" fill={shade(c0, -0.08)} />
          <path d="M112 236 C170 256 230 256 288 236" stroke={c2} strokeOpacity="0.35" strokeWidth="5" fill="none" />
          {Array.from({ length: 9 }, (_, i) => (
            <circle key={i} cx={128 + i * 18} cy={250 + Math.sin((i / 8) * Math.PI) * 9} r="3" fill="#f6efe2" opacity="0.8" />
          ))}
          <ellipse cx="200" cy="170" rx="44" ry="10" fill={shade(c0, -0.25)} />
          <ellipse cx="200" cy="162" rx="50" ry="12" fill={c1} />
          <circle cx="200" cy="148" r="9" fill={c1} />
        </g>
      );
    case 'matka':
      return (
        <g>
          <ellipse cx="200" cy="232" rx="118" ry="96" fill={c0} />
          <path d="M318 232 A118 96 0 0 1 200 328 C268 310 296 270 290 200Z" fill={shade(c0, -0.12)} />
          <path d="M96 210 C160 232 240 232 304 210" stroke={c2} strokeOpacity="0.3" strokeWidth="4" fill="none" />
          <path d="M100 250 C160 270 240 270 300 250" stroke="#f6efe2" strokeOpacity="0.5" strokeWidth="3" strokeDasharray="2 9" strokeLinecap="round" fill="none" />
          <path d="M158 148 L242 148 L236 136 L164 136Z" fill={shade(c0, -0.08)} />
          <ellipse cx="200" cy="134" rx="46" ry="11" fill={c1} />
          <circle cx="200" cy="122" r="8" fill={c1} />
          <rect x="272" y="270" width="34" height="10" rx="4" fill="#c9a25a" />
          <rect x="300" y="268" width="8" height="24" rx="3" fill="#a9843f" />
        </g>
      );
    case 'kulhad': {
      const cup = (x: number, y: number, k: string) => (
        <g key={k}>
          <path d={`M${x - 34} ${y} L${x + 34} ${y} L${x + 24} ${y + 78} Q${x} ${y + 86} ${x - 24} ${y + 78}Z`} fill={c0} />
          <path d={`M${x + 34} ${y} L${x + 24} ${y + 78} Q${x + 14} ${y + 83} ${x + 8} ${y + 84} L${x + 18} ${y}Z`} fill={shade(c0, -0.12)} />
          <ellipse cx={x} cy={y} rx="34" ry="9" fill={shade(c0, -0.3)} />
          <ellipse cx={x} cy={y + 2} rx="29" ry="7" fill="#c9a07a" />
        </g>
      );
      return <g>{[cup(130, 214, 'a'), cup(270, 214, 'b'), cup(200, 238, 'c')]}</g>;
    }
    case 'tawa':
      return (
        <g>
          <path d="M60 250 v12 a140 48 0 0 0 280 0 v-12" fill={shade(c0, -0.2)} />
          <ellipse cx="200" cy="250" rx="140" ry="48" fill={c0} />
          <ellipse cx="200" cy="252" rx="118" ry="38" fill={shade(c0, -0.08)} />
          <ellipse cx="210" cy="240" rx="74" ry="25" fill="#ecd29d" />
          <Speckles seed={seed} cx={210} cy={240} rx={66} ry={21} colors={['#a8743e', '#8a5a2b']} count={18} size={4} />
        </g>
      );
    case 'platter':
      return (
        <g>
          <path d="M40 255 v10 a160 50 0 0 0 320 0 v-10" fill={shade(c0, -0.2)} />
          <ellipse cx="200" cy="255" rx="160" ry="50" fill={c0} />
          <ellipse cx="200" cy="258" rx="128" ry="38" fill={shade(c0, -0.1)} />
          {([
            [148, 248, '#e2a93b'],
            [252, 248, '#7d8c70'],
            [200, 272, '#b5532f'],
          ] as [number, number, string][]).map(([x, y, food]) => (
            <g key={x}>
              <ellipse cx={x} cy={y + 6} rx="38" ry="13" fill={shade(c2, -0.15)} />
              <ellipse cx={x} cy={y} rx="38" ry="13" fill={c2} />
              <ellipse cx={x} cy={y + 1} rx="30" ry="9" fill={food} />
            </g>
          ))}
        </g>
      );
    case 'jar':
    default:
      return (
        <g>
          <rect x="128" y="150" width="144" height="172" rx="20" fill="#ffffff" opacity="0.35" stroke={shade(c2, 0.3)} strokeOpacity="0.4" strokeWidth="2" />
          <rect x="136" y="186" width="128" height="128" rx="14" fill={c0} />
          <ellipse cx="200" cy="188" rx="64" ry="9" fill={shade(c0, 0.15)} />
          {[150, 172, 228, 250].map((x) => (
            <line key={x} x1={x} y1="160" x2={x} y2="312" stroke="#ffffff" strokeOpacity="0.35" strokeWidth="2" />
          ))}
          <rect x="146" y="232" width="108" height="52" rx="4" fill="#fbf7ef" />
          <text x="200" y="253" textAnchor="middle" fontFamily="Fraunces, serif" fontSize="10" letterSpacing="2" fill={c2} opacity="0.7">
            ROOH &amp; CLAY
          </text>
          <text x="200" y="272" textAnchor="middle" fontFamily="Fraunces, serif" fontSize={label && label.length > 14 ? 10 : 13} fill={c2}>
            {label || 'hand poured'}
          </text>
          <Flame x={200} y={186} id={uid} />
        </g>
      );
  }
}

export interface ProductArtProps {
  art?: ArtKind;
  palette?: Palette | string[];
  seed?: string;
  wax?: string | undefined;
  label?: string | undefined;
  className?: string;
  title?: string;
}

function ProductArt({ art = 'jar', palette = ['#d9c7b0', '#a9744f', '#3b2a20'], seed = 'rooh', wax, label, className = '', title }: ProductArtProps) {
  const uid = `a${useId().replace(/[^a-zA-Z0-9]/g, '')}`;
  const [p0 = '#d9c7b0', c1 = '#a9744f', c2 = '#3b2a20'] = palette;
  const c0 = wax || p0;

  return (
    <svg className={`product-art ${className}`} viewBox="0 0 400 400" preserveAspectRatio="xMidYMid slice" role="img" aria-label={title || 'Product illustration'}>
      <defs>
        <radialGradient id={`${uid}-bg`} cx="50%" cy="38%" r="75%">
          <stop offset="0%" stopColor={shade(p0, 0.55)} />
          <stop offset="100%" stopColor={shade(p0, 0.2)} />
        </radialGradient>
        <radialGradient id={`${uid}-glow`}>
          <stop offset="0%" stopColor="#ffd27a" stopOpacity="0.55" />
          <stop offset="100%" stopColor="#ffd27a" stopOpacity="0" />
        </radialGradient>
        <linearGradient id={`${uid}-flame`} x1="0" y1="1" x2="0" y2="0">
          <stop offset="0%" stopColor="#f08a24" />
          <stop offset="60%" stopColor="#ffc14d" />
          <stop offset="100%" stopColor="#fff1c4" />
        </linearGradient>
        <linearGradient id={`${uid}-cyl`} x1="0" y1="0" x2="1" y2="0">
          <stop offset="0%" stopColor={shade(c0, 0.1)} />
          <stop offset="65%" stopColor={c0} />
          <stop offset="100%" stopColor={shade(c0, -0.18)} />
        </linearGradient>
        <radialGradient id={`${uid}-bubble`} cx="38%" cy="35%" r="70%">
          <stop offset="0%" stopColor={shade(c0, 0.35)} />
          <stop offset="70%" stopColor={c0} />
          <stop offset="100%" stopColor={shade(c0, -0.2)} />
        </radialGradient>
      </defs>
      <rect width="400" height="400" fill={`url(#${uid}-bg)`} />
      <circle cx="320" cy="80" r="120" fill="#ffffff" opacity="0.12" />
      <ellipse cx="200" cy="326" rx="135" ry="14" fill="#2b211b" opacity="0.1" />
      <Shapes art={art} c0={c0} c1={c1} c2={c2} uid={uid} seed={seed} label={label} />
    </svg>
  );
}

export default memo(ProductArt);

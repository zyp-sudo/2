import { useState, useRef, useEffect } from 'react';

type CategoryKey = 'AI/算法' | '产品/运营' | '工程研发' | '设计' | '其他';

interface CategoryData {
  key: CategoryKey;
  label: string;
  baseColor: string;
  glowColor: string;
}

const CATEGORIES: CategoryData[] = [
  { key: '工程研发', label: '工程研发', baseColor: '#1E6BFF', glowColor: '#5190FF' },
  { key: 'AI/算法', label: 'AI/算法', baseColor: '#4DACA0', glowColor: '#7DCCC2' },
  { key: '产品/运营', label: '产品/运营', baseColor: '#E8787B', glowColor: '#F59899' },
  { key: '设计', label: '设计', baseColor: '#B0A8B9', glowColor: '#D0C8D8' },
  { key: '其他', label: '其他', baseColor: '#A08CD4', glowColor: '#C0ACE8' },
];

interface CategoryCircleProps {
  activeCategory: CategoryKey;
  onSelect: (key: CategoryKey) => void;
  totalCount?: number;
}

const TAU = Math.PI * 2;
const SEGMENTS = 5;
const ARC = TAU / SEGMENTS;
const GAP = 0.04;
const ROUND = 0.08;
const CX = 240, CY = 240, OUTER_R = 220, INNER_R = 130;
const SVG_SIZE = 480;

function polar(cx: number, cy: number, r: number, a: number) {
  return { x: cx + r * Math.cos(a), y: cy + r * Math.sin(a) };
}

function sectorPath(a0: number, a1: number, outerR: number, innerR: number, cx: number, cy: number) {
  const start = a0 + GAP / 2;
  const end = a1 - GAP / 2;
  const span = end - start;
  const rnd = Math.min(ROUND, span / 3);

  const so0 = polar(cx, cy, outerR, start);
  const so1 = polar(cx, cy, outerR, start + rnd);
  const so2 = polar(cx, cy, outerR, end - rnd);
  const so3 = polar(cx, cy, outerR, end);

  const si3 = polar(cx, cy, innerR, end);
  const si2 = polar(cx, cy, innerR, end - rnd);
  const si1 = polar(cx, cy, innerR, start + rnd);
  const si0 = polar(cx, cy, innerR, start);

  return [
    `M ${so0.x.toFixed(2)} ${so0.y.toFixed(2)}`,
    `L ${so1.x.toFixed(2)} ${so1.y.toFixed(2)}`,
    `A ${outerR} ${outerR} 0 ${span > Math.PI ? 1 : 0} 1 ${so2.x.toFixed(2)} ${so2.y.toFixed(2)}`,
    `L ${so3.x.toFixed(2)} ${so3.y.toFixed(2)}`,
    `L ${si3.x.toFixed(2)} ${si3.y.toFixed(2)}`,
    `L ${si2.x.toFixed(2)} ${si2.y.toFixed(2)}`,
    `A ${innerR} ${innerR} 0 ${span > Math.PI ? 1 : 0} 0 ${si1.x.toFixed(2)} ${si1.y.toFixed(2)}`,
    `L ${si0.x.toFixed(2)} ${si0.y.toFixed(2)}`,
    'Z',
  ].join(' ');
}

export default function CategoryCircle({
  activeCategory,
  onSelect,
  totalCount = 546,
}: CategoryCircleProps) {
  const [hovered, setHovered] = useState<CategoryKey | null>(null);
  const scanRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let raf = 0;
    let angle = 0;
    const step = () => {
      angle += 0.012;
      if (scanRef.current) {
        scanRef.current.style.setProperty('--scan-angle', `${angle}rad`);
      }
      raf = requestAnimationFrame(step);
    };
    raf = requestAnimationFrame(step);
    return () => cancelAnimationFrame(raf);
  }, []);

  const handleMouseEnter = (key: CategoryKey) => setHovered(key);
  const handleMouseLeave = () => setHovered(null);

  return (
    <div className="cat-circle-dash">
      <div className="cat-circle-dash__grid" />
      <div ref={scanRef} className="cat-circle-dash__scan" />

      <svg
        viewBox="0 0 480 480"
        className="cat-circle-dash__svg"
        xmlns="http://www.w3.org/2000/svg"
        preserveAspectRatio="xMidYMid meet"
      >
        <defs>
          {CATEGORIES.map(cat => (
            <linearGradient
              key={cat.key}
              id={`g-${cat.key}`}
              x1="0%"
              y1="0%"
              x2="100%"
              y2="100%"
            >
              <stop offset="0%" stopColor={cat.baseColor} stopOpacity="0.85" />
              <stop offset="100%" stopColor={cat.glowColor} stopOpacity="0.55" />
            </linearGradient>
          ))}

          <filter id="nGlow" x="-40%" y="-40%" width="180%" height="180%">
            <feGaussianBlur in="SourceGraphic" stdDeviation="3" result="b" />
            <feMerge>
              <feMergeNode in="b" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>

          <filter id="sGlow" x="-50%" y="-50%" width="200%" height="200%">
            <feGaussianBlur in="SourceGraphic" stdDeviation="7" result="b" />
            <feMerge>
              <feMergeNode in="b" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        <circle
          cx={CX}
          cy={CY}
          r={INNER_R - 4}
          fill="#0B0E14"
          stroke="#ffffff"
          strokeOpacity="0.06"
          strokeWidth="1"
        />

        {CATEGORIES.map((cat, i) => {
          const a0 = i * ARC - Math.PI / 2;
          const a1 = a0 + ARC;

          const isActive = activeCategory === cat.key;
          const isHoved = hovered === cat.key;
          const isDimmed = !isActive && hovered !== null && hovered !== cat.key;

          const glowF = isActive ? 'url(#sGlow)' : isHoved ? 'url(#nGlow)' : '';

          return (
            <g key={cat.key} className="cat-sect">
              {isActive && (
                <path
                  d={sectorPath(a0, a1, OUTER_R + 14, INNER_R - 14, CX, CY)}
                  fill="none"
                  stroke={cat.glowColor}
                  strokeWidth="3"
                  opacity="0.65"
                  filter="url(#sGlow)"
                />
              )}

              <path
                onClick={() => onSelect(cat.key)}
                onMouseEnter={() => handleMouseEnter(cat.key)}
                onMouseLeave={handleMouseLeave}
                d={sectorPath(a0, a1, OUTER_R, INNER_R, CX, CY)}
                fill={`url(#g-${cat.key})`}
                filter={glowF || undefined}
                opacity={isDimmed ? 0.32 : 1}
                style={{
                  cursor: 'pointer',
                  transition: 'opacity 0.35s ease',
                }}
              />
            </g>
          );
        })}

        <text
          x={CX}
          y={CY - 8}
          fill="#ffffff"
          style={{
            textAnchor: 'middle',
            dominantBaseline: 'central',
            fontWeight: 700,
            fontSize: '48px',
            fontFamily: '"JetBrains Mono", "Inter", monospace',
            letterSpacing: '-0.02em',
          }}
        >
          {totalCount}
        </text>

        <text
          x={CX}
          y={CY + 26}
          fill="#b4bed2"
          fillOpacity="0.5"
          style={{
            textAnchor: 'middle',
            dominantBaseline: 'central',
            fontWeight: 500,
            fontSize: '14px',
            fontFamily: '"Inter", "Noto Sans SC", sans-serif',
            letterSpacing: '0.12em',
          }}
        >
          岗位总量
        </text>
      </svg>

      {/* 外圈分类文字容器 */}
      <div className="cat-labels-overlay" aria-hidden="true">
        {CATEGORIES.map((cat, i) => {
          const midA = i * ARC - Math.PI / 2 + ARC / 2;
          const labelR = (OUTER_R + INNER_R) / 2;

          const xPx = CX + labelR * Math.cos(midA);
          const yPx = CY + labelR * Math.sin(midA);

          const pctX = (xPx / SVG_SIZE) * 100;
          const pctY = (yPx / SVG_SIZE) * 100;

          const isActive = activeCategory === cat.key;
          const isHoved = hovered === cat.key;
          const isDimmed = !isActive && hovered !== null && hovered !== cat.key;

          return (
            <span
              key={cat.key}
              className={`cat-lbl${isActive ? ' cat-lbl--active' : ''}${
                isHoved ? ' cat-lbl--hover' : ''
              }`}
              style={{
                left: `${pctX}%`,
                top: `${pctY}%`,
                opacity: isDimmed ? 0.3 : 1,
              }}
              onClick={() => onSelect(cat.key)}
            >
              {cat.label}
            </span>
          );
        })}
      </div>
    </div>
  );
}

export { CATEGORIES };
export type { CategoryKey, CategoryData };

import { useRef, useEffect, useMemo, useId } from 'react';

interface CurvedLoopProps {
  marqueeText?: string;
  speed?: number;
  className?: string;
  curveAmount?: number;
  direction?: 'left' | 'right';
  interactive?: boolean;
}

const CurvedLoop = ({
  marqueeText = '',
  speed = 2,
  className,
  curveAmount = 400,
  direction = 'left',
  interactive = true,
}: CurvedLoopProps) => {
  const text = useMemo(() => {
    const hasTrailing = /\s| $/.test(marqueeText);
    return (hasTrailing ? marqueeText.replace(/\s+$/, '') : marqueeText) + ' ';
  }, [marqueeText]);

  const containerRef = useRef<HTMLDivElement>(null);
  const measureRef = useRef<SVGTextElement>(null);
  const textPathRef = useRef<SVGTextPathElement>(null);
  const pathRef = useRef<SVGPathElement>(null);
  const spacingRef = useRef(0);
  const readyRef = useRef(false);
  const dragRef = useRef(false);
  const lastXRef = useRef(0);
  const dirRef = useRef(direction);
  const velRef = useRef(0);
  const offsetRef = useRef(0);

  const uid = useId();
  const pathId = `curve-${uid}`;
  const pathD = `M-100,40 Q500,${40 + curveAmount} 1540,40`;

  // Update dir when prop changes
  useEffect(() => { dirRef.current = direction; }, [direction]);

  useEffect(() => {
    if (measureRef.current) {
      spacingRef.current = measureRef.current.getComputedTextLength();
      if (spacingRef.current > 0) {
        readyRef.current = true;
        // Force re-render just once to show the text element
        containerRef.current?.style.setProperty('visibility', 'visible');
      }
    }
  }, [text, className]);

  // Initialise startOffset once spacing is known
  useEffect(() => {
    const tp = textPathRef.current;
    if (!tp || spacingRef.current <= 0) return;
    const init = -spacingRef.current;
    tp.setAttribute('startOffset', init + 'px');
    offsetRef.current = init;
  }, [text, className]);

  // Animation loop — pure DOM, no React state
  useEffect(() => {
    const tp = textPathRef.current;
    if (!tp) return;
    const spacing = spacingRef.current;
    if (spacing <= 0) return;
    if (!readyRef.current) return;

    let frame = 0;
    const step = () => {
      if (!dragRef.current) {
        const delta = dirRef.current === 'right' ? speed : -speed;
        let next = offsetRef.current + delta;
        const wrap = spacing;
        if (next <= -wrap) next += wrap;
        if (next > 0) next -= wrap;
        offsetRef.current = next;
        tp.setAttribute('startOffset', next + 'px');
      }
      frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [speed, text, className]); // text/className change re-creates the element

  const totalText = useMemo(() => {
    const spacing = spacingRef.current;
    if (!spacing) return text;
    const count = Math.ceil(1800 / spacing) + 2;
    return Array(count).fill(text).join('');
  }, [text]);

  const onPointerDown = (e: React.PointerEvent) => {
    if (!interactive) return;
    dragRef.current = true;
    lastXRef.current = e.clientX;
    velRef.current = 0;
    (e.target as Element).setPointerCapture(e.pointerId);
  };

  const onPointerMove = (e: React.PointerEvent) => {
    if (!interactive || !dragRef.current) return;
    const tp = textPathRef.current;
    if (!tp) return;
    const dx = e.clientX - lastXRef.current;
    lastXRef.current = e.clientX;
    velRef.current = dx;

    const spacing = spacingRef.current;
    let next = offsetRef.current + dx;
    if (next <= -spacing) next += spacing;
    if (next > 0) next -= spacing;
    offsetRef.current = next;
    tp.setAttribute('startOffset', next + 'px');
  };

  const endDrag = () => {
    if (!interactive) return;
    dragRef.current = false;
    dirRef.current = velRef.current > 0 ? 'right' : 'left';
  };

  return (
    <div
      ref={containerRef}
      className="curved-loop-jacket"
      style={{ visibility: 'hidden' }}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={endDrag}
      onPointerLeave={endDrag}
    >
      <svg className="curved-loop-svg" viewBox="0 0 1440 120">
        <text ref={measureRef} xmlSpace="preserve" style={{ visibility: 'hidden', opacity: 0, pointerEvents: 'none' }}>
          {text}
        </text>
        <defs>
          <path ref={pathRef} id={pathId} d={pathD} fill="none" stroke="transparent" />
        </defs>
        <text fontWeight="bold" xmlSpace="preserve" className={className}>
          <textPath ref={textPathRef} href={`#${pathId}`} xmlSpace="preserve">
            {totalText}
          </textPath>
        </text>
      </svg>
    </div>
  );
};

export default CurvedLoop;

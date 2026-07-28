import { useState, useCallback, useEffect, useRef } from 'react';
import { motion, useMotionValue, useAnimationFrame } from 'motion/react';

interface GradientTextProps {
  children: React.ReactNode;
  className?: string;
  colors?: string[];
  animationSpeed?: number;
  showBorder?: boolean;
  direction?: 'horizontal' | 'vertical' | 'diagonal';
  pauseOnHover?: boolean;
  yoyo?: boolean;
}

export default function GradientText({
  children,
  className = '',
  colors = ['#5227FF', '#FF9FFC', '#B497CF'],
  animationSpeed = 8,
  direction = 'horizontal',
  pauseOnHover = false,
  yoyo = true,
}: GradientTextProps) {
  const [isPaused, setIsPaused] = useState(false);
  const progress = useMotionValue(0);
  const elapsedRef = useRef(0);
  const lastTimeRef = useRef<number | null>(null);

  const animationDuration = animationSpeed * 1000;

  useAnimationFrame(time => {
    if (isPaused) {
      lastTimeRef.current = null;
      return;
    }
    if (lastTimeRef.current === null) {
      lastTimeRef.current = time;
      return;
    }
    const dt = time - lastTimeRef.current;
    lastTimeRef.current = time;
    elapsedRef.current += dt;

    if (yoyo) {
      const fullCycle = animationDuration * 2;
      const ct = elapsedRef.current % fullCycle;
      progress.set(ct < animationDuration ? (ct / animationDuration) * 100 : 100 - ((ct - animationDuration) / animationDuration) * 100);
    } else {
      progress.set((elapsedRef.current / animationDuration) * 100);
    }
  });

  useEffect(() => { elapsedRef.current = 0; progress.set(0); }, [animationSpeed, progress, yoyo]);

  const handleMouseEnter = useCallback(() => { if (pauseOnHover) setIsPaused(true); }, [pauseOnHover]);
  const handleMouseLeave = useCallback(() => { if (pauseOnHover) setIsPaused(false); }, [pauseOnHover]);

  const angle = direction === 'horizontal' ? 'to right' : direction === 'vertical' ? 'to bottom' : 'to bottom right';
  const gradientColors = [...colors, colors[0]].join(', ');
  const bgSize = direction === 'horizontal' ? '300% 100%' : direction === 'vertical' ? '100% 300%' : '300% 300%';

  const gradientBg = `linear-gradient(${angle}, ${gradientColors})`;

  // Use a CSS custom property driven by animation frame for pure performance
  const bgPosPct = useRef(0);
  const innerRef = useRef<HTMLSpanElement>(null);

  useAnimationFrame(time => {
    if (isPaused) { lastTimeRef.current = null; return; }
    if (lastTimeRef.current === null) { lastTimeRef.current = time; return; }
    const dt = time - lastTimeRef.current;
    lastTimeRef.current = time;
    elapsedRef.current += dt;

    if (yoyo) {
      const fullCycle = animationDuration * 2;
      const ct = elapsedRef.current % fullCycle;
      bgPosPct.current = ct < animationDuration ? (ct / animationDuration) * 100 : 100 - ((ct - animationDuration) / animationDuration) * 100;
    } else {
      bgPosPct.current = (elapsedRef.current / animationDuration) * 100;
    }

    if (innerRef.current) {
      innerRef.current.style.backgroundPosition = direction === 'vertical' ? `50% ${bgPosPct.current}%` : `${bgPosPct.current}% 50%`;
    }
  });

  return (
    <span
      className={`gradient-text ${className}`}
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
      style={{
        display: 'inline-block',
        fontFamily: 'inherit',
        fontWeight: 'inherit',
        fontSize: 'inherit',
        lineHeight: 'inherit',
        letterSpacing: 'inherit',
      }}
    >
      <span
        ref={innerRef}
        style={{
          backgroundImage: gradientBg,
          backgroundSize: bgSize,
          backgroundRepeat: 'repeat' as const,
          backgroundClip: 'text',
          WebkitBackgroundClip: 'text',
          WebkitTextFillColor: 'transparent',
          color: 'transparent',
          display: 'inline',
        }}
      >
        {children}
      </span>
    </span>
  );
}

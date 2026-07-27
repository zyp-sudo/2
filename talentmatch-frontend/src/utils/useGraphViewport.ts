import { useCallback, useEffect, useRef, useState, type RefObject } from "react";

export interface GraphBounds {
  minX: number;
  minY: number;
  maxX: number;
  maxY: number;
}

export interface GraphViewport {
  /** Zoom relative to the fitted view. 1 === 100%. */
  scale: number;
  /** Visible logical SVG rectangle. */
  x: number;
  y: number;
  width: number;
  height: number;
}

const MIN_SCALE = 0.5;
const MAX_SCALE = 2.5;
const SCALE_STEP = 0.1;
const DEFAULT_VIEWPORT: GraphViewport = {
  scale: 1,
  x: 0,
  y: 0,
  width: 100,
  height: 100,
};

function clampScale(value: number) {
  return Math.max(MIN_SCALE, Math.min(MAX_SCALE, Math.round(value * 100) / 100));
}

/**
 * ViewBox-based graph navigation.
 *
 * Keeping pan and zoom in SVG logical coordinates avoids the mismatch caused by
 * combining a CSS pixel transform with a 0–100 SVG viewBox.
 */
export default function useGraphViewport(
  canvasRef: RefObject<HTMLElement | null>,
) {
  const [viewport, setViewport] = useState<GraphViewport>(DEFAULT_VIEWPORT);
  const [isPanning, setIsPanning] = useState(false);
  const isPanningRef = useRef(false);
  const viewportRef = useRef(viewport);
  const fittedViewportRef = useRef(DEFAULT_VIEWPORT);
  const lastBoundsRef = useRef<GraphBounds | null>(null);
  const panStartRef = useRef({
    clientX: 0,
    clientY: 0,
    viewport: DEFAULT_VIEWPORT,
  });
  const frameRef = useRef(0);

  useEffect(() => {
    viewportRef.current = viewport;
  }, [viewport]);

  const fitToBounds = useCallback(
    (bounds: GraphBounds | null) => {
      const canvas = canvasRef.current;
      if (!canvas || !bounds) return;
      const rect = canvas.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;

      lastBoundsRef.current = bounds;
      const boundsWidth = Math.max(1, bounds.maxX - bounds.minX);
      const boundsHeight = Math.max(1, bounds.maxY - bounds.minY);
      const padding = Math.max(5, Math.min(10, Math.max(boundsWidth, boundsHeight) * 0.08));
      let width = boundsWidth + padding * 2;
      let height = boundsHeight + padding * 2;
      const canvasAspect = rect.width / rect.height;
      const contentAspect = width / height;

      if (contentAspect > canvasAspect) {
        height = width / canvasAspect;
      } else {
        width = height * canvasAspect;
      }

      const centerX = (bounds.minX + bounds.maxX) / 2;
      const centerY = (bounds.minY + bounds.maxY) / 2;
      const fitted = {
        scale: 1,
        x: centerX - width / 2,
        y: centerY - height / 2,
        width,
        height,
      };
      fittedViewportRef.current = fitted;
      viewportRef.current = fitted;
      setViewport(fitted);
    },
    [canvasRef],
  );

  const zoomTo = useCallback(
    (nextScale: number, clientPoint?: { x: number; y: number }) => {
      const canvas = canvasRef.current;
      if (!canvas) return;
      const rect = canvas.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;

      const clamped = clampScale(nextScale);
      const current = viewportRef.current;
      if (clamped === current.scale) return;

      const point = clientPoint ?? {
        x: rect.left + rect.width / 2,
        y: rect.top + rect.height / 2,
      };
      const fractionX = Math.max(0, Math.min(1, (point.x - rect.left) / rect.width));
      const fractionY = Math.max(0, Math.min(1, (point.y - rect.top) / rect.height));
      const worldX = current.x + fractionX * current.width;
      const worldY = current.y + fractionY * current.height;
      const ratio = current.scale / clamped;
      const width = current.width * ratio;
      const height = current.height * ratio;
      const next = {
        scale: clamped,
        x: worldX - fractionX * width,
        y: worldY - fractionY * height,
        width,
        height,
      };
      viewportRef.current = next;
      setViewport(next);
    },
    [canvasRef],
  );

  const zoomIn = useCallback(
    () => zoomTo(viewportRef.current.scale + SCALE_STEP),
    [zoomTo],
  );
  const zoomOut = useCallback(
    () => zoomTo(viewportRef.current.scale - SCALE_STEP),
    [zoomTo],
  );
  const resetZoom = useCallback(() => {
    const fitted = fittedViewportRef.current;
    viewportRef.current = fitted;
    setViewport(fitted);
  }, []);

  const centerOn = useCallback((point: { x: number; y: number }) => {
    const current = viewportRef.current;
    const next = {
      ...current,
      x: point.x - current.width / 2,
      y: point.y - current.height / 2,
    };
    viewportRef.current = next;
    setViewport(next);
  }, []);

  const startPan = useCallback((clientX: number, clientY: number) => {
    panStartRef.current = {
      clientX,
      clientY,
      viewport: viewportRef.current,
    };
    isPanningRef.current = true;
    setIsPanning(true);
  }, []);

  const movePan = useCallback(
    (clientX: number, clientY: number) => {
      if (!isPanningRef.current) return;
      const canvas = canvasRef.current;
      if (!canvas) return;
      const rect = canvas.getBoundingClientRect();
      if (rect.width <= 0 || rect.height <= 0) return;
      const start = panStartRef.current;

      cancelAnimationFrame(frameRef.current);
      frameRef.current = requestAnimationFrame(() => {
        const next = {
          ...start.viewport,
          x:
            start.viewport.x -
            ((clientX - start.clientX) / rect.width) * start.viewport.width,
          y:
            start.viewport.y -
            ((clientY - start.clientY) / rect.height) * start.viewport.height,
        };
        viewportRef.current = next;
        setViewport(next);
      });
    },
    [canvasRef],
  );

  const endPan = useCallback(() => {
    isPanningRef.current = false;
    setIsPanning(false);
  }, []);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    const onWheel = (event: WheelEvent) => {
      const target = event.target as HTMLElement;
      if (target.closest("button, select, input, .rcg__detail-drawer")) return;
      event.preventDefault();
      const factor = event.deltaY < 0 ? 1.1 : 0.9;
      zoomTo(viewportRef.current.scale * factor, {
        x: event.clientX,
        y: event.clientY,
      });
    };

    canvas.addEventListener("wheel", onWheel, { passive: false });
    return () => canvas.removeEventListener("wheel", onWheel);
  }, [canvasRef, zoomTo]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;

    let previous = canvas.getBoundingClientRect();
    const observer = new ResizeObserver(() => {
      const nextRect = canvas.getBoundingClientRect();
      if (nextRect.width <= 0 || nextRect.height <= 0) return;
      if (Math.abs(nextRect.width - previous.width) < 1 && Math.abs(nextRect.height - previous.height) < 1) return;
      previous = nextRect;

      if (viewportRef.current.scale === 1 && lastBoundsRef.current) {
        fitToBounds(lastBoundsRef.current);
        return;
      }

      const current = viewportRef.current;
      const centerX = current.x + current.width / 2;
      const centerY = current.y + current.height / 2;
      const nextAspect = nextRect.width / nextRect.height;
      let width = current.width;
      let height = current.height;
      if (width / height > nextAspect) height = width / nextAspect;
      else width = height * nextAspect;
      const next = {
        ...current,
        x: centerX - width / 2,
        y: centerY - height / 2,
        width,
        height,
      };
      viewportRef.current = next;
      setViewport(next);
    });
    observer.observe(canvas);
    return () => observer.disconnect();
  }, [canvasRef, fitToBounds]);

  useEffect(
    () => () => cancelAnimationFrame(frameRef.current),
    [],
  );

  return {
    viewport,
    viewBox: `${viewport.x} ${viewport.y} ${viewport.width} ${viewport.height}`,
    zoomIn,
    zoomOut,
    resetZoom,
    fitToBounds,
    centerOn,
    startPan,
    movePan,
    endPan,
    isPanning,
    canZoomIn: viewport.scale < MAX_SCALE,
    canZoomOut: viewport.scale > MIN_SCALE,
    isDefault: Math.abs(viewport.scale - 1) < 0.001,
  };
}

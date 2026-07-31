import { useCallback, useEffect, useRef } from "react";
import type { PointerEvent as ReactPointerEvent } from "react";
import { agentLog } from "../../debugAgentLog";
/* ================================================================
   MatchWhiteboard — controlled freeform drawing canvas
   Tools & state are managed externally via DraftPanel / App.tsx
   ================================================================ */

export interface WhiteboardData {
  drawing: string;
  texts: WhiteboardText[];
}

export interface WhiteboardText {
  id: string;
  x: number;
  y: number;
  text: string;
  color: string;
  fontSize: number;
}

export type BoardMode = "select" | "draw" | "text" | "erase";

interface MatchWhiteboardProps {
  data: WhiteboardData | null;
  onSave: (data: WhiteboardData) => void;
  zoom?: number;
  /* ── Controlled drawing state ── */
  mode: BoardMode;
  penColor: string;
  penSize: number;
  /* ── Text editing state ── */
  editingId: string | null;
  editText: string;
  onEditTextChange: (text: string) => void;
  onCommitText: (id: string) => void;
  onAddText: (x: number, y: number, color: string) => void;
  onRequestEdit: (id: string, currentText: string) => void;
}

export default function MatchWhiteboard({
  data,
  onSave,
  zoom = 1,
  mode,
  penColor,
  penSize,
  editingId,
  editText,
  onEditTextChange,
  onCommitText,
  onAddText,
  onRequestEdit,
}: MatchWhiteboardProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const containerRef = useRef<HTMLDivElement>(null);
  const drawingRef = useRef(false);
  const canvasReadyRef = useRef(false);
  const latestDrawingRef = useRef(data?.drawing || "");

  const texts = data?.texts || [];

  const canvasSnapshot = useCallback(() => {
    const canvas = canvasRef.current;
    if (!canvas || !canvas.width || !canvas.height) return "";
    return canvas.toDataURL("image/png");
  }, []);

  const persist = useCallback(() => {
    const drawing = canvasSnapshot();
    latestDrawingRef.current = drawing;
    onSave({ drawing, texts });
  }, [canvasSnapshot, onSave, texts]);

  const drawSnapshot = useCallback((source: string, width: number, height: number) => {
    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d");
    if (!canvas || !context || !source) return;
    const image = new Image();
    image.onload = () => {
      const ratio = Math.max(1, window.devicePixelRatio || 1);
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      context.drawImage(image, 0, 0, width, height);
    };
    image.src = source;
  }, []);

  /* ── Canvas sizing ── */
  useEffect(() => {
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) return;

    const resizeCanvas = () => {
      const width = Math.max(1, Math.round(container.clientWidth));
      const height = Math.max(1, Math.round(container.clientHeight));
      const ratio = Math.max(1, window.devicePixelRatio || 1);
      const pixelWidth = Math.round(width * ratio);
      const pixelHeight = Math.round(height * ratio);
      if (canvas.width === pixelWidth && canvas.height === pixelHeight) return;

      const snapshot = canvasReadyRef.current && canvas.width && canvas.height
        ? canvas.toDataURL("image/png")
        : latestDrawingRef.current;
      canvas.width = pixelWidth;
      canvas.height = pixelHeight;
      canvas.style.width = `${width}px`;
      canvas.style.height = `${height}px`;
      const context = canvas.getContext("2d");
      context?.setTransform(ratio, 0, 0, ratio, 0, 0);
      canvasReadyRef.current = true;
      if (snapshot) drawSnapshot(snapshot, width, height);
    };

    resizeCanvas();
    const observer = new ResizeObserver(resizeCanvas);
    observer.observe(container);
    return () => observer.disconnect();
  }, [drawSnapshot]);

  /* ── Reset stroke when mode changes: save in-progress drawing first ── */
  useEffect(() => {
    if (drawingRef.current) {
      drawingRef.current = false;
      const canvas = canvasRef.current;
      const context = canvas?.getContext("2d");
      context?.closePath();
      if (context) context.globalCompositeOperation = "source-over";
      if (canvas) {
        const drawing = canvas.toDataURL("image/png");
        latestDrawingRef.current = drawing;
        onSave({ drawing, texts });
      }
    }
    const canvas = canvasRef.current;
    const context = canvas?.getContext("2d");
    if (context) context.globalCompositeOperation = "source-over";
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [mode]);

  /* ── Restore / clear saved drawing ── */
  useEffect(() => {
    const drawing = data?.drawing || "";
    const wasBlocked = !drawing && latestDrawingRef.current.length > 0;
    // #region agent log
    agentLog({hypothesisId:'A2',location:'MatchWhiteboard.tsx:restoreEffect',message:'drawing sync effect',data:{drawingLen:drawing.length,latestLen:latestDrawingRef.current.length,willSkip:drawing===latestDrawingRef.current,clearedEmpty:wasBlocked&&drawing!==latestDrawingRef.current}});
    // #endregion
    if (drawing === latestDrawingRef.current) return;
    latestDrawingRef.current = drawing;
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) return;
    const context = canvas.getContext("2d");
    context?.setTransform(1, 0, 0, 1, 0, 0);
    context?.clearRect(0, 0, canvas.width, canvas.height);
    const ratio = Math.max(1, window.devicePixelRatio || 1);
    context?.setTransform(ratio, 0, 0, ratio, 0, 0);
    if (drawing) drawSnapshot(drawing, container.clientWidth, container.clientHeight);
  }, [data?.drawing, drawSnapshot]);

  /* ── Coordinate helper ── */
  const getCanvasPosition = useCallback((event: ReactPointerEvent<HTMLCanvasElement>) => {
    const canvas = canvasRef.current;
    if (!canvas) return { x: 0, y: 0 };
    const rect = canvas.getBoundingClientRect();
    return {
      x: ((event.clientX - rect.left) / Math.max(rect.width, 1)) * canvas.clientWidth,
      y: ((event.clientY - rect.top) / Math.max(rect.height, 1)) * canvas.clientHeight,
    };
  }, []);

  /* ── Pointer: draw/erase/text ── */
  const onPointerDown = useCallback(
    (event: ReactPointerEvent<HTMLCanvasElement>) => {
      if (mode === "text") {
        event.preventDefault();
        const position = getCanvasPosition(event);
        onAddText(position.x, position.y, penColor);
        return;
      }
      if (mode !== "draw" && mode !== "erase") return;
      const canvas = canvasRef.current;
      const context = canvas?.getContext("2d");
      if (!canvas || !context) return;
      event.preventDefault();
      canvas.setPointerCapture(event.pointerId);
      drawingRef.current = true;
      const position = getCanvasPosition(event);
      const ratio = Math.max(1, window.devicePixelRatio || 1);
      context.setTransform(ratio, 0, 0, ratio, 0, 0);
      context.globalCompositeOperation = mode === "erase" ? "destination-out" : "source-over";
      context.strokeStyle = penColor;
      context.lineWidth = mode === "erase" ? penSize + 14 : penSize;
      context.lineCap = "round";
      context.lineJoin = "round";
      context.beginPath();
      context.moveTo(position.x, position.y);
      context.lineTo(position.x + 0.01, position.y + 0.01);
      context.stroke();
    },
    [getCanvasPosition, mode, penColor, penSize, onAddText],
  );

  const onPointerMove = useCallback(
    (event: ReactPointerEvent<HTMLCanvasElement>) => {
      if (!drawingRef.current || (mode !== "draw" && mode !== "erase")) return;
      const context = canvasRef.current?.getContext("2d");
      if (!context) return;
      const position = getCanvasPosition(event);
      context.lineTo(position.x, position.y);
      context.stroke();
    },
    [getCanvasPosition, mode],
  );

  const finishStroke = useCallback(
    (event: ReactPointerEvent<HTMLCanvasElement>) => {
      if (!drawingRef.current) return;
      drawingRef.current = false;
      const canvas = canvasRef.current;
      const context = canvas?.getContext("2d");
      context?.closePath();
      if (context) context.globalCompositeOperation = "source-over";
      if (canvas?.hasPointerCapture(event.pointerId)) {
        canvas.releasePointerCapture(event.pointerId);
      }
      persist();
    },
    [persist],
  );

  const canvasEnabled = mode !== "select";

  return (
    <div
      ref={containerRef}
      className={`match-whiteboard ${canvasEnabled ? "match-whiteboard--active" : ""}`}
      style={{
        "--board-zoom": String(zoom),
        "--board-inverse-zoom": String(1 / Math.max(zoom, 0.01)),
        pointerEvents: canvasEnabled ? "auto" : "none",
      } as React.CSSProperties}
    >
      <canvas
        ref={canvasRef}
        className="match-whiteboard__canvas"
        onPointerDown={onPointerDown}
        onPointerMove={onPointerMove}
        onPointerUp={finishStroke}
        onPointerCancel={finishStroke}
        aria-label="智能匹配自由绘制画布"
        style={{
          pointerEvents: canvasEnabled ? "auto" : "none",
          cursor:
            mode === "text"
              ? "text"
              : mode === "draw"
                ? "crosshair"
                : mode === "erase"
                  ? "cell"
                  : "default",
        }}
      />

      {/* ── Text labels rendered on canvas ── */}
      {texts
        .filter((item) => item.text)
        .map((item) => (
          <button
            type="button"
            key={item.id}
            className="match-whiteboard__text-label"
            style={{
              left: item.x,
              top: item.y - item.fontSize,
              color: item.color,
              fontSize: item.fontSize,
              pointerEvents: mode === "select" || mode === "text" ? "auto" : "none",
            }}
            onDoubleClick={() => {
              onRequestEdit(item.id, item.text);
            }}
            title="双击编辑文字"
          >
            {item.text}
          </button>
        ))}

      {/* ── Inline text input (when editing on canvas) ── */}
      {editingId && (
        <textarea
          autoFocus
          className="match-whiteboard__text-input"
          style={{
            left: (texts.find((item) => item.id === editingId)?.x || 0) - 4,
            top: (texts.find((item) => item.id === editingId)?.y || 0) - 24,
            color: texts.find((item) => item.id === editingId)?.color || penColor,
          }}
          value={editText}
          onChange={(event) => onEditTextChange(event.target.value)}
          onBlur={() => onCommitText(editingId)}
          onKeyDown={(event) => {
            if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) onCommitText(editingId);
            if (event.key === "Escape") onCommitText(editingId);
          }}
          rows={2}
          placeholder="输入批注，Ctrl+Enter 完成"
          onPointerDown={(event) => event.stopPropagation()}
        />
      )}
    </div>
  );
}

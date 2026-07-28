import { useCallback, useEffect, useRef, useState } from "react";
import {
  ChevronLeft,
  ChevronRight,
  Eraser,
  MousePointer2,
  Pencil,
  Type,
} from "lucide-react";
import type { WhiteboardText } from "./MatchWhiteboard";

/* ================================================================
   DraftPanel — right-side collapsible panel for whiteboard tools
   ================================================================ */

export type BoardMode = "select" | "draw" | "text" | "erase";

const COLORS = ["#1f2937", "#075ecc", "#c00072", "#dc2626", "#d97706", "#059669"];
const SIZES = [2, 4, 7];

interface DraftPanelProps {
  mode: BoardMode;
  onModeChange: (mode: BoardMode) => void;
  penColor: string;
  onPenColorChange: (color: string) => void;
  penSize: number;
  onPenSizeChange: (size: number) => void;
  texts: WhiteboardText[];
  editingId: string | null;
  editText: string;
  onEditTextChange: (text: string) => void;
  onCommitText: (id: string) => void;
  onStartEdit: (id: string, currentText: string) => void;
  onAddTextBox: () => void;
}

export default function DraftPanel({
  mode,
  onModeChange,
  penColor,
  onPenColorChange,
  penSize,
  onPenSizeChange,
  texts,
  editingId,
  editText,
  onEditTextChange,
  onCommitText,
  onStartEdit,
  onAddTextBox,
}: DraftPanelProps) {
  const [collapsed, setCollapsed] = useState(() => {
    try {
      return sessionStorage.getItem("talentmatch-draft-panel-collapsed") === "true";
    } catch {
      return false;
    }
  });

  const persistCollapsed = useCallback((next: boolean) => {
    setCollapsed(next);
    try {
      sessionStorage.setItem("talentmatch-draft-panel-collapsed", String(next));
    } catch {}
  }, []);

  /* ── Keyboard: Escape exits current mode ── */
  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && mode !== "select") {
        onModeChange("select");
      }
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [mode, onModeChange]);

  const visibleTexts = texts.filter((item) => item.text);
  const hasContent = visibleTexts.length > 0;

  return (
    <aside
      className={`match-draft-panel${collapsed ? " match-draft-panel--collapsed" : ""}`}
      role="complementary"
      aria-label="草稿面板 — 绘制与批注工具"
    >
      {/* ── Toggle button (always visible) ── */}
      <button
        type="button"
        className="match-draft-panel__toggle"
        onClick={() => persistCollapsed(!collapsed)}
        title={collapsed ? "展开草稿面板" : "收起草稿面板"}
        aria-label={collapsed ? "展开草稿面板" : "收起草稿面板"}
      >
        {collapsed ? <ChevronLeft size={16} /> : <ChevronRight size={16} />}
      </button>

      {!collapsed && (
        <div className="match-draft-panel__inner">
          {/* ── Header ── */}
          <div className="match-draft-panel__head">
            <h3>草稿批注</h3>
            <span className="match-draft-panel__hint">在画布上自由绘制</span>
          </div>

          {/* ── Mode selector ── */}
          <div className="match-draft-panel__section">
            <span className="match-draft-panel__label">工具</span>
            <div className="match-draft-panel__tool-row">
              <button
                type="button"
                className={`match-draft-panel__tool-btn${mode === "select" ? " active" : ""}`}
                onPointerDown={event=>{event.preventDefault();onModeChange("select")}}
                onClick={()=>onModeChange("select")}
                title="选择与移动卡片（默认）"
                aria-pressed={mode === "select"}
              >
                <MousePointer2 size={15} />
                <span>选择</span>
              </button>
              <button
                type="button"
                className={`match-draft-panel__tool-btn${mode === "draw" ? " active" : ""}`}
                onPointerDown={event=>{event.preventDefault();onModeChange("draw")}}
                onClick={()=>onModeChange("draw")}
                title="画笔"
                aria-pressed={mode === "draw"}
              >
                <Pencil size={15} />
                <span>画笔</span>
              </button>
              <button
                type="button"
                className={`match-draft-panel__tool-btn${mode === "text" ? " active" : ""}`}
                onPointerDown={event=>{event.preventDefault();onModeChange("text")}}
                onClick={()=>onModeChange("text")}
                title="文字（点击画布添加）"
                aria-pressed={mode === "text"}
              >
                <Type size={15} />
                <span>文字</span>
              </button>
              <button
                type="button"
                className={`match-draft-panel__tool-btn${mode === "erase" ? " active" : ""}`}
                onPointerDown={event=>{event.preventDefault();onModeChange("erase")}}
                onClick={()=>onModeChange("erase")}
                title="橡皮擦"
                aria-pressed={mode === "erase"}
              >
                <Eraser size={15} />
                <span>橡皮</span>
              </button>
            </div>
            <button
              type="button"
              className="match-draft-panel__add-text"
              onClick={onAddTextBox}
            >
              <Type size={15}/>
              添加文本框
            </button>
          </div>

          {/* ── Color picker ── */}
          <div className="match-draft-panel__section">
            <span className="match-draft-panel__label">颜色</span>
            <div className="match-draft-panel__color-row">
              {COLORS.map((color) => (
                <button
                  type="button"
                  key={color}
                  className={`match-draft-panel__color-dot${penColor === color ? " active" : ""}`}
                  style={{ background: color }}
                  onClick={() => onPenColorChange(color)}
                  aria-label={`选择颜色 ${color}`}
                  aria-pressed={penColor === color}
                />
              ))}
            </div>
          </div>

          {/* ── Size picker ── */}
          <div className="match-draft-panel__section">
            <span className="match-draft-panel__label">粗细</span>
            <div className="match-draft-panel__size-row">
              {SIZES.map((size) => (
                <button
                  type="button"
                  key={size}
                  className={`match-draft-panel__size-dot${penSize === size ? " active" : ""}`}
                  onClick={() => onPenSizeChange(size)}
                  aria-label={`选择 ${size} 像素笔触`}
                  aria-pressed={penSize === size}
                >
                  <span style={{ width: size * 2, height: size * 2 }} />
                </button>
              ))}
            </div>
          </div>

          {/* ── Text annotations list ── */}
          <div className="match-draft-panel__section match-draft-panel__text-section">
            <span className="match-draft-panel__label">
              文字批注
              {visibleTexts.length > 0 && (
                <span className="match-draft-panel__badge">{visibleTexts.length}</span>
              )}
            </span>

            {!hasContent ? (
              <p className="match-draft-panel__empty-hint">
                使用「文字」工具点击画布添加批注
              </p>
            ) : (
              <div className="match-draft-panel__text-list">
                {visibleTexts.map((item) => (
                  <div key={item.id} className="match-draft-panel__text-item">
                    <button
                      type="button"
                      className={`match-draft-panel__text-preview${editingId === item.id ? " match-draft-panel__text-preview--editing" : ""}`}
                      style={{
                        color: item.color,
                        fontSize: Math.min(item.fontSize, 14),
                      }}
                      onDoubleClick={() => onStartEdit(item.id, item.text)}
                      title={editingId === item.id ? "正在画布上编辑…" : "双击在画布上编辑文字"}
                    >
                      {item.text}
                      {editingId === item.id && (
                        <span className="match-draft-panel__editing-dot" />
                      )}
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </aside>
  );
}

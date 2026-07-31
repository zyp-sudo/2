import { useRef, useState, type ChangeEvent, type CSSProperties } from "react";
import { Camera, Loader2 } from "lucide-react";

/**
 * Reads an image file, downsizes it on a canvas and returns a compressed
 * JPEG data URL. Keeping uploads small matters here because candidate
 * avatars are persisted as base64 strings inside hr_state.json (no blob
 * storage / CDN in this project), so every extra KB is written to disk
 * and sent over the wire on every /api/hr/state read.
 */
export function readImageAsCompressedDataUrl(file: File, maxSize = 320, quality = 0.86): Promise<string> {
  return new Promise((resolve, reject) => {
    if (!file.type.startsWith("image/")) { reject(new Error("请选择图片文件（png / jpg / webp）")); return; }
    if (file.size > 12 * 1024 * 1024) { reject(new Error("图片不能超过 12MB")); return; }
    const reader = new FileReader();
    reader.onerror = () => reject(new Error("图片读取失败，请重试"));
    reader.onload = () => {
      const img = new Image();
      img.onerror = () => reject(new Error("图片解析失败，请更换一张图片"));
      img.onload = () => {
        const scale = Math.min(1, maxSize / Math.max(img.naturalWidth, img.naturalHeight));
        const w = Math.max(1, Math.round(img.naturalWidth * scale));
        const h = Math.max(1, Math.round(img.naturalHeight * scale));
        const canvas = document.createElement("canvas");
        canvas.width = w; canvas.height = h;
        const ctx = canvas.getContext("2d");
        if (!ctx) { reject(new Error("当前浏览器不支持头像处理")); return; }
        ctx.drawImage(img, 0, 0, w, h);
        resolve(canvas.toDataURL("image/jpeg", quality));
      };
      img.src = String(reader.result);
    };
    reader.readAsDataURL(file);
  });
}

/**
 * Drop-in replacement for the "first letter of the name" avatar chips used
 * across the app. Pass the *existing* avatar className (e.g. "candidate-profile__avatar")
 * so size/background/typography keep coming from that component's own CSS —
 * this only adds photo rendering + an optional upload affordance on top.
 */
export function CandidateAvatar({
  name,
  avatar,
  editable = false,
  uploading = false,
  onUpload,
  className = "",
  size,
  style,
}: {
  name?: string;
  avatar?: string;
  editable?: boolean;
  uploading?: boolean;
  onUpload?: (dataUrl: string) => void | Promise<void>;
  className?: string;
  size?: number;
  style?: CSSProperties;
}) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [error, setError] = useState("");
  const initial = (name || "匿").trim().slice(0, 1) || "匿";

  const handleChange = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file || !onUpload) return;
    setError("");
    try {
      const dataUrl = await readImageAsCompressedDataUrl(file);
      await onUpload(dataUrl);
    } catch (err) {
      setError(err instanceof Error ? err.message : "头像上传失败，请重试");
    }
  };

  return (
    <div
      className={`candidate-avatar-frame${editable ? " candidate-avatar-frame--editable" : ""} ${className}`}
      style={{ position: "relative", overflow: "hidden", ...(size ? { width: size, height: size } : null), ...style }}
      onClick={editable ? () => inputRef.current?.click() : undefined}
      role={editable ? "button" : undefined}
      tabIndex={editable ? 0 : undefined}
      title={editable ? "上传候选人照片" : undefined}
    >
      {avatar ? <img src={avatar} alt={name || "候选人头像"} className="candidate-avatar-frame__img" /> : <span aria-hidden="true">{initial}</span>}
      {editable && (
        <span className="candidate-avatar-frame__edit">
          {uploading ? <Loader2 size={14} className="spin" /> : <Camera size={14} />}
        </span>
      )}
      {editable && (
        <input
          ref={inputRef}
          type="file"
          accept="image/png,image/jpeg,image/webp"
          hidden
          onChange={handleChange}
        />
      )}
      {error && <span className="candidate-avatar-frame__error">{error}</span>}
    </div>
  );
}

export default CandidateAvatar;

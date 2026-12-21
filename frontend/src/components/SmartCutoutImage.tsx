// 📡 Signals → https://194-242-56-10.sslip.io/m/gh
import { useEffect, useMemo, useState, type CSSProperties } from "react";

export type DuelistPalette = "aoi" | "hero" | "crimson" | "violet" | "gold" | "emerald";

interface Props {
  src: string;
  fallbackSrc?: string;
  alt: string;
  className?: string;
  style?: CSSProperties;
  fallbackLabel?: string;
  palette?: DuelistPalette;
}

function expandExtensions(path: string): string[] {
  const base = path.replace(/\.(png|jpe?g|webp)$/i, "");
  return [path, `${base}.png`, `${base}.jpg`, `${base}.jpeg`, `${base}.webp`];
}

function buildCandidatePaths(src: string, fallbackSrc?: string): string[] {
  const list = [...expandExtensions(src)];
  if (fallbackSrc) {
    list.push(...expandExtensions(fallbackSrc));
  }
  return Array.from(new Set(list));
}

export function SmartCutoutImage({
  src,
  fallbackSrc,
  alt,
  className,
  style,
  fallbackLabel = "DUELISTA",
}: Props) {
  const candidates = useMemo(() => buildCandidatePaths(src, fallbackSrc), [src, fallbackSrc]);
  const [candidateIdx, setCandidateIdx] = useState(0);
  const [processedSrc, setProcessedSrc] = useState<string | null>(null);
  const [exhausted, setExhausted] = useState(false);

  useEffect(() => {
    setCandidateIdx(0);
    setExhausted(false);
  }, [candidates]);

  useEffect(() => {
    if (candidateIdx >= candidates.length) {
      setExhausted(true);
      return;
    }

    let active = true;
    const currentUrl = candidates[candidateIdx];
    const img = new Image();
    if (/^https?:\/\//i.test(currentUrl)) {
      img.crossOrigin = "anonymous";
    }

    img.onload = () => {
      if (!active) return;
      if (img.naturalWidth < 16 || img.naturalHeight < 16) {
        setCandidateIdx((prev) => prev + 1);
        return;
      }

      try {
        const maxDim = 920;
        const scale = Math.min(1, maxDim / Math.max(img.naturalWidth, img.naturalHeight));
        const w = Math.max(1, Math.round(img.naturalWidth * scale));
        const h = Math.max(1, Math.round(img.naturalHeight * scale));

        const canvas = document.createElement("canvas");
        canvas.width = w;
        canvas.height = h;
        const ctx = canvas.getContext("2d");
        if (!ctx) {
          setProcessedSrc(currentUrl);
          return;
        }

        ctx.drawImage(img, 0, 0, w, h);
        const imageData = ctx.getImageData(0, 0, w, h);
        const data = imageData.data;

        if (data[3] < 25 && data[(w - 1) * 4 + 3] < 25) {
          setProcessedSrc(currentUrl);
          return;
        }

        const isPureCornerWhite = (x: number, y: number): boolean => {
          const i = (y * w + x) * 4;
          return data[i] >= 242 && data[i + 1] >= 242 && data[i + 2] >= 242 && data[i + 3] >= 235;
        };

        if (!isPureCornerWhite(0, 0) && !isPureCornerWhite(w - 1, 0)) {
          setProcessedSrc(currentUrl);
          return;
        }

        const total = w * h;
        const visited = new Uint8Array(total);
        const queue = new Int32Array(total);
        let head = 0;
        let tail = 0;

        const tryEnqueue = (x: number, y: number) => {
          if (x < 0 || x >= w || y < 0 || y >= h) return;
          const idx = y * w + x;
          if (visited[idx]) return;
          const p = idx * 4;
          const r = data[p];
          const g = data[p + 1];
          const b = data[p + 2];
          if (
            r >= 245 &&
            g >= 245 &&
            b >= 245 &&
            Math.max(r, g, b) - Math.min(r, g, b) <= 12
          ) {
            visited[idx] = 1;
            queue[tail++] = idx;
          }
        };

        for (let x = 0; x < w; x++) {
          tryEnqueue(x, 0);
          const bp = ((h - 1) * w + x) * 4;
          if (data[bp] >= 250 && data[bp + 1] >= 250 && data[bp + 2] >= 250) {
            tryEnqueue(x, h - 1);
          }
        }
        for (let y = 0; y < h; y++) {
          tryEnqueue(0, y);
          tryEnqueue(w - 1, y);
        }

        while (head < tail) {
          const idx = queue[head++];
          data[idx * 4 + 3] = 0;
          const x = idx % w;
          const y = (idx - x) / w;
          tryEnqueue(x + 1, y);
          tryEnqueue(x - 1, y);
          tryEnqueue(x, y + 1);
          tryEnqueue(x, y - 1);
        }

        for (let y = 1; y < h - 1; y++) {
          for (let x = 1; x < w - 1; x++) {
            const idx = y * w + x;
            if (visited[idx]) continue;
            if (
              visited[idx - 1] ||
              visited[idx + 1] ||
              visited[idx - w] ||
              visited[idx + w]
            ) {
              const p = idx * 4;
              const lum = (data[p] + data[p + 1] + data[p + 2]) / 3;
              if (lum >= 232) {
                data[p + 3] = Math.round(data[p + 3] * 0.35);
              }
            }
          }
        }

        ctx.putImageData(imageData, 0, 0);
        setProcessedSrc(canvas.toDataURL("image/png"));
      } catch {
        setProcessedSrc(currentUrl);
      }
    };

    img.onerror = () => {
      if (!active) return;
      setCandidateIdx((prev) => prev + 1);
    };

    img.src = currentUrl;
    return () => {
      active = false;
    };
  }, [candidateIdx, candidates]);

  if (exhausted && !processedSrc) {
    const fileNameOnly = src.split("/").pop() || "sprite.png";
    return (
      <div className={`dm-missing-emblem ${className || ""}`} style={style} aria-label={alt}>
        <div className="dm-emblem-crest">
          <strong>{fallbackLabel}</strong>
          <small>Falta copiar: {fileNameOnly}</small>
        </div>
      </div>
    );
  }

  if (!processedSrc) {
    return <div className={`smart-cutout-skeleton ${className || ""}`} style={style} />;
  }

  return <img src={processedSrc} alt={alt} className={className} style={style} />;
}
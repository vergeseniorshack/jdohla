import { useRef, useState } from "react";

interface Props {
  label?: string;
  onConfirm: () => void;
}

export function SlideToConfirm({ label = "DESLIZA PARA RENDIRTE →", onConfirm }: Props) {
  const trackRef = useRef<HTMLDivElement | null>(null);
  const [offset, setOffset] = useState(0);
  const [dragging, setDragging] = useState(false);
  const [done, setDone] = useState(false);

  const maxOffset = () => {
    const w = trackRef.current?.clientWidth ?? 240;
    return Math.max(0, w - 46);
  };

  const handleMove = (clientX: number) => {
    if (!dragging || done || !trackRef.current) return;
    const rect = trackRef.current.getBoundingClientRect();
    const next = Math.min(maxOffset(), Math.max(0, clientX - rect.left - 22));
    setOffset(next);
    if (next >= maxOffset() * 0.86) {
      setDone(true);
      setDragging(false);
      setOffset(maxOffset());
      onConfirm();
      setTimeout(() => {
        setDone(false);
        setOffset(0);
      }, 1400);
    }
  };

  return (
    <div
      ref={trackRef}
      className="slide-track"
      onPointerMove={(e) => handleMove(e.clientX)}
      onPointerUp={() => {
        if (!done) {
          setDragging(false);
          setOffset(0);
        }
      }}
      onPointerLeave={() => {
        if (!done) {
          setDragging(false);
          setOffset(0);
        }
      }}
    >
      <span className="slide-label">{done ? "RENDICIÓN CONFIRMADA" : label}</span>
      <button
        type="button"
        className="slide-thumb"
        style={{ transform: `translateX(${offset}px)` }}
        onPointerDown={() => !done && setDragging(true)}
        aria-label={label}
      >
        »
      </button>
    </div>
  );
}
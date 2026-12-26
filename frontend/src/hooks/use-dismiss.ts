import { useEffect, type RefObject } from "react";

/**
 * Closes a popover (menu, dropdown) when the user clicks outside `ref` or
 * presses Escape. The Escape press is consumed (propagation stopped), so a
 * dialog underneath stays open: one Escape closes one layer.
 */
export function useDismiss(
  ref: RefObject<HTMLElement | null>,
  open: boolean,
  close: (reason: "outside" | "escape") => void,
) {
  useEffect(() => {
    if (!open) return;
    function onPointerDown(event: MouseEvent) {
      if (ref.current && !ref.current.contains(event.target as Node)) close("outside");
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key !== "Escape") return;
      event.stopPropagation();
      close("escape");
    }
    document.addEventListener("mousedown", onPointerDown);
    // Capture phase: runs before dialog and page Escape handlers.
    document.addEventListener("keydown", onKeyDown, true);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown, true);
    };
  }, [ref, open, close]);
}

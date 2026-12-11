import {
  createElement,
  type ButtonHTMLAttributes,
  type ReactNode,
} from "react";
import { cn } from "@/lib/utils";

type ButtonVariant = "primary" | "secondary" | "ghost";
type ButtonSize = "sm" | "md" | "icon";
type ButtonStyleProps = {
  variant?: ButtonVariant | null;
  size?: ButtonSize | null;
};

const buttonBaseStyles =
  "ui-button inline-flex items-center justify-center gap-2 whitespace-nowrap rounded-md font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:pointer-events-none disabled:opacity-50";
const variantStyles: Record<ButtonVariant, string> = {
  primary: "bg-primary text-primary-foreground shadow-sm hover:bg-primary/90",
  secondary:
    "border border-border bg-surface text-foreground hover:bg-surface-hover",
  ghost: "text-muted-foreground hover:bg-surface-hover hover:text-foreground",
};
const sizeStyles: Record<ButtonSize, string> = {
  sm: "h-8 px-3 text-xs",
  md: "h-9 px-4 text-sm",
  icon: "size-8",
};

function buttonStyles({
  variant = "primary",
  size = "md",
}: ButtonStyleProps = {}) {
  return cn(
    buttonBaseStyles,
    variant && variantStyles[variant],
    size && sizeStyles[size],
  );
}

type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> &
  ButtonStyleProps & { children: ReactNode };

function Button({
  className,
  variant,
  size,
  children,
  type = "button",
  ...props
}: ButtonProps) {
  return createElement(
    "button",
    {
      type,
      "data-variant": variant ?? "primary",
      className: cn(buttonStyles({ variant, size }), className),
      ...props,
    },
    children,
  );
}

export { Button, buttonStyles };

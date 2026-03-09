import * as React from "react";
import { cn } from "@/lib/utils";

export function Checkbox({
  className,
  label,
  ...props
}: React.InputHTMLAttributes<HTMLInputElement> & { label: string }) {
  return (
    <label className={cn("inline-flex cursor-pointer items-center gap-2 text-sm text-foreground", className)}>
      <input type="checkbox" className="h-4 w-4 rounded border-border accent-[hsl(var(--primary))]" {...props} />
      {label}
    </label>
  );
}

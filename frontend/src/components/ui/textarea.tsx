import * as React from "react";
import { cn } from "@/lib/utils";

export function Textarea({ className, ...props }: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      className={cn(
        "min-h-24 w-full rounded-xl border border-border bg-background p-3 text-sm text-foreground outline-none transition focus:ring-2 focus:ring-primary/40",
        className,
      )}
      {...props}
    />
  );
}

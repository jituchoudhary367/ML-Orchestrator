import * as React from "react"
import { Slot } from "@radix-ui/react-slot"
import { cva, type VariantProps } from "class-variance-authority"

import { cn } from "@/lib/utils"

const buttonVariants = cva(
  "inline-flex items-center justify-center whitespace-nowrap text-sm font-medium ring-offset-background transition-all duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 relative group",
  {
    variants: {
      variant: {
        default: "bg-orange-600 text-white hover:bg-orange-500",
        destructive:
          "bg-red-500/10 text-red-500 hover:bg-red-500/20 border border-red-500/20",
        outline:
          "border border-white/20 bg-transparent hover:bg-white/5 text-white/90",
        secondary:
          "bg-white/10 text-white/90 hover:bg-white/15",
        ghost: "hover:bg-white/5 text-white/80 hover:text-white rounded-md",
        link: "text-orange-500 underline-offset-4 hover:underline",
      },
      size: {
        default: "h-9 px-4 py-2 rounded-md",
        sm: "h-8 px-3 text-xs rounded-md",
        lg: "h-10 px-8 rounded-md",
        icon: "h-9 w-9 rounded-md",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
)

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
  icon?: React.ReactNode;
}

import { ArrowRight } from "lucide-react"

const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, icon, children, ...props }, ref) => {
    if (asChild) {
      return (
        <Slot
          className={cn(buttonVariants({ variant, size, className }))}
          ref={ref}
          {...props}
        >
          {children}
        </Slot>
      )
    }

    const isIconSize = size === "icon";
    const isGhostOrLink = variant === "ghost" || variant === "link";
    const isCustomSplit = icon !== undefined;
    const shouldSplit = !isIconSize && !isGhostOrLink && icon !== null;

    if (shouldSplit) {
      const renderIcon = icon || <ArrowRight className="w-4 h-4" />;
      return (
        <button
          className={cn("group flex items-center gap-[2px] transition-all disabled:opacity-50 disabled:pointer-events-none p-0 bg-transparent border-none", className)}
          ref={ref}
          {...props}
        >
          <div className={cn(buttonVariants({ variant, size }), "w-full rounded-r-none [clip-path:polygon(0_0,100%_0,calc(100%-12px)_100%,0_100%)] pr-8 flex items-center justify-center")}>
            {children}
          </div>
          <div className={cn(buttonVariants({ variant, size }), "px-0 w-12 shrink-0 rounded-l-none [clip-path:polygon(12px_0,100%_0,100%_100%,0_100%)] flex items-center justify-center transition-transform group-hover:translate-x-0.5")}>
            {renderIcon}
          </div>
        </button>
      )
    }

    return (
      <button
        className={cn(buttonVariants({ variant, size, className }))}
        ref={ref}
        {...props}
      >
        {children}
      </button>
    )
  }
)
Button.displayName = "Button"

export { Button, buttonVariants }

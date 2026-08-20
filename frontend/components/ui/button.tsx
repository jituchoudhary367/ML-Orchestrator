import * as React from "react"
import { Slot } from "@radix-ui/react-slot"
import { cva, type VariantProps } from "class-variance-authority"

import { cn } from "@/lib/utils"

const buttonVariants = cva(
  "inline-flex items-center justify-center whitespace-nowrap text-sm font-medium ring-offset-background transition-all duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50 relative group",
  {
    variants: {
      variant: {
        default: "bg-orange-600 text-white hover:bg-orange-500 [clip-path:polygon(0_0,100%_0,calc(100%-10px)_100%,0_100%)] pr-6",
        destructive:
          "bg-red-500/10 text-red-500 hover:bg-red-500/20 border-l-2 border-red-500 [clip-path:polygon(0_0,100%_0,calc(100%-10px)_100%,0_100%)] pr-6",
        outline:
          "border-l-2 border-white/20 bg-white/5 hover:bg-white/10 text-white/90 [clip-path:polygon(0_0,100%_0,calc(100%-10px)_100%,0_100%)] pr-6",
        secondary:
          "bg-white/10 text-white/90 hover:bg-white/15 [clip-path:polygon(0_0,100%_0,calc(100%-10px)_100%,0_100%)] pr-6",
        ghost: "hover:bg-white/5 text-white/80 hover:text-white rounded-md",
        link: "text-orange-500 underline-offset-4 hover:underline",
      },
      size: {
        default: "h-9 pl-4 pr-6 py-2",
        sm: "h-8 pl-3 pr-5 text-xs",
        lg: "h-10 pl-8 pr-10",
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
  asChild?: boolean
}

const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot : "button"
    return (
      <Comp
        className={cn(buttonVariants({ variant, size, className }))}
        ref={ref}
        {...props}
      />
    )
  }
)
Button.displayName = "Button"

export { Button, buttonVariants }

import Link from "next/link";
import type { ButtonHTMLAttributes, ReactNode } from "react";

interface ShimmerButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  children: ReactNode;
  href?: string;
}

const className =
  "group relative inline-flex min-h-10 items-center justify-center gap-2 whitespace-nowrap overflow-hidden rounded-xl bg-indigo-600 px-7 py-3.5 text-sm font-semibold text-white shadow-xl shadow-indigo-500/20 transition duration-300 hover:-translate-y-0.5 hover:bg-indigo-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-indigo-500 focus-visible:ring-offset-2";

function ButtonContent({ children }: Pick<ShimmerButtonProps, "children">) {
  return (
    <>
      <span className="absolute inset-0 -translate-x-full bg-gradient-to-r from-transparent via-white/25 to-transparent transition-transform duration-700 group-hover:translate-x-full" />
      <span className="relative inline-flex items-center gap-2 whitespace-nowrap">{children}</span>
    </>
  );
}

export function ShimmerButton({ children, href, className: customClassName, ...props }: ShimmerButtonProps) {
  const classes = `${className} ${customClassName ?? ""}`;

  if (href) {
    return (
      <Link href={href} className={classes}>
        <ButtonContent>{children}</ButtonContent>
      </Link>
    );
  }

  return (
    <button {...props} className={classes}>
      <ButtonContent>{children}</ButtonContent>
    </button>
  );
}

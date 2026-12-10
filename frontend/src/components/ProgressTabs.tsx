"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

// "Tiến độ" holds five views under one menu item (the top menu has no room
// for another entry): running orders, Close order, cartons, missing trims, trims the ERP assigned per JO.
const TABS = [
  { href: "/tien-do", label: "Đơn đang chạy" },
  { href: "/tien-do/close-order", label: "Close order" },
  { href: "/tien-do/thung", label: "Thùng" },
  { href: "/tien-do/phu-lieu", label: "Phụ liệu thiếu / Trim shortage" },
  { href: "/tien-do/pl-gan-jo", label: "PL gán JO" },
];

export function ProgressTabs() {
  const pathname = usePathname();
  return (
    <div className="mb-5 flex overflow-x-auto sm:gap-1 overflow-y-hidden border-b border-border">
      {TABS.map((t) => {
        const active = pathname === t.href;
        return (
          <Link
            key={t.href}
            href={t.href}
            aria-current={active ? "page" : undefined}
            className={`-mb-px whitespace-nowrap border-b-2 px-1.5 py-2 text-xs sm:px-4 sm:text-sm font-medium transition-colors ${
              active ? "border-primary text-primary" : "border-transparent text-muted hover:text-foreground"
            }`}
          >
            {t.label}
          </Link>
        );
      })}
    </div>
  );
}

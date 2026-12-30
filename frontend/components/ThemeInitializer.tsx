"use client";

import { useEffect } from "react";
import { applyColorTheme, getSavedTheme } from "@/lib/theme";

export function ThemeInitializer() {
  useEffect(() => {
    const { mode, accent } = getSavedTheme();
    applyColorTheme(mode, accent);
  }, []);

  return null;
}

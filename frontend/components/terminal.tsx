"use client";
import { wsBaseUrl } from "@/lib/api";
import { getSavedTheme, getTerminalTheme, ThemeMode } from "@/lib/theme";

import { useEffect, useRef, useState } from "react";
import { Terminal } from "xterm";
import { FitAddon } from "xterm-addon-fit";
import { WebLinksAddon } from "xterm-addon-web-links";

import "xterm/css/xterm.css";

export default function IDETerminal({
  sessionId,
  onSessionExpired,
  onReady,
  onFocus,
}: {
  sessionId: string;
  onSessionExpired?: () => void;
  /** Called once the terminal is mounted. Receives actions the parent can call. */
  onReady?: (actions: { clear: () => void; getContent: () => string }) => void;
  onFocus?: () => void;
}) {
  const divRef = useRef<HTMLDivElement>(null);
  const [expired, setExpired] = useState(false);

  useEffect(() => {
    const container = divRef.current;
    if (!container) return;

    let disposed = false;
    let opened = false;
    let initTimer: ReturnType<typeof setTimeout> | null = null;
    let openFitTimer: ReturnType<typeof setTimeout> | null = null;
    let rafId: number | null = null;
    let socket: WebSocket | null = null;
    let observer: ResizeObserver | null = null;

    const initialTheme = getSavedTheme();
    const terminal = new Terminal({
      cursorBlink: true,
      // Do NOT set convertEol — the PTY (winpty) already sends \r\n.
      // Setting convertEol:true causes double line-feeds.
      convertEol: false,
      fontSize: 13,
      fontFamily: "'Cascadia Code', 'Fira Code', 'Consolas', monospace",
      scrollback: 5000,
      allowProposedApi: true,
      theme: getTerminalTheme(initialTheme.mode, initialTheme.accent),
    });

    const onThemeChange = (e: Event) => {
      const detail = (e as CustomEvent<{ mode: ThemeMode; accent: string }>).detail;
      if (!disposed && detail) {
        terminal.options.theme = getTerminalTheme(detail.mode, detail.accent);
      }
    };
    window.addEventListener("app-theme-changed", onThemeChange);

    const fitAddon = new FitAddon();
    terminal.loadAddon(fitAddon);
    terminal.loadAddon(new WebLinksAddon());

    const safeFit = () => {
      if (disposed || !opened || !container.isConnected) return;
      if (container.clientWidth === 0 || container.clientHeight === 0) return;
      try {
        fitAddon.fit();
      } catch {
        // Ignore transient xterm viewport measurement errors during layout/dispose
      }
    };

    const sendResize = (cols: number, rows: number) => {
      if (!disposed && socket && socket.readyState === WebSocket.OPEN && cols > 0 && rows > 0) {
        socket.send(JSON.stringify({ type: "resize", cols, rows }));
      }
    };

    const focusHandler = () => {
      if (!disposed && opened) terminal.focus();
      onFocus?.();
    };
    container.addEventListener("click", focusHandler);

    const handleWindowResize = () => {
      safeFit();
    };
    window.addEventListener("resize", handleWindowResize);

    // Defer open() + WebSocket connect by 1 tick so React StrictMode's
    // mount→unmount→remount cycle never opens/disposes xterm mid-frame.
    initTimer = setTimeout(() => {
      if (disposed || !container.isConnected) return;

      terminal.open(container);
      opened = true;

      rafId = requestAnimationFrame(() => {
        if (disposed) return;
        safeFit();
        terminal.focus();
      });

      onReady?.({
        clear: () => {
          if (!disposed && opened) terminal.clear();
        },
        getContent: () => {
          if (disposed || !opened) return "";
          const buffer = terminal.buffer.active;
          let content = "";
          for (let i = 0; i < buffer.length; i++) {
            const line = buffer.getLine(i);
            if (line) {
              content += line.translateToString(true) + "\n";
            }
          }
          return content;
        },
      });

      socket = new WebSocket(`${wsBaseUrl}/ws/${sessionId}`);

      socket.onopen = () => {
        if (disposed) return;
        openFitTimer = setTimeout(() => {
          if (disposed) return;
          safeFit();
          sendResize(terminal.cols, terminal.rows);
          terminal.focus();
        }, 100);
      };

      socket.onmessage = (event) => {
        if (!disposed && opened) {
          terminal.write(event.data);
        }
      };

      socket.onerror = (err) => {
        if (!disposed) {
          console.error("WebSocket Error", err);
        }
      };

      socket.onclose = (event) => {
        if (disposed) return;
        if (event.code === 4001 || event.code === 1006) {
          setExpired(true);
        }
      };

      terminal.onData((data) => {
        if (disposed) return;
        if (data === "\x0c") {
          terminal.clear();
        }
        if (socket && socket.readyState === WebSocket.OPEN) {
          socket.send(data);
        }
      });

      terminal.onResize(({ cols, rows }) => {
        sendResize(cols, rows);
      });

      observer = new ResizeObserver(() => {
        requestAnimationFrame(() => {
          safeFit();
        });
      });
      observer.observe(container);
    }, 0);

    return () => {
      disposed = true;
      if (initTimer !== null) clearTimeout(initTimer);
      if (rafId !== null) cancelAnimationFrame(rafId);
      if (openFitTimer !== null) clearTimeout(openFitTimer);
      observer?.disconnect();
      window.removeEventListener("resize", handleWindowResize);
      window.removeEventListener("app-theme-changed", onThemeChange);
      container.removeEventListener("click", focusHandler);

      if (
        socket &&
        (socket.readyState === WebSocket.OPEN ||
          socket.readyState === WebSocket.CONNECTING)
      ) {
        socket.close();
      }

      if (opened) {
        terminal.dispose();
      }
    };
  }, [sessionId]); // eslint-disable-line react-hooks/exhaustive-deps

  if (expired) {
    return (
      <div className="absolute inset-0 flex flex-col items-center justify-center gap-3 bg-surface-1 text-center px-6 z-10">
        <p className="text-sm text-gray-400">
          This terminal session expired (likely a backend restart).
        </p>
        {onSessionExpired ? (
          <button
            onClick={onSessionExpired}
            className="text-xs px-3 py-1.5 bg-blue-600 hover:bg-blue-700 text-white rounded-lg transition-colors"
          >
            Start a new terminal
          </button>
        ) : (
          <p className="text-xs text-gray-600">
            (No reconnect handler was provided to this terminal.)
          </p>
        )}
      </div>
    );
  }

  return (
    <div
      ref={divRef}
      className="w-full h-full overflow-hidden"
      tabIndex={0}
    />
  );
}

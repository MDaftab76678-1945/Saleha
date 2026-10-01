import React, { useEffect, useState } from "react";
import { invoke } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";
import { Studio } from "@studio/Studio";
import "./App.css";

/**
 * The desktop app: it starts the bundled Saleha engine (the PyInstaller
 * sidecar, on a free port with a per-launch token), waits until it answers,
 * and shows the same Studio as the web app, connected to it.
 */
export function DesktopApp() {
  const [baseUrl, setBaseUrl] = useState("");
  const [token, setToken] = useState("");
  const [ready, setReady] = useState(false);
  const [message, setMessage] = useState("Starting the Saleha engine…");

  useEffect(() => {
    let cancelled = false;
    let pollId: ReturnType<typeof setInterval> | null = null;

    const pollHealth = () => {
      if (pollId) clearInterval(pollId);
      pollId = setInterval(async () => {
        try {
          const healthy = await invoke<boolean>("backend_health");
          if (!cancelled && healthy) {
            setReady(true);
            setMessage("");
            if (pollId) clearInterval(pollId);
          }
        } catch {
          // keep polling until the sidecar finishes booting
        }
      }, 500);
    };

    (async () => {
      try {
        const status = await invoke<{ is_running: boolean; base_url: string; token: string }>("start_backend");
        if (cancelled) return;
        setBaseUrl(status.base_url);
        setToken(status.token);
        pollHealth();
      } catch (err) {
        if (!cancelled) setMessage(`The Saleha engine did not start: ${(err as Error)?.message ?? err}`);
      }
    })();

    const unlistenPromise = listen<{ attempt: number; will_retry: boolean }>("backend-crashed", (event) => {
      if (cancelled) return;
      setReady(false);
      if (event.payload.will_retry) {
        setMessage(`The Saleha engine stopped; restarting it (attempt ${event.payload.attempt})…`);
        pollHealth();
      } else {
        setMessage("The Saleha engine stopped and could not be restarted. Close and reopen the app.");
      }
    });

    return () => {
      cancelled = true;
      if (pollId) clearInterval(pollId);
      unlistenPromise.then((unlisten) => unlisten());
    };
  }, []);

  return <Studio connection={{ baseUrl, token }} engine={{ ready, message }} />;
}

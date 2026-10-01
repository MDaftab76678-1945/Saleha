"use client";

import React, { useEffect, useState } from "react";
import { Studio } from "../components/studio/Studio";
import type { StudioConnection } from "../components/studio/api";
import { DEFAULT_BASE_URL, getStoredToken, storeToken } from "../lib/api";

const BASE_URL_KEY = "saleha.studio.baseUrl";

/** The web studio: the shared Studio, pointed at a `saleha serve` the user names in Settings. */
export default function WebStudioPage() {
  const [connection, setConnection] = useState<StudioConnection>({ baseUrl: DEFAULT_BASE_URL, token: "" });

  useEffect(() => {
    let baseUrl = DEFAULT_BASE_URL;
    try { baseUrl = window.localStorage.getItem(BASE_URL_KEY) || DEFAULT_BASE_URL; } catch { /* storage blocked */ }
    setConnection({ baseUrl, token: getStoredToken() });
  }, []);

  const change = (c: StudioConnection) => {
    try { window.localStorage.setItem(BASE_URL_KEY, c.baseUrl); } catch { /* storage blocked */ }
    storeToken(c.token);
    setConnection(c);
  };

  return <Studio connection={connection} onConnectionChange={change} />;
}

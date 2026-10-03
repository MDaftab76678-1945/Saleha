"use client";

import React, { useCallback, useEffect, useRef, useState } from "react";
import { Studio } from "../components/studio/Studio";
import { pairWithLocalEngine, StudioConnection } from "../components/studio/api";
import { DEFAULT_BASE_URL, getStoredToken, storeToken } from "../lib/api";

const BASE_URL_KEY = "saleha.studio.baseUrl";

/**
 * The web studio: the shared Studio, pointed at `saleha serve`. On this
 * computer it pairs with the engine by itself, so nobody copies a token.
 */
export default function WebStudioPage() {
  const [connection, setConnection] = useState<StudioConnection>({ baseUrl: DEFAULT_BASE_URL, token: "" });
  const current = useRef(connection);
  current.current = connection;

  const change = useCallback((c: StudioConnection) => {
    try { window.localStorage.setItem(BASE_URL_KEY, c.baseUrl); } catch { /* storage blocked */ }
    storeToken(c.token);
    setConnection(c);
  }, []);

  const pair = useCallback(async () => {
    const { baseUrl } = current.current;
    const token = await pairWithLocalEngine(baseUrl);
    if (token && token !== current.current.token) change({ baseUrl, token });
  }, [change]);

  useEffect(() => {
    let baseUrl = DEFAULT_BASE_URL;
    try { baseUrl = window.localStorage.getItem(BASE_URL_KEY) || DEFAULT_BASE_URL; } catch { /* storage blocked */ }
    const token = getStoredToken();
    setConnection({ baseUrl, token });
    current.current = { baseUrl, token };
    if (!token) pair();
  }, [pair]);

  return <Studio connection={connection} onConnectionChange={change} onUnauthorized={pair} />;
}

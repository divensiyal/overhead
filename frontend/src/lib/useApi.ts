import { useEffect, useState } from "react";
import { api } from "./api";

interface State<T> {
  data: T | null;
  error: string | null;
  loading: boolean;
  slow: boolean; // still loading after a few seconds: the free server is probably waking up
}

/** Fetch a JSON endpoint; `path = null` skips the request. */
export function useApi<T>(path: string | null): State<T> & { reload: () => void } {
  const [state, setState] = useState<State<T>>({ data: null, error: null, loading: !!path, slow: false });
  const [nonce, setNonce] = useState(0);

  useEffect(() => {
    if (!path) {
      setState({ data: null, error: null, loading: false, slow: false });
      return;
    }
    let alive = true;
    setState((s) => ({ ...s, loading: true, error: null, slow: false }));
    const slowTimer = window.setTimeout(() => alive && setState((s) => ({ ...s, slow: true })), 4000);
    api<T>(path)
      .then((data) => alive && setState({ data, error: null, loading: false, slow: false }))
      .catch((e: Error) => alive && setState({ data: null, error: e.message, loading: false, slow: false }))
      .finally(() => window.clearTimeout(slowTimer));
    return () => {
      alive = false;
      window.clearTimeout(slowTimer);
    };
  }, [path, nonce]);

  return { ...state, reload: () => setNonce((n) => n + 1) };
}

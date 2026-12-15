import { useCallback, useEffect, useState } from "react";
import { apiGet } from "./api";

export function useApi<T>(path: string | null) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState<boolean>(Boolean(path));
  const [nonce, setNonce] = useState(0);

  const reload = useCallback(() => setNonce((n) => n + 1), []);

  useEffect(() => {
    if (!path) {
      setLoading(false);
      return;
    }
    const ctrl = new AbortController();
    let active = true;
    setLoading(true);
    setError(null);
    apiGet<T>(path, ctrl.signal)
      .then((res) => {
        if (active) {
          setData(res);
          setLoading(false);
        }
      })
      .catch((err) => {
        if (active && err?.name !== "AbortError") {
          setError(err?.message ?? "Request failed");
          setLoading(false);
        }
      });
    return () => {
      active = false;
      ctrl.abort();
    };
  }, [path, nonce]);

  return { data, error, loading, reload };
}

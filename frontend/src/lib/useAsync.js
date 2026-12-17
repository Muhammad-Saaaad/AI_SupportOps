import { useCallback, useEffect, useRef, useState } from "react";

/** Runs an async loader on mount (and when deps change) and exposes reload(). */
export function useAsync(loader, deps = []) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);
  const latest = useRef(0);

  const reload = useCallback(async () => {
    const run = ++latest.current;
    setLoading(true);
    setError(null);
    try {
      const result = await loader();
      if (run === latest.current) setData(result);
      return result;
    } catch (err) {
      if (run === latest.current) setError(err);
    } finally {
      if (run === latest.current) setLoading(false);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  useEffect(() => {
    reload();
  }, [reload]);

  return { data, error, loading, reload, setData };
}

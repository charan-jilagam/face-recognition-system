import { useCallback, useEffect, useRef, useState, type DependencyList } from "react";
import { errorMessage } from "./api";

/** Minimal data loader: ignores stale responses and keeps old data while reloading. */
export function useQuery<T>(load: () => Promise<T>, deps: DependencyList) {
  const [data, setData] = useState<T>();
  const [error, setError] = useState<string>();
  const [loading, setLoading] = useState(true);
  const sequence = useRef(0);

  const reload = useCallback(async () => {
    const mine = ++sequence.current;
    setLoading(true);
    try {
      const result = await load();
      if (mine === sequence.current) {
        setData(result);
        setError(undefined);
      }
    } catch (e) {
      if (mine === sequence.current) setError(errorMessage(e));
    } finally {
      if (mine === sequence.current) setLoading(false);
    }
  }, deps); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    void reload();
  }, [reload]);

  return { data, error, loading, reload };
}

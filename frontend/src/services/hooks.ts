import { useCallback, useEffect, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { api } from "./api";
import type { Paper } from "../types";

/** Loads the library and keeps polling while any paper is still being indexed. */
export function usePapers() {
  const [papers, setPapers] = useState<Paper[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    try {
      setPapers(await api.listPapers());
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const anyProcessing = papers?.some((p) => p.status === "processing") ?? false;
  useEffect(() => {
    if (!anyProcessing) return;
    const timer = setInterval(() => void refresh(), 2000);
    return () => clearInterval(timer);
  }, [anyProcessing, refresh]);

  return { papers, error, refresh };
}

/** Paper chosen via the URL (/chat/:paperId); falls back to the newest indexed paper. */
export function usePaperSelection(basePath: string) {
  const { paperId } = useParams();
  const navigate = useNavigate();
  const { papers, error, refresh } = usePapers();
  const indexed = papers?.filter((p) => p.status === "indexed") ?? [];
  const paper = indexed.find((p) => p.id === paperId) ?? indexed[0] ?? null;
  const select = (id: string) => navigate(`${basePath}/${id}`);
  return { papers, indexed, paper, select, error, refresh };
}

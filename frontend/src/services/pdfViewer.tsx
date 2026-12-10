import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { X } from "lucide-react";
import { api } from "./api";

interface ViewerState {
  paperId: string;
  title: string;
  page: number;
}

interface PdfViewerContextValue {
  open: (paperId: string, title: string, page?: number) => void;
}

const PdfViewerContext = createContext<PdfViewerContextValue | null>(null);

/** Lets any page (Chat, Insights, a workspace header) open the paper's PDF at a given page,
 *  without threading viewer state through every component in between. */
export function usePdfViewer(): PdfViewerContextValue {
  const ctx = useContext(PdfViewerContext);
  if (!ctx) throw new Error("usePdfViewer must be used within PdfViewerProvider");
  return ctx;
}

export function PdfViewerProvider({ children }: { children: ReactNode }) {
  const [state, setState] = useState<ViewerState | null>(null);
  const open = useCallback((paperId: string, title: string, page = 1) => setState({ paperId, title, page }), []);
  const close = useCallback(() => setState(null), []);
  const value = useMemo(() => ({ open }), [open]);

  return (
    <PdfViewerContext.Provider value={value}>
      {children}
      {state && (
        <div className="pdf-overlay" role="dialog" aria-modal="true" aria-label={`${state.title} — PDF`}>
          <div className="pdf-panel">
            <header className="pdf-panel-head">
              <span className="pdf-panel-title">{state.title}</span>
              <span className="pdf-panel-page">Page {state.page}</span>
              <button className="icon-btn" onClick={close} aria-label="Close PDF viewer">
                <X size={18} />
              </button>
            </header>
            <iframe
              key={`${state.paperId}-${state.page}`}
              title={`${state.title} PDF`}
              src={api.pdfUrlAtPage(state.paperId, state.page)}
              className="pdf-frame"
            />
          </div>
          <button className="pdf-backdrop" aria-label="Close PDF viewer" onClick={close} />
        </div>
      )}
    </PdfViewerContext.Provider>
  );
}

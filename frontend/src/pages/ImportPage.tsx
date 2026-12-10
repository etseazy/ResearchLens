import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import { Loader2, UploadCloud } from "lucide-react";
import { api } from "../services/api";
import { usePapers } from "../services/hooks";
import ErrorNotice from "../components/ErrorNotice";

export default function ImportPage() {
  const { papers, refresh } = usePapers();
  const [ids, setIds] = useState<string[]>([]);
  const [errors, setErrors] = useState<string[]>([]);
  const [dragging, setDragging] = useState(false);
  const input = useRef<HTMLInputElement>(null);

  const upload = async (files: FileList | File[]) => {
    for (const file of Array.from(files)) {
      try {
        const paper = await api.uploadPaper(file);
        setIds((prev) => (prev.includes(paper.id) ? prev : [paper.id, ...prev]));
      } catch (e) {
        setErrors((prev) => [`${file.name}: ${(e as Error).message}`, ...prev]);
      }
    }
    void refresh();
  };

  const uploaded = ids.map((id) => papers?.find((p) => p.id === id)).filter((p) => !!p);

  return (
    <div className="page narrow">
      <header className="page-head">
        <h1>Import papers</h1>
      </header>

      <div
        className={"dropzone" + (dragging ? " dragging" : "")}
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => { e.preventDefault(); setDragging(false); void upload(e.dataTransfer.files); }}
      >
        <UploadCloud size={32} strokeWidth={1.5} />
        <p><strong>Drop PDFs here</strong></p>
        <button className="btn primary" onClick={() => input.current?.click()}>Choose files</button>
        <input
          ref={input}
          type="file"
          accept="application/pdf,.pdf"
          multiple
          hidden
          onChange={(e) => e.target.files && void upload(e.target.files)}
        />
        <p className="muted small-text">
          Text is extracted page by page and indexed on your machine. The first import downloads the local
          embedding and reranking models, so it can take a few minutes.
        </p>
      </div>

      {errors.map((m, i) => <ErrorNotice key={i} title="Upload failed" message={m} />)}

      <ul className="upload-list">
        {uploaded.map((p) => p && (
          <li key={p.id} className="card row">
            <div>
              <strong>{p.title}</strong>
              {p.status === "failed" && <p className="fail-text">{p.error}</p>}
            </div>
            {p.status === "processing" && <span className="badge processing"><Loader2 size={12} className="spin" /> Extracting and indexing</span>}
            {p.status === "failed" && <span className="badge failed">Indexing failed</span>}
            {p.status === "indexed" && (
              <div className="actions">
                <span className="badge indexed">Indexed, {p.pages} pages</span>
                <Link className="btn small primary" to={`/chat/${p.id}`}>Chat with PDF</Link>
              </div>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}

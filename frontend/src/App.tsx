import { Route, Routes } from "react-router-dom";
import Sidebar from "./components/Sidebar";
import LibraryPage from "./pages/LibraryPage";
import ImportPage from "./pages/ImportPage";
import ChatPage from "./pages/ChatPage";
import InsightsPage from "./pages/InsightsPage";
import CitationsPage from "./pages/CitationsPage";
import SearchPage from "./pages/SearchPage";
import { PdfViewerProvider } from "./services/pdfViewer";

export default function App() {
  return (
    <PdfViewerProvider>
      <div className="shell">
        <Sidebar />
        <main className="main">
          <Routes>
            <Route path="/" element={<LibraryPage />} />
            <Route path="/import" element={<ImportPage />} />
            <Route path="/chat/:paperId?" element={<ChatPage />} />
            <Route path="/insights/:paperId?" element={<InsightsPage />} />
            <Route path="/citations/:paperId?" element={<CitationsPage />} />
            <Route path="/search" element={<SearchPage />} />
          </Routes>
        </main>
      </div>
    </PdfViewerProvider>
  );
}

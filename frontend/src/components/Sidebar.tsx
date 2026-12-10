import { NavLink } from "react-router-dom";
import {
  BookOpen, Feather, FileText, Lightbulb, Library, MessageSquareText, Network, PenLine, Quote, Search,
  Share2, Upload, type LucideIcon,
} from "lucide-react";

const ACTIVE: { to: string; label: string; icon: LucideIcon; end?: boolean }[] = [
  { to: "/", label: "Library", icon: Library, end: true },
  { to: "/import", label: "Import Papers", icon: Upload },
  { to: "/chat", label: "Chat with PDF", icon: MessageSquareText },
  { to: "/insights", label: "Paper Insights", icon: Lightbulb },
  { to: "/citations", label: "Citation Generator", icon: Quote },
  { to: "/search", label: "Search Papers", icon: Search },
];

const SOON: { label: string; icon: LucideIcon }[] = [
  { label: "Document Editor", icon: FileText },
  { label: "Literature Review", icon: BookOpen },
  { label: "Connected Papers", icon: Share2 },
  { label: "Mind Map", icon: Network },
  { label: "Writing Enhancer", icon: PenLine },
  { label: "Essay Writing", icon: Feather },
];

export default function Sidebar() {
  return (
    <aside className="sidebar">
      <div className="brand">
        <span className="brand-mark" aria-hidden="true" />
        <span className="brand-name">RESEARCHLENS</span>
      </div>
      <nav aria-label="Main">
        {ACTIVE.map(({ to, label, icon: Icon, end }) => (
          <NavLink key={to} to={to} end={end} className={({ isActive }) => "nav-item" + (isActive ? " active" : "")}>
            <Icon size={18} strokeWidth={1.75} />
            <span>{label}</span>
          </NavLink>
        ))}
      </nav>
      <hr className="nav-rule" />
      <nav aria-label="Coming soon">
        {SOON.map(({ label, icon: Icon }) => (
          <div key={label} className="nav-item disabled" aria-disabled="true" title="Coming soon">
            <Icon size={18} strokeWidth={1.75} />
            <span>{label}</span>
            <span className="soon-pill">Coming Soon</span>
          </div>
        ))}
      </nav>
    </aside>
  );
}

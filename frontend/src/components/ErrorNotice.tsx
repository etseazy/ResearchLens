import { AlertTriangle } from "lucide-react";

export default function ErrorNotice({ message, title = "Something went wrong" }: { message: string; title?: string }) {
  return (
    <div className="notice error" role="alert">
      <AlertTriangle size={18} />
      <div>
        <strong>{title}</strong>
        <p>{message}</p>
      </div>
    </div>
  );
}

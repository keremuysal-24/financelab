import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";

// Renders a note or post body. remark-gfm adds tables, task lists and footnotes.
// react-markdown ignores raw HTML by default, so a Markdown file can't inject scripts.
export default function Prose({ children }: { children: string }) {
  return (
    <div className="prose">
      <Markdown remarkPlugins={[remarkGfm]}>{children}</Markdown>
    </div>
  );
}

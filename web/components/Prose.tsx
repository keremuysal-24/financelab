import Markdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";
import Diagram from "./Diagram";

// ![description](#name) draws the diagram of that name from lib/diagrams.ts; other images stay images.
const components: Components = {
  // eslint-disable-next-line @next/next/no-img-element -- Markdown images carry no size for next/image
  img: ({ src, alt = "" }) => typeof src === "string" && src.startsWith("#") ? <Diagram name={src.slice(1)} alt={alt} /> : <img src={src} alt={alt} />,
};

// Renders a note or post body. remark-gfm adds tables, task lists and footnotes.
// react-markdown ignores raw HTML by default, so a Markdown file can't inject scripts.
export default function Prose({ children }: { children: string }) {
  return (
    <div className="prose">
      <Markdown remarkPlugins={[remarkGfm]} components={components}>{children}</Markdown>
    </div>
  );
}

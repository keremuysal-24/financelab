// Notes read on white: this wrapper swaps the site's dark colour tokens for light ones (see .light in globals.css).
export default function NotesLayout({ children }: LayoutProps<"/notes">) {
  return <div className="light">{children}</div>;
}

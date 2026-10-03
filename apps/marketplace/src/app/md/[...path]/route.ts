import { renderMarkdownMirror } from "@/lib/discovery";

export async function GET(
  _request: Request,
  { params }: { params: Promise<{ path: string[] }> }
) {
  const { path } = await params;
  const [kind, slug, ...rest] = path ?? [];
  if (!kind || !slug || rest.length > 0) {
    return new Response("Not found", { status: 404 });
  }
  const markdown = await renderMarkdownMirror(kind, slug);
  if (!markdown) {
    return new Response("Not found", { status: 404 });
  }
  return new Response(markdown, {
    headers: {
      "Content-Type": "text/markdown; charset=utf-8",
      "Cache-Control": "public, max-age=3600",
      "Access-Control-Allow-Origin": "*",
    },
  });
}

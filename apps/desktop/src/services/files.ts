// Local files, read through Tauri's fs plugin. Only the desktop window can do
// this; in a plain browser tab every function reports that it is unavailable.

export const isTauri = (): boolean =>
  typeof window !== "undefined" && Boolean((window as any).__TAURI_INTERNALS__);

export interface DirItem { name: string; path: string; isDirectory: boolean }

function join(dir: string, name: string): string {
  const sep = dir.includes("\\") ? "\\" : "/";
  return dir.endsWith("\\") || dir.endsWith("/") ? `${dir}${name}` : `${dir}${sep}${name}`;
}

/** Folders first, then files, both alphabetical. Hidden entries and build output are left out. */
export async function listDir(dir: string): Promise<DirItem[]> {
  if (!isTauri()) throw new Error("Reading folders works only in the desktop app.");
  const { readDir } = await import("@tauri-apps/plugin-fs");
  const skip = new Set(["node_modules", "__pycache__", "target", "dist", "build", ".git"]);
  const entries = await readDir(dir);
  return entries
    .filter((e) => !e.name.startsWith(".") && !skip.has(e.name))
    .map((e) => ({ name: e.name, path: join(dir, e.name), isDirectory: e.isDirectory }))
    .sort((a, b) => (a.isDirectory === b.isDirectory ? a.name.localeCompare(b.name) : a.isDirectory ? -1 : 1));
}

export async function readText(path: string, maxChars = 20000): Promise<string> {
  if (!isTauri()) throw new Error("Reading files works only in the desktop app.");
  const { readTextFile } = await import("@tauri-apps/plugin-fs");
  const text = await readTextFile(path);
  return text.length > maxChars ? `${text.slice(0, maxChars)}\n… (cut at ${maxChars} characters)` : text;
}

export async function folderExists(path: string): Promise<boolean> {
  if (!isTauri()) return false;
  try {
    const { stat } = await import("@tauri-apps/plugin-fs");
    return (await stat(path)).isDirectory;
  } catch {
    return false;
  }
}

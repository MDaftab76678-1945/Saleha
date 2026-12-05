use serde::{Deserialize, Serialize};
use std::path::Path;
use std::time::Instant;

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct FileSymbolEntry {
    pub file: String,
    pub lines: usize,
    pub defs: Vec<String>,
    pub classes: Vec<String>,
    pub imports: Vec<String>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct RepoIndexReport {
    pub files_indexed: usize,
    pub elapsed_us: u128,
    pub total_defs: usize,
    pub total_classes: usize,
    pub entries: Vec<FileSymbolEntry>,
}

fn should_skip_dir(name: &str) -> bool {
    matches!(
        name,
        ".git"
            | ".venv"
            | ".venv_train"
            | "__pycache__"
            | ".pytest_cache"
            | "node_modules"
            | "target"
            | ".saleha"
    )
}

fn collect_py(dir: &Path, out: &mut Vec<std::path::PathBuf>) {
    let Ok(entries) = std::fs::read_dir(dir) else {
        return;
    };
    let mut paths: Vec<std::path::PathBuf> = entries.flatten().map(|e| e.path()).collect();
    paths.sort();
    for path in paths {
        if path.is_dir() {
            if let Some(name) = path.file_name().and_then(|n| n.to_str()) {
                if !should_skip_dir(name) {
                    collect_py(&path, out);
                }
            }
        } else if path.extension().and_then(|e| e.to_str()) == Some("py") {
            out.push(path);
        }
    }
}

fn extract_ident(after_kw: &str) -> Option<String> {
    let ident: String = after_kw
        .trim_start()
        .chars()
        .take_while(|c| c.is_ascii_alphanumeric() || *c == '_')
        .collect();
    if ident.is_empty() {
        None
    } else {
        Some(ident)
    }
}

pub fn index_python_source(rel: &str, content: &str) -> FileSymbolEntry {
    let mut defs = Vec::new();
    let mut classes = Vec::new();
    let mut imports = Vec::new();
    let mut line_count = 0usize;

    for raw_line in content.lines() {
        line_count += 1;
        let trimmed = raw_line.trim_start();
        let is_top_level = trimmed.len() == raw_line.len();
        if !is_top_level || trimmed.starts_with('#') || trimmed.is_empty() {
            continue;
        }
        if let Some(rest) = trimmed.strip_prefix("def ") {
            if let Some(name) = extract_ident(rest) {
                defs.push(name);
            }
        } else if let Some(rest) = trimmed.strip_prefix("async def ") {
            if let Some(name) = extract_ident(rest) {
                defs.push(name);
            }
        } else if let Some(rest) = trimmed.strip_prefix("class ") {
            if let Some(name) = extract_ident(rest) {
                classes.push(name);
            }
        } else if let Some(rest) = trimmed.strip_prefix("import ") {
            for part in rest.split(',') {
                let clean = part.split(" as ").next().unwrap_or("").trim();
                if !clean.is_empty() {
                    imports.push(clean.to_string());
                }
            }
        } else if let Some(rest) = trimmed.strip_prefix("from ") {
            if let Some((mod_part, _)) = rest.split_once(" import ") {
                let clean = mod_part.trim();
                if !clean.is_empty() {
                    imports.push(clean.to_string());
                }
            }
        }
    }

    FileSymbolEntry {
        file: rel.to_string(),
        lines: line_count,
        defs,
        classes,
        imports,
    }
}

pub fn index_workspace(root: &Path) -> RepoIndexReport {
    let t0 = Instant::now();
    let mut py_files = Vec::new();
    collect_py(root, &mut py_files);

    let mut entries = Vec::with_capacity(py_files.len());
    let mut total_defs = 0usize;
    let mut total_classes = 0usize;

    for path in &py_files {
        let rel = path
            .strip_prefix(root)
            .unwrap_or(path)
            .to_string_lossy()
            .replace('\\', "/");
        let Ok(content) = std::fs::read_to_string(path) else {
            continue;
        };
        let entry = index_python_source(&rel, &content);
        total_defs += entry.defs.len();
        total_classes += entry.classes.len();
        entries.push(entry);
    }

    RepoIndexReport {
        files_indexed: entries.len(),
        elapsed_us: t0.elapsed().as_micros(),
        total_defs,
        total_classes,
        entries,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_index_python_source_extracts_top_level_symbols_and_imports() {
        let src = "\
import os, sys as _sys
from pathlib import Path

class BillingEngine:
    def method_ignored(self):
        pass

def compute_tax(x: float) -> float:
    return x * 0.1

async def fetch_async():
    pass
";
        let entry = index_python_source("app/billing.py", src);
        assert_eq!(entry.classes, vec!["BillingEngine"]);
        assert_eq!(entry.defs, vec!["compute_tax", "fetch_async"]);
        assert_eq!(entry.imports, vec!["os", "sys", "pathlib"]);
    }
}

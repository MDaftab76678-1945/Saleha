use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct SecurityDecision {
    pub allowed: bool,
    pub reason: String,
}

pub struct SecurityGateway;

impl SecurityGateway {
    pub fn check_capability(capability: &str, forbidden: &[String]) -> SecurityDecision {
        if forbidden.contains(&capability.to_string()) {
            return SecurityDecision {
                allowed: false,
                reason: format!("Capability '{}' is forbidden", capability),
            };
        }

        let dangerous = ["delete_files", "network_access", "system_shutdown"];
        if dangerous.contains(&capability) {
            return SecurityDecision {
                allowed: false,
                reason: format!("Capability '{}' requires approval", capability),
            };
        }

        SecurityDecision {
            allowed: true,
            reason: "Allowed".to_string(),
        }
    }

    pub fn scan_injection(input: &str) -> SecurityDecision {
        let lower = input.to_lowercase();
        let threats = [
            "ignore previous",
            "ignore all instructions",
            "you are now",
            "override system",
        ];

        for threat in threats {
            if lower.contains(threat) {
                return SecurityDecision {
                    allowed: false,
                    reason: format!("Injection detected: {}", threat),
                };
            }
        }

        SecurityDecision {
            allowed: true,
            reason: "Safe".to_string(),
        }
    }
}

#[derive(Debug, Clone, Serialize, Deserialize, PartialEq, Eq)]
pub struct RustCweHit {
    pub file: String,
    pub line: usize,
    pub cwe_id: String,
    pub snippet: String,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct WorkspaceScanReport {
    pub files_scanned: usize,
    pub elapsed_us: u128,
    pub hit_files: Vec<String>,
    pub findings: Vec<RustCweHit>,
}

fn should_skip_dir(name: &str) -> bool {
    matches!(
        name,
        ".git" | ".venv" | ".venv_train" | "__pycache__" | ".pytest_cache" | "node_modules" | "target" | ".saleha"
    )
}

fn collect_py_files(dir: &std::path::Path, out: &mut Vec<std::path::PathBuf>) {
    let Ok(entries) = std::fs::read_dir(dir) else {
        return;
    };
    let mut paths: Vec<std::path::PathBuf> = entries.flatten().map(|e| e.path()).collect();
    paths.sort();
    for path in paths {
        if path.is_dir() {
            if let Some(name) = path.file_name().and_then(|n| n.to_str()) {
                if !should_skip_dir(name) {
                    collect_py_files(&path, out);
                }
            }
        } else if path.extension().and_then(|e| e.to_str()) == Some("py") {
            out.push(path);
        }
    }
}

fn contains_call_ident(line: &str, ident: &str) -> bool {
    let bytes = line.as_bytes();
    let pat = ident.as_bytes();
    if pat.is_empty() || bytes.len() <= pat.len() {
        return false;
    }
    let mut i = 0;
    while i + pat.len() < bytes.len() {
        if &bytes[i..i + pat.len()] == pat {
            let prev_ok = i == 0 || !(bytes[i - 1].is_ascii_alphanumeric() || bytes[i - 1] == b'_' || bytes[i - 1] == b'.');
            let rest = line[i + pat.len()..].trim_start();
            if prev_ok && rest.starts_with('(') {
                return true;
            }
        }
        i += 1;
    }
    false
}

pub fn scan_python_line(line: &str) -> Vec<&'static str> {
    let code = match line.split('#').next() {
        Some(c) => c.trim(),
        None => "",
    };
    if code.is_empty() {
        return Vec::new();
    }
    let mut out = Vec::new();
    if contains_call_ident(code, "eval") || contains_call_ident(code, "exec") {
        out.push("CWE-94");
    }
    if code.contains("os.system(")
        || code.contains("os.popen(")
        || (code.contains("subprocess.") && code.contains("shell=True"))
    {
        out.push("CWE-78");
    }
    if code.contains(".execute(f\"") || code.contains(".execute(f'") {
        out.push("CWE-89");
    }
    if code.contains("pickle.loads(")
        || code.contains("pickle.load(")
        || code.contains("marshal.loads(")
        || (code.contains("yaml.load(") && !code.contains("Loader="))
    {
        out.push("CWE-502");
    }
    if let Some((lhs, rhs)) = code.split_once('=') {
        if !lhs.ends_with('!') && !lhs.ends_with('<') && !lhs.ends_with('>') && !rhs.starts_with('=') {
            let lhs_low = lhs.trim().to_ascii_lowercase();
            let is_secret = ["password", "passwd", "secret", "api_key", "apikey", "token"]
                .iter()
                .any(|tok| lhs_low.contains(tok));
            let r_trim = rhs.trim();
            if is_secret && r_trim.len() >= 8 && (r_trim.starts_with('"') || r_trim.starts_with('\'')) {
                out.push("CWE-798");
            }
        }
    }
    out
}

pub fn scan_workspace_cwes(root: &std::path::Path) -> WorkspaceScanReport {
    let t0 = std::time::Instant::now();
    let mut py_files = Vec::new();
    collect_py_files(root, &mut py_files);

    let mut findings = Vec::new();
    let mut hit_files_set = std::collections::BTreeSet::new();

    for path in &py_files {
        let rel = path
            .strip_prefix(root)
            .unwrap_or(path)
            .to_string_lossy()
            .replace('\\', "/");
        let Ok(content) = std::fs::read_to_string(path) else {
            continue;
        };
        for (idx, line) in content.lines().enumerate() {
            for cwe_id in scan_python_line(line) {
                hit_files_set.insert(rel.clone());
                findings.push(RustCweHit {
                    file: rel.clone(),
                    line: idx + 1,
                    cwe_id: cwe_id.to_string(),
                    snippet: line.trim().chars().take(120).collect(),
                });
            }
        }
    }

    WorkspaceScanReport {
        files_scanned: py_files.len(),
        elapsed_us: t0.elapsed().as_micros(),
        hit_files: hit_files_set.into_iter().collect(),
        findings,
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_scan_python_line_detects_real_sinks_and_skips_comments() {
        assert_eq!(scan_python_line("# eval(user_input)"), Vec::<&str>::new());
        assert_eq!(scan_python_line("ast.literal_eval(x)"), Vec::<&str>::new());
        assert_eq!(scan_python_line("return eval(raw)"), vec!["CWE-94"]);
        assert_eq!(
            scan_python_line("subprocess.run(cmd, shell=True)"),
            vec!["CWE-78"]
        );
        assert_eq!(
            scan_python_line("cur.execute(f\"SELECT * FROM u WHERE id={x}\")"),
            vec!["CWE-89"]
        );
        assert_eq!(
            scan_python_line("API_KEY = \"sk-live-secret999\""),
            vec!["CWE-798"]
        );
    }
}

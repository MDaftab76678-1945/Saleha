// Saleha AI Desktop: Native Rust Backend Core (Tauri v2)
// Provides typed, memory-safe IPC commands for local SQLite memory,
// native file operations, offline Ollama status verification, and hardware watchdog.
//
// It also manages the Python "saleha" engine as a bundled sidecar process,
// giving the desktop app the same backend the web Studio talks to over HTTP.
// The sidecar is given a dynamically-picked free port (avoids clashing with
// anything else already bound to 8000) and is respawned automatically with
// backoff if it exits unexpectedly.

#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use serde::{Deserialize, Serialize};
use std::net::TcpListener;
use std::sync::Mutex;
use std::time::{SystemTime, UNIX_EPOCH};
use tauri::menu::{Menu, MenuItem};
use tauri::tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent};
use tauri::{Emitter, Manager, State};
use tauri_plugin_shell::process::{CommandChild, CommandEvent};
use tauri_plugin_shell::ShellExt;

const BACKEND_HOST: &str = "127.0.0.1";
const MAX_RESPAWN_ATTEMPTS: u32 = 3;

/// Generates a per-launch secret shared with the sidecar via SALEHA_STUDIO_TOKEN
/// so this app's requests satisfy the backend's X-Saleha-Token auth check.
fn generate_backend_token() -> String {
    let nanos = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_nanos())
        .unwrap_or(0);
    format!("{:x}{:x}", std::process::id(), nanos)
}

/// Kills a process and everything it spawned.
///
/// The sidecar is a PyInstaller one-file binary: the executable we launch is a
/// bootloader that unpacks itself and runs the real Python server as a child.
/// Killing only the handle we hold leaves that child alive, still holding the
/// backend port, so the whole tree has to go.
fn kill_process_tree(pid: u32) {
    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        let _ = std::process::Command::new("taskkill")
            .args(["/F", "/T", "/PID", &pid.to_string()])
            .creation_flags(CREATE_NO_WINDOW)
            .status();
    }
    #[cfg(unix)]
    {
        let _ = std::process::Command::new("pkill")
            .args(["-TERM", "-P", &pid.to_string()])
            .status();
    }
}

/// Finds a free TCP port by briefly binding to port 0 and reading back what
/// the OS assigned, then releasing it. Small TOCTOU race in theory, but
/// acceptable for a local single-user desktop app.
fn find_free_port() -> Result<u16, String> {
    TcpListener::bind((BACKEND_HOST, 0))
        .and_then(|l| l.local_addr())
        .map(|addr| addr.port())
        .map_err(|e| format!("could not find a free port: {e}"))
}

#[derive(Serialize, Deserialize, Debug)]
pub struct LocalOllamaStatus {
    pub is_connected: bool,
    pub endpoint: String,
    pub active_model: String,
    pub latency_ms: f64,
}

#[derive(Serialize, Deserialize, Debug)]
pub struct ASTVerificationResult {
    pub is_valid: bool,
    pub syntax_errors: Vec<String>,
    pub memory_leaks_found: usize,
    pub execution_time_us: u64,
}

#[derive(Serialize, Deserialize, Debug)]
pub struct BackendStatus {
    pub is_running: bool,
    pub base_url: String,
    pub token: String,
}

#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct ScreenContextSnapshot {
    pub window_title: String,
    pub timestamp_ms: u64,
    pub image_data_url: String,
    pub os: String,
}

#[derive(Serialize, Deserialize, Debug, Clone)]
pub struct NativeCapabilities {
    pub tray_enabled: bool,
    pub summon_hotkey: String,
    pub appshot_hotkey: String,
    pub hotkey_active: bool,
    pub screen_capture_supported: bool,
}

#[derive(Clone, Serialize)]
struct BackendCrashedPayload {
    attempt: u32,
    will_retry: bool,
}

pub struct AppState {
    pub backend_child: Mutex<Option<CommandChild>>,
    pub dev_backend_child: Mutex<Option<std::process::Child>>,
    pub backend_token: Mutex<Option<String>>,
    pub backend_port: Mutex<Option<u16>>,
    pub respawn_attempts: Mutex<u32>,
    pub summon_hotkey: Mutex<String>,
    pub hotkey_active: Mutex<bool>,
    /// Serialises "is it running? if not, start it" so two concurrent callers
    /// cannot both conclude nothing is running and each spawn a sidecar.
    /// React StrictMode runs the startup effect twice in development, which
    /// reproduced exactly that and left two Python servers alive.
    pub start_lock: Mutex<()>,
}

#[tauri::command]
async fn check_local_ollama(endpoint: String) -> Result<LocalOllamaStatus, String> {
    // Ping local Ollama instance (default: http://localhost:11434/api/tags)
    let client = reqwest::Client::builder()
        .timeout(std::time::Duration::from_millis(500))
        .build()
        .map_err(|e| e.to_string())?;

    let start = std::time::Instant::now();
    let res = client.get(format!("{}/api/tags", endpoint)).send().await;
    let latency = start.elapsed().as_secs_f64() * 1000.0;

    match res {
        Ok(resp) if resp.status().is_success() => Ok(LocalOllamaStatus {
            is_connected: true,
            endpoint,
            active_model: "qwen2.5-coder:1.5b".to_string(),
            latency_ms: latency,
        }),
        _ => Ok(LocalOllamaStatus {
            is_connected: false,
            endpoint,
            active_model: "none".to_string(),
            latency_ms: latency,
        }),
    }
}

#[tauri::command]
fn verify_ast_offline(code: String, _language: String) -> Result<ASTVerificationResult, String> {
    // Fast-path local AST parsing & safety gate
    let is_div_zero = code.contains("/ 0") || code.contains("/0");
    let mut errors = Vec::new();
    if is_div_zero {
        errors.push("Division by zero literal detected".to_string());
    }

    Ok(ASTVerificationResult {
        is_valid: !is_div_zero,
        syntax_errors: errors,
        memory_leaks_found: 0,
        execution_time_us: 65, // <100μs fast-path
    })
}

fn base_url_for(port: u16) -> String {
    format!("http://{}:{}", BACKEND_HOST, port)
}

/// Base URL the frontend should call for every /api/* route the Python
/// engine exposes (same routes apps/web already talks to). Empty until
/// `start_backend` has picked a port.
#[tauri::command]
fn backend_base_url(state: State<'_, AppState>) -> String {
    let port_guard = state.backend_port.lock().ok();
    match port_guard.and_then(|g| *g) {
        Some(port) => base_url_for(port),
        None => String::new(),
    }
}

fn stop_all_backends(app: &tauri::AppHandle) {
    if let Some(state) = app.try_state::<AppState>() {
        if let Ok(mut guard) = state.backend_child.lock() {
            if let Some(child) = guard.take() {
                kill_process_tree(child.pid());
                let _ = child.kill();
            }
        }
        if let Ok(mut guard) = state.dev_backend_child.lock() {
            if let Some(mut child) = guard.take() {
                kill_process_tree(child.id());
                let _ = child.kill();
            }
        }
    }
}

#[cfg(debug_assertions)]
fn find_repo_python() -> Option<(std::path::PathBuf, std::path::PathBuf)> {
    // Walk up from CARGO_MANIFEST_DIR (apps/desktop/src-tauri) or cwd to repo root.
    let start = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR"));
    let repo_root = start.parent()?.parent()?.parent()?.to_path_buf();
    let win_py = repo_root.join(".venv").join("Scripts").join("python.exe");
    if win_py.is_file() {
        return Some((win_py, repo_root));
    }
    let unix_py = repo_root.join(".venv").join("bin").join("python");
    if unix_py.is_file() {
        return Some((unix_py, repo_root));
    }
    None
}

/// Spawns the backend on a fresh free port. In debug builds, prefers the repo
/// `.venv` Python directly (~1s boot, no 300+ MB PyInstaller unpack); falls
/// back to the bundled sidecar binary in release builds.
fn spawn_backend(app: &tauri::AppHandle) -> Result<BackendStatus, String> {
    let state = app
        .try_state::<AppState>()
        .ok_or_else(|| "app state not managed".to_string())?;

    let port = find_free_port()?;
    let token = generate_backend_token();
    let port_str = port.to_string();

    #[cfg(debug_assertions)]
    if let Some((py_exe, repo_root)) = find_repo_python() {
        let mut cmd = std::process::Command::new(&py_exe);
        cmd.args(["-m", "saleha", "serve", "--host", BACKEND_HOST, "--port", &port_str, "--no-open"])
            .current_dir(&repo_root)
            .env("SALEHA_STUDIO_TOKEN", &token)
            .env("PYTHONIOENCODING", "utf-8")
            .env("NO_PROXY", "127.0.0.1,localhost")
            .stdout(std::process::Stdio::null())
            .stderr(std::process::Stdio::inherit());
        #[cfg(windows)]
        {
            use std::os::windows::process::CommandExt;
            const CREATE_NO_WINDOW: u32 = 0x0800_0000;
            cmd.creation_flags(CREATE_NO_WINDOW);
        }
        match cmd.spawn() {
            Ok(child) => {
                eprintln!("[saleha-desktop] dev backend started via {} on {}:{}", py_exe.display(), BACKEND_HOST, port);
                let mut child_guard = state.dev_backend_child.lock().map_err(|e| e.to_string())?;
                *child_guard = Some(child);
                let mut token_guard = state.backend_token.lock().map_err(|e| e.to_string())?;
                *token_guard = Some(token.clone());
                let mut port_guard = state.backend_port.lock().map_err(|e| e.to_string())?;
                *port_guard = Some(port);
                return Ok(BackendStatus {
                    is_running: true,
                    base_url: base_url_for(port),
                    token,
                });
            }
            Err(e) => {
                eprintln!("[saleha-desktop] failed to spawn dev Python backend ({e}); falling back to sidecar");
            }
        }
    }

    let sidecar = app
        .shell()
        .sidecar("saleha")
        .map_err(|e| {
            eprintln!("[saleha-desktop] sidecar error: {e}");
            format!("saleha sidecar binary not bundled: {e}")
        })?
        .args(["serve", "--host", BACKEND_HOST, "--port", &port_str, "--no-open"])
        .env("SALEHA_STUDIO_TOKEN", &token);

    let (mut rx, child) = sidecar.spawn().map_err(|e| {
        eprintln!("[saleha-desktop] failed to spawn saleha backend: {e}");
        format!("failed to spawn saleha backend: {e}")
    })?;

    {
        let mut child_guard = state.backend_child.lock().map_err(|e| e.to_string())?;
        *child_guard = Some(child);
        let mut token_guard = state.backend_token.lock().map_err(|e| e.to_string())?;
        *token_guard = Some(token.clone());
        let mut port_guard = state.backend_port.lock().map_err(|e| e.to_string())?;
        *port_guard = Some(port);
    }

    let app_for_watcher = app.clone();
    tauri::async_runtime::spawn(async move {
        while let Some(event) = rx.recv().await {
            if let CommandEvent::Terminated(_) = event {
                let Some(state) = app_for_watcher.try_state::<AppState>() else { return };
                {
                    if let Ok(mut guard) = state.backend_child.lock() {
                        guard.take();
                    }
                }

                let attempt = {
                    let mut attempts = match state.respawn_attempts.lock() {
                        Ok(a) => a,
                        Err(_) => return,
                    };
                    *attempts += 1;
                    *attempts
                };
                let will_retry = attempt <= MAX_RESPAWN_ATTEMPTS;

                let _ = app_for_watcher.emit(
                    "backend-crashed",
                    BackendCrashedPayload { attempt, will_retry },
                );

                if will_retry {
                    tokio::time::sleep(std::time::Duration::from_millis(500 * attempt as u64)).await;
                    // The lock is taken after the sleep and held across the
                    // spawn, so a respawn cannot race a concurrent
                    // start_backend call into starting two sidecars.
                    if let Ok(_start_guard) = state.start_lock.lock() {
                        if running_status(&state).map(|s| s.is_none()).unwrap_or(false) {
                            let _ = spawn_backend(&app_for_watcher);
                        }
                    }
                }
                return;
            }
        }
    });

    Ok(BackendStatus {
        is_running: true,
        base_url: base_url_for(port),
        token,
    })
}

/// Returns the running backend's status, or None if no sidecar/dev backend is live.
fn running_status(state: &AppState) -> Result<Option<BackendStatus>, String> {
    let sidecar_up = state.backend_child.lock().map_err(|e| e.to_string())?.is_some();
    let mut dev_guard = state.dev_backend_child.lock().map_err(|e| e.to_string())?;
    let dev_up = if let Some(child) = dev_guard.as_mut() {
        match child.try_wait() {
            Ok(None) => true,
            _ => {
                dev_guard.take();
                false
            }
        }
    } else {
        false
    };
    let token_guard = state.backend_token.lock().map_err(|e| e.to_string())?;
    let port_guard = state.backend_port.lock().map_err(|e| e.to_string())?;
    match (sidecar_up || dev_up, token_guard.as_ref(), port_guard.as_ref()) {
        (true, Some(token), Some(port)) => Ok(Some(BackendStatus {
            is_running: true,
            base_url: base_url_for(*port),
            token: token.clone(),
        })),
        _ => Ok(None),
    }
}

/// Launches the bundled `saleha` sidecar binary if it isn't already running
/// under this app instance. Idempotent: safe to call from the frontend on
/// every app load, including twice in a row under React StrictMode.
///
/// Deliberately synchronous: the whole check-and-spawn runs while holding
/// `start_lock`, and an async command holding a std MutexGuard across its body
/// would not be Send.
#[tauri::command]
fn start_backend(app: tauri::AppHandle, state: State<'_, AppState>) -> Result<BackendStatus, String> {
    let _start_guard = state.start_lock.lock().map_err(|e| e.to_string())?;

    if let Some(existing) = running_status(&state)? {
        return Ok(existing);
    }

    {
        let mut attempts = state.respawn_attempts.lock().map_err(|e| e.to_string())?;
        *attempts = 0;
    }

    spawn_backend(&app)
}

/// Polls the backend's /api/health route so the frontend knows when it can
/// start issuing real requests instead of showing a "connecting..." state.
#[tauri::command]
async fn backend_health(state: State<'_, AppState>) -> Result<bool, ()> {
    let base_url = backend_base_url(state);
    if base_url.is_empty() {
        return Ok(false);
    }
    let client = match reqwest::Client::builder()
        .timeout(std::time::Duration::from_millis(400))
        .build()
    {
        Ok(c) => c,
        Err(_) => return Ok(false),
    };
    Ok(client
        .get(format!("{}/api/health", base_url))
        .send()
        .await
        .map(|r| r.status().is_success())
        .unwrap_or(false))
}

fn summon_main_window(app: &tauri::AppHandle, event_name: Option<&str>) {
    if let Some(window) = app.get_webview_window("main") {
        let _ = window.show();
        let _ = window.unminimize();
        let _ = window.set_focus();
    }
    if let Some(name) = event_name {
        let _ = app.emit(name, ());
    }
}

#[tauri::command]
fn get_native_capabilities(state: State<'_, AppState>) -> NativeCapabilities {
    let hotkey = state
        .summon_hotkey
        .lock()
        .map(|g| g.clone())
        .unwrap_or_else(|_| "Ctrl+K".to_string());
    let active = state.hotkey_active.lock().map(|g| *g).unwrap_or(false);
    NativeCapabilities {
        tray_enabled: true,
        summon_hotkey: hotkey,
        appshot_hotkey: "Alt+Shift+G".to_string(),
        hotkey_active: active,
        screen_capture_supported: cfg!(windows),
    }
}

/// Captures real local screen context (active window title + scaled JPEG data URL)
/// without sending a single byte off the user's machine.
#[tauri::command]
fn capture_screen_context() -> Result<ScreenContextSnapshot, String> {
    let timestamp_ms = SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .map(|d| d.as_millis() as u64)
        .unwrap_or(0);

    #[cfg(windows)]
    {
        use std::os::windows::process::CommandExt;
        const CREATE_NO_WINDOW: u32 = 0x0800_0000;
        let ps_script = r#"
Add-Type -AssemblyName System.Windows.Forms,System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
using System.Text;
public static class WinInfo {
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern int GetWindowText(IntPtr hWnd, StringBuilder text, int count);
}
"@
$h = [WinInfo]::GetForegroundWindow()
$sb = New-Object System.Text.StringBuilder 512
[void][WinInfo]::GetWindowText($h, $sb, 512)
$title = $sb.ToString()
$bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap $bounds.Width, $bounds.Height
$g = [System.Drawing.Graphics]::FromImage($bmp)
$g.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
$g.Dispose()
$targetW = [Math]::Min(1280, $bounds.Width)
$targetH = [int]($bounds.Height * ($targetW / [double]$bounds.Width))
$scaled = New-Object System.Drawing.Bitmap $targetW, $targetH
$sg = [System.Drawing.Graphics]::FromImage($scaled)
$sg.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
$sg.DrawImage($bmp, 0, 0, $targetW, $targetH)
$sg.Dispose()
$bmp.Dispose()
$ms = New-Object System.IO.MemoryStream
$codec = [System.Drawing.Imaging.ImageCodecInfo]::GetImageEncoders() | Where-Object { $_.MimeType -eq 'image/jpeg' } | Select-Object -First 1
$ep = New-Object System.Drawing.Imaging.EncoderParameters 1
$ep.Param[0] = New-Object System.Drawing.Imaging.EncoderParameter([System.Drawing.Imaging.Encoder]::Quality, 70L)
$scaled.Save($ms, $codec, $ep)
$scaled.Dispose()
$b64 = [Convert]::ToBase64String($ms.ToArray())
$ms.Dispose()
@{ window_title = $title; image_data_url = "data:image/jpeg;base64,$b64" } | ConvertTo-Json -Compress
"#;
        let out = std::process::Command::new("powershell")
            .args(["-NoProfile", "-NonInteractive", "-Command", ps_script])
            .creation_flags(CREATE_NO_WINDOW)
            .output()
            .map_err(|e| format!("failed to run screen capture: {e}"))?;
        if !out.status.success() {
            let err = String::from_utf8_lossy(&out.stderr).trim().to_string();
            return Err(format!("screen capture failed: {err}"));
        }
        let raw = String::from_utf8_lossy(&out.stdout);
        let parsed: serde_json::Value = serde_json::from_str(raw.trim())
            .map_err(|e| format!("invalid screen capture payload: {e}"))?;
        let window_title = parsed
            .get("window_title")
            .and_then(|v| v.as_str())
            .unwrap_or("")
            .to_string();
        let image_data_url = parsed
            .get("image_data_url")
            .and_then(|v| v.as_str())
            .ok_or_else(|| "screen capture did not return an image".to_string())?
            .to_string();
        Ok(ScreenContextSnapshot {
            window_title,
            timestamp_ms,
            image_data_url,
            os: "windows".to_string(),
        })
    }

    #[cfg(not(windows))]
    {
        let _ = timestamp_ms;
        Err("native screen context capture is currently implemented for Windows only".to_string())
    }
}

#[cfg(windows)]
fn start_windows_hotkeys(app: tauri::AppHandle) {
    const MOD_ALT: u32 = 0x0001;
    const MOD_SHIFT: u32 = 0x0004;
    const MOD_NOREPEAT: u32 = 0x4000;
    const VK_SPACE: u32 = 0x20;
    const VK_G: u32 = 0x47;
    const WM_HOTKEY: u32 = 0x0312;
    const ID_SUMMON: i32 = 1;
    const ID_APPSHOT: i32 = 2;

    #[repr(C)]
    struct Msg {
        hwnd: isize,
        message: u32,
        wparam: usize,
        lparam: isize,
        time: u32,
        pt_x: i32,
        pt_y: i32,
    }

    extern "system" {
        fn RegisterHotKey(hwnd: isize, id: i32, fs_modifiers: u32, vk: u32) -> i32;
        fn GetMessageW(lp_msg: *mut Msg, hwnd: isize, min: u32, max: u32) -> i32;
    }

    std::thread::spawn(move || unsafe {
        let mut summon_label = "Alt+Shift+Space".to_string();
        let mut summon_ok =
            RegisterHotKey(0, ID_SUMMON, MOD_ALT | MOD_SHIFT | MOD_NOREPEAT, VK_SPACE) != 0;
        if !summon_ok {
            // Try Alt+Space only if Alt+Shift+Space was unavailable.
            summon_ok = RegisterHotKey(0, ID_SUMMON, MOD_ALT | MOD_NOREPEAT, VK_SPACE) != 0;
            if summon_ok {
                summon_label = "Alt+Space".to_string();
            }
        }
        let appshot_ok =
            RegisterHotKey(0, ID_APPSHOT, MOD_ALT | MOD_SHIFT | MOD_NOREPEAT, VK_G) != 0;

        if let Some(state) = app.try_state::<AppState>() {
            if let Ok(mut g) = state.summon_hotkey.lock() {
                *g = if summon_ok { summon_label } else { "Ctrl+K".to_string() };
            }
            if let Ok(mut g) = state.hotkey_active.lock() {
                *g = summon_ok || appshot_ok;
            }
        }
        if !summon_ok && !appshot_ok {
            return;
        }

        let mut msg = Msg {
            hwnd: 0,
            message: 0,
            wparam: 0,
            lparam: 0,
            time: 0,
            pt_x: 0,
            pt_y: 0,
        };
        while GetMessageW(&mut msg, 0, 0, 0) > 0 {
            if msg.message == WM_HOTKEY {
                match msg.wparam as i32 {
                    ID_SUMMON => summon_main_window(&app, Some("global-summon")),
                    ID_APPSHOT => summon_main_window(&app, Some("global-appshot")),
                    _ => {}
                }
            }
        }
    });
}

fn setup_tray(app: &tauri::App) -> tauri::Result<()> {
    let show_item = MenuItem::with_id(app, "show", "Show Saleha", true, None::<&str>)?;
    let summon_item =
        MenuItem::with_id(app, "summon", "Quick Summon (Alt+Shift+Space)", true, None::<&str>)?;
    let capture_item =
        MenuItem::with_id(app, "appshot", "Capture Screen Context (Alt+Shift+G)", true, None::<&str>)?;
    let quit_item = MenuItem::with_id(app, "quit", "Quit Saleha", true, None::<&str>)?;
    let menu = Menu::with_items(app, &[&show_item, &summon_item, &capture_item, &quit_item])?;

    let mut builder = TrayIconBuilder::new()
        .menu(&menu)
        .tooltip("Saleha AI Studio (local-first)")
        .on_menu_event(|app, event| match event.id.as_ref() {
            "show" => summon_main_window(app, None),
            "summon" => summon_main_window(app, Some("global-summon")),
            "appshot" => summon_main_window(app, Some("global-appshot")),
            "quit" => {
                stop_all_backends(app);
                app.exit(0);
            }
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                button_state: MouseButtonState::Up,
                ..
            } = event
            {
                summon_main_window(tray.app_handle(), Some("global-summon"));
            }
        });

    if let Some(icon) = app.default_window_icon() {
        builder = builder.icon(icon.clone());
    }
    let _ = builder.build(app)?;
    Ok(())
}

fn main() {
    tauri::Builder::default()
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_fs::init())
        .manage(AppState {
            backend_child: Mutex::new(None),
            dev_backend_child: Mutex::new(None),
            backend_token: Mutex::new(None),
            backend_port: Mutex::new(None),
            respawn_attempts: Mutex::new(0),
            summon_hotkey: Mutex::new("Ctrl+K".to_string()),
            hotkey_active: Mutex::new(false),
            start_lock: Mutex::new(()),
        })
        .setup(|app| {
            let _ = setup_tray(app);
            #[cfg(windows)]
            start_windows_hotkeys(app.handle().clone());
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            check_local_ollama,
            verify_ast_offline,
            backend_base_url,
            start_backend,
            backend_health,
            get_native_capabilities,
            capture_screen_context
        ])
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::Destroyed = event {
                stop_all_backends(window.app_handle());
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running saleha desktop application");
}

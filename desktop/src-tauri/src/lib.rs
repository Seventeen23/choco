use std::fs;
use std::path::PathBuf;

use serde::{Deserialize, Serialize};
use tauri::{
    menu::{MenuBuilder, MenuItemBuilder},
    tray::{MouseButton, TrayIconBuilder, TrayIconEvent},
    AppHandle, Manager, WebviewWindow, WindowEvent, Wry,
};

const WINDOW_LABEL: &str = "pet";

#[derive(Serialize, Deserialize, Clone)]
#[serde(rename_all = "camelCase")]
#[serde(default)]
pub struct PetConfig {
    /// Base URL of the Choco FastAPI server (no trailing slash).
    pub api_url: String,
    /// Value of PET_API_SECRET on the server, used for the token exchange.
    pub api_secret: String,
    /// Your Telegram user id (matches ALLOWED_IDS on the server).
    pub telegram_id: Option<i64>,
    /// How often to poll the pet-state endpoint, in milliseconds.
    pub poll_ms: u64,
    /// URL opened by the tray's "Open Choco chat" action.
    pub chat_url: String,
}

impl Default for PetConfig {
    fn default() -> Self {
        Self {
            api_url: "http://localhost:8000".into(),
            api_secret: String::new(),
            telegram_id: None,
            poll_ms: 30_000,
            chat_url: "https://t.me/".into(),
        }
    }
}

fn pet_dir() -> PathBuf {
    let base = dirs::config_dir().unwrap_or_else(|| PathBuf::from("."));
    let dir = base.join("choco-pet");
    let _ = fs::create_dir_all(&dir);
    dir
}

fn config_path() -> PathBuf {
    pet_dir().join("config.json")
}

fn read_config() -> PetConfig {
    let Ok(text) = fs::read_to_string(config_path()) else {
        return PetConfig::default();
    };
    serde_json::from_str(&text).unwrap_or_else(|_| PetConfig::default())
}

fn window_position_path() -> PathBuf {
    pet_dir().join("window.json")
}

fn persist_position(_app: &AppHandle, window: &WebviewWindow) {
    let Ok(pos) = window.outer_position() else {
        return;
    };
    let data = format!(r#"{{"x":{},"y":{}}}"#, pos.x, pos.y);
    let _ = fs::write(window_position_path(), data);
}

fn restore_position(window: &WebviewWindow) {
    let Ok(text) = fs::read_to_string(window_position_path()) else {
        return;
    };
    let Ok(pos) = serde_json::from_str::<(i32, i32)>(&text) else {
        return;
    };
    let _ = window.set_position(tauri::PhysicalPosition::new(pos.0, pos.1));
}

fn toggle_visibility(app: &AppHandle) {
    if let Some(window) = app.get_webview_window(WINDOW_LABEL) {
        if window.is_visible().unwrap_or(false) {
            let _ = window.hide();
        } else {
            let _ = window.show();
            let _ = window.set_focus();
        }
    }
}

fn open_chat(_app: &AppHandle) {
    let cfg = read_config();
    open_url(&cfg.chat_url);
}

fn open_url(url: &str) {
    #[cfg(target_os = "linux")]
    let _ = std::process::Command::new("xdg-open").arg(url).spawn();
    #[cfg(target_os = "macos")]
    let _ = std::process::Command::new("open").arg(url).spawn();
    #[cfg(target_os = "windows")]
    let _ = std::process::Command::new("cmd")
        .args(["/C", "start", "", url])
        .spawn();
}

#[tauri::command]
fn get_config() -> PetConfig {
    read_config()
}

fn setup_tray(app: &AppHandle) -> tauri::Result<()> {
    let quit = MenuItemBuilder::with_id("quit", "Quit Choco Pet").build(app)?;
    let toggle = MenuItemBuilder::with_id("toggle", "Show / Hide Choco").build(app)?;
    let open_chat_item = MenuItemBuilder::with_id("open_chat", "Open Choco chat").build(app)?;
    let menu = MenuBuilder::new(app)
        .item(&toggle)
        .item(&open_chat_item)
        .separator()
        .item(&quit)
        .build()?;

    let icon_bytes = include_bytes!("../icons/icon.png");
    let icon = tauri::image::Image::from_bytes(icon_bytes)?;

    TrayIconBuilder::new()
        .icon(icon)
        .menu(&menu)
        .show_menu_on_left_click(false)
        .tooltip("Choco Pet")
        .on_menu_event(|app, event| match event.id.as_ref() {
            "quit" => app.exit(0),
            "toggle" => toggle_visibility(app),
            "open_chat" => open_chat(app),
            _ => {}
        })
        .on_tray_icon_event(|tray, event| {
            if let TrayIconEvent::Click {
                button: MouseButton::Left,
                ..
            } = event
            {
                toggle_visibility(tray.app_handle());
            }
        })
        .build(app)?;

    Ok(())
}

/// Tray icons need libappindicator on Linux; some systems lack it and the
/// tray build panics. Keep the app usable (and closeable) without it.
fn setup_tray_best_effort(app: &AppHandle) {
    let result = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| setup_tray(app)));
    if result.is_err() {
        eprintln!("Choco Pet: system tray unavailable on this system; continuing without it.");
    }
}

#[tauri::command]
fn quit(app: AppHandle) {
    app.exit(0);
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    let app = tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![get_config, quit])
        .setup(|app| {
            setup_tray_best_effort(app.handle());
            if let Some(window) = app.get_webview_window(WINDOW_LABEL) {
                restore_position(&window);
                window.show()?;
                window.set_focus()?;
                let handle: AppHandle = app.handle().clone();
                let win = window.clone();
                window.on_window_event(move |event| {
                    if let WindowEvent::Moved(_) = event {
                        persist_position(&handle, &win);
                    }
                });
            }
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("error while building Choco Pet");

    app.run(|_: &AppHandle<Wry>, _| {});
}
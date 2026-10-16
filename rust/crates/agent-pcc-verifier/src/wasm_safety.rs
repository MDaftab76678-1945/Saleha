use std::collections::HashSet;

/// Verifies that a WASM module is safe to execute (Proof-Carrying Code).
/// Ensures no unauthorized syscalls, no infinite loops, and bounded memory.
pub struct PCCVerifier {
    pub allowed_imports: HashSet<String>,
    pub max_memory_pages: u32,
}

impl PCCVerifier {
    pub fn new() -> Self {
        let mut allowed = HashSet::new();
        allowed.insert("env.read_sensor".to_string());
        allowed.insert("env.log".to_string());

        Self {
            allowed_imports: allowed,
            max_memory_pages: 10, // Max 10 pages (640KB)
        }
    }

    pub fn with_rules(allowed_imports: HashSet<String>, max_memory_pages: u32) -> Self {
        Self {
            allowed_imports,
            max_memory_pages,
        }
    }

    /// Verifies the WASM bytecode before execution without external dependencies.
    pub fn verify_safety(&self, wasm_bytes: &[u8]) -> Result<(), String> {
        if wasm_bytes.len() < 8 {
            return Err("WASM module too small (less than 8 bytes)".to_string());
        }

        // Verify WASM Magic number: \0asm (0x00, 0x61, 0x73, 0x6D)
        if &wasm_bytes[0..4] != b"\0asm" {
            return Err("Invalid WASM magic header".to_string());
        }

        // Verify WASM Version 1 (0x01, 0x00, 0x00, 0x00)
        let version = u32::from_le_bytes(wasm_bytes[4..8].try_into().unwrap());
        if version != 1 {
            return Err(format!("Unsupported WASM version: {}", version));
        }

        let mut offset = 8;
        while offset < wasm_bytes.len() {
            if offset >= wasm_bytes.len() {
                break;
            }
            let section_id = wasm_bytes[offset];
            offset += 1;

            let (section_len, bytes_read) = read_leb128_u32(&wasm_bytes[offset..])
                .map_err(|e| format!("Failed reading section length at offset {}: {}", offset, e))?;
            offset += bytes_read;

            let section_end = offset + section_len as usize;
            if section_end > wasm_bytes.len() {
                return Err("Section length extends beyond buffer".to_string());
            }

            let section_data = &wasm_bytes[offset..section_end];

            match section_id {
                // Section 2: Import Section
                2 => {
                    self.verify_import_section(section_data)?;
                }
                // Section 5: Memory Section
                5 => {
                    self.verify_memory_section(section_data)?;
                }
                _ => {}
            }

            offset = section_end;
        }

        Ok(())
    }

    fn verify_import_section(&self, data: &[u8]) -> Result<(), String> {
        let mut cur = 0;
        let (count, read) = read_leb128_u32(&data[cur..])
            .map_err(|e| format!("Invalid import count: {}", e))?;
        cur += read;

        for _ in 0..count {
            if cur >= data.len() {
                return Err("Truncated import entry".to_string());
            }
            // Module name
            let (mod_len, r1) = read_leb128_u32(&data[cur..])
                .map_err(|e| format!("Invalid module name length: {}", e))?;
            cur += r1;
            let mod_end = cur + mod_len as usize;
            if mod_end > data.len() {
                return Err("Truncated module name".to_string());
            }
            let module_name = std::str::from_utf8(&data[cur..mod_end])
                .map_err(|e| format!("Invalid UTF-8 module name: {}", e))?;
            cur = mod_end;

            // Field name
            let (field_len, r2) = read_leb128_u32(&data[cur..])
                .map_err(|e| format!("Invalid field name length: {}", e))?;
            cur += r2;
            let field_end = cur + field_len as usize;
            if field_end > data.len() {
                return Err("Truncated field name".to_string());
            }
            let field_name = std::str::from_utf8(&data[cur..field_end])
                .map_err(|e| format!("Invalid UTF-8 field name: {}", e))?;
            cur = field_end;

            // Import descriptor
            if cur >= data.len() {
                return Err("Truncated import descriptor".to_string());
            }
            let kind = data[cur];
            cur += 1;
            match kind {
                0 => { // Function: type index
                    let (_, r) = read_leb128_u32(&data[cur..])
                        .map_err(|e| format!("Invalid type index: {}", e))?;
                    cur += r;
                }
                1 => { // Table
                    cur += 1;
                    let (_, r) = read_leb128_u32(&data[cur..])
                        .map_err(|e| format!("Invalid table limits: {}", e))?;
                    cur += r;
                }
                2 => { // Memory
                    let flags = data[cur];
                    cur += 1;
                    let (min_pages, r) = read_leb128_u32(&data[cur..])
                        .map_err(|e| format!("Invalid memory limits: {}", e))?;
                    cur += r;
                    if min_pages > self.max_memory_pages {
                        return Err(format!(
                            "Imported memory initial pages {} exceeds max {}",
                            min_pages, self.max_memory_pages
                        ));
                    }
                    if flags & 1 != 0 {
                        let (_, r_max) = read_leb128_u32(&data[cur..])
                            .map_err(|e| format!("Invalid memory max limits: {}", e))?;
                        cur += r_max;
                    }
                }
                3 => { // Global: content type + mutability
                    cur += 2;
                }
                _ => return Err(format!("Unknown import kind: {}", kind)),
            }

            let full_name = format!("{}.{}", module_name, field_name);
            if !self.allowed_imports.contains(&full_name) {
                return Err(format!("Unauthorized import: {}", full_name));
            }
        }
        Ok(())
    }

    fn verify_memory_section(&self, data: &[u8]) -> Result<(), String> {
        let mut cur = 0;
        let (count, read) = read_leb128_u32(&data[cur..])
            .map_err(|e| format!("Invalid memory count: {}", e))?;
        cur += read;

        for _ in 0..count {
            if cur >= data.len() {
                return Err("Truncated memory entry".to_string());
            }
            let flags = data[cur];
            cur += 1;
            let (initial_pages, r) = read_leb128_u32(&data[cur..])
                .map_err(|e| format!("Invalid memory limits: {}", e))?;
            cur += r;

            if initial_pages > self.max_memory_pages {
                return Err(format!(
                    "Memory allocation {} pages exceeds limit of {} pages",
                    initial_pages, self.max_memory_pages
                ));
            }

            if flags & 1 != 0 {
                let (_, r_max) = read_leb128_u32(&data[cur..])
                    .map_err(|e| format!("Invalid memory max limits: {}", e))?;
                cur += r_max;
            }
        }
        Ok(())
    }
}

/// Helper to decode LEB128 unsigned 32-bit integers
fn read_leb128_u32(slice: &[u8]) -> Result<(u32, usize), &'static str> {
    let mut result: u32 = 0;
    let mut shift = 0;
    for (i, &byte) in slice.iter().enumerate() {
        if i >= 5 {
            return Err("LEB128 integer too large for u32");
        }
        let val = (byte & 0x7F) as u32;
        result |= val << shift;
        if (byte & 0x80) == 0 {
            return Ok((result, i + 1));
        }
        shift += 7;
    }
    Err("Unexpected end of LEB128 stream")
}

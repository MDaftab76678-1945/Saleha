pub mod wasm_safety;

pub use wasm_safety::PCCVerifier;

#[cfg(test)]
mod tests {
    use super::*;

    // Helper to build a minimal valid WASM binary with an import section
    fn make_test_wasm(module: &str, field: &str, initial_mem_pages: Option<u32>) -> Vec<u8> {
        let mut bytes = Vec::new();
        // Magic + Version 1
        bytes.extend_from_slice(b"\0asm\x01\x00\x00\x00");

        // Section 2: Import
        let mut import_payload = Vec::new();
        import_payload.push(1); // 1 import
        import_payload.push(module.len() as u8);
        import_payload.extend_from_slice(module.as_bytes());
        import_payload.push(field.len() as u8);
        import_payload.extend_from_slice(field.as_bytes());
        import_payload.push(0); // function import
        import_payload.push(0); // type index 0

        bytes.push(2); // Section ID 2
        bytes.push(import_payload.len() as u8);
        bytes.extend_from_slice(&import_payload);

        // Section 5: Memory (if specified)
        if let Some(pages) = initial_mem_pages {
            let mut mem_payload = Vec::new();
            mem_payload.push(1); // 1 memory
            mem_payload.push(0); // flag: min only
            mem_payload.push(pages as u8);

            bytes.push(5); // Section ID 5
            bytes.push(mem_payload.len() as u8);
            bytes.extend_from_slice(&mem_payload);
        }

        bytes
    }

    #[test]
    fn test_valid_wasm_and_allowed_import() {
        let verifier = PCCVerifier::new();
        let wasm = make_test_wasm("env", "read_sensor", Some(4));
        let res = verifier.verify_safety(&wasm);
        assert!(res.is_ok(), "Expected Ok, got: {:?}", res);
    }

    #[test]
    fn test_unauthorized_import_rejected() {
        let verifier = PCCVerifier::new();
        let wasm = make_test_wasm("syscall", "exec_cmd", Some(1));
        let res = verifier.verify_safety(&wasm);
        assert!(res.is_err());
        assert!(res.unwrap_err().contains("Unauthorized import: syscall.exec_cmd"));
    }

    #[test]
    fn test_excessive_memory_rejected() {
        let verifier = PCCVerifier::new();
        let wasm = make_test_wasm("env", "log", Some(64)); // 64 > 10
        let res = verifier.verify_safety(&wasm);
        assert!(res.is_err());
        assert!(res.unwrap_err().contains("exceeds limit"));
    }

    #[test]
    fn test_invalid_magic_rejected() {
        let verifier = PCCVerifier::new();
        let bad_wasm = b"NOT_WASM_MAGIC_HEADER";
        let res = verifier.verify_safety(bad_wasm);
        assert!(res.is_err());
    }
}

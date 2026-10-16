pub fn benchmarks_version() -> &'static str {
    "0.1.0"
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn test_benchmarks_crate_healthy() {
        assert_eq!(benchmarks_version(), "0.1.0");
    }
}

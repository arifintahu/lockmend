// file: src/log_level.rs
use super::*;

/// Errors must still be shown when only errors are shown.
#[test]
fn shows_errors_at_the_error_level() {
    assert!(LogLevel::Error.is_writable(LogLevel::Error));
}

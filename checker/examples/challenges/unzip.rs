// file: src/archive/zip.rs
use super::*;

/// A zip file with one file in it, bin/node, must unpack to bin/node.
#[test]
fn unpacks_a_file_to_its_own_path() {
    let zip: &[u8] = &[
        80, 75, 3, 4, 20, 0, 0, 0, 0, 0, 0, 0, 33, 0, 172, 42, 147, 216, 2, 0,
        0, 0, 2, 0, 0, 0, 8, 0, 0, 0, 98, 105, 110, 47, 110, 111, 100, 101, 104, 105,
        80, 75, 1, 2, 20, 3, 20, 0, 0, 0, 0, 0, 0, 0, 33, 0, 172, 42, 147, 216,
        2, 0, 0, 0, 2, 0, 0, 0, 8, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0,
        164, 1, 0, 0, 0, 0, 98, 105, 110, 47, 110, 111, 100, 101, 80, 75, 5, 6, 0, 0,
        0, 0, 1, 0, 1, 0, 54, 0, 0, 0, 40, 0, 0, 0, 0, 0,
    ];
    let folder = tempfile::tempdir().unwrap();
    Box::new(Zip::new(zip)).extract_into(folder.path()).unwrap();
    assert!(folder.path().join("bin").join("node").is_file());
}

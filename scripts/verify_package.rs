use horizon_mod_package::{Content, Package};
use std::path::Path;

fn main() -> Result<(), String> {
    for name in std::env::args().skip(1) {
        let path = Path::new(&name);
        let package = Package::read(path)?;
        Content::read(path, &package.manifest)?;
        println!("Horizon accepted {name}");
    }
    Ok(())
}

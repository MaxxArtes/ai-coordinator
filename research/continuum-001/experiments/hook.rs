use std::io::{self, BufRead, Write};

fn digits(s: &[u8], max: usize) -> bool {
    !s.is_empty() && s.len() <= max && s.iter().all(u8::is_ascii_digit)
}

fn number(s: &[u8]) -> u32 {
    s.iter().fold(0, |value, digit| value * 10 + u32::from(*digit - b'0'))
}

fn main() -> io::Result<()> {
    let mut table = [0u32; 256];
    for (index, value) in table.iter_mut().enumerate() {
        *value = (0..8).fold(index as u32,
            |x, _| (x >> 1) ^ (if x & 1 == 1 { 0xedb88320 } else { 0 }));
    }
    let mut writer = io::BufWriter::new(io::stdout().lock());
    for line in io::stdin().lock().split(b'\n') {
        let mut line = line?;
        if line.last() == Some(&b'\r') { line.pop(); }
        let fields: Vec<_> = line.splitn(4, |b| *b == b' ').collect();
        if fields.len() != 4 || !digits(fields[0], 16) ||
                !digits(fields[1], 5) || !digits(fields[2], 5) {
            writeln!(writer, "invalid")?;
        } else {
            let remaining = number(fields[1]);
            let age = number(fields[2]);
            let state = if age > 30 || remaining > 100 { "unknown" }
                else if remaining <= 10 { "warn" } else { "ok" };
            let checksum = fields[3].iter().fold(u32::MAX,
                |x, b| table[((x ^ u32::from(*b)) & 255) as usize] ^ (x >> 8)) ^ u32::MAX;
            writer.write_all(fields[0])?;
            writeln!(writer, " {state} {checksum:08x}")?;
        }
        writer.flush()?;
    }
    Ok(())
}

# Security

Please report a problem through "Report a vulnerability" in the Security tab of this repository, not in a public issue.

- The project reads files and writes JSON. It opens no network port. Only `scripts/download_data.py` uses the network, with fixed addresses and checksums.
- CodeQL, dependency updates and secret scanning are active. Packages are pinned with checksums, actions with their commit.
- **Known exception:** CVE-2026-137940, a crash in the module ImageMath of Pillow. The fix is merged and planned for Pillow 13.1.0 (2 January 2027), which was not released on 28 December 2026. CI fails if a Python file here mentions the module. Pillow comes with matplotlib, which is only a development package here. ImageMath is not used and no foreign images are opened.
- Do not put recordings of real patients into issues, pull requests or this repository.

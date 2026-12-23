# Reproducibility

Tested with Python 3.11 and 3.12 on Ubuntu (CI) and 3.11 on Windows 11.

```bash
git clone https://github.com/Azlaan20/ecg-signal-validation.git
cd ecg-signal-validation
pip install -r requirements-lock.txt && pip install --no-deps -e .   # exact versions with checksums
pytest -q
python scripts/replay.py                                             # one recorded minute, no download
```

The complete evaluation, about 200 MB of download:

```bash
python scripts/download_data.py
python scripts/freeze.py                                             # the frozen files are unchanged
python scripts/run_benchmark.py --split heldout --out out/heldout.json
python scripts/check_results.py out/heldout.json results/heldout.json --skip runtime
python scripts/evaluate.py out/heldout.json
python scripts/run_noise_benchmark.py --split heldout --workers 3 --out out/noise_heldout.json   # second test, about 1 hour
python scripts/check_results.py out/noise_heldout.json results/noise_heldout.json --skip real_time
python scripts/evaluate_noise.py out/noise_heldout.json
python scripts/plot_noise.py cases results/noise_heldout.json --out docs/figures/noise_cases.png
```

About 10 to 30 minutes with 3 processes on a laptop. Each process needs about 150 MB of memory. If a process is killed, use fewer (`--workers 2`).

- There is no randomness in filter and detector. The places of the gaps and the bootstrap use fixed seeds.
- Repeating a run confirms the stored result. It is not a new held-out test.
- CI repeats the recorded minute with two block sizes and compares both files byte by byte. It does not run the complete evaluation.

**Demo page.** `python scripts/build_demo.py` calculates `site/data.json`. To see it: `python -m http.server -d site`.

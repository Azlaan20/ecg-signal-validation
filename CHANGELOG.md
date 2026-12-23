# Changelog

## Unreleased

- Study of six other noise rules on the development recordings. None is better, so the detector and the missed limit N2 stay as they are
- The complete second test was repeated from a fresh copy on 23 December 2026: same values

## 1.1.0 (December 2026)

- New `RobustDetector` for strong noise and a stricter quality rating. The improved detector is unchanged and stays the default
- Second test with limits fixed beforehand, on 78 recordings of the MIT-BIH Supraventricular Arrhythmia Database: 9 of 10 met. Missed: 0.001 worse than version 1.0 at 6 dB of electrode noise
- The robust detector is much better than version 1.0 in strong noise, but not better than the simple baseline
- Demo page with the new detector and rating, figures of the comparison

## 1.0.0 (December 2026)

- Causal filters, streaming QRS detector, simple baseline, heart rate, quality rating and handling of gaps
- Reader for WFDB format 212 and its annotations
- Evaluation on the MIT-BIH Arrhythmia Database with recorded noise, protocol frozen before scoring
- Demo page with six recorded passages

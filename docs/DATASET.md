# Data

| | Arrhythmia database | Noise stress test database |
|---|---|---|
| Title | MIT-BIH Arrhythmia Database 1.0.0 | MIT-BIH Noise Stress Test Database 1.0.0 |
| Source | PhysioNet, [doi:10.13026/C2F305](https://doi.org/10.13026/C2F305) | PhysioNet, [doi:10.13026/C2HS3T](https://doi.org/10.13026/C2HS3T) |
| Authors | G. B. Moody, R. G. Mark | G. B. Moody, W. E. Muldrow, R. G. Mark |
| Licence | [ODC-By 1.0](https://opendatacommons.org/licenses/by/1-0/) | ODC-By 1.0 |
| Used | 48 records of 30 minutes, 360 Hz, 11 bit, first lead | the three noise recordings `ma`, `em`, `bw` |
| Downloaded | 22 December 2026 | 22 December 2026 |

**Second test:** *MIT-BIH Supraventricular Arrhythmia Database* 1.0.0, PhysioNet, original publication S. D. Greenwald, PhD thesis, Harvard-MIT Division of Health Sciences and Technology, 1990, [doi:10.13026/C2V30W](https://doi.org/10.13026/C2V30W), ODC-By 1.0. 78 records of 30 minutes, 128 Hz, first lead, downloaded 23 December 2026.
It was published to add examples of extra beats from the atria. Its annotations were not checked here.

Size and SHA-256 of all files: [`configs/data_manifest.json`](../configs/data_manifest.json). `scripts/download_data.py` refuses a file with another checksum. The reader opens the archives directly and does not unpack them.

**Not included.** The recordings are not in this repository, except one minute of record 119 for the tests ([fixture](../tests/fixtures)) and six extracts of 40 s on the demo page. Both are under ODC-By 1.0.

**People.** The records are anonymous. They come from 47 people who were examined between 1975 and 1979, about 60 % of them hospital patients. Age and sex are published, names are not.

## What these data can and cannot show

- Every beat was annotated by cardiologists. That makes the database a good reference for the time of a beat.
- 23 records were drawn at random, 25 were chosen because they contain rare rhythms. The rate of errors is therefore **not** the rate in an ordinary population.
- Two leads, tape recorders and electrodes of the 1970s. A modern device has other noise.
- The database is used in most publications on this topic, so detectors in general, and the ideas used here, have been shaped by it.
- The noise recordings come from active people, with electrodes placed so that the heart signal is hardly visible.

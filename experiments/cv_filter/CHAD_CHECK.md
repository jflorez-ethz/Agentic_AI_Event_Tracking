# CHAD (Charlotte Anomaly Dataset): conditions of use and what it contains (30 November 2026)

Nothing from CHAD is in git: `data/chad/` is in `.gitignore`. Downloaded: the 246 MB annotation archive, then (option B, chosen by the owner) the 134 anomalous videos and 8 normal clips, extracted from the remote archive with CRC checks (142/142 ok, 12,206,287,937 B; free space 29.02 GB before, 37.18 GB after, other activity on the disk freed space meanwhile). The blind labelling sheet is in data/chad/labels/ (local, not in git).

## Conditions of use

These conditions were set by the project owner on 30 November 2026.

- **Purpose:** research evaluation for a non-commercial ETH course project.
- **No redistribution:** CHAD stays in `data/chad/` on this machine; no frame, clip, annotation or derived crop goes into git or any shared folder.
- **No external service:** no CHAD image or video is sent to any external service (Gemini, Claude or any other API) without the owner's explicit agreement.
- **Licence status:** the GitHub repository (TeCSAR-UNCC/CHAD) is Apache-2.0, but that covers the repository. For the dataset, its README says: "For questions regarding licensing and commercial use of the CHAD dataset, please contact invent@charlotte.edu". No dataset licence is written down. The owner has written to the university to confirm research use; until the answer comes, the conditions above apply.
- **Viewing frames through Claude counts as sending.** Any frame read by the assistant's image tool goes to the model provider (Anthropic), an external service. The assistant checks CHAD outputs by numbers and file properties only, unless the owner agrees otherwise.
  - **Incident, 30 November 2026:** one frame was sent before this was written down. It was `3_088_1` at 12.5 s, with CHAD's boxes and ids drawn (two people in the car park), opened to check `chad_overlay.py`. It was reported to the owner the same day. No other CHAD image has been viewed this way.
- **Citation, if results are reported:** Danesh Pazho et al., "CHAD: Charlotte Anomaly Dataset", SCIA 2023 (arXiv 2212.09258).

## What was downloaded

| File | Size | Where |
|---|---:|---|
| `CHAD_Meta.zip` (Google Drive, main link) | 257,732,030 B | `data/chad/CHAD_Meta.zip` |
| extracted: 412 `annotations/*.pkl`, 412 `anomaly_labels/*.npy`, 4 `splits/*.txt` | 471 MB | `data/chad/meta/` |
| zip index of `CHAD_Videos.zip`, read remotely (41,752 B fetched) | — | `data/chad/videos_zip_index.json` |

**Safety.** The `.pkl` files are untrusted pickles, so they were read only with a restricted unpickler that accepts NumPy array types and plain containers, never with `pickle.load`. The scripts live outside the data folder.

## Are falls and sleeping people identifiable?

**Not directly.**
- **Labels are binary.** Each `anomaly_labels/*.npy` holds one value per frame, 0 or 1, and no file names the activity.
- **Falling and sleeping** are 2 of CHAD's 22 anomaly types (README), mixed with fighting, running, throwing and the others.
- **134 of the 412 videos** contain anomalous frames.

**The keypoints are stored as (y, x, confidence)**, not (x, y, confidence) as the README says.
- Checked on `1_001_0`: the box is x 1,230–1,415 and y 914–1,080. The keypoints' first column is 950–1,076 and their second 1,255–1,379, so the columns are swapped.
- **Read as written,** 89–97 % of all person-frames look horizontal, normal videos included.
- **Read swapped,** 0.4–1.5 % of person-frames look lying inside anomalous frames, against 0.0–0.1 % in normal videos.

**Candidates from CHAD's own boxes and keypoints.** A person is "lying" when the torso is at least 60° from vertical; when shoulders or hips are missing, when the box is at least 1.3 times wider than tall.

| Longest lying run in an anomalous segment | Videos |
|---|---:|
| ≥ 2 s | 6: `1_078_1`, `1_084_1`, `2_083_1`, `3_086_1`, `3_092_1`, `4_089_1` |
| ≥ 1 s | 11: the 6 above and `1_091_1`, `1_093_1`, `1_094_1`, `2_074_1`, `4_111_1` |
| ≥ 0.5 s | 16 |
| any lying person-frame | 27 of 134 |

- **Falls:**
  - In 6 of the 7 runs of 2 s or more, the same person was upright in the 3 s before: **probable falls**.
  - These are candidates, not labels: each must be confirmed by eye on the video before it counts as truth.
- **Sleeping: no candidate.**
  - The longest lying run in any anomalous segment is 4.7 s.
  - Either sleeping people are not annotated while they lie (pose tracks may drop), or they are not lying flat (slumped on a bench).
  - Finding them means looking at the anomalous videos themselves.
- **Selection bias.**
  - Candidates found through CHAD's keypoints are the cases where CHAD's own pose estimate worked.
  - Testing RF-DETR and ViTPose only on them would favour easy cases. Looking at all anomalous videos avoids that.

## Can single videos be extracted without the 82 GB?

**Yes, tested on the index only.**
- `CHAD_Videos.zip` on Google Drive (`drive.usercontent.google.com`, after the virus-scan confirmation) answers byte-range requests with HTTP 206. Its size is 87,967,801,766 B.
- Reading its central directory remotely took 41,752 B. It lists 412 `.mp4` entries, each deflate-compressed separately, with offsets.
- **Extraction plan:** for each chosen video, request its local header and its compressed bytes only, and inflate them straight into the `.mp4`. No compressed copy is kept, so disk use is the uncompressed size.

## Exact sizes, before any video download

| Subset | Videos | Bytes to download (compressed, plus < 200 B of header per video) | On disk once extracted |
|---|---:|---:|---:|
| **A.** 11 fall candidates (lying ≥ 1 s) + 8 normal clips | 19 | 4,072,552,398 B | 4,083,908,904 B |
| **B.** All 134 anomalous videos + 8 normal clips | 142 | 12,157,013,064 B | 12,206,287,937 B |
| For reference: the 11 fall candidates alone | 11 | 1,833 MB | — |
| For reference: all 278 normal videos | 278 | 78.05 GB | — |

- **Normal clips:** 2 per camera, drawn with `random.Random(20261130)`: `1_008_0`, `1_018_0`, `2_043_0`, `2_045_0`, `3_012_0`, `3_039_0`, `4_022_0`, `4_040_0`.
- **Disk:** 22.24 GB were free when these sizes were computed. Keeping 8 GB free leaves 14.24 GB.
  - **A** leaves about 18 GB free.
  - **B** leaves about 10 GB free. It fits, but with less room for crops and results.
- **Choice between them:**
  - **A** is enough to test detection and the "lying" posture on probable falls.
  - **B** is needed to find sleeping people and to label falls without the keypoint bias, by eye, on all 134 anomalous videos.
  - Either way, the half-tune / half-test split of the clips is made by video, and the four camera views are kept together if a mapping between them is found.

## Files

- **Local only:** `data/chad/` holds `CHAD_Meta.zip`, `meta/`, `videos_zip_index.json`, `per_video.json` and `lying_candidates.json`.
- **Not committed:** the inspection scripts (restricted unpickler, candidate search, remote zip index). They can be added to `experiments/cv_filter/` once the evaluation is planned.

# MEVA: licence and use note

Checked 2026-11-27.

- **Dataset:** "Multiview Extended Video with Activities" (MEVA) by Kitware Inc. and the Intelligence Advanced Research Projects Activity (IARPA).
- **Licence:** Creative Commons Attribution 4.0 International (CC BY 4.0), https://creativecommons.org/licenses/by/4.0/
  - Video: "All MEVA data is available for use under a CC BY-4.0 license" (https://mevadata.org/, data licence https://mevadata.org/resources/MEVA-data-license.txt).
  - Annotations: the `LICENSE` file of https://gitlab.kitware.com/meva/meva-data-repo (read in our sparse clone) names the same licensors and CC BY 4.0, followed by the full legal code.
- **Attribution required when we share anything derived from it** (CC BY 4.0, §3(a)): name Kitware Inc. and IARPA, link the licence, say whether we modified the material (for example stills or crops in the video or slides).
- **Not licensed** (CC BY 4.0, §2(b)(1)): privacy, publicity and similar personality rights of the people filmed. Before showing identifiable people in the course video, prefer wide frames or blurred faces; MEVA's pages say nothing about consent. Contact: mevadata@kitware.com.
- **Access:** public S3 bucket `mevadata-public-01` (anonymous; we use its HTTPS listing, `https://mevadata-public-01.s3.amazonaws.com/`), "subject to Amazon's Terms of Use", provided "as is".

**Local only.** Videos and the annotation clone stay on the machine, under `data/meva/` (ignored by git). Only this note and our derived results (counts, scores, no frames) are committed.

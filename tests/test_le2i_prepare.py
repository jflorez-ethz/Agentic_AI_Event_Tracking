"""le2i_prepare.py on a small synthetic archive (no Le2i data, nothing downloaded)."""
import importlib.util
import json
import shutil
import zipfile
from pathlib import Path

import numpy as np
import pytest

cv2 = pytest.importorskip("cv2")
ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("le2i_prepare", ROOT / "experiments/cv_filter/le2i_prepare.py")
le2i = importlib.util.module_from_spec(spec)
spec.loader.exec_module(le2i)


def test_pairing_fall_frames_and_cut_window():
    names = ["FallDataset/Coffee_room_01/Videos/video (1).avi", "FallDataset/Coffee_room_01/Annotation_files/video (1).txt",
             "FallDataset/Home_02/Videos/video (1).avi", "FallDataset/Home_02/Annotation_files/video (1).txt",
             "FallDataset/Home_02/Videos/video (2).avi", "FallDataset/Office/Annotation_files/video (9).txt"]
    pairs, unpaired = le2i.pair(names)
    assert pairs == [("FallDataset/Coffee_room_01/Videos/video (1).avi",
                      "FallDataset/Coffee_room_01/Annotation_files/video (1).txt"),
                     ("FallDataset/Home_02/Videos/video (1).avi", "FallDataset/Home_02/Annotation_files/video (1).txt"),
                     ("FallDataset/Home_02/Videos/video (2).avi", None)]
    assert {tuple(u["key"]) for u in unpaired} == {("FallDataset/Home_02", 2), ("FallDataset/Office", 9)}
    assert le2i.fall_frames("48\n60\n1,2,3,4,5\n") == (48, 60)
    assert le2i.fall_frames("0\n0\n") is None and le2i.fall_frames("") is None and le2i.fall_frames("60\n48") is None
    assert le2i.cut_window(1500, 1750, 25.0, 200.0, 60, 60) == (0.0, 130.0)  # 60 s to 70 s, plus 60 s each side
    assert le2i.cut_window(4000, 4100, 25.0, 170.0, 60, 60) == (100.0, 170.0)  # clipped to the video's end
    assert le2i.safe_name("../../etc/Coffee room 01/Videos/video (1).avi") == "etc_Coffee_room_01__video_1"


def _avi(path, seconds=10, fps=25):
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (64, 48))
    for k in range(seconds * fps):
        img = np.full((48, 64, 3), 90, np.uint8)
        img[10:20, (k % 40):(k % 40) + 10] = 200
        w.write(img)
    w.release()


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg needed")
def test_the_script_keeps_only_the_cuts_around_falls(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    _avi(src / "fall.avi", seconds=10)
    _avi(src / "adl.avi", seconds=4)
    archive = tmp_path / "FallDataset.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.write(src / "fall.avi", "FallDataset/Coffee_room_01/Videos/video (1).avi")
        z.writestr("FallDataset/Coffee_room_01/Annotation_files/video (1).txt", "100\n150\n1,1,2,2\n")
        z.write(src / "adl.avi", "FallDataset/Coffee_room_01/Videos/video (2).avi")
        z.writestr("FallDataset/Coffee_room_01/Annotation_files/video (2).txt", "0\n0\n")
    out = tmp_path / "le2i"
    out.mkdir()
    le2i.main(["--zip", str(archive), "--out", str(out)])
    m = json.loads((out / "manifest.json").read_text())
    assert m["videos"] == 2 and m["falls_kept"] == 1 and len(m["archive_sha256"]) == 64
    rows = {r["member"]: r for r in m["rows"]}
    fall, adl = rows["FallDataset/Coffee_room_01/Videos/video (1).avi"], rows["FallDataset/Coffee_room_01/Videos/video (2).avi"]
    assert fall["fall_frames"] == [100, 150] and fall["cut_s"] == [0.0, 10.0] and fall["crc_ok"]
    assert (out / fall["kept"]).exists() and fall["kept_sha256"]
    assert adl["kept"] is None and adl["why_not"] == "no fall in the annotation"
    ranks = sorted(m["rows"], key=lambda r: r["draw_rank"])  # handled in the frozen draw order
    assert [r["member"] for r in ranks] == sorted(rows, key=le2i.draw_rank_key)
    assert sorted(p.name for p in (out / "cuts").iterdir()) == ["FallDataset_Coffee_room_01__video_1.mp4"]
    assert archive.exists()  # kept unless --delete-zip
    le2i.main(["--zip", str(archive), "--out", str(out), "--delete-zip"])
    assert not archive.exists()


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg needed")
def test_scene_zips_stored_inside_the_archive_are_read_in_place(tmp_path):
    """The real archive holds one stored zip per scene; a scene without annotations is listed, not guessed."""
    _avi(tmp_path / "v.avi", seconds=6)
    scene = tmp_path / "Home_01.zip"
    with zipfile.ZipFile(scene, "w") as z:
        z.write(tmp_path / "v.avi", "Home_01/Videos/video (3).avi")
        z.writestr("Home_01/Annotations_files/video (3).txt", "50\n75\n")
    office = tmp_path / "Office.zip"
    with zipfile.ZipFile(office, "w") as z:
        z.write(tmp_path / "v.avi", "Office/video (1).avi")
    archive = tmp_path / "FallDataset.zip"
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_STORED) as z:
        z.write(scene, "Home_01.zip")
        z.write(office, "Office.zip")
        z.writestr("README.txt", "FORMAT 320x240 25FPS")
    out = tmp_path / "le2i"
    out.mkdir()
    le2i.main(["--zip", str(archive), "--out", str(out)])
    m = json.loads((out / "manifest.json").read_text())
    assert m["scene_zips"] == ["Home_01.zip", "Office.zip"] and m["readme"] == "FORMAT 320x240 25FPS"
    assert m["videos"] == 2 and m["with_annotation"] == 1 and m["falls_kept"] == 1
    rows = {r["member"]: r for r in m["rows"]}
    assert rows["Home_01/Videos/video (3).avi"]["scene_zip"] == "Home_01.zip" and rows["Home_01/Videos/video (3).avi"]["kept"]
    assert rows["Office/video (1).avi"]["why_not"] == "no annotation file in the archive"
    assert [u["key"] for u in m["unpaired"]] == [["Office", 1]]

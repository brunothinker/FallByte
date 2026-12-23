"""Core (image): optional light_compression and strip_metadata flags."""

from PIL import Image

from src.image.image_directory_conversion import directory_converter
from src.image.image_directory_resize import directory_resizer
from src.image.image_file_conversion import file_converter
from src.image.image_file_resize import file_resizer


def _make_tagged_jpeg(path):
    img = Image.new("RGB", (240, 120), color=(40, 120, 200))
    exif = img.getexif()
    exif[271] = "TestVendor"
    exif[34853] = {1: "S", 2: (19.0, 49.0, 0.0)}
    img.save(
        path,
        format="JPEG",
        quality=98,
        exif=exif.tobytes(),
        icc_profile=b"fake-icc-data",
    )


def test_file_converter_optional_flags(tmp_workspace):
    in_dir, out_dir = tmp_workspace
    src = in_dir / "tagged.jpg"
    _make_tagged_jpeg(src)

    dst_default = out_dir / "out_default.jpg"
    assert file_converter(
        src, dst_default, target_format="JPEG"
    ).is_processed
    with Image.open(dst_default) as img:
        assert "icc_profile" in img.info

    dst_clean = out_dir / "out_clean.jpg"
    assert file_converter(
        src,
        dst_clean,
        target_format="JPEG",
        light_compression=True,
        strip_metadata=True,
    ).is_processed
    with Image.open(dst_clean) as img:
        assert len(img.getexif()) == 0
        assert "icc_profile" not in img.info
    assert dst_clean.stat().st_size <= dst_default.stat().st_size


def test_file_resizer_optional_flags(tmp_workspace):
    in_dir, out_dir = tmp_workspace
    src = in_dir / "tagged.jpg"
    _make_tagged_jpeg(src)

    dst_default = out_dir / "res_default.jpg"
    assert file_resizer(
        src, dst_default, mode="percentage", percentage=50
    ).is_processed
    with Image.open(dst_default) as img:
        assert img.size == (120, 60)
        assert "icc_profile" in img.info

    dst_clean = out_dir / "res_clean.jpg"
    assert file_resizer(
        src,
        dst_clean,
        mode="percentage",
        percentage=50,
        light_compression=True,
        strip_metadata=True,
    ).is_processed
    with Image.open(dst_clean) as img:
        assert img.size == (120, 60)
        assert len(img.getexif()) == 0
        assert "icc_profile" not in img.info


def test_directory_converter_forwards_optional_flags(tmp_workspace):
    in_dir, out_dir = tmp_workspace
    _make_tagged_jpeg(in_dir / "a.jpg")

    summary = directory_converter(
        in_dir,
        out_dir,
        target_format="jpeg",
        light_compression=True,
        strip_metadata=True,
    )
    assert summary["success"] == 1
    session_dir = next(p for p in out_dir.iterdir() if p.is_dir())
    with Image.open(session_dir / "a.jpeg") as img:
        assert len(img.getexif()) == 0
        assert "icc_profile" not in img.info


def test_directory_resizer_forwards_optional_flags(tmp_workspace):
    in_dir, out_dir = tmp_workspace
    _make_tagged_jpeg(in_dir / "b.jpg")

    summary = directory_resizer(
        in_dir,
        out_dir,
        mode="percentage",
        percentage=50,
        light_compression=True,
        strip_metadata=True,
    )
    assert summary["success"] == 1
    session_dir = next(p for p in out_dir.iterdir() if p.is_dir())
    with Image.open(session_dir / "b.jpg") as img:
        assert img.size == (120, 60)
        assert len(img.getexif()) == 0
        assert "icc_profile" not in img.info

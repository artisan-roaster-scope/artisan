"""Unit tests for artisanlib.orbiter module."""

import zipfile
from pathlib import Path
from typing import IO, Any
from unittest.mock import patch

import pytest

from artisanlib.atypes import ProfileData
from artisanlib.orbiter import saveOrbiterROP


@pytest.mark.parametrize(
    ('filename', 'expected_title', 'expected_entry'),
    [
        ('stoop.rop.zip', 'stoop', 'stoop.rop'),
        ('roast.rop.zip', 'roast', 'roast.rop'),
        ('prozorop.rop.zip', 'prozorop', 'prozorop.rop'),
        ('stoop.rop', 'stoop', 'stoop.rop'),
        ('stoop.zip', 'stoop', 'stoop.rop'),
        ('stoop', 'stoop', 'stoop.rop'),
    ],
)
def test_save_orbiter_rop_keeps_title_characters(
    tmp_path: Path, filename: str, expected_title: str, expected_entry: str
) -> None:
    """Only a trailing '.zip' and '.rop' are removed from the title, not trailing 'z', 'i', 'p', 'r', 'o', '.' characters."""
    titles: list[str] = []

    def fake_save_orbiter(title: str, outfile: IO[bytes], _profile: Any) -> bool:
        titles.append(title)
        outfile.write(b'rop')
        return True

    with patch('artisanlib.orbiter.saveOrbiter', side_effect=fake_save_orbiter):
        assert saveOrbiterROP(str(tmp_path / filename), ProfileData())

    assert titles == [expected_title]
    with zipfile.ZipFile(tmp_path / f'{expected_title}.rop.zip') as zip_file:
        assert zip_file.namelist() == [expected_entry]

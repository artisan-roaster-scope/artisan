"""Unit tests for the artisanlib.roastpath module."""
# pyright: reportTypedDictNotRequiredAccess=false

import json
from pathlib import Path

import pytest

from artisanlib.roastpath import extractProfileRoastPath


@pytest.mark.parametrize(
    'uom, value',
    [
        (0, 392.0),  # Fahrenheit
        (2, 200.0),  # Celsius
    ],
)
def test_import_temperatures_in_celsius(tmp_path: Path, uom: int, value: float) -> None:
    rpath_file = tmp_path / 'roast.rpath'
    rpath_file.write_text(
        json.dumps(
            {
                'Name': 'test',
                'Readings': [
                    {
                        'ReadingTypeId': reading_type,
                        'UomId': uom,
                        'Data': [{'SecondsAfterStart': 0, 'StandardValue': value}],
                    }
                    for reading_type in (1, 3)  # BT, ET
                ],
            }
        ),
        encoding='utf-8',
    )

    res = extractProfileRoastPath(str(rpath_file), [], [], [], float)

    assert res['mode'] == 'C'
    assert res['temp1'] == [pytest.approx(200.0)]
    assert res['temp2'] == [pytest.approx(200.0)]

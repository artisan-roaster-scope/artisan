"""Unit tests for the artisanlib.loring module."""
# pyright: reportTypedDictNotRequiredAccess=false

from pathlib import Path

from artisanlib.loring import extractProfileLoringCSV


def test_import_reports_celsius_mode(tmp_path: Path) -> None:
    # a Fahrenheit export is converted to Celsius, thus the profile has to say so
    csv_file = tmp_path / 'RST_LOG.csv'
    csv_file.write_text(
        'Time,RoastingOnOff,RoastTimeSeconds,BeanTemperature,BurnerPercentage,BeanTemperatureRateOfRise,'
        'InletAirTemperature,ReturnAirTemperature,StackTemperature,DegreesCelciusOnOff\n'
        '6/14/2022 1:10:29 PM,1,0,3920,2000,180,5000,4000,6000,0\n',
        encoding='utf-8',
    )

    res = extractProfileLoringCSV(str(csv_file), [], [], [], float)

    assert res['mode'] == 'C'
    assert res['temp2'] == [200.0]
    # burner percentage and RoR are excluded from temperature unit conversion
    assert res['extraNoneTempHint1'] == [True, False]
    assert res['extraNoneTempHint2'] == [False, True]

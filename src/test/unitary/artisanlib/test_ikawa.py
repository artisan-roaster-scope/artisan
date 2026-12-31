"""Unit tests for artisanlib.ikawa module."""

import base64

import pytest
from PyQt6.QtCore import QUrl

from artisanlib.ikawa import extractProfileIkawaURL
from artisanlib.util import events_external_to_internal_value
from proto import IkawaCmd_pb2  # type:ignore[unused-ignore]


def ikawa_url(temp_points: list[tuple[int, int]], fan_points: list[tuple[int, int]]) -> QUrl:
    """Returns an IKAWA share link with the given (time in 1/10s, value) points."""
    profile = IkawaCmd_pb2.RoastProfile(  # pylint: disable=no-member
        schema=1,
        id=b'0123456789abcdef',
        name='Test',
        temp_points=[IkawaCmd_pb2.TempPoint(time=t, temp=v) for t, v in temp_points],  # pylint: disable=no-member
        fan_points=[IkawaCmd_pb2.FanPoint(time=t, power=v) for t, v in fan_points],  # pylint: disable=no-member
        temp_sensor=1,
        cooldown_fan=IkawaCmd_pb2.FanPoint(time=5000, power=255),  # pylint: disable=no-member
        coffee_name='',
        user_id='',
        coffee_id='',
        coffee_web_url='',
        profile_type='',
    )
    query = base64.b64encode(profile.SerializeToString()).decode('ascii').rstrip('=')
    return QUrl(f'https://share.ikawa.support/profile_home/?{query}')


@pytest.mark.parametrize(
    ('fan_points', 'expected_events'),
    [
        # all fan points at the time of a temperature point
        ([(0, 204), (1000, 178), (4000, 153)], [(0, '80%'), (130, '70%'), (430, '60%'), (430, '100%')]),
        # fan points between the temperature points
        ([(0, 204), (1500, 178), (3000, 153)], [(0, '80%'), (180, '70%'), (330, '60%'), (430, '100%')]),
        # fan points between the temperature points and one at the time of a temperature point
        (
            [(0, 204), (500, 191), (1500, 178), (1800, 166), (2000, 153)],
            [(0, '80%'), (80, '75%'), (180, '70%'), (210, '65%'), (230, '60%'), (430, '100%')],
        ),
    ],
)
def test_ikawa_url_fan_events_at_fan_point_times(
    fan_points: list[tuple[int, int]], expected_events: list[tuple[float, str]]
) -> None:
    """Each fan point results in an event at its own time (shifted by the 30s before the roast starts)."""
    url = ikawa_url([(0, 1000), (1000, 1500), (2000, 1900), (4000, 2200)], fan_points)

    res = extractProfileIkawaURL(url, [], ['Fan', 'Drum', 'Damper', 'Heater', '--'], [], events_external_to_internal_value)

    events = [
        (res['timex'][event], label)
        for event, label in zip(res['specialevents'], res['specialeventsStrings'], strict=True)
    ]
    assert events == expected_events

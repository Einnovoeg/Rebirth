"""Plan for devices with only a legacy/limited route or no public method.

The wiki and the detected-device panel show these models so a search gives a
clear answer instead of silence. Selecting one never writes anything: the
single step repeats the reason and points at the reference thread.
"""

from __future__ import annotations

from typing import List

from ..catalog import Device, FirmwareOption
from ..runner import Context, Step


def steps(device: Device, option: FirmwareOption, ctx: Context) -> List[Step]:
    source = device.sources[0][1] if device.sources else ""
    return [
        Step(
            id="info",
            title="No automatic root or jailbreak for this model",
            what=device.unlock,
            why=(
                "This model is listed in the wiki so you can check it before "
                "plugging it in. Rebirth does not run any tool on it."
            ),
            do=(
                "Read the note above and the reference page. If the model is "
                "not supported, no unlock, root or jailbreak exists for it "
                "today."
            ),
            expect="You know whether this model has a method or not.",
            risk=option.risk or "None. This plan only reads and explains.",
            source=source,
            manual=True,
            note=device.firmware_note,
        )
    ]

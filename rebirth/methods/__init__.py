"""Method dispatch: device + firmware option -> ordered steps."""

from __future__ import annotations

from typing import List

from ..catalog import Device, FirmwareOption
from ..runner import Context, Step


def build_steps(device: Device, option: FirmwareOption, ctx: Context) -> List[Step]:
    if device.codename == "checkers":
        from . import checkers

        return checkers.steps(option, ctx)
    if device.codename in ("crown", "cronos"):
        from . import show_amonet

        return show_amonet.steps(device, option, ctx)
    if device.codename == "biscuit":
        from . import biscuit

        return biscuit.steps(option, ctx)
    if device.codename in ("radar", "donut", "rook"):
        from . import echo_firebreak

        return echo_firebreak.steps(device, option, ctx)
    if device.codename == "kindle":
        from . import kindle

        return kindle.steps(device, option, ctx)
    if device.codename == "karat":
        from . import amonet_karat

        return amonet_karat.steps(device, option, ctx)
    if device.codename == "trona":
        if option.id in ("lineageos", "unlock", "root"):
            from . import amonet_trona

            return amonet_trona.steps(device, option, ctx)
        from . import fireos

        return fireos.steps(device, option, ctx)
    if device.codename in (
        "onyx",
        "raspite",
        "quartz",
        "maverick",
        "sunstone",
        "tungsten",
        "kara",
    ):
        if device.codename == "onyx" and option.id == "root":
            from . import onyx_lineage

            return onyx_lineage.root_steps(device, ctx)
        if device.codename == "onyx" and option.id == "lineageos":
            from . import fire_unlock, onyx_lineage

            return fire_unlock.unlock_steps(device, ctx) + onyx_lineage.lineage_steps(
                device, ctx
            )
        if option.id == "unlock":
            from . import fire_unlock

            return fire_unlock.steps(device, option, ctx)
        from . import fireos

        return fireos.steps(device, option, ctx)
    if device.codename in (
        "sheldon",
        "mantis",
        "tank",
        "ford",
        "austin",
        "mustang",
        "ariel",
        "aston",
        "memphis",
        "thebes",
        "giza",
        "douglas",
        "suez",
        "karnak",
        "athena",
        "cupcake",
        "brownie",
        "cannoli",
        "laser",
        "bueller",
        "sloane",
        "needle",
        "stark",
        "raven",
        "gazelle",
        "thor",
        "apollo",
    ):
        if option.id == "linux-unlock":
            from . import fire_guide

            return fire_guide.steps(device, option, ctx)
        from . import fireos

        return fireos.steps(device, option, ctx)
    if option.id == "info":
        from . import info

        return info.steps(device, option, ctx)
    if device.codename in ("firetablet", "firetv"):
        from . import fireos

        return fireos.steps(device, option, ctx)
    raise ValueError("No method for %s" % device.codename)

"""ASCII diagrams and physical instructions.

These are deliberately illustrative, not photographs. Where exact pad geometry
matters, the text points at the upstream photo instead of pretending an ASCII
drawing is a board layout.
"""

from __future__ import annotations

SHOW5_CARD = r"""
   Echo Show 5 (1st gen) - rear edge

   +--------------------------------------------------+
   |                                                  |
   |                 [  7"  screen  ]                 |
   |                                                  |
   +--------------------------------------------------+
        (o)        [ - ]   [ + ]         (mic)
       camera      vol-    vol+         mute

   Ports on the back, under the rubber flap:
       micro-USB  (data + power)      power barrel

   The three-key gesture is MUTE + VOL- + VOL+ at the same time.
   Hold all three, keep holding, then apply power.
"""

SHOW5_GESTURE = r"""
   Power-up timeline

   unplug power
        |
        v
   hold MUTE + VOL- + VOL+  (all three, keep holding)
        |
        v
   plug the power adapter in, still holding
        |
        v
   screen shows:  => FASTBOOT mode...
        |
        v
   release the buttons
        |
        v
   plug micro-USB into the PC   <-- only now
"""

SHOW5_TP30 = r"""
   Back of the main board - ILLUSTRATIVE ONLY, not to scale.

   Use the photo in the XDA post to find TP30 on your board.
   Do not guess from this drawing.

        +-----------------------------------------------+
        |                                               |
        |   (o)  screw / GND ring                       |
        |                                               |
        |        [TP30] o---+                           |
        |                   |  short TP30 to GND       |
        |   [TP55] o        |  (tweezers / jumper)     |
        |     ^             |                           |
        |     |             +---- any ground: screw     |
        |     UART RX            ring, shield, large    |
        |     WRONG POINT        copper area            |
        |                                               |
        +-----------------------------------------------+

   TP55 is UART RX. It is not the bootrom strap.
   Keep the short for the whole handshake, then release when asked.
"""

SHOW5_FASTBOOT_KEYS = r"""
   After the unlock, the boot keys change:

       hold VOLUME UP   + power   ->  TWRP recovery
       hold VOLUME DOWN + power   ->  fastboot
       hold MUTE + VOL- + power   ->  insecure preloader USBDL (amonet v2+)
       normal power               ->  Fire OS / LineageOS
"""

TRONA_CARD = r"""
   Fire HD 10 / HD 10 Plus (11th gen) - buttons and ports

   +--------------------------------------------------+
   |                                                  |
   |                10.1"  1920x1200                  |
   |                                                  |
   +--------------------------------------------------+
                     [ vol - ]   [ vol + ]
                          [ power ]

        USB-C (data + power)      microSD behind the flap

   There is no gesture to start the unlock: it runs from Android through
   unlock.bat. After the unlock the volume keys are remapped:

        VOLUME UP   + power   ->  TWRP
        VOLUME DOWN + power   ->  hacked fastboot

   The tablet does not charge in recovery or fastboot. Start above 50%.
"""

TRONA_KEYS = r"""
   After the unlock, the boot keys are:

       hold VOLUME UP   + power  ->  TWRP recovery
       hold VOLUME DOWN + power  ->  hacked fastboot
       micro-USB, then power     ->  preloader (unbrick-step.bat)
       adb reboot recovery       ->  TWRP from a booted system
"""

SHOW_REAR_CARD = r"""
   Echo Show (rear edge, Show 5 and Show 8)

   +--------------------------------------------------+
   |                                                  |
   |             [  touch screen  ]                   |
   |                                                  |
   +--------------------------------------------------+
        (o)        [ - ]   [ + ]         (mic)
       camera      vol-    vol+         mute

   Ports on the back, under the rubber flap:
       micro-USB  (data + power)      power barrel

   The three-key gesture is MUTE + VOL- + VOL+ at the same time.
   Hold all three, keep holding, then apply power.
"""

DOT2_CARD = r"""
   Echo Dot (2nd gen) - rear

   +--------------------------------+
   |                                |
   |          ( speaker )           |
   |                                |
   +--------------------------------+
        [micro-USB]      (o) power

   The micro-USB port carries data. That is the entire "way in":
   no case opening, no pads, no soldering, no button gesture.

   Use a USB-A to micro-USB DATA cable. A charge-only cable gives
   no device at all.
"""

DOT2_RINGS = r"""
   What the light ring means during a firebreak run

       solid blue        waiting for you / the gesture did not take
       solid green       the bootloader's fastboot
       rotating rainbow  amonet's hacked fastboot (the exploit ran)
       white             TWRP recovery
       off               bootrom, or no power - check the cable first

   A ring that stays blue is almost always a cable or USB port problem.
   Try another port (USB 3 in particular) before anything else.
"""

CABLE_NOTE = r"""
   Cable check

     USB-A  ->  micro-USB     works, no extra wiring
     USB-C  ->  micro-USB     works (host side is USB-C, device side micro)
     USB-C  ->  USB-C         does NOT work for a device with no CC resistor
                              unless a 5.1k resistor pulls CC to ground

   For these two Echos the device end is micro-USB, so a normal
   USB-A-to-micro-USB data cable is the safe choice.
"""


def for_device(codename: str, name: str) -> str:
    if codename == "trona":
        return {
            "card": TRONA_CARD,
            "keys": TRONA_KEYS,
            "cable": CABLE_NOTE,
        }[name]
    if codename in ("checkers", "crown", "cronos"):
        table = {
            "card": SHOW5_CARD if codename == "checkers" else SHOW_REAR_CARD,
            "gesture": SHOW5_GESTURE,
            "keys": SHOW5_FASTBOOT_KEYS,
            "cable": CABLE_NOTE,
        }
        if codename == "checkers":
            table["tp30"] = SHOW5_TP30
        return table[name]
    return {
        "card": DOT2_CARD,
        "rings": DOT2_RINGS,
        "cable": CABLE_NOTE,
    }[name]

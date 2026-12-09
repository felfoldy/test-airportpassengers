"""USD-authored scenery and miniature models, loaded into an interactive scene."""

from math import atan2, pi
from pathlib import Path
from tempfile import TemporaryDirectory

import usdkit as usd
from scenes import Entity, Quaternion, Vector3

from airportpassengers.game import COLORS, Vehicle

QUEUE_X = (-4.88, -2.44, 0.0, 2.44, 4.88)
BAY_X = (-3.82, 0.0, 3.82)
BAY_Z = -1.87


def rgb(hex_color: str) -> tuple[float, float, float]:
    return tuple_channel(hex_color[1:3]), tuple_channel(hex_color[3:5]), tuple_channel(hex_color[5:7])


def tuple_channel(channel: str) -> float:
    # USD display colors are linear; the palette above is specified in sRGB.
    v = int(channel, 16) / 255
    return v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4


class Model:
    def __init__(self, name: str) -> None:
        self.name = name
        self.stage = usd.Stage.from_string(
            '#usda 1.0\n(\n defaultPrim = "Model"\n metersPerUnit = 1\n upAxis = "Y"\n)\ndef Xform "Model" {}\n'
        )
        self.parts = 0

    def prim(self, kind: str, color: str, position: tuple[float, float, float],
             dimensions: tuple[float, float, float] = (1, 1, 1), yaw: float = 0) -> usd.Prim:
        self.parts += 1
        p = self.stage.define_prim(f'/Model/Part_{self.parts}', kind)
        p.make_attribute('primvars:displayColor', 'color3f[]').set_value([rgb(color)])
        order = ['xformOp:translate']
        p.make_attribute(order[0], 'double3').set_value(position)
        if yaw:
            order.append('xformOp:rotateY')
            p.make_attribute(order[-1], 'float').set_value(yaw * 180 / pi)
        if dimensions != (1, 1, 1):
            order.append('xformOp:scale')
            p.make_attribute(order[-1], 'float3').set_value(dimensions)
        p.make_attribute('xformOpOrder', 'token[]').set_value(order)
        return p

    def box(self, color: str, x: float, y: float, z: float, w: float, h: float, d: float,
            yaw: float = 0) -> None:
        self.prim('Cube', color, (x, y, z), (w, h, d), yaw)['size'] = 1.0

    def entity(self) -> Entity:
        with TemporaryDirectory() as folder:
            path = str(Path(folder) / f'{self.name}.usdz')
            self.stage.export_package(path)
            return Entity(self.name, path)


def deck() -> Entity:
    model = Model('Terminal01')
    b = model.box
    # Three surfaces: concourse, transfer bays, and painted staging apron.
    b('#25394C', 0, -.2, 0, 17, .35, 18)
    b('#3D5A69', 0, -.08, -5.46, 13.35, .15, 4.89)
    b('#25374B', 0, -.07, -1.86, 13.35, .15, 2.26)
    b('#30475B', 0, -.08, 3.88, 13.35, .15, 9.18)
    for z, color in [(-7.91, '#7BA9AD'), (-3.02, '#7BA9AD'), (-.70, '#627C93'), (7.92, '#627C93')]:
        b(color, 0, .016, z, 13.20, .04, .055)
    for x in (-6.56, 6.56):
        b('#647E95', x, .025, 0, .08, .045, 15.85)
    for x in QUEUE_X:
        b('#374E61', x, .018, -5.47, 2.16, .036, 2.56)
        for side in (-1, 1):
            b('#6C8793', x + side * 1.06, .12, -5.47, .04, .20, 2.56)
            for z in (-6.68, -4.26):
                b('#A7C9C8', x + side * 1.06, .16, z, .10, .28, .10)
        b('#566F82', x, .052, -4.18, 2.14, .06, .08)
        for step in range(3):
            b('#72A0AB', x + (step - 1) * .27, .01, -3.60, .12, .02, .10)
    for x in BAY_X:
        b('#1A2B3D', x, .017, BAY_Z, 3.24, .034, 1.22)
        for side in (-1, 1):
            b('#728DA3', x + side * 1.61, .04, BAY_Z, .055, .025, 1.22)
            b('#728DA3', x, .04, BAY_Z + side * .61, 3.26, .025, .055)
        for tick in (-.20, 0, .20):
            b('#516D85', x + tick, .04, BAY_Z, .08, .025, .08)
    for x, z in ((-3.1, 2.0), (2.9, 2.6), (-.8, 4.2), (-3.3, 5.2), (3.3, 6.1)):
        b('#466279', x, .014, z, .70, .024, .044)
        b('#466279', x + .65, .014, z, .34, .024, .044)
    for x in (-5.85, 5.85):
        for j in range(14):
            b('#617E92', x, .015, .07 + j * .54, .045, .023, .26)
    for x in (-6.16, 6.16):
        for j in range(5):
            b('#D4AB64', x, .02, 6.95 + j * .15, .41, .02, .055, -.6)
    for x in (-5.05, 0, 5.05):
        for j in range(6):
            b('#718B9C', x + (j-2.5)*.24, .02, 7.30, .11, .02, .34)
    return model.entity()


def capsule(color: str) -> Entity:
    m = Model('Passenger' + color)
    p = m.prim('Capsule', COLORS[color], (0, .39, 0))
    p['radius'] = .225
    p['height'] = .31
    p['axis'] = 'Y'
    return m.entity()


def vehicle_body(vehicle: Vehicle) -> Entity:
    root = Entity(vehicle.color + vehicle.kind)

    def b(color: str, x: float, y: float, z: float, w: float, h: float, d: float) -> None:
        part = Entity.box(Vector3(w, h, d), color)
        part.transform.translation = Vector3(x, y, z)
        root.add(part)

    length = vehicle.length
    b('#14263A', 0, .14, 0, length-.09, .25, .79)
    for side in (-1, 1):
        for end in (-1, 1):
            b('#101A2D', end * (length/2-.30), .135, side * .396, .31, .22, .15)
    b(COLORS[vehicle.color], 0, .34, 0, length, .32, .91)
    cabin = length - (.24 if vehicle.seats == 6 else .55)
    b('#20374F', -.04, .52, 0, cabin, .19, .85)
    for side in (-1, 1):
        b('#FFF3CE', length/2+.006, .34, side * .30, .035, .095, .17)
        b('#F37981', -length/2-.006, .34, side * .30, .035, .09, .16)
        for i in range(3 if vehicle.seats == 6 else 2):
            b(COLORS[vehicle.color], -.04 - cabin/2 + (i+1)*cabin/(4 if vehicle.seats == 6 else 3),
              .525, side*.43, .054, .18, .025)
    b('#9AD4E7', -.04+cabin/2+.007, .531, 0, .018, .125, .68)
    return root


def roof_arrow(color: str) -> Entity:
    root = Entity('Roof arrow')
    for x, z, angle, length in ((-.10, 0., 0., .54), (.25, -.115, -.71, .35), (.25, .115, .71, .35)):
        part = Entity.box(Vector3(length, .025, .10), color)
        part.transform.translation = Vector3(x, .733, z)
        part.transform.rotation.yaw = angle
        root.add(part)
    return root


def rotation(dx: float, dz: float) -> Quaternion:
    return Quaternion.from_axis_angle(Vector3(0, 1, 0), atan2(-dz, dx))


def ground_pad(width: float, depth: float, color: str) -> Entity:
    return Entity.box(Vector3(width, .025, depth), color)

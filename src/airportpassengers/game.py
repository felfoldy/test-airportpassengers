"""Rules for the angled vehicle jam and color-matched pickups."""

from dataclasses import dataclass
from math import cos, inf, radians, sin

COLORS = {
    'Amber': '#FFC15A',
    'Mint': '#49E2B1',
    'Blue': '#599DFF',
    'Violet': '#AF89FF',
    'Pink': '#FF659C',
}
BAY_COUNT = 3
Vector = tuple[float, float]


def dot(a: Vector, b: Vector) -> float:
    return a[0]*b[0] + a[1]*b[1]


@dataclass(frozen=True)
class Vehicle:
    color: str
    x: float
    z: float
    heading: float  # Degrees clockwise from east, as seen from above.
    seats: int

    @property
    def length(self) -> float:
        return 2.16 if self.seats == 6 else 1.68

    @property
    def kind(self) -> str:
        return 'bus' if self.seats == 6 else 'taxi'

    @property
    def forward(self) -> Vector:
        angle = radians(self.heading)
        return cos(angle), sin(angle)

    def exit_distance(self) -> float:
        dx, dz = self.forward
        horizontal = ((7.7 if dx > 0 else -7.7) - self.x) / dx if abs(dx) > 1e-8 else inf
        vertical = ((9.25 if dz > 0 else -.72) - self.z) / dz if abs(dz) > 1e-8 else inf
        return min(horizontal, vertical)


# A dense, asymmetric jam with multiple clear vehicles at the opening.
FLEET = (
    Vehicle('Mint', 5.20, 1.56, -73, 6),
    Vehicle('Pink', -3.82, 2.35, 165, 4),
    Vehicle('Violet', -2.37, 3.13, 165, 6),
    Vehicle('Blue', -1.86, 5.11, -105, 4),
    Vehicle('Amber', -5.24, 3.39, -125, 4),
    Vehicle('Pink', .15, 6.08, -140, 6),
    Vehicle('Mint', -3.23, 6.35, 175, 4),
    Vehicle('Blue', 2.41, 6.19, 95, 4),
    Vehicle('Violet', 5.26, 5.29, 105, 4),
    Vehicle('Amber', .85, 1.54, 10, 4),
    Vehicle('Pink', 1.67, 3.30, -40, 6),
    Vehicle('Violet', -4.82, 5.97, 110, 6),
    Vehicle('Blue', 3.79, 4.20, -105, 4),
    Vehicle('Mint', -1.31, 1.68, -5, 4),
    Vehicle('Pink', -.40, 3.20, 120, 4),
    Vehicle('Amber', 2.74, 1.50, 5, 4),
    Vehicle('Blue', 3.88, 6.64, -85, 4),
    Vehicle('Mint', 1.66, 4.81, 155, 6),
)
TOTAL_RIDERS = sum(vehicle.seats for vehicle in FLEET)


def contact_distance(car: Vehicle, other: Vehicle) -> float | None:
    """Sweep two oriented rectangles along the moving car's exact heading."""
    u, v = car.forward, other.forward
    cross_u, cross_v = (-u[1], u[0]), (-v[1], v[0])
    delta = (other.x - car.x, other.z - car.z)
    start, end = 0.0, car.exit_distance()
    for axis in (u, cross_u, v, cross_v):
        radius = (car.length*.5*abs(dot(u, axis)) + .47*abs(dot(cross_u, axis))
                  + other.length*.5*abs(dot(v, axis)) + .47*abs(dot(cross_v, axis)) + .04)
        separation = dot(delta, axis)
        speed = dot(u, axis)
        if abs(speed) < 1e-8:
            if abs(separation) > radius:
                return None
        else:
            left, right = (separation-radius)/speed, (separation+radius)/speed
            start, end = max(start, min(left, right)), min(end, max(left, right))
            if start > end:
                return None
    return start


class Dispatch:
    def __init__(self) -> None:
        self.parked = set(range(len(FLEET)))
        self.waiting = {color: sum(v.seats for v in FLEET if v.color == color) for color in COLORS}
        self.boarded = 0

    @property
    def won(self) -> bool:
        return not self.parked

    def blocker(self, index: int) -> int | None:
        car = FLEET[index]
        hits = ((distance, i) for i in self.parked if i != index
                if (distance := contact_distance(car, FLEET[i])) is not None)
        nearest = min(hits, default=None)
        return nearest[1] if nearest is not None else None

    def send(self, index: int) -> int:
        """Send a clear vehicle; its color's queue always has enough riders."""
        if index not in self.parked or self.blocker(index) is not None:
            raise ValueError('Vehicle cannot be dispatched')
        bay = (len(FLEET) - len(self.parked)) % BAY_COUNT
        car = FLEET[index]
        self.parked.remove(index)
        self.waiting[car.color] -= car.seats
        self.boarded += car.seats
        return bay

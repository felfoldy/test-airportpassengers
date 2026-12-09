from asyncio import gather, sleep
from math import hypot

from scenes import Entity, Scene, Vector3
from scenes.components import CollisionComponent, OrthographicCameraComponent, ShapeResource, TapComponent
from views import Button, Font, HStack, Image, Percent, Rectangle, SizeContainer, Spacer, Text, VStack, View, ZStack

from airportpassengers.board import BAY_X, BAY_Z, QUEUE_X, capsule, deck, ground_pad, roof_arrow, rotation, vehicle_body
from airportpassengers.game import BAY_COUNT, COLORS, FLEET, TOTAL_RIDERS, Dispatch

INK = '#091523'
PANEL = '#12243A'
METER_WIDTH = 70
WHITE = '#F1F7FD'
MUTED = '#9CB4C8'
MINT = '#78E9C4'
BOARD_ASPECT = .88
CAMERA_HALF_WIDTH = 6.7
CAMERA_Y, CAMERA_Z = 18., 8.5


def board_position(x: float, y: float, z: float) -> tuple[float, float]:
    """Orthographic projection, in percentage offsets from the board center."""
    span = 2 * CAMERA_HALF_WIDTH
    down = (CAMERA_Y*z - CAMERA_Z*y) / hypot(CAMERA_Y, CAMERA_Z)
    return 100*x/span, 100*BOARD_ASPECT*down/span


def mono(text: str, color: str = MUTED) -> View:
    return Text(text).font(Font.CAPTION2).monospaced().bold().foreground(color)


class Terminal:
    def __init__(self) -> None:
        self.state = Dispatch()
        self.busy = False
        self.queued_vehicle: int | None = None
        self.version = 0
        self.touch_layer = ZStack()
        self.touch_targets = [self.vehicle_touch_targets(i) for i in range(len(FLEET))]
        self.bays_label = Text('')
        self.progress = Text('')
        self.meter = Rectangle(MINT, 2).size(width=0, height=3)
        self.status_title = Text('')
        self.status_detail = Text('')
        self.status_icon = Image.system('arrow.up.right')
        camera = Entity('Fixed dispatch camera')
        camera.components.set(OrthographicCameraComponent(
            scale=CAMERA_HALF_WIDTH, near=.1, far=60, scale_direction='horizontal',
        ))
        camera.transform.translation = Vector3(0, CAMERA_Y, CAMERA_Z)
        camera.look_at(Vector3(0, 0, 0))
        self.scene = Scene(deck(), camera, camera_control=None)
        self.passengers: dict[str, list[Entity]] = {}
        self.pens = dict(zip(COLORS, QUEUE_X))
        for color, x in self.pens.items():
            marker = ground_pad(2.12, .09, COLORS[color])
            marker.transform.translation = Vector3(x, .07, -4.10)
            self.scene.add(marker)
            model = capsule(color)
            self.passengers[color] = [model.clone() for _ in range(6)]
            for person in self.passengers[color]:
                self.scene.add(person)
        self.cars: list[Entity] = []
        self.arrows: list[tuple[Entity, Entity]] = []
        for i, car in enumerate(FLEET):
            root = Entity(f'{car.color} {car.kind} {i + 1}')
            chassis = vehicle_body(car)
            chassis.transform.translation.y = -.36
            root.add(chassis)
            cabin = car.length - (.24 if car.seats == 6 else .55)
            roof = Entity.box(Vector3(cabin + .02, .12, .88), COLORS[car.color])
            roof.transform.translation = Vector3(-.04, .296, 0)
            roof.components.set(CollisionComponent(ShapeResource.box(Vector3(car.length + .10, .45, 1.08))))
            self.add_tap(roof, i)
            root.add(roof)
            bright = roof_arrow('#FFFFFF')
            shaded = roof_arrow('#3A526B')
            for arrow in (bright, shaded):
                arrow.transform.translation = Vector3(.04, -.656, 0)
                roof.add(arrow)
            self.cars.append(root)
            self.arrows.append((bright, shaded))
            self.scene.add(root)
        self.reset()

    def add_tap(self, roof: Entity, index: int) -> None:
        async def tap(_: Entity) -> None:
            await self.dispatch(index)
        roof.components.set(TapComponent(tap))

    def reset(self) -> None:
        self.version += 1
        self.busy = False
        self.queued_vehicle = None
        self.state = Dispatch()
        self.touch_layer.content.clear()
        for targets in self.touch_targets:
            for target in targets:
                self.touch_layer.content.append(target)
        for root, car in zip(self.cars, FLEET):
            root.move_to(Vector3(car.x, .36, car.z), rotation(*car.forward), duration=0)
            root.is_enabled = True
        self.message('Choose any clear vehicle', 'Tap a bright arrow. Riders board by color, not queue order.')
        self.refresh()

    def message(self, title: str, detail: str) -> None:
        self.status_title.text = title
        self.status_detail.text = detail

    def refresh(self) -> None:
        self.show_bay_count(0)
        self.progress.text = f'{self.state.boarded:02d} / {TOTAL_RIDERS:02d}'
        self.meter.width = METER_WIDTH * self.state.boarded / TOTAL_RIDERS
        for color, people in self.passengers.items():
            for seat, person in enumerate(people):
                x = self.pens[color] + (-.34 if seat % 2 == 0 else .34)
                z = -4.62 - (seat // 2) * .67
                person.move_to(Vector3(x, 0, z), scale=Vector3(1, 1, 1), duration=0)
                person.is_enabled = seat < self.state.waiting[color]
        for i, (bright, shaded) in enumerate(self.arrows):
            bright.is_enabled = i not in self.state.parked or self.state.blocker(i) is None
            shaded.is_enabled = not bright.is_enabled

    def show_bay_count(self, occupied: int) -> None:
        self.bays_label.text = f'{occupied} / {BAY_COUNT} OCCUPIED'

    async def walk_to_bay(self, person: Entity, bay: int, step: int, version: int) -> None:
        await sleep(step * .075)
        if version != self.version:
            return
        x = person.transform.translation.x
        door_x = BAY_X[bay]
        crossing = .18 + .04 * abs(door_x - x)
        person.move_to(Vector3(x, 0, -3.50), duration=.23)
        await sleep(.24)
        if version != self.version:
            return
        person.move_to(Vector3(door_x, 0, BAY_Z - .68), duration=crossing)
        await sleep(crossing + .02)
        if version != self.version:
            return
        person.move_to(Vector3(door_x, .25, BAY_Z), scale=Vector3(.10, .10, .10), duration=.18)
        await sleep(.19)
        if version == self.version:
            person.is_enabled = False

    async def dispatch(self, index: int) -> None:
        if index not in self.state.parked:
            return
        if self.busy:
            self.queued_vehicle = index
            car = FLEET[index]
            self.status_detail.text = f'{car.color} {car.kind} queued for the next pickup.'
            return
        self.busy = True
        version = self.version
        next_index: int | None = index
        try:
            while next_index is not None and version == self.version:
                await self.animate_dispatch(next_index, version)
                if version != self.version:
                    return
                next_index, self.queued_vehicle = self.queued_vehicle, None
        finally:
            if version == self.version:
                self.busy = False

    async def animate_dispatch(self, index: int, version: int) -> None:
        car = FLEET[index]
        root = self.cars[index]
        dx, dz = car.forward
        blocker = self.state.blocker(index)
        if blocker is not None:
            other = FLEET[blocker]
            self.message('Lane blocked', f'Move the {other.color.lower()} {other.kind} out of its path first.')
            root.move_to(Vector3(car.x + dx*.10, .36, car.z + dz*.10), duration=.09)
            await sleep(.10)
            if version == self.version:
                root.move_to(Vector3(car.x, .36, car.z), duration=.09)
                await sleep(.10)
            return

        bay = self.state.send(index)
        # Buttons are ordered by vehicle, so remove only the group that just left.
        first_target = sum(len(self.touch_targets[i]) for i in self.state.parked if i < index)
        for _ in self.touch_targets[index]:
            del self.touch_layer.content[first_target]
        self.show_bay_count(1)
        self.message(f'{car.color} {car.kind} en route', f'{car.seats} seats  ·  Pulling into bay {bay + 1:02d}.')
        distance = car.exit_distance()
        travel = .16 + .027 * distance
        root.move_to(Vector3(car.x + dx*distance, .36, car.z + dz*distance), duration=travel)
        await sleep(travel + .02)
        if version != self.version:
            return
        side = -1 if bay == 0 else 1
        root.move_to(Vector3(side * 7.7, .36, BAY_Z), rotation(-side, 0), duration=0)
        await sleep(.03)
        if version != self.version:
            return
        root.move_to(Vector3(BAY_X[bay], .36, BAY_Z), duration=.28)
        await sleep(.30)
        if version != self.version:
            return
        self.message(f'{car.color} riders boarding', f'{car.seats} riders walking to bay {bay + 1:02d}.')
        await gather(*(self.walk_to_bay(person, bay, step, version)
                       for step, person in enumerate(self.passengers[car.color][:car.seats])))
        if version != self.version:
            return
        self.message('Departure confirmed', f'{car.seats} {car.color.lower()} riders aboard.')
        root.move_to(Vector3(-side * 8.0, .36, BAY_Z), duration=.28)
        await sleep(.30)
        if version != self.version:
            return
        root.is_enabled = False
        self.refresh()
        if self.state.won:
            self.message('Terminal cleared', 'Everyone caught a ride. Reset to play again.')

    def vehicle_touch_targets(self, index: int) -> list[View]:
        car = FLEET[index]
        dx, dz = car.forward

        async def tap() -> None:
            await self.dispatch(index)

        targets: list[View] = []
        for portion in (-.24, 0., .24):
            x, y = board_position(car.x + dx*car.length*portion, .71,
                                  car.z + dz*car.length*portion)
            pad = Rectangle('#FFFFFF06', 4).size(width=Percent(7.5), height=Percent(6))
            targets.append(Button(pad, action=tap).button_style('plain')
                           .transform(x=Percent(x), y=Percent(y)))
        return targets

    def board(self) -> SizeContainer:
        terminal_label = HStack(
            mono('01  ·  PASSENGER QUEUES', WHITE), Spacer(), mono('BOARD BY COLOR', MINT),
        ).padding(12, 'horizontal')
        bay_label = HStack(
            mono('02  ·  PICKUP BAYS', WHITE), Spacer(),
            self.bays_label.font(Font.CAPTION2).monospaced().foreground('#BED6E7'),
        ).padding(12, 'horizontal')
        lot_label = HStack(mono('03  ·  VEHICLE LOT', WHITE), Spacer()).padding(12, 'horizontal')
        scene = (
            self.scene.size(width=Percent(100), height=Percent(100))
            .overlay(terminal_label.transform(y=Percent(4.0)), 'top')
            .overlay(bay_label.transform(y=Percent(32.4)), 'top')
            .overlay(lot_label.transform(y=Percent(46.9)), 'top')
        )
        return SizeContainer(
            scene.overlay(self.touch_layer.size(width=Percent(100), height=Percent(100)))
            .clip(Rectangle(corner_radius=13))
        )

    def view(self) -> View:
        badge = Image.system('airplane').font(Font.TITLE3).foreground(MINT).size(width=43, height=43) \
            .background(Rectangle('#153B40', 12))
        reset = Button(
            HStack(Image.system('arrow.counterclockwise'), mono('RESET', WHITE), spacing=6)
            .font(Font.CAPTION).foreground(MINT).padding(8).background(Rectangle('#193048', 8)),
            action=self.reset,
        ).button_style('plain')
        header = VStack(
            HStack(mono('TERMINAL 01   /   GROUND TRANSPORT', MINT), Spacer(), reset),
            HStack(
                badge,
                VStack(Text('Airport Dispatch').font(Font.TITLE2).bold().foreground(WHITE),
                       Text('Match riders. Clear the lot.').font(Font.CAPTION).foreground(MUTED),
                       alignment='leading', spacing=2),
                Spacer(),
                VStack(mono('BOARDED'), self.progress.font(Font.FOOTNOTE).monospaced().bold().foreground(WHITE),
                       self.meter.align('leading').size(width=METER_WIDTH).background(Rectangle('#324A5D', 2)),
                       alignment='leading', spacing=3),
                spacing=9,
            ),
            spacing=8,
        )
        note = HStack(
            self.status_icon.font(Font.HEADLINE).foreground(MINT).size(width=30, height=33),
            VStack(self.status_title.font(Font.FOOTNOTE).bold().foreground(WHITE),
                   self.status_detail.font(Font.CAPTION).foreground(MUTED), alignment='leading', spacing=3),
            Spacer(), spacing=8,
        ).padding(9).background(Rectangle(PANEL, 10))
        legend = HStack(
            mono('▰  TAXI  4', '#B9CFE0'), mono('▬  BUS  6', '#B9CFE0'), Spacer(),
            mono('BRIGHT = CLEAR', MINT), spacing=12,
        ).padding(3, 'horizontal')
        return SizeContainer(
            VStack(
                header.size(width=Percent(92), max_width=540).padding(10, 'top'),
                self.board().size(
                    aspect_ratio=BOARD_ASPECT, max_width=Percent(94), max_height=Percent(66),
                ).size(max_width=540),
                note.size(width=Percent(92), max_width=540),
                legend.size(width=Percent(92), max_width=540).padding(8, 'bottom'),
                spacing=8,
            ),
            alignment='top',
        ).background(INK)


terminal = Terminal()
content = terminal.view()

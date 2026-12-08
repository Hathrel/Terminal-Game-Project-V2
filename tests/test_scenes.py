"""Verify room connections and entity location management."""

import subprocess
import sys
import unittest

from entities import Entity
from world.scenes import (
    AlreadyLocatedException,
    Direction,
    EntryDeniedException,
    InvalidDirectionException,
    LocationManager,
    MissingConnectionException,
    MissingExitException,
    NotLocatedException,
    OccupiedConnectionException,
    Scene,
    SelfConnectionException
)

class RecordingScene(Scene):
    """A room that records hook calls and can deny admission."""

    def __init__(self, name: str, allow_entry: bool = True):
        super().__init__(name)
        self.allow_entry = allow_entry
        self.entered: list[tuple[Entity, Scene | None]] = []
        self.exited: list[tuple[Entity, Scene | None]] = []

    def can_enter(self, entity: Entity, origin: Scene | None) -> bool:
        return self.allow_entry

    def on_enter(self, entity: Entity, origin: Scene | None):
        self.entered.append((entity, origin))

    def on_exit(self, entity: Entity, destination: Scene | None):
        self.exited.append((entity, destination))

class SceneConnectionTests(unittest.TestCase):
    """Verify the directional room graph."""

    def test_scene_starts_empty_and_disconnected(self):
        scene = Scene("Atrium")

        self.assertEqual(scene.name, "Atrium")
        self.assertEqual(scene.occupants, ())
        self.assertIsNone(scene.north)
        self.assertIsNone(scene.south)
        self.assertIsNone(scene.east)
        self.assertIsNone(scene.west)
        self.assertIsNone(scene.up)
        self.assertIsNone(scene.down)

    def test_scene_can_carry_an_optional_description(self):
        plain = Scene("Atrium")
        described = Scene("Baths", "Steam curls beneath a painted ceiling.")

        self.assertEqual(plain.description, "")
        self.assertEqual(described.description, "Steam curls beneath a painted ceiling.")

    def test_every_direction_connects_to_its_opposite(self):
        opposites = {
            Direction.NORTH: Direction.SOUTH,
            Direction.SOUTH: Direction.NORTH,
            Direction.EAST: Direction.WEST,
            Direction.WEST: Direction.EAST,
            Direction.UP: Direction.DOWN,
            Direction.DOWN: Direction.UP
        }

        for direction, opposite in opposites.items():
            with self.subTest(direction=direction):
                first = Scene("First")
                second = Scene("Second")

                first.connect(second, direction)

                self.assertIs(first.get_exit(direction), second)
                self.assertIs(second.get_exit(opposite), first)

    def test_named_properties_return_connected_rooms(self):
        center = Scene("Center")
        north = Scene("North")
        south = Scene("South")
        east = Scene("East")
        west = Scene("West")
        upper = Scene("Upper")
        lower = Scene("Lower")

        center.connect(north, Direction.NORTH)
        center.connect(south, Direction.SOUTH)
        center.connect(east, Direction.EAST)
        center.connect(west, Direction.WEST)
        center.connect(upper, Direction.UP)
        center.connect(lower, Direction.DOWN)

        self.assertIs(center.north, north)
        self.assertIs(center.south, south)
        self.assertIs(center.east, east)
        self.assertIs(center.west, west)
        self.assertIs(center.up, upper)
        self.assertIs(center.down, lower)

    def test_scene_cannot_connect_to_itself(self):
        scene = Scene("Atrium")

        with self.assertRaises(SelfConnectionException):
            scene.connect(scene, Direction.NORTH)

        self.assertIsNone(scene.north)
        self.assertIsNone(scene.south)

    def test_connect_rejects_an_occupied_origin_hook(self):
        origin = Scene("Origin")
        first = Scene("First")
        second = Scene("Second")
        origin.connect(first, Direction.EAST)

        with self.assertRaises(OccupiedConnectionException):
            origin.connect(second, Direction.EAST)

        self.assertIs(origin.east, first)
        self.assertIs(first.west, origin)
        self.assertIsNone(second.west)

    def test_connect_rejects_an_occupied_destination_hook(self):
        origin = Scene("Origin")
        destination = Scene("Destination")
        existing = Scene("Existing")
        existing.connect(destination, Direction.EAST)

        with self.assertRaises(OccupiedConnectionException):
            origin.connect(destination, Direction.EAST)

        self.assertIsNone(origin.east)
        self.assertIs(destination.west, existing)
        self.assertIs(existing.east, destination)

    def test_duplicate_connection_is_rejected(self):
        first = Scene("First")
        second = Scene("Second")
        first.connect(second, Direction.UP)

        with self.assertRaises(OccupiedConnectionException):
            first.connect(second, Direction.UP)

        self.assertIs(first.up, second)
        self.assertIs(second.down, first)

    def test_disconnect_clears_both_hooks(self):
        first = Scene("First")
        second = Scene("Second")
        first.connect(second, Direction.NORTH)

        first.disconnect(Direction.NORTH)

        self.assertIsNone(first.north)
        self.assertIsNone(second.south)

    def test_disconnect_requires_an_existing_connection(self):
        scene = Scene("Atrium")

        with self.assertRaises(MissingConnectionException):
            scene.disconnect(Direction.WEST)

    def test_direction_methods_reject_non_direction_values(self):
        scene = Scene("Atrium")

        with self.assertRaises(InvalidDirectionException):
            scene.get_exit("north")

        with self.assertRaises(InvalidDirectionException):
            scene.connect(Scene("Hall"), "north")

class LocationManagerTests(unittest.TestCase):
    """Verify entity placement and movement."""

    def setUp(self):
        self.manager = LocationManager()
        self.entity = Entity("Gladiator")
        self.origin = RecordingScene("Origin")
        self.destination = RecordingScene("Destination")
        self.origin.connect(self.destination, Direction.EAST)

    def test_place_tracks_entity_in_room_and_manager(self):
        self.manager.place(self.entity, self.origin)

        self.assertIs(self.manager.location_of(self.entity), self.origin)
        self.assertTrue(self.origin.contains(self.entity))
        self.assertIs(self.origin.get_occupant(self.entity.id), self.entity)
        self.assertEqual(self.origin.occupants, (self.entity,))
        self.assertEqual(self.origin.entered, [(self.entity, None)])

    def test_place_rejects_an_entity_that_is_already_located(self):
        self.manager.place(self.entity, self.origin)

        with self.assertRaises(AlreadyLocatedException):
            self.manager.place(self.entity, self.destination)

        self.assertIs(self.manager.location_of(self.entity), self.origin)
        self.assertTrue(self.origin.contains(self.entity))
        self.assertFalse(self.destination.contains(self.entity))

    def test_place_respects_room_admission(self):
        denied = RecordingScene("Denied", allow_entry=False)

        with self.assertRaises(EntryDeniedException):
            self.manager.place(self.entity, denied)

        self.assertIsNone(self.manager.location_of(self.entity))
        self.assertFalse(denied.contains(self.entity))
        self.assertEqual(denied.entered, [])

    def test_move_updates_rooms_manager_and_hooks(self):
        self.manager.place(self.entity, self.origin)

        self.manager.move(self.entity, Direction.EAST)

        self.assertIs(self.manager.location_of(self.entity), self.destination)
        self.assertFalse(self.origin.contains(self.entity))
        self.assertTrue(self.destination.contains(self.entity))
        self.assertEqual(self.origin.exited, [(self.entity, self.destination)])
        self.assertEqual(self.destination.entered, [(self.entity, self.origin)])

    def test_move_requires_a_placed_entity(self):
        with self.assertRaises(NotLocatedException):
            self.manager.move(self.entity, Direction.EAST)

    def test_move_requires_a_direct_exit(self):
        self.manager.place(self.entity, self.origin)

        with self.assertRaises(MissingExitException):
            self.manager.move(self.entity, Direction.NORTH)

        self.assertIs(self.manager.location_of(self.entity), self.origin)
        self.assertTrue(self.origin.contains(self.entity))

    def test_denied_move_does_not_change_location(self):
        self.destination.allow_entry = False
        self.manager.place(self.entity, self.origin)

        with self.assertRaises(EntryDeniedException):
            self.manager.move(self.entity, Direction.EAST)

        self.assertIs(self.manager.location_of(self.entity), self.origin)
        self.assertTrue(self.origin.contains(self.entity))
        self.assertFalse(self.destination.contains(self.entity))
        self.assertEqual(self.origin.exited, [])
        self.assertEqual(self.destination.entered, [])

    def test_remove_clears_room_and_manager_and_calls_hook(self):
        self.manager.place(self.entity, self.origin)

        self.manager.remove(self.entity)

        self.assertIsNone(self.manager.location_of(self.entity))
        self.assertFalse(self.origin.contains(self.entity))
        self.assertEqual(self.origin.exited, [(self.entity, None)])

    def test_remove_requires_a_placed_entity(self):
        with self.assertRaises(NotLocatedException):
            self.manager.remove(self.entity)

class ImportTests(unittest.TestCase):
    """Verify the location packages import without a dependency cycle."""

    def test_entities_and_scenes_import_in_a_fresh_process(self):
        command = (
            "from entities import Entity, Human; "
            "from world.scenes import Direction, LocationManager, Scene"
        )

        result = subprocess.run(
            [sys.executable, "-c", command],
            capture_output=True,
            text=True
        )

        self.assertEqual(result.returncode, 0, result.stderr)

if __name__ == "__main__":
    unittest.main()

import json
import os
import tempfile
import unittest
from pathlib import Path

from karya.model import Task
from karya.store import (
    STORAGE_VERSION, backup, data_dir, default_path, load, save, serialize,
)


class TestStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.path = self.dir / "tasks.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_round_trip(self):
        tasks = [Task("a", True), Task("b", False)]
        save(self.path, tasks)
        got = load(self.path)
        self.assertIsNone(got.warning)
        self.assertFalse(got.corrupt)
        self.assertEqual(got.tasks, tasks)

    def test_missing_file_is_empty_no_warning(self):
        got = load(self.dir / "nope.json")
        self.assertEqual(got.tasks, [])
        self.assertIsNone(got.warning)
        self.assertFalse(got.corrupt)

    def test_corrupt_json_does_not_raise_and_is_not_destroyed(self):
        self.path.write_text("{not json", encoding="utf-8")
        got = load(self.path)
        self.assertEqual(got.tasks, [])
        self.assertTrue(got.corrupt)
        self.assertIsNotNone(got.warning)
        # file left untouched
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{not json")

    def test_save_does_not_leave_temp_files(self):
        save(self.path, [Task("x")])
        leftovers = [p for p in self.dir.iterdir() if p.name.endswith(".tmp")]
        self.assertEqual(leftovers, [])

    def test_save_creates_parent_dirs(self):
        nested = self.dir / "a" / "b" / "tasks.json"
        save(nested, [Task("x")])
        self.assertTrue(nested.exists())

    def test_serialize_shape(self):
        data = json.loads(serialize([Task("a", True)]))
        self.assertEqual(data["version"], STORAGE_VERSION)
        self.assertEqual(data["tasks"], [{"text": "a", "done": True}])

    def test_load_accepts_liberal_shapes(self):
        self.path.write_text(json.dumps(["a", {"text": "b", "done": True}]), encoding="utf-8")
        got = load(self.path).tasks
        self.assertEqual(got, [Task("a", False), Task("b", True)])

    def test_load_ignores_garbage_entries(self):
        self.path.write_text(json.dumps({"tasks": [1, None, {"nope": 1}, {"text": "ok"}]}),
                             encoding="utf-8")
        got = load(self.path).tasks
        self.assertEqual(got, [Task("ok", False)])

    def test_backup(self):
        self.path.write_text("keepme", encoding="utf-8")
        dest = backup(self.path)
        self.assertIsNotNone(dest)
        self.assertEqual(Path(dest).read_text(encoding="utf-8"), "keepme")
        self.assertEqual(self.path.read_text(encoding="utf-8"), "keepme")

    def test_xdg_data_dir(self):
        env = {"XDG_DATA_HOME": "/x", "HOME": "/home/u"}
        self.assertEqual(data_dir(env), Path("/x/karya"))
        self.assertEqual(default_path(env), Path("/x/karya/tasks.json"))
        env2 = {"HOME": "/home/u"}
        self.assertEqual(data_dir(env2), Path("/home/u/.local/share/karya"))


if __name__ == "__main__":
    unittest.main()

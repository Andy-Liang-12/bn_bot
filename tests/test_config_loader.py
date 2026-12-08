import tempfile
import unittest
from pathlib import Path

from config import BATTLE_CONFIGS_DIR
from config_loader import ConfigError, load_mission_config, load_troop_data

VALID_MISSION = """
mission_name = "test"
pass_button = "pass_inactive_sarin"
initial_moves = [
  { troop = "tk", skill = 1, target = "sw_warrior", type = "template" },
  { troop = "umg", skill = 2, target = [1144, 451], type = "coordinate" },
]
troop_priority = ["umg", "tk"]
enemy_priority = ["sw_warrior"]

[skill_priorities]
heavy = [1, 2]

[rewards]
gold = 100
"""

MINIMAL_MISSION = """
mission_name = "test"
pass_button = "pass_inactive_sarin"
troop_priority = ["umg"]
enemy_priority = ["sw_warrior"]

[skill_priorities]
umg = [1]
"""

LOOP = """
[loop]
times = 3
moves = [
  { troop = "umg", skill = 1, target = [1144, 451], type = "coordinate" },
  { pass = 1 },
]
"""

VALID_TROOPS = """
[heavy.skills]
1 = { cooldown = 3 }
2 = { cooldown = 3, type = "drag" }
"""


class ConfigLoaderTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def load_mission(self, text):
        (self.dir / "test.toml").write_text(text)
        return load_mission_config("test", self.dir)

    def load_troops(self, text):
        path = self.dir / "troops.toml"
        path.write_text(text)
        return load_troop_data(path)

    def assert_mission_rejected(self, text, expected):
        with self.assertRaises(ConfigError) as ctx:
            self.load_mission(text)
        self.assertIn(expected, str(ctx.exception))

    def test_shipped_configs_load(self):
        load_troop_data()
        for path in BATTLE_CONFIGS_DIR.glob("*.toml"):
            with self.subTest(config=path.stem):
                load_mission_config(path.stem)

    def test_valid_mission_loads(self):
        mission = self.load_mission(VALID_MISSION)
        self.assertEqual(mission["initial_moves"][0]["skill"], 1)
        self.assertEqual(mission["skill_priorities"]["heavy"], [1, 2])

    def test_optional_keys_get_defaults(self):
        mission = self.load_mission(MINIMAL_MISSION)
        self.assertEqual(mission["initial_moves"], [])
        self.assertEqual(mission["rewards"], {})
        self.assertIs(mission["check_waves"], False)

    def test_string_skill_id_rejected(self):
        self.assert_mission_rejected(VALID_MISSION.replace("skill = 1", 'skill = "1"'),
                                     "initial_moves[0].skill must be an integer")
        self.assert_mission_rejected(VALID_MISSION.replace("heavy = [1, 2]", 'heavy = ["1", 2]'),
                                     "skill_priorities.heavy[0] must be an integer")

    def test_check_waves_must_be_bool(self):
        text = VALID_MISSION.replace('pass_button = "pass_inactive_sarin"',
                                     'pass_button = "pass_inactive_sarin"\ncheck_waves = true')
        self.assertIs(self.load_mission(text)["check_waves"], True)
        self.assert_mission_rejected(text.replace("check_waves = true", 'check_waves = "true"'),
                                     "check_waves must be true or false")

    def test_boss_table(self):
        boss = '\n[boss]\ntemplate = "sw_warrior"\non_found = "pause"\n'
        self.assertEqual(self.load_mission(VALID_MISSION + boss)["boss"],
                         {"template": "sw_warrior", "on_found": "pause"})
        self.assertIsNone(self.load_mission(VALID_MISSION)["boss"])
        self.assert_mission_rejected(VALID_MISSION + boss.replace('"pause"', '"wait"'),
                                     "boss.on_found must be one of")
        self.assert_mission_rejected(VALID_MISSION + boss.replace('"sw_warrior"', '"heavy"'),
                                     "boss.template: 'heavy' is not a registered 'enemies' template")
        self.assert_mission_rejected(VALID_MISSION + boss.replace('on_found = "pause"\n', ''),
                                     "boss: missing 'on_found'")

    def test_pass_step(self):
        text = VALID_MISSION.replace("initial_moves = [\n", "initial_moves = [\n  { pass = 2 },\n")
        self.assertEqual(self.load_mission(text)["initial_moves"][0], {"pass": 2})
        for bad, expected in [("{ pass = 0 }", "initial_moves[0].pass must be a positive integer"),
                              ('{ pass = "1" }', "initial_moves[0].pass must be a positive integer"),
                              ("{ pass = true }", "initial_moves[0].pass must be a positive integer"),
                              ('{ pass = 1, troop = "tk" }', "initial_moves[0]: unknown key 'troop'")]:
            with self.subTest(step=bad):
                self.assert_mission_rejected(text.replace("{ pass = 2 }", bad), expected)

    def test_loop_table(self):
        loop = self.load_mission(VALID_MISSION + LOOP)["loop"]
        self.assertEqual(loop["times"], 3)
        self.assertEqual(loop["moves"][1], {"pass": 1})
        self.assertIsNone(self.load_mission(VALID_MISSION)["loop"])
        for bad, good, expected in [
                ("times = 3", "times = 0", "loop.times must be a positive integer"),
                ("times = 3", 'times = "3"', "loop.times must be a positive integer"),
                ("times = 3\n", "", "loop: missing 'times'"),
                ("times = 3", "times = 3\nrepeat = 2", "loop: unknown key 'repeat'"),
                ('troop = "umg"', 'troop = "heavy"', "loop.moves[0].troop: 'heavy' is not in troop_priority"),
                ("{ pass = 1 }", "{ pass = -1 }", "loop.moves[1].pass must be a positive integer")]:
            with self.subTest(change=good):
                self.assert_mission_rejected(VALID_MISSION + LOOP.replace(bad, good), expected)
        self.assert_mission_rejected(VALID_MISSION + "\n[loop]\ntimes = 1\nmoves = []\n",
                                     "loop.moves must be a non-empty list")

    def test_fallback(self):
        fallback = 'fallback = [\n  { troop = "umg", skill = 1, target = [1233, 408], type = "coordinate" },\n]\n'
        text = VALID_MISSION.replace("troop_priority", fallback + "troop_priority", 1)
        self.assertEqual(self.load_mission(text)["fallback"][0]["target"], [1233, 408])
        self.assertEqual(self.load_mission(VALID_MISSION)["fallback"], [])
        for bad, good, expected in [
                ('target = [1233, 408], type = "coordinate"', 'target = "sw_warrior", type = "template"',
                 "fallback[0].type must be 'coordinate'"),
                ('{ troop = "umg", skill = 1, target = [1233, 408], type = "coordinate" }', "{ pass = 1 }",
                 "fallback[0].type must be 'coordinate'"),
                ('troop = "umg"', 'troop = "heavy"', "fallback[0].troop: 'heavy' is not in troop_priority"),
                ("[1233, 408]", "[1233]", "fallback[0].target must be [x, y] integers")]:
            with self.subTest(change=good):
                self.assert_mission_rejected(text.replace(bad, good), expected)
        self.assert_mission_rejected(VALID_MISSION.replace("troop_priority", "fallback = []\ntroop_priority", 1),
                                     "fallback must be a non-empty list of moves")

    def test_bool_skill_id_rejected(self):
        self.assert_mission_rejected(VALID_MISSION.replace("skill = 1", "skill = true"),
                                     "must be an integer skill id")

    def test_skill_without_button_rejected(self):
        self.assert_mission_rejected(VALID_MISSION.replace("skill = 1", "skill = 4"),
                                     "skill 4 has no button")

    def test_misspelled_key_rejected(self):
        self.assert_mission_rejected(VALID_MISSION.replace("enemy_priority", "enemy_priorty"),
                                     "unknown key 'enemy_priorty'")

    def test_opener_troop_outside_priority_rejected(self):
        self.assert_mission_rejected(VALID_MISSION.replace('troop = "tk"', 'troop = "heavy"'),
                                     "'heavy' is not in troop_priority")

    def test_bad_coordinate_rejected(self):
        self.assert_mission_rejected(VALID_MISSION.replace("[1144, 451]", "[1144.5, 451]"),
                                     "must be [x, y] integers")

    def test_unregistered_template_rejected(self):
        self.assert_mission_rejected(VALID_MISSION.replace('enemy_priority = ["sw_warrior"]',
                                                           'enemy_priority = ["sw_warior"]'),
                                     "'sw_warior' is not a registered 'enemies' template")

    def test_all_errors_reported_together(self):
        text = VALID_MISSION.replace("skill = 1", 'skill = "1"').replace("gold = 100", 'gold = "100"')
        with self.assertRaises(ConfigError) as ctx:
            self.load_mission(text)
        self.assertIn("initial_moves[0].skill", str(ctx.exception))
        self.assertIn("rewards.gold", str(ctx.exception))

    def test_malformed_toml_rejected(self):
        self.assert_mission_rejected(VALID_MISSION + "\nbroken = [1, 2\n", "test.toml")

    def test_missing_file_rejected(self):
        with self.assertRaises(ConfigError):
            load_mission_config("does_not_exist", self.dir)

    def test_troop_skill_ids_become_integers(self):
        troops = self.load_troops(VALID_TROOPS)
        self.assertEqual(troops["heavy"]["skills"][2], {"cooldown": 3, "type": "drag"})

    def test_bad_troop_data_rejected(self):
        for bad, expected in [("cooldown = 3 }", "cooldown = -1 }"), ("drag", "swipe")]:
            with self.subTest(bad=expected), self.assertRaises(ConfigError):
                self.load_troops(VALID_TROOPS.replace(bad, expected, 1))


if __name__ == "__main__":
    unittest.main()

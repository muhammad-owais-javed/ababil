import unittest

from factory.llm import load_roles, model_for


class RoleTests(unittest.TestCase):
    def test_known_role_returns_its_model(self):
        roles = {"spec": {"model": "qwen2.5:3b"}}
        self.assertEqual(model_for("spec", roles)["model"], "qwen2.5:3b")

    def test_unknown_role_fails_clearly(self):
        with self.assertRaises(KeyError):
            model_for("nope", {"spec": {"model": "x"}})

    def test_real_config_defines_spec_role(self):
        self.assertIn("model", load_roles()["spec"])


if __name__ == "__main__":
    unittest.main()
import unittest

from agent.pipeline import _classify


def profile(**overrides):
    base = {
        "description": "A platform for public data.",
        "sector": "Civic tech",
        "stage": "pre-seed",
        "location": "Valencia, Spain",
    }
    base.update(overrides)
    return base


class MatchingTests(unittest.TestCase):
    def test_country_rules_use_the_profile_location(self):
        requirement = "The company must be a Spanish SME."
        self.assertEqual(_classify(requirement, profile())[0], "met")
        self.assertEqual(
            _classify(requirement, profile(location="Lyon, France"))[0],
            "not_met",
        )

        french = "L'entreprise doit être une PME française."
        self.assertEqual(
            _classify(french, profile(location="Lyon, France"))[0],
            "met",
        )
        self.assertEqual(_classify(french, profile())[0], "not_met")

    def test_eu_membership_phrase_is_met_inside_the_eu(self):
        requirement = "The applicant must be an SME established in an EU Member State."
        self.assertEqual(_classify(requirement, profile())[0], "met")
        self.assertEqual(
            _classify(requirement, profile(location="United States"))[0],
            "not_met",
        )

    def test_bare_european_definition_is_not_an_eu_rule(self):
        # A French aid mentioning the "définition européenne" of an SME does not
        # mean that the profile's location satisfies anything.
        requirement = (
            "Beneficiarios: PME selon la définition européenne en vigueur, "
            "créées entre le 1er janvier 2019 et aujourd'hui."
        )
        verdict, reason = _classify(requirement, profile(location="Lyon, France"))
        self.assertEqual(verdict, "unclear")
        self.assertIn("legal form", reason)

    def test_sector_rule_only_matches_explicit_sector_criteria(self):
        requirement = "Sectores elegibles: Información y comunicaciones"
        self.assertEqual(_classify(requirement, profile())[0], "unclear")
        self.assertEqual(
            _classify(requirement, profile(sector="Información"))[0],
            "met",
        )
        # The word "sector" elsewhere must not be treated as a sector rule.
        other = "The construction sector is important for this call."
        self.assertEqual(_classify(other, profile(sector="Construction"))[0], "unclear")

    def test_stage_and_unknown_requirements(self):
        self.assertEqual(
            _classify("The startup must be at pre-seed or seed stage.", profile())[0],
            "met",
        )
        self.assertEqual(
            _classify(
                "The startup must be at pre-seed or seed stage.",
                profile(stage="series-a"),
            )[0],
            "not_met",
        )
        self.assertEqual(
            _classify("Annual turnover must be below EUR 10 million.", profile())[0],
            "unclear",
        )


if __name__ == "__main__":
    unittest.main()

import unittest
from fractions import Fraction

from mechiq.question_planning import DiscriminatingQuestion, Prediction, rank_questions


def question(identifier, predictions):
    return DiscriminatingQuestion(identifier, "What did you previously observe?",
                                  ("yes", "no"), tuple(Prediction(k, v) for k, v in predictions))


class QuestionPlanningTests(unittest.TestCase):
    def setUp(self):
        self.ids = ("a", "b", "c", "d")
        self.balanced = question("balanced", (("a", ("yes",)), ("b", ("yes",)),
                                             ("c", ("no",)), ("d", ("no",))))
        self.skewed = question("skewed", (("a", ("yes",)), ("b", ("yes",)),
                                         ("c", ("yes",)), ("d", ("no",))))

    def test_balanced_question_has_better_worst_case_split(self):
        plans = rank_questions(self.ids, (self.skewed, self.balanced))
        self.assertEqual(tuple(p.question.question_id for p in plans), ("balanced", "skewed"))
        self.assertEqual(plans[0].remaining_by_answer, (("yes", 2), ("no", 2)))
        self.assertEqual(plans[0].worst_case_reduction, 2)
        self.assertEqual(plans[0].mean_reduction, Fraction(2))

    def test_missing_prediction_remains_compatible_with_all_answers(self):
        incomplete = question("partial", (("a", ("yes",)), ("b", ("no",))))
        plan, = rank_questions(self.ids, (incomplete,))
        self.assertEqual(plan.remaining_by_answer, (("yes", 3), ("no", 3)))
        self.assertEqual(plan.worst_case_reduction, 1)

    def test_overlapping_predictions_are_not_forced_exclusions(self):
        overlap = question("overlap", (("a", ("yes", "no")), ("b", ("yes",)),
                                       ("c", ("no",)), ("d", ("yes", "no"))))
        plan, = rank_questions(self.ids, (overlap,))
        self.assertEqual(plan.remaining_by_answer, (("yes", 3), ("no", 3)))

    def test_does_not_repeat_or_score_useless_questions(self):
        uninformative = question("none", ())
        same = question("same", tuple((i, ("yes",)) for i in self.ids))
        self.assertEqual(rank_questions(self.ids, (uninformative, same)), ())
        self.assertEqual(rank_questions(self.ids, (self.balanced,),
                                        answered_ids=frozenset({"balanced"})), ())
        self.assertEqual(rank_questions(("a",), (self.balanced,)), ())

    def test_ties_are_stable_and_input_order_independent(self):
        equivalent = DiscriminatingQuestion("alpha", self.balanced.prompt,
                                           self.balanced.answers, self.balanced.predictions)
        for items in ((self.balanced, equivalent), (equivalent, self.balanced)):
            self.assertEqual(tuple(p.question.question_id for p in rank_questions(self.ids, items)),
                             ("alpha", "balanced"))

    def test_invalid_or_unbounded_definitions_are_rejected(self):
        with self.assertRaises(ValueError):
            Prediction("a", ("unknown",))
        with self.assertRaises(ValueError):
            question("bad", (("a", ("yes",)), ("a", ("no",))))
        with self.assertRaises(ValueError):
            question("bad", (("a", ("maybe",)),))
        with self.assertRaises(ValueError):
            rank_questions(("a", "a"), (self.balanced,))
        with self.assertRaises(ValueError):
            rank_questions(self.ids, (self.balanced, self.balanced))
        with self.assertRaises(TypeError):
            rank_questions(self.ids, (self.balanced,), answered_ids={"balanced"})
        with self.assertRaises(ValueError):
            rank_questions(tuple(f"c{i}" for i in range(129)), ())
        with self.assertRaises(ValueError):
            DiscriminatingQuestion("bad", "Bad\x00", ("yes", "no"), ())

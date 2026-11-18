import tempfile
import unittest
from pathlib import Path

from fluency import ShapeModel, shape
from passage_methods import evaluate_document


class FluencyTests(unittest.TestCase):
    def test_content_words_are_delexicalized_but_grammar_is_retained(self):
        self.assertEqual(shape("病院で相談しました。"), shape("学校で運動しました。"))
        self.assertNotEqual(shape("病院で相談しました。"), shape("病院を相談しました。"))
        self.assertEqual(shape("ＡＢＣと10円"), shape("XYZと９９円"))

    def test_training_and_round_trip(self):
        model = ShapeModel()
        text = "昨日は図書館で本を読みました。"
        for _ in range(20):
            model.observe(shape(text))
        model.prepare()
        model.limit = 4.0
        self.assertLess(model.measure(shape(text)), model.measure(shape("最近だぜ◇ひらがなで伸びている！")))
        with tempfile.TemporaryDirectory() as d:
            p = Path(d, "shape.json")
            model.save(p)
            replay = ShapeModel.load(p)
            self.assertEqual(model.measure(shape(text)), replay.measure(shape(text)))
            self.assertEqual(model.limit, replay.limit)

    def test_private_spans_are_absent_from_context_scoring(self):
        class Inspector:
            def __init__(self): self.seen = []
            def source_flags(self, texts):
                self.seen.append(texts)
                return set()
        model = Inspector()
        text = "準備をしました。隠しました。撮影をしました。"
        f, _ = evaluate_document(text)
        _, masks = evaluate_document(text, fluency_model=model, withheld_spans={(f[1].start, f[1].end)})
        self.assertEqual(model.seen, [[f[0].text], [f[2].text]])
        self.assertFalse(masks["fluency"])
        model.seen.clear()
        evaluate_document(text, fluency_model=model, is_template=lambda s: s == f[1].text)
        self.assertEqual(model.seen, [[f[0].text], [f[2].text]])


if __name__ == "__main__":
    unittest.main()

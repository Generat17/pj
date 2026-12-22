import unittest
from importlib.util import find_spec

from evaluate import metrics


class EvaluationTests(unittest.TestCase):
    def test_metrics(self):
        rows = [dict(expected=a, detected=b) for a, b in
                [(True, True), (True, False), (False, True), (False, True), (False, False)]]
        self.assertEqual(metrics(rows), dict(tp=1, fp=2, fn=1, tn=1, precision=1/3, recall=0.5))

    def test_no_detections(self):
        self.assertIsNone(metrics([dict(expected=True, detected=False)])["precision"])

    @unittest.skipUnless(find_spec("streamlit"), "Нужен Streamlit")
    def test_dashboard(self):
        from streamlit.testing.v1 import AppTest

        app = AppTest.from_file("app.py").run(timeout=60)
        self.assertFalse(app.exception)
        self.assertEqual(app.metric[2].value, "1")
        app.radio[0].set_value("Мои записи").run()
        self.assertFalse(app.exception)
        self.assertFalse(app.metric)
        app.radio[0].set_value("Исследование").run()
        self.assertFalse(app.exception)
        self.assertEqual([m.value for m in app.metric], ["97,50%", "92,86%", "97,50%", "95,12%"])
        selector = next(r for r in app.radio if r.label == "Часть набора")
        selector.set_value("2").run()
        self.assertFalse(app.exception)
        self.assertEqual([m.value for m in app.metric], ["90,62%", "77,78%", "87,50%", "82,35%"])
